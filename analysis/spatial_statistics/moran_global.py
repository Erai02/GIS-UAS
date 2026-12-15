"""Tahap 9 — Global Moran's I & Moran Scatterplot (Sparse, 999 Permutasi, Seed=42).

Rumus:
  I = (n / S0) * [sum_i sum_j w_ij * z_i * z_j] / [sum_i z_i^2]
  z_i = V_i - mean(V), S0 = sum_i sum_j w_ij.

Menghitung:
- Global Moran's I observasi, E[I] = -1/(n-1)
- Variansi analitis randomization & normality (Cliff & Ord, 1981) + z-score & p-value analitis
- Uji permutasi Monte Carlo (999 permutasi, seed=42) -> pseudo p-value tidak pernah 0.0 (resolusi 1/(M+1))
- Moran scatterplot (nilai V standar vs spatial lag) pada seluruh 87.421 sel valid
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy import sparse
from scipy.stats import norm


def compute_global_moran(
    values: np.ndarray,
    w_row: sparse.csr_matrix,
    permutations: int = 999,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Hitung Global Moran's I (analitis + Monte Carlo permutasi) dengan matriks sparse."""
    v = np.asarray(values, dtype=np.float64)
    if v.ndim != 1:
        raise ValueError('values harus 1D')
    if not np.all(np.isfinite(v)):
        raise ValueError('values mengandung NaN atau Infinity')
    n = int(len(v))
    if w_row.shape != (n, n):
        raise ValueError(f'Dimensi W {w_row.shape} tidak cocok dengan n={n}')
    if n < 3:
        raise ValueError('Minimal 3 observasi diperlukan untuk Global Moran\'s I')

    s0 = float(w_row.sum())
    if s0 <= 0:
        raise ValueError('S0 <= 0: tidak ada hubungan ketetanggaan valid')

    mean_v = float(np.mean(v))
    z = v - mean_v
    z2_sum = float(np.dot(z, z))
    if z2_sum <= 0:
        raise ValueError('Variansi nilai nol: Global Moran\'s I tidak terdefinisi')

    # Standarisasi populasi (ddof=0) untuk Moran scatterplot & lag
    std_v = math.sqrt(z2_sum / n)
    z_std = z / std_v
    lag_z_std = np.asarray(w_row @ z_std).ravel()

    wz = np.asarray(w_row @ z).ravel()
    num = float(np.dot(z, wz))
    i_obs = float((n / s0) * (num / z2_sum))
    ei = float(-1.0 / (n - 1))

    # Cliff & Ord (1981) analytical S1, S2 for randomization & normality variance
    w_sym = w_row + w_row.T
    s1 = float(0.5 * w_sym.multiply(w_sym).sum())
    row_sum = np.asarray(w_row.sum(axis=1)).ravel()
    col_sum = np.asarray(w_row.sum(axis=0)).ravel()
    s2 = float(np.sum((row_sum + col_sum) ** 2))

    # Normality variance
    var_norm = (
        (n * n * s1 - n * s2 + 3.0 * s0 * s0) / ((n * n - 1.0) * s0 * s0)
        - ei * ei
    )
    se_norm = math.sqrt(max(var_norm, 0.0))
    z_norm = (i_obs - ei) / se_norm if se_norm > 0 else float('nan')
    p_norm_two = float(2.0 * norm.sf(abs(z_norm))) if math.isfinite(z_norm) else float('nan')

    # Randomization variance
    b2 = float((np.sum(z ** 4) / n) / ((z2_sum / n) ** 2))
    term1 = n * ((n * n - 3.0 * n + 3.0) * s1 - n * s2 + 3.0 * s0 * s0)
    term2 = b2 * ((n * n - n) * s1 - 2.0 * n * s2 + 6.0 * s0 * s0)
    denom_rand = (n - 1.0) * (n - 2.0) * (n - 3.0) * s0 * s0
    var_rand = ((term1 - term2) / denom_rand) - ei * ei if n > 3 else var_norm
    se_rand = math.sqrt(max(var_rand, 0.0))
    z_rand = (i_obs - ei) / se_rand if se_rand > 0 else float('nan')
    p_rand_two = float(2.0 * norm.sf(abs(z_rand))) if math.isfinite(z_rand) else float('nan')

    # Monte Carlo permutation test
    rng = np.random.default_rng(seed)
    scale = (n / s0) / z2_sum
    sim_i = np.empty(permutations, dtype=np.float64)
    for m in range(permutations):
        zp = rng.permutation(z)
        sim_i[m] = scale * float(np.dot(zp, w_row @ zp))

    sim_mean = float(np.mean(sim_i))
    sim_std = float(np.std(sim_i, ddof=1)) if permutations > 1 else 0.0
    z_sim = (i_obs - sim_mean) / sim_std if sim_std > 0 else float('nan')

    # Pseudo p-value (Monte Carlo never equals 0.0; min resolution = 1/(M+1))
    n_ge = int(np.sum(sim_i >= i_obs))
    n_le = int(np.sum(sim_i <= i_obs))
    p_sim_one_sided = float((min(n_ge, n_le) + 1) / (permutations + 1))
    p_sim_two_sided = float((int(np.sum(np.abs(sim_i - ei) >= abs(i_obs - ei))) + 1) / (permutations + 1))

    # OLS slope of lag_z_std on z_std (equals I when W is row-standardized with no islands)
    ols_slope = float(np.dot(z_std, lag_z_std) / np.dot(z_std, z_std))

    # Quadrant counts (raw signs, before significance filtering)
    q_hh = int(np.sum((z_std > 0) & (lag_z_std > 0)))
    q_ll = int(np.sum((z_std < 0) & (lag_z_std < 0)))
    q_hl = int(np.sum((z_std > 0) & (lag_z_std < 0)))
    q_lh = int(np.sum((z_std < 0) & (lag_z_std > 0)))

    significant = bool(p_sim_two_sided < alpha)
    if not significant:
        interpretation = (
            f'Tidak terdapat bukti autokorelasi spasial signifikan pada alpha={alpha} '
            f'(I={i_obs:.6f}, p_perm_two_sided={p_sim_two_sided:.4f}).'
        )
    elif i_obs > ei:
        interpretation = (
            f'Terdapat autokorelasi spasial positif signifikan secara statistik pada alpha={alpha} '
            f'(I={i_obs:.6f} > E[I]={ei:.6f}, z_rand={z_rand:.2f}, z_perm={z_sim:.2f}, '
            f'p_perm_two_sided={p_sim_two_sided:.4f}, resolusi minimum 1/{permutations + 1}). '
            'Nilai kesesuaian WP-AHP (V) cenderung mengelompok secara spasial (tinggi berdekatan dengan tinggi, rendah dengan rendah).'
        )
    else:
        interpretation = (
            f'Terdapat autokorelasi spasial negatif signifikan secara statistik pada alpha={alpha} '
            f'(I={i_obs:.6f} < E[I]={ei:.6f}, z_rand={z_rand:.2f}, p_perm_two_sided={p_sim_two_sided:.4f}).'
        )

    return {
        'n_observations': n,
        's0': round(s0, 6),
        's1': round(s1, 6),
        's2': round(s2, 6),
        'moran_i': i_obs,
        'expected_i': ei,
        'ols_slope_scatterplot': ols_slope,
        'variance_randomization': var_rand,
        'se_randomization': se_rand,
        'z_score_randomization': z_rand,
        'p_value_randomization_two_sided': p_rand_two,
        'variance_normality': var_norm,
        'se_normality': se_norm,
        'z_score_normality': z_norm,
        'p_value_normality_two_sided': p_norm_two,
        'permutations': int(permutations),
        'random_seed': int(seed),
        'alpha': float(alpha),
        'min_mc_pvalue_resolution': float(1.0 / (permutations + 1)),
        'sim_mean': sim_mean,
        'sim_std': sim_std,
        'z_score_permutation': z_sim,
        'p_value_permutation_one_sided': p_sim_one_sided,
        'p_value_permutation_two_sided': p_sim_two_sided,
        'significant_at_alpha': significant,
        'value_mean': mean_v,
        'value_std_pop': std_v,
        'raw_quadrant_counts': {
            'HH_pos_pos': q_hh,
            'LL_neg_neg': q_ll,
            'HL_pos_neg': q_hl,
            'LH_neg_pos': q_lh,
        },
        'interpretation': interpretation,
        '_arrays': {'z_std': z_std, 'lag_z_std': lag_z_std, 'sim_i': sim_i},
    }


