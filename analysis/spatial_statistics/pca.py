"""Tahap 9 — Principal Component Analysis (PCA) pada 11 Kelurahan Kecamatan Klojen.

Indikator utama yang dikunci sebelum melihat klaster (non-redundan, merepresentasikan C1–C5):
  1. mean_c1_dist_m          (C1: rata-rata jarak ke pusat aktivitas, meter)
  2. kepadatan_jiwa_per_km2  (C2: kepadatan penduduk agregat kelurahan, jiwa/km²)
  3. mean_c3_dist_m          (C3: rata-rata jarak ke jaringan jalan bermotor, meter)
  4. pct_terbangun           (C4: persentase tutupan lahan terbangun/kedap air, %)
  5. mean_c5_dist_m          (C5: rata-rata jarak ke persimpangan bermotor, meter)

Indikator yang dikecualikan secara eksplisit:
- mean_wp_ahp_S & mean_wp_ahp_V (proporsional satu sama lain dan merupakan keluaran WP, bukan indikator input)
- pct_kelas_rendah, pct_kelas_sedang, pct_kelas_tinggi (komposisional dan keluaran WP)
- pct_vegetasi (komplementer terhadap pct_terbangun)
- luas_km2, piksel_valid, mean_sens_freq, koordinat centroid

Konvensi tanda PC1:
  Arah eigenvector PCA bersifat arbitrer; PC1 diorientasikan secara konsisten agar loading
  `pct_terbangun` (atau indeks urban-aksesibilitas: +pct_terbangun +kepadatan -jarak) bernilai positif,
  dan seluruh loading + skor PC1 dicatat transparan.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

SELECTED_INDICATORS = [
    'mean_c1_dist_m',
    'kepadatan_jiwa_per_km2',
    'mean_c3_dist_m',
    'pct_terbangun',
    'mean_c5_dist_m',
]

INDICATOR_LABELS = {
    'mean_c1_dist_m': 'C1: Jarak Pusat Aktivitas (m)',
    'kepadatan_jiwa_per_km2': 'C2: Kepadatan Penduduk (jiwa/km²)',
    'mean_c3_dist_m': 'C3: Jarak Jalan Bermotor (m)',
    'pct_terbangun': 'C4: Persentase Area Terbangun (%)',
    'mean_c5_dist_m': 'C5: Jarak Persimpangan (m)',
}

EXCLUDED_INDICATORS = {
    'mean_wp_ahp_S': 'Keluaran WP (bukan indikator independen C1-C5) dan proporsional terhadap mean_wp_ahp_V.',
    'mean_wp_ahp_V': 'Keluaran WP (bukan indikator independen C1-C5) dan proporsional terhadap mean_wp_ahp_S.',
    'pct_kelas_rendah': 'Komposisional (jumlah=100%) dan merupakan keluaran klasifikasi WP.',
    'pct_kelas_sedang': 'Komposisional (jumlah=100%) dan merupakan keluaran klasifikasi WP.',
    'pct_kelas_tinggi': 'Komposisional (jumlah=100%) dan merupakan keluaran klasifikasi WP.',
    'pct_vegetasi': 'Hampir komplementer sempurna terhadap pct_terbangun (redundansi komposisional).',
    'luas_km2': 'Ukuran administratif, bukan indikator kriteria kesesuaian C1-C5.',
    'piksel_valid': 'Proporsional langsung terhadap luas_km2.',
    'mean_sens_freq': 'Metrik sensitivitas pasca-WP, bukan indikator kriteria C1-C5.',
}


def run_pca_kelurahan(
    df: pd.DataFrame,
    indicators: list[str] | None = None,
) -> dict[str, Any]:
    """Jalankan pemeriksaan data, standardisasi z-score, dan PCA pada 11 kelurahan."""
    cols = indicators or SELECTED_INDICATORS
    missing_cols = [c for c in cols if c not in df.columns]
    if missing_cols:
        raise ValueError(f'Kolom indikator tidak ditemukan: {missing_cols}')

    x_df = df[cols].copy()
    missing_counts = {c: int(x_df[c].isna().sum()) for c in cols}
    if any(v > 0 for v in missing_counts.values()):
        raise ValueError(f'Terdapat missing values pada indikator PCA: {missing_counts}')

    x = x_df.to_numpy(dtype=np.float64)
    stds_raw = np.std(x, axis=0, ddof=0)
    const_cols = [c for c, s in zip(cols, stds_raw) if s <= 1e-12]
    if const_cols:
        raise ValueError(f'Indikator konstan ditemukan: {const_cols}')

    scaler = StandardScaler()
    x_std = scaler.fit_transform(x)

    # Outlier check (|z| > 2.5)
    outliers = []
    kel_names = df['kelurahan'].tolist() if 'kelurahan' in df.columns else [str(i) for i in range(len(df))]
    for i, kname in enumerate(kel_names):
        for j, cname in enumerate(cols):
            if abs(x_std[i, j]) > 2.5:
                outliers.append({'kelurahan': kname, 'indicator': cname, 'z_score': round(float(x_std[i, j]), 4)})

    corr_mat = np.corrcoef(x_std, rowvar=False)

    pca = PCA(n_components=len(cols))
    scores = pca.fit_transform(x_std)
    components = pca.components_.copy()  # shape (n_comp, n_features)
    eigenvalues = pca.explained_variance_.copy()
    evr = pca.explained_variance_ratio_.copy()
    cum_evr = np.cumsum(evr)

    # Orient PC1 consistently: urban density/built-up positive, distances negative
    # Compute projection onto reference vector [-1, +1, -1, +1, -1] (when default 5 indicators used)
    if cols == SELECTED_INDICATORS:
        ref_dir = np.array([-1.0, 1.0, -1.0, 1.0, -1.0])
        if float(np.dot(components[0], ref_dir)) < 0:
            components[0] *= -1.0
            scores[:, 0] *= -1.0
            pc1_sign_note = (
                'PC1 dibalik tandanya secara konsisten agar arah positif merepresentasikan '
                'kepadatan penduduk & area terbangun lebih tinggi serta jarak ke jalan/persimpangan/POI lebih dekat.'
            )
        else:
            pc1_sign_note = (
                'PC1 sudah searah dengan orientasi referensi (kepadatan & terbangun positif, jarak lebih dekat positif).'
            )
    else:
        pc1_sign_note = 'Orientasi PC1 standar (indikator kustom).'

    # Loadings = eigenvector * sqrt(eigenvalue) (correlation between standardized variables and PCs)
    # Also report unit-norm eigenvector weights
    eigenvectors_df = pd.DataFrame(
        components.T,
        index=cols,
        columns=[f'PC{i+1}' for i in range(len(cols))],
    )
    corr_loadings = components.T * np.sqrt(eigenvalues * (len(df) - 1.0) / len(df))
    loadings_df = pd.DataFrame(
        corr_loadings,
        index=cols,
        columns=[f'PC{i+1}' for i in range(len(cols))],
    )

    scores_df = pd.DataFrame({
        'kode_kel': df['kode_kel'].values if 'kode_kel' in df.columns else [f'K{i+1}' for i in range(len(df))],
        'kelurahan': kel_names,
    })
    for i in range(len(cols)):
        scores_df[f'PC{i+1}'] = scores[:, i]

    scaling_params = {
        c: {
            'mean': float(scaler.mean_[j]),
            'std_pop': float(scaler.scale_[j]),
            'min': float(x[:, j].min()),
            'max': float(x[:, j].max()),
        }
        for j, c in enumerate(cols)
    }

    return {
        'n_units': int(len(df)),
        'unit_analisis': 'kelurahan',
        'status_interpretasi': 'eksploratif_sampel_kecil_11_kelurahan',
        'selected_indicators': cols,
        'excluded_indicators': EXCLUDED_INDICATORS,
        'missing_counts': missing_counts,
        'outliers_abs_z_gt_2_5': outliers,
        'scaling_params': scaling_params,
        'correlation_matrix': {
            c: {c2: round(float(corr_mat[i, j]), 4) for j, c2 in enumerate(cols)}
            for i, c in enumerate(cols)
        },
        'eigenvalues': [float(v) for v in eigenvalues],
        'explained_variance_ratio': [float(v) for v in evr],
        'cumulative_explained_variance': [float(v) for v in cum_evr],
        'kaiser_n_components_gt1': int(np.sum(eigenvalues > 1.0)),
        'pc1_sign_convention': pc1_sign_note,
        'eigenvectors': eigenvectors_df.round(6).to_dict(),
        'loadings_correlation': loadings_df.round(6).to_dict(),
        'scores_df': scores_df,
        'eigenvectors_df': eigenvectors_df,
        'loadings_df': loadings_df,
        'x_std': x_std,
    }


def plot_pca_diagnostics(pca_res: dict[str, Any], out_dir: Path) -> dict[str, str]:
    """Buat scree plot + cumulative explained variance dan loading/biplot PC1–PC2."""
    out_dir.mkdir(parents=True, exist_ok=True)
    evr = np.array(pca_res['explained_variance_ratio']) * 100.0
    cum = np.array(pca_res['cumulative_explained_variance']) * 100.0
    eig = np.array(pca_res['eigenvalues'])
    pcs = [f'PC{i+1}' for i in range(len(evr))]

    # 1. Scree + Cumulative Explained Variance
    p_scree = out_dir / '03-pca-scree-variance.png'
    fig, ax1 = plt.subplots(figsize=(8.8, 5.4), dpi=220)
    x_pos = np.arange(len(pcs))
    bars = ax1.bar(x_pos, evr, width=0.55, color='#2563eb', alpha=0.85, label='Explained Variance (%)')
    ax1.plot(x_pos, cum, color='#dc2626', marker='o', linewidth=2.2, label='Cumulative Variance (%)')
    for i, (v, c, ev) in enumerate(zip(evr, cum, eig)):
        ax1.text(i, v + 1.5, f'{v:.1f}%\n(λ={ev:.2f})', ha='center', va='bottom', fontsize=8.5, color='#1e3a8a')
        ax1.text(i, min(c + 2.5, 104), f'{c:.1f}%', ha='center', va='bottom', fontsize=8.5, color='#991b1b')
    ax1.axhline(80.0, color='#64748b', linestyle='--', linewidth=1.0, label='Acuan 80% variansi kumulatif')
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(pcs)
    ax1.set_ylim(0, 112)
    ax1.set_ylabel('Persentase Variansi Dijelaskan (%)')
    ax1.set_title('PCA Scree Plot & Cumulative Explained Variance (11 Kelurahan, 5 Indikator C1–C5)', fontsize=11.5, fontweight='bold')
    ax1.legend(loc='center right', frameon=True)
    ax1.grid(axis='y', linestyle=':', alpha=0.4)
    fig.tight_layout()
    fig.savefig(p_scree, dpi=220)
    plt.close(fig)

    # 2. Biplot PC1 vs PC2 (kelurahan scores + scaled indicator loadings)
    p_biplot = out_dir / '04-pca-biplot-loadings.png'
    scores_df = pca_res['scores_df']
    eig_df = pca_res['eigenvectors_df']
    fig, ax = plt.subplots(figsize=(9.2, 7.2), dpi=220)
    pc1 = scores_df['PC1'].to_numpy()
    pc2 = scores_df['PC2'].to_numpy()
    ax.axhline(0, color='#94a3b8', linestyle='--', linewidth=0.9)
    ax.axvline(0, color='#94a3b8', linestyle='--', linewidth=0.9)

    ax.scatter(pc1, pc2, s=85, c='#0f766e', edgecolors='#0f172a', linewidths=0.8, zorder=4, label='Kelurahan (n=11)')
    for _, r in scores_df.iterrows():
        ax.annotate(
            r['kelurahan'],
            (r['PC1'], r['PC2']),
            xytext=(6, 5),
            textcoords='offset points',
            fontsize=9,
            fontweight='bold',
            color='#0f172a',
        )

    # Scale arrows cleanly to score spread
    scale_x = max(abs(pc1).max(), 1.0) * 0.85
    scale_y = max(abs(pc2).max(), 1.0) * 0.85
    for ind in pca_res['selected_indicators']:
        lx = float(eig_df.loc[ind, 'PC1']) * scale_x
        ly = float(eig_df.loc[ind, 'PC2']) * scale_y
        ax.arrow(0, 0, lx, ly, color='#dc2626', width=0.025, head_width=0.14, alpha=0.82, length_includes_head=True, zorder=3)
        short = ind.replace('mean_', '').replace('_jiwa_per_km2', '')
        ax.text(lx * 1.10, ly * 1.10, f"{short}\n({eig_df.loc[ind, 'PC1']:+.2f}, {eig_df.loc[ind, 'PC2']:+.2f})",
                fontsize=8.2, color='#991b1b', ha='center', va='center',
                bbox=dict(boxstyle='round,pad=0.2', fc='#fff1f2', ec='#fda4af', alpha=0.85))

    ax.set_xlabel(f"PC1 ({evr[0]:.2f}% variansi)", fontsize=11)
    ax.set_ylabel(f"PC2 ({evr[1]:.2f}% variansi)", fontsize=11)
    ax.set_title('PCA Biplot 11 Kelurahan Kecamatan Klojen (PC1 vs PC2 + Vektor Loading)', fontsize=11.5, fontweight='bold')
    ax.grid(True, linestyle=':', alpha=0.35)
    ax.legend(loc='upper left', frameon=True)
    fig.tight_layout()
    fig.savefig(p_biplot, dpi=220)
    plt.close(fig)

    return {'scree_plot': str(p_scree), 'biplot': str(p_biplot)}
