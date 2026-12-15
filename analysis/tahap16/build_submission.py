"""Tahap 16 — Builder Paket Pengumpulan Final, PPTX Seminar, Bundle Deployment Publik, & Validasi 5 ZIP.

Membangun:
  1. submission/CHECKLIST_UAS_FINAL.md (Matriks lengkap ketentuan PDF UAS & rubrik)
  2. submission/kelompok/ (01-artikel .. 10-checklist, termasuk PPTX & Q&A seminar)
  3. submission/individual/{erai,firman,hafiz,farah}/
  4. submission/webgis-public-deploy/ (paket deployment publik TANPA PII, TANPA .env, TANPA D:\\Project\\GIS)
  5. 5 arsip ZIP tervalidasi (extract-test + security audit + MANIFEST.json + SHA256SUMS.txt):
       - submission/UAS_GIS_Kelompok_Klojen.zip
       - submission/UAS_GIS_Individual_Erai.zip
       - submission/UAS_GIS_Individual_Firman.zip
       - submission/UAS_GIS_Individual_Hafiz.zip
       - submission/UAS_GIS_Individual_Farah.zip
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

ROOT = Path(__file__).resolve().parents[2]
SUB = ROOT / 'submission'

FORBIDDEN_ZIP_PARTS = {'.env', '.venv', 'node_modules', 'local-pg', '__pycache__', '.git'}
FORBIDDEN_SUFFIXES = {'.pem', '.key', '.pgpass'}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_copy(src: Path, dst: Path) -> None:
    if not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        for item in src.rglob('*'):
            if any(part in FORBIDDEN_ZIP_PARTS for part in item.parts):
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
        shutil.copy2(src, dst)


def build_seminar_materials(sem_dir: Path) -> None:
    sem_dir.mkdir(parents=True, exist_ok=True)

    # 1. Ringkasan Seminar & Q&A Pertahanan Dosen
    qa_md = """# Bahan Seminar Hasil & Antisipasi Pertanyaan Dosen (UAS SIG 2026)

## 1. Ringkasan Eksekutif Penelitian (Untuk Presentasi 8–10 Menit)
- **Objek #3:** Kesesuaian Lokasi Titik Jemput Transportasi Daring — **Kecamatan Klojen, Kota Malang** (`11 kelurahan`, `874,21 ha`, `87.421` sel valid `10×10 m`, `EPSG:32749`).
- **Data & Basis Data:** BIG (2026), OSM (3.163 jalan, 2.246 simpang, 1.788 POI), BPS/Disdukcapil 11 kelurahan, Sentinel-2B L2A (11 Okt 2026), ESA WorldCover 2021, 101 kiriman + 101 foto KoboToolbox (audit 8 dimensi: 95 WP, 19 citra; konfirmasi manusia 0/101 ditunda), PostgreSQL 17.12 / PostGIS 3.7.0.
- **Tutupan Lahan (C4):** 16 fitur (6 band + NDVI/NDBI/NDWI + 7 GLCM 5×5 B08). Baseline SVM (`tahap5-svm-v1`): Terbangun `82,96%`, Vegetasi `16,52%`, Lahan Terbuka `0,53%`. Spatial CV `90,72%` vs uji lapangan sementara Tier 1 (`n=15`) SVM `73,33%` vs RF `40,00%` (McNemar `p=0,1250`, tidak signifikan).
- **Pembobotan:** AHP gabungan 4 narasumber (`CR = 0,091319 < 0,10`; tertinggi `C3 = 0,2973`, `C1 = 0,2080`) vs Shannon Entropy (tertinggi `C2 = 0,3654`, terendah `C3 = 0,1152`; Spearman `ρ = −0,90`).
- **Weighted Product & Sensitivitas:** WP-AHP: Tinggi `380,61 ha (43,54%)`, Sedang `438,86 ha (50,20%)`, Rendah `54,74 ha (6,26%)`. Beda kelas AHP vs Entropy `22,75%`. Uji sensitivitas OAT ±20% (10 skenario): **`78.191` sel (`89,44%`) stabil penuh**, **`9.230` sel (`10,56%`) sensitif**, zona Tinggi stabil `349,54 ha` -> **15 kandidat awal (`KND_01–KND_15`)**.
- **Statistik Spasial:** Global Moran's I raster = `0,852645` (`p = 0,0010`); LISA FDR `27.037` sel (`30,93%`: HH `143,25 ha`, LL `125,95 ha`). Kelurahan: Moran `I = 0,024603` (`p = 0,508`, efek skala MAUP); PCA `PC1+PC2 = 75,08%`, `k=3` (`silhouette = 0,6106`).
- **Evaluasi WP Lapangan Sementara (`n=95`):** WP-AHP OA `51,58%` (`κ = 0,0700`) vs WP-Entropy OA `40,00%` (`κ = 0,0568`; McNemar `p = 0,0522`).

## 2. Daftar Pertanyaan Kritis Dosen & Jawaban Berbasis Data Aktual
1. **Mengapa bobot AHP dan Shannon Entropy bertolak belakang (`ρ = −0,90`)?**
   - *Jawaban:* AHP menangkap preferensi operasional pengguna/eks-pengemudi (akses jalan C3 paling penting = `0,2973`). Entropy murni mengukur dispersi informasi spasial: jalan bermotor di Klojen sudah merata padat sehingga entropinya tinggi dan bobotnya kecil (`0,1152`), sedangkan kepadatan penduduk antar-11 kelurahan sangat bervariasi sehingga bobot C2 melonjak (`0,3654`).
