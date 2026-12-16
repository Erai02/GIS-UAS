'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { createApp } = require('../server.cjs');

let server;
let baseUrl;
let appBundle;

test.before(async () => {
  process.env.DISABLE_RATE_LIMIT = '1';
  appBundle = createApp();
  await new Promise((resolve) => {
    server = appBundle.app.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      baseUrl = `http://127.0.0.1:${addr.port}`;
      resolve();
    });
  });
});

test.after(async () => {
  // Clean up any synthetic test feedback rows so research DB stays clean
  await appBundle.writePool.query('DELETE FROM gis.masukan_masyarakat WHERE is_test_record = TRUE');
  await new Promise((resolve) => server.close(resolve));
  await appBundle.close();
});

test('GET /api/health returns healthy PostGIS status', async () => {
  const res = await fetch(`${baseUrl}/api/health`);
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.equal(body.ok, true);
  assert.equal(body.database_connected, true);
  assert.ok(body.postgis_version);
});

test('GET /api/statistics returns dynamic research metrics without PII', async () => {
  const res = await fetch(`${baseUrl}/api/statistics`);
  assert.equal(res.status, 200);
  const s = await res.json();
  assert.equal(s.jumlah_kelurahan, 11);
  assert.equal(s.jumlah_pengiriman_survei, 101);
  assert.equal(s.jumlah_kandidat_rekomendasi, 15);
  assert.ok(s.luas_rasterisasi_ha > 800);
  assert.ok(s.global_moran_i > 0.5);
  assert.equal('PGPASSWORD' in s, false);
});

test('GeoJSON layer endpoints return valid EPSG:4326 FeatureCollections with lon,lat order', async () => {
  const endpoints = [
    '/api/layers/boundary',
    '/api/layers/kelurahan',
    '/api/layers/suitability?method=ahp',
    '/api/layers/suitability?method=entropy',
    '/api/layers/sensitivity',
    '/api/layers/lisa?mode=fdr_bh',
    '/api/layers/pca',
    '/api/layers/population',
    '/api/layers/landcover',
    '/api/layers/roads?limit=25',
    '/api/layers/intersections?limit=25',
    '/api/layers/poi?limit=25',
    '/api/recommendations',
  ];
  for (const ep of endpoints) {
    const res = await fetch(`${baseUrl}${ep}`);
    assert.equal(res.status, 200, `Failed ${ep}`);
    const gj = await res.json();
    assert.equal(gj.type, 'FeatureCollection', ep);
    assert.ok(Array.isArray(gj.features) && gj.features.length > 0, `Empty features on ${ep}`);
  }

  // Verify lon, lat coordinate ordering on recommendations (Malang lon ~112.6, lat ~-7.97)
  const recList = await (await fetch(`${baseUrl}/api/recommendations`)).json();
  assert.equal(recList.features.length, 15);
  assert.equal(/menunggu.*tahap\s*12|menunggu.*validasi.*narasumber/i.test(recList.disclaimer || ''), false);
  assert.ok(/model spasial/i.test(recList.disclaimer || ''));

  const rec = await (await fetch(`${baseUrl}/api/recommendations/KND_01`)).json();
  assert.equal(rec.ok, true);
  const [lon, lat] = rec.feature.geometry.coordinates;
  assert.ok(lon > 112.5 && lon < 112.7, `Unexpected lon: ${lon}`);
  assert.ok(lat < -7.9 && lat > -8.05, `Unexpected lat: ${lat}`);
  assert.ok(rec.feature.properties.wp_ahp_s > 0 && rec.feature.properties.wp_ahp_v > 0);
  assert.ok(rec.feature.properties.poi_terdekat && rec.feature.properties.jalan_terdekat);
});

