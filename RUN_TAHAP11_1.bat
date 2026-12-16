@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 11.1: FINALISASI WEBGIS, LAYER SENSITIVITAS POSTGIS, EKSPOR PUBLIK ^& QGIS ===
.\.venv\Scripts\python.exe database\tahap11_1_sensitivitas.py
if errorlevel 1 exit /b %errorlevel%
.\.venv\Scripts\python.exe database\export_webgis_public.py
if errorlevel 1 exit /b %errorlevel%
if exist "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" (
    call "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" docs\stage11-qgis\build.py
    if errorlevel 1 exit /b %errorlevel%
)
pushd web
call npm run smoke
if errorlevel 1 (popd & exit /b 1)
call npm test
if errorlevel 1 (popd & exit /b 1)
popd
exit /b 0
