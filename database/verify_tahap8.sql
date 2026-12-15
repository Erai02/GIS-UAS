-- PostgreSQL / HeidiSQL — Verifikasi Read-Only Tahap 6, 7, dan 8
-- Jalankan seluruh skrip pada koneksi uas_gis_klojen (user: klojen_app).
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog, public;

-- 1. Database aktif, user, mode read-only, versi PostGIS
SELECT current_database() AS basis_data,
       current_user AS user_aktif,
       current_setting('transaction_read_only') AS hanya_baca,
       PostGIS_Version() AS versi_postgis;

-- 2. Jumlah fitur seluruh layer publik, survei, tutupan lahan, dan hasil WP
SELECT 'batas_kecamatan' AS tabel, count(*) AS jumlah FROM gis.batas_kecamatan
UNION ALL SELECT 'batas_kelurahan', count(*) FROM gis.batas_kelurahan
UNION ALL SELECT 'jaringan_jalan', count(*) FROM gis.jaringan_jalan
UNION ALL SELECT 'persimpangan_jalan', count(*) FROM gis.persimpangan_jalan
UNION ALL SELECT 'poi', count(*) FROM gis.poi
UNION ALL SELECT 'kepadatan_penduduk', count(*) FROM gis.kepadatan_penduduk
UNION ALL SELECT 'survei_staging', count(*) FROM gis.survei_staging
UNION ALL SELECT 'survei_validasi_t41', count(*) FROM gis.survei_validasi_t41
UNION ALL SELECT 'tutupan_lahan', count(*) FROM gis.tutupan_lahan
UNION ALL SELECT 'wp_hasil_ahp', count(*) FROM gis.wp_hasil_ahp
UNION ALL SELECT 'wp_hasil_entropy', count(*) FROM gis.wp_hasil_entropy
UNION ALL SELECT 'wp_zona_kesesuaian', count(*) FROM gis.wp_zona_kesesuaian
UNION ALL SELECT 'wp_kelurahan_ringkasan', count(*) FROM gis.wp_kelurahan_ringkasan
UNION ALL SELECT 'wp_kandidat_15_lokasi', count(*) FROM gis.wp_kandidat_15_lokasi
UNION ALL SELECT 'wp_sensitivitas', count(*) FROM gis.wp_sensitivitas
ORDER BY 1;

-- 3. Distribusi kelas & luas WP-AHP dan WP-Entropy
SELECT metode_bobot, kode_kelas, nama_kelas,
       count(*) AS poligon,
       round(sum(ST_Area(geom))::numeric, 2) AS luas_m2,
       round((sum(ST_Area(geom))/10000.0)::numeric, 4) AS luas_ha,
       round((sum(ST_Area(geom)) / sum(sum(ST_Area(geom))) OVER (PARTITION BY metode_bobot) * 100.0)::numeric, 2) AS persen
FROM (
    SELECT metode_bobot, kode_kelas, nama_kelas, geom FROM gis.wp_hasil_ahp
    UNION ALL
    SELECT metode_bobot, kode_kelas, nama_kelas, geom FROM gis.wp_hasil_entropy
) u
GROUP BY metode_bobot, kode_kelas, nama_kelas
ORDER BY metode_bobot, kode_kelas;

-- 4. Ringkasan 10 skenario sensitivitas OAT ±20%
SELECT scenario, criterion, delta_pre_norm_pct,
       round(weight_initial::numeric, 6) AS w_awal,
       round(weight_final_norm::numeric, 6) AS w_akhir,
       changed_pixels, changed_pct, upgraded_pixels, downgraded_pixels, changed_area_ha
FROM gis.wp_sensitivitas
ORDER BY criterion, delta_pre_norm_pct;

-- 5. Validitas geometri & SRID seluruh layer hasil Tahap 8
SELECT 'wp_hasil_ahp' AS tabel, count(*) AS fitur, min(ST_SRID(geom)) AS srid_min, max(ST_SRID(geom)) AS srid_max,
       count(*) FILTER (WHERE NOT ST_IsValid(geom)) AS invalid, count(*) FILTER (WHERE ST_IsEmpty(geom)) AS kosong
FROM gis.wp_hasil_ahp
UNION ALL
SELECT 'wp_hasil_entropy', count(*), min(ST_SRID(geom)), max(ST_SRID(geom)),
       count(*) FILTER (WHERE NOT ST_IsValid(geom)), count(*) FILTER (WHERE ST_IsEmpty(geom))
