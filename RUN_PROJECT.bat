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
echo   1. Periksa environment (Python, Node.js, PostgreSQL/PostGIS, QGIS)
echo   2. Jalankan WebGIS lokal (tanpa menghitung ulang pipeline)
echo   3. Jalankan pengujian menyeluruh (Python ^& Node API ^& DB smoke)
echo   4. Jalankan analisis kelompok (Tahap 6-10)
echo   5. Jalankan analisis individual (Tahap 14 berbasis NIM)
echo   6. Buka proyek QGIS final (maps\klojen-peta-final.qgz)
echo   7. Impor validasi narasumber 15 lokasi (Tahap 12)
echo   8. Buat ulang 4 peta A3 final (Tahap 13)
echo   9. Buat paket pengumpulan ^& validasi 5 ZIP final (Tahap 16)
echo   D. Jalankan Demo Verifikasi Langsung Dosen (output terisolasi)
echo   0. Keluar
echo ========================================================================
set "CHOICE="
set /p "CHOICE=Pilih menu [0-9/D]: "
if not defined CHOICE goto END

:DISPATCH
rem Validasi ketat: hanya izinkan 1 karakter [0-9] atau D/d (mencegah injeksi karakter CMD)
echo("%CHOICE%"| findstr /R /I "^\"[0-9D]\"$" >nul 2>&1
if errorlevel 1 (
    echo [PERINGATAN] Pilihan tidak valid. Masukkan satu karakter 0-9 atau D.
    if "%NON_INTERACTIVE%"=="1" exit /b 2
    goto MENU
)

if "%CHOICE%"=="1" goto ENV_CHECK
if "%CHOICE%"=="2" goto RUN_WEB
if "%CHOICE%"=="3" goto RUN_TESTS
if "%CHOICE%"=="4" goto RUN_GROUP
if "%CHOICE%"=="5" goto RUN_IND
if "%CHOICE%"=="6" goto OPEN_QGIS
if "%CHOICE%"=="7" goto IMPORT_T12
if "%CHOICE%"=="8" goto BUILD_MAPS
if "%CHOICE%"=="9" goto BUILD_SUB
if /I "%CHOICE%"=="D" goto RUN_DEMO
if "%CHOICE%"=="0" goto END
goto MENU

:ENV_CHECK
echo [1] Memeriksa environment...
".\.venv\Scripts\python.exe" --version
if errorlevel 1 goto STEP_FAIL
node --version
if errorlevel 1 goto STEP_FAIL
node "web\smoke-db.cjs" --live
if errorlevel 1 goto STEP_FAIL
if exist "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" (
    echo QGIS 3.44 LTR: TERDETEKSI
) else (
    echo QGIS 3.44 LTR: tidak ditemukan pada path default
)
echo [OK] Pemeriksaan environment selesai.
goto AFTER_STEP

:RUN_WEB
echo [2] Menjalankan WebGIS pada http://127.0.0.1:3000 (Tekan Ctrl+C untuk berhenti)...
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
call "%~dp0RUN_INDIVIDUAL.bat"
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
echo [7] Impor validasi 15 lokasi narasumber (Tahap 12)
if "%NON_INTERACTIVE%"=="1" (
    ".\.venv\Scripts\python.exe" "analysis\tahap12\import_validation.py"
    if errorlevel 1 goto STEP_FAIL
    goto AFTER_STEP
)
set "T12FILE="
set /p "T12FILE=Masukkan path file XLSX/CSV jawaban narasumber (kosong untuk cek status): "
if not defined T12FILE (
    ".\.venv\Scripts\python.exe" "analysis\tahap12\import_validation.py"
    if errorlevel 1 goto STEP_FAIL
) else (
    ".\.venv\Scripts\python.exe" "analysis\tahap12\import_validation.py" --input "%T12FILE%" --apply
    if errorlevel 1 goto STEP_FAIL
)
goto AFTER_STEP

:BUILD_MAPS
echo [8] Membuat ulang 4 peta A3 final (PDF + PNG 300 DPI)...
if not exist "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" (
    echo [ERROR] QGIS 3.44 LTR tidak ditemukan pada path default.
    goto STEP_FAIL
)
call "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" "docs\stage13-maps\build_a3_maps.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Empat peta A3 berhasil dibuat ulang.
goto AFTER_STEP

:BUILD_SUB
echo [9] Menyusun paket pengumpulan ^& memvalidasi 5 ZIP final...
".\.venv\Scripts\python.exe" "analysis\tahap16\build_submission.py"
if errorlevel 1 goto STEP_FAIL
echo [OK] Paket pengumpulan ^& 5 ZIP tervalidasi.
goto AFTER_STEP

:RUN_DEMO
echo [D] Menjalankan Demo Live Dosen (C1 +20%%, resolusi 20m, buffer 150m, Queen)...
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
