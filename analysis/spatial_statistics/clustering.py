"""Tahap 9 — Clustering Satu Dimensi pada Skor PC1 (mengacu pada artikel acuan dosen [A2] Almais et al., 2023).

Mengevaluasi k = 2, 3, 4 menggunakan K-Means 1D pada skor PC1 (n_init=50, random_state=42)
dengan silhouette score, inertia, ukuran anggota klaster, stabilitas lintas seed, dan interpretabilitas.
Klaster selalu diurutkan dari PC1 rata-rata terendah (Klaster 1) ke tertinggi (Klaster k) agar konsisten.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score


def _fit_ordered_kmeans_1d(pc1: np.ndarray, k: int, seed: int = 42) -> tuple[np.ndarray, np.ndarray, float]:
    x = pc1.reshape(-1, 1)
    km = KMeans(n_clusters=k, n_init=50, random_state=seed)
    raw_labels = km.fit_predict(x)
    centers = km.cluster_centers_.ravel()
    order = np.argsort(centers)
    remap = {int(old): int(new_idx + 1) for new_idx, old in enumerate(order)}
    ordered_labels = np.array([remap[int(lbl)] for lbl in raw_labels], dtype=np.int32)
    ordered_centers = centers[order]
    return ordered_labels, ordered_centers, float(km.inertia_)


def evaluate_pc1_clustering(
    scores_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    indicators: list[str],
    k_candidates: list[int] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluasi k = 2..4 pada skor PC1 dan pilih konfigurasi terbaik secara transparan."""
    ks = k_candidates or [2, 3, 4]
    pc1 = scores_df['PC1'].to_numpy(dtype=np.float64)
    n = len(pc1)

    evals = []
    seed_pool = [0, 7, 13, 42, 99]
    labels_by_k: dict[int, np.ndarray] = {}
    centers_by_k: dict[int, np.ndarray] = {}

    for k in ks:
        if k >= n or k < 2:
            continue
        labels, centers, inertia = _fit_ordered_kmeans_1d(pc1, k, seed=seed)
        sil = float(silhouette_score(pc1.reshape(-1, 1), labels))
        counts = {str(c): int(np.sum(labels == c)) for c in range(1, k + 1)}
        min_size = min(counts.values())

        # Stability across random seeds via Adjusted Rand Index
        aris = []
        for s in seed_pool:
            if s == seed:
                continue
            lbl_s, _, _ = _fit_ordered_kmeans_1d(pc1, k, seed=s)
            aris.append(float(adjusted_rand_score(labels, lbl_s)))
        mean_ari = float(np.mean(aris)) if aris else 1.0

        labels_by_k[k] = labels
        centers_by_k[k] = centers
        evals.append({
            'k': int(k),
            'silhouette_score': round(sil, 6),
            'inertia': round(inertia, 6),
            'cluster_sizes': counts,
            'min_cluster_size': int(min_size),
            'has_singleton': bool(min_size == 1),
            'seed_stability_mean_ari': round(mean_ari, 6),
            'centers_pc1': [round(float(c), 6) for c in centers],
        })

    # Choose best k: prefer non-singleton with highest silhouette; if all have singleton, highest silhouette
    non_single = [e for e in evals if not e['has_singleton']]
    pool = non_single if non_single else evals
    best = max(pool, key=lambda e: e['silhouette_score'])
    selected_k = int(best['k'])
    selected_labels = labels_by_k[selected_k]
    selected_centers = centers_by_k[selected_k]

    # Interpretive label names based on PC1 center order (never claiming identical to WP class!)
    if selected_k == 2:
        cluster_names = {
            1: 'Klaster PCA 1 (Skor PC1 Lebih Rendah: Kepadatan/Terbangun Lebih Rendah & Jarak Lebih Jauh)',
            2: 'Klaster PCA 2 (Skor PC1 Lebih Tinggi: Kepadatan/Terbangun Lebih Tinggi & Akses Lebih Dekat)',
        }
        short_names = {1: 'PCA-1 (PC1 Rendah)', 2: 'PCA-2 (PC1 Tinggi)'}
    elif selected_k == 3:
        cluster_names = {
            1: 'Klaster PCA 1 (Skor PC1 Rendah)',
            2: 'Klaster PCA 2 (Skor PC1 Menengah)',
            3: 'Klaster PCA 3 (Skor PC1 Tinggi)',
        }
        short_names = {1: 'PCA-1 (PC1 Rendah)', 2: 'PCA-2 (PC1 Menengah)', 3: 'PCA-3 (PC1 Tinggi)'}
    else:
        cluster_names = {c: f'Klaster PCA {c} (Urutan PC1 ke-{c})' for c in range(1, selected_k + 1)}
        short_names = {c: f'PCA-{c}' for c in range(1, selected_k + 1)}

    merged = scores_df.copy()
    merged['cluster_pc1_id'] = selected_labels
    merged['cluster_pc1_label'] = [short_names[int(c)] for c in selected_labels]
    merged['cluster_pc1_desc'] = [cluster_names[int(c)] for c in selected_labels]
    # Also attach k=2 and k=3 labels for transparent comparison
    for k_alt, lbl_alt in labels_by_k.items():
        merged[f'cluster_k{k_alt}'] = lbl_alt

    # Indicator profile per selected cluster
    prof_src = pd.concat([merged[['kelurahan', 'PC1', 'PC2', 'cluster_pc1_id']], raw_df[indicators].reset_index(drop=True)], axis=1)
    profiles = []
    for cid in range(1, selected_k + 1):
        sub = prof_src[prof_src['cluster_pc1_id'] == cid]
        prof = {
            'cluster_id': int(cid),
            'label': short_names[cid],
            'description': cluster_names[cid],
            'n_kelurahan': int(len(sub)),
            'kelurahan_members': sub['kelurahan'].tolist(),
            'pc1_center': round(float(selected_centers[cid - 1]), 6),
            'pc1_min': round(float(sub['PC1'].min()), 4),
            'pc1_max': round(float(sub['PC1'].max()), 4),
            'indicator_means': {ind: round(float(sub[ind].mean()), 4) for ind in indicators},
        }
        profiles.append(prof)

    selection_reason = (
        f'k={selected_k} dipilih berdasarkan silhouette score tertinggi ({best["silhouette_score"]:.4f}) '
        f'{"di antara konfigurasi tanpa klaster singleton " if non_single else ""}'
        f'dengan stabilitas lintas seed ARI={best["seed_stability_mean_ari"]:.4f} pada n={n} kelurahan. '
        'Mengacu pada adaptasi 1D clustering berbasis skor PC1 [A2] Almais et al. (2023). '
        'Klaster PCA merepresentasikan profil multivariat indikator C1–C5 per kelurahan dan tidak identik dengan kelas kesesuaian WP.'
    )

    return {
        'method': 'K-Means 1D pada skor PC1 (adaptasi Almais et al., 2023 [A2])',
        'random_seed': int(seed),
        'n_init': 50,
        'k_evaluations': evals,
        'selected_k': selected_k,
        'selection_reason': selection_reason,
        'cluster_profiles': profiles,
        'clustered_df': merged,
    }
