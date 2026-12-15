"""Pembuat laporan run privat di reports/tahap6, reports/tahap7, dan reports/tahap8."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def generate_reports() -> list[Path]:
    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    crit = json.loads((ROOT / 'data/processed/criteria/criteria_manifest.json').read_text(encoding='utf-8'))
    w = json.loads((ROOT / 'data/processed/weights/weights_summary.json').read_text(encoding='utf-8'))
    calc = json.loads((ROOT / 'data/processed/wp/wp_calculation_manifest.json').read_text(encoding='utf-8'))
    cls = json.loads((ROOT / 'data/processed/wp/wp_classification_manifest.json').read_text(encoding='utf-8'))
    sens = json.loads((ROOT / 'data/processed/wp/sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))
    comp = json.loads((ROOT / 'data/processed/wp/comparison/wp_comparison_manifest.json').read_text(encoding='utf-8'))
    qgis = json.loads((ROOT / 'data/processed/wp/qa-qgis-tahap8.json').read_text(encoding='utf-8'))

    created = []
    for folder, name, text in [
        (
            ROOT / 'reports/tahap6',
            f'tahap6_{ts}.md',
            f"# Laporan Run Tahap 6 ({ts})\n\n"
            f"- Grid kanonis: `{crit['grid']['height']}×{crit['grid']['width']}`, `{crit['grid']['crs']}`, `10 m`, piksel valid `{crit['grid']['valid_pixels']}` (`{crit['grid']['valid_area_ha']} ha`).\n"
            f"- Konfigurasi: `{crit['config_version']}` (`SHA256={crit['config_sha256'][:16]}...`).\n"
            f"- C1 POIs={crit['criteria']['C1']['pois_used']}, C2 kelurahan=11, C3 jalan bermotor={crit['criteria']['C3']['roads_used']}, C4 model=`{crit['criteria']['C4']['source_model_version']}`, C5 persimpangan={crit['criteria']['C5']['intersections_used']}.\n",
        ),
        (
            ROOT / 'reports/tahap7',
            f'tahap7_{ts}.md',
            f"# Laporan Run Tahap 7 ({ts})\n\n"
            f"- AHP CR gabungan: `{w['ahp']['cr']:.6f}` (`< 0.10`, baseline operasional sementara).\n"
            f"- Bobot AHP: `{ {k: round(v, 6) for k, v in w['ahp']['weights'].items()} }`\n"
            f"- Bobot Entropy (`N=87.421`): `{ {k: round(v, 6) for k, v in w['entropy']['weights'].items()} }`\n"
            f"- Korelasi rank Spearman: `{w['rank_correlation']['spearman_rho']:+.4f}` · Selisih terbesar: `{w['largest_difference']['kode']}`.\n",
        ),
        (
            ROOT / 'reports/tahap8',
            f'tahap8_{ts}.md',
            f"# Laporan Run Tahap 8 ({ts})\n\n"
            f"- WP-AHP: `S=[{calc['scenarios']['ahp']['S_stats']['min']:.4f}, {calc['scenarios']['ahp']['S_stats']['max']:.4f}]`, `sum(V)={calc['scenarios']['ahp']['V_stats']['sum']:.15f}`.\n"
            f"- Kelas WP-AHP (Equal Interval): Rendah=`{cls['wp_ahp']['stats']['1']['area_ha']} ha ({cls['wp_ahp']['stats']['1']['pct']}%)`, Sedang=`{cls['wp_ahp']['stats']['2']['area_ha']} ha ({cls['wp_ahp']['stats']['2']['pct']}%)`, Tinggi=`{cls['wp_ahp']['stats']['3']['area_ha']} ha ({cls['wp_ahp']['stats']['3']['pct']}%)`.\n"
            f"- Perbandingan AHP vs Entropy: sama=`{comp['same_class_pct']}%`, berubah=`{comp['changed_class_pct']}%`, Pearson `r={comp['v_correlation']['pearson_r']}`.\n"
            f"- Sensitivitas 10 skenario: paling sensitif=`{sens['most_sensitive_criterion']}`, sel stabil 0/10=`{sens['aggregate_frequency']['never_changed_pct']}%`, zona Tinggi stabil=`{sens['aggregate_frequency']['stable_high_area_ha']} ha`.\n"
            f"- QGIS Tahap 8: `{qgis['project']}` (`{qgis['total_groups']}` grup, `{qgis['total_layers']}` layer valid).\n",
        ),
    ]:
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / name
        p.write_text(text, encoding='utf-8')
        created.append(p)
        print(f'Laporan tersimpan: {p.relative_to(ROOT)}')
    return created


if __name__ == '__main__':
    generate_reports()
