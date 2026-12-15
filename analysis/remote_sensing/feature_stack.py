"""Tahap 5 aligned multi-band Feature Stack assembly and QA diagnostics.

Combines Sentinel-2 BOA reflectance bands, spectral indices, and moving-window GLCM features
onto a single verified 10m EPSG:32749 GeoTIFF stack with full feature manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

from glcm import DEFAULT_BAND, DEFAULT_WINDOW, GLCM_FEATURES
from preprocessing import NODATA_F32, ROOT, sha256_file, write_geotiff

SENTINEL_DIR = ROOT / 'data/processed/sentinel'
INDICES_DIR = ROOT / 'data/processed/indices'
GLCM_ROOT = ROOT / 'data/processed/glcm'
OUT_DIR = ROOT / 'data/processed/feature-stack'


def build_feature_stack(window_size: int = DEFAULT_WINDOW, force: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prep = json.loads((SENTINEL_DIR / 'preprocessing_manifest.json').read_text(encoding='utf-8'))
    idx_m = json.loads((INDICES_DIR / 'indices_manifest.json').read_text(encoding='utf-8'))
    glcm_m = json.loads((GLCM_ROOT / f'w{window_size}/glcm_manifest.json').read_text(encoding='utf-8'))

    feature_sources: list[dict[str, Any]] = []
    for b in ['B02', 'B03', 'B04', 'B08', 'B11', 'B12']:
        if b in prep['available_bands']:
            info = prep['outputs'][f'{b}_reflectance']
            feature_sources.append({
                'name': b,
                'group': 'spectral_band',
                'path': info['path'],
                'sha256': info['sha256'],
                'native_res_m': prep['band_stats'][b]['native_res_m'],
            })
    for idx_name in ['NDVI', 'NDBI', 'NDWI']:
        if idx_name in idx_m['indices']:
            info = idx_m['indices'][idx_name]
            feature_sources.append({
                'name': idx_name,
                'group': 'spectral_index',
                'path': info['path'],
                'sha256': info['sha256'],
                'native_res_m': 10 if idx_name != 'NDBI' else 20,
            })
    for gname in GLCM_FEATURES:
        info = glcm_m['features'][gname]
        feature_sources.append({
            'name': f'GLCM_{gname}',
            'group': 'glcm_texture',
            'path': info['path'],
            'sha256': info['sha256'],
            'native_res_m': 10,
            'window_size': window_size,
            'source_band': DEFAULT_BAND,
        })

    input_sig = hashlib.sha256(
        json.dumps([(f['name'], f['sha256']) for f in feature_sources], sort_keys=True).encode('utf-8')
        + prep['outputs']['valid_analysis_mask_10m']['sha256'].encode('utf-8')
    ).hexdigest()

    stack_path = OUT_DIR / f'feature_stack_w{window_size}_10m.tif'
    manifest_out = OUT_DIR / f'feature_stack_w{window_size}_manifest.json'
    if not force and manifest_out.is_file() and stack_path.is_file():
        old = json.loads(manifest_out.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig and sha256_file(stack_path) == old.get('stack_sha256'):
            print(f'Feature stack w={window_size} cache valid; melewati komputasi ulang.')
            return old

    with rasterio.open(SENTINEL_DIR / 'valid_analysis_mask_10m.tif') as mds:
        valid_mask = mds.read(1) == 1
        ref_crs = mds.crs
        ref_tf = mds.transform
        ref_shape = mds.shape
        ref_bounds = mds.bounds

    n_feat = len(feature_sources)
    stack = np.full((n_feat, ref_shape[0], ref_shape[1]), NODATA_F32, dtype=np.float32)

    for i, fsrc in enumerate(feature_sources):
        with rasterio.open(ROOT / fsrc['path']) as ds:
            if ds.crs != ref_crs or ds.transform != ref_tf or ds.shape != ref_shape:
                raise ValueError(f"Grid tidak selaras pada fitur {fsrc['name']}: {ds.shape} vs {ref_shape}")
            arr = ds.read(1).astype(np.float32)
            # Replace non-finite with NODATA_F32
            bad = ~np.isfinite(arr)
            if np.any(bad):
                arr[bad] = np.float32(NODATA_F32)
            stack[i] = arr

    # Verify combined validity inside Klojen
    stack_valid_all = np.all((stack != NODATA_F32) & np.isfinite(stack), axis=0)
    klojen_valid = valid_mask & stack_valid_all
    lost_pixels = int(np.sum(valid_mask & ~stack_valid_all))

    # Feature diagnostics inside valid Klojen pixels
    X_valid = stack[:, klojen_valid]  # shape (n_feat, n_valid)
    feat_diagnostics: list[dict[str, Any]] = []
    constant_features: list[str] = []
    for i, fsrc in enumerate(feature_sources):
        vals = X_valid[i]
        std_val = float(np.std(vals))
        if std_val < 1e-8:
            constant_features.append(fsrc['name'])
        feat_diagnostics.append({
            'band_index': i + 1,
            **fsrc,
            'min': float(np.min(vals)),
            'p05': float(np.percentile(vals, 5)),
            'median': float(np.median(vals)),
            'mean': float(np.mean(vals)),
            'std': std_val,
            'p95': float(np.percentile(vals, 95)),
            'max': float(np.max(vals)),
            'nonfinite_count': int(np.sum(~np.isfinite(stack[i]))),
        })

    corr_matrix = np.corrcoef(X_valid)
    corr_dict = {
        feature_sources[i]['name']: {
            feature_sources[j]['name']: round(float(corr_matrix[i, j]), 4)
            for j in range(n_feat)
        }
        for i in range(n_feat)
    }

    descriptions = [f['name'] for f in feature_sources]
    write_geotiff(stack_path, stack, ref_tf, ref_crs, NODATA_F32, 'float32', descriptions)

    # Also save Klojen valid mask aligned to stack
    stack_mask_path = OUT_DIR / f'feature_stack_w{window_size}_valid_mask.tif'
    write_geotiff(stack_mask_path, klojen_valid.astype(np.uint8), ref_tf, ref_crs, 255, 'uint8', ['valid_stack_klojen_mask'])

    result = {
        'stage': 'tahap5_feature_stack',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'input_signature': input_sig,
        'stack_path': stack_path.relative_to(ROOT).as_posix(),
        'stack_sha256': sha256_file(stack_path),
        'valid_mask_path': stack_mask_path.relative_to(ROOT).as_posix(),
        'valid_mask_sha256': sha256_file(stack_mask_path),
        'crs': 'EPSG:32749',
        'resolution_m': 10.0,
        'shape': [n_feat, ref_shape[0], ref_shape[1]],
        'bounds': [ref_bounds.left, ref_bounds.bottom, ref_bounds.right, ref_bounds.top],
        'transform': list(ref_tf)[:6],
        'dtype': 'float32',
        'nodata': NODATA_F32,
        'window_size': window_size,
        'feature_names': descriptions,
        'spectral_only_indices': [i for i, f in enumerate(feature_sources) if f['group'] != 'glcm_texture'],
        'glcm_indices': [i for i, f in enumerate(feature_sources) if f['group'] == 'glcm_texture'],
        'valid_pixels_in_klojen': int(klojen_valid.sum()),
        'lost_pixels_in_klojen': lost_pixels,
        'constant_features': constant_features,
        'features': feat_diagnostics,
        'correlation_matrix': corr_dict,
    }
    manifest_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Feature stack OK: {n_feat} fitur x {ref_shape[0]}x{ref_shape[1]}, valid_klojen={int(klojen_valid.sum())} px, lost={lost_pixels}, constant={constant_features}")
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 aligned Feature Stack builder')
    ap.add_argument('--window', type=int, default=DEFAULT_WINDOW, choices=[3, 5, 7])
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    build_feature_stack(window_size=args.window, force=args.force)
