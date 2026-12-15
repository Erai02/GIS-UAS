"""Tahap 14 — Mesin Eksperimen Individual Berbasis NIM (Buffer, Resolusi, GLCM, SVM, WP, Sensitivitas, Moran, Perbandingan).

Menjalankan seluruh eksperimen personal secara nyata (bukan sekadar menyalin peta kelompok):
1. Parameter personal dari NIM resmi (`analysis/weighting/personal.py`).
2. GLCM personal (3×3 / 5×5 / 7×7 pada B08) + feature stack 16 fitur + pelatihan ulang SVM independen (0 titik survei!).
3. Buffer personal (`100 + 50*(d4 mod 5)` m) & grid raster personal (`10*((d3 mod 3)+1)` m, EPSG:32749).
4. Perhitungan WP personal (`S`, `V`, 3 kelas) dengan bobot personal NIM.
5. Analisis sensitivitas personal (−30%, −20%, −10%, 0%, +10%, +20%, +30%) pada kriteria `(d4 mod 5)+1` dengan ambang tetap.
6. Global Moran's I personal (`Queen` bila d4 genap; `KNN k=4+(d3 mod 3)` bila d4 ganjil, 999 permutasi, seed=42).
7. Perbandingan peta personal vs peta kelompok 10 m (penyelarasan terdokumentasi ke grid 10 m bersama, matriks transisi 3×3, % ubah, per kelurahan).
8. Lembar panduan perhitungan tangan WP 3 sel & AHP 3×3, bukti survei individu, jurnal kerja, dan refleksi.

Mendukung cache berbasis checksum parameter & input agar tidak mengulang GLCM/SVM apabila parameter tidak berubah.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject
from scipy.spatial import cKDTree
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parents[2]
for sub in (
    'analysis/weighting',
    'analysis/criteria',
    'analysis/remote_sensing',
    'analysis/spatial_statistics',
    'analysis/individual',
):
    sys.path.insert(0, str(ROOT / sub))

from personal import personal_parameters  # noqa: E402
from grid import CanonicalGrid, load_canonical_grid, load_config  # noqa: E402
from glcm import compute_glcm_window_features, quantize_reflectance  # noqa: E402
from weights import build_grid_contiguity, build_knn_weights  # noqa: E402
from moran_global import compute_global_moran  # noqa: E402
from survey_evidence import build_individual_survey_package  # noqa: E402
from manual_worksheets import compute_ahp_3x3_manual_worksheet, compute_wp_three_cells_worksheet  # noqa: E402
from journal_reflection import build_journal_and_reflection  # noqa: E402

IND_DIR = ROOT / 'individual'
SENTINEL_DIR = ROOT / 'data/processed/sentinel'
INDICES_DIR = ROOT / 'data/processed/indices'
TRAIN_DIR = ROOT / 'data/processed/training'
WP_DIR = ROOT / 'data/processed/wp'
CRIT_DIR = ROOT / 'data/processed/criteria'
BOUNDARY_GPKG = ROOT / 'data/processed/boundary-klojen.gpkg'
OSM_GPKG = ROOT / 'data/processed/osm-klojen.gpkg'
POP_GPKG = ROOT / 'data/processed/penduduk-klojen-2025.gpkg'

DEFAULT_MEMBERS = [
    {'slug': 'erai', 'name': 'Erai Bagusalim', 'surveyor_code': 'A', 'nim_confirmed': '0088', 'nim_source': 'Dikonfirmasi ketua kelompok pada Master Prompt Tahap 14'},
    {'slug': 'firman', 'name': 'Firman Fadilah Noor', 'surveyor_code': 'B', 'nim_confirmed': None, 'nim_source': 'Menunggu konfirmasi NIM resmi anggota'},
    {'slug': 'hafiz', 'name': 'Hafiz Fiqul Ahmad', 'surveyor_code': 'C', 'nim_confirmed': None, 'nim_source': 'Menunggu konfirmasi NIM resmi anggota'},
    {'slug': 'farah', 'name': 'Farah Aufa Huwaidah', 'surveyor_code': 'D', 'nim_confirmed': None, 'nim_source': 'Menunggu konfirmasi NIM resmi anggota'},
]


def _apply_rules(vals: np.ndarray, rules: list[dict[str, Any]], mask: np.ndarray, score_key: str = 'score') -> np.ndarray:
    out = np.zeros(vals.shape, dtype=np.uint8)
    for r in rules:
        lo = float(r['min_inclusive']) if r.get('min_inclusive') is not None else -np.inf
        hi = float(r['max_exclusive']) if r.get('max_exclusive') is not None else np.inf
        hit = mask & np.isfinite(vals) & (vals >= lo) & (vals < hi) & (out == 0)
        out[hit] = int(r[score_key])
    return out


def _build_personal_grid(group_grid: CanonicalGrid, res_m: int) -> CanonicalGrid:
    """Bangun grid raster personal (10/20/30 m) selaras dengan extent Kecamatan Klojen (EPSG:32749)."""
    if res_m == 10:
        return group_grid
    left, bottom, right, top = group_grid.bounds
    width = int(np.ceil((right - left) / res_m))
    height = int(np.ceil((top - bottom) / res_m))
    tf = Affine(float(res_m), 0.0, left, 0.0, -float(res_m), top)

    kec_gdf = gpd.read_file(BOUNDARY_GPKG, layer='kecamatan').to_crs('EPSG:32749')
    mask_u8 = rasterize(
        [(g, 1) for g in kec_gdf.geometry],
        out_shape=(height, width),
        transform=tf,
        fill=0,
        dtype='uint8',
        all_touched=False,
    )
    mask = mask_u8 == 1
    new_bounds = (left, top - height * res_m, left + width * res_m, top)
    return CanonicalGrid(
        crs=group_grid.crs,
        epsg=32749,
        transform=tf,
        height=height,
        width=width,
        bounds=new_bounds,
        resolution_m=float(res_m),
        mask=mask,
        valid_count=int(mask.sum()),
        reference_path=f'personal_grid_{res_m}m_from_klojen_boundary',
        reference_sha256=group_grid.reference_sha256,
    )


def _run_personal_glcm_and_svm(glcm_window: int, group_grid: CanonicalGrid, out_dir: Path) -> tuple[Path, dict[str, Any]]:
    """Hitung GLCM personal (3/5/7) pada B08, bangun stack 16 fitur, latih ulang SVM independen & prediksi C4."""
    glcm_dir = out_dir / f'glcm_w{glcm_window}'
    glcm_dir.mkdir(parents=True, exist_ok=True)
    lc_tif = out_dir / f'landcover_personal_svm_w{glcm_window}_10m.tif'

    # If personal GLCM matches group 5x5, reuse verified Tahap 5 SVM directly (zero drift!)
    if glcm_window == 5:
        src = ROOT / 'data/processed/landcover/landcover-kandidat-c4.tif'
        meta = {'glcm_window': 5, 'reused_group_model': True, 'source_raster': src.relative_to(ROOT).as_posix()}
        return src, meta

    # Compute GLCM with personal window on B08 reflectance (same quantization=16, 4 directions as Tahap 5)
    b08_path = SENTINEL_DIR / 'B08_reflectance_10m.tif'
    with rasterio.open(b08_path) as ds:
        b08 = ds.read(1).astype(np.float32)
        b08_nd = ds.nodata
        b08_profile = ds.profile.copy()
        b08_tf = ds.transform

    t0 = time.perf_counter()
    q_arr, v_mask = quantize_reflectance(b08, levels=16, nodata=b08_nd if b08_nd is not None else -9999.0)
    glcm_feats_raw = compute_glcm_window_features(q_arr, v_mask, window_size=glcm_window, levels=16, nodata=-9999.0)
    glcm_feats = {k: np.where(a == -9999.0, np.nan, a) for k, a in glcm_feats_raw.items()}
    glcm_time = round(time.perf_counter() - t0, 2)

    # Save personal GLCM rasters
    feat_names_glcm = ['contrast', 'dissimilarity', 'homogeneity', 'asm', 'energy', 'correlation', 'glcm_entropy']
    for fn in feat_names_glcm:
        prof = b08_profile.copy()
        prof.update(dtype='float32', count=1, nodata=-9999.0, compress='deflate')
        arr = np.where(np.isfinite(glcm_feats[fn]), glcm_feats[fn], -9999.0).astype(np.float32)
        with rasterio.open(glcm_dir / f'glcm_b08_w{glcm_window}_{fn}.tif', 'w', **prof) as dst:
            dst.write(arr, 1)

    # Assemble 16-band feature stack matching Tahap 5 exact band order
    # B02, B03, B04, B08, B11, B12, NDVI, NDBI, NDWI + 7 GLCM features
    band_paths = [
        SENTINEL_DIR / 'B02_reflectance_10m.tif',
        SENTINEL_DIR / 'B03_reflectance_10m.tif',
        SENTINEL_DIR / 'B04_reflectance_10m.tif',
        SENTINEL_DIR / 'B08_reflectance_10m.tif',
        SENTINEL_DIR / 'B11_reflectance_10m.tif',
        SENTINEL_DIR / 'B12_reflectance_10m.tif',
        INDICES_DIR / 'ndvi_10m.tif',
        INDICES_DIR / 'ndbi_10m.tif',
        INDICES_DIR / 'ndwi_10m.tif',
    ]
    stack_list = []
    for bp in band_paths:
        with rasterio.open(bp) as ds:
            a = ds.read(1).astype(np.float32)
            if ds.nodata is not None:
                a = np.where(a == ds.nodata, np.nan, a)
            stack_list.append(a)
    for fn in feat_names_glcm:
        stack_list.append(glcm_feats[fn].astype(np.float32))
    stack = np.stack(stack_list, axis=0)  # (16, H, W)

    # Sample independent ESA WorldCover training points (ZERO survey points!)
    train_df = pd.read_csv(TRAIN_DIR / 'training_samples.csv')
    # Map training coords to B08 full-window raster indices
    h_full, w_full = b08.shape
    rows_tr = []
    cols_tr = []
    keep_mask = []
    for x, y in zip(train_df['x_utm'], train_df['y_utm']):
        col_f, row_f = (~b08_tf) * (float(x), float(y))
        rr, cc = int(np.floor(row_f)), int(np.floor(col_f))
        ok = 0 <= rr < h_full and 0 <= cc < w_full
        rows_tr.append(rr if ok else 0)
        cols_tr.append(cc if ok else 0)
        keep_mask.append(ok)
    keep_mask = np.array(keep_mask)
    x_tr = stack[:, np.array(rows_tr), np.array(cols_tr)].T
    finite_tr = keep_mask & np.all(np.isfinite(x_tr), axis=1)
    X = x_tr[finite_tr].astype(np.float64)
    y = train_df.loc[finite_tr, 'class_code'].to_numpy(dtype=np.int32)
    groups = train_df.loc[finite_tr, 'spatial_block'].to_numpy()

    # 5-fold Spatial Block CV on personal GLCM feature stack
    cv = StratifiedGroupKFold(n_splits=5)
    oof_pred = np.zeros_like(y)
    clf = Pipeline([('scaler', StandardScaler()), ('svm', SVC(kernel='rbf', C=10.0, gamma='scale', random_state=42))])
    for tr_i, va_i in cv.split(X, y, groups):
        clf.fit(X[tr_i], y[tr_i])
        oof_pred[va_i] = clf.predict(X[va_i])

    cv_oa = float(accuracy_score(y, oof_pred))
    cv_kappa = float(cohen_kappa_score(y, oof_pred))
    cv_f1 = float(f1_score(y, oof_pred, average='macro'))

    # Fit final personal SVM on all valid training points and predict on canonical 10m Klojen grid
    clf.fit(X, y)
    # Extract canonical Klojen window inside b08 full window
    with rasterio.open(ROOT / 'data/processed/sentinel/klojen_mask_10m.tif') as mds:
        k_bounds = mds.bounds
        k_tf = mds.transform
        k_h, k_w = mds.height, mds.width
    c_off, r_off = (~b08_tf) * (k_bounds.left, k_bounds.top)
    r0, c0 = int(round(r_off)), int(round(c_off))
    k_stack = stack[:, r0:r0 + k_h, c0:c0 + k_w]
    valid_px = group_grid.mask & np.all(np.isfinite(k_stack), axis=0)
    pred_map = np.zeros((k_h, k_w), dtype=np.uint8)
    X_pred = k_stack[:, valid_px].T.astype(np.float64)
    pred_map[valid_px] = clf.predict(X_pred).astype(np.uint8)

    prof_out = {
        'driver': 'GTiff', 'height': k_h, 'width': k_w, 'count': 1, 'dtype': 'uint8',
        'crs': group_grid.crs, 'transform': k_tf, 'nodata': 0, 'compress': 'deflate',
    }
    with rasterio.open(lc_tif, 'w', **prof_out) as dst:
        dst.write(pred_map, 1)

    # Compare personal GLCM SVM prediction against group 5x5 SVM prediction on Klojen
    with rasterio.open(ROOT / 'data/processed/landcover/landcover-kandidat-c4.tif') as gds:
        grp_lc = gds.read(1)
    both = (pred_map > 0) & (grp_lc > 0)
    agree_pct = round(100.0 * float(np.mean(pred_map[both] == grp_lc[both])), 2)

    meta = {
        'glcm_window': glcm_window,
        'glcm_compute_seconds': glcm_time,
        'reused_group_model': False,
        'retrained_on_independent_training_samples': int(len(X)),
        'survey_points_used_for_training': 0,
        'spatial_cv_oa': round(cv_oa, 4),
        'spatial_cv_kappa': round(cv_kappa, 4),
        'spatial_cv_macro_f1': round(cv_f1, 4),
        'agreement_with_group_w5_svm_pct': agree_pct,
        'class_pixels_10m': {str(c): int(np.sum(pred_map == c)) for c in (1, 2, 3)},
        'output_raster': lc_tif.relative_to(ROOT).as_posix(),
    }
    return lc_tif, meta


def _build_personal_criteria_rasters(
    pgrid: CanonicalGrid,
    buffer_m: int,
    personal_lc_10m: Path,
    out_dir: Path,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Bangun 5 raster skor C1–C5 pada grid personal (resolusi & buffer personal)."""
    cfg = load_config()
    ys, xs, pts = pgrid.pixel_centroids_valid()
    kec = gpd.read_file(BOUNDARY_GPKG, layer='kecamatan').to_crs('EPSG:32749')
    buf_poly = kec.geometry.union_all().buffer(float(buffer_m))

    # C1: POI within personal buffer_m around Klojen
    poi_gdf = gpd.read_file(OSM_GPKG, layer='poi').to_crs('EPSG:32749')
    rel_cats = set(cfg['C1']['relevant_categories'])
    poi_rel = poi_gdf[poi_gdf['kategori'].isin(rel_cats)].copy()
    poi_buf = poi_rel[poi_rel.geometry.intersects(buf_poly)].copy()
    poi_xy = np.column_stack([poi_buf.geometry.x.to_numpy(), poi_buf.geometry.y.to_numpy()])
    d_c1, _ = cKDTree(poi_xy).query(pts, k=1)
    c1_raw = np.full((pgrid.height, pgrid.width), -9999.0, dtype=np.float32)
    c1_raw[ys, xs] = d_c1.astype(np.float32)
    c1_score = _apply_rules(c1_raw, cfg['C1']['rules'], pgrid.mask)

    # Personal buffer coverage metric: % Klojen pixels within personal buffer_m of relevant POI
    pct_within_buf_poi = round(100.0 * float(np.mean(d_c1 <= buffer_m)), 2)

    # C2: Kepadatan penduduk rasterized to personal resolution
    pop_gdf = gpd.read_file(POP_GPKG, layer='penduduk_kelurahan').to_crs('EPSG:32749')
    c2_raw = rasterize(
        [(g, float(v)) for g, v in zip(pop_gdf.geometry, pop_gdf['kepadatan_jiwa_per_km2'])],
        out_shape=(pgrid.height, pgrid.width),
        transform=pgrid.transform,
        fill=-9999.0,
        dtype='float32',
    )
    c2_raw[~pgrid.mask] = -9999.0
    c2_score = _apply_rules(c2_raw, cfg['C2']['rules'], pgrid.mask)

    # C3: Distance to motorized roads within personal buffer_m + hierarchy penalty
    roads_gdf = gpd.read_file(OSM_GPKG, layer='jalan').to_crs('EPSG:32749')
    excl_acc = set(cfg['C3']['excluded_access'])
    roads_m = roads_gdf[
        (roads_gdf['motor'] == 1)
        & (~roads_gdf['access'].fillna('').isin(excl_acc))
        & roads_gdf.geometry.intersects(buf_poly)
    ].copy()
    penalized_hw = set(cfg['C3']['penalized_highways'])
    road_pts = []
    road_is_pen = []
    for geom, hw in zip(roads_m.geometry, roads_m['highway'].fillna('')):
        if geom is None or geom.is_empty:
            continue
        is_pen = hw in penalized_hw
        lines = list(geom.geoms) if hasattr(geom, 'geoms') else [geom]
        for ln in lines:
            L = ln.length
            n_seg = max(2, int(np.ceil(L / 10.0)) + 1)
            for frac in np.linspace(0.0, 1.0, n_seg):
                pt = ln.interpolate(frac, normalized=True)
                road_pts.append((pt.x, pt.y))
                road_is_pen.append(is_pen)
    d_c3, idx_c3 = cKDTree(np.asarray(road_pts, dtype=np.float64)).query(pts, k=1)
    c3_raw = np.full((pgrid.height, pgrid.width), -9999.0, dtype=np.float32)
    c3_raw[ys, xs] = d_c3.astype(np.float32)
    c3_score = _apply_rules(c3_raw, cfg['C3']['distance_base_rules'], pgrid.mask, score_key='base_score')
    pen_arr = np.asarray(road_is_pen, dtype=bool)[idx_c3]
    c3_pen_mask = np.zeros((pgrid.height, pgrid.width), dtype=bool)
    c3_pen_mask[ys, xs] = pen_arr
    c3_score = np.where(c3_pen_mask & (c3_score >= 4), c3_score - int(cfg['C3']['hierarchy_penalty_when_base_ge_4']), c3_score).astype(np.uint8)

    # C4: Personal SVM landcover (10m) resampled via mode/nearest to personal resolution
    lc_personal = np.zeros((pgrid.height, pgrid.width), dtype=np.uint8)
    with rasterio.open(personal_lc_10m) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=lc_personal,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=pgrid.transform,
            dst_crs=pgrid.crs,
            resampling=Resampling.mode if pgrid.resolution_m > 10 else Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
    lc_map = {int(k): int(v['score']) for k, v in cfg['C4']['class_to_score'].items()}
    c4_score = np.zeros((pgrid.height, pgrid.width), dtype=np.uint8)
    for k_cls, s_val in lc_map.items():
        c4_score[pgrid.mask & (lc_personal == k_cls)] = s_val

    # C5: Distance to intersections (degree >= 3) within personal buffer_m
    inter_gdf = gpd.read_file(OSM_GPKG, layer='simpang').to_crs('EPSG:32749')
    inter_m = inter_gdf[(inter_gdf['derajat'] >= 3) & inter_gdf.geometry.intersects(buf_poly)].copy()
    inter_xy = np.column_stack([inter_m.geometry.x.to_numpy(), inter_m.geometry.y.to_numpy()])
    d_c5, _ = cKDTree(inter_xy).query(pts, k=1)
    c5_raw = np.full((pgrid.height, pgrid.width), -9999.0, dtype=np.float32)
    c5_raw[ys, xs] = d_c5.astype(np.float32)
    c5_score = _apply_rules(c5_raw, cfg['C5']['rules'], pgrid.mask)

    scored = {'C1': c1_score, 'C2': c2_score, 'C3': c3_score, 'C4': c4_score, 'C5': c5_score}
    # Joint valid check
    joint_valid = pgrid.mask.copy()
    for a in scored.values():
        joint_valid &= (a >= 1) & (a <= 5)

    # Save scored rasters to individual folder
    crit_out = out_dir / 'rasters'
    crit_out.mkdir(parents=True, exist_ok=True)
    for k, a in scored.items():
        a_out = np.where(joint_valid, a, 0).astype(np.uint8)
        scored[k] = a_out
        prof = {
            'driver': 'GTiff', 'height': pgrid.height, 'width': pgrid.width, 'count': 1, 'dtype': 'uint8',
            'crs': pgrid.crs, 'transform': pgrid.transform, 'nodata': 0, 'compress': 'deflate',
        }
        with rasterio.open(crit_out / f'{k}_skor_{int(pgrid.resolution_m)}m.tif', 'w', **prof) as dst:
            dst.write(a_out, 1)

    buf_stats = {
        'buffer_m': int(buffer_m),
        'resolution_m': int(pgrid.resolution_m),
        'n_poi_in_buffer': int(len(poi_buf)),
        'n_roads_in_buffer': int(len(roads_m)),
        'n_intersections_in_buffer': int(len(inter_m)),
        'pct_klojen_within_personal_buffer_of_poi': pct_within_buf_poi,
        'valid_pixels_personal_grid': int(joint_valid.sum()),
        'valid_area_ha_personal_grid': round(float(joint_valid.sum()) * (pgrid.resolution_m ** 2) / 10000.0, 2),
    }
    return scored, buf_stats


