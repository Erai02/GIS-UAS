"""Tahap 5 Sentinel-2 Level-2A validation, SWIR acquisition, preprocessing, and composites.

Scene: S2B_T49MFM_20261011T024748_L2A (acquisition 2026-10-11 UTC, processing baseline 05.13).
Native 10m bands (B02, B03, B04, B08) stay on their exact native 10m UTM 49S (EPSG:32749) grid.
20m continuous bands (B11, B12) are resampled to 10m using bilinear interpolation (documented:
resampling aligns grids and does not increase native 20m spatial information).
20m categorical SCL is resampled to 10m using nearest-neighbor interpolation and used strictly
for quality masking, never as land-cover ground truth or research classification output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window, from_bounds

ROOT = Path(__file__).resolve().parents[2]
SCENE_ID = 'S2B_T49MFM_20261011T024748_L2A'
NATIVE_DIR = ROOT / 'data/processed/sentinel-native-windows' / SCENE_ID
BOUNDARY_PATH = ROOT / 'data/processed/boundary-klojen.gpkg'
OUT_DIR = ROOT / 'data/processed/sentinel'
NODATA_F32 = -9999.0
GLCM_MARGIN_PX = 10  # 100 m margin supports 3x3, 5x5, 7x7 GLCM windows with zero boundary artifacts inside Klojen
SCALE = 0.0001
OFFSET = -0.1
SCL_BAD_CLASSES = (0, 1, 3, 8, 9, 10)  # NoData, Saturated/Defective, Cloud Shadow, Cloud Med/High, Thin Cirrus

SWIR_URLS = {
    'B11': f'https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/49/M/FM/2026/10/{SCENE_ID}/B11.tif',
    'B12': f'https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/49/M/FM/2026/10/{SCENE_ID}/B12.tif',
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def dn_to_reflectance(dn: np.ndarray, nodata_dn: int = 0, clip_min: float = 0.0, clip_max: float = 1.0) -> tuple[np.ndarray, dict[str, float]]:
    """Convert Sentinel-2 L2A PB05.x uint16 DN to BOA surface reflectance (float32).

    Formula: BOA = DN * 0.0001 - 0.1 for DN != nodata_dn.
    Clips minor negative atmospheric-correction artifacts to [clip_min, clip_max] while reporting raw min/max.
    """
    valid = dn != nodata_dn
    raw = np.full(dn.shape, np.nan, dtype=np.float64)
    raw[valid] = dn[valid].astype(np.float64) * SCALE + OFFSET
    stats = {
        'raw_min': float(np.nanmin(raw)) if np.any(valid) else float('nan'),
        'raw_max': float(np.nanmax(raw)) if np.any(valid) else float('nan'),
        'neg_count': int(np.sum(raw[valid] < 0.0)) if np.any(valid) else 0,
        'gt1_count': int(np.sum(raw[valid] > 1.0)) if np.any(valid) else 0,
    }
    clipped = np.where(valid, np.clip(raw, clip_min, clip_max), NODATA_F32).astype(np.float32)
    return clipped, stats


def build_scl_valid_mask(scl: np.ndarray) -> np.ndarray:
    """Return boolean mask (True = valid clear pixel) from SCL codes."""
    return ~np.isin(scl, SCL_BAD_CLASSES)


def stretch_rgb_percentile(r: np.ndarray, g: np.ndarray, b: np.ndarray, valid_mask: np.ndarray, p_low: float = 2.0, p_high: float = 98.0) -> tuple[np.ndarray, dict[str, Any]]:
    """Linear percentile contrast stretch to uint8 [1..255] with 0 reserved for NoData."""
    out = np.zeros((3, r.shape[0], r.shape[1]), dtype=np.uint8)
    stretch_info: dict[str, Any] = {'p_low': p_low, 'p_high': p_high, 'channels': {}}
    for idx, (name, band) in enumerate([('R', r), ('G', g), ('B', b)]):
        vals = band[valid_mask & np.isfinite(band) & (band != NODATA_F32)]
        lo = float(np.percentile(vals, p_low))
        hi = float(np.percentile(vals, p_high))
        if hi <= lo:
            hi = lo + 1e-4
        scaled = np.clip((band - lo) / (hi - lo), 0.0, 1.0)
        u8 = np.round(scaled * 254.0 + 1.0).astype(np.uint8)
        u8[~valid_mask | ~np.isfinite(band) | (band == NODATA_F32)] = 0
        out[idx] = u8
        stretch_info['channels'][name] = {'min_p': lo, 'max_p': hi}
    return out, stretch_info


def validate_native_bands() -> dict[str, Any]:
    """Validate existing native Sentinel-2 windows against manifest.json without modifying raw data."""
    manifest_path = NATIVE_DIR / 'manifest.json'
    if not manifest_path.is_file():
        raise FileNotFoundError(f'Manifest Sentinel-2 tidak ditemukan: {manifest_path}')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))

    expected_files = {
        'B02': ('B02_window_10m.tif', 10.0),
        'B03': ('B03_window_10m.tif', 10.0),
        'B04': ('B04_window_10m.tif', 10.0),
        'B08': ('B08_window_10m.tif', 10.0),
        'SCL': ('SCL_window_20m.tif', 20.0),
    }

    # Build checksum map from manifest (if recorded under windows / outputs / files)
    manifest_hashes: dict[str, str] = {}
    for key in ('outputs', 'derived_windows', 'windows', 'files'):
        val = manifest.get(key)
        if isinstance(val, list):
            for entry in val:
                if isinstance(entry, dict) and 'path' in entry and 'sha256' in entry:
                    manifest_hashes[Path(entry['path']).name] = entry['sha256']
        elif isinstance(val, dict):
            for k, entry in val.items():
                if isinstance(entry, dict) and 'path' in entry and 'sha256' in entry:
                    manifest_hashes[Path(entry['path']).name] = entry['sha256']

    report: dict[str, Any] = {'scene_id': SCENE_ID, 'bands': {}}
    ref_10m = None
    for band, (fname, expected_res) in expected_files.items():
        fpath = NATIVE_DIR / fname
        if not fpath.is_file():
            raise FileNotFoundError(f'Band native hilang: {fpath}')
        sha = sha256_file(fpath)
        if fname in manifest_hashes and manifest_hashes[fname] != sha:
            raise ValueError(f'Checksum tidak cocok untuk {fname}')
        with rasterio.open(fpath) as ds:
            if ds.crs.to_epsg() != 32749:
                raise ValueError(f'{fname}: CRS bukan EPSG:32749 ({ds.crs})')
            if ds.res != (expected_res, expected_res):
                raise ValueError(f'{fname}: resolusi {ds.res} != {expected_res}')
            arr = ds.read(1)
            info = {
                'path': fpath.relative_to(ROOT).as_posix(),
                'sha256': sha,
                'manifest_hash_verified': fname in manifest_hashes,
                'crs': ds.crs.to_string(),
                'shape': list(ds.shape),
                'res': list(ds.res),
                'bounds': [ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top],
                'transform': list(ds.transform)[:6],
                'dtype': str(ds.dtypes[0]),
                'nodata': ds.nodata,
                'scales': list(ds.scales),
                'offsets': list(ds.offsets),
                'nodata_pixels': int(np.sum(arr == (ds.nodata if ds.nodata is not None else 0))),
                'min': int(arr.min()),
                'max': int(arr.max()),
            }
            if expected_res == 10.0:
                if ref_10m is None:
                    ref_10m = (ds.shape, ds.transform, ds.bounds)
                else:
                    if (ds.shape, ds.transform, ds.bounds) != ref_10m:
                        raise ValueError(f'Grid band 10m tidak selaras: {fname}')
            report['bands'][band] = info

    # Check optional SWIR bands B11, B12
    for band in ('B11', 'B12'):
        fpath = NATIVE_DIR / f'{band}_window_20m.tif'
        if fpath.is_file():
            with rasterio.open(fpath) as ds:
                arr = ds.read(1)
                report['bands'][band] = {
                    'path': fpath.relative_to(ROOT).as_posix(),
                    'sha256': sha256_file(fpath),
                    'crs': ds.crs.to_string(),
                    'shape': list(ds.shape),
                    'res': list(ds.res),
                    'bounds': [ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top],
                    'transform': list(ds.transform)[:6],
                    'dtype': str(ds.dtypes[0]),
                    'nodata': ds.nodata,
                    'scales': list(ds.scales),
                    'offsets': list(ds.offsets),
                    'nodata_pixels': int(np.sum(arr == 0)),
                    'min': int(arr.min()),
                    'max': int(arr.max()),
                }

    return report


def ensure_swir_bands() -> dict[str, Path]:
    """Ensure B11 and B12 20m windows exist; acquire via COG window if missing and network reachable."""
    available: dict[str, Path] = {}
    missing = [b for b in ('B11', 'B12') if not (NATIVE_DIR / f'{b}_window_20m.tif').is_file()]
    if missing:
        with rasterio.open(NATIVE_DIR / 'SCL_window_20m.tif') as scl_ds:
            b20, shape20, tf20 = scl_ds.bounds, scl_ds.shape, scl_ds.transform
        env_opts = dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif', GDAL_HTTP_TIMEOUT='60')
        with rasterio.Env(**env_opts):
            for band in missing:
                out_path = NATIVE_DIR / f'{band}_window_20m.tif'
                try:
                    with rasterio.open(SWIR_URLS[band]) as src:
                        win = from_bounds(b20.left, b20.bottom, b20.right, b20.top, transform=src.transform)
                        win = win.round_offsets().round_lengths()
                        arr = src.read(1, window=win)
                        win_tf = src.window_transform(win)
                        if arr.shape != shape20 or win_tf != tf20:
                            raise ValueError(f'{band} grid mismatch against SCL_window_20m')
                        prof = src.profile.copy()
                        prof.update(driver='GTiff', height=arr.shape[0], width=arr.shape[1], transform=win_tf, compress='deflate', tiled=True)
                        with rasterio.open(out_path, 'w', **prof) as dst:
                            dst.write(arr, 1)
                            dst.scales = (SCALE,)
                            dst.offsets = (OFFSET,)
                except Exception as exc:
                    print(f'[WARN] Tidak dapat mengunduh {band}: {type(exc).__name__}: {exc}')
    for band in ('B11', 'B12'):
        p = NATIVE_DIR / f'{band}_window_20m.tif'
        if p.is_file():
            available[band] = p
    return available


def compute_clipped_grid(b02_path: Path, kec_gdf: gpd.GeoDataFrame, margin_px: int = GLCM_MARGIN_PX) -> tuple[Window, Affine, int, int]:
    """Compute exact 10m sub-window of native B02 covering Kecamatan Klojen + margin_px."""
    with rasterio.open(b02_path) as ds:
        minx, miny, maxx, maxy = kec_gdf.total_bounds
        pad = margin_px * 10.0
        # Snap outward to native 10m grid coordinates
        win = from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad, transform=ds.transform)
        col_off = max(0, int(np.floor(win.col_off)))
        row_off = max(0, int(np.floor(win.row_off)))
        col_end = min(ds.width, int(np.ceil(win.col_off + win.width)))
        row_end = min(ds.height, int(np.ceil(win.row_off + win.height)))
        clipped_win = Window(col_off, row_off, col_end - col_off, row_end - row_off)
        clipped_tf = ds.window_transform(clipped_win)
        return clipped_win, clipped_tf, int(clipped_win.height), int(clipped_win.width)


def write_geotiff(path: Path, data: np.ndarray, transform: Affine, crs: Any, nodata: Any, dtype: str, descriptions: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 1 if data.ndim == 2 else data.shape[0]
    height, width = (data.shape[0], data.shape[1]) if data.ndim == 2 else (data.shape[1], data.shape[2])
    profile = {
        'driver': 'GTiff',
        'height': height,
        'width': width,
        'count': count,
        'dtype': dtype,
        'crs': crs,
        'transform': transform,
        'nodata': nodata,
        'compress': 'deflate',
        'tiled': True,
    }
    with rasterio.open(path, 'w', **profile) as dst:
        if data.ndim == 2:
            dst.write(data.astype(dtype), 1)
            if descriptions:
                dst.set_band_description(1, descriptions[0])
        else:
            dst.write(data.astype(dtype))
            if descriptions:
                for i, desc in enumerate(descriptions, 1):
                    dst.set_band_description(i, desc)


def save_composite_png(rgb_u8: np.ndarray, mask: np.ndarray, bounds: tuple[float, float, float, float], title: str, out_png: Path, kec_gdf: gpd.GeoDataFrame) -> None:
    """Save quicklook PNG of composite with Kecamatan Klojen boundary overlay."""
    img = np.transpose(rgb_u8, (1, 2, 0)).copy()
    alpha = np.where(mask, 255, 0).astype(np.uint8)
    rgba = np.dstack([img, alpha])
    fig, ax = plt.subplots(figsize=(7.5, 8.5))
    extent = [bounds[0], bounds[2], bounds[1], bounds[3]]
    ax.imshow(rgba, extent=extent, origin='upper')
    kec_gdf.boundary.plot(ax=ax, color='#f7d046', linewidth=1.3, label='Batas Kecamatan Klojen')
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.set_xlabel('Easting EPSG:32749 (m)')
    ax.set_ylabel('Northing EPSG:32749 (m)')
    ax.ticklabel_format(style='plain', useOffset=False)
    ax.legend(loc='lower right')
    fig.tight_layout()
    fig.savefig(out_png, dpi=180, bbox_inches='tight')
    plt.close(fig)


def run_preprocessing(force: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_swir_bands()
    native_report = validate_native_bands()

    # Check cache
    input_sig = hashlib.sha256(
        json.dumps(
            {b: info['sha256'] for b, info in sorted(native_report['bands'].items())},
            sort_keys=True,
        ).encode('utf-8')
        + sha256_file(BOUNDARY_PATH).encode('utf-8')
        + f'margin={GLCM_MARGIN_PX}'.encode('utf-8')
    ).hexdigest()

    manifest_out = OUT_DIR / 'preprocessing_manifest.json'
    if not force and manifest_out.is_file():
        old = json.loads(manifest_out.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig:
            # Verify all recorded outputs exist and match SHA-256
            all_ok = all(
                (ROOT / info['path']).is_file() and sha256_file(ROOT / info['path']) == info['sha256']
                for info in old.get('outputs', {}).values()
            )
            if all_ok:
                print('Preprocessing cache valid; melewati komputasi ulang.')
                return old

    kec = gpd.read_file(BOUNDARY_PATH, layer='kecamatan')
    if kec.crs.to_epsg() != 32749:
        kec = kec.to_crs(epsg=32749)

    b02_path = NATIVE_DIR / 'B02_window_10m.tif'
    win10, tf10, h10, w10 = compute_clipped_grid(b02_path, kec, margin_px=GLCM_MARGIN_PX)
    crs = rasterio.crs.CRS.from_epsg(32749)
    bounds_clipped = (
        tf10.c,
        tf10.f + tf10.e * h10,
        tf10.c + tf10.a * w10,
        tf10.f,
    )

    # Kecamatan Klojen boolean mask on canonical 10m grid (center-pixel rule matching Tahap 2)
    klojen_mask = ~geometry_mask(kec.geometry, out_shape=(h10, w10), transform=tf10, invert=False, all_touched=False)

    # Resample SCL (20m -> 10m nearest-neighbor)
    scl_10m = np.zeros((h10, w10), dtype=np.uint8)
    with rasterio.open(NATIVE_DIR / 'SCL_window_20m.tif') as scl_ds:
        reproject(
            source=scl_ds.read(1),
            destination=scl_10m,
            src_transform=scl_ds.transform,
            src_crs=scl_ds.crs,
            dst_transform=tf10,
            dst_crs=crs,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
    scl_valid = build_scl_valid_mask(scl_10m)

    # Process native 10m bands
    bands_refl: dict[str, np.ndarray] = {}
    band_stats: dict[str, Any] = {}
    for band in ('B02', 'B03', 'B04', 'B08'):
        with rasterio.open(NATIVE_DIR / f'{band}_window_10m.tif') as ds:
            dn = ds.read(1, window=win10)
        refl, rstats = dn_to_reflectance(dn, nodata_dn=0)
        # Apply SCL quality mask
        refl[~scl_valid] = np.float32(NODATA_F32)
        bands_refl[band] = refl
        band_stats[band] = {
            **rstats,
            'native_res_m': 10,
            'resampling': 'none (exact native 10m sub-window)',
            'valid_in_klojen': int(np.sum(klojen_mask & (refl != NODATA_F32))),
            'klojen_mean': float(np.mean(refl[klojen_mask & (refl != NODATA_F32)])),
            'klojen_std': float(np.std(refl[klojen_mask & (refl != NODATA_F32)])),
        }

    # Process 20m SWIR bands (B11, B12) if available -> resample continuous reflectance bilinear to 10m
    for band in ('B11', 'B12'):
        fpath = NATIVE_DIR / f'{band}_window_20m.tif'
        if not fpath.is_file():
            continue
        with rasterio.open(fpath) as ds:
            dn20 = ds.read(1)
            refl20, rstats = dn_to_reflectance(dn20, nodata_dn=0)
            refl10 = np.full((h10, w10), NODATA_F32, dtype=np.float32)
            reproject(
                source=refl20,
                destination=refl10,
                src_transform=ds.transform,
                src_crs=ds.crs,
                dst_transform=tf10,
                dst_crs=crs,
                resampling=Resampling.bilinear,
                src_nodata=NODATA_F32,
                dst_nodata=NODATA_F32,
            )
        refl10[~scl_valid] = np.float32(NODATA_F32)
        bands_refl[band] = refl10
        band_stats[band] = {
            **rstats,
            'native_res_m': 20,
            'resampling': 'bilinear_20m_to_10m (penyelarasan grid; tidak meningkatkan resolusi spasial asli)',
            'valid_in_klojen': int(np.sum(klojen_mask & (refl10 != NODATA_F32))),
            'klojen_mean': float(np.mean(refl10[klojen_mask & (refl10 != NODATA_F32)])),
            'klojen_std': float(np.std(refl10[klojen_mask & (refl10 != NODATA_F32)])),
        }

    # Combined valid analysis mask inside Klojen
    all_bands_valid = np.ones((h10, w10), dtype=bool)
    for arr in bands_refl.values():
        all_bands_valid &= (arr != NODATA_F32) & np.isfinite(arr)
    valid_analysis_mask = klojen_mask & scl_valid & all_bands_valid

    outputs: dict[str, Any] = {}
    for band, arr in bands_refl.items():
        p = OUT_DIR / f'{band}_reflectance_10m.tif'
        write_geotiff(p, arr, tf10, crs, NODATA_F32, 'float32', [f'{band}_BOA_reflectance'])
        outputs[f'{band}_reflectance'] = {'path': p.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p)}

    for name, arr, desc in [
        ('scl_10m', scl_10m, 'SCL_nearest_10m_QA_only'),
        ('scl_valid_mask_10m', scl_valid.astype(np.uint8), 'SCL_valid_mask'),
        ('klojen_mask_10m', klojen_mask.astype(np.uint8), 'Klojen_polygon_mask'),
        ('valid_analysis_mask_10m', valid_analysis_mask.astype(np.uint8), 'Klojen_valid_analysis_mask'),
    ]:
        p = OUT_DIR / f'{name}.tif'
        write_geotiff(p, arr, tf10, crs, 0 if 'scl_10m' == name else 255, 'uint8', [desc])
        outputs[name] = {'path': p.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p)}

    # True Color Composite (R=B04, G=B03, B=B02) & False Color Composite (R=B08, G=B04, B=B03)
    tcc_u8, tcc_meta = stretch_rgb_percentile(bands_refl['B04'], bands_refl['B03'], bands_refl['B02'], klojen_mask & scl_valid)
    fcc_u8, fcc_meta = stretch_rgb_percentile(bands_refl['B08'], bands_refl['B04'], bands_refl['B03'], klojen_mask & scl_valid)

    # Full-window visualization composites (for QGIS backdrop) AND Klojen-masked PNG previews
    tcc_full_u8, _ = stretch_rgb_percentile(bands_refl['B04'], bands_refl['B03'], bands_refl['B02'], scl_valid)
    fcc_full_u8, _ = stretch_rgb_percentile(bands_refl['B08'], bands_refl['B04'], bands_refl['B03'], scl_valid)

    tcc_tif = OUT_DIR / 'tcc_klojen_10m.tif'
    fcc_tif = OUT_DIR / 'fcc_klojen_10m.tif'
    write_geotiff(tcc_tif, tcc_full_u8, tf10, crs, 0, 'uint8', ['Red_B04_stretch', 'Green_B03_stretch', 'Blue_B02_stretch'])
    write_geotiff(fcc_tif, fcc_full_u8, tf10, crs, 0, 'uint8', ['NIR_B08_stretch', 'Red_B04_stretch', 'Green_B03_stretch'])
    outputs['tcc_geotiff'] = {'path': tcc_tif.relative_to(ROOT).as_posix(), 'sha256': sha256_file(tcc_tif)}
    outputs['fcc_geotiff'] = {'path': fcc_tif.relative_to(ROOT).as_posix(), 'sha256': sha256_file(fcc_tif)}

    tcc_png = OUT_DIR / 'tcc_klojen_preview.png'
    fcc_png = OUT_DIR / 'fcc_klojen_preview.png'
    save_composite_png(tcc_u8, klojen_mask & scl_valid, bounds_clipped, 'True Color Composite Sentinel-2B (R=B04, G=B03, B=B02) — Klojen (11 Okt 2026)', tcc_png, kec)
    save_composite_png(fcc_u8, klojen_mask & scl_valid, bounds_clipped, 'False Color Composite Sentinel-2B (R=B08, G=B04, B=B03) — Klojen (11 Okt 2026)', fcc_png, kec)
    outputs['tcc_png'] = {'path': tcc_png.relative_to(ROOT).as_posix(), 'sha256': sha256_file(tcc_png)}
    outputs['fcc_png'] = {'path': fcc_png.relative_to(ROOT).as_posix(), 'sha256': sha256_file(fcc_png)}

    scl_vals_in, scl_cnts_in = np.unique(scl_10m[klojen_mask], return_counts=True)
    result = {
        'stage': 'tahap5_preprocessing',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'scene_id': SCENE_ID,
        'sensing_date': '2026-10-11',
        'input_signature': input_sig,
        'grid': {
            'crs': 'EPSG:32749',
            'resolution_m': 10.0,
            'height': h10,
            'width': w10,
            'margin_px': GLCM_MARGIN_PX,
            'bounds': list(bounds_clipped),
            'transform': list(tf10)[:6],
            'nodata_float32': NODATA_F32,
            'klojen_pixels': int(klojen_mask.sum()),
            'valid_analysis_pixels': int(valid_analysis_mask.sum()),
            'scl_invalid_in_klojen': int(np.sum(klojen_mask & ~scl_valid)),
            'scl_histogram_in_klojen': {str(int(v)): int(c) for v, c in zip(scl_vals_in, scl_cnts_in)},
        },
        'available_bands': sorted(bands_refl.keys()),
        'band_stats': band_stats,
        'composites': {
            'tcc': {'bands': ['B04', 'B03', 'B02'], 'note': 'Visualisasi contrast-stretched uint8; bukan input pelatihan model.', **tcc_meta},
            'fcc': {'bands': ['B08', 'B04', 'B03'], 'note': 'Visualisasi contrast-stretched uint8; bukan input pelatihan model.', **fcc_meta},
        },
        'native_validation': native_report,
        'outputs': outputs,
    }
    manifest_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Preprocessing OK: grid={h10}x{w10} (margin {GLCM_MARGIN_PX}px), bands={result['available_bands']}, valid_klojen={int(valid_analysis_mask.sum())} px")
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 Sentinel-2 preprocessing and composites')
    ap.add_argument('--force', action='store_true', help='Paksa hitung ulang walaupun cache valid')
    args = ap.parse_args()
    run_preprocessing(force=args.force)
