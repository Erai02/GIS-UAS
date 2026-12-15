"""Tahap 5 spectral indices computation: NDVI, NDBI (if B11 available), and NDWI.

Indices are dimensionless ratios computed from BOA surface reflectance (float32).
Spectral index thresholds are NOT treated as independent ground truth.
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

from preprocessing import NODATA_F32, ROOT, sha256_file, write_geotiff

SENTINEL_DIR = ROOT / 'data/processed/sentinel'
OUT_DIR = ROOT / 'data/processed/indices'


def normalized_difference(a: np.ndarray, b: np.ndarray, nodata: float = NODATA_F32, eps: float = 1e-6) -> np.ndarray:
    """Compute (a - b) / (a + b) safely with NoData, zero-division, NaN/Inf protection."""
    valid = (a != nodata) & (b != nodata) & np.isfinite(a) & np.isfinite(b)
    denom = a.astype(np.float64) + b.astype(np.float64)
    valid &= np.abs(denom) >= eps
    out = np.full(a.shape, nodata, dtype=np.float32)
    num = a.astype(np.float64) - b.astype(np.float64)
    ratio = np.divide(num, denom, out=np.zeros_like(denom), where=valid)
    ratio = np.clip(ratio, -1.0, 1.0)
    out[valid] = ratio[valid].astype(np.float32)
    return out


def run_spectral_indices(force: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prep_manifest_path = SENTINEL_DIR / 'preprocessing_manifest.json'
    if not prep_manifest_path.is_file():
        raise FileNotFoundError('Jalankan preprocessing.py terlebih dahulu.')
    prep = json.loads(prep_manifest_path.read_text(encoding='utf-8'))

    needed_bands = ['B03', 'B04', 'B08']
    if 'B11' in prep['available_bands']:
        needed_bands.append('B11')

    sig_payload = {b: prep['outputs'][f'{b}_reflectance']['sha256'] for b in needed_bands}
    sig_payload['klojen_mask'] = prep['outputs']['klojen_mask_10m']['sha256']
    input_sig = hashlib.sha256(json.dumps(sig_payload, sort_keys=True).encode('utf-8')).hexdigest()

    manifest_out = OUT_DIR / 'indices_manifest.json'
    if not force and manifest_out.is_file():
        old = json.loads(manifest_out.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig:
            all_ok = all(
                (ROOT / info['path']).is_file() and sha256_file(ROOT / info['path']) == info['sha256']
                for info in old.get('indices', {}).values()
            )
            if all_ok:
                print('Spectral indices cache valid; melewati komputasi ulang.')
                return old

    arrays: dict[str, np.ndarray] = {}
    ref_crs = None
    ref_tf = None
    for b in needed_bands:
        with rasterio.open(SENTINEL_DIR / f'{b}_reflectance_10m.tif') as ds:
            arrays[b] = ds.read(1)
            ref_crs = ds.crs
            ref_tf = ds.transform

    with rasterio.open(SENTINEL_DIR / 'klojen_mask_10m.tif') as mds:
        klojen_mask = mds.read(1) == 1

    specs = [
        ('NDVI', 'B08', 'B04', '(B08 - B04) / (B08 + B04)', 'Indeks kerapatan vegetasi hijau (Rouse et al., 1974).'),
        ('NDWI', 'B03', 'B08', '(B03 - B08) / (B03 + B08)', 'Indeks badan air permukaan / kelembapan (McFeeters, 1996).'),
    ]
    if 'B11' in arrays:
        specs.insert(1, ('NDBI', 'B11', 'B08', '(B11 - B08) / (B11 + B08)', 'Indeks area terbangun / kedap air berbasis SWIR-1 20m yang diselaraskan ke 10m (Zha et al., 2003).'))

    indices_meta: dict[str, Any] = {}
    for name, band_a, band_b, formula, purpose in specs:
        arr = normalized_difference(arrays[band_a], arrays[band_b], nodata=NODATA_F32)
        out_path = OUT_DIR / f'{name.lower()}_10m.tif'
        write_geotiff(out_path, arr, ref_tf, ref_crs, NODATA_F32, 'float32', [name])
        valid_in = klojen_mask & (arr != NODATA_F32) & np.isfinite(arr)
        vals = arr[valid_in]
        indices_meta[name] = {
            'path': out_path.relative_to(ROOT).as_posix(),
            'sha256': sha256_file(out_path),
            'formula': formula,
            'source_bands': [band_a, band_b],
            'unit': 'dimensionless',
            'theoretical_range': [-1.0, 1.0],
            'purpose': purpose,
            'valid_pixels_in_klojen': int(valid_in.sum()),
            'nodata_pixels_in_klojen': int(np.sum(klojen_mask & ~valid_in)),
            'min_in_klojen': float(vals.min()),
            'p05_in_klojen': float(np.percentile(vals, 5)),
            'median_in_klojen': float(np.median(vals)),
            'mean_in_klojen': float(vals.mean()),
            'std_in_klojen': float(vals.std()),
            'p95_in_klojen': float(np.percentile(vals, 95)),
            'max_in_klojen': float(vals.max()),
        }
        print(f"Index {name}: mean={vals.mean():.4f}, median={np.median(vals):.4f}, range=[{vals.min():.4f}, {vals.max():.4f}]")

    result = {
        'stage': 'tahap5_spectral_indices',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'input_signature': input_sig,
        'crs': 'EPSG:32749',
        'resolution_m': 10.0,
        'nodata': NODATA_F32,
        'note': 'Ambang indeks spektral bukan ground truth independen.',
        'indices': indices_meta,
    }
    manifest_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 spectral indices (NDVI, NDBI, NDWI)')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    run_spectral_indices(force=args.force)
