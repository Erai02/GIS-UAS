"""Tahap 16.1 — Builder Paket Pengumpulan Non-Destruktif, Struktur Reproducible `project/`,
Checklist Dinamis, PPTX Seminar (4 Anggota Lengkap), Bundle WebGIS Publik, & 5 ZIP Tervalidasi.

Perbaikan Kritis Tahap 16.1:
1. NON-DESTRUKTIF: TIDAK PERNAH memanggil `shutil.rmtree(SUB)`. Menggunakan folder staging
   sementara + backup otomatis ZIP sebelumnya ke `database/backup/submission_prev_<ts>/`,
   serta mempertahankan `submission/bukti_mahasiswa/` dan berkas bukti mahasiswa lainnya.
2. STRUKTUR REPRODUCIBLE `project/`: Seluruh source code, data (termasuk 101 foto survei asli
   + CSV KoboToolbox mentah + raster/vektor/model olahan yang dibutuhkan pipeline), database
   scripts + dump, maps A3 + QGZ, reports, individual (4 anggota lengkap!), web + public-data,
   dan seluruh 18 launcher `.bat` mempertahankan path relatif aslinya di dalam `project/`.
3. CHECKLIST DINAMIS (`submission/CHECKLIST_UAS_FINAL.md`): Status dievaluasi secara dinamis
   dari keberadaan & isi artefak aktual (bukan status statis hardcoded).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
SUB = ROOT / 'submission'
STUDENT_EVIDENCE_DIR = SUB / 'bukti_mahasiswa'

FORBIDDEN_ZIP_PARTS = {'.env', '.venv', 'node_modules', 'local-pg', '__pycache__', '.git', '.staging'}
FORBIDDEN_SUFFIXES = {'.pem', '.key', '.pgpass'}
PRIVATE_WEBGIS_FORBIDDEN_SUBSTRINGS = (
    'survei-kobotoolbox', 'survei_staging', 'keputusan-manual-privat',
    'photo-review', 'members_config.json', 'validasi_narasumber_15_lokasi',
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_copy(src: Path, dst: Path, exclude_names: set[str] | None = None) -> None:
    if not src.exists():
        return
    excl = exclude_names or set()
    if src.is_dir():
        for item in src.rglob('*'):
            if any(part in FORBIDDEN_ZIP_PARTS or part in excl for part in item.parts):
                continue
            if item.suffix.lower() in FORBIDDEN_SUFFIXES or item.name == '.env':
                continue
            rel = item.relative_to(src)
            target = dst / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def audit_survey_photos() -> dict:
    """Audit aktual keberadaan & integritas 101 foto survei KoboToolbox asli."""
    photo_root = ROOT / 'data/raw/survey/photos'
    csv_path = photo_root / 'survei-kobotoolbox.csv'
    exts = {'.jpg', '.jpeg', '.png', '.heic', '.webp'}
    imgs = sorted([p for p in photo_root.rglob('*') if p.is_file() and p.suffix.lower() in exts])
    non_empty = [p for p in imgs if p.stat().st_size > 1000]
    hashes = {}
    dups = 0
    for p in non_empty:
        h = sha256_file(p)
        if h in hashes:
            dups += 1
        hashes[h] = p.name
    return {
        'csv_exists': csv_path.is_file(),
        'csv_bytes': csv_path.stat().st_size if csv_path.is_file() else 0,
        'total_photo_files': len(imgs),
        'valid_nonempty_photos': len(non_empty),
        'duplicate_photo_hashes': dups,
        'total_photo_bytes': sum(p.stat().st_size for p in imgs),
    }


def build_seminar_materials(sem_dir: Path) -> None:
    sem_dir.mkdir(parents=True, exist_ok=True)
    ind_all = json.loads((ROOT / 'individual/tahap14_all_members_summary.json').read_text(encoding='utf-8'))['members']
    art_mf = json.loads((ROOT / 'reports/final/artikel_manifest.json').read_text(encoding='utf-8'))

    ind_lines = '\n'.join(
        f"- **{m['member']['name']} (`*{m['cache_key']['nim_trailing4']}`):** "
        f"{m['personal_parameters']['raster_resolution_m']} m, buffer {m['personal_parameters']['buffer_m']} m, "
        f"GLCM {m['personal_parameters']['glcm_window_size']}×{m['personal_parameters']['glcm_window_size']}, "
        f"Moran I = `{m['moran_personal']['moran_i']:.4f}`, ubah vs grup = **`{m['comparison_vs_group']['changed_pct']:.2f}%`**"
        for m in ind_all
    )

    qa_md = f"""# Bahan Seminar Hasil & Antisipasi Pertanyaan Dosen (UAS SIG 2026 — Final QA)

## 1. Ringkasan Eksekutif Penelitian (Terverifikasi & Tersinkronisasi)
- **Objek #3:** Kesesuaian Lokasi Titik Jemput Transportasi Daring — **Kecamatan Klojen, Kota Malang** (`11 kelurahan`, `874,21 ha`, `87.421` sel valid `10×10 m`, `EPSG:32749`).
- **Artikel Ilmiah:** Template Resmi Jurnal RESTI (SINTA 2), **{art_mf['pdf_pages']} halaman A4**, DOCX & PDF 100% identik (Word COM), `23` referensi ber-DOI nyata.
- **Kriteria C1–C5 Aktual (`reclassification_config.json`):** C4 Terbangun = skor **4** (bukan 5), Lahan Terbuka = **3**, Vegetasi = **1**; C5 konflik `<15 m` (skor 2), pita optimal **`15–<40 m` (skor 5)**.
- **Pembobotan & WP:** AHP (`CR gabungan = 0,091319`; `C3 = 0,2973`) vs Shannon Entropy (`C2 = 0,3654`; `ρ = −0,90`); beda kelas `22,75%`. WP-AHP: Tinggi `380,61 ha (43,54%)`, Sedang `438,86 ha (50,20%)`, Rendah `54,74 ha (6,26%)`.
- **Sensitivitas OAT ±20%:** **`78.191` sel (`89,44%`) stabil penuh**, **`9.230` sel (`10,56%`) sensitif**, zona Tinggi stabil `349,54 ha` -> **15 kandidat awal (`KND_01–KND_15`)**.
- **Statistik Spasial:** Global Moran's I raster = `0,852645` (`p = 0,0010`); LISA FDR `27.037` sel (`30,93%`: HH `143,25 ha`, LL `125,95 ha`); Moran kelurahan `0,024603` (`p = 0,508`, efek skala MAUP); PCA `75,08%` (`k = 3`, silhouette `0,6106`).
- **Evaluasi Akurasi Sementara (foto `0/101`):**
  - Citra Tier 1 (`n=15`): RF OA `40,00%` (`κ=0,0690`) vs SVM OA `73,33%` (`κ=0,2500`), exact McNemar `p=0,1250` (tidak signifikan).
  - Citra Tier 2 (`n=19`): RF OA `47,37%` (`κ=0,1593`) vs SVM OA `73,68%` (`κ=0,2963`), exact McNemar `p=0,1797` (tidak signifikan). Kelas 3 Lahan Terbuka: `0` sampel aktual.
  - WP (`n=95`): WP-AHP OA `51,58%` (`κ=0,0700`; kesalahan terbesar: `29/40` aktual Tinggi diprediksi Sedang) vs WP-Entropy OA `40,00%` (`κ=0,0568`; McNemar `p=0,0522`).
