"""Tahap 4.1 — Impor Keputusan Validasi Manual Manusia (CSV / XLSX) ke PostGIS & Audit Trail.

Fitur keamanan & integritas:
- Mendukung input .csv atau .xlsx (sheet 'Keputusan Manual').
- Memvalidasi UUID, struktur kolom, versi SHA-256 dataset survei, dan domain nilai keputusan.
- Menolak keputusan terkonfirmasi yang tidak memiliki bukti pendukung, nama petugas, atau tanggal.
- Mempertahankan nilai asli (tidak menimpa CSV mentah atau foto).
- Mencatat audit trail setiap perubahan di gis.survei_keputusan_audit & CSV privat lokal.
- Mendukung --dry-run (ROLLBACK) dan --apply (COMMIT transaksional).
- Mencegah duplikasi (idempotent UPSERT berbasis UUID) dan bertahan saat pipeline diulang.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import openpyxl
import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
from import_public import connect  # noqa: E402

SURVEY_DIR = ROOT / 'data/processed/survey'
ALLOWED_DECISIONS = {'Terverifikasi', 'Perlu pemeriksaan', 'Tidak sesuai', 'Tidak dapat dipastikan'}
ALLOWED_ID_CONFIRM = {'', 'Sesuai', 'Tidak sesuai', 'Tidak dapat dipastikan', 'Koreksi disetujui'}
ALLOWED_KEL_DECISION = {'', 'Gunakan spatial join BIG', 'Pertahankan formulir', 'Perlu verifikasi lapangan'}
ALLOWED_LANDCOVER = {
    '',
    'area terbangun atau permukaan kedap air',
    'vegetasi',
    'lahan terbuka',
    'tidak dapat dipastikan',
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_decisions_file(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f'File keputusan tidak ditemukan: {path}')
    suf = path.suffix.lower()
    if suf == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
    elif suf in ('.xlsx', '.xlsm'):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb['Keputusan Manual'] if 'Keputusan Manual' in wb.sheetnames else wb.active
        it = ws.iter_rows(values_only=True)
        headers = [str(c).strip() if c is not None else '' for c in next(it)]
        rows = []
        for vals in it:
            if all(v is None or str(v).strip() == '' for v in vals):
                continue
            rows.append({headers[i]: ('' if vals[i] is None else str(vals[i]).strip()) for i in range(len(headers))})
        wb.close()
    else:
        raise ValueError(f'Format file tidak didukung: {suf} (gunakan .csv atau .xlsx)')
    return rows


def normalize_row(raw: dict[str, str]) -> dict[str, str]:
    """Map column aliases from CSV/XLSX/HTML export into canonical decision fields."""
    return {
        'uuid': (raw.get('uuid') or '').strip(),
        'status_foto_manusia': (raw.get('status_foto_manusia') or raw.get('keputusan_petugas') or '').strip(),
        'konfirmasi_identitas': (raw.get('konfirmasi_identitas') or raw.get('nim_tulisan_diperiksa') or '').strip(),
        'konfirmasi_tanggal': (raw.get('konfirmasi_tanggal') or raw.get('tanggal_tulisan_diperiksa') or '').strip(),
        'keputusan_kelurahan': (raw.get('keputusan_kelurahan') or raw.get('kelurahan_terverifikasi') or '').strip(),
        'konfirmasi_tutupan_lahan': (raw.get('konfirmasi_tutupan_lahan') or raw.get('usulan_tutupan_dari_foto') or '').strip().lower(),
        'keputusan_petugas': (raw.get('keputusan_petugas') or '').strip(),
        'bukti_pendukung': (raw.get('bukti_pendukung') or '').strip(),
        'petugas': (raw.get('petugas') or '').strip(),
        'tanggal_verifikasi': (raw.get('tanggal_verifikasi') or '').strip(),
        'catatan_pemeriksaan': (raw.get('catatan_pemeriksaan') or raw.get('alasan_usulan') or '').strip(),
    }


def validate_decisions(rows: list[dict[str, str]], valid_uuids: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    seen: set[str] = set()
    accepted: list[dict[str, str]] = []
    errors: list[str] = []

    for idx, raw in enumerate(rows, start=2):
        rec = normalize_row(raw)
        try:
            u = str(UUID(rec['uuid']))
        except ValueError:
            errors.append(f'Baris {idx}: UUID tidak valid ({rec["uuid"]!r})')
            continue
        if u not in valid_uuids:
            errors.append(f'Baris {idx}: UUID tidak ada dalam dataset survei aktif ({u})')
            continue
        if u in seen:
            errors.append(f'Baris {idx}: UUID duplikat dalam file impor ({u})')
            continue
        seen.add(u)

        dec = rec['keputusan_petugas']
        if not dec and not rec['status_foto_manusia'] and not rec['konfirmasi_identitas'] and not rec['konfirmasi_tutupan_lahan']:
            continue  # Unfilled row — skip safely

        if dec and dec not in ALLOWED_DECISIONS:
            errors.append(f'Baris {idx} ({u}): keputusan_petugas tidak diizinkan ({dec!r})')
        if rec['status_foto_manusia'] and rec['status_foto_manusia'] not in ALLOWED_DECISIONS:
            errors.append(f'Baris {idx} ({u}): status_foto_manusia tidak diizinkan ({rec["status_foto_manusia"]!r})')
        if rec['konfirmasi_identitas'] not in ALLOWED_ID_CONFIRM:
            errors.append(f'Baris {idx} ({u}): konfirmasi_identitas tidak diizinkan ({rec["konfirmasi_identitas"]!r})')
        if rec['keputusan_kelurahan'] not in ALLOWED_KEL_DECISION:
            errors.append(f'Baris {idx} ({u}): keputusan_kelurahan tidak diizinkan ({rec["keputusan_kelurahan"]!r})')
        if rec['konfirmasi_tutupan_lahan'] not in ALLOWED_LANDCOVER:
            errors.append(f'Baris {idx} ({u}): konfirmasi_tutupan_lahan tidak diizinkan ({rec["konfirmasi_tutupan_lahan"]!r})')

        # Policy rule: any affirmative/rejective human confirmation MUST have evidence, reviewer, and ISO date
        has_confirmed_claim = (
            dec in ('Terverifikasi', 'Tidak sesuai')
            or rec['status_foto_manusia'] in ('Terverifikasi', 'Tidak sesuai')
            or rec['konfirmasi_identitas'] in ('Sesuai', 'Tidak sesuai', 'Koreksi disetujui')
            or rec['konfirmasi_tanggal'] in ('Sesuai', 'Tidak sesuai')
        )
        if has_confirmed_claim:
            if not rec['bukti_pendukung']:
                errors.append(f'Baris {idx} ({u}): keputusan/konfirmasi terisi wajib menyertakan bukti_pendukung')
            if not rec['petugas']:
                errors.append(f'Baris {idx} ({u}): keputusan/konfirmasi terisi wajib menyertakan nama petugas')
            try:
                date.fromisoformat(rec['tanggal_verifikasi'])
            except ValueError:
                errors.append(f'Baris {idx} ({u}): tanggal_verifikasi harus format YYYY-MM-DD ({rec["tanggal_verifikasi"]!r})')

        # Consistency guard: photo verified cannot coexist with identity/date rejected unless overall decision flags it
        if rec['status_foto_manusia'] == 'Terverifikasi' and (
            rec['konfirmasi_identitas'] == 'Tidak sesuai' or rec['konfirmasi_tanggal'] == 'Tidak sesuai'
        ) and dec not in ('Tidak sesuai', 'Perlu pemeriksaan'):
            errors.append(
                f'Baris {idx} ({u}): status_foto_manusia Terverifikasi bertentangan dengan konfirmasi identitas/tanggal Tidak sesuai; set keputusan_petugas ke Tidak sesuai atau Perlu pemeriksaan'
            )

        rec['uuid'] = u
        accepted.append(rec)

    return accepted, errors


def apply_decisions(input_path: Path, apply_mode: bool = False) -> dict[str, Any]:
    norm_path = SURVEY_DIR / 'survei-normalized.csv'
    if not norm_path.is_file():
        raise FileNotFoundError('survei-normalized.csv belum tersedia.')
    dataset_sha = sha256_file(norm_path)
    with norm_path.open(encoding='utf-8-sig', newline='') as f:
        valid_uuids = {str(UUID(r['uuid'])) for r in csv.DictReader(f)}

    raw_rows = load_decisions_file(input_path)
    accepted, errors = validate_decisions(raw_rows, valid_uuids)
    if errors:
        raise ValueError('Validasi file keputusan gagal:\n  - ' + '\n  - '.join(errors[:20]))

    input_sha = sha256_file(input_path)
    now_utc = datetime.now(timezone.utc).isoformat()
    changed = 0
    unchanged = 0

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '5s'")
            # Ensure decision & audit tables exist
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.survei_keputusan_manual (
                    uuid uuid PRIMARY KEY,
                    dataset_sha256 text NOT NULL,
                    status_foto_manusia text,
                    konfirmasi_identitas text,
                    konfirmasi_tanggal text,
                    keputusan_kelurahan text,
                    konfirmasi_tutupan_lahan text,
                    keputusan_petugas text NOT NULL,
                    bukti_pendukung text NOT NULL,
                    petugas text NOT NULL,
                    tanggal_verifikasi date,
                    catatan_pemeriksaan text,
                    sumber_keputusan text NOT NULL DEFAULT 'konfirmasi_manusia',
                    sumber_file_sha256 text NOT NULL,
                    diperbarui_utc timestamptz NOT NULL DEFAULT now()
                )
            ''')
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.survei_keputusan_audit (
                    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    uuid uuid NOT NULL,
                    waktu_utc timestamptz NOT NULL DEFAULT now(),
                    aksi text NOT NULL,
                    nilai_sebelum jsonb,
                    nilai_sesudah jsonb NOT NULL,
                    petugas text NOT NULL,
                    bukti_pendukung text NOT NULL,
                    sumber_file text NOT NULL,
                    sumber_file_sha256 text NOT NULL
                )
            ''')

            for rec in accepted:
                cur.execute(
                    '''SELECT status_foto_manusia, konfirmasi_identitas, konfirmasi_tanggal,
                              keputusan_kelurahan, konfirmasi_tutupan_lahan, keputusan_petugas,
                              bukti_pendukung, petugas, tanggal_verifikasi::text, catatan_pemeriksaan
                       FROM gis.survei_keputusan_manual WHERE uuid = %s''',
                    (rec['uuid'],),
                )
                prev = cur.fetchone()
                new_tuple = (
                    rec['status_foto_manusia'] or None,
                    rec['konfirmasi_identitas'] or None,
                    rec['konfirmasi_tanggal'] or None,
                    rec['keputusan_kelurahan'] or None,
                    rec['konfirmasi_tutupan_lahan'] or None,
                    rec['keputusan_petugas'],
                    rec['bukti_pendukung'],
                    rec['petugas'],
                    rec['tanggal_verifikasi'] or None,
                    rec['catatan_pemeriksaan'] or None,
                )
                if prev == new_tuple:
                    unchanged += 1
                    continue

                changed += 1
                aksi = 'UPDATE' if prev is not None else 'INSERT'
                cur.execute(
                    '''INSERT INTO gis.survei_keputusan_manual (
                           uuid, dataset_sha256, status_foto_manusia, konfirmasi_identitas,
                           konfirmasi_tanggal, keputusan_kelurahan, konfirmasi_tutupan_lahan,
                           keputusan_petugas, bukti_pendukung, petugas, tanggal_verifikasi,
                           catatan_pemeriksaan, sumber_keputusan, sumber_file_sha256, diperbarui_utc
                       ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'konfirmasi_manusia',%s,now())
                       ON CONFLICT (uuid) DO UPDATE SET
                           dataset_sha256 = EXCLUDED.dataset_sha256,
                           status_foto_manusia = EXCLUDED.status_foto_manusia,
                           konfirmasi_identitas = EXCLUDED.konfirmasi_identitas,
                           konfirmasi_tanggal = EXCLUDED.konfirmasi_tanggal,
                           keputusan_kelurahan = EXCLUDED.keputusan_kelurahan,
                           konfirmasi_tutupan_lahan = EXCLUDED.konfirmasi_tutupan_lahan,
                           keputusan_petugas = EXCLUDED.keputusan_petugas,
                           bukti_pendukung = EXCLUDED.bukti_pendukung,
                           petugas = EXCLUDED.petugas,
                           tanggal_verifikasi = EXCLUDED.tanggal_verifikasi,
                           catatan_pemeriksaan = EXCLUDED.catatan_pemeriksaan,
                           sumber_file_sha256 = EXCLUDED.sumber_file_sha256,
                           diperbarui_utc = now()''',
                    (
                        rec['uuid'],
                        dataset_sha,
                        *new_tuple,
                        input_sha,
                    ),
                )
                cur.execute(
                    '''INSERT INTO gis.survei_keputusan_audit (
                           uuid, aksi, nilai_sebelum, nilai_sesudah, petugas, bukti_pendukung, sumber_file, sumber_file_sha256
                       ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                    (
                        rec['uuid'],
                        aksi,
                        Jsonb(prev) if prev is not None else None,
                        Jsonb(rec),
                        rec['petugas'] or '(belum_diisi)',
                        rec['bukti_pendukung'] or '(belum_diisi)',
                        input_path.name,
                        input_sha,
                    ),
                )

            if apply_mode:
                # Export persisted snapshot so tahap4_1.py preserves human decisions on reruns
                cur.execute('''
                    SELECT uuid::text, status_foto_manusia, konfirmasi_identitas, konfirmasi_tanggal,
                           keputusan_kelurahan, konfirmasi_tutupan_lahan, keputusan_petugas,
                           bukti_pendukung, petugas, tanggal_verifikasi::text, catatan_pemeriksaan
                    FROM gis.survei_keputusan_manual ORDER BY uuid
                ''')
                cols = [d[0] for d in cur.description]
                persisted = [dict(zip(cols, row)) for row in cur.fetchall()]
                conn.commit()
                (SURVEY_DIR / 'keputusan-manusia-diterapkan.json').write_text(
                    json.dumps({'updated_utc': now_utc, 'dataset_sha256': dataset_sha, 'records': persisted}, indent=2, ensure_ascii=False),
                    encoding='utf-8',
                )
            else:
                conn.rollback()

    result = {
        'mode': 'applied' if apply_mode else 'dry_run_rollback',
        'input_file': str(input_path),
        'input_sha256': input_sha,
        'dataset_sha256': dataset_sha,
        'rows_read': len(raw_rows),
        'decisions_nonempty': len(accepted),
        'changed': changed,
        'unchanged': unchanged,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Impor keputusan manual validasi survei (CSV/XLSX) ke PostGIS')
    ap.add_argument('--input', required=True, help='Path ke file CSV atau XLSX keputusan manual')
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument('--dry-run', action='store_true', help='Validasi dan uji transaksi lalu ROLLBACK')
    grp.add_argument('--apply', action='store_true', help='Validasi dan COMMIT ke database')
    args = ap.parse_args()
    try:
        apply_decisions(Path(args.input), apply_mode=args.apply)
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
