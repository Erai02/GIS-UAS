"""Backend Python Worker (Linux & Windows) untuk Prediksi ML, Retrain Terisolasi, & Simulasi GIS WP.

Dipanggil secara aman oleh Express WebGIS (`web/services/computeService.cjs`) via stdin/stdout JSON.
Prinsip integritas penelitian:
- TIDAK PERNAH mengubah model baseline (`models/random-forest/`, `models/svm/`) maupun raster baseline.
- Retrain selalu menulis ke direktori terisolasi (`ML_EXPERIMENT_ROOT` atau `models/retrained/`).
- Simulasi GIS Weighted Product dihitung murni di memori pada 87.421 sel valid 10 m.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import rasterio
import sklearn
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('WEBGIS_DATA_ROOT') or HERE.parents[1]).resolve()
RS_DIR = HERE.parent / 'remote_sensing'
sys.path.insert(0, str(RS_DIR))

from ml_cli import _retrain_rf_isolated, _retrain_svm_isolated  # noqa: E402
from training_samples import CLASS_NAMES  # noqa: E402

RF_MODEL_PATH = ROOT / 'models/random-forest/rf_model.joblib'
RF_META_PATH = ROOT / 'models/random-forest/rf_metadata.json'
SVM_MODEL_PATH = ROOT / 'models/svm/svm_pipeline.joblib'
SVM_META_PATH = ROOT / 'models/svm/svm_metadata.json'
STACK_PATH = ROOT / 'data/processed/feature-stack/feature_stack_w5_10m.tif'
STACK_MASK_PATH = ROOT / 'data/processed/feature-stack/feature_stack_w5_valid_mask.tif'
CRITERIA_DIR = ROOT / 'data/processed/criteria/scored'
WP_CLASS_MANIFEST = ROOT / 'data/processed/wp/wp_classification_manifest.json'
WP_BASELINE_CLASS_TIF = ROOT / 'data/processed/wp/ahp/wp-ahp-class.tif'
CANDIDATES_CSV = ROOT / 'data/processed/wp/prep_tahap12_kandidat_15_lokasi.csv'

CRITERIA_ORDER = ('C1', 'C2', 'C3', 'C4', 'C5')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def cmd_status() -> dict[str, Any]:
    rf_meta = json.loads(RF_META_PATH.read_text(encoding='utf-8')) if RF_META_PATH.is_file() else {}
    svm_meta = json.loads(SVM_META_PATH.read_text(encoding='utf-8')) if SVM_META_PATH.is_file() else {}
    rf_sha_ok = RF_MODEL_PATH.is_file() and sha256_file(RF_MODEL_PATH) == rf_meta.get('model_sha256')
    svm_sha_ok = SVM_MODEL_PATH.is_file() and sha256_file(SVM_MODEL_PATH) == svm_meta.get('model_sha256')
    criteria_ok = all((CRITERIA_DIR / f'c{i}_score.tif').is_file() for i in range(1, 6))
    return {
        'ok': bool(rf_sha_ok and svm_sha_ok and STACK_PATH.is_file() and criteria_ok),
        'platform': sys.platform,
        'runtime_versions': {
            'python': sys.version.split()[0],
            'scikit_learn': sklearn.__version__,
            'numpy': np.__version__,
            'joblib': joblib.__version__,
            'rasterio': rasterio.__version__,
        },
        'models': {
            'random_forest_ready': rf_sha_ok,
            'svm_ready': svm_sha_ok,
            'baseline_selected': 'svm (tahap5-svm-v1)',
        },
        'rasters': {
            'feature_stack_16_ready': STACK_PATH.is_file(),
            'criteria_c1_c5_ready': criteria_ok,
        },
        'capabilities': ['ml_predict_coordinate', 'ml_predict_features', 'ml_retrain_isolated', 'gis_wp_simulate'],
    }


def _run_model_prediction(model_key: str, X: np.ndarray, feature_names: list[str]) -> dict[str, Any]:
    mpath = RF_MODEL_PATH if model_key == 'rf' else SVM_MODEL_PATH
    model = joblib.load(mpath)
    pred = int(model.predict(X)[0])
    probs = model.predict_proba(X)[0]
    prob_map = {CLASS_NAMES[int(cls)]: round(float(p), 4) for cls, p in zip(model.classes_, probs)}
    return {
        'model': 'random_forest' if model_key == 'rf' else 'svm',
        'model_path': mpath.relative_to(ROOT).as_posix(),
        'predicted_class_code': pred,
        'predicted_class_name': CLASS_NAMES[pred],
        'confidence': round(float(np.max(probs)), 4),
        'class_probabilities': prob_map,
        'n_features_used': len(feature_names),
    }


def cmd_ml_predict(payload: dict[str, Any]) -> dict[str, Any]:
    svm_meta = json.loads(SVM_META_PATH.read_text(encoding='utf-8'))
    feature_names: list[str] = svm_meta['feature_names']
    model_choice = str(payload.get('model') or 'both').strip().lower()
    if model_choice not in ('rf', 'svm', 'both'):
        raise ValueError('Parameter model harus "rf", "svm", atau "both".')

    context: dict[str, Any] = {}
    if 'features' in payload and isinstance(payload['features'], dict):
        fdict = payload['features']
        missing = [f for f in feature_names if f not in fdict]
        if missing:
            raise ValueError(f'Fitur tidak lengkap; kurang: {missing}')
        vals = [float(fdict[f]) for f in feature_names]
        if not all(np.isfinite(vals)):
            raise ValueError('Semua nilai fitur harus numerik finite.')
        X = np.array([vals], dtype=np.float32)
        context['input_mode'] = 'explicit_16_features'
    elif 'lat' in payload and 'lon' in payload:
        lat = float(payload['lat'])
        lon = float(payload['lon'])
        if not (np.isfinite(lat) and np.isfinite(lon)):
            raise ValueError('Koordinat lat/lon tidak valid.')
        tf = Transformer.from_crs('EPSG:4326', 'EPSG:32749', always_xy=True)
        x_utm, y_utm = tf.transform(lon, lat)
        with rasterio.open(STACK_PATH) as src, rasterio.open(STACK_MASK_PATH) as msrc:
            if not (src.bounds.left <= x_utm <= src.bounds.right and src.bounds.bottom <= y_utm <= src.bounds.top):
                raise ValueError('Koordinat berada di luar extent raster Kecamatan Klojen.')
            row, col = src.index(x_utm, y_utm)
            valid = int(msrc.read(1)[row, col])
            if valid != 1:
                raise ValueError('Piksel pada koordinat tersebut berada di luar mask analisis Kecamatan Klojen (NoData).')
            vec = src.read()[:, row, col].astype(np.float32)
            if not np.all(np.isfinite(vec)):
                raise ValueError('Nilai fitur piksel tidak finite.')
            X = vec.reshape(1, -1)
            context.update({
                'input_mode': 'coordinate_pixel_extraction',
                'lat': round(lat, 6),
                'lon': round(lon, 6),
                'x_utm_32749': round(float(x_utm), 2),
                'y_utm_32749': round(float(y_utm), 2),
                'grid_row_0idx': int(row),
                'grid_col_0idx': int(col),
                'extracted_features': {f: round(float(v), 5) for f, v in zip(feature_names, vec)},
            })
    else:
        raise ValueError('Sertakan pasangan koordinat {lat, lon} atau objek {features} berisi 16 fitur.')

    preds: dict[str, Any] = {}
    if model_choice in ('rf', 'both'):
        preds['random_forest'] = _run_model_prediction('rf', X, feature_names)
    if model_choice in ('svm', 'both'):
        preds['svm'] = _run_model_prediction('svm', X, feature_names)

    return {
        'ok': True,
        'baseline_untouched': True,
        'context': context,
        'predictions': preds,
    }


def cmd_ml_retrain(payload: dict[str, Any]) -> dict[str, Any]:
    target = str(payload.get('target') or 'svm').strip().lower()
    if target not in ('rf', 'svm', 'both'):
        raise ValueError('Parameter target harus "rf", "svm", atau "both".')
    quick = bool(payload.get('quick', True))

    exp_root = Path(os.environ.get('ML_EXPERIMENT_ROOT') or (ROOT / 'models/retrained'))
    run_id = f'api_{target}_{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}'
    run_dir = exp_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    rf_sha_before = sha256_file(RF_MODEL_PATH)
    svm_sha_before = sha256_file(SVM_MODEL_PATH)

    out: dict[str, Any] = {
        'ok': True,
        'run_id': run_id,
        'isolated_output_dir': str(run_dir),
        'quick_mode': quick,
        'baseline_untouched': True,
    }
    if target in ('rf', 'both'):
        out['random_forest'] = _retrain_rf_isolated(run_dir / 'random-forest', quick=quick)
    if target in ('svm', 'both'):
        out['svm'] = _retrain_svm_isolated(run_dir / 'svm', quick=quick)

    out['baseline_sha256_verified_unchanged'] = (
        sha256_file(RF_MODEL_PATH) == rf_sha_before and sha256_file(SVM_MODEL_PATH) == svm_sha_before
    )
    return out


def cmd_gis_wp_simulate(payload: dict[str, Any]) -> dict[str, Any]:
    """Hitung simulasi Weighted Product nyata pada seluruh 87.421 piksel 10 m secara in-memory."""
    t0 = time.perf_counter()
    raw_w = payload.get('weights')
    if not isinstance(raw_w, dict):
        raise ValueError('Objek weights {C1, C2, C3, C4, C5} wajib diisi.')

    vals = []
    for c in CRITERIA_ORDER:
        if c not in raw_w:
            raise ValueError(f'Bobot kriteria {c} wajib diisi.')
        v = float(raw_w[c])
        if not np.isfinite(v) or v <= 0:
            raise ValueError(f'Bobot {c} harus bernilai positif (> 0).')
        vals.append(v)

    w_arr = np.array(vals, dtype=np.float64)
    w_arr = w_arr / w_arr.sum()
    weights_norm = {c: round(float(w), 6) for c, w in zip(CRITERIA_ORDER, w_arr)}

    # Baca 5 raster skor kriteria C1-C5 & baseline WP-AHP class
    c_arrays = []
    valid_mask = None
    for i in range(1, 6):
        with rasterio.open(CRITERIA_DIR / f'c{i}_score.tif') as src:
            arr = src.read(1).astype(np.float64)
            m = arr > 0
            valid_mask = m if valid_mask is None else (valid_mask & m)
            c_arrays.append(arr)

    with rasterio.open(WP_BASELINE_CLASS_TIF) as bsrc:
        base_cls = bsrc.read(1)
        valid_mask = valid_mask & (base_cls > 0)

    n_valid = int(valid_mask.sum())
    log_S = np.zeros(n_valid, dtype=np.float64)
    for arr, w in zip(c_arrays, w_arr):
        log_S += w * np.log(arr[valid_mask])
    S_vec = np.exp(log_S)
    V_vec = S_vec / S_vec.sum()

    cls_mf = json.loads(WP_CLASS_MANIFEST.read_text(encoding='utf-8'))
    t1 = float(cls_mf['baseline_thresholds_V']['t1_rendah_sedang'])
    t2 = float(cls_mf['baseline_thresholds_V']['t2_sedang_tinggi'])

    sim_cls = np.where(V_vec < t1, 1, np.where(V_vec < t2, 2, 3)).astype(np.uint8)
    base_vec = base_cls[valid_mask]
    changed_pixels = int(np.sum(sim_cls != base_vec))
    changed_pct = round(100.0 * changed_pixels / n_valid, 2)

    class_labels = {1: 'Rendah', 2: 'Sedang', 3: 'Tinggi'}
    class_stats = {}
    for code, lbl in class_labels.items():
        cnt = int(np.sum(sim_cls == code))
        class_stats[lbl] = {
            'pixels': cnt,
            'area_ha': round(cnt * 100.0 / 10000.0, 2),
            'pct': round(100.0 * cnt / n_valid, 2),
        }

    # Hitung ulang peringkat 15 kandidat lokasi di bawah bobot simulasi
    cand_ranking = []
    if CANDIDATES_CSV.is_file():
        import csv
        with CANDIDATES_CSV.open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                scores = [float(row.get(f'C{i}_skor') or row[f'c{i}_skor']) for i in range(1, 6)]
                s_val = float(np.prod([sc ** w for sc, w in zip(scores, w_arr)]))
                cand_ranking.append({
                    'kode_lokasi': row['kode_lokasi'],
                    'kelurahan': row['kelurahan'],
                    'baseline_rank': int(row['rank_kandidat']),
                    'baseline_s': round(float(row.get('wp_ahp_S') or row['wp_ahp_s']), 4),
                    'simulated_s': round(s_val, 4),
                })
        cand_ranking.sort(key=lambda r: (-r['simulated_s'], r['baseline_rank']))
        for idx, item in enumerate(cand_ranking, 1):
            item['simulated_rank'] = idx

    return {
        'ok': True,
        'baseline_untouched': True,
        'elapsed_seconds': round(time.perf_counter() - t0, 3),
        'valid_pixels': n_valid,
        'total_area_ha': round(n_valid * 100.0 / 10000.0, 2),
        'normalized_weights': weights_norm,
        'locked_baseline_thresholds_V': {'t1': t1, 't2': t2},
        'simulated_classes': class_stats,
        'changed_vs_baseline_ahp': {
            'pixels': changed_pixels,
            'area_ha': round(changed_pixels * 100.0 / 10000.0, 2),
            'pct': changed_pct,
        },
        'candidates_simulated_ranking': cand_ranking,
    }


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(json.dumps({'ok': False, 'error': 'Perintah wajib: status | ml-predict | ml-retrain | gis-wp-simulate'}))
    action = sys.argv[1]
    raw_in = sys.stdin.read().strip()
    payload = json.loads(raw_in) if raw_in else {}
    try:
        if action == 'status':
            res = cmd_status()
        elif action == 'ml-predict':
            res = cmd_ml_predict(payload)
        elif action == 'ml-retrain':
            res = cmd_ml_retrain(payload)
        elif action == 'gis-wp-simulate':
            res = cmd_gis_wp_simulate(payload)
        else:
            raise ValueError(f'Perintah tidak dikenal: {action}')
        print(json.dumps(res, ensure_ascii=False))
    except ValueError as exc:
        print(json.dumps({'ok': False, 'error': str(exc), 'statusCode': 400}, ensure_ascii=False))
        sys.exit(2)
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': f'{type(exc).__name__}: {exc}', 'statusCode': 500}, ensure_ascii=False))
        sys.exit(1)


if __name__ == '__main__':
    main()
