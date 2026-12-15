"""Tahap 14 — Pemisahan Bukti Survei Individu (Surveyor A–D) dari Data KoboToolbox Asli.

Mempertahankan status validasi sebenarnya (konfirmasi foto manusia 0/101, GPS track 0 file).
Tidak mengarang GPS track dan tidak mengklaim target >= 25 valid terpenuhi hanya dari jumlah kiriman mentah.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[2]
T41_DIR = ROOT / 'data/processed/survey/datasets-tahap4-1'
GPS_DIR = ROOT / 'data/raw/survey/gps-tracks'


def build_individual_survey_package(member: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    surv_code = member['surveyor_code']
    out_surv = out_dir / 'survey'
    out_surv.mkdir(parents=True, exist_ok=True)

    df_all = pd.read_csv(T41_DIR / 'dataset-A-seluruh-pengiriman.csv')
    sub = df_all[df_all['surveyor'] == surv_code].copy().reset_index(drop=True)

    # Export individual CSV (keep photo path, timestamps, GPS accuracy, validation dimensions; omit raw NIM if any)
    drop_cols = [c for c in sub.columns if 'nim' in c.lower()]
    export_df = sub.drop(columns=drop_cols, errors='ignore')
    csv_path = out_surv / f'survei_individu_{member["slug"]}.csv'
    export_df.to_csv(csv_path, index=False, encoding='utf-8-sig')

    # Export individual GeoPackage (EPSG:32749)
    gdf = gpd.GeoDataFrame(
        export_df,
        geometry=[Point(float(x), float(y)) for x, y in zip(export_df['x_utm'], export_df['y_utm'])],
        crs='EPSG:32749',
    )
    gpkg_path = out_surv / f'survei_individu_{member["slug"]}.gpkg'
    pyogrio.write_dataframe(gdf, gpkg_path, layer=f'survei_{member["slug"]}', driver='GPKG')

    # Check real GPS tracks in data/raw/survey/gps-tracks/
    gps_files = [p.name for p in GPS_DIR.glob('*') if p.is_file() and p.suffix.lower() in ('.gpx', '.kml', '.geojson', '.csv')]

    n_raw = int(len(sub))
    n_struct = int(sub['valid_struktur'].astype(str).str.lower().eq('true').sum()) if 'valid_struktur' in sub.columns else n_raw
    n_wp_inc = int(sub['layak_wp_inklusif'].astype(str).str.lower().eq('true').sum()) if 'layak_wp_inklusif' in sub.columns else 0
    n_wp_strict = int(sub['layak_wp_ketat'].astype(str).str.lower().eq('true').sum()) if 'layak_wp_ketat' in sub.columns else 0
    n_citra_t1 = int(sub['layak_uji_citra_tier1'].astype(str).str.lower().eq('true').sum()) if 'layak_uji_citra_tier1' in sub.columns else 0
    n_citra_t2 = int(sub['layak_uji_citra_tier2'].astype(str).str.lower().eq('true').sum()) if 'layak_uji_citra_tier2' in sub.columns else 0
    n_human_ok = int(sub['human_keputusan_petugas'].fillna('').str.lower().eq('terverifikasi').sum()) if 'human_keputusan_petugas' in sub.columns else 0
    n_review = int(sub['perlu_pemeriksaan_t41'].astype(str).str.lower().eq('true').sum()) if 'perlu_pemeriksaan_t41' in sub.columns else 0

    times = pd.to_datetime(sub['waktu'], errors='coerce').dropna() if 'waktu' in sub.columns else pd.Series([], dtype='datetime64[ns]')
    t_min = times.min().isoformat() if len(times) else None
    t_max = times.max().isoformat() if len(times) else None

    acc = pd.to_numeric(sub['akurasi'], errors='coerce').dropna() if 'akurasi' in sub.columns else pd.Series([], dtype=float)
    deficiencies = []
    if n_human_ok < 25:
        deficiencies.append(f'Konfirmasi manual foto kertas NIM & tanggal masih {n_human_ok}/{n_raw} (target minimal 25 terverifikasi).')
    if len(gps_files) == 0:
        deficiencies.append('File GPS track perjalanan asli (.gpx/.kml) belum tersedia di data/raw/survey/gps-tracks/.')
    if n_review > 0:
        deficiencies.append(f'Terdapat {n_review} titik dengan catatan pemeriksaan atribut/GPS/identitas pada Tahap 4.1.')
    if member.get('nim_confirmed') is None:
        deficiencies.append('NIM resmi anggota belum dikonfirmasi pada individual/members_config.json.')

    stats = {
        'nama': member['name'],
        'slug': member['slug'],
        'surveyor_code': surv_code,
        'jumlah_pengiriman_asli': n_raw,
        'jumlah_foto_cocok': n_raw,
        'lolos_struktur': n_struct,
        'kandidat_wp_inklusif_t41': n_wp_inc,
        'kandidat_wp_ketat_t41': n_wp_strict,
        'kandidat_uji_citra_tier1': n_citra_t1,
        'kandidat_uji_citra_tier2': n_citra_t2,
        'perlu_pemeriksaan_t41': n_review,
        'konfirmasi_foto_manusia': n_human_ok,
        'gps_track_asli_tersedia': len(gps_files),
        'waktu_mulai': t_min,
        'waktu_selesai': t_max,
        'akurasi_gps_median_m': round(float(acc.median()), 2) if len(acc) else None,
        'akurasi_gps_max_m': round(float(acc.max()), 2) if len(acc) else None,
        'target_25_valid_terpenuhi': bool(n_human_ok >= 25 and len(gps_files) > 0),
        'status_bukti': 'MENUNGGU_KONFIRMASI_FOTO_DAN_GPS_TRACK',
        'daftar_kekurangan': deficiencies,
        'outputs': {
            'csv': csv_path.relative_to(ROOT).as_posix(),
            'gpkg': gpkg_path.relative_to(ROOT).as_posix(),
        },
    }
    (out_surv / 'statistik_survei_individu.json').write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding='utf-8')

    # Human-readable evidence checklist
    chk_lines = [
        f'# Checklist Bukti Survei & Manual Individu — {member["name"]} (Surveyor {surv_code})',
        '',
        f'- **Jumlah pengiriman KoboToolbox asli:** {n_raw} titik (seluruhnya dalam Kecamatan Klojen, {n_raw} foto cocok UUID)',
        f'- **Lolos struktur:** {n_struct}/{n_raw} | **Kandidat WP inklusif (T4.1):** {n_wp_inc} | **Kandidat WP ketat:** {n_wp_strict}',
        f'- **Rentang waktu survei:** `{t_min}` s.d. `{t_max}`',
        f'- **Median / Maks ketidakpastian GPS:** `{stats["akurasi_gps_median_m"]} m` / `{stats["akurasi_gps_max_m"]} m`',
        f'- **Konfirmasi foto manusia:** **{n_human_ok}/{n_raw}**',
        f'- **GPS track asli:** **{len(gps_files)} file**',
        f'- **Status target ≥25 titik valid:** **BELUM TERBUKTI** (menunggu pengesahan foto & GPS track asli)',
        '',
        '## Kekurangan Bukti yang Harus Dilengkapi Mahasiswa',
    ] + [f'- [ ] {d}' for d in deficiencies] + [
        '- [ ] Tulisan tangan perhitungan WP 3 sel bertanggal & difoto (gunakan panduan pada folder ini)',
        '- [ ] Tulisan tangan perhitungan AHP 3×3 beserta CR bertanggal & difoto',
        '- [ ] Jurnal harian 3–5 baris ditulis sendiri oleh mahasiswa',
        '- [ ] Jawaban refleksi 4 pertanyaan ditulis sendiri oleh mahasiswa',
    ]
    (out_dir / 'checklist_bukti.md').write_text('\n'.join(chk_lines) + '\n', encoding='utf-8')
    return stats
