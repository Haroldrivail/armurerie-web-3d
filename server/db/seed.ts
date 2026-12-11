import { existsSync } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import bcrypt from 'bcryptjs';
import type pg from 'pg';
import { getPool, withTransaction } from '../src/db/pool.js';
import { catalogueImportSchema, importCatalogueInTx } from '../src/services/catalogService.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function resolveCatalogJsonPath(): string {
  const candidates = [
    path.resolve(__dirname, '../../src/generated/catalogue.generated.json'),
    path.resolve(__dirname, '../../../src/generated/catalogue.generated.json'),
  ];
  return candidates.find((p) => existsSync(p)) ?? candidates[0];
}

export async function ensureSeeded(pool: pg.Pool = getPool()): Promise<void> {
  const countRes = await pool.query<{ count: string }>('SELECT COUNT(*)::text AS count FROM armes');
  const existingCount = Number(countRes.rows[0]?.count ?? 0);

  const raw = await fs.readFile(resolveCatalogJsonPath(), 'utf-8');
  const parsed = catalogueImportSchema.parse(JSON.parse(raw));

  if (existingCount === 0) {
    await withTransaction(async (client) => {
      await importCatalogueInTx(client, {
        titreSite: parsed.titreSite,
        nbTotalArmes: parsed.armes.length,
        categories: parsed.categories.map((c) => ({ ...c, nbArmes: c.nbArmes ?? 0 })),
        armes: parsed.armes,
      });
    }, pool);
  }

  // Comptes de démonstration (idempotents)
  const adminEmail = 'admin@armurerie-enspd.cm';
  const researcherEmail = 'chercheur@armurerie-enspd.cm';
  const adminCheck = await pool.query('SELECT id FROM utilisateurs WHERE email = $1', [adminEmail]);
  if (adminCheck.rows.length === 0) {
    const adminHash = await bcrypt.hash('Admin123!', 12);
    await pool.query(
      `INSERT INTO utilisateurs (nom, email, mot_de_passe_hash, role) VALUES ($1, $2, $3, 'ADMIN')`,
      ['Administrateur IDM', adminEmail, adminHash],
    );
  }

  const resCheck = await pool.query('SELECT id FROM utilisateurs WHERE email = $1', [researcherEmail]);
  if (resCheck.rows.length === 0) {
    const resHash = await bcrypt.hash('Chercheur123!', 12);
    await pool.query(
      `INSERT INTO utilisateurs (nom, email, mot_de_passe_hash, role) VALUES ($1, $2, $3, 'USER')`,
      ['Chercheur ENSPD', researcherEmail, resHash],
    );
  }
}

if (process.argv[1] && process.argv[1].endsWith('seed.ts')) {
  const pool = getPool();
  const schemaSql = await fs.readFile(path.resolve(__dirname, 'schema.sql'), 'utf-8');
  await pool.query(schemaSql);
  await ensureSeeded(pool);
  console.log('Seed PostgreSQL terminé avec succès.');
  await pool.end();
}
