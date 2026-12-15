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
            self.assertEqual(db_res['import_stats']['inserted'], 15)
            self.assertEqual(db_res['import_stats']['summary_computed_from'], 'ALL_VALID_DB_ROWS')

    def test_incremental_multifile_import_conflict_and_unable_to_rate(self):
        # Uji langsung pada DB lalu bersihkan kembali (isolated test records UJI_REG_*)
        sys.path.insert(0, str(ROOT / 'database'))
        from import_public import connect

        rec_a = [{
            'kode_narasumber': 'UJI_REG_N1',
            'peran_narasumber': 'Pengemudi Ojol',
            'tingkat_pengenalan': 'Mengenal langsung di lapangan',
            'kode_lokasi': 'KND_01',
            'skor_kemudahan_temu': 4, 'skor_aksesibilitas': 4, 'skor_ruang_berhenti': 4,
            'skor_minim_gangguan': 4, 'skor_kesesuaian_total': 4,
            'keputusan': 'Layak', 'catatan': 'Baik', 'tanggal_penilaian': '2026-12-15',
            'sumber_impor': 'uji_a.csv',
        }]
        rec_b = [
            {
                'kode_narasumber': 'UJI_REG_N2',
                'peran_narasumber': 'Pengguna Rutin',
                'tingkat_pengenalan': 'Hanya melihat peta/Street View',
                'kode_lokasi': 'KND_01',
                'skor_kemudahan_temu': 3, 'skor_aksesibilitas': 3, 'skor_ruang_berhenti': 3,
                'skor_minim_gangguan': 3, 'skor_kesesuaian_total': 3,
                'keputusan': 'Tidak Layak', 'catatan': 'Padat', 'tanggal_penilaian': '2026-12-15',
                'sumber_impor': 'uji_b.csv',
            },
            {
                'kode_narasumber': 'UJI_REG_N2',
                'peran_narasumber': 'Pengguna Rutin',
                'tingkat_pengenalan': 'Hanya melihat peta/Street View',
                'kode_lokasi': 'KND_02',
                'skor_kemudahan_temu': None, 'skor_aksesibilitas': None, 'skor_ruang_berhenti': None,
                'skor_minim_gangguan': None, 'skor_kesesuaian_total': None,
                'keputusan': 'Tidak Dapat Menilai', 'catatan': 'Kurang informasi', 'tanggal_penilaian': '2026-12-15',
                'sumber_impor': 'uji_b.csv',
            },
        ]
        try:
            # 1) Import file A
            res_a = apply_validation_to_db(rec_a, dry_run=False)
            self.assertEqual(res_a['import_stats']['inserted'], 1)
            # 2) Re-import identical file A -> idempotent skip
            res_dup = apply_validation_to_db(rec_a, dry_run=False)
            self.assertEqual(res_dup['import_stats']['skipped_identical_duplicates'], 1)
            self.assertEqual(res_dup['import_stats']['inserted'], 0)
            # 3) Import file B -> summary MUST aggregate BOTH N1 + N2 (n=2 on KND_01 -> 50% agree, not 0%!)
            res_b = apply_validation_to_db(rec_b, dry_run=False)
            self.assertEqual(res_b['n_narasumber'], 2)
            k1 = next(x for x in res_b['per_location'] if x['kode_lokasi'] == 'KND_01')
            k2 = next(x for x in res_b['per_location'] if x['kode_lokasi'] == 'KND_02')
            k3 = next(x for x in res_b['per_location'] if x['kode_lokasi'] == 'KND_03')
            self.assertEqual(k1['jumlah_narasumber'], 2)
            self.assertEqual(k1['persen_setuju_layak'], 50.0)
            self.assertEqual(k2['jumlah_narasumber'], 0)
            self.assertEqual(k2['jumlah_tidak_dapat_menilai'], 1)
            self.assertEqual(k2['status_validasi_aktual'], 'kandidat_awal_menunggu_penilaian_narasumber_tahap12')
            self.assertEqual(k3['status_validasi_aktual'], 'kandidat_awal_menunggu_penilaian_narasumber_tahap12')
            # 4) Conflicting update without allow_update MUST fail
            rec_conflict = [dict(rec_a[0], keputusan='Tidak Layak')]
            with self.assertRaises(ValueError):
                apply_validation_to_db(rec_conflict, dry_run=False, allow_update=False)
            # 5) Conflicting update WITH allow_update succeeds and logs audit
            res_upd = apply_validation_to_db(rec_conflict, dry_run=False, allow_update=True)
            self.assertEqual(res_upd['import_stats']['updated'], 1)
        finally:
            # Clean up isolated synthetic test records & restore waiting state
            with connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM gis.validasi_narasumber_15_lokasi WHERE kode_narasumber LIKE 'UJI_REG_%'")
                    cur.execute("DELETE FROM gis.validasi_narasumber_audit WHERE kode_narasumber LIKE 'UJI_REG_%'")
                    cur.execute("DELETE FROM gis.validasi_narasumber_ringkasan")
                    cur.execute("DELETE FROM gis.validasi_narasumber_publik")
                    cur.execute("UPDATE gis.wp_kandidat_15_lokasi SET status_validasi = 'kandidat_awal_menunggu_penilaian_narasumber_tahap12'")
                conn.commit()


if __name__ == '__main__':
    unittest.main()
