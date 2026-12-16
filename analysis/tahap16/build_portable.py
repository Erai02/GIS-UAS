"""Tahap 16.2 — Builder Full Portable Research Package (submission/UAS_GIS_Full_Portable.zip).

Menyusun arsip portabel lengkap untuk kolaborator dengan:
- Struktur direktori relatif identik workspace asli (`analysis/`, `database/`, `data/`,
  `docs/`, `evidence/`, `individual/`, `maps/`, `models/`, `reports/`, `web/`, root launchers).
- Seluruh dataset ML wajib (training_samples.csv/gpkg, dataset_split_manifest.json,
  ESA WorldCover, Sentinel-2B bands + SCL, NDVI/NDBI/NDWI, GLCM 5x5, feature stack 16 fitur,
  mask, survei KoboToolbox CSV asli + 101 foto asli, AHP, serta hasil C1-C5, WP, LISA, PCA).
- Kedua model baseline terlatih (`rf_model.joblib`, `svm_pipeline.joblib`) + metadata SHA-256.
- Dump database portabel terbaru (`uas_gis_klojen_full_portable.dump` + `.sha256` + `.json`).
- Manifest kelengkapan paket (`portable_package_manifest.json` di root & `submission/`) lengkap
  dengan path relatif, ukuran, SHA-256, jenis artefak, versi, dan status wajib/opsional.
- Penjaga keamanan ketat: MELARANG `.venv`, `node_modules`, `data/local-pg`, `data/local-installers`,
  `.env`, `.git`, `__pycache__`, `*.pw`, `models/retrained`, `landcover_experiments`, dan backup
  historis ZIP lama.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'database'))
from verify_portability import REQUIRED_DATASETS, REQUIRED_MODELS, check_datasets, check_models, check_qgz_portability  # noqa: E402

SUB_DIR = ROOT / 'submission'
OUT_ZIP = SUB_DIR / 'UAS_GIS_Full_Portable.zip'
OUT_SHA = SUB_DIR / 'UAS_GIS_Full_Portable.zip.sha256'
OUT_MF_SUB = SUB_DIR / 'UAS_GIS_Full_Portable.manifest.json'
OUT_MF_ROOT = ROOT / 'portable_package_manifest.json'

PACKAGE_VERSION = '16.2.0'

FORBIDDEN_PARTS = {
    '.venv',
    'node_modules',
    'local-pg',
    'local-installers',
    '.git',
    '__pycache__',
    '.pytest_cache',
    '.mypy_cache',
    '.staging',
    'retrained',
    'landcover_experiments',
    'demo_dosen',
}

FORBIDDEN_FILENAMES = {
    '.env',
    'admin.pw',
    '.DS_Store',
    'Thumbs.db',
}

# Direktori yang disertakan (dengan aturan pengecualian ketat)
INCLUDE_DIRS = [
    'analysis',
    'database',
    'data/raw',
    'data/processed',
    'docs',
    'evidence',
    'individual',
    'maps',
    'models',
    'reports',
    'web',
]

# Root files wajib yang disertakan
ROOT_EXPLICIT_FILES = [
    'README.md',
    'PANDUAN_MULAI_CEPAT.md',
    'requirements.txt',
    'requirements-lock.txt',
    '.env.example',
    '.gitignore',
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _classify_artifact(rel: str) -> tuple[str, bool]:
    """Klasifikasikan jenis artefak dan status wajib/opsional untuk manifest."""
    if rel.startswith('models/'):
        return ('ml_model', True)
    if rel.startswith('data/processed/training/') or rel.startswith('data/processed/feature-stack/'):
        return ('ml_dataset', True)
    if rel.startswith('data/processed/sentinel/') or rel.startswith('data/processed/indices/') or rel.startswith('data/processed/glcm/'):
        return ('remote_sensing_raster', True)
    if rel.startswith('data/raw/landcover/') or rel.startswith('data/raw/sentinel/'):
        return ('remote_sensing_raw', True)
    if rel.startswith('data/raw/survey/'):
        return ('survey_raw_private', True)
    if rel.startswith('data/processed/survey/'):
        return ('survey_processed', True)
    if rel.startswith('data/raw/'):
        return ('raw_data', True)
    if rel.startswith('data/processed/'):
        return ('processed_gis_data', True)
    if rel.startswith('database/backup/'):
        return ('database_dump', True)
    if rel.startswith('database/'):
        return ('database_code', True)
    if rel.startswith('maps/final/'):
        return ('cartography_a3', True)
    if rel.startswith('maps/'):
        return ('qgis_project', True)
    if rel.startswith('individual/'):
        return ('individual_experiment', True)
    if rel.startswith('reports/'):
        return ('scientific_report', True)
    if rel.startswith('web/'):
        return ('webgis_source', True)
    if rel.startswith('analysis/'):
        return ('analysis_code', True)
    if rel.startswith('docs/'):
        return ('documentation', False)
    if rel.startswith('evidence/'):
        return ('evidence_figure', False)
    if rel.endswith('.bat'):
        return ('launcher_bat', True)
    return ('project_root_config', True)


def _should_skip(rel_posix: str, path: Path) -> bool:
    parts = set(Path(rel_posix).parts)
    if parts & FORBIDDEN_PARTS:
        return True
    name = path.name
    if name in FORBIDDEN_FILENAMES or name.endswith('.pw') or name.startswith('.env.') and name != '.env.example':
        # Allow web/.env.production.example
        if rel_posix != 'web/.env.production.example':
            return True
    if name.startswith('.') and name not in {'.env.example', '.gitignore'}:
        return True
    if path.suffix.lower() in {'.pyc', '.pyo', '.tmp', '.bak'}:
        return True
    # Di database/backup/: hanya sertakan dump portabel utama (+ sha256/json) & 1 dump publik terbaru,
    # bukan arsip backup historis besar (pre_tahap16_1_artifacts_*, submission_prev_*, pre_tahap16_2_backup, dll.)
    if rel_posix.startswith('database/backup/'):
        allowed_prefixes = ('database/backup/uas_gis_klojen_full_portable.',)
        if any(rel_posix.startswith(ap) for ap in allowed_prefixes):
            return False
        # Sertakan juga 1 webgis_public dump terbaru untuk referensi deployment
        return True
    return False


def collect_portable_files() -> list[Path]:
    files: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        if not p.is_file():
            return
        rel = p.relative_to(ROOT).as_posix()
        if rel in seen:
            return
        if _should_skip(rel, p):
            return
        seen.add(rel)
        files.append(p)

    # 1. Root files & all root *.bat launchers
    for rel in ROOT_EXPLICIT_FILES:
        add(ROOT / rel)
    for bat in sorted(ROOT.glob('*.bat')):
        add(bat)

    # 2. Directories
    for drel in INCLUDE_DIRS:
        d = ROOT / drel
        if not d.is_dir():
            continue
        for p in sorted(d.rglob('*')):
            add(p)

    # 3. Also include latest webgis_public dump + sha256 + json
    pub_dumps = sorted((ROOT / 'database/backup').glob('webgis_public_*.dump'), key=lambda x: x.stat().st_mtime, reverse=True)
    if pub_dumps:
        latest_pub = pub_dumps[0]
        for suf in ('.dump', '.sha256', '.json'):
            cand = latest_pub.with_suffix(suf)
            if cand.is_file():
                rel = cand.relative_to(ROOT).as_posix()
                if rel not in seen:
                    seen.add(rel)
                    files.append(cand)

    # 4. Also include submission/CHECKLIST_UAS_FINAL.md & submission/bukti_mahasiswa/ if present
    chk = SUB_DIR / 'CHECKLIST_UAS_FINAL.md'
    if chk.is_file():
        files.append(chk)
    bm = SUB_DIR / 'bukti_mahasiswa'
    if bm.is_dir():
        for p in sorted(bm.rglob('*')):
            if p.is_file():
                files.append(p)

    return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix())


def build_portable_package() -> dict[str, Any]:
    # 0. Pre-flight verification
    ds_chk = check_datasets(ROOT)
    md_chk = check_models(ROOT)
    qg_chk = check_qgz_portability(ROOT)
    if not ds_chk['ok']:
        raise RuntimeError(f'Dataset belum lengkap: {ds_chk["missing"]}')
    if not md_chk['ok']:
        raise RuntimeError(f'Model ML tidak valid: {md_chk}')
    if not qg_chk['ok']:
        raise RuntimeError(f'Proyek QGIS belum portabel: {qg_chk["issues"]}')

    dump_p = ROOT / 'database/backup/uas_gis_klojen_full_portable.dump'
    if not dump_p.is_file():
        raise RuntimeError('Dump database portabel belum tersedia. Jalankan database/setup_db.py --create-portable-dump terlebih dahulu.')

    files = collect_portable_files()
    rel_set = {p.relative_to(ROOT).as_posix() for p in files}

    # Pastikan CSV survei KoboToolbox asli & kedua model terlatih benar-benar masuk!
    must_have = [
        'data/raw/survey/photos/survei-kobotoolbox.csv',
        'data/processed/training/training_samples.csv',
        'data/processed/training/training_samples.gpkg',
        'data/processed/training/dataset_split_manifest.json',
        'data/processed/training/esa_worldcover_2021_klojen_10m_utm49s.tif',
        'data/raw/landcover/esa-worldcover-2021/ESA_WorldCover_2021_klojen_window_4326.tif',
        'data/processed/feature-stack/feature_stack_w5_10m.tif',
        'models/random-forest/rf_model.joblib',
        'models/random-forest/rf_metadata.json',
        'models/svm/svm_pipeline.joblib',
        'models/svm/svm_metadata.json',
        'database/backup/uas_gis_klojen_full_portable.dump',
        'requirements-lock.txt',
        'SETUP_PROJECT.bat',
        'RUN_TRAINING.bat',
        'RUN_PROJECT.bat',
        'PANDUAN_MULAI_CEPAT.md',
        'docs/panduan-kolaborator.md',
        'maps/klojen-peta-final.qgz',
    ]
    missing_must = [m for m in must_have if m not in rel_set]
    if missing_must:
        raise RuntimeError(f'File wajib tidak ikut dalam daftar paket portabel: {missing_must}')

    # Guard keamanan: pastikan tidak ada file terlarang
    for rel in rel_set:
        parts = set(Path(rel).parts)
        if parts & FORBIDDEN_PARTS or Path(rel).name in FORBIDDEN_FILENAMES:
            raise RuntimeError(f'Pelanggaran keamanan paket portabel: {rel}')

    # Hitung manifest lengkap (path, ukuran, sha256, jenis artefak, versi, wajib/opsional)
    critical_set = set(REQUIRED_DATASETS) | {m[1] for m in REQUIRED_MODELS} | {m[2] for m in REQUIRED_MODELS} | {
        'database/backup/uas_gis_klojen_full_portable.dump',
        'requirements-lock.txt',
        'web/package-lock.json',
    }
    manifest_entries: list[dict[str, Any]] = []
    critical_entries: list[dict[str, Any]] = []
    total_uncompressed = 0
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        sz = p.stat().st_size
        total_uncompressed += sz
        sha = sha256_file(p)
        kind, required = _classify_artifact(rel)
        entry = {
            'path': rel,
            'size_bytes': sz,
            'sha256': sha,
            'artifact_type': kind,
            'version': PACKAGE_VERSION,
            'required': required,
        }
        manifest_entries.append(entry)
        if rel in critical_set:
            critical_entries.append(entry)

    # Manifest privat lengkap (seluruh file ZIP -> submission/ & di dalam ZIP)
    manifest_full = {
        'package_name': OUT_ZIP.name,
        'package_version': PACKAGE_VERSION,
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'distribution_scope': 'PRIVAT_ANGGOTA_KELOMPOK_BERWENANG (berisi CSV & 101 foto survei asli; JANGAN unggah ke GitHub publik)',
        'python_lock': 'requirements-lock.txt',
        'runtime_versions': md_chk['runtime_versions'],
        'total_files': len(manifest_entries) + 1,
        'total_uncompressed_bytes': total_uncompressed,
        'critical_artifacts': critical_entries,
        'files': manifest_entries,
    }
    # Manifest ringkas aman-Git di root (hanya artefak kritis untuk deteksi drift versi kode vs data/model, tanpa daftar foto UUID)
    manifest_root = {
        'package_name': OUT_ZIP.name,
        'package_version': PACKAGE_VERSION,
        'generated_utc': manifest_full['generated_utc'],
        'python_lock': 'requirements-lock.txt',
        'runtime_versions': md_chk['runtime_versions'],
        'total_files_in_portable_zip': manifest_full['total_files'],
        'critical_artifacts': [e for e in critical_entries if not e['path'].startswith('data/raw/survey/')],
    }

    SUB_DIR.mkdir(parents=True, exist_ok=True)
    mf_full_bytes = json.dumps(manifest_full, indent=2, ensure_ascii=False).encode('utf-8')
    mf_root_bytes = json.dumps(manifest_root, indent=2, ensure_ascii=False).encode('utf-8')
    OUT_MF_ROOT.write_bytes(mf_root_bytes)
    OUT_MF_SUB.write_bytes(mf_full_bytes)

    # Tulis ZIP secara atomik
    tmp_zip = SUB_DIR / '.UAS_GIS_Full_Portable.zip.tmp'
    with zipfile.ZipFile(tmp_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            zf.write(p, arcname=rel)
        zf.writestr('portable_package_manifest.json', mf_root_bytes)
        zf.writestr('submission/UAS_GIS_Full_Portable.manifest.json', mf_full_bytes)

    # Audit ZIP
    with zipfile.ZipFile(tmp_zip, 'r') as zf:
        bad = zf.testzip()
        if bad is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f'Korupsi CRC dalam ZIP pada file: {bad}')
        names = set(zf.namelist())
        for m in must_have:
            if m not in names:
                tmp_zip.unlink(missing_ok=True)
                raise RuntimeError(f'File wajib hilang setelah tulis ZIP: {m}')

    os.replace(tmp_zip, OUT_ZIP)
    zip_sha = sha256_file(OUT_ZIP)
    OUT_SHA.write_text(f'{zip_sha}  {OUT_ZIP.name}\n', encoding='ascii')

    summary = {
        'ok': True,
        'zip': OUT_ZIP.relative_to(ROOT).as_posix(),
        'zip_bytes': OUT_ZIP.stat().st_size,
        'zip_mb': round(OUT_ZIP.stat().st_size / 1048576, 2),
        'zip_sha256': zip_sha,
        'total_files': len(manifest_entries) + 1,
        'critical_artifacts_count': len(critical_entries),
        'manifest_submission': OUT_MF_SUB.relative_to(ROOT).as_posix(),
        'manifest_root': OUT_MF_ROOT.relative_to(ROOT).as_posix(),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


if __name__ == '__main__':
    build_portable_package()
