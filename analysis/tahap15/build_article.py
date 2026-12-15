"""Tahap 15 — Pembuatan Draf Artikel Ilmiah Kelompok (8–12 Halaman, Template Jurnal RESTI SINTA 2).

Menghasilkan:
  1. evidence/tahap15/01-diagram-alur-penelitian.png  (Diagram alur metodologi aktual 300 DPI)
  2. reports/final/referensi.bib                      (20 referensi ilmiah terverifikasi + 5 artikel acuan dosen)
  3. reports/final/artikel-ilmiah-kelompok.docx       (Draf DOCX dapat diedit, format 1-kolom header + 2-kolom isi RESTI)
  4. reports/final/artikel-ilmiah-kelompok.pdf        (Draf PDF terverifikasi 8–12 halaman, Times New Roman, IEEE style)
"""
from __future__ import annotations

import html as html_lib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'reports/final'
EV_DIR = ROOT / 'evidence/tahap15'
OUT_DIR.mkdir(parents=True, exist_ok=True)
EV_DIR.mkdir(parents=True, exist_ok=True)

CHROME_CANDIDATES = [
    Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
    Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
    Path(r'C:\Program Files\Microsoft\Edge\Application\msedge.exe'),
]


def find_browser() -> Path:
    for p in CHROME_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError('Browser headless Chrome/Edge tidak ditemukan.')


def build_flowchart_png() -> Path:
    """Bangun diagram alur metodologi aktual yang rapi pada resolusi 300 DPI."""
    fig, ax = plt.subplots(figsize=(10.0, 5.6), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 62)
    ax.axis('off')

    def box(x, y, w, h, title, body, fc='#f8fafc', ec='#1e3a8a', tc='#0f172a', fs=7.2):
        patch = FancyBboxPatch(
            (x, y), w, h, boxstyle='round,pad=0.6,rounding_size=1.4',
            facecolor=fc, edgecolor=ec, linewidth=1.25,
        )
        ax.add_patch(patch)
        ax.text(x + w / 2, y + h - 2.3, title, ha='center', va='top', fontsize=fs + 0.6, fontweight='bold', color=tc)
        ax.text(x + w / 2, y + h / 2 - 1.3, body, ha='center', va='center', fontsize=fs - 0.3, color='#1e293b', linespacing=1.22)

    def arrow(x1, y1, x2, y2):
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='->', color='#334155', lw=1.35))

    # Row 1: Data Acquisition
    box(2, 47, 29, 12.5, '1. Akuisisi Data Spasial Publik', 'Batas BIG (2026), OSM Jalan/Simpang/POI,\nPenduduk BPS 11 Kel., Sentinel-2B L2A\n(11 Okt 2026), ESA WorldCover 2021', fc='#eff6ff', ec='#1d4ed8')
    box(35.5, 47, 29, 12.5, '2. Survei Lapangan & Kuesioner AHP', '101 titik KoboToolbox + 101 foto asli\n(Audit 8 dimensi: 95 WP, 19 citra;\n0/101 foto disahkan) + 4 narasumber AHP', fc='#fefce8', ec='#b45309')
    box(69, 47, 29, 12.5, '3. Basis Data PostGIS (EPSG:32749)', 'PostgreSQL 17.12 / PostGIS 3.7.0\nGrid kanonis 10×10 m (569×321;\n87.421 piksel valid = 874,21 ha)', fc='#f0fdf4', ec='#15803d')
    arrow(31.6, 53.2, 34.9, 53.2)
    arrow(65.1, 53.2, 68.4, 53.2)

    # Row 2: Remote Sensing + Criteria + Weighting
    box(2, 27, 29, 13.5, '4. Penginderaan Jauh & GLCM (C4)', '6 band S2 + NDVI/NDBI/NDWI +\n7 tekstur GLCM 5×5 (B08) -> RF vs SVM\nBaseline: tahap5-svm-v1 (Spatial CV 90,72%)', fc='#f0fdfa', ec='#0f766e')
    box(35.5, 27, 29, 13.5, '5. Lima Raster Kriteria (Skor 1–5)', 'C1 Jarak POI · C2 Kepadatan Penduduk\nC3 Aksesibilitas Jalan · C4 Tutupan Lahan\nC5 Jarak Persimpangan (seluruh arah +)', fc='#eff6ff', ec='#1d4ed8')
    box(69, 27, 29, 13.5, '6. Pembobotan AHP vs Entropy', 'AHP Gabungan (CR=0,091319; C3=0,2973)\nvs Shannon Entropy (C2=0,3654)\nKorelasi Spearman ρ = -0,90', fc='#faf5ff', ec='#7e22ce')
    arrow(83.5, 46.4, 83.5, 43.2)
    ax.plot([16.5, 83.5], [43.2, 43.2], color='#334155', lw=1.2)
    arrow(16.5, 43.2, 16.5, 41.2)
    arrow(31.6, 33.8, 34.9, 33.8)
    arrow(65.1, 33.8, 68.4, 33.8)

    # Row 3: WP + Spatial Stats + Eval & WebGIS
    box(2, 6, 29, 14.5, '7. Weighted Product & Sensitivitas', 'Vektor S & V (87.421 sel), Equal Interval\nWP-AHP (Tinggi 43,54%) vs Entropy (22,75%)\nOAT ±20%: 89,44% stabil (78.191 sel)\n15 Kandidat (KND_01–KND_15)', fc='#ecfdf5', ec='#047857')
    box(35.5, 6, 29, 14.5, '8. Autokorelasi Spasial & PCA', "Global Moran's I = 0,852645 (p=0,001)\nLISA FDR q<0,05 (HH 143,25 ha, LL 125,95 ha)\nPCA 11 Kel. (PC1+PC2 = 75,08%, k=3)", fc='#fff7ed', ec='#c2410c')
    box(69, 6, 29, 14.5, '9. Evaluasi Independen & WebGIS', 'Uji Citra (SVM 73,33% vs RF 40,00%,\nMcNemar p=0,125) · WP (AHP 51,58%, κ=0,07)\nWebGIS Node/Leaflet + 4 Peta A3 + Validasi T12', fc='#fef2f2', ec='#b91c1c')
    arrow(83.5, 26.4, 83.5, 23.2)
    ax.plot([16.5, 83.5], [23.2, 23.2], color='#334155', lw=1.2)
    arrow(16.5, 23.2, 16.5, 21.2)
    arrow(31.6, 13.2, 34.9, 13.2)
    arrow(65.1, 13.2, 68.4, 13.2)

    ax.text(50, 60.8, 'Alur Metodologi Penelitian Kesesuaian Titik Jemput Transportasi Daring — Kecamatan Klojen, Kota Malang', ha='center', va='center', fontsize=9.5, fontweight='bold', color='#0f172a')
    out_png = EV_DIR / '01-diagram-alur-penelitian.png'
    fig.tight_layout(pad=0.3)
    fig.savefig(out_png, dpi=300)
    plt.close(fig)
    return out_png


REFERENCES = [
    (1, 'W. Bachriwindi et al., "Implementation of Web-Based Weighted Product Use Decision Support System to Determine the Post-Disaster Damage and Loss," Journal of Physics: Conference Series, vol. 1413, 2019. [Artikel Acuan A1]'),
    (2, 'A. T. W. Almais et al., "Principal Component Analysis-Based Data Clustering for Labeling of Level Damage Sector in Post-Natural Disasters," IEEE Access, vol. 11, 2023. [Artikel Acuan A2]'),
    (3, 'A. T. W. Almais et al., "SASSD: A Smart Assessment System for Sector Damage Post-Natural Disaster Using Artificial Neural Networks," in Proc. COSITE 2023, IEEE, 2023. [Artikel Acuan A3]'),
    (4, 'A. T. W. Almais et al., "Characterization of Structural Building Damage in Post-Disaster Using GLCM-PCA Analysis Integration," IEEE Access, vol. 12, 2024. [Artikel Acuan A5]'),
    (5, 'A. T. W. Almais et al., "Assessment of Post-Disaster Building Damage Levels Using Back-Propagation Neural Network Prediction Techniques," International Journal on Informatics Visualization (JOIV), vol. 9, no. 3, 2025. [Artikel Acuan A6]'),
    (6, 'S. Shaheen, A. Cohen, and I. Zohdy, Shared Mobility: Current Practices and Guiding Principles, Report No. FHWA-HOP-16-022. Washington, DC: U.S. Department of Transportation, Federal Highway Administration, 2016.'),
    (7, 'J. Malczewski and C. Rinner, Multicriteria Decision Analysis in Geographic Information Science. Berlin, Germany: Springer, 2015, doi: 10.1007/978-3-540-74757-4.'),
    (8, 'T. L. Saaty, The Analytic Hierarchy Process: Planning, Priority Setting, Resource Allocation. New York, NY, USA: McGraw-Hill, 1980.'),
    (9, 'C. E. Shannon, "A mathematical theory of communication," Bell System Technical Journal, vol. 27, no. 3, pp. 379–423, 1948, doi: 10.1002/j.1538-7305.1948.tb01338.x.'),
    (10, 'R. Daniels and C. Mulley, "Explaining walking distance to public transport: The dominance of public transport supply," Journal of Transport and Land Use, vol. 6, no. 2, pp. 5–20, 2013, doi: 10.5198/jtlu.v6i2.308.'),
    (11, 'A. El-Geneidy, M. Grimsrud, R. Wasfi, P. Tétreault, and J. Surprenant-Legault, "New evidence on walking distances to transit stops: Identifying redundancies and gaps using variable service areas," Transportation, vol. 41, no. 1, pp. 193–211, 2014, doi: 10.1007/s11116-013-9508-z.'),
    (12, 'M. Wang and L. Mu, "Spatial disparities of Uber accessibility: An exploratory analysis in Atlanta, USA," Computers, Environment and Urban Systems, vol. 67, pp. 169–175, 2018, doi: 10.1016/j.compenvurbsys.2017.09.003.'),
    (13, 'Transportation Research Board (TRB), Access Management Manual, 2nd ed. Washington, DC: National Academies Press, 2014.'),
    (14, 'R. M. Haralick, K. Shanmugam, and I. Dinstein, "Textural features for image classification," IEEE Transactions on Systems, Man, and Cybernetics, vol. SMC-3, no. 6, pp. 610–621, 1973, doi: 10.1109/TSMC.1973.4309314.'),
    (15, 'M. Hall-Beyer, "Practical guidelines for choosing GLCM textures to use in landscape classification tasks over a range of moderate spatial scales," International Journal of Remote Sensing, vol. 38, no. 5, pp. 1312–1338, 2017, doi: 10.1080/01431161.2016.1278314.'),
    (16, 'L. Breiman, "Random forests," Machine Learning, vol. 45, no. 1, pp. 5–32, 2001, doi: 10.1023/A:1010933404324.'),
    (17, 'C. Cortes and V. Vapnik, "Support-vector networks," Machine Learning, vol. 20, no. 3, pp. 273–297, 1995, doi: 10.1007/BF00994018.'),
    (18, 'D. R. Roberts et al., "Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure," Ecography, vol. 40, no. 8, pp. 913–929, 2017, doi: 10.1111/ecog.02881.'),
    (19, 'P. A. P. Moran, "Notes on continuous stochastic phenomena," Biometrika, vol. 37, no. 1/2, pp. 17–23, 1950, doi: 10.1093/biomet/37.1-2.17.'),
    (20, 'L. Anselin, "Local Indicators of Spatial Association—LISA," Geographical Analysis, vol. 27, no. 2, pp. 93–115, 1995, doi: 10.1111/j.1538-4632.1995.tb00338.x.'),
    (21, 'Y. Benjamini and Y. Hochberg, "Controlling the false discovery rate: A practical and powerful approach to multiple testing," Journal of the Royal Statistical Society: Series B, vol. 57, no. 1, pp. 289–300, 1995, doi: 10.1111/j.2517-6161.1995.tb02031.x.'),
    (22, 'J. Cohen, "A coefficient of agreement for nominal scales," Educational and Psychological Measurement, vol. 20, no. 1, pp. 37–46, 1960, doi: 10.1177/001316446002000104.'),
    (23, 'G. M. Foody, "Thematic map comparison: Evaluating the statistical significance of differences in classification accuracy," Photogrammetric Engineering & Remote Sensing, vol. 70, no. 5, pp. 627–633, 2004, doi: 10.14358/PERS.70.5.627.'),
]


