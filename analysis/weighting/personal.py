"""Tahap 7 — Fungsi Parameter Personalisasi Individual Berbasis NIM (sesuai PDF UAS hlm. 2–3).

Notasi PDF:
  d1, d2, d3, d4 = empat digit terakhir NIM (urutan asli)
  K              = dua digit terakhir NIM (10 * d3 + d4)

Fungsi ini tidak menebak NIM anggota dari mayoritas KoboToolbox; NIM asli dimasukkan dari
daftar identitas resmi saat menjalankan eksperimen individual pada Tahap 14.
"""
from __future__ import annotations

import re
from typing import Any

CRITERIA_ORDER = ['C1', 'C2', 'C3', 'C4', 'C5']


def parse_nim_digits(nim: str) -> tuple[int, int, int, int, int]:
    """Extract (d1, d2, d3, d4, K) from a NIM string containing at least 4 trailing digits."""
    digits = re.sub(r'\D', '', str(nim))
    if len(digits) < 4:
        raise ValueError(f'NIM harus memuat minimal 4 digit angka: {nim!r}')
    last4 = digits[-4:]
    d1, d2, d3, d4 = (int(ch) for ch in last4)
    K = int(last4[-2:])
    return d1, d2, d3, d4, K


def personal_parameters(nim: str) -> dict[str, Any]:
    """Compute all individual UAS parameters from NIM according to gis_smt7 salinan.pdf p. 2–3."""
    d1, d2, d3, d4, K = parse_nim_digits(nim)
    raw_weights = [d1 + 1, d2 + 1, d3 + 1, d4 + 1, (K % 5) + 1]
    total = sum(raw_weights)
    norm_weights = [w / total for w in raw_weights]

    buffer_m = 100 + 50 * (d4 % 5)
    resolution_m = 10 * ((d3 % 3) + 1)
    glcm_window = {0: 3, 1: 5, 2: 7}[d4 % 3]
    sens_idx = (d4 % 5) + 1
    sens_criterion = f'C{sens_idx}'

    if d4 % 2 == 0:
        spatial_weight = {'type': 'Queen contiguity', 'k': None}
    else:
        spatial_weight = {'type': 'KNN', 'k': 4 + (d3 % 3)}

    manual_row_1based = (K % 10) + 1
    manual_col_start_1based = d4 + 1
    manual_cols_1based = [manual_col_start_1based, manual_col_start_1based + 1, manual_col_start_1based + 2]

    return {
        'd1': d1,
        'd2': d2,
        'd3': d3,
        'd4': d4,
        'K': K,
        'raw_weights': dict(zip(CRITERIA_ORDER, raw_weights)),
        'raw_weights_list': raw_weights,
        'normalized_weights': dict(zip(CRITERIA_ORDER, norm_weights)),
        'normalized_weights_list': norm_weights,
        'weights_sum': sum(norm_weights),
        'buffer_m': buffer_m,
        'raster_resolution_m': resolution_m,
        'glcm_window_size': glcm_window,
        'sensitivity_criterion': sens_criterion,
        'sensitivity_deltas_pct': [-30, -20, -10, 0, 10, 20, 30],
        'moran_spatial_weight': spatial_weight,
        'manual_three_cells_1based': {
            'row': manual_row_1based,
            'cols': manual_cols_1based,
        },
    }