2. **Mengapa matriks AHP individual > 0,10 tetapi matriks gabungan < 0,10?**
   - *Jawaban:* Rata-rata geometrik antar-elemen meredam ketidakkonsistenan berlawanan arah dari 4 responden (`N1=0,25`, `N2=0,17`, `N3=0,68`, `N4=0,27` -> gabungan `0,091319 < 0,10`). Kami tidak memalsukan jawaban responden dan mencatat inkonsistensi individual secara jujur sebagai keterbatasan metodologis.
3. **Mengapa akurasi WP terhadap lapangan hanya 51,58% dengan Kappa 0,07?**
   - *Jawaban:* Kriteria spasial makro (jarak POI, kepadatan kelurahan, jarak jalan, tutupan 10 m) tidak melihat kendala mikro di lapangan seperti rambu larangan berhenti, parkir liar, bahu jalan sempit, atau kemacetan jam sibuk. Oleh karena itu 15 lokasi berstatus *kandidat awal model* dan bukan penetapan titik berhenti resmi.
4. **Apakah SVM terbukti lebih baik dari Random Forest secara statistik?**
   - *Jawaban:* **Belum terbukti signifikan secara statistik** pada uji lapangan sementara karena ukuran sampel kecil (`n=15–19`) menghasilkan uji exact McNemar `p = 0,1250` (Tier 1) dan `p = 0,1797` (Tier 2) > `α = 0,05`, ditambah 0 sampel aktual untuk kelas Lahan Terbuka.
5. **Mengapa Global Moran's I raster sangat tinggi (`0,8526`) tetapi tingkat kelurahan tidak signifikan (`0,0246`, `p = 0,508`)?**
   - *Jawaban:* Pada resolusi 10 m, raster jarak (C1, C3, C5) dan poligon kepadatan (C2) sangat mulus secara spasial sehingga sel bertetangga hampir selalu bernilai mirip. Pada agregat 11 kelurahan, efek skala (MAUP) dan jumlah unit kecil (`n=11`) menghilangkan signifikansi autokorelasi global.
6. **Mengapa sel manual Erai `(Baris 9, Kolom 9–11)` bernilai NoData?**
   - *Jawaban:* Bentuk poligon Kecamatan Klojen miring/tidak persegi, sehingga pojok kiri-atas matriks raster 569×321 berada di luar batas Klojen. Kami tidak menggeser indeks diam-diam; kami melaporkan NoData literal secara transparan dan menyiapkan alternatif valid `(Baris 13, Kolom 21–23)` untuk konfirmasi dosen.
