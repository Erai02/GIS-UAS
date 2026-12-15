-- Tahap 12 — Skema Database Validasi 15 Lokasi Kandidat oleh Narasumber
-- Additive & idempotent; tidak mengisi jawaban narasumber secara otomatis.

CREATE TABLE IF NOT EXISTS gis.validasi_narasumber_15_lokasi (
    id                      SERIAL PRIMARY KEY,
    kode_narasumber         VARCHAR(40) NOT NULL,
    peran_narasumber        VARCHAR(80) NOT NULL DEFAULT 'Tidak disebutkan',
    tingkat_pengenalan      VARCHAR(50) NOT NULL DEFAULT 'Tidak disebutkan',
    kode_lokasi             VARCHAR(10) NOT NULL CHECK (kode_lokasi ~ '^KND_\d{2}$'),
    skor_aksesibilitas      SMALLINT NULL CHECK (skor_aksesibilitas IS NULL OR skor_aksesibilitas BETWEEN 1 AND 5),
    skor_kemudahan_temu     SMALLINT NULL CHECK (skor_kemudahan_temu IS NULL OR skor_kemudahan_temu BETWEEN 1 AND 5),
    skor_ruang_berhenti     SMALLINT NULL CHECK (skor_ruang_berhenti IS NULL OR skor_ruang_berhenti BETWEEN 1 AND 5),
    skor_minim_gangguan     SMALLINT NULL CHECK (skor_minim_gangguan IS NULL OR skor_minim_gangguan BETWEEN 1 AND 5),
    skor_kesesuaian_total   SMALLINT NULL CHECK (skor_kesesuaian_total IS NULL OR skor_kesesuaian_total BETWEEN 1 AND 5),
    keputusan               VARCHAR(30) NOT NULL CHECK (
                                keputusan IN ('Layak', 'Layak dengan Catatan', 'Tidak Layak', 'Perlu Cek Lapangan', 'Tidak Dapat Menilai')
                            ),
    catatan                 TEXT NULL,
    sumber_impor            VARCHAR(120) NOT NULL,
    tanggal_penilaian       DATE NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (kode_narasumber, kode_lokasi)
);

-- Additive upgrade jika tabel sudah dibuat sebelum finalisasi
ALTER TABLE gis.validasi_narasumber_15_lokasi
    ADD COLUMN IF NOT EXISTS tingkat_pengenalan VARCHAR(50) NOT NULL DEFAULT 'Tidak disebutkan',
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE gis.validasi_narasumber_15_lokasi
    ALTER COLUMN skor_aksesibilitas DROP NOT NULL,
    ALTER COLUMN skor_kemudahan_temu DROP NOT NULL,
    ALTER COLUMN skor_ruang_berhenti DROP NOT NULL,
    ALTER COLUMN skor_minim_gangguan DROP NOT NULL,
    ALTER COLUMN skor_kesesuaian_total DROP NOT NULL;

ALTER TABLE gis.validasi_narasumber_15_lokasi
    DROP CONSTRAINT IF EXISTS validasi_narasumber_15_lokasi_keputusan_check;

ALTER TABLE gis.validasi_narasumber_15_lokasi
    ADD CONSTRAINT validasi_narasumber_15_lokasi_keputusan_check
    CHECK (keputusan IN ('Layak', 'Layak dengan Catatan', 'Tidak Layak', 'Perlu Cek Lapangan', 'Tidak Dapat Menilai'));

CREATE INDEX IF NOT EXISTS idx_validasi_narasumber_kode_lokasi
    ON gis.validasi_narasumber_15_lokasi (kode_lokasi);

-- Audit trail perubahan jawaban narasumber (tidak menimpa diam-diam)
CREATE TABLE IF NOT EXISTS gis.validasi_narasumber_audit (
    audit_id            SERIAL PRIMARY KEY,
    kode_narasumber     VARCHAR(40) NOT NULL,
    kode_lokasi         VARCHAR(10) NOT NULL,
    aksi                VARCHAR(20) NOT NULL CHECK (aksi IN ('INSERT', 'UPDATE')),
    nilai_lama_json     JSONB NULL,
    nilai_baru_json     JSONB NOT NULL,
    sumber_impor        VARCHAR(120) NOT NULL,
    dicatat_pada        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Ringkasan internal penelitian (memuat catatan agregat untuk analisis internal)
CREATE TABLE IF NOT EXISTS gis.validasi_narasumber_ringkasan (
    kode_lokasi                 VARCHAR(10) PRIMARY KEY,
    jumlah_narasumber           INTEGER NOT NULL DEFAULT 0,
    jumlah_tidak_dapat_menilai  INTEGER NOT NULL DEFAULT 0,
    mean_aksesibilitas          DOUBLE PRECISION NULL,
    mean_kemudahan_temu         DOUBLE PRECISION NULL,
    mean_ruang_berhenti         DOUBLE PRECISION NULL,
    mean_minim_gangguan         DOUBLE PRECISION NULL,
    mean_kesesuaian_total       DOUBLE PRECISION NULL,
    persen_setuju_layak         DOUBLE PRECISION NULL,
    jumlah_layak                INTEGER NOT NULL DEFAULT 0,
    jumlah_layak_catatan        INTEGER NOT NULL DEFAULT 0,
    jumlah_tidak_layak          INTEGER NOT NULL DEFAULT 0,
    jumlah_perlu_cek            INTEGER NOT NULL DEFAULT 0,
    status_validasi_aktual      TEXT NOT NULL DEFAULT 'kandidat_awal_menunggu_penilaian_narasumber_tahap12',
    ringkasan_catatan           TEXT NULL,
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE gis.validasi_narasumber_ringkasan
    ADD COLUMN IF NOT EXISTS jumlah_tidak_dapat_menilai INTEGER NOT NULL DEFAULT 0;

-- Tabel agregat PUBLIK WebGIS (ZERO catatan bebas / ZERO identitas narasumber)
CREATE TABLE IF NOT EXISTS gis.validasi_narasumber_publik (
    kode_lokasi                 VARCHAR(10) PRIMARY KEY,
    jumlah_narasumber           INTEGER NOT NULL DEFAULT 0,
    jumlah_tidak_dapat_menilai  INTEGER NOT NULL DEFAULT 0,
    mean_aksesibilitas          DOUBLE PRECISION NULL,
    mean_kemudahan_temu         DOUBLE PRECISION NULL,
    mean_ruang_berhenti         DOUBLE PRECISION NULL,
    mean_minim_gangguan         DOUBLE PRECISION NULL,
    mean_kesesuaian_total       DOUBLE PRECISION NULL,
    persen_setuju_layak         DOUBLE PRECISION NULL,
    jumlah_layak                INTEGER NOT NULL DEFAULT 0,
    jumlah_layak_catatan        INTEGER NOT NULL DEFAULT 0,
    jumlah_tidak_layak          INTEGER NOT NULL DEFAULT 0,
    jumlah_perlu_cek            INTEGER NOT NULL DEFAULT 0,
    status_validasi_aktual      TEXT NOT NULL DEFAULT 'kandidat_awal_menunggu_penilaian_narasumber_tahap12',
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
