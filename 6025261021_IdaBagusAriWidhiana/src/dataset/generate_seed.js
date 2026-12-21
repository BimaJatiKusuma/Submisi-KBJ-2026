import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const firstNames = [
  'Budi', 'Siti', 'Agus', 'Dewi', 'Ahmad', 'Rina', 'Iwan', 'Sri', 'Eko', 'Nur',
  'Hendra', 'Ratna', 'Bambang', 'Yuni', 'Rudi', 'Lestari', 'Joko', 'Tri', 'Dian', 'Wahyu',
  'Andi', 'Fitri', 'Fajar', 'Maya', 'Rizky', 'Indah', 'Bayu', 'Mega', 'Surya', 'Aulia'
];

const lastNames = [
  'Santoso', 'Rahmawati', 'Pratama', 'Kusuma', 'Hidayat', 'Lestari', 'Wibowo', 'Saputra',
  'Nugroho', 'Wijaya', 'Suryono', 'Utami', 'Purnomo', 'Setiawan', 'Wardani', 'Handoko',
  'Firmansyah', 'Pangestu', 'Suharto', 'Subagyo', 'Gunawan', 'Supriadi', 'Mulyadi', 'Kartika'
];

const universities = [
  'Universitas Hasanuddin', 'Institut Teknologi Bandung', 'Universitas Gadjah Mada',
  'Universitas Indonesia', 'Institut Teknologi Sepuluh Nopember', 'Universitas Padjadjaran',
  'Universitas Diponegoro', 'Universitas Brawijaya', 'Universitas Airlangga', 'Universitas Sebelas Maret'
];

const studyPrograms = [
  'Teknik Informatika', 'Sistem Informasi', 'Teknik Elektro', 'Ilmu Komputer',
  'Teknologi Informasi', 'Rekayasa Perangkat Lunak', 'Manajemen Informatika',
  'Teknik Telekomunikasi', 'Teknik Mekatronika', 'Sains Data'
];

const TOTAL_LECTURERS = 2500;
const outputFile = path.join(__dirname, 'seed.sql');

function padZero(num, size) {
  let s = num + '';
  while (s.length < size) s = '0' + s;
  return s;
}

function randomItem(arr) {
  return arr[Math.floor(Math.random() * arr.length)];
}

console.log(`Generating ${TOTAL_LECTURERS} lecturers and ${TOTAL_LECTURERS * 3} formal educations...`);

const writeStream = fs.createWriteStream(outputFile, { encoding: 'utf8' });

writeStream.write(`-- Auto-generated SISTER-like seed data
-- Total Lecturers: ${TOTAL_LECTURERS}
-- Total Formal Educations: ${TOTAL_LECTURERS * 3}

BEGIN;

`);

writeStream.write(`-- Insert Lecturers\n`);
let lecturerRows = [];
for (let i = 1; i <= TOTAL_LECTURERS; i++) {
  const id = `lec-${padZero(i, 5)}`;
  const id_sdm = `sdm-${padZero(i, 5)}-4a72-ac4f-${padZero(i * 3, 8)}`;
  const firstName = randomItem(firstNames);
  const lastName = randomItem(lastNames);
  const titlePrefix = i % 5 === 0 ? 'Prof. Dr. ' : i % 2 === 0 ? 'Dr. ' : '';
  const titleSuffix = i % 3 === 0 ? ', M.T.' : i % 2 === 0 ? ', M.Kom.' : ', M.Cs.';
  const nama_sdm = `${titlePrefix}${firstName} ${lastName}${titleSuffix}`;
  
  const nidn = `00${padZero(i, 8)}`;
  const birthYear = 1965 + (i % 30);
  const birthMonth = padZero((i % 12) + 1, 2);
  const birthDay = padZero((i % 28) + 1, 2);
  const appointYear = birthYear + 25;
  const appointMonth = padZero(((i % 12) + 1), 2);
  const gender = (i % 2) + 1;
  const serial = padZero(i, 4);
  const nip = `${birthYear}${birthMonth}${birthDay}${appointYear}${appointMonth}${gender}${serial}`;
  const statusAktif = i % 20 === 0 ? 'Cuti' : i % 50 === 0 ? 'Tugas Belajar' : 'Aktif';
  const statusPegawai = i % 10 === 0 ? 'Non-PNS' : i % 15 === 0 ? 'PPPK' : 'PNS';
  const jenisSdm = 'Dosen';

  lecturerRows.push(`('${id}', '${id_sdm}', '${nama_sdm}', '${nidn}', '${nip}', '${statusAktif}', '${statusPegawai}', '${jenisSdm}')`);

  if (lecturerRows.length === 500 || i === TOTAL_LECTURERS) {
    writeStream.write(`INSERT INTO lecturers (id, id_sdm, nama_sdm, nidn, nip, nama_status_aktif, nama_status_pegawai, jenis_sdm) VALUES\n`);
    writeStream.write(lecturerRows.join(',\n') + ';\n\n');
    lecturerRows = [];
  }
}

writeStream.write(`-- Insert Formal Educations (S1, S2, S3)\n`);
let eduRows = [];
let eduCounter = 1;

for (let i = 1; i <= TOTAL_LECTURERS; i++) {
  const lecId = `lec-${padZero(i, 5)}`;
  const baseYear = 1995 + (i % 20);

  const eduId1 = `edu-${padZero(eduCounter++, 6)}`;
  const univ1 = randomItem(universities);
  const prodi1 = randomItem(studyPrograms);
  eduRows.push(`('${eduId1}', '${lecId}', 'S1', 'S.Kom.', '${prodi1}', '${univ1}', ${baseYear})`);

  const eduId2 = `edu-${padZero(eduCounter++, 6)}`;
  const univ2 = randomItem(universities);
  const prodi2 = randomItem(studyPrograms);
  eduRows.push(`('${eduId2}', '${lecId}', 'S2', 'M.Kom.', '${prodi2}', '${univ2}', ${baseYear + 4})`);

  const eduId3 = `edu-${padZero(eduCounter++, 6)}`;
  const univ3 = randomItem(universities);
  const prodi3 = randomItem(studyPrograms);
  eduRows.push(`('${eduId3}', '${lecId}', 'S3', 'Dr.', '${prodi3}', '${univ3}', ${baseYear + 9})`);

  if (eduRows.length >= 600 || i === TOTAL_LECTURERS) {
    writeStream.write(`INSERT INTO formal_educations (id, lecturer_id, jenjang_pendidikan, gelar_akademik, bidang_studi, nama_perguruan_tinggi, tahun_lulus) VALUES\n`);
    writeStream.write(eduRows.join(',\n') + ';\n\n');
    eduRows = [];
  }
}

writeStream.write(`COMMIT;\n`);
writeStream.end(() => {
  console.log(`Successfully generated ${outputFile}`);
});
