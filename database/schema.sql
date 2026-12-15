-- Tahap 3: hanya melalui import_public.py --import; pemanggil memegang transaksi.
SET LOCAL search_path = pg_catalog, public;
SET LOCAL lock_timeout = '5s';
DO $$
DECLARE ns oid;
BEGIN
  IF current_database() <> 'uas_gis_klojen' OR current_user <> 'klojen_app' OR session_user <> current_user THEN
    RAISE EXCEPTION 'Target basis data/peran tidak sesuai';
  END IF;
  IF NOT pg_try_advisory_xact_lock(357302, 3) THEN RAISE EXCEPTION 'Import lain aktif'; END IF;
  SELECT oid INTO STRICT ns FROM pg_namespace WHERE nspname='gis' AND nspowner=current_user::regrole;
  IF NOT EXISTS (SELECT FROM pg_extension WHERE extname='postgis' AND extnamespace='public'::regnamespace) THEN
    RAISE EXCEPTION 'PostGIS di public diperlukan';
  END IF;
  IF EXISTS (SELECT FROM pg_depend WHERE refclassid='pg_namespace'::regclass AND refobjid=ns) THEN
    RAISE EXCEPTION 'Skema gis harus kosong';
  END IF;
END $$;

CREATE TABLE gis.metadata_dataset (
    id text PRIMARY KEY,
    sumber text NOT NULL,
    status text NOT NULL CHECK (status IN ('vektor','belum_diterima','belum_diklasifikasi','raster_eksternal')),
    detail jsonb NOT NULL CHECK (jsonb_typeof(detail)='object')
);