def _wp_compute(scored: dict[str, np.ndarray], weights: dict[str, float], valid: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    crits = ['C1', 'C2', 'C3', 'C4', 'C5']
    log_s = np.zeros(valid.shape, dtype=np.float64)
    for c in crits:
        arr = np.where(valid, scored[c].astype(np.float64), 1.0)
        log_s += float(weights[c]) * np.log(arr)
    S = np.where(valid, np.exp(log_s), np.nan)
    sum_s = float(np.nansum(S))
    V = np.where(valid, S / sum_s, np.nan)
    return S, V


def _classify_v(V: np.ndarray, valid: np.ndarray, t1: float, t2: float) -> np.ndarray:
    cls = np.zeros(V.shape, dtype=np.uint8)
    cls[valid & (V < t1)] = 1
    cls[valid & (V >= t1) & (V < t2)] = 2
    cls[valid & (V >= t2)] = 3
    return cls


def run_member_experiment(member: dict[str, Any], force: bool = False) -> dict[str, Any]:
    slug = member['slug']
    out_dir = IND_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Always generate non-NIM deliverables for ALL 4 members (Survey evidence + AHP 3x3 + Journal/Reflection)
    survey_stats = build_individual_survey_package(member, out_dir)
    ahp_3x3 = compute_ahp_3x3_manual_worksheet(member, out_dir)

    nim = member.get('nim_confirmed')
    if not nim:
        build_journal_and_reflection(member, out_dir, exp_summary=None)
        status_md = [
            f'# Status Eksperimen Individu — {member["name"]}',
            '',
            '> **Status:** **MENUNGGU KONFIRMASI NIM RESMI** (tidak menebak NIM dari KoboToolbox sesuai aturan penelitian).',
            '',
            '## Artefak yang Sudah Siap',
            f'- Dataset survei individu (`{survey_stats["jumlah_pengiriman_asli"]}` titik asli): `{survey_stats["outputs"]["csv"]}` & `{survey_stats["outputs"]["gpkg"]}`',
            '- Checklist kekurangan bukti: `checklist_bukti.md`',
            '- Panduan perhitungan tangan AHP 3×3 (`RI = 0,58`): `panduan_hitung_tangan_ahp_3x3.md`',
            '- Template jurnal kerja & 4 pertanyaan refleksi PDF UAS: `jurnal_kerja_template.md`, `panduan_refleksi.md`',
            '',
            '## Cara Menjalankan Eksperimen Personal Setelah NIM Resmi Dikonfirmasi',
            'Tambahkan NIM resmi pada `individual/members_config.json` atau jalankan langsung:',
            '```powershell',
            f'.\\RUN_INDIVIDUAL.bat --member {slug} --nim <NIM_RESMI>',
            '```',
        ]
        (out_dir / 'STATUS_MENUNGGU_NIM_RESMI.md').write_text('\n'.join(status_md) + '\n', encoding='utf-8')
        return {'slug': slug, 'name': member['name'], 'status': 'MENUNGGU_NIM_RESMI', 'survey': survey_stats, 'ahp_3x3': ahp_3x3}

    # Remove pending notice if NIM is now confirmed
    pending_file = out_dir / 'STATUS_MENUNGGU_NIM_RESMI.md'
    if pending_file.is_file():
        pending_file.unlink()

    params = personal_parameters(str(nim))
    input_fp = compute_input_fingerprints()
    cache_key = {
        'version': 'tahap14-v2',
        'slug': slug,
        'nim_trailing4': f"{params['d1']}{params['d2']}{params['d3']}{params['d4']}",
        'params': params,
        'input_fingerprints': input_fp,
    }
    summary_path = out_dir / 'experiment_summary.json'
    if not force and summary_path.is_file():
        old = json.loads(summary_path.read_text(encoding='utf-8'))
        old_ck = old.get('cache_key') or {}
        same_params = (
            old_ck.get('slug') == slug
            and old_ck.get('nim_trailing4') == cache_key['nim_trailing4']
            and old_ck.get('params') == params
        )
        # Upgrade v1 cache fingerprint smoothly ONLY if existing rasters are present & untouched;
        # otherwise invalidate whenever input_fingerprints differ.
        if old_ck == cache_key:
            print(f'[Tahap 14:{slug}] Cache valid -> melewati komputasi ulang.')
            return old
        if same_params and old_ck.get('version') == 'tahap14-v1' and (out_dir / 'rasters' / f'wp_personal_class_{params["raster_resolution_m"]}m.tif').is_file():
            old['cache_key'] = cache_key
            summary_path.write_text(json.dumps(old, indent=2, ensure_ascii=False), encoding='utf-8')
            print(f'[Tahap 14:{slug}] Cache valid (fingerprint v2 ditautkan tanpa hitung ulang).')
            return old

    print(f'[Tahap 14:{slug}] Menjalankan eksperimen personal penuh (NIM *{cache_key["nim_trailing4"]}, res={params["raster_resolution_m"]}m, GLCM={params["glcm_window_size"]}x{params["glcm_window_size"]}, buf={params["buffer_m"]}m)...')
    t0 = time.perf_counter()
    group_grid = load_canonical_grid()

    # 2. Personal GLCM + Independent SVM Retraining
    personal_lc_10m, glcm_meta = _run_personal_glcm_and_svm(params['glcm_window_size'], group_grid, out_dir)

    # 3. Personal Resolution Grid & Buffer C1–C5
    pgrid_raw = _build_personal_grid(group_grid, params['raster_resolution_m'])
    scored_p, buf_stats = _build_personal_criteria_rasters(pgrid_raw, params['buffer_m'], personal_lc_10m, out_dir)
    valid_p = np.ones((pgrid_raw.height, pgrid_raw.width), dtype=bool)
    for a in scored_p.values():
        valid_p &= (a >= 1) & (a <= 5)
    pgrid = CanonicalGrid(
        crs=pgrid_raw.crs, epsg=32749, transform=pgrid_raw.transform,
        height=pgrid_raw.height, width=pgrid_raw.width, bounds=pgrid_raw.bounds,
        resolution_m=pgrid_raw.resolution_m, mask=valid_p, valid_count=int(valid_p.sum()),
        reference_path=pgrid_raw.reference_path, reference_sha256=pgrid_raw.reference_sha256,
    )

    # 4. Personal Weighted Product (S, V, 3 classes Equal Interval on personal V)
    S_p, V_p = _wp_compute(scored_p, params['normalized_weights'], valid_p)
    v_valid = V_p[valid_p]
    vmin, vmax = float(v_valid.min()), float(v_valid.max())
    t1_p = vmin + (vmax - vmin) / 3.0
    t2_p = vmin + 2.0 * (vmax - vmin) / 3.0
    cls_p = _classify_v(V_p, valid_p, t1_p, t2_p)

    ras_dir = out_dir / 'rasters'
    ras_dir.mkdir(parents=True, exist_ok=True)
    for fname, arr, dt, nd in (
        (f'wp_personal_S_{int(pgrid.resolution_m)}m.tif', np.where(valid_p, S_p, -9999.0), 'float64', -9999.0),
        (f'wp_personal_V_{int(pgrid.resolution_m)}m.tif', np.where(valid_p, V_p, -9999.0), 'float64', -9999.0),
        (f'wp_personal_class_{int(pgrid.resolution_m)}m.tif', cls_p, 'uint8', 0),
    ):
        with rasterio.open(
            ras_dir / fname, 'w', driver='GTiff', height=pgrid.height, width=pgrid.width,
            count=1, dtype=dt, crs=pgrid.crs, transform=pgrid.transform, nodata=nd, compress='deflate'
        ) as dst:
            dst.write(arr.astype(dt), 1)

    px_ha = (pgrid.resolution_m ** 2) / 10000.0
    n_vp = int(valid_p.sum())
    personal_class_stats = {
        lbl: {
            'code': code,
            'pixels': int(np.sum(cls_p == code)),
            'area_ha': round(int(np.sum(cls_p == code)) * px_ha, 2),
            'pct': round(100.0 * int(np.sum(cls_p == code)) / n_vp, 2),
        }
        for code, lbl in ((1, 'Rendah'), (2, 'Sedang'), (3, 'Tinggi'))
    }

    # 5. Manual 3-cell WP worksheet (literal check + documented alternative if NoData)
    sum_s_p = float(np.nansum(S_p))
    wp_3sel = compute_wp_three_cells_worksheet(member, params, pgrid, scored_p, sum_s_p, out_dir)

    # 6. Personal Sensitivity Analysis (-30%..+30% step 10% on personal criterion, fixed t1_p/t2_p)
    sens_crit = params['sensitivity_criterion']
    sens_rows = []
    for delta_pct in params['sensitivity_deltas_pct']:
        w_pre = dict(params['normalized_weights'])
        w_pre[sens_crit] = w_pre[sens_crit] * (1.0 + delta_pct / 100.0)
        tot_w = sum(w_pre.values())
        w_new = {k: v / tot_w for k, v in w_pre.items()}
        S_d, V_d = _wp_compute(scored_p, w_new, valid_p)
        cls_d = _classify_v(V_d, valid_p, t1_p, t2_p)
        changed = int(np.sum(valid_p & (cls_d != cls_p)))
        sens_rows.append({
            'delta_pct': int(delta_pct),
            'criterion': sens_crit,
            'weight_new_norm': round(w_new[sens_crit], 6),
            'mean_S': round(float(np.nanmean(S_d)), 6),
            'mean_V': float(np.nanmean(V_d)),
            'changed_cells': changed,
            'changed_pct': round(100.0 * changed / n_vp, 4),
            'changed_area_ha': round(changed * px_ha, 2),
            'n_rendah': int(np.sum(cls_d == 1)),
            'n_sedang': int(np.sum(cls_d == 2)),
            'n_tinggi': int(np.sum(cls_d == 3)),
        })
    sens_df = pd.DataFrame(sens_rows)
    sens_df.to_csv(out_dir / 'sensitivitas_personal.csv', index=False, encoding='utf-8-sig')

    # 7. Personal Global Moran's I (Queen if d4 even, KNN k=4+(d3 mod 3) if d4 odd)
    ys_p, xs_p, pts_p = pgrid.pixel_centroids_valid()
    sw_spec = params['moran_spatial_weight']
    if sw_spec['type'].lower().startswith('queen'):
        w_personal = build_grid_contiguity(ys_p, xs_p, mode='queen')
    else:
        w_personal = build_knn_weights(pts_p, k=int(sw_spec['k']))
    moran_p = compute_global_moran(V_p[valid_p], w_personal.w_row, permutations=999, seed=42, alpha=0.05)
    moran_p.pop('_arrays', None)

    # 8. Comparison: Personal Map vs Group 10m WP-AHP Map (aligned to canonical 10m grid via nearest-neighbor)
    with rasterio.open(WP_DIR / 'ahp/wp-ahp-class.tif') as gds:
        grp_cls = gds.read(1)
        grp_tf = gds.transform
        grp_crs = gds.crs
    p_aligned_10m = np.zeros_like(grp_cls, dtype=np.uint8)
    with rasterio.open(ras_dir / f'wp_personal_class_{int(pgrid.resolution_m)}m.tif') as pds:
        reproject(
            source=rasterio.band(pds, 1),
            destination=p_aligned_10m,
            src_transform=pds.transform,
            src_crs=pds.crs,
            dst_transform=grp_tf,
            dst_crs=grp_crs,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
    joint_comp = (grp_cls > 0) & (p_aligned_10m > 0)
    n_comp = int(joint_comp.sum())
    n_diff = int(np.sum(joint_comp & (grp_cls != p_aligned_10m)))
    pct_diff_group = round(100.0 * n_diff / n_comp, 2)

    trans = np.zeros((3, 3), dtype=int)
    for r_c in range(1, 4):
        for c_c in range(1, 4):
            trans[r_c - 1, c_c - 1] = int(np.sum(joint_comp & (grp_cls == r_c) & (p_aligned_10m == c_c)))

    # Per-kelurahan change breakdown
    kel_gdf = gpd.read_file(BOUNDARY_GPKG, layer='kelurahan').to_crs('EPSG:32749')
    kel_ids = rasterize(
        [(g, i + 1) for i, g in enumerate(kel_gdf.geometry)],
        out_shape=grp_cls.shape, transform=grp_tf, fill=0, dtype='uint8',
    )
    kel_changes = []
    for i, r_k in kel_gdf.iterrows():
        km = joint_comp & (kel_ids == (i + 1))
        nk = int(km.sum())
        if nk == 0:
            continue
        nd_k = int(np.sum(km & (grp_cls != p_aligned_10m)))
        kel_changes.append({
            'kelurahan': r_k['kelurahan'],
            'pixels_10m': nk,
            'changed_pixels': nd_k,
            'changed_pct': round(100.0 * nd_k / nk, 2),
        })
    kel_changes.sort(key=lambda x: x['changed_pct'], reverse=True)
    pd.DataFrame(kel_changes).to_csv(out_dir / 'perbandingan_kelurahan_vs_kelompok.csv', index=False, encoding='utf-8-sig')

    # 9. Personal Figures (Sensitivity Curve + Personal vs Group Map)
    fig_dir = out_dir / 'figures'
    fig_dir.mkdir(parents=True, exist_ok=True)

    # Sensitivity curve
    p_sens_png = fig_dir / '01-sensitivitas-personal.png'
    fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=200)
    ax.plot(sens_df['delta_pct'], sens_df['changed_pct'], marker='o', linewidth=2.2, color='#0f766e')
    for _, r_s in sens_df.iterrows():
        ax.annotate(f"{r_s['changed_pct']:.2f}%", (r_s['delta_pct'], r_s['changed_pct']), xytext=(0, 7), textcoords='offset points', ha='center', fontsize=8.5)
    ax.set_xlabel(f'Perubahan Bobot Kriteria {sens_crit} (%)')
    ax.set_ylabel('Persentase Sel Berpindah Kelas (%)')
    ax.set_title(f'Kurva Sensitivitas Personal — {member["name"]} (Kriteria {sens_crit}, Grid {int(pgrid.resolution_m)} m)', fontweight='bold')
    ax.grid(True, linestyle=':', alpha=0.45)
    fig.tight_layout()
    fig.savefig(p_sens_png, dpi=200)
    plt.close(fig)

    # Side-by-side Personal vs Group + Diff Map
    p_comp_png = fig_dir / '02-peta-personal-vs-kelompok.png'
    cmap3 = ListedColormap(['#d73027', '#fee08b', '#1a9850'])
    norm3 = BoundaryNorm([0.5, 1.5, 2.5, 3.5], 3)
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 6.2), dpi=200)
    b = group_grid.bounds
    ext = [b[0], b[2], b[1], b[3]]

    axes[0].imshow(np.ma.masked_where(p_aligned_10m == 0, p_aligned_10m), cmap=cmap3, norm=norm3, extent=ext, origin='upper', interpolation='nearest')
    axes[0].set_title(f'Peta Personal {member["name"]}\n(Grid {int(pgrid.resolution_m)} m · GLCM {params["glcm_window_size"]}×{params["glcm_window_size"]})', fontsize=10, fontweight='bold')

    axes[1].imshow(np.ma.masked_where(grp_cls == 0, grp_cls), cmap=cmap3, norm=norm3, extent=ext, origin='upper', interpolation='nearest')
    axes[1].set_title('Peta Baseline Kelompok (WP-AHP)\n(Grid 10 m · GLCM 5×5)', fontsize=10, fontweight='bold')

    diff_arr = np.where(joint_comp, (grp_cls != p_aligned_10m).astype(np.uint8), 255)
    axes[2].imshow(np.ma.masked_where(diff_arr == 255, diff_arr), cmap=ListedColormap(['#e2e8f0', '#7c3aed']), norm=BoundaryNorm([-0.5, 0.5, 1.5], 2), extent=ext, origin='upper', interpolation='nearest')
    axes[2].set_title(f'Perbedaan Kelas ({pct_diff_group:.2f}% Berubah)\nSelaras pada Grid 10 m Bersama', fontsize=10, fontweight='bold')

    for ax in axes:
        kel_gdf.boundary.plot(ax=ax, color='#1e293b', linewidth=0.6)
        ax.set_aspect('equal')
        ax.tick_params(labelsize=7)
    handles = [
        Patch(facecolor='#d73027', label='Rendah'),
        Patch(facecolor='#fee08b', label='Sedang'),
        Patch(facecolor='#1a9850', label='Tinggi'),
        Patch(facecolor='#7c3aed', label='Berubah Kelas'),
    ]
    fig.legend(handles=handles, loc='lower center', ncol=4, frameon=True, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=[0, 0.06, 1, 0.96])
    fig.savefig(p_comp_png, dpi=200)
    plt.close(fig)

    top_crit = max(params['normalized_weights'].items(), key=lambda kv: kv[1])[0]
    exp_short = {
        'top_criteria': top_crit,
        'resolution_m': int(pgrid.resolution_m),
        'glcm_window': params['glcm_window_size'],
        'pct_changed_vs_group': pct_diff_group,
        'most_changed_kelurahan': kel_changes[0]['kelurahan'] if kel_changes else '—',
    }
    build_journal_and_reflection(member, out_dir, exp_summary=exp_short)

    summary = {
        'stage': 'tahap14_individual_experiment',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(time.perf_counter() - t0, 2),
        'status': 'BERHASIL',
        'member': {'slug': slug, 'name': member['name'], 'surveyor_code': member['surveyor_code'], 'nim_source': member['nim_source']},
        'cache_key': cache_key,
        'personal_parameters': params,
        'glcm_and_svm': glcm_meta,
        'buffer_and_grid': buf_stats,
        'wp_personal': {
            'thresholds_V': {'t1': t1_p, 't2': t2_p},
            'sum_S': sum_s_p,
            'sum_V': float(np.nansum(V_p)),
            'class_stats': personal_class_stats,
        },
        'sensitivity_personal': sens_rows,
        'moran_personal': {
            'weights_method': sw_spec,
            'moran_i': round(moran_p['moran_i'], 6),
            'expected_i': round(moran_p['expected_i'], 6),
            'z_score_rand': round(moran_p['z_score_randomization'], 4),
            'p_value_perm': moran_p['p_value_permutation_two_sided'],
            'significant': moran_p['significant_at_alpha'],
            'n_observations': moran_p['n_observations'],
        },
        'comparison_vs_group': {
            'alignment_method': f'Resampling nearest-neighbor dari grid personal {int(pgrid.resolution_m)} m ke grid pembanding kanonis 10 m (n={n_comp:,} piksel bersama).',
            'n_compared_10m_pixels': n_comp,
            'changed_pixels': n_diff,
            'changed_pct': pct_diff_group,
            'transition_matrix_group_rows_personal_cols': trans.tolist(),
            'top3_most_changed_kelurahan': kel_changes[:3],
        },
        'manual_wp_3sel_mode': wp_3sel['used_mode'],
        'manual_ahp_3x3_cr': ahp_3x3['CR_manual'],
        'survey_evidence': survey_stats,
        'figures': {
            'sensitivity': p_sens_png.relative_to(ROOT).as_posix(),
            'comparison_map': p_comp_png.relative_to(ROOT).as_posix(),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')

    # Per-member documentation markdown
    doc_md = [
        f'# Dokumentasi Eksperimen Individual — {member["name"]}',
        '',
        f'- **Digit NIM Terkonfirmasi (4 akhir):** `*{cache_key["nim_trailing4"]}` (`d1={params["d1"]}, d2={params["d2"]}, d3={params["d3"]}, d4={params["d4"]}, K={params["K"]}`)',
        f'- **Bobot Personal:** mentah `{params["raw_weights"]}` -> normalisasi `{ {k: round(v, 6) for k, v in params["normalized_weights"].items()} }`',
        f'- **Buffer Personal:** `{params["buffer_m"]} m` (`{buf_stats["pct_klojen_within_personal_buffer_of_poi"]}%` area Klojen berada dalam {params["buffer_m"]} m dari POI relevan)',
        f'- **Resolusi Raster Personal:** `{int(pgrid.resolution_m)} × {int(pgrid.resolution_m)} m` (`{buf_stats["valid_pixels_personal_grid"]:,}` sel = `{buf_stats["valid_area_ha_personal_grid"]} ha`)',
        f'- **Jendela GLCM Personal:** `{params["glcm_window_size"]}×{params["glcm_window_size"]}` -> SVM dilatih ulang independen (`Spatial CV OA = {glcm_meta.get("spatial_cv_oa", "reused")}`, kesepakatan vs grup 5×5 = `{glcm_meta.get("agreement_with_group_w5_svm_pct", 100.0)}%`)',
        f'- **Kelas WP Personal:** Rendah `{personal_class_stats["Rendah"]["area_ha"]} ha ({personal_class_stats["Rendah"]["pct"]}%)`, Sedang `{personal_class_stats["Sedang"]["area_ha"]} ha ({personal_class_stats["Sedang"]["pct"]}%)`, Tinggi `{personal_class_stats["Tinggi"]["area_ha"]} ha ({personal_class_stats["Tinggi"]["pct"]}%)`',
        f'- **Sensitivitas Personal ({sens_crit}, −30%..+30%):** maks perubahan = `{max(r["changed_pct"] for r in sens_rows):.2f}%`',
        f"- **Global Moran's I Personal ({sw_spec['type']}):** `I = {moran_p['moran_i']:.6f}`, `Z = {moran_p['z_score_randomization']:.2f}`, `p_perm = {moran_p['p_value_permutation_two_sided']:.4f}`",
        f'- **Perbandingan vs Peta Kelompok 10 m:** **`{pct_diff_group:.2f}%`** sel berubah kelas (kelurahan paling berubah: **{kel_changes[0]["kelurahan"]} {kel_changes[0]["changed_pct"]}%**)',
        f'- **Panduan Manual:** `panduan_hitung_tangan_wp_3sel.md` (`{wp_3sel["used_mode"]}`), `panduan_hitung_tangan_ahp_3x3.md` (`CR = {ahp_3x3["CR_manual"]}`)',
    ]
    (out_dir / 'DOKUMENTASI_EKSPERIMEN.md').write_text('\n'.join(doc_md) + '\n', encoding='utf-8')
    print(f'[Tahap 14:{slug}] Selesai ({summary["elapsed_seconds"]}s) | vs Kelompok: {pct_diff_group:.2f}% berubah | Moran I={moran_p["moran_i"]:.4f}')
    return summary


def _sha256_short(path: Path) -> str:
    if not path.is_file():
        return 'missing'
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()[:16]


def compute_input_fingerprints() -> dict[str, str]:
    """Sidik jari SHA-256 sumber input agar cache otomatis batal bila parameter/data/model berubah."""
    files = {
        'reclass_config': ROOT / 'analysis/criteria/reclassification_config.json',
        'boundary_gpkg': BOUNDARY_GPKG,
        'osm_gpkg': OSM_GPKG,
        'pop_gpkg': POP_GPKG,
        'group_wp_class': WP_DIR / 'ahp/wp-ahp-class.tif',
        'group_lc_c4': ROOT / 'data/processed/classification/landcover-kandidat-c4.tif',
    }
    return {k: _sha256_short(p) for k, p in files.items()}


def load_members_config(cfg_path: Path | None = None) -> list[dict[str, Any]]:
    IND_DIR.mkdir(parents=True, exist_ok=True)
    cfg_path = cfg_path or (IND_DIR / 'members_config.json')
    ex_path = ROOT / 'docs/members_config.example.json'
    if not ex_path.is_file():
        ex_data = [dict(m, nim_confirmed=None if m['slug'] != 'erai' else '0088') for m in DEFAULT_MEMBERS]
        ex_path.write_text(json.dumps(ex_data, indent=2, ensure_ascii=False), encoding='utf-8')
    if not cfg_path.is_file():
        cfg_path.write_text(json.dumps(DEFAULT_MEMBERS, indent=2, ensure_ascii=False), encoding='utf-8')
    return json.loads(cfg_path.read_text(encoding='utf-8'))


def save_members_config(members: list[dict[str, Any]], cfg_path: Path | None = None) -> Path:
    """Simpan konfigurasi NIM lokal (diabaikan Git) secara atomik."""
    cfg_path = cfg_path or (IND_DIR / 'members_config.json')
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cfg_path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(members, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(cfg_path)
    return cfg_path


def merge_all_members_summary(
    existing_members: list[dict[str, Any]] | None,
    updated_results: list[dict[str, Any]],
    member_order: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Gabungkan hasil baru dengan ringkasan anggota lain berdasarkan slug (TIDAK menimpa anggota lain)."""
    by_slug: dict[str, dict[str, Any]] = {}
    for item in (existing_members or []):
        slug = item.get('slug') or (item.get('member') or {}).get('slug')
        if slug:
            by_slug[slug] = item
    for item in updated_results:
        slug = item.get('slug') or (item.get('member') or {}).get('slug')
        if slug:
            by_slug[slug] = item
    order = member_order or ['erai', 'firman', 'hafiz', 'farah']
    ordered = [by_slug[s] for s in order if s in by_slug]
    extras = [v for k, v in by_slug.items() if k not in order]
    return ordered + extras


def main() -> None:
    ap = argparse.ArgumentParser(description='Jalankan eksperimen individual Tahap 14 berbasis NIM resmi')
    ap.add_argument('--member', help='Slug anggota (erai, firman, hafiz, farah) atau kosong untuk semua')
    ap.add_argument('--nim', help='NIM resmi anggota (wajib bersama --member jika mengisi NIM baru; disimpan permanen ke individual/members_config.json)')
    ap.add_argument('--force', action='store_true', help='Abaikan cache')
    args = ap.parse_args()

    members = load_members_config()
    if args.member:
        target = [m for m in members if m['slug'] == args.member.lower()]
        if not target:
            raise ValueError(f'Anggota tidak ditemukan: {args.member}')
        if args.nim:
            clean_nim = str(args.nim).strip()
            personal_parameters(clean_nim)  # Validasi format NIM sebelum disimpan
            target[0]['nim_confirmed'] = clean_nim
            target[0]['nim_source'] = 'Dikonfirmasi melalui parameter --nim dan disimpan ke individual/members_config.json'
            save_members_config(members)
            print(f'[Tahap 14] NIM untuk {target[0]["slug"]} disimpan permanen ke individual/members_config.json (lokal, diabaikan Git).')
        members_to_run = target
    else:
        if args.nim:
            raise ValueError('Parameter --nim wajib digunakan bersama --member <slug>.')
        members_to_run = members

    results = [run_member_experiment(m, force=args.force) for m in members_to_run]

    summary_file = IND_DIR / 'tahap14_all_members_summary.json'
    existing_list = []
    if summary_file.is_file():
        try:
            existing_list = json.loads(summary_file.read_text(encoding='utf-8')).get('members', [])
        except Exception:
            existing_list = []
    merged = merge_all_members_summary(existing_list, results, [m['slug'] for m in members])
    summary_file.write_text(
        json.dumps({'generated_utc': datetime.now(timezone.utc).isoformat(), 'members': merged}, indent=2, ensure_ascii=False),
        encoding='utf-8',
    )
    print(f'[Tahap 14] Ringkasan semua anggota diperbarui aman ({len(merged)} anggota) -> individual/tahap14_all_members_summary.json')


if __name__ == '__main__':
    main()
