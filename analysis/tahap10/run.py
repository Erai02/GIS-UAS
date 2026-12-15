"""Orchestrator Tahap 10 — Evaluasi Akurasi Klasifikasi Citra (RF vs SVM + McNemar) & Weighted Product (AHP vs Entropy).

Menghasilkan pula GeoPackage evaluasi anonim (`data/processed/evaluation/tahap10_eval_points.gpkg`) untuk QGIS Tahap 11.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/evaluation'))

from landcover import run_landcover_evaluation  # noqa: E402
from weighted_product import run_wp_evaluation  # noqa: E402
from reports import plot_tahap10_figures  # noqa: E402

OUT_DIR = ROOT / 'data/processed/evaluation'
EVIDENCE_DIR = ROOT / 'evidence/tahap10'


def run_tahap10() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    lc_res = run_landcover_evaluation()
    wp_res = run_wp_evaluation()
    figs = plot_tahap10_figures(lc_res, wp_res, OUT_DIR / 'wp_error_analysis.csv', EVIDENCE_DIR)

    # Export anonymized GeoPackages for QGIS Tahap 11 (NO NIM, NO photo paths)
    lc_df = pd.read_csv(OUT_DIR / 'landcover_test_predictions_detail.csv')
    lc_gdf = gpd.GeoDataFrame(
        lc_df.drop(columns=['kode'], errors='ignore'),
        geometry=[Point(x, y) for x, y in zip(lc_df['x_utm'], lc_df['y_utm'])],
        crs='EPSG:32749',
    )
    wp_df = pd.read_csv(OUT_DIR / 'wp_eval_95_anonymized.csv')
    wp_gdf = gpd.GeoDataFrame(
        wp_df,
        geometry=[Point(x, y) for x, y in zip(wp_df['x_utm'], wp_df['y_utm'])],
        crs='EPSG:32749',
    )
    wp_diff_gdf = wp_gdf[~wp_gdf['ahp_sesuai']].copy()

    gpkg = OUT_DIR / 'tahap10_eval_points.gpkg'
    pyogrio.write_dataframe(lc_gdf, gpkg, layer='eval_klasifikasi_citra_19', driver='GPKG')
    pyogrio.write_dataframe(wp_gdf, gpkg, layer='eval_wp_95', driver='GPKG', append=False)
    pyogrio.write_dataframe(wp_diff_gdf, gpkg, layer='eval_wp_perbedaan_prediksi', driver='GPKG', append=False)

    manifest = {
        'stage': 'tahap10_accuracy_evaluation',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'sementara_menunggu_konfirmasi_foto_manusia_0_dari_101',
        'landcover': lc_res,
        'weighted_product': wp_res,
        'outputs': {
            'landcover_json': (OUT_DIR / 'landcover_evaluation_summary.json').relative_to(ROOT).as_posix(),
            'wp_json': (OUT_DIR / 'wp_evaluation_summary.json').relative_to(ROOT).as_posix(),
            'wp_error_csv': (OUT_DIR / 'wp_error_analysis.csv').relative_to(ROOT).as_posix(),
            'eval_gpkg': gpkg.relative_to(ROOT).as_posix(),
            'figures': {k: Path(v).relative_to(ROOT).as_posix() for k, v in figs.items()},
        },
    }
    mpath = OUT_DIR / 'tahap10_manifest.json'
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'[Tahap 10] Manifest & GeoPackage selesai -> {mpath.relative_to(ROOT)}')
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Jalankan evaluasi akurasi Tahap 10')
    ap.parse_args()
    run_tahap10()
