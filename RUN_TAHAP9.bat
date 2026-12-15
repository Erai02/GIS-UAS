@echo off
setlocal
cd /d "%~dp0"
echo === MENJALANKAN TAHAP 9 (MORAN, LISA, FDR, PCA, CLUSTERING + POSTGIS) ===
.\.venv\Scripts\python.exe analysis\tahap9\run.py %*
if errorlevel 1 exit /b %errorlevel%
.\.venv\Scripts\python.exe database\tahap9_integrasi.py
exit /b %errorlevel%
