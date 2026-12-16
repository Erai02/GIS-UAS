'use strict';
const { readFileSync, existsSync } = require('node:fs');
const { join, resolve } = require('node:path');

const ROOT = process.env.WEBGIS_DATA_ROOT
  ? resolve(process.env.WEBGIS_DATA_ROOT)
  : (existsSync(join(__dirname, '..', 'public-data'))
    ? join(__dirname, '..', 'public-data')
    : resolve(__dirname, '..', '..'));

const ALLOWED_FEEDBACK_CATEGORIES = new Set([
  'Lokasi sulit diakses',
  'Lokasi terlalu ramai',
  'Tidak tersedia ruang berhenti',
  'Lokasi kurang aman',
  'Usulan titik jemput',
  'Lainnya',
]);

const ALLOWED_SUITABILITY_CLASSES = new Set(['Rendah', 'Sedang', 'Tinggi']);
const ALLOWED_LISA_CLUSTERS = new Set(['High-High', 'Low-Low', 'High-Low', 'Low-High', 'Tidak signifikan']);
const ALLOWED_MODERASI = new Set(['menunggu_tinjauan', 'ditinjau', 'diterima', 'ditolak']);

const FIGURE_ALLOWLIST = {
  tahap7: new Set(['08-bobot-ahp.png', '09-bobot-entropy.png', '10-perbandingan-bobot-ahp-entropy.png']),
  tahap8: new Set([
    '13-peta-kesesuaian-wp-ahp.png',
    '14-peta-kesesuaian-wp-entropy.png',
    '15-peta-perbedaan-ahp-vs-entropy.png',
    '16-distribusi-luas-kelas-wp.png',
    '17-grafik-sensitivitas-kriteria.png',
    '18-peta-frekuensi-perubahan-kelas.png',
    '19-peta-zona-tinggi-stabil-15-kandidat.png',
  ]),
  tahap9: new Set(['01-moran-scatterplot.png', '02-lisa-fdr-vs-raw.png', '03-pca-scree-variance.png', '04-pca-biplot-loadings.png', '05-pca-vs-lisa-kelurahan.png']),
  tahap10: new Set(['01-cm-landcover-rf-vs-svm.png', '02-cm-wp-ahp-vs-entropy.png', '03-wp-error-profile.png']),
};

function readJsonArtifact(relPath) {
  const full = join(ROOT, relPath);
  if (!existsSync(full)) return null;
  return JSON.parse(readFileSync(full, 'utf8'));
}

function toFeatureCollection(rows, extraMeta = {}) {
  return {
    type: 'FeatureCollection',
    crs: { type: 'name', properties: { name: 'EPSG:4326' } },
    count: rows.length,
    ...extraMeta,
    features: rows.map((r) => {
      const { geom_json, ...props } = r;
      return {
        type: 'Feature',
        geometry: typeof geom_json === 'string' ? JSON.parse(geom_json) : geom_json,
        properties: props,
      };
    }),
  };
}

class DataService {
  constructor(readPool, writePool) {
    this.readPool = readPool;
    this.writePool = writePool;
    this._cache = new Map();
  }

  _getArtifact(key, relPath) {
    if (!this._cache.has(key)) {
      this._cache.set(key, readJsonArtifact(relPath));
    }
    return this._cache.get(key);
  }

  async checkHealth() {
    const { rows: [r] } = await this.readPool.query(`
      SELECT current_database() AS db,
             public.postgis_lib_version() AS postgis_version,
             NOW() AS server_time
    `);
    return {
      ok: true,
      status: 'healthy',
      database_connected: Boolean(r && r.db),
      postgis_version: r.postgis_version,
      server_time: r.server_time,
    };
  }

