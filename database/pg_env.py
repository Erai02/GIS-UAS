"""Resolver portabel untuk biner PostgreSQL/PostGIS dan instalasi QGIS pada Windows.

Urutan resolusi PostgreSQL (tanpa bergantung mutlak pada data/local-pg/pgsql/bin):
  1. Argumen eksplisit (--pg-bin)
  2. Variabel lingkungan / .env PG_BIN
  3. PATH sistem (psql / pg_dump / pg_restore)
  4. Instalasi standar Windows: C:\\Program Files\\PostgreSQL\\<versi>\\bin (versi terbaru dahulu)
  5. Fallback klaster lokal proyek (data/local-pg/pgsql/bin) apabila tersedia

Urutan resolusi QGIS:
  1. Variabel lingkungan QGIS_PYTHON_BAT atau QGIS_PREFIX_PATH
  2. PATH sistem (python-qgis-ltr.bat / python-qgis.bat)
  3. C:\\Program Files\\QGIS *\\bin\\ (versi terbaru dahulu)
  4. C:\\OSGeo4W64\\bin\\ atau C:\\OSGeo4W\\bin\\
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def load_project_env(root: Path | None = None) -> dict[str, str]:
    base = root or ROOT
    env_file = base / '.env'
    data: dict[str, str] = {}
    if env_file.is_file():
        raw = dotenv_values(env_file, interpolate=False, encoding='utf-8-sig')
        data.update({k: v for k, v in raw.items() if v is not None})
    # Allow explicit OS environment overrides for portable / clean-room runs
    for key in ('PGHOST', 'PGPORT', 'PGDATABASE', 'PGUSER', 'PGPASSWORD', 'PG_BIN', 'QGIS_PYTHON_BAT', 'QGIS_PREFIX_PATH'):
        if os.environ.get(key):
            data[key] = os.environ[key]
    return data


def _version_sort_key(path: Path) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r'\d+', path.name)]
    return tuple(nums) if nums else (0,)


def _has_pg_tools(bindir: Path, tool: str = 'psql') -> bool:
    return (bindir / f'{tool}.exe').is_file() or (bindir / tool).is_file()


def resolve_pg_bin(explicit: str | Path | None = None, *, root: Path | None = None, tool: str = 'psql') -> Path | None:
    """Temukan direktori bin PostgreSQL secara dinamis di komputer lokal maupun proyek."""
    base = root or ROOT
    candidates: list[Path] = []

    if explicit:
        candidates.append(Path(explicit))

    env = load_project_env(base)
    if env.get('PG_BIN'):
        candidates.append(Path(env['PG_BIN']))

    which_exe = shutil.which(tool)
    if which_exe:
        candidates.append(Path(which_exe).resolve().parent)

    for pf_var in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
        pf = os.environ.get(pf_var)
        if not pf:
            continue
        pg_root = Path(pf) / 'PostgreSQL'
        if pg_root.is_dir():
            for ver_dir in sorted(pg_root.iterdir(), key=_version_sort_key, reverse=True):
                if ver_dir.is_dir():
                    candidates.append(ver_dir / 'bin')

    candidates.append(base / 'data' / 'local-pg' / 'pgsql' / 'bin')

    seen: set[str] = set()
    for c in candidates:
        try:
            key = str(c.resolve()).lower()
        except OSError:
            key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        if c.is_dir() and _has_pg_tools(c, tool):
            return c.resolve()
    return None


def find_pg_tool(tool: str, explicit: str | Path | None = None, *, root: Path | None = None) -> Path:
    bindir = resolve_pg_bin(explicit, root=root, tool=tool)
    if bindir is None:
        raise FileNotFoundError(
            f'Utilitas PostgreSQL "{tool}" tidak ditemukan. '
            'Instal PostgreSQL + PostGIS, tambahkan ke PATH, atau set variabel PG_BIN pada .env.'
        )
    for name in (f'{tool}.exe', tool):
        p = bindir / name
        if p.is_file():
            return p
    raise FileNotFoundError(f'{tool} tidak ditemukan di {bindir}')


def find_qgis_python(*, root: Path | None = None) -> Path | None:
    """Temukan launcher python-qgis-ltr.bat atau python-qgis.bat secara dinamis."""
    env = load_project_env(root)
    if env.get('QGIS_PYTHON_BAT'):
        p = Path(env['QGIS_PYTHON_BAT'])
        if p.is_file():
            return p.resolve()

    if env.get('QGIS_PREFIX_PATH'):
        pref = Path(env['QGIS_PREFIX_PATH'])
        for candidate in (pref.parent.parent / 'bin' / 'python-qgis-ltr.bat', pref.parent.parent / 'bin' / 'python-qgis.bat'):
            if candidate.is_file():
                return candidate.resolve()

    for name in ('python-qgis-ltr.bat', 'python-qgis.bat'):
        w = shutil.which(name)
        if w:
            return Path(w).resolve()

    search_dirs: list[Path] = []
    for pf_var in ('ProgramFiles', 'ProgramW6432'):
        pf = os.environ.get(pf_var)
        if pf and Path(pf).is_dir():
            qdirs = [d for d in Path(pf).iterdir() if d.is_dir() and d.name.lower().startswith('qgis')]
            search_dirs.extend(sorted(qdirs, key=_version_sort_key, reverse=True))
    search_dirs.extend([Path(r'C:\OSGeo4W64'), Path(r'C:\OSGeo4W')])

    for base in search_dirs:
        for name in ('python-qgis-ltr.bat', 'python-qgis.bat'):
            p = base / 'bin' / name
            if p.is_file():
                return p.resolve()
    return None


def find_qgis_desktop(*, root: Path | None = None) -> Path | None:
    """Temukan qgis-ltr-bin.exe / qgis-bin.exe secara dinamis."""
    py_bat = find_qgis_python(root=root)
    if py_bat:
        for exe_name in ('qgis-ltr-bin.exe', 'qgis-bin.exe', 'qgis-ltr.bat', 'qgis.bat'):
            p = py_bat.parent / exe_name
            if p.is_file():
                return p.resolve()
    for name in ('qgis-ltr-bin.exe', 'qgis-bin.exe'):
        w = shutil.which(name)
        if w:
            return Path(w).resolve()
    return None


if __name__ == '__main__':
    import sys as _sys
    pg = resolve_pg_bin()
    qg = find_qgis_python()
    print(f'PG_BIN={pg or "NOT_FOUND"}')
    print(f'QGIS_PYTHON_BAT={qg or "NOT_FOUND"}')
    if '--check-pg' in _sys.argv and pg is None:
        _sys.exit(1)
