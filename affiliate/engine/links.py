"""本文中のショートコード {{aff:ID}} / {{aff:ID|文言}} をアフィリエイトリンクに展開する。"""
from __future__ import annotations

import html
import re

SHORTCODE_RE = re.compile(r"\{\{aff:([a-z0-9-]+)(?:\|([^}]+))?\}\}")


def with_early_cta(body: str, programs: dict[str, dict], threshold: float = 0.4) -> str:
    """広告が入っている案件の CTA が記事の後半にしかない場合、最初の節の直後にも同じ案件の CTA を足す。

    読者の多くは記事の後半まで読まないため、最初の広告が 40% より後ろにあると押される機会を逃す。
    本文のファイルは変えず、サイトを生成するときだけ挿入する（広告が未設定の案件は対象外）。
    """
    live = {pid for pid, p in programs.items() if (p.get("url") or "").strip()}
    first = next((m for m in SHORTCODE_RE.finditer(body) if m.group(1) in live), None)
    # 文中リンクより目に入りやすい CTA ボックスの位置で判断する
    first_box = next((m for m in SHORTCODE_RE.finditer(body) if m.group(1) in live and not m.group(2)), None)
    if first is None or (first_box is not None and first_box.start() < threshold * len(body)):
        return body
    first = first_box or first
    heads = [m.start() for m in re.finditer(r"(?m)^## ", body)]
    if len(heads) < 2 or heads[1] > threshold * len(body):
        return body
    return body[: heads[1]] + "{{aff:%s}}\n\n" % first.group(1) + body[heads[1]:]


def route_unlinked_ctas(body: str, programs: dict[str, dict], target: dict | None) -> str:
    """まだ提携していない案件の CTA ボックスを、広告が入っている関連記事への案内に置き換える。

    未提携の案件は押せない灰色のボタンになり、「PR」と書かれた空の枠が読者の目線を止めてしまう。
    最初の1つだけを「あわせて読みたい」の記事カードにし、2つ目以降は出さない。
    target は {"title", "url", "audience", "thumb"}。None なら何も出さない。文中リンク（{{aff:ID|文言}}）はそのまま。
    """
    live = {pid for pid, p in programs.items() if (p.get("url") or "").strip()}
    # 掲載が終わった案件に replaced_by があれば、CTA ボックスを1つだけ代わりの案件にする
    # （文中リンクは案件名を含むので置き換えない。代わりの案件がすでに本文にあるときも置き換えない）
    in_body = {m.group(1) for m in SHORTCODE_RE.finditer(body) if not m.group(2)}
    shown = False
    replaced = False

    def replace(m: re.Match) -> str:
        nonlocal shown, replaced
        pid, label = m.group(1), m.group(2)
        if label or pid in live or pid not in programs:
            return m.group(0)
        rep = programs[pid].get("replaced_by")
        if rep in live and rep not in in_body and not replaced:
            replaced = True
            return "{{aff:%s}}" % rep
        if shown or not target:
            return ""
        shown = True
        aud = (f'<span class="next-step-aud">{html.escape(target["audience"])}</span>'
               if target.get("audience") else "")
        return (
            f'\n\n<aside class="next-step"><p class="next-step-label">あわせて読みたい</p>'
            f'<a class="next-step-link" href="{html.escape(target["url"], quote=True)}">'
            f'<img src="{html.escape(target["thumb"], quote=True)}" alt="" width="640" height="336" loading="lazy" decoding="async">'
            f'<span class="next-step-text"><span class="next-step-title">{html.escape(target["title"])}</span>{aud}</span>'
            f'</a></aside>\n\n'
        )

    return SHORTCODE_RE.sub(replace, body)


def find_shortcodes(body: str) -> list[str]:
    return [m.group(1) for m in SHORTCODE_RE.finditer(body)]


def official_only(program: dict) -> dict:
    """ASP が発行したコードのまま載せられる広告だけを残す。

    もしも（利用規約 第30条）も A8.net（禁止事項「広告素材の改変」）も、テキスト広告の文言を許可なく変えることを禁じている。
    2026-12-29 に、文言を変えたテキスト広告をすべてやめ、次の2つだけを使うことにした。
    - バナー（banner）… 画像とリンクをそのまま使う。
    - テキスト（ad_text）… 管理画面のコードに書かれている文言を、1文字も変えずに programs.yaml の ad_text に入れた案件だけ。
    どちらも無い案件は、提携前と同じ扱い（url を空）にする。
    """
    p = dict(program)
    if (p.get("banner") or "").strip():
        if (p.get("banner_url") or "").strip():
            p["url"], p["pixel"] = p["banner_url"], p.get("banner_pixel") or ""
        p.pop("banner_url", None)
        p.pop("banner_pixel", None)
        p.pop("ad_text", None)
    elif not (p.get("ad_text") or "").strip():
        p["url"], p["pixel"] = "", ""
    return p