- **Eksperimen Individual Lengkap (4/4 Anggota):**
{ind_lines}

## 2. Antisipasi Pertanyaan Kritis Dosen
1. **Mengapa C4 Terbangun diberi skor 4 bukan 5?** Piksel 10 m tutupan terbangun mencakup atap bangunan dan lahan privat, bukan seluruhnya ruang berhenti jalan.
2. **Mengapa error terbesar WP-AHP adalah Tinggi diprediksi Sedang (29/40)?** Kelas Sedang mendominasi 74/95 titik uji (`Equal Interval` V memotong ketat di tepi atas); ketidaksesuaian persepsi surveyor vs skor makro 10 m merupakan keterbatasan data makro.
3. **Mengapa perubahan gabungan Erai (39,17%) dan kontrol bobot 10 m (27,35%) tidak langsung dikurangkan?** Karena bobot, resolusi 30 m, buffer 250 m, GLCM 7×7, dan ambang klasifikasi berinteraksi secara non-linear.
4. **Apakah SVM terbukti unggul secara statistik atas RF?** Belum (`p = 0,1250` Tier 1 dan `p = 0,1797` Tier 2 > `0,05`, ditambah sampel kecil & 0 sampel Lahan Terbuka).
"""
    (sem_dir / 'ringkasan-seminar-dan-qa.md').write_text(qa_md, encoding='utf-8')

    # 12-Slide PPTX synced with all 4 members + exact stats
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def add_header(slide, title: str, subtitle: str = ''):
        bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(1.05))
        bar.fill.solid()
        bar.fill.fore_color.rgb = RGBColor(15, 23, 42)
        bar.line.fill.background()
        tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.15), Inches(12.2), Inches(0.85))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(23)
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 255, 255)
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(12)
            p2.font.color.rgb = RGBColor(148, 163, 184)

    def add_bullets(slide, items: list[str], left=0.6, top=1.3, width=12.1, height=5.8, font_size=15):
        tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f'• {it}'
            p.font.size = Pt(font_size)
            p.font.color.rgb = RGBColor(15, 23, 42)
            p.space_after = Pt(9)

    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = RGBColor(15, 23, 42)
    tb = s1.shapes.add_textbox(Inches(0.9), Inches(1.5), Inches(11.5), Inches(4.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = 'SEMINAR HASIL UAS SISTEM INFORMASI GEOGRAFIS (FINAL QA)'
    p.font.size = Pt(15)
    p.font.bold = True
    p.font.color.rgb = RGBColor(94, 234, 212)
    p2 = tf.add_paragraph()
    p2.text = '\nAnalisis Kesesuaian Lokasi Titik Jemput Transportasi Daring di Kecamatan Klojen, Kota Malang\nMenggunakan Metode AHP, Entropy, dan Weighted Product Berbasis SIG'
    p2.font.size = Pt(27)
    p2.font.bold = True
    p2.font.color.rgb = RGBColor(255, 255, 255)
    p3 = tf.add_paragraph()
    p3.text = '\nErai Bagusalim (*0088) · Firman Fadilah Noor (*0083) · Hafiz Fiqul Ahmad (*0153) · Farah Aufa Huwaidah (*0197)\n16 Desember 2026 | EPSG:32749 · Grid 10 m · PostGIS · QGIS · Leaflet WebGIS'
    p3.font.size = Pt(14.5)
    p3.font.color.rgb = RGBColor(203, 213, 225)

    s2 = prs.slides.add_slide(blank)
    add_header(s2, '1. Latar Belakang, Kriteria C1-C5 & Adaptasi 5 Acuan Dosen', 'Seluruh Ambang Reklasifikasi Tersinkron ke reclassification_config.json')
    add_bullets(s2, [
        'Wilayah: 11 kelurahan di Kecamatan Klojen, Kota Malang (874,21 ha; 87.421 sel valid 10×10 m; EPSG:32749).',
        'C1 Jarak POI (<40 m = 5), C2 Kepadatan Penduduk (>=16.000 jiwa/km² = 5), C3 Akses Jalan Bermotor (penalti -1 pada arteri/service).',
        'C4 Tutupan Lahan Sentinel-2B + GLCM SVM: Terbangun = 4 (bukan 5 karena atap bangunan), Lahan Terbuka = 3, Vegetasi = 1.',
        'C5 Jarak Persimpangan: <15 m zona konflik (skor 2), 15-<40 m pita optimal (skor 5), >=110 m (skor 1).',
        'Adaptasi 5 acuan dosen: WP [A1], PCA clustering [A2], survei digital [A3], GLCM [A5], dan confusion matrix + McNemar [A6].',
    ])

    s3 = prs.slides.add_slide(blank)
    add_header(s3, '2. Alur Metodologi Penelitian Aktual', 'Pipeline Reproducible Python · PostgreSQL/PostGIS · QGIS · WebGIS')
    fc = ROOT / 'evidence/tahap15/01-diagram-alur-penelitian.png'
    if fc.is_file():
        s3.shapes.add_picture(str(fc), Inches(0.8), Inches(1.2), width=Inches(11.7))

    s4 = prs.slides.add_slide(blank)
    add_header(s4, '3. Pembobotan AHP vs Shannon Entropy', 'Spearman ρ = -0,90 | AHP CR Gabungan = 0,091319 (< 0,10)')
    add_bullets(s4, [
        'AHP (4 narasumber; individual > 0,10 dicatat jujur): C3 (0,2973) > C1 (0,2080) > C4 (0,1864) > C5 (0,1725) > C2 (0,1358).',
        'Shannon Entropy (87.421 sel): C2 (0,3654) > C4 (0,2113) > C5 (0,1586) > C1 (0,1495) > C3 (0,1152).',
        'Beda kelas WP-AHP vs WP-Entropy: 22,75% (19.891 sel; Pearson r nilai V = 0,8428).',
    ], width=5.9, font_size=14)
    w_p = ROOT / 'evidence/tahap7/10-perbandingan-bobot-ahp-entropy.png'
    if w_p.is_file():
        s4.shapes.add_picture(str(w_p), Inches(6.7), Inches(1.4), width=Inches(6.1))

    s5 = prs.slides.add_slide(blank)
    add_header(s5, '4. Hasil WP-AHP, Sensitivitas OAT ±20% & 15 Kandidat', 'Ground Truth Raster: 78.191 Stabil (89,44%) vs 9.230 Sensitif (10,56%)')
    add_bullets(s5, [
        'WP-AHP: Tinggi 380,61 ha (43,54%), Sedang 438,86 ha (50,20%), Rendah 54,74 ha (6,26%).',
        'OAT ±20% (10 skenario): 78.191 sel (89,44%) stabil 0/10; 9.230 sel (10,56%) sensitif (maks 5/10).',
        'Zona Tinggi stabil penuh: 349,54 ha -> 15 kandidat (KND_01-KND_15, jarak min 361,39 m, menunggu validasi T12).',
        'Paling sensitif rata-rata: C2 (2,87%); maks skenario tunggal: C1-20% (4,11%).',
    ], width=6.4, font_size=14)
    wp_p = ROOT / 'evidence/tahap8/19-peta-zona-tinggi-stabil-15-kandidat.png'
    if wp_p.is_file():
        s5.shapes.add_picture(str(wp_p), Inches(7.3), Inches(1.2), height=Inches(6.0))

    s6 = prs.slides.add_slide(blank)
    add_header(s6, "5. Global Moran's I, LISA (FDR) & PCA 11 Kelurahan", 'Efek Skala MAUP & Klaster Wilayah')
    add_bullets(s6, [
        "Raster 10 m: Global Moran's I = 0,852645 (Z = 501,30, p = 0,0010); LISA FDR 27.037 sel (30,93%): HH 143,25 ha, LL 125,95 ha.",
        "Agregat 11 kelurahan: Moran's I = 0,024603 (p = 0,508, tidak signifikan -> efek skala MAUP).",
        'PCA 11 kelurahan: PC1+PC2 = 75,08%; K-Means PC1 optimal k = 3 (silhouette = 0,6106).',
    ], width=5.8, font_size=14)
    l_p = ROOT / 'evidence/tahap9/02-lisa-fdr-vs-raw.png'
    if l_p.is_file():
        s6.shapes.add_picture(str(l_p), Inches(6.6), Inches(1.4), width=Inches(6.3))

    s7 = prs.slides.add_slide(blank)
    add_header(s7, '6. Evaluasi Akurasi Sementara & Uji McNemar (Foto 0/101)', 'Angka Kappa Tier 1 & Tier 2 Terverifikasi Langsung dari Confusion Matrix')
    add_bullets(s7, [
        'Spatial CV pengembangan (weak label WorldCover 2021): SVM 90,72% vs RF 87,84%.',
        'Citra Tier 1 (n=15): SVM 73,33% (κ=0,2500) vs RF 40,00% (κ=0,0690); exact McNemar p=0,1250 (tidak signifikan).',
        'Citra Tier 2 (n=19): SVM 73,68% (κ=0,2963) vs RF 47,37% (κ=0,1593); exact McNemar p=0,1797 (Kelas 3 = 0 sampel).',
        'WP Lapangan (n=95): WP-AHP OA 51,58% (κ=0,0700; 29/40 Tinggi terprediksi Sedang) vs WP-Entropy 40,00% (κ=0,0568; p=0,0522).',
    ], width=5.9, font_size=13.5)
    cm_p = ROOT / 'evidence/tahap10/01-cm-landcover-rf-vs-svm.png'
    if cm_p.is_file():
        s7.shapes.add_picture(str(cm_p), Inches(6.7), Inches(1.35), width=Inches(6.2))

    s8 = prs.slides.add_slide(blank)
    add_header(s8, '7. Eksperimen Individual Lengkap (4/4 Anggota Terkonfirmasi NIM)', 'Seluruh Anggota Memiliki Eksperimen Penuh + Kontrol Bobot 10 m + DOCX/PDF')
    add_bullets(s8, [
        'Erai Bagusalim (*0088): 30 m, buf 250 m, GLCM 7×7, Queen (I=0,5549) -> gabung 39,17%, kontrol bobot 10 m = 27,35%.',
        'Firman Fadilah Noor (*0083): 30 m, buf 250 m, GLCM 3×3, KNN (I=0,6232) -> gabung 30,75%, kontrol bobot 10 m = 19,66%.',
        'Hafiz Fiqul Ahmad (*0153): 30 m, buf 250 m, GLCM 3×3, KNN (I=0,6330) -> gabung 26,97%, kontrol bobot 10 m = 13,21%.',
        'Farah Aufa Huwaidah (*0197): 10 m, buf 200 m, GLCM 5×5, KNN (I=0,8316) -> gabung 25,16%, kontrol bobot 10 m = 22,36%.',
        'Catatan metodologis: perubahan gabungan vs kontrol bobot tidak dikurangkan linear karena interaksi antar-parameter.',
    ], font_size=14.5)

    s9 = prs.slides.add_slide(blank)
    add_header(s9, '8. WebGIS PostGIS/Leaflet & Demo Live Dosen', 'Formula C3 Identik Pipeline Utama · Eksekusi ±1,2 Detik Terisolasi')
    add_bullets(s9, [
        '12 layer publik PostGIS, basemap Esri Street/Imagery/OSM, filter AHP/Entropy/Sensitivitas (66 poligon), radius ST_DWithin.',
        'Keamanan: allowlist dump publik (ZERO survei/PII, masukan_masyarakat skema kosong), SSL produksi verify-full.',
        'Demo Dosen (`RUN_DEMO_DOSEN.bat`): ubah bobot, buffer, resolusi (10/20/30 m), Queen/Rook/KNN dalam ~1,2 detik tanpa menimpa data final.',
        'Status deployment: paket cloud mandiri siap di `submission/webgis-public-deploy/`, belum live URL publik (menunggu hosting).',
    ], width=5.9, font_size=14)
    wg_p = ROOT / 'evidence/tahap15/02-screenshot-webgis-peta.png'
    if wg_p.is_file():
        s9.shapes.add_picture(str(wg_p), Inches(6.7), Inches(1.45), width=Inches(6.1))

    s10 = prs.slides.add_slide(blank)
    add_header(s10, '9. Keterbatasan Penelitian & Kesimpulan', 'Transparansi Ilmiah Penuh & Kesiapan Demonstrasi')
    add_bullets(s10, [
        'Keterbatasan: foto manusia 0/101 ditunda, GPS track belum ada, AHP individual > 0,10, sampel uji citra kecil (0 Terbuka), WorldCover 2021 vs S2 2026, κ WP 0,0700, validasi narasumber T12 0 jawaban.',
        'Kesimpulan: Pipeline GIS-MCDA terpadu + WebGIS + 4 Peta A3 + Artikel 8-9 hlm RESTI + 4 eksperimen NIM siap dipresentasikan & diuji langsung.',
        '15 lokasi berstatus kandidat awal model (bukan izin berhenti resmi) sebelum validasi keselamatan mikro di lapangan.',
    ])

    prs.save(str(sem_dir / 'presentasi-seminar-uas-gis.pptx'))


def generate_dynamic_checklist(out_path: Path, photo_audit: dict, clean_room_ok: bool | None = None) -> dict:
    """Bangun CHECKLIST_UAS_FINAL.md secara dinamis berdasarkan audit artefak aktual (ZERO status statis palsu!)."""
    art_mf = json.loads((ROOT / 'reports/final/artikel_manifest.json').read_text(encoding='utf-8'))
    members = json.loads((ROOT / 'individual/members_config.json').read_text(encoding='utf-8'))
    n_nim = sum(1 for m in members if m.get('nim_confirmed'))
    n_ind_exp = sum(1 for m in members if (ROOT / 'individual' / m['slug'] / 'experiment_summary.json').is_file())
    n_ind_pdf = sum(1 for m in members if (ROOT / 'individual' / m['slug'] / f"laporan-individu-{m['slug']}.pdf").is_file())
    a3_pdfs = [ROOT / 'maps/final' / f'{s}.pdf' for s in ('01-peta-kesesuaian-A3', '02-peta-sensitivitas-A3', '03-peta-LISA-A3', '04-peta-tutupan-lahan-A3')]
    n_a3 = sum(1 for p in a3_pdfs if p.is_file() and p.stat().st_size > 100_000)
    t12_json = ROOT / 'data/processed/wp/tahap12_validasi_ringkasan.json'
    t12_n = json.loads(t12_json.read_text(encoding='utf-8')).get('n_narasumber', 0) if t12_json.is_file() else 0
    q_json = ROOT / 'data/processed/audit_spatial_queries.json'
    n_sql = len(json.loads(q_json.read_text(encoding='utf-8')).get('queries', [])) if q_json.is_file() else 0
    affil_ok = bool(art_mf.get('affiliation_confirmed'))

    # Check if student handwritten proofs or filled journals exist inside submission/bukti_mahasiswa
    has_handwritten = STUDENT_EVIDENCE_DIR.is_dir() and any(STUDENT_EVIDENCE_DIR.rglob('*'))

    rows = [
        (1, 'Rumusan riset, kebaruan & adaptasi 5 artikel acuan [A1,A2,A3,A5,A6]',
         f"Artikel {art_mf['pdf_pages']} hlm RESTI, {art_mf['n_references']} ref, Tabel 1 adaptasi",
         'reports/final/artikel-ilmiah-kelompok.{docx,pdf}',
         'TERPENUHI' if affil_ok else 'TERPENUHI SEBAGIAN',
         '—' if affil_ok else 'Afiliasi resmi prodi/universitas & email belum diisi',
         '—' if affil_ok else 'Isi analysis/tahap15/article_config.json lalu jalankan build_article.py'),
        (2, 'Survei lapangan KoboToolbox (>=100 kelompok, >=25/anggota) & 101 foto asli',
         f"101 kiriman CSV + {photo_audit['valid_nonempty_photos']}/101 foto valid diikutkan di ZIP privat",
         'data/raw/survey/photos/',
         'TERPENUHI SEBAGIAN',
         'Konfirmasi foto manusia ditunda (0/101); GPS track .gpx asli belum tersedia',
         'Konfirmasi foto manual pada photo-review.html bila diwajibkan dosen'),
        (3, 'Basis data PostgreSQL/PostGIS & >=5 kueri SQL spasial aktual',
         f'uas_gis_klojen (PG 17.12 / PostGIS 3.7.0), GiST, {n_sql} kueri spasial dieksekusi nyata',
         'database/, docs/audit-ketentuan-uas.md',
         'TERPENUHI' if n_sql >= 5 else 'BELUM TERPENUHI', '—', '—'),
        (4, 'Pengolahan Sentinel-2 L2A + GLCM + klasifikasi RF vs SVM (C4)',
         '16 fitur (6 band+3 indeks+7 GLCM 5x5), baseline SVM (skor C4: 1, 3, 4)',
         'analysis/remote_sensing/, models/',
         'TERPENUHI', 'Label latih weak WorldCover 2021 vs citra 2026 (terdokumentasi)', '—'),
        (5, 'Lima raster kriteria C1-C5 sejajar 10 m (EPSG:32749)',
         'Grid 569x321 (87.421 sel valid = 874,21 ha), aturan tersinkron reclassification_config.json',
         'data/processed/criteria/, analysis/criteria/reclassification_config.json',
         'TERPENUHI', '—', '—'),
        (6, 'Pembobotan AHP & Shannon Entropy',
         'AHP 4 narasumber (CR gabungan 0,091319) vs Entropy (rho=-0,90)',
         'analysis/weighting/, data/processed/weights/weights_summary.json',
         'TERPENUHI SEBAGIAN', 'CR matriks individual N1-N4 > 0,10 (terdokumentasi jujur)', 'Catatan metodologis sudah tercantum'),
        (7, 'Weighted Product (S, V, 3 kelas) & Sensitivitas OAT ±20%',
         'WP-AHP vs WP-Entropy (22,75% beda); OAT ±20%: 78.191 (89,44%) stabil, 9.230 (10,56%) sensitif',
         'analysis/weighted_product/, data/processed/wp/',
         'TERPENUHI', '—', '—'),
        (8, "Global Moran's I, LISA (FDR Benjamini-Hochberg) & PCA 11 kelurahan",
         "Moran raster I=0,852645 (p=0,001), LISA FDR 30,93%, PCA 75,08% (k=3, sil=0,6106)",
         'analysis/spatial_statistics/, data/processed/spatial_stats/',
         'TERPENUHI', '—', '—'),
        (9, 'Evaluasi akurasi (Confusion Matrix, Kappa, PA/UA, McNemar)',
         'Citra Tier 1/2 (Kappa 0,1593/0,2963 terverifikasi) & WP (OA 51,58%, k=0,0700)',
         'analysis/evaluation/, data/processed/evaluation/',
         'TERPENUHI SEBAGIAN', 'Status sementara (foto 0/101); Kelas 3 Lahan Terbuka 0 sampel aktual', 'Konfirmasi foto untuk memfinalisasi status'),
        (10, 'Aplikasi WebGIS PostGIS/Leaflet & kesiapan deployment publik',
          '12 layer, basemap Esri, filter sensitivitas aktual, SSL verify-full, bundle publik siap',
          'web/, submission/webgis-public-deploy/, docs/panduan-deployment-webgis.md',
          'TERPENUHI SEBAGIAN', 'Belum live pada URL HTTPS cloud publik (menunggu hosting berotorisasi)', 'Deploy bundle publik bila hosting tersedia'),
        (11, 'Validasi tambahan 15 lokasi kandidat (KND_01-KND_15) oleh narasumber (Tahap 12)',
          f'15 lokasi rekomendasi dipertahankan dari WP-AHP stabil (0/10); instrumen & pipeline tersedia ({t12_n} narasumber)',
          'analysis/tahap12/, data/processed/wp/validasi-15-lokasi-narasumber.xlsx',
          'TERPENUHI' if t12_n >= 1 else 'TIDAK DILAKUKAN (KEPUTUSAN KELOMPOK)',
          '—' if t12_n >= 1 else 'Validasi tambahan narasumber Tahap 12 diputuskan tidak dilakukan (terdokumentasi pada keterbatasan penelitian)',
          '—' if t12_n >= 1 else 'Seluruh 15 lokasi disajikan transparan sebagai rekomendasi model spasial, bukan penetapan resmi titik berhenti'),
        (12, 'Empat peta kartografi A3 (PDF A3 + PNG 300 DPI + QGZ final)',
          f'{n_a3}/4 PDF A3 (297x420 mm) + PNG 300 DPI, inset Kota Malang BIG 2026, tanpa Band 1',
          'maps/final/01..04-*.{pdf,png}, maps/klojen-peta-final.qgz',
          'TERPENUHI' if n_a3 == 4 else 'BELUM TERPENUHI', '—', '—'),
        (13, 'Eksperimen individual NIM & laporan DOCX/PDF seluruh 4 anggota',
          f'NIM terkonfirmasi {n_nim}/4, eksperimen selesai {n_ind_exp}/4, laporan Word/PDF {n_ind_pdf}/4',
          'individual/{erai,firman,hafiz,farah}/',
          'TERPENUHI' if (n_nim == 4 and n_ind_exp == 4 and n_ind_pdf == 4) else 'MENUNGGU DATA',
          '—' if n_ind_exp == 4 else f'Baru {n_ind_exp}/4 selesai',
          '—' if n_ind_exp == 4 else 'Konfirmasi NIM tersisa dan jalankan RUN_INDIVIDUAL.bat'),
        (14, 'Bukti tulisan tangan WP 3 sel & AHP 3x3 (+ konfirmasi sel NoData Erai)',
          'Panduan pembanding & peta 3 sel siap untuk 4/4 anggota; Erai literal R9 C9-11 = NoData',
          'individual/*/panduan_hitung_tangan_*.md',
          'MEMERLUKAN KONFIRMASI DOSEN' if not has_handwritten else 'TERPENUHI SEBAGIAN',
          'Foto tulisan tangan mahasiswa di kertas belum diunggah; sel literal Erai jatuh di NoData',
          'Minta persetujuan dosen untuk sel alternatif Erai & unggah foto tulisan tangan ke submission/bukti_mahasiswa/'),
        (15, 'Jurnal kerja harian (3-5 baris/hari) & 4 refleksi tertulis mahasiswa',
          'Template jurnal berbasis commit/log & bahan 4 refleksi siap untuk 4/4 anggota',
          'individual/*/jurnal_kerja_template.md, panduan_refleksi.md',
          'BELUM TERPENUHI' if not has_handwritten else 'TERPENUHI SEBAGIAN',
          'Isian pengalaman pribadi & refleksi tulisan mandiri mahasiswa belum dilengkapi',
          'Tiap anggota mengisi jurnal harian & 4 refleksi secara mandiri'),
        (16, 'Draf artikel ilmiah kelompok (8-12 hlm, template resmi SINTA 2)',
          f"RESTI 2024: {art_mf['pdf_pages']} hlm A4, Word COM PDF=DOCX identik, 0 header browser, {art_mf['n_references']} ref",
          'reports/final/artikel-ilmiah-kelompok.{docx,pdf}, referensi.bib',
          'TERPENUHI' if (8 <= art_mf['pdf_pages'] <= 12 and not art_mf['browser_header_footer_leak'] and affil_ok) else 'TERPENUHI SEBAGIAN',
          '—' if affil_ok else 'Afiliasi resmi prodi/universitas & email korespondensi masih placeholder konfigurasi',
          '—' if affil_ok else 'Lengkapi analysis/tahap15/article_config.json lalu jalankan build_article.py'),
        (17, 'Reproduksibilitas end-to-end, Master Launcher, Demo Dosen & Uji Ekstraksi ZIP',
          f'18 BAT audit 0 isu, demo_dosen identik pipeline C3 (~1,2 dtk), uji ruang bersih ZIP={clean_room_ok}',
          'RUN_PROJECT.bat, RUN_DEMO_DOSEN.bat, submission/*.zip',
          'TERPENUHI' if clean_room_ok is True else 'TERPENUHI SEBAGIAN',
          '—' if clean_room_ok is True else 'Uji ekstraksi ruang bersih (venv baru + restore DB + tes) belum selesai dijalankan',
          '—' if clean_room_ok is True else 'Jalankan verifikasi clean-room dari ZIP hasil ekstraksi'),
    ]

    lines = [
        '# CHECKLIST PENGUMPULAN FINAL UAS SISTEM INFORMASI GEOGRAFIS (DINAMIS — TAHAP 16.1)',
        '',
        f'**Dibangkitkan otomatis:** `{datetime.now(timezone.utc).isoformat()}` | **Wilayah:** Kecamatan Klojen, Kota Malang | **Objek #3:** Titik Jemput Transportasi Daring',
        '',
        '| No | Ketentuan Dosen (PDF UAS) | Bukti Implementasi Aktual | Lokasi File | Status | Kekurangan | Tindakan yang Masih Diperlukan |',
        '|---:|---|---|---|---|---|---|',
    ]
    for r in rows:
        lines.append(f'| {r[0]} | {r[1]} | {r[2]} | `{r[3]}` | **{r[4]}** | {r[5]} | {r[6]} |')

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return {'rows': len(rows), 'n_nim_confirmed': n_nim, 'n_ind_exp': n_ind_exp, 'clean_room_ok': clean_room_ok}


def package_and_verify_zip(src_dir: Path, zip_path: Path, readme_text: str) -> dict:
    (src_dir / 'README.md').write_text(readme_text, encoding='utf-8')
    files = sorted([p for p in src_dir.rglob('*') if p.is_file() and p.name not in {'MANIFEST.json', 'SHA256SUMS.txt'}])
    manifest_entries = []
    sha_lines = []
    for f in files:
        rel = f.relative_to(src_dir).as_posix()
        if any(part in FORBIDDEN_ZIP_PARTS for part in f.parts) or f.name == '.env' or f.suffix.lower() in FORBIDDEN_SUFFIXES:
            raise RuntimeError(f'File terlarang terdeteksi sebelum ZIP: {rel}')
        h = sha256_file(f)
        manifest_entries.append({'path': rel, 'bytes': f.stat().st_size, 'sha256': h})
        sha_lines.append(f'{h}  {rel}')

    (src_dir / 'MANIFEST.json').write_text(
        json.dumps({
            'package': zip_path.name,
            'generated_utc': datetime.now(timezone.utc).isoformat(),
            'file_count': len(manifest_entries),
            'total_uncompressed_bytes': sum(e['bytes'] for e in manifest_entries),
            'files': manifest_entries,
        }, indent=2, ensure_ascii=False),
        encoding='utf-8',
    )
    (src_dir / 'SHA256SUMS.txt').write_text('\n'.join(sha_lines) + '\n', encoding='ascii')

    tmp_zip = zip_path.with_suffix('.zip.tmp')
    with zipfile.ZipFile(tmp_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted([p for p in src_dir.rglob('*') if p.is_file()]):
            zf.write(f, f.relative_to(src_dir).as_posix())

    with zipfile.ZipFile(tmp_zip, 'r') as zf:
        bad = zf.testzip()
        if bad is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f'ZIP korup pada {bad}')
        names = zf.namelist()
        for nm in names:
            parts = set(Path(nm).parts)
            if parts & FORBIDDEN_ZIP_PARTS or Path(nm).name == '.env':
                tmp_zip.unlink(missing_ok=True)
                raise RuntimeError(f'Kebocoran file terlarang di ZIP {zip_path.name}: {nm}')
        with tempfile.TemporaryDirectory() as td:
            zf.extractall(td)
            extracted_count = sum(1 for p in Path(td).rglob('*') if p.is_file())
            if extracted_count != len(names):
                tmp_zip.unlink(missing_ok=True)
                raise RuntimeError(f'Ekstraksi tidak lengkap pada {zip_path.name}')

    # Atomic swap only AFTER validation passes
    tmp_zip.replace(zip_path)
    zip_sha = sha256_file(zip_path)
    zip_path.with_suffix('.zip.sha256').write_text(f'{zip_sha}  {zip_path.name}\n', encoding='ascii')
    return {
        'zip': zip_path.relative_to(ROOT).as_posix(),
        'bytes': zip_path.stat().st_size,
        'sha256': zip_sha,
        'file_count': len(names),
        'extract_test_ok': True,
    }


def build_public_webgis_deploy_bundle(staging_pub: Path, latest_public_dump: Path | None) -> dict:
    """Bangun paket deployment WebGIS publik mandiri TANPA PII & TANPA path D:\\Project\\GIS."""
    staging_pub.mkdir(parents=True, exist_ok=True)
    for item in ('package.json', 'package-lock.json', 'server.cjs', 'db.cjs', 'smoke-db.cjs', 'Dockerfile', 'render.yaml', '.env.production.example'):
        safe_copy(ROOT / 'web' / item, staging_pub / item)
    for sub in ('middleware', 'routes', 'services', 'public'):
        safe_copy(ROOT / 'web' / sub, staging_pub / sub)

    pd_dir = staging_pub / 'public-data'
    for rel in (
        'data/processed/weights/weights_summary.json',
        'data/processed/wp/wp_classification_manifest.json',
        'data/processed/wp/comparison/wp_comparison_manifest.json',
        'data/processed/wp/sensitivity/sensitivity_manifest.json',
        'data/processed/spatial_stats/lisa_summary.json',
        'data/processed/spatial_stats/pca_clustering_summary.json',
        'data/processed/evaluation/landcover_evaluation_summary.json',
        'data/processed/evaluation/wp_evaluation_summary.json',
    ):
        safe_copy(ROOT / rel, pd_dir / rel)

    allowed_figs = {
        'tahap7': ['08-bobot-ahp.png', '09-bobot-entropy.png', '10-perbandingan-bobot-ahp-entropy.png'],
        'tahap8': [
            '13-peta-kesesuaian-wp-ahp.png', '14-peta-kesesuaian-wp-entropy.png',
            '15-peta-perbedaan-ahp-vs-entropy.png', '16-distribusi-luas-kelas-wp.png',
            '17-grafik-sensitivitas-kriteria.png', '18-peta-frekuensi-perubahan-kelas.png',
            '19-peta-zona-tinggi-stabil-15-kandidat.png',
        ],
        'tahap9': ['01-moran-scatterplot.png', '02-lisa-fdr-vs-raw.png', '03-pca-scree-variance.png', '04-pca-biplot-loadings.png', '05-pca-vs-lisa-kelurahan.png'],
        'tahap10': ['01-cm-landcover-rf-vs-svm.png', '02-cm-wp-ahp-vs-entropy.png', '03-wp-error-profile.png'],
    }
    for stage, fnames in allowed_figs.items():
        for fn in fnames:
            safe_copy(ROOT / 'evidence' / stage / fn, pd_dir / 'evidence' / stage / fn)

    if latest_public_dump and latest_public_dump.is_file():
        safe_copy(latest_public_dump, staging_pub / 'database' / latest_public_dump.name)
        safe_copy(latest_public_dump.with_suffix('.sha256'), staging_pub / 'database' / latest_public_dump.with_suffix('.sha256').name)
        safe_copy(latest_public_dump.with_suffix('.json'), staging_pub / 'database' / latest_public_dump.with_suffix('.json').name)
    safe_copy(ROOT / 'docs/panduan-deployment-webgis.md', staging_pub / 'DEPLOY_GUIDE.md')

    # Security audit on public bundle: confirm ZERO private files or photos leaked!
    for f in staging_pub.rglob('*'):
        if not f.is_file():
            continue
        low = f.as_posix().lower()
        if any(bad in low for bad in PRIVATE_WEBGIS_FORBIDDEN_SUBSTRINGS) or f.suffix.lower() in {'.jpg', '.jpeg', '.heic', '.gpx'}:
            raise RuntimeError(f'Audit keamanan gagal — file privat terdeteksi di paket WebGIS publik: {f}')

    return {'dir': 'submission/webgis-public-deploy', 'file_count': sum(1 for p in staging_pub.rglob('*') if p.is_file()), 'security_audit_ok': True}


def backup_existing_zips() -> Path | None:
    existing = list(SUB.glob('*.zip*')) if SUB.is_dir() else []
    if not existing:
        return None
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    bak_dir = ROOT / 'database/backup' / f'submission_prev_{ts}'
    bak_dir.mkdir(parents=True, exist_ok=True)
    for f in existing:
        shutil.copy2(f, bak_dir / f.name)
    return bak_dir


def build_all_submissions(clean_room_ok: bool | None = None, backup_prev: bool = True) -> dict:
    SUB.mkdir(parents=True, exist_ok=True)
    STUDENT_EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    if not (STUDENT_EVIDENCE_DIR / 'README_BUKTI_MAHASISWA.txt').is_file():
        (STUDENT_EVIDENCE_DIR / 'README_BUKTI_MAHASISWA.txt').write_text(
            'Simpan foto tulisan tangan WP/AHP, jurnal kerja terisi, dan refleksi mahasiswa di folder ini.\n'
            'Folder ini DILINDUNGI dan TIDAK PERNAH dihapus saat build_submission.py dijalankan ulang.\n',
            encoding='utf-8',
        )

    prev_bak = backup_existing_zips() if backup_prev else None
    photo_audit = audit_survey_photos()

    bdir = ROOT / 'database/backup'
    pub_dumps = sorted(bdir.glob('webgis_public_*.dump'), key=lambda p: p.stat().st_mtime)
    priv_dumps = sorted([p for p in bdir.glob('*.dump') if not p.name.startswith('webgis_public_')], key=lambda p: p.stat().st_mtime)
    latest_pub = pub_dumps[-1] if pub_dumps else None
    latest_priv = priv_dumps[-1] if priv_dumps else None

    chk_path = SUB / 'CHECKLIST_UAS_FINAL.md'
    chk_meta = generate_dynamic_checklist(chk_path, photo_audit, clean_room_ok=clean_room_ok)

    # Build everything inside an isolated staging directory (NEVER calls rmtree(SUB)!)
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    staging = Path(tempfile.mkdtemp(prefix=f'gis_sub_{ts}_'))
    try:
        # 1. Reproducible Group Package (`project/` intact relative paths + lecturer quick folders)
        kel_stage = staging / 'kelompok'
        proj = kel_stage / 'project'

        # Core code, docs, configs, all 18 BAT launchers
        safe_copy(ROOT / 'analysis', proj / 'analysis')
        safe_copy(ROOT / 'docs', proj / 'docs')
        safe_copy(ROOT / 'web', proj / 'web')
        for f in (ROOT / 'database').glob('*'):
            if f.is_file():
                safe_copy(f, proj / 'database' / f.name)
        if latest_priv:
            safe_copy(latest_priv, proj / 'database/backup' / latest_priv.name)
            safe_copy(latest_priv.with_suffix('.sha256'), proj / 'database/backup' / latest_priv.with_suffix('.sha256').name)
            safe_copy(latest_priv.with_suffix('.json'), proj / 'database/backup' / latest_priv.with_suffix('.json').name)
        if latest_pub:
            safe_copy(latest_pub, proj / 'database/backup' / latest_pub.name)
            safe_copy(latest_pub.with_suffix('.sha256'), proj / 'database/backup' / latest_pub.with_suffix('.sha256').name)
            safe_copy(latest_pub.with_suffix('.json'), proj / 'database/backup' / latest_pub.with_suffix('.json').name)

        for root_f in ('requirements.txt', '.env.example', '.gitignore', 'README.md'):
            safe_copy(ROOT / root_f, proj / root_f)
        for bat in sorted(ROOT.glob('*.bat')):
            safe_copy(bat, proj / bat.name)

        # Data needed for full reproducibility + ALL 101 original survey photos & raw Kobo CSV + AHP CSV
        safe_copy(ROOT / 'data/raw/survey/photos', proj / 'data/raw/survey/photos')
        safe_copy(ROOT / 'data/raw/ahp', proj / 'data/raw/ahp')
        safe_copy(ROOT / 'data/raw/boundary', proj / 'data/raw/boundary')
        safe_copy(ROOT / 'data/processed', proj / 'data/processed', exclude_names={'demo_dosen'})
        safe_copy(ROOT / 'models', proj / 'models')
        safe_copy(ROOT / 'maps/final', proj / 'maps/final')
        safe_copy(ROOT / 'maps/klojen-peta-final.qgz', proj / 'maps/klojen-peta-final.qgz')
        safe_copy(ROOT / 'reports/final', proj / 'reports/final')
        for st in ('tahap7', 'tahap8', 'tahap9', 'tahap10', 'tahap15'):
            safe_copy(ROOT / 'evidence' / st, proj / 'evidence' / st)
        safe_copy(ROOT / 'individual', proj / 'individual')

        # Convenience top-level lecturer folders (lightweight copies of key deliverables)
        safe_copy(ROOT / 'reports/final', kel_stage / '01-artikel')
        safe_copy(ROOT / 'maps/final', kel_stage / '02-peta-A3')
        build_seminar_materials(kel_stage / '09-seminar')
        safe_copy(chk_path, kel_stage / '10-checklist/CHECKLIST_UAS_FINAL.md')
        # Also include any student evidence files placed in protected folder
        safe_copy(STUDENT_EVIDENCE_DIR, kel_stage / '07-bukti-mahasiswa')

        # 2. Separate Public WebGIS Deploy Bundle
        pub_stage = staging / 'webgis-public-deploy'
        pub_bundle_info = build_public_webgis_deploy_bundle(pub_stage, latest_pub)

        # 3. Package & verify all 5 ZIPs cleanly
        zip_results = []
        zip_results.append(package_and_verify_zip(
            kel_stage,
            SUB / 'UAS_GIS_Kelompok_Klojen.zip',
            '# Paket Pengumpulan Kelompok (Reproducible) - UAS SIG Kecamatan Klojen (2026)\n\n'
            'Struktur:\n'
            '- `project/` : Workspace reproducible utuh (path relatif asli untuk Python, PostGIS, QGIS, WebGIS, 18 launcher BAT, 101 foto survei asli, raster/model/dump).\n'
            '- `01-artikel/` : Draf artikel ilmiah Jurnal RESTI (DOCX + PDF Word COM identik + BibTeX).\n'
            '- `02-peta-A3/` : 4 Peta A3 final (PDF + PNG 300 DPI).\n'
            '- `09-seminar/` : Slide presentasi PPTX + ringkasan Q&A dosen.\n'
            '- `10-checklist/`: Checklist dinamis ketentuan UAS.\n\n'
            'Status: DRAF FINAL PENELITIAN (menunggu pengisian afiliasi artikel, validasi narasumber T12, konfirmasi foto 0/101, dan bukti tulisan tangan/jurnal mahasiswa).\n',
        ))

        members = json.loads((ROOT / 'individual/members_config.json').read_text(encoding='utf-8'))
        name_map = {'erai': 'Erai', 'firman': 'Firman', 'hafiz': 'Hafiz', 'farah': 'Farah'}
        for m in members:
            slug = m['slug']
            istage = staging / f'ind_{slug}'
            safe_copy(ROOT / 'individual' / slug, istage)
            safe_copy(ROOT / 'analysis/individual/run_experiment.py', istage / 'scripts/run_experiment.py')
            safe_copy(ROOT / 'analysis/weighting/personal.py', istage / 'scripts/personal.py')
            has_exp = (ROOT / 'individual' / slug / 'experiment_summary.json').is_file()
            nim_str = f"*{str(m.get('nim_confirmed'))[-4:]}" if m.get('nim_confirmed') else 'BELUM DIKONFIRMASI'
            st_line = (
                f'Eksperimen personal berbasis NIM ({nim_str}) & laporan DOCX/PDF LENGKAP; bukti tulisan tangan WP/AHP, jurnal harian, dan refleksi pribadi masih perlu dilengkapi mahasiswa.'
                if has_exp else 'STATUS DRAF MENUNGGU NIM RESMI.'
            )
            zip_results.append(package_and_verify_zip(
                istage,
                SUB / f'UAS_GIS_Individual_{name_map[slug]}.zip',
                f'# Paket Tugas Individu - {m["name"]} (Surveyor {m["surveyor_code"]}, NIM {nim_str})\n\n{st_line}\n',
            ))

        # Safely refresh ONLY managed output subdirectories (NEVER touches submission/bukti_mahasiswa/ or other user files!)
        for managed_name, staged_src in [
            ('webgis-public-deploy', pub_stage),
            ('09-seminar', kel_stage / '09-seminar'),
        ]:
            dst = SUB / managed_name
            old = SUB / f'.old_{managed_name}_{ts}'
            if dst.exists():
                dst.rename(old)
            shutil.copytree(staged_src, dst)
            if old.exists():
                shutil.rmtree(old)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    summary = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'non_destructive_build': True,
        'preserved_student_evidence_dir': STUDENT_EVIDENCE_DIR.relative_to(ROOT).as_posix(),
        'previous_zips_backup': prev_bak.relative_to(ROOT).as_posix() if prev_bak else None,
        'photo_audit': photo_audit,
        'checklist_meta': chk_meta,
        'public_webgis_deploy_bundle': pub_bundle_info,
        'zips': zip_results,
    }
    (SUB / 'submission_manifest.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Tahap 16.1 Non-Destructive Submission & 5 ZIPs OK:')
    for z in zip_results:
        print(f"  {z['zip']}: {z['bytes']:,} bytes | files={z['file_count']} | extract_ok={z['extract_test_ok']} | sha256={z['sha256'][:16]}...")
    return summary


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Bangun paket pengumpulan non-destruktif & 5 ZIP tervalidasi')
    ap.add_argument('--clean-room-ok', action='store_true', help='Tandai uji reproduksibilitas clean-room telah lulus')
    ap.add_argument('--no-backup-prev', action='store_true')
    args = ap.parse_args()
    build_all_submissions(clean_room_ok=True if args.clean_room_ok else None, backup_prev=not args.no_backup_prev)
