"""Pengujian otomatis Tahap 12 (Validasi instrumen 15 lokasi & pipeline impor dry-run tanpa data palsu di DB)."""
from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'analysis/tahap12'))

from import_validation import (  # noqa: E402
    EXPECTED_CODES,
    apply_validation_to_db,
    parse_csv_validation,
    summarize_validation_records,
)


class TestTahap12ValidationPipeline(unittest.TestCase):
    def test_xlsx_instrument_integrity_and_blank_expert_cells(self):
        xlsx = ROOT / 'data/processed/wp/validasi-15-lokasi-narasumber.xlsx'
        self.assertTrue(xlsx.is_file())
        wb = openpyxl.load_workbook(xlsx, data_only=False)
        self.assertEqual(wb.sheetnames, ['Daftar 15 Lokasi', 'Lembar Penilaian Narasumber', 'Panduan Pengisian', 'Ringkasan Hasil'])
        ws = wb['Lembar Penilaian Narasumber']
        codes = [ws.cell(r, 1).value for r in range(4, 19)]
        self.assertEqual(codes, EXPECTED_CODES)
        # Ensure expert rating cells are genuinely blank (no fabricated answers)
        for r in range(4, 19):
            for c in range(6, 13):
                self.assertIsNone(ws.cell(r, c).value, f'Cell ({r},{c}) harus kosong')

    def test_csv_import_and_transactional_dry_run_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'uji_narasumber.csv'
            with p.open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=[
                    'kode_narasumber', 'peran_narasumber', 'kode_lokasi',
                    'skor_kemudahan_temu', 'skor_aksesibilitas', 'skor_ruang_berhenti',
                    'skor_minim_gangguan', 'skor_kesesuaian_total', 'keputusan', 'catatan', 'tanggal_penilaian',
                ])
                w.writeheader()
                for i, code in enumerate(EXPECTED_CODES):
                    w.writerow({
                        'kode_narasumber': 'UJI_N1',
                        'peran_narasumber': 'Pengemudi Ojol',
                        'kode_lokasi': code,
                        'skor_kemudahan_temu': 4,
                        'skor_aksesibilitas': 4,
                        'skor_ruang_berhenti': 3 if i % 3 == 0 else 4,
                        'skor_minim_gangguan': 4,
                        'skor_kesesuaian_total': 4,
                        'keputusan': 'Layak dengan Catatan' if i % 3 == 0 else 'Layak',
                        'catatan': 'Catatan uji sintetis',
                        'tanggal_penilaian': '2026-12-15',
                    })
            recs = parse_csv_validation(p)
            self.assertEqual(len(recs), 15)
            summ = summarize_validation_records(recs)
            self.assertEqual(summ['n_narasumber'], 1)
            self.assertEqual(summ['overall_agreement_with_wp_high_pct'], 100.0)
            self.assertTrue(summ['completeness_by_narasumber']['UJI_N1']['complete_15'])

            # Transactional dry-run MUST roll back cleanly so real DB stays at 0 rows
            db_res = apply_validation_to_db(recs, dry_run=True)
            self.assertEqual(db_res['db_action'], 'dry_run_rolled_back')


if __name__ == '__main__':
    unittest.main()
