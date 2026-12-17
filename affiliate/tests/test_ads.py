from engine.ads import guess_asp, parse_ad_code, parse_banner, update_program
from engine.links import expand_shortcodes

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


def test_pixel_is_rendered_next_to_link():
    programs = {"p": {"id": "p", "name": "案件", "url": "https://px.a8.net/x", "pixel": "https://www13.a8.net/0.gif?a8mat=x",
                      "cta": "公式サイト"}}
    box = expand_shortcodes("{{aff:p}}", programs)
    assert 'class="cta-button"' in box and 'class="aff-pixel" src="https://www13.a8.net/0.gif?a8mat=x"' in box
    assert 'rel="sponsored noopener"' in expand_shortcodes("{{aff:p|詳細}}", programs)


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


def test_banner_shown_only_for_first_cta_when_text_ad_exists():
    programs = {"c": {"id": "c", "name": "相談", "url": "https://t.example/text", "pixel": "https://t.example/px",
                      "banner_url": "https://t.example/banner", "banner_pixel": "https://t.example/bpx",
                      "banner": "https://img.example/b.jpg", "banner_width": 600, "banner_height": 500,
                      "cta": "無料で相談する"}}
    out = expand_shortcodes("{{aff:c}}\n本文\n{{aff:c}}", programs)
    first, second = out.split("本文")
    assert 'class="cta-banner"' in first and "https://t.example/banner" in first and "bpx" in first
    # バナーの下にテキスト広告のボタンも添える（画像が出ない環境でも押せるように）
    assert 'class="cta-button"' in first and 'href="https://t.example/text"' in first and "無料で相談する" in first
    assert 'class="cta-button"' in second and "https://t.example/text" in second and "cta-banner" not in second
    # テキスト広告があるので文中リンクはテキスト広告のURLになる
    assert 'href="https://t.example/text"' in expand_shortcodes("{{aff:c|相談する}}", programs)


def test_banner_only_program_is_not_repeated_in_the_middle():
    programs = {"s": {"id": "s", "name": "サーバー", "url": "https://t.example/b", "pixel": "",
                      "banner": "https://img.example/s.png", "banner_width": 300, "banner_height": 250, "cta": "見る"}}
    out = expand_shortcodes("{{aff:s}}A{{aff:s}}B{{aff:s}}C{{aff:s}}", programs)
    assert out.count('class="cta-banner"') == 2
    assert out.index("A") < out.index("B") < out.index("C")
    assert expand_shortcodes("{{aff:s}}A{{aff:s}}", programs).count('class="cta-banner"') == 2