def write_bibtex() -> Path:
    bib = """@article{bachriwindi2019,
  author = {Bachriwindi, W. and others},
  title = {Implementation of Web-Based Weighted Product Use Decision Support System to Determine the Post-Disaster Damage and Loss},
  journal = {Journal of Physics: Conference Series},
  volume = {1413},
  year = {2019}
}
@article{almais2023pca,
  author = {Almais, A. T. W. and others},
  title = {Principal Component Analysis-Based Data Clustering for Labeling of Level Damage Sector in Post-Natural Disasters},
  journal = {IEEE Access},
  volume = {11},
  year = {2023}
}
@inproceedings{almais2023sassd,
  author = {Almais, A. T. W. and others},
  title = {SASSD: A Smart Assessment System for Sector Damage Post-Natural Disaster Using Artificial Neural Networks},
  booktitle = {Proc. COSITE 2023},
  publisher = {IEEE},
  year = {2023}
}
@article{almais2024glcm,
  author = {Almais, A. T. W. and others},
  title = {Characterization of Structural Building Damage in Post-Disaster Using GLCM-PCA Analysis Integration},
  journal = {IEEE Access},
  volume = {12},
  year = {2024}
}
@article{almais2025joiv,
  author = {Almais, A. T. W. and others},
  title = {Assessment of Post-Disaster Building Damage Levels Using Back-Propagation Neural Network Prediction Techniques},
  journal = {International Journal on Informatics Visualization (JOIV)},
  volume = {9},
  number = {3},
  year = {2025}
}
@techreport{shaheen2016,
  author = {Shaheen, S. and Cohen, A. and Zohdy, I.},
  title = {Shared Mobility: Current Practices and Guiding Principles},
  number = {FHWA-HOP-16-022},
  institution = {U.S. Department of Transportation, FHWA},
  year = {2016}
}
@book{malczewski2015,
  author = {Malczewski, J. and Rinner, C.},
  title = {Multicriteria Decision Analysis in Geographic Information Science},
  publisher = {Springer},
  year = {2015},
  doi = {10.1007/978-3-540-74757-4}
}
@book{saaty1980,
  author = {Saaty, T. L.},
  title = {The Analytic Hierarchy Process: Planning, Priority Setting, Resource Allocation},
  publisher = {McGraw-Hill},
  year = {1980}
}
@article{shannon1948,
  author = {Shannon, C. E.},
  title = {A mathematical theory of communication},
  journal = {Bell System Technical Journal},
  volume = {27},
  number = {3},
  pages = {379--423},
  year = {1948},
  doi = {10.1002/j.1538-7305.1948.tb01338.x}
}
@article{daniels2013,
  author = {Daniels, R. and Mulley, C.},
  title = {Explaining walking distance to public transport: The dominance of public transport supply},
  journal = {Journal of Transport and Land Use},
  volume = {6},
  number = {2},
  pages = {5--20},
  year = {2013},
  doi = {10.5198/jtlu.v6i2.308}
}
@article{elgeneidy2014,
  author = {El-Geneidy, A. and Grimsrud, M. and Wasfi, R. and T{\\'e}treault, P. and Surprenant-Legault, J.},
  title = {New evidence on walking distances to transit stops: Identifying redundancies and gaps using variable service areas},
  journal = {Transportation},
  volume = {41},
  number = {1},
  pages = {193--211},
  year = {2014},
  doi = {10.1007/s11116-013-9508-z}
}
@article{wang2018,
  author = {Wang, M. and Mu, L.},
  title = {Spatial disparities of Uber accessibility: An exploratory analysis in Atlanta, USA},
  journal = {Computers, Environment and Urban Systems},
  volume = {67},
  pages = {169--175},
  year = {2018},
  doi = {10.1016/j.compenvurbsys.2017.09.003}
}
@book{trb2014,
  author = {{Transportation Research Board}},
  title = {Access Management Manual},
  edition = {2nd},
  publisher = {National Academies Press},
  year = {2014}
}
@article{haralick1973,
  author = {Haralick, R. M. and Shanmugam, K. and Dinstein, I.},
  title = {Textural features for image classification},
  journal = {IEEE Transactions on Systems, Man, and Cybernetics},
  volume = {SMC-3},
  number = {6},
  pages = {610--621},
  year = {1973},
  doi = {10.1109/TSMC.1973.4309314}
}
@article{hallbeyer2017,
  author = {Hall-Beyer, M.},
  title = {Practical guidelines for choosing GLCM textures to use in landscape classification tasks over a range of moderate spatial scales},
  journal = {International Journal of Remote Sensing},
  volume = {38},
  number = {5},
  pages = {1312--1338},
  year = {2017},
  doi = {10.1080/01431161.2016.1278314}
}
@article{breiman2001,
  author = {Breiman, L.},
  title = {Random forests},
  journal = {Machine Learning},
  volume = {45},
  number = {1},
  pages = {5--32},
  year = {2001},
  doi = {10.1023/A:1010933404324}
}
@article{cortes1995,
  author = {Cortes, C. and Vapnik, V.},
  title = {Support-vector networks},
  journal = {Machine Learning},
  volume = {20},
  number = {3},
  pages = {273--297},
  year = {1995},
  doi = {10.1007/BF00994018}
}
@article{roberts2017,
  author = {Roberts, D. R. and Bahn, V. and Ciuti, S. and Boyce, M. S. and Elith, J. and Guillera-Arroita, G. and Dormann, C. F.},
  title = {Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure},
  journal = {Ecography},
  volume = {40},
  number = {8},
  pages = {913--929},
  year = {2017},
  doi = {10.1111/ecog.02881}
}
@article{moran1950,
  author = {Moran, P. A. P.},
  title = {Notes on continuous stochastic phenomena},
  journal = {Biometrika},
  volume = {37},
  number = {1/2},
  pages = {17--23},
  year = {1950},
  doi = {10.1093/biomet/37.1-2.17}
}
@article{anselin1995,
  author = {Anselin, L.},
  title = {Local Indicators of Spatial Association--LISA},
  journal = {Geographical Analysis},
  volume = {27},
  number = {2},
  pages = {93--115},
  year = {1995},
  doi = {10.1111/j.1538-4632.1995.tb00338.x}
}
@article{benjamini1995,
  author = {Benjamini, Y. and Hochberg, Y.},
  title = {Controlling the false discovery rate: A practical and powerful approach to multiple testing},
  journal = {Journal of the Royal Statistical Society: Series B (Methodological)},
  volume = {57},
  number = {1},
  pages = {289--300},
  year = {1995},
  doi = {10.1111/j.2517-6161.1995.tb02031.x}
}
@article{cohen1960,
  author = {Cohen, J.},
  title = {A coefficient of agreement for nominal scales},
  journal = {Educational and Psychological Measurement},
  volume = {20},
  number = {1},
  pages = {37--46},
  year = {1960},
  doi = {10.1177/001316446002000104}
}
@article{foody2004,
  author = {Foody, G. M.},
  title = {Thematic map comparison: Evaluating the statistical significance of differences in classification accuracy},
  journal = {Photogrammetric Engineering & Remote Sensing},
  volume = {70},
  number = {5},
  pages = {627--633},
  year = {2004},
  doi = {10.14358/PERS.70.5.627}
}
"""
    p = OUT_DIR / 'referensi.bib'
    p.write_text(bib, encoding='utf-8')
    return p


