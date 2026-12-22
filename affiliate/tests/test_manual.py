import json

import pytest
from conftest import make_body

from engine import cli, manual
from engine.articles import Article
from engine.planner import KeywordQueue


@pytest.fixture
def sandbox(tmp_path, monkeypatch, cfg):
    """データファイルを一時ディレクトリに切り替えて、本物の在庫やログを汚さない。"""
    kw = tmp_path / "keywords.yaml"
    q = KeywordQueue(kw)
    q.items = [{"keyword": "スクール 選び方", "intent": "commercial", "category": "school",
                "program": "school-general", "score": 0, "status": "queued"}]
    q.save()
    monkeypatch.setattr("engine.planner.KEYWORDS_FILE", kw)
    monkeypatch.setattr(KeywordQueue.__init__, "__defaults__", (kw,))
    monkeypatch.setattr(manual, "RUN_LOG_FILE", tmp_path / "run_log.jsonl")
    monkeypatch.setattr(cli, "RUN_LOG_FILE", tmp_path / "run_log.jsonl")
    monkeypatch.setattr(cli, "STATUS_FILE", tmp_path / "STATUS.md")
    monkeypatch.setattr(manual, "load_articles", lambda: [])
    monkeypatch.setattr(cli, "load_articles", lambda: [])
    return tmp_path


def _write(tmp_path, body=None, slug="school-guide"):
    a = Article(title="社会人向けプログラミングスクールの選び方と比較のポイント", slug=slug,
                audience="社会人でプログラミングスクールを選びたい方へ",
                description="社会人でプログラミングスクールを選びたい方へ。目的・料金・サポート体制などの比較ポイントを、公開情報をもとにわかりやすく整理しました。",
                category="school", body=body or make_body(), tags=["スクール"], keyword="スクール 選び方",
                programs=["school-general"],
                sources=[{"title": "A", "url": "https://example.com/a"}, {"title": "B", "url": "https://example.org/b"}],
                published="2026-09-29", updated="2026-09-29")
    path = tmp_path / f"{slug}.md"
    path.write_text(a.to_text(), encoding="utf-8")
    return path