"""
    (sem_dir / 'ringkasan-seminar-dan-qa.md').write_text(qa_md, encoding='utf-8')

    # 2. Clean 12-Slide Seminar PPTX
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
        p.font.size = Pt(24)
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 255, 255)
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(12)
            p2.font.color.rgb = RGBColor(148, 163, 184)

    def add_bullets(slide, items: list[str], left=0.6, top=1.35, width=12.1, height=5.7, font_size=16):
        tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f'• {it}'
            p.font.size = Pt(font_size)
            p.font.color.rgb = RGBColor(15, 23, 42)
            p.space_after = Pt(10)

    # Slide 1: Cover
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = RGBColor(15, 23, 42)
    tb = s1.shapes.add_textbox(Inches(0.9), Inches(1.5), Inches(11.5), Inches(4.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = 'SEMINAR HASIL UAS SISTEM INFORMASI GEOGRAFIS'
    p.font.size = Pt(15)
    p.font.bold = True
    p.font.color.rgb = RGBColor(94, 234, 212)
    p2 = tf.add_paragraph()
    p2.text = '\nAnalisis Kesesuaian Lokasi Titik Jemput Transportasi Daring di Kecamatan Klojen, Kota Malang\nMenggunakan Metode AHP, Entropy, dan Weighted Product Berbasis SIG'
    p2.font.size = Pt(28)
    p2.font.bold = True
    p2.font.color.rgb = RGBColor(255, 255, 255)
    p3 = tf.add_paragraph()
    p3.text = '\nTim Peneliti (Objek #3): Erai Bagusalim · Firman Fadilah Noor · Hafiz Fiqul Ahmad · Farah Aufa Huwaidah\n16 Desember 2026 | CRS EPSG:32749 · Grid 10 m · PostGIS · QGIS · Leaflet WebGIS'
    p3.font.size = Pt(15)
    p3.font.color.rgb = RGBColor(203, 213, 225)

    # Slide 2: Problem & Novelty
    s2 = prs.slides.add_slide(blank)
    add_header(s2, '1. Latar Belakang, Rumusan Masalah & Kebaruan', 'Adaptasi 5 Artikel Acuan Dosen [A1, A2, A3, A5, A6]')
    add_bullets(s2, [
        'Permasalahan: Penjemputan ride-hailing di pusat kota padat (Kecamatan Klojen) kerap memicu hambatan lalu lintas akibat ketiadaan titik jemput terencana.',
        'Wilayah kajian: 11 kelurahan di Kecamatan Klojen, Kota Malang (874,21 ha; 87.421 sel valid 10×10 m; EPSG:32749).',
        'Integrasi 5 kriteria tetap: C1 Jarak POI, C2 Kepadatan Penduduk, C3 Aksesibilitas Jalan, C4 Kesesuaian Tutupan Lahan (Sentinel-2B + GLCM), C5 Jarak Persimpangan.',
        'Adaptasi 5 acuan dosen: WP [A1], PCA clustering [A2], survei lapangan terstruktur [A3], tekstur GLCM [A5], dan evaluasi confusion matrix + McNemar [A6].',
        'Kebaruan operasional: pembandingan bobot subjektif AHP vs objektif Entropy, koreksi FDR pada LISA raster, audit survei 8 dimensi, dan WebGIS PostGIS.',
    ])

    # Slide 3: Flowchart
    s3 = prs.slides.add_slide(blank)
    add_header(s3, '2. Alur Metodologi Penelitian (End-to-End)', 'Pipeline Reproducible Python · PostgreSQL/PostGIS · QGIS · WebGIS')
    fc = ROOT / 'evidence/tahap15/01-diagram-alur-penelitian.png'
    if fc.is_file():
        s3.shapes.add_picture(str(fc), Inches(0.8), Inches(1.25), width=Inches(11.7))

    # Slide 4: Data & PostGIS
    s4 = prs.slides.add_slide(blank)
    add_header(s4, '3. Sumber Data, Survei 8 Dimensi & Basis Data PostGIS', 'PostgreSQL 17.12 / PostGIS 3.7.0 — 7 Kueri Spasial Terverifikasi')
    add_bullets(s4, [
        'Data Publik: Batas BIG (2026), OSM (3.163 jalan, 2.246 simpang, 1.788 POI), Penduduk BPS 11 kelurahan, Sentinel-2B L2A (11 Okt 2026), ESA WorldCover 2021.',
        'Survei KoboToolbox: 101 pengiriman asli + 101 foto asli, 100% dalam Klojen (ST_Within). Audit 8 dimensi -> 95 kandidat evaluasi WP, 19 kandidat uji citra.',
        'Transparansi: konfirmasi manual foto ditunda ketua kelompok (0/101 disahkan) dan GPS track asli belum tersedia.',
        'Basis data `uas_gis_klojen` (schema `gis`): indeks GiST pada seluruh layer spasial, 7 kueri SQL spasial aktual (ST_Within, ST_Intersects, ST_Intersection, ST_DWithin, ST_Distance, ST_Transform, ST_Area).',
    ])

    # Slide 5: Landcover C4
    s5 = prs.slides.add_slide(blank)
    add_header(s5, '4. Klasifikasi Tutupan Lahan Sentinel-2B + GLCM (C4)', 'Random Forest vs Support Vector Machine (Baseline: tahap5-svm-v1)')
    add_bullets(s5, [
        '16 fitur: 6 band reflektansi + NDVI/NDBI/NDWI + 7 fitur tekstur GLCM 5×5 pada B08.',
        'Pemisahan ketat: 0 titik survei masuk pelatihan (eksklusi spasial >= 66,49 m).',
        'Spatial CV pengembangan (weak label WorldCover 2021): SVM 90,72% vs RF 87,84%.',
        'Luas SVM C4: Terbangun 725,24 ha (82,96%), Vegetasi 144,38 ha (16,52%), Lahan Terbuka 4,59 ha (0,53%).',
        'Uji lapangan sementara Tier 1 (n=15): SVM 73,33% vs RF 40,00% (McNemar p = 0,1250 -> belum signifikan).',
    ], width=5.9, font_size=14)
    cm_p = ROOT / 'evidence/tahap10/01-cm-landcover-rf-vs-svm.png'
    if cm_p.is_file():
        s5.shapes.add_picture(str(cm_p), Inches(6.7), Inches(1.45), width=Inches(6.2))

    # Slide 6: Weights AHP vs Entropy
    s6 = prs.slides.add_slide(blank)
    add_header(s6, '5. Pembobotan AHP Kelompok vs Shannon Entropy', 'Kontras Prioritas Subjektif vs Objektif (Spearman ρ = −0,90)')
    add_bullets(s6, [
        'AHP (4 narasumber; CR gabungan = 0,091319 < 0,10; individual > 0,10):',
        '  C3 Jalan (0,2973) > C1 POI (0,2080) > C4 Tutupan (0,1864) > C5 Simpang (0,1725) > C2 Penduduk (0,1358).',
        'Shannon Entropy (87.421 sel valid):',
        '  C2 Penduduk (0,3654) > C4 (0,2113) > C5 (0,1586) > C1 (0,1495) > C3 (0,1152).',
        'Alasan: Jaringan jalan Klojen merata padat (variasi kecil -> bobot Entropy kecil), sedangkan kepadatan 11 kelurahan sangat kontras.',
    ], width=5.9, font_size=14)
    w_p = ROOT / 'evidence/tahap7/10-perbandingan-bobot-ahp-entropy.png'
    if w_p.is_file():
        s6.shapes.add_picture(str(w_p), Inches(6.7), Inches(1.45), width=Inches(6.1))

    # Slide 7: WP & 15 Candidates
    s7 = prs.slides.add_slide(blank)
    add_header(s7, '6. Hasil Weighted Product & 15 Kandidat Lokasi', 'WP-AHP Baseline vs WP-Entropy (22,75% Perbedaan Kelas)')
    add_bullets(s7, [
        'WP-AHP (874,21 ha): Tinggi 380,61 ha (43,54%), Sedang 438,86 ha (50,20%), Rendah 54,74 ha (6,26%).',
        'WP-Entropy: Tinggi 397,38 ha (45,46%), Sedang 387,33 ha (44,31%), Rendah 89,50 ha (10,24%).',
        '15 Kandidat Awal (KND_01–KND_15) berasal dari zona Tinggi stabil (349,54 ha) dengan jarak minimum antar-titik 361,39 m di 8 kelurahan.',
        'Status: Kandidat awal model menunggu validasi narasumber Tahap 12 (0 jawaban); bukan izin berhenti resmi.',
    ], width=6.4, font_size=14.5)
    wp_p = ROOT / 'evidence/tahap8/19-peta-zona-tinggi-stabil-15-kandidat.png'
    if wp_p.is_file():
        s7.shapes.add_picture(str(wp_p), Inches(7.3), Inches(1.2), height=Inches(6.0))

    # Slide 8: Sensitivity
    s8 = prs.slides.add_slide(blank)
    add_header(s8, '7. Analisis Sensitivitas OAT ±20% (10 Skenario)', 'Angka Ground-Truth Tersinkronisasi: 78.191 Stabil vs 9.230 Sensitif')
    add_bullets(s8, [
        'Zona Stabil penuh (0/10 berubah): 78.191 sel (781,91 ha · 89,44%).',
        'Zona Sensitif (≥1/10 berubah): 9.230 sel (92,30 ha · 10,56%; maks 5/10).',
        'Zona Tinggi Stabil Penuh: 34.954 sel (349,54 ha = 91,84% baseline Tinggi).',
        'Peringkat sensitivitas rata-rata: C2 (2,87%) > C5 (2,84%) > C1 (2,84%; maks tunggal 4,11% pada C1−20%) > C4 (2,53%) > C3 (2,36%).',
    ], width=5.9, font_size=14.5)
    s_p = ROOT / 'evidence/tahap8/17-grafik-sensitivitas-kriteria.png'
    if s_p.is_file():
        s8.shapes.add_picture(str(s_p), Inches(6.7), Inches(1.45), width=Inches(6.1))

    # Slide 9: Moran, LISA & PCA
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "8. Autokorelasi Spasial (Moran's I & LISA) serta PCA Kelurahan", 'Koreksi FDR Benjamini–Hochberg & Efek Skala (MAUP)')
    add_bullets(s9, [
        "Global Moran's I raster (n=87.421, Queen): I = 0,852645, Z = 501,30, p_perm = 0,0010 (positif sangat kuat).",
        'LISA FDR (q<0,05): 27.037 sel signifikan (30,93%) — Hotspot HH 143,25 ha (Sukoharjo 42,48%), Coldspot LL 125,95 ha (Oro-Oro Dowo 30,16%).',
        "Moran's I tingkat kelurahan (n=11): I = 0,024603 (p = 0,508, tidak signifikan -> efek skala agregasi).",
        'PCA 11 kelurahan: PC1+PC2 = 75,08% variansi; K-Means PC1 optimal k = 3 (silhouette = 0,6106).',
    ], width=5.8, font_size=14)
    l_p = ROOT / 'evidence/tahap9/02-lisa-fdr-vs-raw.png'
    if l_p.is_file():
        s9.shapes.add_picture(str(l_p), Inches(6.6), Inches(1.45), width=Inches(6.3))

    # Slide 10: Evaluation & Individual
    s10 = prs.slides.add_slide(blank)
    add_header(s10, '9. Evaluasi Akurasi Sementara & Eksperimen Individual', 'Transparansi Performa WP Lapangan & Dekomposisi Bobot Erai (*0088)')
    add_bullets(s10, [
        'Uji WP Lapangan Sementara (n=95): WP-AHP OA = 51,58% (κ = 0,0700) vs WP-Entropy OA = 40,00% (κ = 0,0568); McNemar p = 0,0522.',
        'Penyebab utama kesenjangan: variabel mikro tepi jalan (larangan berhenti, bahu sempit, parkir liar) tidak terekam pada OSM & citra 10 m.',
        'Eksperimen Individual Erai (*0088 — 30 m, buffer 250 m, GLCM 7×7, bobot C3=0,375 & C4=0,375): berubah 39,17% vs kelompok (isolasi bobot murni 10 m = 27,35%; Moran I = 0,554945).',
        'Tiga anggota lain (Firman, Hafiz, Farah): data survei, AHP 3×3, jurnal & laporan DOCX/PDF siap; eksperimen NIM menunggu konfirmasi NIM resmi.',
    ])

    # Slide 11: WebGIS & Live Demo
    s11 = prs.slides.add_slide(blank)
    add_header(s11, '10. Demonstrasi WebGIS & Verifikasi Langsung Dosen', 'Node.js · Express · Leaflet · PostGIS · Demo < 2 Detik')
    add_bullets(s11, [
        'WebGIS: 12 layer publik PostGIS, basemap Esri Street/Imagery/OSM, filter AHP vs Entropy, filter sensitivitas aktual (66 poligon), kueri radius meter (ST_DWithin), masukan masyarakat tervalidasi spasial.',
        'Keamanan publik: ekspor DB publik berbasis allowlist (ZERO survei individu, ZERO catatan bebas, masukan_masyarakat skema kosong) + SSL produksi verify-full.',
        'Demo Live Dosen (`RUN_DEMO_DOSEN.bat`): ubah bobot, buffer, resolusi, dan matriks Queen/Rook/KNN secara langsung (~1,2 detik) ke folder terisolasi tanpa menimpa hasil final!',
        'Status deployment: paket cloud produksi siap (`submission/webgis-public-deploy/`), belum dideploy ke URL publik (menunggu hosting terotorisasi).',
    ])

    # Slide 12: Limitations & Conclusion
    s12 = prs.slides.add_slide(blank)
    add_header(s12, '11. Keterbatasan Penelitian & Kesimpulan', 'Pelaporan Ilmiah Jujur & Rekomendasi Pengembangan Lanjutan')
    add_bullets(s12, [
        'Keterbatasan utama: konfirmasi foto manusia ditunda (0/101), GPS track belum tersedia, AHP individual > 0,10, sampel uji citra kecil (0 Lahan Terbuka), WorldCover 2021 vs Sentinel-2B 2026, κ WP rendah (0,07), validasi 15 lokasi narasumber belum masuk.',
        'Kesimpulan: Pipeline GIS-MCDA terpadu berhasil memetakan zona kesesuaian stabil (89,44%) & 15 kandidat awal di Klojen serta menyajikan WebGIS & 4 Peta A3 yang dapat direproduksi.',
        'Hasil model berstatus kandidat awal penelitian dan belum layak menjadi penetapan resmi titik berhenti tanpa verifikasi keselamatan lapangan langsung.',
        'Terima kasih — Siap melanjutkan ke sesi Demonstrasi Langsung & Tanya Jawab.',
    ])

    prs.save(str(sem_dir / 'presentasi-seminar-uas-gis.pptx'))


def write_checklist_final(out_path: Path) -> None:
    content = """# CHECKLIST PENGUMPULAN FINAL UAS SISTEM INFORMASI GEOGRAFIS