CREATE TABLE gis.batas_kecamatan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'batas_kecamatan'),
    source_fid bigint NOT NULL UNIQUE,
    objectid integer NOT NULL,
    namobj text,
    fcode text,
    remark text,
    metadata text,
    srs_id text,
    kdbbps text,
    kdcbps text,
    kdcpum text,
    kdebps text,
    kdepum text,
    kdpbps text,
    kdpkab text,
    kdppum text,
    luaswh double precision,
    tipadm integer NOT NULL,
    wadmkc text,
    wadmkd text,
    wadmkk text,
    wadmpr text,
    wiadkc text,
    wiadkk text,
    wiadpr text,
    wiadkd text,
    uupp text,
    shape_length double precision,
    shape_area double precision,
    kode_kec text NOT NULL UNIQUE,
    kecamatan text NOT NULL,
    kota text,
    provinsi text,
    luas_m2 double precision NOT NULL CHECK (luas_m2 > 0),
    geom public.geometry(Polygon,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX batas_kecamatan_geom_gix ON gis.batas_kecamatan USING gist (geom);

CREATE TABLE gis.batas_kelurahan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'batas_kelurahan'),
    source_fid bigint NOT NULL UNIQUE,
    objectid integer NOT NULL,
    namobj text,
    fcode text,
    remark text,
    metadata text,
    srs_id text,
    kdbbps text,
    kdcbps text,
    kdcpum text,
    kdebps text,
    kdepum text,
    kdpbps text,
    kdpkab text,
    kdppum text,
    luaswh double precision,
    tipadm integer NOT NULL,
    wadmkc text,
    wadmkd text,
    wadmkk text,
    wadmpr text,
    wiadkc text,
    wiadkk text,
    wiadpr text,
    wiadkd text,
    uupp text,
    shape_length double precision,
    shape_area double precision,
    kode_kec text NOT NULL REFERENCES gis.batas_kecamatan(kode_kec),
    kecamatan text NOT NULL,
    kota text,
    provinsi text,
    luas_m2 double precision NOT NULL CHECK (luas_m2 > 0),
    status text,
    kode_kel text NOT NULL UNIQUE,
    kelurahan text NOT NULL,
    geom public.geometry(Polygon,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX batas_kelurahan_geom_gix ON gis.batas_kelurahan USING gist (geom);

CREATE TABLE gis.jaringan_jalan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'jaringan_jalan'),
    source_fid bigint NOT NULL UNIQUE,
    osm_way_id bigint NOT NULL UNIQUE,
    versi integer NOT NULL,
    nama text,
    highway text NOT NULL,
    service text,
    access text,
    motor_vehicle text,
    motorcycle text,
    motorcar text,
    oneway text,
    bridge text,
    tunnel text,
    layer text,
    lanes text,
    maxspeed text,
    surface text,
    motor integer NOT NULL CHECK (motor IN (0,1)),
    panjang_m double precision NOT NULL CHECK (panjang_m > 0),
    geom public.geometry(MultiLineString,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX jaringan_jalan_geom_gix ON gis.jaringan_jalan USING gist (geom);

CREATE TABLE gis.persimpangan_jalan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'persimpangan_jalan'),
    source_fid bigint NOT NULL UNIQUE,
    osm_node_id bigint NOT NULL UNIQUE,
    derajat integer NOT NULL CHECK (derajat >= 3),
    jumlah_way integer NOT NULL CHECK (jumlah_way > 0),
    way_ids text NOT NULL,
    tetangga text NOT NULL,
    geom public.geometry(Point,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX persimpangan_jalan_geom_gix ON gis.persimpangan_jalan USING gist (geom);

CREATE TABLE gis.poi (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'poi'),
    source_fid bigint NOT NULL UNIQUE,
    osm_type text NOT NULL CHECK (osm_type IN ('node','way','relation')),
    osm_id bigint NOT NULL,
    osm_key text NOT NULL UNIQUE,
    versi integer NOT NULL,
    nama text,
    kategori text NOT NULL,
    tag_k text NOT NULL,
    tag_v text NOT NULL,
    proksi_bangunan integer NOT NULL CHECK (proksi_bangunan IN (0,1)),
    metode text NOT NULL,
    geom public.geometry(Point,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX poi_geom_gix ON gis.poi USING gist (geom);

CREATE TABLE gis.kepadatan_penduduk (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'kepadatan_penduduk'),
    source_fid bigint NOT NULL UNIQUE,
    objectid integer NOT NULL,
    namobj text,
    fcode text,
    remark text,
    metadata text,
    srs_id text,
    kdbbps text,
    kdcbps text,
    kdcpum text,
    kdebps text,
    kdepum text,
    kdpbps text,
    kdpkab text,
    kdppum text,
    luaswh double precision,
    tipadm integer NOT NULL,
    wadmkc text,
    wadmkd text,
    wadmkk text,
    wadmpr text,
    wiadkc text,
    wiadkk text,
    wiadpr text,
    wiadkd text,
    uupp text,
    shape_length double precision,
    shape_area double precision,
    kode_kec text NOT NULL,
    kecamatan text NOT NULL,
    kota text,
    provinsi text,
    luas_m2 double precision NOT NULL CHECK (luas_m2 > 0),
    status text,
    kode_kel text NOT NULL REFERENCES gis.batas_kelurahan(kode_kel),
    kelurahan text NOT NULL,
    kelurahan_bps text NOT NULL,
    tahun integer NOT NULL CHECK (tahun BETWEEN 1900 AND 2200),
    semester integer NOT NULL CHECK (semester IN (1,2)),
    laki_laki_jiwa integer NOT NULL CHECK (laki_laki_jiwa >= 0),
    perempuan_jiwa integer NOT NULL CHECK (perempuan_jiwa >= 0),
    penduduk_jiwa integer NOT NULL CHECK (penduduk_jiwa >= 0),
    kepadatan_jiwa_per_km2 integer NOT NULL CHECK (kepadatan_jiwa_per_km2 >= 0),
    geom public.geometry(Polygon,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom)),
    UNIQUE (kode_kel,tahun,semester),
    CHECK (penduduk_jiwa = laki_laki_jiwa + perempuan_jiwa)
);
CREATE INDEX kepadatan_penduduk_geom_gix ON gis.kepadatan_penduduk USING gist (geom);

CREATE TABLE gis.titik_survei (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'titik_survei'),
    kode_survei text NOT NULL UNIQUE,
    waktu timestamptz,
    akurasi_m double precision CHECK (akurasi_m >= 0),
    geom public.geometry(Point,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX titik_survei_geom_gix ON gis.titik_survei USING gist (geom);

CREATE TABLE gis.tutupan_lahan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metadata_id text NOT NULL REFERENCES gis.metadata_dataset(id) CHECK (metadata_id = 'tutupan_lahan'),
    kelas text NOT NULL,
    metode text NOT NULL,
    geom public.geometry(MultiPolygon,32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
);
CREATE INDEX tutupan_lahan_geom_gix ON gis.tutupan_lahan USING gist (geom);
