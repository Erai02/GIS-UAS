-- PostgreSQL / HeidiSQL: jalankan seluruh skrip pada koneksi proyek baru.
-- Hanya agregat; tidak mencetak UUID, koordinat, nama, atau referensi foto.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog, public;
SELECT current_database() AS basis_data, current_user AS peran,
       current_setting('transaction_read_only') AS hanya_baca, PostGIS_Version() AS postgis;
SELECT count(*) AS staging, count(*) FILTER (WHERE status='valid') AS kandidat_teknis,
       count(*) FILTER (WHERE status='review') AS perlu_review,
       (SELECT count(*) FROM gis.titik_survei) AS utama,
       (SELECT count(*) FROM gis.titik_survei WHERE tahap4_managed) AS utama_tahap4
FROM gis.survei_staging;
SELECT status,surveyor,count(*) AS titik FROM gis.survei_staging GROUP BY 1,2 ORDER BY 1,2;
SELECT status,kesesuaian,count(*) AS titik FROM gis.survei_staging GROUP BY 1,2 ORDER BY 1,2;
SELECT status,tutupan,count(*) AS titik FROM gis.survei_staging GROUP BY 1,2 ORDER BY 1,2;
SELECT s.status,count(*) FILTER (WHERE s.geom IS NULL) AS tanpa_geom,
       count(*) FILTER (WHERE ST_IsEmpty(s.geom)) AS kosong,
       count(*) FILTER (WHERE NOT ST_IsValid(s.geom)) AS invalid,
       count(*) FILTER (WHERE ST_SRID(s.geom)<>32749) AS srid_salah,
       count(*) FILTER (WHERE ST_Covers(k.geom,s.geom)) AS dalam_kecamatan,
       count(*) FILTER (WHERE NOT ST_Covers(k.geom,s.geom)) AS luar_kecamatan,
       count(*) FILTER (WHERE s.jumlah_kelurahan<>1) AS tanpa_join_unik,
       count(*) FILTER (WHERE s.c1_m IS NULL) AS tanpa_c1,
       count(*) FILTER (WHERE s.c2_jiwa_km2 IS NULL OR s.c2_luas_m2 IS NULL OR s.c2_penduduk_jiwa IS NULL) AS tanpa_c2,
       count(*) FILTER (WHERE s.c3_m IS NULL) AS tanpa_c3,
       count(*) FILTER (WHERE s.c3_access IS NULL) AS tanpa_tag_access_opsional,
       count(*) FILTER (WHERE s.c4_observasi IS NULL) AS tanpa_c4_observasi,
       count(s.c4_prediksi) AS prediksi_seharusnya_nol,
       count(*) FILTER (WHERE s.c5_m IS NULL) AS tanpa_c5
FROM gis.survei_staging s CROSS JOIN gis.batas_kecamatan k WHERE k.kode_kec='35.73.02' GROUP BY 1 ORDER BY 1;
SELECT status,count(uuid)-count(DISTINCT lower(uuid)) AS kelebihan_uuid,
       count(kode)-count(DISTINCT lower(btrim(kode))) AS kelebihan_kode
FROM gis.survei_staging GROUP BY status ORDER BY status;