**Wilayah:** Kecamatan Klojen, Kota Malang | **Objek #3:** Titik Jemput Transportasi Daring | **Tenggat:** 16 Desember 2026

| No | Ketentuan Dosen (PDF UAS) | Bukti Implementasi | Lokasi File | Status | Kekurangan | Tindakan yang Masih Diperlukan |
|---:|---|---|---|---|---|---|
| 1 | Rumusan masalah, tujuan, & adaptasi 5 artikel acuan `[A1,A2,A3,A5,A6]` | Bab I–II artikel + Tabel 1 matriks adaptasi + 23 referensi ber-DOI nyata | `reports/final/artikel-ilmiah-kelompok.{docx,pdf}`, `docs/bibliografi.md` | **TERPENUHI** | Afiliasi prodi/email resmi belum diisi | Lengkapi baris afiliasi di header artikel |
| 2 | Survei lapangan KoboToolbox (≥100 kelompok, ≥25/anggota) + foto tulisan tangan NIM/tanggal | 101 pengiriman asli + 101 foto cocok UUID (`25/25/25/26`), audit 8 dimensi (95 WP, 19 citra) | `data/raw/survey/`, `data/processed/survey/datasets-tahap4-1/` | **TERPENUHI SEBAGIAN** | Konfirmasi foto manusia ditunda (`0/101`), GPS track `.gpx` asli belum tersedia | Selesaikan pemeriksaan manual foto di `photo-review.html` bila diminta dosen |
| 3 | Basis data PostgreSQL + PostGIS + ≥5 kueri SQL spasial aktual | `uas_gis_klojen` (PG 17.12 / PostGIS 3.7.0), GiST, 7 kueri SQL spasial dieksekusi nyata | `database/`, `docs/audit-ketentuan-uas.md`, `data/processed/audit_spatial_queries.json` | **TERPENUHI** | — | — |
| 4 | Pengolahan Sentinel-2 L2A + GLCM + RF vs SVM (C4) | Scene 11 Okt 2026, 16 fitur (6 band+3 indeks+7 GLCM 5×5), baseline `tahap5-svm-v1` (Spatial CV 90,72%) | `analysis/remote_sensing/`, `models/`, `docs/tahap-5-sentinel-glcm-klasifikasi.md` | **TERPENUHI** | Label latih weak WorldCover 2021 vs citra 2026 | Dokumentasi keterbatasan telah dicantumkan |
| 5 | Lima raster kriteria C1–C5 sejajar 10 m (EPSG:32749) | Grid kanonis `569×321` (`87.421` sel valid = `874,21 ha`), skor 1–5 seragam | `data/processed/criteria/`, `docs/tahap-6-raster-kriteria.md` | **TERPENUHI** | — | — |
| 6 | Pembobotan AHP & Shannon Entropy | AHP 4 narasumber (`CR gabungan = 0,091319`) vs Entropy (`ρ = −0,90`) | `analysis/weighting/`, `docs/tahap-7-pembobotan-ahp-entropy.md` | **TERPENUHI SEBAGIAN** | CR individual `N1–N4 > 0,10` (terdokumentasi jujur) | Catatan keputusan metodologis telah dicantumkan |
| 7 | Weighted Product (`S`, `V`, 3 kelas) & Sensitivitas OAT ±20% | WP-AHP (Tinggi `43,54%`) vs WP-Entropy (`22,75%` beda); OAT ±20%: `78.191` (`89,44%`) stabil, `9.230` (`10,56%`) sensitif | `analysis/weighted_product/`, `docs/tahap-8-weighted-product-sensitivitas.md` | **TERPENUHI** | — | — |
| 8 | Global Moran's I, LISA (FDR), & PCA + Clustering kelurahan | Moran raster `I=0,852645` (`p=0,001`), LISA FDR `30,93%`, PCA `75,08%` (`k=3`) | `analysis/spatial_statistics/`, `docs/tahap-9-moran-lisa-pca.md` | **TERPENUHI** | — | — |
| 9 | Evaluasi akurasi (Confusion Matrix, Kappa, McNemar) | Uji citra Tier 1/2 (SVM `73,33%` vs RF `40,00%`, `p=0,125`) & WP (`51,58%`, `κ=0,07`) | `analysis/evaluation/`, `docs/tahap-10-evaluasi-akurasi.md` | **TERPENUHI SEBAGIAN** | Status sementara (foto `0/101`), Kelas 3 `0` sampel aktual | Selesaikan konfirmasi foto untuk menaikkan status |
| 10 | Aplikasi WebGIS interaktif PostGIS + Leaflet + Deployment publik | 12 layer, Esri basemap, filter sensitivitas aktual, radius `ST_DWithin`, masukan publik, `Dockerfile`/`render.yaml`, allowlist dump publik | `web/`, `submission/webgis-public-deploy/`, `docs/panduan-deployment-webgis.md` | **TERPENUHI SEBAGIAN** | Belum dideploy ke URL HTTPS publik | Deploy menggunakan `submission/webgis-public-deploy/` bila hosting tersedia |
| 11 | Validasi 15 lokasi kandidat (`KND_01–KND_15`) oleh narasumber | Instrumen XLSX + HTML + Google Forms + pipeline impor bertahap & audit DB lulus uji | `data/processed/wp/validasi-15-lokasi-narasumber.{xlsx,html}`, `analysis/tahap12/` | **MENUNGGU DATA** | Belum ada jawaban narasumber (`0` respons) | Sebarkan formulir lalu jalankan `import_validation.py --apply` |
| 12 | Empat peta kartografi A3 (PDF A3 + PNG 300 DPI + QGZ final) | 4 peta A3 Portrait (`297×420 mm`), inset Kota Malang BIG 2026, legenda bersih tanpa `Band 1`, statistik tersinkron | `maps/final/01..04-*.{pdf,png}`, `maps/klojen-peta-final.qgz` | **TERPENUHI** | — | — |
| 13 | Eksperimen individual NIM + laporan DOCX/PDF 4 anggota | Erai (`*0088`) penuh + dekomposisi bobot 10 m + peta 3 sel; Firman/Hafiz/Farah survei+AHP+laporan siap | `individual/{erai,firman,hafiz,farah}/` | **MENUNGGU DATA** | NIM resmi Firman, Hafiz, & Farah belum dikonfirmasi | Jalankan `RUN_INDIVIDUAL.bat --member <slug> --nim <NIM>` |
| 14 | Perhitungan manual tulisan tangan WP 3 sel & AHP 3×3 | Panduan langkah demi langkah + pembanding program siap; kasus NoData literal Erai dilaporkan | `individual/*/panduan_hitung_tangan_*.md` | **MEMERLUKAN KONFIRMASI DOSEN** | Foto tulisan tangan mahasiswa belum dibuat; indeks literal Erai jatuh di NoData | Konfirmasi dosen untuk alternatif valid & salin ke kertas |
| 15 | Jurnal kerja harian (3–5 baris/hari) & 4 refleksi mahasiswa | Template jurnal berbasis log/commit aktual & bahan refleksi tiap anggota tersedia | `individual/*/jurnal_kerja_template.md`, `panduan_refleksi.md` | **BELUM TERPENUHI** | Isian pengalaman pribadi mahasiswa belum ditulis | Tiap anggota melengkapi jurnal & refleksi mandiri |
| 16 | Draf artikel ilmiah kelompok (8–12 halaman, template SINTA 2) | Jurnal RESTI (SINTA 2): **10 halaman A4** PDF + DOCX dapat diedit + BibTeX (23 ref) | `reports/final/artikel-ilmiah-kelompok.{docx,pdf}`, `referensi.bib` | **TERPENUHI** | Status draf sementara menunggu afiliasi & hasil Tahap 12 | Isi afiliasi resmi & perbarui bila validasi T12 masuk |
| 17 | Reproduksibilitas, Master Launcher, Demo Dosen (<10 mnt), Deklarasi AI & 5 ZIP | `RUN_PROJECT.bat`, `RUN_DEMO_DOSEN.bat` (~1,2 dtk), `docs/deklarasi-penggunaan-ai.md`, 5 ZIP teruji ekstraksi | `RUN_PROJECT.bat`, `RUN_DEMO_DOSEN.bat`, `submission/*.zip` | **TERPENUHI** | — | — |
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding='utf-8')