FROM gis.wp_hasil_entropy
UNION ALL
SELECT 'wp_zona_kesesuaian', count(*), min(ST_SRID(geom)), max(ST_SRID(geom)),
       count(*) FILTER (WHERE NOT ST_IsValid(geom)), count(*) FILTER (WHERE ST_IsEmpty(geom))
FROM gis.wp_zona_kesesuaian
UNION ALL
SELECT 'wp_kelurahan_ringkasan', count(*), min(ST_SRID(geom)), max(ST_SRID(geom)),
       count(*) FILTER (WHERE NOT ST_IsValid(geom)), count(*) FILTER (WHERE ST_IsEmpty(geom))
FROM gis.wp_kelurahan_ringkasan
UNION ALL
SELECT 'wp_kandidat_15_lokasi', count(*), min(ST_SRID(geom)), max(ST_SRID(geom)),
       count(*) FILTER (WHERE NOT ST_IsValid(geom)), count(*) FILTER (WHERE ST_IsEmpty(geom))
FROM gis.wp_kandidat_15_lokasi;

-- 6. Indeks spasial GiST pada tabel WP Tahap 8
SELECT tablename, indexname FROM pg_indexes
WHERE schemaname = 'gis' AND indexdef ILIKE '%USING gist%' AND tablename LIKE 'wp_%'
ORDER BY tablename, indexname;

-- 7. Metadata bobot & sensitivitas
SELECT key, versi, diperbarui_utc FROM gis.wp_metadata ORDER BY key;

-- 8. Blok assertion otomatis (ON_ERROR_STOP)
DO $$
DECLARE
  bad_idx text;
  n_ov integer;
BEGIN
  IF current_database() <> 'uas_gis_klojen' OR current_setting('transaction_read_only') <> 'on' THEN
    RAISE EXCEPTION 'Koneksi atau mode read-only salah';
  END IF;
  IF (SELECT count(*) FROM gis.batas_kecamatan) <> 1
     OR (SELECT count(*) FROM gis.batas_kelurahan) <> 11
     OR (SELECT count(*) FROM gis.jaringan_jalan) <> 3163
     OR (SELECT count(*) FROM gis.persimpangan_jalan) <> 2246
     OR (SELECT count(*) FROM gis.poi) <> 1788
     OR (SELECT count(*) FROM gis.kepadatan_penduduk) <> 11
     OR (SELECT count(*) FROM gis.tutupan_lahan) <> 983 THEN
    RAISE EXCEPTION 'Layer baseline Tahap 3–5 berubah';
  END IF;
  IF (SELECT count(*) FROM gis.wp_sensitivitas) <> 10
     OR (SELECT count(*) FROM gis.wp_kelurahan_ringkasan) <> 11
     OR (SELECT count(*) FROM gis.wp_kandidat_15_lokasi) <> 15 THEN
    RAISE EXCEPTION 'Jumlah baris tabel Tahap 8 tidak sesuai kontrak (10 sensitivitas / 11 kelurahan / 15 kandidat)';
  END IF;
  IF EXISTS (SELECT FROM gis.wp_hasil_ahp WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom) OR ST_SRID(geom) <> 32749)
     OR EXISTS (SELECT FROM gis.wp_hasil_entropy WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom) OR ST_SRID(geom) <> 32749) THEN
    RAISE EXCEPTION 'Geometri invalid/kosong/SRID salah pada hasil WP';
  END IF;
  SELECT count(*) INTO n_ov FROM gis.wp_hasil_ahp a
  JOIN gis.wp_hasil_ahp b ON a.id < b.id AND a.geom && b.geom
  WHERE ST_Relate(a.geom, b.geom, '2********');
  IF n_ov > 0 THEN
    RAISE EXCEPTION 'Ditemukan % overlap pada gis.wp_hasil_ahp', n_ov;
  END IF;
  WITH wanted(rel) AS (
    SELECT unnest(ARRAY['wp_hasil_ahp','wp_hasil_entropy','wp_zona_kesesuaian','wp_kelurahan_ringkasan','wp_kandidat_15_lokasi'])
  )
  SELECT string_agg(w.rel, ', ' ORDER BY w.rel) INTO bad_idx
  FROM wanted w
  WHERE NOT EXISTS (
    SELECT FROM pg_index i
    JOIN pg_class c ON c.oid = i.indexrelid
    JOIN pg_am am ON am.oid = c.relam
    WHERE i.indrelid = to_regclass('gis.' || w.rel) AND am.amname = 'gist' AND i.indisvalid AND i.indisready
  );
  IF bad_idx IS NOT NULL THEN
    RAISE EXCEPTION 'Indeks GiST hilang pada: %', bad_idx;
  END IF;
END $$;
COMMIT;
