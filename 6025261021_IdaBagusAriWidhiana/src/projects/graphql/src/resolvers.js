import { getLecturersFlat, getLecturerByIdFlat } from './db.js';

export const resolvers = {
  Query: {
    lecturersFlat: async (_, { limit = 100, offset = 0 }) => {
      return getLecturersFlat(limit, offset);
    },
    lecturerByIdFlat: async (_, { id }) => {
      return getLecturerByIdFlat(id);
    },
    lecturersNested: async (_, { limit = 100, offset = 0 }) => {
      return getLecturersFlat(limit, offset);
    },
    lecturerByIdNested: async (_, { id }) => {
      return getLecturerByIdFlat(id);
    },
  },

  LecturerFlat: {
    idSdm: (parent) => parent.id_sdm || parent.idSdm,
    namaSdm: (parent) => parent.nama_sdm || parent.namaSdm,
    namaStatusAktif: (parent) => parent.nama_status_aktif || parent.namaStatusAktif,
    namaStatusPegawai: (parent) => parent.nama_status_pegawai || parent.namaStatusPegawai,
    jenisSdm: (parent) => parent.jenis_sdm || parent.jenisSdm,

    id_sdm: (parent) => parent.id_sdm || parent.idSdm,
    nama_sdm: (parent) => parent.nama_sdm || parent.namaSdm,
    nama_status_aktif: (parent) => parent.nama_status_aktif || parent.namaStatusAktif,
    nama_status_pegawai: (parent) => parent.nama_status_pegawai || parent.namaStatusPegawai,
    jenis_sdm: (parent) => parent.jenis_sdm || parent.jenisSdm,
  },

  LecturerNested: {
    idSdm: (parent) => parent.id_sdm || parent.idSdm,
    namaSdm: (parent) => parent.nama_sdm || parent.namaSdm,
    namaStatusAktif: (parent) => parent.nama_status_aktif || parent.namaStatusAktif,
    namaStatusPegawai: (parent) => parent.nama_status_pegawai || parent.namaStatusPegawai,
    jenisSdm: (parent) => parent.jenis_sdm || parent.jenisSdm,

    id_sdm: (parent) => parent.id_sdm || parent.idSdm,
    nama_sdm: (parent) => parent.nama_sdm || parent.namaSdm,
    nama_status_aktif: (parent) => parent.nama_status_aktif || parent.namaStatusAktif,
    nama_status_pegawai: (parent) => parent.nama_status_pegawai || parent.namaStatusPegawai,
    jenis_sdm: (parent) => parent.jenis_sdm || parent.jenisSdm,

    pendidikanFormal: (parent, _, { educationLoader }) => {
      return educationLoader.load(parent.id);
    },
    pendidikan_formal: (parent, _, { educationLoader }) => {
      return educationLoader.load(parent.id);
    },
  },

  FormalEducation: {
    jenjangPendidikan: (p) => p.jenjang_pendidikan || p.jenjangPendidikan,
    gelarAkademik: (p) => p.gelar_akademik || p.gelarAkademik,
    bidangStudi: (p) => p.bidang_studi || p.bidangStudi,
    namaPerguruanTinggi: (p) => p.nama_perguruan_tinggi || p.namaPerguruanTinggi,
    tahunLulus: (p) => p.tahun_lulus || p.tahunLulus,

    jenjang_pendidikan: (p) => p.jenjang_pendidikan || p.jenjangPendidikan,
    gelar_akademik: (p) => p.gelar_akademik || p.gelarAkademik,
    bidang_studi: (p) => p.bidang_studi || p.bidangStudi,
    nama_perguruan_tinggi: (p) => p.nama_perguruan_tinggi || p.namaPerguruanTinggi,
    tahun_lulus: (p) => p.tahun_lulus || p.tahunLulus,
  },
};
