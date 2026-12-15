"""Tahap 5 Batch Raster Land-Cover Prediction, Area Statistics, and Candidate Model Selection.

Produces:
- data/processed/landcover/landcover-random-forest.tif (uint8, classes 1/2/3, NoData=0)
- data/processed/landcover/landcover-svm.tif (uint8, classes 1/2/3, NoData=0)
- data/processed/landcover/confidence-random-forest.tif (float32, uncalibrated max class score)
- data/processed/landcover/confidence-svm.tif (float32, uncalibrated max class score)
- data/processed/landcover/landcover-diff-rf-vs-svm.tif (uint8, 0=NoData, 1=Agree, 2=Disagree)
- data/processed/landcover/landcover-kandidat-c4.tif (copy of selected candidate raster for C4)
- data/processed/landcover/candidate_model_manifest.json
- data/processed/landcover/c4_suitability_framework.json

Candidate selection uses ONLY development Spatial Block CV metrics (Macro F1, Cohen's Kappa, OA),
NEVER independent field test accuracy. Marked as 'kandidat' until Tahap 10 evaluation finishes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import rasterio

from glcm import DEFAULT_WINDOW
from preprocessing import NODATA_F32, ROOT, SCENE_ID, sha256_file, write_geotiff
from training_samples import CLASS_NAMES

STACK_DIR = ROOT / 'data/processed/feature-stack'
RF_DIR = ROOT / 'models/random-forest'
SVM_DIR = ROOT / 'models/svm'
OUT_DIR = ROOT / 'data/processed/landcover'
BATCH_SIZE = 20000
PIXEL_AREA_M2 = 100.0  # 10m x 10m


def predict_in_batches(model: Any, X: np.ndarray, batch_size: int = BATCH_SIZE) -> tuple[np.ndarray, np.ndarray]:
    n = X.shape[0]
    preds = np.empty(n, dtype=np.uint8)
    confs = np.empty(n, dtype=np.float32)
    for start in range(0, n, batch_size):
        end = min(n, start + batch_size)
        xb = X[start:end]
        probs = model.predict_proba(xb)
        best_idx = np.argmax(probs, axis=1)
        preds[start:end] = model.classes_[best_idx].astype(np.uint8)
        confs[start:end] = probs[np.arange(len(xb)), best_idx].astype(np.float32)
    return preds, confs


def compute_area_stats(pred_2d: np.ndarray, klojen_mask: np.ndarray) -> dict[str, Any]:
    valid_pred = (pred_2d > 0) & klojen_mask
    n_valid = int(valid_pred.sum())
    n_nodata_in_klojen = int(np.sum(klojen_mask & (pred_2d == 0)))
    n_nodata_total = int(np.sum(pred_2d == 0))
    classes: dict[str, Any] = {}
    for code, name in CLASS_NAMES.items():
        cnt = int(np.sum(pred_2d == code))
        area_m2 = cnt * PIXEL_AREA_M2
        area_ha = area_m2 / 10000.0
        pct = (cnt / n_valid * 100.0) if n_valid > 0 else 0.0
        classes[str(code)] = {
            'class_code': code,
            'class_name': name,
            'pixels': cnt,
            'area_m2': area_m2,
            'area_ha': round(area_ha, 4),
            'pct_valid_area': round(pct, 2),
        }
    return {
        'valid_pixels': n_valid,
        'valid_area_m2': n_valid * PIXEL_AREA_M2,
        'valid_area_ha': round(n_valid * PIXEL_AREA_M2 / 10000.0, 4),
        'nodata_pixels_in_klojen': n_nodata_in_klojen,
        'unpredicted_area_in_klojen_m2': n_nodata_in_klojen * PIXEL_AREA_M2,
        'nodata_pixels_full_grid': n_nodata_total,
        'classes': classes,
    }


def run_prediction(window_size: int = DEFAULT_WINDOW, force: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stack_manifest = json.loads((STACK_DIR / f'feature_stack_w{window_size}_manifest.json').read_text(encoding='utf-8'))
    rf_meta = json.loads((RF_DIR / 'rf_metadata.json').read_text(encoding='utf-8'))
    svm_meta = json.loads((SVM_DIR / 'svm_metadata.json').read_text(encoding='utf-8'))

    if rf_meta['feature_names'] != stack_manifest['feature_names'] or svm_meta['feature_names'] != stack_manifest['feature_names']:
        raise ValueError('Urutan fitur model tidak cocok dengan feature stack!')

    input_sig = hashlib.sha256(
        (stack_manifest['stack_sha256'] + rf_meta['model_sha256'] + svm_meta['model_sha256']).encode('utf-8')
    ).hexdigest()
    cand_manifest_path = OUT_DIR / 'candidate_model_manifest.json'
    if not force and cand_manifest_path.is_file():
        old = json.loads(cand_manifest_path.read_text(encoding='utf-8'))
        if old.get('input_signature') == input_sig:
            req_files = [old['rasters'][k]['path'] for k in old['rasters']]
            if all((ROOT / p).is_file() for p in req_files):
                print('Prediksi raster tutupan lahan cache valid; melewati komputasi ulang.')
                return old

    with rasterio.open(ROOT / stack_manifest['stack_path']) as sds:
        stack = sds.read()  # (C, H, W)
        crs = sds.crs
        tf = sds.transform
        _, H, W = stack.shape
    with rasterio.open(ROOT / stack_manifest['valid_mask_path']) as mds:
        valid_mask = mds.read(1) == 1

    # Extract strictly valid pixels inside Kecamatan Klojen
    ys, xs = np.where(valid_mask)
    X_pred = stack[:, ys, xs].T.astype(np.float32)  # (N_valid, n_features)

    rf_model = joblib.load(ROOT / rf_meta['model_path'])
    svm_model = joblib.load(ROOT / svm_meta['model_path'])

    rf_p, rf_c = predict_in_batches(rf_model, X_pred)
    svm_p, svm_c = predict_in_batches(svm_model, X_pred)

    rf_map = np.zeros((H, W), dtype=np.uint8)
    svm_map = np.zeros((H, W), dtype=np.uint8)
    rf_conf = np.full((H, W), NODATA_F32, dtype=np.float32)
    svm_conf = np.full((H, W), NODATA_F32, dtype=np.float32)

    rf_map[ys, xs] = rf_p
    svm_map[ys, xs] = svm_p
    rf_conf[ys, xs] = rf_c
    svm_conf[ys, xs] = svm_c

    diff_map = np.zeros((H, W), dtype=np.uint8)
    diff_map[ys, xs] = np.where(rf_p == svm_p, 1, 2).astype(np.uint8)

    p_rf = OUT_DIR / 'landcover-random-forest.tif'
    p_svm = OUT_DIR / 'landcover-svm.tif'
    p_rf_c = OUT_DIR / 'confidence-random-forest.tif'
    p_svm_c = OUT_DIR / 'confidence-svm.tif'
    p_diff = OUT_DIR / 'landcover-diff-rf-vs-svm.tif'

    write_geotiff(p_rf, rf_map, tf, crs, 0, 'uint8', ['LandCover_RandomForest_10m'])
    write_geotiff(p_svm, svm_map, tf, crs, 0, 'uint8', ['LandCover_SVM_10m'])
    write_geotiff(p_rf_c, rf_conf, tf, crs, NODATA_F32, 'float32', ['Confidence_RF_Uncalibrated'])
    write_geotiff(p_svm_c, svm_conf, tf, crs, NODATA_F32, 'float32', ['Confidence_SVM_Uncalibrated'])
    write_geotiff(p_diff, diff_map, tf, crs, 0, 'uint8', ['Agreement_1_vs_Disagreement_2'])

    rf_stats = compute_area_stats(rf_map, valid_mask)
    svm_stats = compute_area_stats(svm_map, valid_mask)
    agree_px = int(np.sum(rf_p == svm_p))
    agree_pct = round(agree_px / len(rf_p) * 100.0, 2)

    # Select candidate strictly on Spatial Block CV metrics (Macro F1 -> Kappa -> OA)
    rf_cv = rf_meta['dev_cv_metrics_spectral_plus_glcm']
    svm_cv = svm_meta['dev_cv_metrics_spectral_plus_glcm']
    rf_key = (rf_cv['macro_f1'], rf_cv['cohen_kappa'], rf_cv['overall_accuracy'])
    svm_key = (svm_cv['macro_f1'], svm_cv['cohen_kappa'], svm_cv['overall_accuracy'])

    if rf_key >= svm_key:
        cand_key = 'random_forest'
        cand_label = 'Random Forest'
        cand_version = rf_meta['version']
        cand_src_raster = p_rf
        cand_cv = rf_cv
        cand_params = rf_meta['best_params']
        cand_area = rf_stats
        reason = (
            f"Dipilih berbasis evaluasi pengembangan 5-fold Spatial Block CV: "
            f"RF (Macro-F1={rf_cv['macro_f1']:.4f}, Kappa={rf_cv['cohen_kappa']:.4f}, OA={rf_cv['overall_accuracy']:.4f}) "
            f">= SVM (Macro-F1={svm_cv['macro_f1']:.4f}, Kappa={svm_cv['cohen_kappa']:.4f}, OA={svm_cv['overall_accuracy']:.4f}). "
            f"Data uji lapangan independen tidak digunakan dalam pemilihan ini."
        )
    else:
        cand_key = 'svm'
        cand_label = 'Support Vector Machine (RBF)'
        cand_version = svm_meta['version']
        cand_src_raster = p_svm
        cand_cv = svm_cv
        cand_params = svm_meta['best_params']
        cand_area = svm_stats
        reason = (
            f"Dipilih berbasis evaluasi pengembangan 5-fold Spatial Block CV: "
            f"SVM (Macro-F1={svm_cv['macro_f1']:.4f}, Kappa={svm_cv['cohen_kappa']:.4f}, OA={svm_cv['overall_accuracy']:.4f}) "
            f"> RF (Macro-F1={rf_cv['macro_f1']:.4f}, Kappa={rf_cv['cohen_kappa']:.4f}, OA={rf_cv['overall_accuracy']:.4f}). "
            f"Data uji lapangan independen tidak digunakan dalam pemilihan ini."
        )

    p_cand = OUT_DIR / 'landcover-kandidat-c4.tif'
    shutil.copy2(cand_src_raster, p_cand)

    rasters = {
        'random_forest': {'path': p_rf.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_rf)},
        'svm': {'path': p_svm.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_svm)},
        'confidence_rf': {'path': p_rf_c.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_rf_c), 'note': 'Skor probabilitas pohon RF belum dikalibrasi; bukan probabilitas terkalibrasi.'},
        'confidence_svm': {'path': p_svm_c.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_svm_c), 'note': 'Skor Platt-scaling SVM belum dikalibrasi secara eksternal.'},
        'difference_rf_vs_svm': {'path': p_diff.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_diff)},
        'candidate_c4': {'path': p_cand.relative_to(ROOT).as_posix(), 'sha256': sha256_file(p_cand)},
    }

    manifest = {
        'stage': 'tahap5_landcover_prediction',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'input_signature': input_sig,
        'scene_id': SCENE_ID,
        'sensing_date': '2026-10-11',
        'temporal_disclaimer': 'Hasil klasifikasi merupakan estimasi tutupan lahan pada tanggal akuisisi citra Sentinel-2B 11 Oktober 2026, bukan jaminan kondisi pada tanggal lain.',
        'crs': 'EPSG:32749',
        'resolution_m': 10.0,
        'grid_shape': [H, W],
        'transform': list(tf)[:6],
        'nodata': 0,
        'class_schema': {str(k): v for k, v in CLASS_NAMES.items()},
        'candidate_model': {
            'key': cand_key,
            'label': cand_label,
            'version': cand_version,
            'status': 'kandidat_menunggu_evaluasi_independen_tahap10',
            'selection_basis': reason,
            'dev_cv_metrics': cand_cv,
            'parameters': cand_params,
            'raster_path': rasters['candidate_c4']['path'],
            'raster_sha256': rasters['candidate_c4']['sha256'],
            'limitations': [
                'Label pelatihan berasal dari weak reference ESA WorldCover 2021 (selisih temporal 5 tahun terhadap citra Okt 2026).',
                'Kelas lahan terbuka (kode 3) sangat jarang pada wilayah urban padat Klojen (hanya 4 px pada WorldCover 2021 di dalam Klojen; pelatihan mengambil sampel dari jendela Malang 7,2x8,9 km pada scene yang sama).',
                'Status kandidat dapat diperbarui pada Tahap 10 setelah uji akurasi lapangan independen dan uji McNemar.',
            ],
        },
        'comparison': {
            'agreement_pixels': agree_px,
            'disagreement_pixels': int(len(rf_p) - agree_px),
            'agreement_pct': agree_pct,
            'rf_dev_cv': rf_cv,
            'svm_dev_cv': svm_cv,
        },
        'area_stats': {
            'random_forest': rf_stats,
            'svm': svm_stats,
            'candidate': cand_area,
        },
        'rasters': rasters,
    }
    cand_manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')

    # C4 Suitability Mapping Framework for Tahap 6 (Section 36)
    c4_framework = {
        'criterion_code': 'C4',
        'criterion_name': 'Kesesuaian tutupan lahan',
        'status': 'kerangka_tahap5_penetapan_skor_final_di_tahap6',
        'source_raster': rasters['candidate_c4']['path'],
        'source_raster_sha256': rasters['candidate_c4']['sha256'],
        'source_model': cand_label,
        'source_model_version': cand_version,
        'sensing_date': '2026-10-11',
        'crs': 'EPSG:32749',
        'resolution_m': 10.0,
        'nodata': 0,
        'methodological_note': (
            'Skor kesesuaian final 1-5 ditetapkan pada Tahap 6 berdasarkan literatur dan konteks lokal. '
            'Tidak seluruh area terbangun otomatis sangat sesuai sebagai titik jemput transportasi daring '
            '(misalnya atap bangunan privat, gang sempit, atau zona larangan berhenti tetap dibedakan oleh kriteria C3 jalan & C5 persimpangan).'
        ),
        'class_to_score_framework_draft': {
            '1': {'class_name': CLASS_NAMES[1], 'draft_score_1_to_5': None, 'rationale_placeholder': 'Evaluasi pada Tahap 6 bersama aksesibilitas jalan (C3) dan ruang berhenti aman.'},
            '2': {'class_name': CLASS_NAMES[2], 'draft_score_1_to_5': None, 'rationale_placeholder': 'Area vegetasi/taman/ruang hijau umumnya berkesesuaian rendah sebagai titik berhenti kendaraan bermotor.'},
            '3': {'class_name': CLASS_NAMES[3], 'draft_score_1_to_5': None, 'rationale_placeholder': 'Lahan terbuka/tidak beraspal perlu dinilai kondisinya terhadap akses jalan dan keselamatan penumpang.'},
        },
    }
    (OUT_DIR / 'c4_suitability_framework.json').write_text(json.dumps(c4_framework, indent=2, ensure_ascii=False), encoding='utf-8')

    print(f"Prediction OK | Candidate={cand_label} ({cand_version}) | RF vs SVM agreement={agree_pct:.2f}%")
    for mkey, st in [('RF', rf_stats), ('SVM', svm_stats)]:
        parts = [f"C{k}={v['area_ha']:.2f}ha ({v['pct_valid_area']:.1f}%)" for k, v in st['classes'].items()]
        print(f"  {mkey:3s}: " + ', '.join(parts))
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 5 land-cover raster prediction & candidate selection')
    ap.add_argument('--window', type=int, default=DEFAULT_WINDOW, choices=[3, 5, 7])
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    run_prediction(window_size=args.window, force=args.force)
