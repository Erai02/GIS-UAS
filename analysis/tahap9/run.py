"""Orchestrator Tahap 9 — Autokorelasi Spasial (Global Moran's I & LISA), FDR, PCA, dan Clustering.

Menggunakan cache berbasis checksum input (wp-ahp-V.tif, prep_tahap9_moran_cells.csv.gz,
prep_tahap9_pca_kelurahan.csv, parameter permutasi/seed/alpha). Perubahan parameter atau input
membatalkan cache secara otomatis.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
import pyogrio
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/spatial_statistics'))

from weights import build_grid_contiguity  # noqa: E402
from moran_global import compute_global_moran, plot_moran_scatterplot  # noqa: E402
from lisa import (  # noqa: E402
    CLUSTER_NODATA,
    LISA_COLORS,
    LISA_LABELS,
    compute_local_moran,
    write_lisa_rasters,
)
from pca import SELECTED_INDICATORS, plot_pca_diagnostics, run_pca_kelurahan  # noqa: E402
from clustering import evaluate_pc1_clustering  # noqa: E402
from comparison import (  # noqa: E402
    aggregate_lisa_by_kelurahan,
    build_pca_lisa_comparison,
    plot_pca_vs_lisa,
    run_exploratory_kelurahan_moran,
)

WP_DIR = ROOT / 'data/processed/wp'
OUT_DIR = ROOT / 'data/processed/spatial_stats'
EVIDENCE_DIR = ROOT / 'evidence/tahap9'
MANIFEST_PATH = OUT_DIR / 'tahap9_manifest.json'

PERMUTATIONS = 999
SEED = 42
ALPHA = 0.05


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def plot_lisa_maps(
    fdr_tif: Path,
    raw_tif: Path,
    kel_gdf: gpd.GeoDataFrame,
    lisa_stats: dict[str, Any],
    out_path: Path,
) -> Path:
    """Visualisasi peta LISA berdampingan (Terkoreksi FDR vs Tanpa Koreksi) dengan simbologi standar."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmap = ListedColormap([LISA_COLORS[i] for i in range(5)])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5, 4.5], cmap.N)

    fig, axes = plt.subplots(1, 2, figsize=(13.2, 7.6), dpi=220)
    panels = [
        (axes[0], fdr_tif, f"LISA Terkoreksi FDR (Benjamini–Hochberg, q < {ALPHA})\nSignifikan: {lisa_stats['n_significant_fdr']:,} sel ({lisa_stats['pct_significant_fdr']:.2f}%)"),
        (axes[1], raw_tif, f"LISA Tanpa Koreksi (p-value lokal < {ALPHA}, Referensi Tambahan)\nSignifikan: {lisa_stats['n_significant_raw']:,} sel ({lisa_stats['pct_significant_raw']:.2f}%)"),
    ]
    for ax, tif_path, title in panels:
        with rasterio.open(tif_path) as ds:
            arr = ds.read(1)
            b = ds.bounds
            extent = [b.left, b.right, b.bottom, b.top]
        masked = np.ma.masked_where(arr == CLUSTER_NODATA, arr)
        ax.imshow(masked, cmap=cmap, norm=norm, extent=extent, origin='upper', interpolation='nearest')
        kel_gdf.boundary.plot(ax=ax, color='#1e293b', linewidth=0.75, alpha=0.85)
        ax.set_title(title, fontsize=10.5, fontweight='bold')
        ax.set_xlabel('Easting EPSG:32749 (m)', fontsize=8.5)
        ax.set_ylabel('Northing EPSG:32749 (m)', fontsize=8.5)
        ax.tick_params(labelsize=7.5)
        ax.set_aspect('equal')

    legend_handles = [
        Patch(facecolor=LISA_COLORS[1], edgecolor='#334155', label='1 · High-High (Hotspot)'),
        Patch(facecolor=LISA_COLORS[2], edgecolor='#334155', label='2 · Low-Low (Coldspot)'),
        Patch(facecolor=LISA_COLORS[3], edgecolor='#334155', label='3 · High-Low (Spatial Outlier)'),
        Patch(facecolor=LISA_COLORS[4], edgecolor='#334155', label='4 · Low-High (Spatial Outlier)'),
        Patch(facecolor=LISA_COLORS[0], edgecolor='#334155', label='0 · Tidak signifikan'),
    ]
    fig.legend(handles=legend_handles, loc='lower center', ncol=5, frameon=True, fontsize=9, bbox_to_anchor=(0.5, 0.01))
    fig.suptitle("Peta Klaster Local Moran's I (LISA) Nilai V WP-AHP — Kecamatan Klojen (Queen Contiguity, 999 Permutasi)", fontsize=12, fontweight='bold', y=0.98)
    fig.tight_layout(rect=[0, 0.055, 1, 0.95])
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path


