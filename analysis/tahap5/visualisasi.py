"""Tahap 5 Visualizations (Section 41) generated strictly from actual computed datasets."""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np
import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'evidence/tahap5'
DATA = ROOT / 'data/processed'
SENTINEL = DATA / 'sentinel'
INDICES = DATA / 'indices'
GLCM = DATA / 'glcm/w5'
TRAINING = DATA / 'training'
LANDCOVER = DATA / 'landcover'
SURVEY = DATA / 'survey'


def save_fig(fig: plt.Figure, name: str) -> str:
    p = OUT / name
    fig.tight_layout()
    fig.savefig(p, dpi=175, bbox_inches='tight')
    plt.close(fig)
    return p.relative_to(ROOT).as_posix()


def load_raster_masked(path: Path, mask: np.ndarray, nodata: float = -9999.0):
    with rasterio.open(path) as ds:
        arr = ds.read(1).astype(np.float32)
        b = ds.bounds
        extent = [b.left, b.right, b.bottom, b.top]
    arr = np.where(mask & (arr != nodata) & np.isfinite(arr), arr, np.nan)
    return arr, extent


def main() -> list[str]:
    OUT.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    kec = gpd.read_file(DATA / 'boundary-klojen.gpkg', layer='kecamatan')
    kel = gpd.read_file(DATA / 'boundary-klojen.gpkg', layer='kelurahan')
    with rasterio.open(SENTINEL / 'klojen_mask_10m.tif') as mds:
        klojen_mask = mds.read(1) == 1
        b = mds.bounds
        extent = [b.left, b.right, b.bottom, b.top]

    # 1. Status validasi survei Tahap 4 vs Tahap 4.1
    t41 = json.loads((SURVEY / 'ringkasan-tahap4-1.json').read_text(encoding='utf-8'))
    c = t41['counts']
    fig, ax = plt.subplots(figsize=(9, 4.8))
    labels = [
        'A · Seluruh pengiriman asli',
        'B · Lolos struktur pengiriman',
        'E2 · Kandidat WP inklusif (BIG)',
        'D · Atribut admin cocok BIG',
        'E1 · Kandidat WP ketat (Tahap 4)',
        'F2 · Uji citra homogen ≤20m',
        'F1 · Uji citra ketat ≤10m',
        'C · Terverifikasi foto manusia',
    ]
    vals = [
        c['A_seluruh_pengiriman'], c['B_lolos_struktur'], c['E2_kandidat_wp_inklusif'],
        c['D_atribut_administrasi_cocok_big'], c['E1_kandidat_wp_ketat'],
        c['F2_uji_citra_diperluas_homogen_le20m'], c['F1_uji_citra_gps_le10m'],
        c['C_bukti_lapangan_terverifikasi_manusia'],
    ]
    colors = ['#334155', '#0284c7', '#16a34a', '#0d9488', '#65a30d', '#d97706', '#ea580c', '#dc2626']
    bars = ax.barh(labels[::-1], vals[::-1], color=colors[::-1])
    ax.bar_label(bars, padding=4, fontweight='bold')
    ax.set_xlim(0, 115)
    ax.set_xlabel('Jumlah titik survei')
    ax.set_title('Status Validasi Survei Multidimensi Tahap 4.1 (N = 101)', fontweight='bold')
    saved.append(save_fig(fig, '01-validasi-survei-t41.png'))

    # 2. Distribusi titik per surveyor
    ps = t41['per_surveyor']
    survs = ['A', 'B', 'C', 'D']
    x = np.arange(len(survs))
    w = 0.2
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    for i, (k, lbl, col) in enumerate([
        ('A_total', 'Total pengiriman', '#334155'),
        ('E2_wp_inklusif_t41', 'Kandidat WP inklusif (T4.1)', '#16a34a'),
        ('E1_wp_ketat_t4', 'Kandidat ketat (T4 lama)', '#0284c7'),
        ('F2_uji_citra_homogen_le20m', 'Uji citra T2 (≤20m)', '#d97706'),
    ]):
        b_arr = ax.bar(x + (i - 1.5) * w, [ps[s][k] for s in survs], width=w, label=lbl, color=col)
        ax.bar_label(b_arr, padding=2, fontsize=8)
    ax.axhline(25, color='#dc2626', linestyle='--', linewidth=1, label='Target minimal 25/anggota')
    ax.set_xticks(x)
    ax.set_xticklabels([f'Surveyor {s}' for s in survs])
    ax.set_ylabel('Jumlah titik')
    ax.set_ylim(0, 31)
    ax.set_title('Distribusi Titik Survei per Anggota Menurut Dimensi Validasi Tahap 4.1', fontweight='bold')
    ax.legend(ncol=2, fontsize=8.5)
    saved.append(save_fig(fig, '02-distribusi-surveyor-t41.png'))

    # 3 & 4. True Color & False Color Composites
    for fname, tif, title in [
        ('03-true-color-composite.png', SENTINEL / 'tcc_klojen_10m.tif', 'True Color Composite Sentinel-2B (R=B04, G=B03, B=B02) — Klojen'),
        ('04-false-color-composite.png', SENTINEL / 'fcc_klojen_10m.tif', 'False Color Composite Sentinel-2B (R=B08, G=B04, B=B03) — Klojen'),
    ]:
        with rasterio.open(tif) as ds:
            rgb = np.transpose(ds.read(), (1, 2, 0))
        rgba = np.dstack([rgb, np.where(klojen_mask, 255, 0).astype(np.uint8)])
        fig, ax = plt.subplots(figsize=(7, 8.2))
        ax.imshow(rgba, extent=extent, origin='upper')
        kec.boundary.plot(ax=ax, color='#f5c518', linewidth=1.3, label='Batas Kecamatan Klojen')
        ax.set_title(title, fontsize=10.5, fontweight='bold')
        ax.set_xlabel('Easting EPSG:32749 (m)')
        ax.set_ylabel('Northing EPSG:32749 (m)')
        ax.ticklabel_format(style='plain', useOffset=False)
        ax.legend(loc='lower right')
        saved.append(save_fig(fig, fname))

    # 5 & 6. NDVI & NDBI
    for fname, tif, cmap, vmin, vmax, title, clabel in [
        ('05-ndvi-klojen.png', INDICES / 'ndvi_10m.tif', 'RdYlGn', -0.1, 0.8, 'NDVI Kecamatan Klojen (Sentinel-2B, 11 Okt 2026)', 'NDVI (tanpa satuan)'),
        ('06-ndbi-klojen.png', INDICES / 'ndbi_10m.tif', 'RdBu_r', -0.35, 0.35, 'NDBI Kecamatan Klojen (B11 20m → 10m & B08 10m)', 'NDBI (tanpa satuan)'),
    ]:
        if not tif.is_file():
            continue
        arr, ext = load_raster_masked(tif, klojen_mask)
        fig, ax = plt.subplots(figsize=(7.2, 8.2))
        im = ax.imshow(arr, extent=ext, origin='upper', cmap=cmap, vmin=vmin, vmax=vmax)
        kel.boundary.plot(ax=ax, color='#1e293b', linewidth=0.5, alpha=0.6)
        kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
        cb = fig.colorbar(im, ax=ax, shrink=0.72, label=clabel)
        ax.set_title(title, fontsize=10.5, fontweight='bold')
        ax.set_xlabel('Easting EPSG:32749 (m)')
        ax.set_ylabel('Northing EPSG:32749 (m)')
        ax.ticklabel_format(style='plain', useOffset=False)
        saved.append(save_fig(fig, fname))

    # 7. GLCM 4 primary features panel
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 11))
    glcm_panels = [
        ('contrast', 'GLCM Contrast (B08, 5×5)', 'magma'),
        ('homogeneity', 'GLCM Homogeneity (B08, 5×5)', 'viridis'),
        ('energy', 'GLCM Energy (B08, 5×5)', 'plasma'),
        ('glcm_entropy', 'GLCM Entropy Tekstur (B08, 5×5)', 'inferno'),
    ]
    for ax, (gf, title, cmap) in zip(axes.ravel(), glcm_panels):
        arr, ext = load_raster_masked(GLCM / f'glcm_b08_w5_{gf}.tif', klojen_mask)
        p2, p98 = np.nanpercentile(arr, [2, 98])
        im = ax.imshow(arr, extent=ext, origin='upper', cmap=cmap, vmin=p2, vmax=p98)
        kec.boundary.plot(ax=ax, color='#ffffff', linewidth=0.9)
        fig.colorbar(im, ax=ax, shrink=0.72)
        ax.set_title(title, fontsize=10, fontweight='bold')
        ax.ticklabel_format(style='plain', useOffset=False)
    fig.suptitle('Fitur Tekstur GLCM Moving-Window 5×5 (Band B08, 16 Level, Rata-rata 4 Arah)', fontsize=12, fontweight='bold')
    saved.append(save_fig(fig, '07-glcm-fitur-utama.png'))

    # 8. Sampel pelatihan & sampel pengujian independen
    trn = gpd.read_file(TRAINING / 'training_samples.gpkg', layer='training_samples')
    sv_t41 = gpd.read_file(SURVEY / 'survei-validasi-t41.gpkg', layer='survei_validasi_t41')
    tst_t2 = sv_t41[sv_t41['layak_uji_citra_tier2'] == True]
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.8))
    # Left: Training samples across Malang native window
    cls_colors = {1: '#d9534f', 2: '#2e9e5b', 3: '#c99a45'}
    cls_labels = {1: '1 · Terbangun', 2: '2 · Vegetasi', 3: '3 · Lahan terbuka'}
    kec.boundary.plot(ax=axes[0], color='#0f172a', linewidth=1.3, label='Batas Klojen')
    for ccode in (1, 2, 3):
        sub = trn[trn['class_code'] == ccode]
        sub.plot(ax=axes[0], color=cls_colors[ccode], markersize=5, alpha=0.8, label=f"{cls_labels[ccode]} (n={len(sub)})")
    axes[0].set_title('Sampel Pelatihan (ESA WorldCover 2021 Weak Ref)\nEksklusi ≥60m dari Titik Survei', fontsize=10, fontweight='bold')
    axes[0].legend(fontsize=8.5, loc='lower right')
    axes[0].ticklabel_format(style='plain', useOffset=False)
    axes[0].set_xlabel('Easting EPSG:32749 (m)')
    axes[0].set_ylabel('Northing EPSG:32749 (m)')

    # Right: Independent test samples inside Klojen
    kel.boundary.plot(ax=axes[1], color='#94a3b8', linewidth=0.6)
    kec.boundary.plot(ax=axes[1], color='#0f172a', linewidth=1.3, label='Batas Klojen')
    sv_t41.plot(ax=axes[1], color='#cbd5e1', markersize=14, label=f'Survei lain (n={len(sv_t41)-len(tst_t2)})')
    for lc_txt, col, lbl in [
        ('area terbangun atau permukaan kedap air', '#d9534f', 'Uji: Terbangun'),
        ('vegetasi', '#2e9e5b', 'Uji: Vegetasi'),
        ('lahan terbuka', '#c99a45', 'Uji: Lahan terbuka'),
    ]:
        sub = tst_t2[tst_t2['tutupan'] == lc_txt]
        if len(sub):
            sub.plot(ax=axes[1], color=col, markersize=36, edgecolor='#111111', linewidth=0.6, label=f'{lbl} (n={len(sub)})')
    axes[1].set_title(f'Kandidat Uji Citra Independen (Tier 2 Homogen ≤20m, n={len(tst_t2)})', fontsize=10, fontweight='bold')
    axes[1].legend(fontsize=8.5, loc='lower right')
    axes[1].ticklabel_format(style='plain', useOffset=False)
    axes[1].set_xlabel('Easting EPSG:32749 (m)')
    saved.append(save_fig(fig, '08-sampel-pelatihan-pengujian.png'))

    # 9. Klasifikasi Random Forest vs SVM side-by-side
    lc_cmap = ListedColormap(['#d9534f', '#2e9e5b', '#c99a45'])
    rf_arr, ext = load_raster_masked(LANDCOVER / 'landcover-random-forest.tif', klojen_mask, nodata=0)
    svm_arr, _ = load_raster_masked(LANDCOVER / 'landcover-svm.tif', klojen_mask, nodata=0)
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.6))
    for ax, arr, title in [
        (axes[0], rf_arr, 'Klasifikasi Tutupan Lahan — Random Forest (10m)'),
        (axes[1], svm_arr, 'Klasifikasi Tutupan Lahan — SVM RBF (10m)'),
    ]:
        ax.imshow(arr, extent=ext, origin='upper', cmap=lc_cmap, vmin=1, vmax=3, interpolation='nearest')
        kel.boundary.plot(ax=ax, color='#1e293b', linewidth=0.45, alpha=0.65)
        kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
        ax.set_title(title, fontsize=10.5, fontweight='bold')
        ax.set_xlabel('Easting EPSG:32749 (m)')
        ax.ticklabel_format(style='plain', useOffset=False)
    axes[0].set_ylabel('Northing EPSG:32749 (m)')
    patches = [
        mpatches.Patch(color='#d9534f', label='1 · Area terbangun / kedap air'),
        mpatches.Patch(color='#2e9e5b', label='2 · Vegetasi'),
        mpatches.Patch(color='#c99a45', label='3 · Lahan terbuka'),
    ]
    fig.legend(handles=patches, loc='lower center', ncol=3, frameon=True, fontsize=9.5)
    saved.append(save_fig(fig, '09-klasifikasi-rf-vs-svm.png'))

    # 10. Peta perbedaan prediksi RF vs SVM
    cand_m = json.loads((LANDCOVER / 'candidate_model_manifest.json').read_text(encoding='utf-8'))
    diff_arr, ext = load_raster_masked(LANDCOVER / 'landcover-diff-rf-vs-svm.tif', klojen_mask, nodata=0)
    fig, ax = plt.subplots(figsize=(7.2, 8.2))
    ax.imshow(diff_arr, extent=ext, origin='upper', cmap=ListedColormap(['#cbd5e1', '#9333ea']), vmin=1, vmax=2, interpolation='nearest')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    p_ag = [
        mpatches.Patch(color='#cbd5e1', label=f"Sepakat ({cand_m['comparison']['agreement_pct']:.2f}%)"),
        mpatches.Patch(color='#9333ea', label=f"Berbeda ({100 - cand_m['comparison']['agreement_pct']:.2f}%)"),
    ]
    ax.legend(handles=p_ag, loc='lower right')
    ax.set_title('Peta Perbedaan Prediksi Tutupan Lahan: Random Forest vs SVM', fontsize=10.5, fontweight='bold')
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save_fig(fig, '10-peta-perbedaan-rf-svm.png'))

    # 11. Grafik luas kelas RF vs SVM
    rf_st = cand_m['area_stats']['random_forest']['classes']
    svm_st = cand_m['area_stats']['svm']['classes']
    fig, ax = plt.subplots(figsize=(8.2, 4.5))
    cls_x = np.arange(3)
    w = 0.35
    b1 = ax.bar(cls_x - w / 2, [rf_st[str(k)]['area_ha'] for k in (1, 2, 3)], width=w, label='Random Forest', color='#1d4ed8')
    b2 = ax.bar(cls_x + w / 2, [svm_st[str(k)]['area_ha'] for k in (1, 2, 3)], width=w, label='SVM (RBF)', color='#0d9488')
    ax.bar_label(b1, fmt='%.1f ha', padding=3, fontsize=8.5)
    ax.bar_label(b2, fmt='%.1f ha', padding=3, fontsize=8.5)
    ax.set_xticks(cls_x)
    ax.set_xticklabels(['1 · Area terbangun', '2 · Vegetasi', '3 · Lahan terbuka'])
    ax.set_ylabel('Luas estimasi (hektare)')
    ax.set_title('Perbandingan Luas Kelas Tutupan Lahan Kecamatan Klojen (Total = 874,21 ha)', fontweight='bold')
    ax.legend()
    saved.append(save_fig(fig, '11-grafik-luas-kelas.png'))

    # 12. Feature Importance Random Forest
    rf_meta = json.loads((ROOT / 'models/random-forest/rf_metadata.json').read_text(encoding='utf-8'))
    imps = rf_meta['feature_importances']
    fig, ax = plt.subplots(figsize=(8.6, 5.5))
    f_names = [x['feature'] for x in imps][::-1]
    f_vals = [x['importance'] for x in imps][::-1]
    f_cols = ['#7c3aed' if n.startswith('GLCM_') else ('#16a34a' if n in ('NDVI', 'NDBI', 'NDWI') else '#2563eb') for n in f_names]
    bars = ax.barh(f_names, f_vals, color=f_cols)
    ax.bar_label(bars, fmt='%.3f', padding=3, fontsize=8)
    ax.set_xlabel('Gini Feature Importance')
    ax.set_title('Feature Importance Random Forest (Spektral · Indeks · Tekstur GLCM 5×5)', fontweight='bold')
    ax.legend(handles=[
        mpatches.Patch(color='#2563eb', label='Band Spektral'),
        mpatches.Patch(color='#16a34a', label='Indeks Spektral'),
        mpatches.Patch(color='#7c3aed', label='Tekstur GLCM'),
    ], loc='lower right')
    saved.append(save_fig(fig, '12-rf-feature-importance.png'))

    # 13. Statistik hasil pengembangan 5-fold Spatial Block CV (RF vs SVM, dengan vs tanpa GLCM)
    svm_meta = json.loads((ROOT / 'models/svm/svm_metadata.json').read_text(encoding='utf-8'))
    fig, ax = plt.subplots(figsize=(9, 4.8))
    metrics_keys = [('overall_accuracy', 'Overall Accuracy'), ('cohen_kappa', "Cohen's Kappa"), ('macro_f1', 'Macro F1')]
    mx = np.arange(len(metrics_keys))
    mw = 0.19
    series = [
        ('RF (Spektral + GLCM)', rf_meta['dev_cv_metrics_spectral_plus_glcm'], '#1d4ed8'),
        ('RF (Spektral saja)', rf_meta['dev_cv_metrics_spectral_only'], '#93c5fd'),
        ('SVM (Spektral + GLCM)', svm_meta['dev_cv_metrics_spectral_plus_glcm'], '#0f766e'),
        ('SVM (Spektral saja)', svm_meta['dev_cv_metrics_spectral_only'], '#5eead4'),
    ]
    for i, (lbl, mdict, col) in enumerate(series):
        bars = ax.bar(mx + (i - 1.5) * mw, [mdict[k] for k, _ in metrics_keys], width=mw, label=lbl, color=col)
        ax.bar_label(bars, fmt='%.3f', padding=2, fontsize=7.5, rotation=0)
    ax.set_xticks(mx)
    ax.set_xticklabels([lbl for _, lbl in metrics_keys])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel('Skor Evaluasi Pengembangan (5-Fold Spatial Block CV)')
    ax.set_title('Perbandingan Pengembangan Model RF vs SVM dan Eksperimen Kontribusi GLCM', fontweight='bold')
    ax.legend(ncol=2, fontsize=8.5, loc='lower right')
    saved.append(save_fig(fig, '13-statistik-dev-cv-glcm.png'))

    print(f'Visualisasi Tahap 5 OK: {len(saved)} grafik tersimpan di evidence/tahap5/')
    return saved


if __name__ == '__main__':
    main()
