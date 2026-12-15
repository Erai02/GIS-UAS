"""Tahap 11.1 — Integrasi Layer Sensitivitas Aktual (frekuensi 0–10) & Statistik Publik WebGIS ke PostGIS.

Perbaikan hasil code review Tahap 11:
1. Mempolygonisasi raster aktual `data/processed/wp/sensitivity/wp-sensitivity-change-frequency.tif`
   (frekuensi perubahan kelas 0–10 dari 10 skenario OAT ±20%, bukan poligon kesesuaian AHP) ke tabel
   `gis.wp_sensitivitas_zona` (MultiPolygon EPSG:32749, GiST, dipotong rapi per 11 kelurahan).
   Definisi baku: Stabil (frekuensi_ubah = 0), Sensitif (frekuensi_ubah > 0).
2. Membuat/memperbarui tabel agregat `gis.webgis_stats_publik` (tanpa data individu/NIM/foto)
   agar API WebGIS publik tidak bergantung langsung pada tabel survei privat saat dideploy ke server publik.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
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
SENS_TIF = WP_DIR / 'sensitivity/wp-sensitivity-change-frequency.tif'
KEL_GPKG = WP_DIR / 'prep_tahap9_pca_kelurahan.gpkg'
VERSION_TAG = 'tahap11.1-sens-v1'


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


def polygonize_sensitivity_by_kelurahan() -> tuple[gpd.GeoDataFrame, float]:
    """Polygonisasi frekuensi perubahan kelas 0–10 (NoData=255) dan overlay per 11 kelurahan."""
    with rasterio.open(SENS_TIF) as ds:
        if ds.crs.to_epsg() != 32749:
            raise ValueError(f'CRS sensitivitas bukan EPSG:32749: {ds.crs}')
        arr = ds.read(1)
        tf = ds.transform
        px_area = abs(tf.a * tf.e)
        valid_mask = arr != 255
        raster_area = float(np.sum(valid_mask) * px_area)

        rows = []
        geoms = []
        for gj, val in shapes(arr, mask=valid_mask, transform=tf, connectivity=4):
            freq = int(val)
            if freq < 0 or freq > 10:
                continue
            mp = to_multipolygon(shape(gj))
            if mp is None or mp.area <= 0:
                continue
            rows.append({
                'frekuensi_ubah': freq,
                'status_stabilitas': 'Stabil' if freq == 0 else 'Sensitif',
                'kategori_frekuensi': (
                    '0 (Stabil penuh)' if freq == 0
                    else '1–2 (Sensitif ringan)' if freq <= 2
                    else '3–4 (Sensitif sedang)' if freq <= 4
                    else '5–10 (Sensitif tinggi)'
                ),
            })
            geoms.append(mp)

    sens_gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs='EPSG:32749')
    # Dissolve by frequency first so overlay with 11 kelurahan produces compact, exact polygons
    dissolved = sens_gdf.dissolve(by=['frekuensi_ubah', 'status_stabilitas', 'kategori_frekuensi'], as_index=False)

    kel_gdf = gpd.read_file(KEL_GPKG, layer='pca_kelurahan')[['kode_kel', 'kelurahan', 'geometry']].to_crs('EPSG:32749')
    inter = gpd.overlay(dissolved, kel_gdf, how='intersection', keep_geom_type=False)
    clean_rows = []
    clean_geoms = []
    for _, r in inter.iterrows():
        mp = to_multipolygon(r['geometry'])
        if mp is None or mp.area < 1.0:
            continue
        clean_rows.append({
            'kode_kel': r['kode_kel'],
            'kelurahan': r['kelurahan'],
            'frekuensi_ubah': int(r['frekuensi_ubah']),
            'status_stabilitas': r['status_stabilitas'],
            'kategori_frekuensi': r['kategori_frekuensi'],
            'luas_m2': round(float(mp.area), 4),
            'luas_ha': round(float(mp.area) / 10000.0, 4),
            'versi_analisis': VERSION_TAG,
        })
        clean_geoms.append(mp)

    out_gdf = gpd.GeoDataFrame(clean_rows, geometry=clean_geoms, crs='EPSG:32749')
    return out_gdf, raster_area


def integrate_tahap11_1(dry_run: bool = False) -> dict[str, Any]:
    sens_gdf, raster_area = polygonize_sensitivity_by_kelurahan()
    poly_area = float(sens_gdf['luas_m2'].sum())
    rel_diff = abs(poly_area - raster_area) / raster_area
    if rel_diff > 0.01:
        raise ValueError(f'Selisih luas poligon sensitivitas vs raster terlalu besar: {poly_area:.1f} vs {raster_area:.1f} m2')

    # Save GeoPackage companion for QGIS
    out_gpkg = WP_DIR / 'sensitivity/wp-sensitivitas-zona.gpkg'
    pyogrio.write_dataframe(sens_gdf, out_gpkg, layer='wp_sensitivitas_zona', driver='GPKG')

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            # 1. Apply Tahap 12 validation schema (additive)
            t12_sql = ROOT / 'database/tahap12_validasi.sql'
            if t12_sql.is_file():
                cur.execute(t12_sql.read_text(encoding='utf-8'))

            # 2. gis.wp_sensitivitas_zona
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.wp_sensitivitas_zona (
                    id                  SERIAL PRIMARY KEY,
                    kode_kel            TEXT NOT NULL,
                    kelurahan           TEXT NOT NULL,
                    frekuensi_ubah      SMALLINT NOT NULL CHECK (frekuensi_ubah BETWEEN 0 AND 10),
                    status_stabilitas   TEXT NOT NULL CHECK (status_stabilitas IN ('Stabil', 'Sensitif')),
                    kategori_frekuensi  TEXT NOT NULL,
                    luas_m2             DOUBLE PRECISION NOT NULL,
                    luas_ha             DOUBLE PRECISION NOT NULL,
                    versi_analisis      TEXT NOT NULL,
                    geom                geometry(MultiPolygon, 32749) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_wp_sensitivitas_zona_geom
                    ON gis.wp_sensitivitas_zona USING GIST (geom);
                CREATE INDEX IF NOT EXISTS idx_wp_sensitivitas_zona_filter
                    ON gis.wp_sensitivitas_zona (kelurahan, status_stabilitas, frekuensi_ubah);
            ''')
            cur.execute('TRUNCATE TABLE gis.wp_sensitivitas_zona RESTART IDENTITY')
            cur.executemany(
                '''
                INSERT INTO gis.wp_sensitivitas_zona (
                    kode_kel, kelurahan, frekuensi_ubah, status_stabilitas, kategori_frekuensi,
                    luas_m2, luas_ha, versi_analisis, geom
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s, ST_Multi(ST_MakeValid(ST_GeomFromWKB(%s, 32749))))
                ''',
                [
                    (
                        r['kode_kel'], r['kelurahan'], int(r['frekuensi_ubah']),
                        r['status_stabilitas'], r['kategori_frekuensi'],
                        float(r['luas_m2']), float(r['luas_ha']), r['versi_analisis'],
                        r['geometry'].wkb,
                    )
                    for _, r in sens_gdf.iterrows()
                ],
            )

            # 3. Public-safe aggregate stats table (decouples public WebGIS from private survey tables)
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.webgis_stats_publik (
                    kunci               TEXT PRIMARY KEY,
                    jumlah_pengiriman   INTEGER NOT NULL,
                    jumlah_disahkan     INTEGER NOT NULL,
                    kandidat_wp         INTEGER NOT NULL,
                    kandidat_citra      INTEGER NOT NULL,
                    status_verifikasi   TEXT NOT NULL,
                    catatan_privasi     TEXT NOT NULL,
                    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
            ''')
            n_pengiriman = cur.execute('SELECT count(*)::int FROM gis.survei_staging').fetchone()[0]
            n_disahkan = cur.execute(
                "SELECT count(*)::int FROM gis.survei_validasi_t41 WHERE lower(coalesce(human_keputusan_petugas, '')) = 'terverifikasi'"
            ).fetchone()[0]
            n_kand_wp = cur.execute('SELECT count(*)::int FROM gis.survei_kandidat_wp_t41').fetchone()[0]
            n_kand_citra = cur.execute('SELECT count(*)::int FROM gis.survei_kandidat_uji_citra_t41').fetchone()[0]
            status_txt = (
                f'Seluruh {n_disahkan}/{n_pengiriman} foto survei telah disahkan manusia.'
                if n_disahkan == n_pengiriman and n_pengiriman > 0
                else f'Konfirmasi foto manusia aktual: {n_disahkan}/{n_pengiriman} disahkan; analisis WP berbasis data spasial publik.'
            )
            cur.execute(
                '''
                INSERT INTO gis.webgis_stats_publik (
                    kunci, jumlah_pengiriman, jumlah_disahkan, kandidat_wp, kandidat_citra,
                    status_verifikasi, catatan_privasi, updated_at
                ) VALUES ('ringkasan_survei', %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (kunci) DO UPDATE SET
                    jumlah_pengiriman = EXCLUDED.jumlah_pengiriman,
                    jumlah_disahkan = EXCLUDED.jumlah_disahkan,
                    kandidat_wp = EXCLUDED.kandidat_wp,
                    kandidat_citra = EXCLUDED.kandidat_citra,
                    status_verifikasi = EXCLUDED.status_verifikasi,
                    updated_at = NOW()
                ''',
                (
                    n_pengiriman, n_disahkan, n_kand_wp, n_kand_citra, status_txt,
                    'Tabel agregat publik tanpa NIM, foto, UUID, atau koordinat survei individu.',
                ),
            )

            # Register in gis.metadata_dataset
            cur.execute(
                '''
                INSERT INTO gis.metadata_dataset (id, sumber, status, detail)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET detail = EXCLUDED.detail
                ''',
                (
                    'tahap11_1-wp-sensitivitas-zona',
                    'Polygonisasi wp-sensitivity-change-frequency.tif (OAT ±20%)',
                    'vektor',
                    Jsonb({'jumlah_poligon': int(len(sens_gdf)), 'crs': 'EPSG:32749', 'versi': VERSION_TAG}),
                ),
            )

            n_rows = cur.execute('SELECT count(*)::int FROM gis.wp_sensitivitas_zona').fetchone()[0]
            n_stab = cur.execute("SELECT count(*)::int FROM gis.wp_sensitivitas_zona WHERE status_stabilitas = 'Stabil'").fetchone()[0]
            n_sens = cur.execute("SELECT count(*)::int FROM gis.wp_sensitivitas_zona WHERE status_stabilitas = 'Sensitif'").fetchone()[0]
            if dry_run:
                conn.rollback()
                print(f'DRY RUN Tahap 11.1 PostGIS OK: {n_rows} poligon (Stabil={n_stab}, Sensitif={n_sens})')
            else:
                conn.commit()
                print(f'Integrasi Tahap 11.1 PostGIS COMMITTED OK: wp_sensitivitas_zona={n_rows} (Stabil={n_stab}, Sensitif={n_sens}), webgis_stats_publik updated ({n_disahkan}/{n_pengiriman})')

    return {'wp_sensitivitas_zona': n_rows, 'stabil_rows': n_stab, 'sensitif_rows': n_sens, 'gpkg': str(out_gpkg)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Integrasi layer sensitivitas aktual & ringkasan publik WebGIS')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    integrate_tahap11_1(dry_run=args.dry_run)
