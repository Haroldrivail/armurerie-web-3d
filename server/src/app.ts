import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import pino from 'pino';
import { pinoHttp } from 'pino-http';
import swaggerUi from 'swagger-ui-express';
import type pg from 'pg';
import { getPool, withTransaction, type QueryExecutor } from './db/pool.js';
import { errorHandler } from './middleware/errorHandler.js';
import { createAuthRouter } from './routes/auth.js';
import { createCategoriesRouter } from './routes/categories.js';
import { createArmesRouter } from './routes/armes.js';
import { createFavorisRouter } from './routes/favoris.js';
import { createAdminRouter } from './routes/admin.js';
import { openApiSpec } from './openapi.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export interface AppDependencies {
  db?: QueryExecutor;
  runTx?: <T>(fn: (client: pg.PoolClient) => Promise<T>) => Promise<T>;
  modelsDir?: string;
  silentLogs?: boolean;
}

export function createApp(deps: AppDependencies = {}): express.Express {
  const app = express();
  const db = deps.db ?? getPool();
  const runTx = deps.runTx ?? ((fn) => withTransaction(fn));
  const modelsDir = deps.modelsDir ?? path.resolve(__dirname, '../../public/models');

  const logger = pino({ level: deps.silentLogs ? 'silent' : process.env.LOG_LEVEL || 'info' });

  app.use(
    helmet({
      crossOriginResourcePolicy: { policy: 'cross-origin' },
    }),
  );
  app.use(
    cors({
      origin: process.env.CORS_ORIGIN ? process.env.CORS_ORIGIN.split(',') : true,
      credentials: true,
    }),
  );
  app.use(pinoHttp({ logger }));
  app.use(express.json({ limit: '5mb' }));

  app.use(
    '/models',
    express.static(modelsDir, {
      maxAge: '7d',
      setHeaders: (res) => {
        res.setHeader('Cache-Control', 'public, max-age=604800');
      },
    }),
  );

  app.get('/api/v1/health', async (_req, res) => {
    try {
      await db.query('SELECT 1');
      res.json({ status: 'ok', database: 'connected' });
    } catch {
      res.status(503).json({ status: 'degraded', database: 'disconnected' });
    }
  });

  app.use('/api/v1/docs', swaggerUi.serve, swaggerUi.setup(openApiSpec));
  app.use('/api/v1/auth', createAuthRouter(db));
  app.use('/api/v1/categories', createCategoriesRouter(db));
  app.use('/api/v1/armes', createArmesRouter(db));
  app.use('/api/v1/favoris', createFavorisRouter(db));
  app.use('/api/v1/admin', createAdminRouter(db, runTx, modelsDir));

  app.use(errorHandler);
  return app;
}
