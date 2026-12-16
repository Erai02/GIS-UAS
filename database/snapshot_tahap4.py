"""Backup privat, verifikasi arsip, opsi uji pulih ke DB baru saja."""
import argparse, json, os, subprocess, sys
from uuid import uuid4
from psycopg import sql
from tahap3 import BACKUP, HERE, config, native, audit_archive, digest, READ_ONLY
from local_cluster import connect
from pg_env import resolve_pg_bin
BIN=resolve_pg_bin(root=HERE.parent)

def fingerprint(c):
    # Seluruh tabel biasa di gis: cacah + checksum isi deterministik. Tidak mengeluarkan nilai baris.
    relations=c.execute("select tablename from pg_tables where schemaname='gis' order by 1").fetchall()
    return {name:c.execute(sql.SQL("select count(*), md5(coalesce(string_agg(h,'' order by h),'')) from (select md5(to_jsonb(t)::text) h from gis.{} t) s").format(sql.Identifier(name))).fetchone() for name, in relations}

def run(do_restore):
    cfg=config(); runid=uuid4().hex; path=BACKUP/f'tahap4_{runid}.dump'; BACKUP.mkdir(exist_ok=True)
    with connect(cfg['PGDATABASE']) as con:
        with con.transaction():
            con.execute('set transaction isolation level repeatable read read only'); source=fingerprint(con)
            if source.get('survei_staging',(0,))[0]<1: raise RuntimeError('Belum ada data staging untuk dicadangkan.')
            snap=con.execute('select pg_export_snapshot()').fetchone()[0]
            with path.open('xb') as stream: native('pg_dump',['-w','-Fc','--schema=gis','--no-owner','--no-acl','--snapshot',snap,cfg['PGDATABASE']],cfg,BIN,stdout=stream)
    audit_archive(path,BIN); sha=digest(path);path.with_suffix('.sha256').write_text(sha+'\n',encoding='ascii')
    log={'archive':path.name,'sha256':sha,'tables':{k:v[0] for k,v in source.items()},'restore':False}
    if do_restore:
        name='klojen_uji4_'+runid
        with connect('postgres') as admin:
            admin.execute(sql.SQL('create database {} owner klojen_app template template0').format(sql.Identifier(name)))
            admin.execute(sql.SQL('revoke connect on database {} from public').format(sql.Identifier(name)))
        with connect(name) as c:c.execute('create extension postgis')
        native('pg_restore',['-w','--single-transaction','--exit-on-error','--no-owner','--no-acl','-d',name,path],dict(cfg,PGDATABASE=name),BIN)
        with connect(name) as c:
            if fingerprint(c)!=source:raise RuntimeError('Data pulih berbeda')
        log.update(restore=True,test_db=name)
    logpath=path.with_suffix('.json');logpath.write_text(json.dumps(log,indent=2),encoding='utf8');print(logpath.name,'restore:',log['restore'])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--restore-test',action='store_true');args=p.parse_args()
    try:run(args.restore_test)
    except Exception as e:sys.exit('Backup/uji pulih gagal: '+type(e).__name__+'; periksa akses dan prasyarat. Jangan gunakan arsip parsial.')
