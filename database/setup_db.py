"""Setup & Restore Database PostgreSQL/PostGIS Portabel (Tahap 16.2).

Fitur:
- Tidak bergantung mutlak pada data/local-pg/pgsql/bin/ (mendukung PATH, PG_BIN,
  C:\\Program Files\\PostgreSQL\\*\\bin, atau fallback lokal bila ada).
- Idempotent: bila database target sudah terisi lengkap (11 kelurahan + 15 kandidat),
  tidak menimpa database tanpa flag --force-recreate.
- Membuat role aplikasi lokal dengan password acak baru (tidak pernah meminta password
  database komputer Erai), mengaktifkan PostGIS, memulihkan dump (--no-owner --no-acl),
  memberikan hak akses schema gis, dan menjalankan verifikasi tabel + kueri spasial.
- Menyediakan mode --create-portable-dump untuk membuat dump lengkap terbaru dari DB aktif.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))
from pg_env import find_pg_tool, load_project_env, resolve_pg_bin  # noqa: E402

BACKUP_DIR = ROOT / 'database' / 'backup'
PORTABLE_DUMP_NAME = 'uas_gis_klojen_full_portable.dump'

REQUIRED_TABLES = {
    'batas_kecamatan': 1,
    'batas_kelurahan': 11,
    'jaringan_jalan': 3163,
    'persimpangan_jalan': 2246,
    'poi': 1788,
    'kepadatan_penduduk': 11,
    'tutupan_lahan': 1,
    'wp_hasil_ahp': 1,
    'wp_hasil_entropy': 1,
    'wp_zona_kesesuaian': 1,
    'wp_kelurahan_ringkasan': 11,
    'wp_kandidat_15_lokasi': 15,
    'wp_sensitivitas': 10,
    'wp_sensitivitas_zona': 1,
    'moran_global': 1,
    'lisa_zona': 1,
    'pca_kelurahan': 11,
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def ensure_env_file(
    *,
    root: Path = ROOT,
    host: str = '127.0.0.1',
    port: int = 5432,
    dbname: str = 'uas_gis_klojen',
    user: str = 'klojen_app',
    password: str | None = None,
    pg_bin: Path | None = None,
) -> dict[str, str]:
    """Pastikan .env lokal tersedia dan memiliki PGPASSWORD tanpa menimpa konfigurasi valid."""
    env_path = root / '.env'
    existing = load_project_env(root)
    if env_path.is_file() and existing.get('PGPASSWORD'):
        return existing

    pw = password or secrets.token_urlsafe(18).replace('-', 'A').replace('_', 'b')
    lines = [
        '# Konfigurasi lokal otomatis (JANGAN COMMIT KE GITHUB)',
        f'PGHOST={existing.get("PGHOST") or host}',
        f'PGPORT={existing.get("PGPORT") or port}',
        f'PGDATABASE={existing.get("PGDATABASE") or dbname}',
        f'PGUSER={existing.get("PGUSER") or user}',
        f'PGPASSWORD={pw}',
        f'PORT={existing.get("PORT") or "3000"}',
        f'WEBGIS_PORT={existing.get("WEBGIS_PORT") or "3000"}',
        f'ANALYSIS_CRS={existing.get("ANALYSIS_CRS") or "EPSG:32749"}',
    ]
    if pg_bin and pg_bin.is_dir():
        lines.append(f'PG_BIN={pg_bin}')
    env_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return load_project_env(root)


def ensure_members_config(root: Path = ROOT) -> Path:
    """Salin docs/members_config.example.json ke individual/members_config.json jika belum ada."""
    target = root / 'individual' / 'members_config.json'
    example = root / 'docs' / 'members_config.example.json'
    if not target.is_file() and example.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(example.read_text(encoding='utf-8'), encoding='utf-8')
    return target


def locate_best_dump(root: Path = ROOT, explicit_dump: str | None = None) -> Path:
    if explicit_dump:
        p = Path(explicit_dump)
        if not p.is_absolute():
            p = root / p
        if not p.is_file():
            raise FileNotFoundError(f'File dump tidak ditemukan: {p}')
        return p
    bdir = root / 'database' / 'backup'
    preferred = bdir / PORTABLE_DUMP_NAME
    if preferred.is_file():
        return preferred
    # Fallback ke arsip penuh terbaru (bukan webgis_public)
    dumps = sorted(
        [f for f in bdir.glob('*.dump') if not f.name.startswith('webgis_public_')],
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    if not dumps:
        raise FileNotFoundError(f'Tidak ada file .dump database di {bdir}')
    return dumps[0]


def verify_database_content(host: str, port: int, dbname: str, user: str, password: str) -> dict[str, Any]:
    """Verifikasi schema gis, 11 kelurahan, tabel hasil penelitian, dan kueri spasial PostGIS."""
    kwargs: dict[str, Any] = dict(host=host, port=port, dbname=dbname, user=user, password=password, connect_timeout=5)
    if host in ('127.0.0.1', '::1'):
        kwargs['hostaddr'] = host
    with psycopg.connect(**kwargs) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT version(), public.PostGIS_Version()')
            pg_ver, postgis_ver = cur.fetchone()
            cur.execute("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'gis')")
            has_gis = bool(cur.fetchone()[0])
            if not has_gis:
                raise RuntimeError('Schema gis belum tersedia pada database.')

            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'gis' ORDER BY tablename")
            existing_tables = {r[0] for r in cur.fetchall()}
            counts: dict[str, int] = {}
            missing_or_short: list[str] = []
            for tbl, min_rows in REQUIRED_TABLES.items():
                if tbl not in existing_tables:
                    missing_or_short.append(f'{tbl} (tidak ada)')
                    continue
                cur.execute(sql.SQL('SELECT count(*)::int FROM gis.{}').format(sql.Identifier(tbl)))
                cnt = int(cur.fetchone()[0])
                counts[tbl] = cnt
                if cnt < min_rows:
                    missing_or_short.append(f'{tbl} ({cnt} < {min_rows})')

            # Jalankan kueri spasial nyata (ST_Area, ST_DWithin, ST_Transform)
            cur.execute("""
                SELECT count(*)::int AS kel_valid,
                       ROUND((SUM(public.ST_Area(geom)) / 10000.0)::numeric, 2)::float AS luas_ha
                FROM gis.batas_kelurahan
                WHERE public.ST_IsValid(geom) AND public.ST_SRID(geom) = 32749
            """)
            kel_valid, luas_ha = cur.fetchone()

            cur.execute("""
                SELECT count(*)::int
                FROM gis.wp_kandidat_15_lokasi k
                JOIN gis.batas_kecamatan b ON public.ST_Within(k.geom, b.geom)
            """)
            knd_in_klojen = int(cur.fetchone()[0])

            if missing_or_short:
                raise RuntimeError('Tabel penelitian belum lengkap: ' + ', '.join(missing_or_short))
            if kel_valid != 11 or knd_in_klojen != 15:
                raise RuntimeError(f'Verifikasi spasial gagal: kel_valid={kel_valid}, knd_in_klojen={knd_in_klojen}')

            return {
                'ok': True,
                'database': dbname,
                'user': user,
                'postgres_version': pg_ver.split(',')[0],
                'postgis_version': postgis_ver,
                'gis_tables_total': len(existing_tables),
                'kelurahan_valid_epsg32749': kel_valid,
                'luas_klojen_vektor_ha': luas_ha,
                'kandidat_dalam_klojen': knd_in_klojen,
                'required_table_counts': counts,
            }


def create_portable_dump(pg_bin: str | None = None) -> dict[str, Any]:
    """Ekspor dump lengkap skema gis terbaru (tanpa owner/ACL) untuk paket portabel kolaborator."""
    env = load_project_env(ROOT)
    pg_dump = find_pg_tool('pg_dump', explicit=pg_bin, root=ROOT)
    pg_restore = find_pg_tool('pg_restore', explicit=pg_bin, root=ROOT)

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    out_path = BACKUP_DIR / PORTABLE_DUMP_NAME
    tmp_path = BACKUP_DIR / f'.{PORTABLE_DUMP_NAME}.tmp'

    proc_env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PG')}
    proc_env.update({
        'PGHOST': env.get('PGHOST', '127.0.0.1'),
        'PGPORT': env.get('PGPORT', '5432'),
        'PGUSER': env.get('PGUSER', 'klojen_app'),
        'PGPASSWORD': env.get('PGPASSWORD', ''),
        'PGCLIENTENCODING': 'UTF8',
        'PGCONNECT_TIMEOUT': '10',
    })

    cmd = [
        str(pg_dump), '-w', '-Fc', '--schema=gis', '--no-owner', '--no-acl',
        '--exclude-table-data=gis.masukan_masyarakat',
        env.get('PGDATABASE', 'uas_gis_klojen'),
    ]
    with tmp_path.open('wb') as stream:
        res = subprocess.run(cmd, env=proc_env, stdout=stream, stderr=subprocess.PIPE)
    if res.returncode != 0:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f'pg_dump gagal: {res.stderr.decode("utf-8", errors="replace")[:400]}')

    # Audit TOC dump
    toc = subprocess.check_output([str(pg_restore), '--list', str(tmp_path)], text=True, encoding='utf-8', errors='replace')
    for req in ('batas_kecamatan', 'batas_kelurahan', 'wp_kandidat_15_lokasi', 'wp_sensitivitas_zona', 'lisa_zona', 'pca_kelurahan'):
        if req not in toc:
            tmp_path.unlink(missing_ok=True)
            raise RuntimeError(f'Tabel wajib {req} tidak ditemukan dalam dump portabel!')

    os.replace(tmp_path, out_path)
    sha = sha256_file(out_path)
    out_path.with_suffix('.sha256').write_text(sha + '\n', encoding='ascii')

    verify = verify_database_content(
        env.get('PGHOST', '127.0.0.1'),
        int(env.get('PGPORT', '5432')),
        env.get('PGDATABASE', 'uas_gis_klojen'),
        env.get('PGUSER', 'klojen_app'),
        env.get('PGPASSWORD', ''),
    )
    meta = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'archive': out_path.name,
        'archive_bytes': out_path.stat().st_size,
        'sha256': sha,
        'schema': 'gis',
        'no_owner_no_acl': True,
        'masukan_masyarakat_schema_only': True,
        'verified_source': verify,
    }
    out_path.with_suffix('.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'[OK] Dump portabel dibuat: {out_path.relative_to(ROOT)} ({out_path.stat().st_size:,} B) SHA256={sha[:16]}...')
    return meta


def _connect_admin(host: str, port: int, admin_user: str, admin_password: str | None) -> psycopg.Connection:
    pw = admin_password
    if pw is None:
        pw = os.environ.get('PGADMIN_PASSWORD') or ''
    if not pw:
        local_pw = ROOT / 'data' / 'local-pg' / 'admin.pw'
        if local_pw.is_file():
            pw = local_pw.read_text(encoding='ascii').strip()
    kwargs: dict[str, Any] = dict(host=host, port=port, dbname='postgres', user=admin_user, autocommit=True, connect_timeout=5)
    if pw:
        kwargs['password'] = pw
    if host in ('127.0.0.1', '::1'):
        kwargs['hostaddr'] = host
    return psycopg.connect(**kwargs)


def setup_database(
    *,
    root: Path = ROOT,
    admin_user: str = 'postgres',
    admin_password: str | None = None,
    pg_bin: str | None = None,
    dump_path: str | None = None,
    force_recreate: bool = False,
    non_interactive: bool = False,
) -> dict[str, Any]:
    """Setup database lokal secara idempotent dan pulihkan dari dump portabel."""
    bindir = resolve_pg_bin(pg_bin, root=root)
    if bindir is None:
        raise RuntimeError(
            'PostgreSQL tidak ditemukan di PATH, PG_BIN, maupun C:\\Program Files\\PostgreSQL. '
            'Instal PostgreSQL 16/17 + PostGIS terlebih dahulu.'
        )

    env = ensure_env_file(root=root, pg_bin=bindir)
    ensure_members_config(root=root)

    host = env.get('PGHOST', '127.0.0.1').strip()
    port = int(env.get('PGPORT', '5432'))
    dbname = env.get('PGDATABASE', 'uas_gis_klojen').strip()
    app_user = env.get('PGUSER', 'klojen_app').strip()
    app_pw = env.get('PGPASSWORD', '')

    for ident_lbl, ident_val in (('PGDATABASE', dbname), ('PGUSER', app_user)):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', ident_val):
            raise ValueError(f'Identifier {ident_lbl} tidak valid: {ident_val!r}')

    # 1. Cek idempotent: jika DB target sudah aktif & lengkap, jangan timpa tanpa --force-recreate
    if not force_recreate:
        try:
            ver = verify_database_content(host, port, dbname, app_user, app_pw)
            print(f'[OK] Database "{dbname}" sudah siap & terverifikasi ({ver["gis_tables_total"]} tabel gis, 11 kelurahan, 15 kandidat). Melewati restore.')
            return {'action': 'already_ready', 'pg_bin': str(bindir), 'verification': ver}
        except Exception:
            pass  # Belum ada / belum lengkap -> lanjut inisialisasi

    # 2. Koneksi admin PostgreSQL (minta password interaktif jika perlu)
    try:
        admin_conn = _connect_admin(host, port, admin_user, admin_password)
    except psycopg.OperationalError:
        if non_interactive:
            raise RuntimeError(
                f'Gagal terhubung sebagai admin "{admin_user}" di {host}:{port}. '
                'Set PGADMIN_PASSWORD atau jalankan SETUP_PROJECT.bat secara interaktif.'
            ) from None
        entered = getpass.getpass(f'Masukkan password superuser PostgreSQL ({admin_user}@{host}:{port}): ')
        admin_conn = _connect_admin(host, port, admin_user, entered)
        admin_password = entered

    dump = locate_best_dump(root=root, explicit_dump=dump_path)
    sha_file = dump.with_suffix('.sha256')
    if sha_file.is_file():
        expected = sha_file.read_text(encoding='ascii').strip()
        actual = sha256_file(dump)
        if expected != actual:
            admin_conn.close()
            raise RuntimeError(f'SHA-256 dump tidak cocok untuk {dump.name}! Dibatalkan demi keamanan.')

    with admin_conn:
        with admin_conn.cursor() as cur:
            # Buat/perbarui role aplikasi lokal dengan password dari .env lokal
            cur.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (app_user,))
            if not cur.fetchone():
                cur.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(app_user), sql.Literal(app_pw)))
                print(f'[DB] Role aplikasi lokal "{app_user}" dibuat.')
            else:
                cur.execute(sql.SQL('ALTER ROLE {} WITH LOGIN PASSWORD {}').format(sql.Identifier(app_user), sql.Literal(app_pw)))
                print(f'[DB] Password role lokal "{app_user}" disinkronkan dengan .env lokal.')

            cur.execute('SELECT 1 FROM pg_database WHERE datname = %s', (dbname,))
            db_exists = bool(cur.fetchone())
            if db_exists and force_recreate:
                cur.execute(
                    'SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()',
                    (dbname,),
                )
                cur.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(dbname)))
                db_exists = False
                print(f'[DB] Database lama "{dbname}" dihapus karena --force-recreate.')

            if not db_exists:
                cur.execute(sql.SQL('CREATE DATABASE {} OWNER {} TEMPLATE template0').format(sql.Identifier(dbname), sql.Identifier(app_user)))
                print(f'[DB] Database "{dbname}" dibuat (owner={app_user}).')

    # 3. Aktifkan PostGIS & pastikan kepemilikan schema
    adm_pw_resolved = admin_password or os.environ.get('PGADMIN_PASSWORD') or (
        (ROOT / 'data' / 'local-pg' / 'admin.pw').read_text(encoding='ascii').strip()
        if (ROOT / 'data' / 'local-pg' / 'admin.pw').is_file() else ''
    )
    adm_kwargs: dict[str, Any] = dict(host=host, port=port, dbname=dbname, user=admin_user, autocommit=True, connect_timeout=5)
    if adm_pw_resolved:
        adm_kwargs['password'] = adm_pw_resolved
    if host in ('127.0.0.1', '::1'):
        adm_kwargs['hostaddr'] = host

    with psycopg.connect(**adm_kwargs) as db_adm:
        with db_adm.cursor() as cur:
            cur.execute('CREATE EXTENSION IF NOT EXISTS postgis')
            cur.execute(sql.SQL('GRANT ALL PRIVILEGES ON DATABASE {} TO {}').format(sql.Identifier(dbname), sql.Identifier(app_user)))
            cur.execute(sql.SQL('GRANT USAGE, CREATE ON SCHEMA public TO {}').format(sql.Identifier(app_user)))
            cur.execute('SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = %s)', ('gis',))
            if cur.fetchone()[0]:
                cur.execute('DROP SCHEMA gis CASCADE')

    # 4. Restore dump menggunakan pg_restore (--no-owner --no-acl) sebagai app_user
    pg_restore = find_pg_tool('pg_restore', explicit=bindir, root=root)
    proc_env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PG')}
    proc_env.update({
        'PGHOST': host,
        'PGPORT': str(port),
        'PGUSER': app_user,
        'PGPASSWORD': app_pw,
        'PGCLIENTENCODING': 'UTF8',
        'PGCONNECT_TIMEOUT': '10',
    })
    print(f'[DB] Memulihkan {dump.name} ke database "{dbname}" (--no-owner --no-acl)...')
    res = subprocess.run(
        [str(pg_restore), '-w', '--single-transaction', '--exit-on-error', '--no-owner', '--no-acl', '-d', dbname, str(dump)],
        env=proc_env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f'pg_restore gagal (rc={res.returncode}): {res.stderr[:500]}')

    # 5. Pastikan seluruh hak akses schema gis dimiliki app_user
    with psycopg.connect(**adm_kwargs) as db_adm:
        with db_adm.cursor() as cur:
            cur.execute(sql.SQL('ALTER SCHEMA gis OWNER TO {}').format(sql.Identifier(app_user)))
            cur.execute(sql.SQL('GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA gis TO {}').format(sql.Identifier(app_user)))
            cur.execute(sql.SQL('GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA gis TO {}').format(sql.Identifier(app_user)))

    # 6. Verifikasi akhir
    ver = verify_database_content(host, port, dbname, app_user, app_pw)
    print(f'[OK] Database "{dbname}" berhasil dipulihkan & diverifikasi ({ver["gis_tables_total"]} tabel gis, PostGIS {ver["postgis_version"]}).')
    return {'action': 'restored', 'dump': dump.name, 'pg_bin': str(bindir), 'verification': ver}


def main() -> None:
    ap = argparse.ArgumentParser(description='Setup & Restore Database PostgreSQL/PostGIS Portabel (Tahap 16.2)')
    ap.add_argument('--verify-only', action='store_true', help='Hanya verifikasi koneksi, schema gis, dan kueri spasial')
    ap.add_argument('--create-portable-dump', action='store_true', help='Buat dump portabel terbaru dari DB aktif')
    ap.add_argument('--admin-user', default=os.environ.get('PGADMIN_USER', 'postgres'))
    ap.add_argument('--admin-password', default=None)
    ap.add_argument('--pg-bin', default=None)
    ap.add_argument('--dump', default=None)
    ap.add_argument('--force-recreate', action='store_true', help='Hapus dan buat ulang DB target (HATI-HATI)')
    ap.add_argument('--non-interactive', action='store_true')
    args = ap.parse_args()

    try:
        if args.create_portable_dump:
            create_portable_dump(pg_bin=args.pg_bin)
            return
        if args.verify_only:
            env = load_project_env(ROOT)
            ver = verify_database_content(
                env.get('PGHOST', '127.0.0.1'),
                int(env.get('PGPORT', '5432')),
                env.get('PGDATABASE', 'uas_gis_klojen'),
                env.get('PGUSER', 'klojen_app'),
                env.get('PGPASSWORD', ''),
            )
            print(json.dumps(ver, indent=2, ensure_ascii=False))
            return
        res = setup_database(
            root=ROOT,
            admin_user=args.admin_user,
            admin_password=args.admin_password,
            pg_bin=args.pg_bin,
            dump_path=args.dump,
            force_recreate=args.force_recreate,
            non_interactive=args.non_interactive,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
    except Exception as exc:
        sys.exit(f'[ERROR] setup_db gagal: {exc}')


if __name__ == '__main__':
    main()