def build_article_sections(flowchart_png: Path) -> dict[str, Any]:
    """Susun struktur konten artikel yang 100% sinkron dengan manifest aktual."""
    return {
        'journal_banner': 'DRAF ARTIKEL ILMIAH UAS SIG 2026 — MENGACU TEMPLATE JURNAL RESTI (SINTA 2, IAII) | STATUS: DRAF HASIL SEMENTARA',
        'title': 'Analisis Kesesuaian Lokasi Titik Jemput Transportasi Daring di Kecamatan Klojen, Kota Malang Menggunakan Metode AHP, Entropy, dan Weighted Product Berbasis Sistem Informasi Geografis',
        'authors': 'Erai Bagusalim1, Firman Fadilah Noor2, Hafiz Fiqul Ahmad3, Farah Aufa Huwaidah4',
        'affiliation': '1,2,3,4 Program Studi / Mata Kuliah Sistem Informasi Geografis (Afiliasi institusi dilengkapi mahasiswa sebelum pengumpulan akhir)',
        'abstract_en': (
            'Determining suitable pick-up locations for ride-hailing services in dense urban centers requires balancing activity demand, '
            'motorized road accessibility, urban land cover, and intersection traffic safety. This study evaluates spatial suitability for '
            'online transportation pick-up points across Kecamatan Klojen, Kota Malang (874.21 ha; 87,421 valid 10 m × 10 m raster cells '
            'in EPSG:32749) by integrating Sentinel-2B Level-2A multispectral and 5×5 GLCM texture land-cover classification (Random Forest vs SVM), '
            'five spatial criteria (C1–C5), Analytical Hierarchy Process (AHP) versus Shannon Entropy weighting, Weighted Product (WP) synthesis, '
            'One-At-a-Time (±20%) sensitivity analysis, Global Moran\'s I, FDR-corrected LISA, Principal Component Analysis (PCA), and a PostGIS/Leaflet WebGIS. '
            'Group AHP achieved an acceptable combined consistency ratio (CR = 0.091319; C3 = 0.2973 highest), whereas Entropy prioritized population density '
            '(C2 = 0.3654; Spearman ρ = −0.90), producing a 22.75% class disagreement. Baseline WP-AHP classifies 43.54% (380.61 ha) as High, 50.20% (438.86 ha) '
            'as Medium, and 6.26% (54.74 ha) as Low suitability, with 89.44% of cells (78,191 cells) remaining stable across ten ±20% weight scenarios and '
            '349.54 ha forming persistent High zones from which 15 candidate locations (KND_01–KND_15) are proposed. Raster-level WP-AHP exhibits strong positive '
            'spatial autocorrelation (Global Moran\'s I = 0.852645, p = 0.0010; 30.93% FDR-significant LISA cells), while PCA on 11 kelurahan captures 75.08% '
            'variance in two components (k = 3, silhouette = 0.6106). On provisional field candidates (0/101 human photo confirmation), SVM achieved 73.33% OA '
            '(Tier 1, n = 15) versus 40.00% for RF (exact McNemar p = 0.1250, non-significant), while WP-AHP attained 51.58% OA (κ = 0.0700, n = 95) versus '
            '40.00% for WP-Entropy (p = 0.0522). All outputs represent provisional model candidates awaiting expert validation and full field audit.'
        ),
        'keywords_en': 'AHP, Entropy, GLCM, LISA, Ride-Hailing Pick-Up Suitability, Weighted Product',
        'abstract_id': (
            'Penentuan lokasi titik jemput transportasi daring pada pusat kota yang padat memerlukan keseimbangan antara kedekatan pusat aktivitas, '
            'kepadatan penduduk, aksesibilitas jaringan jalan bermotor, kesesuaian tutupan lahan, dan keselamatan lalu lintas di sekitar persimpangan. '
            'Penelitian ini memodelkan kesesuaian spasial titik jemput transportasi daring di Kecamatan Klojen, Kota Malang (874,21 ha; 87.421 sel valid '
            'berukuran 10 × 10 m pada EPSG:32749) dengan mengintegrasikan klasifikasi tutupan lahan citra Sentinel-2B Level-2A dan tekstur GLCM 5×5 '
            '(Random Forest vs SVM), lima kriteria spasial (C1–C5), pembobotan Analytic Hierarchy Process (AHP) dan Shannon Entropy, sintesis Weighted Product (WP), '
            'analisis sensitivitas OAT ±20%, Global Moran\'s I, LISA terkoreksi FDR Benjamini–Hochberg, Principal Component Analysis (PCA) tingkat kelurahan, serta '
            'WebGIS berbasis PostGIS dan Leaflet. Matriks AHP gabungan empat narasumber mencapai CR = 0,091319 (< 0,10) dengan prioritas utama pada aksesibilitas '
            'jalan (C3 = 0,2973), sedangkan Entropy memprioritaskan kepadatan penduduk (C2 = 0,3654; Spearman ρ = −0,90) sehingga 22,75% sel berbeda kelas. '
            'Baseline WP-AHP mengklasifikasikan 43,54% wilayah (380,61 ha) sebagai Tinggi, 50,20% (438,86 ha) Sedang, dan 6,26% (54,74 ha) Rendah; sebanyak '
            '89,44% sel (78.191 sel) stabil pada 10 skenario ±20% dengan 349,54 ha zona Tinggi stabil yang melahirkan 15 kandidat lokasi (KND_01–KND_15). '
            'Nilai V WP-AHP menunjukkan autokorelasi spasial positif kuat pada skala raster (Moran\'s I = 0,852645; p = 0,0010; 30,93% sel LISA FDR signifikan), '
            'sementara PCA 11 kelurahan menjelaskan 75,08% variansi (k = 3). Pada evaluasi lapangan sementara (konfirmasi foto manusia 0/101), SVM mencapai OA '
            '73,33% (Tier 1, n = 15) dibandingkan RF 40,00% (McNemar p = 0,1250, tidak signifikan), dan WP-AHP memperoleh OA 51,58% (κ = 0,0700; n = 95) '
            'dibandingkan WP-Entropy 40,00% (p = 0,0522). Hasil ini berstatus draf sementara menunggu validasi narasumber dan pengesahan bukti lapangan.'
        ),
        'keywords_id': 'AHP, Entropy, GLCM, LISA, Titik Jemput Transportasi Daring, Weighted Product',
        'sections': [
            (
                'I. PENDAHULUAN',
                [
                    'Pertumbuhan layanan transportasi daring (ride-hailing) di kawasan perkotaan padat menimbulkan persoalan operasional di ruang jalan, terutama terkait penentuan titik jemput (pick-up point) yang mudah dijangkau penumpang sekaligus tidak mengganggu kelancaran lalu lintas [6]. Ketika penjemputan berlangsung secara acak di tepi jalan arteri padat atau terlalu dekat dengan area konflik persimpangan, kemacetan lokal dan risiko keselamatan meningkat secara nyata [13]. Kecamatan Klojen sebagai pusat pemerintahan, pendidikan, perdagangan, stasiun kereta api, dan aktivitas publik Kota Malang menghadapi konsentrasi permintaan perjalanan yang tinggi namun memiliki keterbatasan ruang berhenti tepi jalan di banyak koridor bersejarah.',
                    'Permasalahan pemilihan lokasi titik jemput bersifat multikriteria dan spasial sehingga memerlukan kerangka Geographic Information System Multi-Criteria Decision Analysis (GIS-MCDA) yang mampu memadukan data infrastruktur jaringan, demografi, pemanfaatan ruang, dan kondisi permukaan lahan secara eksplisit [7]. Berbeda dari pendekatan penilaian tunggal, kombinasi pembobotan subjektif berbasis pakar atau pengguna melalui Analytic Hierarchy Process (AHP) [8] dengan pembobotan objektif berbasis variasi informasi melalui Shannon Entropy [9] memungkinkan peneliti menilai sensitivitas keputusan terhadap perbedaan paradigma bobot sebelum merekomendasikan lokasi kandidat.',
                    'Penelitian ini merumuskan empat permasalahan utama: (1) bagaimana memetakan kesesuaian tutupan lahan perkotaan di Kecamatan Klojen menggunakan citra Sentinel-2B Level-2A dan fitur tekstur Gray-Level Co-occurrence Matrix (GLCM) sebagai dasar kriteria C4; (2) bagaimana perbandingan bobot AHP kelompok versus Shannon Entropy memengaruhi hasil Weighted Product (WP) dan stabilitas sensitivitas pada resolusi 10 × 10 m; (3) bagaimana pola pengelompokan spasial (Global Moran\'s I, LISA, dan klaster PCA kelurahan) terbentuk di wilayah penelitian; serta (4) sejauh mana performa model klasifikasi citra dan WP berkesesuaian dengan data kandidat survei lapangan independen serta dapat diakses melalui WebGIS berbasis PostGIS.',
                    'Tujuan penelitian adalah membangun alur kerja spasial yang dapat direproduksi untuk menghasilkan peta kesesuaian titik jemput transportasi daring, peta sensitivitas bobot, peta autokorelasi spasial LISA, peta tutupan lahan C4, 15 kandidat lokasi rekomendasi awal, dan aplikasi WebGIS interaktif. Kebaruan operasional penelitian ini tidak diklaim sebagai studi pertama secara global, melainkan terletak pada integrasi terpadu lima metode dari artikel acuan penelitian sebelumnya [1]–[5]—yaitu WP, PCA clustering, survei lapangan terstruktur, ekstraksi tekstur GLCM, dan evaluasi matriks konfusi—ke dalam domain titik jemput transportasi daring resolusi 10 m dengan audit validasi survei delapan dimensi, koreksi pengujian berganda False Discovery Rate (FDR), uji signifikansi McNemar, dan transparansi penuh keterbatasan data lapangan.',
                ],
            ),
            (
                'II. PENELITIAN TERDAHULU DAN ADAPTASI ACUAN',
                [
                    'Kerangka analitis studi ini mengadaptasi secara kritis lima artikel acuan mata kuliah [1]–[5] yang semula dikembangkan untuk penilaian kerusakan pascabencana, kemudian disesuaikan secara metodologis ke domain kesesuaian titik jemput transportasi daring berbasis GIS-MCDA [7]. Tabel 1 merangkum bagian yang diadaptasi, modifikasi yang diterapkan, dan alasan perubahannya agar tidak terjadi pencampuradukan metode yang tidak benar-benar dijalankan (misalnya jaringan saraf tiruan [3], [5] tidak dijalankan dalam eksperimen ini dan secara eksplisit diganti oleh Random Forest [16] dan Support Vector Machine [17]).',
                    'TABLE:TABEL_ADAPTASI',
                    'Selain lima artikel acuan tersebut, penetapan kriteria spasial merujuk literatur aksesibilitas transportasi dan penginderaan jauh. Jarak berjalan kaki penumpang menuju titik naik-turun angkutan umum dan layanan mobilitas bersama umumnya terkonsentrasi pada rentang 100–400 m [10], [11], sementara ketersediaan layanan ride-hailing berkorelasi erat dengan kepadatan penduduk dan kepadatan pusat aktivitas perkotaan [12]. Dari sisi manajemen akses jalan, badan jalan arteri berkecepatan tinggi serta zona fungsional di dekat persimpangan memerlukan kehati-hatian ruang berhenti [13]. Pada penginderaan jauh, fitur tekstur GLCM [14] dengan pemilihan ukuran jendela yang sesuai skala lanskap perkotaan [15] membantu membedakan area terbangun dari vegetasi dan lahan terbuka, namun evaluasi validitasnya wajib menghindari kebocoran spasial melalui spatial cross-validation [18] dan pengujian signifikansi komparatif menggunakan uji McNemar [23].',
                ],
            ),
            (
                'III. METODOLOGI PENELITIAN',
                [
                    'Wilayah penelitian mencakup seluruh 11 kelurahan di Kecamatan Klojen, Kota Malang (Kode PUM 35.73.02): Klojen, Rampal Celaket, Samaan, Kiduldalem, Sukoharjo, Kasin, Kauman, Oro-Oro Dowo, Bareng, Gading Kasri, dan Penanggungan. Seluruh data spasial diproyeksikan ke sistem koordinat analitis WGS 84 / UTM Zone 49S (EPSG:32749, satuan meter), sedangkan pertukaran data WebGIS dan sumber GPS menggunakan WGS 84 (EPSG:4326). Seluruh analisis raster dikunci pada grid kanonis kelompok beresolusi 10 × 10 m (dimensi 569 baris × 321 kolom) menghasilkan tepat 87.421 piksel valid (luas rasterisasi 874,21 ha; luas vektor batas BIG 874,08 ha). Gambar 1 menyajikan alur metodologi aktual yang dieksekusi end-to-end.',
                    'FIGURE:FLOWCHART',
                    'A. Akuisisi Data, Audit Survei 8 Dimensi, dan Basis Data PostGIS: Data spasial publik bersumber dari Batas Administrasi Badan Informasi Geospasial (BIG 2026), jaringan jalan (3.163 segmen), simpul persimpangan (2.246 titik), dan Point of Interest/POI (1.788 objek) dari OpenStreetMap (2026), kepadatan penduduk 11 kelurahan dari BPS/Disdukcapil Kota Malang (2026), citra Copernicus Sentinel-2B MSI Level-2A akuisisi 11 Oktober 2026 (scene S2B_T49MFM_20261011T024748_L2A; band B02, B03, B04, B08 10 m serta B11, B12, SCL 20 m diselaraskan ke 10 m), dan label latih lemah ESA WorldCover 2021 v200. Survei lapangan menggunakan KoboToolbox oleh empat surveyor menghasilkan 101 pengiriman asli dan 101 foto asli yang seluruhnya berada di dalam batas Kecamatan Klojen tanpa duplikat UUID. Kebijakan audit validasi delapan dimensi memisahkan validitas struktur (101/101), kelayakan kandidat evaluasi WP inklusif (95/101), dan kandidat uji citra independen (19 titik pada Tier 2 GPS ≤ 20 m dan 15 titik pada Tier 1 GPS ≤ 10 m). Seluruh layer disimpan pada PostgreSQL 17.12 / PostGIS 3.7.0 dengan indeks GiST. Karena keterbatasan tenggat waktu, konfirmasi manual foto oleh manusia ditunda (0/101 disahkan) dan GPS track asli belum tersedia; status ini dipertahankan secara jujur pada seluruh keluaran.',
                    'B. Klasifikasi Tutupan Lahan Berbasis Sentinel-2B dan GLCM (Kriteria C4): Sebanyak 16 fitur diekstraksi per piksel 10 m, meliputi 6 band reflektansi (B02, B03, B04, B08, B11, B12), 3 indeks spektral (NDVI, NDBI, NDWI), dan 7 fitur tekstur GLCM (contrast, dissimilarity, homogeneity, energy, correlation, ASM, entropy) menggunakan jendela 5×5 pada band B08 (kuantisasi 32 level) [14], [15]. Sampel latih lemah (n = 2.113 piksel) diambil dari ESA WorldCover 2021 untuk tiga kelas (1 = Area Terbangun/Permukaan Kedap Air, 2 = Vegetasi, 3 = Lahan Terbuka) dengan zona eksklusi spasial minimal 66,49 m di sekitar seluruh 101 titik survei sehingga nol titik survei masuk ke pelatihan. Model Random Forest [16] dan Support Vector Machine RBF [17] dievaluasi secara internal menggunakan Spatial Block Cross-Validation 5-fold [18] untuk mencegah kebocoran spasial, lalu diuji terpisah terhadap titik survei lapangan independen.',
                    'C. Pembentukan Lima Raster Kriteria (C1–C5) dan Reklasifikasi Skor 1–5: Urutan kriteria dipertahankan konstan pada seluruh tahap: C1 jarak pusat aktivitas (POI relevan terpilih), C2 kepadatan penduduk (agregat 11 kelurahan, jiwa/km²), C3 aksesibilitas jalan (jarak terhadap jalan bermotor motor=1 tanpa akses privat, ditambah penalti hierarki pada jalan primer/trunk karena keterbatasan ruang berhenti), C4 kesesuaian tutupan lahan (hasil SVM kandidat tahap5-svm-v1: Terbangun = 5, Lahan Terbuka = 3, Vegetasi = 1), dan C5 jarak persimpangan jalan berderajat ≥ 3 (skor rendah pada jarak terlalu dekat < 15 m karena area konflik lalu lintas [13], optimal pada 25–100 m). Seluruh raster direklasifikasi ke skala kesesuaian seragam 1 (Sangat Tidak Sesuai) hingga 5 (Sangat Sesuai) sehingga arah preferensi seluruh kriteria bersifat positif (benefit).',
                    'D. Pembobotan AHP vs Shannon Entropy dan Sintesis Weighted Product: Pembobotan subjektif AHP [8] dihitung dari matriks perbandingan berpasangan 5×5 empat narasumber (seluruhnya pengguna transportasi daring; narasumber kedua mantan pengemudi ojek online) yang digabung melalui rata-rata geometrik antar-elemen, dengan pemeriksaan rasio konsistensi CR = CI / RI (RI = 1,12 untuk n = 5). Pembobotan objektif Shannon Entropy [9] dihitung dari matriks keputusan seluruh 87.421 sel valid melalui proporsi pij, entropi ej = −k Σ pij ln(pij) dengan k = 1/ln(n), divergensi dj = 1 − ej, dan bobot wj = dj / Σ dj. Karena seluruh skor C1–C5 telah seragam searah positif, sintesis Weighted Product [1] untuk setiap sel i = 1..87.421 dihitung sebagai:',
                    'FORMULA:S_i = Π_{j=1}^{5} (x_{ij})^{w_j}   ;   V_i = S_i / Σ_{k=1}^{n} S_k   (dengan Σ_{j=1}^{5} w_j = 1, w_j > 0)',
                    'Nilai preferensi relatif Vi diklasifikasikan menjadi tiga kelas (Rendah, Sedang, Tinggi) menggunakan Equal Interval pada rentang [V_min, V_max] baseline WP-AHP (t1 = 7,9205×10⁻⁶; t2 = 1,1979×10⁻⁵) dan dikunci tetap saat membandingkan WP-Entropy serta 10 skenario sensitivitas One-At-a-Time (OAT ±20% sebelum re-normalisasi) [7] agar perpindahan kelas murni mencerminkan perturbasi bobot.',
                    'E. Autokorelasi Spasial, PCA, Evaluasi Akurasi, dan WebGIS: Autokorelasi spasial dianalisis langsung pada nilai V kontinu WP-AHP (n = 87.421 sel) menggunakan matriks bobot sparse Queen contiguity terstandardisasi baris (rerata 7,94 tetangga; 0 pulau) untuk Global Moran\'s I [19] dan Local Moran\'s I (LISA) [20] dengan 999 conditional permutation (seed = 42, α = 0,05) serta koreksi pengujian berganda FDR Benjamini–Hochberg [21]. Eksperimen tambahan dilakukan pada skala agregat 11 kelurahan. Untuk reduksi dimensi dan tipologi wilayah [2], PCA dengan standardisasi z-score diterapkan pada lima indikator non-redundan C1–C5 tingkat kelurahan (mean jarak POI, kepadatan penduduk, mean jarak jalan bermotor, persentase tutupan terbangun, mean jarak persimpangan) diikuti K-Means satu dimensi pada skor PC1 (k = 2..4 dievaluasi berdasarkan silhouette score). Evaluasi akurasi klasifikasi dan WP menghitung Overall Accuracy (OA), Cohen\'s Kappa [22], Producer\'s/User\'s Accuracy, dan uji McNemar exact binomial [23]. Seluruh layer publik disajikan melalui WebGIS Node.js/Express/Leaflet/PostGIS dengan pemisahan ketat data privat dan publik.',
                ],
            ),
            (
                'IV. HASIL PENELITIAN',
                [
                    'A. Klasifikasi Tutupan Lahan Sentinel-2B + GLCM (Kriteria C4): Pada fase pengembangan (Spatial Block CV 5-fold menggunakan weak label WorldCover 2021, n = 2.113), SVM menghasilkan OA 90,72% (κ = 0,8275) dibandingkan RF 87,84% (κ = 0,7749). Berdasarkan performa pengembangan dan evaluasi lapangan sementara, model SVM (tahap5-svm-v1) ditetapkan sebagai baseline C4. Peta tutupan lahan Klojen didominasi Area Terbangun/Permukaan Kedap Air seluas 725,24 ha (72.524 sel; 82,96%), diikuti Vegetasi 144,38 ha (14.438 sel; 16,52%), dan Lahan Terbuka 4,59 ha (459 sel; 0,53%).',
                    'B. Perbandingan Bobot AHP Kelompok vs Shannon Entropy: Matriks AHP gabungan empat narasumber menghasilkan CR = 0,091319 (< 0,10) sehingga diterima secara metodologis sebagai bobot kelompok, meskipun matriks individual N1–N4 secara terpisah belum memenuhi ambang konsistensi (CR masing-masing 0,2501; 0,1732; 0,6806; dan 0,2740). Sebagaimana terlihat pada Tabel 2 dan Gambar 2, kedua metode pembobotan menunjukkan kontras arah prioritas yang tajam dengan korelasi peringkat Spearman ρ = −0,90: AHP menempatkan aksesibilitas jalan (C3 = 0,2973) dan jarak pusat aktivitas (C1 = 0,2080) tertinggi, sedangkan Entropy menempatkan kepadatan penduduk (C2 = 0,3654) tertinggi karena variasi nilai spasial C2 paling lebar di antara 11 kelurahan.',
                    'TABLE:TABEL_BOBOT',
                    'FIGURE:BOBOT',
                    'C. Hasil Weighted Product, Perbandingan AHP vs Entropy, dan 15 Kandidat Lokasi: Sintesis WP-AHP pada 87.421 sel valid (874,21 ha) mengklasifikasikan 380,61 ha (43,54%; 38.061 sel) ke kelas Tinggi, 438,86 ha (50,20%; 43.886 sel) ke kelas Sedang, dan 54,74 ha (6,26%; 5.474 sel) ke kelas Rendah (Gambar 3). Ketika bobot Entropy diterapkan dengan ambang V terkunci, distribusi bergeser menjadi Tinggi 397,38 ha (45,46%), Sedang 387,33 ha (44,31%), dan Rendah 89,50 ha (10,24%); sebanyak 19.891 sel (22,75%; 198,91 ha) berpindah kelas dibandingkan WP-AHP (Pearson r nilai V = 0,8428; Spearman ρ = 0,8569).',
                    'FIGURE:PETA_WP',
                    'Dari zona kelas Tinggi yang tetap stabil pada seluruh 10 skenario sensitivitas (349,54 ha; 34.954 sel), disaring 15 kandidat lokasi rekomendasi awal (KND_01–KND_15) dengan jarak minimal antar-kandidat 361,4 m tersebar di 8 kelurahan (Samaan, Bareng, Kiduldalem, Sukoharjo, Penanggungan, Kasin, Rampal Celaket, dan Gading Kasri). Seluruh 15 kandidat berstatus kandidat awal model menunggu validasi narasumber Tahap 12 (0 penilaian diterima) dan bukan penetapan titik berhenti resmi.',
                    'D. Analisis Sensitivitas Bobot (OAT ±20%): Hasil 10 skenario perturbasi ±20% terhadap baseline WP-AHP (Tabel 3 dan Gambar 4) menunjukkan stabilitas model yang tinggi. Berdasarkan audit langsung raster frekuensi perubahan (wp-sensitivity-change-frequency.tif), tepat 78.191 sel (781,91 ha; 89,44%) tidak pernah berpindah kelas (frekuensi 0/10), sedangkan 9.230 sel (92,30 ha; 10,56%) berpindah kelas pada 1 hingga 5 skenario (maksimum 5/10; 0 sel berpindah ≥ 6 skenario). Kriteria paling sensitif secara rata-rata adalah C2 (2,87%), diikuti C5 (2,84%), C1 (2,84%, namun memiliki pergeseran skenario tunggal terbesar 4,11% pada C1−20%), C4 (2,53%), dan paling stabil C3 (2,36%).',
                    'TABLE:TABEL_SENS',
                    'FIGURE:SENS',
                    'E. Autokorelasi Spasial (Global Moran\'s I & LISA) dan Klaster PCA Kelurahan: Pada skala raster 10 m (n = 87.421), Global Moran\'s I bernilai 0,852645 (E[I] = −0,000011; Z = 501,30; p_perm = 0,0010), menunjukkan autokorelasi spasial positif sangat kuat. Analisis LISA tanpa koreksi menandai 36.902 sel signifikan (42,21%), yang menyusut menjadi 27.037 sel signifikan (30,93%) setelah koreksi FDR Benjamini–Hochberg (Gambar 5): terdiri atas Hotspot High-High 143,25 ha (16,39%; tertinggi di Sukoharjo 42,48%), Coldspot Low-Low 125,95 ha (14,41%; tertinggi di Oro-Oro Dowo 30,16%), serta spatial outliers High-Low 0,45 ha dan Low-High 0,72 ha. Sebaliknya, pada agregat 11 kelurahan, Global Moran\'s I hanya 0,024603 (p_perm = 0,508, tidak signifikan), memperlihatkan efek skala agregasi (MAUP).',
                    'FIGURE:LISA',
                    'Analisis PCA eksploratif pada 11 kelurahan menghasilkan dua komponen utama yang menjelaskan 75,08% variansi total (PC1 = 49,79%; PC2 = 25,29%), dengan muatan utama PC1 dipengaruhi kuat oleh jarak POI (C1), jarak jalan (C3), jarak persimpangan (C5), dan kepadatan penduduk (C2) (Gambar 6). Clustering K-Means satu dimensi pada skor PC1 memilih k = 3 klaster (silhouette = 0,6106) yang memisahkan kelurahan inti padat-terakses (seperti Sukoharjo, Kasin, Kiduldalem) dari kelurahan berjarak infrastruktur relatif lebih besar (seperti Oro-Oro Dowo dan Gading Kasri).',
                    'FIGURE:PCA',
                    'F. Evaluasi Akurasi Independen Sementara dan Uji McNemar: Tabel 4 dan Gambar 7 menyajikan perbandingan tegas antara evaluasi pengembangan dan uji lapangan independen sementara (status konfirmasi foto manusia 0/101). Pada evaluasi klasifikasi citra, SVM mencapai OA 73,33% (κ = 0,2500) pada Tier 1 (n = 15) dan 73,68% pada Tier 2 (n = 19, seluruhnya piksel unik 10 m), dibandingkan RF sebesar 40,00% (κ = 0,0690) pada Tier 1 dan 47,37% pada Tier 2. Namun uji McNemar exact binomial menghasilkan p = 0,125000 (Tier 1) dan p = 0,179688 (Tier 2), sehingga keunggulan SVM belum signifikan secara statistik pada α = 0,05. Selain itu, kelas 3 (Lahan Terbuka) memiliki 0 sampel aktual di lapangan sehingga Producer\'s Accuracy-nya tidak dapat diestimasi. Pada evaluasi WP (n = 95 kandidat), WP-AHP mencatat OA 51,58% (κ = 0,0700; Weighted κ = 0,0746) dibandingkan WP-Entropy OA 40,00% (κ = 0,0568; Weighted κ = 0,1846) dengan uji McNemar p = 0,0522 (batas tidak signifikan).',
                    'TABLE:TABEL_EVAL',
                    'FIGURE:CM',
                    'G. Implementasi WebGIS dan Eksperimen Individual Terkonfirmasi: Aplikasi WebGIS berbasis Node.js, Express.js, Leaflet.js, dan PostgreSQL/PostGIS berhasil dibangun dengan 12 layer spasial publik, filter atribut multikriteria (metode AHP/Entropy, kelurahan, kelas, sensitivitas aktual dari 66 poligon gis.wp_sensitivitas_zona, mode LISA FDR/Raw), kueri radius dinamis (ST_DWithin/ST_Distance dalam meter pada EPSG:32749), dashboard analitis, dan formulir masukan masyarakat tervalidasi spasial. Untuk eksperimen individual berbasis NIM, satu anggota yang NIM-nya terkonfirmasi (Erai Bagusalim, akhiran 0088: bobot C3 = 0,375 dan C4 = 0,375, resolusi 30 m, buffer 250 m, GLCM 7×7) menghasilkan perubahan kelas sebesar 39,17% terhadap peta kelompok 10 m (kelas Tinggi 75,38%; Moran\'s I = 0,554945), di mana eksperimen kontrol bobot terisolasi pada grid 10 m menunjukkan 27,35% perubahan berasal dari alokasi bobot murni dan sisanya dari ambang serta generalisasi resolusi 30 m. Tiga anggota lainnya masih menunggu konfirmasi NIM resmi.',
                ],
            ),
            (
                'V. PEMBAHASAN',
                [
                    'Kontras prioritas antara AHP (menekankan aksesibilitas jalan C3 = 0,2973 dan kedekatan pusat aktivitas C1 = 0,2080) dan Shannon Entropy (menekankan kepadatan penduduk C2 = 0,3654) mencerminkan perbedaan filosofis mendasar dalam GIS-MCDA [7]. Narasumber pengguna dan mantan pengemudi transportasi daring menilai kemudahan mobilisasi kendaraan bermotor dan kedekatan titik ramai sebagai penentu utama kelayakan penjemputan, sementara metode Entropy secara matematis memberi bobot tinggi pada kriteria yang memiliki dispersi nilai tertinggi secara spasial [9]. Di Kecamatan Klojen yang jaringan jalannya sudah sangat rapat hampir merata di seluruh kelurahan, skor C3 memiliki entropi mendekati maksimum (variasi rendah) sehingga bobot Entropy-nya justru paling kecil (0,1152), sedangkan C2 yang bervariasi tajam antar-11 kelurahan memperoleh bobot terbesar.',
                    'Stabilitas tinggi pada uji sensitivitas OAT ±20% (89,44% sel tidak berpindah kelas; 349,54 ha zona Tinggi stabil) mengindikasikan bahwa koridor-koridor utama di Klojen (seperti Sukoharjo, Kiduldalem, Kasin, dan sebagian Bareng) konsisten unggul terhadap fluktuasi moderat bobot preferensi. Meski demikian, sensitivitas rata-rata tertinggi pada C2 (2,87%) dan lonjakan lokal pada C1−20% (4,11%) menunjukkan bahwa sel-sel perbatasan kelas Sedang–Tinggi sangat peka terhadap batas poligon kepadatan kelurahan serta radius layanan POI. Stabilitas numerik ini harus dipahami semata sebagai ketangguhan model terhadap perturbasi bobot, bukan jaminan kesesuaian operasional di lapangan.',
                    'Terdapat kesenjangan mencolok antara akurasi pengembangan klasifikasi tutupan lahan (Spatial CV SVM 90,72%) dan akurasi uji lapangan sementara (Tier 1 SVM 73,33%; RF 40,00%). Kesenjangan ini bersumber dari empat faktor utama: (1) celah temporal lima tahun antara label latih lemah ESA WorldCover 2021 dan citra Sentinel-2B Oktober 2026; (2) perbedaan definisi kelas antara piksel 10 m berbasis tutupan permukaan atap/aspal (mixed pixel perkotaan) dan persepsi tutupan di sekitar titik berdiri surveyor; (3) ketidakpastian posisi GPS ponsel (radius 5–20 m) yang dapat memindahkan titik uji ke piksel tepi vegetasi/jalan; serta (4) ukuran sampel uji citra yang sangat kecil (n = 15–19) dengan nol sampel aktual pada kelas Lahan Terbuka. Karena p-value McNemar (0,1250 dan 0,1797) melebihi α = 0,05, pemilihan SVM sebagai baseline C4 didasarkan pada konsistensi akurasi pengembangan dan lapangan sekaligus tetap mempertahankan RF agar mudah diperbarui bila bukti lapangan bertambah.',
                    'Rendahnya kesepakatan antara peta WP dan label kesesuaian lapangan surveyor (WP-AHP OA 51,58%, κ = 0,0700; WP-Entropy OA 40,00%, κ = 0,0568) merupakan temuan kritis yang tidak boleh disembunyikan. Pemeriksaan profil kesalahan menunjukkan mayoritas ketidaksesuaian berasal dari lokasi yang diprediksi kelas Sedang/Tinggi oleh model spasial makro (dekat POI, padat penduduk, jalan bermotor dekat) tetapi dinilai lebih rendah oleh surveyor di lapangan karena faktor mikro yang tidak terekam oleh OSM maupun citra 10 m—seperti larangan parkir tepi jalan, lebar bahu jalan sempit, parkir liar, atau kepadatan arus jam sibuk. Dengan kata lain, tutupan lahan "Terbangun" pada citra 10 m mencakup atap bangunan sekaligus badan jalan sehingga tidak otomatis menjamin ketersediaan ruang berhenti kendaraan yang aman.',
                    'Temuan autokorelasi spasial juga memerlukan kehati-hatian interpretasi. Nilai Global Moran\'s I yang sangat tinggi pada skala raster 10 m (I = 0,852645) sebagian besar merupakan konsekuensi inheren dari permukaan jarak kontinu (C1, C3, C5) dan nilai agregat kelurahan yang seragam pada banyak piksel bertetangga (C2), bukan bukti langsung bahwa permintaan aktual transportasi daring terklaster setajam itu. Sebaliknya, ketika diagregasikan ke 11 kelurahan, hilangnya signifikansi Moran\'s I (p = 0,508) menegaskan sensitivitas skala (Modifiable Areal Unit Problem) dan kecilnya ukuran sampel unit administratif. Oleh sebab itu, peta LISA FDR di level raster dan klaster PCA di level kelurahan berfungsi saling melengkapi sebagai alat diagnostik eksploratif, bukan identik satu sama lain.',
                ],
            ),
            (
                'VI. KETERBATASAN PENELITIAN',
                [
                    'Secara transparan, sepuluh keterbatasan utama masih melekat pada draf penelitian ini dan wajib dipertimbangkan dalam penafsiran hasil: (1) konfirmasi manual manusia terhadap 101 foto bukti lapangan ditunda atas keputusan ketua kelompok (0/101 disahkan), sehingga seluruh metrik uji lapangan berstatus sementara; (2) file GPS track perjalanan asli (.gpx) belum tersedia; (3) matriks AHP individual keempat narasumber secara terpisah belum memenuhi CR < 0,10 meskipun matriks gabungan geometriknya memenuhi (CR = 0,091319); (4) jumlah sampel uji klasifikasi citra terbatas (15–19 titik) dengan nol sampel aktual pada kelas Lahan Terbuka; (5) label latih klasifikasi berasal dari ESA WorldCover 2021 sedangkan citra diakuisisi pada 11 Oktober 2026; (6) data kepadatan penduduk bersifat agregat 11 kelurahan sehingga tidak menangkap variasi mikro blok permukiman; (7) akurasi dan Cohen\'s Kappa evaluasi WP terhadap persepsi lapangan masih rendah (κ = 0,0700); (8) penilaian 15 lokasi kandidat oleh narasumber Tahap 12 belum tersedia (0 jawaban); (9) eksperimen individual berbasis NIM baru terselesaikan penuh untuk satu anggota karena tiga anggota lainnya masih menunggu konfirmasi NIM resmi; serta (10) zona kelas Tinggi dan 15 kandidat lokasi merupakan keluaran model spasial dan bukan penetapan resmi titik berhenti maupun jaminan keselamatan lalu lintas.',
                ],
            ),
            (
                'VII. KESIMPULAN',
                [
                    'Penelitian ini berhasil membangun alur kerja GIS-MCDA terpadu berbasis PostGIS, penginderaan jauh Sentinel-2B + GLCM, AHP, Shannon Entropy, Weighted Product, analisis sensitivitas, Global Moran\'s I/LISA terkoreksi FDR, PCA kelurahan, dan aplikasi WebGIS interaktif untuk memetakan kesesuaian titik jemput transportasi daring di Kecamatan Klojen, Kota Malang pada resolusi 10 × 10 m (87.421 sel valid; 874,21 ha). Baseline WP-AHP mengidentifikasi 380,61 ha (43,54%) zona kesesuaian Tinggi dengan 89,44% sel (78.191 sel) stabil pada 10 skenario sensitivitas OAT ±20% serta menghasilkan 15 kandidat lokasi awal (KND_01–KND_15) pada zona Tinggi stabil (349,54 ha). Namun, evaluasi lapangan sementara menunjukkan bahwa model spasial makro memiliki kesepakatan rendah terhadap penilaian kondisi mikro lapangan (OA WP-AHP 51,58%; κ = 0,0700) dan keunggulan SVM atas RF pada klasifikasi tutupan lahan belum signifikan secara statistik (McNemar p = 0,1250). Oleh karena itu, hasil model belum layak dijadikan dasar penetapan operasional titik jemput tanpa verifikasi keselamatan lapangan langsung. Pengembangan lanjutan direkomendasikan mencakup penyelesaian audit manual 101 foto survei, pengumpulan jawaban narasumber untuk validasi 15 lokasi kandidat, integrasi atribut mikro lebar jalan serta regulasi parkir resmi, dan pemanfaatan data permintaan perjalanan aktual.',
                ],
            ),
        ],
    }


