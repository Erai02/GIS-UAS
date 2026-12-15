"""Pengujian otomatis Tahap 10 (Confusion Matrix, OA, Cohen's Kappa, Weighted Kappa, PA/UA, McNemar, edge cases)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'analysis/remote_sensing'))
sys.path.insert(0, str(ROOT / 'analysis/evaluation'))

from evaluation import CLASSES, compute_accuracy_metrics, compute_mcnemar_test  # noqa: E402
from mcnemar import run_mcnemar_comparison  # noqa: E402


class TestEvaluationMetrics(unittest.TestCase):
    def test_confusion_matrix_oa_kappa_pa_ua_and_missing_actual_class(self):
        # Class 3 has 0 actual and 0 predicted samples
        y_true = [1, 1, 1, 1, 2, 2]
        y_pred = [1, 1, 1, 2, 2, 2]
        m = compute_accuracy_metrics(y_true, y_pred, labels=[1, 2, 3])

        self.assertEqual(m['n_observations'], 6)
        self.assertEqual(m['n_dropped_invalid'], 0)
        self.assertEqual(m['confusion_matrix'], [[3, 1, 0], [0, 2, 0], [0, 0, 0]])
        self.assertAlmostEqual(m['overall_accuracy'], 5 / 6, places=4)
        # Expected agreement pe = (4*3 + 2*3)/36 = 18/36 = 0.5 -> kappa = (5/6 - 0.5)/0.5 = 2/3
        self.assertAlmostEqual(m['cohen_kappa'], 2 / 3, places=4)
        self.assertAlmostEqual(m['per_class']['1']['producers_accuracy'], 0.75, places=4)
        self.assertAlmostEqual(m['per_class']['1']['users_accuracy'], 1.0, places=4)
        self.assertIsNone(m['per_class']['3']['producers_accuracy'])
        self.assertEqual(m['per_class']['3']['producers_accuracy_status'], 'tidak_dapat_diestimasi_sampel_aktual_nol')
        self.assertIsNone(m['per_class']['3']['users_accuracy'])

    def test_empty_dataset_returns_none_not_zero_or_one(self):
        m = compute_accuracy_metrics([], [], labels=[1, 2, 3])
        self.assertEqual(m['status'], 'tidak_dapat_diestimasi_dataset_kosong')
        self.assertEqual(m['n_observations'], 0)
        self.assertIsNone(m['overall_accuracy'])
        self.assertIsNone(m['cohen_kappa'])

        mc = compute_mcnemar_test([], [], [], labels=[1, 2, 3])
        self.assertEqual(mc['status'], 'tidak_dapat_diestimasi_dataset_kosong')
        self.assertIsNone(mc['exact_binomial_p'])
        self.assertIsNone(mc['recommended_p'])

    def test_invalid_codes_logged_and_identical_n_between_cm_and_mcnemar(self):
        # Index 2 has invalid prediction code 99 (NoData/invalid), index 3 has invalid y_true 0
        y_true = [1, 2, 1, 0, 1]
        pred_a = [1, 2, 99, 1, 2]
        pred_b = [1, 1, 1, 1, 1]

        cm_a = compute_accuracy_metrics(y_true, pred_a, labels=[1, 2, 3])
        self.assertEqual(cm_a['n_input'], 5)
        self.assertEqual(cm_a['n_observations'], 3)
        self.assertEqual(cm_a['n_dropped_invalid'], 2)
        self.assertEqual([d['index'] for d in cm_a['dropped_records']], [2, 3])

        mc = compute_mcnemar_test(y_true, pred_a, pred_b, labels=[1, 2, 3])
        self.assertEqual(mc['n_observations'], 3)
        self.assertEqual(mc['n_dropped_invalid'], 2)
        self.assertEqual(mc['table_2x2'], {
            'both_correct_n11': 1,
            'only_a_correct_n10': 1,
            'only_b_correct_n01': 1,
            'both_wrong_n00': 0,
        })
        self.assertAlmostEqual(mc['exact_binomial_p'], 1.0, places=6)

    def test_exact_mcnemar_known_pvalue_and_ordinal_weighted_kappa(self):
        # 10 discordant pairs: A wins 9, B wins 1 -> two-sided binomial p = 2 * (1 + 10) / 1024 = 22/1024 = 0.021484375
        y_true = [1] * 12
        pred_a = [1] * 11 + [2]
        pred_b = [1] * 2 + [2] * 9 + [1]
        mc = run_mcnemar_comparison(y_true, pred_a, pred_b, labels=[1, 2, 3], alpha=0.05)
        self.assertEqual(mc['discordant_pairs'], 10)
        self.assertAlmostEqual(mc['exact_binomial_p'], 22 / 1024, places=6)
        self.assertTrue(mc['significant_at_alpha'])
        self.assertEqual(mc['decision'], 'tolak_H0')

        # Ordinal weighted kappa penalizes 2-step error more than 1-step error
        m_close = compute_accuracy_metrics([1, 2, 3, 2], [2, 2, 3, 2], labels=[1, 2, 3], ordinal=True)
        m_far = compute_accuracy_metrics([1, 2, 3, 2], [3, 2, 3, 2], labels=[1, 2, 3], ordinal=True)
        self.assertGreater(m_close['weighted_kappa_quadratic'], m_far['weighted_kappa_quadratic'])

    def test_dev_and_test_separation_audit(self):
        split_m = json.loads((ROOT / 'data/processed/training/dataset_split_manifest.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(split_m['spatial_leakage_audit']['min_distance_to_any_survey_point_m'], 50.0)
        self.assertEqual(split_m['spatial_leakage_audit']['survey_points_used_for_training'], 0)
        self.assertTrue(split_m['spatial_leakage_audit']['blocks_disjoint_across_folds'])


if __name__ == '__main__':
    unittest.main()
