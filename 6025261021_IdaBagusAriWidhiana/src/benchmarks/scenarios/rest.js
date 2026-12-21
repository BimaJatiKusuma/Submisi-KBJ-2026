import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';
const SCENARIO = __ENV.SCENARIO || 'flat'; // 'flat' or 'nested'
const LIMIT = __ENV.LIMIT || '100';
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

export default function () {
  const url = SCENARIO === 'nested'
    ? `${BASE_URL}/api/v1/lecturers-nested?limit=${LIMIT}&offset=0`
    : `${BASE_URL}/api/v1/lecturers?limit=${LIMIT}&offset=0`;

  const res = http.get(url, {
    headers: {
      'Accept': 'application/json',
    },
    tags: {
      protocol: 'REST',
      scenario: SCENARIO,
    },
  });

  check(res, {
    'status is 200': (r) => r.status === 200,
    'has data array': (r) => {
      try {
        const body = JSON.parse(r.body);
        return body && Array.isArray(body.data) && body.data.length > 0;
      } catch (e) {
        return false;
      }
    },
  });
}