def package_and_verify_zip(src_dir: Path, zip_path: Path, readme_text: str) -> dict:
    # Write README + MANIFEST + SHA256SUMS inside src_dir before zipping
    (src_dir / 'README.md').write_text(readme_text, encoding='utf-8')

    files = sorted([p for p in src_dir.rglob('*') if p.is_file() and p.name not in {'MANIFEST.json', 'SHA256SUMS.txt'}])
    manifest_entries = []
    sha_lines = []
    for f in files:
        rel = f.relative_to(src_dir).as_posix()
        # Security guard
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

    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted([p for p in src_dir.rglob('*') if p.is_file()]):
            zf.write(f, f.relative_to(src_dir).as_posix())

    # Test ZIP integrity + extract into isolated temp folder + audit names
    with zipfile.ZipFile(zip_path, 'r') as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f'ZIP korup pada {bad}')
        names = zf.namelist()
        for nm in names:
            parts = set(Path(nm).parts)
            if parts & FORBIDDEN_ZIP_PARTS or Path(nm).name == '.env':
                raise RuntimeError(f'Kebocoran file terlarang di ZIP {zip_path.name}: {nm}')
        with tempfile.TemporaryDirectory() as td:
            zf.extractall(td)
            extracted_count = sum(1 for p in Path(td).rglob('*') if p.is_file())
            if extracted_count != len(names):
                raise RuntimeError(f'Ekstraksi tidak lengkap pada {zip_path.name}: {extracted_count} vs {len(names)}')

    zip_sha = sha256_file(zip_path)
    zip_path.with_suffix('.zip.sha256').write_text(f'{zip_sha}  {zip_path.name}\n', encoding='ascii')
    return {
        'zip': zip_path.relative_to(ROOT).as_posix(),
        'bytes': zip_path.stat().st_size,
        'sha256': zip_sha,
        'file_count': len(names),
        'extract_test_ok': True,
    }


