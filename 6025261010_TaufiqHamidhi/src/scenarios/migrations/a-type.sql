-- a-type (V1a): bigint -> numeric(15,2); PDO then returns gaji_pokok as a string ("4500000.00").
ALTER TABLE pegawai ALTER COLUMN gaji_pokok TYPE numeric(15,2);
