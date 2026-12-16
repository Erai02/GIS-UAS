'use strict';
const { createPool, loadEnv } = require('./db.cjs');

async function smoke() {
  const env = loadEnv();
  const expectedDb = env.PGDATABASE || 'uas_gis_klojen';
  const expectedUser = env.PGUSER || 'klojen_app';
  const pool = createPool();
  try {
    const { rows: [r] } = await pool.query(`
      SELECT current_database() AS db, current_user AS role,
             current_setting('transaction_read_only') AS ro,
             public.postgis_lib_version() AS postgis, count(*)::int AS jumlah,
             bool_and(public.ST_SRID(geom) = 32749 AND public.ST_IsValid(geom)) AS valid
      FROM gis.batas_kelurahan`);
    const matchTarget = env.DATABASE_URL
      ? Boolean(r.db && r.role)
      : (r.db === expectedDb && r.role === expectedUser);
    if (!matchTarget || r.ro !== 'on' ||
        r.jumlah !== 11 || !r.valid || !r.postgis) throw new Error('Hasil tidak sesuai');
    console.log(`pg OK: ${r.jumlah} kelurahan, EPSG:32749, PostGIS ${r.postgis}.`);
  } finally { await pool.end(); }
}
if (process.argv.length !== 3 || process.argv[2] !== '--live') {
  console.error('Untuk menguji DB lokal: node web/smoke-db.cjs --live');
  process.exitCode = 2;
} else smoke().catch(() => {
  console.error('Uji pg gagal. Periksa .env, layanan PostGIS, dan impor tahap 3.');
  process.exitCode = 1;
});
