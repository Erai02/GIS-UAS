"""Integrasi privat Klojen. Tanpa argumen: terapkan snapshot CSV lengkap; --dry-run: ROLLBACK.

Input adalah hasil normalisasi (masalah kosong = lolos pemeriksaan hulu). Tidak mengakses
URL/foto; nama lampiran bukan bukti isi, izin, NIM, atau tanggal. status=valid berarti
kandidat teknis, bukan validasi lapangan. C1 di sini didefinisikan sebagai kampus, pasar,
mal, stasiun/terminal (bukan semua toko/POI). C1/C3/C5: jarak lurus ke fitur yang
tersedia di dalam batas, bukan jarak rute atau izin menjemput. C2: BPS per kelurahan,
2025 semester I; NULL jika lokasi poligon tidak unik. C4 tidak memprediksi kelas.
Radius akurasi adalah laporan GPS, bukan interval kepercayaan. Titik dekat (<=10 m)
bukan otomatis duplikat. Lingkaran GPS menyentuh batas: perlu pemeriksaan lokasi.
Jangan buka keluaran di QGIS saat mengganti berkas. Jika publikasi terputus sesudah
commit, jalankan lagi; laporan validasi ditulis terakhir. Tidak untuk dataset publik.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import geopandas as gpd
import pandas as pd
import psycopg
import pyogrio
from psycopg.types.json import Jsonb
from shapely import from_wkb
from import_public import ROOT, Invalid, connect, require

OUT = ROOT / 'data/processed/survey'
INPUT = OUT / 'survei-normalized.csv'
RAW = 'uuid kode surveyor lokasi kelurahan_form lat lon akurasi waktu tutupan kesesuaian foto masalah'.split()
STAGE = 'gis.survei_staging'
MARK_V1 = 'tahap4_integrasi: staging snapshot v1'
MARK = 'tahap4_integrasi: staging snapshot v2'
ACTIVITY = ['perguruan_tinggi', 'pasar', 'mal', 'stasiun_terminal']
# Column order and types are also the interchange contract. Integer OSM identifiers
# never transit through floats. Raw private source attributes stay in DB/normalized CSV.
GROUPS = {
    'integer': 'baris jumlah_kelurahan gps_jumlah_kel tetangga_10m c1_proksi c2_tahun c2_semester c2_jiwa_km2 c5_derajat',
    'bigint': 'c3_osm_way_id c5_osm_node_id',
    'double precision': 'lat lon akurasi x_utm y_utm batas_kel_m batas_kec_m tetangga_m c1_m c3_m c5_m',
    'boolean': 'dalam_klojen gps_lintas_batas foto_dirujuk',
    'text': 'sumber_sha256 uuid kode surveyor waktu kelurahan_form kelurahan_spasial kode_kel kelurahan_radius tutupan kesesuaian c1_osm_key c1_kategori c1_nama c1_tag_k c1_tag_v c1_metode c3_highway c3_nama c4_observasi c4_prediksi status alasan peringatan',
}
TYPES = {k: t for t, fields in GROUPS.items() for k in fields.split()}
# Append-only v1 -> v2 schema delta, also used on a fresh installation.
EXTRA = dict(c2_penduduk_jiwa='integer', c2_luas_m2='double precision', c3_motor='integer',
             c3_access='text', c3_motor_vehicle='text', c3_motorcycle='text', c3_motorcar='text', c3_oneway='text')
TYPES.update(EXTRA)
FIELDS = list(TYPES)


def number(s, lo, hi):
    try:
        v = float(s)
        return v if math.isfinite(v) and lo <= v <= hi else None
    except (TypeError, ValueError):
        return None


def uid(s):
    try:
        return str(UUID(s))
    except ValueError:
        return None


def stamp(s):
    try:
        d = datetime.fromisoformat(s)
        return d if d.utcoffset() is not None else None
    except ValueError:
        return None


def load():
    require(INPUT.is_file(), 'survei-normalized.csv belum tersedia; DB/output tidak diubah')
    data = INPUT.read_bytes()
    rdr = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    require(rdr.fieldnames and len(set(rdr.fieldnames)) == len(rdr.fieldnames) and set(RAW) <= set(rdr.fieldnames), 'Header CSV tidak sesuai kontrak')
    rows = list(rdr)
    require(rows and all(None not in r and None not in r.values() for r in rows), 'Ekspor kosong atau lebar baris tidak sesuai; snapshot lama dipertahankan')
    return rows, hashlib.sha256(data).hexdigest()


def begin(q):
    q.execute("SET LOCAL lock_timeout='5s'")
    q.execute("SELECT current_database(),current_user,session_user,pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='gis'")
    require(q.fetchone() == ('uas_gis_klojen', 'klojen_app', 'klojen_app', 'klojen_app'), 'Target/peran salah')
    q.execute('SELECT pg_try_advisory_lock(357302,4)')  # held through disk publication; released on disconnect
    require(q.fetchone()[0], 'Integrasi lain aktif')
    q.execute("SELECT EXISTS(SELECT FROM pg_extension WHERE extname='postgis' AND extnamespace='public'::regnamespace), EXISTS(SELECT FROM gis.batas_kecamatan WHERE kode_kec='35.73.02'), EXISTS(SELECT FROM gis.metadata_dataset WHERE id='titik_survei')")
    require(q.fetchone() == (True, True, True), 'Prasyarat Tahap 3 tidak sesuai')
    q.execute('LOCK TABLE gis.titik_survei IN SHARE ROW EXCLUSIVE MODE')
    q.execute("SELECT to_regclass('gis.survei_staging'),obj_description(to_regclass('gis.survei_staging'),'pg_class')")
    tbl, marker = q.fetchone()
    if tbl:
        require(marker in (MARK_V1, MARK), 'Staging bukan milik integrator ini')
        q.execute(f'LOCK TABLE {STAGE} IN SHARE ROW EXCLUSIVE MODE')
        if marker == MARK_V1:
            for k, typ in EXTRA.items():
                q.execute(f'ALTER TABLE {STAGE} ADD COLUMN {k} {typ}')
    else:
        q.execute(f'''CREATE TABLE {STAGE} ({','.join(k+' '+v for k,v in TYPES.items())},
            sumber jsonb NOT NULL, geom geometry(Point,32749), PRIMARY KEY(baris),
            CHECK(baris>0), CHECK(geom IS NULL OR (ST_IsValid(geom) AND NOT ST_IsEmpty(geom))),
            CHECK(status IS NOT NULL AND status IN ('valid','review')), CHECK(c4_prediksi IS NULL),
            CHECK((status='valid')=(alasan='') AND alasan IS NOT NULL),
            CHECK(status<>'valid' OR (geom IS NOT NULL AND uuid IS NOT NULL AND kode IS NOT NULL AND dalam_klojen IS TRUE AND jumlah_kelurahan=1 AND gps_lintas_batas IS FALSE AND foto_dirujuk IS TRUE)))''')
        q.execute(f'CREATE INDEX survei_staging_geom_gix ON {STAGE} USING gist(geom)')
        q.execute(f"CREATE UNIQUE INDEX survei_staging_valid_uuid ON {STAGE} (uuid) WHERE status='valid'")
        # No adoption of an existing UUID column, index or third-party row.
        q.execute('ALTER TABLE gis.titik_survei ADD COLUMN uuid uuid, ADD COLUMN tahap4_managed boolean NOT NULL DEFAULT false, ADD UNIQUE(uuid), ADD CHECK(NOT tahap4_managed OR uuid IS NOT NULL)')
    if marker != MARK:
        # Fail on name collisions; do not adopt somebody else's index, column or view.
        q.execute('ALTER TABLE gis.titik_survei ADD COLUMN surveyor text, ADD COLUMN kesesuaian text')
        for table, keys in [('survei_staging', ('surveyor','kode','kesesuaian')), ('titik_survei', ('surveyor','kesesuaian'))]:
            for key in keys:
                q.execute(f'CREATE INDEX {table}_{key}_idx ON gis.{table} ({key})')
        q.execute(f"""CREATE VIEW gis.survei_analisis AS SELECT t.id,s.*,
            s.sumber->>'lokasi' AS lokasi,s.sumber->>'foto' AS foto FROM {STAGE} s
            JOIN gis.titik_survei t ON t.uuid::text=s.uuid AND t.tahap4_managed WHERE s.status='valid'""")
        q.execute(f"COMMENT ON TABLE {STAGE} IS '{MARK}'")


def prepare(q, rows, digest):
    uuid_count = Counter(uid(r['uuid'].strip()) for r in rows)
    code_count = Counter(r['kode'].strip().casefold() for r in rows)
    q.execute('''CREATE TEMP TABLE input4(baris int PRIMARY KEY, sumber jsonb, sumber_sha256 text,
       uuid text,kode text,surveyor text,lat float8,lon float8,akurasi float8,waktu text,
       kelurahan_form text,tutupan text,kesesuaian text,foto_dirujuk boolean, masalah text[],geom geometry(Point,32749)) ON COMMIT DROP''')
    values = []
    for i, raw in enumerate(rows, 1):
        r = {k: raw[k].strip() for k in RAW}
        u = uid(r['uuid']); dt = stamp(r['waktu']); a = number(r['akurasi'],0,math.inf)
        lat, lon = number(r['lat'],-90,90), number(r['lon'],-180,180)
        why = [k+'_kosong' for k in ['surveyor','kode','lokasi','kelurahan_form','foto','tutupan','kesesuaian'] if not r[k]]
        alias = r['surveyor'] if r['surveyor'] in ('A','B','C','D') else None
        if not alias or not r['kode'].startswith(alias): why.append('alias_atau_prefiks_tidak_sesuai')
        if not u: why.append('uuid_tidak_valid')
        elif uuid_count[u]>1: why.append('uuid_ganda')
        if code_count[r['kode'].casefold()]>1: why.append('kode_ganda')
        if dt is None: why.append('waktu_atau_zona_tidak_valid')
        if a is None: why.append('akurasi_tidak_valid')
        if lat is None or lon is None: why.append('koordinat_tidak_valid')
        if r['masalah']: why.append('masalah_normalisasi')
        values.append((i,Jsonb({k:raw[k] for k in RAW}),digest,u or r['uuid'] or None,r['kode'] or None,
                       alias,lat,lon,a,r['waktu'] or None,r['kelurahan_form'] or None,
                       r['tutupan'].casefold() or None,r['kesesuaian'].casefold() or None,bool(r['foto']),why))
    q.executemany('INSERT INTO input4 VALUES ('+','.join(['%s']*15)+',NULL)',values)
    # EPSG:32749 area of use = 108..114 E and 80 S..equator. Retain other WGS84
    # coordinates as attributes, not misleading projected geometries.
    q.execute('''UPDATE input4 SET geom=ST_Transform(ST_SetSRID(ST_MakePoint(lon,lat),4326),32749)
        WHERE lon BETWEEN 108 AND 114 AND lat BETWEEN -80 AND 0''')
    q.execute('CREATE INDEX ON input4 USING gist(geom)'); q.execute('ANALYZE input4')


SPATIAL = '''
WITH ev AS (
 SELECT s.*,ST_X(s.geom) x_utm,ST_Y(s.geom) y_utm,
 ST_Covers(k.geom,s.geom) dalam_klojen, ST_Distance(ST_Boundary(k.geom),s.geom) batas_kec_m,
 a.jumlah_kelurahan,a.kode_kel,a.kelurahan_spasial,a.batas_kel_m,
 CASE WHEN s.akurasi IS NOT NULL AND s.geom IS NOT NULL THEN g.n END gps_jumlah_kel,g.kelurahan_radius,
 CASE WHEN s.akurasi IS NOT NULL AND a.jumlah_kelurahan=1 THEN
   ST_DWithin(s.geom, ST_Boundary(k.geom),s.akurasi) OR a.batas_kel_m<=s.akurasi END gps_lintas_batas,
 near10.n tetangga_10m,nr.d tetangga_m,
 p.osm_key c1_osm_key,p.kategori c1_kategori,p.nama c1_nama,p.tag_k c1_tag_k,p.tag_v c1_tag_v,
 p.metode c1_metode,p.proksi_bangunan c1_proksi,p.d c1_m,
 b.kepadatan_jiwa_per_km2 c2_jiwa_km2,b.tahun c2_tahun,b.semester c2_semester,
 b.penduduk_jiwa c2_penduduk_jiwa,b.luas_m2 c2_luas_m2,
 j.access c3_access,j.motor c3_motor,j.motor_vehicle c3_motor_vehicle,j.motorcycle c3_motorcycle,
 j.motorcar c3_motorcar,j.oneway c3_oneway,j.osm_way_id c3_osm_way_id,j.nama c3_nama,j.highway c3_highway,j.d c3_m,
 s.tutupan c4_observasi,NULL::text c4_prediksi, t.osm_node_id c5_osm_node_id,t.derajat c5_derajat,t.d c5_m
 FROM input4 s LEFT JOIN gis.batas_kecamatan k ON k.kode_kec='35.73.02'
 LEFT JOIN LATERAL (SELECT count(*)::int jumlah_kelurahan,CASE WHEN count(*)=1 THEN min(kode_kel) END kode_kel,
 CASE WHEN count(*)=1 THEN min(kelurahan) END kelurahan_spasial,min(ST_Distance(ST_Boundary(geom),s.geom)) batas_kel_m
 FROM gis.batas_kelurahan WHERE ST_Covers(geom,s.geom)) a ON true
 LEFT JOIN LATERAL (SELECT count(*)::int n,string_agg(kelurahan,'|' ORDER BY kode_kel) kelurahan_radius
 FROM gis.batas_kelurahan WHERE ST_DWithin(geom,s.geom,s.akurasi)) g ON true
 LEFT JOIN LATERAL (SELECT count(*)::int n FROM input4 z WHERE z.baris<>s.baris AND ST_DWithin(z.geom,s.geom,10)) near10 ON s.geom IS NOT NULL
 LEFT JOIN LATERAL (SELECT geom <-> s.geom d FROM input4 z WHERE s.geom IS NOT NULL AND geom IS NOT NULL AND z.baris<>s.baris ORDER BY d,baris LIMIT 1) nr ON true
 LEFT JOIN LATERAL (SELECT *,geom <-> s.geom d FROM gis.poi WHERE kategori=ANY(%s) AND s.geom IS NOT NULL ORDER BY d,osm_key LIMIT 1) p ON true
 LEFT JOIN gis.kepadatan_penduduk b ON b.kode_kel=a.kode_kel AND b.tahun=2025 AND b.semester=1 AND ST_Covers(b.geom,s.geom)
 LEFT JOIN LATERAL (SELECT *,geom <-> s.geom d FROM gis.jaringan_jalan WHERE motor=1 AND s.geom IS NOT NULL ORDER BY d,osm_way_id LIMIT 1) j ON true
 LEFT JOIN LATERAL (SELECT *,geom <-> s.geom d FROM gis.persimpangan_jalan WHERE s.geom IS NOT NULL ORDER BY d,osm_node_id LIMIT 1) t ON true
), qa AS (
 SELECT ev.*,array_to_string(array_remove(masalah || ARRAY[
 CASE WHEN geom IS NULL THEN 'geom_tidak_tersedia' END,
 CASE WHEN dalam_klojen IS FALSE THEN 'di_luar_klojen' END,
 CASE WHEN jumlah_kelurahan<>1 THEN 'kelurahan_tidak_unik_atau_kosong' END,
 CASE WHEN regexp_replace(lower(kelurahan_form),'[ _-]','','g')<>regexp_replace(lower(kelurahan_spasial),'[ _-]','','g') THEN 'kelurahan_berbeda' END,
 CASE WHEN gps_lintas_batas THEN 'radius_gps_menyentuh_batas' END,
 CASE WHEN c1_m IS NULL OR c2_jiwa_km2 IS NULL OR c3_m IS NULL OR c5_m IS NULL THEN 'bukti_spasial_tidak_lengkap' END,
 CASE WHEN EXISTS(SELECT FROM gis.titik_survei r WHERE NOT r.tahap4_managed AND
 (lower(btrim(r.kode_survei))=lower(ev.kode) OR r.uuid::text=lower(ev.uuid))) THEN 'konflik_identitas_db' END
 ],NULL),'|') alasan,
 array_to_string(array_remove(ARRAY[CASE WHEN tetangga_10m>0 THEN 'tetangga_dalam_10m_bukan_bukti_duplikat' END,
 CASE WHEN c1_proksi=1 THEN 'poi_proksi_bangunan' END,
 CASE WHEN greatest(c1_m,c3_m,c5_m)>=batas_kec_m THEN 'fitur_di_luar_ekstrak_mungkin_lebih_dekat' END,
 CASE WHEN foto_dirujuk THEN 'isi_foto_tidak_dinilai_di_tahap_ini' END],NULL),'|') peringatan
 FROM ev
) SELECT qa.*, CASE WHEN alasan='' THEN 'valid' ELSE 'review' END status FROM qa
'''


def integrate(q, rows, digest):
    prepare(q, rows, digest)
    q.execute('CREATE TEMP TABLE hasil4 ON COMMIT DROP AS '+SPATIAL,(ACTIVITY,))
    cols = ','.join([*FIELDS,'sumber','geom'])
    q.execute(f'DELETE FROM {STAGE}')  # private, marker-checked complete snapshot only
    q.execute(f'INSERT INTO {STAGE} ({cols}) SELECT {cols} FROM hasil4')
    # Never remove/adopt an unmanaged point. Keep stable IDs on unchanged reruns.
    q.execute("""DELETE FROM gis.titik_survei t WHERE tahap4_managed AND NOT EXISTS
        (SELECT FROM hasil4 h WHERE h.status='valid' AND t.uuid=CASE WHEN h.status='valid' THEN h.uuid::uuid END AND t.kode_survei=h.kode)""")
    q.execute("""INSERT INTO gis.titik_survei(metadata_id,uuid,kode_survei,waktu,akurasi_m,geom,tahap4_managed,surveyor,kesesuaian)
        SELECT 'titik_survei',uuid::uuid,kode,waktu::timestamptz,akurasi,geom,true,surveyor,kesesuaian FROM hasil4 h
        WHERE status='valid' AND NOT EXISTS (SELECT FROM gis.titik_survei t WHERE t.uuid=CASE WHEN h.status='valid' THEN h.uuid::uuid END)
        """)
    q.execute("""UPDATE gis.titik_survei t SET (waktu,akurasi_m,geom,surveyor,kesesuaian)=(h.waktu::timestamptz,h.akurasi,h.geom,h.surveyor,h.kesesuaian)
        FROM hasil4 h WHERE t.tahap4_managed AND t.uuid=CASE WHEN h.status='valid' THEN h.uuid::uuid END
        AND (t.waktu,t.akurasi_m,ST_AsBinary(t.geom),t.surveyor,t.kesesuaian) IS DISTINCT FROM
        (CASE WHEN h.status='valid' THEN h.waktu::timestamptz END,h.akurasi,ST_AsBinary(h.geom),h.surveyor,h.kesesuaian)""")
    q.execute(f"SELECT count(*),count(*) FILTER(WHERE status='valid'),(SELECT count(*) FROM gis.titik_survei WHERE tahap4_managed) FROM {STAGE}")
    n,v,m=q.fetchone(); require(n==len(rows) and v==m, 'Jumlah staging/promosi tidak cocok')
    return dict(total=n, valid=v, review=n-v)


def products(q, folder, counts, digest):
    q.execute(f"SELECT {','.join(FIELDS)},ST_AsBinary(geom) FROM {STAGE} ORDER BY baris")
    data=q.fetchall()
    frame=pd.DataFrame({k:pd.array([r[i] for r in data], dtype={'text':'string','integer':'Int32','bigint':'Int64','double precision':'Float64','boolean':'boolean'}[t]) for i,(k,t) in enumerate(TYPES.items())})
    g=gpd.GeoDataFrame(frame, geometry=[from_wkb(r[-1]) if r[-1] else None for r in data], crs=32749)
    subsets={'survei-enriched':g,'survei-kandidat-valid':g[g.status=='valid'],'survei-review':g[g.status=='review']}
    for name,f in subsets.items():
        f[FIELDS].to_csv(folder/(name+'.csv'),index=False,encoding='utf-8-sig')
        if name=='survei-review': continue
        layer='survei_staging' if name=='survei-enriched' else 'survei_kandidat_valid'
        path=folder/(layer.replace('_','-')+'.gpkg')
        pyogrio.write_dataframe(f,path,layer=layer,geometry_type='Point',driver='GPKG')
        loaded=pyogrio.read_dataframe(path,layer=layer)
        require(list(loaded.drop(columns='geometry').columns)==FIELDS and loaded.crs.to_epsg()==32749 and
                loaded.baris.tolist()==f.baris.tolist() and loaded.status.tolist()==f.status.tolist() and
                loaded.geometry.reset_index(drop=True).equals(f.geometry.reset_index(drop=True)), 'GPKG gagal dibaca kembali')
    with (folder/'survei-validation.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=['sumber_sha256',*counts]); w.writeheader(); w.writerow(dict(sumber_sha256=digest,**counts))


def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--dry-run',action='store_true'); args=ap.parse_args()
    rows,digest=load()
    with connect() as conn, conn.cursor() as q, TemporaryDirectory(dir=OUT,prefix='.tahap4-') as tmp:
        folder=Path(tmp); begin(q); counts=integrate(q,rows,digest); products(q,folder,counts,digest)
        require(hashlib.sha256(INPUT.read_bytes()).hexdigest()==digest,'CSV berubah; ulangi')
        if args.dry_run: conn.rollback()
        else:
            conn.commit()
            # A validation file certifies only a fully installed set. Rerun on sharing violations.
            (OUT/'survei-validation.csv').unlink(missing_ok=True)
            for p in sorted(folder.iterdir(),key=lambda p:p.name=='survei-validation.csv'): os.replace(p,OUT/p.name)
            q.execute(f'SELECT count(*) FROM {STAGE} WHERE sumber_sha256=%s',(digest,))
            require(q.fetchone()[0]==counts['total'],'Verifikasi pasca-commit gagal')
    print(json.dumps(dict(mode='rollback' if args.dry_run else 'applied',**counts)))


if __name__=='__main__':
    try: main()
    except Invalid as e: sys.exit(str(e))
    except psycopg.Error as e: sys.exit(f'PostgreSQL: {type(e).__name__}; SQLSTATE={e.sqlstate}')
    except Exception as e: sys.exit(f'Integrasi/publikasi gagal: {type(e).__name__}; periksa status DB dan ulangi dengan berkas keluaran tertutup.')
