"""Klaster privat Klojen; bukan utilitas administrasi cluster lain. Jalankan dari .venv."""
from pathlib import Path
import argparse, os, secrets, socket, subprocess, tempfile
import psycopg
from psycopg import sql
from dotenv import dotenv_values, set_key

ROOT=Path(__file__).resolve().parents[1]; PRIVATE=ROOT/'data/local-pg'; PG=PRIVATE/'pgsql'; DATA=PRIVATE/'cluster'; ADMIN=PRIVATE/'admin.pw'; ENV=ROOT/'.env'; DB='uas_gis_klojen'; ROLE='klojen_app'
def run(cmd,*args,stdin=None):
    env=os.environ.copy();env.update({'PATH':str(PG/'bin')+os.pathsep+env['PATH'],'PROJ_DATA':str(PG/'share/contrib/postgis-3.7/proj')})
    subprocess.run([str(PG/'bin'/(cmd+'.exe')), *map(str,args)],input=stdin,env=env,check=True)
def port():
    cfg=dotenv_values(ENV); assert cfg['PGHOST']=='127.0.0.1' and cfg['PGUSER']==ROLE and cfg['PGDATABASE']==DB
    return int(cfg['PGPORT'])
def start():
    run('pg_ctl','-D',DATA,'-l',PRIVATE/'postgres.log','-o',f'-h 127.0.0.1 -p {port()}','-w','start')
def init():
    if DATA.exists() or ADMIN.exists():raise SystemExit('Klaster/rahasia sudah ada; inisialisasi ditolak.')
    with socket.socket() as s:s.bind(('127.0.0.1',port()))
    with ADMIN.open('x',encoding='ascii') as f:f.write(secrets.token_urlsafe(48)+'\n')
    run('initdb','-D',DATA,'-U','postgres','--encoding=UTF8','--locale=C','--auth=scram-sha-256','--pwfile',ADMIN)
    with (DATA/'postgresql.conf').open('a',encoding='utf8') as f:f.write(f"\nlisten_addresses='127.0.0.1'\nport={port()}\npassword_encryption='scram-sha-256'\n")
    start()
def connect(db):
    c=psycopg.connect(host='127.0.0.1',port=port(),dbname=db,user='postgres',password=ADMIN.read_text().strip(),autocommit=True,connect_timeout=4)
    if Path(c.execute('show data_directory').fetchone()[0]).resolve()!=DATA.resolve() or c.execute('show listen_addresses').fetchone()[0]!='127.0.0.1': c.close();raise RuntimeError('Bukan klaster privat Klojen.')
    return c
def provision():
    with connect('postgres') as c:
        if c.execute('select exists(select from pg_database where datname=%s) or exists(select from pg_roles where rolname=%s)',(DB,ROLE)).fetchone()[0]:raise SystemExit('Nama database/role sudah ada; tidak ditimpa.')
        pw=secrets.token_urlsafe(40); verifier=c.pgconn.encrypt_password(pw.encode(),ROLE.encode(),b'scram-sha-256').decode()
        c.execute(sql.SQL('CREATE ROLE klojen_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}').format(sql.Literal(verifier)))
        # Write only app password; preserve the restricted ACL by editing the existing file in place.
        txt=ENV.read_text();assert '\nPGPASSWORD=\n' in txt;ENV.write_text(txt.replace('\nPGPASSWORD=\n','\nPGPASSWORD='+pw+'\n'),encoding='utf8')
        c.execute('CREATE DATABASE uas_gis_klojen TEMPLATE template0 ENCODING \'UTF8\'')
    with connect(DB) as c:
        with c.transaction():
            c.execute('REVOKE ALL ON DATABASE uas_gis_klojen FROM PUBLIC'); c.execute('GRANT CONNECT ON DATABASE uas_gis_klojen TO klojen_app'); c.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC'); c.execute('CREATE EXTENSION IF NOT EXISTS postgis'); c.execute('CREATE SCHEMA gis AUTHORIZATION klojen_app');print(c.execute('SELECT PostGIS_Full_Version()').fetchone()[0]);print('App role owns gis only; database owner is separate.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['init','provision','start','stop','status']);a=p.parse_args().action
    if a=='init':init()
    elif a=='provision':provision()
    elif a=='start':start()
    elif a=='stop':run('pg_ctl','-D',DATA,'-m','fast','-w','stop')
    else:run('pg_ctl','-D',DATA,'status')
