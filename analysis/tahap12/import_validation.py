"""Tahap 12 — Pipeline Impor & Pengolahan Hasil Validasi 15 Lokasi oleh Narasumber (XLSX / Google Forms CSV).

Mendukung:
- Impor bertahap dari beberapa file XLSX (`validasi-15-lokasi-narasumber.xlsx`) atau ekspor Google Forms CSV.
- Validasi kode narasumber anonim, kelengkapan 15 lokasi (KND_01..KND_15), tingkat pengenalan lokasi,
  rentang skor 1–5 (atau kosong bila keputusan 'Tidak Dapat Menilai'), dan kategori keputusan.
- Deteksi duplikasi identik (idempotent/skip) vs konflik nilai berbeda (ditolak kecuali `--allow-update`,
  dan dicatat lengkap pada tabel audit `gis.validasi_narasumber_audit`).
- Rekomputasi `gis.validasi_narasumber_ringkasan` (internal), `gis.validasi_narasumber_publik` (anonim/publik
  tanpa catatan bebas), serta `gis.wp_kandidat_15_lokasi.status_validasi` dari SELURUH jawaban tersimpan
  di PostgreSQL (bukan hanya file yang sedang diimpor).
- Lokasi tanpa penilaian valid tetap berstatus menunggu validasi narasumber.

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
WAITING_STATUS = 'kandidat_awal_menunggu_penilaian_narasumber_tahap12'

ALLOWED_DECISIONS = {
    'layak': 'Layak',
    'layak dengan catatan': 'Layak dengan Catatan',
    'tidak layak': 'Tidak Layak',
    'perlu cek lapangan': 'Perlu Cek Lapangan',
    'tidak dapat menilai': 'Tidak Dapat Menilai',
}
ALLOWED_FAMILIARITY = {
    'mengenal langsung di lapangan': 'Mengenal langsung di lapangan',
    'kenal langsung': 'Mengenal langsung di lapangan',
    'hanya melihat peta': 'Hanya melihat peta/Street View',
    'hanya melihat peta/street view': 'Hanya melihat peta/Street View',
    'berdasarkan peta': 'Hanya melihat peta/Street View',
    'tidak disebutkan': 'Tidak disebutkan',
    '': 'Tidak disebutkan',
}
SCORE_FIELDS = [
    'skor_kemudahan_temu',
    'skor_aksesibilitas',
    'skor_ruang_berhenti',
    'skor_minim_gangguan',
    'skor_kesesuaian_total',
]


def _parse_score(val: Any, field: str, kode: str, allow_empty: bool = False) -> int | None:
    if val is None or str(val).strip() == '' or str(val).strip().lower() in {'na', 'n/a', '-', 'tidak dapat menilai'}:
        if allow_empty:
            return None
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


def _parse_familiarity(val: Any) -> str:
    key = re.sub(r'\s+', ' ', str(val or '').strip().casefold())
    if key in ALLOWED_FAMILIARITY:
        return ALLOWED_FAMILIARITY[key]
    if 'langsung' in key or 'lapangan' in key:
        return 'Mengenal langsung di lapangan'
    if 'peta' in key or 'street' in key or 'maps' in key:
        return 'Hanya melihat peta/Street View'
    return str(val).strip()[:50] or 'Tidak disebutkan'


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

    # Detect whether column 6 is "Pengenalan Lokasi" (updated instrument) or directly "Kemudahan" (legacy 12-col instrument)
    h6 = str(ws.cell(3, 6).value or '').strip().casefold()
    has_fam_col = ('kenal' in h6 or 'pengenalan' in h6)

    records = []
    for row_idx in range(4, 19):
        kode = str(ws.cell(row_idx, 1).value or '').strip().upper()
        if not kode:
            continue
        if has_fam_col:
            fam = _parse_familiarity(ws.cell(row_idx, 6).value)
            c_offset = 1
        else:
            fam = 'Tidak disebutkan'
            c_offset = 0
        keputusan = _parse_decision(ws.cell(row_idx, 11 + c_offset).value, kode)
        allow_empty = (keputusan == 'Tidak Dapat Menilai')
        records.append({
            'kode_narasumber': kode_narasumber[:40],
            'peran_narasumber': peran[:80],
            'tingkat_pengenalan': fam,
            'kode_lokasi': kode,
            'skor_kemudahan_temu': _parse_score(ws.cell(row_idx, 6 + c_offset).value, 'kemudahan_temu', kode, allow_empty),
            'skor_aksesibilitas': _parse_score(ws.cell(row_idx, 7 + c_offset).value, 'aksesibilitas', kode, allow_empty),
            'skor_ruang_berhenti': _parse_score(ws.cell(row_idx, 8 + c_offset).value, 'ruang_berhenti', kode, allow_empty),
            'skor_minim_gangguan': _parse_score(ws.cell(row_idx, 9 + c_offset).value, 'minim_gangguan', kode, allow_empty),
            'skor_kesesuaian_total': _parse_score(ws.cell(row_idx, 10 + c_offset).value, 'kesesuaian_total', kode, allow_empty),
            'keputusan': keputusan,
            'catatan': str(ws.cell(row_idx, 12 + c_offset).value or '').strip()[:500] or None,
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
            keputusan = _parse_decision(r[headers_lower['keputusan']], kode)
            allow_empty = (keputusan == 'Tidak Dapat Menilai')
            fam_col = headers_lower.get('tingkat_pengenalan')
            records.append({
                'kode_narasumber': nara[:40],
                'peran_narasumber': str(r.get(headers_lower.get('peran_narasumber', ''), 'Tidak disebutkan')).strip()[:80] or 'Tidak disebutkan',
                'tingkat_pengenalan': _parse_familiarity(r.get(fam_col, '')) if fam_col else 'Tidak disebutkan',
                'kode_lokasi': kode,
                'skor_kemudahan_temu': _parse_score(r[headers_lower['skor_kemudahan_temu']], 'skor_kemudahan_temu', kode, allow_empty),
                'skor_aksesibilitas': _parse_score(r[headers_lower['skor_aksesibilitas']], 'skor_aksesibilitas', kode, allow_empty),
                'skor_ruang_berhenti': _parse_score(r[headers_lower['skor_ruang_berhenti']], 'skor_ruang_berhenti', kode, allow_empty),
                'skor_minim_gangguan': _parse_score(r[headers_lower['skor_minim_gangguan']], 'skor_minim_gangguan', kode, allow_empty),
                'skor_kesesuaian_total': _parse_score(r[headers_lower['skor_kesesuaian_total']], 'skor_kesesuaian_total', kode, allow_empty),
                'keputusan': keputusan,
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
            def find_col(keyword: str) -> str | None:
                return next((orig for low, orig in headers_lower.items() if kode.casefold() in low and keyword in low), None)
            c_fam = find_col('kenal') or find_col('pengenalan')
            c_temu = find_col('menemukan') or find_col('temu')
            c_akses = find_col('akses')
            c_henti = find_col('berhenti')
            c_gang = find_col('gangguan') or find_col('lalu lintas')
            c_tot = find_col('keseluruhan')
            c_kep = find_col('keputusan')
            c_cat = find_col('catatan')
            if not all([c_temu, c_akses, c_henti, c_gang, c_tot, c_kep]):
                raise ValueError(f'Kolom Google Forms tidak lengkap untuk {kode}')
            keputusan = _parse_decision(r[c_kep], kode)
            allow_empty = (keputusan == 'Tidak Dapat Menilai')
            records.append({
                'kode_narasumber': nara[:40],
                'peran_narasumber': peran,
                'tingkat_pengenalan': _parse_familiarity(r.get(c_fam, '')) if c_fam else 'Tidak disebutkan',
                'kode_lokasi': kode,
                'skor_kemudahan_temu': _parse_score(r[c_temu], 'kemudahan_temu', kode, allow_empty),
                'skor_aksesibilitas': _parse_score(r[c_akses], 'aksesibilitas', kode, allow_empty),
                'skor_ruang_berhenti': _parse_score(r[c_henti], 'ruang_berhenti', kode, allow_empty),
                'skor_minim_gangguan': _parse_score(r[c_gang], 'minim_gangguan', kode, allow_empty),
                'skor_kesesuaian_total': _parse_score(r[c_tot], 'kesesuaian_total', kode, allow_empty),
                'keputusan': keputusan,
                'catatan': str(r.get(c_cat, '')).strip()[:500] or None if c_cat else None,
                'tanggal_penilaian': tgl if tgl and re.match(r'^\d{4}-\d{2}-\d{2}$', tgl) else None,
                'sumber_impor': csv_path.name,
            })
    return records


def _record_fingerprint(r: dict[str, Any]) -> tuple:
    return (
        str(r.get('peran_narasumber') or 'Tidak disebutkan'),
        str(r.get('tingkat_pengenalan') or 'Tidak disebutkan'),
        r.get('skor_aksesibilitas'),
        r.get('skor_kemudahan_temu'),
        r.get('skor_ruang_berhenti'),
        r.get('skor_minim_gangguan'),
        r.get('skor_kesesuaian_total'),
        str(r.get('keputusan') or ''),
        r.get('catatan') or None,
    )


def summarize_validation_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Hitung ringkasan validasi dari seluruh catatan valid (termasuk lokasi tanpa jawaban)."""
    if not records:
        per_loc_empty = [
            {
                'kode_lokasi': kode,
                'jumlah_narasumber': 0,
                'jumlah_tidak_dapat_menilai': 0,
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
                'status_validasi_aktual': WAITING_STATUS,
                'ringkasan_catatan': None,
            }
            for kode in EXPECTED_CODES
        ]
        return {
            'generated_utc': datetime.now(timezone.utc).isoformat(),
            'n_narasumber': 0,
            'n_records': 0,
            'n_evaluable_records': 0,
            'overall_agreement_with_wp_high_pct': None,
            'status': 'menunggu_jawaban_narasumber',
            'completeness_by_narasumber': {},
            'per_location': per_loc_empty,
        }

    df = pd.DataFrame(records)
    completeness = {}
    for nara, g in df.groupby('kode_narasumber'):
        present = sorted(g['kode_lokasi'].unique().tolist())
        missing = [c for c in EXPECTED_CODES if c not in present]
        completeness[str(nara)] = {'n_rated': len(present), 'complete_15': len(missing) == 0, 'missing': missing}

    per_loc = []
    total_eval = 0
    total_agree = 0
    for kode in EXPECTED_CODES:
        sub = df[df['kode_lokasi'] == kode]
        n_all = int(len(sub))
        n_unable = int((sub['keputusan'] == 'Tidak Dapat Menilai').sum()) if n_all > 0 else 0
        eval_sub = sub[sub['keputusan'] != 'Tidak Dapat Menilai'] if n_all > 0 else sub
        n_eval = int(len(eval_sub))

        if n_eval == 0:
            per_loc.append({
                'kode_lokasi': kode,
                'jumlah_narasumber': 0,
                'jumlah_tidak_dapat_menilai': n_unable,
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
                'status_validasi_aktual': WAITING_STATUS,
                'ringkasan_catatan': None,
            })
            continue

        n_layak = int((eval_sub['keputusan'] == 'Layak').sum())
        n_cat = int((eval_sub['keputusan'] == 'Layak dengan Catatan').sum())
        n_tidak = int((eval_sub['keputusan'] == 'Tidak Layak').sum())
        n_cek = int((eval_sub['keputusan'] == 'Perlu Cek Lapangan').sum())
        pct_agree = round(100.0 * (n_layak + n_cat) / n_eval, 2)
        mean_tot = round(float(eval_sub['skor_kesesuaian_total'].dropna().mean()), 2)
        total_eval += n_eval
        total_agree += (n_layak + n_cat)

        if pct_agree >= 75.0 and mean_tot >= 3.5:
            status = 'tervalidasi_layak_narasumber'
        elif pct_agree >= 50.0:
            status = 'layak_dengan_catatan_narasumber'
        else:
            status = 'perlu_peninjauan_ulang_lapangan'
        notes = [c for c in sub['catatan'].dropna().tolist() if str(c).strip()]
        per_loc.append({
            'kode_lokasi': kode,
            'jumlah_narasumber': n_eval,
            'jumlah_tidak_dapat_menilai': n_unable,
            'mean_aksesibilitas': round(float(eval_sub['skor_aksesibilitas'].dropna().mean()), 2),
            'mean_kemudahan_temu': round(float(eval_sub['skor_kemudahan_temu'].dropna().mean()), 2),
            'mean_ruang_berhenti': round(float(eval_sub['skor_ruang_berhenti'].dropna().mean()), 2),
            'mean_minim_gangguan': round(float(eval_sub['skor_minim_gangguan'].dropna().mean()), 2),
            'mean_kesesuaian_total': mean_tot,
            'persen_setuju_layak': pct_agree,
            'jumlah_layak': n_layak,
            'jumlah_layak_catatan': n_cat,
            'jumlah_tidak_layak': n_tidak,
            'jumlah_perlu_cek': n_cek,
            'status_validasi_aktual': status,
            'ringkasan_catatan': ' | '.join(notes)[:1000] if notes else None,
        })

    overall_agree = round(100.0 * total_agree / total_eval, 2) if total_eval > 0 else None
    return {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'n_narasumber': int(df['kode_narasumber'].nunique()),
        'n_records': int(len(df)),
        'n_evaluable_records': total_eval,
        'overall_agreement_with_wp_high_pct': overall_agree,
        'completeness_by_narasumber': completeness,
        'per_location': per_loc,
    }


