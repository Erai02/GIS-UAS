@echo off
setlocal
cd /d "%~dp0"
echo === MENJALANKAN TAHAP 11 (VERIFIKASI WEBGIS, INSTRUMEN TAHAP 12, QGIS ^& BACKUP) ===
.\.venv\Scripts\python.exe analysis\tahap11\prep_tahap12.py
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
echo.
echo [INFO] Untuk menjalankan server WebGIS interaktif, jalankan: RUN_WEBGIS.bat
exit /b 0
