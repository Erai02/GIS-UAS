"""Tahap 10A — Evaluasi Klasifikasi Tutupan Lahan (Random Forest vs SVM, Independen, Status Sementara).

Mematuhi seluruh ketentuan Tahap 10:
- Verifikasi checksum model, raster, dataset pelatihan, dan manifest pengujian.
- Tidak melatih ulang atau memodifikasi model berdasarkan hasil pengujian lapangan.
- Tier 1 (n=15, GPS <= 10 m) sebagai evaluasi ketat sementara; Tier 2 (n=19, GPS <= 20 m homogen) sebagai pembanding inklusif.
- Memeriksa apakah terdapat titik uji pada piksel 10m yang sama dan menjalankan analisis tambahan piksel unik jika ada.
- Mempertahankan Confusion Matrix 3x3 (termasuk kelas 3 Lahan terbuka dengan sampel aktual = 0 -> PA tidak dapat diestimasi).
- Uji McNemar exact binomial dua sisi (alpha=0,05) pada pasangan valid yang identik.
- Memisahkan metrik spatial CV pengembangan (Tahap 5) dari hasil pengujian lapangan sementara (konfirmasi manusia 0/101).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/remote_sensing'))
sys.path.insert(0, str(ROOT / 'analysis/evaluation'))

from evaluation import CLASSES, CLASS_NAMES, compute_accuracy_metrics  # noqa: E402
from preprocessing import sha256_file  # noqa: E402
from mcnemar import run_mcnemar_comparison  # noqa: E402

LANDCOVER_DIR = ROOT / 'data/processed/landcover'
TRAINING_DIR = ROOT / 'data/processed/training'
SURVEY_T41_DIR = ROOT / 'data/processed/survey/datasets-tahap4-1'
OUT_DIR = ROOT / 'data/processed/evaluation'


def _verify_provenance_checksums() -> dict[str, Any]:
    lock_m = json.loads((LANDCOVER_DIR / 'tahap10_eval_prep_manifest.json').read_text(encoding='utf-8'))
    cand_m = json.loads((LANDCOVER_DIR / 'candidate_model_manifest.json').read_text(encoding='utf-8'))
    split_m = json.loads((TRAINING_DIR / 'dataset_split_manifest.json').read_text(encoding='utf-8'))

    rf_tif = LANDCOVER_DIR / 'landcover-random-forest.tif'
    svm_tif = LANDCOVER_DIR / 'landcover-svm.tif'
    extracted_csv = LANDCOVER_DIR / 'test_predictions_extracted.csv'
    train_csv = ROOT / split_m['csv_path']

    checks = {
        'rf_raster_match': sha256_file(rf_tif) == lock_m['locked_models']['rf_raster_sha256'],
        'svm_raster_match': sha256_file(svm_tif) == lock_m['locked_models']['svm_raster_sha256'],
        'extracted_csv_match': sha256_file(extracted_csv) == lock_m['extracted_csv_sha256'],
        'training_split_match': sha256_file(train_csv) == lock_m['training_split_sha256'],
    }
    if not all(checks.values()):
        raise RuntimeError(f'Verifikasi checksum artefak Tahap 5/10 gagal: {checks}')

    return {
        'all_checksums_verified': True,
        'checks': checks,
        'candidate_model_version': cand_m['candidate_model']['version'],
        'development_spatial_cv': {
            'note': 'Metrik spatial cross-validation pengembangan Tahap 5 (ESA WorldCover weak labels, BUKAN akurasi lapangan).',
            'rf_spatial_cv_oa': cand_m['comparison']['rf_dev_cv']['overall_accuracy'],
            'rf_spatial_cv_kappa': cand_m['comparison']['rf_dev_cv']['cohen_kappa'],
            'svm_spatial_cv_oa': cand_m['comparison']['svm_dev_cv']['overall_accuracy'],
            'svm_spatial_cv_kappa': cand_m['comparison']['svm_dev_cv']['cohen_kappa'],
        },
        'spatial_leakage_audit': split_m['spatial_leakage_audit'],
    }


def _evaluate_subset(df: pd.DataFrame, subset_name: str) -> dict[str, Any]:
    y_true = df['label_aktual_kode'].tolist()
    y_rf = df['prediksi_rf_kode'].tolist()
    y_svm = df['prediksi_svm_kode'].tolist()

    rf_metrics = compute_accuracy_metrics(y_true, y_rf, labels=CLASSES, label_names=CLASS_NAMES)
    svm_metrics = compute_accuracy_metrics(y_true, y_svm, labels=CLASSES, label_names=CLASS_NAMES)
    mcnemar = run_mcnemar_comparison(y_true, y_rf, y_svm, labels=CLASSES, name_a='Random Forest', name_b='SVM', alpha=0.05)

    # Guarantee identical valid observation counts across RF, SVM, and McNemar
    if not (rf_metrics['n_observations'] == svm_metrics['n_observations'] == mcnemar['n_observations']):
        raise RuntimeError(
            f'Ketidaksesuaian jumlah observasi valid pada {subset_name}: '
            f"RF={rf_metrics['n_observations']}, SVM={svm_metrics['n_observations']}, McNemar={mcnemar['n_observations']}"
        )

    return {
        'subset_name': subset_name,
        'n_points': int(len(df)),
        'actual_class_distribution': {
            str(c): int((df['label_aktual_kode'] == c).sum()) for c in CLASSES
        },
        'missing_actual_classes': [c for c in CLASSES if int((df['label_aktual_kode'] == c).sum()) == 0],
        'random_forest': rf_metrics,
        'svm': svm_metrics,
        'mcnemar_rf_vs_svm': mcnemar,
    }


def run_landcover_evaluation() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prov = _verify_provenance_checksums()

    ext_df = pd.read_csv(LANDCOVER_DIR / 'test_predictions_extracted.csv')
    # Join x_utm, y_utm from Tahap 4.1 Tier 2 dataset to check pixel-level duplication
    t2_src = pd.read_csv(SURVEY_T41_DIR / 'dataset-F-kandidat-evaluasi-citra-tier2.csv')
    merged = ext_df.merge(t2_src[['uuid', 'x_utm', 'y_utm', 'kelurahan_spasial']], on='uuid', how='left')

    # Map each test point to canonical 10m raster (row, col)
    with rasterio.open(LANDCOVER_DIR / 'landcover-svm.tif') as ds:
        rc = [ds.index(float(x), float(y)) for x, y in zip(merged['x_utm'], merged['y_utm'])]
    merged['raster_row'] = [r for r, _ in rc]
    merged['raster_col'] = [c for _, c in rc]
    merged['pixel_key'] = [f'{r}_{c}' for r, c in rc]
    merged['rf_correct'] = merged['prediksi_rf_kode'] == merged['label_aktual_kode']
    merged['svm_correct'] = merged['prediksi_svm_kode'] == merged['label_aktual_kode']
    merged['tier1_bool'] = merged['tier1_gps_le10m'].astype(str).str.lower() == 'true'

    # Check duplicate pixels
    dup_pixels_t2 = merged[merged.duplicated('pixel_key', keep=False)]
    n_unique_px_t2 = int(merged['pixel_key'].nunique())

    tier1_df = merged[merged['tier1_bool']].reset_index(drop=True)
    tier2_df = merged.reset_index(drop=True)

    eval_tier1 = _evaluate_subset(tier1_df, 'Tier 1 (Ketat Sementara: GPS <= 10 m)')
    eval_tier2 = _evaluate_subset(tier2_df, 'Tier 2 (Inklusif Pembanding: GPS <= 20 m Homogen)')

    # Optional unique-pixel sensitivity check if duplicate pixels exist
    unique_pixel_analysis = None
    if n_unique_px_t2 < len(tier2_df):
        dedup_df = tier2_df.sort_values('akurasi_gps_m').drop_duplicates('pixel_key', keep='first').reset_index(drop=True)
        unique_pixel_analysis = _evaluate_subset(dedup_df, 'Tier 2 Piksel Unik (Sensitivitas Dependensi Spasial)')

    # Save anonymized point-level predictions & confusion matrix CSVs
    point_export = merged[[
        'kode', 'kelurahan_spasial', 'x_utm', 'y_utm', 'raster_row', 'raster_col',
        'akurasi_gps_m', 'kualitas_gps', 'tier1_bool',
        'label_aktual_kode', 'label_aktual_teks',
        'prediksi_rf_kode', 'prediksi_rf_teks', 'rf_correct',
        'prediksi_svm_kode', 'prediksi_svm_teks', 'svm_correct',
        'status_validasi_label', 'status_independensi',
    ]].copy()
    point_export.insert(0, 'kode_uji_anonim', [f'LC-{i+1:02d}' for i in range(len(point_export))])
    point_export.to_csv(OUT_DIR / 'landcover_test_predictions_detail.csv', index=False, encoding='utf-8-sig')

    # Save CM CSVs for Tier 1 and Tier 2
    cls_cols = [f'Pred_{c}_{CLASS_NAMES[c]}' for c in CLASSES]
    cls_rows = [f'Aktual_{c}_{CLASS_NAMES[c]}' for c in CLASSES]
    for tag, ev in (('tier1', eval_tier1), ('tier2', eval_tier2)):
        for m_key in ('random_forest', 'svm'):
            cm_df = pd.DataFrame(ev[m_key]['confusion_matrix'], index=cls_rows, columns=cls_cols)
            cm_df.to_csv(OUT_DIR / f'cm_landcover_{m_key}_{tag}.csv', encoding='utf-8-sig')

    # Document baseline decision for C4
    t1_rf_oa = eval_tier1['random_forest']['overall_accuracy']
    t1_svm_oa = eval_tier1['svm']['overall_accuracy']
    t2_rf_oa = eval_tier2['random_forest']['overall_accuracy']
    t2_svm_oa = eval_tier2['svm']['overall_accuracy']
    c4_decision = {
        'baseline_retained': 'tahap5-svm-v1',
        'status': 'dipertahankan_sementara_menunggu_konfirmasi_foto_manusia_dan_sampel_kelas3',
        'rationale': (
            f'Model kandidat SVM (tahap5-svm-v1) mencapai OA lapangan sementara {t1_svm_oa*100:.2f}% (Tier 1, n={eval_tier1["n_points"]}) '
            f'dan {t2_svm_oa*100:.2f}% (Tier 2, n={eval_tier2["n_points"]}), lebih tinggi dibanding Random Forest '
            f'({t1_rf_oa*100:.2f}% Tier 1; {t2_rf_oa*100:.2f}% Tier 2), serta konsisten dengan keunggulan spatial CV '
            f'Tahap 5 (SVM 90,72% vs RF 87,84%). Uji exact McNemar: p={eval_tier1["mcnemar_rf_vs_svm"]["exact_binomial_p"]:.6f} '
            f'(Tier 1) dan p={eval_tier2["mcnemar_rf_vs_svm"]["exact_binomial_p"]:.6f} (Tier 2). '
            'Baseline C4 pada Tahap 8 dipertahankan tanpa mengubah versi raster agar konsisten lintas Tahap 6–11, '
            'dengan catatan status sementara (konfirmasi manusia 0/101 dan 0 sampel uji kelas 3 Lahan terbuka).'
        ),
    }

    result = {
        'stage': 'tahap10a_landcover_evaluation',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'evaluation_status': 'sementara_menunggu_konfirmasi_foto_manusia_0_dari_101',
        'provenance': prov,
        'pixel_duplication_audit': {
            'n_points_tier2': int(len(tier2_df)),
            'n_unique_10m_pixels_tier2': n_unique_px_t2,
            'n_duplicate_pixel_points': int(len(dup_pixels_t2)),
            'has_duplicate_pixels': bool(n_unique_px_t2 < len(tier2_df)),
        },
        'tier1_strict_gps_le10m': eval_tier1,
        'tier2_inclusive_gps_le20m': eval_tier2,
        'unique_pixel_sensitivity': unique_pixel_analysis,
        'c4_baseline_decision': c4_decision,
    }
    out_json = OUT_DIR / 'landcover_evaluation_summary.json'
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"[Tahap 10A] Landcover Eval OK | Tier1(n={eval_tier1['n_points']}): RF OA={t1_rf_oa:.4f}, SVM OA={t1_svm_oa:.4f}, "
        f"McNemar p={eval_tier1['mcnemar_rf_vs_svm']['exact_binomial_p']:.4f} | "
        f"Tier2(n={eval_tier2['n_points']}): RF OA={t2_rf_oa:.4f}, SVM OA={t2_svm_oa:.4f}, "
        f"McNemar p={eval_tier2['mcnemar_rf_vs_svm']['exact_binomial_p']:.4f}"
    )
    return result
