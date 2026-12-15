"""Launcher Pipeline Tahap 4.1 & Tahap 5 (18 langkah bercheckpoint + opsi --force & --restore-test).

Tidak berhenti total hanya karena konfirmasi foto manusia atau GPS track asli belum tersedia.
Setiap proses komputasi mahal (preprocessing, GLCM, feature stack, training, model RF/SVM, prediksi)
memanfaatkan validasi checksum SHA-256 sehingga artefak valid tidak dihitung ulang kecuali --force.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_step(label: str, cmd: list[str], required: bool = True) -> bool:
    print(f'Tahap 5 | {label}', flush=True)
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0:
        msg = f'Langkah gagal (kode {res.returncode}): {label}'
        if required:
            raise RuntimeError(msg)
        print(f'[PERINGATAN] {msg} — pipeline dilanjutkan karena langkah opsional.', flush=True)
        return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--force', action='store_true', help='Paksa hitung ulang seluruh langkah komputasi meskipun cache valid')
    ap.add_argument('--restore-test', action='store_true', help='Jalankan uji pemulihan nyata ke database uji terpisah saat backup')
    ap.add_argument('--decisions', type=str, default='', help='Opsional: path CSV/XLSX keputusan manusia untuk diterapkan sebelum Tahap 4.1')
    args = ap.parse_args()

    py = sys.executable
    if Path(sys.prefix).resolve() != (ROOT / '.venv').resolve():
        sys.exit('Gunakan virtual environment proyek (.venv).')

    force_flag = ['--force'] if args.force else []

    # 1. Environment check
    run_step('1. Pemeriksaan environment', [py, 'docs/cek-environment.py'])
    # 2–3. Optional human decisions import + Tahap 4.1 survey validation & PostGIS sync
    if args.decisions:
        run_step('2a. Impor keputusan validasi manusia', [py, 'analysis/survey/apply_decisions.py', '--input', args.decisions, '--apply'])
    run_step('2. Validasi survei multidimensi Tahap 4.1, HTML, Excel & garis urutan', [py, 'analysis/survey/tahap4_1.py'])
    run_step('3. Sinkronisasi validasi Tahap 4.1 ke PostGIS', [py, 'database/tahap4_1_validasi.py'])
    # 4–6. Sentinel-2 validation, SWIR acquisition, preprocessing & composites
    run_step('4–6. Validasi Sentinel-2, preprocessing, dan komposit TCC/FCC', [py, 'analysis/remote_sensing/preprocessing.py', *force_flag])
    # 7. Spectral indices
    run_step('7. Perhitungan indeks spektral (NDVI, NDBI, NDWI)', [py, 'analysis/remote_sensing/spectral_indices.py', *force_flag])
    # 8. GLCM 5x5
    run_step('8. Ekstraksi tekstur GLCM 5x5 (band B08)', [py, 'analysis/remote_sensing/glcm.py', '--window', '5', *force_flag])
    # 9. Feature stack
    run_step('9. Penyusunan feature stack 10 m', [py, 'analysis/remote_sensing/feature_stack.py', '--window', '5', *force_flag])
    # 10. Training samples & spatial split
    run_step('10. Penyiapan & validasi sampel pelatihan independen', [py, 'analysis/remote_sensing/training_samples.py', '--window', '5', *force_flag])
    # 11. Random Forest
    run_step('11. Pelatihan Random Forest + Spatial Block CV + ablasi GLCM', [py, 'analysis/remote_sensing/random_forest.py', *force_flag])
    # 12. SVM
    run_step('12. Pelatihan SVM (RBF Pipeline) + Spatial Block CV + ablasi GLCM', [py, 'analysis/remote_sensing/svm.py', *force_flag])
    # 13. Raster prediction & candidate selection + Tahap 10 prep
    run_step('13a. Prediksi raster tutupan lahan RF & SVM serta model kandidat', [py, 'analysis/remote_sensing/predict.py', '--window', '5', *force_flag])
    run_step('13b. Persiapan evaluasi Tahap 10 (ekstraksi titik uji terkunci)', [py, 'analysis/remote_sensing/evaluation.py'])
    # 14. PostGIS landcover integration
    run_step('14. Integrasi poligon tutupan lahan kandidat ke PostGIS', [py, 'database/tahap5_tutupan_lahan.py'])
    # 15. QGIS Tahap 5 project
    run_step('15. Pembuatan & verifikasi proyek QGIS Tahap 5', ['powershell.exe', '-NoProfile', '-File', 'docs/stage5-qgis/build.ps1'])
    # 16. Visualizations & automated verification + tests
    run_step('16a. Pembuatan visualisasi aktual Tahap 5', [py, 'analysis/tahap5/visualisasi.py'])
    run_step('16b. Verifikasi SQL read-only & manifest Tahap 5', [py, 'analysis/tahap5/verify.py'])
    run_step('16c. Pengujian otomatis Tahap 4.1 & Tahap 5', [py, '-m', 'unittest', 'discover', '-s', 'analysis/remote_sensing', '-p', 'test_*.py', '-v'])
    run_step('16d. Pengujian otomatis validasi survei Tahap 4.1', [py, '-m', 'unittest', 'discover', '-s', 'analysis/survey', '-p', 'test_tahap4_1.py', '-v'])
    # 17–18. Backup & Run report
    bk_before = set((ROOT / 'database/backup').glob('tahap5_*.json'))
    run_step('17. Backup database Tahap 5', [py, 'database/snapshot_tahap5.py'] + (['--restore-test'] if args.restore_test else []))
    bk_new = sorted(set((ROOT / 'database/backup').glob('tahap5_*.json')) - bk_before)
    run_step('18. Pembuatan laporan run Tahap 5', [py, 'analysis/tahap5/laporan.py'])
    print('=== PIPELINE TAHAP 4.1 & TAHAP 5 SELESAI SUKSES ===', flush=True)
    if bk_new:
        print(f'Backup terbaru: {bk_new[-1].relative_to(ROOT)}', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'ERROR PIPELINE TAHAP 5: {exc}', file=sys.stderr)
        sys.exit(1)
