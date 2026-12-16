@echo off
rem Deteksi dinamis python-qgis-ltr.bat / python-qgis.bat tanpa hardcode versi QGIS.
rem Mengisi variabel QGIS_PYTHON_BAT di lingkungan pemanggil.
if defined QGIS_PYTHON_BAT (
    if exist "%QGIS_PYTHON_BAT%" exit /b 0
)
set "QGIS_PYTHON_BAT="
for /f "delims=" %%I in ('where python-qgis-ltr.bat 2^>nul') do (
    if not defined QGIS_PYTHON_BAT set "QGIS_PYTHON_BAT=%%~I"
)
if defined QGIS_PYTHON_BAT exit /b 0
for /f "delims=" %%I in ('where python-qgis.bat 2^>nul') do (
    if not defined QGIS_PYTHON_BAT set "QGIS_PYTHON_BAT=%%~I"
)
if defined QGIS_PYTHON_BAT exit /b 0
for /d %%D in ("%ProgramFiles%\QGIS*") do (
    if exist "%%~D\bin\python-qgis-ltr.bat" set "QGIS_PYTHON_BAT=%%~D\bin\python-qgis-ltr.bat"
    if not defined QGIS_PYTHON_BAT if exist "%%~D\bin\python-qgis.bat" set "QGIS_PYTHON_BAT=%%~D\bin\python-qgis.bat"
)
if defined QGIS_PYTHON_BAT exit /b 0
for %%D in ("C:\OSGeo4W64" "C:\OSGeo4W") do (
    if exist "%%~D\bin\python-qgis-ltr.bat" set "QGIS_PYTHON_BAT=%%~D\bin\python-qgis-ltr.bat"
    if not defined QGIS_PYTHON_BAT if exist "%%~D\bin\python-qgis.bat" set "QGIS_PYTHON_BAT=%%~D\bin\python-qgis.bat"
)
if defined QGIS_PYTHON_BAT exit /b 0
exit /b 1
