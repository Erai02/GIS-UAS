"""Tahap 3: validasi sumber, impor transaksional, atau QA hanya-baca."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import psycopg
import pyogrio
import rasterio
from dotenv import dotenv_values
from pg_env import load_project_env
from psycopg import sql
from psycopg.types.json import Jsonb
from shapely import box, to_wkb

DBDIR = Path(__file__).resolve().parent
ROOT = DBDIR.parent
TABLES = ('batas_kecamatan', 'batas_kelurahan', 'jaringan_jalan', 'persimpangan_jalan',
          'poi', 'kepadatan_penduduk', 'titik_survei', 'tutupan_lahan')
SENTINEL = 'sentinel_2b_l2a'
TARGET = dict(PGHOST='127.0.0.1', PGPORT='5432', PGDATABASE='uas_gis_klojen', PGUSER='klojen_app')


class Invalid(Exception):
    pass


def require(ok, msg):
    if not ok:
        raise Invalid(msg)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verified(relpath, sha):
    path = ROOT / relpath
    require(path.is_file() and digest(path) == sha, 'Berkas hilang atau SHA-256 berbeda: ' + relpath)
    return path


def sentinel(m, mask):
    manifest = json.loads(verified(m['berkas'], m['sha256']).read_bytes())
    assets = manifest['native_windows']
    require(set(assets) == {'B02','B03','B04','B08','SCL'} and manifest['item'] == m['scene'], 'Identitas Sentinel berbeda')
    for band, a in assets.items():
        with rasterio.open(verified(a['path'], a['sha256'])) as r:
            require(r.crs.to_epsg() == 32749 and r.count == 1 and list(r.shape) == a['shape']
                    and list(r.bounds) == manifest['bounds_native'] and box(*r.bounds).covers(mask)
                    and r.res == (a['resolution_m'],)*2 and r.dtypes == (a['dtype'],)
                    and r.nodata == a['nodata'] and r.scales == (a['scale'],) and r.offsets == (a['offset'],),
                    'Grid atau atribut raster berbeda: ' + band)
    m.update(aset=assets, bounds_native=manifest['bounds_native'], waktu_akuisisi=manifest['acquired_utc'])
    return sorted(assets)


def load():
    catalog = json.loads((DBDIR/'metadata_tahap3.json').read_bytes())
    require(set(catalog) == set(TABLES) | {SENTINEL}, 'Daftar dataset berbeda')
    extra = json.loads((DBDIR/'metadata_provenansi.json').read_bytes())
    require(set(extra)==set(catalog), 'Katalog provenance tidak lengkap')
    for key in catalog:
        catalog[key].update(extra[key])
    frames = {}
    counts = {}
    for table in TABLES:
        m = catalog[table]
        if m['status'] != 'vektor':
            require(table in TABLES[-2:] and m['target_baris'] == 0, 'Status tidak sesuai: ' + table)
            counts[table] = 0
            continue
        p = verified(m['berkas'], m['sha256'])
        g = pyogrio.read_dataframe(p, layer=m['layer'], fid_as_index=True)
        g.columns = g.columns.str.lower()
        geom = g.geometry
        counts[table] = len(g)
        require(len(g) == m['target_baris'] and g.index.is_unique and g.columns.is_unique and g[m['kunci']].is_unique
                and g[m['kunci']].notna().all() and g.crs.to_epsg() == 32749 and geom.notna().all()
                and geom.is_valid.all() and not geom.is_empty.any() and geom.geom_type.eq(m['geometri']).all()
                and not geom.has_z.any(), 'Jumlah, identitas, CRS atau geometri berbeda: ' + table)
        frames[table] = g
    mask = frames['batas_kecamatan'].geometry.iloc[0]
    tolerance = mask.buffer(0.000001)
    require(all(g.geometry.covered_by(tolerance).all() for g in frames.values()), 'Fitur di luar kecamatan')
    kel = frames['batas_kelurahan'].set_index('kode_kel').sort_index()
    pop = frames['kepadatan_penduduk'].set_index('kode_kel').sort_index()
    require(kel.geometry.union_all().equals(mask) and pop.index.equals(kel.index)
            and pop.geom_equals(kel).all(), 'Batas atau join geometri berbeda')
    csv = catalog['kepadatan_penduduk']['csv']
    bps = pd.read_csv(verified(csv['path'], csv['sha256'])).sort_values('kelurahan_bps').reset_index(drop=True)
    require(pop[bps.columns].sort_values('kelurahan_bps').reset_index(drop=True).equals(bps), 'Nilai tidak sama dengan CSV BPS')
    total = int(pop.penduduk_jiwa.sum())
    require(total == 100705 and (pop.penduduk_jiwa == pop.laki_laki_jiwa + pop.perempuan_jiwa).all(), 'Jumlah penduduk berbeda')
    assets = sentinel(catalog[SENTINEL], mask)
    return catalog, frames, dict(baris=counts, jumlah_penduduk_jiwa=total, aset_sentinel=assets)


def columns(g):
    return [c for c in g.columns if c != g.geometry.name]


def records(g):
    # itertuples memberi skalar Python; nilai null berbeda dari string kosong.
    for r, geom in zip(g[columns(g)].itertuples(name=None), g.geometry):
        yield (*r, to_wkb(geom, byte_order=1))  # FID, semua atribut, WKB NDR 2D


def names(cols):
    return sql.SQL(',').join(map(sql.Identifier, cols))


def table_id(t):
    return sql.Identifier('gis', t)


def insert(cur, catalog, frames):
    cur.execute((DBDIR/'schema.sql').read_text(encoding='utf-8'), prepare=False)
    cur.executemany('INSERT INTO gis.metadata_dataset(id,sumber,status,detail) VALUES (%s,%s,%s,%s)',
                    [(k,m['sumber'],m['status'],Jsonb(m)) for k,m in catalog.items()])
    for t, g in frames.items():
        cols = ['metadata_id', 'source_fid', *columns(g)]
        stmt = sql.SQL('INSERT INTO {} ({},geom) VALUES ({},public.ST_GeomFromWKB(%s,32749))').format(
            table_id(t), names(cols), sql.SQL(',').join([sql.Placeholder()] * len(cols)))
        cur.executemany(stmt, ((t, *r) for r in records(g)))


def qa(cur, catalog, frames):
    cur.execute('SELECT id,sumber,status,detail FROM gis.metadata_dataset')
    require({r[0]: r[1:] for r in cur} == {k:(m['sumber'],m['status'],m) for k,m in catalog.items()}, 'Metadata DB berbeda')
    for t in TABLES:
        m = catalog[t]
        cur.execute('''SELECT g.type,g.srid,g.coord_dimension,EXISTS (
            SELECT FROM pg_catalog.pg_indexes i WHERE i.schemaname='gis' AND i.tablename=g.f_table_name
            AND i.indexdef LIKE '%% USING gist (geom)%%') FROM public.geometry_columns g
            WHERE g.f_table_schema='gis' AND g.f_table_name=%s AND g.f_geometry_column='geom' ''', (t,))
        require(cur.fetchall() == [(m['geometri'].upper(),32749,2,True)], 'Tipe/SRID/GiST salah: ' + t)
        cur.execute(sql.SQL('SELECT count(*), count(*) FILTER (WHERE geom IS NULL OR public.ST_IsEmpty(geom) OR NOT public.ST_IsValid(geom) OR metadata_id IS DISTINCT FROM %s) FROM {}').format(table_id(t)), (t,))
        require(cur.fetchone() == (m['target_baris'],0), 'Jumlah, metadata atau validitas berbeda: ' + t)
        if t in frames:
            g = frames[t].sort_index()
            cur.execute(sql.SQL("SELECT source_fid,{}, public.ST_AsBinary(geom,'NDR') FROM {} ORDER BY source_fid").format(names(columns(g)),table_id(t)))
            require(all(a == b for a,b in zip(cur, records(g), strict=True)), 'Atribut atau WKB berbeda: ' + t)


def connect():
    cfg = load_project_env(ROOT)
    host = (cfg.get('PGHOST') or TARGET['PGHOST']).strip()
    port = (cfg.get('PGPORT') or TARGET['PGPORT']).strip()
    dbname = (cfg.get('PGDATABASE') or TARGET['PGDATABASE']).strip()
    user = (cfg.get('PGUSER') or TARGET['PGUSER']).strip()
    pw = cfg.get('PGPASSWORD') or ''
    require(bool(host and port and dbname and user and pw), 'Konfigurasi .env tidak lengkap')
    kwargs = dict(host=host, port=port, dbname=dbname, user=user, password=pw,
                  connect_timeout=5, options='-c search_path=pg_catalog,public', client_encoding='UTF8')
    if host in ('127.0.0.1', '::1'):
        kwargs['hostaddr'] = host
    return psycopg.connect(**kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group(required=True)
    for flag in ('offline','import','qa'):
        modes.add_argument('--'+flag, action='store_const', dest='mode', const=flag)
    mode = parser.parse_args().mode
    catalog, frames, report = load()
    if mode != 'offline':
        with connect() as conn, conn.cursor() as cur:
            if mode == 'qa':
                cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            cur.execute("SELECT current_database(),current_user,session_user,pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='gis'")
            require(cur.fetchone() == (TARGET['PGDATABASE'],TARGET['PGUSER'],TARGET['PGUSER'],TARGET['PGUSER']), 'Target/peran/pemilik skema gis tidak sesuai')
            if mode == 'import':
                insert(cur,catalog,frames)
            qa(cur,catalog,frames)
        # Context manager sudah commit. QA terpisah memakai transaksi read-only.
    print(json.dumps(dict(mode=mode,koneksi_db=mode!='offline',**report)))


if __name__ == '__main__':
    try:
        main()
    except Invalid as e:
        sys.exit('Gagal: ' + str(e))
    except psycopg.Error as e:
        # DSN, pesan server, nilai baris dan kredensial tidak boleh masuk log.
        sys.exit(f'Gagal PostgreSQL: {type(e).__name__}; SQLSTATE={e.sqlstate or "tidak tersedia"}')
    except Exception as e:
        sys.exit(f'Gagal membaca/menyiapkan data: {type(e).__name__}')
