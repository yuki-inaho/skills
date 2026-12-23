"""Bundle static HTML reports and linked files for direct, offline browser viewing."""
from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from urllib.parse import quote, unquote, urlsplit, urlunsplit


def digest(path: Path) -> str:
    h = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


@dataclass(frozen=True)
class Reference:
    url: str
    path: Path | None
    external: bool = False


class ReferenceResolver(ABC):
    @abstractmethod
    def resolve(self, owner: Path, url: str) -> Reference:
        """Resolve only explicitly allowed local files or optional web references."""


class FilesystemResolver(ReferenceResolver):
    def __init__(self, root: Path, allow_files: list[Path]):
        self.root = root.resolve()
        self.allow_files = {p.resolve() for p in allow_files}

    def resolve(self, owner: Path, url: str) -> Reference:
        parts = urlsplit(url)
        if parts.scheme in ('http', 'https') or parts.netloc:
            if parts.hostname in ('localhost', '127.0.0.1', '::1'):
                raise ValueError(f'Local-server dependency: {owner}: {url}')
            return Reference(url, None, True)
        if parts.scheme in ('data', 'mailto', 'tel'):
            return Reference(url, None)
        if parts.scheme not in ('', 'file'):
            raise ValueError(f'Unsupported URL scheme: {owner}: {url}')
        if not parts.path:
            return Reference(url, owner)
        target = (Path(unquote(parts.path)) if parts.scheme == 'file'
                  else owner.parent / unquote(parts.path)).resolve()
        if not target.is_relative_to(self.root) and target not in self.allow_files:
            raise ValueError(f'Outside source root; allow this exact file explicitly: {target}')
        if target.is_dir():
            target = target / 'index.html'
        if not target.is_file():
            raise ValueError(f'Missing dependency: {owner}: {url} -> {target}')
        return Reference(url, target)


class HtmlDocument(HTMLParser):
    """Collect and optionally rewrite ordinary static URL attributes."""
    def __init__(self, transform=None):
        super().__init__(convert_charrefs=False)
        self.transform = transform
        self.references = []
        self.ids = []
        self.unsupported = []
        self.parts = []
        self.embedded_js = []
        self.embedded_css = []
        self.context = None

    def start(self, tag, attrs, suffix):
        attrs = list(attrs)
        values = dict(attrs)
        if tag in ('script', 'style'):
            self.context = tag
        if values.get('style'):
            self.embedded_css.append(values['style'])
        if values.get('id'):
            self.ids.append(values['id'])
        if tag in ('iframe', 'object', 'embed', 'base'):
            self.unsupported.append(tag)
        if tag == 'script' and values.get('type') == 'module':
            self.unsupported.append('module script')
        result = []
        external_link = False
        for key, value in attrs:
            if key in ('srcset', 'data-src', 'data-full') and value:
                self.unsupported.append(key)
            if key in ('src', 'href', 'poster') and value:
                runtime = key != 'href' or tag != 'a'
                self.references.append((value, runtime))
                if self.transform:
                    value, is_external = self.transform(value, runtime)
                    external_link |= is_external and tag == 'a'
            result.append(key if value is None else f'{key}="{escape(value, quote=True)}"')
        if external_link and 'title' not in values:
            result.append('title="外部の参考サイト。閲覧にはネット接続が必要です。"')
        self.parts.append('<' + tag + (' ' if result else '') + ' '.join(result) + suffix)

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs, '>')

    def handle_startendtag(self, tag, attrs):
        self.start(tag, attrs, '/>')

    def handle_endtag(self, tag):
        self.parts.append(f'</{tag}>')
        if tag == self.context:
            self.context = None

    def handle_data(self, data):
        self.parts.append(data)
        if self.context == 'script':
            self.embedded_js.append(data)
        elif self.context == 'style':
            self.embedded_css.append(data)

    def handle_entityref(self, name):
        self.parts.append(f'&{name};')

    def handle_charref(self, name):
        self.parts.append(f'&#{name};')

    def handle_comment(self, data):
        self.parts.append(f'<!--{data}-->')

    def handle_decl(self, decl):
        self.parts.append(f'<!{decl}>')


