"""Tahap 10 — Wrapper Uji McNemar Berpasangan dengan Interpretasi Statistik Transparan."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/remote_sensing'))

from evaluation import compute_mcnemar_test  # noqa: E402


def run_mcnemar_comparison(
    y_true: list[int],
    pred_a: list[int],
    pred_b: list[int],
    labels: list[int],
    name_a: str = 'Random Forest',
    name_b: str = 'SVM',
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Jalankan uji McNemar berpasangan pada himpunan observasi valid yang identik."""
    res = compute_mcnemar_test(y_true, pred_a, pred_b, labels=labels)
    res['model_a'] = name_a
    res['model_b'] = name_b
    res['alpha'] = float(alpha)

    if res['status'] != 'terestimasi':
        res['significant_at_alpha'] = None
        res['decision'] = 'tidak_dapat_diestimasi'
        res['interpretation'] = 'Tidak tersedia pasangan observasi valid untuk uji McNemar.'
        return res

    p_use = res['exact_binomial_p'] if res['discordant_pairs'] < 25 else res['recommended_p']
    sig = bool(p_use < alpha)
    t = res['table_2x2']
    res['significant_at_alpha'] = sig

    if sig:
        better = name_a if t['only_a_correct_n10'] > t['only_b_correct_n01'] else name_b
        res['decision'] = 'tolak_H0'
        res['interpretation'] = (
            f'Terdapat bukti perbedaan probabilitas prediksi benar yang signifikan secara statistik antara '
            f'{name_a} dan {name_b} pada alpha={alpha} (exact two-sided McNemar p={res["exact_binomial_p"]:.6f}, '
            f'n={res["n_observations"]}, discordant={res["discordant_pairs"]}: hanya {name_a} benar={t["only_a_correct_n10"]}, '
            f'hanya {name_b} benar={t["only_b_correct_n01"]}; performa lebih tinggi pada sampel uji ini: {better}). '
            'Tetap perhatikan keterbatasan ukuran sampel kecil dan potensi autokorelasi spasial.'
        )
    else:
        res['decision'] = 'gagal_tolak_H0'
        res['interpretation'] = (
            f'Belum terdapat bukti statistik yang cukup pada alpha={alpha} untuk menyimpulkan perbedaan '
            f'probabilitas prediksi benar antara {name_a} dan {name_b} (exact two-sided McNemar p={res["exact_binomial_p"]:.6f}, '
            f'n={res["n_observations"]}, discordant={res["discordant_pairs"]}: hanya {name_a} benar={t["only_a_correct_n10"]}, '
            f'hanya {name_b} benar={t["only_b_correct_n01"]}). '
            'Hasil tidak signifikan bukan bukti bahwa kedua model setara; ukuran sampel kecil membatasi kuasa statistik.'
        )
    return res
