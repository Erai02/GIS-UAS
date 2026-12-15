-- PostgreSQL / HeidiSQL — Verifikasi Read-Only Tahap 4.1 dan Tahap 5
-- Jalankan seluruh skrip pada koneksi database uas_gis_klojen (user: klojen_app).
-- Hanya agregat; tidak mencetak NIM, koordinat individu, nama surveyor, atau referensi foto.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog, public;

-- 1. Identitas database, user aktif, mode hanya-baca, versi PostGIS
SELECT current_database() AS basis_data,
       current_user AS user_aktif,
       current_setting('transaction_read_only') AS hanya_baca,
       PostGIS_Version() AS versi_postgis;

-- 2. Jumlah fitur seluruh layer publik (harus tetap utuh 1/11/3163/2246/1788/11)
SELECT 'batas_kecamatan' AS layer_publik, count(*) AS jumlah FROM gis.batas_kecamatan
UNION ALL SELECT 'batas_kelurahan', count(*) FROM gis.batas_kelurahan
UNION ALL SELECT 'jaringan_jalan', count(*) FROM gis.jaringan_jalan
UNION ALL SELECT 'persimpangan_jalan', count(*) FROM gis.persimpangan_jalan
UNION ALL SELECT 'poi', count(*) FROM gis.poi
UNION ALL SELECT 'kepadatan_penduduk', count(*) FROM gis.kepadatan_penduduk
ORDER BY 1;

-- 3. Ringkasan survei Tahap 4 & validasi multidimensi Tahap 4.1
SELECT count(*) AS total_pengiriman,
       count(*) FILTER (WHERE valid_struktur) AS lolos_struktur,
       count(*) FILTER (WHERE valid_bukti_lapangan = 'terverifikasi_manusia') AS bukti_disahkan_manusia,
       count(*) FILTER (WHERE layak_wp_ketat) AS kandidat_wp_ketat_t4,
       count(*) FILTER (WHERE layak_wp_inklusif) AS kandidat_wp_inklusif_t41,
       count(*) FILTER (WHERE layak_uji_citra_tier1) AS kandidat_uji_citra_gps_le10m,
       count(*) FILTER (WHERE layak_uji_citra_tier2) AS kandidat_uji_citra_homogen_le20m,
       count(*) FILTER (WHERE perlu_pemeriksaan_t41) AS memerlukan_pemeriksaan
FROM gis.survei_validasi_t41;

-- 4. Distribusi titik survei per surveyor (A–D)
SELECT surveyor,
       count(*) AS total_kirim,
       count(*) FILTER (WHERE valid_struktur) AS lolos_struktur,
       count(*) FILTER (WHERE valid_bukti_lapangan = 'terverifikasi_manusia') AS disahkan_manusia,
       count(*) FILTER (WHERE layak_wp_inklusif) AS kandidat_wp,
       count(*) FILTER (WHERE layak_uji_citra_tier1) AS uji_citra_t1,
       count(*) FILTER (WHERE layak_uji_citra_tier2) AS uji_citra_t2,
       count(*) FILTER (WHERE valid_identitas_surveyor <> 'konsisten_otomatis') AS anomali_identitas
FROM gis.survei_validasi_t41
GROUP BY surveyor
ORDER BY surveyor;

-- 5. Jumlah fitur, distribusi kelas, dan luas tutupan lahan (gis.tutupan_lahan)
SELECT kode_kelas,
       kelas,
       metode,
       versi_model,
       status_model,
       count(*) AS jumlah_poligon,
       round(sum(ST_Area(geom))::numeric, 2) AS luas_m2,
       round((sum(ST_Area(geom)) / 10000.0)::numeric, 4) AS luas_ha,
       round((sum(ST_Area(geom)) / sum(sum(ST_Area(geom))) OVER () * 100.0)::numeric, 2) AS persen_luas
FROM gis.tutupan_lahan
GROUP BY kode_kelas, kelas, metode, versi_model, status_model
ORDER BY kode_kelas;

