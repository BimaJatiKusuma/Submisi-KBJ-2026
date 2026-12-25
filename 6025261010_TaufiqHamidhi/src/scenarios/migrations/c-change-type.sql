-- c-change-type (V1c): nip varchar(18) -> varchar(10). Existing 18-digit NIPs are truncated by
-- USING left(nip, 10) (user decision 2026-11-09); new 18-digit NIPs fail to insert.
ALTER TABLE pegawai_replika ALTER COLUMN nip TYPE varchar(10) USING left(nip, 10);