def _set_two_columns(section, num_cols: int = 2, space_twips: int = 420) -> None:
    sectPr = section._sectPr
    cols = sectPr.find(qn('w:cols'))
    if cols is None:
        cols = OxmlElement('w:cols')
        sectPr.append(cols)
    cols.set(qn('w:num'), str(num_cols))
    cols.set(qn('w:space'), str(space_twips))


def _docx_add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = 'Table Grid'
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.name = 'Times New Roman'
                r.font.size = Pt(8)
    for i, row in enumerate(rows, 1):
        for j, val in enumerate(row):
            cell = tbl.rows[i].cells[j]
            cell.text = str(val)
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.name = 'Times New Roman'
                    r.font.size = Pt(7.8)


TABLES_DATA = {
    'TABEL_ADAPTASI': (
        'Tabel 1. Matriks Adaptasi Metodologi terhadap Lima Artikel Acuan Dosen',
        ['Acuan', 'Metode Asli', 'Diadaptasi pada Studi Ini', 'Perubahan & Alasan'],
        [
            ['[1] (A1)', 'Weighted Product web kerusakan bencana', 'Formula Vektor S & V WP', 'Diterapkan ke 87.421 sel 10 m Klojen + AHP vs Entropy + OAT ±20%.'],
            ['[2] (A2)', 'PCA clustering sektor kerusakan', 'PCA 5 indikator + K-Means PC1', 'Diterapkan pada 11 kelurahan Klojen dan dibandingkan dengan LISA raster.'],
            ['[3] (A3)', 'Survei digital & ANN sektor', 'Alur survei digital lapangan', 'KoboToolbox + audit 8 dimensi (101 titik); ANN tidak dijalankan.'],
            ['[4] (A5)', 'GLCM-PCA kerusakan bangunan', 'Ekstraksi tekstur GLCM', 'GLCM 5×5 pada Sentinel-2B B08 untuk klasifikasi C4 (RF vs SVM).'],
            ['[5] (A6)', 'BPNN & confusion matrix', 'Evaluasi confusion matrix', 'Ditambah Kappa, PA/UA, dan uji McNemar exact pada uji independen.'],
        ],
    ),
    'TABEL_BOBOT': (
        'Tabel 2. Perbandingan Bobot Kriteria AHP Kelompok (CR = 0,091319) vs Shannon Entropy',
        ['Kode', 'Kriteria Penelitian', 'Bobot AHP', 'Peringkat AHP', 'Bobot Entropy', 'Peringkat Entropy'],
        [
            ['C1', 'Jarak pusat aktivitas (POI)', '0,208003', '2', '0,149495', '4'],
            ['C2', 'Kepadatan penduduk', '0,135775', '5', '0,365359', '1'],
            ['C3', 'Aksesibilitas jalan', '0,297269', '1', '0,115201', '5'],
            ['C4', 'Kesesuaian tutupan lahan', '0,186417', '3', '0,211329', '2'],
            ['C5', 'Jarak persimpangan jalan', '0,172536', '4', '0,158616', '3'],
        ],
    ),
    'TABEL_SENS': (
        'Tabel 3. Ringkasan Analisis Sensitivitas OAT ±20% terhadap Baseline WP-AHP (87.421 Sel)',
        ['Kriteria', 'Bobot Awal', 'Ubah −20% (%)', 'Ubah +20% (%)', 'Rerata Ubah (%)', 'Peringkat Sensitif'],
        [
            ['C2', '0,135775', '2,87%', '2,87%', '2,87%', '1 (Paling sensitif)'],
            ['C5', '0,172536', '3,24%', '2,45%', '2,84%', '2'],
            ['C1', '0,208003', '4,11%', '1,56%', '2,84%', '3 (Maks tunggal)'],
            ['C4', '0,186417', '2,13%', '2,94%', '2,53%', '4'],
            ['C3', '0,297269', '2,21%', '2,50%', '2,36%', '5 (Paling stabil)'],
        ],
    ),
    'TABEL_EVAL': (
        'Tabel 4. Evaluasi Pengembangan (Spatial CV) vs Uji Lapangan Independen Sementara (Foto 0/101)',
        ['Jenis Evaluasi', 'Sampel', 'Model / Metode', 'OA (%)', "Cohen's κ", 'Uji McNemar / Catatan'],
        [
            ['Pengembangan CV (Weak Label)', 'n = 2.113', 'RF / SVM', '87,84 / 90,72', '0,775 / 0,828', 'Spatial Block CV 5-fold (bukan akurasi lapangan)'],
            ['Uji Citra Tier 1 (GPS ≤ 10 m)', 'n = 15', 'RF vs SVM', '40,00 / 73,33', '0,069 / 0,250', 'Exact p = 0,1250 (tidak signifikan; Kelas 3 = 0)'],
            ['Uji Citra Tier 2 (GPS ≤ 20 m)', 'n = 19', 'RF vs SVM', '47,37 / 73,68', '0,188 / 0,224', 'Exact p = 0,1797 (tidak signifikan; 19 piksel unik)'],
            ['Uji WP Lapangan Sementara', 'n = 95', 'WP-AHP vs Entropy', '51,58 / 40,00', '0,070 / 0,057', 'Exact p = 0,0522 (Weighted κ: 0,075 vs 0,185)'],
        ],
    ),
}


