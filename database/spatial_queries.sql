-- Klojen, tahap 3. Semua geom sudah di EPSG:32749 (meter).
-- Simpang dan POI adalah fitur OSM, bukan calon titik jemput hasil survei.
BEGIN READ ONLY;

-- 1. C1: POI aktivitas terdekat dari setiap simpang contoh; jarak lurus, bukan rute.
SELECT s.osm_node_id, p.osm_key, p.kategori, ST_Distance(s.geom, p.geom) AS jarak_poi_m
FROM (SELECT osm_node_id, geom FROM gis.persimpangan_jalan ORDER BY osm_node_id LIMIT 10) s
CROSS JOIN LATERAL (
    SELECT osm_key, kategori, geom FROM gis.poi
    ORDER BY geom <-> s.geom, osm_key LIMIT 1
) p
ORDER BY s.osm_node_id;

-- 2. C2: kepadatan BPS kelurahan tempat POI berada. Pertahankan POI tanpa padanan;
-- titik di perbatasan dipadankan sekali, dengan kode PUM terkecil sebagai pemutus seri.
SELECT p.osm_key, k.kode_kel, k.kelurahan, k.kepadatan_jiwa_per_km2
FROM (SELECT osm_key, geom FROM gis.poi ORDER BY osm_key LIMIT 10) p
LEFT JOIN LATERAL (
    SELECT kode_kel, kelurahan, kepadatan_jiwa_per_km2 FROM gis.kepadatan_penduduk k
    WHERE k.tahun = 2025 AND k.semester = 1 AND ST_Covers(k.geom, p.geom)
    ORDER BY kode_kel LIMIT 1
) k ON true
ORDER BY p.osm_key;

-- 3. C3: panjang way calon akses bermotor di tiap kelurahan, hanya bagian di dalam batas.
SELECT k.kode_kel, k.kelurahan,
       COALESCE(SUM(ST_Length(ST_Intersection(j.geom, k.geom))), 0) AS panjang_jalan_m
FROM gis.batas_kelurahan k
LEFT JOIN gis.jaringan_jalan j ON j.motor = 1 AND ST_Intersects(j.geom, k.geom)
GROUP BY k.kode_kel, k.kelurahan ORDER BY k.kode_kel;

-- 4. C5: simpang kendaraan terdekat dari POI nyata; tidak mencari tetangga dirinya sendiri.
SELECT p.osm_key, s.osm_node_id, ST_Distance(p.geom, s.geom) AS jarak_simpang_m
FROM (SELECT osm_key, geom FROM gis.poi ORDER BY osm_key LIMIT 10) p
CROSS JOIN LATERAL (
    SELECT osm_node_id, geom FROM gis.persimpangan_jalan
    ORDER BY geom <-> p.geom, osm_node_id LIMIT 1
) s
ORDER BY p.osm_key;

-- 5. Lingkungan simpang: jumlah POI dalam radius 250 m dan luas buffer di dalam Klojen.
-- Radius uji teknis saja; bukan buffer personal/NIM atau hasil model kesesuaian.
SELECT s.osm_node_id, ST_Area(ST_Intersection(ST_Buffer(s.geom, 250), k.geom)) AS luas_buffer_m2,
       (SELECT count(*) FROM gis.poi p WHERE ST_DWithin(p.geom, s.geom, 250)) AS jumlah_poi
FROM (SELECT osm_node_id, geom FROM gis.persimpangan_jalan ORDER BY osm_node_id LIMIT 10) s
JOIN gis.batas_kecamatan k ON k.kode_kec = '35.73.02' AND ST_Covers(k.geom, s.geom)
ORDER BY s.osm_node_id;

-- Pemeriksaan detail: ID way yang menyentuh garis batas kelurahan pertama.
SELECT j.osm_way_id, k.kode_kel
FROM (SELECT kode_kel, geom FROM gis.batas_kelurahan ORDER BY kode_kel LIMIT 1) k
JOIN gis.jaringan_jalan j ON ST_Intersects(j.geom, ST_Boundary(k.geom))
ORDER BY j.osm_way_id LIMIT 10;

-- Daftar objek (bukan hanya jumlah) dalam radius uji 250 m dari satu simpang publik.
SELECT s.osm_node_id, p.osm_key, ST_Distance(s.geom,p.geom) AS meter
FROM (SELECT osm_node_id, geom FROM gis.persimpangan_jalan ORDER BY osm_node_id LIMIT 1) s
JOIN gis.poi p ON ST_DWithin(s.geom,p.geom,250)
ORDER BY meter,p.osm_key;
ROLLBACK;
