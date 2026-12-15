"""Ekspor Paket Database Publik WebGIS (HANYA layer publik & hasil analisis — ZERO data privat/PII).

Menghasilkan arsip dump khusus deployment publik (`database/backup/webgis_public_<ts>.dump` + `.sha256` + `.json`)
yang mengecualikan seluruh tabel survei individu (`survei_staging`, `titik_survei`, `survei_validasi_t41`,
`survei_analisis`, `survei_kandidat_wp_t41`, `survei_kandidat_uji_citra_t41`).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))

from tahap3 import BACKUP, HERE, audit_archive, config, digest, native  # noqa: E402

BIN = HERE.parent / 'data/local-pg/pgsql/bin'

PUBLIC_TABLES = [
    'gis.metadata_dataset',
    'gis.batas_kecamatan',
    'gis.batas_kelurahan',
    'gis.jaringan_jalan',
    'gis.persimpangan_jalan',
    'gis.poi',
    'gis.kepadatan_penduduk',
    'gis.tutupan_lahan',
    'gis.wp_hasil_ahp',
    'gis.wp_hasil_entropy',
    'gis.wp_zona_kesesuaian',
    'gis.wp_kelurahan_ringkasan',
    'gis.wp_kandidat_15_lokasi',
    'gis.wp_sensitivitas',
    'gis.wp_sensitivitas_zona',
    'gis.wp_metadata',
    'gis.moran_global',
    'gis.lisa_zona',
    'gis.lisa_kelurahan_ringkasan',
    'gis.pca_kelurahan',
    'gis.pca_metadata',
    'gis.masukan_masyarakat',
    'gis.validasi_narasumber_15_lokasi',
    'gis.validasi_narasumber_ringkasan',
    'gis.webgis_stats_publik',
]


def export_public_webgis_dump() -> dict:
    cfg = config()
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    runid = uuid4().hex[:12]
    BACKUP.mkdir(exist_ok=True)
    path = BACKUP / f'webgis_public_{ts}_{runid}.dump'

    args = ['-w', '-Fc', '--no-owner', '--no-acl']
    for tbl in PUBLIC_TABLES:
        args.extend(['-t', tbl])
    args.append(cfg['PGDATABASE'])

    with path.open('xb') as stream:
        native('pg_dump', args, cfg, BIN, stdout=stream)

    # Audit archive with pg_restore --list: confirm all public tables exist & ZERO private survey tables leaked
    toc = subprocess.check_output([str(BIN / 'pg_restore.exe'), '--list', str(path)], text=True, encoding='utf-8', errors='replace')
    for forbidden in ('survei_staging', 'titik_survei', 'survei_validasi_t41', 'survei_analisis', 'survei_kandidat_wp_t41', 'survei_kandidat_uji_citra_t41'):
        if forbidden in toc:
            path.unlink(missing_ok=True)
            raise RuntimeError(f'Kebocoran tabel privat dalam arsip publik: {forbidden}')
    for required in ('batas_kecamatan', 'wp_zona_kesesuaian', 'wp_sensitivitas_zona', 'wp_kandidat_15_lokasi', 'lisa_zona', 'pca_kelurahan', 'masukan_masyarakat', 'webgis_stats_publik'):
        if required not in toc:
            path.unlink(missing_ok=True)
            raise RuntimeError(f'Tabel publik wajib hilang dalam arsip: {required}')
    sha = digest(path)
    path.with_suffix('.sha256').write_text(sha + '\n', encoding='ascii')

    manifest = {
        'stage': 'tahap11_1_webgis_public_export',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'archive': path.name,
        'archive_bytes': path.stat().st_size,
        'sha256': sha,
        'included_tables': PUBLIC_TABLES,
        'excluded_private_tables': [
            'gis.survei_staging',
            'gis.titik_survei',
            'gis.survei_validasi_t41',
            'gis.survei_analisis',
            'gis.survei_kandidat_wp_t41',
            'gis.survei_kandidat_uji_citra_t41',
        ],
        'privacy_guarantee': 'Tidak memuat NIM, foto, UUID kiriman survei, koordinat individu, GPS track, atau kredensial.',
    }
    path.with_suffix('.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Public WebGIS DB export OK: {path.name} ({path.stat().st_size:,} bytes), tables={len(PUBLIC_TABLES)}, SHA256={sha[:16]}...')
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Ekspor dump PostGIS publik-only untuk deployment WebGIS')
    ap.parse_args()
    export_public_webgis_dump()
