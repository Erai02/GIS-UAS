@echo off
setlocal
cd /d "%~dp0"
echo === MENJALANKAN TAHAP 11 (VERIFIKASI WEBGIS, INSTRUMEN TAHAP 12, QGIS ^& BACKUP) ===
.\.venv\Scripts\python.exe analysis\tahap11\prep_tahap12.py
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
echo.
echo [INFO] Untuk menjalankan server WebGIS interaktif, jalankan: RUN_WEBGIS.bat
exit /b 0
