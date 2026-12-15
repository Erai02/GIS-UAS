"""Tahap 8 — Perhitungan Vektor S dan V Weighted Product (float64) serta Ekspresi QGIS Raster Calculator.

Seluruh 5 raster kriteria Tahap 6 telah direklasifikasi ke skor kesesuaian positif 1–5 (benefit),
sehingga seluruh eksponen bobot bernilai positif (w_j > 0) tanpa pembalikan ganda:
  S_i = exp(sum_j w_j * ln(x_ij)) = prod_j (x_ij ^ w_j)
  V_i = S_i / sum_k(S_k)          sehingga sum_i(V_i) = 1.0
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/criteria'))

from grid import CRITERIA_DIR, NODATA_F32, CanonicalGrid, extract_manual_three_cells, load_canonical_grid, sha256_file, write_raster  # noqa: E402

WEIGHTS_DIR = ROOT / 'data/processed/weights'
WP_DIR = ROOT / 'data/processed/wp'
CRITERIA_ORDER = ['C1', 'C2', 'C3', 'C4', 'C5']


def compute_wp_vectors(X: np.ndarray, weights: list[float] | np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Compute exact float64 Weighted Product vectors S and V over decision matrix X (N x M).

    Returns (S, V, max_rel_diff_log_vs_direct).
    """
    X = np.asarray(X, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    if X.ndim != 2 or X.shape[1] != len(w):
        raise ValueError(f'Dimensi X {X.shape} tidak cocok dengan jumlah bobot {len(w)}')
    if not np.all(np.isfinite(X)) or np.any(X <= 0.0):
        raise ValueError('Seluruh skor kriteria valid pada Weighted Product harus positif dan finite (> 0)')
    if not np.all(np.isfinite(w)) or np.any(w < 0.0) or w.sum() <= 0.0:
        raise ValueError('Bobot harus non-negatif, finite, dan berjumlah > 0')
    w_norm = w / w.sum()

    # Logarithmic form (numerically stable)
    S = np.exp(np.log(X) @ w_norm)
    # Cross-check against direct multiplicative form
    S_direct = np.prod(np.power(X, w_norm), axis=1)
    max_rel_diff = float(np.max(np.abs(S - S_direct) / np.maximum(S_direct, 1e-15)))

    sum_S = float(S.sum())
    if sum_S <= 0.0 or not np.isfinite(sum_S):
        raise ValueError('Jumlah S tidak valid')
    V = S / sum_S
    if not np.isclose(float(V.sum()), 1.0, atol=1e-12):
        raise ValueError(f'Jumlah vektor V != 1.0: {V.sum()}')
    return S, V, max_rel_diff


def load_score_matrix(grid: CanonicalGrid | None = None) -> tuple[CanonicalGrid, np.ndarray, dict[str, np.ndarray]]:
    if grid is None:
        grid = load_canonical_grid()
    manifest = json.loads((CRITERIA_DIR / 'criteria_manifest.json').read_text(encoding='utf-8'))
    rasters: dict[str, np.ndarray] = {}
    cols = []
    for c in CRITERIA_ORDER:
        with rasterio.open(ROOT / manifest['criteria'][c]['score_raster']) as ds:
            arr = ds.read(1)
        rasters[c] = arr
        cols.append(arr[grid.mask].astype(np.float64))
    X = np.column_stack(cols)
    return grid, X, rasters


def build_qgis_expressions(weights: dict[str, float], sum_S: float) -> dict[str, str]:
    terms = [f'("c{i}_score@1" ^ {weights[f"C{i}"]:.12f})' for i in range(1, 6)]
    s_expr = ' * '.join(terms)
    v_expr = f'("wp-ahp-S@1") / {sum_S:.12f}'
    return {'S_expression': s_expr, 'V_expression': v_expr}


def summarize_vec(arr: np.ndarray) -> dict[str, float]:
    return {
        'min': float(arr.min()),
        'p10': float(np.percentile(arr, 10)),
        'p25': float(np.percentile(arr, 25)),
        'median': float(np.median(arr)),
        'mean': float(arr.mean()),
        'std': float(arr.std()),
        'p75': float(np.percentile(arr, 75)),
        'p90': float(np.percentile(arr, 90)),
        'max': float(arr.max()),
        'sum': float(arr.sum()),
    }


def run_wp_calculation() -> dict[str, Any]:
    grid, X, rasters = load_score_matrix()
    w_cfg = json.loads((WEIGHTS_DIR / 'weights_baseline_config.json').read_text(encoding='utf-8'))
    ys, xs = np.where(grid.mask)

    outputs: dict[str, Any] = {}
    for scen_key in ('ahp', 'entropy'):
        scen = w_cfg['scenarios'][scen_key]
        w_list = scen['weights_list']
        S, V, max_rel_diff = compute_wp_vectors(X, w_list)

        s_2d = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float64)
        v_2d = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float64)
        v_scaled_2d = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float32)

        s_2d[ys, xs] = S
        v_2d[ys, xs] = V
        # Separate visualization index V * N_valid (mean = 1.0), explicitly NOT original V
        v_scaled_2d[ys, xs] = (V * len(V)).astype(np.float32)

        s_dir = WP_DIR / scen_key
        s_path = s_dir / f'wp-{scen_key}-S.tif'
        v_path = s_dir / f'wp-{scen_key}-V.tif'
        vs_path = s_dir / f'wp-{scen_key}-V-vis-index.tif'

        s_sha = write_raster(s_path, s_2d, grid, 'float64', NODATA_F32, f'WP_{scen_key.upper()}_S_float64')
        v_sha = write_raster(v_path, v_2d, grid, 'float64', NODATA_F32, f'WP_{scen_key.upper()}_V_float64')
        vs_sha = write_raster(vs_path, v_scaled_2d, grid, 'float32', NODATA_F32, f'WP_{scen_key.upper()}_V_times_N_vis_only')

        outputs[scen_key] = {
            'label': scen['label'],
            'weights': scen['weights'],
            'weights_list': w_list,
            'S_raster': s_path.relative_to(ROOT).as_posix(),
            'S_sha256': s_sha,
            'V_raster': v_path.relative_to(ROOT).as_posix(),
            'V_sha256': v_sha,
            'V_vis_index_raster': vs_path.relative_to(ROOT).as_posix(),
            'V_vis_index_sha256': vs_sha,
            'V_vis_index_note': 'Indeks visualisasi V * N_valid (bukan nilai V asli; V asli tersimpan pada wp-*-V.tif float64).',
            'max_rel_diff_log_vs_direct': max_rel_diff,
            'S_stats': summarize_vec(S),
            'V_stats': summarize_vec(V),
        }
        print(
            f"WP-{scen_key.upper()} OK: S=[{S.min():.4f}, {S.max():.4f}] (mean={S.mean():.4f}), "
            f"sum(V)={V.sum():.15f}, log_vs_direct_diff={max_rel_diff:.2e}"
        )

    # Generate QGIS Raster Calculator expressions & 3 sample reference cells (for student verification)
    ahp_w = w_cfg['scenarios']['ahp']['weights']
    sum_S_ahp = outputs['ahp']['S_stats']['sum']
    qgis_expr = build_qgis_expressions(ahp_w, sum_S_ahp)

    # Sample 3 valid cells near center of Klojen for Python vs QGIS Raster Calculator audit
    # Using row_1based=100, col_1based=50 inside valid bbox origin
    sample_cells = extract_manual_three_cells(100, 50, grid=grid, scored_rasters=rasters, use_valid_bbox_origin=True)
    with rasterio.open(ROOT / outputs['ahp']['S_raster']) as sds, rasterio.open(ROOT / outputs['ahp']['V_raster']) as vds:
        s_arr = sds.read(1)
        v_arr = vds.read(1)
    for cell in sample_cells:
        if cell['in_valid_mask']:
            r0, c0 = cell['raster_row_0based'], cell['raster_col_0based']
            cell['wp_ahp_S'] = float(s_arr[r0, c0])
            cell['wp_ahp_V'] = float(v_arr[r0, c0])

    expr_txt = WP_DIR / 'qgis_raster_calculator_expressions.txt'
    expr_txt.write_text(
        "# Ekspresi QGIS Raster Calculator Ekuivalen (WP-AHP Baseline)\n"
        "# Pastikan nama layer raster skor di QGIS adalah c1_score .. c5_score\n\n"
        f"S_AHP = {qgis_expr['S_expression']}\n\n"
        f"# Penyebut sum(S) pada 87.421 sel valid Klojen = {sum_S_ahp:.12f}\n"
        f"V_AHP = {qgis_expr['V_expression']}\n",
        encoding='utf-8',
    )

    result = {
        'stage': 'tahap8_wp_calculation',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'valid_pixels': grid.valid_count,
        'benefit_note': 'Seluruh C1-C5 sudah direklasifikasi menjadi skor kesesuaian positif 1-5 pada Tahap 6; seluruh eksponen WP positif.',
        'scenarios': outputs,
        'qgis_raster_calculator': qgis_expr,
        'qgis_expression_file': expr_txt.relative_to(ROOT).as_posix(),
        'sample_three_cells_audit': sample_cells,
    }
    (WP_DIR / 'wp_calculation_manifest.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    return result


if __name__ == '__main__':
    argparse.ArgumentParser(description='Run Tahap 8 Weighted Product S and V calculations').parse_args()
    run_wp_calculation()