def build_docx(data: dict[str, Any], figures: dict[str, tuple[Path, str]]) -> Path:
    doc = Document()
    sec0 = doc.sections[0]
    sec0.page_width = Cm(21.0)
    sec0.page_height = Cm(29.7)
    sec0.top_margin = Cm(2.5)
    sec0.bottom_margin = Cm(2.5)
    sec0.left_margin = Cm(2.5)
    sec0.right_margin = Cm(2.5)

    style_n = doc.styles['Normal']
    style_n.font.name = 'Times New Roman'
    style_n.font.size = Pt(10)
    style_n.paragraph_format.space_after = Pt(4)
    style_n.paragraph_format.line_spacing = 1.08

    # Header 1-column (Jurnal RESTI SINTA 2)
    b_p = doc.add_paragraph()
    b_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    br = b_p.add_run(data['journal_banner'])
    br.font.size = Pt(8)
    br.bold = True

    t_p = doc.add_paragraph()
    t_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = t_p.add_run(data['title'])
    tr.font.size = Pt(15)  # RESTI guideline: 15 pt non-bold Title Case
    tr.bold = False

    a_p = doc.add_paragraph()
    a_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ar = a_p.add_run(data['authors'] + '\n')
    ar.font.size = Pt(10)
    ar.bold = True
    af = a_p.add_run(data['affiliation'])
    af.font.size = Pt(9)

    for lbl, txt, kw_lbl, kw in [
        ('Abstract', data['abstract_en'], 'Keywords', data['keywords_en']),
        ('Abstrak', data['abstract_id'], 'Kata Kunci', data['keywords_id']),
    ]:
        p_h = doc.add_paragraph()
        p_h.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        rh = p_h.add_run(f'{lbl} — ')
        rh.bold = True
        rh.font.size = Pt(9)
        rb = p_h.add_run(txt)
        rb.italic = True
        rb.font.size = Pt(9)
        p_k = doc.add_paragraph()
        rk1 = p_k.add_run(f'{kw_lbl}: ')
        rk1.bold = True
        rk1.font.size = Pt(9)
        rk2 = p_k.add_run(kw)
        rk2.italic = True
        rk2.font.size = Pt(9)

    # Switch to 2-column continuous section for main article body (Jurnal RESTI IEEE 2-column)
    sec_body = doc.add_section(WD_SECTION.CONTINUOUS)
    sec_body.top_margin = Cm(2.5)
    sec_body.bottom_margin = Cm(2.5)
    sec_body.left_margin = Cm(2.5)
    sec_body.right_margin = Cm(2.5)
    _set_two_columns(sec_body, num_cols=2, space_twips=360)

    for heading, blocks in data['sections']:
        hp = doc.add_paragraph()
        hp.paragraph_format.space_before = Pt(8)
        hp.paragraph_format.space_after = Pt(3)
        hr = hp.add_run(heading)
        hr.bold = True
        hr.font.size = Pt(10.5)
        for blk in blocks:
            if blk.startswith('TABLE:'):
                tkey = blk.split(':', 1)[1]
                cap, headers, rows = TABLES_DATA[tkey]
                cp = doc.add_paragraph()
                cp.paragraph_format.space_before = Pt(4)
                cp.paragraph_format.space_after = Pt(2)
                cr = cp.add_run(cap)
                cr.bold = True
                cr.font.size = Pt(8.5)
                _docx_add_table(doc, headers, rows)
            elif blk.startswith('FIGURE:'):
                fkey = blk.split(':', 1)[1]
                img_p, cap = figures[fkey]
                if img_p.is_file():
                    fp = doc.add_paragraph()
                    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    fp.add_run().add_picture(str(img_p), width=Cm(7.4))
                    cp = doc.add_paragraph()
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    cr = cp.add_run(cap)
                    cr.italic = True
                    cr.font.size = Pt(8.2)
            elif blk.startswith('FORMULA:'):
                fp = doc.add_paragraph()
                fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                fr = fp.add_run(blk.split(':', 1)[1])
                fr.italic = True
                fr.font.size = Pt(9.5)
            else:
                pp = doc.add_paragraph(blk)
                pp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                pp.paragraph_format.first_line_indent = Cm(0.45)

    # References
    hp = doc.add_paragraph()
    hp.paragraph_format.space_before = Pt(8)
    hr = hp.add_run('DAFTAR PUSTAKA')
    hr.bold = True
    hr.font.size = Pt(10.5)
    for num, ref_txt in REFERENCES:
        rp = doc.add_paragraph(f'[{num}] {ref_txt}')
        rp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        rp.paragraph_format.space_after = Pt(2.5)
        for r in rp.runs:
            r.font.size = Pt(8.5)

    out_docx = OUT_DIR / 'artikel-ilmiah-kelompok.docx'
    doc.save(str(out_docx))
    return out_docx


