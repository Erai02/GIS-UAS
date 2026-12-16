@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"

set "DIRECT_CHOICE=%~1"
if defined DIRECT_CHOICE (
    set "CHOICE=%DIRECT_CHOICE%"
    set "NON_INTERACTIVE=1"
    goto DISPATCH
)

:MENU
set "NON_INTERACTIVE=0"
echo.
echo ========================================================================
echo   UAS SISTEM INFORMASI GEOGRAFIS - KECAMATAN KLOJEN, KOTA MALANG
echo   Objek #3: Titik Jemput Transportasi Daring (AHP, Entropy, WP, WebGIS)
echo ========================================================================
echo   S. Setup proyek awal / restore database (SETUP_PROJECT.bat)
echo   1. Periksa environment (Python, Node.js, PostgreSQL/PostGIS, QGIS)
echo   2. Jalankan WebGIS lokal (tanpa melatih ulang model / pipeline)
echo   3. Jalankan pengujian menyeluruh (Python ^& Node API ^& DB smoke)
echo   4. Jalankan analisis kelompok (Tahap 6-10)
echo   5. Jalankan analisis individual (pilih Erai / Firman / Hafiz / Farah)
echo   6. Buka proyek QGIS final (maps\klojen-peta-final.qgz)
echo   7. Cek status / impor instrumen validasi (arsip Tahap 12)
echo   8. Buat ulang 4 peta A3 final (Tahap 13)
echo   9. Buat paket pengumpulan ^& validasi 5 ZIP final (Tahap 16)
echo   M. Menu Machine Learning Tutupan Lahan (RUN_TRAINING.bat)
echo   C. Pemeriksaan dataset, model ML, ^& portabilitas proyek
echo   P. Buat / perbarui Full Portable Package ZIP (Tahap 16.2)
echo   D. Jalankan Demo Verifikasi Langsung Dosen (output terisolasi)
echo   0. Keluar
echo ========================================================================
set "CHOICE="
set /p "CHOICE=Pilih menu [0-9/S/M/C/P/D]: "
if not defined CHOICE goto END

