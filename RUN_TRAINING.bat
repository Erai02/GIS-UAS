@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"

set "PYEXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYEXE%" (
    echo [ERROR] Virtual environment .venv belum tersedia. Jalankan SETUP_PROJECT.bat terlebih dahulu.
    exit /b 1
)

set "DIRECT_CHOICE=%~1"
if not "%DIRECT_CHOICE%"=="" (
    set "CHOICE=%DIRECT_CHOICE%"
    set "NON_INTERACTIVE=1"
    goto DISPATCH
)

:MENU
set "NON_INTERACTIVE=0"
echo.
echo ========================================================================
echo   MENU MACHINE LEARNING TUTUPAN LAHAN - SENTINEL-2B + GLCM 5x5
echo   Mode default menggunakan model baseline terlatih tanpa menimpa
echo ========================================================================
echo   1.  Periksa dataset training ^& integritas raster
echo   2.  Periksa model Random Forest - SHA-256 ^& uji prediksi
echo   3.  Periksa model SVM - SHA-256 ^& uji prediksi
echo   4.  Gunakan model Random Forest yang sudah dilatih
echo   5.  Gunakan model SVM yang sudah dilatih - baseline penelitian
echo   6.  Latih ulang Random Forest ke folder terisolasi models\retrained\
echo   7.  Latih ulang SVM ke folder terisolasi models\retrained\
echo   8.  Latih ulang kedua model RF ^& SVM ke folder terisolasi
echo   9.  Prediksi raster tutupan lahan ke folder eksperimen terisolasi
echo   10. Evaluasi model ^& confusion matrix - CV ^& uji lapangan sementara
echo   11. Bandingkan Random Forest vs SVM
echo   12. Bangun ulang dataset training dari sumber penelitian
echo   13. Jalankan pipeline Sentinel-2 ^& GLCM lengkap
echo   B.  Kembalikan konfigurasi aktif ke baseline penelitian tahap5-svm-v1
echo   0.  Keluar
echo ========================================================================
set "CHOICE="
set /p "CHOICE=Pilih menu [0-13/B]: "
if not defined CHOICE goto END

:DISPATCH
rem Validasi ketat: hanya izinkan angka 0-13 atau B/b
echo("%CHOICE%"| findstr /R /I "^\"[0-9]\"$ ^\"1[0-3]\"$ ^\"B\"$" >nul 2>&1
if errorlevel 1 (
    echo [PERINGATAN] Pilihan tidak valid. Masukkan angka 0-13 atau B.
    if "%NON_INTERACTIVE%"=="1" exit /b 2
    goto MENU
)

if "%CHOICE%"=="1"  goto M1
if "%CHOICE%"=="2"  goto M2
if "%CHOICE%"=="3"  goto M3
if "%CHOICE%"=="4"  goto M4
if "%CHOICE%"=="5"  goto M5
if "%CHOICE%"=="6"  goto M6
if "%CHOICE%"=="7"  goto M7
if "%CHOICE%"=="8"  goto M8
if "%CHOICE%"=="9"  goto M9
if "%CHOICE%"=="10" goto M10
if "%CHOICE%"=="11" goto M11
if "%CHOICE%"=="12" goto M12
if "%CHOICE%"=="13" goto M13
if /I "%CHOICE%"=="B" goto MB
if "%CHOICE%"=="0"  goto END
goto MENU

:M1
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" check-dataset
goto CHECK_RC

:M2
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" check-rf
goto CHECK_RC

:M3
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" check-svm
goto CHECK_RC

:M4
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" use-rf
goto CHECK_RC

:M5
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" use-svm
goto CHECK_RC

:M6
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" retrain-rf
goto CHECK_RC

:M7
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" retrain-svm
goto CHECK_RC

:M8
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" retrain-both
goto CHECK_RC

:M9
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" predict-raster --model both --source baseline
goto CHECK_RC

:M10
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" evaluate
goto CHECK_RC

:M11
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" compare
goto CHECK_RC

:M12
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" rebuild-dataset
goto CHECK_RC

:M13
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" full-sentinel-glcm
goto CHECK_RC

:MB
"%PYEXE%" "analysis\remote_sensing\ml_cli.py" restore-baseline
goto CHECK_RC

:CHECK_RC
set "STEP_RC=%ERRORLEVEL%"
if not "%STEP_RC%"=="0" goto STEP_FAIL
echo [OK] Operasi Machine Learning selesai.
if "%NON_INTERACTIVE%"=="1" exit /b 0
pause
goto MENU

:STEP_FAIL
echo [ERROR] Operasi Machine Learning gagal dengan kode keluar %STEP_RC%.
if "%NON_INTERACTIVE%"=="1" exit /b %STEP_RC%
pause
goto MENU

:END
endlocal
exit /b 0
