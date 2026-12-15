"""Tahap 5 — Integrasi Raster Klasifikasi Tutupan Lahan Kandidat ke PostGIS (gis.tutupan_lahan).

Mempertahankan raster kandidat sebagai sumber utama, melakukan polygonisasi bersih ke
MultiPolygon EPSG:32749, memvalidasi geometri/area/overlap/indeks GiST, dan memperbarui
metadata gis.metadata_dataset secara transaksional.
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
import pyogrio
import rasterio
from rasterio.features import shapes
from psycopg.types.json import Jsonb
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))
from import_public import connect  # noqa: E402

LANDCOVER_DIR = ROOT / 'data/processed/landcover'
CAND_MANIFEST = LANDCOVER_DIR / 'candidate_model_manifest.json'
CLASS_NAMES = {
    1: 'area terbangun atau permukaan kedap air',
    2: 'vegetasi',
    3: 'lahan terbuka',
}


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


def polygonize_candidate(raster_path: Path) -> tuple[gpd.GeoDataFrame, dict[int, float]]:
    with rasterio.open(raster_path) as ds:
        if ds.crs.to_epsg() != 32749:
            raise ValueError(f'CRS raster bukan EPSG:32749: {ds.crs}')
        arr = ds.read(1)
        tf = ds.transform
        px_area = abs(tf.a * tf.e)
        raster_areas = {c: float(np.sum(arr == c) * px_area) for c in CLASS_NAMES}

        records = []
        geoms = []
        mask = arr > 0
        for geom_json, val in shapes(arr, mask=mask, transform=tf, connectivity=4):
            code = int(val)
            if code not in CLASS_NAMES:
                continue
            mp = to_multipolygon(shape(geom_json))
            if mp is None or mp.is_empty or mp.area <= 0:
                continue
            records.append({
                'kode_kelas': code,
                'kelas': CLASS_NAMES[code],
                'luas_m2': round(float(mp.area), 4),
            })
            geoms.append(mp)

    gdf = gpd.GeoDataFrame(records, geometry=geoms, crs='EPSG:32749')
    return gdf, raster_areas


def integrate_landcover(dry_run: bool = False) -> dict[str, Any]:
    if not CAND_MANIFEST.is_file():
        raise FileNotFoundError(f'Manifest model kandidat belum tersedia: {CAND_MANIFEST}')
    manifest = json.loads(CAND_MANIFEST.read_text(encoding='utf-8'))
    cand = manifest['candidate_model']
    raster_path = ROOT / cand['raster_path']
    if not raster_path.is_file():
        raise FileNotFoundError(f'Raster kandidat tidak ditemukan: {raster_path}')

    gdf, raster_areas = polygonize_candidate(raster_path)
    if len(gdf) == 0:
        raise RuntimeError('Polygonisasi menghasilkan 0 fitur; tabel tidak diubah.')

    # Check raster vs polygon area consistency BEFORE database write
    poly_areas = {c: float(gdf.loc[gdf['kode_kelas'] == c, 'luas_m2'].sum()) for c in CLASS_NAMES}
    total_raster_m2 = sum(raster_areas.values())
    total_poly_m2 = sum(poly_areas.values())
    rel_diff_pct = abs(total_poly_m2 - total_raster_m2) / max(total_raster_m2, 1.0) * 100.0
    if rel_diff_pct > 0.01:
        raise ValueError(f'Ketidaksesuaian luas raster vs poligon: {rel_diff_pct:.4f}%')

    # Save local GeoPackage companion for QGIS
    gpkg_out = LANDCOVER_DIR / 'tutupan-lahan-kandidat.gpkg'
    gdf_export = gdf.copy()
    gdf_export['metode'] = cand['label']
    gdf_export['versi_model'] = cand['version']
    gdf_export['status_model'] = cand['status']
    gdf_export['tanggal_citra'] = manifest['sensing_date']
    pyogrio.write_dataframe(gdf_export, gpkg_out, layer='tutupan_lahan_kandidat', driver='GPKG')

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '5s'")
            cur.execute("SELECT current_database(), current_user")
            if cur.fetchone() != ('uas_gis_klojen', 'klojen_app'):
                raise RuntimeError('Target DB/role tidak sesuai')

            # Additive columns on existing gis.tutupan_lahan
            cur.execute('ALTER TABLE gis.tutupan_lahan ADD COLUMN IF NOT EXISTS kode_kelas integer')
            cur.execute('ALTER TABLE gis.tutupan_lahan ADD COLUMN IF NOT EXISTS versi_model text')
            cur.execute('ALTER TABLE gis.tutupan_lahan ADD COLUMN IF NOT EXISTS status_model text')
            cur.execute('ALTER TABLE gis.tutupan_lahan ADD COLUMN IF NOT EXISTS luas_m2 double precision')
            cur.execute('ALTER TABLE gis.tutupan_lahan ADD COLUMN IF NOT EXISTS tanggal_citra date')
            cur.execute('CREATE INDEX IF NOT EXISTS tutupan_lahan_geom_gix ON gis.tutupan_lahan USING gist (geom)')
            cur.execute('CREATE INDEX IF NOT EXISTS tutupan_lahan_kelas_idx ON gis.tutupan_lahan (kode_kelas, kelas)')

            cur.execute('DELETE FROM gis.tutupan_lahan')
            ins_sql = '''
                INSERT INTO gis.tutupan_lahan (
                    metadata_id, kelas, metode, kode_kelas, versi_model, status_model, luas_m2, tanggal_citra, geom
                ) VALUES (
                    'tutupan_lahan', %s, %s, %s, %s, %s, %s, %s,
                    public.ST_Multi(public.ST_SetSRID(public.ST_GeomFromWKB(%s), 32749))
                )
            '''
            params = [
                (
                    row['kelas'],
                    cand['label'],
                    int(row['kode_kelas']),
                    cand['version'],
                    cand['status'],
                    float(row['luas_m2']),
                    manifest['sensing_date'],
                    row.geometry.wkb,
                )
                for _, row in gdf.iterrows()
            ]
            cur.executemany(ins_sql, params)

            # Spatial integrity checks inside PostgreSQL transaction
            cur.execute('''
                SELECT count(*),
                       count(*) FILTER (WHERE NOT public.ST_IsValid(geom)),
                       count(*) FILTER (WHERE public.ST_IsEmpty(geom)),
                       count(*) FILTER (WHERE public.ST_SRID(geom) <> 32749),
                       round(sum(public.ST_Area(geom))::numeric, 2)
                FROM gis.tutupan_lahan
            ''')
            n_feat, n_inv, n_emp, n_bad_srid, db_area_m2 = cur.fetchone()
            if n_inv > 0 or n_emp > 0 or n_bad_srid > 0:
                raise RuntimeError(f'Geometri tidak valid di DB: invalid={n_inv}, empty={n_emp}, bad_srid={n_bad_srid}')

            # Check unexpected polygon overlaps using GiST self-join
            cur.execute('''
                SELECT count(*) FROM gis.tutupan_lahan a
                JOIN gis.tutupan_lahan b ON a.id < b.id AND a.geom && b.geom
                WHERE public.ST_Relate(a.geom, b.geom, '2********')
            ''')
            n_overlaps = cur.fetchone()[0]
            if n_overlaps > 0:
                raise RuntimeError(f'Ditemukan {n_overlaps} pasangan poligon saling tumpang tindih!')

            # Update metadata_dataset for tutupan_lahan
            meta_detail = {
                'stage': 'tahap5',
                'updated_utc': datetime.now(timezone.utc).isoformat(),
                'scene_id': manifest['scene_id'],
                'sensing_date': manifest['sensing_date'],
                'model_kandidat': cand['label'],
                'versi_model': cand['version'],
                'status_model': cand['status'],
                'raster_sumber': cand['raster_path'],
                'raster_sha256': cand['raster_sha256'],
                'jumlah_fitur_poligon': int(n_feat),
                'luas_total_m2': float(db_area_m2),
                'luas_raster_m2': round(total_raster_m2, 2),
                'selisih_luas_persen': round(rel_diff_pct, 6),
                'dev_cv_metrics': cand['dev_cv_metrics'],
                'catatan': 'Raster tetap sumber utama C4; poligon PostGIS adalah hasil polygonisasi 4-connectivity kandidat sampai evaluasi Tahap 10 selesai.',
            }
            cur.execute(
                '''UPDATE gis.metadata_dataset
                   SET sumber = %s, status = 'vektor', detail = %s
                   WHERE id = 'tutupan_lahan' ''',
                (f"Klasifikasi Sentinel-2B 11 Okt 2026 ({cand['label']} {cand['version']})", Jsonb(meta_detail)),
            )

            if dry_run:
                conn.rollback()
            else:
                conn.commit()

    result = {
        'mode': 'dry_run_rollback' if dry_run else 'applied',
        'features_inserted': int(n_feat),
        'invalid_geom': int(n_inv),
        'empty_geom': int(n_emp),
        'overlaps': int(n_overlaps),
        'db_area_m2': float(db_area_m2),
        'raster_area_m2': round(total_raster_m2, 2),
        'area_diff_pct': round(rel_diff_pct, 6),
        'candidate_model': cand['label'],
        'version': cand['version'],
        'gpkg_companion': gpkg_out.relative_to(ROOT).as_posix(),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Integrasi polygon tutupan lahan kandidat Tahap 5 ke PostGIS')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    integrate_landcover(dry_run=args.dry_run)
