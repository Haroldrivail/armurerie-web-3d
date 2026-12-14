import dotenv from 'dotenv';
import { existsSync } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';
import { createEmbeddedLocalDb } from './db/localStore.js';
import { getPool, withTransaction, type QueryExecutor } from './db/pool.js';
import { ensureSeeded } from '../db/seed.js';
import type pg from 'pg';

dotenv.config();

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT || 4000);

function resolveSchemaPath(): string {
  const candidates = [
    path.resolve(__dirname, '../db/schema.sql'),
    path.resolve(__dirname, '../../db/schema.sql'),
  ];
  return candidates.find((p) => existsSync(p)) ?? candidates[0];
}

async function start(): Promise<void> {
  let db: QueryExecutor;
  let runTx: <T>(fn: (client: pg.PoolClient) => Promise<T>) => Promise<T>;

  const pool = getPool();
  try {
    await pool.query('SELECT 1');
    if (process.env.AUTO_MIGRATE !== 'false') {
      const schemaSql = await fs.readFile(resolveSchemaPath(), 'utf-8');
      await pool.query(schemaSql);
      await ensureSeeded(pool);
    }
    db = pool;
    runTx = (fn) => withTransaction(fn, pool);
    console.log('[DB] Connecté à PostgreSQL 16 (schéma et seed initialisés).');
  } catch (err) {
    await pool.end().catch(() => {});
    const embedded = await createEmbeddedLocalDb(true);
    db = embedded.executor;
    runTx = embedded.runTx;
    console.log(
      `[DB] PostgreSQL non configuré localement (${(err as Error).message}) -> base locale persistante activée (server/data/local-db.json, 15 armes + comptes Admin/Chercheur prêts).`,
    );
  }

  const app = createApp({ db, runTx });
  const server = app.listen(PORT, () => {
    console.log(`[API] Armurerie 3D écoute sur http://localhost:${PORT}/api/v1`);
  });

  server.on('error', (e: NodeJS.ErrnoException) => {
    if (e.code === 'EADDRINUSE') {
      console.log(`[API] Port ${PORT} déjà actif — réutilisation de l'instance existante.`);
      process.exit(0);
    }
    throw e;
  });
}

start();