  async getStatistics() {
    // Public-safe queries: never depend on private survey tables (uses gis.webgis_stats_publik)
    const [dbStats, pubSurveyRes, moranRow, fbCount, valRes] = await Promise.all([
      this.readPool.query(`
        SELECT
          (SELECT count(*)::int FROM gis.batas_kelurahan) AS jumlah_kelurahan,
          (SELECT count(*)::int FROM gis.wp_kandidat_15_lokasi) AS jumlah_kandidat_rekomendasi,
          (SELECT count(*)::int FROM gis.poi) AS jumlah_poi,
          (SELECT count(*)::int FROM gis.jaringan_jalan) AS jumlah_jalan,
          (SELECT count(*)::int FROM gis.persimpangan_jalan) AS jumlah_persimpangan,
          (SELECT ROUND(SUM(luas_m2)::numeric / 10000.0, 2)::float FROM gis.wp_hasil_ahp) AS luas_rasterisasi_ha,
          (SELECT ROUND(SUM(luas_m2)::numeric / 10000.0, 2)::float FROM gis.wp_hasil_ahp WHERE kode_kelas = 3) AS luas_kelas_tinggi_ha,
          (SELECT ROUND(SUM(luas_m2)::numeric / 10000.0, 2)::float FROM gis.wp_hasil_ahp WHERE kode_kelas = 2) AS luas_kelas_sedang_ha,
          (SELECT ROUND(SUM(luas_m2)::numeric / 10000.0, 2)::float FROM gis.wp_hasil_ahp WHERE kode_kelas = 1) AS luas_kelas_rendah_ha,
          (SELECT ROUND(SUM(luas_ha)::numeric, 2)::float FROM gis.wp_sensitivitas_zona WHERE status_stabilitas = 'Stabil') AS luas_stabil_poligon_ha,
          (SELECT ROUND(SUM(luas_ha)::numeric, 2)::float FROM gis.wp_sensitivitas_zona WHERE status_stabilitas = 'Sensitif') AS luas_sensitif_poligon_ha
      `),
      this.readPool.query(`
        SELECT jumlah_pengiriman, jumlah_disahkan, kandidat_wp, kandidat_citra, status_verifikasi
        FROM gis.webgis_stats_publik
        WHERE kunci = 'ringkasan_survei'
      `),
      this.readPool.query(`
        SELECT moran_i, z_score_rand, p_value_perm, signifikan
        FROM gis.moran_global
        WHERE kode_analisis = 'raster_wp_ahp_V_queen'
      `),
      this.readPool.query(`
        SELECT count(*)::int AS total_masukan
        FROM gis.masukan_masyarakat
        WHERE is_test_record = FALSE
      `),
      this.readPool.query(`
        SELECT COALESCE(MAX(jumlah_narasumber), 0)::int AS jumlah_narasumber_t12,
               COALESCE(SUM(jumlah_narasumber), 0)::int AS jumlah_penilaian_t12
        FROM gis.validasi_narasumber_publik
      `),
    ]);

    const s = dbStats.rows[0];
    const pub = pubSurveyRes.rows[0] || {
      jumlah_pengiriman: 0,
      jumlah_disahkan: 0,
      kandidat_wp: 0,
      kandidat_citra: 0,
      status_verifikasi: 'Ringkasan survei belum tersedia.',
    };
    const m = moranRow.rows[0] || {};
    const val = valRes.rows[0] || { jumlah_narasumber_t12: 0, jumlah_penilaian_t12: 0 };
    const sens = this._getArtifact('sens', 'data/processed/wp/sensitivity/sensitivity_manifest.json');
    const comp = this._getArtifact('comp', 'data/processed/wp/comparison/wp_comparison_manifest.json');
    const lisa = this._getArtifact('lisa', 'data/processed/spatial_stats/lisa_summary.json');
    const pca = this._getArtifact('pca', 'data/processed/spatial_stats/pca_clustering_summary.json');

    const pctTinggi = s.luas_rasterisasi_ha > 0
      ? Number(((s.luas_kelas_tinggi_ha / s.luas_rasterisasi_ha) * 100).toFixed(2))
      : 0;

    return {
      ok: true,
      wilayah: 'Kecamatan Klojen, Kota Malang',
      crs_analisis: 'EPSG:32749',
      crs_tampilan: 'EPSG:4326',
      resolusi_grid_m: 10,
      jumlah_kelurahan: s.jumlah_kelurahan,
      jumlah_pengiriman_survei: pub.jumlah_pengiriman,
      jumlah_survei_disahkan_manusia: pub.jumlah_disahkan,
      status_verifikasi_survei: pub.status_verifikasi,
      kandidat_evaluasi_wp: pub.kandidat_wp,
      kandidat_evaluasi_citra: pub.kandidat_citra,
      luas_rasterisasi_ha: s.luas_rasterisasi_ha,
      luas_kelas_tinggi_ha: s.luas_kelas_tinggi_ha,
      luas_kelas_sedang_ha: s.luas_kelas_sedang_ha,
      luas_kelas_rendah_ha: s.luas_kelas_rendah_ha,
      persentase_kelas_tinggi: pctTinggi,
      jumlah_kandidat_rekomendasi: s.jumlah_kandidat_rekomendasi,
      validasi_narasumber_tahap12: {
        dilakukan: false,
        jumlah_narasumber: val.jumlah_narasumber_t12,
        jumlah_penilaian: val.jumlah_penilaian_t12,
        status: val.jumlah_narasumber_t12 > 0
          ? `Tersedia penilaian dari ${val.jumlah_narasumber_t12} narasumber`
          : 'Tidak dilakukan (keputusan tim penelitian; 15 lokasi disajikan sebagai hasil model spasial WP-AHP)',
      },
      stabilitas_sensitivitas_pct: sens?.aggregate_frequency?.never_changed_pct ?? null,
      zona_tinggi_stabil_ha: sens?.aggregate_frequency?.stable_high_area_ha ?? null,
      luas_stabil_poligon_ha: s.luas_stabil_poligon_ha,
      luas_sensitif_poligon_ha: s.luas_sensitif_poligon_ha,
      perbedaan_ahp_entropy_pct: comp?.changed_class_pct ?? null,
      global_moran_i: m.moran_i ? Number(m.moran_i.toFixed(6)) : null,
      global_moran_p_perm: m.p_value_perm ?? null,
      lisa_fdr_signifikan_pct: lisa?.lisa?.pct_significant_fdr ?? null,
      pca_pc1_pc2_cum_pct: pca?.pca?.cumulative_explained_variance?.[1]
        ? Number((pca.pca.cumulative_explained_variance[1] * 100).toFixed(2))
        : null,
      pca_selected_k: pca?.clustering?.selected_k ?? null,
      jumlah_poi: s.jumlah_poi,
      jumlah_jalan: s.jumlah_jalan,
      jumlah_persimpangan: s.jumlah_persimpangan,
      total_masukan_masyarakat: fbCount.rows[0].total_masukan,
      disclaimer: 'Zona kesesuaian tinggi dan 15 kandidat lokasi merupakan rekomendasi model spasial, bukan penetapan resmi titik berhenti atau jaminan keselamatan lalu lintas.',
    };
  }

  getLayerCatalog() {
    return {
      ok: true,
      layers: [
        { id: 'boundary', name: 'Batas Kecamatan Klojen', endpoint: '/api/layers/boundary', geometry: 'MultiPolygon', defaultOn: true },
        { id: 'kelurahan', name: 'Batas Kelurahan (11)', endpoint: '/api/layers/kelurahan', geometry: 'MultiPolygon', defaultOn: true },
        { id: 'suitability', name: 'Zona Kesesuaian WP (AHP / Entropy)', endpoint: '/api/layers/suitability', geometry: 'MultiPolygon', defaultOn: true },
        { id: 'recommendations', name: '15 Kandidat Lokasi Rekomendasi', endpoint: '/api/recommendations', geometry: 'Point', defaultOn: true },
        { id: 'sensitivity', name: 'Zona Sensitivitas (Stabil vs Sensitif)', endpoint: '/api/layers/sensitivity', geometry: 'MultiPolygon', defaultOn: false },
        { id: 'lisa', name: 'Klaster LISA (FDR / Raw)', endpoint: '/api/layers/lisa', geometry: 'MultiPolygon', defaultOn: false },
        { id: 'pca', name: 'Klaster PCA 11 Kelurahan', endpoint: '/api/layers/pca', geometry: 'MultiPolygon', defaultOn: false },
        { id: 'population', name: 'Kepadatan Penduduk (11 Kelurahan)', endpoint: '/api/layers/population', geometry: 'MultiPolygon', defaultOn: false },
        { id: 'landcover', name: 'Tutupan Lahan (Kandidat SVM C4)', endpoint: '/api/layers/landcover', geometry: 'MultiPolygon', defaultOn: false },
        { id: 'roads', name: 'Jaringan Jalan Bermotor', endpoint: '/api/layers/roads', geometry: 'LineString', defaultOn: false },
        { id: 'intersections', name: 'Persimpangan Jalan (Derajat ≥ 3)', endpoint: '/api/layers/intersections', geometry: 'Point', defaultOn: false },
        { id: 'poi', name: 'Pusat Aktivitas (POI)', endpoint: '/api/layers/poi', geometry: 'Point', defaultOn: false },
      ],
      privacy_note: 'Data survei individu yang memuat informasi privat (NIM, foto lapangan, catatan mentah) tidak ditampilkan pada endpoint publik WebGIS.',
    };
  }

