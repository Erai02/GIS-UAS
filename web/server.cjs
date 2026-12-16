'use strict';
const { join } = require('node:path');
const express = require('express');
const { createPool, createWritePool, loadEnv } = require('./db.cjs');
const { securityHeaders, errorHandler } = require('./middleware/security.cjs');
const { DataService } = require('./services/dataService.cjs');
const { createApiRouter } = require('./routes/api.cjs');

function createApp() {
  const env = loadEnv();
  const readPool = createPool();
  const writePool = createWritePool();
  const dataService = new DataService(readPool, writePool);

  const app = express();
  app.disable('x-powered-by');
  app.use(securityHeaders);
  app.use(express.json({ limit: '64kb' }));

  // Serve ONLY web/public and Leaflet dist (NEVER repo root, .env, raw data, or photos)
  app.use('/vendor/leaflet', express.static(join(__dirname, 'node_modules', 'leaflet', 'dist'), { maxAge: '1d' }));
  app.use(express.static(join(__dirname, 'public'), { index: 'index.html' }));

  app.use('/api', createApiRouter(dataService, env));

  // Unknown API route -> JSON 404
  app.use('/api', (req, res) => {
    res.status(404).json({ ok: false, error: 'Endpoint API tidak ditemukan.' });
  });

  app.use(errorHandler);

  async function close() {
    await Promise.all([readPool.end(), writePool.end()]);
  }

  return { app, readPool, writePool, close };
}

if (require.main === module) {
  const { app, close } = createApp();
  const host = process.env.WEBGIS_HOST || '127.0.0.1';
  const port = Number(process.env.PORT || process.env.WEBGIS_PORT || 3000);

  const server = app.listen(port, host, () => {
    console.log(`WebGIS Klojen berjalan pada http://${host}:${port}`);
    if (host === '0.0.0.0') {
      console.log(`Mode LAN aktif: dapat diakses dari jaringan lokal pada port ${port}.`);
    }
  });

  server.on('error', (err) => {
    if (err.code === 'EADDRINUSE') {
      console.error(`ERROR: Port ${port} sudah digunakan oleh proses lain. Ubah WEBGIS_PORT atau tutup aplikasi pada port tersebut.`);
      process.exit(1);
    }
    console.error('Server gagal dijalankan:', err.message);
    process.exit(1);
  });

  const shutdown = async () => {
    server.close(async () => {
      await close();
      process.exit(0);
    });
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

module.exports = { createApp };
