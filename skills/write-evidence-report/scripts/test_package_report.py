"""Behavior checks for portable reports using only synthetic fixtures."""
import json
from pathlib import Path
import tempfile
import unittest

from package_report import BundleBuilder, FilesystemResolver, verify_bundle


class PortableReportChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root/'source'
        self.source.mkdir()
        self.entry = self.source/'report.html'
        self.output = self.root/'bundle'

    def builder(self, allow=()):
        return BundleBuilder(self.source, FilesystemResolver(self.source, list(allow)))

    def test_relocated_nested_report_and_readable_attachment(self):
        (self.source/'sub').mkdir()
        (self.source/'asset.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        (self.source/'notes.txt').write_text('Literal fetch( in source text is not a runtime request.')
        (self.source/'sub/detail.html').write_text('<p id="evidence">Evidence</p><img src="../asset.svg">')
        self.entry.write_text('<h1 id="top">Report</h1><a href="sub/detail.html#evidence">Details</a><a href="notes.txt">Notes</a>')
        self.builder().build(self.entry, self.output)
        self.source.rename(self.root/'original-unavailable')
        moved = self.root/'relocated'
        self.output.rename(moved)
        result = verify_bundle(moved)
        self.assertGreater(result['verified_files'], 4)
        main = (moved/'files/report.html').read_text()
        self.assertIn('document-views/', main)
        self.assertNotIn(str(self.source), main)

    def test_missing_asset_rejected_before_output(self):
        self.entry.write_text('<img src="missing.png">')
        with self.assertRaisesRegex(ValueError, 'Missing dependency'):
            self.builder().build(self.entry, self.output)
        self.assertFalse(self.output.exists())

    def test_outside_file_requires_exact_allowlist(self):
        outside = self.root/'calibration.json'
        outside.write_text('{"offset": 1}')
        self.entry.write_text(f'<a href="{outside.as_uri()}">Calibration</a>')
        with self.assertRaisesRegex(ValueError, 'Outside source root'):
            self.builder().build(self.entry, self.output)
        self.builder([outside]).build(self.entry, self.output)
        outside.unlink()
        verify_bundle(self.output)
        self.assertNotIn('file://', (self.output/'files/report.html').read_text())

    def test_runtime_network_rejected_but_citation_preserved(self):
        self.entry.write_text('<script src="https://example.org/script.js"></script>')
        with self.assertRaisesRegex(ValueError, 'External runtime dependency'):
            self.builder().build(self.entry, self.output)
        self.entry.write_text('<a href="https://example.org/paper">Paper</a>')
        self.builder().build(self.entry, self.output)
        self.assertEqual(verify_bundle(self.output)['external_references'], 1)

    def test_missing_anchor_and_dynamic_loading_rejected(self):
        self.entry.write_text('<a href="#missing">Jump</a>')
        with self.assertRaisesRegex(ValueError, 'Missing HTML anchor'):
            self.builder().build(self.entry, self.output)
        self.entry.write_text('<script>fetch("data.json")</script>')
        with self.assertRaisesRegex(ValueError, 'dynamic JavaScript'):
            self.builder().build(self.entry, self.output)

    def test_corrupted_payload_detected(self):
        self.entry.write_text('<h1>Report</h1>')
        self.builder().build(self.entry, self.output)
        (self.output/'files/report.html').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'Hash mismatch'):
            verify_bundle(self.output)

    def test_manifest_path_traversal_rejected(self):
        self.entry.write_text('<h1>Report</h1>')
        self.builder().build(self.entry, self.output)
        path = self.output/'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['files'][0]['path'] = '../source/report.html'
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'Unsafe manifest path'):
            verify_bundle(self.output)


if __name__ == '__main__':
    unittest.main()
