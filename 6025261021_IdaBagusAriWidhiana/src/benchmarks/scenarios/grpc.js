import grpc from 'k6/net/grpc';
import { check } from 'k6';

const client = new grpc.Client();
client.load(['../../projects/proto'], 'sister.proto');

const GRPC_ADDR = __ENV.GRPC_ADDR || 'localhost:50051';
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

export default function () {
  client.connect(GRPC_ADDR, {
    plaintext: true,
  });

  const method = SCENARIO === 'nested'
    ? 'sister.LecturerService/GetLecturersNested'
    : 'sister.LecturerService/GetLecturersFlat';

  const res = client.invoke(method, {
    limit: LIMIT,
    offset: 0,
  });

  check(res, {
    'status is OK': (r) => r && r.status === grpc.StatusOK,
    'has data array': (r) => r && r.message && r.message.data && r.message.data.length > 0,
  });

  client.close();
}
