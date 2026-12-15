@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (echo Environment Python proyek tidak ditemukan. & popd & exit /b 1)
".venv\Scripts\python.exe" "analysis\tahap8\run.py" --stage all %*
set result=%ERRORLEVEL%
popd
exit /b %result%
