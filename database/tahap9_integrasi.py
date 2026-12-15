"""Tahap 9 — Integrasi Hasil Autokorelasi Spasial (Moran's I, LISA) dan PCA ke PostGIS.

Additive & idempotent (tidak menghapus tabel Tahap 1–8).
Membuat / memperbarui:
- gis.moran_global             (statistik Global Moran's I + diagnostik matriks bobot Queen + eksploratif 11 kel)
- gis.lisa_zona                (polygonisasi klaster LISA FDR dan raw, MultiPolygon EPSG:32749, GiST)
- gis.lisa_kelurahan_ringkasan (agregasi LISA per 11 kelurahan, MultiPolygon EPSG:32749, GiST)
- gis.pca_kelurahan            (skor PC1/PC2, klaster PC1, & profil C1-C5 11 kelurahan, MultiPolygon EPSG:32749, GiST)
- gis.pca_metadata             (loading, eigenvalue, explained variance, evaluasi k=2..4, perbandingan PCA-LISA)
Plus GeoPackage LISA zona (`data/processed/spatial_stats/lisa-zona.gpkg`) untuk QGIS Tahap 11.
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

STATS_DIR = ROOT / 'data/processed/spatial_stats'
VERSION_TAG = 'tahap9-spatial-pca-v1'
LISA_LABELS = {
    0: 'Tidak signifikan',
    1: 'High-High',
    2: 'Low-Low',
    3: 'High-Low',
    4: 'Low-High',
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


def polygonize_lisa_raster(raster_path: Path, mode_label: str) -> tuple[gpd.GeoDataFrame, float]:
    """Polygonisasi raster klaster LISA (kode 0..4, NoData 255) menjadi MultiPolygon EPSG:32749."""
    with rasterio.open(raster_path) as ds:
        if ds.crs.to_epsg() != 32749:
            raise ValueError(f'CRS bukan EPSG:32749: {ds.crs}')
        arr = ds.read(1)
        tf = ds.transform
        px_area = abs(tf.a * tf.e)
        valid_mask = arr != 255
        raster_area = float(np.sum(valid_mask) * px_area)

        rows = []
        geoms = []
        for gj, val in shapes(arr, mask=valid_mask, transform=tf, connectivity=4):
            code = int(val)
            if code not in LISA_LABELS:
                continue
            mp = to_multipolygon(shape(gj))
            if mp is None or mp.area <= 0:
                continue
            rows.append({
                'mode_koreksi': mode_label,
                'kode_klaster': code,
                'nama_klaster': LISA_LABELS[code],
                'luas_m2': round(float(mp.area), 4),
                'versi_analisis': VERSION_TAG,
            })
            geoms.append(mp)
    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs='EPSG:32749')
    return gdf, raster_area


def integrate_tahap9(dry_run: bool = False) -> dict[str, Any]:
    moran_data = json.loads((STATS_DIR / 'moran_global.json').read_text(encoding='utf-8'))
    lisa_data = json.loads((STATS_DIR / 'lisa_summary.json').read_text(encoding='utf-8'))
    pca_data = json.loads((STATS_DIR / 'pca_clustering_summary.json').read_text(encoding='utf-8'))

    fdr_gdf, fdr_r_area = polygonize_lisa_raster(STATS_DIR / 'lisa-cluster-fdr.tif', 'fdr_bh')
    raw_gdf, raw_r_area = polygonize_lisa_raster(STATS_DIR / 'lisa-cluster-raw.tif', 'raw_uncorrected')

    for lbl, gdf, r_area in (('fdr_bh', fdr_gdf, fdr_r_area), ('raw_uncorrected', raw_gdf, raw_r_area)):
        p_area = float(gdf['luas_m2'].sum())
        if abs(p_area - r_area) / r_area > 1e-4:
            raise ValueError(f'Selisih luas LISA {lbl} raster vs poligon: {p_area} vs {r_area}')

    lisa_all_gdf = pd.concat([fdr_gdf, raw_gdf], ignore_index=True)
    lisa_all_gdf = gpd.GeoDataFrame(lisa_all_gdf, geometry='geometry', crs='EPSG:32749')
    pyogrio.write_dataframe(fdr_gdf, STATS_DIR / 'lisa-zona.gpkg', layer='lisa_zona_fdr', driver='GPKG')
    pyogrio.write_dataframe(raw_gdf, STATS_DIR / 'lisa-zona.gpkg', layer='lisa_zona_raw', driver='GPKG', append=False)

    kel_gdf = gpd.read_file(STATS_DIR / 'tahap9_kelurahan_pca_lisa.gpkg', layer='pca_lisa_kelurahan')

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            if cur.execute("SELECT current_database(), current_user").fetchone() != ('uas_gis_klojen', 'klojen_app'):
                raise RuntimeError('Database atau user tidak sesuai')

            # 1. gis.moran_global
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.moran_global (
                    id              SERIAL PRIMARY KEY,
                    kode_analisis   TEXT UNIQUE NOT NULL,
                    variabel        TEXT NOT NULL,
                    unit_analisis   TEXT NOT NULL,
                    metode_bobot    TEXT NOT NULL,
                    jumlah_obs      INTEGER NOT NULL,
                    s0              DOUBLE PRECISION NOT NULL,
                    moran_i         DOUBLE PRECISION NOT NULL,
                    expected_i      DOUBLE PRECISION NOT NULL,
                    z_score_rand    DOUBLE PRECISION,
                    p_value_rand    DOUBLE PRECISION,
                    z_score_perm    DOUBLE PRECISION,
                    p_value_perm    DOUBLE PRECISION,
                    permutasi       INTEGER NOT NULL,
                    random_seed     INTEGER NOT NULL,
                    alpha           DOUBLE PRECISION NOT NULL,
                    signifikan      BOOLEAN NOT NULL,
                    interpretasi    TEXT NOT NULL,
                    diagnostik_json JSONB NOT NULL,
                    versi_analisis  TEXT NOT NULL,
                    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
            ''')
            cur.execute('TRUNCATE TABLE gis.moran_global RESTART IDENTITY')

            gm = moran_data['global_moran']
            cur.execute(
                '''
                INSERT INTO gis.moran_global (
                    kode_analisis, variabel, unit_analisis, metode_bobot, jumlah_obs, s0,
                    moran_i, expected_i, z_score_rand, p_value_rand, z_score_perm, p_value_perm,
                    permutasi, random_seed, alpha, signifikan, interpretasi, diagnostik_json, versi_analisis
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ''',
                (
                    'raster_wp_ahp_V_queen',
                    'wp_ahp_V',
                    'sel_raster_10m',
                    'Queen contiguity (row-standardized, sparse)',
                    gm['n_observations'],
                    gm['s0'],
                    gm['moran_i'],
                    gm['expected_i'],
                    gm['z_score_randomization'],
                    gm['p_value_randomization_two_sided'],
                    gm['z_score_permutation'],
                    gm['p_value_permutation_two_sided'],
                    gm['permutations'],
                    gm['random_seed'],
                    gm['alpha'],
                    gm['significant_at_alpha'],
                    gm['interpretation'],
                    Jsonb({'weights': moran_data['weights'], 'raw_quadrant_counts': gm['raw_quadrant_counts']}),
                    VERSION_TAG,
                ),
            )

            ek = moran_data['exploratory_11_kelurahan']['global_moran']
            cur.execute(
                '''
                INSERT INTO gis.moran_global (
                    kode_analisis, variabel, unit_analisis, metode_bobot, jumlah_obs, s0,
                    moran_i, expected_i, z_score_rand, p_value_rand, z_score_perm, p_value_perm,
                    permutasi, random_seed, alpha, signifikan, interpretasi, diagnostik_json, versi_analisis
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ''',
                (
                    'eksploratif_11_kelurahan_queen',
                    'mean_wp_ahp_V',
                    'kelurahan_eksploratif',
                    'Queen polygon contiguity (row-standardized)',
                    ek['n_observations'],
                    ek['s0'],
                    ek['moran_i'],
                    ek['expected_i'],
                    ek['z_score_randomization'],
                    ek['p_value_randomization_two_sided'],
                    ek['z_score_permutation'],
                    ek['p_value_permutation_two_sided'],
                    ek['permutations'],
                    ek['random_seed'],
                    ek['alpha'],
                    ek['significant_at_alpha'],
                    ek['interpretation'],
                    Jsonb({'note': 'Eksperimen eksploratif terpisah 11 kelurahan; bukan pengganti LISA raster utama.'}),
                    VERSION_TAG,
                ),
            )

            # 2. gis.lisa_zona (MultiPolygon 32749, GiST)
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.lisa_zona (
                    id              SERIAL PRIMARY KEY,
                    mode_koreksi    TEXT NOT NULL,
                    kode_klaster    SMALLINT NOT NULL CHECK (kode_klaster BETWEEN 0 AND 4),
                    nama_klaster    TEXT NOT NULL,
                    luas_m2         DOUBLE PRECISION NOT NULL,
                    versi_analisis  TEXT NOT NULL,
                    geom            geometry(MultiPolygon, 32749) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_lisa_zona_geom ON gis.lisa_zona USING GIST (geom);
                CREATE INDEX IF NOT EXISTS idx_lisa_zona_mode_kode ON gis.lisa_zona (mode_koreksi, kode_klaster);
            ''')
            cur.execute('TRUNCATE TABLE gis.lisa_zona RESTART IDENTITY')
            cur.executemany(
                '''
                INSERT INTO gis.lisa_zona (mode_koreksi, kode_klaster, nama_klaster, luas_m2, versi_analisis, geom)
                VALUES (%s, %s, %s, %s, %s, ST_Multi(ST_MakeValid(ST_GeomFromWKB(%s, 32749))))
                ''',
                [
                    (
                        r['mode_koreksi'],
                        int(r['kode_klaster']),
                        r['nama_klaster'],
                        float(r['luas_m2']),
                        r['versi_analisis'],
                        r['geometry'].wkb,
                    )
                    for _, r in lisa_all_gdf.iterrows()
                ],
            )

            # 3. gis.lisa_kelurahan_ringkasan
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.lisa_kelurahan_ringkasan (
                    id                  SERIAL PRIMARY KEY,
                    kode_kel            TEXT UNIQUE NOT NULL,
                    kelurahan           TEXT NOT NULL,
                    piksel_valid        INTEGER NOT NULL,
                    luas_ha             DOUBLE PRECISION NOT NULL,
                    mean_wp_ahp_v       DOUBLE PRECISION NOT NULL,
                    pct_wp_tinggi       DOUBLE PRECISION NOT NULL,
                    mean_local_i        DOUBLE PRECISION NOT NULL,
                    pct_fdr_hh          DOUBLE PRECISION NOT NULL,
                    pct_fdr_ll          DOUBLE PRECISION NOT NULL,
                    pct_fdr_hl          DOUBLE PRECISION NOT NULL,
                    pct_fdr_lh          DOUBLE PRECISION NOT NULL,
                    pct_fdr_ns          DOUBLE PRECISION NOT NULL,
                    pct_raw_hh          DOUBLE PRECISION NOT NULL,
                    pct_raw_ll          DOUBLE PRECISION NOT NULL,
                    pct_signifikan_fdr  DOUBLE PRECISION NOT NULL,
                    dominasi_lisa_fdr   TEXT NOT NULL,
                    versi_analisis      TEXT NOT NULL,
                    geom                geometry(MultiPolygon, 32749) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_lisa_kel_ringkasan_geom ON gis.lisa_kelurahan_ringkasan USING GIST (geom);
            ''')
            cur.execute('TRUNCATE TABLE gis.lisa_kelurahan_ringkasan RESTART IDENTITY')
            for _, r in kel_gdf.iterrows():
                mp = to_multipolygon(r['geometry'])
                cur.execute(
                    '''
                    INSERT INTO gis.lisa_kelurahan_ringkasan (
                        kode_kel, kelurahan, piksel_valid, luas_ha, mean_wp_ahp_v, pct_wp_tinggi, mean_local_i,
                        pct_fdr_hh, pct_fdr_ll, pct_fdr_hl, pct_fdr_lh, pct_fdr_ns,
                        pct_raw_hh, pct_raw_ll, pct_signifikan_fdr, dominasi_lisa_fdr, versi_analisis, geom
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, ST_Multi(ST_MakeValid(ST_GeomFromWKB(%s, 32749))))
                    ''',
                    (
                        r['kode_kel'], r['kelurahan'], int(r['piksel_valid']), float(r['luas_ha']),
                        float(r['mean_wp_ahp_V']), float(r['pct_wp_tinggi']), float(r['mean_local_i']),
                        float(r['pct_fdr_hh']), float(r['pct_fdr_ll']), float(r['pct_fdr_hl']),
                        float(r['pct_fdr_lh']), float(r['pct_fdr_ns']),
                        float(r['pct_raw_hh']), float(r['pct_raw_ll']), float(r['pct_signifikan_fdr']),
                        r['dominasi_lisa_fdr'], VERSION_TAG, mp.wkb,
                    ),
                )

            # 4. gis.pca_kelurahan
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.pca_kelurahan (
                    id                      SERIAL PRIMARY KEY,
                    kode_kel                TEXT UNIQUE NOT NULL,
                    kelurahan               TEXT NOT NULL,
                    mean_c1_dist_m          DOUBLE PRECISION NOT NULL,
                    kepadatan_jiwa_per_km2  DOUBLE PRECISION NOT NULL,
                    mean_c3_dist_m          DOUBLE PRECISION NOT NULL,
                    pct_terbangun           DOUBLE PRECISION NOT NULL,
                    mean_c5_dist_m          DOUBLE PRECISION NOT NULL,
                    pc1_score               DOUBLE PRECISION NOT NULL,
                    pc2_score               DOUBLE PRECISION NOT NULL,
                    cluster_pc1_id          SMALLINT NOT NULL,
                    cluster_pc1_label       TEXT NOT NULL,
                    cluster_pc1_desc        TEXT NOT NULL,
                    pct_fdr_hh              DOUBLE PRECISION NOT NULL,
                    pct_fdr_ll              DOUBLE PRECISION NOT NULL,
                    pct_wp_tinggi           DOUBLE PRECISION NOT NULL,
                    versi_analisis          TEXT NOT NULL,
                    geom                    geometry(MultiPolygon, 32749) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pca_kelurahan_geom ON gis.pca_kelurahan USING GIST (geom);
            ''')
            cur.execute('TRUNCATE TABLE gis.pca_kelurahan RESTART IDENTITY')
            for _, r in kel_gdf.iterrows():
                mp = to_multipolygon(r['geometry'])
                cur.execute(
                    '''
                    INSERT INTO gis.pca_kelurahan (
                        kode_kel, kelurahan, mean_c1_dist_m, kepadatan_jiwa_per_km2, mean_c3_dist_m,
                        pct_terbangun, mean_c5_dist_m, pc1_score, pc2_score,
                        cluster_pc1_id, cluster_pc1_label, cluster_pc1_desc,
                        pct_fdr_hh, pct_fdr_ll, pct_wp_tinggi, versi_analisis, geom
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, ST_Multi(ST_MakeValid(ST_GeomFromWKB(%s, 32749))))
                    ''',
                    (
                        r['kode_kel'], r['kelurahan'], float(r['mean_c1_dist_m']), float(r['kepadatan_jiwa_per_km2']),
                        float(r['mean_c3_dist_m']), float(r['pct_terbangun']), float(r['mean_c5_dist_m']),
                        float(r['PC1']), float(r['PC2']), int(r['cluster_pc1_id']),
                        r['cluster_pc1_label'], r['cluster_pc1_desc'],
                        float(r['pct_fdr_hh']), float(r['pct_fdr_ll']), float(r['pct_wp_tinggi']),
                        VERSION_TAG, mp.wkb,
                    ),
                )

            # 5. gis.pca_metadata
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.pca_metadata (
                    kunci           TEXT PRIMARY KEY,
                    versi_analisis  TEXT NOT NULL,
                    nilai_json      JSONB NOT NULL,
                    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
            ''')
            meta_items = [
                ('pca_model', pca_data['pca']),
                ('pc1_clustering', pca_data['clustering']),
                ('pca_lisa_comparison', pca_data['comparison_pca_lisa']),
                ('lisa_summary', lisa_data['lisa']),
            ]
            for k, val in meta_items:
                cur.execute(
                    '''
                    INSERT INTO gis.pca_metadata (kunci, versi_analisis, nilai_json, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (kunci) DO UPDATE SET
                        versi_analisis = EXCLUDED.versi_analisis,
                        nilai_json = EXCLUDED.nilai_json,
                        updated_at = NOW()
                    ''',
                    (k, VERSION_TAG, Jsonb(val)),
                )

            # Register in gis.metadata_dataset if table exists
            cur.execute("SELECT to_regclass('gis.metadata_dataset')")
            if cur.fetchone()[0] is not None:
                for ds_id, desc, n_rec in [
                    ('tahap9-lisa-zona', 'Poligon klaster Local Moran I (FDR & raw) nilai V WP-AHP', len(lisa_all_gdf)),
                    ('tahap9-pca-kelurahan', 'Skor PCA (PC1-PC2) dan klaster PC1 pada 11 kelurahan Klojen', len(kel_gdf)),
                ]:
                    cur.execute(
                        '''
                        INSERT INTO gis.metadata_dataset (id, sumber, status, detail)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            sumber = EXCLUDED.sumber,
                            status = EXCLUDED.status,
                            detail = EXCLUDED.detail
                        ''',
                        (
                            ds_id,
                            'Komputasi Tahap 9 (Python/SciPy/scikit-learn)',
                            'vektor',
                            Jsonb({'keterangan': desc, 'jumlah_fitur': int(n_rec), 'crs': 'EPSG:32749', 'versi': VERSION_TAG}),
                        ),
                    )

            counts = {}
            for tbl in ('moran_global', 'lisa_zona', 'lisa_kelurahan_ringkasan', 'pca_kelurahan', 'pca_metadata'):
                counts[tbl] = cur.execute(f'SELECT count(*)::int FROM gis.{tbl}').fetchone()[0]

            if dry_run:
                conn.rollback()
                print('DRY RUN Tahap 9 PostGIS OK (rolled back):', counts)
            else:
                conn.commit()
                print('Integrasi PostGIS Tahap 9 COMMITTED OK:', counts)

    return {'status': 'dry_run' if dry_run else 'committed', 'counts': counts}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Integrasi hasil Tahap 9 (Moran, LISA, PCA) ke PostGIS')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    integrate_tahap9(dry_run=args.dry_run)
