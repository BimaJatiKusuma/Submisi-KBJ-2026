import express from 'express';
import cors from 'cors';
import dotenv from 'dotenv';
import {
  getLecturersFlat,
  getLecturerByIdFlat,
  getLecturersNested,
  getLecturerByIdNested,
  countLecturers,
  pool,
} from './db.js';

dotenv.config();

const app = express();
const PORT = parseInt(process.env.PORT || '8080', 10);

app.use(cors());
app.use(express.json());

app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok', protocol: 'REST' });
});

app.get('/', (req, res) => {
  res.send(`
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>API Benchmark Explorer (REST, GraphQL, gRPC)</title>
      <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #090d16; color: #f1f5f9; padding: 32px 20px; line-height: 1.5; }
        .container { max-width: 900px; margin: 0 auto; }
        header { margin-bottom: 32px; border-bottom: 1px solid #1e293b; padding-bottom: 20px; }
        h1 { font-size: 1.8rem; font-weight: 700; color: #38bdf8; margin-bottom: 8px; }
        p.subtitle { color: #94a3b8; font-size: 0.95rem; }
        .section-title { font-size: 1.25rem; font-weight: 600; margin: 28px 0 14px; display: flex; align-items: center; gap: 8px; }
        .rest-title { color: #38bdf8; }
        .gql-title { color: #e879f9; }
        .grpc-title { color: #a855f7; }
        .card { background: #0f172a; border-radius: 8px; padding: 14px 18px; margin-bottom: 12px; border: 1px solid #1e293b; transition: all 0.2s; }
        .card:hover { border-color: #334155; transform: translateY(-1px); }
        .link-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
        a { color: #38bdf8; text-decoration: none; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.95rem; font-weight: 500; word-break: break-all; }
        a.gql-link { color: #f472b6; }
        a.grpc-link { color: #c084fc; }
        a:hover { text-decoration: underline; }
        .desc { color: #94a3b8; font-size: 0.85rem; margin-top: 6px; }
        .badge { color: white; padding: 2px 8px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; }
        .badge-rest { background: #0284c7; }
        .badge-gql { background: #c026d3; }
        .badge-grpc { background: #7e22ce; }
        .note-box { background: #1e1b4b; border-left: 4px solid #818cf8; padding: 12px 16px; border-radius: 4px; font-size: 0.88rem; color: #c7d2fe; margin-top: 24px; }
      </style>
    </head>
    <body>
      <div class="container">
        <header>
          <h1>SISTER Dataset API Explorer</h1>
          <p class="subtitle">Select an endpoint below to inspect JSON responses or interactive API interfaces in a new tab.</p>
        </header>

        <div class="section-title rest-title">1. REST API (Port 8080)</div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-rest">GET</span>
            <a href="/api/v1/lecturers?limit=5&offset=0" target="_blank">/api/v1/lecturers?limit=5&offset=0</a>
          </div>
          <div class="desc">Fetch 5 lecturer records (Flat schema).</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-rest">GET</span>
            <a href="/api/v1/lecturers-nested?limit=2&offset=0" target="_blank">/api/v1/lecturers-nested?limit=2&offset=0</a>
          </div>
          <div class="desc">Fetch 2 lecturer records with formal education history (Nested schema).</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-rest">GET</span>
            <a href="/api/v1/lecturers/lec-00001" target="_blank">/api/v1/lecturers/lec-00001</a>
          </div>
          <div class="desc">Fetch a single lecturer by ID (Flat schema).</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-rest">GET</span>
            <a href="/api/v1/lecturers/lec-00001/nested" target="_blank">/api/v1/lecturers/lec-00001/nested</a>
          </div>
          <div class="desc">Fetch a single lecturer with formal education history by ID (Nested schema).</div>
        </div>

        <div class="section-title gql-title">2. GraphQL API (Port 8081)</div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-gql">Studio UI</span>
            <a class="gql-link" href="http://localhost:8081/" target="_blank">http://localhost:8081/ (Apollo Sandbox Studio)</a>
          </div>
          <div class="desc">Open the interactive Apollo Sandbox UI to write and run GraphQL queries.</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-gql">GET URL</span>
            <a class="gql-link" href="http://localhost:8081/graphql?query=%7BlecturersFlat(limit:5)%7Bid,namaSdm,nidn%7D%7D" target="_blank">/graphql?query={lecturersFlat(limit:5){id,namaSdm,nidn}}</a>
          </div>
          <div class="desc">Query flat GraphQL records directly via HTTP GET query parameter.</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-gql">GET URL</span>
            <a class="gql-link" href="http://localhost:8081/graphql?query=%7BlecturersNested(limit:2)%7Bid,namaSdm,pendidikanFormal%7BjenjangPendidikan,namaPerguruanTinggi%7D%7D%7D" target="_blank">/graphql?query={lecturersNested(limit:2){id,namaSdm,pendidikanFormal{jenjangPendidikan,namaPerguruanTinggi}}}</a>
          </div>
          <div class="desc">Query nested GraphQL records directly via HTTP GET query parameter.</div>
        </div>

        <div class="section-title grpc-title">3. gRPC API (Port 50052 Gateway & Port 50051 RPC)</div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-grpc">Gateway</span>
            <a class="grpc-link" href="http://localhost:50052/api/v1/lecturers?limit=5" target="_blank">http://localhost:50052/api/v1/lecturers?limit=5</a>
          </div>
          <div class="desc">Invoke gRPC <code>GetLecturersFlat</code> (Flat schema) and return the response as JSON.</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-grpc">Gateway</span>
            <a class="grpc-link" href="http://localhost:50052/api/v1/lecturers-nested?limit=2" target="_blank">http://localhost:50052/api/v1/lecturers-nested?limit=2</a>
          </div>
          <div class="desc">Invoke gRPC <code>GetLecturersNested</code> (Nested schema) and return the response as JSON.</div>
        </div>
        <div class="card">
          <div class="link-row">
            <span class="badge badge-grpc">Gateway</span>
            <a class="grpc-link" href="http://localhost:50052/api/v1/lecturers/lec-00001" target="_blank">http://localhost:50052/api/v1/lecturers/lec-00001</a>
          </div>
          <div class="desc">Invoke gRPC <code>GetLecturerByIdFlat</code> for a specific lecturer ID.</div>
        </div>

        <div class="note-box">
          <strong>Note on gRPC:</strong> Native gRPC uses binary HTTP/2 framing (Protocol Buffers), which cannot be invoked directly from a standard browser address bar. The HTTP gateway on port <code>50052</code> translates browser GET requests into native gRPC calls on port <code>50051</code>.
        </div>
      </div>
    </body>
    </html>
  `);
});

