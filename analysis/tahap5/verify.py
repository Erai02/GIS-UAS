"""Jalankan verifikasi SQL read-only Tahap 5 via psql dan periksa manifest artefak utama."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
from tahap3 import READ_ONLY, config, native  # noqa: E402
from pg_env import resolve_pg_bin  # noqa: E402


def verify_all() -> dict:
    cfg = config()
    # 1. Execute read-only SQL verification script via psql with ON_ERROR_STOP=1
    native(
        'psql',
        ['-X', '-w', '-v', 'ON_ERROR_STOP=1', '-d', cfg['PGDATABASE'], '-f', ROOT / 'database/verify_tahap5.sql'],
        dict(cfg, PGOPTIONS=READ_ONLY),
        resolve_pg_bin(root=ROOT),
        stdout=subprocess.DEVNULL,
    )
    # 2. Verify key manifests exist
    required = [
        'data/processed/survey/ringkasan-tahap4-1.json',
        'data/processed/sentinel/preprocessing_manifest.json',
        'data/processed/indices/indices_manifest.json',
        'data/processed/glcm/w5/glcm_manifest.json',
        'data/processed/feature-stack/feature_stack_w5_manifest.json',
        'data/processed/training/dataset_split_manifest.json',
        'models/random-forest/rf_metadata.json',
        'models/svm/svm_metadata.json',
        'data/processed/landcover/candidate_model_manifest.json',
        'data/processed/landcover/tahap10_eval_prep_manifest.json',
        'data/processed/landcover/qa-qgis-tahap5.json',
    ]
    missing = [p for p in required if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError(f'Manifest Tahap 5 hilang: {missing}')
    print('Verifikasi SQL read-only & manifest Tahap 5: LULUS SEMUA.')
    return {'sql_verify': 'PASS', 'manifests_checked': len(required)}


if __name__ == '__main__':
    verify_all()
