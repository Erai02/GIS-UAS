"""Offline Stage 4 tests. Actual-output tests emit no private row values."""
import csv
import json
import os
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

import tahap4 as qa


class Regression(unittest.TestCase):
    def test_publish_failure_restores_previous_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stage = out / 'stage'
            stage.mkdir()
            for name in ('stats.json', 'survei-normalized.csv'):
                (out / name).write_bytes(b'previous')
                (stage / name).write_bytes(b'new')
            (stage / 'field-inventory.csv').touch()
            replace = os.replace
            def locked(src, dst):
                if src == stage / 'survei-normalized.csv':
                    raise PermissionError('synthetic lock')
                return replace(src, dst)
            with patch.object(os, 'replace', locked), self.assertRaises(PermissionError):
                qa.publish(stage, out)
            self.assertTrue(all((out / n).read_bytes() == b'previous' for n in ('stats.json', 'survei-normalized.csv')))
            self.assertFalse((out / 'field-inventory.csv').exists())

    def test_nonfinite_coordinates(self):
        for value in ('NaN', '', 'inf', '-inf'):
            self.assertIsNone(qa.number(value))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.articles = 0
        self.scripts = 0

    def handle_starttag(self, tag, attrs):
        self.articles += tag == 'article'
        self.scripts += tag == 'script'
        self.refs.extend(v for k, v in attrs if k in ('src', 'href'))


class ActualOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.norm = qa.readcsv(qa.OUT / 'survei-normalized.csv')
        cls.checks = qa.readcsv(qa.OUT / 'review-checklist.csv')
        cls.stats = json.loads((qa.OUT / 'stats.json').read_bytes())

    def test_integration_contract_and_source_order(self):
        src, = qa.RAW.rglob('*.csv')
        with src.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f, delimiter=self.stats['delimiter']))
        self.assertTrue(list(self.norm[0]) == qa.FIELDS)
        self.assertTrue([r['_uuid'] for r in rows] == [r['uuid'] for r in self.norm] == [r['uuid'] for r in self.checks])
        self.assertEqual(len(rows), self.stats['rows'])
        self.assertEqual(sum(not r['masalah'] for r in self.norm), self.stats['nonblocking_rows'])

    def test_audit_reconciles(self):
        audit = qa.readcsv(qa.OUT / 'corrections-audit.csv')
        issues = Counter((r['source_row'], r['issue']) for r in audit)
        expected = Counter((r['source_row'], v) for r in self.checks for key in ('masalah', 'warnings') for v in r[key].split(';') if v)
        self.assertTrue(issues == expected)
        self.assertTrue(all(r['disposition'] == 'flag_only' and not r['field_change'] for r in audit))
        self.assertTrue(all(r['handwritten_id_date'] == 'manual_pending' for r in self.checks))

    def test_html_links_only_to_linked_originals(self):
        doc = Links()
        doc.feed((qa.OUT / 'photo-review.html').read_text(encoding='utf-8'))
        self.assertEqual(doc.scripts, 0)
        self.assertEqual(doc.articles, len(self.norm))
        self.assertTrue(all(not urlsplit(v).scheme and not urlsplit(v).netloc for v in doc.refs))
        linked = Counter((qa.OUT / unquote(v)).resolve() for v in doc.refs)
        wanted = Counter((qa.ROOT / r['foto']).resolve() for r in self.norm if r['foto'])
        self.assertTrue(linked == wanted + wanted)
        self.assertTrue(all(p.is_file() and p.is_relative_to(qa.RAW) for p in linked))

    def test_inventory_and_checksums(self):
        entries = qa.readcsv(qa.OUT / 'checksums.csv')
        self.assertTrue(all(qa.sha(qa.ROOT / r['path']) == r['sha256'] for r in entries))
        raw = {qa.rel(p) for p in qa.RAW.rglob('*') if p.is_file()}
        self.assertTrue(raw.issubset({r['path'] for r in entries}))
        photos = qa.readcsv(qa.OUT / 'photo-inventory.csv')
        self.assertEqual(sum(int(p['linked_rows']) for p in photos), sum(bool(r['foto']) for r in self.norm))

    def test_gps_denominators(self):
        values = [qa.number(r['akurasi']) for r in self.norm]
        valid = [v for v in values if v is not None and v >= 0]
        self.assertEqual(self.stats['accuracy_m']['n'], len(valid))
        self.assertEqual(self.stats['accuracy_m']['over_10m'], sum(v > 10 for v in valid))
        self.assertAlmostEqual(self.stats['accuracy_m']['mean'], sum(valid) / len(valid))
        self.assertEqual(sum(self.stats['spatial'].values()), len(self.norm))


if __name__ == '__main__':
    unittest.main()
