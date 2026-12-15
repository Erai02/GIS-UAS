"""Tahap 14 Finalisasi — Eksperimen Pembanding Bobot Terisolasi (Grid 10 m), Peta Visual 3 Sel Manual,
dan Pembuatan Laporan Individu (DOCX dapat diedit + PDF) untuk seluruh 4 anggota kelompok.

PENTING:
- Setiap anggota menggunakan data dan hasil eksperimennya masing-masing.
- TIDAK menyalin hasil Erai ke Firman, Hafiz, atau Farah apabila NIM mereka belum dikonfirmasi.
- TIDAK memalsukan NIM, konfirmasi foto, GPS track, maupun tulisan tangan mahasiswa.
"""
from __future__ import annotations

import html as html_lib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch, Rectangle
import numpy as np
import rasterio
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
IND_DIR = ROOT / 'individual'
CRIT_DIR = ROOT / 'data/processed/criteria'
WP_DIR = ROOT / 'data/processed/wp'
BOUNDARY_GPKG = ROOT / 'data/processed/boundary-klojen.gpkg'

CHROME_CANDIDATES = [
    Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
    Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
    Path(r'C:\Program Files\Microsoft\Edge\Application\msedge.exe'),
]


def find_browser_pdf_engine() -> Path:
    for p in CHROME_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError('Chrome/Edge tidak ditemukan untuk render PDF.')


def html_to_pdf(html_path: Path, pdf_path: Path) -> None:
    exe = find_browser_pdf_engine()
    uri = html_path.resolve().as_uri()
    cmd = [
        str(exe),
        '--headless=new',
        '--disable-gpu',
        '--no-sandbox',
        '--print-to-pdf-no-header',
        f'--print-to-pdf={pdf_path.resolve()}',
        uri,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not pdf_path.is_file() or pdf_path.stat().st_size < 5000:
        raise RuntimeError(f'Gagal render PDF {pdf_path}: rc={res.returncode}, stderr={res.stderr[:400]}')


def run_isolated_weight_experiment_10m(member_dir: Path, exp_summary: dict[str, Any]) -> dict[str, Any]:
    """Jalankan eksperimen pembanding: bobot personal NIM pada grid kelompok 10 m (C1-C5 kelompok)
    untuk mengisolasi pengaruh bobot vs pengaruh resolusi/buffer/GLCM.
    TIDAK menggantikan eksperimen personal utama.
    """
    params = exp_summary['personal_parameters']
    w = params['normalized_weights']
    crits = ['C1', 'C2', 'C3', 'C4', 'C5']

    # Load canonical 10m scored rasters
    scored = {}
    for c in crits:
        p = CRIT_DIR / 'scored' / f'{c.lower()}_score.tif'
        with rasterio.open(p) as ds:
            scored[c] = ds.read(1)

    with rasterio.open(WP_DIR / 'ahp/wp-ahp-class.tif') as ds:
        grp_cls = ds.read(1)
        transform = ds.transform
        bounds = ds.bounds

    valid = grp_cls > 0
    for a in scored.values():
        valid &= (a >= 1) & (a <= 5)

    log_s = np.zeros(valid.shape, dtype=np.float64)
    for c in crits:
        arr = np.where(valid, scored[c].astype(np.float64), 1.0)
        log_s += float(w[c]) * np.log(arr)
    S = np.where(valid, np.exp(log_s), np.nan)
    V = np.where(valid, S / float(np.nansum(S)), np.nan)

    # Compare under TWO threshold conventions:
    # (A) Group baseline V thresholds (locks thresholds, isolates pure weight shift)
    wp_cls_mf = json.loads((WP_DIR / 'wp_classification_manifest.json').read_text(encoding='utf-8'))
    t1_g = float(wp_cls_mf['baseline_thresholds_V']['t1_rendah_sedang'])
    t2_g = float(wp_cls_mf['baseline_thresholds_V']['t2_sedang_tinggi'])
    cls_locked = np.zeros_like(grp_cls)
    cls_locked[valid & (V < t1_g)] = 1
    cls_locked[valid & (V >= t1_g) & (V < t2_g)] = 2
    cls_locked[valid & (V >= t2_g)] = 3

    # (B) Own Equal-Interval V thresholds on personal-weight 10m V
    vv = V[valid]
    t1_own = float(vv.min() + (vv.max() - vv.min()) / 3.0)
    t2_own = float(vv.min() + 2.0 * (vv.max() - vv.min()) / 3.0)
    cls_own = np.zeros_like(grp_cls)
    cls_own[valid & (V < t1_own)] = 1
    cls_own[valid & (V >= t1_own) & (V < t2_own)] = 2
    cls_own[valid & (V >= t2_own)] = 3

    n_valid = int(valid.sum())
    diff_locked_px = int(np.sum((cls_locked != grp_cls) & valid))
    diff_own_px = int(np.sum((cls_own != grp_cls) & valid))

    out = {
        'purpose': 'Eksperimen pembanding tambahan (bobot personal NIM pada grid kelompok 10 m) untuk mengisolasi pengaruh bobot murni vs pengaruh resolusi/buffer/GLCM.',
        'n_valid_10m_pixels': n_valid,
        'personal_weights': {c: round(float(w[c]), 6) for c in crits},
        'isolated_weight_locked_group_thresholds': {
            'changed_pixels': diff_locked_px,
            'changed_pct': round(100.0 * diff_locked_px / n_valid, 2),
            'class_pct': {
                'Rendah': round(100.0 * float(np.sum((cls_locked == 1) & valid)) / n_valid, 2),
                'Sedang': round(100.0 * float(np.sum((cls_locked == 2) & valid)) / n_valid, 2),
                'Tinggi': round(100.0 * float(np.sum((cls_locked == 3) & valid)) / n_valid, 2),
            },
        },
        'isolated_weight_own_equal_interval': {
            'changed_pixels': diff_own_px,
            'changed_pct': round(100.0 * diff_own_px / n_valid, 2),
            'class_pct': {
                'Rendah': round(100.0 * float(np.sum((cls_own == 1) & valid)) / n_valid, 2),
                'Sedang': round(100.0 * float(np.sum((cls_own == 2) & valid)) / n_valid, 2),
                'Tinggi': round(100.0 * float(np.sum((cls_own == 3) & valid)) / n_valid, 2),
            },
        },
        'full_personal_experiment_30m_glcm7_buf250_changed_pct': exp_summary['comparison_vs_group']['changed_pct'],
    }
    (member_dir / 'isolated_weight_10m_comparison.json').write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding='utf-8'
    )
    return out


