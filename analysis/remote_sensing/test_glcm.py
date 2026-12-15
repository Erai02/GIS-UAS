"""Independent unit tests for moving-window GLCM against scikit-image graycomatrix/graycoprops."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import rasterio
from skimage.feature import graycomatrix, graycoprops

RS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(RS_DIR))

import glcm
from preprocessing import NODATA_F32, ROOT


def reference_patch_glcm(patch: np.ndarray, levels: int, angles_rad: list[float]) -> dict[str, float]:
    """Reference computation using scikit-image graycomatrix/graycoprops on a single patch."""
    p = graycomatrix(patch.astype(np.uint8), distances=[1], angles=angles_rad, levels=levels, symmetric=True, normed=True)
    out = {
        'contrast': float(np.mean(graycoprops(p, 'contrast'))),
        'dissimilarity': float(np.mean(graycoprops(p, 'dissimilarity'))),
        'homogeneity': float(np.mean(graycoprops(p, 'homogeneity'))),
        'asm': float(np.mean(graycoprops(p, 'ASM'))),
        'energy': float(np.mean(graycoprops(p, 'energy'))),
        'correlation': float(np.mean(graycoprops(p, 'correlation'))),
    }
    # Independent entropy across angles
    ents = []
    for k in range(p.shape[3]):
        mat = p[:, :, 0, k]
        pos = mat > 0
        ents.append(float(-np.sum(mat[pos] * np.log(mat[pos]))))
    out['glcm_entropy'] = float(np.mean(ents))
    return out


class TestGLCMExactVerification(unittest.TestCase):
    def test_quantization_bounds_and_nodata(self):
        arr = np.array([[0.0, 0.3, 0.6, 0.9, NODATA_F32]], dtype=np.float32)
        q, valid = glcm.quantize_reflectance(arr, levels=16, q_min=0.0, q_max=0.6)
        self.assertEqual(q[0, 0], 0)
        self.assertEqual(q[0, 1], 8)
        self.assertEqual(q[0, 2], 15)
        self.assertEqual(q[0, 3], 15)
        self.assertFalse(valid[0, 4])
        self.assertEqual(q[0, 4], -1)

    def test_exact_match_against_skimage_all_windows(self):
        rng = np.random.default_rng(12345)
        levels = 16
        img = rng.integers(0, levels, size=(11, 12), dtype=np.int32)
        valid = np.ones_like(img, dtype=bool)
        # skimage angles: 0 (E), -pi/4 (NE = 45 deg), pi/2 (S = 90 deg), pi/4 (SE = 135 deg)
        sk_angles = [0.0, -np.pi / 4.0, np.pi / 2.0, np.pi / 4.0]

        for w in (3, 5, 7):
            feats = glcm.compute_glcm_window_features(img, valid, window_size=w, levels=levels, distance=1)
            half = w // 2
            # Verify several interior pixels against skimage
            for r in range(half, img.shape[0] - half):
                for c in range(half, img.shape[1] - half):
                    patch = img[r - half:r + half + 1, c - half:c + half + 1]
                    ref = reference_patch_glcm(patch, levels=levels, angles_rad=sk_angles)
                    for k, ref_val in ref.items():
                        self.assertAlmostEqual(
                            float(feats[k][r, c]),
                            ref_val,
                            places=5,
                            msg=f'Mismatch {k} at w={w}, ({r},{c}): got {feats[k][r,c]} vs {ref_val}',
                        )

    def test_constant_patch_zero_variance_correlation(self):
        img = np.full((7, 7), 5, dtype=np.int32)
        valid = np.ones_like(img, dtype=bool)
        feats = glcm.compute_glcm_window_features(img, valid, window_size=5, levels=16)
        self.assertAlmostEqual(float(feats['contrast'][3, 3]), 0.0, places=6)
        self.assertAlmostEqual(float(feats['homogeneity'][3, 3]), 1.0, places=6)
        self.assertAlmostEqual(float(feats['asm'][3, 3]), 1.0, places=6)
        self.assertAlmostEqual(float(feats['energy'][3, 3]), 1.0, places=6)
        self.assertAlmostEqual(float(feats['correlation'][3, 3]), 1.0, places=6)
        self.assertAlmostEqual(float(feats['glcm_entropy'][3, 3]), 0.0, places=6)

    def test_nodata_handling_and_all_nodata_window(self):
        img = np.full((9, 9), 4, dtype=np.int32)
        valid = np.zeros_like(img, dtype=bool)
        # All invalid -> interior output must be NODATA_F32
        feats = glcm.compute_glcm_window_features(img, valid, window_size=5, levels=16)
        self.assertEqual(float(feats['contrast'][4, 4]), NODATA_F32)
        self.assertEqual(float(feats['correlation'][4, 4]), NODATA_F32)

        # Partial valid: border pixels must be NODATA_F32, valid interior finite
        valid[:] = True
        valid[4, 4] = False
        feats2 = glcm.compute_glcm_window_features(img, valid, window_size=5, levels=16)
        self.assertEqual(float(feats2['contrast'][0, 0]), NODATA_F32)
        self.assertTrue(np.isfinite(float(feats2['contrast'][4, 4])))
        self.assertNotEqual(float(feats2['contrast'][4, 4]), NODATA_F32)

    def test_actual_glcm_outputs_consistent_grid(self):
        m_path = glcm.OUT_ROOT / 'w5/glcm_manifest.json'
        self.assertTrue(m_path.is_file())
        m = json.loads(m_path.read_text(encoding='utf-8'))
        self.assertEqual(m['parameters']['window_size'], 5)
        self.assertEqual(len(m['features']), 7)
        for fname, info in m['features'].items():
            p = ROOT / info['path']
            with rasterio.open(p) as ds:
                self.assertEqual(ds.crs.to_epsg(), 32749)
                self.assertEqual(ds.res, (10.0, 10.0))
                self.assertEqual(info['nodata_pixels_in_klojen'], 0)


if __name__ == '__main__':
    unittest.main()
