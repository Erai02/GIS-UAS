"""Tahap 12 — Pipeline Impor & Pengolahan Hasil Validasi 15 Lokasi oleh Narasumber (XLSX / Google Forms CSV).

Mendukung:
- Impor dari `validasi-15-lokasi-narasumber.xlsx` (Sheet 'Lembar Penilaian Narasumber') atau CSV ekspor Google Forms.
- Validasi kode narasumber anonim, kelengkapan 15 lokasi (KND_01..KND_15), rentang skor 1–5, dan kategori keputusan.
- Perhitungan distribusi skor, rata-rata 5 aspek, persentase persetujuan (Layak + Layak dengan Catatan),
  ringkasan catatan, dan perbandingan rekomendasi model WP-AHP vs penilaian narasumber.
- Pembaruan tabel PostgreSQL `gis.validasi_narasumber_15_lokasi`, `gis.validasi_narasumber_ringkasan`,
  serta `gis.wp_kandidat_15_lokasi.status_validasi` secara transaksional (`--dry-run` / `--apply`).

TIDAK pernah membuat atau menyisipkan jawaban narasumber palsu.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))

from import_public import connect  # noqa: E402

EXPECTED_CODES = [f'KND_{i:02d}' for i in range(1, 16)]
ALLOWED_DECISIONS = {
    'layak': 'Layak',
    'layak dengan catatan': 'Layak dengan Catatan',
    'tidak layak': 'Tidak Layak',
    'perlu cek lapangan': 'Perlu Cek Lapangan',
}
SCORE_FIELDS = [
    'skor_kemudahan_temu',
    'skor_aksesibilitas',
    'skor_ruang_berhenti',
    'skor_minim_gangguan',
    'skor_kesesuaian_total',
]


def _parse_score(val: Any, field: str, kode: str) -> int:
    if val is None or str(val).strip() == '':
        raise ValueError(f'{kode}: kolom {field} kosong')
    m = re.search(r'\b([1-5])\b', str(val).strip())
    if not m:
        raise ValueError(f'{kode}: nilai {field}={val!r} di luar rentang 1–5')
    return int(m.group(1))


def _parse_decision(val: Any, kode: str) -> str:
    key = re.sub(r'\s+', ' ', str(val or '').strip().casefold())
    if key not in ALLOWED_DECISIONS:
        raise ValueError(f'{kode}: keputusan {val!r} tidak valid (gunakan: {list(ALLOWED_DECISIONS.values())})')
    return ALLOWED_DECISIONS[key]


def parse_xlsx_validation(xlsx_path: Path) -> list[dict[str, Any]]:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    if 'Lembar Penilaian Narasumber' not in wb.sheetnames:
        raise ValueError('Sheet "Lembar Penilaian Narasumber" tidak ditemukan pada file XLSX')
    ws = wb['Lembar Penilaian Narasumber']
    kode_narasumber = str(ws['B1'].value or '').strip()
    peran = str(ws['D1'].value or 'Tidak disebutkan').strip() or 'Tidak disebutkan'
    tgl_raw = ws['F1'].value
    tgl_str = tgl_raw.strftime('%Y-%m-%d') if isinstance(tgl_raw, (datetime, date)) else (str(tgl_raw).strip() if tgl_raw else None)

    if not kode_narasumber:
        raise ValueError('Kode narasumber (sel B1) wajib diisi untuk impor validasi')

    records = []
    for row_idx in range(4, 19):
        kode = str(ws.cell(row_idx, 1).value or '').strip().upper()
        if not kode:
            continue
        records.append({
            'kode_narasumber': kode_narasumber[:40],
            'peran_narasumber': peran[:80],
            'kode_lokasi': kode,
            'skor_kemudahan_temu': _parse_score(ws.cell(row_idx, 6).value, 'kemudahan_temu', kode),
            'skor_aksesibilitas': _parse_score(ws.cell(row_idx, 7).value, 'aksesibilitas', kode),
            'skor_ruang_berhenti': _parse_score(ws.cell(row_idx, 8).value, 'ruang_berhenti', kode),
            'skor_minim_gangguan': _parse_score(ws.cell(row_idx, 9).value, 'minim_gangguan', kode),
            'skor_kesesuaian_total': _parse_score(ws.cell(row_idx, 10).value, 'kesesuaian_total', kode),
            'keputusan': _parse_decision(ws.cell(row_idx, 11).value, kode),
            'catatan': str(ws.cell(row_idx, 12).value or '').strip()[:500] or None,
            'tanggal_penilaian': tgl_str,
            'sumber_impor': xlsx_path.name,
        })
    return records


def parse_csv_validation(csv_path: Path) -> list[dict[str, Any]]:
    """Impor CSV normalized atau ekspor Google Forms berkolom terstruktur."""
    with csv_path.open('r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError('File CSV kosong')

    records = []
    headers_lower = {k.strip().casefold(): k for k in rows[0].keys()}
    # Mode A: Long format (satu baris per pasangan narasumber × KND_XX)
    if 'kode_lokasi' in headers_lower and 'kode_narasumber' in headers_lower:
        for r in rows:
            kode = str(r[headers_lower['kode_lokasi']]).strip().upper()
            nara = str(r[headers_lower['kode_narasumber']]).strip()
            if not nara:
                raise ValueError(f'kode_narasumber kosong pada baris {kode}')
            records.append({
                'kode_narasumber': nara[:40],
                'peran_narasumber': str(r.get(headers_lower.get('peran_narasumber', ''), 'Tidak disebutkan')).strip()[:80] or 'Tidak disebutkan',
                'kode_lokasi': kode,
                'skor_kemudahan_temu': _parse_score(r[headers_lower['skor_kemudahan_temu']], 'skor_kemudahan_temu', kode),
                'skor_aksesibilitas': _parse_score(r[headers_lower['skor_aksesibilitas']], 'skor_aksesibilitas', kode),
                'skor_ruang_berhenti': _parse_score(r[headers_lower['skor_ruang_berhenti']], 'skor_ruang_berhenti', kode),
                'skor_minim_gangguan': _parse_score(r[headers_lower['skor_minim_gangguan']], 'skor_minim_gangguan', kode),
                'skor_kesesuaian_total': _parse_score(r[headers_lower['skor_kesesuaian_total']], 'skor_kesesuaian_total', kode),
                'keputusan': _parse_decision(r[headers_lower['keputusan']], kode),
                'catatan': str(r.get(headers_lower.get('catatan', ''), '')).strip()[:500] or None,
                'tanggal_penilaian': str(r.get(headers_lower.get('tanggal_penilaian', ''), '')).strip()[:10] or None,
                'sumber_impor': csv_path.name,
            })
        return records

    # Mode B: Wide Google Forms export (1 row per respondent with KND_01..KND_15 columns)
    nara_col = next((v for k, v in headers_lower.items() if 'kode' in k and 'narasumber' in k), None)
    peran_col = next((v for k, v in headers_lower.items() if 'peran' in k or 'pengalaman' in k), None)
    ts_col = next((v for k, v in headers_lower.items() if 'timestamp' in k or 'waktu' in k), None)
    if not nara_col:
        raise ValueError('Format CSV tidak dikenali: tidak ditemukan kolom kode_narasumber maupun format wide Google Forms.')

    for idx, r in enumerate(rows, 1):
        nara = str(r.get(nara_col, '')).strip()
        if not nara:
            raise ValueError(f'Baris {idx}: kode narasumber kosong')
        peran = str(r.get(peran_col, 'Tidak disebutkan')).strip()[:80] if peran_col else 'Tidak disebutkan'
        tgl = str(r.get(ts_col, '')).strip()[:10] if ts_col else None
        for kode in EXPECTED_CODES:
            # Find columns mentioning this KND_XX
            def find_col(keyword: str) -> str | None:
                return next((orig for low, orig in headers_lower.items() if kode.casefold() in low and keyword in low), None)
            c_temu = find_col('menemukan') or find_col('temu')
            c_akses = find_col('akses')
            c_henti = find_col('berhenti')
            c_gang = find_col('gangguan') or find_col('lalu lintas')
            c_tot = find_col('keseluruhan')
            c_kep = find_col('keputusan')
            c_cat = find_col('catatan')
            if not all([c_temu, c_akses, c_henti, c_gang, c_tot, c_kep]):
                raise ValueError(f'Kolom Google Forms tidak lengkap untuk {kode}')
            records.append({
                'kode_narasumber': nara[:40],
                'peran_narasumber': peran,
                'kode_lokasi': kode,
                'skor_kemudahan_temu': _parse_score(r[c_temu], 'kemudahan_temu', kode),
                'skor_aksesibilitas': _parse_score(r[c_akses], 'aksesibilitas', kode),
                'skor_ruang_berhenti': _parse_score(r[c_henti], 'ruang_berhenti', kode),
                'skor_minim_gangguan': _parse_score(r[c_gang], 'minim_gangguan', kode),
                'skor_kesesuaian_total': _parse_score(r[c_tot], 'kesesuaian_total', kode),
                'keputusan': _parse_decision(r[c_kep], kode),
                'catatan': str(r.get(c_cat, '')).strip()[:500] or None if c_cat else None,
                'tanggal_penilaian': tgl if tgl and re.match(r'^\d{4}-\d{2}-\d{2}$', tgl) else None,
                'sumber_impor': csv_path.name,
            })
    return records


def summarize_validation_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Validasi kelengkapan 15 lokasi per narasumber & hitung statistik kesepakatan model vs narasumber."""
    if not records:
        return {'n_narasumber': 0, 'n_records': 0, 'status': 'menunggu_jawaban_narasumber', 'per_location': []}

    df = pd.DataFrame(records)
    # Check completeness per narasumber
    completeness = {}
    for nara, g in df.groupby('kode_narasumber'):
        present = sorted(g['kode_lokasi'].unique().tolist())
        missing = [c for c in EXPECTED_CODES if c not in present]
        completeness[str(nara)] = {'n_rated': len(present), 'complete_15': len(missing) == 0, 'missing': missing}

    per_loc = []
    for kode in EXPECTED_CODES:
        sub = df[df['kode_lokasi'] == kode]
        n = int(len(sub))
        if n == 0:
            per_loc.append({
                'kode_lokasi': kode,
                'jumlah_narasumber': 0,
                'mean_aksesibilitas': None,
                'mean_kemudahan_temu': None,
                'mean_ruang_berhenti': None,
                'mean_minim_gangguan': None,
                'mean_kesesuaian_total': None,
                'persen_setuju_layak': None,
                'jumlah_layak': 0,
                'jumlah_layak_catatan': 0,
                'jumlah_tidak_layak': 0,
                'jumlah_perlu_cek': 0,
                'status_validasi_aktual': 'kandidat_awal_menunggu_penilaian_narasumber_tahap12',
                'ringkasan_catatan': None,
            })
            continue
        n_layak = int((sub['keputusan'] == 'Layak').sum())
        n_cat = int((sub['keputusan'] == 'Layak dengan Catatan').sum())
        n_tidak = int((sub['keputusan'] == 'Tidak Layak').sum())
        n_cek = int((sub['keputusan'] == 'Perlu Cek Lapangan').sum())
        pct_agree = round(100.0 * (n_layak + n_cat) / n, 2)
        mean_tot = round(float(sub['skor_kesesuaian_total'].mean()), 2)
        if pct_agree >= 75.0 and mean_tot >= 3.5:
            status = 'tervalidasi_layak_narasumber'
        elif pct_agree >= 50.0:
            status = 'layak_dengan_catatan_narasumber'
        else:
            status = 'perlu_peninjauan_ulang_lapangan'
        notes = [c for c in sub['catatan'].dropna().tolist() if str(c).strip()]
        per_loc.append({
            'kode_lokasi': kode,
            'jumlah_narasumber': n,
            'mean_aksesibilitas': round(float(sub['skor_aksesibilitas'].mean()), 2),
            'mean_kemudahan_temu': round(float(sub['skor_kemudahan_temu'].mean()), 2),
            'mean_ruang_berhenti': round(float(sub['skor_ruang_berhenti'].mean()), 2),
            'mean_minim_gangguan': round(float(sub['skor_minim_gangguan'].mean()), 2),
            'mean_kesesuaian_total': mean_tot,
            'persen_setuju_layak': pct_agree,
            'jumlah_layak': n_layak,
            'jumlah_layak_catatan': n_cat,
            'jumlah_tidak_layak': n_tidak,
            'jumlah_perlu_cek': n_cek,
            'status_validasi_aktual': status,
            'ringkasan_catatan': ' | '.join(notes)[:1000] if notes else None,
        })

    rated_locs = [r for r in per_loc if r['jumlah_narasumber'] > 0]
    overall_agree = round(
        100.0 * sum(r['jumlah_layak'] + r['jumlah_layak_catatan'] for r in rated_locs) / max(1, len(df)),
        2,
    )
    return {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'n_narasumber': int(df['kode_narasumber'].nunique()),
        'n_records': int(len(df)),
        'overall_agreement_with_wp_high_pct': overall_agree,
        'completeness_by_narasumber': completeness,
        'per_location': per_loc,
    }


