"""記事から静的サイト（HTML / アイキャッチ画像 / sitemap / RSS / robots）を生成する。"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .articles import Article, load_articles
from .blocks import expand_links, extract_faq, render_blocks
from .config import PAGES_DIR, PUBLIC_DIR, STATIC_DIR, TEMPLATES_DIR, Config
from .gsc import load_pages as gsc_pages
from .links import expand_shortcodes, place_boxes_for_inline, route_unlinked_ctas, with_early_cta
from .schools import SYSTEMS as SCHOOL_SYSTEMS, FIELDS as SCHOOL_FIELDS, FORMATS as SCHOOL_FORMATS, enrich as enrich_schools, load_schools, school_faq
from .visuals import logo_png, logo_svg, save_cover, site_cover

COVER_NAME = "cover.png"


def indexnow_key(base_url: str) -> str:
    """サイトURLから決まる固定キー（IndexNow の所有確認に使う公開値）。"""
    return hashlib.sha256(f"indexnow:{base_url}".encode()).hexdigest()[:32]


def _slugify(value: str, separator: str) -> str:
    return "h-" + hashlib.md5(value.encode()).hexdigest()[:8]


INLINE_TOOL_RE = re.compile(r"<p>\{\{tool:([a-z0-9-]+)\}\}</p>")


def insert_inline_tools(body_html: str) -> str:
    """記事の {{tool:名前}} を、templates/inline/<名前>.html の計算ツールに置き換える（記事の中で使う小さなツール）。"""
    def replace(m: re.Match) -> str:
        path = TEMPLATES_DIR / "inline" / f"{m.group(1)}.html"
        if not path.exists():
            raise FileNotFoundError(f"記事の中のツールがありません: {path}")
        return path.read_text(encoding="utf-8")

    return INLINE_TOOL_RE.sub(replace, body_html)


def render_markdown(body: str, programs: dict[str, dict],
                    link_targets: dict[str, tuple[str, str]] | None = None) -> tuple[str, str]:
    md = markdown.Markdown(
        extensions=["tables", "toc", "fenced_code", "sane_lists", "attr_list"],
        extension_configs={"toc": {"toc_depth": "2-2", "permalink": False, "slugify": _slugify}},
    )
    text = expand_links(body, link_targets or {})
    text = render_blocks(expand_shortcodes(text, programs))
    html_body = md.convert(text)
    # 本文中の外部リンク（アフィリエイト以外）は新しいタブ・noopener
    html_body = re.sub(
        r'<a href="(https?://[^"]+)">',
        r'<a href="\1" target="_blank" rel="noopener">',
        html_body,
    )
    # 表は横スクロールできる枠で包む（スマホで崩れないように）
    html_body = html_body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return html_body, md.toc


def related_articles(article: Article, articles: list[Article], n: int = 4) -> list[Article]:
    def overlap(other: Article) -> tuple[int, str]:
        s = len(set(article.tags) & set(other.tags)) * 2 + (other.category == article.category)
        return (s, other.published)

    others = [a for a in articles if a.slug != article.slug]
    others.sort(key=overlap, reverse=True)
    return others[:n]


def _tokens(a: Article) -> set[str]:
    text = f"{a.title} {a.keyword or ''} {' '.join(a.tags)}"
    return {text[i:i + 2] for i in range(len(text) - 1) if text[i].strip() and text[i + 1].strip()}


def related_map(articles: list[Article], n: int = 5) -> dict[str, list[Article]]:
    """全記事の関連記事を一度に決める。似ている順に選びつつ、まだリンクを受けていない記事を優先する。

    似ている記事ばかりを選ぶと、特定の記事に被リンクが偏り、新しい記事が「どこからもリンクされない」
    状態になる（検索エンジンの巡回が届きにくい）。そのため、すでに多く選ばれた記事には減点をかける。
    """
    toks = {a.slug: _tokens(a) for a in articles}

    def sim(a: Article, b: Article) -> float:
        ta, tb = toks[a.slug], toks[b.slug]
        jac = len(ta & tb) / max(1, len(ta | tb))
        return jac * 10 + len(set(a.tags) & set(b.tags)) * 2 + (1.5 if a.category == b.category else 0)

    inbound = {a.slug: 0 for a in articles}
    result: dict[str, list[Article]] = {}
    # リンクが集まりにくい新しい記事から順に割り当てる
    for a in sorted(articles, key=lambda x: (x.published or "", x.slug), reverse=True):
        scored = sorted(
            (b for b in articles if b.slug != a.slug),
            key=lambda b: sim(a, b) - 1.2 * inbound[b.slug] + (3 if inbound[b.slug] == 0 else 0),
            reverse=True,
        )
        picked = scored[:n]
        for b in picked:
            inbound[b.slug] += 1
        result[a.slug] = picked
    return result


def live_ad_articles(articles: list[Article], programs: dict[str, dict]) -> set[str]:
    """広告が実際に入っている（提携済みの案件のショートコードがある）記事の slug。"""
    live = {pid for pid, p in programs.items() if (p.get("url") or "").strip()}
    return {a.slug for a in articles if live & set(re.findall(r"\{\{aff:([a-z0-9-]+)", a.body))}


def money_targets(articles: list[Article], monetized: set[str]) -> dict[str, Article]:
    """各記事から案内する「広告が入っている関連記事」を1本ずつ決める（同じ記事に集中しないよう減点する）。"""
    toks = {a.slug: _tokens(a) for a in articles}
    pool = [a for a in articles if a.slug in monetized]
    used = {a.slug: 0 for a in pool}
    result: dict[str, Article] = {}
    for a in articles:
        cands = [b for b in pool if b.slug != a.slug]
        if not cands:
            continue

        def score(b: Article) -> float:
            ta, tb = toks[a.slug], toks[b.slug]
            jac = len(ta & tb) / max(1, len(ta | tb))
            return (jac * 10 + len(set(a.tags) & set(b.tags)) * 2 + (1.5 if a.category == b.category else 0)
                    - 0.4 * used[b.slug])

        best = max(cands, key=score)
        used[best.slug] += 1
        result[a.slug] = best
    return result


def build_guides(articles: list[Article], guides: list[dict]) -> tuple[list[dict], dict[str, dict]]:
    """テーマ別ガイドに記事を割り当てる。返り値は（ガイドの一覧、記事slug → 所属ガイド）。"""
    result, member_of = [], {}
    for g in guides or []:
        result.append({**g, "groups": [{"name": s["name"], "items": []} for s in g.get("steps", [])],
                       "others": [], "count": 0})
    for a in articles:
        text = f"{a.title} {a.keyword or ''}"
        for g in result:
            if not re.search(g["match"], text, re.I):
                continue
            idx = next((i for i, s in enumerate(g.get("steps", [])) if re.search(s["match"], text, re.I)), None)
            (g["groups"][idx]["items"] if idx is not None else g["others"]).append(a)
            g["count"] += 1
            member_of[a.slug] = g
            break
    return [g for g in result if g["count"]], member_of


def pillar_articles(articles: list[Article], n: int = 6, pages: dict[str, dict] | None = None,
                    base: str = "") -> list[Article]:
    """フッターから全ページにリンクする記事。

    Search Console のデータがあれば、検索でよく見られている記事（クリックを重く数える）を選ぶ。
    伸びている記事に内部リンクを集めると、上位を保ちやすくなる。データがなければ、本文からのリンクが多い記事。
    """
    if pages:
        def seen(a: Article) -> float:
            m = pages.get(f"{base}/{a.url_path}") or {}
            return (m.get("clicks") or 0) * 20 + (m.get("impressions") or 0)

        ranked = sorted((a for a in articles if seen(a) > 0), key=seen, reverse=True)
        if len(ranked) >= n:
            return ranked[:n]
    counts = {a.slug: 0 for a in articles}
    for a in articles:
        for target in re.findall(r"\{\{link:([a-z0-9-]+)", a.body):
            if target in counts and target != a.slug:
                counts[target] += 1
    ranked = sorted(articles, key=lambda a: (counts[a.slug], a.published or ""), reverse=True)
    return [a for a in ranked if counts[a.slug] > 0][:n]


def reading_minutes(body: str) -> int:
    chars = len(re.sub(r"\s|[#>*_`|:\-]|\{\{[^}]+\}\}", "", body))
    return max(1, round(chars / 600))


def _dump_ld(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")



def _school_pages(env, write, common: dict, t: dict, list_url: str, base: str) -> list[tuple[str, str]]:
    """スクールごとのページ（〇〇 給付金 で検索する人向け）と、分野・制度ごとのまとめページを書き出す。"""
    out = []
    schools = t["schools"]
    crumb = lambda name, url: _dump_ld([{
        "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ホーム", "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": "給付金・補助金が使えるITスクール一覧", "item": list_url},
            {"@type": "ListItem", "position": 3, "name": name, "item": url}]}])
    for sc in schools:
        url = f"{list_url}{sc['id']}/"
        faq = school_faq(sc)
        systems = "・".join(x["info"]["short"] for x in sc["subsidies"])
        title = f"{sc['short']}の給付金・補助金｜対象講座と条件・戻る額の目安"
        desc = (f"{sc['short']}で使える給付金・補助金（{systems}）を、公式ページの記載と確認日つきで整理しました。"
                f"対象の講座、受けられる条件、受講料から戻る額の目安がわかります。")
        same = [o for o in schools if o["id"] != sc["id"] and set(o["fields"]) & set(sc["fields"])][:6]
        ld = crumb(sc["short"], url)[:-1] + "," + _dump_ld([{
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in faq],
        }])[1:]
        write(f"tools/{t['slug']}/{sc['id']}/index.html", env.get_template("tools/kyufukin-school-detail.html").render(
            **common, tool=t, sc=sc, faq=faq, same=same, list_url=list_url, url=url,
            page_title=title, page_description=desc, json_ld=ld, bare_title=True,
        ))
        out.append((url, sc["checked_last"] or str(t.get("updated"))))
    for th in t.get("themes", []):
        want_f, want_s = set(th.get("fields", [])), set(th.get("systems", []))
        members = [sc for sc in schools if (not want_f or want_f & set(sc["fields"])) and (not want_s or want_s & set(sc["systems"]))]
        if len(members) < 2:
            continue
        url = f"{list_url}{th['slug']}/"
        n = str(len(members))
        title = th["title"].replace("{n}", n)
        write(f"tools/{t['slug']}/{th['slug']}/index.html", env.get_template("tools/kyufukin-school-theme.html").render(
            **common, tool=t, theme={**th, "title": title, "intro": th["intro"].replace("{n}", n)}, members=members,
            list_url=list_url, url=url, page_title=title, page_description=th["description"].replace("{n}", n),
            json_ld=crumb(th["short"], url), bare_title=True,
        ))
        out.append((url, max(sc["checked_last"] for sc in members)))
    return out

def _llms_txt(cfg: Config, base: str, guides: list[dict], tools: list[dict], pillars) -> str:
    """AI の検索・回答サービスに、サイトの中身と主なページを伝える llms.txt（https://llmstxt.org/ の形式）。"""
    lines = [f"# {cfg.site['name']}", "", f"> {cfg.site.get('tagline', '')}", "",
             f"運営：{cfg.site['operator_name']}。記事は公的機関・公式サイトの情報を出典として確かめ、出典を各記事の末尾に載せています。"
             "一部の記事・ページにはアフィリエイト広告を含みます。", ""]
    if tools:
        lines += ["## 無料ツール・データ", ""]
        lines += [f"- [{t['title']}]({base}/tools/{t['slug']}/): {t['description']}" for t in tools]
        lines.append("")
    if guides:
        lines += ["## テーマ別ガイド", ""]
        lines += [f"- [{g['title']}]({base}/guide/{g['slug']}/): {g.get('description', '')}" for g in guides]
        lines.append("")
    if pillars:
        lines += ["## よく読まれている記事", ""]
        lines += [f"- [{a.title}]({base}/{a.url_path}): {a.description}" for a in pillars]
        lines.append("")
    lines += ["## サイトについて", "", f"- [運営者情報]({base}/about/)", f"- [広告掲載ポリシー]({base}/ad-policy/)",
              f"- [お問い合わせ]({base}/contact/)", f"- [サイトマップ]({base}/sitemap.xml)", ""]
    return "\n".join(lines)


