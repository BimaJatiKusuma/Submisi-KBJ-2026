-- Baseline schema for db-source (database sdm). Re-applied by the harness on every reset.
DROP TABLE IF EXISTS pegawai;

CREATE TABLE pegawai (
    id            bigserial    PRIMARY KEY,
    event_id      uuid         NOT NULL UNIQUE,
    nip           varchar(18)  NOT NULL,
    nama          varchar(100) NOT NULL,
    unit_kerja    varchar(100) NOT NULL,
    gaji_pokok    bigint       NOT NULL,
    tanggal_masuk date         NOT NULL,
    created_at    timestamp(0) NULL,
    updated_at    timestamp(0) NULL
);
