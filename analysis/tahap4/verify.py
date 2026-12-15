"""Jalankan skrip verifikasi di psql dalam sesi hanya-baca; keluaran per titik tidak dicetak."""
from pathlib import Path
import sys,subprocess
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'database'))
from tahap3 import DB, config, native, READ_ONLY
if __name__=='__main__':
    native('psql',['-X','-w','-v','ON_ERROR_STOP=1','-d',DB,'-f',ROOT/'database/verify_tahap4.sql'],dict(config(),PGOPTIONS=READ_ONLY),ROOT/'data/local-pg/pgsql/bin',stdout=subprocess.DEVNULL);print('Seluruh pernyataan verifikasi dieksekusi.')
