"""Pengujian otomatis Tahap 13 & 14 (4 PDF/PNG A3, parameter NIM, WP 3 sel literal/alternatif, AHP 3×3, sensitivitas, Queen/KNN)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for sub in ('analysis/weighting', 'analysis/criteria', 'analysis/spatial_statistics', 'analysis/individual'):
    sys.path.insert(0, str(ROOT / sub))

from personal import personal_parameters  # noqa: E402
from grid import extract_manual_three_cells, load_canonical_grid  # noqa: E402
from weights import build_grid_contiguity, build_knn_weights  # noqa: E402
from moran_global import compute_global_moran  # noqa: E402
from manual_worksheets import compute_ahp_3x3_manual_worksheet  # noqa: E402
from run_experiment import compute_input_fingerprints, merge_all_members_summary, save_members_config  # noqa: E402


class TestTahap13And14(unittest.TestCase):
    def test_four_a3_maps_pdf_and_png_exist_and_nonempty(self):
        final_dir = ROOT / 'maps/final'
        for stem in (
            '01-peta-kesesuaian-A3',
            '02-peta-sensitivitas-A3',
            '03-peta-LISA-A3',
            '04-peta-tutupan-lahan-A3',
        ):
            pdf = final_dir / f'{stem}.pdf'
            png = final_dir / f'{stem}.png'
            self.assertTrue(pdf.is_file() and pdf.stat().st_size > 100_000, f'Missing/small PDF: {pdf}')
            self.assertTrue(png.is_file() and png.stat().st_size > 100_000, f'Missing/small PNG: {png}')
        self.assertTrue((ROOT / 'maps/klojen-peta-final.qgz').is_file())

    def test_nim_parameters_erai_0088_and_odd_d4_knn(self):
        p = personal_parameters('0088')
        self.assertEqual((p['d1'], p['d2'], p['d3'], p['d4'], p['K']), (0, 0, 8, 8, 88))
        self.assertEqual(p['raw_weights'], {'C1': 1, 'C2': 1, 'C3': 9, 'C4': 9, 'C5': 4})
        self.assertAlmostEqual(p['weights_sum'], 1.0, places=12)
        self.assertEqual(p['buffer_m'], 250)
        self.assertEqual(p['raster_resolution_m'], 30)
        self.assertEqual(p['glcm_window_size'], 7)
        self.assertEqual(p['sensitivity_criterion'], 'C4')
        self.assertEqual(p['moran_spatial_weight']['type'], 'Queen contiguity')
        self.assertEqual(p['manual_three_cells_1based'], {'row': 9, 'cols': [9, 10, 11]})

        # Synthetic odd d4 test for KNN rule: d3=5, d4=7 -> k = 4 + (5 mod 3) = 6
        p_odd = personal_parameters('1257')
        self.assertEqual(p_odd['moran_spatial_weight'], {'type': 'KNN', 'k': 6})
        self.assertEqual(p_odd['glcm_window_size'], 5)  # 7 mod 3 = 1 -> 5x5
        self.assertEqual(p_odd['raster_resolution_m'], 30)  # 5 mod 3 = 2 -> 30m

    def test_manual_three_cells_no_silent_shift_on_nodata(self):
        grid = load_canonical_grid()
        lit = extract_manual_three_cells(9, 9, grid=grid, use_valid_bbox_origin=False)
        self.assertEqual(len(lit), 3)
        self.assertEqual([c['raster_row_0based'] for c in lit], [8, 8, 8])
        self.assertEqual([c['raster_col_0based'] for c in lit], [8, 9, 10])
        # Corner (row 9, col 9..11) on irregular Klojen mask is outside boundary -> explicitly reported NoData
        self.assertFalse(lit[0]['in_valid_mask'])
        self.assertIsNotNone(lit[0]['nodata_reason'])

        alt = extract_manual_three_cells(9, 9, grid=grid, use_valid_bbox_origin=True)
        self.assertTrue(all(c['in_valid_mask'] for c in alt))
        self.assertEqual(alt[0]['indexing_policy'], 'alternatif_memerlukan_persetujuan_dosen')

    def test_ahp_3x3_manual_uses_ri_058_and_matches_eigenvector(self):
        with tempfile.TemporaryDirectory() as td:
            res = compute_ahp_3x3_manual_worksheet({'name': 'Uji', 'slug': 'uji'}, Path(td))
            self.assertAlmostEqual(res['RI'], 0.58, places=6)
            self.assertAlmostEqual(sum(res['weights_manual_method'].values()), 1.0, places=5)
            self.assertAlmostEqual(res['CR_manual'], res['eigenvector_verification']['CR'], places=3)

    def test_personal_queen_and_knn_moran_on_small_grid(self):
        rows, cols = np.meshgrid(np.arange(5), np.arange(5), indexing='ij')
        rows, cols = rows.ravel(), cols.ravel()
        pts = np.column_stack([cols * 30.0, rows * 30.0])
        vals = np.where(cols < 2, 0.08, 0.02)

        wq = build_grid_contiguity(rows, cols, mode='queen')
        wk = build_knn_weights(pts, k=4)
        mq = compute_global_moran(vals, wq.w_row, permutations=99, seed=42)
        mk = compute_global_moran(vals, wk.w_row, permutations=99, seed=42)
        self.assertGreater(mq['moran_i'], 0.4)
        self.assertGreater(mk['moran_i'], 0.4)

    def test_members_config_persistence_and_safe_summary_merge(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_p = Path(td) / 'members_config.json'
            data = [
                {'slug': 'erai', 'name': 'Erai Bagusalim', 'nim_confirmed': '0088'},
                {'slug': 'firman', 'name': 'Firman Fadilah Noor', 'nim_confirmed': '1234'},
            ]
            save_members_config(data, cfg_p)
            reloaded = json.loads(cfg_p.read_text(encoding='utf-8'))
            self.assertEqual(reloaded[1]['nim_confirmed'], '1234')

        existing = [
            {'slug': 'erai', 'status': 'BERHASIL', 'v': 1},
            {'slug': 'firman', 'status': 'MENUNGGU_NIM_RESMI'},
            {'slug': 'hafiz', 'status': 'MENUNGGU_NIM_RESMI'},
            {'slug': 'farah', 'status': 'MENUNGGU_NIM_RESMI'},
        ]
        # Updating ONLY one member must NEVER overwrite/drop other members
        merged = merge_all_members_summary(existing, [{'slug': 'firman', 'status': 'BERHASIL', 'v': 2}])
        self.assertEqual(len(merged), 4)
        by_slug = {m['slug']: m for m in merged}
        self.assertEqual(by_slug['erai']['status'], 'BERHASIL')
        self.assertEqual(by_slug['firman']['status'], 'BERHASIL')
        self.assertEqual(by_slug['hafiz']['status'], 'MENUNGGU_NIM_RESMI')
        self.assertEqual(by_slug['farah']['status'], 'MENUNGGU_NIM_RESMI')

        fp = compute_input_fingerprints()
        self.assertIn('reclass_config', fp)
        self.assertNotEqual(fp['group_wp_class'], 'missing')


if __name__ == '__main__':
    unittest.main()
