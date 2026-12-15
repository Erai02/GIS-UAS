@echo off
setlocal
cd /d "%~dp0"
echo ====================================================================
echo  PIPELINE GABUNGAN TAHAP 9, 10, DAN 11 (+ PERSIAPAN TAHAP 12)
echo ====================================================================
.\.venv\Scripts\python.exe analysis\tahap11\run.py %*
exit /b %errorlevel%
