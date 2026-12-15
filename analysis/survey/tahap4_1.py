"""Tahap 4.1 — Penyempurnaan Validasi Survei Multidimensi, Tinjauan Foto, Excel, dan Garis Urutan.

Memisahkan validitas data survei menjadi 8 dimensi sesuai tujuan analisis (tidak memakai satu
status tunggal untuk membatalkan bukti kunjungan hanya karena beda kelurahan formulir atau
radius GPS menyentuh batas kelurahan internal).

Prinsip integritas:
- Tidak pernah mengubah data mentah KoboToolbox atau foto asli.
- Memisahkan secara tegas: hasil OCR, hasil interpretasi visual AI, dan konfirmasi manusia.
- Tidak mengisi status konfirmasi manusia secara otomatis.
- Garis urutan kunjungan per surveyor diberi nama eksplisit bukan GPS track asli.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID

import geopandas as gpd
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
import pyogrio
import rasterio
from shapely.geometry import LineString, Point

ROOT = Path(__file__).resolve().parents[2]
SURVEY_DIR = ROOT / 'data/processed/survey'
OUT_DATASETS = SURVEY_DIR / 'datasets-tahap4-1'
AI_TASKS_DIR = SURVEY_DIR / '.ai-audit-tasks'
GPS_TRACKS_DIR = ROOT / 'data/raw/survey/gps-tracks'
WC_PATH = ROOT / 'data/processed/training/esa_worldcover_2021_klojen_10m_utm49s.tif'

ALLOWED_DECISIONS = ('Terverifikasi', 'Perlu pemeriksaan', 'Tidak sesuai', 'Tidak dapat dipastikan')
ALLOWED_LANDCOVER = (
    'area terbangun atau permukaan kedap air',
    'vegetasi',
    'lahan terbuka',
    'tidak dapat dipastikan',
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_ai_photo_inspection() -> dict[str, dict[str, Any]]:
    """Merge per-surveyor AI visual inspection JSONs (strictly AI proposals, NOT human confirmation)."""
    merged: dict[str, dict[str, Any]] = {}
    for s in ('A', 'B', 'C', 'D'):
        p = AI_TASKS_DIR / f'result_{s}.json'
        if p.is_file():
            items = json.loads(p.read_text(encoding='utf-8'))
            for item in items:
                merged[str(UUID(item['uuid']))] = item
    # Save consolidated private JSON (gitignored)
    if merged:
        out_json = SURVEY_DIR / 'ai-photo-inspection.json'
        out_json.write_text(
            json.dumps(
                {
                    'generated_utc': datetime.now(timezone.utc).isoformat(),
                    'source': 'interpretasi_visual_ai_antigravity',
                    'warning': 'Hasil interpretasi visual AI; BUKAN konfirmasi manusia.',
                    'count': len(merged),
                    'records': list(merged.values()),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding='utf-8',
        )
    return merged


def load_existing_human_decisions() -> dict[str, dict[str, str]]:
    """Load confirmed human decisions from DB if available, else empty (never auto-fill)."""
    decisions: dict[str, dict[str, str]] = {}
    dec_json = SURVEY_DIR / 'keputusan-manusia-diterapkan.json'
    if dec_json.is_file():
        data = json.loads(dec_json.read_text(encoding='utf-8'))
        for r in data.get('records', []):
            decisions[str(UUID(r['uuid']))] = r
    return decisions


def evaluate_neighborhood_homogeneity(points_xy: list[tuple[float, float]], acc_list: list[float]) -> list[dict[str, Any]]:
    """Evaluate neighborhood landcover homogeneity using independent ESA WorldCover 2021 (never model predictions).

    Returns dominant class and homogeneity ratio in 3x3 (30m) and GPS-accuracy window around each point.
    """
    if not WC_PATH.is_file():
        return [{'wc_homogeneity_3x3': None, 'wc_homogeneity_gps': None, 'wc_dominant_class': None} for _ in points_xy]

    wc_map = {50: 'area terbangun atau permukaan kedap air', 10: 'vegetasi', 20: 'vegetasi', 30: 'vegetasi', 40: 'vegetasi', 60: 'lahan terbuka'}
    with rasterio.open(WC_PATH) as ds:
        arr = ds.read(1)
        tf = ds.transform
        H, W = arr.shape

    results = []
    for (x, y), acc in zip(points_xy, acc_list):
        col, row = ~tf * (x, y)
        r, c = int(round(row)), int(round(col))
        if not (0 <= r < H and 0 <= c < W):
            results.append({'wc_homogeneity_3x3': None, 'wc_homogeneity_gps': None, 'wc_dominant_class': None})
            continue
        # 3x3 window (30m x 30m)
        patch3 = arr[max(0, r - 1):min(H, r + 2), max(0, c - 1):min(W, c + 2)]
        mapped3 = [wc_map.get(int(v), 'lain') for v in patch3.ravel() if v > 0]
        if mapped3:
            dom3, cnt3 = Counter(mapped3).most_common(1)[0]
            hom3 = round(cnt3 / len(mapped3), 4)
        else:
            dom3, hom3 = None, None

        # GPS uncertainty radius window (capped at 50m = 5px radius)
        rad_px = max(1, min(5, int(np.ceil(acc / 10.0))))
        patchg = arr[max(0, r - rad_px):min(H, r + rad_px + 1), max(0, c - rad_px):min(W, c + rad_px + 1)]
        mappedg = [wc_map.get(int(v), 'lain') for v in patchg.ravel() if v > 0]
        if mappedg:
            domg, cntg = Counter(mappedg).most_common(1)[0]
            homg = round(cntg / len(mappedg), 4)
        else:
            domg, homg = None, None
        results.append({
            'wc_homogeneity_3x3': hom3,
            'wc_homogeneity_gps': homg,
            'wc_dominant_class': dom3,
        })
    return results


def gps_quality_class(acc: float) -> str:
    if acc <= 10.0:
        return 'sangat_baik_<=10m'
    if acc <= 20.0:
        return 'baik_10-20m'
    if acc <= 50.0:
        return 'sedang_20-50m'
    return 'rendah_>50m'


def build_sequence_lines(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build chronological survey visit sequence lines per surveyor (explicitly NOT original GPS tracks)."""
    by_surv: dict[str, list[dict[str, Any]]] = {'A': [], 'B': [], 'C': [], 'D': []}
    for r in records:
        by_surv[r['surveyor']].append(r)

    rows = []
    geoms = []
    for s in ('A', 'B', 'C', 'D'):
        pts = sorted(by_surv[s], key=lambda item: item['waktu'])
        coords = [(float(p['x_utm']), float(p['y_utm'])) for p in pts]
        line = LineString(coords)
        rows.append({
            'surveyor': s,
            'nama_layer': 'Garis Urutan Kunjungan Survei (Bukan GPS Track Asli)',
            'jumlah_titik': len(pts),
            'waktu_mulai': pts[0]['waktu'],
            'waktu_selesai': pts[-1]['waktu'],
            'panjang_urutan_m': round(float(line.length), 2),
            'status_gps_track_asli': 'belum_tersedia',
            'catatan': 'Garis penghubung kronologis titik survei; BUKAN rekaman GPS track perjalanan asli.',
        })
        geoms.append(line)

    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs='EPSG:32749')
    out_gpkg = SURVEY_DIR / 'garis-urutan-kunjungan-survei.gpkg'
    pyogrio.write_dataframe(gdf, out_gpkg, layer='garis_urutan_kunjungan_survei', driver='GPKG')
    track_files = [p for p in GPS_TRACKS_DIR.rglob('*') if p.is_file()] if GPS_TRACKS_DIR.exists() else []
    return {
        'gps_tracks_dir': GPS_TRACKS_DIR.relative_to(ROOT).as_posix(),
        'original_track_files_count': len(track_files),
        'sequence_line_gpkg': out_gpkg.relative_to(ROOT).as_posix(),
        'sequence_line_label': 'Garis Urutan Kunjungan Survei',
        'disclaimer': 'Bukan GPS track asli; disusun dari urutan waktu pengiriman titik per surveyor.',
        'per_surveyor': rows,
    }


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def build_excel_workbook(records: list[dict[str, Any]], summary: dict[str, Any], out_xlsx: Path) -> None:
    """Create formatted Excel review workbook (keputusan-manual-privat.xlsx) with dropdowns & freeze panes."""
    wb = openpyxl.Workbook()

    # Sheet 1: Keputusan Manual
    ws = wb.active
    ws.title = 'Keputusan Manual'
    headers = [
        'uuid',
        'surveyor',
        'kode_titik',
        'kode_usulan_koreksi',
        'waktu_kirim',
        'kelurahan_form',
        'kelurahan_spasial_big',
        'akurasi_gps_m',
        'kualitas_gps',
        'tutupan_asli',
        'kesesuaian_asli',
        'status_tahap4_lama',
        'status_identitas_t41',
        'status_administrasi_t41',
        'ocr_status',
        'ai_visual_photo_status',
        'ai_usulan_tutupan',
        'ai_keyakinan_tutupan',
        'status_foto_manusia',
        'konfirmasi_identitas',
        'konfirmasi_tanggal',
        'keputusan_kelurahan',
        'konfirmasi_tutupan_lahan',
        'keputusan_petugas',
        'bukti_pendukung',
        'petugas',
        'tanggal_verifikasi',
        'catatan_pemeriksaan',
    ]
    ws.append(headers)

    header_fill = PatternFill('solid', fgColor='1F4E78')
    header_font = Font(bold=True, color='FFFFFF', size=10)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[1].height = 30

    fill_ok = PatternFill('solid', fgColor='E2F0D9')
    fill_warn = PatternFill('solid', fgColor='FFF2CC')
    fill_anom = PatternFill('solid', fgColor='FCE4D6')
    fill_input = PatternFill('solid', fgColor='EDF4FB')

    for row_idx, r in enumerate(records, start=2):
        vals = [
            r['uuid'],
            r['surveyor'],
            r['kode'],
            r['kode_usulan_koreksi'],
            r['waktu'],
            r['kelurahan_form'],
            r['kelurahan_spasial'],
            round(float(r['akurasi']), 2),
            r['kualitas_gps'],
            r['tutupan'],
            r['kesesuaian'],
            r['status_tahap4'],
            r['valid_identitas_surveyor'],
            r['valid_atribut_administrasi'],
            r['ocr_status'],
            r['ai_visual_photo_status'],
            r['ai_landcover_proposal'],
            r['ai_landcover_confidence'],
            r['human_status_foto'],
            r['human_konfirmasi_identitas'],
            r['human_konfirmasi_tanggal'],
            r['human_keputusan_kelurahan'],
            r['human_konfirmasi_tutupan'],
            r['human_keputusan_petugas'],
            r['human_bukti_pendukung'],
            r['human_petugas'],
            r['human_tanggal_verifikasi'],
            r['human_catatan'],
        ]
        ws.append(vals)
        is_anom = r['valid_identitas_surveyor'] != 'konsisten_otomatis' or r['gps_sentuh_batas_kecamatan']
        row_fill = fill_anom if is_anom else (fill_ok if r['status_tahap4'] == 'valid' else fill_warn)
        for col_idx in range(1, 19):
            ws.cell(row=row_idx, column=col_idx).fill = row_fill
        for col_idx in range(19, len(headers) + 1):
            ws.cell(row=row_idx, column=col_idx).fill = fill_input

    ws.freeze_panes = 'D2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{len(records) + 1}'

    # Data validations (dropdowns)
    max_r = len(records) + 1
    dv_status = DataValidation(type='list', formula1='"Terverifikasi,Perlu pemeriksaan,Tidak sesuai,Tidak dapat dipastikan"', allow_blank=True)
    dv_yesno = DataValidation(type='list', formula1='"Sesuai,Tidak sesuai,Tidak dapat dipastikan,Koreksi disetujui"', allow_blank=True)
    dv_kel = DataValidation(type='list', formula1='"Gunakan spatial join BIG,Pertahankan formulir,Perlu verifikasi lapangan"', allow_blank=True)
    dv_lc = DataValidation(type='list', formula1='"area terbangun atau permukaan kedap air,vegetasi,lahan terbuka,tidak dapat dipastikan"', allow_blank=True)

    for dv in (dv_status, dv_yesno, dv_kel, dv_lc):
        ws.add_data_validation(dv)
    dv_status.add(f'S2:S{max_r}')
    dv_status.add(f'X2:X{max_r}')
    dv_yesno.add(f'T2:T{max_r}')
    dv_yesno.add(f'U2:U{max_r}')
    dv_kel.add(f'V2:V{max_r}')
    dv_lc.add(f'W2:W{max_r}')

    widths = {
        1: 38, 2: 10, 3: 13, 4: 15, 5: 26, 6: 18, 7: 18, 8: 12, 9: 18,
        10: 34, 11: 14, 12: 14, 13: 24, 14: 30, 15: 14, 16: 22, 17: 34,
        18: 14, 19: 22, 20: 20, 21: 20, 22: 26, 23: 34, 24: 22, 25: 28,
        26: 18, 27: 16, 28: 34,
    }
    for col_idx, w in widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    # Sheet 2: Usulan AI (Referensi)
    ws2 = wb.create_sheet('Usulan AI (Referensi)')
    h2 = [
        'uuid', 'kode', 'surveyor', 'tutupan_asli', 'ai_usulan_tutupan', 'ai_keyakinan',
        'ai_alasan_tutupan', 'paper_visible', 'ai_nim_readable', 'ai_nim_matches_form',
        'ai_nim_matches_group_mode', 'ai_date_readable', 'ai_date_matches_survey_date',
        'ai_visual_photo_status', 'ai_notes', 'sumber_keputusan',
    ]
    ws2.append(h2)
    for col_idx in range(1, len(h2) + 1):
        c = ws2.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
    for r in records:
        ws2.append([
            r['uuid'], r['kode'], r['surveyor'], r['tutupan'], r['ai_landcover_proposal'],
            r['ai_landcover_confidence'], r['ai_landcover_reason'], r['ai_paper_visible'],
            r['ai_nim_readable'], r['ai_nim_matches_form'], r['ai_nim_matches_group_mode'],
            r['ai_date_readable'], r['ai_date_matches_survey_date'], r['ai_visual_photo_status'],
            r['ai_notes'], 'interpretasi_visual_ai_bukan_konfirmasi_manusia',
        ])
    ws2.freeze_panes = 'D2'
    ws2.auto_filter.ref = f'A1:{get_column_letter(len(h2))}{len(records) + 1}'
    for col_idx in range(1, len(h2) + 1):
        ws2.column_dimensions[get_column_letter(col_idx)].width = 24 if col_idx != 1 else 38

    # Sheet 3: Ringkasan & Panduan
    ws3 = wb.create_sheet('Ringkasan & Panduan')
    ws3.append(['Metrik / Panduan Tahap 4.1', 'Nilai / Keterangan'])
    ws3.cell(row=1, column=1).fill = header_fill
    ws3.cell(row=1, column=1).font = header_font
    ws3.cell(row=1, column=2).fill = header_fill
    ws3.cell(row=1, column=2).font = header_font
    guide_rows = [
        ('Primary key', 'UUID (kolom A); jangan mengubah atau menghapus UUID.'),
        ('Pemisahan sumber', 'Kolom biru (S–AB) diisi manusia setelah memeriksa foto asli di photo-review.html. Kolom P–R adalah referensi AI, BUKAN pengesahan.'),
        ('Cara impor ke PostGIS', 'Setelah diisi dan disimpan, jalankan: .venv\\Scripts\\python.exe analysis\\survey\\apply_decisions.py --input data\\processed\\survey\\keputusan-manual-privat.xlsx --dry-run lalu --apply'),
        ('Total pengiriman asli (Dataset A)', summary['counts']['A_seluruh_pengiriman']),
        ('Lolos struktur pengiriman (Dataset B)', summary['counts']['B_lolos_struktur']),
        ('Bukti lapangan terverifikasi manusia (Dataset C)', summary['counts']['C_bukti_lapangan_terverifikasi_manusia']),
        ('Atribut administrasi cocok BIG (Dataset D)', summary['counts']['D_atribut_administrasi_cocok_big']),
        ('Kandidat evaluasi WP ketat (Tahap 4)', summary['counts']['E1_kandidat_wp_ketat']),
        ('Kandidat evaluasi WP inklusif berbasis BIG (Dataset E)', summary['counts']['E2_kandidat_wp_inklusif']),
        ('Kandidat uji citra ketat GPS<=10m (Dataset F1)', summary['counts']['F1_uji_citra_gps_le10m']),
        ('Kandidat uji citra diperluas homogen <=20m (Dataset F2)', summary['counts']['F2_uji_citra_diperluas_homogen_le20m']),
        ('Memerlukan pemeriksaan/konfirmasi (Dataset G)', summary['counts']['G_perlu_pemeriksaan']),
        ('GPS track asli', '0 berkas (belum tersedia); gunakan garis-urutan-kunjungan-survei.gpkg hanya sebagai garis urutan.'),
    ]
    for k, v in guide_rows:
        ws3.append([k, v])
    ws3.column_dimensions['A'].width = 48
    ws3.column_dimensions['B'].width = 86

    wb.save(out_xlsx)


