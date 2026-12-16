"""Jalankan skrip verifikasi di psql dalam sesi hanya-baca; keluaran per titik tidak dicetak."""
from pathlib import Path
import sys,subprocess
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'database'))
from tahap3 import config, native, READ_ONLY
from pg_env import resolve_pg_bin
if __name__=='__main__':
    cfg=config()
    native('psql',['-X','-w','-v','ON_ERROR_STOP=1','-d',cfg['PGDATABASE'],'-f',ROOT/'database/verify_tahap4.sql'],dict(cfg,PGOPTIONS=READ_ONLY),resolve_pg_bin(root=ROOT),stdout=subprocess.DEVNULL);print('Seluruh pernyataan verifikasi dieksekusi.')
