"""Tahap 8 — Klasifikasi Tiga Kelas Kesesuaian (1=Rendah, 2=Sedang, 3=Tinggi).

Mengevaluasi metode Equal Interval, Quantile, dan Natural Breaks (1D k-means / Fisher-Jenks approx)
pada nilai V baseline WP-AHP, menetapkan Equal Interval pada rentang V baseline WP-AHP sebagai
metode utama dengan ambang tetap (t1_v, t2_v) agar perbandingan WP-Entropy dan 10 skenario
sensitivitas murni mencerminkan efek perubahan bobot (tanpa pergeseran ambang klasifikasi).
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

from grid import NODATA_U8, CanonicalGrid, load_canonical_grid, write_raster  # noqa: E402

WP_DIR = ROOT / 'data/processed/wp'
CLASS_NAMES = {1: 'Rendah', 2: 'Sedang', 3: 'Tinggi'}
PIXEL_AREA_M2 = 100.0


def equal_interval_thresholds(v: np.ndarray) -> tuple[float, float]:
    vmin, vmax = float(v.min()), float(v.max())
    step = (vmax - vmin) / 3.0
    return vmin + step, vmin + 2.0 * step


def quantile_thresholds(v: np.ndarray) -> tuple[float, float]:
    return float(np.percentile(v, 100.0 / 3.0)), float(np.percentile(v, 200.0 / 3.0))


def natural_breaks_1d_3class(v: np.ndarray) -> tuple[float, float]:
    """Deterministic 1D 3-class k-means (Lloyd on sorted unique/subsampled values) for diagnostic Natural Breaks."""
    s = np.sort(v)
    c1, c2, c3 = np.percentile(s, [16.7, 50.0, 83.3])
    for _ in range(40):
        t1 = 0.5 * (c1 + c2)
        t2 = 0.5 * (c2 + c3)
        g1 = s[s < t1]
        g2 = s[(s >= t1) & (s < t2)]
        g3 = s[s >= t2]
        nc1 = float(g1.mean()) if len(g1) else c1
        nc2 = float(g2.mean()) if len(g2) else c2
        nc3 = float(g3.mean()) if len(g3) else c3
        if abs(nc1 - c1) + abs(nc2 - c2) + abs(nc3 - c3) < 1e-15:
            break
        c1, c2, c3 = nc1, nc2, nc3
    return 0.5 * (c1 + c2), 0.5 * (c2 + c3)


def classify_values(v: np.ndarray, t1: float, t2: float) -> np.ndarray:
    """Classify 1D valid values into {1=Rendah, 2=Sedang, 3=Tinggi} using fixed thresholds (t1, t2)."""
    cls = np.ones(v.shape, dtype=np.uint8)
    cls[(v >= t1) & (v < t2)] = 2
    cls[v >= t2] = 3
    return cls


def class_area_stats(cls_1d: np.ndarray) -> dict[str, Any]:
    n = len(cls_1d)
    out = {}
    for code, name in CLASS_NAMES.items():
        cnt = int(np.sum(cls_1d == code))
        out[str(code)] = {
            'class_code': code,
            'class_name': name,
            'pixels': cnt,
            'area_m2': cnt * PIXEL_AREA_M2,
            'area_ha': round(cnt * PIXEL_AREA_M2 / 10000.0, 4),
            'pct': round(cnt / n * 100.0, 2) if n > 0 else 0.0,
        }
    return out


def run_classification() -> dict[str, Any]:
    grid = load_canonical_grid()
    calc = json.loads((WP_DIR / 'wp_calculation_manifest.json').read_text(encoding='utf-8'))
    ys, xs = np.where(grid.mask)

    with rasterio.open(ROOT / calc['scenarios']['ahp']['V_raster']) as ds:
        v_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / calc['scenarios']['entropy']['V_raster']) as ds:
        v_ent = ds.read(1)[grid.mask]

    eq_t1, eq_t2 = equal_interval_thresholds(v_ahp)
    q_t1, q_t2 = quantile_thresholds(v_ahp)
    nb_t1, nb_t2 = natural_breaks_1d_3class(v_ahp)

    # Diagnostic comparison of the 3 classification schemes on baseline WP-AHP
    method_eval = {
        'equal_interval': {
            'thresholds_V': [eq_t1, eq_t2],
            'stats': class_area_stats(classify_values(v_ahp, eq_t1, eq_t2)),
        },
        'quantile': {
            'thresholds_V': [q_t1, q_t2],
            'stats': class_area_stats(classify_values(v_ahp, q_t1, q_t2)),
        },
        'natural_breaks_1d': {
            'thresholds_V': [nb_t1, nb_t2],
            'stats': class_area_stats(classify_values(v_ahp, nb_t1, nb_t2)),
        },
    }

    # Primary fixed baseline method: Equal Interval on WP-AHP V
    t1_base, t2_base = eq_t1, eq_t2
    cls_ahp = classify_values(v_ahp, t1_base, t2_base)
    cls_ent_fixed = classify_values(v_ent, t1_base, t2_base)

    # Secondary diagnostic: WP-Entropy classified with its own Equal Interval thresholds
    ent_t1, ent_t2 = equal_interval_thresholds(v_ent)
    cls_ent_own = classify_values(v_ent, ent_t1, ent_t2)

    def save_cls(cls_1d: np.ndarray, rel_path: str, desc: str) -> tuple[str, str]:
        arr = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
        arr[ys, xs] = cls_1d
        p = ROOT / rel_path
        sha = write_raster(p, arr, grid, 'uint8', NODATA_U8, desc)
        return rel_path, sha

    p_ahp, sha_ahp = save_cls(cls_ahp, 'data/processed/wp/ahp/wp-ahp-class.tif', 'WP_AHP_3class_EqualInterval')
    p_ent, sha_ent = save_cls(cls_ent_fixed, 'data/processed/wp/entropy/wp-entropy-class.tif', 'WP_Entropy_3class_BaselineFixedThreshold')
    p_ent_own, sha_ent_own = save_cls(cls_ent_own, 'data/processed/wp/entropy/wp-entropy-class-own-threshold.tif', 'WP_Entropy_3class_OwnEqualInterval')

    result = {
        'stage': 'tahap8_wp_classification',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'primary_method': 'equal_interval_on_baseline_wp_ahp_V',
        'rationale': (
            'Equal Interval pada rentang [V_min, V_max] baseline WP-AHP dipilih sebagai metode utama karena '
            '(1) membagi rentang kesesuaian relatif menjadi 3 interval sama lebar tanpa memaksa 33% wilayah urban padat '
            'masuk kelas Rendah seperti pada Quantile, dan (2) ambang baseline (t1_V, t2_V) dapat dikunci tetap untuk '
            'WP-Entropy maupun 10 skenario sensitivitas sehingga perpindahan kelas murni mencerminkan perubahan bobot.'
        ),
        'baseline_thresholds_V': {'t1_rendah_sedang': t1_base, 't2_sedang_tinggi': t2_base},
        'baseline_thresholds_S_equiv': {
            't1_S': t1_base * calc['scenarios']['ahp']['S_stats']['sum'],
            't2_S': t2_base * calc['scenarios']['ahp']['S_stats']['sum'],
        },
        'method_diagnostics_on_ahp': method_eval,
        'wp_ahp': {
            'raster': p_ahp,
            'sha256': sha_ahp,
            'stats': class_area_stats(cls_ahp),
        },
        'wp_entropy_fixed_threshold': {
            'raster': p_ent,
            'sha256': sha_ent,
            'note': 'Menggunakan ambang V baseline WP-AHP yang tetap agar perbandingan langsung adil pada skala V yang sama.',
            'stats': class_area_stats(cls_ent_fixed),
        },
        'wp_entropy_own_threshold': {
            'raster': p_ent_own,
            'sha256': sha_ent_own,
            'thresholds_V': [ent_t1, ent_t2],
            'note': 'Keluaran tambahan menggunakan Equal Interval milik distribusi V WP-Entropy sendiri.',
            'stats': class_area_stats(cls_ent_own),
        },
    }
    (WP_DIR / 'wp_classification_manifest.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Classification OK (Equal Interval V t1={t1_base:.3e}, t2={t2_base:.3e}):")
    for name, st in [('WP-AHP', result['wp_ahp']['stats']), ('WP-Entropy (fixed)', result['wp_entropy_fixed_threshold']['stats'])]:
        print(f"  {name:18s}: R={st['1']['area_ha']:.2f}ha ({st['1']['pct']}%), S={st['2']['area_ha']:.2f}ha ({st['2']['pct']}%), T={st['3']['area_ha']:.2f}ha ({st['3']['pct']}%)")
    return result


if __name__ == '__main__':
    argparse.ArgumentParser(description='Run Tahap 8 3-class suitability classification').parse_args()
    run_classification()
