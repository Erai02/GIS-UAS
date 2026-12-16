@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 11.1: FINALISASI WEBGIS, LAYER SENSITIVITAS POSTGIS, EKSPOR PUBLIK ^& QGIS ===
.\.venv\Scripts\python.exe database\tahap11_1_sensitivitas.py
if errorlevel 1 exit /b %errorlevel%
.\.venv\Scripts\python.exe database\export_webgis_public.py
if errorlevel 1 exit /b %errorlevel%
call "%~dp0database\find_qgis.bat"
if not errorlevel 1 (
    call "%QGIS_PYTHON_BAT%" docs\stage11-qgis\build.py
    if errorlevel 1 exit /b %errorlevel%
)
pushd web
call npm run smoke
if errorlevel 1 (popd & exit /b 1)
call npm test
if errorlevel 1 (popd & exit /b 1)
popd
exit /b 0
