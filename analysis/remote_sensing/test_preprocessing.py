"""Unit & integration tests for Tahap 5 Sentinel-2 preprocessing and spectral indices."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import rasterio

RS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(RS_DIR))

import preprocessing as prep
import spectral_indices as si


class TestPreprocessingMath(unittest.TestCase):
    def test_dn_to_reflectance_and_nodata(self):
        dn = np.array([[0, 1000, 3500, 12000]], dtype=np.uint16)
        refl, stats = prep.dn_to_reflectance(dn, nodata_dn=0)
        self.assertEqual(refl[0, 0], prep.NODATA_F32)
        self.assertAlmostEqual(float(refl[0, 1]), 0.0, places=5)
        self.assertAlmostEqual(float(refl[0, 2]), 0.25, places=5)
        self.assertAlmostEqual(float(refl[0, 3]), 1.0, places=5)  # clipped from 1.1
        self.assertEqual(stats['gt1_count'], 1)
        self.assertEqual(stats['neg_count'], 0)

    def test_scl_valid_mask(self):
        scl = np.array([[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]], dtype=np.uint8)
        m = prep.build_scl_valid_mask(scl)
        expected = [False, False, True, False, True, True, True, True, False, False, False, True]
        self.assertEqual(m[0].tolist(), expected)

    def test_normalized_difference_safety(self):
        a = np.array([[0.4, 0.0, prep.NODATA_F32, np.nan, 0.2]], dtype=np.float32)
        b = np.array([[0.1, 0.0, 0.2, 0.2, -0.2]], dtype=np.float32)
        res = si.normalized_difference(a, b, nodata=prep.NODATA_F32)
        self.assertAlmostEqual(float(res[0, 0]), 0.6, places=5)
        self.assertEqual(float(res[0, 1]), prep.NODATA_F32)  # 0/0 safe
        self.assertEqual(float(res[0, 2]), prep.NODATA_F32)  # nodata safe
        self.assertEqual(float(res[0, 3]), prep.NODATA_F32)  # nan safe
        self.assertEqual(float(res[0, 4]), prep.NODATA_F32)  # denom 0 safe


class TestActualSentinelOutputs(unittest.TestCase):
    def test_preprocessing_grid_and_alignment(self):
        m_path = prep.OUT_DIR / 'preprocessing_manifest.json'
        self.assertTrue(m_path.is_file(), 'preprocessing_manifest.json harus tersedia')
        m = json.loads(m_path.read_text(encoding='utf-8'))
        self.assertEqual(m['grid']['crs'], 'EPSG:32749')
        self.assertEqual(m['grid']['resolution_m'], 10.0)
        self.assertGreater(m['grid']['valid_analysis_pixels'], 80000)

        ref_meta = None
        for b in m['available_bands']:
            p = prep.ROOT / m['outputs'][f'{b}_reflectance']['path']
            with rasterio.open(p) as ds:
                self.assertEqual(ds.crs.to_epsg(), 32749)
                self.assertEqual(ds.res, (10.0, 10.0))
                self.assertEqual(ds.nodata, prep.NODATA_F32)
                if ref_meta is None:
                    ref_meta = (ds.shape, ds.transform, ds.bounds)
                else:
                    self.assertEqual((ds.shape, ds.transform, ds.bounds), ref_meta)

    def test_indices_range_and_alignment(self):
        idx_path = si.OUT_DIR / 'indices_manifest.json'
        self.assertTrue(idx_path.is_file())
        im = json.loads(idx_path.read_text(encoding='utf-8'))
        self.assertIn('NDVI', im['indices'])
        self.assertIn('NDWI', im['indices'])
        for name, info in im['indices'].items():
            p = prep.ROOT / info['path']
            with rasterio.open(p) as ds:
                arr = ds.read(1)
                valid = arr != prep.NODATA_F32
                self.assertTrue(np.all(np.isfinite(arr[valid])))
                self.assertGreaterEqual(float(arr[valid].min()), -1.0001)
                self.assertLessEqual(float(arr[valid].max()), 1.0001)


if __name__ == '__main__':
    unittest.main()
