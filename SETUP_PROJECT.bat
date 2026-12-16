@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"

set "NON_INTERACTIVE=0"
if /I "%~1"=="--non-interactive" set "NON_INTERACTIVE=1"

set "FAIL_COUNT=0"
set "WARN_COUNT=0"
set "ST_OS=OK"
set "ST_PY=MISSING"
set "ST_VENV=MISSING"
set "ST_PIP=MISSING"
set "ST_NODE=MISSING"
set "ST_NPM=MISSING"
set "ST_PG=MISSING"
set "ST_POSTGIS=MISSING"
set "ST_QGIS=WARNING"
set "ST_ENV=MISSING"
set "ST_DB=MISSING"
set "ST_DATA=MISSING"
set "ST_MODEL=MISSING"
set "ST_SMOKE=MISSING"

echo ========================================================================
echo   SETUP OTOMATIS PROYEK UAS SIG KECAMATAN KLOJEN - TAHAP 16.2
echo   Idempotent: aman dijalankan ulang tanpa merusak database atau .env
echo ========================================================================
echo.

echo [1/16] Memeriksa arsitektur Windows 10/11 x64...
ver
if /I "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto OS_OK
if /I "%PROCESSOR_ARCHITEW6432%"=="AMD64" goto OS_OK
echo [ERROR] Sistem operasi harus Windows x64.
set "ST_OS=FAIL"
set /a FAIL_COUNT+=1
:OS_OK

echo [2/16] Memeriksa Python yang kompatibel - disarankan Python 3.11...
set "SYS_PY="
py -3.11 -c "import sys; assert sys.version_info >= (3,11)" >nul 2>&1
if not errorlevel 1 (
    set "SYS_PY=py -3.11"
    set "ST_PY=OK - py -3.11"
    goto PY_FOUND
)
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
    set "SYS_PY=python"
    set "ST_PY=OK - python"
    goto PY_FOUND
)
echo [ERROR] Python 3.10/3.11 tidak ditemukan di PATH.
echo         Unduh Python 3.11.9 x64: https://www.python.org/downloads/release/python-3119/
set /a FAIL_COUNT+=1
goto SUMMARY

:PY_FOUND
%SYS_PY% --version

echo [3/16] Memeriksa / membuat virtual environment .venv...
if not exist ".venv\Scripts\python.exe" (
    echo        Membuat virtual environment baru di .venv ...
    %SYS_PY% -m venv ".venv"
    if errorlevel 1 (
        echo [ERROR] Gagal membuat virtual environment .venv.
        set "ST_VENV=FAIL"
        set /a FAIL_COUNT+=1
        goto SUMMARY
    )
)
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "ST_VENV=OK"
"%VENV_PY%" --version

echo [4/16] Memasang dependensi Python sesuai requirements-lock.txt...
"%VENV_PY%" -c "import numpy, pandas, scipy, sklearn, joblib, rasterio, geopandas, pyproj, shapely, skimage, libpysal, esda, psycopg, docx, pptx, openpyxl, pypdf, matplotlib" >nul 2>&1
if not errorlevel 1 (
    echo        Seluruh paket inti Python sudah terpasang pada .venv.
    set "ST_PIP=OK - sudah siap"
    goto PIP_DONE
)
if exist "requirements-lock.txt" (
    "%VENV_PY%" -m pip install --upgrade pip
    "%VENV_PY%" -m pip install -r "requirements-lock.txt"
    if errorlevel 1 (
        echo [WARN] Instalasi lock penuh menemui kendala; mencoba fallback requirements.txt...
        "%VENV_PY%" -m pip install -r "requirements.txt"
    )
) else (
    "%VENV_PY%" -m pip install -r "requirements.txt"
)
"%VENV_PY%" -c "import numpy, pandas, scipy, sklearn, joblib, rasterio, geopandas, pyproj, shapely, skimage, libpysal, esda, psycopg" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Dependensi wajib Python gagal dipasang.
    set "ST_PIP=FAIL"
    set /a FAIL_COUNT+=1
    goto SUMMARY
)
set "ST_PIP=OK - terpasang"
:PIP_DONE

echo [5/16] Memeriksa Node.js...
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js tidak ditemukan di PATH. Instal Node.js LTS versi 20/22: https://nodejs.org/
    set "ST_NODE=MISSING"
    set /a FAIL_COUNT+=1
    goto NPM_DONE
)
node --version
set "ST_NODE=OK"

echo [6/16] Memasang dependensi Node.js via npm ci pada folder web...
if exist "web\node_modules\express\package.json" (
    echo        Dependensi web\node_modules sudah tersedia - idempotent.
    set "ST_NPM=OK - sudah siap"
    goto NPM_DONE
)
pushd "web"
if exist "package-lock.json" (
    call npm ci
) else (
    call npm install
)
set "NPM_RC=%ERRORLEVEL%"
popd
if not "%NPM_RC%"=="0" (
    echo [ERROR] npm ci pada folder web gagal.
    set "ST_NPM=FAIL"
    set /a FAIL_COUNT+=1
) else (
    set "ST_NPM=OK - npm ci"
)
:NPM_DONE

echo [7/16] Memeriksa PostgreSQL melalui PATH / PG_BIN / Program Files / lokal...
"%VENV_PY%" "database\pg_env.py" --check-pg
if errorlevel 1 (
    echo [ERROR] PostgreSQL belum ditemukan. Instal PostgreSQL 16/17 + PostGIS:
    echo         https://www.postgresql.org/download/windows/
    set "ST_PG=MISSING"
    set /a FAIL_COUNT+=1
) else (
    set "ST_PG=OK"
)

echo [8/16] Memeriksa ketersediaan PostGIS pada tahap verifikasi database...
set "ST_POSTGIS=PENDING"

