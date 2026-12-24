"""check_report.py を合成の HTML で確かめる。

実行: python3 -m pytest scripts/test_check_report.py -q（スキルのディレクトリで）
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_report  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent.parent / "assets" / "templates"


def _codes(report: check_report.Report) -> set[str]:
    return {f.code for f in report.findings}


def _write(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


HEAD = '<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>t</title>'


def test_clean_page_has_no_errors(tmp_path: Path) -> None:
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "a.png").write_bytes(b"\x89PNG")
    page = _write(tmp_path, "index.html", HEAD + '<style>@media print{nav{display:none}}</style></head><body>'
                  '<nav><a role="tab" href="#s" aria-controls="s">結論</a></nav>'
                  '<section id="s" role="tabpanel"><p>結論は 3/5 件。</p>'
                  '<img src="img/a.png" alt="例" width="10" height="10"><a href="#s">先頭</a></section></body></html>')
    report, _ = check_report.check(page)
    assert report.errors == 0, report.findings


def test_broken_reference_and_anchor_are_errors(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body><img src="img/none.png" alt="x">'
                  '<a href="#nowhere">x</a><a href="https://127.0.0.1/">外部</a></body></html>')
    report, _ = check_report.check(page)
    assert {"missing-file", "missing-anchor"} <= _codes(report)
    # 外部リンクは検査しない
    assert not any("127.0.0.1" in f.message for f in report.findings)


def test_tab_without_panel_and_missing_print_css(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body>'
                  '<a role="tab" href="#a" aria-controls="a">A</a><a role="tab" href="#b" aria-controls="b">B</a>'
                  '<section id="a" role="tabpanel"></section></body></html>')
    report, _ = check_report.check(page)
    assert "tab-no-panel" in _codes(report)
    assert "no-print-css" not in _codes(report)  # 印刷を頼まれていなければ求めない
    report, _ = check_report.check(page, print_css=True)
    assert "no-print-css" in _codes(report)


def test_mermaid_without_loader_is_error(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body><pre class="mermaid">flowchart TD\nA-->B</pre></body></html>')
    report, _ = check_report.check(page)
    assert "mermaid-no-loader" in _codes(report)


def test_history_words_in_body_but_not_in_script(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body><p>前回は 3 件でした。表を修正しました。</p>'
                  '<script>// 今回は ここは本文ではない</script></body></html>')
    report, _ = check_report.check(page)
    words = {f.message for f in report.findings if f.code == "history-word"}
    assert any("前回は" in w for w in words)
    assert any("修正しました" in w for w in words)
    assert not any("今回は" in w for w in words)


def test_history_words_for_appended_revisions(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body><p>図2を追記しました。</p>'
                  '<p>前の版の表は誤りでした。</p><p>画像を差し替えた。</p></body></html>')
    report, _ = check_report.check(page)
    words = {f.message for f in report.findings if f.code == "history-word"}
    assert any("追記しました" in w for w in words)
    assert any("前の版" in w for w in words)
    assert any("差し替えた" in w for w in words)


def test_external_stylesheet_is_reported(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '<link rel="stylesheet" href="https://example.com/font.css">'
                  '<link rel="stylesheet" href="local.css"></head><body><p>ok</p></body></html>')
    (tmp_path / "local.css").write_text("p{}", encoding="utf-8")
    report, _ = check_report.check(page)
    msgs = [f.message for f in report.findings if f.code == "external-stylesheet"]
    assert len(msgs) == 1 and "example.com/font.css" in msgs[0]


def test_compare_reports_lost_anchor_tab_and_css(tmp_path: Path) -> None:
    old = _write(tmp_path, "old.html", HEAD + '<style>header{background:#064}</style></head><body>'
                 '<a role="tab" href="#r" aria-controls="r">結果</a><section id="r" role="tabpanel">'
                 '<figure id="fig-1"></figure></section></body></html>')
    new = _write(tmp_path, "new.html", HEAD + '<style>header{background:#222}</style></head><body>'
                 '<a role="tab" href="#res" aria-controls="res">結果</a><section id="res" role="tabpanel">'
                 '</section></body></html>')
    report, doc = check_report.check(new)
    check_report.compare(report, doc, old)
    codes = _codes(report)
    assert {"lost-anchor", "lost-tab", "css-changed"} <= codes
    css = next(f for f in report.findings if f.code == "css-changed")
    assert css.level == "warn"


def test_compare_allows_pure_additions(tmp_path: Path) -> None:
    old = _write(tmp_path, "old.html", HEAD + '<style>h1{color:red}</style></head><body><p id="a">1</p></body></html>')
    new = _write(tmp_path, "new.html", HEAD + '<style>h1{color:red}\n.new{color:blue}</style></head><body>'
                 '<p id="a">1</p><p id="b">2</p></body></html>')
    report, doc = check_report.check(new)
    check_report.compare(report, doc, old)
    assert report.errors == 0
    css = [f for f in report.findings if f.code == "css-changed"]
    assert css and css[0].level == "info"


def test_svg_title_is_not_the_page_title(tmp_path: Path) -> None:
    """図の中の <title>（マウスを乗せた時の説明）を、ページの題に混ぜない。"""
    body = '</head><body><p id="a">1</p>{}</body></html>'
    old = _write(tmp_path, "old.html", HEAD + body.format(""))
    new = _write(tmp_path, "new.html", HEAD + body.format('<svg viewBox="0 0 9 9"><rect width="9" height="9"><title>3/4 回</title></rect></svg>'))
    report, doc = check_report.check(new)
    assert doc.title == "t"
    check_report.compare(report, doc, old)
    assert "title-changed" not in _codes(report)


def test_templates_have_only_placeholder_image_errors() -> None:
    for name in ("tab-report.html", "memo-report.html", "dual-report.html"):
        report, _ = check_report.check(TEMPLATES / name)
        errors = [f for f in report.findings if f.level == "error"]
        assert errors, name
        assert all(f.code == "missing-file" and "〔" in f.message for f in errors), errors
        # どの型も画面で読むもの。印刷用の CSS は、頼まれたときに足す
        assert "no-print-css" not in _codes(report)


def test_fixed_viewport_is_reported(tmp_path: Path) -> None:
    fixed = _write(tmp_path, "fixed.html", HEAD.replace("width=device-width", "width=1600") + "</head><body><p>ok</p></body></html>")
    assert "fixed-viewport" in _codes(check_report.check(fixed)[0])
    fluid = _write(tmp_path, "fluid.html", HEAD + "</head><body><p>ok</p></body></html>")
    assert "fixed-viewport" not in _codes(check_report.check(fluid)[0])


def test_fold_needs_a_summary(tmp_path: Path) -> None:
    page = _write(tmp_path, "index.html", HEAD + '</head><body>'
                  '<details class="more"><summary><b>残りの例（6 組）</b></summary><p>本文</p>'
                  '<details><summary>内側</summary></details></details>'
                  '<details class="more"><p>見出しなし</p></details><details><p>対象外</p></details></body></html>')
    report, _ = check_report.check(page)
    assert report.stats["folds"] == ["残りの例（6 組）", ""]
    assert [f.code for f in report.findings if f.level == "error"] == ["fold-no-summary"]


def test_cli_exit_codes(tmp_path: Path) -> None:
    good = _write(tmp_path, "good.html", HEAD + "</head><body><p>ok</p></body></html>")
    bad = _write(tmp_path, "bad.html", HEAD + '</head><body><a href="#x">x</a></body></html>')
    assert check_report.main([str(good), "--quiet"]) == 0
    assert check_report.main([str(bad), "--json"]) == 1


def test_hidden_work_folder_is_flagged(tmp_path: Path) -> None:
    (tmp_path / ".playwright-cli").mkdir()
    page = _write(tmp_path, "index.html", HEAD + "</head><body><p>ok</p></body></html>")
    report, _ = check_report.check(page)
    assert "hidden-entry" in _codes(report)


def test_compare_merged_tab_keeps_its_id(tmp_path: Path) -> None:
    old = _write(tmp_path, "old.html", HEAD + '<style>@media print{}</style></head><body>'
                 '<a role="tab" id="t-a" href="#a" aria-controls="a">A</a><a role="tab" id="t-b" href="#b" aria-controls="b">B</a>'
                 '<section id="a" role="tabpanel"></section><section id="b" role="tabpanel"></section></body></html>')
    new = _write(tmp_path, "new.html", HEAD + '<style>@media print{}</style></head><body>'
                 '<a role="tab" id="t-a" href="#a" aria-controls="a">A</a>'
                 '<section id="a" role="tabpanel"><h3 id="b">B だった節</h3></section></body></html>')
    report, doc = check_report.check(new)
    check_report.compare(report, doc, old)
    codes = _codes(report)
    assert report.errors == 0, report.findings
    assert {"merged-tab", "lost-tab-element"} <= codes
