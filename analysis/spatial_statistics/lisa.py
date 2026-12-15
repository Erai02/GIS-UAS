"""Tahap 9 — Local Moran's I (LISA) dengan Conditional Permutation & Koreksi FDR.

Kategori klaster LISA (berdasarkan tanda eksplisit z_std dan lag_z):
  0 = Tidak signifikan
  1 = High-High (HH, hotspot: z > 0, lag > 0, signifikan)
  2 = Low-Low   (LL, coldspot: z < 0, lag < 0, signifikan)
  3 = High-Low  (HL, spatial outlier: z > 0, lag < 0, signifikan)
  4 = Low-High  (LH, spatial outlier: z < 0, lag > 0, signifikan)
  NoData raster terpisah (255 untuk uint8, -9999.0 untuk float32).

Menyediakan keluaran LISA tanpa koreksi (raw p < 0.05) dan LISA terkoreksi FDR Benjamini–Hochberg (q < 0.05).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from scipy import sparse

from multiple_testing import benjamini_hochberg_fdr

LISA_LABELS = {
    0: 'Tidak signifikan',
    1: 'High-High',
    2: 'Low-Low',
    3: 'High-Low',
    4: 'Low-High',
}
LISA_COLORS = {
    0: '#d1d5db',
    1: '#dc2626',
    2: '#2563eb',
    3: '#f472b6',
    4: '#93c5fd',
}
CLUSTER_NODATA = 255
FLOAT_NODATA = -9999.0


def classify_lisa_quadrants(
    z_std: np.ndarray,
    lag_z: np.ndarray,
    significant: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Petakan kuadran mentah dan kategori klaster LISA dari tanda eksplisit (z_std, lag_z).

    Return: (raw_quadrant, cluster_code)
      raw_quadrant: 1=HH, 2=LL, 3=HL, 4=LH, 0=nol/pulau
      cluster_code: 0=Tidak signifikan, 1=HH, 2=LL, 3=HL, 4=LH
    """
    raw_q = np.zeros(len(z_std), dtype=np.uint8)
    raw_q[(z_std > 0) & (lag_z > 0)] = 1
    raw_q[(z_std < 0) & (lag_z < 0)] = 2
    raw_q[(z_std > 0) & (lag_z < 0)] = 3
    raw_q[(z_std < 0) & (lag_z > 0)] = 4

    cluster = np.where(significant & (raw_q > 0), raw_q, 0).astype(np.uint8)
    return raw_q, cluster


