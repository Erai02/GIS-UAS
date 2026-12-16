@echo off
setlocal
cd /d "%~dp0"
echo === MENJALANKAN TAHAP 10 (EVALUASI AKURASI RF/SVM, MCNEMAR ^& WP) ===
.\.venv\Scripts\python.exe analysis\tahap10\run.py %*
exit /b %errorlevel%