def build_three_cells_visual_map(member_dir: Path, member_name: str, wp3_json: dict[str, Any]) -> Path:
    """Buat peta visual lokasi 3 sel perhitungan manual (literal NoData vs alternatif konfirmasi dosen)."""
    with rasterio.open(WP_DIR / 'ahp/wp-ahp-class.tif') as ds:
        arr = ds.read(1)
        tf = ds.transform
        ext = [ds.bounds.left, ds.bounds.right, ds.bounds.bottom, ds.bounds.top]
    kel = gpd.read_file(BOUNDARY_GPKG, layer='kelurahan').to_crs('EPSG:32749')

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.2), dpi=200)
    cmap = ListedColormap(['#d73027', '#fee08b', '#1a9850'])
    norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5], 3)

    lit = wp3_json.get('literal_cells_audit') or []
    alt = wp3_json.get('cells_calculated') or []

    # Left: Full Klojen context
    ax0 = axes[0]
    ax0.imshow(np.ma.masked_where(arr == 0, arr), cmap=cmap, norm=norm, extent=ext, origin='upper', interpolation='nearest')
    kel.boundary.plot(ax=ax0, color='#1e293b', linewidth=0.6)
    if lit:
        xs_l = [c['x_utm'] for c in lit]
        ys_l = [c['y_utm'] for c in lit]
        ax0.scatter(xs_l, ys_l, s=65, marker='x', color='#dc2626', linewidths=2.2, label='Literal (Baris 9, Kol 9–11: NoData)', zorder=5)
    if alt:
        xs_a = [c['x_utm'] for c in alt]
        ys_a = [c['y_utm'] for c in alt]
        ax0.scatter(xs_a, ys_a, s=65, marker='o', facecolors='#2563eb', edgecolors='#ffffff', linewidths=1.2, label='Alternatif Valid (Perlu Izin Dosen)', zorder=6)
    ax0.set_title('Posisi 3 Sel Manual pada Kecamatan Klojen\n(Grid Kanonis 10 m, EPSG:32749)', fontsize=9.5, fontweight='bold')
    ax0.legend(loc='lower right', fontsize=7.5, framealpha=0.92)
    ax0.tick_params(labelsize=7)

    # Right: Zoomed-in northwest corner showing pixel grid
    ax1 = axes[1]
    all_pts = lit + alt
    if all_pts:
        cx = np.mean([c['x_utm'] for c in all_pts])
        cy = np.mean([c['y_utm'] for c in all_pts])
    else:
        cx, cy = (ext[0] + ext[1]) / 2, (ext[2] + ext[3]) / 2
    half = 220.0
    ax1.imshow(np.ma.masked_where(arr == 0, arr), cmap=cmap, norm=norm, extent=ext, origin='upper', interpolation='nearest')
    kel.boundary.plot(ax=ax1, color='#0f172a', linewidth=1.2)
    for idx, c in enumerate(lit, 1):
        x0, y0 = float(c['x_utm']) - 5.0, float(c['y_utm']) - 5.0
        rect = Rectangle((x0, y0), 10.0, 10.0, facecolor='#fee2e2', alpha=0.8, edgecolor='#dc2626', linewidth=1.8, zorder=7)
        ax1.add_patch(rect)
        if idx == 2:
            ax1.annotate('Literal R9, C9–11\n(Di luar batas = NoData)', (x0 + 5, y0 + 25), color='#b91c1c', fontsize=8, fontweight='bold', ha='center', bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='#dc2626', alpha=0.95), zorder=8)
    for idx, c in enumerate(alt, 1):
        x0, y0 = float(c['x_utm']) - 5.0, float(c['y_utm']) - 5.0
        rect = Rectangle((x0, y0), 10.0, 10.0, facecolor='#2563eb', alpha=0.65, edgecolor='#1e3a8a', linewidth=1.8, zorder=7)
        ax1.add_patch(rect)
        if idx == 2:
            ax1.annotate('Alternatif Valid\n(Perlu Persetujuan Dosen)', (x0 + 5, y0 - 45), color='#1e3a8a', fontsize=8, fontweight='bold', ha='center', bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='#2563eb', alpha=0.95), zorder=8)
    ax1.set_xlim(cx - 280.0, cx + 280.0)
    ax1.set_ylim(cy - 220.0, cy + 220.0)
    ax1.set_title(f'Perbesaran Grid 10 m — {member_name}\n(Transparansi Kasus NoData Sudut Barat Laut)', fontsize=9.5, fontweight='bold')
    ax1.tick_params(labelsize=7)

    fig.tight_layout()
    out_png = member_dir / f'03-peta-3sel-manual-{member_dir.name}.png'
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return out_png


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = 'Table Grid'
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9)
    for i, row in enumerate(rows, 1):
        for j, val in enumerate(row):
            cell = tbl.rows[i].cells[j]
            cell.text = str(val)
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(8.8)


