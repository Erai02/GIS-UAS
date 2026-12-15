"""Tahap 5 Classifier 2: Support Vector Machine (RBF Pipeline with fold-local StandardScaler).

Uses the exact same training samples, feature stack, and 5-fold Spatial Block StratifiedGroupKFold
as Random Forest. StandardScaler is strictly fit inside each training fold inside sklearn.pipeline.Pipeline
to prevent any scaling data leakage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from preprocessing import ROOT, sha256_file
from random_forest import CLASSES, evaluate_predictions
from training_samples import CLASS_NAMES, SEED

TRAINING_DIR = ROOT / 'data/processed/training'
MODEL_DIR = ROOT / 'models/svm'


def cv_evaluate_svm(X: np.ndarray, y: np.ndarray, folds: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    oof = np.zeros_like(y)
    for f in sorted(np.unique(folds)):
        tr = folds != f
        va = folds == f
        pipe = Pipeline([
            ('scaler', StandardScaler()),
            ('svm', SVC(kernel='rbf', probability=True, random_state=SEED, **params)),
        ])
        pipe.fit(X[tr], y[tr])
        oof[va] = pipe.predict(X[va])
    return oof, evaluate_predictions(y, oof)


def train_svm(force: bool = False) -> dict[str, Any]:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = TRAINING_DIR / 'training_samples.csv'
    split_manifest = json.loads((TRAINING_DIR / 'dataset_split_manifest.json').read_text(encoding='utf-8'))
    feature_names: list[str] = split_manifest['feature_names']
    spectral_names = [f for f in feature_names if not f.startswith('GLCM_')]

    input_sig = hashlib.sha256((sha256_file(csv_path) + json.dumps(feature_names) + f'seed={SEED}').encode('utf-8')).hexdigest()
    model_path = MODEL_DIR / 'svm_pipeline.joblib'
    meta_path = MODEL_DIR / 'svm_metadata.json'
    if not force and model_path.is_file() and meta_path.is_file():
        old = json.loads(meta_path.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig and sha256_file(model_path) == old.get('model_sha256'):
            print('SVM cache valid; melewati pelatihan ulang.')
            return old

    t0 = time.perf_counter()
    df = pd.read_csv(csv_path, encoding='utf-8-sig')
    X = df[feature_names].to_numpy(dtype=np.float32)
    X_spec = df[spectral_names].to_numpy(dtype=np.float32)
    y = df['class_code'].to_numpy(dtype=np.int32)
    folds = df['cv_fold'].to_numpy(dtype=np.int32)

    grid = [
        {'C': c, 'gamma': g, 'class_weight': cw}
        for c in (0.5, 2.0, 10.0, 50.0)
        for g in ('scale', 0.02, 0.05, 0.1)
        for cw in ('balanced', None)
    ]

    search_log = []
    best_score = -1.0
    best_params: dict[str, Any] = {}
    best_metrics: dict[str, Any] = {}

    for params in grid:
        _, metrics = cv_evaluate_svm(X, y, folds, params)
        score = metrics['macro_f1']
        search_log.append({'params': params, 'macro_f1': score, 'oa': metrics['overall_accuracy'], 'kappa': metrics['cohen_kappa']})
        if score > best_score or (score == best_score and metrics['cohen_kappa'] > best_metrics.get('cohen_kappa', -1)):
            best_score = score
            best_params = params
            best_metrics = metrics

    # GLCM Ablation Experiment (Section 32) on exact same spatial folds
    _, spectral_only_metrics = cv_evaluate_svm(X_spec, y, folds, best_params)

    # Fit final pipeline on full development dataset (scaler fit strictly inside pipeline)
    final_pipe = Pipeline([
        ('scaler', StandardScaler()),
        ('svm', SVC(kernel='rbf', probability=True, random_state=SEED, **best_params)),
    ])
    final_pipe.fit(X, y)
    joblib.dump(final_pipe, model_path, compress=3)

    elapsed = time.perf_counter() - t0
    meta = {
        'model_name': 'SVC_RBF_Pipeline',
        'version': 'tahap5-svm-v1',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(elapsed, 2),
        'input_signature': input_sig,
        'model_path': model_path.relative_to(ROOT).as_posix(),
        'model_sha256': sha256_file(model_path),
        'training_csv_sha256': sha256_file(csv_path),
        'scaler': 'StandardScaler (dipelajari terpisah pada setiap fold latih via sklearn.pipeline.Pipeline)',
        'kernel': 'rbf',
        'random_seed': SEED,
        'library_versions': {'scikit_learn': sklearn.__version__, 'numpy': np.__version__, 'joblib': joblib.__version__},
        'feature_names': feature_names,
        'class_order': CLASSES,
        'class_names': {str(k): v for k, v in CLASS_NAMES.items()},
        'best_params': best_params,
        'cv_method': '5-fold StratifiedGroupKFold (500m spatial blocks)',
        'dev_cv_metrics_spectral_plus_glcm': best_metrics,
        'dev_cv_metrics_spectral_only': spectral_only_metrics,
        'glcm_delta': {
            'delta_macro_f1': round(best_metrics['macro_f1'] - spectral_only_metrics['macro_f1'], 4),
            'delta_oa': round(best_metrics['overall_accuracy'] - spectral_only_metrics['overall_accuracy'], 4),
            'delta_kappa': round(best_metrics['cohen_kappa'] - spectral_only_metrics['cohen_kappa'], 4),
        },
        'grid_candidates_evaluated': len(search_log),
        'top5_grid_results': sorted(search_log, key=lambda r: (-r['macro_f1'], -r['kappa']))[:5],
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"SVM OK ({elapsed:.1f}s) | Spec+GLCM: OA={best_metrics['overall_accuracy']:.4f}, "
        f"Kappa={best_metrics['cohen_kappa']:.4f}, MacroF1={best_metrics['macro_f1']:.4f} | "
        f"Spec-Only: MacroF1={spectral_only_metrics['macro_f1']:.4f} (delta={meta['glcm_delta']['delta_macro_f1']:+.4f})"
    )
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 SVM training & spatial CV')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    train_svm(force=args.force)
