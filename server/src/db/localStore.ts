import { existsSync } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import bcrypt from 'bcryptjs';
import type pg from 'pg';
import type { QueryExecutor } from './pool.js';
import { catalogueImportSchema, importCatalogueInTx } from '../services/catalogService.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

interface CategoryRec {
  id: number;
  code_categorie: string;
  nom: string;
  description: string;
}

interface ArmeRec {
  id: string;
  nom: string;
  calibre: string;
  fabricant: string;
  pays_origine: string;
  description: string;
  annee_introduction: number;
  longueur_mm: number;
  capacite_chargeur: number;
  systeme_fonctionnement: string;
  portee_efficace_m: number;
  cadence_tir_cpm: number;
  categorie_id: number;
}

interface Modele3dRec {
  id: number;
  arme_id: string;
  composant_id: number | null;
  chemin_fichier: string;
  format: string;
  echelle: number;
  pos_x: number;
  pos_y: number;
  pos_z: number;
}

interface ComposantRec {
  id: number;
  arme_id: string;
  parent_id: number | null;
  identifiant: string;
  nom: string;
  nom_noeud_3d: string;
  materiau: string;
  poids_grammes: number;
  poids_cumule_grammes: number;
  fonction_technique: string;
  description: string;
  niveau_profondeur: number;
  url_modele_specifique: string;
  eclatement_x: number;
  eclatement_y: number;
  eclatement_z: number;
  ordre: number;
}

interface UtilisateurRec {
  id: number;
  nom: string;
  email: string;
  mot_de_passe_hash: string;
  role: 'USER' | 'ADMIN';
  failed_attempts: number;
  locked_until: string | null;
}

interface FavoriRec {
  utilisateur_id: number;
  arme_id: string;
  created_at: number;
}

interface LocalDbData {
  seq: { cat: number; mod: number; comp: number; user: number };
  categories: CategoryRec[];
  armes: ArmeRec[];
  modeles_3d: Modele3dRec[];
  composants: ComposantRec[];
  utilisateurs: UtilisateurRec[];
  favoris: FavoriRec[];
}

function resolveCatalogJsonPath(): string {
  const candidates = [
    path.resolve(__dirname, '../../../src/generated/catalogue.generated.json'),
    path.resolve(__dirname, '../../../../src/generated/catalogue.generated.json'),
  ];
  return candidates.find((p) => existsSync(p)) ?? candidates[0];
}

function resolveStoreFilePath(): string {
  return path.resolve(__dirname, '../../data/local-db.json');
}

function toResult<T extends pg.QueryResultRow>(rows: T[]): pg.QueryResult<T> {
  return {
    command: 'SELECT',
    rowCount: rows.length,
    oid: 0,
    fields: [],
    rows,
  };
}

export interface EmbeddedLocalDatabase {
  executor: QueryExecutor;
  runTx: <T>(fn: (client: pg.PoolClient) => Promise<T>) => Promise<T>;
}

