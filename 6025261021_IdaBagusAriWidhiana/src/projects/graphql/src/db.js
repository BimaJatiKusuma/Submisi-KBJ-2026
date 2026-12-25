import pkg from 'pg';
import DataLoader from 'dataloader';

const { Pool } = pkg;

export const pool = new Pool({
  host: process.env.DB_HOST || 'localhost',
  port: parseInt(process.env.DB_PORT || '5436', 10),
  user: process.env.DB_USER || 'kbj_user',
  password: process.env.DB_PASSWORD || 'kbj_password',
  database: process.env.DB_NAME || 'sister_db',
  max: 50,
  idleTimeoutMillis: 30000,
  connectionTimeoutMillis: 5000,
});

export async function getLecturersFlat(limit = 100, offset = 0) {
  const query = `
    SELECT id, id_sdm, nama_sdm, nidn, nip, nama_status_aktif, nama_status_pegawai, jenis_sdm
    FROM lecturers
    ORDER BY id ASC
    LIMIT $1 OFFSET $2;
  `;
  const result = await pool.query(query, [limit, offset]);
  return result.rows;
}

export async function getLecturerByIdFlat(id) {
  const query = `
    SELECT id, id_sdm, nama_sdm, nidn, nip, nama_status_aktif, nama_status_pegawai, jenis_sdm
    FROM lecturers
    WHERE id = $1;
  `;
  const result = await pool.query(query, [id]);
  return result.rows[0] || null;
}

export async function getEducationsByLecturerIds(lecturerIds) {
  if (!lecturerIds || lecturerIds.length === 0) return [];
  const query = `
    SELECT id, lecturer_id, jenjang_pendidikan, gelar_akademik, bidang_studi, nama_perguruan_tinggi, tahun_lulus
    FROM formal_educations
    WHERE lecturer_id = ANY($1)
    ORDER BY tahun_lulus ASC;
  `;
  const result = await pool.query(query, [lecturerIds]);
  return result.rows;
}

export function createEducationLoader() {
  return new DataLoader(async (lecturerIds) => {
    const educations = await getEducationsByLecturerIds(lecturerIds);
    const eduMap = new Map();
    for (const edu of educations) {
      if (!eduMap.has(edu.lecturer_id)) {
        eduMap.set(edu.lecturer_id, []);
      }
      eduMap.get(edu.lecturer_id).push(edu);
    }
    return lecturerIds.map((id) => eduMap.get(id) || []);
  });
}
