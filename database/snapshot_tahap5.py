"""Backup privat Tahap 5, verifikasi arsip + SHA-256, dan opsi uji pulih ke DB uji terpisah.

Mempertahankan seluruh backup Tahap 3, Tahap 4, dan pra-Tahap 5. Tidak pernah menimpa DB aktif.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from uuid import uuid4

from psycopg import sql
from local_cluster import connect
from snapshot_tahap4 import fingerprint
from tahap3 import BACKUP, HERE, audit_archive, config, digest, native
from pg_env import resolve_pg_bin

BIN = resolve_pg_bin(root=HERE.parent)


def run_backup(do_restore: bool = False) -> dict:
    cfg = config()
    runid = uuid4().hex[:16]
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    BACKUP.mkdir(exist_ok=True)
    path = BACKUP / f'tahap5_{ts}_{runid}.dump'

    with connect(cfg['PGDATABASE']) as con:
        with con.transaction():
            con.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            source = fingerprint(con)
            if source.get('tutupan_lahan', (0,))[0] < 1:
                raise RuntimeError('gis.tutupan_lahan masih kosong; jalankan integrasi Tahap 5 terlebih dahulu.')
            snap = con.execute('SELECT pg_export_snapshot()').fetchone()[0]
            with path.open('xb') as stream:
                native(
                    'pg_dump',
                    ['-w', '-Fc', '--schema=gis', '--no-owner', '--no-acl', '--snapshot', snap, cfg['PGDATABASE']],
                    cfg,
                    BIN,
                    stdout=stream,
                )

    audit_archive(path, BIN)
    sha = digest(path)
    path.with_suffix('.sha256').write_text(sha + '\n', encoding='ascii')

    log = {
        'stage': 'tahap5_backup',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'archive': path.name,
        'archive_bytes': path.stat().st_size,
        'sha256': sha,
        'tables': {k: v[0] for k, v in source.items()},
        'restore_tested': False,
        'test_db': None,
    }

    if do_restore:
        test_db = f'klojen_uji5_{runid}'
        with connect('postgres') as admin:
            admin.execute(sql.SQL('CREATE DATABASE {} OWNER klojen_app TEMPLATE template0').format(sql.Identifier(test_db)))
            admin.execute(sql.SQL('REVOKE CONNECT ON DATABASE {} FROM PUBLIC').format(sql.Identifier(test_db)))
        try:
            with connect(test_db) as c:
                c.execute('CREATE EXTENSION postgis')
            native(
                'pg_restore',
                ['-w', '--single-transaction', '--exit-on-error', '--no-owner', '--no-acl', '-d', test_db, path],
                dict(cfg, PGDATABASE=test_db),
                BIN,
            )
            with connect(test_db) as c:
                restored = fingerprint(c)
                if restored != source:
                    raise RuntimeError('Sidik tabel hasil restore berbeda dengan DB sumber!')
            log['restore_tested'] = True
            log['test_db'] = test_db
        finally:
            # Clean up test DB cleanly after verification so local cluster stays tidy
            with connect('postgres') as admin:
                admin.execute(sql.SQL('DROP DATABASE IF EXISTS {}').format(sql.Identifier(test_db)))

    log_path = path.with_suffix('.json')
    log_path.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Backup Tahap 5 OK: {path.name} ({path.stat().st_size:,} bytes), SHA256={sha[:16]}..., restore_tested={log['restore_tested']}")
    return log


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Backup database Tahap 5 dengan uji restore opsional')
    ap.add_argument('--restore-test', action='store_true')
    args = ap.parse_args()
    try:
        run_backup(do_restore=args.restore_test)
    except Exception as exc:
        sys.exit(f'Backup Tahap 5 gagal: {type(exc).__name__}: {exc}')
