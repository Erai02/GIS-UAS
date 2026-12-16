"""Demonstrasi Verifikasi Langsung Dosen (Tahap 16.1 / Bagian E #21-22).

Menggunakan formula pipeline utama yang IDENTIK dengan `analysis/criteria/c3_road_access.py`
(rasterisasi tier optimal vs penalti + `distance_transform_edt` + penalti hierarki) serta
ambang kelas berbasis `baseline_thresholds_S_equiv` yang konsisten lintas resolusi grid.

Seluruh keluaran disimpan pada direktori terisolasi `data/processed/demo_dosen/<run_id>/`
sehingga TIDAK PERNAH menimpa hasil penelitian final!
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
for sub in ('analysis/criteria', 'analysis/spatial_statistics'):
    sys.path.insert(0, str(ROOT / sub))

from grid import load_canonical_grid, load_config  # noqa: E402
from weights import build_grid_contiguity, build_knn_weights  # noqa: E402
from moran_global import compute_global_moran  # noqa: E402


def _apply_rules(raw: np.ndarray, rules: list[dict], mask: np.ndarray, score_key: str = 'score') -> np.ndarray:
    out = np.zeros(raw.shape, dtype=np.uint8)
    for r in rules:
        cond = mask.copy()
        if r.get('min_inclusive') is not None:
            cond &= (raw >= float(r['min_inclusive']))
        if r.get('max_exclusive') is not None:
            cond &= (raw < float(r['max_exclusive']))
        if r.get('max_inclusive') is not None:
            cond &= (raw <= float(r['max_inclusive']))
        out[cond] = int(r[score_key])
    return out


def compute_c3_pipeline_consistent(
    roads_gdf: gpd.GeoDataFrame,
    buf_poly,
    mask: np.ndarray,
    transform: Affine,
    resolution_m: float,
    cfg_c3: dict,
) -> np.ndarray:
    """Formula C3 identik dengan `analysis/criteria/c3_road_access.py`:
    - Filter `motor == 1`, eksklusi `access`/`motor_vehicle` dalam `excluded_access`.
    - Rasterisasi tier 2 (arteri/gang/service) lalu tier 1 (optimal) dengan `all_touched=True`.
    - `distance_transform_edt` + penalti hierarki (`hierarchy_penalty_when_base_ge_4`) bila `base_score >= 4`.
    """
    excl = set(cfg_c3['excluded_access'])
    optimal_hw = set(cfg_c3['optimal_highways'])
    penalty_val = int(cfg_c3['hierarchy_penalty_when_base_ge_4'])

    acc_col = roads_gdf['access'].fillna('') if 'access' in roads_gdf.columns else ''
    mv_col = roads_gdf['motor_vehicle'].fillna('') if 'motor_vehicle' in roads_gdf.columns else ''
    rm = roads_gdf[
        (roads_gdf['motor'] == 1)
        & (~roads_gdf['access'].fillna('').isin(excl) if 'access' in roads_gdf.columns else True)
        & (~roads_gdf['motor_vehicle'].fillna('').isin(excl) if 'motor_vehicle' in roads_gdf.columns else True)
        & roads_gdf.geometry.intersects(buf_poly)
    ]

    opt_shapes = [(g, 1) for g, hw in zip(rm.geometry, rm['highway'].fillna('')) if hw in optimal_hw and g is not None and not g.is_empty]
    pen_shapes = [(g, 2) for g, hw in zip(rm.geometry, rm['highway'].fillna('')) if hw not in optimal_hw and g is not None and not g.is_empty]

    h_px, w_px = mask.shape
    tier_rast = np.zeros((h_px, w_px), dtype=np.uint8)
    if pen_shapes:
        tier_rast = rasterize(pen_shapes, out_shape=(h_px, w_px), transform=transform, fill=0, all_touched=True, dtype='uint8')
    if opt_shapes:
        opt_rast = rasterize(opt_shapes, out_shape=(h_px, w_px), transform=transform, fill=0, all_touched=True, dtype='uint8')
        tier_rast[opt_rast == 1] = 1

    dist_px, nearest_idx = distance_transform_edt(tier_rast == 0, return_indices=True)
    dist_m = (dist_px * float(resolution_m)).astype(np.float32)
    nearest_tier = tier_rast[nearest_idx[0], nearest_idx[1]]

    base_score = _apply_rules(dist_m, cfg_c3['distance_base_rules'], mask, score_key='base_score')
    score_arr = base_score.copy()
    pen_mask = mask & (nearest_tier == 2) & (base_score >= 4)
    score_arr[pen_mask] = np.clip(score_arr[pen_mask].astype(np.int32) - penalty_val, 1, 5).astype(np.uint8)
    score_arr[~mask] = 0
    return score_arr


def run_demo(
    weight_criterion: str | None = 'C1',
    weight_delta_pct: float = 20.0,
    buffer_m: int = 150,
    resolution_m: int = 20,
    spatial_weights: str = 'queen',
    knn_k: int = 6,
    permutations: int = 199,
) -> dict:
    t0 = time.perf_counter()
    run_id = datetime.now(timezone.utc).strftime('demo_%Y%m%dT%H%M%SZ')
    out_dir = ROOT / 'data/processed/demo_dosen' / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load baseline AHP weights & locked S thresholds from manifest
    w_sum = json.loads((ROOT / 'data/processed/weights/weights_summary.json').read_text(encoding='utf-8'))
    wp_cls_mf = json.loads((ROOT / 'data/processed/wp/wp_classification_manifest.json').read_text(encoding='utf-8'))
    t1_S_locked = float(wp_cls_mf['baseline_thresholds_S_equiv']['t1_S'])
    t2_S_locked = float(wp_cls_mf['baseline_thresholds_S_equiv']['t2_S'])

    base_w = {c: float(w_sum['ahp']['weights'][c]) for c in ('C1', 'C2', 'C3', 'C4', 'C5')}
    new_w = dict(base_w)
    if weight_criterion and weight_criterion in new_w and abs(weight_delta_pct) > 0:
        new_w[weight_criterion] = max(1e-6, new_w[weight_criterion] * (1.0 + weight_delta_pct / 100.0))
        tot = sum(new_w.values())
        new_w = {k: v / tot for k, v in new_w.items()}

    # 2. Build demo grid aligned to canonical origin (10, 20, or 30 m)
    g10 = load_canonical_grid()
    cfg = load_config()
    kec = gpd.read_file(ROOT / 'data/processed/boundary-klojen.gpkg', layer='kecamatan').to_crs('EPSG:32749')
    kel = gpd.read_file(ROOT / 'data/processed/boundary-klojen.gpkg', layer='kelurahan').to_crs('EPSG:32749')

    res_m = int(resolution_m)
    if res_m == 10:
        h_px, w_px, tf, mask_demo = g10.height, g10.width, g10.transform, g10.mask.copy()
    else:
        scale = res_m / 10.0
        w_px = int(np.ceil(g10.width / scale))
        h_px = int(np.ceil(g10.height / scale))
        tf = Affine(float(res_m), 0.0, g10.transform.c, 0.0, -float(res_m), g10.transform.f)
        mask_demo = rasterize(
            [(geom, 1) for geom in kec.geometry],
            out_shape=(h_px, w_px), transform=tf, fill=0, dtype='uint8',
        ).astype(bool)

    ys, xs = np.where(mask_demo)
    pts = np.column_stack([tf.c + (xs + 0.5) * tf.a, tf.f + (ys + 0.5) * tf.e])
    buf_poly = kec.geometry.union_all().buffer(float(buffer_m))

    # 3. Build C1-C5 consistently with main pipeline rules
    osm = ROOT / 'data/processed/osm-klojen.gpkg'
    poi = gpd.read_file(osm, layer='poi').to_crs('EPSG:32749')
    poi_b = poi[poi['kategori'].isin(set(cfg['C1']['relevant_categories'])) & poi.geometry.intersects(buf_poly)]
    d1, _ = cKDTree(np.column_stack([poi_b.geometry.x, poi_b.geometry.y])).query(pts, k=1)
    r1 = np.full((h_px, w_px), -9999.0, dtype=np.float32)
    r1[ys, xs] = d1
    s1 = _apply_rules(r1, cfg['C1']['rules'], mask_demo)

    pop = gpd.read_file(ROOT / 'data/processed/penduduk-klojen-2025.gpkg', layer='penduduk_kelurahan').to_crs('EPSG:32749')
    r2 = rasterize([(g, float(v)) for g, v in zip(pop.geometry, pop['kepadatan_jiwa_per_km2'])], out_shape=(h_px, w_px), transform=tf, fill=-9999.0, dtype='float32')
    r2[~mask_demo] = -9999.0
    s2 = _apply_rules(r2, cfg['C2']['rules'], mask_demo)

    # C3 IDENTICAL to main pipeline (`c3_road_access.py`: rasterized tier + EDT + hierarchy penalty)
    roads = gpd.read_file(osm, layer='jalan').to_crs('EPSG:32749')
    s3 = compute_c3_pipeline_consistent(roads, buf_poly, mask_demo, tf, float(res_m), cfg['C3'])

    lc_arr = np.zeros((h_px, w_px), dtype=np.uint8)
    with rasterio.open(ROOT / 'data/processed/landcover/landcover-kandidat-c4.tif') as src:
        reproject(
            source=rasterio.band(src, 1), destination=lc_arr,
            src_transform=src.transform, src_crs=src.crs,
            dst_transform=tf, dst_crs=src.crs,
            resampling=Resampling.mode if res_m > 10 else Resampling.nearest,
            src_nodata=0, dst_nodata=0,
        )
    lc_map = {int(k): int(v['score']) for k, v in cfg['C4']['class_to_score'].items()}
    s4 = np.zeros((h_px, w_px), dtype=np.uint8)
    for k_c, sc in lc_map.items():
        s4[mask_demo & (lc_arr == k_c)] = sc

    inter = gpd.read_file(osm, layer='simpang').to_crs('EPSG:32749')
    im = inter[(inter['derajat'] >= 3) & inter.geometry.intersects(buf_poly)]
    d5, _ = cKDTree(np.column_stack([im.geometry.x, im.geometry.y])).query(pts, k=1)
    r5 = np.full((h_px, w_px), -9999.0, dtype=np.float32)
    r5[ys, xs] = d5
    s5 = _apply_rules(r5, cfg['C5']['rules'], mask_demo)

    scored = {'C1': s1, 'C2': s2, 'C3': s3, 'C4': s4, 'C5': s5}
    valid = mask_demo.copy()
    for a in scored.values():
        valid &= (a >= 1) & (a <= 5)

    # 4. Weighted Product S & V + scale-invariant locked S-threshold classification
    log_s = np.zeros((h_px, w_px), dtype=np.float64)
    for c, a in scored.items():
        log_s += new_w[c] * np.log(np.where(valid, a.astype(np.float64), 1.0))
    S = np.where(valid, np.exp(log_s), np.nan)
    V = np.where(valid, S / float(np.nansum(S)), np.nan)

    # Classify using baseline S thresholds (invariant to grid size n, equivalent to baseline V thresholds on 10m!)
    cls_demo = np.zeros((h_px, w_px), dtype=np.uint8)
    cls_demo[valid & (S < t1_S_locked)] = 1
    cls_demo[valid & (S >= t1_S_locked) & (S < t2_S_locked)] = 2
    cls_demo[valid & (S >= t2_S_locked)] = 3

    # 5. Global Moran's I under requested spatial weights (queen / rook / knn)
    vy, vx = np.where(valid)
    v_vec = V[vy, vx]
    if spatial_weights.lower() in ('queen', 'rook'):
        w_obj = build_grid_contiguity(vy, vx, mode=spatial_weights.lower())
    else:
        vpts = np.column_stack([tf.c + (vx + 0.5) * tf.a, tf.f + (vy + 0.5) * tf.e])
        w_obj = build_knn_weights(vpts, k=int(knn_k))
    moran = compute_global_moran(v_vec, w_obj.w_row, permutations=int(permutations), seed=42)

    # 6. Align demo class map to canonical 10m baseline WP-AHP & compute % changed
    with rasterio.open(ROOT / 'data/processed/wp/ahp/wp-ahp-class.tif') as src:
        grp_cls = src.read(1)
        g_tf = src.transform
        g_crs = src.crs
        g_ext = [src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top]
    if res_m == 10:
        demo_aligned = cls_demo
    else:
        demo_aligned = np.zeros_like(grp_cls)
        reproject(
            source=cls_demo, destination=demo_aligned,
            src_transform=tf, src_crs=g_crs,
            dst_transform=g_tf, dst_crs=g_crs,
            resampling=Resampling.nearest, src_nodata=0, dst_nodata=0,
        )
    joint = (grp_cls > 0) & (demo_aligned > 0)
    n_comp = int(joint.sum())
    n_diff = int(np.sum((grp_cls != demo_aligned) & joint))
    pct_diff = round(100.0 * n_diff / max(1, n_comp), 2)

    # 7. Save side-by-side PNG comparison
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.2), dpi=180)
    cmap = ListedColormap(['#d73027', '#fee08b', '#1a9850'])
    norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5], 3)
    axes[0].imshow(np.ma.masked_where(grp_cls == 0, grp_cls), cmap=cmap, norm=norm, extent=g_ext, origin='upper', interpolation='nearest')
    axes[0].set_title('Baseline Kelompok WP-AHP (10 m)', fontsize=9.5, fontweight='bold')
    axes[1].imshow(np.ma.masked_where(demo_aligned == 0, demo_aligned), cmap=cmap, norm=norm, extent=g_ext, origin='upper', interpolation='nearest')
    axes[1].set_title(f'Demo ({weight_criterion}{weight_delta_pct:+.0f}%, {res_m} m, buf {buffer_m} m)', fontsize=9.5, fontweight='bold')
    diff_vis = np.where(joint, (grp_cls != demo_aligned).astype(np.uint8), 255)
    axes[2].imshow(np.ma.masked_where(diff_vis == 255, diff_vis), cmap=ListedColormap(['#e2e8f0', '#7c3aed']), norm=BoundaryNorm([-0.5, 0.5, 1.5], 2), extent=g_ext, origin='upper', interpolation='nearest')
    axes[2].set_title(f'Perbedaan Kelas ({pct_diff:.2f}% Berubah)\nMoran I ({spatial_weights}) = {moran["moran_i"]:.4f}', fontsize=9.5, fontweight='bold')
    for ax in axes:
        kel.boundary.plot(ax=ax, color='#1e293b', linewidth=0.55)
        ax.tick_params(labelsize=7)
    fig.legend(handles=[
        Patch(facecolor='#d73027', label='Rendah'),
        Patch(facecolor='#fee08b', label='Sedang'),
        Patch(facecolor='#1a9850', label='Tinggi'),
        Patch(facecolor='#7c3aed', label='Berubah Kelas'),
    ], loc='lower center', ncol=4, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=[0, 0.06, 1, 0.98])
    png_path = out_dir / 'perbandingan_demo_vs_baseline.png'
    fig.savefig(png_path, dpi=180)
    plt.close(fig)

    elapsed = round(time.perf_counter() - t0, 2)
    changed_params = []
    if abs(weight_delta_pct) > 0:
        changed_params.append(f'bobot {weight_criterion} ({weight_delta_pct:+.0f}%)')
    if res_m != 10:
        changed_params.append(f'resolusi {res_m} m')
    if buffer_m != 0:
        changed_params.append(f'buffer {buffer_m} m')
    result = {
        'run_id': run_id,
        'output_dir': out_dir.relative_to(ROOT).as_posix(),
        'elapsed_seconds': elapsed,
        'overwrote_final_research_data': False,
        'c3_method': 'pipeline_consistent_raster_edt_with_hierarchy_penalty (identik c3_road_access.py)',
        'classification_threshold_method': f'locked_baseline_S_equiv (t1_S={t1_S_locked:.6f}, t2_S={t2_S_locked:.6f}) — invarian terhadap jumlah sel grid',
        'interaction_note': (
            f'Perubahan kelas ({pct_diff:.2f}%) merupakan efek gabungan parameter yang diubah ({", ".join(changed_params) or "baseline"}) '
            'dan tidak boleh diatribusikan ke satu parameter tunggal apabila lebih dari satu parameter diubah sekaligus.'
        ),
        'parameters': {
            'weight_criterion': weight_criterion,
            'weight_delta_pct': weight_delta_pct,
            'weights_new': {k: round(v, 6) for k, v in new_w.items()},
            'buffer_m': buffer_m,
            'resolution_m': res_m,
            'spatial_weights': spatial_weights,
            'knn_k': knn_k if spatial_weights.lower() == 'knn' else None,
        },
        'valid_cells_demo_grid': int(valid.sum()),
        'class_pct_demo': {
            'Rendah': round(100.0 * float(np.sum((cls_demo == 1) & valid)) / int(valid.sum()), 2),
            'Sedang': round(100.0 * float(np.sum((cls_demo == 2) & valid)) / int(valid.sum()), 2),
            'Tinggi': round(100.0 * float(np.sum((cls_demo == 3) & valid)) / int(valid.sum()), 2),
        },
        'comparison_vs_baseline_10m': {
            'compared_pixels': n_comp,
            'changed_pixels': n_diff,
            'changed_pct': pct_diff,
        },
        'moran_demo': {
            'moran_i': round(moran['moran_i'], 6),
            'z_score': round(moran['z_score_randomization'], 2),
            'p_perm': moran['p_value_permutation_two_sided'],
        },
        'comparison_png': png_path.relative_to(ROOT).as_posix(),
    }
    (out_dir / 'demo_summary.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description='Demonstrasi Live Perubahan Parameter Dosen (Output Terisolasi)')
    ap.add_argument('--weight-criterion', default='C1', choices=['C1', 'C2', 'C3', 'C4', 'C5'])
    ap.add_argument('--weight-delta', type=float, default=20.0, help='Perubahan bobot dalam persen, misal +20, 0, atau -30')
    ap.add_argument('--buffer-m', type=int, default=150, help='Jarak buffer sekitar Klojen dalam meter (0 = batas kecamatan)')
    ap.add_argument('--resolution-m', type=int, default=20, choices=[10, 20, 30], help='Resolusi raster demo (10/20/30 m)')
    ap.add_argument('--spatial-weights', default='queen', choices=['queen', 'rook', 'knn'])
    ap.add_argument('--knn-k', type=int, default=6)
    ap.add_argument('--permutations', type=int, default=199)
    args = ap.parse_args()
    run_demo(
        weight_criterion=args.weight_criterion,
        weight_delta_pct=args.weight_delta,
        buffer_m=args.buffer_m,
        resolution_m=args.resolution_m,
        spatial_weights=args.spatial_weights,
        knn_k=args.knn_k,
        permutations=args.permutations,
    )


if __name__ == '__main__':
    main()
