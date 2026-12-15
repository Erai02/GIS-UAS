"""Tahap 6 Orchestrator, Validation & Spearman Inter-Criteria Correlation Matrix."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from c1_activity import run_c1  # noqa: E402
from c2_population import run_c2  # noqa: E402
from c3_road_access import run_c3  # noqa: E402
from c4_landcover import run_c4  # noqa: E402
from c5_intersection import run_c5  # noqa: E402
from grid import (  # noqa: E402
    C4_CANDIDATE_PATH,
    CONFIG_PATH,
    CRITERIA_DIR,
    NODATA_U8,
    load_canonical_grid,
    load_config,
    save_grid_manifest,
    sha256_file,
)


def run_tahap6(force: bool = False) -> dict[str, Any]:
    CRITERIA_DIR.mkdir(parents=True, exist_ok=True)
    grid = load_canonical_grid()
    cfg = load_config()
    save_grid_manifest()

    sig = hashlib.sha256(
        (grid.reference_sha256 + sha256_file(C4_CANDIDATE_PATH) + sha256_file(CONFIG_PATH)).encode('utf-8')
    ).hexdigest()
    manifest_path = CRITERIA_DIR / 'criteria_manifest.json'
    if not force and manifest_path.is_file():
        old = json.loads(manifest_path.read_text(encoding='utf-8'))
        if old.get('input_signature') == sig:
            all_ok = all(
                (ROOT / old['criteria'][c]['score_raster']).is_file()
                and sha256_file(ROOT / old['criteria'][c]['score_raster']) == old['criteria'][c]['score_sha256']
                for c in ('C1', 'C2', 'C3', 'C4', 'C5')
            )
            if all_ok:
                print('Tahap 6 criteria cache valid; melewati komputasi ulang.')
                return old

    results = {
        'C1': run_c1(grid),
        'C2': run_c2(grid),
        'C3': run_c3(grid),
        'C4': run_c4(grid),
        'C5': run_c5(grid),
    }

    # Strict cross-raster validation
    scored_vecs: dict[str, np.ndarray] = {}
    for code in ('C1', 'C2', 'C3', 'C4', 'C5'):
        p = ROOT / results[code]['score_raster']
        with rasterio.open(p) as ds:
            if ds.crs != grid.crs or ds.transform != grid.transform or ds.shape != (grid.height, grid.width):
                raise ValueError(f'Ketidakselarasan grid pada {code}')
            if ds.nodata != NODATA_U8:
                raise ValueError(f'NoData {code} bukan {NODATA_U8}')
            arr = ds.read(1)
            if np.any(arr[~grid.mask] != NODATA_U8):
                raise ValueError(f'Nilai di luar mask bukan NoData pada {code}')
            valid_vals = arr[grid.mask]
            if not set(np.unique(valid_vals)).issubset({1, 2, 3, 4, 5}):
                raise ValueError(f'Skor valid di luar 1..5 pada {code}: {np.unique(valid_vals)}')
            scored_vecs[code] = valid_vals

    # Spearman rank correlation matrix across all 87,421 valid cells
    codes = ['C1', 'C2', 'C3', 'C4', 'C5']
    mat = np.column_stack([scored_vecs[c] for c in codes])
    rho, pval = spearmanr(mat)
    corr_dict = {
        codes[i]: {codes[j]: round(float(rho[i, j]), 4) for j in range(5)}
        for i in range(5)
    }

    corr_csv = CRITERIA_DIR / 'criteria_spearman_corr.csv'
    with corr_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['kriteria', *codes])
        for i, c in enumerate(codes):
            w.writerow([c, *[round(float(rho[i, j]), 4) for j in range(5)]])

    manifest = {
        'stage': 'tahap6_raster_kriteria',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'config_version': cfg['config_version'],
        'config_sha256': sha256_file(CONFIG_PATH),
        'input_signature': sig,
        'criteria_order': codes,
        'grid': grid.to_metadata(),
        'validation': {
            'all_aligned': True,
            'all_valid_scores_in_1_to_5': True,
            'zero_valid_scores_equals_0': True,
            'valid_pixels': grid.valid_count,
        },
        'criteria': results,
        'spearman_correlation': corr_dict,
        'spearman_csv': corr_csv.relative_to(ROOT).as_posix(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Tahap 6 validasi OK: 5 raster C1-C5 selaras ({grid.valid_count} piksel valid). Korelasi Spearman tersimpan.")
    for i, c in enumerate(codes):
        print(f"  {c}: " + " ".join(f"{codes[j]}={rho[i,j]:+.3f}" for j in range(5)))
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Build and validate Tahap 6 C1-C5 criteria rasters')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    run_tahap6(force=args.force)
