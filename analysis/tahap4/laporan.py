"""Laporan agregat run lengkap; tak menyalin ID, koordinat atau cap waktu pribadi."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/'data/processed/survey'

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def table(header, rows):
    return '\n'.join('| '+' | '.join(map(str,row))+' |' for row in [header,['---']*len(header),*rows])

def main(ahp, backup):
    a=load(ahp/'hasil.json'); s=load(DATA/'ringkasan-tahap4.json'); q=load(DATA/'qa-qgis.json'); b=load(backup)
    with (backup.parent/b['archive']).open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=b['sha256']: raise ValueError('Checksum arsip tidak cocok')
    g=a['models']['group']; lines=['# Ringkasan eksekusi Tahap 4 (agregat privat)', '',
        '## A–E. Google Forms dan AHP',
        f"Respons: {a['audit']['rows']}; persetujuan eksplisit: {a['audit']['consent_yes']}; perbandingan: {a['audit']['answered_pairs']}. Profil: docs/profil-narasumber-ahp.md.",
        table(['Matriks','λ maksimum','CI','CR','CR < 0,1'],[[k,*[f"{v[t]:.6f}" for t in ('lambda_max','ci','cr')],v['passes']] for k,v in a['models'].items()]),
        'Matriks kelompok (agregasi geometrik elemen). Urutan tetap C1–C5:',table(['','C1','C2','C3','C4','C5'],[[c,*[f'{v:.6f}' for v in r]] for c,r in zip(a['criteria'],g['matrix'])]),
        table(['Kode','Kriteria','Bobot kandidat'],[[c,l,f'{v:.6f}'] for (c,l),v in zip(a['criteria'].items(),g['weights'])]),'Penerimaan metodologi belum final. CR kelompok tidak menggantikan CR individu.',
        '## F–O. Survei, bukti dan kesiapan kohor', 'Jumlah teknis tidak menyatakan verifikasi tulisan tangan dalam foto. Data per titik hanya pada direktori privat.',
        '```json',json.dumps(s,ensure_ascii=False,indent=2),'```',
        '## P–W. Integrasi dan verifikasi',table(['Tabel gis','Jumlah dalam snapshot'],sorted(b['tables'].items())),
        'QGIS: '+json.dumps(q,ensure_ascii=False), f"Arsip skema gis: {b['archive']}; SHA-256: {b['sha256']}; uji pulih run ini: {b['restore']}.",
        'Perintah: RUN_TAHAP4.bat --restore-test. Kueri untuk HeidiSQL: database/verify_tahap4.sql. Daftar langkah: docs/panduan-impor-survei.md.',
        '## X–Z. Batas hasil', 'Tinjau identitas, lokasi dan bukti yang ditandai; cek NIM dan tanggal pada kertas asli; mintakan keputusan CR kepada dosen. Simpan kohor pengujian terpisah dari data latih. Tidak ada klasifikasi, Entropy, WP atau evaluasi final pada tahap ini.',
        'Hasil AHP: '+ahp.relative_to(ROOT).as_posix()]
    target=ROOT/'reports/tahap4'/f'{backup.stem}.md'; target.parent.mkdir(parents=True,exist_ok=True); target.write_text('\n\n'.join(lines)+'\n',encoding='utf-8'); print('Laporan:',target.relative_to(ROOT))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('ahp',type=Path);p.add_argument('backup',type=Path);args=p.parse_args();main(args.ahp.resolve(),args.backup.resolve())