test('Combined PostGIS attribute filters actually filter returned features', async () => {
  const all = await (await fetch(`${baseUrl}/api/layers/suitability?method=ahp`)).json();
  const filtered = await (await fetch(`${baseUrl}/api/layers/suitability?method=ahp&kelurahan=Sukoharjo&kelas=Tinggi`)).json();
  assert.ok(filtered.count > 0 && filtered.count < all.count);
  for (const f of filtered.features) {
    assert.equal(f.properties.kelurahan, 'Sukoharjo');
    assert.equal(f.properties.nama_kelas, 'Tinggi');
  }

  // True sensitivity layer uses actual wp_sensitivitas_zona (frekuensi_ubah 0..10)
  const sensAll = await (await fetch(`${baseUrl}/api/layers/sensitivity`)).json();
  const sensStab = await (await fetch(`${baseUrl}/api/layers/sensitivity?sensitivitas=stabil`)).json();
  const sensChg = await (await fetch(`${baseUrl}/api/layers/sensitivity?sensitivitas=sensitif`)).json();
  assert.equal(sensAll.layer, 'wp_sensitivitas_zona');
  assert.ok(sensStab.count > 0 && sensChg.count > 0);
  assert.ok(sensStab.features.every((f) => f.properties.frekuensi_ubah === 0 && f.properties.status_stabilitas === 'Stabil'));
  assert.ok(sensChg.features.every((f) => f.properties.frekuensi_ubah > 0 && f.properties.status_stabilitas === 'Sensitif'));

  // AHP suitability intersected with actual sensitivity polygons
  const ahpSens = await (await fetch(`${baseUrl}/api/layers/suitability?method=ahp&kelurahan=Sukoharjo&sensitivitas=sensitif`)).json();
  assert.equal(ahpSens.sensitivity_filter_applied, 'Sensitif');
  assert.ok(ahpSens.count > 0);

  // Entropy kelurahan filter clips strictly to kelurahan & explains ignored sensitivity filter
  const entKel = await (await fetch(`${baseUrl}/api/layers/suitability?method=entropy&kelurahan=Sukoharjo&sensitivitas=stabil`)).json();
  assert.equal(entKel.sensitivity_filter_ignored, true);
  assert.ok(entKel.sensitivity_filter_note.includes('WP-AHP'));
  assert.ok(entKel.count > 0 && entKel.features.every((f) => f.properties.kelurahan === 'Sukoharjo'));
});

test('db.cjs config enforces verified SSL in production by default and keeps local non-SSL', () => {
  const { config } = require('../db.cjs');
  const urlCfg = config({ DATABASE_URL: 'postgres://user:pass@db.example.com:5432/klojen', PGSSL: 'require' });
  assert.equal(urlCfg.connectionString, 'postgres://user:pass@db.example.com:5432/klojen');
  assert.deepEqual(urlCfg.ssl, { rejectUnauthorized: true });
  const caCfg = config({ DATABASE_URL: 'postgres://user:pass@db.example.com:5432/klojen', PGSSL_CA: '-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----' });
  assert.equal(caCfg.ssl.rejectUnauthorized, true);
  assert.ok(caCfg.ssl.ca.includes('BEGIN CERTIFICATE'));
  const optOutCfg = config({ DATABASE_URL: 'postgres://user:pass@db.example.com:5432/klojen', PGSSL_REJECT_UNAUTHORIZED: 'false' });
  assert.deepEqual(optOutCfg.ssl, { rejectUnauthorized: false });
  const localCfg = config({ PGHOST: '127.0.0.1', PGPORT: '5432', PGDATABASE: 'uas_gis_klojen', PGUSER: 'klojen_app', PGPASSWORD: 'x' });
  assert.equal(localCfg.ssl, false);
});

test('PostGIS radius query (ST_DWithin/ST_Distance) returns sorted distances in meters', async () => {
  // Coordinates of KND_01 in Samaan
  const res = await fetch(`${baseUrl}/api/spatial/radius?lat=-7.96827&lon=112.631478&radius=600`);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.ok, true);
  assert.equal(data.query.inside_klojen, true);
  assert.equal(data.query.crs_calculation, 'EPSG:32749');
  assert.ok(data.candidates.length >= 1);
  assert.equal(data.candidates[0].kode_lokasi, 'KND_01');
  assert.ok(data.candidates[0].jarak_m < 5.0);
  for (let i = 1; i < data.candidates.length; i++) {
    assert.ok(data.candidates[i].jarak_m >= data.candidates[i - 1].jarak_m);
  }
});

test('Analysis endpoints (weights, moran, pca, evaluation) return real results', async () => {
  for (const ep of ['/api/analysis/weights', '/api/analysis/moran', '/api/analysis/pca', '/api/analysis/evaluation']) {
    const res = await fetch(`${baseUrl}${ep}`);
    assert.equal(res.status, 200, ep);
    const body = await res.json();
    assert.equal(body.ok, true, ep);
  }
});