echo [9/16] Memeriksa QGIS secara dinamis...
call "%~dp0database\find_qgis.bat"
if errorlevel 1 (
    echo [WARN] QGIS tidak ditemukan di lokasi standar. WebGIS ^& Python tetap berjalan,
    echo        namun pembuatan ulang peta A3 PyQGIS memerlukan QGIS LTR: https://qgis.org/
    set "ST_QGIS=WARNING - opsional"
    set /a WARN_COUNT+=1
) else (
    echo        QGIS Python: %QGIS_PYTHON_BAT%
    set "ST_QGIS=OK"
)

echo [10/16] Menyiapkan konfigurasi lokal .env ^& individual\members_config.json...
if not exist "individual\members_config.json" (
    if exist "docs\members_config.example.json" (
        if not exist "individual" mkdir "individual"
        copy /Y "docs\members_config.example.json" "individual\members_config.json" >nul
        echo        Disalin docs\members_config.example.json ke individual\members_config.json
    )
)
if exist ".env" (
    echo        File .env lokal sudah ada - dipertahankan tanpa menimpa.
    set "ST_ENV=OK - sudah ada"
) else (
    set "ST_ENV=OK - dibuat oleh setup_db"
)

echo [11-12/16] Menyiapkan database lokal ^& memulihkan dump tanpa owner/ACL...
if not "%ST_PG%"=="OK" (
    set "ST_DB=SKIPPED - PG missing"
    set "ST_POSTGIS=SKIPPED - PG missing"
    goto DB_DONE
)
if "%NON_INTERACTIVE%"=="1" (
    "%VENV_PY%" "database\setup_db.py" --non-interactive
) else (
    "%VENV_PY%" "database\setup_db.py"
)
if errorlevel 1 (
    echo [ERROR] Inisialisasi / restore database PostgreSQL gagal.
    echo         Pastikan service PostgreSQL aktif ^& password superuser benar.
    set "ST_DB=FAIL"
    set "ST_POSTGIS=FAIL"
    set /a FAIL_COUNT+=1
) else (
    set "ST_DB=OK"
    set "ST_POSTGIS=OK"
    if exist ".env" set "ST_ENV=OK"
)
:DB_DONE

echo [13/16] Memeriksa kelengkapan seluruh dataset ^& manifest portabilitas...
"%VENV_PY%" "database\verify_portability.py" --datasets-only >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Beberapa dataset penelitian hilang. Ekstrak UAS_GIS_Full_Portable.zip ke folder proyek.
    "%VENV_PY%" "database\verify_portability.py" --datasets-only
    set "ST_DATA=MISSING"
    set /a FAIL_COUNT+=1
) else (
    echo        Seluruh dataset penelitian lengkap - training, Sentinel-2B, GLCM, C1-C5, WP, LISA, survei.
    set "ST_DATA=OK"
)

echo [14/16] Memeriksa model Machine Learning RF ^& SVM...
"%VENV_PY%" "database\verify_portability.py" --models-only >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Model terlatih RF/SVM hilang atau tidak valid.
    "%VENV_PY%" "database\verify_portability.py" --models-only
    set "ST_MODEL=FAIL"
    set /a FAIL_COUNT+=1
) else (
    echo        Model baseline RF ^& SVM valid - SHA-256 cocok, 16 fitur, siap prediksi.
    set "ST_MODEL=OK"
)

echo [15/16] Menjalankan smoke test WebGIS DB ^& verifikasi portabilitas menyeluruh...
if not "%ST_DB%"=="OK" (
    set "ST_SMOKE=SKIPPED"
    goto SUMMARY
)
if not "%ST_NODE%"=="OK" (
    set "ST_SMOKE=SKIPPED"
    goto SUMMARY
)
node "web\smoke-db.cjs" --live
if errorlevel 1 (
    set "ST_SMOKE=FAIL"
    set /a FAIL_COUNT+=1
    goto SUMMARY
)
"%VENV_PY%" "database\verify_portability.py" >nul
if errorlevel 1 (
    set "ST_SMOKE=FAIL"
    set /a FAIL_COUNT+=1
) else (
    set "ST_SMOKE=OK"
)

:SUMMARY
echo.
echo ========================================================================
echo   [16/16] RINGKASAN STATUS SETUP PROYEK UAS SIG KLOJEN
echo ========================================================================
echo   Windows x64             : %ST_OS%
echo   Python                  : %ST_PY%
echo   Virtual Env .venv       : %ST_VENV%
echo   Dependensi Python       : %ST_PIP%
echo   Node.js                 : %ST_NODE%
echo   Dependensi Web npm ci   : %ST_NPM%
echo   PostgreSQL              : %ST_PG%
echo   PostGIS                 : %ST_POSTGIS%
echo   QGIS                    : %ST_QGIS%
echo   Konfigurasi .env        : %ST_ENV%
echo   Database ^& Restore      : %ST_DB%
echo   Dataset Penelitian      : %ST_DATA%
echo   Model ML RF ^& SVM       : %ST_MODEL%
echo   Smoke Test              : %ST_SMOKE%
echo ========================================================================

if %FAIL_COUNT% GTR 0 (
    echo [GAGAL] Setup belum lengkap - %FAIL_COUNT% komponen wajib gagal atau hilang.
    echo         Lihat PANDUAN_MULAI_CEPAT.md atau docs\panduan-kolaborator.md.
    if "%NON_INTERACTIVE%"=="0" pause
    exit /b 1
)
echo [SUKSES] Setup proyek selesai dan siap digunakan! Peringatan opsional: %WARN_COUNT%
echo          Jalankan RUN_PROJECT.bat untuk membuka menu utama.
if "%NON_INTERACTIVE%"=="0" pause
exit /b 0
