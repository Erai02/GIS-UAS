"""Inisialisasi Idempotent Database WebGIS PUBLIK untuk Railway / Docker Linux.

Keamanan & Pemisahan Database:
- HANYA memulihkan `database/backup/webgis_public_latest.dump` (allowlist 23 tabel publik/agregat
  + skema kosong `gis.masukan_masyarakat`, ZERO survei privat, ZERO PII, ZERO foto/NIM).
- TIDAK pernah memulihkan dump penelitian privat `uas_gis_klojen_full_portable.dump`.
- Idempotent: apabila schema `gis` dan 11 kelurahan sudah tersedia di `DATABASE_URL`,
  script keluar dengan sukses tanpa menimpa data yang sudah ada (termasuk masukan masyarakat).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DUMP = ROOT / 'database' / 'backup' / 'webgis_public_latest.dump'
PUBLIC_SHA = ROOT / 'database' / 'backup' / 'webgis_public_latest.sha256'

FORBIDDEN_PRIVATE_TABLES = (
    'survei_staging',
    'titik_survei',
    'survei_validasi_t41',
    'survei_analisis',
    'validasi_narasumber_15_lokasi',
    'validasi_narasumber_audit',
    'validasi_narasumber_ringkasan',
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_public_dump() -> None:
    if not PUBLIC_DUMP.is_file():
        raise FileNotFoundError(f'Dump publik tidak ditemukan: {PUBLIC_DUMP}')
    if PUBLIC_SHA.is_file():
        expected = PUBLIC_SHA.read_text(encoding='ascii').strip().split()[0]
        actual = sha256_file(PUBLIC_DUMP)
        if expected != actual:
            raise RuntimeError('SHA-256 webgis_public_latest.dump tidak cocok!')


def check_already_initialized(dsn: str) -> tuple[bool, dict]:
    with psycopg.connect(dsn, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'gis')")
            if not cur.fetchone()[0]:
                return False, {}
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'gis'")
            tables = {r[0] for r in cur.fetchall()}
            if 'batas_kelurahan' not in tables or 'wp_kandidat_15_lokasi' not in tables:
                return False, {'tables': len(tables)}
            cur.execute('SELECT count(*)::int FROM gis.batas_kelurahan')
            n_kel = int(cur.fetchone()[0])
            cur.execute('SELECT count(*)::int FROM gis.wp_kandidat_15_lokasi')
            n_knd = int(cur.fetchone()[0])
            leaked = [t for t in FORBIDDEN_PRIVATE_TABLES if t in tables]
            return (n_kel == 11 and n_knd == 15), {
                'tables': len(tables),
                'kelurahan': n_kel,
                'kandidat': n_knd,
                'private_table_leaks': leaked,
            }


def init_public_db(dsn: str, *, force: bool = False) -> dict:
    verify_public_dump()
    pg_restore = shutil.which('pg_restore')
    if not pg_restore:
        raise FileNotFoundError('pg_restore tidak ditemukan di PATH (instal postgresql-client).')

    ready, info = check_already_initialized(dsn)
    if ready and not force:
        print(f'[init_public_db] Database WebGIS publik sudah siap ({info}). Melewati restore.')
        return {'action': 'already_ready', **info}

    # Audit TOC dump publik sebelum restore: pastikan ZERO tabel privat
    toc = subprocess.check_output([pg_restore, '--list', str(PUBLIC_DUMP)], text=True, encoding='utf-8', errors='replace')
    for forb in FORBIDDEN_PRIVATE_TABLES:
        if forb in toc:
            raise RuntimeError(f'DIBATALKAN: Dump publik mengandung tabel privat {forb}!')

    with psycopg.connect(dsn, autocommit=True, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute('CREATE EXTENSION IF NOT EXISTS postgis')
            if force:
                cur.execute('DROP SCHEMA IF EXISTS gis CASCADE')
            cur.execute('CREATE SCHEMA IF NOT EXISTS gis')

    cmd = [
        pg_restore,
        '--no-owner',
        '--no-acl',
        '--single-transaction',
        '--exit-on-error',
        '-d', dsn,
        str(PUBLIC_DUMP),
    ]
    print(f'[init_public_db] Memulihkan {PUBLIC_DUMP.name} ke DATABASE_URL...')
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f'pg_restore gagal (rc={res.returncode}): {res.stderr[:500]}')

    ready2, info2 = check_already_initialized(dsn)
    if not ready2 or info2.get('private_table_leaks'):
        raise RuntimeError(f'Verifikasi pasca-restore gagal: {info2}')
    print(f'[init_public_db] Restore publik sukses & terverifikasi: {info2}')
    return {'action': 'restored', **info2}


def main() -> None:
    ap = argparse.ArgumentParser(description='Inisialisasi idempotent Database WebGIS Publik untuk Railway/Docker')
    ap.add_argument('--force', action='store_true', help='Drop schema gis lalu restore ulang webgis_public_latest.dump')
    args = ap.parse_args()

    dsn = os.environ.get('DATABASE_URL', '').strip()
    if not dsn:
        sys.exit('[ERROR] Variabel DATABASE_URL wajib diset untuk inisialisasi database publik.')
    try:
        init_public_db(dsn, force=args.force)
    except Exception as exc:
        sys.exit(f'[ERROR] init_railway_public_db gagal: {exc}')


if __name__ == '__main__':
    main()
