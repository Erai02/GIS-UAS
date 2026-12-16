"""CLI Reproduksibilitas Machine Learning Tutupan Lahan (Tahap 16.2 — RUN_TRAINING.bat).

Prinsip keamanan metodologis:
- Mode default menggunakan model baseline terlatih (`models/random-forest/rf_model.joblib`
  dan `models/svm/svm_pipeline.joblib`) tanpa melatih ulang.
- Mode pelatihan ulang (RF / SVM / keduanya) dan prediksi raster eksperimen SELALU menulis ke
  direktori terisolasi (`models/retrained/<run_id>/` dan `data/processed/landcover_experiments/<run_id>/`),
  TIDAK pernah menimpa model baseline penelitian kelompok atau statistik artikel/WebGIS.
- Menyediakan perintah `restore-baseline` untuk mengembalikan konfigurasi aktif ke baseline.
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

import joblib
import numpy as np
import pandas as pd
import rasterio
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'database'))

from glcm import DEFAULT_WINDOW, run_glcm  # noqa: E402
from feature_stack import build_feature_stack  # noqa: E402
from predict import compute_area_stats, predict_in_batches  # noqa: E402
from preprocessing import NODATA_F32, run_preprocessing, sha256_file, write_geotiff  # noqa: E402
from random_forest import CLASSES, cv_evaluate_rf, evaluate_predictions  # noqa: E402
from spectral_indices import run_spectral_indices  # noqa: E402
from svm import cv_evaluate_svm  # noqa: E402
from training_samples import CLASS_NAMES, SEED, build_training_samples  # noqa: E402
from verify_portability import check_datasets, check_models  # noqa: E402

TRAINING_DIR = ROOT / 'data/processed/training'
STACK_DIR = ROOT / 'data/processed/feature-stack'
BASELINE_RF_DIR = ROOT / 'models/random-forest'
BASELINE_SVM_DIR = ROOT / 'models/svm'
RETRAINED_ROOT = ROOT / 'models/retrained'
EXP_LC_ROOT = ROOT / 'data/processed/landcover_experiments'
ACTIVE_CFG_PATH = ROOT / 'models/active_model_config.json'


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _default_active_config() -> dict[str, Any]:
    return {
        'mode': 'baseline_pretrained',
        'active_model': 'svm',
        'model_path': 'models/svm/svm_pipeline.joblib',
        'metadata_path': 'models/svm/svm_metadata.json',
        'webgis_and_article_baseline': 'models/svm/svm_pipeline.joblib (tahap5-svm-v1, tidak pernah diubah oleh retrain eksperimen)',
        'updated_utc': datetime.now(timezone.utc).isoformat(),
    }


def _save_active_config(cfg: dict[str, Any]) -> None:
    ACTIVE_CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    ACTIVE_CFG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding='utf-8')


def cmd_check_dataset() -> dict[str, Any]:
    ds = check_datasets(ROOT)
    csv_path = TRAINING_DIR / 'training_samples.csv'
    split_path = TRAINING_DIR / 'dataset_split_manifest.json'
    summary: dict[str, Any] = {'files_check': ds}
    if csv_path.is_file() and split_path.is_file():
        df = pd.read_csv(csv_path, encoding='utf-8-sig')
        sm = json.loads(split_path.read_text(encoding='utf-8'))
        summary['training_samples'] = {
            'path': csv_path.relative_to(ROOT).as_posix(),
            'sha256': sha256_file(csv_path),
            'n_rows': len(df),
            'n_features': len(sm.get('feature_names', [])),
            'feature_names': sm.get('feature_names', []),
            'class_counts': {str(k): int(v) for k, v in df['class_code'].value_counts().sort_index().items()},
            'cv_folds': sorted(int(x) for x in df['cv_fold'].unique()),
            'random_seed': sm.get('random_seed', SEED),
            'min_exclusion_dist_from_survey_m': sm.get('min_distance_to_survey_m'),
        }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if not ds['ok']:
        sys.exit(1)
    return summary


def cmd_check_model(which: str) -> dict[str, Any]:
    res = check_models(ROOT)
    key = 'random_forest' if which == 'rf' else 'svm'
    out = {
        'model': key,
        'runtime_versions': res['runtime_versions'],
        'training_csv_sha256': res['training_csv_sha256'],
        'details': res['models'][key],
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not res['models'][key].get('ok'):
        sys.exit(1)
    return out


def cmd_use_pretrained(which: str) -> dict[str, Any]:
    chk = cmd_check_model(which)
    if which == 'rf':
        cfg = _default_active_config()
        cfg.update({
            'active_model': 'random_forest',
            'model_path': 'models/random-forest/rf_model.joblib',
            'metadata_path': 'models/random-forest/rf_metadata.json',
        })
    else:
        cfg = _default_active_config()
    _save_active_config(cfg)
    print(f'\n[OK] Mode aktif diset ke model terlatih baseline: {cfg["model_path"]} (tanpa pelatihan ulang).')
    return {'active_config': cfg, 'verification': chk}


def cmd_restore_baseline() -> dict[str, Any]:
    cfg = _default_active_config()
    _save_active_config(cfg)
    chk = check_models(ROOT)
    out = {'restored_config': cfg, 'baseline_models_intact': chk['ok']}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not chk['ok']:
        sys.exit(1)
    return out


def _retrain_rf_isolated(run_dir: Path, quick: bool = False) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    csv_path = TRAINING_DIR / 'training_samples.csv'
    split_manifest = json.loads((TRAINING_DIR / 'dataset_split_manifest.json').read_text(encoding='utf-8'))
    feature_names: list[str] = split_manifest['feature_names']
    spectral_names = [f for f in feature_names if not f.startswith('GLCM_')]

    t0 = time.perf_counter()
    df = pd.read_csv(csv_path, encoding='utf-8-sig')
    X = df[feature_names].to_numpy(dtype=np.float32)
    X_spec = df[spectral_names].to_numpy(dtype=np.float32)
    y = df['class_code'].to_numpy(dtype=np.int32)
    folds = df['cv_fold'].to_numpy(dtype=np.int32)

    if quick:
        base_meta = json.loads((BASELINE_RF_DIR / 'rf_metadata.json').read_text(encoding='utf-8'))
        grid = [base_meta['best_params']]
    else:
        grid = [
            {'n_estimators': n, 'max_depth': d, 'min_samples_leaf': m, 'class_weight': cw}
            for n in (200, 400)
            for d in (None, 16)
            for m in (1, 2)
            for cw in ('balanced_subsample', None)
        ]

    best_score, best_params, best_metrics = -1.0, {}, {}
    for params in grid:
        _, metrics = cv_evaluate_rf(X, y, folds, params)
        score = metrics['macro_f1']
        if score > best_score or (score == best_score and metrics['cohen_kappa'] > best_metrics.get('cohen_kappa', -1)):
            best_score, best_params, best_metrics = score, params, metrics

    _, spec_metrics = cv_evaluate_rf(X_spec, y, folds, best_params)
    clf = RandomForestClassifier(random_state=SEED, n_jobs=-1, **best_params)
    clf.fit(X, y)

    model_path = run_dir / 'rf_model.joblib'
    joblib.dump(clf, model_path, compress=3)
    elapsed = round(time.perf_counter() - t0, 2)

    meta = {
        'model_name': 'RandomForestClassifier (Retrained Isolated Experiment)',
        'isolated_experiment': True,
        'baseline_untouched': True,
        'quick_mode': quick,
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': elapsed,
        'model_path': model_path.relative_to(ROOT).as_posix() if model_path.is_relative_to(ROOT) else str(model_path),
        'model_sha256': sha256_file(model_path),
        'training_csv_sha256': sha256_file(csv_path),
        'random_seed': SEED,
        'library_versions': {'scikit_learn': sklearn.__version__, 'numpy': np.__version__, 'joblib': joblib.__version__},
        'feature_names': feature_names,
        'class_order': CLASSES,
        'best_params': best_params,
        'dev_cv_metrics_spectral_plus_glcm': best_metrics,
        'dev_cv_metrics_spectral_only': spec_metrics,
    }
    (run_dir / 'rf_metadata.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    return meta


def _retrain_svm_isolated(run_dir: Path, quick: bool = False) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    csv_path = TRAINING_DIR / 'training_samples.csv'
    split_manifest = json.loads((TRAINING_DIR / 'dataset_split_manifest.json').read_text(encoding='utf-8'))
    feature_names: list[str] = split_manifest['feature_names']
    spectral_names = [f for f in feature_names if not f.startswith('GLCM_')]

    t0 = time.perf_counter()
    df = pd.read_csv(csv_path, encoding='utf-8-sig')
    X = df[feature_names].to_numpy(dtype=np.float32)
    X_spec = df[spectral_names].to_numpy(dtype=np.float32)
    y = df['class_code'].to_numpy(dtype=np.int32)
    folds = df['cv_fold'].to_numpy(dtype=np.int32)

    if quick:
        base_meta = json.loads((BASELINE_SVM_DIR / 'svm_metadata.json').read_text(encoding='utf-8'))
        grid = [base_meta['best_params']]
    else:
        grid = [
            {'C': c, 'gamma': g, 'class_weight': cw}
            for c in (0.5, 2.0, 10.0, 50.0)
            for g in ('scale', 0.02, 0.05, 0.1)
            for cw in ('balanced', None)
        ]

    best_score, best_params, best_metrics = -1.0, {}, {}
    for params in grid:
        _, metrics = cv_evaluate_svm(X, y, folds, params)
        score = metrics['macro_f1']
        if score > best_score or (score == best_score and metrics['cohen_kappa'] > best_metrics.get('cohen_kappa', -1)):
            best_score, best_params, best_metrics = score, params, metrics

    _, spec_metrics = cv_evaluate_svm(X_spec, y, folds, best_params)
    pipe = Pipeline([
        ('scaler', StandardScaler()),
        ('svm', SVC(kernel='rbf', probability=True, random_state=SEED, **best_params)),
    ])
    pipe.fit(X, y)

    model_path = run_dir / 'svm_pipeline.joblib'
    joblib.dump(pipe, model_path, compress=3)
    elapsed = round(time.perf_counter() - t0, 2)

    meta = {
        'model_name': 'SVC RBF Pipeline (Retrained Isolated Experiment)',
        'isolated_experiment': True,
        'baseline_untouched': True,
        'quick_mode': quick,
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': elapsed,
        'model_path': model_path.relative_to(ROOT).as_posix() if model_path.is_relative_to(ROOT) else str(model_path),
        'model_sha256': sha256_file(model_path),
        'training_csv_sha256': sha256_file(csv_path),
        'random_seed': SEED,
        'library_versions': {'scikit_learn': sklearn.__version__, 'numpy': np.__version__, 'joblib': joblib.__version__},
        'feature_names': feature_names,
        'class_order': CLASSES,
        'best_params': best_params,
        'dev_cv_metrics_spectral_plus_glcm': best_metrics,
        'dev_cv_metrics_spectral_only': spec_metrics,
    }
    (run_dir / 'svm_metadata.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    return meta


def cmd_retrain(which: str, quick: bool = False) -> dict[str, Any]:
    run_id = f'{which}_{_utc_stamp()}'
    run_dir = RETRAINED_ROOT / run_id
    out: dict[str, Any] = {'run_id': run_id, 'output_dir': run_dir.relative_to(ROOT).as_posix(), 'baseline_untouched': True}
    if which in ('rf', 'both'):
        out['random_forest'] = _retrain_rf_isolated(run_dir / 'random-forest', quick=quick)
    if which in ('svm', 'both'):
        out['svm'] = _retrain_svm_isolated(run_dir / 'svm', quick=quick)
    (run_dir / 'retrain_summary.json').write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def cmd_predict_raster(model_choice: str = 'svm', source: str = 'baseline') -> dict[str, Any]:
    """Prediksi raster tutupan lahan ke folder eksperimen terisolasi (baseline tidak pernah ditimpa)."""
    stack_path = STACK_DIR / f'feature_stack_w{DEFAULT_WINDOW}_10m.tif'
    mask_path = STACK_DIR / f'feature_stack_w{DEFAULT_WINDOW}_valid_mask.tif'
    klojen_mask_path = ROOT / 'data/processed/sentinel/klojen_mask_10m.tif'

    if source == 'baseline':
        rf_p = BASELINE_RF_DIR / 'rf_model.joblib'
        svm_p = BASELINE_SVM_DIR / 'svm_pipeline.joblib'
    else:
        runs = sorted(RETRAINED_ROOT.glob('*'), key=lambda p: p.stat().st_mtime, reverse=True) if RETRAINED_ROOT.is_dir() else []
        rf_p = next((r / 'random-forest/rf_model.joblib' for r in runs if (r / 'random-forest/rf_model.joblib').is_file()), BASELINE_RF_DIR / 'rf_model.joblib')
        svm_p = next((r / 'svm/svm_pipeline.joblib' for r in runs if (r / 'svm/svm_pipeline.joblib').is_file()), BASELINE_SVM_DIR / 'svm_pipeline.joblib')

    out_dir = EXP_LC_ROOT / f'predict_{source}_{model_choice}_{_utc_stamp()}'
    out_dir.mkdir(parents=True, exist_ok=True)

    with rasterio.open(stack_path) as src:
        stack = src.read().astype(np.float32)
        profile = src.profile.copy()
    with rasterio.open(mask_path) as msrc:
        valid_mask = msrc.read(1) == 1
    with rasterio.open(klojen_mask_path) as ksrc:
        klojen_mask = ksrc.read(1) == 1

    h, w = valid_mask.shape
    X_valid = np.moveaxis(stack, 0, -1)[valid_mask]

    targets: list[tuple[str, Path]] = []
    if model_choice in ('rf', 'both'):
        targets.append(('rf', rf_p))
    if model_choice in ('svm', 'both'):
        targets.append(('svm', svm_p))

    summary: dict[str, Any] = {
        'output_dir': out_dir.relative_to(ROOT).as_posix(),
        'source': source,
        'baseline_landcover_untouched': True,
        'predictions': {},
    }
    for name, mpath in targets:
        t0 = time.perf_counter()
        model = joblib.load(mpath)
        preds_v, confs_v = predict_in_batches(model, X_valid)
        pred_2d = np.zeros((h, w), dtype=np.uint8)
        conf_2d = np.full((h, w), NODATA_F32, dtype=np.float32)
        pred_2d[valid_mask] = preds_v
        conf_2d[valid_mask] = confs_v

        p_tif = out_dir / f'landcover-{name}.tif'
        c_tif = out_dir / f'confidence-{name}.tif'
        write_geotiff(p_tif, pred_2d[np.newaxis, ...], profile['transform'], profile['crs'], nodata=0, dtype='uint8', descriptions=[f'pred_{name}'])
        write_geotiff(c_tif, conf_2d[np.newaxis, ...], profile['transform'], profile['crs'], nodata=NODATA_F32, dtype='float32', descriptions=[f'conf_{name}'])
        stats = compute_area_stats(pred_2d, klojen_mask)
        summary['predictions'][name] = {
            'model_used': mpath.relative_to(ROOT).as_posix(),
            'raster_path': p_tif.relative_to(ROOT).as_posix(),
            'elapsed_seconds': round(time.perf_counter() - t0, 2),
            'area_stats': stats,
        }

    (out_dir / 'prediction_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def cmd_evaluate() -> dict[str, Any]:
    eval_json = ROOT / 'data/processed/evaluation/landcover_evaluation_summary.json'
    rf_meta = json.loads((BASELINE_RF_DIR / 'rf_metadata.json').read_text(encoding='utf-8'))
    svm_meta = json.loads((BASELINE_SVM_DIR / 'svm_metadata.json').read_text(encoding='utf-8'))
    out: dict[str, Any] = {
        'development_spatial_cv_5fold': {
            'random_forest': rf_meta['dev_cv_metrics_spectral_plus_glcm'],
            'svm': svm_meta['dev_cv_metrics_spectral_plus_glcm'],
        },
        'independent_field_evaluation_provisional': json.loads(eval_json.read_text(encoding='utf-8')) if eval_json.is_file() else None,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def cmd_compare() -> dict[str, Any]:
    rf_meta = json.loads((BASELINE_RF_DIR / 'rf_metadata.json').read_text(encoding='utf-8'))
    svm_meta = json.loads((BASELINE_SVM_DIR / 'svm_metadata.json').read_text(encoding='utf-8'))
    cand_mf = json.loads((ROOT / 'data/processed/landcover/candidate_model_manifest.json').read_text(encoding='utf-8'))
    eval_mf = json.loads((ROOT / 'data/processed/evaluation/landcover_evaluation_summary.json').read_text(encoding='utf-8'))
    out = {
        'selected_baseline_for_c4': cand_mf.get('selected_candidate_model'),
        'development_cv_rf': {
            'oa': rf_meta['dev_cv_metrics_spectral_plus_glcm']['overall_accuracy'],
            'kappa': rf_meta['dev_cv_metrics_spectral_plus_glcm']['cohen_kappa'],
            'macro_f1': rf_meta['dev_cv_metrics_spectral_plus_glcm']['macro_f1'],
            'glcm_delta': rf_meta.get('glcm_delta'),
        },
        'development_cv_svm': {
            'oa': svm_meta['dev_cv_metrics_spectral_plus_glcm']['overall_accuracy'],
            'kappa': svm_meta['dev_cv_metrics_spectral_plus_glcm']['cohen_kappa'],
            'macro_f1': svm_meta['dev_cv_metrics_spectral_plus_glcm']['macro_f1'],
        },
        'raster_agreement_pct': cand_mf.get('rf_vs_svm_agreement_pct'),
        'field_tier1_n15': {
            'rf_oa': eval_mf['tier1_strict_gps_le10m']['random_forest']['overall_accuracy'],
            'svm_oa': eval_mf['tier1_strict_gps_le10m']['svm']['overall_accuracy'],
            'mcnemar_exact_p': eval_mf['tier1_strict_gps_le10m']['mcnemar_rf_vs_svm']['exact_binomial_p'],
        },
        'field_tier2_n19': {
            'rf_oa': eval_mf['tier2_inclusive_gps_le20m']['random_forest']['overall_accuracy'],
            'rf_kappa': eval_mf['tier2_inclusive_gps_le20m']['random_forest']['cohen_kappa'],
            'svm_oa': eval_mf['tier2_inclusive_gps_le20m']['svm']['overall_accuracy'],
            'svm_kappa': eval_mf['tier2_inclusive_gps_le20m']['svm']['cohen_kappa'],
            'mcnemar_exact_p': eval_mf['tier2_inclusive_gps_le20m']['mcnemar_rf_vs_svm']['exact_binomial_p'],
        },
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def cmd_rebuild_dataset(force: bool = False) -> dict[str, Any]:
    res = build_training_samples(window_size=DEFAULT_WINDOW, force=force)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res


def cmd_full_sentinel_glcm(force: bool = False) -> dict[str, Any]:
    r1 = run_preprocessing(force=force)
    r2 = run_spectral_indices(force=force)
    r3 = run_glcm(window_size=DEFAULT_WINDOW, force=force)
    r4 = build_feature_stack(window_size=DEFAULT_WINDOW, force=force)
    out = {'preprocessing': bool(r1), 'indices': bool(r2), 'glcm': bool(r3), 'feature_stack': bool(r4)}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description='CLI Machine Learning Tutupan Lahan (Tahap 16.2)')
    ap.add_argument('action', choices=[
        'check-dataset', 'check-rf', 'check-svm',
        'use-rf', 'use-svm', 'restore-baseline',
        'retrain-rf', 'retrain-svm', 'retrain-both',
        'predict-raster', 'evaluate', 'compare',
        'rebuild-dataset', 'full-sentinel-glcm',
    ])
    ap.add_argument('--quick', action='store_true', help='Gunakan hyperparameter terbaik baseline (cepat untuk uji reproduksi)')
    ap.add_argument('--model', choices=['rf', 'svm', 'both'], default='svm')
    ap.add_argument('--source', choices=['baseline', 'latest-retrained'], default='baseline')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    if args.action == 'check-dataset':
        cmd_check_dataset()
    elif args.action == 'check-rf':
        cmd_check_model('rf')
    elif args.action == 'check-svm':
        cmd_check_model('svm')
    elif args.action == 'use-rf':
        cmd_use_pretrained('rf')
    elif args.action == 'use-svm':
        cmd_use_pretrained('svm')
    elif args.action == 'restore-baseline':
        cmd_restore_baseline()
    elif args.action == 'retrain-rf':
        cmd_retrain('rf', quick=args.quick)
    elif args.action == 'retrain-svm':
        cmd_retrain('svm', quick=args.quick)
    elif args.action == 'retrain-both':
        cmd_retrain('both', quick=args.quick)
    elif args.action == 'predict-raster':
        cmd_predict_raster(model_choice=args.model, source=args.source)
    elif args.action == 'evaluate':
        cmd_evaluate()
    elif args.action == 'compare':
        cmd_compare()
    elif args.action == 'rebuild-dataset':
        cmd_rebuild_dataset(force=args.force)
    elif args.action == 'full-sentinel-glcm':
        cmd_full_sentinel_glcm(force=args.force)


if __name__ == '__main__':
    main()
