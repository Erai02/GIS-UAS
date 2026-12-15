"""Tahap 7 — Orkestrasi Perbandingan Bobot AHP vs Shannon Entropy & Konfigurasi Baseline."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill
from scipy.stats import kendalltau, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ahp import CRITERIA_ORDER, load_group_ahp  # noqa: E402
from entropy import run_entropy_from_rasters  # noqa: E402

WEIGHTS_DIR = ROOT / 'data/processed/weights'


def ranks_desc(values: list[float]) -> list[int]:
    order = np.argsort(-np.asarray(values, dtype=np.float64))
    ranks = [0] * len(values)
    for r, idx in enumerate(order, start=1):
        ranks[int(idx)] = r
    return ranks


def run_tahap7() -> dict[str, Any]:
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    ahp = load_group_ahp()
    ent = run_entropy_from_rasters()

    w_ahp = ahp['weights_list']
    w_ent = ent['weights_list']
    r_ahp = ranks_desc(w_ahp)
    r_ent = ranks_desc(w_ent)

    rows = []
    for i, c in enumerate(CRITERIA_ORDER):
        wa, we = w_ahp[i], w_ent[i]
        diff = we - wa
        abs_diff = abs(diff)
        pct_diff = ((we - wa) / wa * 100.0) if wa > 0 else None
        rows.append({
            'kode': c,
            'kriteria': ahp['criteria_names'][c],
            'bobot_ahp': wa,
            'bobot_entropy': we,
            'selisih_ent_minus_ahp': diff,
            'selisih_absolut': abs_diff,
            'selisih_persen_terhadap_ahp': round(pct_diff, 2) if pct_diff is not None else None,
            'rank_ahp': r_ahp[i],
            'rank_entropy': r_ent[i],
            'perubahan_rank': r_ent[i] - r_ahp[i],
            'entropy_ej': ent['entropy_e'][c],
            'diversifikasi_dj': ent['diversification_d'][c],
        })

    rho_rank, p_rho = spearmanr(w_ahp, w_ent)
    tau_rank, p_tau = kendalltau(w_ahp, w_ent)
    largest_diff_row = max(rows, key=lambda r: r['selisih_absolut'])

    # Save CSV
    csv_path = WEIGHTS_DIR / 'weights_comparison.csv'
    with csv_path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # Save formatted Excel
    xlsx_path = WEIGHTS_DIR / 'weights_comparison.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Perbandingan Bobot'
    headers = list(rows[0].keys())
    ws.append(headers)
    hfill = PatternFill('solid', fgColor='1F4E78')
    hfont = Font(bold=True, color='FFFFFF')
    for ci in range(1, len(headers) + 1):
        ws.cell(1, ci).fill = hfill
        ws.cell(1, ci).font = hfont
    for r in rows:
        ws.append([r[h] for h in headers])
    ws.freeze_panes = 'C2'
    for ci in range(1, len(headers) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = 20
    wb.save(xlsx_path)

    # Baseline configuration used directly by Tahap 8 Weighted Product
    baseline_cfg = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'criteria_order': CRITERIA_ORDER,
        'primary_baseline': 'WP-AHP',
        'secondary_comparison': 'WP-Entropy',
        'rationale': (
            'Bobot AHP kelompok ditetapkan sebagai baseline operasional sementara karena merepresentasikan '
            'preferensi pakar/pengguna transportasi daring terhadap objek penelitian, sedangkan bobot Shannon Entropy '
            'menjadi skenario pembanding objektif berbasis dispersi data raster.'
        ),
        'scenarios': {
            'ahp': {
                'label': 'AHP Kelompok (Agregasi Geometrik 4 Narasumber)',
                'status': ahp['status'],
                'cr_group': ahp['cr'],
                'weights': ahp['weights'],
                'weights_list': w_ahp,
            },
            'entropy': {
                'label': 'Shannon Entropy (87.421 sel raster valid)',
                'status': 'skenario_pembanding_objektif',
                'weights': ent['weights'],
                'weights_list': w_ent,
            },
        },
    }
    (WEIGHTS_DIR / 'weights_baseline_config.json').write_text(json.dumps(baseline_cfg, indent=2, ensure_ascii=False), encoding='utf-8')

    summary = {
        'stage': 'tahap7_pembobotan_ahp_entropy',
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'criteria_order': CRITERIA_ORDER,
        'ahp': ahp,
        'entropy': ent,
        'comparison_table': rows,
        'rank_correlation': {
            'spearman_rho': round(float(rho_rank), 4),
            'spearman_p': round(float(p_rho), 4),
            'kendall_tau': round(float(tau_rank), 4),
            'kendall_p': round(float(p_tau), 4),
        },
        'largest_difference': {
            'kode': largest_diff_row['kode'],
            'kriteria': largest_diff_row['kriteria'],
            'abs_diff': round(largest_diff_row['selisih_absolut'], 6),
        },
        'baseline_config_path': (WEIGHTS_DIR / 'weights_baseline_config.json').relative_to(ROOT).as_posix(),
        'comparison_csv': csv_path.relative_to(ROOT).as_posix(),
        'comparison_xlsx': xlsx_path.relative_to(ROOT).as_posix(),
    }
    (WEIGHTS_DIR / 'weights_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Tahap 7 OK: Spearman rho={rho_rank:+.4f}, terbesar={largest_diff_row['kode']} (|diff|={largest_diff_row['selisih_absolut']:.4f})")
    return summary


if __name__ == '__main__':
    argparse.ArgumentParser(description='Run Tahap 7 AHP vs Shannon Entropy weighting').parse_args()
    run_tahap7()