def read_html(path: Path, transform=None) -> HtmlDocument:
    content = path.read_text(encoding='utf-8')
    parser = HtmlDocument(transform)
    parser.feed(content)
    # This is a narrow supported-format check, not a JavaScript security audit.
    if re.search(r'\bfetch\s*\(|\bXMLHttpRequest\b|\bimport\s*\(', '\n'.join(parser.embedded_js)):
        parser.unsupported.append('dynamic JavaScript resource loading')
    if re.search(r'url\s*\(|@import\s', '\n'.join(parser.embedded_css), re.I):
        parser.unsupported.append('CSS resource dependency')
    if parser.unsupported:
        raise ValueError(f'Unsupported dependency in {path}: {parser.unsupported}')
    if len(parser.ids) != len(set(parser.ids)):
        raise ValueError(f'Duplicate HTML ids in {path}')
    return parser


class BundleBuilder:
    def __init__(self, source_root: Path, resolver: ReferenceResolver):
        self.source_root = source_root.resolve()
        self.resolver = resolver

    def collect(self, entry: Path):
        files, html_docs, external = set(), {}, set()
        queue = deque([entry])
        while queue:
            path = queue.popleft()
            if path in files:
                continue
            files.add(path)
            if path.suffix.lower() in ('.html', '.htm'):
                parser = read_html(path)
                html_docs[path] = parser
                for url, runtime in parser.references:
                    ref = self.resolver.resolve(path, url)
                    if ref.external:
                        if runtime:
                            raise ValueError(f'External runtime dependency: {path}: {url}')
                        external.add(url)
                    elif ref.path is not None:
                        queue.append(ref.path)
            elif path.suffix.lower() in ('.css', '.js'):
                raise ValueError(f'External CSS/JS files need an explicit dependency audit: {path}')
        for path, parser in html_docs.items():
            for url, _ in parser.references:
                ref = self.resolver.resolve(path, url)
                fragment = unquote(urlsplit(url).fragment)
                if fragment and ref.path in html_docs and fragment not in html_docs[ref.path].ids:
                    raise ValueError(f'Missing HTML anchor: {path}: {url}')
        return files, html_docs, external

    def build(self, entry: Path, output: Path):
        if output.exists():
            raise ValueError(f'Output must be new: {output}')
        files, html_docs, external = self.collect(entry)
        mapping = {}
        for path in files:
            if path.is_relative_to(self.source_root):
                mapping[path] = Path('files') / path.relative_to(self.source_root)
            else:
                identity = sha256(str(path).encode()).hexdigest()[:16]
                mapping[path] = Path('extra') / identity / path.name
        viewers = {path: Path('document-views') / (sha256(str(mapping[path]).encode()).hexdigest()[:16]+'.html')
                   for path in files if path.suffix.lower() in ('.md', '.py', '.txt', '.json', '.urdf')
                   and path.stat().st_size < 2_000_000}
        output.mkdir(parents=True)

        def url_for(owner_dest, target, original):
            parts = urlsplit(original)
            relative = quote(os.path.relpath(target, owner_dest.parent), safe='/')
            return urlunsplit(('', '', relative, parts.query, parts.fragment))

        for source in sorted(files):
            destination = output / mapping[source]
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source in html_docs:
                def transform(url, runtime, owner=source):
                    ref = self.resolver.resolve(owner, url)
                    if ref.path is None:
                        return url, ref.external
                    if not urlsplit(url).path:
                        return url, False
                    target = mapping[ref.path] if runtime else viewers.get(ref.path, mapping[ref.path])
                    return url_for(mapping[owner], target, url), False
                parser = read_html(source, transform)
                destination.write_text(''.join(parser.parts), encoding='utf-8')
            else:
                shutil.copy2(source, destination)
        for source, viewer in viewers.items():
            path = output / viewer
            path.parent.mkdir(parents=True, exist_ok=True)
            raw_url = url_for(viewer, mapping[source], '')
            path.write_text('<!doctype html><html lang="ja"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{escape(source.name)}</title><style>body{{max-width:1100px;margin:30px auto;padding:0 20px;font-family:sans-serif;line-height:1.8}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f4;padding:20px}}</style>'
                f'<p><a href="../index.html">レポートへ戻る</a> · <a download href="{raw_url}">元ファイルを保存</a></p>'
                f'<h1>{escape(source.name)}</h1><p>再現情報の参照用資料です。記載された元環境のパスを、表示時に読み込むことはありません。</p>'
                f'<pre>{escape(source.read_text(encoding="utf-8"))}</pre></html>', encoding='utf-8')
        main_url = quote(mapping[entry].as_posix(), safe='/')
        (output/'index.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8">'
            '<title>同梱レポートを開く</title><script>location.replace('
            + json.dumps(main_url) + '+location.search+location.hash);</script>'
            f'<p><a href="{main_url}">{escape(entry.stem)}</a></p></html>', encoding='utf-8')
        (output/'README.txt').write_text(
            '同梱レポートの開き方\n\n1. tar.zstをフォルダごと解凍します。\n'
            '2. この階層のindex.htmlをブラウザへドラッグ＆ドロップします。\n'
            '3. 図はクリックで拡大、補足は見出しをクリック、動画は再生ボタンで確認できます。\n\n'
            'HTML・画像・動画・リンク先のローカル資料を同梱しています。表示用のサーバーやネット接続は不要です。\n'
            '論文・公式サイトへの外部参考リンクを開く場合だけネット接続が必要です。\n'
            '資料中の絶対パスは元環境の出典です。収録データ全体や学習実行環境を同梱したものではありません。\n'
            'manifest.jsonにはファイル一覧・ハッシュ・元資料との対応を記録しています。\n'
            '再パッケージ化・検査用のスクリプトはreproduce/package_report.pyです。\n', encoding='utf-8')
        (output/'reproduce').mkdir()
        shutil.copy2(Path(__file__), output/'reproduce/package_report.py')
        manifest = {
            'schema': 1, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'entry': 'index.html', 'report': mapping[entry].as_posix(),
            'source_entry': str(entry),
            'source_files': [{'source':str(p.relative_to(self.source_root)) if p.is_relative_to(self.source_root) else str(p),
                              'destination':mapping[p].as_posix(), 'source_sha256':digest(p)} for p in sorted(files)],
            'external_references': sorted(external),
            'files': [{'path':p.relative_to(output).as_posix(), 'bytes':p.stat().st_size, 'sha256':digest(p)}
                      for p in sorted(output.rglob('*')) if p.is_file()],
            'scope': 'Reachable static HTML, visible media and explicitly linked local attachments; not a full experiment runtime.',
        }
        (output/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
        return manifest


def verify_bundle(bundle: Path):
    bundle = bundle.resolve()
    manifest = json.loads((bundle/'manifest.json').read_text())
    problems = []
    for item in manifest['files']:
        path = (bundle/item['path']).resolve()
        if not path.is_relative_to(bundle):
            problems.append(f'Unsafe manifest path: {item["path"]}')
        elif not path.is_file() or digest(path) != item['sha256']:
            problems.append(f'Hash mismatch or missing file: {item["path"]}')
    if problems:
        raise ValueError('\n'.join(problems))
    builder = BundleBuilder(bundle, FilesystemResolver(bundle, []))
    builder.collect(bundle/manifest['report'])
    return {'verified_files':len(manifest['files']), 'bytes':sum(x['bytes'] for x in manifest['files']),
            'external_references':len(manifest['external_references'])}


def archive_bundle(output: Path, archive: Path):
    if archive.exists():
        raise ValueError(f'Archive already exists: {archive}')
    archive.parent.mkdir(parents=True, exist_ok=True)
    partial = archive.with_name(archive.name+'.partial')
    if partial.exists():
        raise ValueError(f'Partial archive already exists: {partial}')
    with subprocess.Popen(['zstd', '-T2', '-6', '--no-progress', '-o', str(partial)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            with tarfile.open(fileobj=process.stdin, mode='w|') as tar:
                tar.add(output, arcname=output.name, recursive=True)
            process.stdin.close()
            stderr = process.stderr.read().decode(errors='replace')
            returncode = process.wait()
            if returncode:
                raise RuntimeError(stderr)
        except BaseException:
            process.kill()
            process.wait()
            raise
    partial.rename(archive)
    return {'archive':str(archive), 'bytes':archive.stat().st_size, 'sha256':digest(archive)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--entry', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--allow-file', type=Path, action='append', default=[])
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    try:
        if args.verify:
            result = verify_bundle(args.verify)
        else:
            if not all((args.source_root, args.entry, args.output)):
                parser.error('--source-root, --entry and --output are required')
            root, entry, output = args.source_root.resolve(), args.entry.resolve(), args.output.resolve()
            if not entry.is_relative_to(root):
                parser.error('Entry must be inside source root')
            builder = BundleBuilder(root, FilesystemResolver(root, args.allow_file))
            builder.build(entry, output)
            result = verify_bundle(output)
            if args.archive:
                result.update(archive_bundle(output, args.archive.resolve()))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