def official_code(program: dict) -> str:
    """ASP の広告コードを、発行されたときの形で書き出す（属性や文言を足したり変えたりしない）。"""
    url = html.escape(program["url"], quote=True)
    moshimo = "moshimo.com" in program["url"]
    attrs = ' rel="nofollow" referrerpolicy="no-referrer-when-downgrade" attributionsrc' if moshimo else ' rel="nofollow"'
    banner = (program.get("banner") or "").strip()
    if banner:
        w, h = int(program.get("banner_width") or 0), int(program.get("banner_height") or 0)
        size = f' width="{w}" height="{h}"' if w and h else ""
        extra = ' style="border:none;"' if moshimo else ' border="0"'
        inner = f'<img src="{html.escape(banner, quote=True)}"{size} alt=""{extra}>'
    else:
        inner = html.escape(program["ad_text"])
    pixel = (program.get("pixel") or "").strip()
    tracker = (f'<img class="aff-pixel" src="{html.escape(pixel, quote=True)}" width="1" height="1" alt="">' if pixel else "")
    kind = "cta-banner" if banner else "cta-text"
    return f'<span class="{kind}"><a href="{url}"{attrs}>{inner}</a></span>{tracker}'


# 1つの記事に出す広告の枠の上限（文中で触れた案件のために枠を足すときに使う）
MAX_BOXES = 3
_BLOCK_START = re.compile(r"^(?:[-*|>#:]|\d+\.\s|<|\s)")


def place_boxes_for_inline(body: str, programs: dict[str, dict]) -> str:
    """文中リンク（{{aff:ID|文言}}）で触れた案件の公式の広告を、その段落のすぐ下に置く。

    文言を変えた広告リンクは使えないので、文中の言葉は同じページの広告の枠への移動にする（expand_shortcodes）。
    枠がまだ無い案件だけ、段落の下に1つ足す。表・箇条書き・図解ブロックの中には足さない。
    """
    boxes = {m.group(1) for m in SHORTCODE_RE.finditer(body) if not m.group(2)}
    count = len({b for b in boxes if (programs.get(b, {}).get("url") or "").strip()})
    out, in_block = [], False
    for line in body.split("\n"):
        out.append(line)
        if line.startswith(":::"):
            in_block = line.strip() != ":::"
            continue
        if in_block or not line.strip() or _BLOCK_START.match(line):
            continue
        for m in SHORTCODE_RE.finditer(line):
            pid = m.group(1)
            if m.group(2) and pid not in boxes and count < MAX_BOXES and (programs.get(pid, {}).get("url") or "").strip():
                boxes.add(pid)
                count += 1
                out += ["", "{{aff:%s}}" % pid, ""]
    return "\n".join(out)


def expand_shortcodes(body: str, programs: dict[str, dict]) -> str:
    """Markdown 変換前に呼ぶ。{{aff:ID}} は公式の広告コードの枠、{{aff:ID|文言}} は同じページの枠への移動にする。

    - 枠 … official_code をそのまま出す。同じ記事に3回以上あるときは、最初と最後だけ。
    - 文中の文言 … その案件の枠がページにあれば枠へ移動するリンク。無ければ、提携前の案件は fallback_path のページへ、
      それも無ければただの文字。
    """
    total: dict[str, int] = {}
    for mm in SHORTCODE_RE.finditer(body):
        if not mm.group(2):
            total[mm.group(1)] = total.get(mm.group(1), 0) + 1
    seen: dict[str, int] = {}

    def replace(m: re.Match) -> str:
        pid, label = m.group(1), m.group(2)
        program = programs.get(pid)
        if program is None:
            return html.escape(label or "")
        url = (program.get("url") or "").strip()
        if label:
            if url and total.get(pid):
                return f'<a class="to-ad" href="#ad-{pid}">{html.escape(label)}</a>'
            fallback = (program.get("fallback_path") or "").strip()
            if fallback and not url:
                return f'<a class="internal-link" href="{html.escape(fallback, quote=True)}">{html.escape(label)}</a>'
            return html.escape(label)
        seen[pid] = seen.get(pid, 0) + 1
        if total[pid] > 2 and 1 < seen[pid] < total[pid]:
            return ""
        name = html.escape(program["name"])
        ad = (official_code(program) if url
              else f'<span class="cta-button is-disabled">{html.escape(program.get("cta") or "公式サイトを見る")}</span>')
        anchor = f' id="ad-{pid}"' if url and seen[pid] == 1 else ""
        # 前後を空行で囲み、Markdown の段落と混ざらない HTML ブロックにする
        return (f'\n\n<div class="cta-box"{anchor}><span class="cta-label">PR</span>'
                f'<p class="cta-name">{name}</p>{ad}</div>\n\n')

    return SHORTCODE_RE.sub(replace, body)
