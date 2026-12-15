"""Tahap 6 Kriteria C1 — Jarak Pusat Aktivitas (EPSG:32749, satuan meter)."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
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
from grid import CRITERIA_DIR, NODATA_F32, NODATA_U8, CanonicalGrid, load_canonical_grid, load_config, write_raster  # noqa: E402


def apply_range_rules(values: np.ndarray, valid_mask: np.ndarray, rules: list[dict[str, Any]]) -> np.ndarray:
    out = np.full(values.shape, NODATA_U8, dtype=np.uint8)
    for rule in rules:
        lo = rule['min_inclusive']
        hi = rule['max_exclusive']
        cond = valid_mask & (values >= lo)
        if hi is not None:
            cond &= values < hi
        out[cond] = int(rule['score'])
    return out


def deduplicate_pois(rows: list[tuple], radius_m: float = 25.0) -> tuple[list[tuple], int]:
    """Deduplicate exact coordinate duplicates or identical (lowercase name, kategori) within radius_m."""
    kept: list[tuple] = []
    seen_coords: set[tuple[int, int]] = set()
    by_name_cat: dict[tuple[str, str], list[tuple[float, float]]] = {}
    removed = 0
    for r in rows:
        osm_key, kat, nama, x, y, proxy = r
        ckey = (round(x * 10), round(y * 10))
        if ckey in seen_coords:
            removed += 1
            continue
        norm_name = (nama or '').strip().casefold()
        if norm_name:
            nk = (norm_name, kat)
            prev_pts = by_name_cat.get(nk, [])
            if any((x - px) ** 2 + (y - py) ** 2 <= radius_m ** 2 for px, py in prev_pts):
                removed += 1
                continue
            by_name_cat.setdefault(nk, []).append((x, y))
        seen_coords.add(ckey)
        kept.append(r)
    return kept, removed


def run_c1(grid: CanonicalGrid | None = None) -> dict[str, Any]:
    if grid is None:
        grid = load_canonical_grid()
    cfg = load_config()['C1']
    cats = cfg['relevant_categories']

    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute(
            '''SELECT osm_key, kategori, coalesce(nama, ''), ST_X(geom), ST_Y(geom), proksi_bangunan
               FROM gis.poi WHERE kategori = ANY(%s) ORDER BY osm_key''',
            (cats,),
        )
        raw_rows = cur.fetchall()

    kept_rows, dedup_removed = deduplicate_pois(raw_rows, radius_m=float(cfg['dedup_same_name_cat_radius_m']))
    poi_xy = np.array([[r[3], r[4]] for r in kept_rows], dtype=np.float64)

    # Save filtered relevant POI GeoPackage for QGIS & audit
    poi_gdf = gpd.GeoDataFrame(
        [{'osm_key': r[0], 'kategori': r[1], 'nama': r[2], 'proksi_bangunan': int(r[5])} for r in kept_rows],
        geometry=[Point(r[3], r[4]) for r in kept_rows],
        crs='EPSG:32749',
    )
    poi_gpkg = CRITERIA_DIR / 'raw/c1_activity_pois.gpkg'
    poi_gpkg.parent.mkdir(parents=True, exist_ok=True)
    pyogrio.write_dataframe(poi_gdf, poi_gpkg, layer='c1_activity_pois', driver='GPKG')

    ys, xs, px_xy = grid.pixel_centroids_valid()
    dists, _ = cKDTree(poi_xy).query(px_xy, k=1)

    raw_arr = np.full((grid.height, grid.width), NODATA_F32, dtype=np.float32)
    raw_arr[ys, xs] = dists.astype(np.float32)
    score_arr = apply_range_rules(raw_arr, grid.mask, cfg['rules'])

    raw_path = CRITERIA_DIR / 'raw/c1_raw_dist_m.tif'
    score_path = CRITERIA_DIR / 'scored/c1_score.tif'
    raw_sha = write_raster(raw_path, raw_arr, grid, 'float32', NODATA_F32, 'C1_raw_distance_activity_m')
    score_sha = write_raster(score_path, score_arr, grid, 'uint8', NODATA_U8, 'C1_score_activity_1to5')

    v_raw = raw_arr[grid.mask]
    v_sc = score_arr[grid.mask]
    sc_counts = {str(k): int(np.sum(v_sc == k)) for k in range(1, 6)}
    cat_counts = dict(Counter(r[1] for r in kept_rows))

    meta = {
        'code': 'C1',
        'name': cfg['name'],
        'source_table': cfg['source_table'],
        'pois_selected_before_dedup': len(raw_rows),
        'pois_deduplicated_removed': dedup_removed,
        'pois_used': len(kept_rows),
        'category_counts': cat_counts,
        'external_pois_used': False,
        'edge_effect_note': cfg['edge_effect_note'],
        'raw_raster': raw_path.relative_to(ROOT).as_posix(),
        'raw_sha256': raw_sha,
        'score_raster': score_path.relative_to(ROOT).as_posix(),
        'score_sha256': score_sha,
        'vector_layer': poi_gpkg.relative_to(ROOT).as_posix(),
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
    print(f"C1 OK: POIs={len(kept_rows)} (dedup -{dedup_removed}), dist med={meta['raw_stats']['median']}m, scores={sc_counts}")
    return meta


if __name__ == '__main__':
    argparse.ArgumentParser(description='Build C1 activity distance rasters').parse_args()
    run_c1()
