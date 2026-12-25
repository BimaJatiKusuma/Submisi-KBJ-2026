-- c-add-notnull (V1c): new NOT NULL column without default. The table already holds warm-up rows,
-- so existing rows are filled with '' and the default is dropped right away (user decision
-- 2026-11-09): new inserts without email are rejected. One simple query = one transaction.
ALTER TABLE pegawai_replika ADD COLUMN email varchar(100) NOT NULL DEFAULT '';
ALTER TABLE pegawai_replika ALTER COLUMN email DROP DEFAULT;