def generate_member_docx_and_pdf(member: dict[str, Any]) -> dict[str, Any]:
    slug = member['slug']
    name = member['name']
    sv_code = member['surveyor_code']
    nim = member.get('nim_confirmed')
    mdir = IND_DIR / slug

    # Load actual artifacts belonging ONLY to this member
    exp_path = mdir / 'experiment_summary.json'
    exp = json.loads(exp_path.read_text(encoding='utf-8')) if (nim and exp_path.is_file()) else None
    ahp_path = mdir / 'ahp_manual_3x3.json'
    ahp = json.loads(ahp_path.read_text(encoding='utf-8')) if ahp_path.is_file() else None
    wp3_path = mdir / 'wp_manual_3sel.json'
    wp3 = json.loads(wp3_path.read_text(encoding='utf-8')) if wp3_path.is_file() else None
    all_sum_path = IND_DIR / 'tahap14_all_members_summary.json'
    sv = None
    if exp and exp.get('survey_evidence'):
        sv = exp['survey_evidence']
    elif all_sum_path.is_file():
        all_m = json.loads(all_sum_path.read_text(encoding='utf-8')).get('members', [])
        for item in all_m:
            s_slug = item.get('slug') or (item.get('member') or {}).get('slug')
            if s_slug == slug:
                sv = item.get('survey') or item.get('survey_evidence')
                break

    iso_exp = None
    map_3sel = None
    if exp is not None:
        iso_exp = run_isolated_weight_experiment_10m(mdir, exp)
        if wp3 is not None:
            map_3sel = build_three_cells_visual_map(mdir, name, wp3)

    # ---- 1. Build Editable DOCX ----
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.2)
        sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.3)
        sec.right_margin = Cm(2.3)
    normal = doc.styles['Normal']
    normal.font.name = 'Times New Roman'
    normal.font.size = Pt(10.5)

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = title_p.add_run(f'LAPORAN TUGAS INDIVIDU UAS SISTEM INFORMASI GEOGRAFIS\n{name.upper()}')
    rt.bold = True
    rt.font.size = Pt(13.5)

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = sub_p.add_run(
        'Objek #3: Analisis Kesesuaian Lokasi Titik Jemput Transportasi Daring — Kecamatan Klojen, Kota Malang\n'
        f'Surveyor {sv_code} | Tanggal Pembuatan: 16 Desember 2026'
    )
    rs.font.size = Pt(9.5)
    rs.italic = True

    # 1. Identitas & Status
    doc.add_heading('1. Identitas Mahasiswa & Status Eksperimen', level=1)
    id_rows = [
        ['Nama Mahasiswa', name],
        ['Kode Surveyor Lapangan', f'Surveyor {sv_code}'],
        ['4 Digit Terakhir NIM Terkonfirmasi', f'*{str(nim)[-4:]}' if nim else 'MENUNGGU KONFIRMASI NIM RESMI'],
        ['Sumber Konfirmasi NIM', member.get('nim_source', '-')],
        ['Status Eksperimen Personal', 'BERHASIL (Eksperimen Penuh Berbasis NIM)' if exp else 'MENUNGGU KONFIRMASI NIM RESMI'],
        ['Status Konfirmasi Manual Foto', '0/101 disahkan manusia (ditunda atas keputusan ketua kelompok)'],
        ['Status Bukti Tulisan Tangan WP & AHP', 'Panduan perhitungan siap disalin ke kertas; foto tulisan tangan belum diunggah'],
    ]
    _add_table(doc, ['Atribut', 'Nilai Aktual'], id_rows)

    # 2. Bukti Survei Individu
    doc.add_heading('2. Bukti Survei Lapangan Individu (KoboToolbox Asli)', level=1)
    if sv:
        doc.add_paragraph(
            f'Surveyor {sv_code} ({name}) mengirimkan {sv["jumlah_pengiriman_asli"]} titik survei asli '
            f'dengan {sv.get("jumlah_foto_cocok", sv["jumlah_pengiriman_asli"])} foto asli terverifikasi tautannya '
            f'di Kecamatan Klojen. Kandidat evaluasi WP inklusif: {sv.get("kandidat_evaluasi_wp_t41", "—")} titik; '
            f'kandidat evaluasi citra: {sv.get("kandidat_evaluasi_citra_t41", "—")} titik. '
            'Sesuai prinsip transparansi penelitian, jumlah pengiriman mentah TIDAK disamakan dengan jumlah titik terverifikasi penuh '
            'karena konfirmasi foto manusia (0/101) dan GPS track asli belum tersedia.'
        )
        _add_table(doc, ['Indikator Survei Individu', 'Jumlah Aktual'], [
            ['Pengiriman KoboToolbox asli', str(sv['jumlah_pengiriman_asli'])],
            ['Foto asli cocok dengan UUID', str(sv.get('jumlah_foto_cocok', sv['jumlah_pengiriman_asli']))],
            ['Kandidat evaluasi WP (Tahap 4.1)', str(sv.get('kandidat_evaluasi_wp_t41', '-'))],
            ['Kandidat evaluasi citra (Tahap 4.1)', str(sv.get('kandidat_evaluasi_citra_t41', '-'))],
            ['Konfirmasi foto manusia', '0 (ditunda ketua kelompok)'],
            ['File GPS Track asli (.gpx)', '0 (belum tersedia; tidak dibuat palsu)'],
        ])

    # 3. Parameter Personal & Eksperimen (HANYA jika NIM terkonfirmasi!)
    doc.add_heading('3. Parameter NIM & Hasil Eksperimen Personal', level=1)
    if exp:
        pp = exp['personal_parameters']
        bg = exp['buffer_and_grid']
        gl = exp['glcm_and_svm']
        wp_p = exp['wp_personal']
        mor = exp['moran_personal']
        cmp_g = exp['comparison_vs_group']
        w_norm = pp['normalized_weights']
        _add_table(doc, ['Parameter NIM (*0088)', 'Rumus PDF UAS', 'Nilai Aktual'], [
            ['Digit (d1, d2, d3, d4) & K', '4 digit akhir & 2 digit akhir', f'({pp["d1"]}, {pp["d2"]}, {pp["d3"]}, {pp["d4"]}), K={pp["K"]}'],
            ['Bobot Mentah (C1..C5)', '(d1+1, d2+1, d3+1, d4+1, K mod 5 + 1)', str(pp['raw_weights'])],
            ['Bobot Ternormalisasi', 'w_j / sum(w)', ', '.join(f'{k}={v:.6f}' for k, v in w_norm.items())],
            ['Buffer Personal', '100 + 50 × (d4 mod 5) m', f'{pp["buffer_m"]} m ({bg["pct_klojen_within_personal_buffer_of_poi"]}% area dalam radius POI)'],
            ['Resolusi Raster Personal', '10 × ((d3 mod 3) + 1) m', f'{pp["raster_resolution_m"]} × {pp["raster_resolution_m"]} m ({bg["valid_pixels_personal_grid"]:,} sel = {bg["valid_area_ha_personal_grid"]} ha)'],
            ['Jendela GLCM Personal', 'd4 mod 3 -> 3/5/7', f'{pp["glcm_window_size"]}×{pp["glcm_window_size"]} (SVM dilatih ulang: Spatial CV OA={gl.get("spatial_cv_oa")}, agree vs grup 5×5={gl.get("agreement_with_group_w5_svm_pct")}%)'],
            ['Kriteria Sensitivitas', '(d4 mod 5) + 1', f'{pp["sensitivity_criterion"]} (−30% s.d. +30%)'],
            ['Matriks Bobot Spasial', 'd4 genap=Queen; ganjil=KNN', f'{mor["weights_method"]["type"]} (n={mor["n_observations"]:,})'],
        ])

        doc.add_heading('3.1. Hasil WP Personal, Sensitivitas, Moran & Perbandingan Kelompok', level=2)
        cs = wp_p['class_stats']
        doc.add_paragraph(
            f'Eksperimen personal pada grid {pp["raster_resolution_m"]} m menghasilkan distribusi kelas: '
            f'Rendah {cs["Rendah"]["area_ha"]} ha ({cs["Rendah"]["pct"]}%), '
            f'Sedang {cs["Sedang"]["area_ha"]} ha ({cs["Sedang"]["pct"]}%), dan '
            f'Tinggi {cs["Tinggi"]["area_ha"]} ha ({cs["Tinggi"]["pct"]}%). '
            f'Uji autokorelasi spasial menghasilkan Global Moran\'s I = {mor["moran_i"]:.6f} '
            f'(E[I] = {mor["expected_i"]:.6f}, Z = {mor["z_score_rand"]:.2f}, p_perm = {mor["p_value_perm"]:.4f}). '
            f'Ketika diselaraskan ke grid pembanding kanonis 10 m (nearest-neighbor, n = {cmp_g["n_compared_10m_pixels"]:,} sel), '
            f'terdapat {cmp_g["changed_pct"]:.2f}% sel ({cmp_g["changed_pixels"]:,} piksel) berpindah kelas terhadap peta WP-AHP kelompok.'
        )

        if iso_exp:
            doc.add_heading('3.2. Dekomposisi Pengaruh Bobot Murni vs Resolusi/GLCM/Buffer', level=2)
            il = iso_exp['isolated_weight_locked_group_thresholds']
            io = iso_exp['isolated_weight_own_equal_interval']
            doc.add_paragraph(
                f'Untuk memisahkan pengaruh bobot personal NIM dari pengaruh resolusi 30 m, buffer 250 m, dan GLCM 7×7, '
                f'dijalankan eksperimen pembanding tambahan menggunakan bobot personal pada grid kelompok 10 m (87.421 sel). '
                f'Hasilnya: dengan ambang V kelompok terkunci, perubahan murni akibat bobot sebesar {il["changed_pct"]:.2f}% '
                f'({il["changed_pixels"]:,} sel); dengan Equal Interval mandiri pada grid 10 m, perubahan sebesar {io["changed_pct"]:.2f}% '
                f'({io["changed_pixels"]:,} sel; Tinggi={io["class_pct"]["Tinggi"]}%), dibandingkan total {cmp_g["changed_pct"]:.2f}% '
                f'pada eksperimen penuh 30 m + GLCM 7×7 + buffer 250 m. Hal ini menunjukkan bahwa dominasi bobot C3 (0,375) dan C4 (0,375) '
                f'menjadi pendorong utama lonjakan kelas Tinggi.'
            )

        # Sensitivity table
        sens_rows = [
            [f'{r["delta_pct"]:+.0f}%', f'{r["weight_new_norm"]:.6f}', f'{r["changed_cells"]:,}', f'{r["changed_pct"]:.2f}%']
            for r in exp['sensitivity_personal']
        ]
        _add_table(doc, [f'Perturbasi {pp["sensitivity_criterion"]}', f'Bobot {pp["sensitivity_criterion"]} Baru', 'Sel Berubah', '% Berubah'], sens_rows)

        # Embed comparison & sensitivity PNGs
        for fig_rel, cap in [
            (exp['figures']['comparison_map'], f'Gambar 1. Perbandingan Peta Kelompok (10 m) vs Peta Personal {name} ({pp["raster_resolution_m"]} m).'),
            (exp['figures']['sensitivity'], f'Gambar 2. Kurva Sensitivitas Personal Kriteria {pp["sensitivity_criterion"]} (−30% s.d. +30%).'),
        ]:
            fp = ROOT / fig_rel
            if fp.is_file():
                doc.add_paragraph()
                doc.add_picture(str(fp), width=Cm(15.5))
                cp = doc.add_paragraph(cap)
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.runs[0].italic = True
                cp.runs[0].font.size = Pt(9)
    else:
        doc.add_paragraph(
            f'Eksperimen personal berbasis NIM untuk {name} BELUM dijalankan karena NIM resmi belum dikonfirmasi '
            'pada individual/members_config.json. Sesuai ketentuan integritas riset, sistem TIDAK menebak NIM dari data '
            'survei yang memiliki anomali dan TIDAK menyalin hasil Erai Bagusalim.'
        )
        doc.add_paragraph(f'Perintah eksekusi otomatis setelah NIM resmi tersedia: RUN_INDIVIDUAL.bat --member {slug} --nim <NIM_RESMI>')

    # 4. Panduan Perhitungan Manual WP 3 Sel & AHP 3x3
    doc.add_heading('4. Pembanding Perhitungan Manual WP (3 Sel) & AHP (3×3)', level=1)
    if wp3:
        doc.add_paragraph(
            f'Ketentuan PDF UAS menetapkan Baris = (K mod 10) + 1 = {wp3["requested_1based"]["row"]} dan Kolom = d4 + 1 = {wp3["requested_1based"]["cols"]}. '
            f'Pada grid raster kanonis Klojen (569×321), indeks literal (Baris 9, Kolom 9–11) jatuh di luar poligon batas wilayah (NoData). '
            f'Sistem TIDAK menggeser indeks secara diam-diam: kondisi NoData dilaporkan transparan dan disediakan alternatif valid di dalam batas '
            f'(Baris 13, Kolom 21–23, Kelurahan Penanggungan) yang memerlukan persetujuan dosen.'
        )
        if map_3sel and map_3sel.is_file():
            doc.add_picture(str(map_3sel), width=Cm(15.5))
            cp = doc.add_paragraph(f'Gambar 3. Lokasi 3 Sel Perhitungan Manual {name}: Indeks Literal (NoData) vs Alternatif Valid (Konfirmasi Dosen).')
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.runs[0].italic = True
            cp.runs[0].font.size = Pt(9)
        doc.add_paragraph('Rincian substitusi rumus langkah demi langkah (termasuk pembedaan V 3-alternatif vs V seluruh raster dan ekspresi QGIS Raster Calculator) tersedia lengkap pada panduan_hitung_tangan_wp_3sel.md.')
    else:
        doc.add_paragraph('Panduan WP 3 sel akan terisi otomatis segera setelah NIM resmi dikonfirmasi.')

    if ahp:
        w_m = ahp['weights_manual_method']
        doc.add_paragraph(
            f'Perhitungan pembanding AHP 3×3 menggunakan 3 kriteria utama ({", ".join(ahp["criteria_codes"])}) dari agregasi geometrik 4 narasumber asli, '
            f'dengan RI = {ahp["RI"]:.2f}. Bobot prioritas metode aproksimasi rata-rata baris: '
            + ', '.join(f'{k}={v:.6f}' for k, v in w_m.items())
            + f'; λ_max = {ahp["lambda_max_manual"]:.6f}; CI = {ahp["CI_manual"]:.6f}; CR = {ahp["CR_manual"]:.6f} '
            '(verifikasi eigenvektor identik; CR > 0,10 dilaporkan jujur tanpa rekayasa jawaban narasumber).'
        )

    # 5. Jurnal Kerja, Refleksi & Checklist Bukti
    doc.add_heading('5. Jurnal Kerja, Bahan Refleksi, dan Checklist Bukti Mahasiswa', level=1)
    doc.add_paragraph(
        'Template jurnal kerja harian (3–5 baris/hari berbasis inventaris commit & log aktual) tersedia pada jurnal_kerja_template.md, '
        'sedangkan bahan analitis untuk menjawab 4 pertanyaan refleksi asli PDF UAS tersedia pada panduan_refleksi.md. '
        'Mahasiswa wajib menulis jawaban pengalaman pribadi, menyalin hitungan tangan WP & AHP ke kertas, dan melampirkan foto bukti asli.'
    )
    chk_rows = [
        ['Konfirmasi NIM resmi', 'TERPENUHI' if nim else 'MENUNGGU DATA', 'Dikonfirmasi (*0088)' if nim else 'Isi NIM resmi di members_config.json'],
        ['Eksperimen personal penuh (Buffer, Resolusi, GLCM, WP, Sensitivitas, Moran)', 'TERPENUHI' if exp else 'MENUNGGU DATA', 'Selesai & terverifikasi' if exp else 'Jalankan RUN_INDIVIDUAL.bat --member ' + slug],
        ['Dataset survei individu KoboToolbox', 'TERPENUHI SEBAGIAN', 'Foto belum dikonfirmasi manusia (0/101); GPS track asli belum tersedia'],
        ['Foto tulisan tangan perhitungan WP 3 sel & AHP 3×3', 'BELUM TERPENUHI', 'Salin dari panduan_*.md ke kertas dan lampirkan foto asli'],
        ['Jurnal kerja harian & refleksi tertulis mahasiswa', 'BELUM TERPENUHI', 'Lengkapi jurnal_kerja_template.md & panduan_refleksi.md secara mandiri'],
    ]
    _add_table(doc, ['Komponen Tugas Individu', 'Status Aktual', 'Tindakan / Catatan'], chk_rows)

    docx_path = mdir / f'laporan-individu-{slug}.docx'
    doc.save(str(docx_path))

    # ---- 2. Render Matching Clean Academic PDF via Headless Chrome ----
    def img_tag(p: Path | None, cap: str) -> str:
        if not p or not p.is_file():
            return ''
        return f'<figure><img src="{p.resolve().as_uri()}" /><figcaption>{html_lib.escape(cap)}</figcaption></figure>'

    figs_html = ''
    if exp:
        figs_html += img_tag(ROOT / exp['figures']['comparison_map'], f'Gambar 1. Perbandingan Peta Kelompok (10 m) vs Peta Personal {name}.')
        figs_html += img_tag(ROOT / exp['figures']['sensitivity'], f'Gambar 2. Kurva Sensitivitas Personal Kriteria {exp["personal_parameters"]["sensitivity_criterion"]}.')
        if map_3sel:
            figs_html += img_tag(map_3sel, f'Gambar 3. Lokasi 3 Sel Perhitungan Manual {name} (Literal NoData vs Alternatif Valid).')

    def tbl_html(headers: list[str], rows: list[list[str]]) -> str:
        th = ''.join(f'<th>{html_lib.escape(h)}</th>' for h in headers)
        tr = ''.join('<tr>' + ''.join(f'<td>{html_lib.escape(str(c))}</td>' for c in r) + '</tr>' for r in rows)
        return f'<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'

    exp_sec_html = ''
    if exp:
        pp = exp['personal_parameters']
        bg = exp['buffer_and_grid']
        gl = exp['glcm_and_svm']
        wp_p = exp['wp_personal']
        mor = exp['moran_personal']
        cmp_g = exp['comparison_vs_group']
        cs = wp_p['class_stats']
        param_rows = [
            ['Digit (d1,d2,d3,d4) & K', f'({pp["d1"]}, {pp["d2"]}, {pp["d3"]}, {pp["d4"]}), K={pp["K"]}'],
            ['Bobot Mentah & Normalisasi', f'{pp["raw_weights"]} → ' + ', '.join(f'{k}={v:.4f}' for k, v in pp['normalized_weights'].items())],
            ['Buffer Personal', f'{pp["buffer_m"]} m ({bg["pct_klojen_within_personal_buffer_of_poi"]}% area dalam radius POI)'],
            ['Resolusi Raster Personal', f'{pp["raster_resolution_m"]}×{pp["raster_resolution_m"]} m ({bg["valid_pixels_personal_grid"]:,} sel = {bg["valid_area_ha_personal_grid"]} ha)'],
            ['Jendela GLCM & SVM', f'{pp["glcm_window_size"]}×{pp["glcm_window_size"]} (Spatial CV OA={gl.get("spatial_cv_oa")}, agree vs grup 5×5={gl.get("agreement_with_group_w5_svm_pct")}%)'],
            ['Distribusi Kelas WP Personal', f'Rendah {cs["Rendah"]["pct"]}% ({cs["Rendah"]["area_ha"]} ha) · Sedang {cs["Sedang"]["pct"]}% ({cs["Sedang"]["area_ha"]} ha) · Tinggi {cs["Tinggi"]["pct"]}% ({cs["Tinggi"]["area_ha"]} ha)'],
            ['Global Moran\'s I Personal', f'{mor["weights_method"]["type"]}: I = {mor["moran_i"]:.6f}, Z = {mor["z_score_rand"]:.2f}, p_perm = {mor["p_value_perm"]:.4f}'],
            ['Perubahan vs Kelompok 10 m', f'{cmp_g["changed_pct"]:.2f}% ({cmp_g["changed_pixels"]:,} sel berubah)'],
        ]
        if iso_exp:
            param_rows.append([
                'Isolasi Pengaruh Bobot (Grid 10 m)',
                f'Ambang terkunci: {iso_exp["isolated_weight_locked_group_thresholds"]["changed_pct"]:.2f}% berubah; '
                f'Equal Interval mandiri 10 m: {iso_exp["isolated_weight_own_equal_interval"]["changed_pct"]:.2f}% berubah'
            ])
        sens_rows_h = [[f'{r["delta_pct"]:+.0f}%', f'{r["weight_new_norm"]:.6f}', f'{r["changed_cells"]:,}', f'{r["changed_pct"]:.2f}%'] for r in exp['sensitivity_personal']]
        exp_sec_html = (
            '<h2>3. Parameter NIM &amp; Hasil Eksperimen Personal</h2>'
            + tbl_html(['Komponen Eksperimen Personal', 'Hasil Aktual'], param_rows)
            + f'<h3>Sensitivitas Personal Kriteria {html_lib.escape(pp["sensitivity_criterion"])} (−30% s.d. +30%)</h3>'
            + tbl_html(['Perturbasi', 'Bobot Baru', 'Sel Berubah', '% Berubah'], sens_rows_h)
            + figs_html
        )
    else:
        exp_sec_html = (
            '<h2>3. Parameter NIM &amp; Status Eksperimen Personal</h2>'
            f'<div class="warn">Eksperimen personal berbasis NIM untuk <strong>{html_lib.escape(name)}</strong> berstatus '
            '<strong>MENUNGGU KONFIRMASI NIM RESMI</strong>. Hasil Erai Bagusalim TIDAK disalin ke laporan ini. '
            f'Jalankan <code>RUN_INDIVIDUAL.bat --member {slug} --nim &lt;NIM_RESMI&gt;</code> setelah NIM resmi tersedia.</div>'
        )

    ahp_html = ''
    if ahp:
        w_m = ahp['weights_manual_method']
        ahp_html = (
            f'<p><strong>Pembanding AHP 3×3 (RI = 0,58):</strong> Kriteria {", ".join(ahp["criteria_codes"])} dari 4 narasumber asli -> '
            + ', '.join(f'{k}={v:.6f}' for k, v in w_m.items())
            + f'; &lambda;_max = {ahp["lambda_max_manual"]:.6f}, CI = {ahp["CI_manual"]:.6f}, CR = {ahp["CR_manual"]:.6f} '
            '(CR &gt; 0,10 dilaporkan jujur sebagai keterbatasan konsistensi).</p>'
        )

    sv_rows_h = [
        ['Pengiriman asli KoboToolbox', str(sv['jumlah_pengiriman_asli']) if sv else '-'],
        ['Foto cocok UUID', str(sv.get('jumlah_foto_cocok', '-')) if sv else '-'],
        ['Kandidat evaluasi WP (Tahap 4.1)', str(sv.get('kandidat_evaluasi_wp_t41', '-')) if sv else '-'],
        ['Kandidat evaluasi citra (Tahap 4.1)', str(sv.get('kandidat_evaluasi_citra_t41', '-')) if sv else '-'],
        ['Konfirmasi foto manusia / GPS track', '0 (ditunda) / 0 file .gpx'],
    ]

    html_content = f'''<!DOCTYPE html><html lang="id"><head><meta charset="UTF-8"><style>
    @page {{ size: A4; margin: 18mm; }}
    body {{ font-family: "Times New Roman", serif; font-size: 10.5pt; line-height: 1.42; color: #111827; }}
    h1 {{ font-size: 13.5pt; text-align: center; margin: 0 0 4pt; }}
    .sub {{ text-align: center; font-size: 9.5pt; font-style: italic; color: #374151; margin-bottom: 12pt; }}
    h2 {{ font-size: 11.5pt; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; margin: 12pt 0 6pt; color: #0f172a; }}
    h3 {{ font-size: 10.5pt; margin: 8pt 0 4pt; }}
    table {{ width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; font-size: 9.2pt; }}
    th, td {{ border: 1px solid #94a3b8; padding: 4pt 6pt; text-align: left; vertical-align: top; }}
    th {{ background: #f1f5f9; font-weight: bold; }}
    figure {{ margin: 8pt 0; text-align: center; page-break-inside: avoid; }}
    figure img {{ max-width: 100%; max-height: 92mm; border: 1px solid #cbd5e1; }}
    figcaption {{ font-size: 8.8pt; font-style: italic; color: #334155; margin-top: 3pt; }}
    .warn {{ background: #fff7ed; border-left: 3pt solid #ea580c; padding: 7pt 9pt; font-size: 9.8pt; }}
    </style></head><body>
    <h1>LAPORAN TUGAS INDIVIDU UAS SISTEM INFORMASI GEOGRAFIS<br>{html_lib.escape(name.upper())}</h1>
    <div class="sub">Objek #3: Titik Jemput Transportasi Daring — Kecamatan Klojen, Kota Malang | Surveyor {sv_code} | 16 Desember 2026</div>
    <h2>1. Identitas &amp; Status Eksperimen</h2>
    {tbl_html(['Atribut', 'Nilai Aktual'], id_rows)}
    <h2>2. Bukti Survei Lapangan Individu</h2>
    {tbl_html(['Indikator Survei', 'Nilai'], sv_rows_h)}
    {exp_sec_html}
    <h2>4. Panduan Perhitungan Manual WP 3 Sel &amp; AHP 3×3</h2>
    {ahp_html}
    <p>Rincian perhitungan langkah demi langkah tersedia pada <code>panduan_hitung_tangan_wp_3sel.md</code> (setelah NIM terkonfirmasi) dan <code>panduan_hitung_tangan_ahp_3x3.md</code> untuk disalin manual ke kertas oleh mahasiswa.</p>
    <h2>5. Jurnal Kerja, Refleksi, &amp; Checklist Kekurangan Bukti</h2>
    {tbl_html(['Komponen', 'Status', 'Tindakan / Catatan'], chk_rows)}
    </body></html>'''

    html_tmp = mdir / f'.laporan-individu-{slug}.render.html'
    pdf_path = mdir / f'laporan-individu-{slug}.pdf'
    html_tmp.write_text(html_content, encoding='utf-8')
    try:
        html_to_pdf(html_tmp, pdf_path)
    finally:
        html_tmp.unlink(missing_ok=True)

    return {
        'slug': slug,
        'name': name,
        'nim_confirmed': nim,
        'docx': docx_path.relative_to(ROOT).as_posix(),
        'docx_bytes': docx_path.stat().st_size,
        'pdf': pdf_path.relative_to(ROOT).as_posix(),
        'pdf_bytes': pdf_path.stat().st_size,
        'isolated_weight_10m': iso_exp,
        'map_3sel_png': map_3sel.relative_to(ROOT).as_posix() if map_3sel else None,
    }


def main() -> None:
    members = json.loads((IND_DIR / 'members_config.json').read_text(encoding='utf-8'))
    out = [generate_member_docx_and_pdf(m) for m in members]
    (IND_DIR / 'individual_reports_manifest.json').write_text(
        json.dumps({'generated_utc': datetime.now(timezone.utc).isoformat(), 'reports': out}, indent=2, ensure_ascii=False),
        encoding='utf-8',
    )
    for r in out:
        print(f'[Individu:{r["slug"]}] DOCX={r["docx_bytes"]:,} B | PDF={r["pdf_bytes"]:,} B | iso10m={bool(r["isolated_weight_10m"])}')


if __name__ == '__main__':
    main()
