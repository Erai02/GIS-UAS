'use strict';
// Hanya untuk backend; jangan bundel modul ini ke browser.
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { parse } = require('dotenv');
const { Pool } = require('pg');

function config(env) {
  if (env.PGHOST !== '127.0.0.1' || env.PGDATABASE !== 'uas_gis_klojen' ||
      env.PGUSER !== 'klojen_app' || !/^\d{1,5}$/.test(env.PGPORT) ||
      Number(env.PGPORT) < 1 || Number(env.PGPORT) > 65535 || !env.PGPASSWORD) {
    throw new Error('Konfigurasi .env lokal tidak sesuai.');
  }
  return { host: env.PGHOST, port: Number(env.PGPORT), database: env.PGDATABASE,
    user: env.PGUSER, password: env.PGPASSWORD, ssl: false, max: 3,
    options: '-c default_transaction_read_only=on -c search_path=pg_catalog,public',
    statement_timeout: 15000, connectionTimeoutMillis: 5000 };
}

function createPool() {
  return new Pool(config(parse(readFileSync(join(__dirname, '..', '.env')))));
}
module.exports = { createPool, config };
