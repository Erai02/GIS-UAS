"""Tahap 7 — Pembacaan & Verifikasi Bobot AHP Kelompok Presisi Penuh dari Artefak Tahap 4.

Tidak mengubah jawaban narasumber maupun menghitung ulang di luar matriks asli.
Menggunakan bobot presisi penuh (float64) dari hasil agregasi rata-rata geometrik 4 narasumber.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AHP_DIR = ROOT / 'data/processed/ahp'
CRITERIA_ORDER = ['C1', 'C2', 'C3', 'C4', 'C5']
RI_TABLE = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24}


def verify_ahp_matrix(matrix: np.ndarray) -> dict[str, Any]:
    """Independently verify principal eigenvector weights, lambda_max, CI, and CR."""
    n = matrix.shape[0]
    eigvals, eigvecs = np.linalg.eig(matrix)
    idx = int(np.argmax(eigvals.real))
    lam_max = float(eigvals[idx].real)
    vec = np.abs(eigvecs[:, idx].real)
    weights = vec / vec.sum()
    ci = (lam_max - n) / (n - 1) if n > 1 else 0.0
    ri = RI_TABLE[n]
    cr = ci / ri if ri > 0 else 0.0
    return {
        'weights': [float(w) for w in weights],
        'lambda_max': lam_max,
        'ci': float(ci),
        'ri': float(ri),
        'cr': float(cr),
        'passes_cr_0_1': bool(cr < 0.10),
    }


def load_group_ahp() -> dict[str, Any]:
    runs = sorted(AHP_DIR.glob('run-*'))
    if not runs:
        raise FileNotFoundError(f'Tidak ditemukan artefak run AHP di {AHP_DIR}')
    latest = runs[-1]
    hasil_path = latest / 'hasil.json'
    raw = json.loads(hasil_path.read_text(encoding='utf-8'))

    if list(raw['criteria'].keys()) != CRITERIA_ORDER:
        raise ValueError(f"Urutan kriteria AHP tidak sesuai C1-C5: {list(raw['criteria'].keys())}")

    grp = raw['models']['group']
    mat = np.asarray(grp['matrix'], dtype=np.float64)
    recheck = verify_ahp_matrix(mat)

    stored_w = np.asarray(grp['weights'], dtype=np.float64)
    recheck_w = np.asarray(recheck['weights'], dtype=np.float64)
    if not np.allclose(stored_w, recheck_w, atol=1e-10):
        raise ValueError('Bobot AHP tersimpan berbeda dari verifikasi eigenvektor ulang')
    if not np.isclose(stored_w.sum(), 1.0, atol=1e-12):
        raise ValueError(f'Jumlah bobot AHP tidak sama dengan 1: {stored_w.sum()}')

    individual = {
        k: {
            'lambda_max': raw['models'][k]['lambda_max'],
            'ci': raw['models'][k]['ci'],
            'cr': raw['models'][k]['cr'],
            'passes': raw['models'][k]['passes'],
            'weights': dict(zip(CRITERIA_ORDER, raw['models'][k]['weights'])),
        }
        for k in ('N1', 'N2', 'N3', 'N4')
    }

    return {
        'source_run_dir': latest.relative_to(ROOT).as_posix(),
        'source_csv': raw['provenance']['source'],
        'source_csv_sha256': raw['provenance']['sha256'],
        'aggregation': raw['provenance']['aggregation'],
        'criteria_order': CRITERIA_ORDER,
        'criteria_names': raw['criteria'],
        'group_matrix': grp['matrix'],
        'weights': dict(zip(CRITERIA_ORDER, [float(w) for w in stored_w])),
        'weights_list': [float(w) for w in stored_w],
        'weights_sum': float(stored_w.sum()),
        'lambda_max': float(grp['lambda_max']),
        'ci': float(grp['ci']),
        'ri': float(raw['ri']),
        'cr': float(grp['cr']),
        'group_passes_cr_0_1': bool(grp['passes']),
        'individual_models': individual,
        'individual_all_fail_note': (
            'Matriks gabungan geometrik memenuhi CR < 0,10 (CR = 0,091319), tetapi keempat matriks '
            'individual (N1–N4) belum memenuhi ambang 0,10. Digunakan sebagai baseline operasional sementara '
            'dan dicatat secara transparan sebagai keterbatasan metodologis.'
        ),
        'status': 'baseline_operasional_sementara_menunggu_konfirmasi_dosen',
    }


if __name__ == '__main__':
    res = load_group_ahp()
    print(f"AHP OK ({res['source_run_dir']}): CR={res['cr']:.6f}, sum={res['weights_sum']:.12f}")
    for c, w in res['weights'].items():
        print(f"  {c}: {w:.12f}")
