@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 12: INSTRUMEN ^& IMPOR VALIDASI 15 LOKASI NARASUMBER ===
.\.venv\Scripts\python.exe analysis\tahap11\prep_tahap12.py
if errorlevel 1 exit /b %errorlevel%
.\.venv\Scripts\python.exe analysis\tahap12\import_validation.py %*
exit /b %errorlevel%
