"""Tahap 6 Kriteria C2 — Kepadatan Penduduk (BPS/Disdukcapil 2025 Sem I, agregat 11 kelurahan)."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any

import numpy as np
from rasterio.features import rasterize
from shapely import from_wkb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_public import connect  # noqa: E402
from c1_activity import apply_range_rules  # noqa: E402
from grid import CRITERIA_DIR, NODATA_F32, NODATA_U8, CanonicalGrid, load_canonical_grid, load_config, write_raster  # noqa: E402


def run_c2(grid: CanonicalGrid | None = None) -> dict[str, Any]:
    if grid is None:
        grid = load_canonical_grid()
    cfg = load_config()['C2']

    with connect() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute('''
            SELECT kode_kel, kelurahan, tahun, semester, penduduk_jiwa,
                   luas_m2, kepadatan_jiwa_per_km2, ST_AsBinary(geom)
            FROM gis.kepadatan_penduduk
            WHERE tahun = 2025 AND semester = 1
            ORDER BY kepadatan_jiwa_per_km2 DESC
        ''')
        rows = cur.fetchall()

    if len(rows) != 11:
        raise ValueError(f'Diharapkan 11 kelurahan pada gis.kepadatan_penduduk, ditemukan {len(rows)}')

    shapes_val = [(from_wkb(r[7]), float(r[6])) for r in rows]
    raw_arr = rasterize(
        shapes_val,
        out_shape=(grid.height, grid.width),
        transform=grid.transform,
        fill=NODATA_F32,
        all_touched=False,
        dtype='float32',
    )
    # Fallback for any valid Klojen pixel right on polygon boundary missed by center-in-polygon
    missed = grid.mask & (raw_arr == NODATA_F32)
    if np.any(missed):
        fallback = rasterize(
            shapes_val,
            out_shape=(grid.height, grid.width),
            transform=grid.transform,
            fill=NODATA_F32,
            all_touched=True,
            dtype='float32',
        )
        raw_arr[missed] = fallback[missed]
    raw_arr[~grid.mask] = np.float32(NODATA_F32)

    score_arr = apply_range_rules(raw_arr, grid.mask, cfg['rules'])

    # Save 11-kelurahan density & score table
    kel_rows = []
    for r in rows:
        dens = float(r[6])
        sc = int(apply_range_rules(np.array([dens], dtype=np.float32), np.array([True]), cfg['rules'])[0])
        kel_rows.append({
            'kode_kel': r[0],
            'kelurahan': r[1],
            'tahun': int(r[2]),
            'semester': int(r[3]),
            'penduduk_jiwa': int(r[4]),
            'luas_m2': round(float(r[5]), 2),
            'luas_km2': round(float(r[5]) / 1e6, 4),
            'kepadatan_jiwa_per_km2': int(r[6]),
            'skor_c2': sc,
        })
    kel_csv = CRITERIA_DIR / 'raw/c2_kelurahan_density.csv'
    kel_csv.parent.mkdir(parents=True, exist_ok=True)
    with kel_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(kel_rows[0].keys()))
        w.writeheader()
        w.writerows(kel_rows)

    raw_path = CRITERIA_DIR / 'raw/c2_raw_density_km2.tif'
    score_path = CRITERIA_DIR / 'scored/c2_score.tif'
    raw_sha = write_raster(raw_path, raw_arr, grid, 'float32', NODATA_F32, 'C2_raw_population_density_jiwa_km2')
    score_sha = write_raster(score_path, score_arr, grid, 'uint8', NODATA_U8, 'C2_score_population_density_1to5')

    v_raw = raw_arr[grid.mask]
    v_sc = score_arr[grid.mask]
    sc_counts = {str(k): int(np.sum(v_sc == k)) for k in range(1, 6)}

    meta = {
        'code': 'C2',
        'name': cfg['name'],
        'source_table': cfg['source_table'],
        'source_column': cfg['source_column'],
        'kelurahan_count': len(rows),
        'aggregation_note': cfg['aggregation_note'],
        'kelurahan_table_csv': kel_csv.relative_to(ROOT).as_posix(),
        'kelurahan_table': kel_rows,
        'raw_raster': raw_path.relative_to(ROOT).as_posix(),
        'raw_sha256': raw_sha,
        'score_raster': score_path.relative_to(ROOT).as_posix(),
        'score_sha256': score_sha,
        'raw_stats': {
            'unit': 'jiwa/km2',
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
    print(f"C2 OK: 11 kelurahan, density [{meta['raw_stats']['min']}, {meta['raw_stats']['max']}] jiwa/km2, scores={sc_counts}")
    return meta


if __name__ == '__main__':
    argparse.ArgumentParser(description='Build C2 population density rasters').parse_args()
    run_c2()