def build_photo_review_html(records: list[dict[str, Any]], out_html: Path) -> None:
    """Build interactive, fast, self-contained local photo review interface (Section 12)."""
    js_data = []
    for r in records:
        photo_rel = quote(os.path.relpath(ROOT / r['foto'], SURVEY_DIR).replace('\\', '/'), safe='/') if r['foto'] else ''
        js_data.append({
            'uuid': r['uuid'],
            'kode': r['kode'],
            'kode_usulan': r['kode_usulan_koreksi'],
            'surveyor': r['surveyor'],
            'nim_form': r['nim_form'],
            'nim_mode': r['nim_group_mode'],
            'waktu': r['waktu'],
            'kel_form': r['kelurahan_form'],
            'kel_spasial': r['kelurahan_spasial'],
            'akurasi': round(float(r['akurasi']), 2),
            'gps_q': r['kualitas_gps'],
            'gps_kec': bool(r['gps_sentuh_batas_kecamatan']),
            'gps_kel': bool(r['gps_sentuh_batas_kelurahan']),
            'tutupan': r['tutupan'],
            'kesesuaian': r['kesesuaian'],
            'ocr': r['ocr_status'],
            'ai_photo': r['ai_visual_photo_status'],
            'ai_nim_read': r['ai_nim_readable'],
            'ai_nim_match_mode': r['ai_nim_matches_group_mode'],
            'ai_date_read': r['ai_date_readable'],
            'ai_date_match': r['ai_date_matches_survey_date'],
            'ai_lc': r['ai_landcover_proposal'],
            'ai_lc_conf': r['ai_landcover_confidence'],
            'ai_lc_reason': r['ai_landcover_reason'],
            'ai_notes': r['ai_notes'],
            'status_t4': r['status_tahap4'],
            'identitas_t41': r['valid_identitas_surveyor'],
            'admin_t41': r['valid_atribut_administrasi'],
            'anomali': r['valid_identitas_surveyor'] != 'konsisten_otomatis' or bool(r['gps_sentuh_batas_kecamatan']),
            'alasan_t4': r['alasan_tahap4'],
            'img': photo_rel,
            'human_decision': r['human_keputusan_petugas'],
            'human_note': r['human_catatan'],
        })

    payload = json.dumps(js_data, ensure_ascii=False).replace('</', '<\\/')
    doc = f'''<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pemeriksaan Foto Survei Privat — Tahap 4.1 (Klojen)</title>
<style>
  :root {{ --bg:#f5f7fa; --card:#fff; --ink:#1f2937; --muted:#5b6472; --border:#d9e1ea; --accent:#175cd3; --ok:#178463; --warn:#b54708; --bad:#b42318; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--ink); }}
  header {{ background:#0f2942; color:#fff; padding:14px 20px; }}
  header h1 {{ margin:0 0 4px; font-size:18px; }}
  header p {{ margin:0; font-size:13px; color:#cbd5e1; }}
  .notice {{ background:#fff7ed; border-bottom:1px solid #fed7aa; padding:8px 20px; font-size:12.5px; color:#7c2d12; }}
  .bar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:12px 20px; background:#fff; border-bottom:1px solid var(--border); position:sticky; top:0; z-index:10; }}
  .bar select, .bar input, .bar button {{ padding:6px 9px; border:1px solid var(--border); border-radius:6px; font-size:13px; }}
  .bar button {{ cursor:pointer; background:#f8fafc; }}
  .bar button.primary {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  .progress {{ padding:8px 20px; font-size:13px; display:flex; gap:16px; align-items:center; background:#eef2f6; border-bottom:1px solid var(--border); }}
  .pbar {{ flex:1; max-width:280px; height:10px; background:#d1d9e4; border-radius:99px; overflow:hidden; }}
  .pbar > div {{ height:100%; background:var(--ok); width:0%; transition:width .2s; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(275px,1fr)); gap:14px; padding:16px 20px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:8px; overflow:hidden; display:flex; flex-direction:column; cursor:pointer; }}
  .card:hover {{ border-color:var(--accent); box-shadow:0 2px 8px rgba(0,0,0,.06); }}
  .card img {{ width:100%; height:190px; object-fit:cover; background:#111; display:block; }}
  .card .body {{ padding:10px 12px; font-size:12.5px; display:flex; flex-direction:column; gap:4px; }}
  .row-top {{ display:flex; justify-content:space-between; align-items:center; font-weight:700; font-size:14px; }}
  .tag {{ display:inline-block; padding:2px 6px; border-radius:4px; font-size:11px; font-weight:600; }}
  .t-ok {{ background:#dcfce7; color:#166534; }}
  .t-warn {{ background:#fef3c7; color:#92400e; }}
  .t-bad {{ background:#fee2e2; color:#991b1b; }}
  .t-info {{ background:#e0f2fe; color:#075985; }}
  .modal {{ position:fixed; inset:0; background:rgba(15,23,42,.75); display:none; align-items:center; justify-content:center; z-index:50; padding:16px; }}
  .modal.open {{ display:flex; }}
  .modal-box {{ background:#fff; width:min(1180px,98vw); height:min(90vh,860px); border-radius:10px; display:grid; grid-template-columns:1.25fr 1fr; overflow:hidden; }}
  .modal-img {{ background:#0b1220; display:flex; flex-direction:column; align-items:center; justify-content:center; position:relative; overflow:hidden; }}
  .modal-img img {{ max-width:100%; max-height:100%; object-fit:contain; }}
  .modal-info {{ padding:16px 18px; overflow-y:auto; display:flex; flex-direction:column; gap:10px; font-size:13px; }}
  .kv {{ display:grid; grid-template-columns:145px 1fr; gap:4px 8px; border-bottom:1px solid #edf2f7; padding-bottom:8px; }}
  .kv b {{ color:var(--muted); font-weight:600; }}
  .modal-info select, .modal-info textarea, .modal-info input {{ width:100%; padding:7px; border:1px solid var(--border); border-radius:6px; font-size:13px; }}
  .modal-nav {{ display:flex; justify-content:space-between; gap:8px; margin-top:auto; padding-top:10px; border-top:1px solid var(--border); }}
  .modal-nav button {{ padding:7px 14px; border:1px solid var(--border); border-radius:6px; cursor:pointer; background:#f8fafc; font-weight:600; }}
  @media (max-width:860px) {{ .modal-box {{ grid-template-columns:1fr; grid-template-rows:45% 55%; }} }}
</style>
</head>
<body>
<header>
  <h1>Pemeriksaan Foto Survei Lapangan — Tahap 4.1 (Privat / Lokal)</h1>
  <p>101 Foto Asli KoboToolbox · Kecamatan Klojen · Antarmuka Lokal Tanpa Unggahan Eksternal</p>
</header>
<div class="notice">
  <strong>Catatan penyimpanan &amp; validitas:</strong> Browser <b>tidak</b> menulis langsung ke filesystem atau PostgreSQL. Keputusan yang dipilih disimpan sementara di <code>localStorage</code> browser dan diekspor melalui tombol <b>Unduh CSV Keputusan</b> agar dapat diterapkan ke database dengan <code>analysis/survey/apply_decisions.py</code>. Pembacaan AI hanya sebagai referensi bantu, <b>bukan</b> konfirmasi manusia.
</div>
<div class="bar">
  <select id="fSurv"><option value="">Semua Surveyor (A–D)</option><option>A</option><option>B</option><option>C</option><option>D</option></select>
  <input id="fSearch" type="search" placeholder="Cari kode / UUID..." style="width:165px">
  <select id="fDec"><option value="">Semua Keputusan</option><option value="__pending__">Belum diputuskan</option><option>Terverifikasi</option><option>Perlu pemeriksaan</option><option>Tidak sesuai</option><option>Tidak dapat dipastikan</option></select>
  <select id="fAnom"><option value="">Semua Status Anomali</option><option value="anom">Hanya Anomali Identitas / Batas Kec</option><option value="kel">Hanya Beda Kelurahan Form vs BIG</option><option value="ai_warn">AI: Perlu Pemeriksaan / Tak Terbaca</option></select>
  <select id="fLc"><option value="">Semua Tutupan Lahan</option><option>area terbangun atau permukaan kedap air</option><option>vegetasi</option><option>lahan terbuka</option><option>tidak dapat dipastikan</option></select>
  <select id="fGps"><option value="">Semua Kualitas GPS</option><option value="sangat_baik_<=10m">≤ 10 m</option><option value="baik_10-20m">&gt; 10–20 m</option><option value="sedang_20-50m">&gt; 20–50 m</option><option value="rendah_>50m">&gt; 50 m</option></select>
  <input id="fReviewer" type="text" placeholder="Nama petugas..." style="width:140px">
  <button class="primary" id="btnExport">Unduh CSV Keputusan</button>
  <button id="btnClear">Reset Lokal</button>
</div>
<div class="progress">
  <span id="progText">Memuat...</span>
  <div class="pbar"><div id="progFill"></div></div>
  <span id="shownText"></span>
</div>
<main class="grid" id="grid"></main>

<div class="modal" id="modal">
  <div class="modal-box">
    <div class="modal-img">
      <img id="mImg" alt="Foto asli survei">
      <a id="mOpen" target="_blank" style="position:absolute;bottom:10px;right:10px;background:rgba(0,0,0,.65);color:#fff;padding:5px 9px;border-radius:5px;font-size:12px;text-decoration:none;">Buka Asli</a>
    </div>
    <div class="modal-info">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <h2 id="mTitle" style="margin:0;font-size:17px;"></h2>
        <button id="mClose" style="padding:4px 10px;cursor:pointer;">Tutup (Esc)</button>
      </div>
      <div class="kv" id="mMeta"></div>
      <div class="kv" id="mAI"></div>
      <label><b>Keputusan pemeriksaan manusia:</b>
        <select id="mDec">
          <option value="">-- Belum diputuskan --</option>
          <option value="Terverifikasi">Terverifikasi</option>
          <option value="Perlu pemeriksaan">Perlu pemeriksaan</option>
          <option value="Tidak sesuai">Tidak sesuai</option>
          <option value="Tidak dapat dipastikan">Tidak dapat dipastikan</option>
        </select>
      </label>
      <label><b>Konfirmasi tutupan lahan (opsional):</b>
        <select id="mLcConfirm">
          <option value="">-- Pertahankan / belum dikonfirmasi --</option>
          <option value="area terbangun atau permukaan kedap air">area terbangun atau permukaan kedap air</option>
          <option value="vegetasi">vegetasi</option>
          <option value="lahan terbuka">lahan terbuka</option>
          <option value="tidak dapat dipastikan">tidak dapat dipastikan</option>
        </select>
      </label>
      <label><b>Bukti pendukung (mis. NIM &amp; tanggal tampak jelas di kertas):</b>
        <input id="mEvid" type="text" placeholder="Contoh: Kertas tulisan tangan NIM &amp; 15 Des 2026 terbaca jelas">
      </label>
      <label><b>Catatan pemeriksaan:</b>
        <textarea id="mNote" rows="2" placeholder="Catatan tambahan..."></textarea>
      </label>
      <div class="modal-nav">
        <button id="mPrev">← Sebelumnya</button>
        <span id="mIdx" style="align-self:center;color:var(--muted);"></span>
        <button id="mNext">Berikutnya →</button>
      </div>
    </div>
  </div>
</div>

<script>
const ITEMS = {payload};
const STORE_KEY = 'klojen_t41_photo_decisions_v1';
let saved = {{}};
try {{ saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{{}}'); }} catch(e) {{ saved = {{}}; }}

const el = id => document.getElementById(id);
let filtered = ITEMS.slice();
let curIdx = -1;

function getDec(u) {{
  const s = saved[u] || {{}};
  const base = ITEMS.find(x => x.uuid === u);
  return {{
    decision: s.decision !== undefined ? s.decision : (base?.human_decision || ''),
    lc: s.lc || '',
    evid: s.evid || '',
    note: s.note !== undefined ? s.note : (base?.human_note || ''),
  }};
}}

function persist() {{
  try {{ localStorage.setItem(STORE_KEY, JSON.stringify(saved)); }} catch(e) {{}}
  updateProgress();
}}

function updateProgress() {{
  let done = 0;
  for (const it of ITEMS) {{ if (getDec(it.uuid).decision) done++; }}
  el('progText').textContent = `Progres keputusan manusia (lokal): ${{done}} / ${{ITEMS.length}} (${{Math.round(done/ITEMS.length*100)}}%)`;
  el('progFill').style.width = `${{(done/ITEMS.length*100).toFixed(1)}}%`;
}}

function badgeClass(dec) {{
  if (dec === 'Terverifikasi') return 't-ok';
  if (dec === 'Tidak sesuai') return 't-bad';
  if (dec) return 't-warn';
  return 't-info';
}}

function applyFilters() {{
  const fs = el('fSurv').value, q = el('fSearch').value.trim().toLowerCase(), fd = el('fDec').value;
  const fa = el('fAnom').value, fl = el('fLc').value, fg = el('fGps').value;
  filtered = ITEMS.filter(it => {{
    const d = getDec(it.uuid).decision;
    if (fs && it.surveyor !== fs) return false;
    if (q && !(it.kode.toLowerCase().includes(q) || it.uuid.toLowerCase().includes(q))) return false;
    if (fd === '__pending__' && d) return false;
    if (fd && fd !== '__pending__' && d !== fd) return false;
    if (fa === 'anom' && !it.anomali) return false;
    if (fa === 'kel' && it.kel_form.toLowerCase() === it.kel_spasial.toLowerCase()) return false;
    if (fa === 'ai_warn' && it.ai_photo === 'kandidat_sesuai_ai') return false;
    if (fl && it.tutupan !== fl) return false;
    if (fg && it.gps_q !== fg) return false;
    return true;
  }});
  el('shownText').textContent = `Menampilkan ${{filtered.length}} / ${{ITEMS.length}} titik`;
  renderGrid();
}}

function renderGrid() {{
  const g = el('grid');
  g.innerHTML = '';
  filtered.forEach((it, idx) => {{
    const d = getDec(it.uuid);
    const card = document.createElement('article');
    card.className = 'card';
    card.onclick = () => openModal(idx);
    card.innerHTML = `
      <img loading="lazy" src="${{it.img}}" alt="${{it.kode}}">
      <div class="body">
        <div class="row-top">
          <span>${{it.kode}} · Surv ${{it.surveyor}}</span>
          <span class="tag ${{badgeClass(d.decision)}}">${{d.decision || 'Belum diputuskan'}}</span>
        </div>
        <div>GPS: <b>${{it.akurasi}} m</b> · Kel BIG: <b>${{it.kel_spasial}}</b> ${{it.kel_form !== it.kel_spasial ? '<span class="tag t-warn">Beda Form</span>' : ''}}</div>
        <div>Tutupan asli: ${{it.tutupan}}</div>
        <div>AI Visual: <span class="tag ${{it.ai_photo==='kandidat_sesuai_ai'?'t-ok':'t-warn'}}">${{it.ai_photo}}</span> ${{it.anomali ? '<span class="tag t-bad">Anomali</span>' : ''}}</div>
      </div>`;
    g.appendChild(card);
  }});
}}

function openModal(idx) {{
  if (idx < 0 || idx >= filtered.length) return;
  curIdx = idx;
  const it = filtered[idx];
  const d = getDec(it.uuid);
  el('mTitle').textContent = `${{it.kode}} (Surveyor ${{it.surveyor}})${{it.kode_usulan ? ' · Usulan: '+it.kode_usulan : ''}}`;
  el('mImg').src = it.img;
  el('mOpen').href = it.img;
  el('mMeta').innerHTML = `
    <b>UUID</b><span style="font-family:monospace;font-size:11.5px;">${{it.uuid}}</span>
    <b>NIM Formulir</b><span>${{it.nim_form}} (Modus grup: ${{it.nim_mode}})</span>
    <b>Waktu Kirim</b><span>${{it.waktu}}</span>
    <b>Kelurahan Form / BIG</b><span>${{it.kel_form}} / <b>${{it.kel_spasial}}</b></span>
    <b>Ketidakpastian GPS</b><span>${{it.akurasi}} m (${{it.gps_q}})${{it.gps_kec ? ' · SENTUH BATAS KECAMATAN' : (it.gps_kel ? ' · sentuh batas kelurahan' : '')}}</span>
    <b>Tutupan / Kesesuaian</b><span>${{it.tutupan}} / ${{it.kesesuaian}}</span>
    <b>Status Validasi T4.1</b><span>Identitas: ${{it.identitas_t41}} · Admin: ${{it.admin_t41}}</span>`;
  el('mAI').innerHTML = `
    <b>OCR Lokal</b><span>${{it.ocr}} (kegagalan OCR bukan bukti kertas tidak ada)</span>
    <b>AI Visual Foto</b><span>${{it.ai_photo}} (NIM: ${{it.ai_nim_read}}, match grup: ${{it.ai_nim_match_mode}}; Tgl: ${{it.ai_date_read}}, match: ${{it.ai_date_match}})</span>
    <b>AI Usulan Tutupan</b><span>${{it.ai_lc}} (keyakinan: ${{it.ai_lc_conf}}) — ${{it.ai_lc_reason}}</span>
    <b>Catatan AI</b><span>${{it.ai_notes || '-'}}</span>`;
  el('mDec').value = d.decision;
  el('mLcConfirm').value = d.lc;
  el('mEvid').value = d.evid;
  el('mNote').value = d.note;
  el('mIdx').textContent = `${{idx + 1}} / ${{filtered.length}}`;
  el('modal').classList.add('open');
}}

function saveCurrentModal() {{
  if (curIdx < 0) return;
  const it = filtered[curIdx];
  saved[it.uuid] = {{
    decision: el('mDec').value,
    lc: el('mLcConfirm').value,
    evid: el('mEvid').value.trim(),
    note: el('mNote').value.trim(),
  }};
  persist();
  renderGrid();
}}

['mDec','mLcConfirm','mEvid','mNote'].forEach(id => el(id).addEventListener('change', saveCurrentModal));
el('mClose').onclick = () => el('modal').classList.remove('open');
el('mPrev').onclick = () => {{ saveCurrentModal(); openModal(Math.max(0, curIdx - 1)); }};
el('mNext').onclick = () => {{ saveCurrentModal(); openModal(Math.min(filtered.length - 1, curIdx + 1)); }};
document.addEventListener('keydown', e => {{
  if (!el('modal').classList.contains('open')) return;
  if (e.key === 'Escape') el('modal').classList.remove('open');
  if (e.key === 'ArrowLeft') el('mPrev').click();
  if (e.key === 'ArrowRight') el('mNext').click();
}});

['fSurv','fSearch','fDec','fAnom','fLc','fGps'].forEach(id => el(id).addEventListener('input', applyFilters));

el('btnClear').onclick = () => {{
  if (confirm('Hapus seluruh keputusan lokal di browser ini?')) {{
    saved = {{}}; persist(); applyFilters();
  }}
}};

el('btnExport').onclick = () => {{
  const reviewer = el('fReviewer').value.trim();
  const today = new Date().toISOString().slice(0, 10);
  const cols = ['uuid','kode_titik','surveyor','status_foto_manusia','konfirmasi_tutupan_lahan','keputusan_petugas','bukti_pendukung','petugas','tanggal_verifikasi','catatan_pemeriksaan'];
  const esc = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const lines = [cols.join(',')];
  for (const it of ITEMS) {{
    const d = getDec(it.uuid);
    lines.push([it.uuid, it.kode, it.surveyor, d.decision, d.lc, d.decision, d.evid, d.decision ? reviewer : '', d.decision ? today : '', d.note].map(esc).join(','));
  }}
  const blob = new Blob(['\\ufeff' + lines.join('\\r\\n')], {{type:'text/csv;charset=utf-8'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `keputusan-manual-ekspor-${{today}}.csv`;
  a.click();
}};

updateProgress();
applyFilters();
</script>
</body>
</html>'''
    out_html.write_text(doc, encoding='utf-8')


