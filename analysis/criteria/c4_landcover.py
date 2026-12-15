"""Tahap 6 Kriteria C4 — Kesesuaian Tutupan Lahan (berbasis model kandidat Tahap 5: tahap5-svm-v1)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from grid import CRITERIA_DIR, NODATA_U8, CanonicalGrid, load_canonical_grid, load_config, sha256_file, write_raster  # noqa: E402

CAND_MANIFEST = ROOT / 'data/processed/landcover/candidate_model_manifest.json'


def run_c4(grid: CanonicalGrid | None = None) -> dict[str, Any]:
    if grid is None:
        grid = load_canonical_grid()
    cfg = load_config()['C4']

    cand_m = json.loads(CAND_MANIFEST.read_text(encoding='utf-8'))
    src_path = ROOT / cfg['source_raster']
    if not src_path.is_file():
        raise FileNotFoundError(f'Raster tutupan lahan kandidat tidak ditemukan: {src_path}')
    src_sha = sha256_file(src_path)
    expected_sha = cand_m['candidate_model']['raster_sha256']
    if src_sha != expected_sha:
        raise ValueError(f'Checksum raster C4 tidak cocok dengan manifest Tahap 5: {src_sha} != {expected_sha}')

    with rasterio.open(src_path) as ds:
        if ds.crs != grid.crs or ds.transform != grid.transform or ds.shape != (grid.height, grid.width):
            raise ValueError('Grid raster C4 tidak selaras dengan grid kanonis')
        lc = ds.read(1)

    raw_arr = np.where(grid.mask, lc, np.uint8(NODATA_U8)).astype(np.uint8)
    score_arr = np.full((grid.height, grid.width), NODATA_U8, dtype=np.uint8)
    mapping = cfg['class_to_score']
    for cls_str, info in mapping.items():
        cls_code = int(cls_str)
        score_arr[grid.mask & (raw_arr == cls_code)] = int(info['score'])

    if np.any(score_arr[grid.mask] == 0):
        raise ValueError('Terdapat piksel valid C4 yang tidak terpetakan ke skor 1-5')

    raw_path = CRITERIA_DIR / 'raw/c4_raw_landcover_class.tif'
    score_path = CRITERIA_DIR / 'scored/c4_score.tif'
    raw_sha = write_raster(raw_path, raw_arr, grid, 'uint8', NODATA_U8, 'C4_raw_landcover_class_svm')
    score_sha = write_raster(score_path, score_arr, grid, 'uint8', NODATA_U8, 'C4_score_landcover_1to5')

    v_raw = raw_arr[grid.mask]
    v_sc = score_arr[grid.mask]
    cls_counts = {str(k): int(np.sum(v_raw == k)) for k in (1, 2, 3)}
    sc_counts = {str(k): int(np.sum(v_sc == k)) for k in range(1, 6)}

    meta = {
        'code': 'C4',
        'name': cfg['name'],
        'source_raster': cfg['source_raster'],
        'source_raster_sha256': src_sha,
        'source_model': cand_m['candidate_model']['label'],
        'source_model_version': cand_m['candidate_model']['version'],
        'source_model_status': cand_m['candidate_model']['status'],
        'class_counts': cls_counts,
        'class_to_score': mapping,
        'raw_raster': raw_path.relative_to(ROOT).as_posix(),
        'raw_sha256': raw_sha,
        'score_raster': score_path.relative_to(ROOT).as_posix(),
        'score_sha256': score_sha,
        'score_counts': sc_counts,
        'score_mean': round(float(v_sc.mean()), 4),
    }
    print(f"C4 OK: model={meta['source_model_version']}, classes={cls_counts}, scores={sc_counts}")
    return meta


if __name__ == '__main__':
    argparse.ArgumentParser(description='Build C4 land-cover suitability rasters').parse_args()
    run_c4()
