# ==============================================================================
# Multi-Runtime Linux Container (Node.js 22 + Python 3.11 ML/GIS + PostGIS CLI)
# Untuk deployment Railway / Docker dengan pemisahan ketat:
#   - Database publik WebGIS: dipulihkan HANYA dari webgis_public_latest.dump
#   - Gambar Docker mengecualikan seluruh PII survei/narasumber (.dockerignore)
#   - Mendukung WebGIS, prediksi RF/SVM, retrain terisolasi, & simulasi WP GIS
# ==============================================================================
FROM node:22-bookworm-slim AS node-runtime

FROM python:3.11-slim-bookworm

# Salin biner Node.js 22 + npm dari stage node-runtime
COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node-runtime /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Dependensi sistem Linux untuk geospatial, scientific Python, & pg_restore
RUN apt-get update && apt-get install -y --no-install-recommends \
        postgresql-client \
        libexpat1 \
        libgomp1 \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1. Pasang dependensi Python tepat sesuai lock (scikit-learn==1.9.1, numpy==2.4.6, joblib==1.6.0)
COPY requirements-lock.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements-lock.txt

# 2. Pasang dependensi Node.js WebGIS (npm ci --omit=dev)
COPY web/package.json web/package-lock.json ./web/
RUN cd /app/web && npm ci --omit=dev

# 3. Salin source code backend, analisis ML/GIS, & skrip inisialisasi DB publik
COPY web/server.cjs web/db.cjs web/smoke-db.cjs web/docker-entrypoint.sh ./web/
COPY web/middleware ./web/middleware
COPY web/routes ./web/routes
COPY web/services ./web/services
COPY web/public ./web/public
COPY analysis/backend ./analysis/backend
COPY analysis/remote_sensing ./analysis/remote_sensing
COPY analysis/weighted_product ./analysis/weighted_product
COPY analysis/spatial_statistics ./analysis/spatial_statistics
COPY analysis/criteria ./analysis/criteria
COPY analysis/weighting ./analysis/weighting
COPY database/pg_env.py database/init_railway_public_db.py ./database/
COPY database/backup/webgis_public_latest.dump database/backup/webgis_public_latest.sha256 database/backup/webgis_public_latest.json ./database/backup/

# 4. Salin model baseline terlatih (RF & SVM) — read-only secara konvensi
COPY models/random-forest ./models/random-forest
COPY models/svm ./models/svm

# 5. Salin dataset non-PII yang dibutuhkan WebGIS, prediksi ML, retrain terisolasi, & WP GIS
COPY data/processed/training ./data/processed/training
COPY data/processed/feature-stack ./data/processed/feature-stack
COPY data/processed/sentinel ./data/processed/sentinel
COPY data/processed/indices ./data/processed/indices
COPY data/processed/glcm ./data/processed/glcm
COPY data/processed/landcover ./data/processed/landcover
COPY data/processed/criteria ./data/processed/criteria
COPY data/processed/weights ./data/processed/weights
COPY data/processed/wp ./data/processed/wp
COPY data/processed/spatial_stats ./data/processed/spatial_stats
COPY data/processed/evaluation ./data/processed/evaluation
COPY data/processed/boundary-klojen.gpkg data/processed/boundary-kota-malang.gpkg ./data/processed/
COPY evidence/tahap7 ./evidence/tahap7
COPY evidence/tahap8 ./evidence/tahap8
COPY evidence/tahap9 ./evidence/tahap9
COPY evidence/tahap10 ./evidence/tahap10

# Pastikan entrypoint executable dan bebas CRLF
RUN sed -i 's/\r$//' /app/web/docker-entrypoint.sh \
    && chmod +x /app/web/docker-entrypoint.sh \
    && mkdir -p /tmp/gis_retrained /tmp/gis_experiments

ENV NODE_ENV=production \
    WEBGIS_HOST=0.0.0.0 \
    PORT=3000 \
    WEBGIS_DATA_ROOT=/app \
    PYTHON_BIN=/usr/local/bin/python3 \
    ML_EXPERIMENT_ROOT=/tmp/gis_retrained \
    PGSSL=require \
    AUTO_INIT_PUBLIC_DB=false

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT:-3000}/api/health || exit 1

ENTRYPOINT ["/app/web/docker-entrypoint.sh"]
