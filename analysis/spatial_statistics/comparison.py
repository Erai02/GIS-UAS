"""Tahap 9 — Agregasi LISA per Kelurahan, Perbandingan PCA vs LISA, dan Moran Eksploratif 11 Kelurahan.

Memastikan unit analisis disamakan (agregasi raster LISA 10m ke 11 kelurahan) sebelum
dibandingkan dengan hasil PCA & clustering PC1 pada 11 kelurahan.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import geopandas as gpd
import libpysal
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import sparse

from moran_global import compute_global_moran
from lisa import compute_local_moran


def aggregate_lisa_by_kelurahan(
    cells_df: pd.DataFrame,
    cluster_fdr: np.ndarray,
    cluster_raw: np.ndarray,
    local_i: np.ndarray,
) -> pd.DataFrame:
    """Agregasikan hasil LISA (FDR dan raw) per 11 kelurahan pada unit sel raster valid."""
    df = pd.DataFrame({
        'kode_kel': cells_df['kode_kel'].values,
        'kelurahan': cells_df['kelurahan'].values,
        'wp_ahp_V': cells_df['wp_ahp_V'].values,
        'wp_ahp_class': cells_df['wp_ahp_class'].values,
        'lisa_fdr': cluster_fdr,
        'lisa_raw': cluster_raw,
        'local_i': local_i,
    })

    rows = []
    for (kode, kel), g in df.groupby(['kode_kel', 'kelurahan'], sort=True):
        n = len(g)
        fdr_counts = {c: int(np.sum(g['lisa_fdr'] == c)) for c in range(5)}
        raw_counts = {c: int(np.sum(g['lisa_raw'] == c)) for c in range(5)}
        cls_str = g['wp_ahp_class'].astype(str).str.strip().str.casefold()
        pct_tinggi = 100.0 * float(cls_str.isin({'3', 'tinggi'}).sum()) / n
        # Dominant significant FDR category (or Tidak signifikan if none/minority)
        sig_fdr_n = n - fdr_counts[0]
        if fdr_counts[1] >= max(fdr_counts[2], fdr_counts[3], fdr_counts[4]) and fdr_counts[1] > 0:
            dom_sig = 'Hotspot (HH)'
        elif fdr_counts[2] > 0:
            dom_sig = 'Coldspot (LL)'
        else:
            dom_sig = 'Tidak ada klaster signifikan'
        rows.append({
            'kode_kel': kode,
            'kelurahan': kel,
            'piksel_valid': int(n),
            'luas_ha': round(n * 0.01, 2),
            'mean_wp_ahp_V': float(g['wp_ahp_V'].mean()),
            'pct_wp_tinggi': round(pct_tinggi, 2),
            'mean_local_i': round(float(g['local_i'].mean()), 4),
            # FDR proportions
            'fdr_hh_px': fdr_counts[1],
            'fdr_ll_px': fdr_counts[2],
            'fdr_hl_px': fdr_counts[3],
            'fdr_lh_px': fdr_counts[4],
            'fdr_ns_px': fdr_counts[0],
            'pct_fdr_hh': round(100.0 * fdr_counts[1] / n, 2),
            'pct_fdr_ll': round(100.0 * fdr_counts[2] / n, 2),
            'pct_fdr_hl': round(100.0 * fdr_counts[3] / n, 2),
            'pct_fdr_lh': round(100.0 * fdr_counts[4] / n, 2),
            'pct_fdr_ns': round(100.0 * fdr_counts[0] / n, 2),
            # Raw p < 0.05 proportions
            'pct_raw_hh': round(100.0 * raw_counts[1] / n, 2),
            'pct_raw_ll': round(100.0 * raw_counts[2] / n, 2),
            'pct_raw_hl': round(100.0 * raw_counts[3] / n, 2),
            'pct_raw_lh': round(100.0 * raw_counts[4] / n, 2),
            'pct_raw_ns': round(100.0 * raw_counts[0] / n, 2),
            'dominasi_lisa_fdr': dom_sig,
            'pct_signifikan_fdr': round(100.0 * sig_fdr_n / n, 2),
        })
    return pd.DataFrame(rows).sort_values('kode_kel').reset_index(drop=True)


def run_exploratory_kelurahan_moran(kel_gdf: gpd.GeoDataFrame, value_col: str = 'mean_wp_ahp_V', seed: int = 42) -> dict[str, Any]:
    """Eksperimen eksploratif terpisah: Global Moran's I & LISA pada 11 poligon kelurahan (Queen contiguity).

    TIDAK menggantikan analisis LISA raster 87.421 sel utama.
    """
    gdf = kel_gdf.sort_values('kode_kel').reset_index(drop=True)
    w_q = libpysal.weights.Queen.from_dataframe(gdf, use_index=False, silence_warnings=True)
    w_q.transform = 'R'
    w_sparse = sparse.csr_matrix(w_q.sparse, dtype=np.float64)
    vals = gdf[value_col].to_numpy(dtype=np.float64)
    g_res = compute_global_moran(vals, w_sparse, permutations=999, seed=seed, alpha=0.05)
    l_res = compute_local_moran(vals, w_sparse, permutations=999, seed=seed, alpha=0.05)
    g_clean = {k: v for k, v in g_res.items() if k != '_arrays'}
    l_clean = {k: v for k, v in l_res.items() if k != '_arrays'}
    return {
        'status': 'eksploratif_terpisah_11_poligon_kelurahan_bukan_pengganti_raster_utama',
        'n_kelurahan': int(len(gdf)),
        'variable': value_col,
        'global_moran': g_clean,
        'lisa_summary': l_clean,
    }


def build_pca_lisa_comparison(
    lisa_kel_df: pd.DataFrame,
    pca_cluster_df: pd.DataFrame,
    raw_kel_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Gabungkan agregasi LISA kelurahan dengan skor PCA & klaster PC1 untuk perbandingan 11 kelurahan."""
    m = lisa_kel_df.merge(
        pca_cluster_df[['kode_kel', 'PC1', 'PC2', 'cluster_pc1_id', 'cluster_pc1_label', 'cluster_pc1_desc']],
        on='kode_kel',
        how='inner',
    ).merge(
        raw_kel_df[['kode_kel', 'mean_c1_dist_m', 'kepadatan_jiwa_per_km2', 'mean_c3_dist_m', 'pct_terbangun', 'mean_c5_dist_m']],
        on='kode_kel',
        how='inner',
    )

    # Spearman correlations between PC1 and LISA hotspot/coldspot & WP Tinggi (safe against NaN)
    def safe_spearman(s1: pd.Series, s2: pd.Series) -> float | None:
        if s1.nunique() <= 1 or s2.nunique() <= 1:
            return None
        val = float(s1.corr(s2, method='spearman'))
        return round(val, 4) if np.isfinite(val) else None

    corr_pc1_hh = safe_spearman(m['PC1'], m['pct_fdr_hh'])
    corr_pc1_ll = safe_spearman(m['PC1'], m['pct_fdr_ll'])
    corr_pc1_v = safe_spearman(m['PC1'], m['mean_wp_ahp_V'])
    corr_pc1_tinggi = safe_spearman(m['PC1'], m['pct_wp_tinggi'])

    summary = {
        'n_kelurahan': int(len(m)),
        'unit_alignment': 'LISA raster 10m diagregasikan ke 11 kelurahan agar sebanding dengan unit PCA kelurahan.',
        'spearman_pc1_vs_pct_fdr_hh': corr_pc1_hh,
        'spearman_pc1_vs_pct_fdr_ll': corr_pc1_ll,
        'spearman_pc1_vs_mean_wp_ahp_V': corr_pc1_v,
        'spearman_pc1_vs_pct_wp_tinggi': corr_pc1_tinggi,
        'top_hotspot_kelurahan': m.sort_values('pct_fdr_hh', ascending=False)[['kelurahan', 'PC1', 'cluster_pc1_label', 'pct_fdr_hh', 'pct_wp_tinggi']].head(3).to_dict(orient='records'),
        'top_coldspot_kelurahan': m.sort_values('pct_fdr_ll', ascending=False)[['kelurahan', 'PC1', 'cluster_pc1_label', 'pct_fdr_ll', 'pct_wp_tinggi']].head(3).to_dict(orient='records'),
    }
    return m, summary


