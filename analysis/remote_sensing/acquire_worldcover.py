"""Reproducible acquisition of ESA WorldCover 10m 2021 v200 COG window for Kecamatan Klojen.

Source:
  ESA WorldCover 10m 2021 v200 (Zanaga et al., 2022; DOI: 10.5281/zenodo.7254221; CC-BY 4.0)
  Public AWS S3 COG tile: ESA_WorldCover_10m_2021_v200_S09E111_Map.tif

Skips network download if local raw window and reprojected UTM 49S raster exist and match
their recorded SHA-256 checksums in data/raw/landcover/esa-worldcover-2021/manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[2]
S2_NATIVE = ROOT / 'data/processed/sentinel-native-windows/S2B_T49MFM_20261011T024748_L2A'
WC_RAW_DIR = ROOT / 'data/raw/landcover/esa-worldcover-2021'
WC_RAW_TIF = WC_RAW_DIR / 'ESA_WorldCover_2021_klojen_window_4326.tif'
WC_MANIFEST = WC_RAW_DIR / 'manifest.json'
WC_UTM_TIF = ROOT / 'data/processed/training/esa_worldcover_2021_klojen_10m_utm49s.tif'
WC_URL = 'https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S09E111_Map.tif'
BBOX_WGS84 = (112.585, -8.020, 112.660, -7.930)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def acquire_worldcover(force: bool = False) -> dict[str, Any]:
    WC_RAW_DIR.mkdir(parents=True, exist_ok=True)
    WC_UTM_TIF.parent.mkdir(parents=True, exist_ok=True)

    if not force and WC_MANIFEST.is_file() and WC_RAW_TIF.is_file() and WC_UTM_TIF.is_file():
        old = json.loads(WC_MANIFEST.read_text(encoding='utf-8'))
        if (
            sha256_file(WC_RAW_TIF) == old.get('raw_window_sha256')
            and sha256_file(WC_UTM_TIF) == old.get('utm49s_sha256')
        ):
            print('ESA WorldCover 2021 lokal sudah tersedia dan terverifikasi SHA-256; melewati unduhan.')
            return old

    with rasterio.open(S2_NATIVE / 'B02_window_10m.tif') as b02:
        shape10, tf10, crs10 = b02.shape, b02.transform, b02.crs

    env_opts = dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif', GDAL_HTTP_TIMEOUT='60')
    with rasterio.Env(**env_opts), rasterio.open(WC_URL) as src:
        win = from_bounds(*BBOX_WGS84, transform=src.transform).round_offsets().round_lengths()
        arr = src.read(1, window=win)
        win_tf = src.window_transform(win)
        prof = src.profile.copy()
        prof.update(driver='GTiff', height=arr.shape[0], width=arr.shape[1], transform=win_tf, compress='deflate', tiled=True)
        with rasterio.open(WC_RAW_TIF, 'w', **prof) as dst:
            dst.write(arr, 1)

        dst_arr = np.zeros(shape10, dtype=np.uint8)
        reproject(
            source=arr,
            destination=dst_arr,
            src_transform=win_tf,
            src_crs=src.crs,
            dst_transform=tf10,
            dst_crs=crs10,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
        utm_prof = dict(driver='GTiff', height=shape10[0], width=shape10[1], count=1, dtype='uint8', crs=crs10, transform=tf10, nodata=0, compress='deflate', tiled=True)
        with rasterio.open(WC_UTM_TIF, 'w', **utm_prof) as dst:
            dst.write(dst_arr, 1)

    kec = gpd.read_file(ROOT / 'data/processed/boundary-klojen.gpkg', layer='kecamatan')
    inside = ~geometry_mask(kec.geometry, out_shape=shape10, transform=tf10, invert=False, all_touched=False)
    vi, ci = np.unique(dst_arr[inside], return_counts=True)
    va, ca = np.unique(dst_arr, return_counts=True)

    meta = {
        'source': 'ESA WorldCover 10m 2021 v200',
        'license': 'CC-BY 4.0 (Zanaga et al., 2022, DOI: 10.5281/zenodo.7254221)',
        'url': WC_URL,
        'acquired_utc': datetime.now(timezone.utc).isoformat(),
        'bbox_wgs84': list(BBOX_WGS84),
        'raw_window_path': WC_RAW_TIF.relative_to(ROOT).as_posix(),
        'raw_window_sha256': sha256_file(WC_RAW_TIF),
        'utm49s_path': WC_UTM_TIF.relative_to(ROOT).as_posix(),
        'utm49s_sha256': sha256_file(WC_UTM_TIF),
        'resampling': 'nearest',
        'classes_inside_klojen': {str(int(v)): int(c) for v, c in zip(vi, ci)},
        'classes_full_window': {str(int(v)): int(c) for v, c in zip(va, ca)},
    }
    WC_MANIFEST.write_text(json.dumps(meta, indent=2), encoding='utf-8')
    print(f'ESA WorldCover 2021 OK: {WC_UTM_TIF.relative_to(ROOT)}')
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Acquire & align ESA WorldCover 10m 2021 v200 COG window')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    acquire_worldcover(force=args.force)
