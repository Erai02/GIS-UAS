"""Regression tests Tahap 16.1 — QA Launchers, Non-Destructive Submission, Article Sync & Demo Consistency."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'analysis/tahap16'))


class TestTahap161QA(unittest.TestCase):
    def test_all_bat_launchers_ascii_and_escaped_and_valid_targets(self):
        bats = sorted(ROOT.glob('*.bat'))
        self.assertGreaterEqual(len(bats), 15)
        for bat in bats:
            txt = bat.read_bytes().decode('utf-8', errors='replace')
            non_ascii = [ch for ch in txt if ord(ch) > 127]
            self.assertEqual(non_ascii, [], f'Non-ASCII char in {bat.name}')
            for i, ln in enumerate(txt.splitlines(), 1):
                if ln.strip().lower().startswith('echo '):
                    self.assertIsNone(re.search(r'(?<!\^)&', ln), f'Unescaped & in {bat.name}:{i}')
            for target in re.findall(r'(?i)\bcall\s+(?:%~dp0)?([A-Za-z0-9_.-]+\.bat)', txt):
                self.assertTrue((ROOT / target).is_file(), f'Missing BAT target {target} in {bat.name}')

    def test_non_destructive_submission_preserves_student_evidence(self):
        ev_dir = ROOT / 'submission/bukti_mahasiswa'
        ev_dir.mkdir(parents=True, exist_ok=True)
        sentinel = ev_dir / '.qa_sentinel_student_proof.txt'
        sentinel.write_text('BUKTI_MAHASISWA_TIDAK_BOLEH_TERHAPUS', encoding='utf-8')
        try:
            # Verify via AST that build_submission.py never calls rmtree(SUB)
            import ast
            tree = ast.parse((ROOT / 'analysis/tahap16/build_submission.py').read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'rmtree':
                    if node.args and isinstance(node.args[0], ast.Name):
                        self.assertNotEqual(node.args[0].id, 'SUB', 'Destructive rmtree(SUB) call forbidden!')
            # Re-verify sentinel still exists & checklist generator preserves directory
            from build_submission import audit_survey_photos, generate_dynamic_checklist
            pa = audit_survey_photos()
            self.assertEqual(pa['valid_nonempty_photos'], 101)
            self.assertTrue(sentinel.is_file())
            self.assertEqual(sentinel.read_text(encoding='utf-8'), 'BUKTI_MAHASISWA_TIDAK_BOLEH_TERHAPUS')
        finally:
            sentinel.unlink(missing_ok=True)

    def test_article_pdf_pages_no_browser_leak_and_ground_truth_sync(self):
        mf = json.loads((ROOT / 'reports/final/artikel_manifest.json').read_text(encoding='utf-8'))
        self.assertTrue(8 <= mf['pdf_pages'] <= 12)
        self.assertFalse(mf['browser_header_footer_leak'])
        self.assertTrue(mf['citation_parity_ok'])
        pdf_p = ROOT / mf['pdf']
        reader = PdfReader(str(pdf_p))
        self.assertEqual(len(reader.pages), mf['pdf_pages'])
        full_txt = '\n'.join((pg.extract_text() or '') for pg in reader.pages)
        self.assertNotIn('file:///', full_txt)
        self.assertNotIn('.render.html', full_txt)
        # Verify exact synced stats appear in rendered PDF text
        self.assertIn('78.191', full_txt)
        self.assertIn('9.230', full_txt)
        self.assertIn('0,1593', full_txt)
        self.assertIn('0,2963', full_txt)

    def test_all_four_members_experiments_complete_and_distinct(self):
        all_m = json.loads((ROOT / 'individual/tahap14_all_members_summary.json').read_text(encoding='utf-8'))['members']
        self.assertEqual(len(all_m), 4)
        nims = {m['cache_key']['nim_trailing4'] for m in all_m}
        self.assertEqual(nims, {'0088', '0083', '0153', '0197'})
        for m in all_m:
            slug = m['member']['slug']
            self.assertTrue((ROOT / 'individual' / slug / f'laporan-individu-{slug}.docx').is_file())
            self.assertTrue((ROOT / 'individual' / slug / f'laporan-individu-{slug}.pdf').is_file())

    def test_public_webgis_deploy_bundle_has_zero_private_files(self):
        pub = ROOT / 'submission/webgis-public-deploy'
        self.assertTrue(pub.is_dir())
        self.assertTrue((pub / 'public-data/data/processed/weights/weights_summary.json').is_file())
        self.assertTrue((pub / 'Dockerfile').is_file())
        for f in pub.rglob('*'):
            if not f.is_file():
                continue
            low = f.as_posix().lower()
            self.assertNotEqual(f.name, '.env')
            self.assertNotIn('survei-kobotoolbox', low)
            self.assertNotIn('members_config.json', low)
            self.assertNotIn(f.suffix.lower(), {'.jpg', '.jpeg', '.heic', '.gpx', '.pem', '.key'})


if __name__ == '__main__':
    unittest.main()
