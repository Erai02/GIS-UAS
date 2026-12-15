"""Tahap 14 — Template Jurnal Kerja & Panduan Refleksi Mahasiswa (Berdasarkan Log Nyata & PDF UAS).

TIDAK mengatribusikan pekerjaan AI kepada mahasiswa dan TIDAK mengarang isi jurnal/refleksi mahasiswa.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _recent_git_milestones() -> list[str]:
    try:
        out = subprocess.check_output(
            ['git', 'log', '-n', '10', '--date=short', '--pretty=format:%ad | %h | %s'],
            cwd=str(ROOT),
            text=True,
            encoding='utf-8',
            errors='replace',
        )
        return [ln.strip() for ln in out.splitlines() if ln.strip()]
    except Exception:
        return []


def build_journal_and_reflection(member: dict[str, Any], out_dir: Path, exp_summary: dict[str, Any] | None = None) -> None:
    commits = _recent_git_milestones()

    j_lines = [
        f'# Template Jurnal Kerja Harian — {member["name"]} (Surveyor {member["surveyor_code"]})',
        '',
        '> **Ketentuan PDF UAS (hlm. 3–4):** Jurnal harian 3–5 baris per hari tentang pekerjaan, kendala, dan keputusan **wajib ditulis sendiri oleh mahasiswa**. Jangan mengatribusikan hasil kode AI sebagai pekerjaan manual tanpa deklarasi.',
        '',
        '## Referensi Jejak Commit & Log Proyek (Bahan Pendukung Kronologi)',
    ] + [f'- `{c}`' for c in commits] + [
        '',
        '## Tabel Jurnal Harian (Diisi Sendiri oleh Mahasiswa)',
        '| Tanggal | Pekerjaan yang Dilakukan Sendiri (3–5 baris) | Kendala yang Dihadapi | Keputusan / Solusi | Penggunaan AI (jika ada, sebutkan alat & tujuan) |',
        '|---|---|---|---|---|',
        '| 2026-12-__ | *(Isi aktivitas survei lapangan / penyiapan data sendiri)* | | | |',
        '| 2026-12-__ | *(Isi aktivitas verifikasi foto / peta QGIS / WebGIS)* | | | |',
        '| 2026-12-__ | *(Isi aktivitas perhitungan manual WP 3 sel & AHP 3×3)* | | | |',
        '| 2026-12-__ | *(Isi aktivitas analisis hasil eksperimen personal NIM & penyusunan laporan)* | | | |',
    ]
    (out_dir / 'jurnal_kerja_template.md').write_text('\n'.join(j_lines) + '\n', encoding='utf-8')

    # Reflection guide with exact 4 PDF UAS questions + real data pointers
    exp_note = ''
    if exp_summary:
        exp_note = (
            f'\n- **Ringkasan hasil eksperimen personal Anda:** Bobot dominan `{exp_summary["top_criteria"]}`, '
            f'resolusi `{exp_summary["resolution_m"]} m`, GLCM `{exp_summary["glcm_window"]}×{exp_summary["glcm_window"]}`, '
            f'perubahan kelas terhadap peta kelompok = **`{exp_summary["pct_changed_vs_group"]:.2f}%`** '
            f'(kelurahan paling berubah: **{exp_summary["most_changed_kelurahan"]}**).'
        )

    r_lines = [
        f'# Panduan Refleksi Individu (4 Pertanyaan Wajib PDF UAS) — {member["name"]}',
        '',
        '> **Ketentuan PDF UAS (hlm. 3–4):** Seluruh jawaban refleksi wajib ditulis sendiri oleh mahasiswa berdasarkan pengalaman dan data aktual.',
        '',
        '## Pertanyaan 1 — Dua Keputusan Metodologis yang Berbeda dari Artikel Acuan',
        '*Sebutkan dua keputusan yang berbeda dari artikel acuan dosen (`[A1]–[A6]`) beserta alasan berdasarkan data Kecamatan Klojen.*',
        '- **Bahan data aktual:** (1) Objek diubah dari kerusakan pascabencana ke titik jemput transportasi daring; (2) Klasifikasi tutupan lahan menggunakan Sentinel-2B 10 m + GLCM + SVM dengan weak label ESA WorldCover (eksklusi ≥66,5 m dari survei); (3) LISA dilengkapi koreksi FDR Benjamini–Hochberg (`42,21%` raw -> `30,93%` FDR).',
        '- **Jawaban Mahasiswa:** *(Tulis refleksi Anda sendiri di sini)*',
        '',
        '## Pertanyaan 2 — Satu Lokasi di Mana Model Berbeda dari Kondisi Lapangan & Penyebabnya',
        '*Pilih satu titik nyata dari analisis kesalahan (`data/processed/evaluation/wp_error_analysis.csv`) dan jelaskan penyebab perbedaan model vs lapangan.*',
        '- **Contoh kasus data aktual:** `WP-009` (Kelurahan Klojen: survei = `Tinggi`, WP-AHP = `Sedang`, GPS `6,2 m`, skor `C1=5, C2=1, C3=4, C4=1, C5=4` -> ditekan oleh kepadatan penduduk residensial kelurahan Klojen yang rendah `C2=1` dan piksel vegetasi tepi jalan `C4=1`), atau `WP-001` (Oro-Oro Dowo, GPS `68,4 m`).',
        '- **Jawaban Mahasiswa:** *(Tulis analisis Anda sendiri di sini)*',
        '',
        '## Pertanyaan 3 — Pengaruh Perubahan Bobot & Parameter Pribadi (NIM) terhadap Peta',
        '*Jelaskan bagaimana bobot personal NIM, resolusi, GLCM, buffer, dan sensitivitas −30% s.d. +30% mengubah peta kesesuaian dibanding peta kelompok.*' + exp_note,
        '- **Jawaban Mahasiswa:** *(Tulis penjelasan Anda sendiri berdasarkan grafik & tabel pada folder ini)*',
        '',
        '## Pertanyaan 4 — Dua Ancaman Validitas Penelitian Beserta Mitigasinya',
        '*Identifikasi dua ancaman validitas nyata pada penelitian ini dan langkah mitigasi yang telah/perlu dilakukan.*',
        '- **Bahan data aktual:** (1) Konfirmasi foto lapangan manusia masih `0/101` & `0` GPS track asli; (2) Ketidakpastian GPS `> 20 m` pada sebagian titik uji & `0` sampel aktual kelas 3 Lahan Terbuka; (3) Matriks individual AHP N1–N4 memiliki `CR > 0,10` meski gabungan `0,091319`; (4) Agregat kelurahan pada C2 menyebabkan autokorelasi spasial tinggi (`I = 0,8526`).',
        '- **Jawaban Mahasiswa:** *(Tulis refleksi & mitigasi Anda sendiri di sini)*',
    ]
    (out_dir / 'panduan_refleksi.md').write_text('\n'.join(r_lines) + '\n', encoding='utf-8')
