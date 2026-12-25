DROP TABLE IF EXISTS formal_educations;
DROP TABLE IF EXISTS lecturers;

CREATE TABLE lecturers (
    id VARCHAR(36) PRIMARY KEY,
    id_sdm VARCHAR(50) NOT NULL UNIQUE,
    nama_sdm VARCHAR(150) NOT NULL,
    nidn VARCHAR(20) NOT NULL UNIQUE,
    nip VARCHAR(30) NOT NULL UNIQUE,
    nama_status_aktif VARCHAR(50) NOT NULL DEFAULT 'Aktif',
    nama_status_pegawai VARCHAR(50) NOT NULL DEFAULT 'PNS',
    jenis_sdm VARCHAR(50) NOT NULL DEFAULT 'Dosen',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_lecturers_id_sdm ON lecturers(id_sdm);
CREATE INDEX idx_lecturers_nidn ON lecturers(nidn);

CREATE TABLE formal_educations (
    id VARCHAR(36) PRIMARY KEY,
    lecturer_id VARCHAR(36) NOT NULL REFERENCES lecturers(id) ON DELETE CASCADE,
    jenjang_pendidikan VARCHAR(20) NOT NULL,
    gelar_akademik VARCHAR(50) NOT NULL,
    bidang_studi VARCHAR(100) NOT NULL,
    nama_perguruan_tinggi VARCHAR(150) NOT NULL,
    tahun_lulus INT NOT NULL
);

CREATE INDEX idx_formal_educations_lecturer_id ON formal_educations(lecturer_id);
