"""Tahap 10 — Visualisasi Confusion Matrix (Tutupan Lahan RF/SVM & Weighted Product AHP/Entropy) & Profil Error."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def _draw_cm(ax, cm: np.ndarray, labels: list[str], title: str, cmap: str = 'Blues'):
    im = ax.imshow(cm, interpolation='nearest', cmap=cmap)
    ax.set_title(title, fontsize=10, fontweight='bold', pad=8)
    ticks = np.arange(len(labels))
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xticklabels(labels, fontsize=8.5, rotation=15, ha='right')
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.set_xlabel('Kelas Prediksi', fontsize=9)
    ax.set_ylabel('Kelas Aktual (Survei)', fontsize=9)
    thresh = cm.max() / 2.0 if cm.max() > 0 else 0.5
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            val = int(cm[i, j])
            ax.text(j, i, str(val), ha='center', va='center', fontsize=11, fontweight='bold',
                    color='white' if val > thresh else '#0f172a')
    return im


def plot_tahap10_figures(lc_res: dict[str, Any], wp_res: dict[str, Any], err_csv: Path, out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Landcover RF vs SVM Confusion Matrices (Tier 1 & Tier 2)
    lc_labels = ['1·Terbangun', '2·Vegetasi', '3·Lahan Terbuka']
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 9.5), dpi=220)
    specs = [
        (axes[0, 0], lc_res['tier1_strict_gps_le10m']['random_forest'], 'RF — Tier 1 (n=15, GPS ≤ 10 m)'),
        (axes[0, 1], lc_res['tier1_strict_gps_le10m']['svm'], 'SVM — Tier 1 (n=15, GPS ≤ 10 m)'),
        (axes[1, 0], lc_res['tier2_inclusive_gps_le20m']['random_forest'], 'RF — Tier 2 (n=19, GPS ≤ 20 m)'),
        (axes[1, 1], lc_res['tier2_inclusive_gps_le20m']['svm'], 'SVM — Tier 2 (n=19, GPS ≤ 20 m)'),
    ]
    for ax, m, ttl in specs:
        cm = np.asarray(m['confusion_matrix'], dtype=int)
        oa = m['overall_accuracy'] * 100.0 if m['overall_accuracy'] is not None else 0.0
        kp = m['cohen_kappa'] if m['cohen_kappa'] is not None else float('nan')
        _draw_cm(ax, cm, lc_labels, f"{ttl}\nOA={oa:.2f}% | Kappa={kp:.4f}", cmap='Blues')

    p_lc = out_dir / '01-cm-landcover-rf-vs-svm.png'
    fig.suptitle(
        'Confusion Matrix Evaluasi Tutupan Lahan Sementara (RF vs SVM)\n'
        'Status: Sementara (Konfirmasi Foto Manusia 0/101; Kelas 3 Lahan Terbuka = 0 Sampel Aktual)',
        fontsize=11.5, fontweight='bold',
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(p_lc, dpi=220)
    plt.close(fig)

    # 2. WP-AHP vs WP-Entropy Confusion Matrices (n=95)
    wp_labels = ['1·Rendah', '2·Sedang', '3·Tinggi']
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 5.2), dpi=220)
    ahp_m = wp_res['wp_ahp']['metrics']
    ent_m = wp_res['wp_entropy']['metrics']
    _draw_cm(
        ax1,
        np.asarray(ahp_m['confusion_matrix'], dtype=int),
        wp_labels,
        f"WP-AHP (n={ahp_m['n_observations']})\nOA={ahp_m['overall_accuracy']*100:.2f}% | κ={ahp_m['cohen_kappa']:.4f} | κ_w={ahp_m['weighted_kappa_quadratic']:.4f}",
        cmap='Greens',
    )
    _draw_cm(
        ax2,
        np.asarray(ent_m['confusion_matrix'], dtype=int),
        wp_labels,
        f"WP-Entropy (n={ent_m['n_observations']})\nOA={ent_m['overall_accuracy']*100:.2f}% | κ={ent_m['cohen_kappa']:.4f} | κ_w={ent_m['weighted_kappa_quadratic']:.4f}",
        cmap='Oranges',
    )
    p_wp = out_dir / '02-cm-wp-ahp-vs-entropy.png'
    fig.suptitle(
        'Confusion Matrix Evaluasi Kesesuaian Weighted Product (n = 95 Kandidat Survei Tahap 4.1)\n'
        'Status: Sementara (Menunggu Konfirmasi Foto Manusia)',
        fontsize=11.5, fontweight='bold',
    )
    fig.tight_layout(rect=[0, 0, 1, 0.90])
    fig.savefig(p_wp, dpi=220)
    plt.close(fig)

    # 3. Error breakdown by kelurahan
    by_kel = pd.DataFrame(wp_res['error_analysis_summary']['by_kelurahan']).sort_values('ahp_oa_pct', ascending=True)
    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=220)
    y = np.arange(len(by_kel))
    h = 0.36
    ax.barh(y - h / 2, by_kel['ahp_oa_pct'], height=h, color='#15803d', label='WP-AHP Kecocokan (%)')
    ax.barh(y + h / 2, by_kel['ent_oa_pct'], height=h, color='#ea580c', label='WP-Entropy Kecocokan (%)')
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['kelurahan_spasial']} (n={int(r['n_titik'])})" for _, r in by_kel.iterrows()], fontsize=9)
    ax.set_xlim(0, 105)
    ax.set_xlabel('Persentase Kecocokan Kelas terhadap Penilaian Survei (%)')
    ax.set_title('Distribusi Kecocokan Prediksi WP-AHP & WP-Entropy per Kelurahan (n = 95)', fontsize=11, fontweight='bold')
    ax.legend(loc='lower right')
    ax.grid(axis='x', linestyle=':', alpha=0.4)
    p_err = out_dir / '03-wp-error-profile.png'
    fig.tight_layout()
    fig.savefig(p_err, dpi=220)
    plt.close(fig)

    return {
        'cm_landcover': str(p_lc),
        'cm_wp': str(p_wp),
        'wp_error_profile': str(p_err),
    }