-- Kegagalan struktural harus menghasilkan kesalahan juga untuk psql ON_ERROR_STOP.
DO $$
DECLARE bad text;
BEGIN
 IF current_database()<>'uas_gis_klojen' OR current_setting('transaction_read_only')<>'on'
 OR obj_description('gis.survei_staging'::regclass,'pg_class') IS DISTINCT FROM 'tahap4_integrasi: staging snapshot v2'
 THEN RAISE EXCEPTION 'Target/migrasi Tahap 4 tidak sesuai'; END IF;
 IF NOT EXISTS (SELECT FROM gis.survei_staging) OR EXISTS (SELECT FROM gis.tutupan_lahan)
 OR NOT EXISTS (SELECT FROM gis.batas_kecamatan WHERE kode_kec='35.73.02')
 THEN RAISE EXCEPTION 'Snapshot/prasyarat Tahap 4 tidak sesuai'; END IF;
 -- Cek kolom pertama, metode, cakupan penuh, dan kesiapan; bukan sekadar nama indeks.
 WITH wanted(rel,col,method) AS (
   SELECT t,'geom','gist' FROM unnest(ARRAY['batas_kecamatan','batas_kelurahan','jaringan_jalan',
    'persimpangan_jalan','poi','kepadatan_penduduk','titik_survei','tutupan_lahan','survei_staging']) t
   UNION ALL VALUES ('survei_staging','surveyor','btree'),('survei_staging','kode','btree'),
    ('survei_staging','kesesuaian','btree'),('titik_survei','surveyor','btree'),
    ('titik_survei','kode_survei','btree'),('titik_survei','kesesuaian','btree')
 ) SELECT string_agg(rel||'.'||col,', ' ORDER BY rel,col) INTO bad FROM wanted w WHERE NOT EXISTS (
   SELECT FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_am am ON am.oid=c.relam
   JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=i.indkey[0]
   WHERE i.indrelid=to_regclass('gis.'||w.rel) AND a.attname=w.col AND am.amname=w.method
     AND i.indisvalid AND i.indisready AND i.indpred IS NULL);
 IF bad IS NOT NULL THEN RAISE EXCEPTION 'Indeks hilang/tidak sesuai: %',bad; END IF;
 IF NOT EXISTS (SELECT FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND c.conkey=ARRAY[a.attnum]
    JOIN pg_index i ON i.indexrelid=c.conindid WHERE c.conrelid='gis.titik_survei'::regclass AND c.contype='u'
    AND a.attname='uuid' AND i.indisvalid AND i.indisready)
 OR EXISTS (SELECT FROM (VALUES ('gis.titik_survei'::regclass),('gis.survei_staging'::regclass)) t(r)
    WHERE NOT EXISTS (SELECT FROM pg_index i WHERE i.indrelid=r AND i.indisprimary AND i.indisvalid))
 THEN RAISE EXCEPTION 'PK atau unique constraint UUID hilang'; END IF;
 IF EXISTS (SELECT FROM gis.survei_staging s CROSS JOIN gis.batas_kecamatan k
    CROSS JOIN LATERAL (SELECT count(*) n,min(kode_kel) code FROM gis.batas_kelurahan b WHERE ST_Covers(b.geom,s.geom)) j
    WHERE k.kode_kec='35.73.02' AND (s.dalam_klojen IS DISTINCT FROM ST_Covers(k.geom,s.geom)
    OR s.jumlah_kelurahan IS DISTINCT FROM j.n OR s.kode_kel IS DISTINCT FROM (CASE WHEN j.n=1 THEN j.code END)
    OR (s.geom IS NOT NULL AND (ST_IsEmpty(s.geom) OR NOT ST_IsValid(s.geom) OR GeometryType(s.geom)<>'POINT' OR ST_SRID(s.geom)<>32749))
    OR s.c4_prediksi IS NOT NULL OR s.c4_observasi IS DISTINCT FROM s.tutupan
    OR (s.surveyor IS NOT NULL AND s.surveyor NOT IN ('A','B','C','D'))))
 THEN RAISE EXCEPTION 'Geometri, alias, C4 atau spatial join tidak cocok'; END IF;
 IF EXISTS (SELECT FROM gis.survei_staging s WHERE s.status='valid' AND
    (s.dalam_klojen IS NOT TRUE OR s.jumlah_kelurahan<>1 OR s.gps_lintas_batas IS NOT FALSE
    OR s.surveyor IS NULL OR s.surveyor IS DISTINCT FROM s.sumber->>'surveyor'
    OR s.sumber->>'masalah' IS DISTINCT FROM '' OR s.foto_dirujuk IS NOT TRUE
    OR num_nulls(s.uuid,s.kode,s.akurasi,s.waktu,s.kesesuaian,s.c1_m,s.c2_jiwa_km2,s.c2_luas_m2,
       s.c2_penduduk_jiwa,s.c3_m,s.c3_highway,s.c4_observasi,s.c5_m)>0
    OR EXISTS (SELECT FROM gis.survei_staging z WHERE z.baris<>s.baris AND
        (lower(s.uuid)=lower(z.uuid) OR lower(s.kode)=lower(z.kode)))))
 THEN RAISE EXCEPTION 'Kandidat tidak lengkap, konflik identitas atau masih diblokir'; END IF;
 IF EXISTS (SELECT FROM gis.survei_staging s
    LEFT JOIN gis.kepadatan_penduduk b ON b.kode_kel=s.kode_kel AND b.tahun=2025 AND b.semester=1 AND ST_Covers(b.geom,s.geom)
    LEFT JOIN gis.jaringan_jalan j ON j.osm_way_id=s.c3_osm_way_id AND j.motor=1
    LEFT JOIN gis.poi p ON p.osm_key=s.c1_osm_key AND p.kategori IN ('perguruan_tinggi','pasar','mal','stasiun_terminal')
    LEFT JOIN gis.persimpangan_jalan t ON t.osm_node_id=s.c5_osm_node_id
    WHERE (s.c2_penduduk_jiwa,s.c2_luas_m2,s.c2_jiwa_km2,s.c2_tahun,s.c2_semester)
       IS DISTINCT FROM (b.penduduk_jiwa,b.luas_m2,b.kepadatan_jiwa_per_km2,b.tahun,b.semester)
    OR (s.c3_highway,s.c3_nama,s.c3_motor,s.c3_access,s.c3_motor_vehicle,s.c3_motorcycle,s.c3_motorcar,s.c3_oneway)
       IS DISTINCT FROM (j.highway,j.nama,j.motor,j.access,j.motor_vehicle,j.motorcycle,j.motorcar,j.oneway)
    OR (s.geom IS NOT NULL AND (p.id IS NULL OR j.id IS NULL OR t.id IS NULL))
    OR s.c1_m IS DISTINCT FROM (p.geom <-> s.geom) OR s.c3_m IS DISTINCT FROM (j.geom <-> s.geom)
    OR s.c5_m IS DISTINCT FROM (t.geom <-> s.geom))
 THEN RAISE EXCEPTION 'Bukti C1/C2/C3/C5 berbeda dari sumber'; END IF;
 IF EXISTS (SELECT FROM (SELECT * FROM gis.survei_staging WHERE status='valid') s FULL JOIN
    (SELECT * FROM gis.titik_survei WHERE tahap4_managed) t ON s.uuid=t.uuid::text
    WHERE s.baris IS NULL OR t.id IS NULL OR (s.kode,s.waktu::timestamptz,s.akurasi,s.surveyor,s.kesesuaian,ST_AsEWKB(s.geom))
         IS DISTINCT FROM (t.kode_survei,t.waktu,t.akurasi_m,t.surveyor,t.kesesuaian,ST_AsEWKB(t.geom)))
 OR (SELECT count(*) FROM gis.survei_analisis)<>(SELECT count(*) FROM gis.titik_survei WHERE tahap4_managed)
 THEN RAISE EXCEPTION 'Promosi staging ke tabel utama/view tidak cocok'; END IF;
END $$;
COMMIT;
