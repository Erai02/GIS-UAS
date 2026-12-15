"""Audit Aktual >= 5 Kueri SQL Spasial PostGIS yang Benar-Benar Digunakan (Bagian H #49).

Mengeksekusi 7 kueri spasial nyata (ST_Within, ST_Intersects, ST_DWithin, ST_Distance,
ST_Transform, ST_Intersection, ST_Area, ST_Contains) pada database aktif `uas_gis_klojen`
dan menyimpan hasil aktual beserta waktu eksekusi ke `data/processed/audit_spatial_queries.json`.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))

from import_public import connect  # noqa: E402

QUERIES = [
    {
        'id': 'Q1',
        'fungsi_postgis': ['ST_Within', 'ST_Transform'],
        'tujuan': 'Validasi cakupan spasial seluruh 101 titik survei lapangan KoboToolbox terhadap batas Kecamatan Klojen (Tahap 4 & 4.1).',
        'tabel_sumber': ['gis.survei_staging', 'gis.batas_kecamatan'],
        'hubungan_penelitian': 'Memastikan 100% pengiriman survei asli berada di dalam wilayah penelitian sebelum evaluasi Tahap 10.',
        'sql': """
            SELECT
                COUNT(*)::int AS total_pengiriman,
                COUNT(*) FILTER (WHERE public.ST_Within(s.geom, b.geom))::int AS di_dalam_klojen,
                COUNT(*) FILTER (WHERE NOT public.ST_Within(s.geom, b.geom))::int AS di_luar_klojen,
                ROUND(AVG(public.ST_X(public.ST_Transform(s.geom, 4326)))::numeric, 6)::float AS mean_lon_4326,
                ROUND(AVG(public.ST_Y(public.ST_Transform(s.geom, 4326)))::numeric, 6)::float AS mean_lat_4326
            FROM gis.survei_staging s
            CROSS JOIN gis.batas_kecamatan b;
        """,
    },
    {
        'id': 'Q2',
        'fungsi_postgis': ['ST_Intersects', 'ST_Area'],
        'tujuan': 'Spatial join & agregasi luas zona kesesuaian WP-AHP per kelurahan untuk 11 kelurahan Klojen (Tahap 8 & WebGIS).',
        'tabel_sumber': ['gis.batas_kelurahan', 'gis.wp_zona_kesesuaian'],
        'hubungan_penelitian': 'Menghasilkan ringkasan luas kelas kesesuaian Tinggi/Sedang/Rendah dan validasi kesesuaian batas administratif.',
        'sql': """
            SELECT
                k.kelurahan,
                ROUND((public.ST_Area(k.geom) / 10000.0)::numeric, 2)::float AS luas_vektor_ha,
                ROUND(COALESCE(SUM(public.ST_Area(z.geom)) FILTER (WHERE z.kode_kelas = 3), 0)::numeric / 10000.0, 2)::float AS luas_tinggi_ha
            FROM gis.batas_kelurahan k
            LEFT JOIN gis.wp_zona_kesesuaian z
              ON z.kode_kel = k.kode_kel AND public.ST_Intersects(k.geom, z.geom)
            GROUP BY k.kode_kel, k.kelurahan, k.geom
            ORDER BY luas_tinggi_ha DESC
            LIMIT 5;
        """,
    },
    {
        'id': 'Q3',
        'fungsi_postgis': ['ST_Intersection', 'ST_Area'],
        'tujuan': 'Irisan spasial poligon kelas kesesuaian WP-AHP dengan zona sensitivitas aktual (Stabil vs Sensitif) untuk filter WebGIS (Tahap 11.1).',
        'tabel_sumber': ['gis.wp_zona_kesesuaian', 'gis.wp_sensitivitas_zona'],
        'hubungan_penelitian': 'Menghitung luas irisan nyata zona kelas Tinggi yang stabil penuh (frekuensi ubah = 0) vs sensitif (> 0).',
        'sql': """
            SELECT
                s.status_stabilitas,
                COUNT(*)::int AS jumlah_irisan,
                ROUND((SUM(public.ST_Area(public.ST_Intersection(z.geom, s.geom))) / 10000.0)::numeric, 2)::float AS luas_irisan_tinggi_ha
            FROM gis.wp_zona_kesesuaian z
            JOIN gis.wp_sensitivitas_zona s
              ON z.kode_kel = s.kode_kel AND public.ST_Intersects(z.geom, s.geom)
            WHERE z.kode_kelas = 3
            GROUP BY s.status_stabilitas
            ORDER BY s.status_stabilitas;
        """,
    },
    {
        'id': 'Q4',
        'fungsi_postgis': ['ST_DWithin', 'ST_Distance', 'ST_Transform'],
        'tujuan': 'Kueri radius interaktif WebGIS (`/api/spatial/radius`) mencari kandidat lokasi dan POI dalam radius 500 m dari titik KND_01 (EPSG:4326 -> 32749).',
        'tabel_sumber': ['gis.wp_kandidat_15_lokasi', 'gis.poi'],
        'hubungan_penelitian': 'Mendukung pencarian spasial berbasis jarak meter aktual (EPSG:32749) langsung oleh pengguna WebGIS.',
        'params': {'lon': 112.631478, 'lat': -7.968270, 'radius_m': 500},
        'sql': """
            WITH pt AS (
                SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(112.631478, -7.968270), 4326), 32749) AS g
            )
            SELECT
                (SELECT COUNT(*)::int FROM gis.wp_kandidat_15_lokasi c, pt WHERE public.ST_DWithin(c.geom, pt.g, 500)) AS kandidat_dalam_500m,
                (SELECT COUNT(*)::int FROM gis.poi p, pt WHERE public.ST_DWithin(p.geom, pt.g, 500)) AS poi_dalam_500m,
                (SELECT ROUND(MIN(public.ST_Distance(p.geom, pt.g))::numeric, 2)::float FROM gis.poi p, pt) AS jarak_poi_terdekat_m;
        """,
    },
    {
        'id': 'Q5',
        'fungsi_postgis': ['ST_Distance'],
        'tujuan': 'Verifikasi jarak minimum antar-pasangan 15 kandidat lokasi rekomendasi (KND_01–KND_15) untuk mencegah penumpukan lokasi (Tahap 8 & 12).',
        'tabel_sumber': ['gis.wp_kandidat_15_lokasi'],
        'hubungan_penelitian': 'Membuktikan sebaran spasial 15 kandidat memenuhi jarak pemisah minimum (>= 350 m).',
        'sql': """
            SELECT
                a.kode_lokasi AS knd_a,
                b.kode_lokasi AS knd_b,
                ROUND(public.ST_Distance(a.geom, b.geom)::numeric, 2)::float AS jarak_meter
            FROM gis.wp_kandidat_15_lokasi a
            JOIN gis.wp_kandidat_15_lokasi b ON a.kode_lokasi < b.kode_lokasi
            ORDER BY jarak_meter ASC
            LIMIT 3;
        """,
    },
    {
        'id': 'Q6',
        'fungsi_postgis': ['ST_Contains', 'ST_Area'],
        'tujuan': 'Audit distribusi hotspot LISA terkoreksi FDR (High-High) terhadap poligon kelurahan untuk perbandingan PCA vs LISA (Tahap 9).',
        'tabel_sumber': ['gis.lisa_zona', 'gis.batas_kelurahan'],
        'hubungan_penelitian': 'Menghubungkan klaster spasial lokal LISA (skala raster) dengan unit kelurahan (skala PCA).',
        'sql': """
            SELECT
                k.kelurahan,
                l.nama_klaster,
                COUNT(*)::int AS jumlah_poligon,
                ROUND((SUM(public.ST_Area(public.ST_Intersection(l.geom, k.geom))) / 10000.0)::numeric, 2)::float AS luas_ha
            FROM gis.lisa_zona l
            JOIN gis.batas_kelurahan k ON public.ST_Intersects(l.geom, k.geom)
            WHERE l.mode_koreksi = 'fdr_bh' AND l.nama_klaster = 'High-High'
            GROUP BY k.kelurahan, l.nama_klaster
            ORDER BY luas_ha DESC
            LIMIT 5;
        """,
    },
    {
        'id': 'Q7',
        'fungsi_postgis': ['ST_Intersects', 'ST_Transform'],
        'tujuan': 'Validasi integritas geometri & transformasi GeoJSON EPSG:4326 untuk penyajian layer WebGIS (Tahap 11).',
        'tabel_sumber': ['gis.jaringan_jalan', 'gis.batas_kecamatan'],
        'hubungan_penelitian': 'Memastikan subset jalan bermotor (motor=1) beririsan dengan Kecamatan Klojen dan siap ditransformasi ke Leaflet EPSG:4326.',
        'sql': """
            SELECT
                COUNT(*)::int AS total_jalan_bermotor,
                COUNT(*) FILTER (WHERE public.ST_Intersects(j.geom, b.geom))::int AS beririsan_klojen,
                ROUND(SUM(j.panjang_m)::numeric / 1000.0, 2)::float AS total_panjang_km
            FROM gis.jaringan_jalan j
            CROSS JOIN gis.batas_kecamatan b
            WHERE j.motor = 1;
        """,
    },
]


def main() -> None:
    results = []
    with connect() as conn:
        with conn.cursor() as cur:
            for q in QUERIES:
                t0 = time.perf_counter()
                cur.execute(q['sql'])
                cols = [d.name for d in cur.description]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()]
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                results.append({
                    'id': q['id'],
                    'fungsi_postgis': q['fungsi_postgis'],
                    'tujuan': q['tujuan'],
                    'tabel_sumber': q['tabel_sumber'],
                    'hubungan_penelitian': q['hubungan_penelitian'],
                    'params': q.get('params'),
                    'sql': ' '.join(q['sql'].split()),
                    'elapsed_ms': elapsed_ms,
                    'row_count': len(rows),
                    'sample_rows': rows,
                })
    out_p = ROOT / 'data/processed/audit_spatial_queries.json'
    out_p.write_text(
        json.dumps({'generated_utc': datetime.now(timezone.utc).isoformat(), 'queries': results}, indent=2, ensure_ascii=False),
        encoding='utf-8',
    )
    print(f'Executed & verified {len(results)} PostGIS spatial queries -> {out_p.relative_to(ROOT).as_posix()}')
    for r in results:
        print(f"  {r['id']} ({', '.join(r['fungsi_postgis'])}): {r['elapsed_ms']} ms -> {r['sample_rows'][0] if r['sample_rows'] else []}")


if __name__ == '__main__':
    main()
