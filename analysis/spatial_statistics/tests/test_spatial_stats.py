"""Pengujian otomatis Tahap 9 (Matriks bobot spasial, Global Moran's I, LISA, FDR, PCA, Clustering, Agregasi).

Memverifikasi implementasi terhadap pustaka referensi independen (`esda.Moran`, `statsmodels` FDR, `scikit-learn`)
pada matriks dan dataset sintetik kecil yang dapat diverifikasi secara matematis.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import esda
import libpysal
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'analysis/spatial_statistics'))

from weights import (  # noqa: E402
    build_distance_band_weights,
    build_grid_contiguity,
    build_knn_weights,
)
from moran_global import compute_global_moran  # noqa: E402
from lisa import classify_lisa_quadrants, compute_local_moran  # noqa: E402
from multiple_testing import benjamini_hochberg_fdr  # noqa: E402
from pca import run_pca_kelurahan  # noqa: E402
from clustering import evaluate_pc1_clustering  # noqa: E402
from comparison import aggregate_lisa_by_kelurahan  # noqa: E402


class TestSpatialWeights(unittest.TestCase):
    def test_queen_and_rook_with_nodata_hole(self):
        # 3x3 grid with center cell (1,1) missing (NoData) -> 8 valid cells
        coords = [(r, c) for r in range(3) for c in range(3) if not (r == 1 and c == 1)]
        rows = np.array([r for r, _ in coords])
        cols = np.array([c for _, c in coords])

        wq = build_grid_contiguity(rows, cols, mode='queen')
        wr = build_grid_contiguity(rows, cols, mode='rook')

        self.assertEqual(wq.w_binary.shape, (8, 8))
        self.assertTrue(wq.diagnostics['binary_is_symmetric'])
        self.assertTrue(wq.diagnostics['diagonal_all_zero'])
        self.assertEqual(wq.diagnostics['n_islands'], 0)
        self.assertAlmostEqual(wq.diagnostics['row_standardized_max_error'], 0.0, places=12)

        # In 3x3 ring without center: each cell has exactly 2 rook neighbors
        self.assertEqual(wr.diagnostics['min_neighbors'], 2)
        self.assertEqual(wr.diagnostics['max_neighbors'], 2)
        self.assertEqual(wr.diagnostics['n_directed_links'], 16)
        # In Queen without center: corners have 2 neighbors (2 orthog, diag is missing), edges have 4 (2 corners + 2 adj edges)
        self.assertEqual(wq.diagnostics['min_neighbors'], 2)
        self.assertEqual(wq.diagnostics['max_neighbors'], 4)

    def test_island_not_bridged_across_nodata(self):
        # Two cells separated by NoData gap
        rows = np.array([0, 0, 5])
        cols = np.array([0, 1, 5])
        wq = build_grid_contiguity(rows, cols, mode='queen')
        self.assertEqual(wq.diagnostics['n_islands'], 1)
        self.assertEqual(wq.diagnostics['n_connected_components'], 2)
        self.assertAlmostEqual(float(wq.w_row[2].sum()), 0.0)

    def test_knn_and_distance_band(self):
        pts = np.array([[0.0, 0.0], [10.0, 0.0], [20.0, 0.0], [100.0, 0.0], [110.0, 0.0]])
        wk = build_knn_weights(pts, k=2)
        self.assertEqual(wk.diagnostics['min_neighbors'], 2)
        self.assertEqual(wk.diagnostics['max_neighbors'], 2)
        self.assertAlmostEqual(wk.diagnostics['row_standardized_max_error'], 0.0, places=12)

        wd = build_distance_band_weights(pts, threshold_m=15.0)
        self.assertTrue(wd.diagnostics['binary_is_symmetric'])
        self.assertEqual(wd.diagnostics['n_connected_components'], 2)


class TestMoranAndLisa(unittest.TestCase):
    def test_global_moran_matches_esda(self):
        # 5x5 clustered grid: left half high, right half low
        rows, cols = np.meshgrid(np.arange(5), np.arange(5), indexing='ij')
        rows, cols = rows.ravel(), cols.ravel()
        vals = np.where(cols < 2, 10.0, 1.0) + np.linspace(0.0, 0.5, 25)

        wq = build_grid_contiguity(rows, cols, mode='queen')
        ours = compute_global_moran(vals, wq.w_row, permutations=199, seed=42)

        w_lp = libpysal.weights.lat2W(5, 5, rook=False)
        w_lp.transform = 'R'
        ref = esda.Moran(vals, w_lp, permutations=199)

        self.assertAlmostEqual(ours['moran_i'], ref.I, places=10)
        self.assertAlmostEqual(ours['expected_i'], ref.EI, places=10)
        self.assertAlmostEqual(ours['variance_randomization'], ref.VI_rand, places=10)
        self.assertAlmostEqual(ours['z_score_randomization'], ref.z_rand, places=8)
        self.assertGreater(ours['moran_i'], 0.5)
        self.assertTrue(ours['significant_at_alpha'])
        self.assertGreater(ours['p_value_permutation_two_sided'], 0.0)

    def test_lisa_quadrants_and_local_i_sum(self):
        rows, cols = np.meshgrid(np.arange(6), np.arange(6), indexing='ij')
        rows, cols = rows.ravel(), cols.ravel()
        vals = np.where(cols < 3, 10.0, 1.0)
        wq = build_grid_contiguity(rows, cols, mode='queen')
        g = compute_global_moran(vals, wq.w_row, permutations=199, seed=42)
        l = compute_local_moran(vals, wq.w_row, permutations=199, seed=42)

        # Fundamental Anselin identity: mean(I_i) == Global Moran's I for row-standardized W without islands
        self.assertAlmostEqual(float(np.mean(l['_arrays']['local_i'])), g['moran_i'], places=10)

        # Explicit quadrant sign check
        z = np.array([1.0, -1.0, 1.0, -1.0, 2.0])
        lag = np.array([0.5, -0.5, -0.5, 0.5, 1.5])
        sig = np.array([True, True, True, True, False])
        rq, cl = classify_lisa_quadrants(z, lag, sig)
        np.testing.assert_array_equal(rq, [1, 2, 3, 4, 1])
        np.testing.assert_array_equal(cl, [1, 2, 3, 4, 0])

    def test_fdr_matches_statsmodels(self):
        pvals = np.array([0.001, 0.004, 0.02, 0.04, 0.06, 0.25, 0.80, np.nan])
        res = benjamini_hochberg_fdr(pvals, alpha=0.05)
        ref_rej, ref_q, _, _ = multipletests(pvals[:-1], alpha=0.05, method='fdr_bh')
        self.assertEqual(res['m_tested'], 7)
        np.testing.assert_allclose(res['qvalues'][:-1], ref_q, rtol=1e-12, atol=1e-12)
        np.testing.assert_array_equal(res['rejected'][:-1], ref_rej)
        self.assertFalse(res['rejected'][-1])
        self.assertTrue(np.isnan(res['qvalues'][-1]))


class TestPcaClusteringAndAggregation(unittest.TestCase):
    def test_pca_standardization_variance_clustering_and_aggregation(self):
        df = pd.DataFrame({
            'kode_kel': [f'K{i:02d}' for i in range(1, 10)],
            'kelurahan': [f'Kel_{i}' for i in range(1, 10)],
            'mean_c1_dist_m': [120, 110, 100, 70, 65, 60, 40, 35, 30],
            'kepadatan_jiwa_per_km2': [5000, 6000, 6500, 10000, 11000, 11500, 16000, 17500, 19000],
            'mean_c3_dist_m': [30, 28, 25, 18, 17, 16, 11, 10, 9],
            'pct_terbangun': [65, 68, 70, 82, 84, 85, 93, 95, 97],
            'mean_c5_dist_m': [50, 48, 46, 39, 38, 37, 32, 31, 30],
        })
        pca_res = run_pca_kelurahan(df)
        self.assertAlmostEqual(sum(pca_res['explained_variance_ratio']), 1.0, places=10)
        self.assertAlmostEqual(float(np.mean(pca_res['x_std'])), 0.0, places=10)
        # Positive PC1 aligns with higher density/built-up and shorter distances
        self.assertGreater(pca_res['scores_df'].iloc[-1]['PC1'], pca_res['scores_df'].iloc[0]['PC1'])

        cl_res = evaluate_pc1_clustering(pca_res['scores_df'], df, pca_res['selected_indicators'], k_candidates=[2, 3], seed=42)
        self.assertIn(cl_res['selected_k'], (2, 3))
        self.assertEqual(len(cl_res['clustered_df']), 9)

        # Aggregation check
        cells_df = pd.DataFrame({
            'kode_kel': ['K01', 'K01', 'K01', 'K02', 'K02'],
            'kelurahan': ['Kel_1', 'Kel_1', 'Kel_1', 'Kel_2', 'Kel_2'],
            'wp_ahp_V': [0.1, 0.2, 0.3, 0.8, 0.9],
            'wp_ahp_class': ['Rendah', 'Sedang', 'Sedang', 'Tinggi', 'Tinggi'],
        })
        agg = aggregate_lisa_by_kelurahan(
            cells_df,
            cluster_fdr=np.array([2, 2, 0, 1, 1], dtype=np.uint8),
            cluster_raw=np.array([2, 2, 2, 1, 1], dtype=np.uint8),
            local_i=np.array([1.2, 1.1, 0.2, 2.5, 2.8]),
        )
        self.assertEqual(len(agg), 2)
        self.assertAlmostEqual(float(agg.loc[agg['kode_kel'] == 'K02', 'pct_fdr_hh'].iloc[0]), 100.0)
        self.assertAlmostEqual(float(agg.loc[agg['kode_kel'] == 'K01', 'pct_fdr_ll'].iloc[0]), 66.67, places=2)


if __name__ == '__main__':
    unittest.main()
