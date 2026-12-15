"""Tahap 8 — Integrasi Hasil Weighted Product, Sensitivitas, Zona Kesesuaian & Ringkasan Kelurahan ke PostGIS.

Additive & idempotent (tidak menghapus layer publik Tahap 3, survei Tahap 4/4.1, atau tutupan lahan Tahap 5).
Membuat / memperbarui:
- gis.wp_hasil_ahp (polygonisasi 3 kelas WP-AHP, MultiPolygon EPSG:32749, GiST)
- gis.wp_hasil_entropy (polygonisasi 3 kelas WP-Entropy, MultiPolygon EPSG:32749, GiST)
- gis.wp_zona_kesesuaian (layer zona kesesuaian per kelurahan + stabilitas untuk WebGIS, GiST)
- gis.wp_kelurahan_ringkasan (11 kelurahan dengan indikator PCA & proporsi kelas, GiST)
- gis.wp_kandidat_15_lokasi (15 titik kandidat awal kelas Tinggi stabil, Point EPSG:32749, GiST)
- gis.wp_sensitivitas (10 skenario sensitivitas OAT ±20% lengkap dengan matriks transisi)
- gis.wp_metadata (metadata bobot, ambang kelas, ranking sensitivitas, checksum)
Plus ekspor WebGIS EPSG:4326 GeoJSON (`data/processed/wp/webgis_zona_kesesuaian_4326.geojson`).
"""
from __future__ import annotations

import argparse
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
from psycopg.types.json import Jsonb
from rasterio.features import shapes
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))

from import_public import connect  # noqa: E402

WP_DIR = ROOT / 'data/processed/wp'
WEIGHTS_DIR = ROOT / 'data/processed/weights'
CRITERIA_DIR = ROOT / 'data/processed/criteria'
CLASS_NAMES = {1: 'Rendah', 2: 'Sedang', 3: 'Tinggi'}
VERSION_TAG = 'tahap8-wp-v1'


def to_multipolygon(geom: Any) -> MultiPolygon | None:
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom]) if not geom.is_empty else None
    if isinstance(geom, MultiPolygon):
        return geom if not geom.is_empty else None
    polys = [g for g in getattr(geom, 'geoms', []) if isinstance(g, Polygon) and not g.is_empty]
    return MultiPolygon(polys) if polys else None


def polygonize_class_raster(raster_path: Path, method_label: str) -> tuple[gpd.GeoDataFrame, float]:
    with rasterio.open(raster_path) as ds:
        if ds.crs.to_epsg() != 32749:
            raise ValueError(f'CRS bukan EPSG:32749: {ds.crs}')
        arr = ds.read(1)
        tf = ds.transform
        px_area = abs(tf.a * tf.e)
        raster_area = float(np.sum(arr > 0) * px_area)
        rows = []
        geoms = []
        for gj, val in shapes(arr, mask=(arr > 0), transform=tf, connectivity=4):
            code = int(val)
            if code not in CLASS_NAMES:
                continue
            mp = to_multipolygon(shape(gj))
            if mp is None or mp.area <= 0:
                continue
            rows.append({
                'kode_kelas': code,
                'nama_kelas': CLASS_NAMES[code],
                'metode_bobot': method_label,
                'versi_analisis': VERSION_TAG,
                'luas_m2': round(float(mp.area), 4),
            })
            geoms.append(mp)
    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs='EPSG:32749')
    return gdf, raster_area


