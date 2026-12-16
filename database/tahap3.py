"""Perintah uji baca dan backup tahap 3. Tidak ada aksi bawaan."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

from dotenv import dotenv_values
from pg_env import load_project_env, resolve_pg_bin

HERE = Path(__file__).resolve().parent
BACKUP = HERE / 'backup'
DB, APP, HOST = 'uas_gis_klojen', 'klojen_app', '127.0.0.1'
COUNTS = dict(batas_kecamatan=1, batas_kelurahan=11, jaringan_jalan=3163,
              persimpangan_jalan=2246, poi=1788, kepadatan_penduduk=11,
              titik_survei=0, tutupan_lahan=0)
READ_ONLY = '-c default_transaction_read_only=on -c search_path=pg_catalog,public'


class Gagal(Exception):
    """Hanya untuk pesan aman yang tidak berisi kredensial."""


def config():
    e = load_project_env(HERE.parent)
    host = (e.get('PGHOST') or HOST).strip()
    port = (e.get('PGPORT') or '5432').strip()
    db = (e.get('PGDATABASE') or DB).strip()
    user = (e.get('PGUSER') or APP).strip()
    pw = e.get('PGPASSWORD') or ''
    if (not host
            or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', db)
            or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', user)
            or not re.fullmatch(r'[0-9]{1,5}', port)
            or not 1 <= int(port) <= 65535
            or not pw):
        raise Gagal('Periksa lima variabel PG di .env proyek.')
    return {'PGHOST': host, 'PGPORT': port, 'PGDATABASE': db, 'PGUSER': user, 'PGPASSWORD': pw}


def smoke(c):
    import geopandas as gpd
    from sqlalchemy import create_engine, text, URL
    url = URL.create('postgresql+psycopg', username=c['PGUSER'], password=c['PGPASSWORD'],
                     host=c['PGHOST'], port=int(c['PGPORT']), database=c['PGDATABASE'])
    conn_args = {'connect_timeout': 5, 'options': READ_ONLY}
    if c['PGHOST'] in ('127.0.0.1', '::1'):
        conn_args['hostaddr'] = c['PGHOST']
    engine = create_engine(url, connect_args=conn_args, hide_parameters=True)
    try:
        with engine.connect() as con:
            g = gpd.read_postgis(text('SELECT id, kode_kel, geom FROM gis.batas_kelurahan ORDER BY id'), con)
            if (len(g) != 11 or not g.kode_kel.is_unique or g.crs is None or g.crs.to_epsg() != 32749
                    or not g.geometry.notna().all() or g.geometry.is_empty.any() or not g.is_valid.all()):
                raise Gagal('Jumlah, kode, geometri, atau CRS kelurahan tidak sesuai.')
            print(f'GeoPandas OK: {len(g)} kelurahan valid, EPSG:32749.')
    finally:
        engine.dispose()


def native(program, args, c, bindir=None, *, stdout=None):
    resolved_dir = bindir if (bindir and Path(bindir).is_dir()) else resolve_pg_bin(root=HERE.parent, tool=program)
    exe = str((Path(resolved_dir) / (program + '.exe')).resolve()) if resolved_dir else shutil.which(program)
    if exe and not Path(exe).is_file() and resolved_dir:
        exe = str((Path(resolved_dir) / program).resolve())
    if not exe or not Path(exe).is_file():
        raise Gagal(f'{program} tidak ditemukan. Instal PostgreSQL atau set PG_BIN / --pg-bin.')
    # Cegah override target oleh PGSERVICE, PGHOSTADDR, PGOPTIONS, dll. dari shell.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PG')}
    env.update(c, PGCONNECT_TIMEOUT='5', PGCLIENTENCODING='UTF8')
    try:
        return subprocess.run([exe, *args], env=env, stdout=stdout, stderr=subprocess.PIPE,
                              check=True).stdout
    except subprocess.CalledProcessError:
        raise Gagal(f'{program} gagal. Periksa versi klien, target, hak akses, dan ruang disk.') from None


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def archive(name):
    if not re.fullmatch(r'klojen_[0-9a-f]{32}\.dump', name):
        raise Gagal('Masukkan nama arsip lokal keluaran perintah backup, bukan path.')
    return BACKUP / name


def audit_archive(path, bindir):
    # Dua pemeriksaan lokal; --list saja tidak membaca seluruh data terkompresi.
    toc = native('pg_restore', ['--list', path], {}, bindir, stdout=subprocess.PIPE)
    for table in (*COUNTS, 'metadata_dataset'):
        if not re.search(rb' TABLE gis ' + table.encode() + rb' ', toc):
            raise Gagal('Tabel tahap 3 tidak lengkap dalam daftar isi arsip.')
    native('pg_restore', ['--file', os.devnull, path], {}, bindir, stdout=subprocess.DEVNULL)


def backup(c, bindir):
    BACKUP.mkdir(exist_ok=True)
    path = archive(f'klojen_{uuid4().hex}.dump')
    # Mode xb: bahkan tabrakan nama tidak bisa menimpa arsip. Arsip parsial tidak disahkan.
    with path.open('xb') as f:
        native('pg_dump', ['-w', '-Fc', '--schema=gis', '--exclude-table-data=gis.titik_survei',
                           '--no-owner', '--no-acl', DB], dict(c, PGOPTIONS=READ_ONLY), bindir, stdout=f)
    audit_archive(path, bindir)
    with path.with_suffix('.sha256').open('x', encoding='ascii') as f:
        f.write(digest(path) + '\n')
    print(f'Arsip skema gis terverifikasi (belum diuji pulih): {path.name}')


def verify(name, bindir):
    path = archive(name)
    saved = path.with_suffix('.sha256').read_text(encoding='ascii').strip()
    if not re.fullmatch('[0-9a-f]{64}', saved) or digest(path) != saved:
        raise Gagal('SHA-256 tidak cocok. Arsip tidak boleh dipulihkan.')
    audit_archive(path, bindir)
    return path


def restore(c, path, bindir, admin, passfile):
    if not re.fullmatch('[a-z_][a-z0-9_]{0,62}', admin) or admin == APP:
        raise Gagal('Gunakan role admin terpisah, bukan klojen_app.')
    if not passfile.is_file():
        raise Gagal('Berkas pgpass admin tidak ditemukan.')
    target = 'klojen_uji_' + uuid4().hex
    privileged = dict(PGHOST=HOST, PGPORT=c['PGPORT'], PGUSER=admin, PGPASSFILE=str(passfile.resolve()))
    # Tanpa IF NOT EXISTS; jika nama sudah ada, hentikan sebelum membuka target.
    native('createdb', ['-w', '--maintenance-db=postgres', '--template=template0', '--owner', APP, target],
           privileged, bindir)
    print(f'DB uji baru: {target} (tetap disimpan meskipun verifikasi gagal).', flush=True)
    psql = ['-X', '-w', '-v', 'ON_ERROR_STOP=1', '-d', target]
    native('psql', [*psql, '-c', 'CREATE EXTENSION postgis WITH SCHEMA public'], privileged, bindir)
    test = dict(c, PGDATABASE=target)
    native('pg_restore', ['-w', '--single-transaction', '--exit-on-error', '--no-owner', '--no-acl',
                          '-d', target, path], test, bindir)
    # Hanya nama tabel konstan. Cek juga SRID, geometri nonkosong, dan validitas di DB baru.
    checks = [f'(SELECT count(*)={n} AND count(*) FILTER (WHERE geom IS NULL OR ST_SRID(geom)<>32749 '
              f'OR ST_IsEmpty(geom) OR NOT ST_IsValid(geom))=0 FROM gis.{t})' for t, n in COUNTS.items()]
    checks += ['(SELECT sum(penduduk_jiwa)=100705 FROM gis.kepadatan_penduduk)',
               '(SELECT count(*) >= 8 FROM gis.metadata_dataset)',
               "(SELECT count(*)=8 FROM public.geometry_columns WHERE f_table_schema='gis' AND srid=32749)"]
    ro = dict(test, PGOPTIONS=READ_ONLY)
    result = native('psql', [*psql, '-Atc', 'SELECT ' + ' AND '.join(checks)], ro, bindir, stdout=subprocess.PIPE)
    if result.strip() != b't':
        raise Gagal('Hasil pemulihan berbeda dari snapshot tahap 3.')
    native('psql', [*psql, '-f', HERE / 'spatial_queries.sql'], ro, bindir, stdout=subprocess.DEVNULL)
    print('Pulih OK: 8 layer, metadata, jumlah baris, SRID/geometri, total penduduk, dan 5 kueri.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pg-bin', type=Path, help='Direktori bin PostgreSQL di Windows')
    sub = parser.add_subparsers(dest='action', required=True)
    for a in ('smoke', 'sql', 'backup'):
        sub.add_parser(a)
    sub.add_parser('verify').add_argument('arsip')
    r = sub.add_parser('restore-test')
    r.add_argument('arsip')
    r.add_argument('--create-new-db', required=True, action='store_true')
    r.add_argument('--admin', required=True)
    r.add_argument('--pgpass-admin', required=True, type=Path)
    args = parser.parse_args()
    b = args.pg_bin
    if args.action == 'verify':
        verify(args.arsip, b)
        print('SHA-256, daftar isi, dan pembacaan arsip OK; tanpa koneksi DB.')
        return
    c = config()
    if args.action == 'smoke':
        smoke(c)
    elif args.action == 'sql':
        native('psql', ['-X', '-w', '-v', 'ON_ERROR_STOP=1', '-d', DB, '-f', HERE / 'spatial_queries.sql'],
               dict(c, PGOPTIONS=READ_ONLY), b)
    elif args.action == 'backup':
        backup(c, b)
    else:
        restore(c, verify(args.arsip, b), b, args.admin, args.pgpass_admin)


if __name__ == '__main__':
    try:
        main()
    except Gagal as err:
        sys.exit(str(err))
    except Exception as err:
        sys.exit(f'Gagal ({type(err).__name__}). Periksa konfigurasi dan berkas lokal; rincian koneksi disembunyikan.')