def apply_validation_to_db(
    records: list[dict[str, Any]],
    dry_run: bool = True,
    allow_update: bool = False,
) -> dict[str, Any]:
    """Impor bertahap + deteksi duplikasi/konflik + audit trail + agregasi dari SELURUH tabel DB."""
    # Check duplicate keys inside the incoming file itself
    seen_in_file: dict[tuple[str, str], tuple] = {}
    dedup_records: list[dict[str, Any]] = []
    skipped_in_file = 0
    for r in records:
        key = (r['kode_narasumber'], r['kode_lokasi'])
        fp = _record_fingerprint(r)
        if key in seen_in_file:
            if seen_in_file[key] == fp:
                skipped_in_file += 1
                continue
            raise ValueError(f'Konflik duplikasi dalam file untuk ({key[0]}, {key[1]}) dengan nilai berbeda.')
        seen_in_file[key] = fp
        dedup_records.append(r)

    inserted = 0
    updated = 0
    skipped_existing = 0

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / 'database/tahap12_validasi.sql').read_text(encoding='utf-8'))

            # Fetch existing rows to detect identical duplicates vs value conflicts
            cur.execute('''
                SELECT kode_narasumber, kode_lokasi, peran_narasumber, tingkat_pengenalan,
                       skor_aksesibilitas, skor_kemudahan_temu, skor_ruang_berhenti,
                       skor_minim_gangguan, skor_kesesuaian_total, keputusan, catatan, sumber_impor
                FROM gis.validasi_narasumber_15_lokasi
            ''')
            existing_map: dict[tuple[str, str], dict[str, Any]] = {}
            for row in cur.fetchall():
                existing_map[(row[0], row[1])] = {
                    'kode_narasumber': row[0], 'kode_lokasi': row[1], 'peran_narasumber': row[2],
                    'tingkat_pengenalan': row[3], 'skor_aksesibilitas': row[4], 'skor_kemudahan_temu': row[5],
                    'skor_ruang_berhenti': row[6], 'skor_minim_gangguan': row[7],
                    'skor_kesesuaian_total': row[8], 'keputusan': row[9], 'catatan': row[10],
                    'sumber_impor': row[11],
                }

            for r in dedup_records:
                key = (r['kode_narasumber'], r['kode_lokasi'])
                old = existing_map.get(key)
                if old is not None:
                    if _record_fingerprint(old) == _record_fingerprint(r):
                        skipped_existing += 1
                        continue
                    if not allow_update:
                        raise ValueError(
                            f'Konflik impor untuk ({key[0]}, {key[1]}): jawaban berbeda sudah tersimpan di DB '
                            f'(lama={old["keputusan"]}, baru={r["keputusan"]}). Gunakan --allow-update untuk memperbarui secara beraudit.'
                        )
                    cur.execute(
                        '''
                        UPDATE gis.validasi_narasumber_15_lokasi
                        SET peran_narasumber = %s, tingkat_pengenalan = %s,
                            skor_aksesibilitas = %s, skor_kemudahan_temu = %s,
                            skor_ruang_berhenti = %s, skor_minim_gangguan = %s,
                            skor_kesesuaian_total = %s, keputusan = %s,
                            catatan = %s, sumber_impor = %s, tanggal_penilaian = %s,
                            updated_at = NOW()
                        WHERE kode_narasumber = %s AND kode_lokasi = %s
                        ''',
                        (
                            r['peran_narasumber'], r.get('tingkat_pengenalan', 'Tidak disebutkan'),
                            r['skor_aksesibilitas'], r['skor_kemudahan_temu'], r['skor_ruang_berhenti'],
                            r['skor_minim_gangguan'], r['skor_kesesuaian_total'], r['keputusan'],
                            r['catatan'], r['sumber_impor'], r['tanggal_penilaian'],
                            r['kode_narasumber'], r['kode_lokasi'],
                        ),
                    )
                    cur.execute(
                        '''
                        INSERT INTO gis.validasi_narasumber_audit (
                            kode_narasumber, kode_lokasi, aksi, nilai_lama_json, nilai_baru_json, sumber_impor
                        ) VALUES (%s, %s, 'UPDATE', %s::jsonb, %s::jsonb, %s)
                        ''',
                        (r['kode_narasumber'], r['kode_lokasi'], json.dumps(old, ensure_ascii=False), json.dumps(r, ensure_ascii=False), r['sumber_impor']),
                    )
                    updated += 1
                else:
                    cur.execute(
                        '''
                        INSERT INTO gis.validasi_narasumber_15_lokasi (
                            kode_narasumber, peran_narasumber, tingkat_pengenalan, kode_lokasi,
                            skor_aksesibilitas, skor_kemudahan_temu, skor_ruang_berhenti,
                            skor_minim_gangguan, skor_kesesuaian_total, keputusan,
                            catatan, sumber_impor, tanggal_penilaian
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        ''',
                        (
                            r['kode_narasumber'], r['peran_narasumber'], r.get('tingkat_pengenalan', 'Tidak disebutkan'),
                            r['kode_lokasi'], r['skor_aksesibilitas'], r['skor_kemudahan_temu'],
                            r['skor_ruang_berhenti'], r['skor_minim_gangguan'], r['skor_kesesuaian_total'],
                            r['keputusan'], r['catatan'], r['sumber_impor'], r['tanggal_penilaian'],
                        ),
                    )
                    cur.execute(
                        '''
                        INSERT INTO gis.validasi_narasumber_audit (
                            kode_narasumber, kode_lokasi, aksi, nilai_lama_json, nilai_baru_json, sumber_impor
                        ) VALUES (%s, %s, 'INSERT', NULL, %s::jsonb, %s)
                        ''',
                        (r['kode_narasumber'], r['kode_lokasi'], json.dumps(r, ensure_ascii=False), r['sumber_impor']),
                    )
                    inserted += 1

            # CRITICAL FIX: Recompute summary from ALL rows stored in PostgreSQL, NOT just the incoming file!
            cur.execute('''
                SELECT kode_narasumber, peran_narasumber, tingkat_pengenalan, kode_lokasi,
                       skor_aksesibilitas, skor_kemudahan_temu, skor_ruang_berhenti,
                       skor_minim_gangguan, skor_kesesuaian_total, keputusan, catatan,
                       sumber_impor, tanggal_penilaian
                FROM gis.validasi_narasumber_15_lokasi
                ORDER BY kode_narasumber, kode_lokasi
            ''')
            all_db_records = [
                {
                    'kode_narasumber': row[0], 'peran_narasumber': row[1], 'tingkat_pengenalan': row[2],
                    'kode_lokasi': row[3], 'skor_aksesibilitas': row[4], 'skor_kemudahan_temu': row[5],
                    'skor_ruang_berhenti': row[6], 'skor_minim_gangguan': row[7], 'skor_kesesuaian_total': row[8],
                    'keputusan': row[9], 'catatan': row[10], 'sumber_impor': row[11],
                    'tanggal_penilaian': str(row[12]) if row[12] else None,
                }
                for row in cur.fetchall()
            ]
            summary = summarize_validation_records(all_db_records)

            # Upsert BOTH internal summary (with notes) AND public summary (ZERO free-text notes) for ALL 15 locations
            for loc in summary['per_location']:
                cur.execute(
                    '''
                    INSERT INTO gis.validasi_narasumber_ringkasan (
                        kode_lokasi, jumlah_narasumber, jumlah_tidak_dapat_menilai,
                        mean_aksesibilitas, mean_kemudahan_temu,
                        mean_ruang_berhenti, mean_minim_gangguan, mean_kesesuaian_total,
                        persen_setuju_layak, jumlah_layak, jumlah_layak_catatan,
                        jumlah_tidak_layak, jumlah_perlu_cek, status_validasi_aktual,
                        ringkasan_catatan, updated_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW())
                    ON CONFLICT (kode_lokasi) DO UPDATE SET
                        jumlah_narasumber = EXCLUDED.jumlah_narasumber,
                        jumlah_tidak_dapat_menilai = EXCLUDED.jumlah_tidak_dapat_menilai,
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
                        loc['kode_lokasi'], loc['jumlah_narasumber'], loc['jumlah_tidak_dapat_menilai'],
                        loc['mean_aksesibilitas'], loc['mean_kemudahan_temu'], loc['mean_ruang_berhenti'],
                        loc['mean_minim_gangguan'], loc['mean_kesesuaian_total'], loc['persen_setuju_layak'],
                        loc['jumlah_layak'], loc['jumlah_layak_catatan'], loc['jumlah_tidak_layak'],
                        loc['jumlah_perlu_cek'], loc['status_validasi_aktual'], loc['ringkasan_catatan'],
                    ),
                )
                cur.execute(
                    '''
                    INSERT INTO gis.validasi_narasumber_publik (
                        kode_lokasi, jumlah_narasumber, jumlah_tidak_dapat_menilai,
                        mean_aksesibilitas, mean_kemudahan_temu,
                        mean_ruang_berhenti, mean_minim_gangguan, mean_kesesuaian_total,
                        persen_setuju_layak, jumlah_layak, jumlah_layak_catatan,
                        jumlah_tidak_layak, jumlah_perlu_cek, status_validasi_aktual, updated_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW())
                    ON CONFLICT (kode_lokasi) DO UPDATE SET
                        jumlah_narasumber = EXCLUDED.jumlah_narasumber,
                        jumlah_tidak_dapat_menilai = EXCLUDED.jumlah_tidak_dapat_menilai,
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
                        updated_at = NOW()
                    ''',
                    (
                        loc['kode_lokasi'], loc['jumlah_narasumber'], loc['jumlah_tidak_dapat_menilai'],
                        loc['mean_aksesibilitas'], loc['mean_kemudahan_temu'], loc['mean_ruang_berhenti'],
                        loc['mean_minim_gangguan'], loc['mean_kesesuaian_total'], loc['persen_setuju_layak'],
                        loc['jumlah_layak'], loc['jumlah_layak_catatan'], loc['jumlah_tidak_layak'],
                        loc['jumlah_perlu_cek'], loc['status_validasi_aktual'],
                    ),
                )
                cur.execute(
                    'UPDATE gis.wp_kandidat_15_lokasi SET status_validasi = %s WHERE kode_lokasi = %s',
                    (loc['status_validasi_aktual'], loc['kode_lokasi']),
                )

            summary['import_stats'] = {
                'incoming_rows': len(records),
                'inserted': inserted,
                'updated': updated,
                'skipped_identical_duplicates': skipped_existing + skipped_in_file,
                'summary_computed_from': 'ALL_VALID_DB_ROWS',
            }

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
    ap.add_argument('--allow-update', action='store_true', help='Izinkan pembaruan jawaban yang sudah ada dengan audit trail')
    args = ap.parse_args()

    if not args.input:
        print('Status Tahap 12: Menunggu file jawaban narasumber (--input <file.xlsx|file.csv>).')
        print('Gunakan instrumen: data/processed/wp/validasi-15-lokasi-narasumber.xlsx atau docs/rancangan-gform-validasi-15-lokasi.md')
        return

    src = args.input
    if not src.is_file():
        raise FileNotFoundError(f'File input tidak ditemukan: {src}')

    records = parse_xlsx_validation(src) if src.suffix.lower() == '.xlsx' else parse_csv_validation(src)
    res = apply_validation_to_db(records, dry_run=not args.apply, allow_update=args.allow_update)
    out_json = ROOT / 'data/processed/wp/tahap12_validasi_ringkasan.json'
    if args.apply:
        out_json.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in res.items() if k != 'per_location'}, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
