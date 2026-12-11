import dotenv from 'dotenv';
import { existsSync } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';
import { getPool } from './db/pool.js';
import { ensureSeeded } from '../db/seed.js';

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
  const pool = getPool();
  if (process.env.AUTO_MIGRATE !== 'false') {
    try {
      const schemaSql = await fs.readFile(resolveSchemaPath(), 'utf-8');
      await pool.query(schemaSql);
      await ensureSeeded(pool);
      console.log('[DB] Schéma et seed initialisés.');
    } catch (err) {
      console.warn('[DB] PostgreSQL indisponible au démarrage :', (err as Error).message);
    }
  }

  const app = createApp();
  app.listen(PORT, () => {
    console.log(`[API] Armurerie 3D écoute sur http://localhost:${PORT}/api/v1`);
  });
}

start();
