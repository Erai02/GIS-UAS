"""Ekspor Paket Database Publik WebGIS (ALLOWLIST tabel & kolom publik — ZERO data privat/PII).

Menghasilkan arsip dump khusus deployment publik (`database/backup/webgis_public_<ts>.dump` + `.sha256` + `.json`)
yang:
1. Menggunakan ALLOWLIST ketat tabel spasial publik & hasil analisis agregat.
2. Mengekspor `gis.masukan_masyarakat` HANYA SKEMA KOSONG (`--exclude-table-data`) sehingga riwayat
   masukan/nama pelapor/deskripsi privat TIDAK pernah bocor ke database publik.
3. Mengecualikan seluruh tabel survei individu (`survei_*`, `titik_survei`), seluruh jawaban mentah
   narasumber (`validasi_narasumber_15_lokasi`, `validasi_narasumber_audit`), dan tabel catatan bebas
   (`validasi_narasumber_ringkasan`), serta hanya menyertakan agregat teranonimkan `gis.validasi_narasumber_publik`.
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

from tahap3 import BACKUP, HERE, config, digest, native  # noqa: E402
from import_public import connect  # noqa: E402
from pg_env import find_pg_tool, resolve_pg_bin  # noqa: E402

BIN = resolve_pg_bin(root=ROOT)

# Allowlist ketat: data spasial publik + hasil model + agregat teranonimkan
PUBLIC_DATA_TABLES = [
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
    'gis.validasi_narasumber_publik',
    'gis.webgis_stats_publik',
]

# Tabel struktur kosong yang diperlukan fitur masukan masyarakat di produksi (ZERO baris diekspor)
PUBLIC_SCHEMA_ONLY_TABLES = [
    'gis.masukan_masyarakat',
]

PUBLIC_TABLES = PUBLIC_DATA_TABLES + PUBLIC_SCHEMA_ONLY_TABLES

FORBIDDEN_PRIVATE_TABLES = [
    'survei_staging',
    'titik_survei',
    'survei_validasi_t41',
    'survei_analisis',
    'survei_kandidat_wp_t41',
    'survei_kandidat_uji_citra_t41',
    'validasi_narasumber_15_lokasi',
    'validasi_narasumber_audit',
    'validasi_narasumber_ringkasan',
]


def _ensure_public_tables_ready() -> None:
    sql_t12 = (ROOT / 'database/tahap12_validasi.sql').read_text(encoding='utf-8')
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_t12)
        conn.commit()


def export_public_webgis_dump() -> dict:
    _ensure_public_tables_ready()
    cfg = config()
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    runid = uuid4().hex[:12]
    BACKUP.mkdir(exist_ok=True)
    path = BACKUP / f'webgis_public_{ts}_{runid}.dump'

    args = ['-w', '-Fc', '--no-owner', '--no-acl']
    for tbl in PUBLIC_TABLES:
        args.extend(['-t', tbl])
    for tbl in PUBLIC_SCHEMA_ONLY_TABLES:
        args.extend(['--exclude-table-data', tbl])
    args.append(cfg['PGDATABASE'])

    with path.open('xb') as stream:
        native('pg_dump', args, cfg, BIN, stdout=stream)

    # Audit archive with pg_restore --list:
    # 1. Confirm ZERO forbidden private tables
    # 2. Confirm ZERO TABLE DATA entry for schema-only tables (masukan_masyarakat)
    # 3. Confirm all required public tables exist
    pg_restore_exe = find_pg_tool('pg_restore', explicit=BIN, root=ROOT)
    toc = subprocess.check_output(
        [str(pg_restore_exe), '--list', str(path)],
        text=True, encoding='utf-8', errors='replace',
    )
    for forbidden in FORBIDDEN_PRIVATE_TABLES:
        if forbidden in toc:
            path.unlink(missing_ok=True)
            raise RuntimeError(f'Kebocoran tabel privat dalam arsip publik: {forbidden}')
    for line in toc.splitlines():
        if 'TABLE DATA' in line and 'masukan_masyarakat' in line:
            path.unlink(missing_ok=True)
            raise RuntimeError('Kebocoran data masukan_masyarakat pada dump publik (harus schema-only kosong)!')
    for required in (
        'batas_kecamatan', 'wp_zona_kesesuaian', 'wp_sensitivitas_zona',
        'wp_kandidat_15_lokasi', 'lisa_zona', 'pca_kelurahan',
        'masukan_masyarakat', 'validasi_narasumber_publik', 'webgis_stats_publik',
    ):
        if required not in toc:
            path.unlink(missing_ok=True)
            raise RuntimeError(f'Tabel publik wajib hilang dalam arsip: {required}')
    sha = digest(path)
    path.with_suffix('.sha256').write_text(sha + '\n', encoding='ascii')

    manifest = {
        'stage': 'tahap16_webgis_public_export_allowlist',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'archive': path.name,
        'archive_bytes': path.stat().st_size,
        'sha256': sha,
        'included_data_tables': PUBLIC_DATA_TABLES,
        'included_schema_only_empty_tables': PUBLIC_SCHEMA_ONLY_TABLES,
        'excluded_private_tables': [f'gis.{t}' for t in FORBIDDEN_PRIVATE_TABLES],
        'privacy_guarantee': (
            'Allowlist ketat: ZERO NIM, ZERO foto, ZERO UUID survei, ZERO koordinat survei individu, '
            'ZERO GPS track, ZERO riwayat/nama pelapor masukan_masyarakat (tabel kosong schema-only), '
            'ZERO identitas & catatan bebas narasumber (hanya agregat teranonimkan validasi_narasumber_publik).'
        ),
    }
    path.with_suffix('.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print(
        f'Public WebGIS DB export OK: {path.name} ({path.stat().st_size:,} bytes), '
        f'data_tables={len(PUBLIC_DATA_TABLES)}, schema_only={len(PUBLIC_SCHEMA_ONLY_TABLES)}, SHA256={sha[:16]}...'
    )
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Ekspor dump PostGIS publik-only (allowlist) untuk deployment WebGIS')
    ap.parse_args()
    export_public_webgis_dump()
