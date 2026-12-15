"""Tahap 5 Classifier 1: Random Forest with Spatial Block CV & GLCM Ablation Experiment.

Uses identical 5-fold Spatial Block StratifiedGroupKFold as SVM for a fair comparison.
Never touches independent field survey test points for training, tuning, or model selection.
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
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix, f1_score, precision_recall_fscore_support

from preprocessing import ROOT, sha256_file
from training_samples import CLASS_NAMES, SEED

TRAINING_DIR = ROOT / 'data/processed/training'
MODEL_DIR = ROOT / 'models/random-forest'
CLASSES = [1, 2, 3]


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    cm = confusion_matrix(y_true, y_pred, labels=CLASSES)
    oa = float(accuracy_score(y_true, y_pred))
    kappa = float(cohen_kappa_score(y_true, y_pred, labels=CLASSES))
    f1_mac = float(f1_score(y_true, y_pred, labels=CLASSES, average='macro', zero_division=0))
    f1_w = float(f1_score(y_true, y_pred, labels=CLASSES, average='weighted', zero_division=0))
    prec, rec, f1_cls, sup = precision_recall_fscore_support(y_true, y_pred, labels=CLASSES, zero_division=0)
    per_class = {
        str(c): {
            'name': CLASS_NAMES[c],
            'support': int(sup[i]),
            'precision_users_acc': round(float(prec[i]), 4),
            'recall_producers_acc': round(float(rec[i]), 4),
            'f1': round(float(f1_cls[i]), 4),
        }
        for i, c in enumerate(CLASSES)
    }
    return {
        'overall_accuracy': round(oa, 4),
        'cohen_kappa': round(kappa, 4),
        'macro_f1': round(f1_mac, 4),
        'weighted_f1': round(f1_w, 4),
        'confusion_matrix_labels': CLASSES,
        'confusion_matrix': cm.tolist(),
        'per_class': per_class,
    }


def cv_evaluate_rf(X: np.ndarray, y: np.ndarray, folds: np.ndarray, params: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    oof = np.zeros_like(y)
    for f in sorted(np.unique(folds)):
        tr = folds != f
        va = folds == f
        clf = RandomForestClassifier(random_state=SEED, n_jobs=-1, **params)
        clf.fit(X[tr], y[tr])
        oof[va] = clf.predict(X[va])
    return oof, evaluate_predictions(y, oof)


def train_random_forest(force: bool = False) -> dict[str, Any]:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = TRAINING_DIR / 'training_samples.csv'
    split_manifest = json.loads((TRAINING_DIR / 'dataset_split_manifest.json').read_text(encoding='utf-8'))
    feature_names: list[str] = split_manifest['feature_names']
    spectral_names = [f for f in feature_names if not f.startswith('GLCM_')]

    input_sig = hashlib.sha256((sha256_file(csv_path) + json.dumps(feature_names) + f'seed={SEED}').encode('utf-8')).hexdigest()
    model_path = MODEL_DIR / 'rf_model.joblib'
    meta_path = MODEL_DIR / 'rf_metadata.json'
    if not force and model_path.is_file() and meta_path.is_file():
        old = json.loads(meta_path.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig and sha256_file(model_path) == old.get('model_sha256'):
            print('Random Forest cache valid; melewati pelatihan ulang.')
            return old

    t0 = time.perf_counter()
    df = pd.read_csv(csv_path, encoding='utf-8-sig')
    X = df[feature_names].to_numpy(dtype=np.float32)
    X_spec = df[spectral_names].to_numpy(dtype=np.float32)
    y = df['class_code'].to_numpy(dtype=np.int32)
    folds = df['cv_fold'].to_numpy(dtype=np.int32)

    grid = [
        {'n_estimators': n_est, 'max_depth': md, 'min_samples_leaf': msl, 'max_features': mf, 'class_weight': cw}
        for n_est in (200, 400)
        for md in (12, 20, None)
        for msl in (1, 3)
        for mf in ('sqrt', 0.5)
        for cw in ('balanced', 'balanced_subsample')
    ]

    search_log = []
    best_score = -1.0
    best_params: dict[str, Any] = {}
    best_metrics: dict[str, Any] = {}
    best_oof = None

    for params in grid:
        oof, metrics = cv_evaluate_rf(X, y, folds, params)
        score = metrics['macro_f1']
        search_log.append({'params': params, 'macro_f1': score, 'oa': metrics['overall_accuracy'], 'kappa': metrics['cohen_kappa']})
        if score > best_score or (score == best_score and metrics['cohen_kappa'] > best_metrics.get('cohen_kappa', -1)):
            best_score = score
            best_params = params
            best_metrics = metrics
            best_oof = oof

    # GLCM Ablation Experiment (Section 32): exact same folds & best hyperparams on spectral-only features
    _, spectral_only_metrics = cv_evaluate_rf(X_spec, y, folds, best_params)

    # Fit final model on full development dataset
    final_rf = RandomForestClassifier(random_state=SEED, n_jobs=-1, **best_params)
    final_rf.fit(X, y)
    joblib.dump(final_rf, model_path, compress=3)

    importances = [
        {'feature': f, 'importance': round(float(imp), 6)}
        for f, imp in sorted(zip(feature_names, final_rf.feature_importances_), key=lambda kv: -kv[1])
    ]

    elapsed = time.perf_counter() - t0
    meta = {
        'model_name': 'RandomForestClassifier',
        'version': 'tahap5-rf-v1',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(elapsed, 2),
        'input_signature': input_sig,
        'model_path': model_path.relative_to(ROOT).as_posix(),
        'model_sha256': sha256_file(model_path),
        'training_csv_sha256': sha256_file(csv_path),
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
        'feature_importances': importances,
        'grid_candidates_evaluated': len(search_log),
        'top5_grid_results': sorted(search_log, key=lambda r: (-r['macro_f1'], -r['kappa']))[:5],
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"Random Forest OK ({elapsed:.1f}s) | Spec+GLCM: OA={best_metrics['overall_accuracy']:.4f}, "
        f"Kappa={best_metrics['cohen_kappa']:.4f}, MacroF1={best_metrics['macro_f1']:.4f} | "
        f"Spec-Only: MacroF1={spectral_only_metrics['macro_f1']:.4f} (delta={meta['glcm_delta']['delta_macro_f1']:+.4f})"
    )
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 Random Forest training & spatial CV')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    train_random_forest(force=args.force)
