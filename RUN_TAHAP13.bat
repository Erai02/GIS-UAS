@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 13: PEMBUATAN EMPAT PETA A3 FINAL (PDF A3 + PNG 300 DPI + QGIS) ===
if not exist "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" (
    echo [ERROR] PyQGIS tidak ditemukan di C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat
    exit /b 1
)
call "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" docs\stage13-maps\build_a3_maps.py
exit /b %errorlevel%