  async getBoundary() {
    const { rows } = await this.readPool.query(`
      SELECT id, kode_kec, kecamatan, kota, provinsi,
             ROUND(luas_m2::numeric / 10000.0, 2)::float AS luas_ha,
             public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6) AS geom_json
      FROM gis.batas_kecamatan
    `);
    return toFeatureCollection(rows, { layer: 'batas_kecamatan' });
  }

  async getKelurahan() {
    const { rows } = await this.readPool.query(`
      SELECT k.kode_kel, k.kelurahan,
             ROUND(k.luas_m2::numeric / 10000.0, 2)::float AS luas_ha,
             r.kepadatan_jiwa_per_km2, r.pct_kelas_rendah, r.pct_kelas_sedang, r.pct_kelas_tinggi,
             r.mean_wp_ahp_s, r.mean_wp_ahp_v, r.mean_sens_freq,
             public.ST_AsGeoJSON(public.ST_Transform(k.geom, 4326), 6) AS geom_json
      FROM gis.batas_kelurahan k
      LEFT JOIN gis.wp_kelurahan_ringkasan r ON r.kode_kel = k.kode_kel
      ORDER BY k.kode_kel
    `);
    return toFeatureCollection(rows, { layer: 'batas_kelurahan' });
  }

  async getRoads({ highway = '', limit = 1800 } = {}) {
    const lim = Math.min(Math.max(Number(limit) || 1800, 1), 3500);
    const params = [];
    const where = ['motor = 1'];
    if (highway) {
      params.push(highway);
      where.push(`highway = $${params.length}`);
    }
    params.push(lim);
    const { rows } = await this.readPool.query(`
      SELECT id, COALESCE(nama, '(Tanpa nama)') AS nama, highway, oneway,
             ROUND(panjang_m::numeric, 1)::float AS panjang_m,
             public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(geom, 3.0), 4326), 5) AS geom_json
      FROM gis.jaringan_jalan
      WHERE ${where.join(' AND ')}
      ORDER BY panjang_m DESC
      LIMIT $${params.length}
    `, params);
    return toFeatureCollection(rows, { layer: 'jaringan_jalan', note: 'Disaring ke jalan yang dapat diakses kendaraan bermotor (motor=1); simplifikasi tampilan 3 m.' });
  }

  async getIntersections({ minDegree = 3, limit = 1200 } = {}) {
    const deg = Math.min(Math.max(Number(minDegree) || 3, 2), 10);
    const lim = Math.min(Math.max(Number(limit) || 1200, 1), 2500);
    const { rows } = await this.readPool.query(`
      SELECT id, osm_node_id, derajat, jumlah_way,
             public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6) AS geom_json
      FROM gis.persimpangan_jalan
      WHERE derajat >= $1
      ORDER BY derajat DESC, id ASC
      LIMIT $2
    `, [deg, lim]);
    return toFeatureCollection(rows, { layer: 'persimpangan_jalan', min_degree: deg });
  }

