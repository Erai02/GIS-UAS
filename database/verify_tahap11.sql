-- Verifikasi Read-Only Database PostGIS Tahap 11 (UAS SIG Kecamatan Klojen)
-- Jalankan melalui HeidiSQL atau psql pada database uas_gis_klojen (user klojen_app).

-- 1. Identitas database & versi PostGIS
SELECT current_database() AS database_aktif,
       current_user AS user_aktif,
       version() AS postgresql_version,
       public.postgis_full_version() AS postgis_version;

-- 2. Ringkasan jumlah fitur seluruh tabel & view (Tahap 3 – 11)
SELECT 'batas_kecamatan' AS objek, count(*)::int AS jumlah FROM gis.batas_kecamatan
UNION ALL SELECT 'batas_kelurahan', count(*)::int FROM gis.batas_kelurahan
UNION ALL SELECT 'jaringan_jalan', count(*)::int FROM gis.jaringan_jalan
UNION ALL SELECT 'persimpangan_jalan', count(*)::int FROM gis.persimpangan_jalan
UNION ALL SELECT 'poi', count(*)::int FROM gis.poi
UNION ALL SELECT 'kepadatan_penduduk', count(*)::int FROM gis.kepadatan_penduduk
UNION ALL SELECT 'survei_staging', count(*)::int FROM gis.survei_staging
UNION ALL SELECT 'survei_kandidat_wp_t41', count(*)::int FROM gis.survei_kandidat_wp_t41
UNION ALL SELECT 'survei_kandidat_uji_citra_t41', count(*)::int FROM gis.survei_kandidat_uji_citra_t41
UNION ALL SELECT 'tutupan_lahan', count(*)::int FROM gis.tutupan_lahan
UNION ALL SELECT 'wp_hasil_ahp', count(*)::int FROM gis.wp_hasil_ahp
UNION ALL SELECT 'wp_hasil_entropy', count(*)::int FROM gis.wp_hasil_entropy
UNION ALL SELECT 'wp_zona_kesesuaian', count(*)::int FROM gis.wp_zona_kesesuaian
UNION ALL SELECT 'wp_kelurahan_ringkasan', count(*)::int FROM gis.wp_kelurahan_ringkasan
UNION ALL SELECT 'wp_kandidat_15_lokasi', count(*)::int FROM gis.wp_kandidat_15_lokasi
UNION ALL SELECT 'wp_sensitivitas', count(*)::int FROM gis.wp_sensitivitas
UNION ALL SELECT 'moran_global', count(*)::int FROM gis.moran_global
UNION ALL SELECT 'lisa_zona', count(*)::int FROM gis.lisa_zona
UNION ALL SELECT 'lisa_kelurahan_ringkasan', count(*)::int FROM gis.lisa_kelurahan_ringkasan
UNION ALL SELECT 'pca_kelurahan', count(*)::int FROM gis.pca_kelurahan
UNION ALL SELECT 'pca_metadata', count(*)::int FROM gis.pca_metadata
UNION ALL SELECT 'masukan_masyarakat', count(*)::int FROM gis.masukan_masyarakat;

-- 3. Hasil Global Moran's I
SELECT kode_analisis, variabel, jumlah_obs, ROUND(moran_i::numeric, 6) AS moran_i,
       ROUND(expected_i::numeric, 6) AS expected_i, ROUND(z_score_rand::numeric, 2) AS z_rand,
       p_value_perm, signifikan
FROM gis.moran_global
ORDER BY id;

-- 4. Distribusi luas poligon LISA per mode koreksi & klaster
SELECT mode_koreksi, kode_klaster, nama_klaster, count(*)::int AS jumlah_poligon,
       ROUND(SUM(luas_m2)::numeric / 10000.0, 2) AS luas_ha
FROM gis.lisa_zona
GROUP BY mode_koreksi, kode_klaster, nama_klaster
ORDER BY mode_koreksi, kode_klaster;

-- 5. Ringkasan PCA & perbandingan LISA pada 11 kelurahan
SELECT p.kelurahan, ROUND(p.pc1_score::numeric, 3) AS pc1, ROUND(p.pc2_score::numeric, 3) AS pc2,
       p.cluster_pc1_label, l.pct_fdr_hh, l.pct_fdr_ll, l.pct_wp_tinggi, l.dominasi_lisa_fdr
FROM gis.pca_kelurahan p
JOIN gis.lisa_kelurahan_ringkasan l ON l.kode_kel = p.kode_kel
ORDER BY p.pc1_score DESC;

-- 6. Validitas geometri & konsistensi SRID EPSG:32749 untuk seluruh layer spasial baru Tahap 9–11
SELECT 'lisa_zona' AS layer, count(*)::int AS n,
       bool_and(public.ST_SRID(geom) = 32749) AS srid_32749,
       bool_and(public.ST_IsValid(geom)) AS all_valid
FROM gis.lisa_zona
UNION ALL
SELECT 'lisa_kelurahan_ringkasan', count(*)::int, bool_and(public.ST_SRID(geom) = 32749), bool_and(public.ST_IsValid(geom))
FROM gis.lisa_kelurahan_ringkasan
UNION ALL
SELECT 'pca_kelurahan', count(*)::int, bool_and(public.ST_SRID(geom) = 32749), bool_and(public.ST_IsValid(geom))
FROM gis.pca_kelurahan
UNION ALL
SELECT 'masukan_masyarakat', count(*)::int,
       COALESCE(bool_and(public.ST_SRID(geom) = 32749), TRUE),
       COALESCE(bool_and(public.ST_IsValid(geom)), TRUE)
FROM gis.masukan_masyarakat;

-- 7. Daftar indeks spasial GiST pada schema gis
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'gis' AND indexdef ILIKE '%USING gist%'
ORDER BY tablename, indexname;