test('POST /api/feedback validates input, rejects outside Klojen, and stores valid PostGIS Point', async () => {
  // 1. Reject outside Klojen (Jakarta coords)
  const badGeo = await fetch(`${baseUrl}/api/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      kategori: 'Usulan titik jemput',
      deskripsi: 'Titik ini berada di luar wilayah Kecamatan Klojen Malang.',
      lat: -6.20,
      lon: 106.82,
      is_test_record: true,
    }),
  });
  assert.equal(badGeo.status, 400);

  // 2. Reject short description
  const badDesc = await fetch(`${baseUrl}/api/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      kategori: 'Usulan titik jemput',
      deskripsi: 'pendek',
      lat: -7.975,
      lon: 112.628,
      is_test_record: true,
    }),
  });
  assert.equal(badDesc.status, 400);

  // 3. Valid Klojen feedback inserts cleanly into PostGIS
  const okRes = await fetch(`${baseUrl}/api/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      nama_pelapor: 'Pengujian Otomatis',
      kategori: 'Usulan titik jemput',
      penilaian_kesesuaian: 'Tinggi',
      deskripsi: 'Pengujian otomatis WebGIS Tahap 11 di dalam wilayah Kecamatan Klojen.',
      lat: -7.96827,
      lon: 112.631478,
      is_test_record: true,
    }),
  });
  assert.equal(okRes.status, 201);
  const okBody = await okRes.json();
  assert.equal(okBody.ok, true);
  assert.equal(okBody.record.kelurahan, 'Samaan');
  assert.equal(okBody.record.status_moderasi, 'menunggu_tinjauan');
});

test('Security: admin endpoint is protected and private files (.env) are never served', async () => {
  const adm = await fetch(`${baseUrl}/api/admin/feedback`);
  assert.ok([401, 503].includes(adm.status), `Expected 401/503, got ${adm.status}`);

  const envLeak = await fetch(`${baseUrl}/.env`);
  assert.equal(envLeak.status, 404);

  const traversal = await fetch(`${baseUrl}/api/analysis/figures/tahap9/..%2F..%2F.env`);
  assert.equal(traversal.status, 404);
});

test('Backend compute API: status, live RF/SVM prediction, 87,421-cell WP simulation, and admin-protected retrain', async () => {
  // 1. Compute status
  const stRes = await fetch(`${baseUrl}/api/compute/status`);
  assert.equal(stRes.status, 200);
  const st = await stRes.json();
  assert.equal(st.ok, true);
  assert.equal(st.models.random_forest_ready, true);
  assert.equal(st.models.svm_ready, true);
  assert.equal(st.rasters.feature_stack_16_ready, true);
  assert.equal(st.rasters.criteria_c1_c5_ready, true);

  // 2. Live ML prediction by Klojen coordinate (KND_01)
  const predRes = await fetch(`${baseUrl}/api/compute/ml/predict`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lat: -7.96827, lon: 112.631478, model: 'both' }),
  });
  assert.equal(predRes.status, 200);
  const pred = await predRes.json();
  assert.equal(pred.ok, true);
  assert.equal(pred.baseline_untouched, true);
  assert.ok([1, 2, 3].includes(pred.predictions.random_forest.predicted_class_code));
  assert.ok([1, 2, 3].includes(pred.predictions.svm.predicted_class_code));
  assert.equal(Object.keys(pred.context.extracted_features).length, 16);

  // 3. Reject out-of-Klojen coordinate
  const badPred = await fetch(`${baseUrl}/api/compute/ml/predict`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lat: -6.20, lon: 106.82, model: 'svm' }),
  });
  assert.equal(badPred.status, 400);

  // 4. Live 87,421-pixel GIS Weighted Product simulation
  const wpRes = await fetch(`${baseUrl}/api/compute/gis/wp-simulate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ weights: { C1: 0.30, C2: 0.15, C3: 0.25, C4: 0.15, C5: 0.15 } }),
  });
  assert.equal(wpRes.status, 200);
  const wp = await wpRes.json();
  assert.equal(wp.ok, true);
  assert.equal(wp.baseline_untouched, true);
  assert.equal(wp.valid_pixels, 87421);
  assert.equal(wp.candidates_simulated_ranking.length, 15);

  // 5. Retrain endpoint is admin-protected
  const rtRes = await fetch(`${baseUrl}/api/compute/ml/retrain`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target: 'svm', quick: true }),
  });
  assert.ok([401, 503].includes(rtRes.status), `Expected 401/503, got ${rtRes.status}`);
});
