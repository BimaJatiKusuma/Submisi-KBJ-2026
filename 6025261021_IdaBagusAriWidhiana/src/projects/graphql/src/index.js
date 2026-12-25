import http from 'http';
import express from 'express';
import cors from 'cors';
import dotenv from 'dotenv';
import { ApolloServer } from '@apollo/server';
import { expressMiddleware } from '@apollo/server/express4';
import { ApolloServerPluginDrainHttpServer } from '@apollo/server/plugin/drainHttpServer';
import { typeDefs } from './schema.js';
import { resolvers } from './resolvers.js';
import { createEducationLoader, pool } from './db.js';

import { ApolloServerPluginLandingPageLocalDefault } from '@apollo/server/plugin/landingPage/default';

dotenv.config();

const app = express();
const httpServer = http.createServer(app);

const server = new ApolloServer({
  typeDefs,
  resolvers,
  csrfPrevention: false,
  plugins: [
    ApolloServerPluginDrainHttpServer({ httpServer }),
    ApolloServerPluginLandingPageLocalDefault({ embed: true }),
  ],
});

await server.start();

const PORT = parseInt(process.env.PORT || '8081', 10);

app.use(cors());
app.use(express.json());

app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok', protocol: 'GraphQL' });
});

app.use(
  '/graphql',
  expressMiddleware(server, {
    context: async () => ({
      educationLoader: createEducationLoader(),
    }),
  })
);

app.use(
  '/',
  expressMiddleware(server, {
    context: async () => ({
      educationLoader: createEducationLoader(),
    }),
  })
);

httpServer.listen(PORT, '0.0.0.0', () => {
  console.log(`[GraphQL API] Server running on http://0.0.0.0:${PORT}/graphql`);
});

process.on('SIGTERM', () => {
  console.log('SIGTERM received: shutting down GraphQL server');
  httpServer.close(() => {
    pool.end();
    console.log('GraphQL server and DB pool closed');
  });
});
