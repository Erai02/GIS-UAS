"""Tahap 16.2 — Pengujian Clean-Room Penuh untuk submission/UAS_GIS_Full_Portable.zip.

Mengekstrak ZIP ke folder baru berspasi (`D:\\Test GIS Collaborator\\`), membuat `.venv` baru
dari `requirements-lock.txt`, menggunakan database uji terpisah (`uas_gis_klojen_collab_test`)
dengan role uji baru (`klojen_collab_test`), dan menguji seluruh fungsi proyek secara nyata:
  1. Setup pertama kali (`SETUP_PROJECT.bat --non-interactive`)
  2. Setup kedua kali (uji idempotensi)
  3. Restore & verifikasi database + kueri spasial
  4. WebGIS API tests (`npm test`) & live server HTTP endpoints
  5. Pemeriksaan dataset & manifest drift (`verify_portability.py`)
  6. Load & prediksi model pretrained RF & SVM (`RUN_TRAINING.bat`)
  7. Pelatihan ulang RF & SVM terisolasi + verifikasi baseline tetap utuh
  8. Prediksi raster tutupan lahan (87.421 piksel) ke folder eksperimen terisolasi
  9. Analisis GIS: Weighted Product, Moran's I, LISA, PCA, Evaluasi akurasi
 10. Eksperimen individu berbasis NIM (`RUN_INDIVIDUAL.bat --member firman`)
 11. QGIS: buka `maps/klojen-peta-final.qgz` (91/91 layer dari folder uji, 0 ref ke D:\\Project\\GIS)
 12. Demo dosen (`RUN_DEMO_DOSEN.bat`)
 13. Regenerasi 4 peta A3 (`RUN_TAHAP13.bat`)
 14. Regenerasi artikel DOCX + PDF (`build_article.py`)

Database uji dan role uji dibersihkan otomatis di blok `finally` sehingga database aktif
`uas_gis_klojen` TIDAK pernah disentuh.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

ORIG_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ORIG_ROOT / 'database'))
from pg_env import find_qgis_python, resolve_pg_bin  # noqa: E402

ZIP_PATH = ORIG_ROOT / 'submission/UAS_GIS_Full_Portable.zip'
TEST_ROOT = Path(r'D:\Test GIS Collaborator')
TEST_DB = 'uas_gis_klojen_collab_test'
TEST_USER = 'klojen_collab_test'
TEST_PW = 'CollabTest!2026SafePw'
REPORT_PATH = ORIG_ROOT / 'data/processed/cleanroom_tahap16_2_report.json'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run_step(
    name: str,
    cmd: list[str] | str,
    *,
    cwd: Path,
    env: dict[str, str],
    shell: bool = False,
    timeout: int = 600,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    print(f'\n>>> [CLEAN-ROOM] {name} ...', flush=True)
    res = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        shell=shell,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
    )
    elapsed = round(time.perf_counter() - t0, 2)
    ok = res.returncode == 0
    tail_out = '\n'.join(res.stdout.strip().splitlines()[-8:])
    tail_err = '\n'.join(res.stderr.strip().splitlines()[-8:])
    print(f'<<< [{("PASS" if ok else "FAIL")}] {name} ({elapsed}s, rc={res.returncode})', flush=True)
    if not ok:
        print('STDOUT:', tail_out, flush=True)
        print('STDERR:', tail_err, flush=True)
    return {
        'step': name,
        'ok': ok,
        'returncode': res.returncode,
        'elapsed_seconds': elapsed,
        'stdout_tail': tail_out,
        'stderr_tail': tail_err,
    }


def _drop_test_db_and_role(admin_pw: str) -> None:
    try:
        with psycopg.connect(
            host='127.0.0.1', hostaddr='127.0.0.1', port=5432,
            dbname='postgres', user='postgres', password=admin_pw,
            autocommit=True, connect_timeout=5,
        ) as con:
            with con.cursor() as cur:
                cur.execute(
                    'SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()',
                    (TEST_DB,),
                )
                cur.execute(sql.SQL('DROP DATABASE IF EXISTS {}').format(sql.Identifier(TEST_DB)))
                cur.execute(sql.SQL('DROP ROLE IF EXISTS {}').format(sql.Identifier(TEST_USER)))
    except Exception as exc:
        print(f'[WARN] Cleanup test DB warning: {exc}', flush=True)


def run_cleanroom(keep_dir: bool = False) -> dict[str, Any]:
    if not ZIP_PATH.is_file():
        raise FileNotFoundError(f'Portable ZIP tidak ditemukan: {ZIP_PATH}')

    admin_pw_file = ORIG_ROOT / 'data/local-pg/admin.pw'
    admin_pw = os.environ.get('PGADMIN_PASSWORD') or (
        admin_pw_file.read_text(encoding='ascii').strip() if admin_pw_file.is_file() else ''
    )
    pg_bin = resolve_pg_bin(root=ORIG_ROOT)
    qgis_py = find_qgis_python(root=ORIG_ROOT)
    if pg_bin is None:
        raise RuntimeError('PG_BIN tidak ditemukan untuk pengujian clean-room.')

    # Pastikan folder uji bersih sebelum ekstraksi
    if TEST_ROOT.exists():
        shutil.rmtree(TEST_ROOT)
    TEST_ROOT.mkdir(parents=True, exist_ok=True)
    _drop_test_db_and_role(admin_pw)

    steps: list[dict[str, Any]] = []
    t_start = time.perf_counter()

    try:
        # 0. Ekstrak portable ZIP ke D:\Test GIS Collaborator\
        t0 = time.perf_counter()
        with zipfile.ZipFile(ZIP_PATH, 'r') as zf:
            zf.extractall(TEST_ROOT)
        steps.append({
            'step': '00_extract_portable_zip',
            'ok': (TEST_ROOT / 'SETUP_PROJECT.bat').is_file() and (TEST_ROOT / 'models/svm/svm_pipeline.joblib').is_file(),
            'elapsed_seconds': round(time.perf_counter() - t0, 2),
            'target_dir': str(TEST_ROOT),
        })

        # Catat SHA-256 baseline models sebelum pengujian
        rf_sha_before = sha256_file(TEST_ROOT / 'models/random-forest/rf_model.joblib')
        svm_sha_before = sha256_file(TEST_ROOT / 'models/svm/svm_pipeline.joblib')

        # Siapkan environment terisolasi (tanpa venv & tanpa DB asli!)
        clean_env = {
            k: v for k, v in os.environ.items()
            if not k.upper().startswith(('PG', 'VIRTUAL_ENV', 'PYTHONHOME', 'PYTHONPATH'))
        }
        clean_env['PGHOST'] = '127.0.0.1'
        clean_env['PGPORT'] = '5432'
        clean_env['PGDATABASE'] = TEST_DB
        clean_env['PGUSER'] = TEST_USER
        clean_env['PGPASSWORD'] = TEST_PW
        clean_env['PGADMIN_PASSWORD'] = admin_pw
        clean_env['PG_BIN'] = str(pg_bin)
        # Tulis .env lokal dengan nama DB uji terpisah sebelum setup (menguji restore ke DB uji terpisah)
        (TEST_ROOT / '.env').write_text(
            f'PGHOST=127.0.0.1\nPGPORT=5432\nPGDATABASE={TEST_DB}\nPGUSER={TEST_USER}\n'
            f'PGPASSWORD={TEST_PW}\nPORT=3099\nWEBGIS_PORT=3099\nANALYSIS_CRS=EPSG:32749\nPG_BIN={pg_bin}\n',
            encoding='utf-8',
        )

        # 1. Setup pertama kali (membuat .venv baru + pip install -r requirements-lock.txt + npm ci + restore DB uji)
        steps.append(run_step(
            '01_setup_first_run',
            'SETUP_PROJECT.bat --non-interactive',
            cwd=TEST_ROOT,
            env=clean_env,
            shell=True,
            timeout=900,
        ))

        venv_py = str(TEST_ROOT / '.venv/Scripts/python.exe')
        assert Path(venv_py).is_file(), 'Fresh .venv tidak terbentuk di D:\\Test GIS Collaborator!'

        # 2. Setup kedua kali (uji idempotensi)
        steps.append(run_step(
            '02_setup_second_run_idempotent',
            'SETUP_PROJECT.bat --non-interactive',
            cwd=TEST_ROOT,
            env=clean_env,
            shell=True,
            timeout=300,
        ))

        # 3. Verifikasi database uji & pastikan membaca folder uji
        steps.append(run_step(
            '03_verify_restored_db',
            [venv_py, 'database/setup_db.py', '--verify-only'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))

        # 4. Pemeriksaan dataset, model, QGIS, & manifest drift
        steps.append(run_step(
            '04_verify_portability_and_manifest',
            [venv_py, 'database/verify_portability.py'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))

        # 5. WebGIS API tests (npm test) + live HTTP server check
        steps.append(run_step(
            '05_webgis_api_tests',
            'npm test',
            cwd=TEST_ROOT / 'web',
            env=clean_env,
            shell=True,
        ))

        # Live WebGIS HTTP check on isolated port 3099
        t_web = time.perf_counter()
        web_env = dict(clean_env, PORT='3099', WEBGIS_PORT='3099', DISABLE_RATE_LIMIT='1')
        srv = subprocess.Popen(
            ['node', 'server.cjs'],
            cwd=str(TEST_ROOT / 'web'),
            env=web_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        web_ok = False
        web_detail = {}
        try:
            for _ in range(25):
                time.sleep(0.3)
                try:
                    with urllib.request.urlopen('http://127.0.0.1:3099/api/health', timeout=2) as r:
                        h = json.loads(r.read().decode('utf-8'))
                    with urllib.request.urlopen('http://127.0.0.1:3099/api/statistics', timeout=2) as r:
                        st = json.loads(r.read().decode('utf-8'))
                    with urllib.request.urlopen('http://127.0.0.1:3099/api/recommendations', timeout=2) as r:
                        rc = json.loads(r.read().decode('utf-8'))
                    web_ok = bool(h.get('ok') and st.get('jumlah_kelurahan') == 11 and len(rc.get('features', [])) == 15)
                    web_detail = {'health_ok': h.get('ok'), 'kelurahan': st.get('jumlah_kelurahan'), 'candidates': len(rc.get('features', []))}
                    break
                except Exception:
                    continue
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=5)
            except Exception:
                srv.kill()
        steps.append({
            'step': '06_webgis_live_http_endpoints',
            'ok': web_ok,
            'elapsed_seconds': round(time.perf_counter() - t_web, 2),
            'detail': web_detail,
        })

        # 6. Load & predict pretrained RF & SVM via RUN_TRAINING.bat
        steps.append(run_step('07_ml_check_rf_pretrained', 'RUN_TRAINING.bat 2', cwd=TEST_ROOT, env=clean_env, shell=True))
        steps.append(run_step('08_ml_check_svm_pretrained', 'RUN_TRAINING.bat 3', cwd=TEST_ROOT, env=clean_env, shell=True))

        # 7. Retrain RF & SVM ke folder terisolasi + verifikasi baseline tetap identik
        steps.append(run_step(
            '09_ml_retrain_rf_isolated',
            [venv_py, 'analysis/remote_sensing/ml_cli.py', 'retrain-rf', '--quick'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))
        steps.append(run_step(
            '10_ml_retrain_svm_isolated',
            [venv_py, 'analysis/remote_sensing/ml_cli.py', 'retrain-svm', '--quick'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))
        rf_sha_after = sha256_file(TEST_ROOT / 'models/random-forest/rf_model.joblib')
        svm_sha_after = sha256_file(TEST_ROOT / 'models/svm/svm_pipeline.joblib')
        steps.append({
            'step': '11_baseline_models_untouched_after_retrain',
            'ok': (rf_sha_before == rf_sha_after) and (svm_sha_before == svm_sha_after),
            'rf_unchanged': rf_sha_before == rf_sha_after,
            'svm_unchanged': svm_sha_before == svm_sha_after,
        })

        # 8. Prediksi raster tutupan lahan (87.421 piksel) memakai model hasil retrain terbaru ke folder eksperimen
        steps.append(run_step(
            '12_ml_predict_raster_isolated',
            [venv_py, 'analysis/remote_sensing/ml_cli.py', 'predict-raster', '--model', 'both', '--source', 'latest-retrained'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))
        steps.append(run_step('13_ml_restore_baseline', 'RUN_TRAINING.bat B', cwd=TEST_ROOT, env=clean_env, shell=True))

        # 9. Analisis GIS inti: WP, Moran's I, LISA, PCA, Evaluasi akurasi (verifikasi membaca dari TEST_ROOT!)
        steps.append(run_step(
            '14_gis_wp_calculation',
            [venv_py, 'analysis/weighted_product/calculate.py'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))
        steps.append(run_step(
            '15_gis_moran_global',
            [venv_py, 'analysis/spatial_statistics/moran_global.py'],
            cwd=TEST_ROOT,
            env=clean_env,
            timeout=300,
        ))
        steps.append(run_step(
            '16_gis_lisa_and_fdr',
            [venv_py, 'analysis/spatial_statistics/lisa.py'],
            cwd=TEST_ROOT,
            env=clean_env,
            timeout=300,
        ))
        steps.append(run_step(
            '17_gis_pca_clustering',
            [venv_py, 'analysis/spatial_statistics/pca.py'],
            cwd=TEST_ROOT,
            env=clean_env,
        ))
        steps.append(run_step(
            '18_gis_accuracy_evaluation_lc_and_wp',
            [venv_py, '-c', (
                "import subprocess, sys\n"
                "for s in ('analysis/evaluation/landcover.py', 'analysis/evaluation/weighted_product.py'):\n"
                "    rc = subprocess.call([sys.executable, s])\n"
                "    assert rc == 0, s\n"
            )],
            cwd=TEST_ROOT,
            env=clean_env,
        ))

        # 10. Eksperimen individu (Firman *0083) di folder clean-room
        steps.append(run_step(
            '19_individual_experiment_firman',
            'RUN_INDIVIDUAL.bat --member firman --force',
            cwd=TEST_ROOT,
            env=clean_env,
            shell=True,
            timeout=300,
        ))

        # 11. Demo dosen terisolasi
        steps.append(run_step(
            '20_demo_dosen',
            'RUN_DEMO_DOSEN.bat --weight-criterion C1 --weight-delta 20 --buffer-m 150 --resolution-m 20 --spatial-weights queen',
            cwd=TEST_ROOT,
            env=clean_env,
            shell=True,
        ))

        # 12. QGIS: buka klojen-peta-final.qgz & pastikan 91/91 layer valid dari D:\Test GIS Collaborator\
        if qgis_py:
            qgz_check_py = TEST_ROOT / '_check_qgz_cleanroom.py'
            qgz_check_py.write_text(
                "import os, pathlib\n"
                "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
                "from qgis.core import QgsApplication, QgsProject\n"
                "app = QgsApplication([], False); app.initQgis()\n"
                "p = QgsProject.instance()\n"
                "qgz = pathlib.Path(r'D:\\Test GIS Collaborator\\maps\\klojen-peta-final.qgz')\n"
                "ok = p.read(str(qgz))\n"
                "ls = list(p.mapLayers().values())\n"
                "bad = [l.name() for l in ls if not l.isValid()]\n"
                "orig_leaks = [l.source() for l in ls if 'project/gis' in l.source().lower() or 'project\\\\gis' in l.source().lower()]\n"
                "print(f'QGIS clean-room: read={ok}, total={len(ls)}, valid={len(ls)-len(bad)}, orig_leaks={len(orig_leaks)}')\n"
                "app.exitQgis()\n"
                "assert ok and not bad and not orig_leaks\n",
                encoding='utf-8',
            )
            steps.append(run_step(
                '21_qgis_open_final_project_91_layers',
                f'"{qgis_py}" "{qgz_check_py}"',
                cwd=TEST_ROOT,
                env=clean_env,
                shell=True,
            ))
            qgz_check_py.unlink(missing_ok=True)

            # 13. Regenerasi 4 peta A3 di folder clean-room
            steps.append(run_step(
                '22_regenerate_4_a3_maps',
                'RUN_TAHAP13.bat',
                cwd=TEST_ROOT,
                env=clean_env,
                shell=True,
                timeout=300,
            ))
        else:
            steps.append({'step': '21_qgis_open_final_project_91_layers', 'ok': False, 'skipped': True, 'reason': 'QGIS tidak tersedia'})
            steps.append({'step': '22_regenerate_4_a3_maps', 'ok': False, 'skipped': True, 'reason': 'QGIS tidak tersedia'})

        # 14. Regenerasi artikel ilmiah DOCX + PDF via Word COM di folder clean-room
        steps.append(run_step(
            '23_regenerate_article_docx_pdf',
            [venv_py, 'analysis/tahap15/build_article.py'],
            cwd=TEST_ROOT,
            env=clean_env,
            timeout=180,
        ))

        # 15. Unit test Python (seluruh modul analisis penelitian aktif) & Database di folder clean-room
        steps.append(run_step(
            '24_python_research_unit_tests',
            [venv_py, '-c', (
                "import subprocess, sys\n"
                "cmds = [\n"
                "    [sys.executable, '-m', 'unittest', 'discover', '-s', 'analysis/remote_sensing', '-p', 'test_*.py'],\n"
                "    [sys.executable, '-m', 'unittest', 'analysis/survey/test_tahap4_1.py'],\n"
                "    [sys.executable, '-m', 'unittest', 'discover', '-s', 'analysis/weighted_product', '-p', 'test_*.py'],\n"
                "    [sys.executable, '-m', 'unittest', 'discover', '-s', 'analysis/individual', '-p', 'test_*.py'],\n"
                "    [sys.executable, '-m', 'unittest', 'discover', '-s', 'analysis/tahap12', '-p', 'test_*.py'],\n"
                "]\n"
                "for c in cmds:\n"
                "    rc = subprocess.call(c)\n"
                "    assert rc == 0, f'Failed: {c}'\n"
            )],
            cwd=TEST_ROOT,
            env=clean_env,
            timeout=300,
        ))
        db_test_env = dict(clean_env, PYTHONPATH=str(TEST_ROOT / 'database'))
        steps.append(run_step(
            '25_database_unit_tests',
            [venv_py, '-m', 'unittest', 'discover', '-s', 'database', '-p', 'test_*.py'],
            cwd=TEST_ROOT,
            env=db_test_env,
        ))

    finally:
        _drop_test_db_and_role(admin_pw)
        if not keep_dir and TEST_ROOT.exists():
            shutil.rmtree(TEST_ROOT, ignore_errors=True)

    passed = sum(1 for s in steps if s.get('ok'))
    failed = [s['step'] for s in steps if not s.get('ok')]
    report = {
        'stage': 'tahap16_2_cleanroom_verification',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'portable_zip': ZIP_PATH.relative_to(ORIG_ROOT).as_posix(),
        'portable_zip_sha256': sha256_file(ZIP_PATH),
        'cleanroom_dir': str(TEST_ROOT),
        'isolated_test_db': TEST_DB,
        'isolated_test_user': TEST_USER,
        'pg_bin_used': str(pg_bin),
        'qgis_python_used': str(qgis_py) if qgis_py else None,
        'total_elapsed_seconds': round(time.perf_counter() - t_start, 2),
        'steps_total': len(steps),
        'steps_passed': passed,
        'steps_failed': failed,
        'all_passed': len(failed) == 0,
        'steps': steps,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'\n=== CLEAN-ROOM SUMMARY: {passed}/{len(steps)} PASSED (failed={failed}) ===')
    if failed:
        sys.exit(1)
    return report


if __name__ == '__main__':
    keep = '--keep' in sys.argv
    run_cleanroom(keep_dir=keep)
