"""Automated tests for Tahap 8 Weighted Product, 3-class classification, 10x sensitivity, PostGIS & QGIS."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import rasterio

WP_MOD_DIR = Path(__file__).resolve().parent
ROOT = WP_MOD_DIR.parents[1]
sys.path.insert(0, str(WP_MOD_DIR))
sys.path.insert(0, str(ROOT / 'database'))

import calculate as wp_calc
import classification as wp_cls
import sensitivity as wp_sens
from import_public import connect


class TestTahap8WeightedProduct(unittest.TestCase):
    def test_wp_small_matrix_exact_and_edge_cases(self):
        X = np.array([
            [5.0, 4.0, 5.0, 4.0, 5.0],
            [2.0, 2.0, 3.0, 1.0, 2.0],
            [3.0, 3.0, 3.0, 3.0, 3.0],
        ], dtype=np.float64)
        w = [0.2, 0.1, 0.3, 0.2, 0.2]
        S, V, diff = wp_calc.compute_wp_vectors(X, w)
        self.assertLess(diff, 1e-14)
        self.assertAlmostEqual(float(V.sum()), 1.0, places=14)
        # All scores equal to 3 -> S must equal 3.0 exactly
        self.assertAlmostEqual(float(S[2]), 3.0, places=12)
        # Changing one score upward strictly increases S
        X2 = X.copy()
        X2[1, 0] = 4.0
        S2, _, _ = wp_calc.compute_wp_vectors(X2, w)
        self.assertGreater(S2[1], S[1])

        # Zero weight on a criterion is valid (ignores that criterion)
        S_zw, V_zw, _ = wp_calc.compute_wp_vectors(X, [0.0, 0.25, 0.25, 0.25, 0.25])
        self.assertAlmostEqual(float(V_zw.sum()), 1.0, places=14)

        # Zero or negative score in X must raise ValueError
        with self.assertRaises(ValueError):
            wp_calc.compute_wp_vectors(np.array([[0.0, 3.0], [2.0, 3.0]]), [0.5, 0.5])

    def test_sensitivity_weight_normalization_and_personal_range(self):
        w = [0.20, 0.15, 0.30, 0.20, 0.15]
        for delta in (-30, -20, -10, 0, 10, 20, 30):
            w_pre, w_post = wp_sens.adjust_and_normalize_weights(w, 2, delta)
            self.assertAlmostEqual(float(w_post.sum()), 1.0, places=14)
            self.assertAlmostEqual(float(w_pre[2]), w[2] * (1.0 + delta / 100.0), places=14)
            if delta == 0:
                self.assertTrue(np.allclose(w_post, w))

    def test_actual_wp_rasters_and_sum_V(self):
        calc = json.loads((ROOT / 'data/processed/wp/wp_calculation_manifest.json').read_text(encoding='utf-8'))
        for key in ('ahp', 'entropy'):
            self.assertLess(calc['scenarios'][key]['max_rel_diff_log_vs_direct'], 1e-13)
            self.assertAlmostEqual(calc['scenarios'][key]['V_stats']['sum'], 1.0, places=12)
            with rasterio.open(ROOT / calc['scenarios'][key]['V_raster']) as ds:
                self.assertEqual(ds.crs.to_epsg(), 32749)
                self.assertEqual(ds.res, (10.0, 10.0))

    def test_actual_10_sensitivity_scenarios_and_transition_matrices(self):
        sm = json.loads((ROOT / 'data/processed/wp/sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(sm['scenarios']), 10)
        for sc in sm['scenarios']:
            self.assertEqual(sc['valid_pixels'], 87421)
            tm = np.asarray(sc['transition_matrix_3x3'])
            self.assertEqual(int(tm.sum()), 87421)
            diag = int(np.trace(tm))
            self.assertEqual(87421 - diag, sc['changed_pixels'])
            self.assertAlmostEqual(sum(sc['weights_final_all'].values()), 1.0, places=12)

    def test_postgis_tahap8_and_qgis_tahap8_integrity(self):
        with connect() as conn, conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            for tbl, min_n in [('wp_hasil_ahp', 10), ('wp_hasil_entropy', 10), ('wp_zona_kesesuaian', 11),
                               ('wp_kelurahan_ringkasan', 11), ('wp_kandidat_15_lokasi', 15), ('wp_sensitivitas', 10)]:
                cur.execute(f'SELECT count(*) FROM gis.{tbl}')
                self.assertGreaterEqual(cur.fetchone()[0], min_n, f'Tabel gis.{tbl} kurang')

        qa = json.loads((ROOT / 'data/processed/wp/qa-qgis-tahap8.json').read_text(encoding='utf-8'))
        self.assertTrue(qa['all_valid_after_reopen'])
        self.assertTrue(qa['no_embedded_db_password'])
        self.assertEqual(qa['epsg'], 32749)
        self.assertEqual(qa['new_tahap8_groups'], 9)


if __name__ == '__main__':
    unittest.main()
