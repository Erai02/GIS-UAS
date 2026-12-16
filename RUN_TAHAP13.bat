@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 13: PEMBUATAN EMPAT PETA A3 FINAL (PDF A3 + PNG 300 DPI + QGIS) ===
call "%~dp0database\find_qgis.bat"
if errorlevel 1 (
    echo [ERROR] PyQGIS tidak ditemukan. Instal QGIS LTR atau set variabel QGIS_PYTHON_BAT.
    exit /b 1
)
call "%QGIS_PYTHON_BAT%" docs\stage13-maps\build_a3_maps.py
exit /b %errorlevel%
