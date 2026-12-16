"""Pemeriksaan Portabilitas, Kelengkapan Dataset, Model ML, dan Versi Manifest (Tahap 16.2)."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))
from pg_env import find_qgis_python, resolve_pg_bin  # noqa: E402

REQUIRED_DATASETS = [
    'data/processed/training/training_samples.csv',
    'data/processed/training/training_samples.gpkg',
    'data/processed/training/dataset_split_manifest.json',
    'data/processed/training/esa_worldcover_2021_klojen_10m_utm49s.tif',
    'data/raw/landcover/esa-worldcover-2021/ESA_WorldCover_2021_klojen_window_4326.tif',
    'data/processed/sentinel/B02_reflectance_10m.tif',
    'data/processed/sentinel/B03_reflectance_10m.tif',
    'data/processed/sentinel/B04_reflectance_10m.tif',
    'data/processed/sentinel/B08_reflectance_10m.tif',
    'data/processed/sentinel/B11_reflectance_10m.tif',
    'data/processed/sentinel/B12_reflectance_10m.tif',
    'data/processed/sentinel/scl_10m.tif',
    'data/processed/sentinel/valid_analysis_mask_10m.tif',
    'data/processed/sentinel/preprocessing_manifest.json',
    'data/processed/indices/ndvi_10m.tif',
    'data/processed/indices/ndbi_10m.tif',
    'data/processed/indices/ndwi_10m.tif',
    'data/processed/glcm/w5/glcm_manifest.json',
    'data/processed/feature-stack/feature_stack_w5_10m.tif',
    'data/processed/feature-stack/feature_stack_w5_manifest.json',
    'data/processed/feature-stack/feature_stack_w5_valid_mask.tif',
    'data/processed/landcover/landcover-kandidat-c4.tif',
    'data/processed/boundary-klojen.gpkg',
    'data/processed/boundary-kota-malang.gpkg',
    'data/processed/osm-klojen.gpkg',
    'data/processed/penduduk-klojen-2025.gpkg',
    'data/processed/wp/ahp/wp-ahp-V.tif',
    'data/processed/wp/ahp/wp-ahp-class.tif',
    'data/processed/wp/sensitivity/wp-sensitivity-change-frequency.tif',
    'data/processed/spatial_stats/lisa-cluster-fdr.tif',
    'data/processed/survey/datasets-tahap4-1/dataset-E-kandidat-evaluasi-wp.csv',
    'data/processed/survey/datasets-tahap4-1/dataset-F-kandidat-evaluasi-citra-tier2.csv',
    'data/raw/survey/photos/survei-kobotoolbox.csv',
    'maps/klojen-peta-final.qgz',
]

REQUIRED_MODELS = [
    ('random_forest', 'models/random-forest/rf_model.joblib', 'models/random-forest/rf_metadata.json'),
    ('svm', 'models/svm/svm_pipeline.joblib', 'models/svm/svm_metadata.json'),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_datasets(root: Path = ROOT) -> dict[str, Any]:
    missing = [rel for rel in REQUIRED_DATASETS if not (root / rel).is_file()]
    glcm_tifs = sorted((root / 'data/processed/glcm/w5').glob('*.tif')) if (root / 'data/processed/glcm/w5').is_dir() else []
    if len(glcm_tifs) < 7:
        missing.append(f'data/processed/glcm/w5/*.tif (ditemukan {len(glcm_tifs)}, wajib 7)')
    return {
        'ok': len(missing) == 0,
        'checked_count': len(REQUIRED_DATASETS) + 7,
        'glcm_tifs': len(glcm_tifs),
        'missing': missing,
    }


def check_models(root: Path = ROOT) -> dict[str, Any]:
    import joblib
    import numpy as np
    import pandas as pd
    import sklearn

    train_csv = root / 'data/processed/training/training_samples.csv'
    train_sha = sha256_file(train_csv) if train_csv.is_file() else None
    df = pd.read_csv(train_csv) if train_csv.is_file() else None

    results: dict[str, Any] = {
        'ok': True,
        'runtime_versions': {
            'python': sys.version.split()[0],
            'scikit_learn': sklearn.__version__,
            'numpy': np.__version__,
            'joblib': joblib.__version__,
        },
        'training_csv_sha256': train_sha,
        'models': {},
    }

    for key, mrel, metarel in REQUIRED_MODELS:
        mp = root / mrel
        metap = root / metarel
        entry: dict[str, Any] = {'model_exists': mp.is_file(), 'metadata_exists': metap.is_file()}
        if not mp.is_file() or not metap.is_file():
            entry['ok'] = False
            results['ok'] = False
            results['models'][key] = entry
            continue
        meta = json.loads(metap.read_text(encoding='utf-8'))
        actual_sha = sha256_file(mp)
        sha_ok = actual_sha == meta.get('model_sha256')
        train_ok = (train_sha == meta.get('training_csv_sha256')) if train_sha else False
        model = joblib.load(mp)
        feats = meta.get('feature_names', [])
        classes = [int(c) for c in getattr(model, 'classes_', [])]
        pred_sample = None
        pred_ok = False
        if df is not None and len(feats) == 16:
            X = df[feats].iloc[:5].to_numpy(dtype=np.float32)
            pred_sample = [int(v) for v in model.predict(X)]
            pred_ok = all(v in (1, 2, 3) for v in pred_sample)
        ver_match = (meta.get('library_versions', {}).get('scikit_learn') == sklearn.__version__)
        ok = bool(sha_ok and train_ok and len(feats) == 16 and classes == [1, 2, 3] and pred_ok)
        entry.update({
            'ok': ok,
            'sha256_match': sha_ok,
            'training_csv_sha256_match': train_ok,
            'n_features': len(feats),
            'classes': classes,
            'sklearn_exact_match': ver_match,
            'sample_predictions_5': pred_sample,
        })
        if not ok:
            results['ok'] = False
        results['models'][key] = entry
    return results


def check_qgz_portability(root: Path = ROOT) -> dict[str, Any]:
    issues: list[str] = []
    checked = 0
    for qgz in sorted((root / 'maps').glob('*.qgz')):
        checked += 1
        with zipfile.ZipFile(qgz) as zf:
            for name in zf.namelist():
                if name.endswith('.qgs'):
                    xml = zf.read(name).decode('utf-8', errors='ignore')
                    if 'D:/Project/GIS' in xml or 'D:\\Project\\GIS' in xml:
                        issues.append(f'{qgz.name} masih memuat path absolut D:\\Project\\GIS')
    return {'ok': len(issues) == 0, 'qgz_checked': checked, 'issues': issues}


def check_manifest_drift(root: Path = ROOT) -> dict[str, Any]:
    """Deteksi ketidakcocokan versi/SHA-256 dataset & model terhadap portable_package_manifest.json."""
    mf_path = root / 'portable_package_manifest.json'
    if not mf_path.is_file():
        return {'status': 'no_manifest', 'checked': 0, 'mismatches': [], 'missing_required': []}
    mf = json.loads(mf_path.read_text(encoding='utf-8'))
    mismatches: list[str] = []
    missing_req: list[str] = []
    checked = 0
    for item in mf.get('critical_artifacts', []):
        rel = item['path']
        p = root / rel
        if not p.is_file():
            if item.get('required', True):
                missing_req.append(rel)
            continue
        checked += 1
        if sha256_file(p) != item['sha256']:
            mismatches.append(rel)
    return {
        'status': 'ok' if (not mismatches and not missing_req) else 'drift_detected',
        'package_version': mf.get('package_version'),
        'checked': checked,
        'missing_required': missing_req,
        'mismatches': mismatches,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description='Verifikasi Portabilitas Dataset, Model ML, QGIS, dan Manifest')
    ap.add_argument('--datasets-only', action='store_true')
    ap.add_argument('--models-only', action='store_true')
    args = ap.parse_args()

    out: dict[str, Any] = {
        'workspace': str(ROOT),
        'pg_bin': str(resolve_pg_bin(root=ROOT) or 'NOT_FOUND'),
        'qgis_python': str(find_qgis_python(root=ROOT) or 'NOT_FOUND'),
    }
    ok = True
    if args.datasets_only:
        out['datasets'] = check_datasets(ROOT)
        ok = out['datasets']['ok']
    elif args.models_only:
        out['models'] = check_models(ROOT)
        ok = out['models']['ok']
    else:
        out['datasets'] = check_datasets(ROOT)
        out['models'] = check_models(ROOT)
        out['qgis_projects'] = check_qgz_portability(ROOT)
        out['manifest_drift'] = check_manifest_drift(ROOT)
        ok = out['datasets']['ok'] and out['models']['ok'] and out['qgis_projects']['ok'] and (out['manifest_drift']['status'] in ('ok', 'no_manifest'))
    out['overall_ok'] = ok
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not ok:
        sys.exit(1)


if __name__ == '__main__':
    main()
