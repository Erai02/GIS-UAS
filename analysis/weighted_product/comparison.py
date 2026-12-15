"""Tahap 8 — Perbandingan Spasial WP-AHP vs WP-Entropy."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from scipy.stats import pearsonr, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/criteria'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from calculate import WP_DIR  # noqa: E402
from classification import PIXEL_AREA_M2  # noqa: E402
from grid import NODATA_U8, load_canonical_grid, write_raster  # noqa: E402
from sensitivity import transition_matrix_3x3  # noqa: E402

COMP_DIR = WP_DIR / 'comparison'


def run_wp_comparison() -> dict[str, Any]:
    COMP_DIR.mkdir(parents=True, exist_ok=True)
    grid = load_canonical_grid()
    calc = json.loads((WP_DIR / 'wp_calculation_manifest.json').read_text(encoding='utf-8'))
    cls_m = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    ys, xs = np.where(grid.mask)

    with rasterio.open(ROOT / calc['scenarios']['ahp']['V_raster']) as ds:
        v_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / calc['scenarios']['entropy']['V_raster']) as ds:
        v_ent = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / cls_m['wp_ahp']['raster']) as ds:
        c_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / cls_m['wp_entropy_fixed_threshold']['raster']) as ds:
        c_ent = ds.read(1)[grid.mask]

    n = len(c_ahp)
    same = int(np.sum(c_ahp == c_ent))
    diff = int(n - same)
    up = int(np.sum(c_ent > c_ahp))
    down = int(np.sum(c_ent < c_ahp))

    # Class change raster: 0=NoData, 1=Same, 2=Up in Entropy, 3=Down in Entropy
    chg_1d = np.where(c_ent == c_ahp, 1, np.where(c_ent > c_ahp, 2, 3)).astype(np.uint8)
    chg_2d = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
    chg_2d[ys, xs] = chg_1d
    chg_path = COMP_DIR / 'wp-ahp-entropy-class-change.tif'
    chg_sha = write_raster(chg_path, chg_2d, grid, 'uint8', NODATA_U8, 'WP_AHP_vs_Entropy_1same_2up_3down')

    r_p, _ = pearsonr(v_ahp, v_ent)
    r_s, _ = spearmanr(v_ahp, v_ent)
    dv = v_ent - v_ahp

    area_delta = {}
    for k in ('1', '2', '3'):
        a_ahp = cls_m['wp_ahp']['stats'][k]['area_ha']
        a_ent = cls_m['wp_entropy_fixed_threshold']['stats'][k]['area_ha']
        area_delta[k] = {
            'ahp_ha': a_ahp,
            'entropy_ha': a_ent,
            'delta_ha': round(a_ent - a_ahp, 4),
        }

    result = {
        'stage': 'tahap8_wp_ahp_vs_entropy_comparison',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'valid_pixels': n,
        'same_class_pixels': same,
        'different_class_pixels': diff,
        'same_class_pct': round(same / n * 100.0, 2),
        'changed_class_pct': round(diff / n * 100.0, 2),
        'upgraded_in_entropy_pixels': up,
        'downgraded_in_entropy_pixels': down,
        'changed_area_ha': round(diff * PIXEL_AREA_M2 / 10000.0, 4),
        'transition_matrix_ahp_rows_entropy_cols': transition_matrix_3x3(c_ahp, c_ent),
        'area_change_by_class': area_delta,
        'v_correlation': {'pearson_r': round(float(r_p), 4), 'spearman_rho': round(float(r_s), 4)},
        'v_diff_entropy_minus_ahp': {
            'min': float(dv.min()),
            'median': float(np.median(dv)),
            'mean': float(dv.mean()),
            'std': float(dv.std()),
            'max': float(dv.max()),
        },
        'change_raster': chg_path.relative_to(ROOT).as_posix(),
        'change_raster_sha256': chg_sha,
        'interpretation_note': (
            'Perbedaan peta WP-AHP dan WP-Entropy mencerminkan perbedaan bobot (AHP menekankan akses jalan C3 & pusat aktivitas C1, '
            'sedangkan Entropy memberi bobot dominan pada kepadatan penduduk kelurahan C2 & tutupan lahan C4). '
            'Perbedaan ini bukan bukti bahwa satu metode lebih akurat sebelum evaluasi lapangan independen Tahap 10/12.'
        ),
    }
    (COMP_DIR / 'wp_comparison_manifest.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"WP Comparison OK: same={result['same_class_pct']:.2f}%, changed={result['changed_class_pct']:.2f}% "
        f"(up={up}, down={down}), Pearson r={r_p:.4f}, Spearman rho={r_s:.4f}"
    )
    return result


if __name__ == '__main__':
    argparse.ArgumentParser(description='Compare WP-AHP vs WP-Entropy').parse_args()
    run_wp_comparison()