def test_next_lists_queue_and_existing(sandbox, cfg, capsys):
    assert cli.main(["next"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["next"][0]["keyword"] == "スクール 選び方"
    assert "school-general" in out["program_ids"]


def test_validate_and_publish(sandbox, cfg, capsys):
    good = _write(sandbox)
    assert cli.main(["validate", str(good)]) == 0
    bad = _write(sandbox, body="短い", slug="bad-one")
    assert cli.main(["validate", str(bad)]) == 1
    assert cli.main(["publish", str(bad), "--keyword", "スクール 選び方"]) == 1
    assert cli.main(["publish", str(good), "--keyword", "スクール 選び方"]) == 0
    item = KeywordQueue().items[0]
    assert item["status"] == "published" and item["slug"] == "school-guide"
    log = (sandbox / "run_log.jsonl").read_text(encoding="utf-8")
    assert '"routine"' in log and "school-guide" in log


def test_add_keywords_and_reject(sandbox, cfg):
    f = sandbox / "kw.json"
    f.write_text(json.dumps([
        {"keyword": "IT転職 エージェント 比較", "intent": "commercial", "category": "career", "program": "career-it-agent"},
        {"keyword": "不正", "intent": "commercial", "category": "career", "program": "nope"},
    ], ensure_ascii=False), encoding="utf-8")
    assert cli.main(["add-keywords", str(f)]) == 0
    assert len(KeywordQueue().queued) == 2
    assert cli.main(["reject", "--keyword", "IT転職 エージェント 比較", "--reason", "情報不足"]) == 0
    assert len(KeywordQueue().queued) == 1


def test_rewrite_next_prioritises_live_ads_and_skips_done(tmp_path, monkeypatch, cfg):
    import json
    from engine import manual
    from engine.articles import Article
    live = {"school-general": {"id": "school-general", "url": "https://x.example/a"}}
    monkeypatch.setattr(type(cfg), "programs_by_id", property(lambda self: live))
    arts = [
        Article(title="古い広告なし", slug="old-noad", description="", category="school", body="本文", published="2026-09-20"),
        Article(title="新しい広告あり", slug="new-ad", description="", category="school",
                body="本文 {{aff:school-general}}", published="2026-10-05"),
        Article(title="済み", slug="done", description="", category="school", body="本文", published="2026-09-01", voice=2),
        Article(title="新しい書き方の時代", slug="v2-era", description="", category="school", body="本文", published="2026-10-27"),
    ]
    monkeypatch.setattr(manual, "load_articles", lambda: arts)
    from engine import gsc
    monkeypatch.setattr(gsc, "PAGES_FILE", tmp_path / "none.json")  # Search Console のデータが無い状態で確かめる

    class A:
        n = 5

    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        manual.cmd_rewrite_next(cfg, A())
    out = json.loads(buf.getvalue())
    assert [t["slug"] for t in out["targets"]] == ["new-ad", "old-noad"]
    assert out["remaining"] == 2


def test_gsc_import_and_rewrite_priority(tmp_path, monkeypatch, cfg):
    import contextlib
    import io
    from engine import gsc
    monkeypatch.setattr(gsc, "PAGES_FILE", tmp_path / "gsc_pages.json")
    monkeypatch.setattr(gsc, "QUERIES_FILE", tmp_path / "gsc_queries.json")
    base = cfg.site["base_url"]
    csv_text = ("﻿上位のページ,クリック数,表示回数,CTR,掲載順位\n"
                f"{base}/articles/rank-me/,3,400,0.75%,12.3\n"
                f"{base}/articles/ctr-me/,1,300,0.33%,5.1\n"
                f"{base}/articles/fine/,90,300,30%,2.0\n")
    f = tmp_path / "ページ.csv"
    f.write_text(csv_text, encoding="utf-8")
    assert gsc.import_export(f) == {"pages": 3}
    arts = [Article(title=s, slug=s, description="", category="school", body="本文", published="2026-09-01",
                    updated="2026-09-01", voice=2 if s != "old" else 1)
            for s in ["rank-me", "ctr-me", "fine", "old"]]
    ops = gsc.opportunities(arts, base, gsc.load_pages())
    assert [(o["slug"], o["kind"]) for o in ops] == [("rank-me", "rank"), ("ctr-me", "ctr")]
    monkeypatch.setattr(manual, "load_articles", lambda: arts)

    class A:
        n = 3

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        manual.cmd_rewrite_next(cfg, A())
    out = json.loads(buf.getvalue())
    assert [t["slug"] for t in out["targets"]] == ["rank-me", "ctr-me", "old"]
    assert out["targets"][1]["focus"] == "ctr"


def test_gsc_impressions_only_export_orders_rewrites(tmp_path, monkeypatch, cfg):
    import contextlib
    import io
    from engine import gsc
    monkeypatch.setattr(gsc, "PAGES_FILE", tmp_path / "gsc_pages.json")
    monkeypatch.setattr(gsc, "QUERIES_FILE", tmp_path / "gsc_queries.json")
    base = cfg.site["base_url"]
    f = tmp_path / "ページ.csv"
    f.write_text(f"上位のページ,表示回数\n{base}/articles/seen/,21\n", encoding="utf-8")
    assert gsc.import_export(f) == {"pages": 1}
    arts = [Article(title=s, slug=s, description="", category="school", body="本文", published=p, updated=p)
            for s, p in [("old", "2026-09-01"), ("seen", "2026-10-01")]]
    assert gsc.opportunities(arts, base, gsc.load_pages()) == []
    monkeypatch.setattr(manual, "load_articles", lambda: arts)

    class A:
        n = 2

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        manual.cmd_rewrite_next(cfg, A())
    assert [t["slug"] for t in json.loads(buf.getvalue())["targets"]] == ["seen", "old"]


def test_rewrite_next_keeps_one_slot_for_unseen_articles(tmp_path, monkeypatch, cfg):
    """伸ばしどころの記事で枠が埋まっても、検索に一度も出ていない記事を1本回す。"""
    import contextlib
    import io
    import json
    from engine import gsc
    base = cfg.site["base_url"].rstrip("/")
    rows = {f"{base}/articles/r{i}/": {"clicks": 0, "impressions": 300, "ctr": 0, "position": 12.0} for i in range(3)}
    (tmp_path / "gsc_pages.json").write_text(json.dumps({"imported": "2026-12-11", "rows": rows}), encoding="utf-8")
    monkeypatch.setattr(gsc, "PAGES_FILE", tmp_path / "gsc_pages.json")
    arts = [Article(title=f"r{i}", slug=f"r{i}", description="", category="school", body="本文", voice=2,
                    published="2026-09-01", updated="2026-09-01") for i in range(3)]
    arts.append(Article(title="見えない", slug="unseen", description="", category="school", body="本文", voice=2,
                        published="2026-10-01", updated="2026-10-01"))
    arts.append(Article(title="新しい", slug="fresh", description="", category="school", body="本文", voice=2,
                        published="2026-12-01", updated="2026-12-01"))
    monkeypatch.setattr(manual, "load_articles", lambda: arts)

    class A:
        n = 2

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        manual.cmd_rewrite_next(cfg, A())
    targets = json.loads(buf.getvalue())["targets"]
    assert len(targets) == 2 and targets[-1]["slug"] == "unseen" and targets[-1]["focus"] == "index"
    assert "fresh" not in [t["slug"] for t in targets]