def plot_pca_vs_lisa(comp_df: pd.DataFrame, out_path: Path) -> Path:
    """Visualisasi perbandingan skor PC1, klaster PCA, dan proporsi Hotspot/Coldspot LISA per kelurahan."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = comp_df.sort_values('PC1', ascending=True).reset_index(drop=True)
    y = np.arange(len(df))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.8), dpi=220, sharey=True)

    # Left: PC1 score colored by PC1 cluster
    palette = {1: '#f97316', 2: '#0ea5e9', 3: '#10b981', 4: '#8b5cf6'}
    bar_colors = [palette.get(int(c), '#64748b') for c in df['cluster_pc1_id']]
    ax1.barh(y, df['PC1'], color=bar_colors, edgecolor='#0f172a', linewidth=0.6)
    ax1.axvline(0, color='#334155', linestyle='--', linewidth=1.0)
    for i, r in df.iterrows():
        offset = 0.08 if r['PC1'] >= 0 else -0.08
        ha = 'left' if r['PC1'] >= 0 else 'right'
        ax1.text(r['PC1'] + offset, i, f"{r['PC1']:+.2f} ({r['cluster_pc1_label'].split()[0]})", va='center', ha=ha, fontsize=8.3)
    ax1.set_yticks(y)
    ax1.set_yticklabels(df['kelurahan'], fontsize=9.5, fontweight='bold')
    ax1.set_xlabel('Skor PC1 (Indikator C1–C5 Terstandardisasi)')
    ax1.set_title('Skor PC1 & Klaster PCA per Kelurahan', fontsize=11, fontweight='bold')
    ax1.grid(axis='x', linestyle=':', alpha=0.4)

    # Right: Stacked LISA FDR proportions
    p_hh = df['pct_fdr_hh'].to_numpy()
    p_ll = df['pct_fdr_ll'].to_numpy()
    p_hl = df['pct_fdr_hl'].to_numpy()
    p_lh = df['pct_fdr_lh'].to_numpy()
    p_ns = df['pct_fdr_ns'].to_numpy()
    ax2.barh(y, p_hh, color='#dc2626', label='High-High (Hotspot)')
    ax2.barh(y, p_ll, left=p_hh, color='#2563eb', label='Low-Low (Coldspot)')
    ax2.barh(y, p_hl, left=p_hh + p_ll, color='#f472b6', label='High-Low (Outlier)')
    ax2.barh(y, p_lh, left=p_hh + p_ll + p_hl, color='#93c5fd', label='Low-High (Outlier)')
    ax2.barh(y, p_ns, left=p_hh + p_ll + p_hl + p_lh, color='#d1d5db', label='Tidak Signifikan')
    ax2.set_xlim(0, 100)
    ax2.set_xlabel('Proporsi Piksel LISA Terkoreksi FDR (%)')
    ax2.set_title('Komposisi LISA (FDR q < 0,05) per Kelurahan', fontsize=11, fontweight='bold')
    ax2.legend(loc='lower right', fontsize=8.2, frameon=True, facecolor='white', framealpha=0.92)
    ax2.grid(axis='x', linestyle=':', alpha=0.4)

    fig.suptitle('Perbandingan Hasil PCA (Klaster PC1) vs Agregasi LISA Raster pada 11 Kelurahan Klojen', fontsize=12.5, fontweight='bold')
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path