def run_tahap9(force: bool = False) -> dict[str, Any]:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    cells_path = WP_DIR / 'prep_tahap9_moran_cells.csv.gz'
    ref_v_tif = WP_DIR / 'ahp/wp-ahp-V.tif'
    pca_csv = WP_DIR / 'prep_tahap9_pca_kelurahan.csv'
    pca_gpkg = WP_DIR / 'prep_tahap9_pca_kelurahan.gpkg'

    for req in (cells_path, ref_v_tif, pca_csv, pca_gpkg):
        if not req.is_file():
            raise FileNotFoundError(f'Artefak input Tahap 8 tidak ditemukan: {req}')

    cache_key = {
        'version': 'tahap9-v1',
        'cells_sha256': sha256_file(cells_path),
        'ref_v_tif_sha256': sha256_file(ref_v_tif),
        'pca_csv_sha256': sha256_file(pca_csv),
        'weights_mode': 'queen',
        'permutations': PERMUTATIONS,
        'seed': SEED,
        'alpha': ALPHA,
        'pca_indicators': SELECTED_INDICATORS,
    }
    if not force and MANIFEST_PATH.is_file():
        old = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
        required_out = [
            OUT_DIR / 'lisa-local-I.tif',
            OUT_DIR / 'lisa-pvalue.tif',
            OUT_DIR / 'lisa-qvalue-fdr.tif',
            OUT_DIR / 'lisa-cluster-raw.tif',
            OUT_DIR / 'lisa-cluster-fdr.tif',
            OUT_DIR / 'moran-spatial-lag.tif',
            OUT_DIR / 'pca_kelurahan_results.csv',
            OUT_DIR / 'pca_lisa_comparison_11_kelurahan.csv',
        ]
        if old.get('cache_key') == cache_key and all(p.is_file() for p in required_out):
            print('Tahap 9 cache valid (input & parameter identik) -> melewati komputasi ulang.')
            return old

    # 1. Load & verify 87,421 valid WP-AHP V cells
    cells_df = pd.read_csv(cells_path)
    n_cells = len(cells_df)
    if cells_df['cell_id'].nunique() != n_cells:
        raise ValueError('cell_id tidak unik pada prep_tahap9_moran_cells.csv.gz')
    vals = cells_df['wp_ahp_V'].to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(vals)):
        raise ValueError('Ditemukan nilai wp_ahp_V non-finite')
    rows = cells_df['row_0'].to_numpy(dtype=np.int64)
    cols = cells_df['col_0'].to_numpy(dtype=np.int64)

    # Cross-check against wp-ahp-V.tif
    with rasterio.open(ref_v_tif) as ds:
        v_arr = ds.read(1)
        tif_vals = v_arr[rows, cols]
        max_diff = float(np.max(np.abs(tif_vals - vals)))
        if max_diff > 1e-12:
            raise ValueError(f'Ketidaksesuaian nilai V antara CSV dan wp-ahp-V.tif: max_diff={max_diff}')

    print(f'[Tahap 9] Data sel valid terverifikasi: n={n_cells:,}, CRS=EPSG:32749, max_diff_tif={max_diff:.2e}')

    # 2. Build sparse Queen contiguity matrix (group baseline)
    t_w = time.perf_counter()
    w_res = build_grid_contiguity(rows, cols, mode='queen')
    print(
        f"[Tahap 9] Matriks bobot Queen sparse selesai ({time.perf_counter()-t_w:.2f}s): "
        f"links={w_res.diagnostics['n_directed_links']:,}, mean_nb={w_res.diagnostics['mean_neighbors']:.3f}, "
        f"islands={w_res.diagnostics['n_islands']}, components={w_res.diagnostics['n_connected_components']}"
    )

    # 3. Global Moran's I (999 perms, seed=42) + Scatterplot
    t_g = time.perf_counter()
    g_res = compute_global_moran(vals, w_res.w_row, permutations=PERMUTATIONS, seed=SEED, alpha=ALPHA)
    g_arrays = g_res.pop('_arrays')
    scatter_png = plot_moran_scatterplot(
        g_arrays['z_std'],
        g_arrays['lag_z_std'],
        g_res,
        EVIDENCE_DIR / '01-moran-scatterplot.png',
    )
    print(
        f"[Tahap 9] Global Moran's I selesai ({time.perf_counter()-t_g:.2f}s): "
        f"I={g_res['moran_i']:.6f}, E[I]={g_res['expected_i']:.6f}, "
        f"z_rand={g_res['z_score_randomization']:.2f}, z_perm={g_res['z_score_permutation']:.2f}, "
        f"p_perm={g_res['p_value_permutation_two_sided']:.4f}"
    )

    # 4. Local Moran's I (LISA, 999 conditional perms, seed=42) + BH FDR + 6 canonical rasters
    t_l = time.perf_counter()
    l_res = compute_local_moran(vals, w_res.w_row, permutations=PERMUTATIONS, seed=SEED, alpha=ALPHA)
    l_arrays = l_res.pop('_arrays')
    raster_paths = write_lisa_rasters(ref_v_tif, rows, cols, l_arrays, OUT_DIR)
    print(
        f"[Tahap 9] LISA + FDR selesai ({time.perf_counter()-t_l:.2f}s): "
        f"sig_raw={l_res['n_significant_raw']:,} ({l_res['pct_significant_raw']:.2f}%), "
        f"sig_fdr={l_res['n_significant_fdr']:,} ({l_res['pct_significant_fdr']:.2f}%)"
    )

    kel_gdf = gpd.read_file(pca_gpkg, layer='pca_kelurahan').sort_values('kode_kel').reset_index(drop=True)
    lisa_map_png = plot_lisa_maps(
        Path(raster_paths['lisa_cluster_fdr']),
        Path(raster_paths['lisa_cluster_raw']),
        kel_gdf,
        l_res,
        EVIDENCE_DIR / '02-lisa-fdr-vs-raw.png',
    )

    # Save compressed per-cell LISA table (reusable for inspection & downstream tasks)
    cells_out = pd.DataFrame({
        'cell_id': cells_df['cell_id'].values,
        'row_0': rows,
        'col_0': cols,
        'kode_kel': cells_df['kode_kel'].values,
        'kelurahan': cells_df['kelurahan'].values,
        'wp_ahp_V': vals,
        'z_std': np.round(l_arrays['z_std'], 6),
        'spatial_lag_z': np.round(l_arrays['lag_z'], 6),
        'local_moran_i': np.round(l_arrays['local_i'], 6),
        'p_value_local': np.round(l_arrays['p_values'], 6),
        'q_value_fdr': np.round(l_arrays['q_values'], 6),
        'raw_quadrant': l_arrays['raw_quadrant'],
        'cluster_raw': l_arrays['cluster_raw'],
        'cluster_fdr': l_arrays['cluster_fdr'],
    })
    cells_lisa_gz = OUT_DIR / 'lisa_cells_results.csv.gz'
    cells_out.to_csv(cells_lisa_gz, index=False, compression='gzip')

    # 5. PCA on 11 kelurahan
    pca_raw_df = pd.read_csv(pca_csv).sort_values('kode_kel').reset_index(drop=True)
    pca_res = run_pca_kelurahan(pca_raw_df, indicators=SELECTED_INDICATORS)
    pca_plots = plot_pca_diagnostics(pca_res, EVIDENCE_DIR)
    print(
        f"[Tahap 9] PCA 11 kelurahan selesai: PC1={pca_res['explained_variance_ratio'][0]*100:.2f}%, "
        f"PC2={pca_res['explained_variance_ratio'][1]*100:.2f}%, "
        f"Cum(PC1+PC2)={pca_res['cumulative_explained_variance'][1]*100:.2f}%"
    )

    # 6. 1D Clustering on PC1 (k = 2..4)
    clust_res = evaluate_pc1_clustering(
        pca_res['scores_df'],
        pca_raw_df,
        SELECTED_INDICATORS,
        k_candidates=[2, 3, 4],
        seed=SEED,
    )
    print(
        f"[Tahap 9] Clustering PC1 selesai: selected k={clust_res['selected_k']} "
        f"(evaluasi k=2..4: {[(e['k'], round(e['silhouette_score'], 4)) for e in clust_res['k_evaluations']]})"
    )

    # 7. Aggregate raster LISA per kelurahan & Compare PCA vs LISA
    lisa_kel_df = aggregate_lisa_by_kelurahan(
        cells_df,
        l_arrays['cluster_fdr'],
        l_arrays['cluster_raw'],
        l_arrays['local_i'],
    )
    comp_df, comp_summary = build_pca_lisa_comparison(lisa_kel_df, clust_res['clustered_df'], pca_raw_df)
    pca_lisa_png = plot_pca_vs_lisa(comp_df, EVIDENCE_DIR / '05-pca-vs-lisa-kelurahan.png')

    # Exploratory 11-kelurahan polygon Moran's I (explicitly separate from main raster LISA)
    exploratory_kel_moran = run_exploratory_kelurahan_moran(kel_gdf, value_col='mean_wp_ahp_V', seed=SEED)

    # Save tabular & spatial outputs
    lisa_kel_csv = OUT_DIR / 'lisa_kelurahan_ringkasan.csv'
    lisa_kel_df.to_csv(lisa_kel_csv, index=False, encoding='utf-8-sig')

    pca_scores_csv = OUT_DIR / 'pca_kelurahan_results.csv'
    clust_res['clustered_df'].to_csv(pca_scores_csv, index=False, encoding='utf-8-sig')

    pca_loadings_csv = OUT_DIR / 'pca_loadings_eigenvectors.csv'
    load_out = pd.concat(
        [pca_res['eigenvectors_df'].add_prefix('eigvec_'), pca_res['loadings_df'].add_prefix('corr_loading_')],
        axis=1,
    )
    load_out.to_csv(pca_loadings_csv, index=True, encoding='utf-8-sig')

    comp_csv = OUT_DIR / 'pca_lisa_comparison_11_kelurahan.csv'
    comp_df.to_csv(comp_csv, index=False, encoding='utf-8-sig')

    # Save GeoPackage for QGIS & PostGIS (11 kelurahan joined with PCA + LISA summary)
    kel_merged_gdf = kel_gdf[['kode_kel', 'kelurahan', 'geometry']].merge(comp_df, on=['kode_kel', 'kelurahan'], how='inner')
    kel_gpkg = OUT_DIR / 'tahap9_kelurahan_pca_lisa.gpkg'
    pyogrio.write_dataframe(kel_merged_gdf, kel_gpkg, layer='pca_lisa_kelurahan', driver='GPKG')

    # Save structured JSON artifacts
    moran_json = OUT_DIR / 'moran_global.json'
    moran_payload = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'variable': 'wp_ahp_V',
        'crs': 'EPSG:32749',
        'weights': w_res.diagnostics,
        'global_moran': g_res,
        'exploratory_11_kelurahan': exploratory_kel_moran,
    }
    moran_json.write_text(json.dumps(moran_payload, indent=2, ensure_ascii=False), encoding='utf-8')

    lisa_json = OUT_DIR / 'lisa_summary.json'
    lisa_payload = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'variable': 'wp_ahp_V',
        'crs': 'EPSG:32749',
        'lisa': l_res,
        'rasters': {
            k: {
                'path': Path(v).relative_to(ROOT).as_posix(),
                'sha256': sha256_file(Path(v)),
            }
            for k, v in raster_paths.items()
        },
        'kelurahan_summary': lisa_kel_df.to_dict(orient='records'),
    }
    lisa_json.write_text(json.dumps(lisa_payload, indent=2, ensure_ascii=False), encoding='utf-8')

    pca_json = OUT_DIR / 'pca_clustering_summary.json'
    pca_clean = {k: v for k, v in pca_res.items() if k not in ('scores_df', 'eigenvectors_df', 'loadings_df', 'x_std')}
    clust_clean = {k: v for k, v in clust_res.items() if k != 'clustered_df'}
    pca_payload = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'pca': pca_clean,
        'clustering': clust_clean,
        'comparison_pca_lisa': comp_summary,
        'kelurahan_table': comp_df.to_dict(orient='records'),
    }
    pca_json.write_text(json.dumps(pca_payload, indent=2, ensure_ascii=False), encoding='utf-8')

    manifest = {
        'stage': 'tahap9_spatial_statistics_pca',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(time.perf_counter() - t0, 2),
        'cache_key': cache_key,
        'global_moran_summary': {
            'moran_i': round(g_res['moran_i'], 6),
            'expected_i': round(g_res['expected_i'], 6),
            'z_score_randomization': round(g_res['z_score_randomization'], 4),
            'z_score_permutation': round(g_res['z_score_permutation'], 4),
            'p_value_permutation_two_sided': g_res['p_value_permutation_two_sided'],
            'significant': g_res['significant_at_alpha'],
        },
        'lisa_summary': {
            'n_tested': l_res['n_tested'],
            'n_significant_raw': l_res['n_significant_raw'],
            'pct_significant_raw': l_res['pct_significant_raw'],
            'n_significant_fdr': l_res['n_significant_fdr'],
            'pct_significant_fdr': l_res['pct_significant_fdr'],
            'clusters_fdr': l_res['clusters_fdr'],
            'clusters_raw': l_res['clusters_raw'],
        },
        'pca_summary': {
            'n_kelurahan': pca_res['n_units'],
            'indicators': SELECTED_INDICATORS,
            'explained_variance_ratio': [round(x, 6) for x in pca_res['explained_variance_ratio']],
            'cumulative_explained_variance': [round(x, 6) for x in pca_res['cumulative_explained_variance']],
            'selected_k': clust_res['selected_k'],
        },
        'outputs': {
            'moran_json': moran_json.relative_to(ROOT).as_posix(),
            'lisa_json': lisa_json.relative_to(ROOT).as_posix(),
            'pca_json': pca_json.relative_to(ROOT).as_posix(),
            'lisa_cells_gz': cells_lisa_gz.relative_to(ROOT).as_posix(),
            'lisa_kelurahan_csv': lisa_kel_csv.relative_to(ROOT).as_posix(),
            'pca_scores_csv': pca_scores_csv.relative_to(ROOT).as_posix(),
            'pca_loadings_csv': pca_loadings_csv.relative_to(ROOT).as_posix(),
            'pca_lisa_comparison_csv': comp_csv.relative_to(ROOT).as_posix(),
            'kelurahan_gpkg': kel_gpkg.relative_to(ROOT).as_posix(),
            'rasters': {k: Path(v).relative_to(ROOT).as_posix() for k, v in raster_paths.items()},
            'figures': {
                'moran_scatterplot': scatter_png.relative_to(ROOT).as_posix(),
                'lisa_maps': lisa_map_png.relative_to(ROOT).as_posix(),
                'pca_scree': Path(pca_plots['scree_plot']).relative_to(ROOT).as_posix(),
                'pca_biplot': Path(pca_plots['biplot']).relative_to(ROOT).as_posix(),
                'pca_vs_lisa': pca_lisa_png.relative_to(ROOT).as_posix(),
            },
        },
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'[Tahap 9] Selesai total dalam {manifest["elapsed_seconds"]}s -> {MANIFEST_PATH.relative_to(ROOT)}')
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Jalankan Tahap 9 (Moran, LISA, FDR, PCA, Clustering)')
    ap.add_argument('--force', action='store_true', help='Abaikan cache dan hitung ulang')
    args = ap.parse_args()
    run_tahap9(force=args.force)
