"""Integrasi hasil validasi multidimensi Tahap 4.1 ke PostGIS (additive, tidak merusak Tahap 3/4).

Membuat / memperbarui:
- gis.survei_keputusan_manual (dipertahankan lintas rerun)
- gis.survei_keputusan_audit (dipertahankan lintas rerun)
- gis.survei_validasi_t41 (tabel validasi multidimensi per UUID dengan indeks GiST & btree)
- gis.survei_kandidat_wp_t41 (view kandidat evaluasi WP berbasis BIG)
- gis.survei_kandidat_uji_citra_t41 (view kandidat pengujian klasifikasi citra independen)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))
from import_public import connect  # noqa: E402

SURVEY_DIR = ROOT / 'data/processed/survey'
DS_A = SURVEY_DIR / 'datasets-tahap4-1/dataset-A-seluruh-pengiriman.csv'


def to_bool(v: str) -> bool:
    return str(v).strip().lower() == 'true'


def to_float_or_none(v: str) -> float | None:
    s = str(v).strip()
    return float(s) if s not in ('', 'None', 'nan') else None


def sync_tahap4_1(dry_run: bool = False) -> dict[str, int]:
    if not DS_A.is_file():
        raise FileNotFoundError(f'Dataset Tahap 4.1 belum tersedia: {DS_A}; jalankan analysis/survey/tahap4_1.py dahulu.')

    with DS_A.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '5s'")
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.survei_keputusan_manual (
                    uuid uuid PRIMARY KEY,
                    dataset_sha256 text NOT NULL,
                    status_foto_manusia text,
                    konfirmasi_identitas text,
                    konfirmasi_tanggal text,
                    keputusan_kelurahan text,
                    konfirmasi_tutupan_lahan text,
                    keputusan_petugas text NOT NULL,
                    bukti_pendukung text NOT NULL,
                    petugas text NOT NULL,
                    tanggal_verifikasi date,
                    catatan_pemeriksaan text,
                    sumber_keputusan text NOT NULL DEFAULT 'konfirmasi_manusia',
                    sumber_file_sha256 text NOT NULL,
                    diperbarui_utc timestamptz NOT NULL DEFAULT now()
                )
            ''')
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.survei_keputusan_audit (
                    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    uuid uuid NOT NULL,
                    waktu_utc timestamptz NOT NULL DEFAULT now(),
                    aksi text NOT NULL,
                    nilai_sebelum jsonb,
                    nilai_sesudah jsonb NOT NULL,
                    petugas text NOT NULL,
                    bukti_pendukung text NOT NULL,
                    sumber_file text NOT NULL,
                    sumber_file_sha256 text NOT NULL
                )
            ''')
            cur.execute('''
                CREATE TABLE IF NOT EXISTS gis.survei_validasi_t41 (
                    uuid uuid PRIMARY KEY,
                    baris integer NOT NULL UNIQUE,
                    kode text NOT NULL,
                    kode_usulan_koreksi text,
                    surveyor text NOT NULL CHECK (surveyor IN ('A','B','C','D')),
                    waktu timestamptz NOT NULL,
                    akurasi_m double precision NOT NULL CHECK (akurasi_m >= 0),
                    kualitas_gps text NOT NULL,
                    gps_sentuh_batas_kelurahan boolean NOT NULL,
                    gps_sentuh_batas_kecamatan boolean NOT NULL,
                    kelurahan_form text NOT NULL,
                    kelurahan_spasial text NOT NULL,
                    tutupan_asli text NOT NULL,
                    kesesuaian_asli text NOT NULL,
                    status_tahap4 text NOT NULL,
                    valid_struktur boolean NOT NULL,
                    valid_bukti_lapangan text NOT NULL,
                    valid_identitas_surveyor text NOT NULL,
                    valid_atribut_administrasi text NOT NULL,
                    layak_wp_ketat boolean NOT NULL,
                    layak_wp_inklusif boolean NOT NULL,
                    layak_uji_citra_tier1 boolean NOT NULL,
                    layak_uji_citra_tier2 boolean NOT NULL,
                    status_uji_citra text NOT NULL,
                    wc_homogeneity_3x3 double precision,
                    wc_homogeneity_gps double precision,
                    ocr_status text NOT NULL,
                    ai_visual_photo_status text NOT NULL,
                    ai_landcover_proposal text,
                    ai_landcover_confidence text,
                    human_keputusan_petugas text,
                    perlu_pemeriksaan_t41 boolean NOT NULL,
                    sumber_sha256 text NOT NULL,
                    geom public.geometry(Point, 32749) NOT NULL CHECK (NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
                )
            ''')
            cur.execute('CREATE INDEX IF NOT EXISTS survei_validasi_t41_geom_gix ON gis.survei_validasi_t41 USING gist (geom)')
            cur.execute('CREATE INDEX IF NOT EXISTS survei_validasi_t41_surveyor_idx ON gis.survei_validasi_t41 (surveyor)')
            cur.execute('CREATE INDEX IF NOT EXISTS survei_validasi_t41_status_idx ON gis.survei_validasi_t41 (valid_bukti_lapangan, layak_wp_inklusif, status_uji_citra)')

            cur.execute('DELETE FROM gis.survei_validasi_t41')
            sql_ins = '''
                INSERT INTO gis.survei_validasi_t41 (
                    uuid, baris, kode, kode_usulan_koreksi, surveyor, waktu, akurasi_m, kualitas_gps,
                    gps_sentuh_batas_kelurahan, gps_sentuh_batas_kecamatan, kelurahan_form, kelurahan_spasial,
                    tutupan_asli, kesesuaian_asli, status_tahap4, valid_struktur, valid_bukti_lapangan,
                    valid_identitas_surveyor, valid_atribut_administrasi, layak_wp_ketat, layak_wp_inklusif,
                    layak_uji_citra_tier1, layak_uji_citra_tier2, status_uji_citra, wc_homogeneity_3x3,
                    wc_homogeneity_gps, ocr_status, ai_visual_photo_status, ai_landcover_proposal,
                    ai_landcover_confidence, human_keputusan_petugas, perlu_pemeriksaan_t41, sumber_sha256, geom
                ) VALUES (
                    %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                    public.ST_SetSRID(public.ST_MakePoint(%s, %s), 32749)
                )
            '''
            params = [
                (
                    r['uuid'], int(r['baris']), r['kode'], r['kode_usulan_koreksi'] or None, r['surveyor'],
                    r['waktu'], float(r['akurasi']), r['kualitas_gps'],
                    to_bool(r['gps_sentuh_batas_kelurahan']), to_bool(r['gps_sentuh_batas_kecamatan']),
                    r['kelurahan_form'], r['kelurahan_spasial'], r['tutupan'], r['kesesuaian'],
                    r['status_tahap4'], to_bool(r['valid_struktur']), r['valid_bukti_lapangan'],
                    r['valid_identitas_surveyor'], r['valid_atribut_administrasi'],
                    to_bool(r['layak_wp_ketat']), to_bool(r['layak_wp_inklusif']),
                    to_bool(r['layak_uji_citra_tier1']), to_bool(r['layak_uji_citra_tier2']),
                    r['status_uji_citra'], to_float_or_none(r['wc_homogeneity_3x3']),
                    to_float_or_none(r['wc_homogeneity_gps']), r['ocr_status'], r['ai_visual_photo_status'],
                    r['ai_landcover_proposal'] or None, r['ai_landcover_confidence'] or None,
                    r['human_keputusan_petugas'] or None, to_bool(r['perlu_pemeriksaan_t41']),
                    r['sumber_sha256'], float(r['x_utm']), float(r['y_utm']),
                )
                for r in rows
            ]
            cur.executemany(sql_ins, params)

            cur.execute('''
                CREATE OR REPLACE VIEW gis.survei_kandidat_wp_t41 AS
                SELECT v.*, s.c1_m, s.c2_jiwa_km2, s.c3_m, s.c4_observasi, s.c5_m
                FROM gis.survei_validasi_t41 v
                JOIN gis.survei_staging s ON s.uuid = v.uuid::text
                WHERE v.layak_wp_inklusif IS TRUE
            ''')
            cur.execute('''
                CREATE OR REPLACE VIEW gis.survei_kandidat_uji_citra_t41 AS
                SELECT * FROM gis.survei_validasi_t41
                WHERE layak_uji_citra_tier2 IS TRUE
            ''')

            cur.execute('''
                SELECT count(*),
                       count(*) FILTER (WHERE valid_struktur),
                       count(*) FILTER (WHERE valid_bukti_lapangan = 'terverifikasi_manusia'),
                       count(*) FILTER (WHERE layak_wp_inklusif),
                       count(*) FILTER (WHERE layak_uji_citra_tier1),
                       count(*) FILTER (WHERE layak_uji_citra_tier2)
                FROM gis.survei_validasi_t41
            ''')
            c_all, c_str, c_hum, c_wp, c_f1, c_f2 = cur.fetchone()
            if dry_run:
                conn.rollback()
            else:
                conn.commit()

    out = {
        'mode': 'dry_run_rollback' if dry_run else 'applied',
        'total': c_all,
        'valid_struktur': c_str,
        'terverifikasi_manusia': c_hum,
        'kandidat_wp_inklusif': c_wp,
        'uji_citra_tier1': c_f1,
        'uji_citra_tier2': c_f2,
    }
    print(json.dumps(out, indent=2))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Integrasi validasi multidimensi Tahap 4.1 ke PostGIS')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    sync_tahap4_1(dry_run=args.dry_run)