def _organization(cfg: Config, base: str) -> dict:
    return {
        "@type": "Organization",
        "name": cfg.site["name"],
        "alternateName": cfg.site.get("name_en", ""),
        "url": f"{base}/",
        "logo": {"@type": "ImageObject", "url": f"{base}/static/logo.png"},
    }


def _article_ld(article: Article, cfg: Config, url: str, category_name: str, image: str, base: str) -> str:
    data = [
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": article.title,
            "description": article.description,
            "image": [image],
            "datePublished": article.published,
            "dateModified": article.updated or article.published,
            "author": {"@type": "Organization", "name": cfg.site["operator_name"], "url": f"{base}/about/"},
            "publisher": _organization(cfg, base),
            "mainEntityOfPage": url,
            "articleSection": category_name,
            "keywords": ", ".join(article.tags),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "ホーム", "item": f"{base}/"},
                {"@type": "ListItem", "position": 2, "name": category_name,
                 "item": f"{base}/category/{article.category}/"},
                {"@type": "ListItem", "position": 3, "name": article.title, "item": url},
            ],
        },
    ]
    faqs = extract_faq(article.body)
    if faqs:
        data.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs
            ],
        })
    return _dump_ld(data)


def build_site(cfg: Config, *, articles: list[Article] | None = None, out_dir: Path = PUBLIC_DIR,
               pages_dir: Path = PAGES_DIR) -> dict:
    articles = load_articles() if articles is None else articles
    base = cfg.site["base_url"].rstrip("/")
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    cats = {c["slug"]: c for c in cfg.niche["categories"]}
    counts = {slug: sum(1 for a in articles if a.category == slug) for slug in cats}
    link_targets = {a.slug: (a.title, f"{base}/{a.url_path}") for a in articles}

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    shutil.copytree(STATIC_DIR, out_dir / "static")

    def write(rel: str, content: str) -> None:
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # ロゴ・ファビコン・サイト共通の OGP 画像
    brand_en = cfg.site.get("name_en", "")
    write("static/logo.svg", logo_svg(64, ring="#1b1b1b"))
    write("favicon.svg", logo_svg(64, ring="#1b1b1b"))
    site_cover(cfg.site["name"], cfg.site["tagline"], brand_en).save(
        out_dir / "static" / "og-default.png", "PNG", optimize=True)
    logo_png(256).save(out_dir / "static" / "logo.png", "PNG")

    def cover_url(a: Article) -> str:
        return f"{base}/{a.url_path}{COVER_NAME}"

    def cover_webp(a: Article) -> str:
        return f"{base}/{a.url_path}cover.webp"

    def thumb_url(a: Article) -> str:
        return f"{base}/{a.url_path}thumb.webp"

    common = {
        "site": cfg.site,
        "base_url": base,
        "categories": cats,
        "counts": counts,
        "year": date.today().year,
        "logo": logo_svg(34),
        "cover_url": cover_url,
        "cover_webp": cover_webp,
        "pillars": pillar_articles(articles, pages=gsc_pages(), base=base),
        "thumb_url": thumb_url,
        "og_image": f"{base}/static/og-default.png",
    }
    urls: list[tuple[str, str]] = [(f"{base}/", articles[0].updated if articles else date.today().isoformat())]

    related_by_slug = related_map(articles)
    guides, guide_of = build_guides(articles, cfg.niche.get("guides", []))
    by_slug = {a.slug: a for a in articles}
    tools = []
    schools = enrich_schools(load_schools(), cfg.programs_by_id)
    for t in cfg.niche.get("tools", []):
        if not (TEMPLATES_DIR / "tools" / f"{t['slug']}.html").exists():
            continue
        t = dict(t)
        if t.get("data") == "schools":
            if not schools:
                continue
            # タイトルなどの {n} は掲載校数にする（スクールを足すたびに書き換えなくてよいように）
            for k in ("title", "description", "intro", "cta", "kicker"):
                if isinstance(t.get(k), str):
                    t[k] = t[k].replace("{n}", str(len(schools)))
            t["schools"] = schools
            t["avail"] = {k: sorted({v for sc in schools for v in sc[k]}) for k in ("systems", "fields", "format")}
        tools.append({**t, "links": [by_slug[s] for s in t.get("links", []) if s in by_slug],
                      "jobtag": by_slug.get(t.get("jobtag", "")), "guide_slug": t.get("guide"),
                      "guide": next((g for g in guides if g["slug"] == t.get("guide")), None)})
    for g in guides:
        # ガイドに入っている記事の冒頭と末尾から、そのテーマの無料ツールへ案内する（site.yaml の並び順で最大2つ）
        g["tools"] = [t for t in tools if t["guide_slug"] == g["slug"]][:2]
        g["tool"] = g["tools"][0] if g["tools"] else None
    common["guides"] = guides
    common["tools"] = tools
    common["school_count"] = len(schools)
    targets = money_targets(articles, live_ad_articles(articles, cfg.programs_by_id))
    # 給付金のガイドの記事では、掲載が終わった案件・未提携の案件の枠を、別ジャンルの広告（replaced_by）ではなく
    # 「給付金・補助金が使えるスクール一覧」への案内にする（読者の目的は給付金で学ぶことなので、転職エージェントは合わない）
    school_tool = next((t for t in tools if t.get("schools")), None)
    pb = cfg.programs_by_id
    tool_programs = {pid: ({k: v for k, v in p.items() if k != "replaced_by"}
                           if p.get("replaced_by") and pb.get(p["replaced_by"], {}).get("category") != "school" else p)
                     for pid, p in pb.items()}
    tool_target = ({"title": school_tool["title"], "url": f"{base}/tools/{school_tool['slug']}/",
                    "audience": "3つの質問で、自分が使える給付金・補助金と対象のスクールがわかります（無料）",
                    "thumb": common["og_image"]} if school_tool else None)
    for a in articles:
        cat = cats.get(a.category, {"name": a.category, "color": "#162238", "slug": a.category})
        save_cover(out_dir / a.url_path / COVER_NAME, title=a.title, category_name=cat["name"],
                   category_slug=a.category, color=cat["color"], site_name=cfg.site["name"], brand_en=brand_en,
                   subtitle=a.audience)
        t = targets.get(a.slug)
        target = ({"title": t.title, "url": f"{base}/{t.url_path}", "audience": t.audience, "thumb": thumb_url(t)}
                  if t else None)
        g = guide_of.get(a.slug)
        if school_tool and g and g["slug"] == school_tool.get("guide_slug"):
            body = route_unlinked_ctas(with_early_cta(a.body, cfg.programs_by_id), tool_programs, tool_target)
        else:
            body = route_unlinked_ctas(with_early_cta(a.body, cfg.programs_by_id), cfg.programs_by_id, target)
        body = place_boxes_for_inline(body, cfg.programs_by_id)
        body_html, toc = render_markdown(body, cfg.programs_by_id, link_targets)
        body_html = insert_inline_tools(body_html)
        url = f"{base}/{a.url_path}"
        write(f"{a.url_path}index.html", env.get_template("article.html").render(
            **{**common, "og_image": cover_url(a)}, article=a, body=body_html, toc=toc, url=url, category=cat,
            related=related_by_slug[a.slug], minutes=reading_minutes(a.body), guide=guide_of.get(a.slug),
            json_ld=_article_ld(a, cfg, url, cat["name"], cover_url(a), base),
            page_title=a.title, page_description=a.description, og_type="article", bare_title=True,
        ))
        urls.append((url, a.updated or a.published))

    home_ld = _dump_ld([
        {"@context": "https://schema.org", "@type": "WebSite", "name": cfg.site["name"],
         "alternateName": cfg.site.get("name_en", ""), "url": f"{base}/",
         "description": cfg.site["tagline"], "inLanguage": "ja"},
        {"@context": "https://schema.org", **_organization(cfg, base)},
    ])
    write("index.html", env.get_template("index.html").render(
        **common, articles=articles, url=f"{base}/", page_title=None,
        page_description=cfg.site["tagline"], json_ld=home_ld,
    ))

    if articles:
        archive_url = f"{base}/articles/"
        write("articles/index.html", env.get_template("archive.html").render(
            **common, articles=articles, url=archive_url, page_title="記事一覧",
            page_description=f"{cfg.site['name']}の全{len(articles)}記事を、カテゴリ別にまとめた一覧です。",
        ))
        urls.append((archive_url, articles[0].updated or articles[0].published))

    for slug, cat in cats.items():
        items = [a for a in articles if a.category == slug]
        url = f"{base}/category/{slug}/"
        write(f"category/{slug}/index.html", env.get_template("category.html").render(
            **common, articles=items, url=url, category=cat, page_title=cat["name"],
            page_description=cat.get("description") or f"{cat['name']}に関する記事の一覧です。",
            noindex=not items,
        ))
        if items:
            urls.append((url, items[0].updated))

    for g in guides:
        url = f"{base}/guide/{g['slug']}/"
        members = [a for grp in g["groups"] for a in grp["items"]] + g["others"]
        ld = _dump_ld([{
            "@context": "https://schema.org", "@type": "CollectionPage", "name": g["title"], "url": url,
            "description": g["description"], "inLanguage": "ja",
            "mainEntity": {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i, "url": f"{base}/{a.url_path}", "name": a.title}
                for i, a in enumerate(members, 1)]},
        }])
        write(f"guide/{g['slug']}/index.html", env.get_template("guide.html").render(
            **common, guide=g, url=url, page_title=g["title"], page_description=g["description"], json_ld=ld,
            bare_title=True,
        ))
        urls.append((url, max((a.updated or a.published) for a in members)))

    articles_json = json.dumps({a.slug: {"url": f"{base}/{a.url_path}", "title": a.title, "thumb": thumb_url(a)}
                                for a in articles}, ensure_ascii=False).replace("</", "<\\/")
    for t in tools:
        url = f"{base}/tools/{t['slug']}/"
        ld = _dump_ld([{
            "@context": "https://schema.org", "@type": "WebApplication", "name": t["title"], "url": url,
            "description": t["description"], "applicationCategory": t.get("category", "UtilitiesApplication"),
            "operatingSystem": "Any", "inLanguage": "ja",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "JPY"},
        }] + ([{
            "@context": "https://schema.org", "@type": "ItemList", "name": t["title"],
            "numberOfItems": len(t["schools"]),
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": sc["name"], "url": f"{url}{sc['id']}/"}
                                for i, sc in enumerate(t["schools"])],
        }] if t.get("schools") else []) + ([{
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}}
                           for q in t["faq"]],
        }] if t.get("faq") else []))
        write(f"tools/{t['slug']}/index.html", env.get_template(f"tools/{t['slug']}.html").render(
            **common, tool={**t, "articles_json": articles_json}, url=url,
            systems=SCHOOL_SYSTEMS, fields=SCHOOL_FIELDS, formats=SCHOOL_FORMATS,
            page_title=t["title"], page_description=t["description"], json_ld=ld, bare_title=True,
        ))
        urls.append((url, str(t.get("updated") or date.today().isoformat())))
        if t.get("schools"):
            urls += _school_pages(env, write, common, t, url, base)

    # ブログに貼れるツール（/embed/<slug>/）。検索には出さない（noindex・サイトマップに入れない）
    for emb in sorted((TEMPLATES_DIR / "embed").glob("*.html")):
        write(f"embed/{emb.stem}/index.html", env.get_template(f"embed/{emb.name}").render(**common))

    for page_file in sorted(pages_dir.glob("*.md")):
        page = _parse_page(page_file.read_text(encoding="utf-8"), cfg)
        slug = page_file.stem
        page["slug"] = slug
        body_html, _ = render_markdown(page["body"], cfg.programs_by_id, link_targets)
        url = f"{base}/{slug}/"
        write(f"{slug}/index.html", env.get_template("page.html").render(
            **common, page=page, body=body_html, url=url,
            page_title=page["title"], page_description=page.get("description", page["title"]),
        ))
        urls.append((url, page.get("updated", date.today().isoformat())))

    write("404.html", env.get_template("page.html").render(
        **common, page={"title": "ページが見つかりません"}, url=f"{base}/404.html",
        body='<p>お探しのページは移動または削除された可能性があります。<a href="' + base + '/">トップページ</a>からお探しください。</p>',
        page_title="ページが見つかりません", page_description="", noindex=True,
    ))

    write("sitemap.xml", _sitemap(urls))
    write("feed.xml", _feed(cfg, base, articles[:20]))
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n")
    write("llms.txt", _llms_txt(cfg, base, guides, tools, common["pillars"]))
    key = indexnow_key(base)
    write(f"{key}.txt", key)
    write(".nojekyll", "")
    return {"articles": len(articles), "urls": [u for u, _ in urls]}


