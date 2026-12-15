"""Persiapan Tahap 12 — Pembuatan Instrumen Validasi 15 Lokasi Kandidat untuk Narasumber.

Menghasilkan:
1. data/processed/wp/validasi-15-lokasi-narasumber.xlsx (4 sheet: Daftar 15 Lokasi, Lembar Penilaian Narasumber [KOSONG], Panduan Pengisian, Ringkasan Hasil [rumus Excel siap pakai])
2. data/processed/wp/validasi-15-lokasi-narasumber.html (viewer lokal ringkas dengan tautan Google Maps terverifikasi lat,lon)
3. docs/rancangan-gform-validasi-15-lokasi.md (rancangan pertanyaan Google Forms — BELUM diterbitkan, tidak mengarahkan narasumber)

TIDAK mengisi penilaian narasumber secara otomatis.
"""
from __future__ import annotations

import html
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
WP_DIR = ROOT / 'data/processed/wp'
DOCS_DIR = ROOT / 'docs'


def build_tahap12_instruments() -> dict[str, str]:
    src_csv = WP_DIR / 'prep_tahap12_kandidat_15_lokasi.csv'
    df = pd.read_csv(src_csv)
    if len(df) != 15:
        raise ValueError(f'Jumlah kandidat bukan 15: {len(df)}')

    # Verify coordinates are Malang/Klojen (lat ~ -7.97, lon ~ 112.62, NOT swapped!)
    for _, r in df.iterrows():
        lat, lon = float(r['lat']), float(r['lon'])
        if not (-8.05 <= lat <= -7.90 and 112.55 <= lon <= 112.70):
            raise ValueError(f'Koordinat kandidat {r["kode_lokasi"]} tidak valid atau tertukar: lat={lat}, lon={lon}')

    df['google_maps_url'] = [f'https://www.google.com/maps?q={float(r["lat"]):.6f},{float(r["lon"]):.6f}' for _, r in df.iterrows()]

    # ---- 1. XLSX Workbook (4 sheets) ----
    wb = openpyxl.Workbook()
    thin = Side(style='thin', color='CBD5E1')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill('solid', fgColor='0F172A')
    hdr_font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    sub_fill = PatternFill('solid', fgColor='E2E8F0')
    blank_fill = PatternFill('solid', fgColor='FEF9C3')
    link_font = Font(name='Calibri', size=10, color='1D4ED8', underline='single')

    # Sheet 1: Daftar 15 Lokasi
    ws1 = wb.active
    ws1.title = 'Daftar 15 Lokasi'
    cols1 = [
        'Peringkat', 'Kode Lokasi', 'Kelurahan', 'Latitude (WGS84)', 'Longitude (WGS84)',
        'X UTM (32749)', 'Y UTM (32749)', 'C1', 'C2', 'C3', 'C4', 'C5',
        'Nilai S (WP-AHP)', 'Nilai V (WP-AHP)', 'Kelas WP', 'Perubahan Sensitivitas (/10)',
        'POI Terdekat', 'Jalan Terdekat', 'Tautan Google Maps', 'Status Validasi', 'Catatan / Disclaimer',
    ]
    ws1.append(cols1)
    for c_idx in range(1, len(cols1) + 1):
        cell = ws1.cell(1, c_idx)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border

    for i, r in df.iterrows():
        row_idx = i + 2
        vals = [
            int(r['rank_kandidat']), r['kode_lokasi'], r['kelurahan'],
            round(float(r['lat']), 6), round(float(r['lon']), 6),
            round(float(r['x_utm']), 2), round(float(r['y_utm']), 2),
            int(r['C1_skor']), int(r['C2_skor']), int(r['C3_skor']), int(r['C4_skor']), int(r['C5_skor']),
            round(float(r['wp_ahp_S']), 6), float(r['wp_ahp_V']), r['wp_ahp_class'],
            int(r['sens_change_freq']), r['poi_terdekat'], r['jalan_terdekat'],
            r['google_maps_url'], r['status_validasi'], r['disclaimer'],
        ]
        ws1.append(vals)
        for c_idx in range(1, len(cols1) + 1):
            cell = ws1.cell(row_idx, c_idx)
            cell.border = border
            cell.alignment = Alignment(vertical='top', wrap_text=True)
        link_cell = ws1.cell(row_idx, 19)
        link_cell.hyperlink = r['google_maps_url']
        link_cell.value = f'Buka Peta ({r["kode_lokasi"]})'
        link_cell.font = link_font

    ws1.freeze_panes = 'D2'
    ws1.auto_filter.ref = f'A1:{get_column_letter(len(cols1))}{len(df)+1}'
    widths1 = [10, 12, 16, 15, 15, 13, 13, 6, 6, 6, 6, 6, 15, 15, 11, 14, 34, 34, 22, 34, 42]
    for i, w in enumerate(widths1, 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    # Sheet 2: Lembar Penilaian Narasumber (KOSONG untuk diisi manusia)
    ws2 = wb.create_sheet('Lembar Penilaian Narasumber')
    ws2.append(['Kode Narasumber:', '', 'Peran / Pengalaman Transportasi Daring:', '', 'Tanggal Penilaian:', '', 'Status:', 'BELUM DIISI'])
    ws2.append([])
    cols2 = [
        'Kode Lokasi', 'Kelurahan', 'POI Terdekat', 'Jalan Terdekat', 'Tautan Google Maps',
        'Kemudahan Menemukan Lokasi (1–5)', 'Akses Kendaraan (1–5)',
        'Ketersediaan Ruang Berhenti (1–5)', 'Minim Gangguan Lalu Lintas (1–5)',
        'Kesesuaian Keseluruhan (1–5)', 'Keputusan Rekomendasi', 'Catatan Narasumber',
    ]
    ws2.append(cols2)
    for c_idx in range(1, len(cols2) + 1):
        cell = ws2.cell(3, c_idx)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border

    for i, r in df.iterrows():
        row_idx = i + 4
        ws2.append([
            r['kode_lokasi'], r['kelurahan'], r['poi_terdekat'], r['jalan_terdekat'], r['google_maps_url'],
            None, None, None, None, None, None, None,
        ])
        for c_idx in range(1, len(cols2) + 1):
            cell = ws2.cell(row_idx, c_idx)
            cell.border = border
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            if c_idx >= 6:
                cell.fill = blank_fill
        lc = ws2.cell(row_idx, 5)
        lc.hyperlink = r['google_maps_url']
        lc.value = f'Google Maps ({r["kode_lokasi"]})'
        lc.font = link_font

    dv_score = DataValidation(type='list', formula1='"1,2,3,4,5"', allow_blank=True)
    dv_dec = DataValidation(type='list', formula1='"Layak,Layak dengan Catatan,Tidak Layak,Perlu Cek Lapangan"', allow_blank=True)
    ws2.add_data_validation(dv_score)
    ws2.add_data_validation(dv_dec)
    dv_score.add('F4:J18')
    dv_dec.add('K4:K18')
    ws2.freeze_panes = 'C4'
    widths2 = [12, 16, 34, 34, 22, 18, 16, 18, 18, 18, 22, 38]
    for i, w in enumerate(widths2, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # Sheet 3: Panduan Pengisian
    ws3 = wb.create_sheet('Panduan Pengisian')
    guide_rows = [
        ['PANDUAN PENGISIAN LEMBAR VALIDASI 15 LOKASI KANDIDAT (TAHAP 12)', ''],
        ['Tujuan', 'Memperoleh penilaian independen narasumber (pengguna/pengemudi transportasi daring) terhadap 15 titik kandidat awal hasil model WP-AHP di Kecamatan Klojen.'],
        ['Prinsip Netralitas', 'Narasumber dimohon menilai secara objektif sesuai pengetahuan dan kondisi aktual di lapangan. Kandidat tidak harus mendapat skor tinggi apabila di lapangan sulit diakses, tidak ada ruang berhenti, atau mengganggu arus lalu lintas.'],
        ['Cara Meninjau Lokasi', 'Klik tautan Google Maps (kolom E pada Sheet 2) untuk melihat posisi titik dan Street View sekitar lokasi. Pastikan koordinat sesuai wilayah Kecamatan Klojen, Kota Malang.'],
        ['', ''],
        ['SKALA PENILAIAN (1 – 5)', 'DEFINISI OPERASIONAL'],
        ['1 — Sangat Tidak Sesuai', 'Sangat sulit ditemukan/diakses, tidak ada ruang berhenti aman, atau sangat mengganggu lalu lintas.'],
        ['2 — Tidak Sesuai', 'Cenderung menyulitkan penjemputan atau rawan kemacetan/hambatan ruang berhenti.'],
        ['3 — Cukup Sesuai', 'Dapat digunakan secara terbatas pada jam tertentu atau memerlukan penyesuaian titik berhenti.'],
        ['4 — Sesuai', 'Mudah ditemukan, dapat diakses kendaraan bermotor, dan memiliki ruang berhenti yang relatif memadai.'],
        ['5 — Sangat Sesuai', 'Sangat jelas, aman, mudah diakses, dan minim gangguan arus lalu lintas.'],
        ['', ''],
        ['KEPUTUSAN REKOMENDASI', 'KETERANGAN'],
        ['Layak', 'Lokasi dinilai memadai sebagai kandidat titik jemput transportasi daring.'],
        ['Layak dengan Catatan', 'Lokasi dapat digunakan dengan syarat/catatan operasional (misalnya geser beberapa meter atau jam tertentu).'],
        ['Tidak Layak', 'Lokasi tidak disarankan sebagai titik jemput karena hambatan akses, keselamatan, atau ruang berhenti.'],
        ['Perlu Cek Lapangan', 'Narasumber tidak dapat memastikan dari peta/Street View dan menyarankan pengecekan langsung.'],
    ]
    for idx_r, row_g in enumerate(guide_rows, 1):
        ws3.append(row_g)
        for c_i in (1, 2):
            c = ws3.cell(idx_r, c_i)
            c.border = border
            c.alignment = Alignment(vertical='top', wrap_text=True)
            if idx_r in (1, 6, 13):
                c.fill = hdr_fill if idx_r == 1 else sub_fill
                c.font = hdr_font if idx_r == 1 else Font(name='Calibri', size=10, bold=True)
    ws3.column_dimensions['A'].width = 28
    ws3.column_dimensions['B'].width = 88

    # Sheet 4: Ringkasan Hasil (rumus otomatis saat narasumber sudah mengisi)
    ws4 = wb.create_sheet('Ringkasan Hasil')
    cols4 = [
        'Kode Lokasi', 'Kelurahan', 'Rata-rata 5 Aspek (Otomatis)',
        'Skor Kesesuaian Keseluruhan', 'Keputusan Narasumber', 'Status Pengisian',
    ]
    ws4.append(cols4)
    for c_idx in range(1, len(cols4) + 1):
        c = ws4.cell(1, c_idx)
        c.fill = hdr_fill
        c.font = hdr_font
        c.border = border
    for i, r in df.iterrows():
        src_row = i + 4
        dst_row = i + 2
        ws4.append([
            r['kode_lokasi'],
            r['kelurahan'],
            f"=IF(COUNT('Lembar Penilaian Narasumber'!F{src_row}:J{src_row})>0, AVERAGE('Lembar Penilaian Narasumber'!F{src_row}:J{src_row}), \"Menunggu\")",
            f"=IF('Lembar Penilaian Narasumber'!J{src_row}=\"\",\"Menunggu\",'Lembar Penilaian Narasumber'!J{src_row})",
            f"=IF('Lembar Penilaian Narasumber'!K{src_row}=\"\",\"Menunggu\",'Lembar Penilaian Narasumber'!K{src_row})",
            f"=IF(COUNT('Lembar Penilaian Narasumber'!F{src_row}:J{src_row})=5,\"Lengkap\",\"Belum diisi\")",
        ])
        for c_idx in range(1, len(cols4) + 1):
            ws4.cell(dst_row, c_idx).border = border
    for i, w in enumerate([14, 18, 28, 26, 24, 16], 1):
        ws4.column_dimensions[get_column_letter(i)].width = w

    xlsx_path = WP_DIR / 'validasi-15-lokasi-narasumber.xlsx'
    wb.save(xlsx_path)

    # ---- 2. Local HTML viewer with embedded interactive Esri overview map ----
    markers_js = [
        {
            'kode': str(r['kode_lokasi']),
            'kel': str(r['kelurahan']),
            'lat': round(float(r['lat']), 6),
            'lon': round(float(r['lon']), 6),
            'poi': str(r['poi_terdekat']),
            'jln': str(r['jalan_terdekat']),
            'url': r['google_maps_url'],
        }
        for _, r in df.iterrows()
    ]
    rows_html = []
    for _, r in df.iterrows():
        rows_html.append(f"""
        <tr>
          <td><strong>{html.escape(str(r['kode_lokasi']))}</strong></td>
          <td>{html.escape(str(r['kelurahan']))}</td>
          <td>{html.escape(str(r['poi_terdekat']))}</td>
          <td>{html.escape(str(r['jalan_terdekat']))}</td>
          <td><code>{float(r['lat']):.6f}, {float(r['lon']):.6f}</code></td>
          <td>S={float(r['wp_ahp_S']):.4f} (Stabil 0/10)</td>
          <td><a href="{html.escape(r['google_maps_url'])}" target="_blank" rel="noopener noreferrer">Buka Google Maps</a></td>
        </tr>""")

    import json as _json
    html_doc = f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Pratinjau 15 Lokasi Kandidat Validasi Narasumber — Kecamatan Klojen</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
  body {{ font-family: 'Segoe UI', sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  h1 {{ font-size: 1.35rem; margin-bottom: 0.3rem; }}
  .note {{ background: #fff7ed; border-left: 4px solid #f97316; padding: 10px 14px; margin: 12px 0 16px; font-size: 0.9rem; }}
  #map {{ height: 380px; width: 100%; border-radius: 8px; border: 1px solid #cbd5e1; margin-bottom: 18px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; box-shadow: 0 1px 6px rgba(0,0,0,0.06); }}
  th, td {{ border: 1px solid #dce3ec; padding: 8px 10px; text-align: left; font-size: 0.86rem; }}
  th {{ background: #0f172a; color: #fff; }}
  a {{ color: #1d4ed8; font-weight: 600; }}
</style>
</head>
<body>
  <h1>Daftar 15 Lokasi Kandidat Titik Jemput Transportasi Daring (Tahap 12)</h1>
  <div class="note"><strong>Status:</strong> Instrumen validasi narasumber belum diisi (0 penilaian). Nilai model WP-AHP bersifat indikatif; narasumber dimohon menilai secara objektif dan independen tanpa diarahkan memberi skor tinggi.</div>
  <div id="map"></div>
  <table>
    <thead>
      <tr>
        <th>Kode</th><th>Kelurahan</th><th>POI Terdekat</th><th>Jalan Terdekat</th>
        <th>Koordinat (Lat, Lon WGS84)</th><th>Skor Model</th><th>Peta Eksternal</th>
      </tr>
    </thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const pts = {_json.dumps(markers_js, ensure_ascii=False)};
    if (window.L) {{
      const map = L.map('map').setView([-7.9755, 112.6275], 14);
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
        maxZoom: 19, attribution: 'Tiles &copy; Esri'
      }}).addTo(map);
      const grp = L.featureGroup();
      pts.forEach(p => {{
        const m = L.circleMarker([p.lat, p.lon], {{ radius: 8, fillColor: '#2563eb', color: '#fff', weight: 2, fillOpacity: 0.95 }})
          .bindTooltip(p.kode, {{ permanent: false, direction: 'top' }})
          .bindPopup(`<strong>${{p.kode}} — ${{p.kel}}</strong><br>POI: ${{p.poi}}<br>Jalan: ${{p.jln}}<br><a href="${{p.url}}" target="_blank">Google Maps</a>`);
        m.addTo(grp);
      }});
      grp.addTo(map);
      map.fitBounds(grp.getBounds(), {{ padding: [20, 20] }});
    }}
  </script>
</body>
</html>
"""
    html_path = WP_DIR / 'validasi-15-lokasi-narasumber.html'
    html_path.write_text(html_doc, encoding='utf-8')

    # ---- 3. Google Forms Question Blueprint (NOT published yet) ----
    gform_lines = [
        '# Rancangan Google Forms Validasi 15 Lokasi Kandidat (Persiapan Tahap 12)',
        '',
        '> **Status:** Rancangan pertanyaan siap dibuat pada Google Forms (**belum diterbitkan** dan **belum memiliki jawaban narasumber**).',
        '',
        '## Bagian 1 — Informasi Narasumber & Persetujuan',
        '1. **Kode / Inisial Narasumber** (Jawaban singkat, wajib; untuk menjaga privasi identitas).',
        '2. **Peran / Pengalaman Transportasi Daring** (Pilihan ganda, wajib):',
        '   - Pengguna transportasi daring (ojek/taksi online)',
        '   - Pengemudi / mantan pengemudi transportasi daring',
        '   - Keduanya (pengguna dan pengemudi)',
        '3. **Frekuensi Beraktivitas di Kecamatan Klojen, Kota Malang** (Pilihan ganda, wajib): Harian / Mingguan / Bulanan / Jarang.',
        '4. **Pernyataan Persetujuan (Informed Consent)** (Kotak centang, wajib):',
        '   - *"Saya menyetujui penilaian yang saya berikan digunakan secara anonim untuk keperluan penelitian akademik UAS Sistem Informasi Geografis, dan saya menilai setiap lokasi secara objektif sesuai kondisi yang saya ketahui."*',
        '',
        '## Bagian 2 — Panduan Skala Netral',
        'Skala 1 sampai 5 berlaku sama untuk setiap aspek: **1 = Sangat Tidak Sesuai**, **2 = Tidak Sesuai**, **3 = Cukup Sesuai**, **4 = Sesuai**, **5 = Sangat Sesuai**. Narasumber tidak diarahkan memberi skor tinggi; penilaian rendah sangat membantu evaluasi keterbatasan model.',
        '',
        '## Bagian 3 — Penilaian 15 Lokasi Kandidat (`KND_01` s.d. `KND_15`)',
        'Untuk menghemat waktu pengisian (±5–8 menit), setiap lokasi disajikan sebagai satu seksi/blok ringkas berisi tautan Google Maps dan 3 pertanyaan inti (atau kisi pilihan ganda 5 aspek + 1 catatan singkat):',
        '',
        '- **Kisi Pilihan Ganda (Skala 1–5, wajib)** untuk 5 aspek:',
        '  1. Kemudahan menemukan lokasi',
        '  2. Akses kendaraan bermotor',
        '  3. Ketersediaan ruang berhenti sementara',
        '  4. Minim gangguan terhadap arus lalu lintas',
        '  5. Kesesuaian keseluruhan sebagai titik jemput',
        '- **Keputusan Rekomendasi (Pilihan ganda, wajib):** Layak / Layak dengan Catatan / Tidak Layak / Perlu Cek Lapangan.',
        '- **Catatan Alasan Singkat (Paragraf, opsional):** Kendala atau kelebihan lokal yang perlu dicatat.',
        '',
        '### Daftar 15 Blok Lokasi & Tautan Peta Terverifikasi (Lat, Lon WGS84)',
        '',
        '| Kode | Kelurahan | POI Terdekat | Jalan Terdekat | Koordinat (Lat, Lon) | Tautan Google Maps |',
        '|---|---|---|---|---|---|',
    ]
    for _, r in df.iterrows():
        gform_lines.append(
            f"| {r['kode_lokasi']} | {r['kelurahan']} | {r['poi_terdekat']} | {r['jalan_terdekat']} "
            f"| `{float(r['lat']):.6f}, {float(r['lon']):.6f}` | {r['google_maps_url']} |"
        )
    gform_path = DOCS_DIR / 'rancangan-gform-validasi-15-lokasi.md'
    gform_path.write_text('\n'.join(gform_lines) + '\n', encoding='utf-8')

    print(f'[Tahap 12 Prep] OK -> {xlsx_path.relative_to(ROOT)}, {html_path.relative_to(ROOT)}, {gform_path.relative_to(ROOT)}')
    return {
        'xlsx': str(xlsx_path),
        'html': str(html_path),
        'gform_blueprint': str(gform_path),
    }


if __name__ == '__main__':
    build_tahap12_instruments()