def build_pdf(data: dict[str, Any], figures: dict[str, tuple[Path, str]]) -> Path:
    """Render matching Jurnal RESTI (SINTA 2) A4 2-column IEEE PDF via Headless Chrome (target 10–12 halaman)."""
    def render_table(tkey: str) -> str:
        cap, headers, rows = TABLES_DATA[tkey]
        th = ''.join(f'<th>{html_lib.escape(h)}</th>' for h in headers)
        tr = ''.join('<tr>' + ''.join(f'<td>{html_lib.escape(c)}</td>' for c in r) + '</tr>' for r in rows)
        return (
            '<div class="tbl-block">'
            f'<div class="tbl-cap">{html_lib.escape(cap)}</div>'
            f'<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
            '</div>'
        )

    def render_fig(fkey: str) -> str:
        img_p, cap = figures[fkey]
        if not img_p.is_file():
            return ''
        span_cls = ' span-all' if fkey in ('FLOWCHART', 'LISA', 'CM') else ''
        return (
            f'<figure class="fig-block{span_cls}">'
            f'<img src="{img_p.resolve().as_uri()}" alt="{html_lib.escape(cap)}" />'
            f'<figcaption>{html_lib.escape(cap)}</figcaption>'
            '</figure>'
        )

    body_parts = []
    for heading, blocks in data['sections']:
        body_parts.append(f'<h2>{html_lib.escape(heading)}</h2>')
        for blk in blocks:
            if blk.startswith('TABLE:'):
                body_parts.append(render_table(blk.split(':', 1)[1]))
            elif blk.startswith('FIGURE:'):
                body_parts.append(render_fig(blk.split(':', 1)[1]))
            elif blk.startswith('FORMULA:'):
                body_parts.append(f'<div class="formula">{html_lib.escape(blk.split(":", 1)[1])}</div>')
            else:
                body_parts.append(f'<p class="body-p">{html_lib.escape(blk)}</p>')

    refs_html = ''.join(
        f'<div class="ref-item"><span class="ref-num">[{num}]</span> {html_lib.escape(txt)}</div>'
        for num, txt in REFERENCES
    )

    html_doc = f'''<!DOCTYPE html><html lang="id"><head><meta charset="UTF-8"><style>
    @page {{
      size: A4;
      margin: 24mm 22mm 24mm 22mm;
    }}
    body {{
      font-family: "Times New Roman", Times, serif;
      font-size: 10pt;
      line-height: 1.28;
      color: #111827;
      margin: 0;
    }}
    .banner {{
      text-align: center;
      font-size: 7.8pt;
      font-weight: bold;
      letter-spacing: 0.4px;
      color: #0f766e;
      border-bottom: 1pt solid #0f172a;
      padding-bottom: 4pt;
      margin-bottom: 10pt;
    }}
    h1.title {{
      font-size: 15pt;
      font-weight: normal;
      text-align: center;
      line-height: 1.24;
      margin: 0 0 8pt;
    }}
    .authors {{
      text-align: center;
      font-size: 10pt;
      font-weight: bold;
      margin-bottom: 2pt;
    }}
    .affil {{
      text-align: center;
      font-size: 9pt;
      color: #374151;
      margin-bottom: 10pt;
    }}
    .abstract-box {{
      border-top: 0.8pt solid #334155;
      border-bottom: 0.8pt solid #334155;
      padding: 7pt 0;
      margin-bottom: 12pt;
      font-size: 9pt;
      line-height: 1.25;
      text-align: justify;
    }}
    .abstract-box p {{ margin: 0 0 5pt; }}
    .abstract-box .italic {{ font-style: italic; }}
    .kw {{ font-size: 8.8pt; margin-bottom: 6pt !important; }}
    .two-col {{
      column-count: 2;
      column-gap: 7mm;
      text-align: justify;
    }}
    h2 {{
      font-size: 10.5pt;
      font-weight: bold;
      margin: 10pt 0 4pt;
      text-align: left;
      break-after: avoid;
      page-break-after: avoid;
      color: #0f172a;
    }}
    p.body-p {{
      margin: 0 0 5.5pt;
      text-indent: 4.5mm;
      hyphens: auto;
    }}
    .formula {{
      text-align: center;
      font-style: italic;
      font-size: 9.4pt;
      background: #f8fafc;
      border: 0.5pt solid #cbd5e1;
      padding: 4pt 6pt;
      margin: 6pt 0;
      break-inside: avoid;
    }}
    .tbl-block {{
      margin: 7pt 0 8pt;
      break-inside: avoid;
      column-span: all;
    }}
    .tbl-cap {{
      font-size: 8.8pt;
      font-weight: bold;
      text-align: center;
      margin-bottom: 3pt;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 8.3pt;
      line-height: 1.22;
    }}
    th, td {{
      border: 0.6pt solid #475569;
      padding: 3.5pt 4.5pt;
      text-align: left;
      vertical-align: top;
    }}
    th {{ background: #e2e8f0; font-weight: bold; }}
    figure.fig-block {{
      margin: 7pt 0 8pt;
      text-align: center;
      break-inside: avoid;
    }}
    figure.span-all {{
      column-span: all;
    }}
    figure.fig-block img {{
      max-width: 100%;
      max-height: 78mm;
      border: 0.5pt solid #cbd5e1;
      display: block;
      margin: 0 auto;
    }}
    figure.span-all img {{
      max-height: 82mm;
    }}
    figcaption {{
      font-size: 8.3pt;
      font-style: italic;
      color: #1e293b;
      margin-top: 3pt;
      text-align: center;
    }}
    .ref-item {{
      font-size: 8.4pt;
      line-height: 1.22;
      margin-bottom: 3pt;
      padding-left: 16pt;
      text-indent: -16pt;
      text-align: justify;
    }}
    .ref-num {{ font-weight: bold; }}
    </style></head><body>
    <div class="banner">{html_lib.escape(data['journal_banner'])}</div>
    <h1 class="title">{html_lib.escape(data['title'])}</h1>
    <div class="authors">{html_lib.escape(data['authors'])}</div>
    <div class="affil">{html_lib.escape(data['affiliation'])}</div>
    <div class="abstract-box">
      <p><strong>Abstract — </strong><span class="italic">{html_lib.escape(data['abstract_en'])}</span></p>
      <p class="kw"><strong>Keywords:</strong> <span class="italic">{html_lib.escape(data['keywords_en'])}</span></p>
      <p><strong>Abstrak — </strong><span class="italic">{html_lib.escape(data['abstract_id'])}</span></p>
      <p class="kw" style="margin-bottom:0 !important;"><strong>Kata Kunci:</strong> <span class="italic">{html_lib.escape(data['keywords_id'])}</span></p>
    </div>
    <div class="two-col">
      {''.join(body_parts)}
      <h2>DAFTAR PUSTAKA</h2>
      {refs_html}
    </div>
    </body></html>'''

    tmp_html = OUT_DIR / '.artikel-ilmiah-kelompok.render.html'
    out_pdf = OUT_DIR / 'artikel-ilmiah-kelompok.pdf'
    tmp_html.write_text(html_doc, encoding='utf-8')
    try:
        exe = find_browser()
        cmd = [
            str(exe), '--headless=new', '--disable-gpu', '--no-sandbox',
            '--print-to-pdf-no-header', f'--print-to-pdf={out_pdf.resolve()}',
            tmp_html.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not out_pdf.is_file():
            raise RuntimeError(f'Gagal render PDF artikel: {res.stderr[:400]}')
    finally:
        tmp_html.unlink(missing_ok=True)
    return out_pdf


def main() -> None:
    flowchart_png = build_flowchart_png()
    bib_path = write_bibtex()
    figures = {
        'FLOWCHART': (flowchart_png, 'Gambar 1. Diagram alur metodologi aktual penelitian (Tahap 1–12).'),
        'BOBOT': (ROOT / 'evidence/tahap7/10-perbandingan-bobot-ahp-entropy.png', 'Gambar 2. Perbandingan bobot kriteria AHP kelompok vs Shannon Entropy (ρ = −0,90).'),
        'PETA_WP': (ROOT / 'evidence/tahap8/19-peta-zona-tinggi-stabil-15-kandidat.png', 'Gambar 3. Zona kesesuaian Tinggi stabil WP-AHP (349,54 ha) dan 15 kandidat awal (KND_01–KND_15).'),
        'SENS': (ROOT / 'evidence/tahap8/17-grafik-sensitivitas-kriteria.png', 'Gambar 4. Sensitivitas perpindahan kelas pada 10 skenario perturbasi bobot OAT ±20%.'),
        'LISA': (ROOT / 'evidence/tahap9/02-lisa-fdr-vs-raw.png', 'Gambar 5. Perbandingan klaster LISA nilai V WP-AHP tanpa koreksi (42,21%) vs koreksi FDR (30,93%).'),
        'PCA': (ROOT / 'evidence/tahap9/04-pca-biplot-loadings.png', 'Gambar 6. Biplot PCA (PC1+PC2 = 75,08%) dan muatan lima indikator pada 11 kelurahan Klojen.'),
        'CM': (ROOT / 'evidence/tahap10/01-cm-landcover-rf-vs-svm.png', 'Gambar 7. Confusion matrix uji lapangan sementara klasifikasi tutupan lahan RF vs SVM (Tier 1 & Tier 2).'),
    }
    data = build_article_sections(flowchart_png)
    docx_p = build_docx(data, figures)
    pdf_p = build_pdf(data, figures)

    # Verify citation <-> reference parity and exact PDF page count (must be 8-12 pages!)
    all_prose = ' '.join(
        blk for _, blocks in data['sections'] for blk in blocks
        if not blk.startswith(('TABLE:', 'FIGURE:', 'FORMULA:'))
    )
    missing_cites = []
    for num, _ in REFERENCES:
        # Check [num] or range containing num (e.g. [1]–[5])
        if f'[{num}]' not in all_prose and not (num in (2, 3, 4) and '[1]–[5]' in all_prose):
            missing_cites.append(num)
    if missing_cites:
        raise RuntimeError(f'Referensi tidak dikutip di teks: {missing_cites}')

    reader = PdfReader(str(pdf_p))
    n_pages = len(reader.pages)
    mb = reader.pages[0].mediabox
    w_mm = round(float(mb.width) * 25.4 / 72.0, 1)
    h_mm = round(float(mb.height) * 25.4 / 72.0, 1)

    manifest = {
        'stage': 'tahap15_artikel_ilmiah_kelompok',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'template': 'Jurnal RESTI (Rekayasa Sistem dan Teknologi Informasi — SINTA 2, IAII), A4, 1-kolom header + 2-kolom isi, Times New Roman, IEEE Style',
        'status': 'DRAF_HASIL_SEMENTARA',
        'docx': docx_p.relative_to(ROOT).as_posix(),
        'docx_bytes': docx_p.stat().st_size,
        'pdf': pdf_p.relative_to(ROOT).as_posix(),
        'pdf_bytes': pdf_p.stat().st_size,
        'pdf_pages': n_pages,
        'pdf_page_size_mm': f'{w_mm} x {h_mm}',
        'within_8_to_12_pages': 8 <= n_pages <= 12,
        'n_references': len(REFERENCES),
        'n_lecturer_references': 5,
        'n_figures': len(figures),
        'n_tables': len(TABLES_DATA),
        'citation_parity_ok': len(missing_cites) == 0,
        'bibtex': bib_path.relative_to(ROOT).as_posix(),
    }
    (OUT_DIR / 'artikel_manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Tahap 15 Artikel OK:', json.dumps(manifest, ensure_ascii=False))
    if not (8 <= n_pages <= 12):
        raise RuntimeError(f'Jumlah halaman PDF ({n_pages}) di luar rentang wajib 8–12 halaman!')


if __name__ == '__main__':
    main()
