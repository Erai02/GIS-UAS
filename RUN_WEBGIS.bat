@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ====================================================================
echo  WEBGIS KECAMATAN KLOJEN - LAUNCHER SERVER (NODE.JS + POSTGIS)
echo ====================================================================

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js tidak ditemukan di PATH. Instal Node.js >= 20/22 terlebih dahulu.
    exit /b 1
)

if not exist ".env" (
    echo [ERROR] File .env lokal tidak ditemukan di %cd%.
    echo         Jalankan SETUP_PROJECT.bat atau salin .env.example menjadi .env.
    exit /b 1
)

if not exist "web\node_modules\express" (
    echo [INFO] Memasang dependensi Node.js di web\...
    pushd web
    if exist "package-lock.json" (
        call npm ci
    ) else (
        call npm install
    )
    if errorlevel 1 (
        popd
        echo [ERROR] Gagal memasang dependensi Node.js.
        exit /b 1
    )
    popd
)

echo [INFO] Memeriksa koneksi PostgreSQL/PostGIS...
node "web\smoke-db.cjs" --live
if errorlevel 1 (
    echo [ERROR] Koneksi database gagal. Pastikan service PostgreSQL berjalan dan
    echo         database telah dipulihkan melalui SETUP_PROJECT.bat.
    exit /b 1
)

if "%WEBGIS_PORT%"=="" set WEBGIS_PORT=3000
if "%WEBGIS_HOST%"=="" set WEBGIS_HOST=127.0.0.1

echo.
echo [INFO] Menjalankan server WebGIS Express ^(tanpa melatih ulang model^)...
echo        Alamat akses lokal : http://%WEBGIS_HOST%:%WEBGIS_PORT%
echo        Tekan Ctrl+C untuk menghentikan server.
echo.

pushd web
node server.cjs
set EXIT_CODE=%ERRORLEVEL%
popd
exit /b %EXIT_CODE%
