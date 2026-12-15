"""Tahap 8 — Persiapan Artefak Tahap 9 (Moran/LISA & PCA 11 Kelurahan), Tahap 10 (Evaluasi WP), & Tahap 12 (15 Lokasi Kandidat).

Tidak menjalankan Moran's I/LISA/PCA final, evaluasi final, atau validasi narasumber;
hanya menyiapkan dataset bersih, terverifikasi, dan siap pakai untuk tahap berikutnya.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.features import rasterize
from scipy.spatial import cKDTree
from shapely import from_wkb
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
sys.path.insert(0, str(ROOT / 'analysis/criteria'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_public import connect  # noqa: E402
from calculate import CRITERIA_ORDER, WP_DIR  # noqa: E402
from grid import CRITERIA_DIR, load_canonical_grid  # noqa: E402

CLASS_NAMES = {1: 'Rendah', 2: 'Sedang', 3: 'Tinggi'}
MIN_CANDIDATE_SPACING_M = 350.0


def run_evaluation_prep() -> dict[str, Any]:
    grid = load_canonical_grid()
    crit_m = json.loads((CRITERIA_DIR / 'criteria_manifest.json').read_text(encoding='utf-8'))
    calc_m = json.loads((WP_DIR / 'wp_calculation_manifest.json').read_text(encoding='utf-8'))
    cls_m = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    sens_m = json.loads((WP_DIR / 'sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))

    ys, xs, xy = grid.pixel_centroids_valid()

    # Load all relevant rasters on valid cells
    scores = {}
    raws = {}
    for c in CRITERIA_ORDER:
        with rasterio.open(ROOT / crit_m['criteria'][c]['score_raster']) as ds:
            scores[c] = ds.read(1)[grid.mask]
        with rasterio.open(ROOT / crit_m['criteria'][c]['raw_raster']) as ds:
            raws[c] = ds.read(1)[grid.mask]

    with rasterio.open(ROOT / calc_m['scenarios']['ahp']['S_raster']) as ds:
        s_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / calc_m['scenarios']['ahp']['V_raster']) as ds:
        v_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / cls_m['wp_ahp']['raster']) as ds:
        c_ahp = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / calc_m['scenarios']['entropy']['V_raster']) as ds:
        v_ent = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / cls_m['wp_entropy_fixed_threshold']['raster']) as ds:
        c_ent = ds.read(1)[grid.mask]
    with rasterio.open(ROOT / sens_m['aggregate_frequency']['raster']) as ds:
        freq = ds.read(1)[grid.mask]

    # Map each valid pixel to its kelurahan (1..11) from PostGIS
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute('''
            SELECT b.kode_kel, b.kelurahan, b.luas_m2, p.kepadatan_jiwa_per_km2, ST_AsBinary(b.geom)
            FROM gis.batas_kelurahan b
            JOIN gis.kepadatan_penduduk p ON p.kode_kel = b.kode_kel AND p.tahun = 2025 AND p.semester = 1
            ORDER BY b.kode_kel
        ''')
        kel_rows = cur.fetchall()

        cur.execute('''
            SELECT uuid::text, kode, surveyor, ST_X(geom), ST_Y(geom), akurasi_m, kualitas_gps,
                   kesesuaian_asli, valid_bukti_lapangan, kelurahan_spasial
            FROM gis.survei_kandidat_wp_t41
            ORDER BY baris
        ''')
        wp_sv_rows = cur.fetchall()

    kel_id_to_info = {idx: r for idx, r in enumerate(kel_rows, start=1)}
    kel_shapes = [(from_wkb(r[4]), idx) for idx, r in enumerate(kel_rows, start=1)]
    kel_rast = rasterize(kel_shapes, out_shape=(grid.height, grid.width), transform=grid.transform, fill=0, all_touched=False, dtype='uint8')
    missed = grid.mask & (kel_rast == 0)
    if np.any(missed):
        fb = rasterize(kel_shapes, out_shape=(grid.height, grid.width), transform=grid.transform, fill=0, all_touched=True, dtype='uint8')
        kel_rast[missed] = fb[missed]
    kel_ids_valid = kel_rast[grid.mask]
    kel_codes = [kel_id_to_info[int(k)][0] for k in kel_ids_valid]
    kel_names = [kel_id_to_info[int(k)][1] for k in kel_ids_valid]

    # 1. Tahap 9 Moran's I & LISA cell dataset (compressed CSV, sparse-index ready)
    moran_df = pd.DataFrame({
        'cell_id': np.arange(1, len(ys) + 1, dtype=np.int32),
        'row_0': ys.astype(np.int32),
        'col_0': xs.astype(np.int32),
        'x_utm': np.round(xy[:, 0], 2),
        'y_utm': np.round(xy[:, 1], 2),
        'kode_kel': kel_codes,
        'kelurahan': kel_names,
        'wp_ahp_S': s_ahp,
        'wp_ahp_V': v_ahp,
        'wp_ahp_class': c_ahp.astype(np.uint8),
        'wp_entropy_V': v_ent,
        'wp_entropy_class': c_ent.astype(np.uint8),
        'sens_change_freq': freq.astype(np.uint8),
    })
    moran_path = WP_DIR / 'prep_tahap9_moran_cells.csv.gz'
    moran_df.to_csv(moran_path, index=False, compression='gzip')

    # 2. Tahap 9 PCA indicators per 11 kelurahan (non-redundant indicators)
    pca_rows = []
    pca_geoms = []
    for idx, r in enumerate(kel_rows, start=1):
        kode_kel, kel_name, luas_m2, kepadatan, wkb = r
        m = kel_ids_valid == idx
        n_k = int(m.sum())
        pca_rows.append({
            'kode_kel': kode_kel,
            'kelurahan': kel_name,
            'luas_km2': round(float(luas_m2) / 1e6, 4),
            'piksel_valid': n_k,
            'mean_c1_dist_m': round(float(raws['C1'][m].mean()), 2),
            'kepadatan_jiwa_per_km2': int(kepadatan),
            'mean_c3_dist_m': round(float(raws['C3'][m].mean()), 2),
            'pct_terbangun': round(float(np.mean(raws['C4'][m] == 1) * 100.0), 2),
            'pct_vegetasi': round(float(np.mean(raws['C4'][m] == 2) * 100.0), 2),
            'mean_c5_dist_m': round(float(raws['C5'][m].mean()), 2),
            'mean_wp_ahp_S': round(float(s_ahp[m].mean()), 6),
            'mean_wp_ahp_V': float(v_ahp[m].mean()),
            'pct_kelas_rendah': round(float(np.mean(c_ahp[m] == 1) * 100.0), 2),
            'pct_kelas_sedang': round(float(np.mean(c_ahp[m] == 2) * 100.0), 2),
            'pct_kelas_tinggi': round(float(np.mean(c_ahp[m] == 3) * 100.0), 2),
            'mean_sens_freq': round(float(freq[m].mean()), 3),
        })
        pca_geoms.append(from_wkb(wkb))

    pca_csv = WP_DIR / 'prep_tahap9_pca_kelurahan.csv'
    pd.DataFrame(pca_rows).to_csv(pca_csv, index=False, encoding='utf-8-sig')
    pca_gpkg = WP_DIR / 'prep_tahap9_pca_kelurahan.gpkg'
    pyogrio.write_dataframe(gpd.GeoDataFrame(pca_rows, geometry=pca_geoms, crs='EPSG:32749'), pca_gpkg, layer='pca_kelurahan', driver='GPKG')

    # 3. Tahap 10 WP evaluation dataset on 95 inclusive Tahap 4.1 candidates (read-only extraction)
    sv_coords = [(float(r[3]), float(r[4])) for r in wp_sv_rows]
    sampled: dict[str, list] = {}
    raster_sources = {
        'C1': ROOT / crit_m['criteria']['C1']['score_raster'],
        'C2': ROOT / crit_m['criteria']['C2']['score_raster'],
        'C3': ROOT / crit_m['criteria']['C3']['score_raster'],
        'C4': ROOT / crit_m['criteria']['C4']['score_raster'],
        'C5': ROOT / crit_m['criteria']['C5']['score_raster'],
        'S_ahp': ROOT / calc_m['scenarios']['ahp']['S_raster'],
        'V_ahp': ROOT / calc_m['scenarios']['ahp']['V_raster'],
        'cls_ahp': ROOT / cls_m['wp_ahp']['raster'],
        'S_ent': ROOT / calc_m['scenarios']['entropy']['S_raster'],
        'V_ent': ROOT / calc_m['scenarios']['entropy']['V_raster'],
        'cls_ent': ROOT / cls_m['wp_entropy_fixed_threshold']['raster'],
        'sens_freq': ROOT / sens_m['aggregate_frequency']['raster'],
    }
    for k, rp in raster_sources.items():
        with rasterio.open(rp) as ds:
            sampled[k] = [v[0] for v in ds.sample(sv_coords)]

    eval_rows = []
    for i, r in enumerate(wp_sv_rows):
        eval_rows.append({
            'uuid': r[0],
            'kode': r[1],
            'surveyor': r[2],
            'kelurahan_spasial': r[9],
            'C1_skor': int(sampled['C1'][i]),
            'C2_skor': int(sampled['C2'][i]),
            'C3_skor': int(sampled['C3'][i]),
            'C4_skor': int(sampled['C4'][i]),
            'C5_skor': int(sampled['C5'][i]),
            'wp_ahp_S': round(float(sampled['S_ahp'][i]), 6),
            'wp_ahp_V': float(sampled['V_ahp'][i]),
            'wp_ahp_class_code': int(sampled['cls_ahp'][i]),
            'wp_ahp_class': CLASS_NAMES.get(int(sampled['cls_ahp'][i]), 'NoData'),
            'wp_entropy_class_code': int(sampled['cls_ent'][i]),
            'wp_entropy_class': CLASS_NAMES.get(int(sampled['cls_ent'][i]), 'NoData'),
            'sens_change_freq': int(sampled['sens_freq'][i]),
            'kesesuaian_aktual_survei': r[7],
            'akurasi_gps_m': round(float(r[5]), 2),
            'kualitas_gps': r[6],
            'status_bukti_foto': r[8],
            'status_evaluasi': 'persiapan_tahap10_sementara_menunggu_verifikasi_foto',
        })
    eval_csv = WP_DIR / 'prep_tahap10_wp_eval_95.csv'
    pd.DataFrame(eval_rows).to_csv(eval_csv, index=False, encoding='utf-8-sig')

    # 4. Tahap 12: 15 spatially dispersed stable high-suitability candidate locations (>= 350 m apart)
    # Filter to stable high cells: WP-AHP class == 3, change_freq == 0, C3 >= 4, C4 == 4 (built-up)
    cand_idx = np.where((c_ahp == 3) & (freq == 0) & (scores['C3'] >= 4) & (scores['C4'] == 4))[0]
    # Sort descending by V_ahp (highest relative suitability first)
    order = cand_idx[np.argsort(-v_ahp[cand_idx])]
    chosen: list[int] = []
    chosen_xy: list[tuple[float, float]] = []
    chosen_kels: dict[str, int] = {}

    # Pass 1: enforce max 2 per kelurahan & >= 350 m spacing so all high-suitability kelurahan are represented
    for idx in order:
        x, y = float(xy[idx, 0]), float(xy[idx, 1])
        kname = kel_names[idx]
        if chosen_kels.get(kname, 0) >= 2:
            continue
        if any((x - cx) ** 2 + (y - cy) ** 2 < MIN_CANDIDATE_SPACING_M ** 2 for cx, cy in chosen_xy):
            continue
        chosen.append(int(idx))
        chosen_xy.append((x, y))
        chosen_kels[kname] = chosen_kels.get(kname, 0) + 1
        if len(chosen) >= 15:
            break

    # Fallback pass if < 15 (relax per-kelurahan cap while keeping >= 300 m spacing)
    if len(chosen) < 15:
        for idx in order:
            if int(idx) in chosen:
                continue
            x, y = float(xy[idx, 0]), float(xy[idx, 1])
            if any((x - cx) ** 2 + (y - cy) ** 2 < 300.0 ** 2 for cx, cy in chosen_xy):
                continue
            chosen.append(int(idx))
            chosen_xy.append((x, y))
            if len(chosen) >= 15:
                break

    # Enrich the 15 candidate points with nearest POI & nearest public motorized road from PostGIS
    loc15_rows = []
    loc15_geoms = []
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        for rank_i, idx in enumerate(chosen, start=1):
            x, y = float(xy[idx, 0]), float(xy[idx, 1])
            cur.execute('''
                SELECT coalesce(nullif(nama,''), kategori), kategori, round((geom <-> ST_SetSRID(ST_MakePoint(%s,%s),32749))::numeric, 1)
                FROM gis.poi ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%s,%s),32749) LIMIT 1
            ''', (x, y, x, y))
            poi_name, poi_kat, poi_d = cur.fetchone()
            cur.execute('''
                SELECT coalesce(nullif(nama,''), highway), highway, round((geom <-> ST_SetSRID(ST_MakePoint(%s,%s),32749))::numeric, 1)
                FROM gis.jaringan_jalan WHERE motor = 1 ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%s,%s),32749) LIMIT 1
            ''', (x, y, x, y))
            rd_name, rd_hw, rd_d = cur.fetchone()
            loc15_rows.append({
                'rank_kandidat': rank_i,
                'kode_lokasi': f'KND_{rank_i:02d}',
                'kelurahan': kel_names[idx],
                'x_utm': round(x, 2),
                'y_utm': round(y, 2),
                'C1_skor': int(scores['C1'][idx]),
                'C2_skor': int(scores['C2'][idx]),
                'C3_skor': int(scores['C3'][idx]),
                'C4_skor': int(scores['C4'][idx]),
                'C5_skor': int(scores['C5'][idx]),
                'wp_ahp_S': round(float(s_ahp[idx]), 6),
                'wp_ahp_V': float(v_ahp[idx]),
                'wp_ahp_class': 'Tinggi',
                'sens_change_freq': int(freq[idx]),
                'poi_terdekat': f'{poi_name} ({poi_kat}, {poi_d} m)',
                'jalan_terdekat': f'{rd_name} ({rd_hw}, {rd_d} m)',
                'status_validasi': 'kandidat_awal_menunggu_penilaian_narasumber_tahap12',
                'disclaimer': 'Bukan penetapan titik berhenti resmi atau jaminan izin/keselamatan lalu lintas.',
            })
            loc15_geoms.append(Point(x, y))

    loc15_gdf_utm = gpd.GeoDataFrame(loc15_rows, geometry=loc15_geoms, crs='EPSG:32749')
    loc15_gdf_4326 = loc15_gdf_utm.to_crs(epsg=4326)
    loc15_gdf_utm['lon'] = loc15_gdf_4326.geometry.x.round(6)
    loc15_gdf_utm['lat'] = loc15_gdf_4326.geometry.y.round(6)

    loc15_csv = WP_DIR / 'prep_tahap12_kandidat_15_lokasi.csv'
    loc15_gpkg = WP_DIR / 'prep_tahap12_kandidat_15_lokasi.gpkg'
    loc15_geojson = WP_DIR / 'prep_tahap12_kandidat_15_lokasi_4326.geojson'
    loc15_gdf_utm.drop(columns='geometry').to_csv(loc15_csv, index=False, encoding='utf-8-sig')
    pyogrio.write_dataframe(loc15_gdf_utm, loc15_gpkg, layer='kandidat_15_lokasi', driver='GPKG')
    loc15_gdf_4326.to_file(loc15_geojson, driver='GeoJSON')

    # Compute min pairwise spacing among the 15 chosen locations
    c15_xy = np.array(chosen_xy)
    dmat = np.sqrt(((c15_xy[:, None, :] - c15_xy[None, :, :]) ** 2).sum(axis=2))
    np.fill_diagonal(dmat, np.inf)
    min_pair_m = float(dmat.min())

    summary = {
        'stage': 'tahap8_prep_tahap9_10_12',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'moran_lisa_cells_csv_gz': moran_path.relative_to(ROOT).as_posix(),
        'moran_lisa_cell_count': len(moran_df),
        'pca_kelurahan_csv': pca_csv.relative_to(ROOT).as_posix(),
        'pca_kelurahan_gpkg': pca_gpkg.relative_to(ROOT).as_posix(),
        'pca_kelurahan_count': len(pca_rows),
        'wp_eval_95_csv': eval_csv.relative_to(ROOT).as_posix(),
        'wp_eval_95_count': len(eval_rows),
        'kandidat_15_csv': loc15_csv.relative_to(ROOT).as_posix(),
        'kandidat_15_gpkg': loc15_gpkg.relative_to(ROOT).as_posix(),
        'kandidat_15_geojson_4326': loc15_geojson.relative_to(ROOT).as_posix(),
        'kandidat_15_count': len(loc15_rows),
        'kandidat_15_distinct_kelurahan': len({r['kelurahan'] for r in loc15_rows}),
        'kandidat_15_min_spacing_m': round(min_pair_m, 1),
    }
    (WP_DIR / 'prep_tahap9_10_12_manifest.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"Prep T9-12 OK: Moran={len(moran_df)} sel, PCA={len(pca_rows)} kelurahan, "
        f"EvalWP={len(eval_rows)} titik, Kandidat15={len(loc15_rows)} lokasi "
        f"({summary['kandidat_15_distinct_kelurahan']} kelurahan, min spacing={min_pair_m:.1f}m)"
    )
    return summary


if __name__ == '__main__':
    argparse.ArgumentParser(description='Generate Tahap 9, 10, and 12 preparation datasets').parse_args()
    run_evaluation_prep()