def apply_validation_to_db(records: list[dict[str, Any]], dry_run: bool = True) -> dict[str, Any]:
    summary = summarize_validation_records(records)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / 'database/tahap12_validasi.sql').read_text(encoding='utf-8'))
            for r in records:
                cur.execute(
                    '''
                    INSERT INTO gis.validasi_narasumber_15_lokasi (
                        kode_narasumber, peran_narasumber, kode_lokasi,
                        skor_aksesibilitas, skor_kemudahan_temu, skor_ruang_berhenti,
                        skor_minim_gangguan, skor_kesesuaian_total, keputusan,
                        catatan, sumber_impor, tanggal_penilaian
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (kode_narasumber, kode_lokasi) DO UPDATE SET
                        peran_narasumber = EXCLUDED.peran_narasumber,
                        skor_aksesibilitas = EXCLUDED.skor_aksesibilitas,
                        skor_kemudahan_temu = EXCLUDED.skor_kemudahan_temu,
                        skor_ruang_berhenti = EXCLUDED.skor_ruang_berhenti,
                        skor_minim_gangguan = EXCLUDED.skor_minim_gangguan,
                        skor_kesesuaian_total = EXCLUDED.skor_kesesuaian_total,
                        keputusan = EXCLUDED.keputusan,
                        catatan = EXCLUDED.catatan,
                        sumber_impor = EXCLUDED.sumber_impor,
                        tanggal_penilaian = EXCLUDED.tanggal_penilaian
                    ''',
                    (
                        r['kode_narasumber'], r['peran_narasumber'], r['kode_lokasi'],
                        r['skor_aksesibilitas'], r['skor_kemudahan_temu'], r['skor_ruang_berhenti'],
                        r['skor_minim_gangguan'], r['skor_kesesuaian_total'], r['keputusan'],
                        r['catatan'], r['sumber_impor'], r['tanggal_penilaian'],
                    ),
                )
            for loc in summary['per_location']:
                if loc['jumlah_narasumber'] == 0:
                    continue
                cur.execute(
                    '''
                    INSERT INTO gis.validasi_narasumber_ringkasan (
                        kode_lokasi, jumlah_narasumber, mean_aksesibilitas, mean_kemudahan_temu,
                        mean_ruang_berhenti, mean_minim_gangguan, mean_kesesuaian_total,
                        persen_setuju_layak, jumlah_layak, jumlah_layak_catatan,
                        jumlah_tidak_layak, jumlah_perlu_cek, status_validasi_aktual,
                        ringkasan_catatan, updated_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW())
                    ON CONFLICT (kode_lokasi) DO UPDATE SET
                        jumlah_narasumber = EXCLUDED.jumlah_narasumber,
                        mean_aksesibilitas = EXCLUDED.mean_aksesibilitas,
                        mean_kemudahan_temu = EXCLUDED.mean_kemudahan_temu,
                        mean_ruang_berhenti = EXCLUDED.mean_ruang_berhenti,
                        mean_minim_gangguan = EXCLUDED.mean_minim_gangguan,
                        mean_kesesuaian_total = EXCLUDED.mean_kesesuaian_total,
                        persen_setuju_layak = EXCLUDED.persen_setuju_layak,
                        jumlah_layak = EXCLUDED.jumlah_layak,
                        jumlah_layak_catatan = EXCLUDED.jumlah_layak_catatan,
                        jumlah_tidak_layak = EXCLUDED.jumlah_tidak_layak,
                        jumlah_perlu_cek = EXCLUDED.jumlah_perlu_cek,
                        status_validasi_aktual = EXCLUDED.status_validasi_aktual,
                        ringkasan_catatan = EXCLUDED.ringkasan_catatan,
                        updated_at = NOW()
                    ''',
                    (
                        loc['kode_lokasi'], loc['jumlah_narasumber'], loc['mean_aksesibilitas'],
                        loc['mean_kemudahan_temu'], loc['mean_ruang_berhenti'], loc['mean_minim_gangguan'],
                        loc['mean_kesesuaian_total'], loc['persen_setuju_layak'], loc['jumlah_layak'],
                        loc['jumlah_layak_catatan'], loc['jumlah_tidak_layak'], loc['jumlah_perlu_cek'],
                        loc['status_validasi_aktual'], loc['ringkasan_catatan'],
                    ),
                )
                cur.execute(
                    'UPDATE gis.wp_kandidat_15_lokasi SET status_validasi = %s WHERE kode_lokasi = %s',
                    (loc['status_validasi_aktual'], loc['kode_lokasi']),
                )

            if dry_run:
                conn.rollback()
                summary['db_action'] = 'dry_run_rolled_back'
            else:
                conn.commit()
                summary['db_action'] = 'committed'
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description='Impor & proses hasil validasi 15 lokasi narasumber (Tahap 12)')
    ap.add_argument('--input', type=Path, help='Path ke file XLSX atau CSV jawaban narasumber')
    ap.add_argument('--apply', action='store_true', help='Simpan permanen ke PostgreSQL (default: dry-run)')
    args = ap.parse_args()

    if not args.input:
        print('Status Tahap 12: Menunggu file jawaban narasumber (--input <file.xlsx|file.csv>).')
        print('Gunakan instrumen: data/processed/wp/validasi-15-lokasi-narasumber.xlsx atau docs/rancangan-gform-validasi-15-lokasi.md')
        return

    src = args.input
    if not src.is_file():
        raise FileNotFoundError(f'File input tidak ditemukan: {src}')

    records = parse_xlsx_validation(src) if src.suffix.lower() == '.xlsx' else parse_csv_validation(src)
    res = apply_validation_to_db(records, dry_run=not args.apply)
    out_json = ROOT / 'data/processed/wp/tahap12_validasi_ringkasan.json'
    if args.apply:
        out_json.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in res.items() if k != 'per_location'}, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