def integrate_tahap8(dry_run: bool = False) -> dict[str, Any]:
    crit_m = json.loads((CRITERIA_DIR / 'criteria_manifest.json').read_text(encoding='utf-8'))
    w_sum = json.loads((WEIGHTS_DIR / 'weights_summary.json').read_text(encoding='utf-8'))
    calc_m = json.loads((WP_DIR / 'wp_calculation_manifest.json').read_text(encoding='utf-8'))
    cls_m = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    sens_m = json.loads((WP_DIR / 'sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))
    comp_m = json.loads((WP_DIR / 'comparison/wp_comparison_manifest.json').read_text(encoding='utf-8'))

    ahp_gdf, ahp_r_area = polygonize_class_raster(ROOT / cls_m['wp_ahp']['raster'], 'WP-AHP')
    ent_gdf, ent_r_area = polygonize_class_raster(ROOT / cls_m['wp_entropy_fixed_threshold']['raster'], 'WP-Entropy')

    ahp_p_area = float(ahp_gdf['luas_m2'].sum())
    ent_p_area = float(ent_gdf['luas_m2'].sum())
    if abs(ahp_p_area - ahp_r_area) / ahp_r_area > 1e-4:
        raise ValueError(f'Selisih luas AHP raster vs poligon terlalu besar: {ahp_p_area} vs {ahp_r_area}')
    if abs(ent_p_area - ent_r_area) / ent_r_area > 1e-4:
        raise ValueError(f'Selisih luas Entropy raster vs poligon terlalu besar: {ent_p_area} vs {ent_r_area}')

    # Save GeoPackage companions for QGIS
    pyogrio.write_dataframe(ahp_gdf, WP_DIR / 'ahp/wp-ahp-zona.gpkg', layer='wp_hasil_ahp', driver='GPKG')
    pyogrio.write_dataframe(ent_gdf, WP_DIR / 'entropy/wp-entropy-zona.gpkg', layer='wp_hasil_entropy', driver='GPKG')

    pca_gdf = gpd.read_file(WP_DIR / 'prep_tahap9_pca_kelurahan.gpkg', layer='pca_kelurahan')
    loc15_gdf = gpd.read_file(WP_DIR / 'prep_tahap12_kandidat_15_lokasi.gpkg', layer='kandidat_15_lokasi')

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            if cur.execute("SELECT current_database(), current_user").fetchone() != ('uas_gis_klojen', 'klojen_app'):
                raise RuntimeError('Database atau user tidak sesuai')

            # 1. gis.wp_hasil_ahp & gis.wp_hasil_entropy
            for tbl in ('wp_hasil_ahp', 'wp_hasil_entropy'):
                cur.execute(f'''
                    CREATE TABLE IF NOT EXISTS gis.{tbl} (
                        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                        kode_kelas integer NOT NULL CHECK (kode_kelas IN (1,2,3)),
                        nama_kelas text NOT NULL,
                        metode_bobot text NOT NULL,
                        versi_analisis text NOT NULL,
                        luas_m2 double precision NOT NULL CHECK (luas_m2 > 0),
                        geom public.geometry(MultiPolygon, 32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
                    )
                ''')
                cur.execute(f'CREATE INDEX IF NOT EXISTS {tbl}_geom_gix ON gis.{tbl} USING gist (geom)')
                cur.execute(f'CREATE INDEX IF NOT EXISTS {tbl}_kelas_idx ON gis.{tbl} (kode_kelas)')
                cur.execute(f'DELETE FROM gis.{tbl}')

            ins_poly = '''
                INSERT INTO gis.{tbl} (kode_kelas, nama_kelas, metode_bobot, versi_analisis, luas_m2, geom)
                VALUES (%s,%s,%s,%s,%s, public.ST_Multi(public.ST_SetSRID(public.ST_GeomFromWKB(%s), 32749)))
            '''
            cur.executemany(
                ins_poly.format(tbl='wp_hasil_ahp'),
                [(int(r.kode_kelas), r.nama_kelas, r.metode_bobot, r.versi_analisis, float(r.luas_m2), r.geometry.wkb) for r in ahp_gdf.itertuples()],
            )
            cur.executemany(
                ins_poly.format(tbl='wp_hasil_entropy'),
                [(int(r.kode_kelas), r.nama_kelas, r.metode_bobot, r.versi_analisis, float(r.luas_m2), r.geometry.wkb) for r in ent_gdf.itertuples()],
            )

            # 2. gis.wp_zona_kesesuaian (WebGIS-ready dissolved by kelurahan x class from AHP baseline)
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_zona_kesesuaian (
                    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    kode_kel text NOT NULL,
                    kelurahan text NOT NULL,
                    kode_kelas integer NOT NULL CHECK (kode_kelas IN (1,2,3)),
                    nama_kelas text NOT NULL,
                    metode_bobot text NOT NULL,
                    versi_model text NOT NULL,
                    status_sensitivitas text NOT NULL,
                    luas_m2 double precision NOT NULL CHECK (luas_m2 > 0),
                    luas_ha double precision NOT NULL CHECK (luas_ha > 0),
                    geom public.geometry(MultiPolygon, 32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
                )
            ''')
            cur.execute('CREATE INDEX IF NOT EXISTS wp_zona_kesesuaian_geom_gix ON gis.wp_zona_kesesuaian USING gist (geom)')
            cur.execute('CREATE INDEX IF NOT EXISTS wp_zona_kesesuaian_kel_kelas_idx ON gis.wp_zona_kesesuaian (kode_kel, kode_kelas)')
            cur.execute('DELETE FROM gis.wp_zona_kesesuaian')
            cur.execute('''
                WITH clipped AS (
                    SELECT b.kode_kel, b.kelurahan, a.kode_kelas, a.nama_kelas,
                           public.ST_CollectionExtract(public.ST_MakeValid(public.ST_Intersection(a.geom, b.geom)), 3) AS g
                    FROM gis.wp_hasil_ahp a
                    JOIN gis.batas_kelurahan b ON a.geom && b.geom AND public.ST_Intersects(a.geom, b.geom)
                ),
                dissolved AS (
                    SELECT kode_kel, kelurahan, kode_kelas, nama_kelas,
                           public.ST_Multi(public.ST_MakeValid(public.ST_UnaryUnion(public.ST_Collect(g)))) AS geom
                    FROM clipped
                    WHERE g IS NOT NULL AND NOT public.ST_IsEmpty(g)
                    GROUP BY kode_kel, kelurahan, kode_kelas, nama_kelas
                )
                INSERT INTO gis.wp_zona_kesesuaian (
                    kode_kel, kelurahan, kode_kelas, nama_kelas, metode_bobot, versi_model,
                    status_sensitivitas, luas_m2, luas_ha, geom
                )
                SELECT kode_kel, kelurahan, kode_kelas, nama_kelas,
                       'WP-AHP', %s,
                       'baseline_teruji_10_skenario_oat_20pct',
                       round(public.ST_Area(geom)::numeric, 2),
                       round((public.ST_Area(geom) / 10000.0)::numeric, 4),
                       geom
                FROM dissolved
                WHERE public.ST_Area(geom) > 0.01
            ''', (VERSION_TAG,))

            # 3. gis.wp_kelurahan_ringkasan
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_kelurahan_ringkasan (
                    kode_kel text PRIMARY KEY,
                    kelurahan text NOT NULL,
                    luas_km2 double precision NOT NULL,
                    piksel_valid integer NOT NULL,
                    mean_c1_dist_m double precision NOT NULL,
                    kepadatan_jiwa_per_km2 integer NOT NULL,
                    mean_c3_dist_m double precision NOT NULL,
                    pct_terbangun double precision NOT NULL,
                    pct_vegetasi double precision NOT NULL,
                    mean_c5_dist_m double precision NOT NULL,
                    mean_wp_ahp_s double precision NOT NULL,
                    mean_wp_ahp_v double precision NOT NULL,
                    pct_kelas_rendah double precision NOT NULL,
                    pct_kelas_sedang double precision NOT NULL,
                    pct_kelas_tinggi double precision NOT NULL,
                    mean_sens_freq double precision NOT NULL,
                    geom public.geometry(MultiPolygon, 32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
                )
            ''')
            cur.execute('CREATE INDEX IF NOT EXISTS wp_kelurahan_ringkasan_geom_gix ON gis.wp_kelurahan_ringkasan USING gist (geom)')
            cur.execute('DELETE FROM gis.wp_kelurahan_ringkasan')
            cur.executemany(
                '''INSERT INTO gis.wp_kelurahan_ringkasan VALUES (
                       %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                       public.ST_Multi(public.ST_SetSRID(public.ST_GeomFromWKB(%s), 32749))
                   )''',
                [
                    (
                        r.kode_kel, r.kelurahan, float(r.luas_km2), int(r.piksel_valid), float(r.mean_c1_dist_m),
                        int(r.kepadatan_jiwa_per_km2), float(r.mean_c3_dist_m), float(r.pct_terbangun),
                        float(r.pct_vegetasi), float(r.mean_c5_dist_m), float(r.mean_wp_ahp_S),
                        float(r.mean_wp_ahp_V), float(r.pct_kelas_rendah), float(r.pct_kelas_sedang),
                        float(r.pct_kelas_tinggi), float(r.mean_sens_freq), r.geometry.wkb,
                    )
                    for r in pca_gdf.itertuples()
                ],
            )

            # 4. gis.wp_kandidat_15_lokasi
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_kandidat_15_lokasi (
                    kode_lokasi text PRIMARY KEY,
                    rank_kandidat integer NOT NULL UNIQUE,
                    kelurahan text NOT NULL,
                    c1_skor integer NOT NULL,
                    c2_skor integer NOT NULL,
                    c3_skor integer NOT NULL,
                    c4_skor integer NOT NULL,
                    c5_skor integer NOT NULL,
                    wp_ahp_s double precision NOT NULL,
                    wp_ahp_v double precision NOT NULL,
                    wp_ahp_class text NOT NULL,
                    sens_change_freq integer NOT NULL,
                    poi_terdekat text NOT NULL,
                    jalan_terdekat text NOT NULL,
                    status_validasi text NOT NULL,
                    geom public.geometry(Point, 32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
                )
            ''')
            cur.execute('CREATE INDEX IF NOT EXISTS wp_kandidat_15_lokasi_geom_gix ON gis.wp_kandidat_15_lokasi USING gist (geom)')
            cur.execute('DELETE FROM gis.wp_kandidat_15_lokasi')
            cur.executemany(
                '''INSERT INTO gis.wp_kandidat_15_lokasi VALUES (
                       %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                       public.ST_SetSRID(public.ST_GeomFromWKB(%s), 32749)
                   )''',
                [
                    (
                        r.kode_lokasi, int(r.rank_kandidat), r.kelurahan, int(r.C1_skor), int(r.C2_skor),
                        int(r.C3_skor), int(r.C4_skor), int(r.C5_skor), float(r.wp_ahp_S), float(r.wp_ahp_V),
                        r.wp_ahp_class, int(r.sens_change_freq), r.poi_terdekat, r.jalan_terdekat,
                        r.status_validasi, r.geometry.wkb,
                    )
                    for r in loc15_gdf.itertuples()
                ],
            )

            # 5. gis.wp_sensitivitas
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_sensitivitas (
                    scenario text PRIMARY KEY,
                    criterion text NOT NULL,
                    delta_pre_norm_pct double precision NOT NULL,
                    weight_initial double precision NOT NULL,
                    weight_pre_norm double precision NOT NULL,
                    weight_final_norm double precision NOT NULL,
                    actual_norm_weight_change_pct double precision NOT NULL,
                    valid_pixels integer NOT NULL,
                    changed_pixels integer NOT NULL,
                    changed_pct double precision NOT NULL,
                    upgraded_pixels integer NOT NULL,
                    downgraded_pixels integer NOT NULL,
                    changed_area_ha double precision NOT NULL,
                    transition_matrix jsonb NOT NULL
                )
            ''')
            cur.execute('DELETE FROM gis.wp_sensitivitas')
            cur.executemany(
                'INSERT INTO gis.wp_sensitivitas VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                [
                    (
                        s['scenario'], s['criterion'], s['delta_pre_norm_pct'], s['weight_initial'],
                        s['weight_pre_norm'], s['weight_final_norm'], s['actual_norm_weight_change_pct'],
                        s['valid_pixels'], s['changed_pixels'], s['changed_pct'], s['upgraded_pixels'],
                        s['downgraded_pixels'], s['changed_area_ha'], Jsonb(s['transition_matrix_3x3']),
                    )
                    for s in sens_m['scenarios']
                ],
            )

            # 6. gis.wp_metadata
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_metadata (
                    key text PRIMARY KEY,
                    versi text NOT NULL,
                    diperbarui_utc timestamptz NOT NULL DEFAULT now(),
                    detail jsonb NOT NULL
                )
            ''')
            meta_entries = [
                ('criteria_manifest', crit_m['config_version'], crit_m),
                ('weights_summary', 'tahap7-weights-v1', w_sum),
                ('wp_classification', VERSION_TAG, cls_m),
                ('wp_comparison', VERSION_TAG, comp_m),
                ('wp_sensitivity_summary', VERSION_TAG, {k: v for k, v in sens_m.items() if k != 'scenarios'}),
            ]
            for k, ver, det in meta_entries:
                cur.execute(
                    '''INSERT INTO gis.wp_metadata (key, versi, diperbarui_utc, detail)
                       VALUES (%s,%s,now(),%s)
                       ON CONFLICT (key) DO UPDATE SET versi=EXCLUDED.versi, diperbarui_utc=now(), detail=EXCLUDED.detail''',
                    (k, ver, Jsonb(det)),
                )

            # Verify zero invalid/empty/overlaps on wp_hasil_ahp & wp_hasil_entropy
            for tbl in ('wp_hasil_ahp', 'wp_hasil_entropy'):
                cur.execute(f'''
                    SELECT count(*),
                           count(*) FILTER (WHERE NOT public.ST_IsValid(geom)),
                           count(*) FILTER (WHERE public.ST_IsEmpty(geom)),
                           count(*) FILTER (WHERE public.ST_SRID(geom) <> 32749)
                    FROM gis.{tbl}
                ''')
                cnt, inv, emp, bad_srid = cur.fetchone()
                if inv > 0 or emp > 0 or bad_srid > 0 or cnt == 0:
                    raise RuntimeError(f'Validasi geometri {tbl} gagal: cnt={cnt}, inv={inv}, emp={emp}, bad_srid={bad_srid}')
                cur.execute(f'''
                    SELECT count(*) FROM gis.{tbl} a
                    JOIN gis.{tbl} b ON a.id < b.id AND a.geom && b.geom
                    WHERE public.ST_Relate(a.geom, b.geom, '2********')
                ''')
                if cur.fetchone()[0] > 0:
                    raise RuntimeError(f'Ditemukan overlap pada gis.{tbl}')

            # Export WebGIS GeoJSON in EPSG:4326 from gis.wp_zona_kesesuaian
            cur.execute('''
                SELECT kode_kel, kelurahan, kode_kelas, nama_kelas, metode_bobot, versi_model,
                       status_sensitivitas, luas_m2, luas_ha,
                       public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6)::jsonb
                FROM gis.wp_zona_kesesuaian
                ORDER BY kode_kel, kode_kelas
            ''')
            z_rows = cur.fetchall()

            if dry_run:
                conn.rollback()
            else:
                conn.commit()

    # Write WebGIS EPSG:4326 GeoJSON
    fc = {
        'type': 'FeatureCollection',
        'name': 'wp_zona_kesesuaian_klojen_4326',
        'metadata': {
            'source_table': 'gis.wp_zona_kesesuaian',
            'storage_crs': 'EPSG:32749',
            'webgis_crs': 'EPSG:4326',
            'method': 'WP-AHP',
            'version': VERSION_TAG,
            'generated_utc': datetime.now(timezone.utc).isoformat(),
        },
        'features': [
            {
                'type': 'Feature',
                'properties': {
                    'kode_kel': r[0], 'kelurahan': r[1], 'kode_kelas': r[2], 'nama_kelas': r[3],
                    'metode_bobot': r[4], 'versi_model': r[5], 'status_sensitivitas': r[6],
                    'luas_m2': r[7], 'luas_ha': r[8],
                },
                'geometry': r[9],
            }
            for r in z_rows
        ],
    }
    webgis_gj = WP_DIR / 'webgis_zona_kesesuaian_4326.geojson'
    webgis_gj.write_text(json.dumps(fc, ensure_ascii=False), encoding='utf-8')

    summary = {
        'mode': 'dry_run_rollback' if dry_run else 'applied',
        'wp_hasil_ahp_features': len(ahp_gdf),
        'wp_hasil_entropy_features': len(ent_gdf),
        'wp_zona_kesesuaian_features': len(z_rows),
        'wp_kelurahan_ringkasan_features': len(pca_gdf),
        'wp_kandidat_15_lokasi_features': len(loc15_gdf),
        'wp_sensitivitas_rows': len(sens_m['scenarios']),
        'ahp_area_m2': round(ahp_p_area, 2),
        'entropy_area_m2': round(ent_p_area, 2),
        'webgis_geojson_4326': webgis_gj.relative_to(ROOT).as_posix(),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Integrasi hasil Tahap 8 ke PostGIS')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    integrate_tahap8(dry_run=args.dry_run)
