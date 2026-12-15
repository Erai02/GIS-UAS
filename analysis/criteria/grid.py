"""Canonical 10m EPSG:32749 analysis grid shared across Tahap 5, 6, 7, 8, and 9+.

Uses Tahap 5 Kecamatan Klojen mask (data/processed/sentinel/klojen_mask_10m.tif) as single source
of truth for CRS, resolution, extent, transform, dimensions, and valid mask (87,421 pixels).
Provides explicit 0-based (Python) <-> 1-based (manual student worksheet) cell indexing.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.transform import Affine

ROOT = Path(__file__).resolve().parents[2]
MASK_PATH = ROOT / 'data/processed/sentinel/klojen_mask_10m.tif'
C4_CANDIDATE_PATH = ROOT / 'data/processed/landcover/landcover-kandidat-c4.tif'
CRITERIA_DIR = ROOT / 'data/processed/criteria'
CONFIG_PATH = Path(__file__).resolve().parent / 'reclassification_config.json'

NODATA_F32 = -9999.0
NODATA_U8 = 0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class CanonicalGrid:
    crs: Any
    epsg: int
    transform: Affine
    height: int
    width: int
    bounds: tuple[float, float, float, float]
    resolution_m: float
    mask: np.ndarray
    valid_count: int
    reference_path: str
    reference_sha256: str

    def pixel_centroids_valid(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return (rows, cols, xy_coords[N,2]) for all valid pixels inside Klojen."""
        ys, xs = np.where(self.mask)
        east = self.transform.c + (xs + 0.5) * self.transform.a
        north = self.transform.f + (ys + 0.5) * self.transform.e
        return ys, xs, np.column_stack([east, north])

    def to_metadata(self) -> dict[str, Any]:
        return {
            'crs': f'EPSG:{self.epsg}',
            'resolution_m': self.resolution_m,
            'height': self.height,
            'width': self.width,
            'origin': [self.transform.c, self.transform.f],
            'extent': list(self.bounds),
            'transform': list(self.transform)[:6],
            'nodata_float32': NODATA_F32,
            'nodata_uint8': NODATA_U8,
            'valid_pixels': self.valid_count,
            'valid_area_ha': round(self.valid_count * (self.resolution_m ** 2) / 10000.0, 4),
            'reference_raster': self.reference_path,
            'reference_sha256': self.reference_sha256,
            'indexing_note': 'Indeks Python berbasis 0 (row_0=0..H-1, col_0=0..W-1); indeks tugas manual berbasis 1 (row_1=row_0+1, col_1=col_0+1).',
        }


def load_canonical_grid() -> CanonicalGrid:
    if not MASK_PATH.is_file():
        raise FileNotFoundError(f'Mask kanonis Tahap 5 tidak ditemukan: {MASK_PATH}')
    with rasterio.open(MASK_PATH) as ds:
        epsg = ds.crs.to_epsg()
        if epsg != 32749:
            raise ValueError(f'CRS mask kanonis bukan EPSG:32749 ({ds.crs})')
        if ds.res != (10.0, 10.0):
            raise ValueError(f'Resolusi bukan 10m ({ds.res})')
        mask = ds.read(1) == 1
        # Intersect with valid C4 candidate landcover pixels so joint valid mask is guaranteed
        if C4_CANDIDATE_PATH.is_file():
            with rasterio.open(C4_CANDIDATE_PATH) as c4ds:
                if c4ds.shape != ds.shape or c4ds.transform != ds.transform or c4ds.crs != ds.crs:
                    raise ValueError('Grid C4 kandidat tidak selaras dengan mask kanonis')
                mask = mask & (c4ds.read(1) > 0)
        return CanonicalGrid(
            crs=ds.crs,
            epsg=epsg,
            transform=ds.transform,
            height=ds.height,
            width=ds.width,
            bounds=(ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top),
            resolution_m=float(ds.res[0]),
            mask=mask,
            valid_count=int(mask.sum()),
            reference_path=MASK_PATH.relative_to(ROOT).as_posix(),
            reference_sha256=sha256_file(MASK_PATH),
        )


def load_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding='utf-8'))


def write_raster(path: Path, data: np.ndarray, grid: CanonicalGrid, dtype: str, nodata: Any, description: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        'driver': 'GTiff',
        'height': grid.height,
        'width': grid.width,
        'count': 1,
        'dtype': dtype,
        'crs': grid.crs,
        'transform': grid.transform,
        'nodata': nodata,
        'compress': 'deflate',
        'tiled': True,
    }
    with rasterio.open(path, 'w', **profile) as dst:
        dst.write(data.astype(dtype), 1)
        dst.set_band_description(1, description)
    return sha256_file(path)


