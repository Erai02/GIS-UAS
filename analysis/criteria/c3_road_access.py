"""Tahap 6 Kriteria C3 — Aksesibilitas Jalan Bermotor Publik (jarak + modifikasi hierarki jalan)."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyogrio
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt
from shapely import from_wkb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_public import connect  # noqa: E402
from grid import CRITERIA_DIR, NODATA_F32, NODATA_U8, CanonicalGrid, load_canonical_grid, load_config, write_raster  # noqa: E402


def run_c3(grid: CanonicalGrid | None = None) -> dict[str, Any]:
    if grid is None:
        grid = load_canonical_grid()
    cfg = load_config()['C3']
    excl = cfg['excluded_access']
    optimal_hw = set(cfg['optimal_highways'])
    penalty_hw = set(cfg['penalized_highways'])
    penalty_val = int(cfg['hierarchy_penalty_when_base_ge_4'])

    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute(
            '''SELECT osm_way_id, highway, coalesce(nama, ''), coalesce(access, ''),
                      coalesce(motor_vehicle, ''), panjang_m, ST_AsBinary(geom)
               FROM gis.jaringan_jalan
               WHERE motor = 1
                 AND coalesce(access, '') <> ALL(%s)
                 AND coalesce(motor_vehicle, '') <> ALL(%s)
               ORDER BY osm_way_id''',
            (excl, excl),
        )
        rows = cur.fetchall()

    # Hierarchy tier code: 1 = optimal pickup corridor (secondary/tertiary/unclassified/residential),
    # 2 = arterial/alley/service penalized (trunk/primary/links/living_street/service)
    recs = []
    geoms = []
    opt_shapes = []
    pen_shapes = []
    for r in rows:
        g = from_wkb(r[6])
        hw = r[1]
        tier = 1 if hw in optimal_hw else 2
        recs.append({
            'osm_way_id': int(r[0]),
            'highway': hw,
            'nama': r[2],
            'access': r[3],
            'motor_vehicle': r[4],
            'panjang_m': round(float(r[5]), 2),
            'pickup_tier': 'optimal_koridor' if tier == 1 else 'arteri_atau_gang_service',
        })
        geoms.append(g)
        if tier == 1:
            opt_shapes.append((g, 1))
        else:
            pen_shapes.append((g, 2))

    road_gdf = gpd.GeoDataFrame(recs, geometry=geoms, crs='EPSG:32749')
    road_gpkg = CRITERIA_DIR / 'raw/c3_motor_roads.gpkg'
    road_gpkg.parent.mkdir(parents=True, exist_ok=True)
    pyogrio.write_dataframe(road_gdf, road_gpkg, layer='c3_motor_roads', driver='GPKG')

    # Rasterize tier map (burn penalized first, then optimal on top so intersection/shared pixels favor accessible corridor)
    tier_rast = np.zeros((grid.height, grid.width), dtype=np.uint8)
    if pen_shapes:
        tier_rast = rasterize(pen_shapes, out_shape=(grid.height, grid.width), transform=grid.transform, fill=0, all_touched=True, dtype='uint8')
    if opt_shapes:
        opt_rast = rasterize(opt_shapes, out_shape=(grid.height, grid.width), transform=grid.transform, fill=0, all_touched=True, dtype='uint8')
        tier_rast[opt_rast == 1] = 1

    # Exact Euclidean distance transform (in pixels -> meters) AND nearest road pixel index for hierarchy lookup
    dist_px, nearest_idx = distance_transform_edt(tier_rast == 0, return_indices=True)
    dist_m = (dist_px * grid.resolution_m).astype(np.float32)
    nearest_tier = tier_rast[nearest_idx[0], nearest_idx[1]]

    raw_arr = np.where(grid.mask, dist_m, np.float32(NODATA_F32)).astype(np.float32)
    tier_arr = np.where(grid.mask, nearest_tier, np.uint8(NODATA_U8)).astype(np.uint8)

    # Base distance score
    base_score = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
    for rule in cfg['distance_base_rules']:
        lo = rule['min_inclusive']
        hi = rule['max_exclusive']
        cond = grid.mask & (raw_arr >= lo)
        if hi is not None:
            cond &= raw_arr < hi
        base_score[cond] = int(rule['base_score'])

    # Apply hierarchy modifier: penalize by 1 when nearest road is arterial/alley/service AND base_score >= 4
    score_arr = base_score.copy()
    pen_mask = grid.mask & (nearest_tier == 2) & (base_score >= 4)
    score_arr[pen_mask] = np.clip(score_arr[pen_mask].astype(np.int32) - penalty_val, 1, 5).astype(np.uint8)
    score_arr[~grid.mask] = NODATA_U8

    raw_path = CRITERIA_DIR / 'raw/c3_raw_dist_m.tif'
    tier_path = CRITERIA_DIR / 'raw/c3_nearest_hierarchy_tier.tif'
    score_path = CRITERIA_DIR / 'scored/c3_score.tif'
    raw_sha = write_raster(raw_path, raw_arr, grid, 'float32', NODATA_F32, 'C3_raw_distance_motor_road_m')
    tier_sha = write_raster(tier_path, tier_arr, grid, 'uint8', NODATA_U8, 'C3_nearest_road_tier_1opt_2pen')
    score_sha = write_raster(score_path, score_arr, grid, 'uint8', NODATA_U8, 'C3_score_road_access_1to5')

    v_raw = raw_arr[grid.mask]
    v_sc = score_arr[grid.mask]
    sc_counts = {str(k): int(np.sum(v_sc == k)) for k in range(1, 6)}

    meta = {
        'code': 'C3',
        'name': cfg['name'],
        'source_table': cfg['source_table'],
        'roads_used': len(rows),
        'highway_counts': dict(Counter(r[1] for r in rows)),
        'tier_pixel_counts': {'optimal_koridor_1': int(np.sum(tier_arr == 1)), 'arteri_gang_service_2': int(np.sum(tier_arr == 2))},
        'safety_note': cfg['safety_note'],
        'raw_raster': raw_path.relative_to(ROOT).as_posix(),
        'raw_sha256': raw_sha,
        'tier_raster': tier_path.relative_to(ROOT).as_posix(),
        'tier_sha256': tier_sha,
        'score_raster': score_path.relative_to(ROOT).as_posix(),
        'score_sha256': score_sha,
        'vector_layer': road_gpkg.relative_to(ROOT).as_posix(),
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
    print(f"C3 OK: motor roads={len(rows)}, dist med={meta['raw_stats']['median']}m, scores={sc_counts}")
    return meta


if __name__ == '__main__':
    argparse.ArgumentParser(description='Build C3 road accessibility rasters').parse_args()
    run_c3()
