"""Jalankan verifikasi SQL read-only Tahap 8 via psql dan cek manifest Tahap 6–8."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
from tahap3 import READ_ONLY, config, native  # noqa: E402
from pg_env import resolve_pg_bin  # noqa: E402


def verify_all() -> dict:
    cfg = config()
    native(
        'psql',
        ['-X', '-w', '-v', 'ON_ERROR_STOP=1', '-d', cfg['PGDATABASE'], '-f', ROOT / 'database/verify_tahap8.sql'],
        dict(cfg, PGOPTIONS=READ_ONLY),
        resolve_pg_bin(root=ROOT),
        stdout=subprocess.DEVNULL,
    )
    required = [
        'data/processed/criteria/canonical_grid.json',
        'data/processed/criteria/criteria_manifest.json',
        'data/processed/weights/weights_summary.json',
        'data/processed/weights/weights_baseline_config.json',
        'data/processed/wp/wp_calculation_manifest.json',
        'data/processed/wp/wp_classification_manifest.json',
        'data/processed/wp/sensitivity/sensitivity_manifest.json',
        'data/processed/wp/comparison/wp_comparison_manifest.json',
        'data/processed/wp/prep_tahap9_10_12_manifest.json',
        'data/processed/wp/qa-qgis-tahap8.json',
        'data/processed/wp/webgis_zona_kesesuaian_4326.geojson',
    ]
    missing = [p for p in required if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError(f'Manifest Tahap 6–8 hilang: {missing}')
    print('Verifikasi SQL read-only & manifest Tahap 6–8: LULUS SEMUA.')
    return {'sql_verify': 'PASS', 'manifests_checked': len(required)}


if __name__ == '__main__':
    verify_all()