def extract_manual_three_cells(
    row_1based: int,
    col_1based: int,
    grid: CanonicalGrid | None = None,
    scored_rasters: dict[str, np.ndarray] | None = None,
    use_valid_bbox_origin: bool = True,
) -> list[dict[str, Any]]:
    """Extract 3 consecutive horizontal cells (row_1based, col_1based .. col_1based+2) for NIM manual calculation.

    - When `use_valid_bbox_origin=False` (literal PDF grid mode), reads exact raster indices
      `(r0 = row_1based - 1, c0 = col_1based - 1 .. c0 + 2)` WITHOUT silently shifting indices;
      explicitly reports `in_valid_mask=False` and `nodata_reason` when cells fall outside Klojen polygon.
    - When `use_valid_bbox_origin=True`, anchors at the first valid column of row `anchor_r + r0`
      inside Klojen and explicitly marks `indexing_policy='alternatif_memerlukan_persetujuan_dosen'`
      when the shifted coordinates differ from literal grid indices.
    """
    if grid is None:
        grid = load_canonical_grid()
    r0 = row_1based - 1
    c0 = col_1based - 1
    shifted = False
    if use_valid_bbox_origin:
        valid_rows = np.where(grid.mask.any(axis=1))[0]
        anchor_r = int(valid_rows[0])
        target_r = anchor_r + r0
        if target_r >= grid.height or not np.any(grid.mask[target_r]):
            # Fallback to first row with at least 3 consecutive valid pixels if needed
            for rr in valid_rows:
                vc = np.where(grid.mask[rr])[0]
                if len(vc) >= 3:
                    target_r = int(rr)
                    break
        row_valid_cols = np.where(grid.mask[target_r])[0]
        if len(row_valid_cols) == 0:
            raise ValueError(f'Tidak ada piksel valid pada baris raster {target_r}')
        anchor_c = int(row_valid_cols[0])
        r_idx = target_r
        c_start = anchor_c + c0
        # Ensure 3 consecutive valid cells exist if anchor_c + c0 overshoots narrow northern tip
        if c_start + 2 >= grid.width or not all(grid.mask[r_idx, c_start + k] for k in range(3) if c_start + k < grid.width):
            c_start = int(row_valid_cols[0])
        shifted = (r_idx != r0) or (c_start != c0)
    else:
        r_idx = r0
        c_start = c0

    cells = []
    for offset in range(3):
        c_idx = c_start + offset
        in_bounds = 0 <= r_idx < grid.height and 0 <= c_idx < grid.width
        is_valid = bool(in_bounds and grid.mask[r_idx, c_idx])
        east = float(grid.transform.c + (c_idx + 0.5) * grid.transform.a)
        north = float(grid.transform.f + (r_idx + 0.5) * grid.transform.e)
        entry: dict[str, Any] = {
            'manual_row_1based': row_1based,
            'manual_col_1based': col_1based + offset,
            'raster_row_0based': int(r_idx),
            'raster_col_0based': int(c_idx),
            'raster_row_1based_actual': int(r_idx + 1),
            'raster_col_1based_actual': int(c_idx + 1),
            'x_utm': round(east, 2),
            'y_utm': round(north, 2),
            'in_valid_mask': is_valid,
            'indexing_policy': (
                'alternatif_memerlukan_persetujuan_dosen' if shifted
                else 'indeks_literal_grid_raster'
            ),
            'nodata_reason': None if is_valid else (
                'Di luar dimensi raster' if not in_bounds
                else 'Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box)'
            ),
        }
        if scored_rasters and is_valid:
            for k in ('C1', 'C2', 'C3', 'C4', 'C5'):
                if k in scored_rasters:
                    entry[k] = int(scored_rasters[k][r_idx, c_idx])
        cells.append(entry)
    return cells


def save_grid_manifest() -> dict[str, Any]:
    grid = load_canonical_grid()
    meta = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        **grid.to_metadata(),
    }
    CRITERIA_DIR.mkdir(parents=True, exist_ok=True)
    (CRITERIA_DIR / 'canonical_grid.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    return meta


if __name__ == '__main__':
    m = save_grid_manifest()
    print(f"Canonical grid OK: {m['height']}x{m['width']}, {m['crs']}, {m['resolution_m']}m, valid={m['valid_pixels']} px ({m['valid_area_ha']} ha)")
