import path from 'path';
import { fileURLToPath } from 'url';
import grpc from '@grpc/grpc-js';
import protoLoader from '@grpc/proto-loader';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PROTO_PATH = path.join(__dirname, 'proto/sister.proto');
const packageDefinition = protoLoader.loadSync(PROTO_PATH, {
  keepCase: true,
  longs: String,
  enums: String,
  defaults: true,
  oneofs: true,
});

const sisterProto = grpc.loadPackageDefinition(packageDefinition).sister;
const client = new sisterProto.LecturerService(
  'localhost:50051',
  grpc.credentials.createInsecure()
);

function runTests() {
  console.log('Testing gRPC GetLecturersFlat...');
  client.GetLecturersFlat({ limit: 2, offset: 0 }, (err, response) => {
    if (err) {
      console.error('Error GetLecturersFlat:', err);
      process.exit(1);
    }
    console.log('GetLecturersFlat success! Total:', response.total);
    console.log('Sample lecturer:', response.data[0]);

    console.log('\nTesting gRPC GetLecturersNested...');
    client.GetLecturersNested({ limit: 1, offset: 0 }, (errNested, resNested) => {
      if (errNested) {
        console.error('Error GetLecturersNested:', errNested);
        process.exit(1);
      }
      console.log('GetLecturersNested success! Total:', resNested.total);
      console.log('Sample nested lecturer:', JSON.stringify(resNested.data[0], null, 2));
      process.exit(0);
    });
  });
}

runTests();