def run_tahap4_1() -> dict[str, Any]:
    OUT_DATASETS.mkdir(parents=True, exist_ok=True)
    with (SURVEY_DIR / 'survei-enriched.csv').open(encoding='utf-8-sig', newline='') as f:
        enriched = list(csv.DictReader(f))
    with (SURVEY_DIR / 'review-checklist.csv').open(encoding='utf-8-sig', newline='') as f:
        checklist = {r['uuid']: r for r in csv.DictReader(f)}

    ai_map = load_ai_photo_inspection()
    human_map = load_existing_human_decisions()
    source_sha = sha256_file(SURVEY_DIR / 'survei-normalized.csv')

    pts_xy = [(float(r['x_utm']), float(r['y_utm'])) for r in enriched]
    acc_list = [float(r['akurasi']) for r in enriched]
    hom_list = evaluate_neighborhood_homogeneity(pts_xy, acc_list)

    records: list[dict[str, Any]] = []
    anomaly_audit: list[dict[str, Any]] = []
    unknown26_rows: list[dict[str, Any]] = []
    today_str = datetime.now(timezone.utc).date().isoformat()

    for r, hom in zip(enriched, hom_list):
        u = r['uuid']
        chk = checklist[u]
        ai = ai_map.get(u, {})
        hm = human_map.get(u, {})

        acc = float(r['akurasi'])
        bkec = float(r['batas_kec_m'])
        bkel = float(r['batas_kel_m'])
        dalam_klojen = str(r['dalam_klojen']).lower() == 'true'
        gps_kec = bkec <= acc
        gps_kel = (bkel <= acc) and not gps_kec
        kel_diff = 'kelurahan_berbeda' in r['alasan']
        masalah_norm = chk['masalah']

        # 1. Structural validity
        valid_struktur = (
            dalam_klojen
            and bool(r['uuid'])
            and bool(r['waktu'])
            and bool(chk['foto'])
            and (ROOT / chk['foto']).is_file()
            and int(chk['photo_name_uuid_matches']) == 1
        )

        # 2. Identity validity
        kode_usulan = ''
        if hm.get('konfirmasi_identitas') in ('Sesuai', 'Koreksi disetujui'):
            valid_identitas = 'terverifikasi_manusia'
        elif 'identity_unconfirmed' in masalah_norm:
            valid_identitas = 'anomali_nim_usulan_ai'
            anomaly_audit.append({
                'uuid': u,
                'kode_asli': r['kode'],
                'surveyor': r['surveyor'],
                'field_anomali': 'nim_form',
                'nilai_asli': '[PRIVAT_BERBEDA_1_DIGIT_DARI_FOTO]',
                'nilai_usulan_koreksi': f"NIM resmi surveyor {r['surveyor']} (cocok tulisan tangan foto)",
                'alasan': 'NIM pada formulir berbeda 1 digit (salah ketik), sedangkan kertas tulisan tangan pada foto asli cocok dengan NIM surveyor yang bersangkutan.',
                'bukti': f"Foto asli ({chk['foto']}); ai_nim_matches_group_mode={ai.get('ai_nim_matches_group_mode')}; ai_date_matches={ai.get('ai_date_matches_survey_date')}",
                'sumber_keputusan': 'interpretasi_visual_ai_menunggu_konfirmasi_manusia',
                'tanggal_perubahan': today_str,
                'status_penerapan': 'belum_diterapkan_otomatis',
            })
        elif 'code_format' in masalah_norm:
            valid_identitas = 'anomali_kode_usulan_ai'
            kode_usulan = 'D001' if r['kode'] == 'D001-D025' else ''
            anomaly_audit.append({
                'uuid': u,
                'kode_asli': r['kode'],
                'surveyor': r['surveyor'],
                'field_anomali': 'kode_titik',
                'nilai_asli': r['kode'],
                'nilai_usulan_koreksi': kode_usulan,
                'alasan': 'Dikirim paling awal oleh surveyor D (12:46:09 WIB, 2 menit sebelum D002) dan D001 adalah satu-satunya kode yang kosong pada rentang D001-D026; foto menunjukkan NIM surveyor D & 15 Des 2026.',
                'bukti': f"Timestamp={r['waktu']}; Foto asli ({chk['foto']}); ai_nim_matches_group_mode={ai.get('ai_nim_matches_group_mode')}",
                'sumber_keputusan': 'interpretasi_visual_ai_menunggu_konfirmasi_manusia',
                'tanggal_perubahan': today_str,
                'status_penerapan': 'belum_diterapkan_otomatis',
            })
        else:
            valid_identitas = 'konsisten_otomatis'

        # 3. Administrative attribute validity
        if hm.get('keputusan_kelurahan') in ('Gunakan spatial join BIG', 'Pertahankan formulir'):
            valid_admin = 'terverifikasi_manusia'
        elif gps_kec:
            valid_admin = 'radius_gps_sentuh_batas_kecamatan'
        elif kel_diff:
            valid_admin = 'berbeda_kelurahan_pakai_big'
        elif gps_kel:
            valid_admin = 'cocok_big_gps_sentuh_batas_kelurahan'
        else:
            valid_admin = 'cocok_big_aman'

        # 4. Field evidence & photo status (strictly separating OCR, AI, Human)
        human_dec = hm.get('keputusan_petugas', '')
        human_foto = hm.get('status_foto_manusia', '') or human_dec
        human_id_bad = hm.get('konfirmasi_identitas', '') == 'Tidak sesuai'
        human_tgl_bad = hm.get('konfirmasi_tanggal', '') == 'Tidak sesuai'
        ditolak_manusia = (
            human_dec == 'Tidak sesuai'
            or human_foto == 'Tidak sesuai'
            or human_id_bad
            or human_tgl_bad
        )
        if ditolak_manusia:
            valid_bukti = 'ditolak_manusia'
            status_kandidat_manusia = 'ditolak_manusia'
        elif human_foto == 'Terverifikasi' and not human_id_bad and not human_tgl_bad:
            valid_bukti = 'terverifikasi_manusia'
            status_kandidat_manusia = 'disahkan_manusia'
        elif valid_struktur and dalam_klojen:
            valid_bukti = 'menunggu_konfirmasi_manusia'
            status_kandidat_manusia = 'kandidat_teknis_belum_diperiksa'
        else:
            valid_bukti = 'tidak_lengkap'
            status_kandidat_manusia = 'tidak_lengkap'

        # 5. Weighted Product evaluation eligibility (explicitly exclude human-rejected rows)
        has_public_c = all(r[k] != '' for k in ('c1_m', 'c2_jiwa_km2', 'c3_m', 'c5_m')) and r['kesesuaian'] in ('rendah', 'sedang', 'tinggi')
        layak_wp_ketat = (r['status'] == 'valid') and has_public_c and (not ditolak_manusia)
        # Inclusive WP candidate: valid structure, inside Klojen, consistent identity, complete C1-C5, NOT touching kecamatan boundary, NOT human-rejected
        layak_wp_inklusif = (
            valid_struktur and dalam_klojen and has_public_c
            and (valid_identitas in ('konsisten_otomatis', 'terverifikasi_manusia'))
            and (not gps_kec)
            and (not ditolak_manusia)
        )

        # 6. Satellite image accuracy testing eligibility (independent, NEVER based on model predictions; exclude human-rejected)
        known_lc = r['tutupan'] in ('area terbangun atau permukaan kedap air', 'vegetasi', 'lahan terbuka')
        hom_val = hom['wc_homogeneity_gps']
        layak_citra_ketat = (
            valid_struktur and dalam_klojen and known_lc
            and (valid_identitas in ('konsisten_otomatis', 'terverifikasi_manusia'))
            and (acc <= 10.0)
            and (not ditolak_manusia)
        )
        layak_citra_homogen = (
            valid_struktur and dalam_klojen and known_lc
            and (valid_identitas in ('konsisten_otomatis', 'terverifikasi_manusia'))
            and (acc <= 20.0)
            and (acc <= 10.0 or (hom_val is not None and hom_val >= 0.75))
            and (not ditolak_manusia)
        )
        if ditolak_manusia:
            status_uji_citra = 'ditolak_manusia'
        elif layak_citra_ketat:
            status_uji_citra = 'kandidat_tier1_gps_le10m'
        elif layak_citra_homogen:
            status_uji_citra = 'kandidat_tier2_homogen_le20m'
        elif not known_lc:
            status_uji_citra = 'tidak_layak_label_tidak_pasti'
        elif valid_identitas not in ('konsisten_otomatis', 'terverifikasi_manusia'):
            status_uji_citra = 'ditahan_anomali_identitas'
        else:
            status_uji_citra = 'tidak_layak_gps_atau_heterogen'

        # 7. Needs review flag
        perlu_review_t41 = (
            valid_bukti != 'terverifikasi_manusia'
            or valid_identitas not in ('konsisten_otomatis', 'terverifikasi_manusia')
            or gps_kec
        )

        rec = {
            'baris': int(r['baris']),
            'uuid': u,
            'kode': r['kode'],
            'kode_usulan_koreksi': kode_usulan,
            'surveyor': r['surveyor'],
            'nim_form': chk['nim_form'],
            'nim_group_mode': chk['nim_group_mode'],
            'waktu': r['waktu'],
            'lat': float(r['lat']),
            'lon': float(r['lon']),
            'x_utm': float(r['x_utm']),
            'y_utm': float(r['y_utm']),
            'akurasi': acc,
            'kualitas_gps': gps_quality_class(acc),
            'batas_kel_m': bkel,
            'batas_kec_m': bkec,
            'gps_sentuh_batas_kelurahan': gps_kel,
            'gps_sentuh_batas_kecamatan': gps_kec,
            'kelurahan_form': r['kelurahan_form'],
            'kelurahan_spasial': r['kelurahan_spasial'],
            'tutupan': r['tutupan'],
            'kesesuaian': r['kesesuaian'],
            'foto': chk['foto'],
            'status_tahap4': r['status'],
            'alasan_tahap4': r['alasan'],
            # 8 separated dimensions
            'valid_struktur': valid_struktur,
            'valid_bukti_lapangan': valid_bukti,
            'status_kandidat_manusia': status_kandidat_manusia,
            'valid_identitas_surveyor': valid_identitas,
            'valid_atribut_administrasi': valid_admin,
            'layak_wp_ketat': layak_wp_ketat,
            'layak_wp_inklusif': layak_wp_inklusif,
            'layak_uji_citra_tier1': layak_citra_ketat,
            'layak_uji_citra_tier2': layak_citra_homogen,
            'status_uji_citra': status_uji_citra,
            'wc_homogeneity_3x3': hom['wc_homogeneity_3x3'],
            'wc_homogeneity_gps': hom['wc_homogeneity_gps'],
            'wc_dominant_class': hom['wc_dominant_class'],
            'ocr_status': chk['ocr'],
            'ai_paper_visible': ai.get('paper_visible', ''),
            'ai_nim_readable': ai.get('ai_nim_readable', 'belum_diperiksa'),
            'ai_nim_matches_form': ai.get('ai_nim_matches_form', ''),
            'ai_nim_matches_group_mode': ai.get('ai_nim_matches_group_mode', ''),
            'ai_date_readable': ai.get('ai_date_readable', 'belum_diperiksa'),
            'ai_date_matches_survey_date': ai.get('ai_date_matches_survey_date', ''),
            'ai_visual_photo_status': ai.get('ai_visual_photo_status', 'belum_diperiksa'),
            'ai_landcover_proposal': ai.get('ai_landcover_proposal', ''),
            'ai_landcover_confidence': ai.get('ai_landcover_confidence', ''),
            'ai_landcover_reason': ai.get('ai_landcover_reason', ''),
            'ai_notes': ai.get('ai_notes', ''),
            'human_status_foto': human_foto,
            'human_konfirmasi_identitas': hm.get('konfirmasi_identitas', ''),
            'human_konfirmasi_tanggal': hm.get('konfirmasi_tanggal', ''),
            'human_keputusan_kelurahan': hm.get('keputusan_kelurahan', ''),
            'human_konfirmasi_tutupan': hm.get('konfirmasi_tutupan_lahan', ''),
            'human_keputusan_petugas': human_dec,
            'human_bukti_pendukung': hm.get('bukti_pendukung', ''),
            'human_petugas': hm.get('petugas', ''),
            'human_tanggal_verifikasi': hm.get('tanggal_verifikasi', ''),
            'human_catatan': hm.get('catatan_pemeriksaan', ''),
            'perlu_pemeriksaan_t41': perlu_review_t41,
            'sumber_sha256': source_sha,
        }
        records.append(rec)

        if r['tutupan'] == 'tidak dapat dipastikan':
            unknown26_rows.append({
                'uuid': u,
                'kode': r['kode'],
                'surveyor': r['surveyor'],
                'akurasi_m': round(acc, 2),
                'kelurahan_spasial': r['kelurahan_spasial'],
                'label_asli': r['tutupan'],
                'label_usulan_ai': ai.get('ai_landcover_proposal', 'tidak dapat dipastikan'),
                'alasan_ai': ai.get('ai_landcover_reason', ''),
                'bukti_foto': chk['foto'],
                'tingkat_keyakinan_ai': ai.get('ai_landcover_confidence', 'rendah'),
                'status_pemeriksaan': 'terverifikasi_manusia' if hm.get('konfirmasi_tutupan_lahan') else 'menunggu_konfirmasi_manusia',
                'sumber_keputusan': 'konfirmasi_manusia' if hm.get('konfirmasi_tutupan_lahan') else 'interpretasi_visual_ai_belum_dikonfirmasi',
            })

    # Write separate datasets A–G (Section 15) — exclude raw NIM columns from analysis CSVs
    pub_fields = [k for k in records[0].keys() if k not in ('nim_form', 'nim_group_mode')]
    ds_A = records
    ds_B = [r for r in records if r['valid_struktur']]
    ds_C = [r for r in records if r['valid_bukti_lapangan'] == 'terverifikasi_manusia']
    ds_D = [r for r in records if r['valid_atribut_administrasi'] in ('cocok_big_aman', 'cocok_big_gps_sentuh_batas_kelurahan', 'terverifikasi_manusia')]
    ds_E = [r for r in records if r['layak_wp_inklusif']]
    ds_F1 = [r for r in records if r['layak_uji_citra_tier1']]
    ds_F2 = [r for r in records if r['layak_uji_citra_tier2']]
    ds_G = [r for r in records if r['perlu_pemeriksaan_t41']]

    write_csv(OUT_DATASETS / 'dataset-A-seluruh-pengiriman.csv', pub_fields, ds_A)
    write_csv(OUT_DATASETS / 'dataset-B-lolos-struktur.csv', pub_fields, ds_B)
    write_csv(OUT_DATASETS / 'dataset-C-bukti-lapangan-terverifikasi.csv', pub_fields, ds_C)
    write_csv(OUT_DATASETS / 'dataset-D-atribut-administrasi-terverifikasi.csv', pub_fields, ds_D)
    write_csv(OUT_DATASETS / 'dataset-E-kandidat-evaluasi-wp.csv', pub_fields, ds_E)
    write_csv(OUT_DATASETS / 'dataset-F-kandidat-evaluasi-citra-tier1.csv', pub_fields, ds_F1)
    write_csv(OUT_DATASETS / 'dataset-F-kandidat-evaluasi-citra-tier2.csv', pub_fields, ds_F2)
    write_csv(OUT_DATASETS / 'dataset-G-perlu-pemeriksaan.csv', pub_fields, ds_G)

    write_csv(
        SURVEY_DIR / 'anomaly-audit-trail.csv',
        ['uuid', 'kode_asli', 'surveyor', 'field_anomali', 'nilai_asli', 'nilai_usulan_koreksi', 'alasan', 'bukti', 'sumber_keputusan', 'tanggal_perubahan', 'status_penerapan'],
        anomaly_audit,
    )
    write_csv(
        SURVEY_DIR / 'tinjauan-26-tutupan-tidak-pasti.csv',
        ['uuid', 'kode', 'surveyor', 'akurasi_m', 'kelurahan_spasial', 'label_asli', 'label_usulan_ai', 'alasan_ai', 'bukti_foto', 'tingkat_keyakinan_ai', 'status_pemeriksaan', 'sumber_keputusan'],
        unknown26_rows,
    )

    # GeoPackage for Tahap 4.1 multi-dimensional validation
    gdf_t41 = gpd.GeoDataFrame(
        [{k: r[k] for k in pub_fields} for r in records],
        geometry=[Point(r['x_utm'], r['y_utm']) for r in records],
        crs='EPSG:32749',
    )
    pyogrio.write_dataframe(gdf_t41, SURVEY_DIR / 'survei-validasi-t41.gpkg', layer='survei_validasi_t41', driver='GPKG')

    # Chronological sequence lines (explicitly NOT GPS track)
    seq_info = build_sequence_lines(records)

    # Per-surveyor counts across A–G
    per_surv = {}
    for s in ('A', 'B', 'C', 'D'):
        sub = [r for r in records if r['surveyor'] == s]
        per_surv[s] = {
            'A_total': len(sub),
            'B_lolos_struktur': sum(r['valid_struktur'] for r in sub),
            'C_bukti_terverifikasi_manusia': sum(r['valid_bukti_lapangan'] == 'terverifikasi_manusia' for r in sub),
            'C_ai_kandidat_sesuai': sum(r['ai_visual_photo_status'] == 'kandidat_sesuai_ai' for r in sub),
            'D_admin_cocok_big': sum(r['valid_atribut_administrasi'] in ('cocok_big_aman', 'cocok_big_gps_sentuh_batas_kelurahan', 'terverifikasi_manusia') for r in sub),
            'E1_wp_ketat_t4': sum(r['layak_wp_ketat'] for r in sub),
            'E2_wp_inklusif_t41': sum(r['layak_wp_inklusif'] for r in sub),
            'F1_uji_citra_le10m': sum(r['layak_uji_citra_tier1'] for r in sub),
            'F2_uji_citra_homogen_le20m': sum(r['layak_uji_citra_tier2'] for r in sub),
            'G_perlu_pemeriksaan': sum(r['perlu_pemeriksaan_t41'] for r in sub),
            'anomali_identitas_kode': sum(r['valid_identitas_surveyor'] != 'konsisten_otomatis' for r in sub),
            'gps_sentuh_batas_kec': sum(r['gps_sentuh_batas_kecamatan'] for r in sub),
            'kurang_dari_25_terverifikasi_manusia': max(0, 25 - sum(r['valid_bukti_lapangan'] == 'terverifikasi_manusia' for r in sub)),
        }

    summary = {
        'stage': 'tahap4_1_validasi_survei',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'source_normalized_sha256': source_sha,
        'counts': {
            'A_seluruh_pengiriman': len(ds_A),
            'B_lolos_struktur': len(ds_B),
            'C_bukti_lapangan_terverifikasi_manusia': len(ds_C),
            'D_atribut_administrasi_cocok_big': len(ds_D),
            'E1_kandidat_wp_ketat': sum(r['layak_wp_ketat'] for r in records),
            'E2_kandidat_wp_inklusif': len(ds_E),
            'F1_uji_citra_gps_le10m': len(ds_F1),
            'F2_uji_citra_diperluas_homogen_le20m': len(ds_F2),
            'G_perlu_pemeriksaan': len(ds_G),
        },
        'per_surveyor': per_surv,
        'identitas_breakdown': dict(Counter(r['valid_identitas_surveyor'] for r in records)),
        'administrasi_breakdown': dict(Counter(r['valid_atribut_administrasi'] for r in records)),
        'gps_quality_breakdown': dict(Counter(r['kualitas_gps'] for r in records)),
        'ai_photo_status_breakdown': dict(Counter(r['ai_visual_photo_status'] for r in records)),
        'ai_paper_visible_breakdown': dict(Counter(str(r['ai_paper_visible']) for r in records)),
        'human_decision_breakdown': dict(Counter(r['human_keputusan_petugas'] or 'menunggu_konfirmasi' for r in records)),
        'uji_citra_tier1_classes': dict(Counter(r['tutupan'] for r in ds_F1)),
        'uji_citra_tier2_classes': dict(Counter(r['tutupan'] for r in ds_F2)),
        'unknown26_ai_proposals': dict(Counter(u['label_usulan_ai'] for u in unknown26_rows)),
        'anomalies_count': len(anomaly_audit),
        'gps_tracks': seq_info,
        'target_status': {
            'target_kelompok_100': 'TERPENUHI_STRUKTUR_101_MENUNGGU_KONFIRMASI_FOTO_MANUSIA' if len(ds_C) < 100 else 'TERPENUHI',
            'kekurangan_verifikasi_manusia_kelompok': max(0, 100 - len(ds_C)),
        },
    }

    (SURVEY_DIR / 'ringkasan-tahap4-1.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    build_excel_workbook(records, summary, SURVEY_DIR / 'keputusan-manual-privat.xlsx')
    build_photo_review_html(records, SURVEY_DIR / 'photo-review.html')

    print(
        f"Tahap 4.1 OK: A={len(ds_A)}, B={len(ds_B)}, C(manusia)={len(ds_C)}, D(admin BIG)={len(ds_D)}, "
        f"E(WP inklusif)={len(ds_E)}, F1(uji citra <=10m)={len(ds_F1)}, F2(homogen <=20m)={len(ds_F2)}, G(review)={len(ds_G)}"
    )
    print("  F1 classes:", summary['uji_citra_tier1_classes'])
    print("  F2 classes:", summary['uji_citra_tier2_classes'])
    print("  AI photo status:", summary['ai_photo_status_breakdown'])
    print("  26 unknown AI proposals:", summary['unknown26_ai_proposals'])
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Tahap 4.1 multi-dimensional survey validation')
    ap.parse_args()
    run_tahap4_1()
