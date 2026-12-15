"""Tahap 5 Moving-Window Gray-Level Co-occurrence Matrix (GLCM) texture extraction.

Supports configurable window sizes: 3x3, 5x5 (group default), and 7x7 (individual NIM ready).
Uses exact vectorized box-sum pair counting so every WxW window produces mathematically exact
symmetric normalized GLCM statistics averaged over 4 directions (0, 45, 90, 135 deg) at distance d=1,
matching scikit-image graycomatrix/graycoprops conventions including NoData exclusion and zero-variance
correlation (= 1.0).

NOTE: GLCM texture entropy (-sum(P * ln(P))) is a local image texture feature and is completely
distinct from the Shannon Entropy criteria weighting method used in Tahap 7.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

from preprocessing import NODATA_F32, ROOT, sha256_file, write_geotiff

SENTINEL_DIR = ROOT / 'data/processed/sentinel'
OUT_ROOT = ROOT / 'data/processed/glcm'

GLCM_FEATURES = (
    'contrast',
    'dissimilarity',
    'homogeneity',
    'asm',
    'energy',
    'correlation',
    'glcm_entropy',
)

DEFAULT_BAND = 'B08'
DEFAULT_LEVELS = 16
DEFAULT_WINDOW = 5
DEFAULT_QUANT_MIN = 0.0
DEFAULT_QUANT_MAX = 0.60  # Fixed BOA NIR reflectance bounds covering 99%+ urban/veg pixels consistently


def quantize_reflectance(
    arr: np.ndarray,
    levels: int = DEFAULT_LEVELS,
    q_min: float = DEFAULT_QUANT_MIN,
    q_max: float = DEFAULT_QUANT_MAX,
    nodata: float = NODATA_F32,
) -> tuple[np.ndarray, np.ndarray]:
    """Quantize continuous reflectance into integer levels [0 .. levels-1] and return (quantized, valid_mask)."""
    if levels < 2 or levels > 64:
        raise ValueError('levels harus antara 2 dan 64')
    if q_max <= q_min:
        raise ValueError('q_max harus lebih besar dari q_min')
    valid = (arr != nodata) & np.isfinite(arr)
    scaled = np.clip((arr.astype(np.float64) - q_min) / (q_max - q_min), 0.0, 1.0)
    q = np.floor(scaled * levels).astype(np.int32)
    q = np.clip(q, 0, levels - 1)
    q[~valid] = -1
    return q, valid


def _box_sum_2d(mat: np.ndarray, bh: int, bw: int) -> np.ndarray:
    """Exact 2D sliding window sum of shape (H - bh + 1, W - bw + 1) using summed-area table."""
    if bh <= 0 or bw <= 0 or bh > mat.shape[0] or bw > mat.shape[1]:
        raise ValueError(f'Invalid box size ({bh}, {bw}) for array shape {mat.shape}')
    # Pad with leading zero row and col for exact integral image
    cs = np.zeros((mat.shape[0] + 1, mat.shape[1] + 1), dtype=np.float64)
    cs[1:, 1:] = np.cumsum(np.cumsum(mat.astype(np.float64), axis=0), axis=1)
    return cs[bh:, bw:] - cs[:-bh, bw:] - cs[bh:, :-bw] + cs[:-bh, :-bw]


def compute_glcm_window_features(
    quant: np.ndarray,
    valid: np.ndarray,
    window_size: int = DEFAULT_WINDOW,
    levels: int = DEFAULT_LEVELS,
    distance: int = 1,
    angles_deg: tuple[int, ...] = (0, 45, 90, 135),
    nodata: float = NODATA_F32,
) -> dict[str, np.ndarray]:
    """Compute exact local moving-window GLCM features over an image.

    For each pixel (r, c) with full WxW neighborhood inside the array, computes the symmetric
    normalized GLCM for each direction in `angles_deg` at step `distance`, computes the 7 Haralick
    texture features per direction, and averages across all directions that have >= 1 valid pair.
    Pixels at border (< half_window) or with 0 valid pairs receive `nodata`.
    """
    if window_size % 2 != 1 or window_size < 3:
        raise ValueError('window_size harus bilangan ganjil >= 3 (mis. 3, 5, 7)')
    if distance < 1 or distance >= window_size:
        raise ValueError('distance harus >= 1 dan < window_size')

    H, W = quant.shape
    half = window_size // 2
    out_h = H - 2 * half
    out_w = W - 2 * half
    if out_h <= 0 or out_w <= 0:
        raise ValueError(f'Raster {quant.shape} terlalu kecil untuk jendela {window_size}x{window_size}')

    # Direction definitions: (dr, dc) -> pair starts at (r, c) and ends at (r+dr, c+dc)
    angle_map = {
        0: (0, distance),       # East
        45: (-distance, distance),  # North-East
        90: (distance, 0),      # South (symmetric to North)
        135: (distance, distance),  # South-East
    }

    # Precompute level coordinate grids for vectorized Haralick formulas
    ii, jj = np.meshgrid(np.arange(levels, dtype=np.float64), np.arange(levels, dtype=np.float64), indexing='ij')
    w_contrast = (ii - jj) ** 2
    w_dissim = np.abs(ii - jj)
    w_homog = 1.0 / (1.0 + w_contrast)

    # Accumulators across directions for interior (out_h, out_w)
    acc = {k: np.zeros((out_h, out_w), dtype=np.float64) for k in GLCM_FEATURES}
    dir_valid_count = np.zeros((out_h, out_w), dtype=np.int32)

    for ang in angles_deg:
        if ang not in angle_map:
            raise ValueError(f'Arah tidak didukung: {ang}; gunakan (0, 45, 90, 135)')
        dr, dc = angle_map[ang]

        # Extract aligned source & neighbor slices covering all pairs that exist in the image
        r0_start = max(0, -dr)
        r0_end = H - max(0, dr)
        c0_start = max(0, -dc)
        c0_end = W - max(0, dc)

        a = quant[r0_start:r0_end, c0_start:c0_end]
        b = quant[r0_start + dr:r0_end + dr, c0_start + dc:c0_end + dc]
        pair_ok = valid[r0_start:r0_end, c0_start:c0_end] & valid[r0_start + dr:r0_end + dr, c0_start + dc:c0_end + dc]

        # For a window_size x window_size patch, the number of valid pair start positions along each axis is:
        bh = window_size - abs(dr)
        bw = window_size - abs(dc)

        # Total directed pairs per window (will be doubled for symmetric GLCM)
        total_pairs = _box_sum_2d(pair_ok.astype(np.float64), bh, bw)
        has_pairs = total_pairs > 0
        sym_denom = np.where(has_pairs, 2.0 * total_pairs, 1.0)

        # Accumulate Haralick features for this direction using symmetric pair counts
        # Note: symmetric P[i, j] = (C[i, j] + C[j, i]) / (2 * N)
        # Since C[i, j] and C[j, i] are counted via symmetric pair indicator:
        # for i == j: P[i, i] = 2 * C[i, i] / (2 * N) = C[i, i] / N
        # for i < j:  P[i, j] = P[j, i] = (C[i, j] + C[j, i]) / (2 * N)
        f_contrast = np.zeros((out_h, out_w), dtype=np.float64)
        f_dissim = np.zeros((out_h, out_w), dtype=np.float64)
        f_homog = np.zeros((out_h, out_w), dtype=np.float64)
        f_asm = np.zeros((out_h, out_w), dtype=np.float64)
        f_entropy = np.zeros((out_h, out_w), dtype=np.float64)
        mu = np.zeros((out_h, out_w), dtype=np.float64)
        m2 = np.zeros((out_h, out_w), dtype=np.float64)
        m_ij = np.zeros((out_h, out_w), dtype=np.float64)

        # Build compact unordered pair code: min(a, b) * levels + max(a, b)
        lo = np.minimum(a, b)
        hi = np.maximum(a, b)
        pair_code = np.where(pair_ok, lo * levels + hi, -1)
        present_codes = np.unique(pair_code)

        for code in present_codes:
            if code < 0:
                continue
            i = int(code // levels)
            j = int(code % levels)
            cnt = _box_sum_2d((pair_code == code).astype(np.float64), bh, bw)
            if i == j:
                p_ii = cnt / total_pairs
                p_ii = np.where(has_pairs, p_ii, 0.0)
                f_homog += p_ii  # w_homog[i, i] == 1.0
                f_asm += p_ii * p_ii
                pos = p_ii > 0
                f_entropy -= np.where(pos, p_ii * np.log(np.where(pos, p_ii, 1.0)), 0.0)
                mu += i * p_ii
                m2 += (i * i) * p_ii
                m_ij += (i * i) * p_ii
            else:
                p_ij = cnt / sym_denom  # value of EACH of P[i,j] and P[j,i]
                p_ij = np.where(has_pairs, p_ij, 0.0)
                p_both = 2.0 * p_ij
                f_contrast += p_both * w_contrast[i, j]
                f_dissim += p_both * w_dissim[i, j]
                f_homog += p_both * w_homog[i, j]
                f_asm += 2.0 * (p_ij * p_ij)
                pos = p_ij > 0
                f_entropy -= 2.0 * np.where(pos, p_ij * np.log(np.where(pos, p_ij, 1.0)), 0.0)
                mu += (i + j) * p_ij
                m2 += (i * i + j * j) * p_ij
                m_ij += 2.0 * (i * j) * p_ij

        var = np.maximum(m2 - mu * mu, 0.0)
        # Match scikit-image graycoprops correlation convention: 1.0 when variance == 0 (uniform patch)
        f_corr = np.where(var > 1e-12, (m_ij - mu * mu) / np.where(var > 1e-12, var, 1.0), 1.0)
        f_corr = np.clip(f_corr, -1.0, 1.0)
        f_energy = np.sqrt(np.maximum(f_asm, 0.0))

        dir_vals = {
            'contrast': f_contrast,
            'dissimilarity': f_dissim,
            'homogeneity': f_homog,
            'asm': f_asm,
            'energy': f_energy,
            'correlation': f_corr,
            'glcm_entropy': f_entropy,
        }
        for k in GLCM_FEATURES:
            acc[k] += np.where(has_pairs, dir_vals[k], 0.0)
        dir_valid_count += has_pairs.astype(np.int32)

    results: dict[str, np.ndarray] = {}
    any_valid = dir_valid_count > 0
    for k in GLCM_FEATURES:
        full = np.full((H, W), nodata, dtype=np.float32)
        avg = np.where(any_valid, acc[k] / np.where(any_valid, dir_valid_count, 1), nodata)
        full[half:H - half, half:W - half] = avg.astype(np.float32)
        results[k] = full
    return results


def run_glcm(
    window_size: int = DEFAULT_WINDOW,
    band: str = DEFAULT_BAND,
    levels: int = DEFAULT_LEVELS,
    q_min: float = DEFAULT_QUANT_MIN,
    q_max: float = DEFAULT_QUANT_MAX,
    force: bool = False,
) -> dict[str, Any]:
    out_dir = OUT_ROOT / f'w{window_size}'
    out_dir.mkdir(parents=True, exist_ok=True)

    band_path = SENTINEL_DIR / f'{band}_reflectance_10m.tif'
    mask_path = SENTINEL_DIR / 'klojen_mask_10m.tif'
    if not band_path.is_file():
        raise FileNotFoundError(f'Raster input GLCM belum tersedia: {band_path}')

    params = {
        'band': band,
        'window_size': window_size,
        'levels': levels,
        'distance': 1,
        'angles_deg': [0, 45, 90, 135],
        'symmetric': True,
        'normed': True,
        'quant_min': q_min,
        'quant_max': q_max,
        'band_sha256': sha256_file(band_path),
        'mask_sha256': sha256_file(mask_path),
    }
    input_sig = hashlib.sha256(json.dumps(params, sort_keys=True).encode('utf-8')).hexdigest()

    manifest_out = out_dir / 'glcm_manifest.json'
    if not force and manifest_out.is_file():
        old = json.loads(manifest_out.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig:
            all_ok = all(
                (ROOT / info['path']).is_file() and sha256_file(ROOT / info['path']) == info['sha256']
                for info in old.get('features', {}).values()
            )
            if all_ok:
                print(f'GLCM w={window_size} cache valid; melewati komputasi ulang.')
                return old

    t0 = time.perf_counter()
    with rasterio.open(band_path) as ds:
        arr = ds.read(1)
        crs = ds.crs
        tf = ds.transform
    with rasterio.open(mask_path) as mds:
        klojen_mask = mds.read(1) == 1

    quant, valid = quantize_reflectance(arr, levels=levels, q_min=q_min, q_max=q_max, nodata=NODATA_F32)
    feats = compute_glcm_window_features(quant, valid, window_size=window_size, levels=levels, distance=1)
    elapsed = time.perf_counter() - t0

    feat_meta: dict[str, Any] = {}
    for fname, farr in feats.items():
        p = out_dir / f'glcm_{band.lower()}_w{window_size}_{fname}.tif'
        write_geotiff(p, farr, tf, crs, NODATA_F32, 'float32', [f'GLCM_{band}_w{window_size}_{fname}'])
        vin = klojen_mask & (farr != NODATA_F32) & np.isfinite(farr)
        vals = farr[vin]
        feat_meta[fname] = {
            'path': p.relative_to(ROOT).as_posix(),
            'sha256': sha256_file(p),
            'valid_pixels_in_klojen': int(vin.sum()),
            'nodata_pixels_in_klojen': int(np.sum(klojen_mask & ~vin)),
            'min_in_klojen': float(vals.min()),
            'mean_in_klojen': float(vals.mean()),
            'std_in_klojen': float(vals.std()),
            'max_in_klojen': float(vals.max()),
        }

    result = {
        'stage': 'tahap5_glcm',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(elapsed, 3),
        'input_signature': input_sig,
        'parameters': params,
        'crs': 'EPSG:32749',
        'resolution_m': 10.0,
        'nodata': NODATA_F32,
        'note': 'GLCM texture entropy adalah fitur tekstur lokal citra, berbeda dari pembobotan Entropy Tahap 7.',
        'features': feat_meta,
    }
    manifest_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"GLCM {band} w={window_size}x{window_size} (L={levels}) OK dalam {elapsed:.2f}s; 7 fitur tersimpan di {out_dir.relative_to(ROOT)}")
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 moving-window GLCM texture extraction')
    ap.add_argument('--window', type=int, default=DEFAULT_WINDOW, choices=[3, 5, 7])
    ap.add_argument('--band', default=DEFAULT_BAND)
    ap.add_argument('--levels', type=int, default=DEFAULT_LEVELS, choices=[16, 32])
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    run_glcm(window_size=args.window, band=args.band, levels=args.levels, force=args.force)
