@echo off
setlocal
cd /d "%~dp0"
echo === TAHAP 14: EKSPERIMEN INDIVIDU BERBASIS NIM (SELURUH ANGGOTA) ===
.\.venv\Scripts\python.exe analysis\individual\run_experiment.py %*
if errorlevel 1 exit /b %errorlevel%
.\.venv\Scripts\python.exe -m unittest discover -s analysis\individual\tests -p "test_*.py" -v
exit /b %errorlevel%
