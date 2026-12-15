"""Launcher Tahap 4. Tidak menginstal perangkat lunak atau membuka jaringan."""
import argparse, os, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(label,args):
    print('Tahap 4 | '+label,flush=True);subprocess.run(args,cwd=ROOT,check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--restore-test',action='store_true',help='Buat DB uji privat baru saat backup');args=p.parse_args();py=sys.executable
    if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():sys.exit('Gunakan virtual environment proyek.')
    ahp=ROOT/'data/processed/ahp'; backups=ROOT/'database/backup'
    before=set(ahp.glob('run-*')); old=set(backups.glob('tahap4_*.json'))
    run('Environment',[py,'docs/cek-environment.py'])
    run('AHP',[py,'analysis/ahp/tahap4.py'])
    run('Survei & foto',[py,'analysis/survey/tahap4.py'])
    run('PostGIS, ekspor, validasi spasial',[py,'database/tahap4_integrasi.py'])
    run('Verifikasi SQL',[py,'analysis/tahap4/verify.py'])
    run('Rekonsiliasi UUID, koordinat dan kandidat',[py,'analysis/tahap4/audit_hasil.py'])
    run('Grafik & kohor',[py,'analysis/tahap4/ringkasan.py'])
    run('Proyek QGIS',['powershell.exe','-NoProfile','-File','docs/stage4-qgis/build.ps1'])
    run('Snapshot privat',[py,'database/snapshot_tahap4.py']+(['--restore-test'] if args.restore_test else []))
    ar,=set(ahp.glob('run-*'))-before; bk,=set(backups.glob('tahap4_*.json'))-old
    run('Laporan run terverifikasi',[py,'analysis/tahap4/laporan.py',ar,bk])
if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as e:sys.exit('Tahap tidak selesai (kode '+str(e.returncode)+'); lihat label langkah di atas.')
