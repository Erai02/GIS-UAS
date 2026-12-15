"""Tahap 7 — Pembobotan Objektif Shannon Entropy dari Matriks Keputusan Raster (87.421 sel × 5 kriteria).

Rumus:
  p_ij = x_ij / sum_i(x_ij)
  k    = 1 / ln(n)
  e_j  = -k * sum_i(p_ij * ln(p_ij))   dengan konvensi 0 * ln(0) = 0
  d_j  = 1 - e_j
  w_j  = d_j / sum_j(d_j)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/criteria'))

from grid import CRITERIA_DIR, load_canonical_grid  # noqa: E402

CRITERIA_ORDER = ['C1', 'C2', 'C3', 'C4', 'C5']


def compute_shannon_entropy_weights(X: np.ndarray, criteria_names: list[str] = CRITERIA_ORDER) -> dict[str, Any]:
    """Compute exact float64 Shannon Entropy weights for decision matrix X of shape (n_alt, m_crit)."""
    X = np.asarray(X, dtype=np.float64)
    if X.ndim != 2:
        raise ValueError('Matriks keputusan X harus 2 dimensi (n_alternatif x m_kriteria)')
    n, m = X.shape
    if n < 2 or m < 1:
        raise ValueError(f'Dimensi matriks tidak valid: {X.shape}')
    if not np.all(np.isfinite(X)):
        raise ValueError('Matriks keputusan X mengandung NaN atau Infinity')
    if np.any(X < 0.0):
        raise ValueError('Matriks keputusan X mengandung nilai negatif')
    if len(criteria_names) != m:
        raise ValueError('Panjang criteria_names tidak cocok dengan jumlah kolom X')

    col_sums = X.sum(axis=0)
    k = 1.0 / np.log(float(n))

    e = np.zeros(m, dtype=np.float64)
    d = np.zeros(m, dtype=np.float64)
    constant_flags: dict[str, bool] = {}

    for j in range(m):
        col = X[:, j]
        is_const = bool(np.all(col == col[0]))
        constant_flags[criteria_names[j]] = is_const
        if is_const or col_sums[j] <= 0.0:
            # Constant criterion has maximum entropy e_j = 1.0 and zero diversification d_j = 0.0
            e[j] = 1.0
            d[j] = 0.0
            continue
        p = col / col_sums[j]
        pos = p > 0.0
        # Convention 0 * ln(0) = 0
        ent = -k * float(np.sum(p[pos] * np.log(p[pos])))
        ent = min(max(ent, 0.0), 1.0)
        e[j] = ent
        d[j] = max(0.0, 1.0 - ent)

    d_sum = float(d.sum())
    if d_sum <= 0.0:
        raise ValueError('Seluruh tingkat diversifikasi bernilai nol; bobot Entropy tidak dapat ditentukan.')

    w = d / d_sum
    return {
        'n_alternatives': int(n),
        'm_criteria': int(m),
        'k_constant': float(k),
        'criteria_order': list(criteria_names),
        'entropy_e': dict(zip(criteria_names, [float(v) for v in e])),
        'diversification_d': dict(zip(criteria_names, [float(v) for v in d])),
        'weights': dict(zip(criteria_names, [float(v) for v in w])),
        'weights_list': [float(v) for v in w],
        'weights_sum': float(w.sum()),
        'constant_criteria': [c for c, flag in constant_flags.items() if flag],
    }


def run_entropy_from_rasters() -> dict[str, Any]:
    grid = load_canonical_grid()
    manifest = json.loads((CRITERIA_DIR / 'criteria_manifest.json').read_text(encoding='utf-8'))

    cols = []
    col_stats = {}
    for c in CRITERIA_ORDER:
        p = ROOT / manifest['criteria'][c]['score_raster']
        with rasterio.open(p) as ds:
            arr = ds.read(1)
        vals = arr[grid.mask].astype(np.float64)
        cols.append(vals)
        col_stats[c] = {
            'distinct_scores': sorted(int(v) for v in np.unique(vals)),
            'mean': round(float(vals.mean()), 4),
            'std': round(float(vals.std()), 4),
            'cv_coeff_variation': round(float(vals.std() / vals.mean()), 4),
        }

    X = np.column_stack(cols)
    res = compute_shannon_entropy_weights(X, CRITERIA_ORDER)
    res['input_criteria_sha256'] = {c: manifest['criteria'][c]['score_sha256'] for c in CRITERIA_ORDER}
    res['score_dispersion'] = col_stats
    res['c2_aggregation_note'] = (
        'C2 berasal dari agregat 11 kelurahan yang dirasterisasi pada 87.421 sel. '
        'Karena C2 menyebar luas di 5 skor (1..5) antar-kelurahan dengan koefisien variasi relatif tinggi '
        f"(CV={col_stats['C2']['cv_coeff_variation']}), Shannon Entropy dapat memberi bobot besar pada C2 "
        'bukan karena lebih penting secara fisik di lapangan, melainkan karena dispersi skornya lebih lebar '
        'dibanding kriteria lain yang lebih terkonsentrasi.'
    )
    print(f"Entropy OK: n={res['n_alternatives']} sel, sum={res['weights_sum']:.12f}")
    for c in CRITERIA_ORDER:
        print(f"  {c}: e={res['entropy_e'][c]:.8f}, d={res['diversification_d'][c]:.8f}, w={res['weights'][c]:.6f}")
    return res


if __name__ == '__main__':
    run_entropy_from_rasters()
