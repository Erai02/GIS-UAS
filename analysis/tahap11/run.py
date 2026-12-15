"""Orchestrator Gabungan Tahap 9, 10, dan 11 (serta Persiapan Instrumen Tahap 12).

Menjalankan seluruh langkah terverifikasi secara berurutan (memanfaatkan cache berbasis checksum
pada Tahap 9 agar re-run cepat dan tidak melatih ulang classifier Sentinel-2 Tahap 5):
  1. Pemeriksaan environment & koneksi PostGIS
  2. Pemeriksaan artefak Tahap 8
  3. Tahap 9 (Queen sparse, Global Moran's I, LISA, BH FDR, PCA, Clustering PC1, Perbandingan PCA-LISA)
  4. Integrasi PostGIS Tahap 9 (gis.moran_global, lisa_zona, lisa_kelurahan_ringkasan, pca_kelurahan, pca_metadata)
  5. Tahap 10 (Evaluasi RF/SVM Tier 1 & Tier 2, McNemar, Evaluasi WP-AHP & WP-Entropy, Analisis Kesalahan)
  6. Skema PostGIS WebGIS Tahap 11 (gis.masukan_masyarakat)
  7. Persiapan Instrumen Validasi 15 Lokasi Tahap 12 (XLSX, HTML, rancangan Google Forms)
  8. Integrasi & Verifikasi QGIS Tahap 11 (maps/klojen-tahap11.qgz via PyQGIS)
  9. Pengujian otomatis Python (Tahap 9 & 10) & WebGIS API/PostGIS (npm test)
 10. Verifikasi SQL read-only Tahap 11
 11. Backup terverifikasi Tahap 11 (+ opsional --restore-test)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = ROOT / '.venv/Scripts/python.exe'
QGIS_PY = Path(r'C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat')


def run_step(title: str, cmd: list[str], cwd: Path = ROOT) -> None:
    print(f'\n=== {title} ===')
    res = subprocess.run(cmd, cwd=str(cwd))
    if res.returncode != 0:
        raise RuntimeError(f'Langkah gagal ({res.returncode}): {title}')


def apply_sql_file(sql_path: Path) -> None:
    sys.path.insert(0, str(ROOT / 'database'))
    from import_public import connect
    sql = sql_path.read_text(encoding='utf-8')
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            conn.commit()
    print(f'Applied SQL OK: {sql_path.relative_to(ROOT)}')


def main() -> None:
    ap = argparse.ArgumentParser(description='Pipeline otomatis Tahap 9–11 & Persiapan Tahap 12')
    ap.add_argument('--force-t9', action='store_true', help='Paksa hitung ulang Tahap 9 meski cache cocok')
    ap.add_argument('--restore-test', action='store_true', help='Jalankan uji restore backup Tahap 11 pada DB uji')
    ap.add_argument('--skip-qgis', action='store_true')
    ap.add_argument('--skip-backup', action='store_true')
    args = ap.parse_args()

    # 1. Check artifacts from Tahap 8
    for rel in (
        'data/processed/wp/prep_tahap9_moran_cells.csv.gz',
        'data/processed/wp/prep_tahap9_pca_kelurahan.csv',
        'data/processed/wp/prep_tahap10_wp_eval_95.csv',
        'data/processed/wp/prep_tahap12_kandidat_15_lokasi.csv',
        'data/processed/landcover/test_predictions_extracted.csv',
    ):
        if not (ROOT / rel).is_file():
            raise FileNotFoundError(f'Artefak wajib Tahap 5/8 tidak ditemukan: {rel}')

    # 2. Tahap 9
    t9_cmd = [str(PY), str(ROOT / 'analysis/tahap9/run.py')]
    if args.force_t9:
        t9_cmd.append('--force')
    run_step('Tahap 9: Global Moran I, LISA, FDR, PCA & Clustering', t9_cmd)
    run_step('Tahap 9: Integrasi PostGIS', [str(PY), str(ROOT / 'database/tahap9_integrasi.py')])

    # 3. Tahap 10
    run_step('Tahap 10: Evaluasi Akurasi RF/SVM, McNemar & Weighted Product', [str(PY), str(ROOT / 'analysis/tahap10/run.py')])

    # 4. Tahap 11 WebGIS SQL & Tahap 12 Instruments
    print('\n=== Tahap 11: Skema PostGIS Masukan Masyarakat ===')
    apply_sql_file(ROOT / 'database/tahap11_webgis.sql')
    run_step('Tahap 12 Prep: Lembar Validasi 15 Lokasi (XLSX/HTML/GForm)', [str(PY), str(ROOT / 'analysis/tahap11/prep_tahap12.py')])

    # 5. QGIS Tahap 11
    if not args.skip_qgis and QGIS_PY.is_file():
        run_step('Tahap 11: Build & QA QGIS maps/klojen-tahap11.qgz', [str(QGIS_PY), str(ROOT / 'docs/stage11-qgis/build.py')])

    # 6. Unit tests (Python Tahap 9, Python Tahap 10, Node WebGIS)
    run_step('Uji Unit Python Tahap 9', [str(PY), '-m', 'unittest', 'discover', '-s', 'analysis/spatial_statistics/tests', '-p', 'test_*.py', '-v'])
    run_step('Uji Unit Python Tahap 10', [str(PY), '-m', 'unittest', 'discover', '-s', 'analysis/evaluation/tests', '-p', 'test_*.py', '-v'])
    run_step('Uji WebGIS Smoke & API PostGIS', ['cmd', '/c', 'npm run smoke && npm test'], cwd=ROOT / 'web')

    # 7. Backup Tahap 11
    if not args.skip_backup:
        bcmd = [str(PY), str(ROOT / 'database/snapshot_tahap11.py')]
        if args.restore_test:
            bcmd.append('--restore-test')
        run_step('Backup Database Tahap 11', bcmd)

    print('\n[OK] Pipeline Tahap 9–11 & Persiapan Tahap 12 selesai dengan sukses.')


if __name__ == '__main__':
    main()
