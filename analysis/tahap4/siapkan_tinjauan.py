"""Buat lembar keputusan privat sekali saja; tidak mengubah hasil pipeline atau label asli."""
import csv
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'data/processed/survey'


def main():
    with (FOLDER / 'survei-enriched.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    ids = {str(UUID(r['uuid'])) for r in rows}
    if not rows or len(rows) != len(ids):
        raise ValueError('Dataset kosong atau UUID tidak unik; lembar tidak dibuat.')
    fields = ['uuid', 'kode', 'surveyor', 'status', 'alasan', 'tutupan', 'kesesuaian']
    decisions = ['nim_tulisan_diperiksa', 'tanggal_tulisan_diperiksa', 'kelurahan_terverifikasi',
                 'usulan_tutupan_dari_foto', 'keyakinan_usulan', 'alasan_usulan',
                 'bukti_pendukung', 'keputusan_petugas', 'petugas', 'tanggal_verifikasi']
    out = FOLDER / 'keputusan-manual-privat.csv'
    if out.exists():
        with out.open(encoding='utf-8-sig', newline='') as f:
            old = csv.DictReader(f)
            previous = [r['uuid'] for r in old]
            if old.fieldnames != fields + decisions or len(previous) != len(ids) or set(previous) != ids:
                raise ValueError('Sumber/format berubah. Arsipkan dan rekonsiliasi lembar lama secara manual; tidak ditimpa.')
        print('Lembar keputusan yang ada dipertahankan; tidak ada baris diubah.')
        return
    with out.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields + decisions)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in fields})
    print(f'Lembar privat: {len(rows)} UUID; keputusan manusia tetap kosong.')


if __name__ == '__main__':
    main()