def plot_moran_scatterplot(
    z_std: np.ndarray,
    lag_z_std: np.ndarray,
    stats: dict[str, Any],
    out_path: Path,
    title: str = "Moran's I Scatterplot — Nilai V WP-AHP (Kecamatan Klojen, n = 87.421 Sel)",
) -> Path:
    """Buat Moran scatterplot menggunakan hexbin density (seluruh sel valid, tanpa reduksi data perhitungan)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9.5, 7.5), dpi=220)

    hb = ax.hexbin(
        z_std,
        lag_z_std,
        gridsize=65,
        cmap='viridis',
        mincnt=1,
        bins='log',
        alpha=0.92,
        linewidths=0.1,
    )
    cb = fig.colorbar(hb, ax=ax, pad=0.02)
    cb.set_label('log10(Jumlah sel per hexbin)', fontsize=10)

    # Zero axes
    ax.axhline(0.0, color='#334155', linestyle='--', linewidth=1.1, zorder=4)
    ax.axvline(0.0, color='#334155', linestyle='--', linewidth=1.1, zorder=4)

    # Regression line (slope = Moran's I)
    x_min, x_max = float(np.percentile(z_std, 0.05)), float(np.percentile(z_std, 99.95))
    xs = np.linspace(x_min, x_max, 200)
    slope = stats['ols_slope_scatterplot']
    ax.plot(
        xs,
        slope * xs,
        color='#dc2626',
        linewidth=2.2,
        label=f"Garis regresi (slope = I = {stats['moran_i']:.4f})",
        zorder=5,
    )

    # Quadrant annotations
    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    qc = stats['raw_quadrant_counts']
    ax.text(xlim[1] * 0.94, ylim[1] * 0.90, f"High-High (HH)\nn={qc['HH_pos_pos']:,}", ha='right', va='top',
            fontsize=9.5, fontweight='bold', color='#991b1b',
            bbox=dict(boxstyle='round,pad=0.3', fc='#fee2e2', ec='#ef4444', alpha=0.88))
    ax.text(xlim[0] * 0.94, ylim[0] * 0.90, f"Low-Low (LL)\nn={qc['LL_neg_neg']:,}", ha='left', va='bottom',
            fontsize=9.5, fontweight='bold', color='#1e3a8a',
            bbox=dict(boxstyle='round,pad=0.3', fc='#dbeafe', ec='#3b82f6', alpha=0.88))
    ax.text(xlim[1] * 0.94, ylim[0] * 0.90, f"High-Low (HL)\nn={qc['HL_pos_neg']:,}", ha='right', va='bottom',
            fontsize=9, fontweight='bold', color='#9a3412',
            bbox=dict(boxstyle='round,pad=0.3', fc='#ffedd5', ec='#f97316', alpha=0.85))
    ax.text(xlim[0] * 0.94, ylim[1] * 0.90, f"Low-High (LH)\nn={qc['LH_neg_pos']:,}", ha='left', va='top',
            fontsize=9, fontweight='bold', color='#0369a1',
            bbox=dict(boxstyle='round,pad=0.3', fc='#e0f2fe', ec='#0ea5e9', alpha=0.85))

    info_text = (
        f"Global Moran's I = {stats['moran_i']:.6f}\n"
        f"E[I] = {stats['expected_i']:.6f}\n"
        f"Z-score (rand) = {stats['z_score_randomization']:.2f}\n"
        f"Z-score (perm) = {stats['z_score_permutation']:.2f}\n"
        f"p-value (999 perm) = {stats['p_value_permutation_two_sided']:.4f}\n"
        f"Matriks = Queen (row-std), n = {stats['n_observations']:,}"
    )
    ax.text(
        0.02,
        0.52,
        info_text,
        transform=ax.transAxes,
        fontsize=8.8,
        va='center',
        ha='left',
        bbox=dict(boxstyle='round,pad=0.45', fc='white', ec='#475569', alpha=0.92),
    )

    ax.set_xlabel('Nilai V WP-AHP Terstandardisasi ($z_i$)', fontsize=11)
    ax.set_ylabel('Spatial Lag ($W z_i$)', fontsize=11)
    ax.set_title(title, fontsize=12, fontweight='bold', pad=12)
    ax.legend(loc='upper center', frameon=True, facecolor='white', framealpha=0.9)
    ax.grid(True, linestyle=':', alpha=0.35)
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path
