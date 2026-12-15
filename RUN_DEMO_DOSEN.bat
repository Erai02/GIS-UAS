@echo off
setlocal
cd /d "%~dp0"
echo ========================================================================
echo   DEMO VERIFIKASI LANGSUNG DOSEN — UAS SIG KECAMATAN KLOJEN
echo   (Output terisolasi ke data\processed\demo_dosen\ - aman untuk data final)
echo ========================================================================
.\.venv\Scripts\python.exe analysis\demo_dosen.py %*
endlocal
