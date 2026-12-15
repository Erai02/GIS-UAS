"""Tahap 9 — Matriks Bobot Spasial Sparse (Queen, Rook, KNN, Distance-Band).

Mendukung:
- Queen contiguity pada grid raster valid (maks 8 tetangga, tidak pernah melintasi NoData) -> baseline kelompok.
- Rook contiguity pada grid raster valid (maks 4 tetangga ortogonal).
- KNN pada centroid sel/poligon (untuk eksperimen individual berbasis NIM).
- Distance-band pada centroid (satuan meter EPSG:32749).

Seluruh matriks direpresentasikan dalam format SciPy CSR sparse (tidak pernah membuat matriks dense 87.421 x 87.421).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


@dataclass(frozen=True)
class SpatialWeightsResult:
    method: str
    params: dict[str, Any]
    w_binary: sparse.csr_matrix
    w_row: sparse.csr_matrix
    diagnostics: dict[str, Any]


def row_standardize(w_bin: sparse.csr_matrix) -> sparse.csr_matrix:
    """Row-standardize sparse weight matrix. Islands (row sum == 0) remain zero rows."""
    w = w_bin.tocsr().astype(np.float64, copy=True)
    w.setdiag(0.0)
    w.eliminate_zeros()
    row_sums = np.asarray(w.sum(axis=1)).ravel()
    inv_sums = np.zeros_like(row_sums, dtype=np.float64)
    nz = row_sums > 0
    inv_sums[nz] = 1.0 / row_sums[nz]
    d_inv = sparse.diags(inv_sums, format='csr')
    w_row = (d_inv @ w).tocsr()
    w_row.eliminate_zeros()
    return w_row


def compute_weights_diagnostics(
    w_bin: sparse.csr_matrix,
    w_row: sparse.csr_matrix,
    method: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    n = int(w_bin.shape[0])
    degrees = np.asarray(w_bin.sum(axis=1)).ravel().astype(np.int64)
    n_edges = int(w_bin.nnz)
    diag_nonzero = int(np.count_nonzero(w_bin.diagonal()))
    asym_nnz = int((w_bin - w_bin.T).nnz)
    n_islands = int(np.sum(degrees == 0))
    n_comp, comp_labels = connected_components(w_bin, directed=False)
    comp_sizes = np.bincount(comp_labels)
    row_sums = np.asarray(w_row.sum(axis=1)).ravel()
    non_island_mask = degrees > 0
    max_row_sum_err = (
        float(np.max(np.abs(row_sums[non_island_mask] - 1.0))) if np.any(non_island_mask) else 0.0
    )
    deg_vals, deg_counts = np.unique(degrees, return_counts=True)
    return {
        'method': method,
        'params': params,
        'n_observations': n,
        'n_directed_links': n_edges,
        'n_undirected_pairs': int(n_edges // 2) if asym_nnz == 0 else None,
        's0_binary': float(w_bin.sum()),
        's0_row_standardized': float(w_row.sum()),
        'mean_neighbors': round(float(degrees.mean()), 6) if n > 0 else 0.0,
        'min_neighbors': int(degrees.min()) if n > 0 else 0,
        'max_neighbors': int(degrees.max()) if n > 0 else 0,
        'n_islands': n_islands,
        'n_connected_components': int(n_comp),
        'largest_component_size': int(comp_sizes.max()) if len(comp_sizes) else 0,
        'component_sizes_top5': [int(x) for x in np.sort(comp_sizes)[::-1][:5]],
        'binary_is_symmetric': bool(asym_nnz == 0),
        'binary_asymmetric_entries': asym_nnz,
        'diagonal_all_zero': bool(diag_nonzero == 0),
        'row_standardized_max_error': max_row_sum_err,
        'degree_distribution': {str(int(k)): int(v) for k, v in zip(deg_vals, deg_counts)},
        'island_handling': (
            'Baris pulau (0 tetangga) dibiarkan bernilai 0 pada matriks row-standardized; '
            'tidak dihubungkan melewati area NoData.'
        ),
    }


def build_grid_contiguity(
    rows: np.ndarray,
    cols: np.ndarray,
    mode: str = 'queen',
) -> SpatialWeightsResult:
    """Bangun matriks bobot Queen (8 tetangga) atau Rook (4 tetangga) dari indeks (row, col) sel valid."""
    if mode not in ('queen', 'rook'):
        raise ValueError(f'Mode contiguity tidak dikenal: {mode}')
    r = np.asarray(rows, dtype=np.int64)
    c = np.asarray(cols, dtype=np.int64)
    n = len(r)
    if n != len(c):
        raise ValueError('Panjang rows dan cols harus sama')
    if n == 0:
        empty = sparse.csr_matrix((0, 0), dtype=np.float64)
        return SpatialWeightsResult(mode, {'mode': mode}, empty, empty, compute_weights_diagnostics(empty, empty, mode, {'mode': mode}))

    min_r, min_c = int(r.min()), int(c.min())
    r0 = r - min_r
    c0 = c - min_c
    h = int(r0.max()) + 1
    w = int(c0.max()) + 1

    # Grid lookup: -1 = NoData / invalid; >=0 = cell index
    grid = np.full((h, w), -1, dtype=np.int32)
    grid[r0, c0] = np.arange(n, dtype=np.int32)

    if mode == 'queen':
        offsets = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    else:
        offsets = [(-1, 0), (0, -1), (0, 1), (1, 0)]

    src_list = []
    dst_list = []
    for dr, dc in offsets:
        nr = r0 + dr
        nc = c0 + dc
        in_bounds = (nr >= 0) & (nr < h) & (nc >= 0) & (nc < w)
        src_idx = np.nonzero(in_bounds)[0]
        dst_idx = grid[nr[in_bounds], nc[in_bounds]]
        valid_nb = dst_idx >= 0
        src_list.append(src_idx[valid_nb])
        dst_list.append(dst_idx[valid_nb])

    src = np.concatenate(src_list) if src_list else np.array([], dtype=np.int32)
    dst = np.concatenate(dst_list) if dst_list else np.array([], dtype=np.int32)
    data = np.ones(len(src), dtype=np.float64)
    w_bin = sparse.csr_matrix((data, (src, dst)), shape=(n, n), dtype=np.float64)
    w_bin.setdiag(0.0)
    w_bin.eliminate_zeros()
    w_row = row_standardize(w_bin)
    params = {'mode': mode, 'max_possible_neighbors': 8 if mode == 'queen' else 4}
    diag = compute_weights_diagnostics(w_bin, w_row, mode, params)
    return SpatialWeightsResult(mode, params, w_bin, w_row, diag)


def build_knn_weights(coords: np.ndarray, k: int = 4) -> SpatialWeightsResult:
    """Bangun matriks bobot KNN sparse (untuk eksperimen individual berbasis NIM)."""
    pts = np.asarray(coords, dtype=np.float64)
    n = len(pts)
    if k < 1 or k >= n:
        raise ValueError(f'Nilai k={k} tidak valid untuk n={n}')
    tree = cKDTree(pts)
    _, idxs = tree.query(pts, k=k + 1)
    # Exclude self (column 0)
    nbrs = idxs[:, 1:]
    src = np.repeat(np.arange(n, dtype=np.int32), k)
    dst = nbrs.ravel().astype(np.int32)
    data = np.ones(len(src), dtype=np.float64)
    w_bin = sparse.csr_matrix((data, (src, dst)), shape=(n, n), dtype=np.float64)
    w_bin.setdiag(0.0)
    w_bin.eliminate_zeros()
    w_row = row_standardize(w_bin)
    params = {'k': int(k)}
    diag = compute_weights_diagnostics(w_bin, w_row, 'knn', params)
    return SpatialWeightsResult('knn', params, w_bin, w_row, diag)


def build_distance_band_weights(coords: np.ndarray, threshold_m: float) -> SpatialWeightsResult:
    """Bangun matriks bobot distance-band biner sparse (satuan meter EPSG:32749)."""
    pts = np.asarray(coords, dtype=np.float64)
    n = len(pts)
    if threshold_m <= 0:
        raise ValueError('threshold_m harus > 0')
    tree = cKDTree(pts)
    pairs = tree.query_pairs(r=float(threshold_m), output_type='ndarray')
    if len(pairs) > 0:
        src = np.concatenate([pairs[:, 0], pairs[:, 1]])
        dst = np.concatenate([pairs[:, 1], pairs[:, 0]])
        data = np.ones(len(src), dtype=np.float64)
    else:
        src = np.array([], dtype=np.int32)
        dst = np.array([], dtype=np.int32)
        data = np.array([], dtype=np.float64)
    w_bin = sparse.csr_matrix((data, (src, dst)), shape=(n, n), dtype=np.float64)
    w_bin.setdiag(0.0)
    w_bin.eliminate_zeros()
    w_row = row_standardize(w_bin)
    params = {'threshold_m': float(threshold_m)}
    diag = compute_weights_diagnostics(w_bin, w_row, 'distance_band', params)
    return SpatialWeightsResult('distance_band', params, w_bin, w_row, diag)
