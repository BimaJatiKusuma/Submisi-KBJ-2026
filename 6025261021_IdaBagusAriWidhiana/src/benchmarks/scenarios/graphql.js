import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8081/graphql';
const SCENARIO = __ENV.SCENARIO || 'flat'; // 'flat' or 'nested'
const LIMIT = parseInt(__ENV.LIMIT || '100', 10);
const CONCURRENT_REQUESTS = parseInt(__ENV.CONCURRENT_REQUESTS || __ENV.VUS || '100', 10);

export const options = {
  scenarios: {
    concurrent_requests: {
      executor: 'per-vu-iterations',
      vus: CONCURRENT_REQUESTS,
      iterations: 1,
      maxDuration: '60s',
    },
  },
};

const flatQuery = JSON.stringify({
  query: `query {
    lecturersFlat(limit: ${LIMIT}, offset: 0) {
      id
      idSdm
      namaSdm
      nidn
      nip
      namaStatusAktif
      namaStatusPegawai
      jenisSdm
    }
  }`,
});

const nestedQuery = JSON.stringify({
  query: `query {
    lecturersNested(limit: ${LIMIT}, offset: 0) {
      id
      idSdm
      namaSdm
      nidn
      nip
      namaStatusAktif
      namaStatusPegawai
      jenisSdm
      pendidikanFormal {
        id
        jenjangPendidikan
        gelarAkademik
        bidangStudi
        namaPerguruanTinggi
        tahunLulus
      }
    }
  }`,
});

export default function () {
  const payload = SCENARIO === 'nested' ? nestedQuery : flatQuery;

  const res = http.post(BASE_URL, payload, {
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
    tags: {
      protocol: 'GraphQL',
      scenario: SCENARIO,
    },
  });

  check(res, {
    'status is 200': (r) => r.status === 200,
    'has data': (r) => {
      try {
        const body = JSON.parse(r.body);
        if (body.errors && body.errors.length > 0) return false;
        const list = SCENARIO === 'nested'
          ? body.data?.lecturersNested
          : body.data?.lecturersFlat;
        return Array.isArray(list) && list.length > 0;
      } catch (e) {
        return false;
      }
    },
  });
}
