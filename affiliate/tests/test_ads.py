from engine.ads import guess_asp, parse_ad_code, parse_ad_text, parse_banner, update_program
from engine.links import expand_shortcodes, official_only

A8_CODE = """<a href="https://px.a8.net/svt/ejp?a8mat=ABC123+DEF" rel="nofollow">テキスト</a>
<img border="0" width="1" height="1" src="https://www13.a8.net/0.gif?a8mat=ABC123+DEF" alt="">"""

MOSHIMO_CODE = (
    '<a href="//af.moshimo.com/af/c/click?a_id=1&amp;p_id=2&amp;pc_id=3&amp;pl_id=4&amp;url=https%3A%2F%2Fexample.com"'
    ' rel="nofollow" referrerpolicy="no-referrer-when-downgrade" attributionsrc>テキスト</a>'
    '<img src="//i.moshimo.com/af/i/impression?a_id=1&amp;p_id=2&amp;pc_id=3&amp;pl_id=4" width="1" height="1"'
    ' style="border:none;" loading="lazy">'
)

PROGRAMS_YAML = """# コメント
programs:
  - id: school-general
    name: "スクール"
    asp: ""
    url: ""
    est_reward_jpy: 10000

  - id: tools-domain
    name: "ドメイン"
    asp: ""
    url: ""
"""


def test_parse_a8_code():
    url, pixel = parse_ad_code(A8_CODE)
    assert url == "https://px.a8.net/svt/ejp?a8mat=ABC123+DEF"
    assert pixel == "https://www13.a8.net/0.gif?a8mat=ABC123+DEF"
    assert guess_asp(url) == "a8"


def test_parse_moshimo_code_unescapes_and_adds_scheme():
    url, pixel = parse_ad_code(MOSHIMO_CODE)
    assert url.startswith("https://af.moshimo.com/af/c/click?a_id=1&p_id=2")
    assert pixel.startswith("https://i.moshimo.com/af/i/impression?a_id=1&p_id=2")
    assert guess_asp(url) == "moshimo"


def test_parse_bare_url():
    assert parse_ad_code("  https://px.a8.net/svt/ejp?a8mat=X \n") == ("https://px.a8.net/svt/ejp?a8mat=X", "")


def test_update_program_only_touches_target_block():
    out = update_program(PROGRAMS_YAML, "school-general",
                         {"asp": "a8", "url": "https://px.a8.net/x", "pixel": "https://www13.a8.net/0.gif?a8mat=x"})
    assert out.startswith("# コメント")
    assert '    url: "https://px.a8.net/x"\n    pixel: "https://www13.a8.net/0.gif?a8mat=x"\n' in out
    assert '    asp: "a8"' in out
    assert out.count('url: ""') == 1  # tools-domain はそのまま
    again = update_program(out, "school-general", {"url": "https://px.a8.net/y", "pixel": ""})
    assert again.count("pixel:") == 1 and 'url: "https://px.a8.net/y"' in again


def test_text_ad_keeps_official_wording_and_pixel():
    programs = {"p": {"id": "p", "name": "案件", "url": "https://px.a8.net/x", "pixel": "https://www13.a8.net/0.gif?a8mat=x",
                      "ad_text": "公式の文言【PR】", "cta": "自分で付けた文言"}}
    box = expand_shortcodes("{{aff:p}}", programs)
    assert '<a href="https://px.a8.net/x" rel="nofollow">公式の文言【PR】</a>' in box and "自分で付けた文言" not in box
    assert 'class="aff-pixel" src="https://www13.a8.net/0.gif?a8mat=x"' in box
    assert parse_ad_text(A8_CODE) == "テキスト" and parse_ad_text(BANNER_CODE) == ""


def test_official_only_drops_text_ads_without_official_wording():
    text = {"id": "t", "name": "T", "url": "https://t.example/a", "pixel": "x"}
    assert official_only(text)["url"] == "" and text["url"]  # 元の設定は変えない
    assert official_only({**text, "ad_text": "公式"})["url"] == "https://t.example/a"
    both = official_only({**text, "banner": "https://img.example/b.png", "banner_url": "https://t.example/b", "banner_pixel": "bp"})
    assert (both["url"], both["pixel"]) == ("https://t.example/b", "bp") and "banner_url" not in both


BANNER_CODE = (
    '<a href="//af.moshimo.com/af/c/click?a_id=1&p_id=2312&pc_id=4967&pl_id=38395" rel="nofollow" '
    'referrerpolicy="no-referrer-when-downgrade" attributionsrc><img src="//image.moshimo.com/af-img/1762/000000038395.png" '
    'width="300" height="250" style="border:none;"></a><img src="//i.moshimo.com/af/i/impression?a_id=1&p_id=2312&pc_id=4967'
    '&pl_id=38395" width="1" height="1" style="border:none;" loading="lazy">'
)


def test_banner_code_is_parsed_and_rendered_as_image():
    url, pixel = parse_ad_code(BANNER_CODE)
    banner = parse_banner(BANNER_CODE)
    assert url.startswith("https://af.moshimo.com/af/c/click?") and "/impression" in pixel
    assert banner == {"src": "https://image.moshimo.com/af-img/1762/000000038395.png", "width": 300, "height": 250}
    assert parse_banner(A8_CODE) == {}
    programs = {"s": {"id": "s", "name": "サーバー", "url": url, "pixel": pixel, "banner": banner["src"],
                      "banner_width": 300, "banner_height": 250, "cta": "公式"}}
    box = expand_shortcodes("{{aff:s}}", programs)
    assert 'class="cta-banner"' in box and 'width="300" height="250"' in box and "aff-pixel" in box
    assert "cta-button" not in box
    assert expand_shortcodes("{{aff:s|公式サイト}}", programs) == "公式サイト"


def test_banner_only_program_is_not_repeated_in_the_middle():
    programs = {"s": {"id": "s", "name": "サーバー", "url": "https://t.example/b", "pixel": "",
                      "banner": "https://img.example/s.png", "banner_width": 300, "banner_height": 250, "cta": "見る"}}
    out = expand_shortcodes("{{aff:s}}A{{aff:s}}B{{aff:s}}C{{aff:s}}", programs)
    assert out.count('class="cta-banner"') == 2
    assert out.index("A") < out.index("B") < out.index("C")
    assert expand_shortcodes("{{aff:s}}A{{aff:s}}", programs).count('class="cta-banner"') == 2