-- 6. Pemeriksaan geometri, SRID, invalid, kosong pada gis.tutupan_lahan & gis.survei_validasi_t41
SELECT 'tutupan_lahan' AS tabel,
       count(*) AS fitur,
       min(ST_SRID(geom)) AS srid_min,
       max(ST_SRID(geom)) AS srid_max,
       count(*) FILTER (WHERE NOT ST_IsValid(geom)) AS invalid,
       count(*) FILTER (WHERE ST_IsEmpty(geom)) AS kosong
FROM gis.tutupan_lahan
UNION ALL
SELECT 'survei_validasi_t41',
       count(*),
       min(ST_SRID(geom)),
       max(ST_SRID(geom)),
       count(*) FILTER (WHERE NOT ST_IsValid(geom)),
       count(*) FILTER (WHERE ST_IsEmpty(geom))
FROM gis.survei_validasi_t41;

-- 7. Daftar indeks spasial GiST aktif di skema gis
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'gis' AND indexdef ILIKE '%USING gist%'
ORDER BY tablename, indexname;

-- 8. Metadata klasifikasi tutupan lahan
SELECT id, sumber, status, detail->>'model_kandidat' AS model_kandidat,
       detail->>'versi_model' AS versi_model,
       detail->>'status_model' AS status_model,
       detail->>'sensing_date' AS tanggal_citra,
       detail->>'luas_total_m2' AS luas_total_m2
FROM gis.metadata_dataset
WHERE id IN ('tutupan_lahan', 'sentinel_2b_l2a', 'titik_survei')
ORDER BY id;

-- 9. Assertion blok otomatis (gagal bila kontrak struktural Tahap 5 tidak terpenuhi)
DO $$
DECLARE
  bad_idx text;
  n_ov integer;
BEGIN
  IF current_database() <> 'uas_gis_klojen' OR current_setting('transaction_read_only') <> 'on' THEN
    RAISE EXCEPTION 'Koneksi atau mode read-only tidak sesuai';
  END IF;
  IF (SELECT count(*) FROM gis.batas_kecamatan) <> 1
     OR (SELECT count(*) FROM gis.batas_kelurahan) <> 11
     OR (SELECT count(*) FROM gis.jaringan_jalan) <> 3163
     OR (SELECT count(*) FROM gis.persimpangan_jalan) <> 2246
     OR (SELECT count(*) FROM gis.poi) <> 1788
     OR (SELECT count(*) FROM gis.kepadatan_penduduk) <> 11 THEN
    RAISE EXCEPTION 'Jumlah fitur layer publik berubah dari baseline Tahap 3';
  END IF;
  IF (SELECT count(*) FROM gis.survei_validasi_t41) <> 101 THEN
    RAISE EXCEPTION 'Jumlah baris gis.survei_validasi_t41 bukan 101';
  END IF;
  IF (SELECT count(*) FROM gis.tutupan_lahan) < 1 THEN
    RAISE EXCEPTION 'gis.tutupan_lahan masih kosong';
  END IF;
  IF EXISTS (SELECT FROM gis.tutupan_lahan WHERE ST_SRID(geom) <> 32749 OR NOT ST_IsValid(geom) OR ST_IsEmpty(geom)) THEN
    RAISE EXCEPTION 'Geometri invalid/kosong/SRID salah pada gis.tutupan_lahan';
  END IF;
  SELECT count(*) INTO n_ov FROM gis.tutupan_lahan a
  JOIN gis.tutupan_lahan b ON a.id < b.id AND a.geom && b.geom
  WHERE ST_Relate(a.geom, b.geom, '2********');
  IF n_ov > 0 THEN
    RAISE EXCEPTION 'Ditemukan % overlap pada gis.tutupan_lahan', n_ov;
  END IF;
  WITH wanted(rel) AS (
    SELECT unnest(ARRAY['batas_kecamatan','batas_kelurahan','jaringan_jalan','persimpangan_jalan',
                        'poi','kepadatan_penduduk','titik_survei','tutupan_lahan','survei_staging','survei_validasi_t41'])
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