def compute_local_moran(
    values: np.ndarray,
    w_row: sparse.csr_matrix,
    permutations: int = 999,
    seed: int = 42,
    alpha: float = 0.05,
    chunk_size: int = 20000,
) -> dict[str, Any]:
    """Hitung Local Moran's I (Anselin 1995) dengan conditional permutation eksak per derajat ketetanggaan.

    Untuk setiap observasi i dengan derajat k_i > 0:
      - z_std_i = (V_i - mean(V)) / std_pop(V)
      - lag_i = sum_j w_ij * z_std_j
      - I_i = z_std_i * lag_i  (ekuivalen dengan Anselin I_i = z_i / m2 * sum_j w_ij z_j)
      - Conditional permutation: memegang z_std_i tetap dan menarik k_i tetangga tanpa pengembalian
        dari n - 1 nilai lainnya (tidak termasuk i sendiri) sebanyak M=permutations kali.
      - Two-sided pseudo p-value: p_i = (2 * min(count(I_sim >= I_obs), count(I_sim <= I_obs)) + 2?) ->
        Standar Anselin/esda:
          p_one = (min(count(I_sim >= I_obs), count(I_sim <= I_obs)) + 1) / (M + 1)
          p_two = min(1.0, 2.0 * p_one)  [atau simetris sekitar E[I_i] = -1/(n-1)*...].
        Di sini digunakan definisi simetris two-sided berbasis deviasi terhadap E_cond[I_i] = -z_std_i^2 / (n - 1):
          p_two_i = (count(|I_sim - E_i| >= |I_obs - E_i|) + 1) / (M + 1)
        sehingga resolusi minimum p-value adalah 1/(M+1) (0.001 untuk M=999) dan tidak pernah 0.0.
    """
    v = np.asarray(values, dtype=np.float64)
    n = int(len(v))
    if w_row.shape != (n, n):
        raise ValueError('Dimensi matriks bobot tidak cocok dengan panjang values')
    if not np.all(np.isfinite(v)):
        raise ValueError('values mengandung non-finite')

    mean_v = float(np.mean(v))
    z = v - mean_v
    m2 = float(np.dot(z, z) / n)
    if m2 <= 0:
        raise ValueError('Variansi nol: LISA tidak terdefinisi')
    std_v = math.sqrt(m2)
    z_std = z / std_v
    lag_z = np.asarray(w_row @ z_std).ravel()
    local_i = z_std * lag_z

    # Extract per-row weights & degrees
    degrees = np.diff(w_row.indptr).astype(np.int32)
    # Check whether non-zero weights in each row are uniform (row-standardized binary W)
    # Our Queen/Rook/KNN/Distance-band row-standardized weights are uniform 1/k per row
    # For full generality, handle arbitrary non-uniform weights too if detected.
    p_values = np.full(n, np.nan, dtype=np.float64)
    # Exact conditional expectation under random permutation of non-self values:
    # sum_{j != i} z_std_j = -z_std_i, so E_cond[lag_i] = -z_std_i / (n - 1) (for sum w_ij = 1)
    row_sums = np.asarray(w_row.sum(axis=1)).ravel()
    e_cond = -row_sums * (z_std ** 2) / (n - 1.0)
    obs_dev = np.abs(local_i - e_cond)

    rng = np.random.default_rng(seed)

    # Check uniformity of weights within each row
    uniform_rows = True
    if w_row.nnz > 0:
        expected_w = np.repeat(np.where(degrees > 0, 1.0 / np.maximum(degrees, 1), 0.0), degrees)
        if np.max(np.abs(w_row.data - expected_w)) > 1e-9:
            uniform_rows = False

    if uniform_rows:
        # Group indices by degree k for exact & fast vectorized conditional permutation
        unique_k = np.unique(degrees)
        for k in unique_k:
            if k <= 0:
                continue
            k_int = int(k)
            idx_k = np.nonzero(degrees == k_int)[0]
            count_extreme = np.zeros(len(idx_k), dtype=np.int32)
            z_k = z_std[idx_k]
            e_k = e_cond[idx_k]
            dev_k = obs_dev[idx_k]

            # Process permutations in batches to control RAM
            # For n_k <= 87k and k <= 8, batch of 50 perms uses ~35MB
            batch_m = max(1, min(permutations, int(2_500_000 // max(1, len(idx_k) * k_int))))
            done = 0
            while done < permutations:
                b = min(batch_m, permutations - done)
                # Draw k distinct indices from [0, n-2] and shift >= self_idx by +1 -> exact without-replacement excluding self
                # When k <= 8 and n >> k (or even small n), draw k indices without replacement
                if n > 50 and k_int <= 8:
                    # Fast rejection-free sampling of k indices in [0, n-2] with collision fix (rare for large n)
                    raw_idx = rng.integers(0, n - 1, size=(b, len(idx_k), k_int), dtype=np.int32)
                    # Resolve any rare within-row duplicates to guarantee strict without-replacement
                    if k_int > 1:
                        raw_idx.sort(axis=2)
                        # Check duplicates across adjacent sorted entries
                        for step in range(1, k_int):
                            dup = raw_idx[:, :, step] == raw_idx[:, :, step - 1]
                            if np.any(dup):
                                # Resample collided (b, i) rows via choice without replacement
                                bi_b, bi_i = np.nonzero(dup)
                                for bb, ii in zip(bi_b, bi_i):
                                    raw_idx[bb, ii] = rng.choice(n - 1, size=k_int, replace=False)
                                raw_idx.sort(axis=2)
                    # Shift >= self index to exclude self
                    self_exp = idx_k[None, :, None]
                    nbr_idx = raw_idx + (raw_idx >= self_exp)
                else:
                    nbr_idx = np.empty((b, len(idx_k), k_int), dtype=np.int32)
                    for bb in range(b):
                        for ii, self_id in enumerate(idx_k):
                            draws = rng.choice(n - 1, size=k_int, replace=False)
                            nbr_idx[bb, ii] = draws + (draws >= self_id)

                lag_sim = z_std[nbr_idx].mean(axis=2)
                i_sim = lag_sim * z_k[None, :]
                count_extreme += np.sum(np.abs(i_sim - e_k[None, :]) >= dev_k[None, :] - 1e-15, axis=0)
                done += b

            p_values[idx_k] = (count_extreme + 1.0) / (permutations + 1.0)
    else:
        # General fallback for non-uniform row weights
        for i in range(n):
            k_int = int(degrees[i])
            if k_int <= 0:
                continue
            row_w = w_row.data[w_row.indptr[i]:w_row.indptr[i + 1]]
            cnt = 0
            for _ in range(permutations):
                draws = rng.choice(n - 1, size=k_int, replace=False)
                draws = draws + (draws >= i)
                i_sim = z_std[i] * float(np.dot(row_w, z_std[draws]))
                if abs(i_sim - e_cond[i]) >= obs_dev[i] - 1e-15:
                    cnt += 1
            p_values[i] = (cnt + 1.0) / (permutations + 1.0)

    sig_raw = np.isfinite(p_values) & (p_values < alpha)
    fdr = benjamini_hochberg_fdr(p_values, alpha=alpha)
    q_values = fdr['qvalues']
    sig_fdr = fdr['rejected']

    raw_quad, cluster_raw = classify_lisa_quadrants(z_std, lag_z, sig_raw)
    _, cluster_fdr = classify_lisa_quadrants(z_std, lag_z, sig_fdr)

    def summarize_clusters(cluster_arr: np.ndarray, pixel_area_ha: float = 0.01) -> dict[str, Any]:
        out = {}
        for code, name in LISA_LABELS.items():
            cnt = int(np.sum(cluster_arr == code))
            out[str(code)] = {
                'code': code,
                'label': name,
                'pixels': cnt,
                'area_ha': round(cnt * pixel_area_ha, 2),
                'pct': round(100.0 * cnt / n, 4) if n > 0 else 0.0,
            }
        return out

    return {
        'n_observations': n,
        'n_tested': fdr['m_tested'],
        'n_islands_untested': int(np.sum(degrees == 0)),
        'permutations': int(permutations),
        'random_seed': int(seed),
        'alpha': float(alpha),
        'min_mc_pvalue_resolution': float(1.0 / (permutations + 1)),
        'inference_method': 'conditional_permutation_two_sided_deviation_from_E_cond',
        'fdr_method': 'Benjamini-Hochberg',
        'n_significant_raw': fdr['n_significant_raw'],
        'pct_significant_raw': round(100.0 * fdr['n_significant_raw'] / max(1, fdr['m_tested']), 4),
        'n_significant_fdr': fdr['n_significant_fdr'],
        'pct_significant_fdr': round(100.0 * fdr['n_significant_fdr'] / max(1, fdr['m_tested']), 4),
        'local_i_summary': {
            'min': float(np.min(local_i)),
            'max': float(np.max(local_i)),
            'mean': float(np.mean(local_i)),
            'median': float(np.median(local_i)),
            'std': float(np.std(local_i)),
        },
        'clusters_raw': summarize_clusters(cluster_raw),
        'clusters_fdr': summarize_clusters(cluster_fdr),
        '_arrays': {
            'z_std': z_std,
            'lag_z': lag_z,
            'local_i': local_i,
            'p_values': p_values,
            'q_values': q_values,
            'raw_quadrant': raw_quad,
            'cluster_raw': cluster_raw,
            'cluster_fdr': cluster_fdr,
        },
    }


def write_lisa_rasters(
    ref_raster: Path,
    rows: np.ndarray,
    cols: np.ndarray,
    arrays: dict[str, np.ndarray],
    out_dir: Path,
) -> dict[str, str]:
    """Simpan 5 raster LISA + 1 raster spatial lag pada grid kanonis EPSG:32749."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.open(ref_raster) as src:
        profile = src.profile.copy()
        height, width = src.height, src.width

    def save_float(name: str, vals: np.ndarray) -> str:
        arr = np.full((height, width), FLOAT_NODATA, dtype=np.float32)
        v32 = np.where(np.isfinite(vals), vals, FLOAT_NODATA).astype(np.float32)
        arr[rows, cols] = v32
        prof = profile.copy()
        prof.update(dtype='float32', count=1, nodata=FLOAT_NODATA, compress='deflate')
        p = out_dir / name
        with rasterio.open(p, 'w', **prof) as dst:
            dst.write(arr, 1)
        return str(p)

    def save_uint8(name: str, vals: np.ndarray) -> str:
        arr = np.full((height, width), CLUSTER_NODATA, dtype=np.uint8)
        arr[rows, cols] = vals.astype(np.uint8)
        prof = profile.copy()
        prof.update(dtype='uint8', count=1, nodata=CLUSTER_NODATA, compress='deflate')
        p = out_dir / name
        with rasterio.open(p, 'w', **prof) as dst:
            dst.write(arr, 1)
        return str(p)

    return {
        'moran_spatial_lag': save_float('moran-spatial-lag.tif', arrays['lag_z']),
        'lisa_local_I': save_float('lisa-local-I.tif', arrays['local_i']),
        'lisa_pvalue': save_float('lisa-pvalue.tif', arrays['p_values']),
        'lisa_qvalue_fdr': save_float('lisa-qvalue-fdr.tif', arrays['q_values']),
        'lisa_cluster_raw': save_uint8('lisa-cluster-raw.tif', arrays['cluster_raw']),
        'lisa_cluster_fdr': save_uint8('lisa-cluster-fdr.tif', arrays['cluster_fdr']),
    }
