'use strict';
// Hanya untuk backend; jangan bundel modul ini ke browser.
const { existsSync, readFileSync } = require('node:fs');
const { join } = require('node:path');
const { parse } = require('dotenv');
const { Pool } = require('pg');

function loadEnv() {
  const envFile = join(__dirname, '..', '.env');
  const fileVars = existsSync(envFile) ? parse(readFileSync(envFile)) : {};
  return { ...fileVars, ...process.env };
}

function resolveSsl(env, isLocalHost) {
  const sslMode = String(env.PGSSL || env.PGSSLMODE || '').trim().toLowerCase();
  if (['false', '0', 'disable'].includes(sslMode)) {
    return false;
  }
  const caPath = String(env.PGSSLROOTCERT || '').trim();
  const caInline = String(env.PGSSL_CA || '').trim();
  const ca = caPath && existsSync(caPath)
    ? readFileSync(caPath, 'utf8')
    : (caInline ? caInline.replace(/\\n/g, '\n') : undefined);

  const allowInsecureOptIn = String(env.PGSSL_REJECT_UNAUTHORIZED || '').trim().toLowerCase() === 'false';

  if (['true', '1', 'require', 'verify-full', 'verify-ca'].includes(sslMode) || !isLocalHost) {
    // Default produksi: verifikasi sertifikat aktif (rejectUnauthorized: true)
    const rejectUnauthorized = !allowInsecureOptIn;
    if (!rejectUnauthorized) {
      console.warn('[db.cjs] PERINGATAN: PGSSL_REJECT_UNAUTHORIZED=false aktif; gunakan sertifikat CA (PGSSLROOTCERT/PGSSL_CA) untuk produksi.');
    }
    return ca ? { rejectUnauthorized, ca } : { rejectUnauthorized };
  }
  return false;
}

function config(env, { readOnly = true } = {}) {
  const options = readOnly
    ? '-c default_transaction_read_only=on -c search_path=pg_catalog,public'
    : '-c search_path=pg_catalog,public';

  // Mode 1: Production / cloud DATABASE_URL (Render, Railway, Neon, Supabase, VPS)
  if (env.DATABASE_URL && String(env.DATABASE_URL).trim().length > 0) {
    const connStr = String(env.DATABASE_URL).trim();
    const isLocal = /@(127\.0\.0\.1|localhost)(:|\/)/.test(connStr);
    return {
      connectionString: connStr,
      ssl: resolveSsl(env, isLocal),
      max: readOnly ? 6 : 3,
      options,
      statement_timeout: 15000,
      connectionTimeoutMillis: 8000,
    };
  }

  // Mode 2: Discrete PGHOST / PGPORT / PGDATABASE / PGUSER / PGPASSWORD (lokal & remote)
  const host = String(env.PGHOST || '').trim();
  const port = Number(env.PGPORT || 5432);
  const database = String(env.PGDATABASE || '').trim();
  const user = String(env.PGUSER || '').trim();
  const password = env.PGPASSWORD;

  if (!host || !database || !user || !password || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('Konfigurasi database tidak lengkap. Setel DATABASE_URL atau PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD.');
  }

  const isLocal = host === '127.0.0.1' || host === 'localhost' || host === '::1';
  return {
    host,
    port,
    database,
    user,
    password,
    ssl: resolveSsl(env, isLocal),
    max: readOnly ? 6 : 3,
    options,
    statement_timeout: 15000,
    connectionTimeoutMillis: 8000,
  };
}

function createPool() {
  return new Pool(config(loadEnv(), { readOnly: true }));
}

function createWritePool() {
  return new Pool(config(loadEnv(), { readOnly: false }));
}

module.exports = { createPool, createWritePool, config, loadEnv };
