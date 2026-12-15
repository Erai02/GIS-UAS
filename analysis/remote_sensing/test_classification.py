"""Automated tests for Feature Stack, Spatial Split, RF, SVM, Raster Prediction, PostGIS, QGIS, and Tahap 10 Prep."""
import json
import sys
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import rasterio

RS_DIR = Path(__file__).resolve().parent
ROOT = RS_DIR.parents[1]
sys.path.insert(0, str(RS_DIR))
sys.path.insert(0, str(ROOT / 'database'))

import evaluation as ev
from import_public import connect


class TestClassificationPipeline(unittest.TestCase):
    def test_feature_stack_integrity(self):
        m = json.loads((ROOT / 'data/processed/feature-stack/feature_stack_w5_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(m['crs'], 'EPSG:32749')
        self.assertEqual(m['resolution_m'], 10.0)
        self.assertEqual(m['lost_pixels_in_klojen'], 0)
        self.assertEqual(m['constant_features'], [])
        self.assertGreaterEqual(len(m['feature_names']), 14)

    def test_spatial_split_and_zero_leakage(self):
        m = json.loads((ROOT / 'data/processed/training/dataset_split_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(m['spatial_leakage_audit']['survey_points_used_for_training'], 0)
        self.assertGreaterEqual(m['spatial_leakage_audit']['min_distance_to_any_survey_point_m'], 60.0)
        self.assertTrue(m['spatial_leakage_audit']['blocks_disjoint_across_folds'])

        df = pd.read_csv(ROOT / m['csv_path'], encoding='utf-8-sig')
        self.assertEqual(set(df['class_code'].unique()), {1, 2, 3})
        for f1 in range(m['n_folds']):
            b1 = set(df.loc[df['cv_fold'] == f1, 'spatial_block'])
            for f2 in range(f1 + 1, m['n_folds']):
                b2 = set(df.loc[df['cv_fold'] == f2, 'spatial_block'])
                self.assertTrue(b1.isdisjoint(b2))

    def test_models_loadable_and_reproducible(self):
        rf_meta = json.loads((ROOT / 'models/random-forest/rf_metadata.json').read_text(encoding='utf-8'))
        svm_meta = json.loads((ROOT / 'models/svm/svm_metadata.json').read_text(encoding='utf-8'))
        rf = joblib.load(ROOT / rf_meta['model_path'])
        svm = joblib.load(ROOT / svm_meta['model_path'])

        df = pd.read_csv(ROOT / 'data/processed/training/training_samples.csv', encoding='utf-8-sig')
        X = df[rf_meta['feature_names']].iloc[:25].to_numpy(dtype=np.float32)
        p1_rf = rf.predict(X)
        p2_rf = rf.predict(X)
        p1_svm = svm.predict(X)
        p2_svm = svm.predict(X)
        self.assertTrue(np.array_equal(p1_rf, p2_rf))
        self.assertTrue(np.array_equal(p1_svm, p2_svm))
        self.assertIn('scaler', svm.named_steps)

    def test_landcover_rasters_aligned_and_masked(self):
        cand = json.loads((ROOT / 'data/processed/landcover/candidate_model_manifest.json').read_text(encoding='utf-8'))
        with rasterio.open(ROOT / 'data/processed/sentinel/klojen_mask_10m.tif') as mds:
            klojen = mds.read(1) == 1
            ref_tf = mds.transform
            ref_crs = mds.crs

        for key in ('random_forest', 'svm', 'candidate_c4'):
            p = ROOT / cand['rasters'][key]['path']
            with rasterio.open(p) as ds:
                self.assertEqual(ds.crs, ref_crs)
                self.assertEqual(ds.transform, ref_tf)
                self.assertEqual(ds.nodata, 0)
                arr = ds.read(1)
                # Outside Klojen MUST be strictly NoData (0)
                self.assertTrue(np.all(arr[~klojen] == 0))
                # Inside Klojen valid classes must be in {1, 2, 3}
                self.assertTrue(set(np.unique(arr[klojen])).issubset({1, 2, 3}))

    def test_tahap10_accuracy_and_mcnemar_edge_cases(self):
        # Class 3 has 0 actual samples -> PA must be None, NOT 0.0!
        y_true = [1, 1, 1, 1, 2, 2]
        pred_a = [1, 1, 1, 2, 2, 2]
        pred_b = [1, 1, 2, 2, 1, 2]
        m = ev.compute_accuracy_metrics(y_true, pred_a, labels=[1, 2, 3])
        self.assertAlmostEqual(m['overall_accuracy'], 5 / 6, places=4)
        self.assertIsNone(m['per_class']['3']['producers_accuracy'])
        self.assertIsNone(m['per_class']['3']['users_accuracy'])
        self.assertEqual(m['per_class']['3']['producers_accuracy_status'], 'tidak_dapat_diestimasi_sampel_aktual_nol')

        mc = ev.compute_mcnemar_test(y_true, pred_a, pred_b)
        self.assertEqual(mc['table_2x2']['only_a_correct_n10'], 2)
        self.assertEqual(mc['table_2x2']['only_b_correct_n01'], 0)
        self.assertEqual(mc['recommended_method'], 'exact_binomial')
        self.assertAlmostEqual(mc['exact_binomial_p'], 0.5, places=6)

    def test_postgis_tutupan_lahan_and_qgis_qa(self):
        with connect() as conn, conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('''
                SELECT count(*),
                       count(*) FILTER (WHERE NOT ST_IsValid(geom)),
                       count(*) FILTER (WHERE ST_IsEmpty(geom)),
                       min(ST_SRID(geom)), max(ST_SRID(geom))
                FROM gis.tutupan_lahan
            ''')
            n, inv, emp, smin, smax = cur.fetchone()
            self.assertGreater(n, 0)
            self.assertEqual(inv, 0)
            self.assertEqual(emp, 0)
            self.assertEqual((smin, smax), (32749, 32749))

        qa_qgis = json.loads((ROOT / 'data/processed/landcover/qa-qgis-tahap5.json').read_text(encoding='utf-8'))
        self.assertTrue(qa_qgis['all_valid_after_reopen'])
        self.assertTrue(qa_qgis['no_embedded_db_password'])
        self.assertEqual(qa_qgis['groups'], 17)
        self.assertEqual(qa_qgis['epsg'], 32749)


if __name__ == '__main__':
    unittest.main()
