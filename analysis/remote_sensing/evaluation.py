"""Tahap 10 Evaluation Preparation: Point Extraction & Reusable Accuracy / McNemar Toolkit.

Sections 38–39:
- Extracts RF and SVM raster predictions at the identical set of independent field test points
  (saving test_predictions_extracted.csv with provenance, GPS quality, validation status, independence).
- Provides reusable, unit-tested confusion matrix, Overall Accuracy, Cohen's Kappa, Producer's
  Accuracy, User's Accuracy (explicitly returning None / 'tidak dapat diestimasi' when denominator=0,
  NEVER faking 0.0), and McNemar test (both continuity-corrected chi2 and exact binomial test).
- Strictly separates development CV metrics from independent field test evaluation.
- Does NOT tune or modify any model after extraction; formal Tahap 10 evaluation runs in Tahap 10.
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from scipy.stats import binomtest, chi2

from preprocessing import ROOT, sha256_file
from training_samples import CLASS_NAMES

LANDCOVER_DIR = ROOT / 'data/processed/landcover'
SURVEY_T41_DIR = ROOT / 'data/processed/survey/datasets-tahap4-1'
CLASSES = [1, 2, 3]
NAME_TO_CODE = {v.casefold(): k for k, v in CLASS_NAMES.items()}


def compute_accuracy_metrics(y_true: list[int] | np.ndarray, y_pred: list[int] | np.ndarray, labels: list[int] = CLASSES) -> dict[str, Any]:
    """Compute confusion matrix, OA, Cohen's Kappa, Producer's & User's Accuracy safely.

    If a class has 0 actual samples, producer's accuracy is None ('tidak_dapat_diestimasi').
    If a class has 0 predicted samples, user's accuracy is None ('tidak_dapat_diestimasi').
    """
    yt = np.asarray(y_true, dtype=np.int32)
    yp = np.asarray(y_pred, dtype=np.int32)
    if len(yt) != len(yp):
        raise ValueError('Panjang y_true dan y_pred tidak sama')
    n = int(len(yt))
    k = len(labels)
    idx = {c: i for i, c in enumerate(labels)}
    cm = np.zeros((k, k), dtype=np.int64)
    for t, p in zip(yt, yp):
        if int(t) in idx and int(p) in idx:
            cm[idx[int(t)], idx[int(p)]] += 1

    total = int(cm.sum())
    oa = float(np.trace(cm) / total) if total > 0 else None

    # Cohen's Kappa
    if total > 0:
        row_sums = cm.sum(axis=1)
        col_sums = cm.sum(axis=0)
        pe = float(np.sum(row_sums * col_sums)) / (total * total)
        kappa = float((oa - pe) / (1.0 - pe)) if (1.0 - pe) > 1e-12 else None
    else:
        kappa = None

    per_class: dict[str, Any] = {}
    for i, c in enumerate(labels):
        row_sum = int(cm[i, :].sum())
        col_sum = int(cm[:, i].sum())
        diag = int(cm[i, i])
        pa = (diag / row_sum) if row_sum > 0 else None
        ua = (diag / col_sum) if col_sum > 0 else None
        per_class[str(c)] = {
            'class_name': CLASS_NAMES.get(c, str(c)),
            'actual_count': row_sum,
            'predicted_count': col_sum,
            'correct_count': diag,
            'producers_accuracy': round(pa, 4) if pa is not None else None,
            'producers_accuracy_status': 'terestimasi' if pa is not None else 'tidak_dapat_diestimasi_sampel_aktual_nol',
            'users_accuracy': round(ua, 4) if ua is not None else None,
            'users_accuracy_status': 'terestimasi' if ua is not None else 'tidak_dapat_diestimasi_prediksi_nol',
        }

    return {
        'n_observations': total,
        'labels': labels,
        'confusion_matrix': cm.tolist(),
        'overall_accuracy': round(oa, 4) if oa is not None else None,
        'cohen_kappa': round(kappa, 4) if kappa is not None else None,
        'per_class': per_class,
    }


def compute_mcnemar_test(y_true: list[int] | np.ndarray, pred_a: list[int] | np.ndarray, pred_b: list[int] | np.ndarray) -> dict[str, Any]:
    """Compute McNemar paired test (correct/incorrect pairs on identical observations).

    Automatically recommends exact binomial McNemar when discordant pairs (n01 + n10) < 25.
    """
    yt = np.asarray(y_true, dtype=np.int32)
    pa = np.asarray(pred_a, dtype=np.int32)
    pb = np.asarray(pred_b, dtype=np.int32)
    if not (len(yt) == len(pa) == len(pb)):
        raise ValueError('Panjang observasi harus identik untuk kedua classifier')

    a_ok = pa == yt
    b_ok = pb == yt
    n11 = int(np.sum(a_ok & b_ok))       # both correct
    n10 = int(np.sum(a_ok & ~b_ok))      # A correct, B wrong
    n01 = int(np.sum(~a_ok & b_ok))      # A wrong, B correct
    n00 = int(np.sum(~a_ok & ~b_ok))     # both wrong
    disc = n10 + n01

    if disc == 0:
        exact_p = 1.0
        chi2_stat = 0.0
        asymp_p = 1.0
    else:
        exact_p = float(binomtest(min(n10, n01), disc, 0.5, alternative='two-sided').pvalue)
        # Edwards continuity-corrected McNemar chi-square
        chi2_stat = float(((abs(n10 - n01) - 1.0) ** 2) / disc) if abs(n10 - n01) >= 1 else 0.0
        asymp_p = float(chi2.sf(chi2_stat, df=1))

    method_rec = 'exact_binomial' if disc < 25 else 'asymptotic_chi2_continuity_corrected'
    return {
        'n_observations': int(len(yt)),
        'table_2x2': {'both_correct_n11': n11, 'only_a_correct_n10': n10, 'only_b_correct_n01': n01, 'both_wrong_n00': n00},
        'discordant_pairs': disc,
        'exact_binomial_p': round(exact_p, 6),
        'chi2_continuity_corrected': round(chi2_stat, 6),
        'asymptotic_p': round(asymp_p, 6),
        'recommended_method': method_rec,
        'recommended_p': round(exact_p if disc < 25 else asymp_p, 6),
    }


def extract_test_predictions() -> dict[str, Any]:
    """Extract locked RF and SVM raster predictions on independent field test candidate sets (Tier 1 & Tier 2)."""
    rf_tif = LANDCOVER_DIR / 'landcover-random-forest.tif'
    svm_tif = LANDCOVER_DIR / 'landcover-svm.tif'
    cand_manifest = json.loads((LANDCOVER_DIR / 'candidate_model_manifest.json').read_text(encoding='utf-8'))
    split_manifest = json.loads((ROOT / 'data/processed/training/dataset_split_manifest.json').read_text(encoding='utf-8'))

    tier2_csv = SURVEY_T41_DIR / 'dataset-F-kandidat-evaluasi-citra-tier2.csv'
    if not tier2_csv.is_file():
        raise FileNotFoundError(f'Dataset uji citra belum tersedia: {tier2_csv}')

    with tier2_csv.open(encoding='utf-8-sig', newline='') as f:
        test_rows = list(csv.DictReader(f))

    coords = [(float(r['x_utm']), float(r['y_utm'])) for r in test_rows]
    with rasterio.open(rf_tif) as rds:
        rf_vals = [int(v[0]) for v in rds.sample(coords)]
    with rasterio.open(svm_tif) as sds:
        svm_vals = [int(v[0]) for v in sds.sample(coords)]

    extracted = []
    for r, rfv, svmv in zip(test_rows, rf_vals, svm_vals):
        actual_code = NAME_TO_CODE.get(r['tutupan'].strip().casefold(), 0)
        extracted.append({
            'uuid': r['uuid'],
            'kode': r['kode'],
            'surveyor': r['surveyor'],
            'label_aktual_teks': r['tutupan'],
            'label_aktual_kode': actual_code,
            'prediksi_rf_kode': rfv,
            'prediksi_rf_teks': CLASS_NAMES.get(rfv, 'NoData'),
            'prediksi_svm_kode': svmv,
            'prediksi_svm_teks': CLASS_NAMES.get(svmv, 'NoData'),
            'akurasi_gps_m': round(float(r['akurasi']), 2),
            'kualitas_gps': r['kualitas_gps'],
            'status_validasi_label': 'label_asli_survei_menunggu_konfirmasi_foto_manusia',
            'status_independensi': f"independen_buffer_eksklusi_min_{split_manifest['spatial_leakage_audit']['min_distance_to_any_survey_point_m']:.1f}m",
            'status_kelayakan': r['status_uji_citra'],
            'tier1_gps_le10m': r['layak_uji_citra_tier1'],
            'referensi_bukti': r['foto'],
        })

    out_csv = LANDCOVER_DIR / 'test_predictions_extracted.csv'
    with out_csv.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(extracted[0].keys()))
        w.writeheader()
        w.writerows(extracted)

    # Lock manifest for Tahap 10 (without publishing final Tahap 10 conclusions here)
    lock_manifest = {
        'stage': 'tahap10_evaluation_prep_locked',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'siap_untuk_tahap10_evaluasi_final_belum_dijalankan',
        'note': 'Versi model dan manifest sampel uji dikunci sebelum evaluasi final Tahap 10; model tidak diperbaiki berdasarkan hasil titik uji.',
        'locked_models': {
            'rf_raster_sha256': cand_manifest['rasters']['random_forest']['sha256'],
            'svm_raster_sha256': cand_manifest['rasters']['svm']['sha256'],
            'candidate_model': cand_manifest['candidate_model']['version'],
        },
        'training_split_sha256': split_manifest['csv_sha256'],
        'extracted_csv': out_csv.relative_to(ROOT).as_posix(),
        'extracted_csv_sha256': sha256_file(out_csv),
        'n_tier1_gps_le10m': sum(str(r['tier1_gps_le10m']).lower() == 'true' for r in extracted),
        'n_tier2_homogen_le20m': len(extracted),
        'missing_actual_classes_in_test': [c for c in CLASSES if not any(r['label_aktual_kode'] == c for r in extracted)],
        'all_predictions_valid_nonzero': all(r['prediksi_rf_kode'] > 0 and r['prediksi_svm_kode'] > 0 for r in extracted),
    }
    lock_path = LANDCOVER_DIR / 'tahap10_eval_prep_manifest.json'
    lock_path.write_text(json.dumps(lock_manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"Tahap 10 prep OK: extracted {len(extracted)} titik uji (Tier1={lock_manifest['n_tier1_gps_le10m']}, "
        f"Tier2={lock_manifest['n_tier2_homogen_le20m']}), missing_classes={lock_manifest['missing_actual_classes_in_test']}, "
        f"all_nonzero={lock_manifest['all_predictions_valid_nonzero']}"
    )
    return lock_manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 10 evaluation prep & point prediction extraction')
    ap.parse_args()
    extract_test_predictions()
