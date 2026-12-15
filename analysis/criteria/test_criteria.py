"""Automated tests for Tahap 6 canonical grid, C1-C5 rasters, reclassification & Spearman correlation."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import rasterio

CRIT_DIR = Path(__file__).resolve().parent
ROOT = CRIT_DIR.parents[1]
sys.path.insert(0, str(CRIT_DIR))

import c1_activity as c1
import grid as gmod


class TestTahap6Criteria(unittest.TestCase):
    def test_apply_range_rules_boundaries(self):
        rules = [
            {'score': 5, 'min_inclusive': 0.0, 'max_exclusive': 40.0},
            {'score': 3, 'min_inclusive': 40.0, 'max_exclusive': 100.0},
            {'score': 1, 'min_inclusive': 100.0, 'max_exclusive': None},
        ]
        vals = np.array([[0.0, 39.9, 40.0, 99.9, 100.0, 500.0, -9999.0]], dtype=np.float32)
        mask = np.array([[True, True, True, True, True, True, False]])
        out = c1.apply_range_rules(vals, mask, rules)
        self.assertEqual(out[0].tolist(), [5, 5, 3, 3, 1, 1, 0])

    def test_deduplicate_pois(self):
        rows = [
            ('n1', 'mal', 'Mal A', 680000.0, 9118000.0, 0),
            ('n2', 'mal', 'mal a ', 680010.0, 9118005.0, 1),  # same name+cat within 25m -> dedup
            ('n3', 'mal', 'Mal B', 680010.0, 9118005.0, 0),  # different name -> keep
            ('n4', 'mal', 'Mal C', 680000.0, 9118000.0, 0),  # exact duplicate coord -> dedup
        ]
        kept, rem = c1.deduplicate_pois(rows, radius_m=25.0)
        self.assertEqual(len(kept), 2)
        self.assertEqual(rem, 2)

    def test_canonical_grid_and_all_five_rasters_aligned(self):
        grid = gmod.load_canonical_grid()
        self.assertEqual(grid.epsg, 32749)
        self.assertEqual(grid.resolution_m, 10.0)
        self.assertEqual(grid.valid_count, 87421)

        m = json.loads((ROOT / 'data/processed/criteria/criteria_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(m['criteria_order'], ['C1', 'C2', 'C3', 'C4', 'C5'])
        for code in ('C1', 'C2', 'C3', 'C4', 'C5'):
            with rasterio.open(ROOT / m['criteria'][code]['score_raster']) as ds:
                self.assertEqual(ds.crs, grid.crs)
                self.assertEqual(ds.transform, grid.transform)
                self.assertEqual(ds.shape, (grid.height, grid.width))
                self.assertEqual(ds.nodata, 0)
                arr = ds.read(1)
                self.assertTrue(np.all(arr[~grid.mask] == 0))
                v = arr[grid.mask]
                self.assertTrue(np.all((v >= 1) & (v <= 5)))

    def test_manual_three_cells_indexing(self):
        grid = gmod.load_canonical_grid()
        cells = gmod.extract_manual_three_cells(4, 4, grid=grid, use_valid_bbox_origin=True)
        self.assertEqual(len(cells), 3)
        self.assertEqual([c['manual_col_1based'] for c in cells], [4, 5, 6])
        self.assertEqual(cells[1]['raster_col_0based'] - cells[0]['raster_col_0based'], 1)


if __name__ == '__main__':
    unittest.main()
