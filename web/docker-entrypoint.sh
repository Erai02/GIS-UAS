#!/bin/sh
set -eu

# Opsional: inisialisasi otomatis database WebGIS publik (IDEMPOTENT)
# Hanya memulihkan webgis_public_latest.dump apabila schema gis belum ada.
if [ "${AUTO_INIT_PUBLIC_DB:-false}" = "true" ] && [ -n "${DATABASE_URL:-}" ]; then
  echo "[entrypoint] AUTO_INIT_PUBLIC_DB=true -> memeriksa database WebGIS publik..."
  "${PYTHON_BIN:-python3}" /app/database/init_railway_public_db.py
fi

echo "[entrypoint] Memulai WebGIS Klojen pada 0.0.0.0:${PORT:-3000}..."
exec node /app/web/server.cjs
