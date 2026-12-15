"""Automated unit tests for Tahap 7 AHP verification, Shannon Entropy, and NIM personalization."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

W_DIR = Path(__file__).resolve().parent
ROOT = W_DIR.parents[1]
sys.path.insert(0, str(W_DIR))

import ahp
import entropy
import personal


class TestTahap7Weighting(unittest.TestCase):
    def test_ahp_group_precision_and_cr(self):
        res = ahp.load_group_ahp()
        self.assertEqual(res['criteria_order'], ['C1', 'C2', 'C3', 'C4', 'C5'])
        self.assertAlmostEqual(res['weights_sum'], 1.0, places=12)
        self.assertTrue(res['group_passes_cr_0_1'])
        self.assertLess(res['cr'], 0.1)
        # All 4 individual matrices honestly fail CR < 0.1
        self.assertTrue(all(not m['passes'] for m in res['individual_models'].values()))

    def test_shannon_entropy_math_and_constant_criterion(self):
        # Known small matrix with one constant column (col 2 -> diversification 0 -> weight 0)
        X = np.array([
            [1.0, 5.0, 3.0],
            [5.0, 1.0, 3.0],
            [1.0, 5.0, 3.0],
            [5.0, 1.0, 3.0],
        ], dtype=np.float64)
        res = entropy.compute_shannon_entropy_weights(X, ['A', 'B', 'C'])
        self.assertAlmostEqual(res['weights']['C'], 0.0, places=12)
        self.assertAlmostEqual(res['weights']['A'], 0.5, places=12)
        self.assertAlmostEqual(res['weights']['B'], 0.5, places=12)
        self.assertAlmostEqual(res['weights_sum'], 1.0, places=12)
        self.assertEqual(res['constant_criteria'], ['C'])

        # All-constant matrix must raise ValueError (never inject fake epsilon)
        with self.assertRaises(ValueError):
            entropy.compute_shannon_entropy_weights(np.ones((4, 3)), ['A', 'B', 'C'])

    def test_shannon_entropy_zero_convention(self):
        # 0 * ln(0) = 0 handled cleanly without NaN
        X = np.array([[0.0, 1.0], [2.0, 1.0], [4.0, 2.0]], dtype=np.float64)
        res = entropy.compute_shannon_entropy_weights(X, ['A', 'B'])
        self.assertTrue(np.isfinite(res['weights_sum']))
        self.assertAlmostEqual(res['weights_sum'], 1.0, places=12)

    def test_nim_personal_pdf_worked_example(self):
        # Exact worked example from gis_smt7 salinan.pdf p. 2–3: NIM 230605110123
        p = personal.personal_parameters('230605110123')
        self.assertEqual((p['d1'], p['d2'], p['d3'], p['d4'], p['K']), (0, 1, 2, 3, 23))
        self.assertEqual(p['raw_weights_list'], [1, 2, 3, 4, 4])
        self.assertAlmostEqual(p['weights_sum'], 1.0, places=12)
        self.assertEqual(p['buffer_m'], 250)
        self.assertEqual(p['raster_resolution_m'], 30)
        self.assertEqual(p['glcm_window_size'], 3)
        self.assertEqual(p['sensitivity_criterion'], 'C4')
        self.assertEqual(p['moran_spatial_weight'], {'type': 'KNN', 'k': 6})
        self.assertEqual(p['manual_three_cells_1based'], {'row': 4, 'cols': [4, 5, 6]})

        # Even d4 -> Queen contiguity
        p_even = personal.personal_parameters('240605110088')
        self.assertEqual(p_even['moran_spatial_weight'], {'type': 'Queen contiguity', 'k': None})

    def test_actual_weights_summary_manifest(self):
        m = json.loads((ROOT / 'data/processed/weights/weights_summary.json').read_text(encoding='utf-8'))
        self.assertAlmostEqual(sum(m['ahp']['weights'].values()), 1.0, places=12)
        self.assertAlmostEqual(sum(m['entropy']['weights'].values()), 1.0, places=12)


if __name__ == '__main__':
    unittest.main()
