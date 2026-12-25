import path from 'path';
import http from 'http';
import { fileURLToPath } from 'url';
import grpc from '@grpc/grpc-js';
import protoLoader from '@grpc/proto-loader';
import dotenv from 'dotenv';
import { lecturerServiceHandlers } from './services.js';
import { pool } from './db.js';

dotenv.config();

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PROTO_PATH = process.env.PROTO_PATH || path.join(__dirname, '../proto/sister.proto');
const PORT = process.env.PORT || '50051';
const HOST = '0.0.0.0';

const packageDefinition = protoLoader.loadSync(PROTO_PATH, {
  keepCase: true,
  longs: String,
  enums: String,
  defaults: true,
  oneofs: true,
});

const sisterProto = grpc.loadPackageDefinition(packageDefinition).sister;

const server = new grpc.Server();

server.addService(sisterProto.LecturerService.service, lecturerServiceHandlers);

server.bindAsync(
  `${HOST}:${PORT}`,
  grpc.ServerCredentials.createInsecure(),
  (err, boundPort) => {
    if (err) {
      console.error('Failed to bind gRPC server:', err);
      process.exit(1);
    }
    console.log(`[gRPC Service] Server running on ${HOST}:${boundPort}`);

    startHttpGateway();
  }
);

function startHttpGateway() {
  const client = new sisterProto.LecturerService(
    `localhost:${PORT}`,
    grpc.credentials.createInsecure()
  );

  const HTTP_PORT = parseInt(process.env.HTTP_GATEWAY_PORT || '50052', 10);
  const httpServer = http.createServer((req, res) => {
    const parsedUrl = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
    const pathname = parsedUrl.pathname;
    const query = Object.fromEntries(parsedUrl.searchParams.entries());

    res.setHeader('Access-Control-Allow-Origin', '*');

    if (pathname === '/' || pathname === '/index.html') {
      res.setHeader('Content-Type', 'text/html; charset=utf-8');
      return res.end(`
        <!DOCTYPE html>
        <html lang="en">
        <head>
          <meta charset="UTF-8">
          <title>gRPC Browser Gateway</title>
          <style>
            body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 800px; margin: 40px auto; padding: 20px; line-height: 1.6; background: #0f172a; color: #f8fafc; }
            h1 { color: #a855f7; border-bottom: 1px solid #334155; padding-bottom: 12px; }
            .note { background: #3b0764; border-left: 4px solid #a855f7; padding: 12px 16px; margin-bottom: 20px; border-radius: 4px; font-size: 0.95rem; }
            .card { background: #1e293b; border-radius: 8px; padding: 16px 20px; margin-bottom: 16px; border: 1px solid #334155; }
            a { color: #c084fc; text-decoration: none; font-weight: 500; font-family: monospace; font-size: 1.05rem; }
            a:hover { text-decoration: underline; color: #e9d5ff; }
            .desc { color: #94a3b8; font-size: 0.9rem; margin-top: 4px; }
            .badge { background: #9333ea; color: white; padding: 2px 8px; border-radius: 4px; font-size: 0.75rem; font-weight: bold; margin-right: 8px; }
          </style>
        </head>
        <body>
          <h1>gRPC Browser Gateway (Port 50052)</h1>
          <div class="note">
            <strong>Note:</strong> Standard web browsers cannot invoke binary HTTP/2 gRPC endpoints directly from the address bar. This gateway translates browser GET requests into internal gRPC RPC calls on port <code>50051</code> and returns the result as JSON.
          </div>

          <div class="card">
            <span class="badge">gRPC RPC</span>
            <a href="/api/v1/lecturers?limit=10&offset=0" target="_blank">/api/v1/lecturers?limit=10&offset=0</a>
            <div class="desc">Invoke <code>GetLecturersFlat</code> via gRPC.</div>
          </div>

          <div class="card">
            <span class="badge">gRPC RPC</span>
            <a href="/api/v1/lecturers-nested?limit=5&offset=0" target="_blank">/api/v1/lecturers-nested?limit=5&offset=0</a>
            <div class="desc">Invoke <code>GetLecturersNested</code> via gRPC.</div>
          </div>

          <div class="card">
            <span class="badge">gRPC RPC</span>
            <a href="/api/v1/lecturers/lec-00001" target="_blank">/api/v1/lecturers/lec-00001</a>
            <div class="desc">Invoke <code>GetLecturerByIdFlat</code> via gRPC.</div>
          </div>

          <div class="card">
            <span class="badge">gRPC RPC</span>
            <a href="/api/v1/lecturers/lec-00001/nested" target="_blank">/api/v1/lecturers/lec-00001/nested</a>
            <div class="desc">Invoke <code>GetLecturerByIdNested</code> via gRPC.</div>
          </div>
        </body>
        </html>
      `);
    }

    res.setHeader('Content-Type', 'application/json; charset=utf-8');

    if (pathname === '/api/v1/lecturers') {
      const limit = Math.max(1, parseInt(query.limit || '100', 10));
      const offset = Math.max(0, parseInt(query.offset || '0', 10));
      client.GetLecturersFlat({ limit, offset }, (err, response) => {
        if (err) {
          res.statusCode = 500;
          return res.end(JSON.stringify({ error: err.message }));
        }
        return res.end(JSON.stringify(response));
      });
    } else if (pathname === '/api/v1/lecturers-nested') {
      const limit = Math.max(1, parseInt(query.limit || '100', 10));
      const offset = Math.max(0, parseInt(query.offset || '0', 10));
      client.GetLecturersNested({ limit, offset }, (err, response) => {
        if (err) {
          res.statusCode = 500;
          return res.end(JSON.stringify({ error: err.message }));
        }
        return res.end(JSON.stringify(response));
      });
    } else if (pathname.startsWith('/api/v1/lecturers/')) {
      const parts = pathname.replace('/api/v1/lecturers/', '').split('/');
      const id = parts[0];
      const isNested = parts[1] === 'nested';

      if (isNested) {
        client.GetLecturerByIdNested({ id }, (err, response) => {
          if (err) {
            res.statusCode = err.code === grpc.status.NOT_FOUND ? 404 : 500;
            return res.end(JSON.stringify({ error: err.details || err.message }));
          }
          return res.end(JSON.stringify(response));
        });
      } else {
        client.GetLecturerByIdFlat({ id }, (err, response) => {
          if (err) {
            res.statusCode = err.code === grpc.status.NOT_FOUND ? 404 : 500;
            return res.end(JSON.stringify({ error: err.details || err.message }));
          }
          return res.end(JSON.stringify(response));
        });
      }
    } else {
      res.statusCode = 404;
      res.end(JSON.stringify({ error: 'Endpoint not found' }));
    }
  });

  httpServer.listen(HTTP_PORT, '0.0.0.0', () => {
    console.log(`[gRPC HTTP Gateway] Web browser test gateway running on http://0.0.0.0:${HTTP_PORT}`);
  });
}

process.on('SIGTERM', () => {
  console.log('SIGTERM received: shutting down gRPC server');
  server.tryShutdown(() => {
    pool.end();
    console.log('gRPC server and DB pool closed');
  });
});
