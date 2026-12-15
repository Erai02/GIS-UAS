"""Tahap 14 — Panduan & Verifikasi Perhitungan Manual WP 3 Sel dan AHP 3×3 (RI = 0,58).

Ketentuan PDF UAS & Bagian 22–23:
- WP 3 sel: baris = (K mod 10) + 1, kolom = d4+1, d4+2, d4+3.
  Memeriksa indeks literal raster dahulu; TIDAK menggeser secara diam-diam bila jatuh di NoData.
  Menampilkan keduanya: status sel literal (dan alasan NoData) + alternatif sel valid (memerlukan persetujuan dosen).
  Membedakan normalisasi V_3sel (3 alternatif manual) dan V_raster (seluruh sel valid raster).
- AHP 3×3: menggunakan submatriks 3×3 nyata dari matriks gabungan geometrik Tahap 4 (C1, C3, C4) dengan RI = 0,58;
  TIDAK membuat jawaban narasumber baru.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_JSON = ROOT / 'data/processed/weights/weights_summary.json'
RI_3X3 = 0.58


def compute_wp_three_cells_worksheet(
    member: dict[str, Any],
    params: dict[str, Any],
    personal_grid: Any,
    scored_personal: dict[str, np.ndarray],
    sum_s_raster_personal: float,
    out_dir: Path,
) -> dict[str, Any]:
    import sys
    sys.path.insert(0, str(ROOT / 'analysis/criteria'))
    from grid import extract_manual_three_cells  # noqa: E402

    row_1 = params['manual_three_cells_1based']['row']
    col_1 = params['manual_three_cells_1based']['cols'][0]
    w_raw = params['raw_weights']
    w_norm = params['normalized_weights']
    crits = ['C1', 'C2', 'C3', 'C4', 'C5']

    # 1. Strict literal grid check (NEVER silently shifted!)
    literal_cells = extract_manual_three_cells(
        row_1, col_1, grid=personal_grid, scored_rasters=scored_personal, use_valid_bbox_origin=False
    )
    all_literal_valid = all(c['in_valid_mask'] for c in literal_cells)

    # 2. If any literal cell is NoData, prepare documented alternative inside Klojen (flagged for lecturer approval)
    if all_literal_valid:
        calc_cells = literal_cells
        used_mode = 'indeks_literal_grid_raster'
        alt_cells = None
    else:
        alt_cells = extract_manual_three_cells(
            row_1, col_1, grid=personal_grid, scored_rasters=scored_personal, use_valid_bbox_origin=True
        )
        calc_cells = alt_cells
        used_mode = 'alternatif_valid_dalam_klojen_memerlukan_persetujuan_dosen'

    # Step-by-step WP S, V_3sel, and V_raster
    detailed = []
    for idx, c in enumerate(calc_cells, 1):
        scores = {k: int(c[k]) for k in crits}
        terms = [f"({scores[k]}^{w_norm[k]:.6f})" for k in crits]
        s_val = float(math.prod(scores[k] ** w_norm[k] for k in crits))
        detailed.append({
            'sel_ke': idx,
            **c,
            'scores': scores,
            'substitusi_S': ' × '.join(terms),
            'S': s_val,
            'V_raster': s_val / sum_s_raster_personal,
        })

    sum_s_3 = sum(d['S'] for d in detailed)
    for d in detailed:
        d['V_3sel_manual'] = d['S'] / sum_s_3

    qgis_expr = ' * '.join(f'("C{i}_skor_personal@1" ^ {w_norm[f"C{i}"]:.6f})' for i in range(1, 6))

    payload = {
        'nama': member['name'],
        'nim_trailing4': f"{params['d1']}{params['d2']}{params['d3']}{params['d4']}",
        'grid_resolution_m': personal_grid.resolution_m,
        'grid_shape': [personal_grid.height, personal_grid.width],
        'requested_1based': {'row': row_1, 'cols': [col_1, col_1 + 1, col_1 + 2]},
        'all_literal_cells_valid': all_literal_valid,
        'literal_cells_audit': literal_cells,
        'used_mode': used_mode,
        'raw_weights': w_raw,
        'normalized_weights': w_norm,
        'sum_S_3sel': sum_s_3,
        'sum_S_full_raster': sum_s_raster_personal,
        'qgis_raster_calculator_S': qgis_expr,
        'cells_calculated': detailed,
        'manual_disclaimer': 'Dokumen ini adalah panduan perhitungan & pembanding program. Mahasiswa wajib menyalin perhitungan tangan bertanggal di kertas dan memfotonya sendiri.',
    }
    (out_dir / 'wp_manual_3sel.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')

    # Markdown worksheet ready to copy to paper by hand
    md = [
        f'# Panduan Perhitungan Tangan WP 3 Sel — {member["name"]}',
        '',
        '> **Peringatan Akademik:** File ini adalah panduan & hasil pembanding program. Mahasiswa wajib menuliskan langkah perhitungan secara manual di kertas bertanggal dan memfotonya sendiri.',
        '',
        f'- **Digit NIM (`d1, d2, d3, d4, K`):** `{params["d1"]}, {params["d2"]}, {params["d3"]}, {params["d4"]}, K={params["K"]}`',
        f'- **Grid Personal:** `{personal_grid.resolution_m:.0f} × {personal_grid.resolution_m:.0f} m` (`{personal_grid.height} baris × {personal_grid.width} kolom`, `EPSG:32749`)',
        f'- **Posisi Sel Menurut Rumus PDF:** Baris `(K mod 10)+1 = {row_1}`, Kolom `d4+1..d4+3 = {col_1}, {col_1+1}, {col_1+2}`',
        f'- **Status Sel Literal pada Grid:** `{"SELURUHNYA VALID" if all_literal_valid else "MENGANDUNG NoData (di luar batas poligon Klojen pada pojok bounding box)"}`',
    ]
    if not all_literal_valid:
        md += [
            '',
            '## Audit Sel Literal yang Diminta PDF (Tidak Digeser Secara Diam-Diam)',
            '| Sel | Baris (1-based) | Kolom (1-based) | X UTM | Y UTM | Valid? | Penyebab NoData |',
            '|---|---:|---:|---:|---:|---|---|',
        ]
        for idx, lc in enumerate(literal_cells, 1):
            md.append(f"| Literal {idx} | {lc['manual_row_1based']} | {lc['manual_col_1based']} | {lc['x_utm']} | {lc['y_utm']} | {lc['in_valid_mask']} | {lc['nodata_reason'] or 'Valid'} |")
        md += [
            '',
            '> **Alternatif Terdokumentasi (Memerlukan Persetujuan Dosen):** Karena sel literal di atas jatuh di luar poligon irregular Kecamatan Klojen (`NoData`), perhitungan di bawah memakai 3 sel valid berurutan pada baris valid ke-'
            f'`{row_1}` (indeks raster aktual 1-based baris `{detailed[0]["raster_row_1based_actual"]}`, kolom `{detailed[0]["raster_col_1based_actual"]}..{detailed[2]["raster_col_1based_actual"]}`).',
        ]

    md += [
        '',
        '## 1. Bobot Mentah & Normalisasi Personal',
        '| Kriteria | Rumus | Bobot Mentah | Bobot Normalisasi (`w_j`) |',
        '|---|---|---:|---:|',
        f'| C1 | `d1 + 1` | {w_raw["C1"]} | {w_norm["C1"]:.6f} |',
        f'| C2 | `d2 + 1` | {w_raw["C2"]} | {w_norm["C2"]:.6f} |',
        f'| C3 | `d3 + 1` | {w_raw["C3"]} | {w_norm["C3"]:.6f} |',
        f'| C4 | `d4 + 1` | {w_raw["C4"]} | {w_norm["C4"]:.6f} |',
        f'| C5 | `(K mod 5) + 1` | {w_raw["C5"]} | {w_norm["C5"]:.6f} |',
        f'| **Total** | — | **{sum(w_raw.values())}** | **{sum(w_norm.values()):.6f}** |',
        '',
        '## 2. Skor Kriteria & Substitusi Vektor S dan V (3 Sel)',
        '| Sel | Baris/Kolom Aktual (1-based) | Koordinat UTM (X, Y) | C1 | C2 | C3 | C4 | C5 | Nilai `S_i` | `V_i` (Normalisasi 3 Sel) | `V_i` (Normalisasi Seluruh Raster) |',
        '|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for d in detailed:
        sc = d['scores']
        md.append(
            f"| Sel {d['sel_ke']} | R{d['raster_row_1based_actual']}, C{d['raster_col_1based_actual']} | ({d['x_utm']}, {d['y_utm']}) "
            f"| {sc['C1']} | {sc['C2']} | {sc['C3']} | {sc['C4']} | {sc['C5']} "
            f"| **{d['S']:.6f}** | **{d['V_3sel_manual']:.6f}** | `{d['V_raster']:.6e}` |"
        )
    md += [
        '',
        '### Substitusi Rumus `S_i = Π (x_ij ^ w_j)`',
    ]
    for d in detailed:
        md.append(f"- **Sel {d['sel_ke']}:** `S_{d['sel_ke']} = {d['substitusi_S']} = {d['S']:.6f}`")
    md += [
        f'- **Penyebut Normalisasi 3 Sel Manual:** `Σ S_3sel = {sum_s_3:.6f}` (sehingga `V_1 + V_2 + V_3 = 1,000000`)',
        f'- **Penyebut Normalisasi Seluruh Raster Personal:** `Σ S_raster = {sum_s_raster_personal:.6f}`',
        '',
        '## 3. Ekspresi QGIS Raster Calculator (Pembanding)',
        '```text',
        qgis_expr,
        '```',
    ]
    (out_dir / 'panduan_hitung_tangan_wp_3sel.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    return payload


def compute_ahp_3x3_manual_worksheet(member: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """Hitung AHP 3×3 (RI = 0,58) menggunakan submatriks asli (C1, C3, C4) dari matriks gabungan Tahap 4."""
    ahp_data = json.loads(WEIGHTS_JSON.read_text(encoding='utf-8'))
    # Extract exact 3x3 submatrix for [C1 (idx 0), C3 (idx 2), C4 (idx 3)] — top 3 AHP criteria from real Tahap 4 group matrix
    full_m = np.array(ahp_data['ahp']['group_matrix'], dtype=np.float64)
    idx = [0, 2, 3]
    names = ['C1 (Jarak pusat aktivitas)', 'C3 (Aksesibilitas jalan)', 'C4 (Kesesuaian tutupan lahan)']
    codes = ['C1', 'C3', 'C4']
    A = full_m[np.ix_(idx, idx)]

    # Standard manual approximation (column-sum normalization + row average)
    col_sums = A.sum(axis=0)
    norm_m = A / col_sums[None, :]
    weights = norm_m.mean(axis=1)
    aw = A @ weights
    ratios = aw / weights
    lambda_max = float(ratios.mean())
    n = 3
    ci = (lambda_max - n) / (n - 1)
    cr = ci / RI_3X3

    # Exact principal eigenvector check
    eigvals, eigvecs = np.linalg.eig(A)
    max_i = int(np.argmax(eigvals.real))
    eig_lambda = float(eigvals[max_i].real)
    eig_w = np.abs(eigvecs[:, max_i].real)
    eig_w = eig_w / eig_w.sum()
    eig_cr = ((eig_lambda - n) / (n - 1)) / RI_3X3

    payload = {
        'nama': member['name'],
        'sumber_matriks': 'Submatriks 3×3 nyata (C1, C3, C4) dari matriks rata-rata geometrik 4 narasumber Tahap 4 (tidak membuat jawaban narasumber baru).',
        'criteria_codes': codes,
        'criteria_names': names,
        'matrix_3x3': np.round(A, 6).tolist(),
        'col_sums': np.round(col_sums, 6).tolist(),
        'normalized_matrix': np.round(norm_m, 6).tolist(),
        'weights_manual_method': {c: round(float(w), 6) for c, w in zip(codes, weights)},
        'weighted_sum_Aw': np.round(aw, 6).tolist(),
        'consistency_ratios_Aw_div_w': np.round(ratios, 6).tolist(),
        'lambda_max_manual': round(lambda_max, 6),
        'CI_manual': round(ci, 6),
        'RI': RI_3X3,
        'CR_manual': round(cr, 6),
        'passes_cr_0_1': bool(cr < 0.1),
        'eigenvector_verification': {
            'weights': {c: round(float(w), 6) for c, w in zip(codes, eig_w)},
            'lambda_max': round(eig_lambda, 6),
            'CR': round(eig_cr, 6),
        },
    }
    (out_dir / 'ahp_manual_3x3.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')

    md = [
        f'# Panduan Perhitungan Tangan AHP 3×3 (RI = 0,58) — {member["name"]}',
        '',
        '> **Sumber Matriks:** Submatriks perbandingan berpasangan 3 kriteria teratas (`C1`, `C3`, `C4`) yang diambil langsung dari matriks gabungan geometrik 4 narasumber asli Tahap 4 (tanpa merekayasa jawaban narasumber).',
        '',
        '## 1. Matriks Perbandingan Berpasangan `A` (3×3)',
        '| Kriteria | C1 | C3 | C4 |',
        '|---|---:|---:|---:|',
    ]
    for i, c in enumerate(codes):
        md.append(f'| **{c}** | {A[i,0]:.4f} | {A[i,1]:.4f} | {A[i,2]:.4f} |')
    md += [
        f'| **Jumlah Kolom** | **{col_sums[0]:.4f}** | **{col_sums[1]:.4f}** | **{col_sums[2]:.4f}** |',
        '',
        '## 2. Normalisasi Matriks & Bobot Prioritas (`w`)',
        '| Kriteria | C1 / ΣC1 | C3 / ΣC3 | C4 / ΣC4 | Bobot `w` (Rata-rata Baris) |',
        '|---|---:|---:|---:|---:|',
    ]
    for i, c in enumerate(codes):
        md.append(f'| **{c}** | {norm_m[i,0]:.4f} | {norm_m[i,1]:.4f} | {norm_m[i,2]:.4f} | **{weights[i]:.6f}** |')
    md += [
        '',
        '## 3. Uji Konsistensi (`λ_max`, `CI`, `CR` dengan `RI = 0,58`)',
        f'- `A · w` = `[{aw[0]:.6f}, {aw[1]:.6f}, {aw[2]:.6f}]`',
        f'- `(A · w) / w` = `[{ratios[0]:.6f}, {ratios[1]:.6f}, {ratios[2]:.6f}]`',
        f'- `λ_max = ({ratios[0]:.6f} + {ratios[1]:.6f} + {ratios[2]:.6f}) / 3 =` **`{lambda_max:.6f}`**',
        f'- `CI = (λ_max − 3) / (3 − 1) =` **`{ci:.6f}`**',
        f'- `RI (n = 3) =` **`0,58`**',
        f'- `CR = CI / 0,58 =` **`{cr:.6f}`** -> **{"KONSISTEN (CR < 0,10)" if cr < 0.1 else "TIDAK KONSISTEN (CR >= 0,10)"}**',
        f'- Verifikasi Eigenvektor Eksak Python: `λ_max = {eig_lambda:.6f}`, `CR = {eig_cr:.6f}`.',
    ]
    (out_dir / 'panduan_hitung_tangan_ahp_3x3.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    return payload