def build_public_webgis_deploy_bundle(latest_public_dump: Path) -> dict:
    """Bangun paket deployment WebGIS publik mandiri tanpa data privat dan tanpa path D:\\Project\\GIS."""
    pub = SUB / 'webgis-public-deploy'
    if pub.exists():
        shutil.rmtree(pub)
    pub.mkdir(parents=True, exist_ok=True)

    # Copy WebGIS app source (no node_modules, no .env)
    for item in ('package.json', 'package-lock.json', 'server.cjs', 'db.cjs', 'smoke-db.cjs', 'Dockerfile', 'render.yaml', '.env.production.example'):
        safe_copy(ROOT / 'web' / item, pub / item)
    for sub in ('middleware', 'routes', 'services', 'public'):
        safe_copy(ROOT / 'web' / sub, pub / sub)

    # Bundle ONLY allowlisted public JSON artifacts & public evidence PNGs into ./public-data/
    pd_dir = pub / 'public-data'
    public_jsons = [
        'data/processed/weights/weights_summary.json',
        'data/processed/wp/wp_classification_manifest.json',
        'data/processed/wp/comparison/wp_comparison_manifest.json',
        'data/processed/wp/sensitivity/sensitivity_manifest.json',
        'data/processed/spatial_stats/lisa_summary.json',
        'data/processed/spatial_stats/pca_clustering_summary.json',
        'data/processed/evaluation/landcover_evaluation_summary.json',
        'data/processed/evaluation/wp_evaluation_summary.json',
    ]
    for rel in public_jsons:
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

    # Copy allowlisted public DB dump
    if latest_public_dump and latest_public_dump.is_file():
        safe_copy(latest_public_dump, pub / 'database' / latest_public_dump.name)
        safe_copy(latest_public_dump.with_suffix('.sha256'), pub / 'database' / latest_public_dump.with_suffix('.sha256').name)
        safe_copy(latest_public_dump.with_suffix('.json'), pub / 'database' / latest_public_dump.with_suffix('.json').name)
    safe_copy(ROOT / 'docs/panduan-deployment-webgis.md', pub / 'DEPLOY_GUIDE.md')
    return {'dir': pub.relative_to(ROOT).as_posix(), 'file_count': sum(1 for p in pub.rglob('*') if p.is_file())}