  async getPoi({ kategori = '', kelurahan = '', limit = 800 } = {}) {
    const lim = Math.min(Math.max(Number(limit) || 800, 1), 2000);
    const params = [];
    const where = [];
    if (kategori) {
      params.push(kategori);
      where.push(`p.kategori = $${params.length}`);
    }
    if (kelurahan) {
      params.push(kelurahan);
      where.push(`k.kelurahan = $${params.length}`);
    }
    params.push(lim);
    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT p.id, COALESCE(NULLIF(trim(p.nama), ''), p.kategori) AS nama,
             p.kategori, p.tag_k, p.tag_v, COALESCE(k.kelurahan, 'Sekitar Klojen') AS kelurahan,
             public.ST_AsGeoJSON(public.ST_Transform(p.geom, 4326), 6) AS geom_json
      FROM gis.poi p
      LEFT JOIN gis.batas_kelurahan k ON public.ST_Intersects(k.geom, p.geom)
      ${whereSql}
      ORDER BY p.id
      LIMIT $${params.length}
    `, params);

    const { rows: cats } = await this.readPool.query(`
      SELECT kategori, count(*)::int AS jumlah FROM gis.poi GROUP BY kategori ORDER BY jumlah DESC
    `);
    return toFeatureCollection(rows, { layer: 'poi', categories: cats });
  }

  async getPopulation() {
    const { rows } = await this.readPool.query(`
      SELECT kode_kel, kelurahan, penduduk_jiwa, kepadatan_jiwa_per_km2, tahun, semester,
             ROUND(luas_m2::numeric / 10000.0, 2)::float AS luas_ha,
             public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6) AS geom_json
      FROM gis.kepadatan_penduduk
      ORDER BY kepadatan_jiwa_per_km2 DESC
    `);
    return toFeatureCollection(rows, { layer: 'kepadatan_penduduk' });
  }

  async getLandcover({ kelas = '' } = {}) {
    const params = [];
    const where = [];
    if (kelas) {
      params.push(kelas);
      where.push(`kelas = $${params.length}`);
    }
    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT id, kode_kelas, kelas, metode, versi_model, status_model,
             ROUND(luas_m2::numeric / 10000.0, 4)::float AS luas_ha,
             public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(geom, 2.0), 4326), 5) AS geom_json
      FROM gis.tutupan_lahan
      ${whereSql}
      ORDER BY luas_m2 DESC
    `, params);
    return toFeatureCollection(rows, { layer: 'tutupan_lahan', model_version: 'tahap5-svm-v1' });
  }

  async getSuitability({ method = 'ahp', kelurahan = '', kelas = '', sensitivitas = '' } = {}) {
    const m = String(method || 'ahp').toLowerCase();
    if (!['ahp', 'entropy'].includes(m)) {
      const err = new Error('Parameter method harus ahp atau entropy.');
      err.statusCode = 400;
      throw err;
    }
    if (kelas && !ALLOWED_SUITABILITY_CLASSES.has(kelas)) {
      const err = new Error('Parameter kelas harus Rendah, Sedang, atau Tinggi.');
      err.statusCode = 400;
      throw err;
    }

    const sNorm = String(sensitivitas || '').trim().toLowerCase();
    if (sNorm && !['stabil', 'sensitif'].includes(sNorm)) {
      const err = new Error('Parameter sensitivitas harus stabil atau sensitif.');
      err.statusCode = 400;
      throw err;
    }

    if (m === 'ahp') {
      const params = [];
      const where = [];
      if (kelurahan) {
        params.push(kelurahan);
        where.push(`z.kelurahan = $${params.length}`);
      }
      if (kelas) {
        params.push(kelas);
        where.push(`z.nama_kelas = $${params.length}`);
      }

      // If stabil/sensitif filter requested, intersect WP-AHP zones with ACTUAL sensitivity frequency polygons
      if (sNorm) {
        const targetStatus = sNorm === 'stabil' ? 'Stabil' : 'Sensitif';
        params.push(targetStatus);
        const statusParam = `$${params.length}`;
        const whereSql = where.length ? `AND ${where.join(' AND ')}` : '';
        const { rows } = await this.readPool.query(`
          WITH sens_union AS (
            SELECT kode_kel, public.ST_UnaryUnion(public.ST_Collect(geom)) AS geom
            FROM gis.wp_sensitivitas_zona
            WHERE status_stabilitas = ${statusParam}
            GROUP BY kode_kel
          ),
          clipped AS (
            SELECT z.id, z.kode_kel, z.kelurahan, z.kode_kelas, z.nama_kelas, z.metode_bobot,
                   z.versi_model,
                   CASE WHEN ${statusParam} = 'Stabil'
                        THEN 'Stabil (frekuensi perubahan = 0/10 skenario OAT ±20%)'
                        ELSE 'Sensitif (frekuensi perubahan > 0/10 skenario OAT ±20%)' END AS status_sensitivitas,
                   r.mean_wp_ahp_s, r.mean_wp_ahp_v,
                   public.ST_Multi(public.ST_CollectionExtract(public.ST_Intersection(z.geom, su.geom), 3)) AS clipped_geom
            FROM gis.wp_zona_kesesuaian z
            JOIN sens_union su ON su.kode_kel = z.kode_kel AND public.ST_Intersects(z.geom, su.geom)
            LEFT JOIN gis.wp_kelurahan_ringkasan r ON r.kode_kel = z.kode_kel
            WHERE 1=1 ${whereSql}
          )
          SELECT id, kode_kel, kelurahan, kode_kelas, nama_kelas, metode_bobot, versi_model,
                 status_sensitivitas,
                 ROUND(public.ST_Area(clipped_geom)::numeric / 10000.0, 2)::float AS luas_ha,
                 mean_wp_ahp_s, mean_wp_ahp_v,
                 public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(clipped_geom, 2.0), 4326), 5) AS geom_json
          FROM clipped
          WHERE NOT public.ST_IsEmpty(clipped_geom) AND public.ST_Area(clipped_geom) >= 50.0
          ORDER BY kode_kel, kode_kelas DESC
        `, params);
        return toFeatureCollection(rows, {
          layer: 'wp_zona_kesesuaian',
          method: 'WP-AHP',
          sensitivity_filter_applied: targetStatus,
          note: `Geometri dipotong menggunakan layer sensitivitas aktual (gis.wp_sensitivitas_zona: ${targetStatus}).`,
        });
      }

      const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
      const { rows } = await this.readPool.query(`
        SELECT z.id, z.kode_kel, z.kelurahan, z.kode_kelas, z.nama_kelas, z.metode_bobot,
               z.versi_model, z.status_sensitivitas,
               ROUND(z.luas_ha::numeric, 2)::float AS luas_ha,
               r.mean_wp_ahp_s, r.mean_wp_ahp_v,
               public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(z.geom, 2.0), 4326), 5) AS geom_json
        FROM gis.wp_zona_kesesuaian z
        LEFT JOIN gis.wp_kelurahan_ringkasan r ON r.kode_kel = z.kode_kel
        ${whereSql}
        ORDER BY z.kode_kel, z.kode_kelas DESC
      `, params);
      return toFeatureCollection(rows, {
        layer: 'wp_zona_kesesuaian',
        method: 'WP-AHP',
        note: 'Nilai mean_wp_ahp_s dan mean_wp_ahp_v merupakan agregat tingkat kelurahan; bukan nilai piksel tunggal.',
      });
    }

    // WP-Entropy: clip strictly to kelurahan geometry when kelurahan filter is set (never spill outside!)
    const params = [];
    const where = [];
    if (kelas) {
      params.push(kelas);
      where.push(`e.nama_kelas = $${params.length}`);
    }
    const sensIgnoredNote = sNorm
      ? 'Filter sensitivitas diabaikan untuk WP-Entropy karena analisis sensitivitas 10 skenario OAT ±20% dihitung khusus terhadap baseline WP-AHP.'
      : null;

    if (kelurahan) {
      params.push(kelurahan);
      const kelParam = `$${params.length}`;
      const whereSql = where.length ? `AND ${where.join(' AND ')}` : '';
      const { rows } = await this.readPool.query(`
        WITH clipped AS (
          SELECT e.id, k.kelurahan, e.kode_kelas, e.nama_kelas, e.metode_bobot,
                 e.versi_analisis AS versi_model,
                 'Sensitivitas tidak dihitung pada skenario Entropy (khusus baseline AHP)' AS status_sensitivitas,
                 public.ST_Multi(public.ST_CollectionExtract(public.ST_Intersection(e.geom, k.geom), 3)) AS clipped_geom
          FROM gis.wp_hasil_entropy e
          JOIN gis.batas_kelurahan k ON k.kelurahan = ${kelParam} AND public.ST_Intersects(e.geom, k.geom)
          WHERE 1=1 ${whereSql}
        )
        SELECT id, kelurahan, kode_kelas, nama_kelas, metode_bobot, versi_model, status_sensitivitas,
               ROUND(public.ST_Area(clipped_geom)::numeric / 10000.0, 4)::float AS luas_ha,
               public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(clipped_geom, 2.5), 4326), 5) AS geom_json
        FROM clipped
        WHERE NOT public.ST_IsEmpty(clipped_geom) AND public.ST_Area(clipped_geom) >= 50.0
        ORDER BY luas_ha DESC
        LIMIT 1500
      `, params);
      return toFeatureCollection(rows, {
        layer: 'wp_hasil_entropy',
        method: 'WP-Entropy',
        sensitivity_filter_ignored: Boolean(sNorm),
        sensitivity_filter_note: sensIgnoredNote,
        note: `Geometri WP-Entropy dipotong tepat pada batas Kelurahan ${kelurahan} melalui ST_Intersection.`,
      });
    }

    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT e.id, 'Kecamatan Klojen' AS kelurahan, e.kode_kelas, e.nama_kelas,
             e.metode_bobot, e.versi_analisis AS versi_model,
             'Sensitivitas tidak dihitung pada skenario Entropy (khusus baseline AHP)' AS status_sensitivitas,
             ROUND(e.luas_m2::numeric / 10000.0, 4)::float AS luas_ha,
             public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(e.geom, 3.0), 4326), 5) AS geom_json
      FROM gis.wp_hasil_entropy e
      ${whereSql}
      ORDER BY e.luas_m2 DESC
      LIMIT 1500
    `, params);
    return toFeatureCollection(rows, {
      layer: 'wp_hasil_entropy',
      method: 'WP-Entropy',
      sensitivity_filter_ignored: Boolean(sNorm),
      sensitivity_filter_note: sensIgnoredNote,
    });
  }

  async getSensitivityLayer({ kelurahan = '', sensitivitas = '', minFreq = null } = {}) {
    // True sensitivity layer from actual wp-sensitivity-change-frequency.tif (0..10 OAT ±20%)
    const params = [];
    const where = [];
    if (kelurahan) {
      params.push(kelurahan);
      where.push(`kelurahan = $${params.length}`);
    }
    const sNorm = String(sensitivitas || '').trim().toLowerCase();
    if (sNorm === 'stabil') {
      where.push(`frekuensi_ubah = 0`);
    } else if (sNorm === 'sensitif') {
      where.push(`frekuensi_ubah > 0`);
    }
    if (minFreq !== null && minFreq !== '' && Number.isFinite(Number(minFreq))) {
      params.push(Number(minFreq));
      where.push(`frekuensi_ubah >= $${params.length}`);
    }
    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT id, kode_kel, kelurahan, frekuensi_ubah, status_stabilitas, kategori_frekuensi,
             ROUND(luas_ha::numeric, 3)::float AS luas_ha, versi_analisis,
             public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(geom, 2.0), 4326), 5) AS geom_json
      FROM gis.wp_sensitivitas_zona
      ${whereSql}
      ORDER BY frekuensi_ubah DESC, luas_ha DESC
    `, params);
    return toFeatureCollection(rows, {
      layer: 'wp_sensitivitas_zona',
      source_raster: 'wp-sensitivity-change-frequency.tif',
      definition: 'Stabil: frekuensi_ubah = 0; Sensitif: frekuensi_ubah > 0 (dari 10 skenario OAT ±20% terhadap baseline WP-AHP).',
    });
  }

  async getLisaLayer({ mode = 'fdr_bh', cluster = '', kelurahan = '' } = {}) {
    const modeClean = mode === 'raw_uncorrected' ? 'raw_uncorrected' : 'fdr_bh';
    if (cluster && !ALLOWED_LISA_CLUSTERS.has(cluster)) {
      const err = new Error('Kategori LISA tidak valid.');
      err.statusCode = 400;
      throw err;
    }
    const params = [modeClean];
    const where = ['l.mode_koreksi = $1'];
    if (cluster) {
      params.push(cluster);
      where.push(`l.nama_klaster = $${params.length}`);
    }
    if (kelurahan) {
      params.push(kelurahan);
      where.push(`k.kelurahan = $${params.length}`);
    }
    const { rows } = await this.readPool.query(`
      SELECT l.id, l.mode_koreksi, l.kode_klaster, l.nama_klaster,
             COALESCE(k.kelurahan, 'Klojen') AS kelurahan,
             ROUND(l.luas_m2::numeric / 10000.0, 4)::float AS luas_ha,
             l.versi_analisis,
             public.ST_AsGeoJSON(public.ST_Transform(public.ST_SimplifyPreserveTopology(l.geom, 3.0), 4326), 5) AS geom_json
      FROM gis.lisa_zona l
      LEFT JOIN gis.batas_kelurahan k ON public.ST_Intersects(k.geom, public.ST_PointOnSurface(l.geom))
      WHERE ${where.join(' AND ')}
      ORDER BY l.luas_m2 DESC
      LIMIT 1400
    `, params);
    return toFeatureCollection(rows, { layer: 'lisa_zona', mode: modeClean });
  }

  async getPcaLayer({ kelurahan = '' } = {}) {
    const params = [];
    const where = [];
    if (kelurahan) {
      params.push(kelurahan);
      where.push(`kelurahan = $${params.length}`);
    }
    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT kode_kel, kelurahan, mean_c1_dist_m, kepadatan_jiwa_per_km2, mean_c3_dist_m,
             pct_terbangun, mean_c5_dist_m,
             ROUND(pc1_score::numeric, 4)::float AS pc1_score,
             ROUND(pc2_score::numeric, 4)::float AS pc2_score,
             cluster_pc1_id, cluster_pc1_label, cluster_pc1_desc,
             pct_fdr_hh, pct_fdr_ll, pct_wp_tinggi,
             public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6) AS geom_json
      FROM gis.pca_kelurahan
      ${whereSql}
      ORDER BY pc1_score DESC
    `, params);
    return toFeatureCollection(rows, { layer: 'pca_kelurahan' });
  }

  async getRecommendations({ kelurahan = '', status = '', q = '' } = {}) {
    const params = [];
    const where = [];
    if (kelurahan) {
      params.push(kelurahan);
      where.push(`kelurahan = $${params.length}`);
    }
    if (status) {
      params.push(status);
      where.push(`status_validasi = $${params.length}`);
    }
    if (q) {
      params.push(`%${q.trim()}%`);
      where.push(`(kode_lokasi ILIKE $${params.length} OR kelurahan ILIKE $${params.length} OR poi_terdekat ILIKE $${params.length} OR jalan_terdekat ILIKE $${params.length})`);
    }
    const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const { rows } = await this.readPool.query(`
      SELECT k.kode_lokasi, k.rank_kandidat, k.kelurahan,
             k.c1_skor, k.c2_skor, k.c3_skor, k.c4_skor, k.c5_skor,
             ROUND(k.wp_ahp_s::numeric, 6)::float AS wp_ahp_s,
             k.wp_ahp_v, k.wp_ahp_class, k.sens_change_freq,
             CASE WHEN k.sens_change_freq = 0 THEN 'Stabil (0/10 berubah)' ELSE k.sens_change_freq || '/10 skenario berubah' END AS status_sensitivitas,
             k.poi_terdekat, k.jalan_terdekat,
             COALESCE(v.status_validasi_aktual, k.status_validasi) AS status_validasi,
             COALESCE(v.jumlah_narasumber, 0)::int AS jumlah_narasumber,
             v.mean_kesesuaian_total, v.persen_setuju_layak,
             ROUND(public.ST_X(public.ST_Transform(k.geom, 4326))::numeric, 6)::float AS lon,
             ROUND(public.ST_Y(public.ST_Transform(k.geom, 4326))::numeric, 6)::float AS lat,
             ROUND(public.ST_X(k.geom)::numeric, 2)::float AS x_utm,
             ROUND(public.ST_Y(k.geom)::numeric, 2)::float AS y_utm,
             public.ST_AsGeoJSON(public.ST_Transform(k.geom, 4326), 6) AS geom_json
      FROM gis.wp_kandidat_15_lokasi k
      LEFT JOIN gis.validasi_narasumber_publik v ON v.kode_lokasi = k.kode_lokasi
      ${whereSql.replace(/\b(kelurahan|status_validasi|kode_lokasi|poi_terdekat|jalan_terdekat)\b/g, 'k.$1')}
      ORDER BY k.rank_kandidat ASC
    `, params);

    return toFeatureCollection(rows, {
      layer: 'wp_kandidat_15_lokasi',
      disclaimer: 'Rekomendasi hasil model spasial WP-AHP (zona Tinggi stabil); bukan penetapan resmi titik berhenti atau jaminan keselamatan lalu lintas.',
    });
  }

  async getRecommendationById(kode) {
    const clean = String(kode || '').trim().toUpperCase();
    if (!/^KND_\d{2}$/.test(clean)) {
      const err = new Error('Format kode lokasi tidak valid (gunakan KND_01 sampai KND_15).');
      err.statusCode = 400;
      throw err;
    }
    const { rows } = await this.readPool.query(`
      SELECT kode_lokasi, rank_kandidat, kelurahan,
             c1_skor, c2_skor, c3_skor, c4_skor, c5_skor,
             ROUND(wp_ahp_s::numeric, 6)::float AS wp_ahp_s,
             wp_ahp_v, wp_ahp_class, sens_change_freq,
             poi_terdekat, jalan_terdekat, status_validasi,
             ROUND(public.ST_X(public.ST_Transform(geom, 4326))::numeric, 6)::float AS lon,
             ROUND(public.ST_Y(public.ST_Transform(geom, 4326))::numeric, 6)::float AS lat,
             ROUND(public.ST_X(geom)::numeric, 2)::float AS x_utm,
             ROUND(public.ST_Y(geom)::numeric, 2)::float AS y_utm,
             public.ST_AsGeoJSON(public.ST_Transform(geom, 4326), 6) AS geom_json
      FROM gis.wp_kandidat_15_lokasi
      WHERE kode_lokasi = $1
    `, [clean]);
    if (!rows.length) {
      const err = new Error(`Kandidat ${clean} tidak ditemukan.`);
      err.statusCode = 404;
      throw err;
    }
    const { geom_json, ...props } = rows[0];
    return {
      ok: true,
      feature: { type: 'Feature', geometry: JSON.parse(geom_json), properties: props },
    };
  }

  async queryRadius({ lat, lon, radius }) {
    const latNum = Number(lat);
    const lonNum = Number(lon);
    const radNum = Number(radius);
    if (!Number.isFinite(latNum) || !Number.isFinite(lonNum) || !Number.isFinite(radNum)) {
      const err = new Error('Parameter lat, lon, dan radius harus berupa angka valid.');
      err.statusCode = 400;
      throw err;
    }
    if (latNum < -8.10 || latNum > -7.85 || lonNum < 112.50 || lonNum > 112.75) {
      const err = new Error('Koordinat berada jauh di luar wilayah Kota Malang / Kecamatan Klojen.');
      err.statusCode = 400;
      throw err;
    }
    if (radNum < 25 || radNum > 3000) {
      const err = new Error('Radius pencarian harus berada antara 25 meter dan 3000 meter.');
      err.statusCode = 400;
      throw err;
    }

    const [locRes, candRes, poiRes, zoneRes] = await Promise.all([
      this.readPool.query(`
        WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($1, $2), 4326), 32749) AS g)
        SELECT
          EXISTS(SELECT 1 FROM gis.batas_kecamatan b, pt WHERE public.ST_Intersects(b.geom, pt.g)) AS inside_klojen,
          (SELECT k.kelurahan FROM gis.batas_kelurahan k, pt WHERE public.ST_Intersects(k.geom, pt.g) LIMIT 1) AS kelurahan_titik,
          ROUND(public.ST_X(pt.g)::numeric, 2)::float AS x_utm,
          ROUND(public.ST_Y(pt.g)::numeric, 2)::float AS y_utm
        FROM pt
      `, [lonNum, latNum]),
      this.readPool.query(`
        WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($1, $2), 4326), 32749) AS g)
        SELECT c.kode_lokasi, c.rank_kandidat, c.kelurahan, c.wp_ahp_class,
               ROUND(c.wp_ahp_s::numeric, 4)::float AS wp_ahp_s,
               c.poi_terdekat, c.jalan_terdekat, c.sens_change_freq, c.status_validasi,
               ROUND(public.ST_Distance(c.geom, pt.g)::numeric, 1)::float AS jarak_m,
               ROUND(public.ST_X(public.ST_Transform(c.geom, 4326))::numeric, 6)::float AS lon,
               ROUND(public.ST_Y(public.ST_Transform(c.geom, 4326))::numeric, 6)::float AS lat
        FROM gis.wp_kandidat_15_lokasi c, pt
        WHERE public.ST_DWithin(c.geom, pt.g, $3)
        ORDER BY jarak_m ASC, c.rank_kandidat ASC
      `, [lonNum, latNum, radNum]),
      this.readPool.query(`
        WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($1, $2), 4326), 32749) AS g)
        SELECT p.id, COALESCE(NULLIF(trim(p.nama), ''), p.kategori) AS nama, p.kategori,
               ROUND(public.ST_Distance(p.geom, pt.g)::numeric, 1)::float AS jarak_m,
               ROUND(public.ST_X(public.ST_Transform(p.geom, 4326))::numeric, 6)::float AS lon,
               ROUND(public.ST_Y(public.ST_Transform(p.geom, 4326))::numeric, 6)::float AS lat
        FROM gis.poi p, pt
        WHERE public.ST_DWithin(p.geom, pt.g, $3)
        ORDER BY jarak_m ASC
        LIMIT 20
      `, [lonNum, latNum, radNum]),
      this.readPool.query(`
        WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($1, $2), 4326), 32749) AS g)
        SELECT z.kelurahan, z.nama_kelas, z.status_sensitivitas,
               ROUND(public.ST_Distance(z.geom, pt.g)::numeric, 1)::float AS jarak_tepi_m,
               ROUND(z.luas_ha::numeric, 2)::float AS luas_ha
        FROM gis.wp_zona_kesesuaian z, pt
        WHERE public.ST_DWithin(z.geom, pt.g, $3)
        ORDER BY z.kode_kelas DESC, jarak_tepi_m ASC
        LIMIT 12
      `, [lonNum, latNum, radNum]),
    ]);

    return {
      ok: true,
      query: {
        lat: latNum,
        lon: lonNum,
        radius_m: radNum,
        crs_calculation: 'EPSG:32749',
        method: 'PostGIS ST_DWithin & ST_Distance (meter)',
        ...locRes.rows[0],
      },
      summary: {
        candidates_found: candRes.rows.length,
        poi_found_top20: poiRes.rows.length,
        zones_intersecting: zoneRes.rows.length,
      },
      candidates: candRes.rows,
      nearby_poi: poiRes.rows,
      suitability_zones: zoneRes.rows,
    };
  }

  async getAnalysisWeights() {
    const weights = this._getArtifact('weights', 'data/processed/weights/weights_summary.json');
    const comp = this._getArtifact('wp_comp', 'data/processed/wp/comparison/wp_comparison_manifest.json');
    const cls = this._getArtifact('wp_cls', 'data/processed/wp/wp_classification_manifest.json');
    const sens = this._getArtifact('sens', 'data/processed/wp/sensitivity/sensitivity_manifest.json');
    const { rows: sensRows } = await this.readPool.query(`
      SELECT scenario, criterion, delta_pre_norm_pct, weight_initial, weight_final_norm,
             changed_pixels, changed_pct, upgraded_pixels, downgraded_pixels, changed_area_ha
      FROM gis.wp_sensitivitas
      ORDER BY changed_pct DESC
    `);
    return {
      ok: true,
      weights,
      wp_classification: cls,
      wp_comparison: comp,
      sensitivity_summary: sens?.aggregate_frequency ?? null,
      sensitivity_ranking: sens?.ranking ?? null,
      sensitivity_scenarios: sensRows,
    };
  }

  async getAnalysisMoran() {
    const { rows: globalRows } = await this.readPool.query(`
      SELECT kode_analisis, variabel, unit_analisis, metode_bobot, jumlah_obs, s0,
             moran_i, expected_i, z_score_rand, p_value_rand, z_score_perm, p_value_perm,
             permutasi, random_seed, alpha, signifikan, interpretasi, diagnostik_json
      FROM gis.moran_global
      ORDER BY id ASC
    `);
    const { rows: kelRows } = await this.readPool.query(`
      SELECT kode_kel, kelurahan, piksel_valid, luas_ha, mean_wp_ahp_v, pct_wp_tinggi,
             mean_local_i, pct_fdr_hh, pct_fdr_ll, pct_fdr_hl, pct_fdr_lh, pct_fdr_ns,
             pct_raw_hh, pct_raw_ll, pct_signifikan_fdr, dominasi_lisa_fdr
      FROM gis.lisa_kelurahan_ringkasan
      ORDER BY pct_fdr_hh DESC
    `);
    const lisa = this._getArtifact('lisa', 'data/processed/spatial_stats/lisa_summary.json');
    return {
      ok: true,
      global_moran: globalRows,
      lisa_summary: lisa?.lisa ?? null,
      lisa_kelurahan: kelRows,
    };
  }

  async getAnalysisPca() {
    const { rows: kelRows } = await this.readPool.query(`
      SELECT kode_kel, kelurahan, mean_c1_dist_m, kepadatan_jiwa_per_km2, mean_c3_dist_m,
             pct_terbangun, mean_c5_dist_m, pc1_score, pc2_score,
             cluster_pc1_id, cluster_pc1_label, cluster_pc1_desc,
             pct_fdr_hh, pct_fdr_ll, pct_wp_tinggi
      FROM gis.pca_kelurahan
      ORDER BY pc1_score DESC
    `);
    const { rows: metaRows } = await this.readPool.query(`
      SELECT kunci, nilai_json FROM gis.pca_metadata
    `);
    const meta = {};
    for (const r of metaRows) meta[r.kunci] = r.nilai_json;
    return { ok: true, metadata: meta, kelurahan: kelRows };
  }

  async getAnalysisEvaluation() {
    const lc = this._getArtifact('eval_lc', 'data/processed/evaluation/landcover_evaluation_summary.json');
    const wp = this._getArtifact('eval_wp', 'data/processed/evaluation/wp_evaluation_summary.json');
    const { rows: [pub] } = await this.readPool.query(`
      SELECT jumlah_pengiriman, jumlah_disahkan, status_verifikasi
      FROM gis.webgis_stats_publik
      WHERE kunci = 'ringkasan_survei'
    `);
    const disahkan = pub ? pub.jumlah_disahkan : 0;
    const total = pub ? pub.jumlah_pengiriman : 101;
    return {
      ok: true,
      status_evaluasi: disahkan === total && total > 0
        ? `terverifikasi_manusia_${disahkan}_dari_${total}`
        : `sementara_menunggu_konfirmasi_foto_manusia_${disahkan}_dari_${total}`,
      status_verifikasi_teks: pub?.status_verifikasi || '',
      note_pemisahan: 'Metrik Spatial Cross-Validation pengembangan (Tahap 5, ESA WorldCover weak labels) dipisahkan secara tegas dari hasil uji lapangan independen sementara (Tahap 10).',
      landcover: lc,
      weighted_product: wp,
    };
  }

  resolveFigurePath(stage, filename) {
    const allowed = FIGURE_ALLOWLIST[stage];
    if (!allowed || !allowed.has(filename)) return null;
    const full = join(ROOT, 'evidence', stage, filename);
    return existsSync(full) ? full : null;
  }

  async createFeedback(payload) {
    const nama = String(payload?.nama_pelapor || 'Anonim').trim().slice(0, 80) || 'Anonim';
    const kategori = String(payload?.kategori || '').trim();
    const deskripsi = String(payload?.deskripsi || '').trim();
    const penilaianRaw = payload?.penilaian_kesesuaian ? String(payload.penilaian_kesesuaian).trim() : null;
    const lat = Number(payload?.lat);
    const lon = Number(payload?.lon);
    const isTest = Boolean(payload?.is_test_record === true);

    if (!ALLOWED_FEEDBACK_CATEGORIES.has(kategori)) {
      const err = new Error('Kategori masukan tidak valid.');
      err.statusCode = 400;
      throw err;
    }
    if (deskripsi.length < 10 || deskripsi.length > 1000) {
      const err = new Error('Deskripsi masukan harus antara 10 hingga 1000 karakter.');
      err.statusCode = 400;
      throw err;
    }
    if (penilaianRaw !== null && !ALLOWED_SUITABILITY_CLASSES.has(penilaianRaw)) {
      const err = new Error('Penilaian kesesuaian opsional harus Rendah, Sedang, atau Tinggi.');
      err.statusCode = 400;
      throw err;
    }
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      const err = new Error('Koordinat lokasi pada peta wajib dipilih (lat/lon valid).');
      err.statusCode = 400;
      throw err;
    }

    // Validate point inside Kecamatan Klojen via PostGIS
    const { rows: [geoCheck] } = await this.readPool.query(`
      WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($1, $2), 4326), 32749) AS g)
      SELECT
        EXISTS(SELECT 1 FROM gis.batas_kecamatan b, pt WHERE public.ST_Intersects(b.geom, pt.g)) AS inside_klojen,
        (SELECT k.kelurahan FROM gis.batas_kelurahan k, pt WHERE public.ST_Intersects(k.geom, pt.g) LIMIT 1) AS kelurahan
    `, [lon, lat]);

    if (!geoCheck || !geoCheck.inside_klojen) {
      const err = new Error('Lokasi masukan harus berada di dalam wilayah penelitian Kecamatan Klojen.');
      err.statusCode = 400;
      throw err;
    }

    const { rows: [inserted] } = await this.writePool.query(`
      INSERT INTO gis.masukan_masyarakat (
        nama_pelapor, kategori, deskripsi, penilaian_kesesuaian,
        kelurahan, lon_4326, lat_4326, status_moderasi, is_test_record, geom
      ) VALUES (
        $1, $2, $3, $4, $5, $6, $7, 'menunggu_tinjauan', $8,
        public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint($6, $7), 4326), 32749)
      )
      RETURNING id, kategori, kelurahan, status_moderasi, created_at
    `, [nama, kategori, deskripsi, penilaianRaw, geoCheck.kelurahan, lon, lat, isTest]);

    return {
      ok: true,
      message: 'Masukan masyarakat berhasil disimpan ke database penelitian untuk ditinjau. Masukan tidak mengubah bobot atau hasil WP secara otomatis.',
      record: inserted,
    };
  }

  async getPublicFeedbackSummary() {
    const [byCat, byStatus] = await Promise.all([
      this.readPool.query(`
        SELECT kategori, count(*)::int AS jumlah
        FROM gis.masukan_masyarakat
        WHERE is_test_record = FALSE
        GROUP BY kategori
        ORDER BY jumlah DESC
      `),
      this.readPool.query(`
        SELECT status_moderasi, count(*)::int AS jumlah
        FROM gis.masukan_masyarakat
        WHERE is_test_record = FALSE
        GROUP BY status_moderasi
      `),
    ]);
    return {
      ok: true,
      privacy_note: 'Hanya menampilkan ringkasan agregat; identitas dan deskripsi pelapor tidak dibuka ke publik.',
      by_category: byCat.rows,
      by_status: byStatus.rows,
    };
  }

  async listAdminFeedback({ status = '' } = {}) {
    const params = [];
    const where = ['is_test_record = FALSE'];
    if (status && ALLOWED_MODERASI.has(status)) {
      params.push(status);
      where.push(`status_moderasi = $${params.length}`);
    }
    const { rows } = await this.readPool.query(`
      SELECT id, nama_pelapor, kategori, deskripsi, penilaian_kesesuaian,
             kelurahan, lon_4326, lat_4326, status_moderasi, catatan_moderasi, created_at, updated_at
      FROM gis.masukan_masyarakat
      WHERE ${where.join(' AND ')}
      ORDER BY created_at DESC
      LIMIT 200
    `, params);
    return { ok: true, count: rows.length, items: rows };
  }

  async updateAdminFeedbackStatus(id, { status_moderasi, catatan_moderasi = null }) {
    const numId = Number(id);
    if (!Number.isInteger(numId) || numId < 1) {
      const err = new Error('ID masukan tidak valid.');
      err.statusCode = 400;
      throw err;
    }
    if (!ALLOWED_MODERASI.has(status_moderasi)) {
      const err = new Error('Status moderasi harus menunggu_tinjauan, ditinjau, diterima, atau ditolak.');
      err.statusCode = 400;
      throw err;
    }
    const { rows } = await this.writePool.query(`
      UPDATE gis.masukan_masyarakat
      SET status_moderasi = $1, catatan_moderasi = $2, updated_at = NOW()
      WHERE id = $3
      RETURNING id, status_moderasi, updated_at
    `, [status_moderasi, catatan_moderasi ? String(catatan_moderasi).slice(0, 500) : null, numId]);
    if (!rows.length) {
      const err = new Error('Masukan tidak ditemukan.');
      err.statusCode = 404;
      throw err;
    }
    return { ok: true, updated: rows[0] };
  }
}

module.exports = { DataService };
