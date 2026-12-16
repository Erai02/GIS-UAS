@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"

set "PYEXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYEXE%" (
    echo [ERROR] Virtual environment .venv belum ada. Jalankan SETUP_PROJECT.bat terlebih dahulu.
    exit /b 1
)

if not exist "individual\members_config.json" (
    if exist "docs\members_config.example.json" (
        if not exist "individual" mkdir "individual"
        copy /Y "docs\members_config.example.json" "individual\members_config.json" >nul
    )
)

rem Jika dipanggil dengan argumen CLI (mis. --member erai atau --all), teruskan langsung
if not "%~1"=="" (
    if /I "%~1"=="--all" (
        "%PYEXE%" "analysis\individual\run_experiment.py"
    ) else (
        "%PYEXE%" "analysis\individual\run_experiment.py" %*
    )
    exit /b %ERRORLEVEL%
)

echo.
echo ========================================================================
echo   EKSPERIMEN INDIVIDU BERBASIS NIM (TAHAP 14)
echo ========================================================================
echo   1. Erai Bagusalim       (NIM *0088)
echo   2. Firman Fadilah Noor  (NIM *0083)
echo   3. Hafiz Fiqul Ahmad    (NIM *0153)
echo   4. Farah Aufa Huwaidah  (NIM *0197)
echo   5. Jalankan semua 4 anggota
echo   0. Kembali / Keluar
echo ========================================================================
set "MCH="
set /p "MCH=Pilih anggota [0-5]: "
if not defined MCH exit /b 0
echo("%MCH%"| findstr /R "^\"[0-5]\"$" >nul 2>&1
if errorlevel 1 (
    echo [PERINGATAN] Pilihan tidak valid.
    exit /b 2
)

if "%MCH%"=="1" "%PYEXE%" "analysis\individual\run_experiment.py" --member erai
if "%MCH%"=="2" "%PYEXE%" "analysis\individual\run_experiment.py" --member firman
if "%MCH%"=="3" "%PYEXE%" "analysis\individual\run_experiment.py" --member hafiz
if "%MCH%"=="4" "%PYEXE%" "analysis\individual\run_experiment.py" --member farah
if "%MCH%"=="5" "%PYEXE%" "analysis\individual\run_experiment.py"
if "%MCH%"=="0" exit /b 0
exit /b %ERRORLEVEL%