def main() -> None:
    if SUB.exists():
        shutil.rmtree(SUB)
    SUB.mkdir(parents=True, exist_ok=True)

    # Find latest private full backup & latest public WebGIS dump
    bdir = ROOT / 'database/backup'
    pub_dumps = sorted(bdir.glob('webgis_public_*.dump'), key=lambda p: p.stat().st_mtime)
    priv_dumps = sorted([p for p in bdir.glob('*.dump') if not p.name.startswith('webgis_public_')], key=lambda p: p.stat().st_mtime)
    latest_pub = pub_dumps[-1] if pub_dumps else None
    latest_priv = priv_dumps[-1] if priv_dumps else None

    # 1. Checklist UAS Final
    chk_path = SUB / 'CHECKLIST_UAS_FINAL.md'
    write_checklist_final(chk_path)

    # 2. Paket Kelompok (submission/kelompok/)
    kel = SUB / 'kelompok'
    # 01-artikel
    for f in ('artikel-ilmiah-kelompok.docx', 'artikel-ilmiah-kelompok.pdf', 'referensi.bib', 'artikel_manifest.json'):
        safe_copy(ROOT / 'reports/final' / f, kel / '01-artikel' / f)
    # 02-peta-A3
    safe_copy(ROOT / 'maps/final', kel / '02-peta-A3')
    safe_copy(ROOT / 'maps/klojen-peta-final.qgz', kel / '02-peta-A3/klojen-peta-final.qgz')
    # 03-source-code
    safe_copy(ROOT / 'analysis', kel / '03-source-code/analysis')
    for f in ('requirements.txt', '.env.example', '.gitignore', 'RUN_PROJECT.bat', 'RUN_WEBGIS.bat', 'RUN_INDIVIDUAL.bat', 'RUN_DEMO_DOSEN.bat', 'RUN_TAHAP4.bat', 'RUN_TAHAP5.bat', 'RUN_TAHAP6_8.bat', 'RUN_TAHAP9_10.bat', 'RUN_TAHAP11_1.bat'):
        safe_copy(ROOT / f, kel / '03-source-code' / f)
    # 04-database
    for f in (ROOT / 'database').glob('*'):
        if f.is_file():
            safe_copy(f, kel / '04-database/scripts' / f.name)
    if latest_priv:
        safe_copy(latest_priv, kel / '04-database/backup_privat' / latest_priv.name)
        safe_copy(latest_priv.with_suffix('.sha256'), kel / '04-database/backup_privat' / latest_priv.with_suffix('.sha256').name)
        safe_copy(latest_priv.with_suffix('.json'), kel / '04-database/backup_privat' / latest_priv.with_suffix('.json').name)
    if latest_pub:
        safe_copy(latest_pub, kel / '04-database/backup_webgis_publik' / latest_pub.name)
        safe_copy(latest_pub.with_suffix('.sha256'), kel / '04-database/backup_webgis_publik' / latest_pub.with_suffix('.sha256').name)
        safe_copy(latest_pub.with_suffix('.json'), kel / '04-database/backup_webgis_publik' / latest_pub.with_suffix('.json').name)
    # 05-data-penelitian (raw survey CSV, AHP CSV, manifests, 15 candidates, spatial query audit; excluding huge Sentinel raw COGs to keep ZIP crisp & reproducible via acquisition scripts)
    safe_copy(ROOT / 'data/raw/survey/photos/survei-kobotoolbox.csv', kel / '05-data-penelitian/raw/survei-kobotoolbox.csv')
    safe_copy(ROOT / 'data/raw/ahp/jawaban-ahp.csv', kel / '05-data-penelitian/raw/jawaban-ahp.csv')
    safe_copy(ROOT / 'data/processed/audit_spatial_queries.json', kel / '05-data-penelitian/audit_spatial_queries.json')
    for f in ('prep_tahap12_kandidat_15_lokasi.csv', 'prep_tahap12_kandidat_15_lokasi.geojson', 'validasi-15-lokasi-narasumber.xlsx', 'validasi-15-lokasi-narasumber.html'):
        safe_copy(ROOT / 'data/processed/wp' / f, kel / '05-data-penelitian/tahap12' / f)
    for rel in (
        'data/processed/weights/weights_summary.json',
        'data/processed/wp/wp_classification_manifest.json',
        'data/processed/wp/comparison/wp_comparison_manifest.json',
        'data/processed/wp/sensitivity/sensitivity_manifest.json',
        'data/processed/spatial_stats/lisa_summary.json',
        'data/processed/spatial_stats/pca_clustering_summary.json',
        'data/processed/evaluation/landcover_evaluation_summary.json',
        'data/processed/evaluation/wp_evaluation_summary.json',
        'models/tahap5_model_manifest.json',
    ):
        safe_copy(ROOT / rel, kel / '05-data-penelitian/manifests' / Path(rel).name)
    # 06-webgis
    safe_copy(ROOT / 'web', kel / '06-webgis')
    # 07-bukti-proses
    for st in ('tahap7', 'tahap8', 'tahap9', 'tahap10', 'tahap15'):
        safe_copy(ROOT / 'evidence' / st, kel / '07-bukti-proses' / st)
    # 08-dokumentasi
    safe_copy(ROOT / 'docs', kel / '08-dokumentasi')
    safe_copy(ROOT / 'README.md', kel / '08-dokumentasi/README_REPO.md')
    # 09-seminar
    build_seminar_materials(kel / '09-seminar')
    # 10-checklist
    safe_copy(chk_path, kel / '10-checklist/CHECKLIST_UAS_FINAL.md')

    # 3. Paket WebGIS Publik Deployment Terpisah
    pub_bundle_info = build_public_webgis_deploy_bundle(latest_pub)

    # 4. Paket Individual (submission/individual/{erai,firman,hafiz,farah}/)
    members = json.loads((ROOT / 'individual/members_config.json').read_text(encoding='utf-8'))
    zip_results = []

    zip_results.append(package_and_verify_zip(
        kel,
        SUB / 'UAS_GIS_Kelompok_Klojen.zip',
        '# Paket Pengumpulan Kelompok — UAS SIG Kecamatan Klojen (2026)\n\n'
        'Paket penelitian privat untuk diserahkan kepada dosen. Berisi artikel ilmiah 10 halaman (DOCX/PDF/BibTeX), '
        '4 Peta A3 final + QGZ, source code, dump PostGIS privat & publik, data survei/AHP asli, WebGIS, bukti proses, '
        'dokumentasi lengkap (termasuk 7 kueri spasial & deklarasi AI), bahan seminar (PPTX + Q&A), dan checklist final.\n\n'
        'Catatan: Paket berstatus DRAF FINAL SEMENTARA (masih menunggu validasi narasumber Tahap 12, konfirmasi foto 0/101, dan NIM 3 anggota).\n',
    ))

    name_map = {'erai': 'Erai', 'firman': 'Firman', 'hafiz': 'Hafiz', 'farah': 'Farah'}
    for m in members:
        slug = m['slug']
        idir = SUB / 'individual' / slug
        safe_copy(ROOT / 'individual' / slug, idir)
        safe_copy(ROOT / 'analysis/individual/run_experiment.py', idir / 'scripts/run_experiment.py')
        safe_copy(ROOT / 'analysis/weighting/personal.py', idir / 'scripts/personal.py')
        status_note = (
            'Eksperimen personal berbasis NIM (*0088) LENGKAP; bukti tulisan tangan WP/AHP, jurnal harian, dan refleksi pribadi masih perlu dilengkapi mahasiswa.'
            if m.get('nim_confirmed')
            else 'STATUS MENUNGGU NIM RESMI: Berisi dataset survei individu, AHP 3x3, laporan DOCX/PDF status aktual, template jurnal & refleksi (TIDAK menyalin hasil anggota lain).'
        )
        zip_results.append(package_and_verify_zip(
            idir,
            SUB / f'UAS_GIS_Individual_{name_map[slug]}.zip',
            f'# Paket Tugas Individu — {m["name"]} (Surveyor {m["surveyor_code"]})\n\n'
            f'{status_note}\n',
        ))

    summary = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'public_webgis_deploy_bundle': pub_bundle_info,
        'zips': zip_results,
    }
    (SUB / 'submission_manifest.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Tahap 16 Submission & 5 ZIPs OK:')
    for z in zip_results:
        print(f"  {z['zip']}: {z['bytes']:,} bytes | files={z['file_count']} | extract_ok={z['extract_test_ok']} | sha256={z['sha256'][:16]}...")


if __name__ == '__main__':
    main()