export async function createEmbeddedLocalDb(
  persistToDisk = true,
): Promise<EmbeddedLocalDatabase> {
  const storePath = resolveStoreFilePath();
  let state: LocalDbData = {
    seq: { cat: 1, mod: 1, comp: 1, user: 1 },
    categories: [],
    armes: [],
    modeles_3d: [],
    composants: [],
    utilisateurs: [],
    favoris: [],
  };

  if (persistToDisk && existsSync(storePath)) {
    try {
      const raw = await fs.readFile(storePath, 'utf-8');
      state = JSON.parse(raw) as LocalDbData;
    } catch {
      // Recréer proprement si le fichier cache est corrompu
    }
  }

  let suppressFlush = false;
  const flush = async () => {
    if (!persistToDisk || suppressFlush) return;
    await fs.mkdir(path.dirname(storePath), { recursive: true });
    await fs.writeFile(storePath, JSON.stringify(state, null, 2), 'utf-8');
  };

  const executor: QueryExecutor = {
    async query<T extends pg.QueryResultRow = pg.QueryResultRow>(
      rawSql: string,
      params: unknown[] = [],
    ): Promise<pg.QueryResult<T>> {
      const sql = rawSql.replace(/\s+/g, ' ').trim();
      const upper = sql.toUpperCase();

      // 1. Health check
      if (upper === 'SELECT 1') {
        return toResult([{ '?column?': 1 } as unknown as T]);
      }

      // 2. Utilisateurs (Auth)
      if (upper.startsWith('SELECT ID FROM UTILISATEURS WHERE EMAIL = $1')) {
        const email = String(params[0] ?? '').toLowerCase();
        const found = state.utilisateurs.filter((u) => u.email === email).map((u) => ({ id: u.id }));
        return toResult(found as unknown as T[]);
      }

      if (upper.startsWith('SELECT ID, NOM, EMAIL, MOT_DE_PASSE_HASH, ROLE, FAILED_ATTEMPTS, LOCKED_UNTIL FROM UTILISATEURS')) {
        const email = String(params[0] ?? '').toLowerCase();
        const found = state.utilisateurs.filter((u) => u.email === email);
        return toResult(found as unknown as T[]);
      }

      if (upper.startsWith('INSERT INTO UTILISATEURS')) {
        const nom = String(params[0]);
        const email = String(params[1]).toLowerCase();
        const hash = String(params[2]);
        const role: 'USER' | 'ADMIN' = upper.includes("'ADMIN'") ? 'ADMIN' : 'USER';
        const user: UtilisateurRec = {
          id: state.seq.user++,
          nom,
          email,
          mot_de_passe_hash: hash,
          role,
          failed_attempts: 0,
          locked_until: null,
        };
        state.utilisateurs.push(user);
        await flush();
        return toResult([
          { id: user.id, nom: user.nom, email: user.email, role: user.role } as unknown as T,
        ]);
      }

      if (upper.startsWith('UPDATE UTILISATEURS SET FAILED_ATTEMPTS = 0')) {
        const id = Number(params[0]);
        const u = state.utilisateurs.find((x) => x.id === id);
        if (u) {
          u.failed_attempts = 0;
          u.locked_until = null;
          await flush();
        }
        return toResult([]);
      }

      if (upper.startsWith('UPDATE UTILISATEURS SET FAILED_ATTEMPTS = $1')) {
        const attempts = Number(params[0]);
        const id = Number(params[1]);
        const u = state.utilisateurs.find((x) => x.id === id);
        if (u) {
          u.failed_attempts = attempts;
          u.locked_until = upper.includes('INTERVAL')
            ? new Date(Date.now() + 15 * 60 * 1000).toISOString()
            : null;
          await flush();
        }
        return toResult([]);
      }

      // 3. Favoris
      if (upper.startsWith('SELECT ARME_ID FROM FAVORIS')) {
        const uid = Number(params[0]);
        const rows = state.favoris
          .filter((f) => f.utilisateur_id === uid)
          .sort((a, b) => b.created_at - a.created_at)
          .map((f) => ({ arme_id: f.arme_id }));
        return toResult(rows as unknown as T[]);
      }

      if (upper.startsWith('INSERT INTO FAVORIS')) {
        const uid = Number(params[0]);
        const armeId = String(params[1]);
        if (!state.favoris.some((f) => f.utilisateur_id === uid && f.arme_id === armeId)) {
          state.favoris.push({ utilisateur_id: uid, arme_id: armeId, created_at: Date.now() });
          await flush();
        }
        return toResult([]);
      }

      if (upper.startsWith('DELETE FROM FAVORIS')) {
        const uid = Number(params[0]);
        const armeId = String(params[1]);
        state.favoris = state.favoris.filter(
          (f) => !(f.utilisateur_id === uid && f.arme_id === armeId),
        );
        await flush();
        return toResult([]);
      }

      // 4. Catégories
      if (upper.includes('FROM CATEGORIES C LEFT JOIN ARMES A')) {
        const rows = [...state.categories]
          .sort((a, b) => a.id - b.id)
          .map((c) => ({
            libelle: c.nom,
            slug: c.code_categorie,
            description: c.description,
            nb_armes: String(state.armes.filter((a) => a.categorie_id === c.id).length),
          }));
        return toResult(rows as unknown as T[]);
      }

      if (upper.startsWith('SELECT ID FROM CATEGORIES WHERE CODE_CATEGORIE = $1')) {
        const slug = String(params[0]);
        const rows = state.categories
          .filter((c) => c.code_categorie === slug)
          .map((c) => ({ id: c.id }));
        return toResult(rows as unknown as T[]);
      }

      if (upper.startsWith('INSERT INTO CATEGORIES')) {
        const slug = String(params[0]);
        const nom = String(params[1]);
        const description = params.length >= 3 ? String(params[2] ?? '') : '';
        let cat = state.categories.find((c) => c.code_categorie === slug);
        if (cat) {
          cat.nom = nom;
          cat.description = description;
        } else {
          cat = { id: state.seq.cat++, code_categorie: slug, nom, description };
          state.categories.push(cat);
        }
        await flush();
        return toResult([{ id: cat.id } as unknown as T]);
      }

      // 5. Armes (filtrage, détail, upsert, suppression)
      const filterArmesList = (filterSql: string, filterParams: unknown[]) => {
        const catById = new Map(state.categories.map((c) => [c.id, c]));
        return state.armes.filter((a) => {
          const cat = catById.get(a.categorie_id);
          if (!cat) return false;

          // Appliquer dans l'ordre exact de listArmes()
          let pIdx = 0;
          if (filterSql.includes('c.code_categorie =')) {
            const v = String(filterParams[pIdx++]);
            if (cat.code_categorie !== v) return false;
          }
          if (filterSql.includes('a.calibre =')) {
            const v = String(filterParams[pIdx++]);
            if (a.calibre !== v) return false;
          }
          if (filterSql.includes('a.fabricant =')) {
            const v = String(filterParams[pIdx++]);
            if (a.fabricant !== v) return false;
          }
          if (filterSql.includes('a.pays_origine =')) {
            const v = String(filterParams[pIdx++]);
            if (a.pays_origine !== v) return false;
          }
          if (filterSql.includes('ILIKE')) {
            const rawPat = String(filterParams[pIdx++]).replace(/^%|%$/g, '').toLowerCase();
            const hay = `${a.nom} ${a.calibre} ${a.fabricant} ${a.pays_origine}`.toLowerCase();
            if (!hay.includes(rawPat)) return false;
          }
          return true;
        });
      };

      if (upper.startsWith('SELECT COUNT(*)::TEXT AS COUNT FROM ARMES')) {
        if (!upper.includes('JOIN CATEGORIES')) {
          return toResult([{ count: String(state.armes.length) } as unknown as T]);
        }
        const matched = filterArmesList(sql, params);
        return toResult([{ count: String(matched.length) } as unknown as T]);
      }

      if (upper.includes('FROM ARMES A JOIN CATEGORIES C') && upper.includes('WHERE A.ID = $1')) {
        const id = String(params[0]);
        const arme = state.armes.find((a) => a.id === id);
        if (!arme) return toResult([]);
        const cat = state.categories.find((c) => c.id === arme.categorie_id)!;
        const mod = state.modeles_3d.find((m) => m.arme_id === id && m.composant_id === null);
        return toResult([
          {
            ...arme,
            nom_categorie: cat?.nom ?? '',
            slug_categorie: cat?.code_categorie ?? '',
            chemin_fichier: mod?.chemin_fichier ?? 'models/glock19.glb',
            format: mod?.format ?? 'GLB',
            echelle: mod?.echelle ?? 1.0,
            pos_x: mod?.pos_x ?? 0,
            pos_y: mod?.pos_y ?? 0,
            pos_z: mod?.pos_z ?? 0,
          } as unknown as T,
        ]);
      }

      if (upper.includes('FROM ARMES A JOIN CATEGORIES C') && upper.includes('LIMIT')) {
        const size = Number(params[params.length - 2] ?? 50);
        const offset = Number(params[params.length - 1] ?? 0);
        const matched = filterArmesList(sql, params.slice(0, -2)).sort((a, b) => {
          if (a.categorie_id !== b.categorie_id) return a.categorie_id - b.categorie_id;
          return a.nom.localeCompare(b.nom);
        });
        const sliced = matched.slice(offset, offset + size).map((arme) => {
          const cat = state.categories.find((c) => c.id === arme.categorie_id);
          const mod = state.modeles_3d.find(
            (m) => m.arme_id === arme.id && m.composant_id === null,
          );
          return {
            ...arme,
            nom_categorie: cat?.nom ?? '',
            slug_categorie: cat?.code_categorie ?? '',
            chemin_fichier: mod?.chemin_fichier ?? 'models/glock19.glb',
            format: mod?.format ?? 'GLB',
            echelle: mod?.echelle ?? 1.0,
            pos_x: mod?.pos_x ?? 0,
            pos_y: mod?.pos_y ?? 0,
            pos_z: mod?.pos_z ?? 0,
          };
        });
        return toResult(sliced as unknown as T[]);
      }

      if (upper.startsWith('INSERT INTO ARMES')) {
        const rec: ArmeRec = {
          id: String(params[0]),
          nom: String(params[1]),
          calibre: String(params[2]),
          fabricant: String(params[3] ?? ''),
          pays_origine: String(params[4] ?? ''),
          description: String(params[5] ?? ''),
          annee_introduction: Number(params[6] ?? 0),
          longueur_mm: Number(params[7] ?? 0),
          capacite_chargeur: Number(params[8] ?? 0),
          systeme_fonctionnement: String(params[9] ?? ''),
          portee_efficace_m: Number(params[10] ?? 0),
          cadence_tir_cpm: Number(params[11] ?? 0),
          categorie_id: Number(params[12]),
        };
        const idx = state.armes.findIndex((a) => a.id === rec.id);
        if (idx >= 0) state.armes[idx] = rec;
        else state.armes.push(rec);
        await flush();
        return toResult([]);
      }

      if (upper.startsWith('DELETE FROM ARMES WHERE ID = $1')) {
        const id = String(params[0]);
        const existed = state.armes.some((a) => a.id === id);
        if (!existed) return toResult([]);
        state.armes = state.armes.filter((a) => a.id !== id);
        state.modeles_3d = state.modeles_3d.filter((m) => m.arme_id !== id);
        state.composants = state.composants.filter((c) => c.arme_id !== id);
        state.favoris = state.favoris.filter((f) => f.arme_id !== id);
        await flush();
        return toResult([{ id } as unknown as T]);
      }

      // 6. Modèles 3D & Composants
      if (upper.startsWith('DELETE FROM MODELES_3D WHERE ARME_ID = $1')) {
        const armeId = String(params[0]);
        state.modeles_3d = state.modeles_3d.filter((m) => m.arme_id !== armeId);
        await flush();
        return toResult([]);
      }

      if (upper.startsWith('INSERT INTO MODELES_3D')) {
        state.modeles_3d.push({
          id: state.seq.mod++,
          arme_id: String(params[0]),
          composant_id: null,
          chemin_fichier: String(params[1]),
          format: String(params[2]),
          echelle: Number(params[3] ?? 1.0),
          pos_x: Number(params[4] ?? 0),
          pos_y: Number(params[5] ?? 0),
          pos_z: Number(params[6] ?? 0),
        });
        await flush();
        return toResult([]);
      }

      if (upper.startsWith('DELETE FROM COMPOSANTS WHERE ARME_ID = $1')) {
        const armeId = String(params[0]);
        state.composants = state.composants.filter((c) => c.arme_id !== armeId);
        await flush();
        return toResult([]);
      }

      if (upper.startsWith('INSERT INTO COMPOSANTS')) {
        const id = state.seq.comp++;
        state.composants.push({
          id,
          arme_id: String(params[0]),
          parent_id: params[1] === null || params[1] === undefined ? null : Number(params[1]),
          identifiant: String(params[2]),
          nom: String(params[3]),
          nom_noeud_3d: String(params[4]),
          materiau: String(params[5]),
          poids_grammes: Number(params[6] ?? 0),
          poids_cumule_grammes: Number(params[7] ?? 0),
          fonction_technique: String(params[8] ?? ''),
          description: String(params[9] ?? ''),
          niveau_profondeur: Number(params[10] ?? 1),
          url_modele_specifique: String(params[11] ?? ''),
          eclatement_x: Number(params[12] ?? 0),
          eclatement_y: Number(params[13] ?? 0),
          eclatement_z: Number(params[14] ?? 0),
          ordre: Number(params[15] ?? 0),
        });
        await flush();
        return toResult([{ id } as unknown as T]);
      }

      if (upper.startsWith('SELECT * FROM COMPOSANTS WHERE ARME_ID = ANY($1)')) {
        const ids = new Set((params[0] as string[]) ?? []);
        const rows = state.composants
          .filter((c) => ids.has(c.arme_id))
          .sort(
            (a, b) =>
              a.niveau_profondeur - b.niveau_profondeur || a.ordre - b.ordre || a.id - b.id,
          );
        return toResult(rows as unknown as T[]);
      }

      if (upper.startsWith('SELECT * FROM COMPOSANTS WHERE ARME_ID = $1')) {
        const armeId = String(params[0]);
        const rows = state.composants
          .filter((c) => c.arme_id === armeId)
          .sort(
            (a, b) =>
              a.niveau_profondeur - b.niveau_profondeur || a.ordre - b.ordre || a.id - b.id,
          );
        return toResult(rows as unknown as T[]);
      }

      return toResult([]);
    },
  };

  const runTx = async <T>(fn: (client: pg.PoolClient) => Promise<T>): Promise<T> => {
    const snapshot = JSON.stringify(state);
    suppressFlush = true;
    try {
      const result = await fn(executor as unknown as pg.PoolClient);
      suppressFlush = false;
      await flush();
      return result;
    } catch (err) {
      state = JSON.parse(snapshot) as LocalDbData;
      suppressFlush = false;
      throw err;
    }
  };

  // Seed initial si la base locale est vide
  if (state.armes.length === 0) {
    const raw = await fs.readFile(resolveCatalogJsonPath(), 'utf-8');
    const parsed = catalogueImportSchema.parse(JSON.parse(raw));
    await runTx((client) =>
      importCatalogueInTx(client, {
        titreSite: parsed.titreSite,
        nbTotalArmes: parsed.armes.length,
        categories: parsed.categories.map((c) => ({ ...c, nbArmes: c.nbArmes ?? 0 })),
        armes: parsed.armes,
      }),
    );
  }

  const adminEmail = 'admin@armurerie-enspd.cm';
  if (!state.utilisateurs.some((u) => u.email === adminEmail)) {
    const adminHash = await bcrypt.hash('Admin123!', 10);
    await executor.query(
      `INSERT INTO utilisateurs (nom, email, mot_de_passe_hash, role) VALUES ($1, $2, $3, 'ADMIN')`,
      ['Administrateur IDM', adminEmail, adminHash],
    );
  }

  const researcherEmail = 'chercheur@armurerie-enspd.cm';
  if (!state.utilisateurs.some((u) => u.email === researcherEmail)) {
    const resHash = await bcrypt.hash('Chercheur123!', 10);
    await executor.query(
      `INSERT INTO utilisateurs (nom, email, mot_de_passe_hash, role) VALUES ($1, $2, $3, 'USER')`,
      ['Chercheur ENSPD', researcherEmail, resHash],
    );
  }

  return { executor, runTx };
}
