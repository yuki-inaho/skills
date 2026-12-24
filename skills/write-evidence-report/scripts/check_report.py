#!/usr/bin/env python3
"""静的な HTML レポートを、ブラウザを使わずに検査する。

壊れたローカル参照、存在しないアンカー、描画の準備がない Mermaid、
タブと中身の不一致、スマホで読めない画面幅の固定、中身の分からない折りたたみ、
外部のスクリプトと CSS、本文に残った経緯らしい語を拾う。
`--print` を付けると、印刷・PDF でも配るものとして印刷用 CSS の欠けも拾う。
`--compare` を付けると、既存版から消えたアンカーや変わった見た目も示す。
標準ライブラリだけで動く。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

# 本文に残ると「最終状態」ではなく経緯を書いている疑いがある語
HISTORY_WORDS = (
    "前回は",
    "前回の版",
    "今回は",
    "今回の修正",
    "修正しました",
    "変更しました",
    "直しました",
    "追記しました",
    "追記した",
    "更新しました",
    "差し替えました",
    "差し替えた",
    "前の版",
    "改訂履歴",
    "変更履歴",
    "見直しの記録",
    "自己レビュー",
    "v1→v2",
    "旧版では",
)

# 本文として数えない要素
SKIP_TEXT_TAGS = {"script", "style", "template", "noscript"}
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "source", "track", "wbr",
}


@dataclass
class Finding:
    """検査で見つけた1件。"""

    level: str  # error / warn / info
    code: str
    message: str
    line: int | None = None


@dataclass
class Report:
    """1ファイル分の検査結果。"""

    path: str
    findings: list[Finding] = field(default_factory=list)
    stats: dict[str, object] = field(default_factory=dict)

    def add(self, level: str, code: str, message: str, line: int | None = None) -> None:
        self.findings.append(Finding(level, code, message, line))

    @property
    def errors(self) -> int:
        return sum(f.level == "error" for f in self.findings)


class _Collector(HTMLParser):
    """検査に要る要素・属性・本文を1回の走査で集める。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: dict[str, int] = {}
        self.duplicate_ids: list[tuple[str, int]] = []
        self.refs: list[tuple[str, str, str, int]] = []  # (tag, attr, value, line)
        self.tabs: list[dict[str, object]] = []
        self.panels: list[dict[str, object]] = []
        self.images: list[dict[str, object]] = []
        self.mermaid_blocks: list[int] = []
        self.scripts: list[dict[str, object]] = []
        self.styles: list[str] = []
        self.stylesheets: list[tuple[str, int]] = []  # (href, line)
        self.style_attrs: list[str] = []
        self.title = ""
        self.viewport: str | None = None
        self.folds: list[dict[str, object]] = []  # details.more と、その見出しの文字
        self._open_folds: list[dict[str, object] | None] = []
        self.lang = ""
        self.text_runs: list[tuple[str, int]] = []
        self._stack: list[str] = []
        self._in_title = False
        self._title_done = False  # 文書の題は最初の <title> だけ。SVG の中の <title>（図の説明）は題に入れない
        self._in_style = False
        self._in_script: dict[str, object] | None = None
        self._buf: list[str] = []

    def _skip_text(self) -> bool:
        return any(t in SKIP_TEXT_TAGS for t in self._stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        line = self.getpos()[0]
        if tag not in VOID_TAGS:
            self._stack.append(tag)
        if tag == "html":
            self.lang = a.get("lang", "")
        if "id" in a and a["id"]:
            if a["id"] in self.ids:
                self.duplicate_ids.append((a["id"], line))
            self.ids.setdefault(a["id"], line)
        if "style" in a:
            self.style_attrs.append(a["style"])
        for attr in ("src", "href", "poster", "data"):
            if a.get(attr):
                self.refs.append((tag, attr, a[attr], line))
        if a.get("role") == "tab":
            self.tabs.append({"line": line, "controls": a.get("aria-controls", ""),
                              "href": a.get("href", ""), "id": a.get("id", "")})
        if a.get("role") == "tabpanel":
            self.panels.append({"line": line, "id": a.get("id", "")})
        if tag == "img":
            self.images.append({"line": line, "alt": "alt" in a, "src": a.get("src", ""),
                                "size": "width" in a and "height" in a,
                                "lazy": a.get("loading") == "lazy"})
        classes = a.get("class", "").split()
        if "mermaid" in classes and tag in {"pre", "div"}:
            self.mermaid_blocks.append(line)
        if tag == "link" and "stylesheet" in a.get("rel", "").lower().split() and a.get("href"):
            self.stylesheets.append((a["href"], line))
        if tag == "meta" and a.get("name") == "viewport":
            self.viewport = a.get("content", "")
        if tag == "details":
            fold = {"line": line, "summary": ""} if "more" in classes else None
            self._open_folds.append(fold)
            if fold is not None:
                self.folds.append(fold)
        if tag == "title" and not self._title_done:
            self._in_title = True
        if tag == "style":
            self._in_style = True
            self._buf = []
        if tag == "script":
            self._in_script = {"line": line, "src": a.get("src", ""),
                               "type": a.get("type", ""), "body": ""}
            self._buf = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS and self._stack and self._stack[-1] == tag:
            self._stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._in_title:
            self._in_title = False
            self._title_done = True
        if tag == "style" and self._in_style:
            self.styles.append("".join(self._buf))
            self._in_style = False
        if tag == "script" and self._in_script is not None:
            self._in_script["body"] = "".join(self._buf)
            self.scripts.append(self._in_script)
            self._in_script = None
        if tag == "details" and self._open_folds:
            self._open_folds.pop()
        if tag in self._stack:
            while self._stack:
                if self._stack.pop() == tag:
                    break

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._in_style or self._in_script is not None:
            self._buf.append(data)
            return
        if "summary" in self._stack and self._open_folds and self._open_folds[-1] is not None:
            self._open_folds[-1]["summary"] += data.strip()
        if not self._skip_text() and data.strip():
            self.text_runs.append((data, self.getpos()[0]))


def _local_target(value: str) -> tuple[str, str] | None:
    """ローカル参照なら (パス, 断片) を返す。外部・data:・mailto: などは None。"""
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or value.startswith("//"):
        return None
    if value.startswith("javascript:"):
        return None
    return unquote(parts.path), parts.fragment


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def collect(path: Path) -> _Collector:
    """HTML を読み、検査用の情報を集める。"""
    parser = _Collector()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    parser.close()
    return parser


def check(path: Path, print_css: bool = False) -> tuple[Report, _Collector]:
    """1ファイルを検査する。print_css が真なら、印刷・PDF でも配るものとして印刷用 CSS の有無も見る。"""
    report = Report(str(path))
    doc = collect(path)
    base = path.parent

    if not doc.title.strip():
        report.add("warn", "no-title", "<title> が空。ファイル名だけでは版と対象が分からない")
    if doc.viewport is None:
        report.add("warn", "no-viewport", 'meta name="viewport" が無い。スマホで縮小表示になる')
    elif "width=device-width" not in doc.viewport.replace(" ", ""):
        report.add("warn", "fixed-viewport", f'viewport が "{doc.viewport}"。スマホで縮小表示になる。読むのが PC だけなら、そのままでよい')
    for fold in doc.folds:
        if not fold["summary"]:
            report.add("error", "fold-no-summary", "details.more に見出し（summary）の文字が無い。スマホ版で、何が畳まれているか分からない", int(fold["line"]))
    if not doc.lang:
        report.add("info", "no-lang", "<html lang> が無い")

    for ident, line in doc.duplicate_ids:
        report.add("error", "duplicate-id", f'id="{ident}" が重複している', line)

    # ローカル参照とアンカー
    missing_files: set[str] = set()
    for tag, attr, value, line in doc.refs:
        target = _local_target(value)
        if target is None:
            continue
        rel, frag = target
        if rel:
            if rel.startswith("/"):
                report.add("warn", "absolute-path", f"{tag}[{attr}] が絶対パス {value}。配布先で開けない", line)
                continue
            dest = (base / rel).resolve()
            if not dest.exists():
                if rel not in missing_files:
                    report.add("error", "missing-file", f"{tag}[{attr}] の参照先が無い: {rel}", line)
                missing_files.add(rel)
        elif frag and frag not in doc.ids:
            report.add("error", "missing-anchor", f'#{frag} に当たる id が無い（{tag}[{attr}]）', line)

    # 画像
    for img in doc.images:
        if not img["alt"]:
            report.add("warn", "img-no-alt", f"alt が無い画像: {img['src'][:60]}", img["line"])
        if not img["size"]:
            report.add("info", "img-no-size", f"width/height が無い画像（読み込み中に表示がずれる）: {img['src'][:60]}", img["line"])
        if img["lazy"]:
            report.add("info", "img-lazy", "loading=lazy の画像は、全画面の撮影や印刷で空白になることがある", img["line"])

    # タブ
    panel_ids = {p["id"] for p in doc.panels}
    for tab in doc.tabs:
        target = str(tab["controls"] or str(tab["href"]).lstrip("#"))
        if not target:
            report.add("error", "tab-no-target", "role=tab に aria-controls も #href も無い", int(tab["line"]))
        elif target not in panel_ids:
            report.add("error", "tab-no-panel", f'タブの行き先 "{target}" に role=tabpanel が無い', int(tab["line"]))
    tab_targets = {str(t["controls"] or str(t["href"]).lstrip("#")) for t in doc.tabs}
    for panel in doc.panels:
        if panel["id"] not in tab_targets:
            report.add("warn", "panel-no-tab", f'tabpanel "{panel["id"]}" を開くタブが無い', int(panel["line"]))
    if len(doc.tabs) > 6:
        report.add("info", "many-tabs", f"タブが {len(doc.tabs)} 個。読者が使う順で 3〜5 個にまとめられないか見る")

    all_css = "\n".join(doc.styles)
    if print_css and doc.tabs and "@media print" not in all_css:
        report.add("warn", "no-print-css", "印刷・PDF でも配るのに @media print が無い。印刷すると隠れたタブが消える")

    # Mermaid
    script_text = "\n".join(str(s["src"]) + "\n" + str(s["body"]) for s in doc.scripts)
    if doc.mermaid_blocks and "mermaid" not in script_text.lower():
        report.add("error", "mermaid-no-loader", "class=mermaid の図があるのに、mermaid を読み込むスクリプトが無い", doc.mermaid_blocks[0])
    if doc.mermaid_blocks and doc.tabs and ".run(" not in script_text and "mermaid" in script_text.lower():
        report.add("warn", "mermaid-hidden-tab", "隠れたタブの図は寸法が崩れる。タブを開いたときに mermaid.run({nodes}) で描く")

    # 外部依存
    externals = sorted({str(s["src"]) for s in doc.scripts if urlsplit(str(s["src"])).netloc}
                       | set(re.findall(r"import\(['\"](https?://[^'\"]+)", script_text))
                       | set(re.findall(r"from\s+['\"](https?://[^'\"]+)", script_text)))
    for url in externals:
        report.add("info", "external-script", f"外部スクリプト {url}。ネットが無いと動かない部分になる")
    for href, line in doc.stylesheets:
        if urlsplit(href).netloc:
            report.add("info", "external-stylesheet", f"外部の CSS {href}。ネットが無いと書体や見た目が変わる", line)

    # 経緯らしい語
    hits: dict[str, int] = {}
    for text, line in doc.text_runs:
        for word in HISTORY_WORDS:
            if word in text and word not in hits:
                hits[word] = line
    for word, line in hits.items():
        report.add("warn", "history-word", f"本文に「{word}」。経緯でなく最終状態を書いているか見る", line)

    # 配布するフォルダに残った作業用の隠しフォルダ・ファイル
    hidden = sorted(x.name for x in base.iterdir() if x.name.startswith(".") and x.name not in {".", ".."})
    for name in hidden:
        report.add("warn", "hidden-entry", f"レポートのフォルダに隠しファイル・フォルダ {name} がある。配布物に作業の記録を残していないか見る")

    report.stats = {
        "title": doc.title.strip(),
        "tabs": [str(t["controls"] or str(t["href"]).lstrip("#")) for t in doc.tabs],
        "ids": len(doc.ids),
        "images": len(doc.images),
        "mermaid_blocks": len(doc.mermaid_blocks),
        "folds": [str(f["summary"]) for f in doc.folds],
        "external_scripts": externals,
        "css_sha": _sha(all_css),
    }
    return report, doc


def compare(report: Report, new: _Collector, old_path: Path) -> None:
    """既存版から消えたアンカー、変わったタブ名・見た目を report に足す。"""
    old = collect(old_path)
    lost = sorted(set(old.ids) - set(new.ids))
    # タブの部品そのものの id（例: t-summary）は、外からリンクされる場所ではない
    tab_element_ids = {str(t["id"]) for t in old.tabs if t["id"]}
    for ident in lost:
        if ident in tab_element_ids:
            report.add("warn", "lost-tab-element", f'既存版のタブの部品 id="{ident}" が消えた（タブをまとめた場合は想定どおり）')
        else:
            report.add("error", "lost-anchor", f'既存版にあった id="{ident}" が消えた。共有済みのリンクが切れる')
    old_tabs = [str(t["controls"] or str(t["href"]).lstrip("#")) for t in old.tabs]
    new_tabs = [str(t["controls"] or str(t["href"]).lstrip("#")) for t in new.tabs]
    gone_tabs = [t for t in old_tabs if t not in new_tabs]
    for tab in gone_tabs:
        if tab in new.ids:
            report.add("warn", "merged-tab", f"既存版のタブ #{tab} は無くなったが、id は残っている。古いリンクで、移った先が開くか画面で確かめる")
        else:
            report.add("error", "lost-tab", f"既存版のタブ #{tab} が無く、その id も無い。古いリンクが行き場を失う")
    old_css = "\n".join(old.styles)
    new_css = "\n".join(new.styles)
    if old_css != new_css:
        old_rules = set(re.findall(r"[^{}]+\{[^{}]*\}", re.sub(r"\s+", " ", old_css)))
        new_rules = set(re.findall(r"[^{}]+\{[^{}]*\}", re.sub(r"\s+", " ", new_css)))
        removed, added = len(old_rules - new_rules), len(new_rules - old_rules)
        level = "warn" if removed else "info"
        report.add(level, "css-changed",
                   f"<style> が既存版と違う（消えた規則 {removed}、足した規則 {added}）。依頼の範囲か確かめる")
    if old.title.strip() != new.title.strip():
        report.add("warn", "title-changed", f"題が変わった: 「{old.title.strip()}」→「{new.title.strip()}」")
    report.stats["compare"] = {"old": str(old_path), "lost_ids": lost, "old_tabs": old_tabs,
                               "old_css_sha": _sha(old_css)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Static checks for an HTML report: broken local references, missing anchors, Mermaid loader, tabs, external dependencies and history-style wording.")
    ap.add_argument("html", type=Path, nargs="+", help="HTML files to check")
    ap.add_argument("--compare", type=Path, help="existing version of the (single) report; report lost anchors, tabs and CSS changes")
    ap.add_argument("--print", dest="print_css", action="store_true", help="the report is also distributed printed or as PDF; require print CSS for tabbed pages")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    ap.add_argument("--quiet", action="store_true", help="hide info-level findings")
    args = ap.parse_args(argv)
    if args.compare and len(args.html) != 1:
        ap.error("--compare takes exactly one report")

    reports = []
    for path in args.html:
        if not path.is_file():
            ap.error(f"not a file: {path}")
        report, doc = check(path, print_css=args.print_css)
        if args.compare:
            compare(report, doc, args.compare)
        reports.append(report)

    if args.json:
        print(json.dumps([{"path": r.path, "errors": r.errors, "stats": r.stats,
                           "findings": [asdict(f) for f in r.findings]} for r in reports],
                         ensure_ascii=False, indent=2))
    else:
        for r in reports:
            shown = [f for f in r.findings if not (args.quiet and f.level == "info")]
            print(f"== {r.path}  (error {r.errors}, warn {sum(f.level == 'warn' for f in r.findings)})")
            for f in shown:
                where = f":{f.line}" if f.line else ""
                print(f"  {f.level:5} {f.code}{where}  {f.message}")
    return 1 if any(r.errors for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
