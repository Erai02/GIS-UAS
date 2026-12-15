"""Tahap 8 — Analisis Sensitivitas Bobot 10 Skenario (±20% per kriteria) & Fungsi Personal (−30%..+30%).

Metode penyesuaian bobot yang didokumentasikan secara eksplisit (OAT — One-At-a-Time):
  1. Untuk kriteria j yang diuji dengan perubahan delta (mis. -0.20 atau +0.20):
       w'_j = w_j * (1 + delta),  w'_k = w_k untuk k != j
  2. Normalisasi seluruh vektor bobot:
       w''_m = w'_m / sum(w')   sehingga sum(w'') = 1.0
  3. Hitung ulang S dan V, terapkan ambang kelas baseline WP-AHP yang TETAP (t1_V, t2_V).
  4. Hitung jumlah dan persentase sel yang berpindah kelas, matriks transisi 3x3, serta
     peta frekuensi perubahan kelas agregat (0–10) dan zona kelas Tinggi yang stabil.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/criteria'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from calculate import CRITERIA_ORDER, WP_DIR, compute_wp_vectors, load_score_matrix  # noqa: E402
from classification import PIXEL_AREA_M2, classify_values  # noqa: E402
from grid import NODATA_F32, NODATA_U8, write_raster  # noqa: E402

SENS_DIR = WP_DIR / 'sensitivity'


def adjust_and_normalize_weights(weights: list[float] | np.ndarray, criterion_idx: int, delta_pct: float) -> tuple[np.ndarray, np.ndarray]:
    """Adjust criterion_idx by delta_pct (e.g., -20.0 or +20.0) before normalizing to sum 1.0.

    Returns (pre_norm_weights, post_norm_weights).
    """
    w = np.asarray(weights, dtype=np.float64).copy()
    if not (0 <= criterion_idx < len(w)):
        raise ValueError(f'Indeks kriteria di luar jangkauan: {criterion_idx}')
    factor = 1.0 + (delta_pct / 100.0)
    if factor <= 0.0:
        raise ValueError(f'Faktor perubahan bobot harus > 0 (delta_pct={delta_pct})')
    w_pre = w.copy()
    w_pre[criterion_idx] = w[criterion_idx] * factor
    w_post = w_pre / w_pre.sum()
    return w_pre, w_post


def transition_matrix_3x3(base_cls: np.ndarray, new_cls: np.ndarray) -> list[list[int]]:
    cm = np.zeros((3, 3), dtype=np.int64)
    for b in (1, 2, 3):
        mb = base_cls == b
        for n in (1, 2, 3):
            cm[b - 1, n - 1] = int(np.sum(mb & (new_cls == n)))
    return cm.tolist()


def run_single_sensitivity(
    X: np.ndarray,
    weights_base: list[float] | np.ndarray,
    base_cls: np.ndarray,
    criterion_idx: int,
    delta_pct: float,
    t1_v: float,
    t2_v: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Reusable sensitivity runner supporting arbitrary deltas (e.g. -30, -20, -10, 0, +10, +20, +30%)."""
    w_base = np.asarray(weights_base, dtype=np.float64)
    w_pre, w_post = adjust_and_normalize_weights(w_base, criterion_idx, delta_pct)
    S, V, _ = compute_wp_vectors(X, w_post)
    new_cls = classify_values(V, t1_v, t2_v)

    n_valid = len(base_cls)
    changed_mask = new_cls != base_cls
    n_changed = int(changed_mask.sum())
    n_up = int(np.sum(new_cls > base_cls))
    n_down = int(np.sum(new_cls < base_cls))
    pct_changed = n_changed / n_valid * 100.0

    code = CRITERIA_ORDER[criterion_idx]
    sign = 'plus' if delta_pct > 0 else ('minus' if delta_pct < 0 else 'zero')
    scen_name = f'{code}-{sign}{abs(int(round(delta_pct)))}'
    actual_pct_change = (w_post[criterion_idx] - w_base[criterion_idx]) / w_base[criterion_idx] * 100.0

    summary = {
        'scenario': scen_name,
        'criterion': code,
        'delta_pre_norm_pct': float(delta_pct),
        'weight_initial': float(w_base[criterion_idx]),
        'weight_pre_norm': float(w_pre[criterion_idx]),
        'weight_final_norm': float(w_post[criterion_idx]),
        'actual_norm_weight_change_pct': round(float(actual_pct_change), 4),
        'weights_final_all': dict(zip(CRITERIA_ORDER, [float(v) for v in w_post])),
        'valid_pixels': n_valid,
        'changed_pixels': n_changed,
        'changed_pct': round(pct_changed, 4),
        'upgraded_pixels': n_up,
        'downgraded_pixels': n_down,
        'changed_area_ha': round(n_changed * PIXEL_AREA_M2 / 10000.0, 4),
        'transition_matrix_3x3': transition_matrix_3x3(base_cls, new_cls),
    }
    return S, V, new_cls, summary


