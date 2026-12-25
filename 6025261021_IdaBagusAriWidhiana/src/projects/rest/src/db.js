import pkg from 'pg';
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

export async function getEducationsByLecturerId(lecturerId) {
  const query = `
    SELECT id, lecturer_id, jenjang_pendidikan, gelar_akademik, bidang_studi, nama_perguruan_tinggi, tahun_lulus
    FROM formal_educations
    WHERE lecturer_id = $1
    ORDER BY tahun_lulus ASC;
  `;
  const result = await pool.query(query, [lecturerId]);
  return result.rows;
}

export async function getLecturersNested(limit = 100, offset = 0) {
  const lecturers = await getLecturersFlat(limit, offset);
  if (lecturers.length === 0) return [];

  const lecturerIds = lecturers.map((l) => l.id);
  const educations = await getEducationsByLecturerIds(lecturerIds);

  const eduMap = new Map();
  for (const edu of educations) {
    if (!eduMap.has(edu.lecturer_id)) {
      eduMap.set(edu.lecturer_id, []);
    }
    eduMap.get(edu.lecturer_id).push({
      id: edu.id,
      jenjang_pendidikan: edu.jenjang_pendidikan,
      gelar_akademik: edu.gelar_akademik,
      bidang_studi: edu.bidang_studi,
      nama_perguruan_tinggi: edu.nama_perguruan_tinggi,
      tahun_lulus: edu.tahun_lulus,
    });
  }

  return lecturers.map((l) => ({
    ...l,
    pendidikan_formal: eduMap.get(l.id) || [],
  }));
}

export async function getLecturerByIdNested(id) {
  const lecturer = await getLecturerByIdFlat(id);
  if (!lecturer) return null;

  const educations = await getEducationsByLecturerId(id);
  return {
    ...lecturer,
    pendidikan_formal: educations.map((e) => ({
      id: e.id,
      jenjang_pendidikan: e.jenjang_pendidikan,
      gelar_akademik: e.gelar_akademik,
      bidang_studi: e.bidang_studi,
      nama_perguruan_tinggi: e.nama_perguruan_tinggi,
      tahun_lulus: e.tahun_lulus,
    })),
  };
}

export async function countLecturers() {
  const result = await pool.query('SELECT COUNT(*) AS total FROM lecturers;');
  return parseInt(result.rows[0].total, 10);
}
