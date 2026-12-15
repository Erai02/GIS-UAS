"""Tahap 6 Kriteria C5 — Jarak Persimpangan Jalan Bermotor (non-monoton: rentang optimal 15-40 m)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyogrio
from scipy.spatial import cKDTree
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_public import connect  # noqa: E402
from c1_activity import apply_range_rules  # noqa: E402
from grid import CRITERIA_DIR, NODATA_F32, NODATA_U8, CanonicalGrid, load_canonical_grid, load_config, write_raster  # noqa: E402


def run_c5(grid: CanonicalGrid | None = None) -> dict[str, Any]:
    if grid is None:
        grid = load_canonical_grid()
    cfg_all = load_config()
    cfg = cfg_all['C5']
    excl = cfg_all['C3']['excluded_access']

    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute(
            '''SELECT p.osm_node_id, p.derajat, p.jumlah_way, ST_X(p.geom), ST_Y(p.geom)
               FROM gis.persimpangan_jalan p
               WHERE p.derajat >= 3
                 AND EXISTS (
                     SELECT 1 FROM gis.jaringan_jalan j
                     WHERE j.motor = 1
                       AND coalesce(j.access, '') <> ALL(%s)
                       AND coalesce(j.motor_vehicle, '') <> ALL(%s)
                       AND ST_DWithin(j.geom, p.geom, 1.0)
                 )
               ORDER BY p.osm_node_id''',
            (excl, excl),
        )
        rows = cur.fetchall()

    int_xy = np.array([[r[3], r[4]] for r in rows], dtype=np.float64)
    int_gdf = gpd.GeoDataFrame(
        [{'osm_node_id': int(r[0]), 'derajat': int(r[1]), 'jumlah_way': int(r[2])} for r in rows],
        geometry=[Point(r[3], r[4]) for r in rows],
        crs='EPSG:32749',
    )
    int_gpkg = CRITERIA_DIR / 'raw/c5_motor_intersections.gpkg'
    int_gpkg.parent.mkdir(parents=True, exist_ok=True)
    pyogrio.write_dataframe(int_gdf, int_gpkg, layer='c5_motor_intersections', driver='GPKG')

    ys, xs, px_xy = grid.pixel_centroids_valid()
    dists, _ = cKDTree(int_xy).query(px_xy, k=1)

    raw_arr = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float32)
    raw_arr[ys, xs] = dists.astype(np.float32)
    score_arr = apply_range_rules(raw_arr, grid.mask, cfg['rules'])

    raw_path = CRITERIA_DIR / 'raw/c5_raw_dist_m.tif'
    score_path = CRITERIA_DIR / 'scored/c5_score.tif'
    raw_sha = write_raster(raw_path, raw_arr, grid, 'float32', NODATA_F32, 'C5_raw_distance_intersection_m')
    score_sha = write_raster(score_path, score_arr, grid, 'uint8', NODATA_U8, 'C5_score_intersection_1to5')

    v_raw = raw_arr[grid.mask]
    v_sc = score_arr[grid.mask]
    sc_counts = {str(k): int(np.sum(v_sc == k)) for k in range(1, 6)}

    meta = {
        'code': 'C5',
        'name': cfg['name'],
        'source_table': cfg['source_table'],
        'intersections_used': len(rows),
        'safety_note': cfg['safety_note'],
        'raw_raster': raw_path.relative_to(ROOT).as_posix(),
        'raw_sha256': raw_sha,
        'score_raster': score_path.relative_to(ROOT).as_posix(),
        'score_sha256': score_sha,
        'vector_layer': int_gpkg.relative_to(ROOT).as_posix(),
        'raw_stats': {
            'unit': 'meter',
            'min': round(float(v_raw.min()), 2),
            'p25': round(float(np.percentile(v_raw, 25)), 2),
            'median': round(float(np.median(v_raw)), 2),
            'mean': round(float(v_raw.mean()), 2),
            'std': round(float(v_raw.std()), 2),
            'p75': round(float(np.percentile(v_raw, 75)), 2),
            'max': round(float(v_raw.max()), 2),
        },
        'score_counts': sc_counts,
        'score_mean': round(float(v_sc.mean()), 4),
    }
    print(f"C5 OK: intersections={len(rows)}, dist med={meta['raw_stats']['median']}m, scores={sc_counts}")
    return meta


if __name__ == '__main__':
    argparse.ArgumentParser(description='Build C5 intersection distance rasters').parse_args()
    run_c5()
