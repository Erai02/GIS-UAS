"""Visualisasi aktual Tahap 6, 7, dan 8 (19+ grafik & peta di evidence/tahap6, tahap7, tahap8)."""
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
DATA = ROOT / 'data/processed'
CRIT = DATA / 'criteria'
WEIGHTS = DATA / 'weights'
WP = DATA / 'wp'
EV6 = ROOT / 'evidence/tahap6'
EV7 = ROOT / 'evidence/tahap7'
EV8 = ROOT / 'evidence/tahap8'


def save(fig: plt.Figure, out_dir: Path, name: str) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / name
    fig.tight_layout()
    fig.savefig(p, dpi=175, bbox_inches='tight')
    plt.close(fig)
    return p.relative_to(ROOT).as_posix()


def load_masked(path: Path, mask: np.ndarray, nodata: float = -9999.0):
    with rasterio.open(path) as ds:
        arr = ds.read(1).astype(np.float64)
        b = ds.bounds
        ext = [b.left, b.right, b.bottom, b.top]
    return np.where(mask & (arr != nodata) & np.isfinite(arr), arr, np.nan), ext


def main() -> list[str]:
    saved: list[str] = []
    kec = gpd.read_file(DATA / 'boundary-klojen.gpkg', layer='kecamatan')
    kel = gpd.read_file(DATA / 'boundary-klojen.gpkg', layer='kelurahan')
    with rasterio.open(DATA / 'sentinel/klojen_mask_10m.tif') as ds:
        mask = ds.read(1) == 1
        b = ds.bounds
        ext = [b.left, b.right, b.bottom, b.top]

    # === TAHAP 6 (1-7) ===
    raw_specs = [
        ('01-c1-jarak-pusat-aktivitas.png', CRIT / 'raw/c1_raw_dist_m.tif', 'viridis_r', 'C1 · Jarak Pusat Aktivitas Terdekat (m)', 'Jarak (meter)', -9999.0),
        ('02-c2-kepadatan-penduduk.png', CRIT / 'raw/c2_raw_density_km2.tif', 'YlOrRd', 'C2 · Kepadatan Penduduk 11 Kelurahan (jiwa/km²)', 'Kepadatan (jiwa/km²)', -9999.0),
        ('03-c3-aksesibilitas-jalan.png', CRIT / 'raw/c3_raw_dist_m.tif', 'plasma_r', 'C3 · Jarak Jaringan Jalan Bermotor Publik (m)', 'Jarak (meter)', -9999.0),
        ('05-c5-jarak-persimpangan.png', CRIT / 'raw/c5_raw_dist_m.tif', 'cividis_r', 'C5 · Jarak Persimpangan Jalan Bermotor (m)', 'Jarak (meter)', -9999.0),
    ]
    for fn, path, cmap, title, clbl, nd in raw_specs:
        arr, _ = load_masked(path, mask, nd)
        fig, ax = plt.subplots(figsize=(6.8, 7.8))
        im = ax.imshow(arr, extent=ext, origin='upper', cmap=cmap)
        kel.boundary.plot(ax=ax, color='#1e293b', linewidth=0.45, alpha=0.6)
        kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
        fig.colorbar(im, ax=ax, shrink=0.72, label=clbl)
        ax.set_title(title, fontweight='bold', fontsize=10.5)
        ax.set_xlabel('Easting EPSG:32749 (m)')
        ax.set_ylabel('Northing EPSG:32749 (m)')
        ax.ticklabel_format(style='plain', useOffset=False)
        saved.append(save(fig, EV6, fn))

    # 4. C4 tutupan lahan
    c4_raw, _ = load_masked(CRIT / 'raw/c4_raw_landcover_class.tif', mask, 0)
    fig, ax = plt.subplots(figsize=(6.8, 7.8))
    ax.imshow(c4_raw, extent=ext, origin='upper', cmap=ListedColormap(['#d9534f', '#2e9e5b', '#c99a45']), vmin=1, vmax=3, interpolation='nearest')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    ax.legend(handles=[
        mpatches.Patch(color='#d9534f', label='1 · Area terbangun (Skor 4)'),
        mpatches.Patch(color='#2e9e5b', label='2 · Vegetasi (Skor 1)'),
        mpatches.Patch(color='#c99a45', label='3 · Lahan terbuka (Skor 3)'),
    ], loc='lower right')
    ax.set_title('C4 · Tutupan Lahan Kandidat SVM (Dasar Skor C4)', fontweight='bold', fontsize=10.5)
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV6, '04-c4-tutupan-lahan.png'))

    # 6. Five scored rasters panel
    score_cmap = ListedColormap(['#d7191c', '#fdae61', '#ffffbf', '#a6d96a', '#1a9641'])
    fig, axes = plt.subplots(1, 5, figsize=(18.5, 5.2))
    titles = ['C1 · Pusat Aktivitas', 'C2 · Kepadatan', 'C3 · Akses Jalan', 'C4 · Tutupan Lahan', 'C5 · Persimpangan']
    for i, (ax, t) in enumerate(zip(axes, titles), start=1):
        arr, _ = load_masked(CRIT / f'scored/c{i}_score.tif', mask, 0)
        ax.imshow(arr, extent=ext, origin='upper', cmap=score_cmap, vmin=1, vmax=5, interpolation='nearest')
        kec.boundary.plot(ax=ax, color='#0f172a', linewidth=0.9)
        ax.set_title(t, fontweight='bold', fontsize=9.5)
        ax.set_xticks([])
        ax.set_yticks([])
    patches = [mpatches.Patch(color=c, label=l) for c, l in zip(
        ['#d7191c', '#fdae61', '#ffffbf', '#a6d96a', '#1a9641'],
        ['1 Sangat Tidak Sesuai', '2 Tidak Sesuai', '3 Cukup Sesuai', '4 Sesuai', '5 Sangat Sesuai'],
    )]
    fig.legend(handles=patches, loc='lower center', ncol=5, frameon=True, fontsize=9)
    fig.suptitle('Lima Peta Raster Skor Kesesuaian Kriteria C1–C5 (Skala 1–5, 10 m EPSG:32749)', fontweight='bold', fontsize=12)
    saved.append(save(fig, EV6, '06-lima-raster-skor-c1-c5.png'))

    # 7. Spearman correlation matrix
    crit_m = json.loads((CRIT / 'criteria_manifest.json').read_text(encoding='utf-8'))
    codes = ['C1', 'C2', 'C3', 'C4', 'C5']
    cmat = np.array([[crit_m['spearman_correlation'][a][b] for b in codes] for a in codes])
    fig, ax = plt.subplots(figsize=(6.2, 5.4))
    im = ax.imshow(cmat, cmap='RdBu_r', vmin=-1, vmax=1)
    for i in range(5):
        for j in range(5):
            ax.text(j, i, f'{cmat[i, j]:+.3f}', ha='center', va='center', fontweight='bold',
                    color='white' if abs(cmat[i, j]) > 0.55 else 'black')
    ax.set_xticks(range(5))
    ax.set_yticks(range(5))
    ax.set_xticklabels(codes)
    ax.set_yticklabels(codes)
    fig.colorbar(im, ax=ax, shrink=0.8, label='Korelasi Spearman (ρ)')
    ax.set_title('Matriks Korelasi Spearman Antar-Skor Kriteria C1–C5 (N=87.421)', fontweight='bold')
    saved.append(save(fig, EV6, '07-matriks-korelasi-kriteria.png'))

    # === TAHAP 7 (8-10) ===
    w_sum = json.loads((WEIGHTS / 'weights_summary.json').read_text(encoding='utf-8'))
    w_ahp = [w_sum['ahp']['weights'][c] for c in codes]
    w_ent = [w_sum['entropy']['weights'][c] for c in codes]
    lbls = ['C1\nPusat Aktivitas', 'C2\nKepadatan', 'C3\nAkses Jalan', 'C4\nTutupan Lahan', 'C5\nPersimpangan']

    for fn, vals, col, title in [
        ('08-bobot-ahp.png', w_ahp, '#1d4ed8', 'Bobot Kriteria AHP Kelompok (CR Gabungan = 0,0913)'),
        ('09-bobot-entropy.png', w_ent, '#0d9488', 'Bobot Objektif Shannon Entropy (N = 87.421 sel valid)'),
    ]:
        fig, ax = plt.subplots(figsize=(7.8, 4.4))
        bars = ax.bar(lbls, vals, color=col, width=0.55)
        ax.bar_label(bars, fmt='%.4f', padding=3, fontweight='bold')
        ax.set_ylim(0, max(vals) * 1.18)
        ax.set_ylabel('Bobot ternormalisasi')
        ax.set_title(title, fontweight='bold')
        saved.append(save(fig, EV7, fn))

    # 10. Comparison AHP vs Entropy
    x = np.arange(5)
    w = 0.36
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    b1 = ax.bar(x - w / 2, w_ahp, width=w, label='AHP Kelompok (Subjektif)', color='#1d4ed8')
    b2 = ax.bar(x + w / 2, w_ent, width=w, label='Shannon Entropy (Objektif)', color='#0d9488')
    ax.bar_label(b1, fmt='%.3f', padding=2, fontsize=8.5)
    ax.bar_label(b2, fmt='%.3f', padding=2, fontsize=8.5)
    ax.set_xticks(x)
    ax.set_xticklabels(lbls)
    ax.set_ylim(0, 0.43)
    ax.set_ylabel('Bobot ternormalisasi')
    ax.set_title(f"Perbandingan Bobot AHP vs Shannon Entropy (Spearman ρ = {w_sum['rank_correlation']['spearman_rho']:+.2f})", fontweight='bold')
    ax.legend()
    saved.append(save(fig, EV7, '10-perbandingan-bobot-ahp-entropy.png'))

    # === TAHAP 8 (11-19) ===
    # 11. Peta nilai S (WP-AHP)
    s_arr, _ = load_masked(WP / 'ahp/wp-ahp-S.tif', mask, -9999.0)
    fig, ax = plt.subplots(figsize=(6.8, 7.8))
    im = ax.imshow(s_arr, extent=ext, origin='upper', cmap='RdYlGn')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    fig.colorbar(im, ax=ax, shrink=0.72, label='Nilai S (WP-AHP)')
    ax.set_title('Peta Vektor S Weighted Product (Baseline AHP)', fontweight='bold')
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV8, '11-peta-nilai-S-ahp.png'))

    # 12. Peta nilai V (WP-AHP)
    v_arr, _ = load_masked(WP / 'ahp/wp-ahp-V.tif', mask, -9999.0)
    fig, ax = plt.subplots(figsize=(6.8, 7.8))
    im = ax.imshow(v_arr * 1e5, extent=ext, origin='upper', cmap='RdYlGn')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    fig.colorbar(im, ax=ax, shrink=0.72, label='Nilai V × 10⁵ (ΣV = 1,0)')
    ax.set_title('Peta Vektor V Ternormalisasi Weighted Product (Baseline AHP)', fontweight='bold')
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV8, '12-peta-nilai-V-ahp.png'))

    # 13 & 14. Peta kesesuaian 3 kelas AHP & Entropy
    wp_cmap = ListedColormap(['#d73027', '#fee08b', '#1a9850'])
    wp_patches = [
        mpatches.Patch(color='#d73027', label='1 · Rendah'),
        mpatches.Patch(color='#fee08b', label='2 · Sedang'),
        mpatches.Patch(color='#1a9850', label='3 · Tinggi'),
    ]
    for fn, path, title in [
        ('13-peta-kesesuaian-wp-ahp.png', WP / 'ahp/wp-ahp-class.tif', 'Peta Kesesuaian Titik Jemput — WP-AHP (Baseline)'),
        ('14-peta-kesesuaian-wp-entropy.png', WP / 'entropy/wp-entropy-class.tif', 'Peta Kesesuaian Titik Jemput — WP-Entropy (Ambang Baseline)'),
    ]:
        arr, _ = load_masked(path, mask, 0)
        fig, ax = plt.subplots(figsize=(6.8, 7.8))
        ax.imshow(arr, extent=ext, origin='upper', cmap=wp_cmap, vmin=1, vmax=3, interpolation='nearest')
        kel.boundary.plot(ax=ax, color='#1e293b', linewidth=0.45, alpha=0.6)
        kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
        ax.legend(handles=wp_patches, loc='lower right')
        ax.set_title(title, fontweight='bold', fontsize=10.5)
        ax.set_xlabel('Easting EPSG:32749 (m)')
        ax.set_ylabel('Northing EPSG:32749 (m)')
        ax.ticklabel_format(style='plain', useOffset=False)
        saved.append(save(fig, EV8, fn))

    # 15. Peta perbedaan WP-AHP vs WP-Entropy
    comp_m = json.loads((WP / 'comparison/wp_comparison_manifest.json').read_text(encoding='utf-8'))
    chg_arr, _ = load_masked(WP / 'comparison/wp-ahp-entropy-class-change.tif', mask, 0)
    fig, ax = plt.subplots(figsize=(6.8, 7.8))
    ax.imshow(chg_arr, extent=ext, origin='upper', cmap=ListedColormap(['#cbd5e1', '#2563eb', '#dc2626']), vmin=1, vmax=3, interpolation='nearest')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    ax.legend(handles=[
        mpatches.Patch(color='#cbd5e1', label=f"Kelas sama ({comp_m['same_class_pct']:.2f}%)"),
        mpatches.Patch(color='#2563eb', label=f"Naik di Entropy ({comp_m['upgraded_in_entropy_pixels']:,} sel)"),
        mpatches.Patch(color='#dc2626', label=f"Turun di Entropy ({comp_m['downgraded_in_entropy_pixels']:,} sel)"),
    ], loc='lower right')
    ax.set_title('Peta Perbedaan Kelas Kesesuaian: WP-AHP vs WP-Entropy', fontweight='bold')
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV8, '15-peta-perbedaan-ahp-vs-entropy.png'))

    # 16. Grafik distribusi luas kelas AHP vs Entropy
    cls_m = json.loads((WP / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    st_a = cls_m['wp_ahp']['stats']
    st_e = cls_m['wp_entropy_fixed_threshold']['stats']
    fig, ax = plt.subplots(figsize=(8.0, 4.5))
    cx = np.arange(3)
    b1 = ax.bar(cx - 0.18, [st_a[str(k)]['area_ha'] for k in (1, 2, 3)], width=0.35, label='WP-AHP (Baseline)', color='#1d4ed8')
    b2 = ax.bar(cx + 0.18, [st_e[str(k)]['area_ha'] for k in (1, 2, 3)], width=0.35, label='WP-Entropy (Ambang Baseline)', color='#0d9488')
    ax.bar_label(b1, fmt='%.1f ha', padding=3, fontsize=8.5)
    ax.bar_label(b2, fmt='%.1f ha', padding=3, fontsize=8.5)
    ax.set_xticks(cx)
    ax.set_xticklabels(['1 · Rendah', '2 · Sedang', '3 · Tinggi'])
    ax.set_ylabel('Luas (hektare)')
    ax.set_title('Perbandingan Luas Kelas Kesesuaian WP-AHP vs WP-Entropy (Total 874,21 ha)', fontweight='bold')
    ax.legend()
    saved.append(save(fig, EV8, '16-distribusi-luas-kelas-wp.png'))

    # 17. Grafik sensitivitas setiap kriteria (Tornado / Grouped bar -20% & +20%)
    sens_m = json.loads((WP / 'sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))
    rk = sens_m['ranking']
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    y_pos = np.arange(len(rk))
    m_vals = [r['minus20_changed_pct'] for r in rk][::-1]
    p_vals = [r['plus20_changed_pct'] for r in rk][::-1]
    c_lbls = [f"{r['criterion']} (w={r['ahp_weight_initial']:.3f})" for r in rk][::-1]
    b1 = ax.barh(y_pos - 0.18, m_vals, height=0.34, label='Bobot −20% (pra-norm)', color='#ea580c')
    b2 = ax.barh(y_pos + 0.18, p_vals, height=0.34, label='Bobot +20% (pra-norm)', color='#2563eb')
    ax.bar_label(b1, fmt='%.2f%%', padding=3, fontsize=8.5)
    ax.bar_label(b2, fmt='%.2f%%', padding=3, fontsize=8.5)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(c_lbls)
    ax.set_xlim(0, max(m_vals + p_vals) * 1.2)
    ax.set_xlabel('Persentase sel berpindah kelas (%)')
    ax.set_title('Ranking Sensitivitas OAT ±20% per Kriteria terhadap Baseline WP-AHP', fontweight='bold')
    ax.legend(loc='lower right')
    saved.append(save(fig, EV8, '17-grafik-sensitivitas-kriteria.png'))

    # 18. Peta frekuensi perubahan kelas (0-10)
    freq_arr, _ = load_masked(WP / 'sensitivity/wp-sensitivity-change-frequency.tif', mask, 255)
    fig, ax = plt.subplots(figsize=(6.8, 7.8))
    im = ax.imshow(freq_arr, extent=ext, origin='upper', cmap='YlOrRd', vmin=0, vmax=10, interpolation='nearest')
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    fig.colorbar(im, ax=ax, shrink=0.72, label='Jumlah skenario berpindah kelas (0–10)')
    ax.set_title(f"Peta Frekuensi Perubahan Kelas Sensitivitas ({sens_m['aggregate_frequency']['never_changed_pct']:.2f}% Stabil 0/10)", fontweight='bold', fontsize=10)
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV8, '18-peta-frekuensi-perubahan-kelas.png'))

    # 19. Peta zona kelas Tinggi stabil + 15 lokasi kandidat awal Tahap 12
    sh_arr, _ = load_masked(WP / 'sensitivity/wp-stable-high-zones.tif', mask, 0)
    loc15 = gpd.read_file(WP / 'prep_tahap12_kandidat_15_lokasi.gpkg', layer='kandidat_15_lokasi')
    fig, ax = plt.subplots(figsize=(7.0, 8.0))
    ax.imshow(sh_arr, extent=ext, origin='upper', cmap=ListedColormap(['#15803d', '#e2e8f0']), vmin=1, vmax=2, interpolation='nearest')
    kel.boundary.plot(ax=ax, color='#475569', linewidth=0.45, alpha=0.7)
    kec.boundary.plot(ax=ax, color='#0f172a', linewidth=1.2)
    loc15.plot(ax=ax, color='#1d4ed8', marker='*', markersize=110, edgecolor='#ffffff', linewidth=0.7, zorder=5, label='15 Kandidat Awal Tahap 12')
    for row in loc15.itertuples():
        ax.annotate(row.kode_lokasi, (row.geometry.x + 35, row.geometry.y + 25), fontsize=7.5, fontweight='bold', color='#0f172a',
                    bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.75))
    ax.legend(handles=[
        mpatches.Patch(color='#15803d', label=f"Zona Tinggi Stabil ({sens_m['aggregate_frequency']['stable_high_area_ha']:.2f} ha)"),
        mpatches.Patch(color='#e2e8f0', label='Area lain dalam Klojen'),
        plt.Line2D([0], [0], marker='*', color='w', markerfacecolor='#1d4ed8', markersize=12, label='15 Kandidat Lokasi (Tahap 12)'),
    ], loc='lower right', fontsize=8.5)
    ax.set_title('Zona Kesesuaian Tinggi Stabil (0/10 Berubah) & 15 Kandidat Awal', fontweight='bold', fontsize=10.5)
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    saved.append(save(fig, EV8, '19-peta-zona-tinggi-stabil-15-kandidat.png'))

    print(f'Visualisasi Tahap 6-8 OK: {len(saved)} grafik/peta tersimpan di evidence/tahap6, tahap7, tahap8.')
    return saved


if __name__ == '__main__':
    main()
