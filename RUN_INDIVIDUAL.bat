@echo off
setlocal
cd /d "%~dp0"
echo === LAUNCHER EKSPERIMEN INDIVIDU (SATU ANGGOTA ATAU SEMUA) ===
echo Contoh: RUN_INDIVIDUAL.bat --member erai
echo         RUN_INDIVIDUAL.bat --member firman --nim 22060511XXXX
.\.venv\Scripts\python.exe analysis\individual\run_experiment.py %*
exit /b %errorlevel%