:DISPATCH
rem Validasi ketat: hanya izinkan 1 karakter [0-9] atau S/M/C/P/D
echo("%CHOICE%"| findstr /R /I "^\"[0-9SMCPD]\"$" >nul 2>&1
if errorlevel 1 (
    echo [PERINGATAN] Pilihan tidak valid. Masukkan satu karakter 0-9, S, M, C, P, atau D.
    if "%NON_INTERACTIVE%"=="1" exit /b 2
    goto MENU
)

if /I "%CHOICE%"=="S" goto RUN_SETUP
if "%CHOICE%"=="1" goto ENV_CHECK
if "%CHOICE%"=="2" goto RUN_WEB
if "%CHOICE%"=="3" goto RUN_TESTS
if "%CHOICE%"=="4" goto RUN_GROUP
if "%CHOICE%"=="5" goto RUN_IND
if "%CHOICE%"=="6" goto OPEN_QGIS
if "%CHOICE%"=="7" goto IMPORT_T12
if "%CHOICE%"=="8" goto BUILD_MAPS
if "%CHOICE%"=="9" goto BUILD_SUB
if /I "%CHOICE%"=="M" goto RUN_ML
if /I "%CHOICE%"=="C" goto CHECK_PORT
if /I "%CHOICE%"=="P" goto BUILD_PORT
if /I "%CHOICE%"=="D" goto RUN_DEMO
if "%CHOICE%"=="0" goto END
goto MENU

:RUN_SETUP
echo [S] Menjalankan SETUP_PROJECT.bat...
if "%NON_INTERACTIVE%"=="1" (
    call "%~dp0SETUP_PROJECT.bat" --non-interactive
) else (
    call "%~dp0SETUP_PROJECT.bat"
)
if errorlevel 1 goto STEP_FAIL
goto AFTER_STEP

:ENV_CHECK
echo [1] Memeriksa environment...
".\.venv\Scripts\python.exe" --version
if errorlevel 1 goto STEP_FAIL
node --version
if errorlevel 1 goto STEP_FAIL
node "web\smoke-db.cjs" --live
if errorlevel 1 goto STEP_FAIL
".\.venv\Scripts\python.exe" "database\pg_env.py"
call "%~dp0database\find_qgis.bat"
if not errorlevel 1 (
    echo QGIS Python: %QGIS_PYTHON_BAT%
) else (
    echo QGIS: tidak ditemukan pada lokasi standar ^(opsional untuk WebGIS/Python^)
)
echo [OK] Pemeriksaan environment selesai.
goto AFTER_STEP

:RUN_WEB
echo [2] Menjalankan WebGIS pada http://127.0.0.1:3000 ^(Tekan Ctrl+C untuk berhenti^)...
call "%~dp0RUN_WEBGIS.bat"
if errorlevel 1 goto STEP_FAIL
goto AFTER_STEP

:RUN_TESTS
echo [3] Menjalankan seluruh pengujian Python ^& WebGIS API...
".\.venv\Scripts\python.exe" -m unittest discover -s analysis -p "test_*.py"
if errorlevel 1 goto STEP_FAIL
set "PYTHONPATH=database"
".\.venv\Scripts\python.exe" -m unittest discover -s database -p "test_*.py"
if errorlevel 1 goto STEP_FAIL
pushd web
call npm test
set "NODE_RC=%ERRORLEVEL%"
popd
if not "%NODE_RC%"=="0" goto STEP_FAIL
node "web\smoke-db.cjs" --live
if errorlevel 1 goto STEP_FAIL
echo [OK] Seluruh pengujian lulus.
goto AFTER_STEP

:RUN_GROUP
echo [4] Menjalankan analisis kelompok Tahap 6-10...
call "%~dp0RUN_TAHAP6_8.bat"
if errorlevel 1 goto STEP_FAIL
call "%~dp0RUN_TAHAP9.bat"
if errorlevel 1 goto STEP_FAIL
call "%~dp0RUN_TAHAP10.bat"
if errorlevel 1 goto STEP_FAIL
echo [OK] Analisis kelompok Tahap 6-10 selesai.
goto AFTER_STEP

:RUN_IND
echo [5] Menjalankan eksperimen individual Tahap 14...
if "%NON_INTERACTIVE%"=="1" (
    call "%~dp0RUN_INDIVIDUAL.bat" --all
) else (
    call "%~dp0RUN_INDIVIDUAL.bat"
)
if errorlevel 1 goto STEP_FAIL
".\.venv\Scripts\python.exe" "analysis\individual\generate_individual_reports.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Eksperimen dan laporan individual selesai.
goto AFTER_STEP

:OPEN_QGIS
echo [6] Membuka proyek QGIS final...
if not exist "maps\klojen-peta-final.qgz" (
    echo [ERROR] File maps\klojen-peta-final.qgz tidak ditemukan.
    goto STEP_FAIL
)
start "" "maps\klojen-peta-final.qgz"
goto AFTER_STEP

:IMPORT_T12
echo [7] Status instrumen validasi 15 lokasi ^(arsip Tahap 12 - diputuskan tidak dijalankan^)
".\.venv\Scripts\python.exe" "analysis\tahap12\import_validation.py"
if errorlevel 1 goto STEP_FAIL
goto AFTER_STEP

:BUILD_MAPS
echo [8] Membuat ulang 4 peta A3 final ^(PDF + PNG 300 DPI^)...
call "%~dp0database\find_qgis.bat"
if errorlevel 1 (
    echo [ERROR] PyQGIS tidak ditemukan. Instal QGIS LTR atau set variabel QGIS_PYTHON_BAT.
    goto STEP_FAIL
)
call "%QGIS_PYTHON_BAT%" "docs\stage13-maps\build_a3_maps.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Empat peta A3 berhasil dibuat ulang.
goto AFTER_STEP

:BUILD_SUB
echo [9] Menyusun paket pengumpulan ^& memvalidasi 5 ZIP final...
".\.venv\Scripts\python.exe" "analysis\tahap16\build_submission.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Paket pengumpulan ^& 5 ZIP tervalidasi.
goto AFTER_STEP

:RUN_ML
echo [M] Membuka Menu Machine Learning Tutupan Lahan...
if "%NON_INTERACTIVE%"=="1" (
    call "%~dp0RUN_TRAINING.bat" 1
) else (
    call "%~dp0RUN_TRAINING.bat"
)
if errorlevel 1 goto STEP_FAIL
goto AFTER_STEP

:CHECK_PORT
echo [C] Memeriksa kelengkapan dataset, model ML, QGIS relatif, ^& manifest portabilitas...
".\.venv\Scripts\python.exe" "database\verify_portability.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Pemeriksaan dataset, model, ^& portabilitas lulus.
goto AFTER_STEP

:BUILD_PORT
echo [P] Menyusun Full Portable Research Package ^(submission\UAS_GIS_Full_Portable.zip^)...
".\.venv\Scripts\python.exe" "analysis\tahap16\build_portable.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Full Portable Package selesai.
goto AFTER_STEP

:RUN_DEMO
echo [D] Menjalankan Demo Live Dosen ^(C1 +20%%, resolusi 20m, buffer 150m, Queen^)...
call "%~dp0RUN_DEMO_DOSEN.bat" --weight-criterion C1 --weight-delta 20 --buffer-m 150 --resolution-m 20 --spatial-weights queen
if errorlevel 1 goto STEP_FAIL
echo [OK] Demo dosen selesai pada folder terisolasi data\processed\demo_dosen\.
goto AFTER_STEP

:STEP_FAIL
echo [ERROR] Langkah gagal dijalankan dengan kode keluar %ERRORLEVEL%.
if "%NON_INTERACTIVE%"=="1" exit /b 1
pause
goto MENU

:AFTER_STEP
if "%NON_INTERACTIVE%"=="1" exit /b 0
pause
goto MENU

:END
endlocal
exit /b 0
