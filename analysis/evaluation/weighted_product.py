"""Tahap 10B — Evaluasi Kesesuaian Lokasi Weighted Product (WP-AHP & WP-Entropy) + Analisis Kesalahan.

Memisahkan secara ketat dari evaluasi tutupan lahan:
- Dataset: data/processed/wp/prep_tahap10_wp_eval_95.csv (n=95 kandidat WP inklusif Tahap 4.1).
- Label aktual survei: 1=Rendah, 2=Sedang, 3=Tinggi.
- Menghitung: Confusion Matrix 3x3, OA, Cohen's Kappa (unweighted wajib UAS), Quadratic Weighted Kappa (ordinal tambahan),
  Producer's Accuracy, User's Accuracy, Precision/Recall/F1, distribusi prediksi & kesalahan, serta uji McNemar WP-AHP vs WP-Entropy.
- Tidak mengubah bobot, threshold, atau raster berdasarkan hasil pengujian ini.
- Menyusun tabel analisis kesalahan teranonimisasi yang membedakan faktor didukung data vs catatan interpretatif.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/remote_sensing'))
sys.path.insert(0, str(ROOT / 'analysis/evaluation'))

from evaluation import compute_accuracy_metrics  # noqa: E402
from mcnemar import run_mcnemar_comparison  # noqa: E402

WP_DIR = ROOT / 'data/processed/wp'
SURVEY_T41_DIR = ROOT / 'data/processed/survey/datasets-tahap4-1'
OUT_DIR = ROOT / 'data/processed/evaluation'

WP_CLASSES = [1, 2, 3]
WP_NAMES = {1: 'Rendah', 2: 'Sedang', 3: 'Tinggi'}
TEXT_TO_WP_CODE = {'rendah': 1, 'sedang': 2, 'tinggi': 3}


def _build_data_backed_factors(row: pd.Series, t1: float, t2: float) -> tuple[str, str]:
    """Pisahkan faktor objektif yang didukung data dari catatan interpretatif."""
    data_factors = []
    gps = float(row['akurasi_gps_m'])
    if gps > 50.0:
        data_factors.append(f'Ketidakpastian GPS tinggi ({gps:.1f} m > 50 m; potensi salah sel 10 m)')
    elif gps > 20.0:
        data_factors.append(f'Ketidakpastian GPS sedang ({gps:.1f} m; melewati >2 piksel 10 m)')

    v = float(row['wp_ahp_V'])
    # Within 5% of class threshold boundary
    if abs(v - t1) / t1 < 0.05 or abs(v - t2) / t2 < 0.05:
        data_factors.append('Nilai V WP-AHP sangat dekat dengan ambang batas kelas (<5%)')

    if int(row['C2_skor']) <= 2 and int(row['aktual_kode']) == 3:
        data_factors.append(f'Skor C2 kepadatan agregat kelurahan rendah (C2={int(row["C2_skor"])} di {row["kelurahan_spasial"]})')
    if int(row['C4_skor']) == 1 and int(row['aktual_kode']) >= 2:
        data_factors.append('Piksel terklasifikasi vegetasi pada C4 (skor C4=1) sehingga menekan skor geometrik WP')
    if int(row['C5_skor']) <= 2:
        data_factors.append(f'Skor C5 jarak persimpangan rendah (C5={int(row["C5_skor"])}; terlalu dekat atau jauh dari simpang)')
    if int(row['sens_change_freq']) > 0:
        data_factors.append(f'Sel sensitif terhadap perubahan bobot ({int(row["sens_change_freq"])}/10 skenario berubah kelas)')

    if not data_factors:
        data_factors.append('Kombinasi skor C1–C5 model berbeda arah terhadap penilaian kategori survei lapangan')

    diff = int(row['wp_ahp_class_code']) - int(row['aktual_kode'])
    if diff < 0:
        interp = (
            'Model memprediksi kelas lebih rendah daripada penilaian surveyor (under-prediction); '
            'kemungkinan surveyor menilai kenyamanan mikro setempat (parkir/teduh/ramai lokal) yang tidak tertangkap agregasi raster 10 m & kelurahan.'
        )
    else:
        interp = (
            'Model memprediksi kelas lebih tinggi daripada penilaian surveyor (over-prediction); '
            'kemungkinan terdapat hambatan mikro lapangan (kemacetan, parkir padat, larangan berhenti) yang tidak tersedia pada atribut OSM/raster.'
        )
    return '; '.join(data_factors), interp


def run_wp_evaluation() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    eval_csv = WP_DIR / 'prep_tahap10_wp_eval_95.csv'
    cls_manifest = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    t1 = float(cls_manifest['baseline_thresholds_V']['t1_rendah_sedang'])
    t2 = float(cls_manifest['baseline_thresholds_V']['t2_sedang_tinggi'])

    df = pd.read_csv(eval_csv)
    # Join coordinates for QGIS layer (keep anonymized IDs, no NIM/photo)
    src_e = pd.read_csv(SURVEY_T41_DIR / 'dataset-E-kandidat-evaluasi-wp.csv')
    df = df.merge(src_e[['uuid', 'x_utm', 'y_utm']], on='uuid', how='left')

    df['aktual_kode'] = df['kesesuaian_aktual_survei'].astype(str).str.strip().str.casefold().map(TEXT_TO_WP_CODE)
    df['kode_anonim'] = [f'WP-{i+1:03d}' for i in range(len(df))]

    y_true = df['aktual_kode'].tolist()
    y_ahp = df['wp_ahp_class_code'].tolist()
    y_ent = df['wp_entropy_class_code'].tolist()

    ahp_metrics = compute_accuracy_metrics(y_true, y_ahp, labels=WP_CLASSES, label_names=WP_NAMES, ordinal=True)
    ent_metrics = compute_accuracy_metrics(y_true, y_ent, labels=WP_CLASSES, label_names=WP_NAMES, ordinal=True)
    mcnemar_wp = run_mcnemar_comparison(y_true, y_ahp, y_ent, labels=WP_CLASSES, name_a='WP-AHP', name_b='WP-Entropy', alpha=0.05)

    # Error distribution (difference pred - actual)
    def error_dist(pred_col: str) -> dict[str, int]:
        diff = df[pred_col] - df['aktual_kode']
        return {
            'exact_match_0': int((diff == 0).sum()),
            'under_by_1': int((diff == -1).sum()),
            'under_by_2': int((diff == -2).sum()),
            'over_by_1': int((diff == 1).sum()),
            'over_by_2': int((diff == 2).sum()),
            'within_1_class': int((diff.abs() <= 1).sum()),
        }

    # Save 3x3 confusion matrix CSVs
    cls_cols = [f'Pred_{c}_{WP_NAMES[c]}' for c in WP_CLASSES]
    cls_rows = [f'Aktual_{c}_{WP_NAMES[c]}' for c in WP_CLASSES]
    pd.DataFrame(ahp_metrics['confusion_matrix'], index=cls_rows, columns=cls_cols).to_csv(
        OUT_DIR / 'cm_wp_ahp_95.csv', encoding='utf-8-sig'
    )
    pd.DataFrame(ent_metrics['confusion_matrix'], index=cls_rows, columns=cls_cols).to_csv(
        OUT_DIR / 'cm_wp_entropy_95.csv', encoding='utf-8-sig'
    )

    # Full anonymized evaluation table (for QGIS & transparency)
    df['ahp_sesuai'] = df['wp_ahp_class_code'] == df['aktual_kode']
    df['entropy_sesuai'] = df['wp_entropy_class_code'] == df['aktual_kode']
    df['selisih_kelas_ahp'] = df['wp_ahp_class_code'] - df['aktual_kode']

    full_anon = df[[
        'kode_anonim', 'kelurahan_spasial', 'x_utm', 'y_utm',
        'C1_skor', 'C2_skor', 'C3_skor', 'C4_skor', 'C5_skor',
        'wp_ahp_S', 'wp_ahp_V', 'wp_ahp_class_code', 'wp_ahp_class',
        'wp_entropy_class_code', 'wp_entropy_class', 'sens_change_freq',
        'aktual_kode', 'kesesuaian_aktual_survei', 'ahp_sesuai', 'entropy_sesuai', 'selisih_kelas_ahp',
        'akurasi_gps_m', 'kualitas_gps', 'status_bukti_foto',
    ]].copy()
    full_anon.to_csv(OUT_DIR / 'wp_eval_95_anonymized.csv', index=False, encoding='utf-8-sig')

    # Error analysis table for WP-AHP mismatches
    err_df = df[~df['ahp_sesuai']].copy().reset_index(drop=True)
    factors_col = []
    interp_col = []
    for _, r in err_df.iterrows():
        f_txt, i_txt = _build_data_backed_factors(r, t1, t2)
        factors_col.append(f_txt)
        interp_col.append(i_txt)
    err_df['faktor_didukung_data'] = factors_col
    err_df['catatan_interpretatif'] = interp_col

    err_export = err_df[[
        'kode_anonim', 'kelurahan_spasial', 'kesesuaian_aktual_survei', 'wp_ahp_class', 'wp_entropy_class',
        'selisih_kelas_ahp', 'C1_skor', 'C2_skor', 'C3_skor', 'C4_skor', 'C5_skor',
        'wp_ahp_S', 'wp_ahp_V', 'sens_change_freq', 'akurasi_gps_m', 'kualitas_gps',
        'status_bukti_foto', 'faktor_didukung_data', 'catatan_interpretatif',
    ]].copy()
    err_export.to_csv(OUT_DIR / 'wp_error_analysis.csv', index=False, encoding='utf-8-sig')

    # Summary of error patterns
    err_by_kel = (
        df.groupby('kelurahan_spasial')
        .agg(n_titik=('kode_anonim', 'count'), ahp_benar=('ahp_sesuai', 'sum'), ent_benar=('entropy_sesuai', 'sum'))
        .reset_index()
    )
    err_by_kel['ahp_oa_pct'] = (100.0 * err_by_kel['ahp_benar'] / err_by_kel['n_titik']).round(2)
    err_by_kel['ent_oa_pct'] = (100.0 * err_by_kel['ent_benar'] / err_by_kel['n_titik']).round(2)

    result = {
        'stage': 'tahap10b_wp_evaluation',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'evaluation_status': 'sementara_menunggu_konfirmasi_foto_manusia_0_dari_101',
        'n_candidates': int(len(df)),
        'actual_class_distribution': {WP_NAMES[c]: int((df['aktual_kode'] == c).sum()) for c in WP_CLASSES},
        'wp_ahp': {
            'metrics': ahp_metrics,
            'predicted_distribution': {WP_NAMES[c]: int((df['wp_ahp_class_code'] == c).sum()) for c in WP_CLASSES},
            'error_distribution': error_dist('wp_ahp_class_code'),
        },
        'wp_entropy': {
            'metrics': ent_metrics,
            'predicted_distribution': {WP_NAMES[c]: int((df['wp_entropy_class_code'] == c).sum()) for c in WP_CLASSES},
            'error_distribution': error_dist('wp_entropy_class_code'),
        },
        'mcnemar_ahp_vs_entropy': mcnemar_wp,
        'error_analysis_summary': {
            'n_ahp_mismatches': int(len(err_df)),
            'n_gps_gt_20m_among_errors': int((err_df['akurasi_gps_m'] > 20.0).sum()),
            'n_c4_veg_among_errors': int((err_df['C4_skor'] == 1).sum()),
            'n_c2_low_among_errors': int((err_df['C2_skor'] <= 2).sum()),
            'by_kelurahan': err_by_kel.to_dict(orient='records'),
            'sample_cases_top5': err_export.head(5).to_dict(orient='records'),
        },
    }
    out_json = OUT_DIR / 'wp_evaluation_summary.json'
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f"[Tahap 10B] WP Eval (n={len(df)}) OK | "
        f"WP-AHP: OA={ahp_metrics['overall_accuracy']:.4f}, Kappa={ahp_metrics['cohen_kappa']:.4f}, "
        f"W-Kappa={ahp_metrics['weighted_kappa_quadratic']:.4f} | "
        f"WP-Entropy: OA={ent_metrics['overall_accuracy']:.4f}, Kappa={ent_metrics['cohen_kappa']:.4f}, "
        f"W-Kappa={ent_metrics['weighted_kappa_quadratic']:.4f} | "
        f"McNemar p={mcnemar_wp['exact_binomial_p']:.4f}"
    )
    return result
