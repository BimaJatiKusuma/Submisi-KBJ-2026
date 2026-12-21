export const typeDefs = `#graphql
  type FormalEducation {
    id: ID!
    jenjangPendidikan: String!
    gelarAkademik: String!
    bidangStudi: String!
    namaPerguruanTinggi: String!
    tahunLulus: Int!

    jenjang_pendidikan: String!
    gelar_akademik: String!
    bidang_studi: String!
    nama_perguruan_tinggi: String!
    tahun_lulus: Int!
  }

  type LecturerFlat {
    id: ID!
    idSdm: String!
    namaSdm: String!
    nidn: String!
    nip: String!
    namaStatusAktif: String!
    namaStatusPegawai: String!
    jenisSdm: String!

    id_sdm: String!
    nama_sdm: String!
    nama_status_aktif: String!
    nama_status_pegawai: String!
    jenis_sdm: String!
  }

  type LecturerNested {
    id: ID!
    idSdm: String!
    namaSdm: String!
    nidn: String!
    nip: String!
    namaStatusAktif: String!
    namaStatusPegawai: String!
    jenisSdm: String!
    pendidikanFormal: [FormalEducation!]!

    id_sdm: String!
    nama_sdm: String!
    nama_status_aktif: String!
    nama_status_pegawai: String!
    jenis_sdm: String!
    pendidikan_formal: [FormalEducation!]!
  }

  type Query {
    lecturersFlat(limit: Int = 100, offset: Int = 0): [LecturerFlat!]!
    lecturerByIdFlat(id: ID!): LecturerFlat
    lecturersNested(limit: Int = 100, offset: Int = 0): [LecturerNested!]!
    lecturerByIdNested(id: ID!): LecturerNested
  }
`;