app.get('/api/v1/lecturers', async (req, res) => {
  try {
    const limit = Math.max(1, parseInt(req.query.limit || '100', 10));
    const offset = Math.max(0, parseInt(req.query.offset || '0', 10));
    const data = await getLecturersFlat(limit, offset);
    res.status(200).json({
      data,
      total: data.length,
    });
  } catch (err) {
    console.error('Error fetching flat lecturers:', err);
    res.status(500).json({ error: 'Internal Server Error' });
  }
});

app.get('/api/v1/lecturers/:id', async (req, res) => {
  try {
    const { id } = req.params;
    const lecturer = await getLecturerByIdFlat(id);
    if (!lecturer) {
      return res.status(404).json({ error: 'Lecturer not found' });
    }
    res.status(200).json(lecturer);
  } catch (err) {
    console.error('Error fetching lecturer by id:', err);
    res.status(500).json({ error: 'Internal Server Error' });
  }
});

app.get('/api/v1/lecturers-nested', async (req, res) => {
  try {
    const limit = Math.max(1, parseInt(req.query.limit || '100', 10));
    const offset = Math.max(0, parseInt(req.query.offset || '0', 10));
    const data = await getLecturersNested(limit, offset);
    res.status(200).json({
      data,
      total: data.length,
    });
  } catch (err) {
    console.error('Error fetching nested lecturers:', err);
    res.status(500).json({ error: 'Internal Server Error' });
  }
});

app.get('/api/v1/lecturers/:id/nested', async (req, res) => {
  try {
    const { id } = req.params;
    const lecturer = await getLecturerByIdNested(id);
    if (!lecturer) {
      return res.status(404).json({ error: 'Lecturer not found' });
    }
    res.status(200).json(lecturer);
  } catch (err) {
    console.error('Error fetching nested lecturer by id:', err);
    res.status(500).json({ error: 'Internal Server Error' });
  }
});

const server = app.listen(PORT, '0.0.0.0', () => {
  console.log(`[REST API] Server running on http://0.0.0.0:${PORT}`);
});

process.on('SIGTERM', () => {
  console.log('SIGTERM signal received: closing HTTP server');
  server.close(() => {
    pool.end();
    console.log('HTTP server and DB pool closed');
  });
});