def run_group_sensitivity() -> dict[str, Any]:
    SENS_DIR.mkdir(parents=True, exist_ok=True)
    grid, X, _ = load_score_matrix()
    calc = json.loads((WP_DIR / 'wp_calculation_manifest.json').read_text(encoding='utf-8'))
    cls_m = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))

    w_base = calc['scenarios']['ahp']['weights_list']
    t1_v = cls_m['baseline_thresholds_V']['t1_rendah_sedang']
    t2_v = cls_m['baseline_thresholds_V']['t2_sedang_tinggi']

    with rasterio.open(ROOT / cls_m['wp_ahp']['raster']) as ds:
        base_cls = ds.read(1)[grid.mask]
    ys, xs = np.where(grid.mask)

    scenarios_out = []
    change_freq = np.zeros(len(base_cls), dtype=np.uint8)

    for c_idx, code in enumerate(CRITERIA_ORDER):
        for delta in (-20.0, +20.0):
            _, _, new_cls, meta = run_single_sensitivity(X, w_base, base_cls, c_idx, delta, t1_v, t2_v)
            change_freq += (new_cls != base_cls).astype(np.uint8)

            # Save scenario class raster
            arr_2d = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
            arr_2d[ys, xs] = new_cls
            r_path = SENS_DIR / f"wp-sens-{meta['scenario']}-class.tif"
            r_sha = write_raster(r_path, arr_2d, grid, 'uint8', NODATA_U8, f"WP_Sens_{meta['scenario']}_3class")
            meta['class_raster'] = r_path.relative_to(ROOT).as_posix()
            meta['class_raster_sha256'] = r_sha
            scenarios_out.append(meta)
            print(
                f"  {meta['scenario']:11s}: w={meta['weight_initial']:.4f}->{meta['weight_final_norm']:.4f} "
                f"({meta['actual_norm_weight_change_pct']:+.2f}%), changed={meta['changed_pixels']:5d} px "
                f"({meta['changed_pct']:.2f}%), up={meta['upgraded_pixels']}, down={meta['downgraded_pixels']}"
            )

    # Aggregate change frequency raster (0..10; NoData=255 so 0 is valid zero-change!)
    freq_2d = np.full((grid.height, grid.width), 255, dtype=np.uint8)
    freq_2d[ys, xs] = change_freq
    freq_path = SENS_DIR / 'wp-sensitivity-change-frequency.tif'
    freq_sha = write_raster(freq_path, freq_2d, grid, 'uint8', 255, 'WP_Sensitivity_Change_Frequency_0to10')

    prop_2d = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float32)
    prop_2d[ys, xs] = (change_freq / 10.0).astype(np.float32)
    prop_path = SENS_DIR / 'wp-sensitivity-change-proportion.tif'
    prop_sha = write_raster(prop_path, prop_2d, grid, 'float32', NODATA_F32, 'WP_Sensitivity_Change_Proportion_0to1')

    # Stable High zones (baseline class == 3 AND change_freq == 0)
    stable_high_1d = (base_cls == 3) & (change_freq == 0)
    stable_high_2d = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
    stable_high_2d[ys, xs] = np.where(stable_high_1d, 1, 2).astype(np.uint8)  # 1=Stable High, 2=Other valid Klojen
    sh_path = SENS_DIR / 'wp-stable-high-zones.tif'
    sh_sha = write_raster(sh_path, stable_high_2d, grid, 'uint8', NODATA_U8, 'WP_Stable_High_Zones_1stableHigh_2other')

    # Criteria sensitivity ranking
    ranking = []
    for code in CRITERIA_ORDER:
        m_row = next(r for r in scenarios_out if r['criterion'] == code and r['delta_pre_norm_pct'] < 0)
        p_row = next(r for r in scenarios_out if r['criterion'] == code and r['delta_pre_norm_pct'] > 0)
        mean_pct = 0.5 * (m_row['changed_pct'] + p_row['changed_pct'])
        max_pct = max(m_row['changed_pct'], p_row['changed_pct'])
        ranking.append({
            'criterion': code,
            'ahp_weight_initial': m_row['weight_initial'],
            'minus20_changed_pct': m_row['changed_pct'],
            'plus20_changed_pct': p_row['changed_pct'],
            'mean_changed_pct': round(mean_pct, 4),
            'max_changed_pct': round(max_pct, 4),
        })
    ranking.sort(key=lambda r: (-r['mean_changed_pct'], -r['max_changed_pct']))
    for rk, r in enumerate(ranking, start=1):
        r['sensitivity_rank'] = rk

    # Save CSV tables
    scen_csv = SENS_DIR / 'sensitivity_10_scenarios.csv'
    csv_fields = [
        'scenario', 'criterion', 'delta_pre_norm_pct', 'weight_initial', 'weight_pre_norm',
        'weight_final_norm', 'actual_norm_weight_change_pct', 'valid_pixels', 'changed_pixels',
        'changed_pct', 'upgraded_pixels', 'downgraded_pixels', 'changed_area_ha',
    ]
    with scen_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=csv_fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(scenarios_out)

    rank_csv = SENS_DIR / 'sensitivity_ranking.csv'
    with rank_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(ranking[0].keys()))
        w.writeheader()
        w.writerows(ranking)

    freq_hist = {str(k): int(np.sum(change_freq == k)) for k in range(0, 11)}
    never_changed = int(np.sum(change_freq == 0))
    any_changed = int(np.sum(change_freq > 0))
    stable_high_n = int(stable_high_1d.sum())
    total_high_n = int(np.sum(base_cls == 3))

    result = {
        'stage': 'tahap8_sensitivity_analysis',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'baseline': 'WP-AHP',
        'normalization_method': 'OAT ±20% diterapkan sebelum normalisasi (w\'_j = w_j*(1+delta), lalu w\'\' = w\'/sum(w\')); ambang kelas V baseline dikunci tetap.',
        'scenarios': scenarios_out,
        'ranking': ranking,
        'most_sensitive_criterion': ranking[0]['criterion'],
        'aggregate_frequency': {
            'raster': freq_path.relative_to(ROOT).as_posix(),
            'sha256': freq_sha,
            'proportion_raster': prop_path.relative_to(ROOT).as_posix(),
            'proportion_sha256': prop_sha,
            'stable_high_raster': sh_path.relative_to(ROOT).as_posix(),
            'stable_high_sha256': sh_sha,
            'histogram_0_to_10': freq_hist,
            'never_changed_pixels': never_changed,
            'never_changed_pct': round(never_changed / len(base_cls) * 100.0, 2),
            'any_changed_pixels': any_changed,
            'any_changed_pct': round(any_changed / len(base_cls) * 100.0, 2),
            'stable_high_pixels': stable_high_n,
            'stable_high_area_ha': round(stable_high_n * PIXEL_AREA_M2 / 10000.0, 4),
            'stable_high_pct_of_baseline_high': round(stable_high_n / max(total_high_n, 1) * 100.0, 2),
            'stable_medium_pixels': int(np.sum((base_cls == 2) & (change_freq == 0))),
            'sensitive_medium_pixels': int(np.sum((base_cls == 2) & (change_freq > 0))),
            'frequently_changing_ge4_pixels': int(np.sum(change_freq >= 4)),
        },
        'scenarios_csv': scen_csv.relative_to(ROOT).as_posix(),
        'ranking_csv': rank_csv.relative_to(ROOT).as_posix(),
    }
    (SENS_DIR / 'sensitivity_manifest.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"Sensitivity OK | Paling sensitif: {ranking[0]['criterion']} (mean={ranking[0]['mean_changed_pct']:.2f}%) | "
        f"Sel stabil 0/10={result['aggregate_frequency']['never_changed_pct']:.2f}% | "
        f"Zona Tinggi stabil={stable_high_n} px ({result['aggregate_frequency']['stable_high_area_ha']:.2f} ha)"
    )
    return result


if __name__ == '__main__':
    argparse.ArgumentParser(description='Run Tahap 8 10-scenario OAT sensitivity analysis').parse_args()
    run_group_sensitivity()
