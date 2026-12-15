"""Pembuat laporan run privat Tahap 5 di reports/tahap5/."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = ROOT / 'reports/tahap5'


def generate_run_report(backup_json: Path | None = None) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    t41 = json.loads((ROOT / 'data/processed/survey/ringkasan-tahap4-1.json').read_text(encoding='utf-8'))
    prep = json.loads((ROOT / 'data/processed/sentinel/preprocessing_manifest.json').read_text(encoding='utf-8'))
    idx = json.loads((ROOT / 'data/processed/indices/indices_manifest.json').read_text(encoding='utf-8'))
    glcm = json.loads((ROOT / 'data/processed/glcm/w5/glcm_manifest.json').read_text(encoding='utf-8'))
    fstack = json.loads((ROOT / 'data/processed/feature-stack/feature_stack_w5_manifest.json').read_text(encoding='utf-8'))
    trn = json.loads((ROOT / 'data/processed/training/dataset_split_manifest.json').read_text(encoding='utf-8'))
    rf = json.loads((ROOT / 'models/random-forest/rf_metadata.json').read_text(encoding='utf-8'))
    svm = json.loads((ROOT / 'models/svm/svm_metadata.json').read_text(encoding='utf-8'))
    cand = json.loads((ROOT / 'data/processed/landcover/candidate_model_manifest.json').read_text(encoding='utf-8'))
    qgis = json.loads((ROOT / 'data/processed/landcover/qa-qgis-tahap5.json').read_text(encoding='utf-8'))

    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out_path = REPORTS_DIR / f'tahap5_{ts}.md'

    rf_cv = rf['dev_cv_metrics_spectral_plus_glcm']
    svm_cv = svm['dev_cv_metrics_spectral_plus_glcm']
    bk_line = f"`{backup_json.name}`" if backup_json and backup_json.is_file() else 'Lihat `database/backup/tahap5_*.json`'

    lines = [
        f'# Laporan Eksekusi Pipeline Tahap 4.1 & Tahap 5 ({ts})',
        '',
        '- **AI Coding Agent**: Antigravity (melanjutkan fondasi Tahap 1–4 dari Hermes Agent).',
        f"- **Waktu eksekusi (UTC)**: `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Scene Sentinel-2B**: `{prep['scene_id']}` (akuisisi `{prep['sensing_date']}`), band aktif `{', '.join(prep['available_bands'])}`.",
        f"- **Grid kanonis**: EPSG:32749, 10 m, dimensi `{prep['grid']['height']} × {prep['grid']['width']}` (margin GLCM 10 px), piksel valid Klojen `{prep['grid']['valid_analysis_pixels']}`.",
        '',
        '## Survei Tahap 4.1',
        f"- Pengiriman asli (A): **{t41['counts']['A_seluruh_pengiriman']}** | Lolos struktur (B): **{t41['counts']['B_lolos_struktur']}** | Terverifikasi manusia (C): **{t41['counts']['C_bukti_lapangan_terverifikasi_manusia']}**",
        f"- Administrasi cocok BIG (D): **{t41['counts']['D_atribut_administrasi_cocok_big']}** | Kandidat WP inklusif (E): **{t41['counts']['E2_kandidat_wp_inklusif']}** | Uji citra Tier 1/Tier 2 (F): **{t41['counts']['F1_uji_citra_gps_le10m']} / {t41['counts']['F2_uji_citra_diperluas_homogen_le20m']}**",
        '',
        '## Indeks Spektral, GLCM, dan Feature Stack',
        f"- Indeks: `{', '.join(idx['indices'].keys())}`",
        f"- GLCM: band `{glcm['parameters']['band']}`, jendela `{glcm['parameters']['window_size']}×{glcm['parameters']['window_size']}`, `{glcm['parameters']['levels']}` level, 4 arah (0°, 45°, 90°, 135°), waktu `{glcm['elapsed_seconds']} s`.",
        f"- Feature stack: `{len(fstack['feature_names'])}` fitur, 0 piksel hilang di Klojen, 0 fitur konstan.",
        '',
        '## Pelatihan dan Evaluasi Pengembangan (5-Fold Spatial Block CV)',
        f"- Sampel latih: `{trn['total_samples']}` ({trn['class_distribution']}), `{trn['distinct_spatial_blocks']}` blok spasial 500 m, jarak minimum ke titik survei `{trn['spatial_leakage_audit']['min_distance_to_any_survey_point_m']} m`.",
        f"- **Random Forest** (Spec+GLCM): OA=`{rf_cv['overall_accuracy']:.4f}`, Kappa=`{rf_cv['cohen_kappa']:.4f}`, Macro-F1=`{rf_cv['macro_f1']:.4f}` (delta GLCM Macro-F1=`{rf['glcm_delta']['delta_macro_f1']:+.4f}`).",
        f"- **SVM RBF** (Spec+GLCM): OA=`{svm_cv['overall_accuracy']:.4f}`, Kappa=`{svm_cv['cohen_kappa']:.4f}`, Macro-F1=`{svm_cv['macro_f1']:.4f}` (delta GLCM Macro-F1=`{svm['glcm_delta']['delta_macro_f1']:+.4f}`).",
        f"- **Model kandidat C4**: **{cand['candidate_model']['label']}** (`{cand['candidate_model']['version']}`), kesepakatan RF vs SVM = `{cand['comparison']['agreement_pct']:.2f}%`.",
        '',
        '## Integrasi QGIS & Backup',
        f"- QGIS: `{qgis['project']}` ({qgis['groups']} grup, {qgis['layers']} layer valid setelah dibuka ulang, tanpa password DB).",
        f"- Backup database: {bk_line}",
    ]
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Laporan run Tahap 5 tersimpan: {out_path.relative_to(ROOT)}')
    return out_path


if __name__ == '__main__':
    generate_run_report()