def _parse_page(text: str, cfg: Config) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    meta = yaml.safe_load(m.group(1)) if m else {}
    body = m.group(2) if m else text
    # {{site.xxx}} を設定値で置き換える（運営者名・連絡先など）
    body = re.sub(r"\{\{site\.(\w+)\}\}", lambda mm: str(cfg.site.get(mm.group(1)) or "（準備中）"), body)
    return {**meta, "body": body}


def _sitemap(urls: list[tuple[str, str]]) -> str:
    rows = "\n".join(
        f"  <url><loc>{html.escape(u)}</loc><lastmod>{d}</lastmod></url>" for u, d in urls
    )
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "\n</urlset>\n")


def _feed(cfg: Config, base: str, articles: list[Article]) -> str:
    def rfc822(d: str) -> str:
        return format_datetime(datetime.fromisoformat(d).replace(tzinfo=timezone.utc))

    items = "\n".join(
        f"<item><title>{html.escape(a.title)}</title><link>{base}/{a.url_path}</link>"
        f"<guid>{base}/{a.url_path}</guid><pubDate>{rfc822(a.published)}</pubDate>"
        f"<description>{html.escape(a.description)}</description></item>"
        for a in articles
    )
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>{html.escape(cfg.site['name'])}</title><link>{base}/</link>"
            f"<description>{html.escape(cfg.site['tagline'])}</description><language>ja</language>\n"
            f"{items}\n</channel></rss>\n")
