"""Tahap 9 — Koreksi Pengujian Berganda (False Discovery Rate: Benjamini–Hochberg).

Mengimplementasikan koreksi Benjamini–Hochberg (1995) secara eksak dan terverifikasi
terhadap statsmodels.stats.multitest.multipletests(method='fdr_bh').
"""
from __future__ import annotations

from typing import Any

import numpy as np


def benjamini_hochberg_fdr(pvalues: np.ndarray, alpha: float = 0.05) -> dict[str, Any]:
    """Hitung q-value Benjamini–Hochberg FDR pada himpunan hipotesis yang benar-benar diuji.

    Catatan:
    - p-value yang NaN (misalnya sel pulau tanpa tetangga yang tidak diuji) tidak dihitung dalam m.
    - q_i = min_{j >= i} (m / j * p_(j)), dibatasi pada [0, 1].
    """
    p = np.asarray(pvalues, dtype=np.float64)
    if p.ndim != 1:
        raise ValueError('pvalues harus array 1D')

    valid_mask = np.isfinite(p)
    m = int(np.sum(valid_mask))
    qvals = np.full_like(p, np.nan, dtype=np.float64)
    rejected = np.zeros(len(p), dtype=bool)

    if m == 0:
        return {
            'm_tested': 0,
            'alpha': float(alpha),
            'n_significant_raw': 0,
            'n_significant_fdr': 0,
            'qvalues': qvals,
            'rejected': rejected,
        }

    p_valid = p[valid_mask]
    if np.any((p_valid < 0.0) | (p_valid > 1.0)):
        raise ValueError('p-value harus berada dalam rentang [0, 1]')

    order = np.argsort(p_valid, kind='mergesort')
    p_sorted = p_valid[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    q_sorted = p_sorted * (m / ranks)
    # Enforce monotonicity from right to left
    q_sorted = np.minimum.accumulate(q_sorted[::-1])[::-1]
    q_sorted = np.clip(q_sorted, 0.0, 1.0)

    q_valid = np.empty(m, dtype=np.float64)
    q_valid[order] = q_sorted

    qvals[valid_mask] = q_valid
    rejected[valid_mask] = q_valid < alpha

    return {
        'm_tested': m,
        'alpha': float(alpha),
        'n_significant_raw': int(np.sum(p_valid < alpha)),
        'n_significant_fdr': int(np.sum(rejected)),
        'qvalues': qvals,
        'rejected': rejected,
    }
