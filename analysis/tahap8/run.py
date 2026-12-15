"""Launcher Gabungan & Per-Tahap untuk Tahap 6, 7, dan 8 (dengan checkpoint & opsi --stage / --force / --restore-test)."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_step(label: str, cmd: list[str]) -> None:
    print(f'Tahap 6-8 | {label}', flush=True)
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0:
        raise RuntimeError(f'Langkah gagal (kode {res.returncode}): {label}')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--stage', choices=['6', '7', '8', 'all'], default='all')
    ap.add_argument('--force', action='store_true', help='Paksa hitung ulang raster kriteria tanpa cache')
    ap.add_argument('--restore-test', action='store_true', help='Jalankan uji pemulihan nyata ke DB uji terpisah saat backup')
    args = ap.parse_args()

    py = sys.executable
    if Path(sys.prefix).resolve() != (ROOT / '.venv').resolve():
        sys.exit('Gunakan virtual environment proyek (.venv).')

    force_flag = ['--force'] if args.force else []

    run_step('1. Pemeriksaan environment', [py, 'docs/cek-environment.py'])
    run_step('2. Verifikasi prasyarat DB & artefak Tahap 5', [py, 'analysis/tahap5/verify.py'])

    if args.stage in ('6', 'all'):
        run_step('3–11. Grid kanonis, C1–C5, reklasifikasi & validasi Tahap 6', [py, 'analysis/criteria/validate.py', *force_flag])

    if args.stage in ('7', 'all'):
        run_step('12–14. Pembacaan AHP, perhitungan Shannon Entropy & perbandingan bobot Tahap 7', [py, 'analysis/weighting/comparison.py'])

    if args.stage in ('8', 'all'):
        run_step('15–16. Perhitungan Weighted Product S & V (AHP & Entropy)', [py, 'analysis/weighted_product/calculate.py'])
        run_step('17. Klasifikasi 3 kelas kesesuaian (Equal Interval baseline tetap)', [py, 'analysis/weighted_product/classification.py'])
        run_step('18. Analisis sensitivitas 10 skenario OAT ±20%', [py, 'analysis/weighted_product/sensitivity.py'])
        run_step('19a. Perbandingan spasial WP-AHP vs WP-Entropy', [py, 'analysis/weighted_product/comparison.py'])
        run_step('19b. Persiapan Tahap 9 (Moran/PCA), Tahap 10 (Evaluasi WP) & Tahap 12 (15 Lokasi)', [py, 'analysis/weighted_product/evaluation_prep.py'])
        run_step('20. Visualisasi aktual Tahap 6–8 (19 grafik/peta)', [py, 'analysis/tahap8/visualisasi.py'])
        run_step('21. Integrasi PostGIS Tahap 8 & ekspor WebGIS EPSG:4326', [py, 'database/tahap8_integrasi.py'])
        run_step('22. Pembuatan & verifikasi proyek QGIS Tahap 8', ['powershell.exe', '-NoProfile', '-File', 'docs/stage8-qgis/build.ps1'])
        run_step('23a. Verifikasi SQL read-only Tahap 8', [py, 'analysis/tahap8/verify.py'])
        run_step('23b. Pengujian otomatis Tahap 6 (kriteria)', [py, '-m', 'unittest', 'discover', '-s', 'analysis/criteria', '-p', 'test_*.py', '-v'])
        run_step('23c. Pengujian otomatis Tahap 7 (bobot AHP/Entropy/NIM)', [py, '-m', 'unittest', 'discover', '-s', 'analysis/weighting', '-p', 'test_*.py', '-v'])
        run_step('23d. Pengujian otomatis Tahap 8 (WP/sensitivitas/DB/QGIS)', [py, '-m', 'unittest', 'discover', '-s', 'analysis/weighted_product', '-p', 'test_*.py', '-v'])
        run_step('24. Laporan run Tahap 6–8', [py, 'analysis/tahap8/laporan.py'])
        run_step('25. Backup database Tahap 8', [py, 'database/snapshot_tahap8.py'] + (['--restore-test'] if args.restore_test else []))

    print(f'=== PIPELINE TAHAP {args.stage.upper()} SELESAI SUKSES ===', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'ERROR PIPELINE TAHAP 6-8: {exc}', file=sys.stderr)
        sys.exit(1)
