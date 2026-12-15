"""Tahap 5 Independent Reference Training Sample Builder & Spatial Block Split.

Source of weak reference labels:
  ESA WorldCover 10m 2021 v200 (Zanaga et al., 2022; CC-BY 4.0; tile S09E111),
  reprojected nearest-neighbor onto the exact native 10m Sentinel-2B EPSG:32749 grid.

Class schema (3 classes; Permanent Water WC=80 has 0 pixels inside Kecamatan Klojen and 0 field points):
  1 = area terbangun atau permukaan kedap air (ESA WorldCover 50)
  2 = vegetasi (ESA WorldCover 10, 20, 30, 40)
  3 = lahan terbuka (ESA WorldCover 60)
  0 = NoData (strictly separate from class codes)

Spatial independence & anti-leakage rules:
  - Excludes a buffer of max(60 m, GPS_accuracy + 30 m) around ALL 101 field survey points.
    60 m strictly exceeds the 5x5 / 7x7 GLCM window half-width (25-35 m), preventing pixel or
    texture-window overlap between training and independent field test points.
  - Samples across the full native Sentinel-2B Kota Malang window (890x722, same scene & sensing date)
    so Class 3 (lahan terbuka) has multi-block representation (~150+ spatially distinct pixels across
    30+ 500m blocks), whereas Klojen polygon alone contains only 4 WC=60 pixels.
  - Enforces minimum inter-sample spacing (50 m for Classes 1 & 2, 20 m for Class 3) to avoid
    redundant clustering inside single homogeneous patches.
  - Assigns 500m x 500m spatial blocks and 5-fold StratifiedGroupKFold for leakage-free development CV.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.warp import Resampling, reproject
from scipy.ndimage import uniform_filter
from scipy.spatial import cKDTree
from shapely.geometry import Point
from sklearn.model_selection import StratifiedGroupKFold

from glcm import DEFAULT_BAND, DEFAULT_LEVELS, DEFAULT_WINDOW, GLCM_FEATURES, compute_glcm_window_features, quantize_reflectance
from preprocessing import NATIVE_DIR, NODATA_F32, ROOT, build_scl_valid_mask, dn_to_reflectance, sha256_file
from spectral_indices import normalized_difference

WC_UTM_PATH = ROOT / 'data/processed/training/esa_worldcover_2021_klojen_10m_utm49s.tif'
SURVEY_ENRICHED = ROOT / 'data/processed/survey/survei-enriched.csv'
OUT_DIR = ROOT / 'data/processed/training'
SEED = 42
BLOCK_SIZE_M = 500.0
N_FOLDS = 5
MIN_TEST_EXCLUSION_M = 60.0

CLASS_NAMES = {
    1: 'area terbangun atau permukaan kedap air',
    2: 'vegetasi',
    3: 'lahan terbuka',
}

WC_TO_CLASS = {
    50: 1,
    10: 2,
    20: 2,
    30: 2,
    40: 2,
    60: 3,
}


def compute_full_window_features(window_size: int = DEFAULT_WINDOW) -> tuple[np.ndarray, list[str], Any, Any, np.ndarray]:
    """Compute the exact same 16 features over the full 890x722 native Sentinel-2B window."""
    with rasterio.open(NATIVE_DIR / 'B02_window_10m.tif') as ds:
        shape10 = ds.shape
        tf10 = ds.transform
        crs10 = ds.crs

    scl_10m = np.zeros(shape10, dtype=np.uint8)
    with rasterio.open(NATIVE_DIR / 'SCL_window_20m.tif') as sds:
        reproject(
            source=sds.read(1),
            destination=scl_10m,
            src_transform=sds.transform,
            src_crs=sds.crs,
            dst_transform=tf10,
            dst_crs=crs10,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
    scl_valid = build_scl_valid_mask(scl_10m)

    bands: dict[str, np.ndarray] = {}
    for b in ('B02', 'B03', 'B04', 'B08'):
        with rasterio.open(NATIVE_DIR / f'{b}_window_10m.tif') as ds:
            refl, _ = dn_to_reflectance(ds.read(1), nodata_dn=0)
        refl[~scl_valid] = np.float32(NODATA_F32)
        bands[b] = refl

    for b in ('B11', 'B12'):
        p = NATIVE_DIR / f'{b}_window_20m.tif'
        if p.is_file():
            with rasterio.open(p) as ds:
                refl20, _ = dn_to_reflectance(ds.read(1), nodata_dn=0)
                refl10 = np.full(shape10, NODATA_F32, dtype=np.float32)
                reproject(
                    source=refl20,
                    destination=refl10,
                    src_transform=ds.transform,
                    src_crs=ds.crs,
                    dst_transform=tf10,
                    dst_crs=crs10,
                    resampling=Resampling.bilinear,
                    src_nodata=NODATA_F32,
                    dst_nodata=NODATA_F32,
                )
            refl10[~scl_valid] = np.float32(NODATA_F32)
            bands[b] = refl10

    ndvi = normalized_difference(bands['B08'], bands['B04'], nodata=NODATA_F32)
    ndwi = normalized_difference(bands['B03'], bands['B08'], nodata=NODATA_F32)
    indices: dict[str, np.ndarray] = {'NDVI': ndvi}
    if 'B11' in bands:
        indices['NDBI'] = normalized_difference(bands['B11'], bands['B08'], nodata=NODATA_F32)
    indices['NDWI'] = ndwi

    quant, valid_q = quantize_reflectance(bands[DEFAULT_BAND], levels=DEFAULT_LEVELS, nodata=NODATA_F32)
    glcm_feats = compute_glcm_window_features(quant, valid_q, window_size=window_size, levels=DEFAULT_LEVELS, distance=1)

    feature_names: list[str] = []
    layers: list[np.ndarray] = []
    for b in ['B02', 'B03', 'B04', 'B08', 'B11', 'B12']:
        if b in bands:
            feature_names.append(b)
            layers.append(bands[b])
    for name in ['NDVI', 'NDBI', 'NDWI']:
        if name in indices:
            feature_names.append(name)
            layers.append(indices[name])
    for gname in GLCM_FEATURES:
        feature_names.append(f'GLCM_{gname}')
        layers.append(glcm_feats[gname])

    stack = np.stack(layers, axis=0).astype(np.float32)
    valid_all = scl_valid & np.all((stack != NODATA_F32) & np.isfinite(stack), axis=0)
    return stack, feature_names, tf10, crs10, valid_all


def greedy_spaced_sample(rows: np.ndarray, cols: np.ndarray, target_n: int, min_dist_px: float, rng: np.random.Generator) -> np.ndarray:
    """Select up to target_n indices from (rows, cols) enforcing minimum Euclidean spacing in pixels."""
    n = len(rows)
    if n == 0:
        return np.array([], dtype=np.int64)
    perm = rng.permutation(n)
    selected: list[int] = []
    sel_coords: list[tuple[int, int]] = []
    min_d2 = min_dist_px * min_dist_px
    for idx in perm:
        r, c = int(rows[idx]), int(cols[idx])
        ok = True
        for sr, sc in sel_coords:
            if (r - sr) ** 2 + (c - sc) ** 2 < min_d2:
                ok = False
                break
        if ok:
            selected.append(int(idx))
            sel_coords.append((r, c))
            if len(selected) >= target_n:
                break
    return np.array(selected, dtype=np.int64)


def build_training_samples(window_size: int = DEFAULT_WINDOW, force: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not WC_UTM_PATH.is_file():
        raise FileNotFoundError(f'ESA WorldCover UTM raster tidak ditemukan: {WC_UTM_PATH}')
    if not SURVEY_ENRICHED.is_file():
        raise FileNotFoundError(f'survei-enriched.csv tidak ditemukan: {SURVEY_ENRICHED}')

    native_hashes = ''.join(
        sha256_file(p)
        for p in sorted(NATIVE_DIR.glob('*.tif'))
    )
    sig = hashlib.sha256(
        (sha256_file(WC_UTM_PATH) + sha256_file(SURVEY_ENRICHED) + native_hashes + f'w={window_size};seed={SEED};block={BLOCK_SIZE_M}').encode('utf-8')
    ).hexdigest()
    manifest_path = OUT_DIR / 'dataset_split_manifest.json'
    csv_path = OUT_DIR / 'training_samples.csv'
    gpkg_path = OUT_DIR / 'training_samples.gpkg'
    if not force and manifest_path.is_file() and csv_path.is_file() and gpkg_path.is_file():
        old = json.loads(manifest_path.read_text(encoding='utf-8'))
        if old.get('input_signature') == sig and sha256_file(csv_path) == old.get('csv_sha256'):
            print('Training samples cache valid; melewati pembuatan ulang.')
            return old

    # Load ALL 101 field survey points to build strict exclusion zone
    with SURVEY_ENRICHED.open(encoding='utf-8-sig', newline='') as f:
        sv_rows = list(csv.DictReader(f))
    sv_xy = np.array([[float(r['x_utm']), float(r['y_utm'])] for r in sv_rows], dtype=np.float64)
    sv_rad = np.maximum(MIN_TEST_EXCLUSION_M, np.array([float(r['akurasi']) for r in sv_rows], dtype=np.float64) + 30.0)
    sv_tree = cKDTree(sv_xy)

    with rasterio.open(WC_UTM_PATH) as ds:
        wc = ds.read(1)
        wc_tf = ds.transform

    stack, feature_names, tf10, crs10, valid_all = compute_full_window_features(window_size=window_size)
    if wc_tf != tf10 or wc.shape != (stack.shape[1], stack.shape[2]):
        raise ValueError('Grid ESA WorldCover tidak selaras dengan Sentinel-2 native 10m')

    H, W = wc.shape
    mapped = np.zeros_like(wc, dtype=np.uint8)
    for wc_code, cls_code in WC_TO_CLASS.items():
        mapped[wc == wc_code] = cls_code

    # Exclude 10-pixel outer border for clean GLCM context
    border_mask = np.zeros((H, W), dtype=bool)
    border_mask[10:H - 10, 10:W - 10] = True
    eligible_base = valid_all & border_mask

    # Build survey exclusion mask on the 10m grid
    yy, xx = np.mgrid[0:H, 0:W]
    east_grid = tf10.c + (xx + 0.5) * tf10.a
    north_grid = tf10.f + (yy + 0.5) * tf10.e
    not_near_survey = np.ones((H, W), dtype=bool)
    for (sx, sy), rad in zip(sv_xy, sv_rad):
        d2 = (east_grid - sx) ** 2 + (north_grid - sy) ** 2
        not_near_survey &= d2 >= (rad ** 2)

    eligible_base &= not_near_survey

    rng = np.random.default_rng(SEED)
    samples: list[dict[str, Any]] = []
    sample_counter = 0

    sampling_plan = [
        (1, 1000, True, 5.0, 'stratified_core3x3_min50m'),
        (2, 1000, True, 5.0, 'stratified_core3x3_min50m'),
        (3, 300, False, 2.0, 'all_valid_wc60_min20m'),
    ]

    for cls_code, target_n, require_core3, min_dist_px, method_name in sampling_plan:
        cls_mask = mapped == cls_code
        if require_core3:
            core = uniform_filter(cls_mask.astype(np.float32), size=3, mode='constant') > 0.999
            cand_mask = eligible_base & cls_mask & core
        else:
            cand_mask = eligible_base & cls_mask
        rs, cs = np.where(cand_mask)
        chosen = greedy_spaced_sample(rs, cs, target_n=target_n, min_dist_px=min_dist_px, rng=rng)
        for idx in chosen:
            r, c = int(rs[idx]), int(cs[idx])
            x = float(tf10.c + (c + 0.5) * tf10.a)
            y = float(tf10.f + (r + 0.5) * tf10.e)
            dist_sv, _ = sv_tree.query([x, y], k=1)
            bx = int(np.floor(x / BLOCK_SIZE_M))
            by = int(np.floor(y / BLOCK_SIZE_M))
            sample_counter += 1
            row_dict: dict[str, Any] = {
                'sample_id': f'TRN_{sample_counter:04d}',
                'row_native': r,
                'col_native': c,
                'x_utm': round(x, 2),
                'y_utm': round(y, 2),
                'class_code': int(cls_code),
                'class_name': CLASS_NAMES[cls_code],
                'wc_raw_code': int(wc[r, c]),
                'source_label': 'ESA_WorldCover_10m_2021_v200_weak_reference',
                'reference_date': '2021-01-01/2021-12-31',
                'confidence_status': 'weak_label_referensi_publik_bukan_ground_truth',
                'selection_method': method_name,
                'spatial_block': f'B{bx}_{by}',
                'dist_nearest_survey_m': round(float(dist_sv), 2),
            }
            for fi, fname in enumerate(feature_names):
                row_dict[fname] = float(stack[fi, r, c])
            samples.append(row_dict)

    df = pd.DataFrame(samples)
    # Assign leakage-free 5-fold Spatial Block StratifiedGroupKFold
    sgkf = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    df['cv_fold'] = -1
    for fold_idx, (_, val_idx) in enumerate(sgkf.split(df[feature_names], df['class_code'], df['spatial_block'])):
        df.loc[val_idx, 'cv_fold'] = fold_idx

    # Strict sanity assertions
    assert (df['cv_fold'] >= 0).all(), 'Ada sampel tanpa fold'
    assert float(df['dist_nearest_survey_m'].min()) >= MIN_TEST_EXCLUSION_M, 'Spatial leakage: sampel latih terlalu dekat titik survei!'
    # Verify spatial blocks are strictly disjoint across CV folds
    for f1 in range(N_FOLDS):
        b1 = set(df.loc[df['cv_fold'] == f1, 'spatial_block'])
        for f2 in range(f1 + 1, N_FOLDS):
            b2 = set(df.loc[df['cv_fold'] == f2, 'spatial_block'])
            assert b1.isdisjoint(b2), f'Spatial block overlap antar fold {f1} dan {f2}!'

    df.to_csv(csv_path, index=False, encoding='utf-8-sig')
    gdf = gpd.GeoDataFrame(df, geometry=[Point(x, y) for x, y in zip(df['x_utm'], df['y_utm'])], crs='EPSG:32749')
    pyogrio.write_dataframe(gdf, gpkg_path, layer='training_samples', driver='GPKG')

    fold_dist = {
        str(f): {str(int(k)): int(v) for k, v in Counter(df.loc[df['cv_fold'] == f, 'class_code']).items()}
        for f in range(N_FOLDS)
    }
    cls_dist = {str(int(k)): int(v) for k, v in Counter(df['class_code']).items()}
    manifest = {
        'stage': 'tahap5_training_samples',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'input_signature': sig,
        'csv_path': csv_path.relative_to(ROOT).as_posix(),
        'csv_sha256': sha256_file(csv_path),
        'gpkg_path': gpkg_path.relative_to(ROOT).as_posix(),
        'gpkg_sha256': sha256_file(gpkg_path),
        'reference_source': {
            'name': 'ESA WorldCover 10m 2021 v200',
            'citation': 'Zanaga et al. (2022), DOI: 10.5281/zenodo.7254221',
            'license': 'CC-BY 4.0',
            'temporal_note': 'Referensi tahun 2021 dibandingkan citra Sentinel-2B 11 Oktober 2026; digunakan secara transparan sebagai weak reference label, bukan ground truth lapangan.',
        },
        'class_schema': {str(k): v for k, v in CLASS_NAMES.items()},
        'water_class_decision': 'Kelas badan air (WC=80) tidak ditambahkan karena terdapat 0 piksel WC=80 di dalam poligon Kecamatan Klojen dan 0 titik survei badan air.',
        'total_samples': int(len(df)),
        'class_distribution': cls_dist,
        'distinct_spatial_blocks': int(df['spatial_block'].nunique()),
        'block_size_m': BLOCK_SIZE_M,
        'n_folds': N_FOLDS,
        'cv_method': 'StratifiedGroupKFold_500m_spatial_blocks',
        'fold_class_distribution': fold_dist,
        'spatial_leakage_audit': {
            'exclusion_rule': 'max(60 m, GPS_accuracy + 30 m) di sekitar seluruh 101 titik survei lapangan',
            'min_distance_to_any_survey_point_m': float(df['dist_nearest_survey_m'].min()),
            'blocks_disjoint_across_folds': True,
            'survey_points_used_for_training': 0,
        },
        'feature_names': feature_names,
        'random_seed': SEED,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Training samples OK: n={len(df)}, classes={cls_dist}, blocks={df['spatial_block'].nunique()}, min_dist_survey={df['dist_nearest_survey_m'].min():.1f}m")
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 independent training sample builder')
    ap.add_argument('--window', type=int, default=DEFAULT_WINDOW, choices=[3, 5, 7])
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    build_training_samples(window_size=args.window, force=args.force)
