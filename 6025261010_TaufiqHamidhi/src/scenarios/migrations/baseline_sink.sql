-- Baseline schema for db-sink (database sdm_replika). Re-applied by the harness on every reset.
-- Data columns are nullable on purpose (permissive replica, see DECISIONS.md 2026-11-04).
DROP TABLE IF EXISTS pegawai_replika;

CREATE TABLE pegawai_replika (
    id            bigint       PRIMARY KEY,
    event_id      uuid         NOT NULL UNIQUE,
    nip           varchar(18)  NULL,
    nama          varchar(100) NULL,
    unit_kerja    varchar(100) NULL,
    gaji_pokok    bigint       NULL,
    tanggal_masuk date         NULL,
    created_at    timestamp(0) NULL,
    updated_at    timestamp(0) NULL,
    consumed_at   timestamp(3) NULL
);
