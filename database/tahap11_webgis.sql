-- Tahap 11 — Skema Database WebGIS (Masukan Masyarakat)
-- Additive & idempotent; tidak menghapus tabel Tahap 1–9.
-- Geometri Point EPSG:32749 (UTM Zone 49S, meter) dengan indeks spasial GiST.

CREATE TABLE IF NOT EXISTS gis.masukan_masyarakat (
    id                  SERIAL PRIMARY KEY,
    nama_pelapor        VARCHAR(80) NOT NULL DEFAULT 'Anonim',
    kategori            VARCHAR(60) NOT NULL CHECK (
                            kategori IN (
                                'Lokasi sulit diakses',
                                'Lokasi terlalu ramai',
                                'Tidak tersedia ruang berhenti',
                                'Lokasi kurang aman',
                                'Usulan titik jemput',
                                'Lainnya'
                            )
                        ),
    deskripsi           TEXT NOT NULL CHECK (char_length(trim(deskripsi)) >= 10 AND char_length(deskripsi) <= 1000),
    penilaian_kesesuaian VARCHAR(20) NULL CHECK (
                            penilaian_kesesuaian IS NULL OR
                            penilaian_kesesuaian IN ('Rendah', 'Sedang', 'Tinggi')
                        ),
    kelurahan           VARCHAR(80) NULL,
    lon_4326            DOUBLE PRECISION NOT NULL CHECK (lon_4326 BETWEEN 112.55 AND 112.70),
    lat_4326            DOUBLE PRECISION NOT NULL CHECK (lat_4326 BETWEEN -8.05 AND -7.90),
    status_moderasi     VARCHAR(30) NOT NULL DEFAULT 'menunggu_tinjauan' CHECK (
                            status_moderasi IN ('menunggu_tinjauan', 'ditinjau', 'diterima', 'ditolak')
                        ),
    is_test_record      BOOLEAN NOT NULL DEFAULT FALSE,
    catatan_moderasi    TEXT NULL,
    geom                geometry(Point, 32749) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_masukan_masyarakat_geom
    ON gis.masukan_masyarakat USING GIST (geom);

CREATE INDEX IF NOT EXISTS idx_masukan_masyarakat_status
    ON gis.masukan_masyarakat (status_moderasi, created_at DESC);

COMMENT ON TABLE gis.masukan_masyarakat IS
    'Masukan dan pengaduan masyarakat WebGIS Tahap 11 (EPSG:32749). Tidak otomatis mengubah bobot atau hasil WP penelitian.';
