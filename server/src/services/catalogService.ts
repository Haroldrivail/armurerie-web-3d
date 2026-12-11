import { XMLParser } from 'fast-xml-parser';
import { z } from 'zod';
import type pg from 'pg';
import type {
  CataloguePayloadDto,
  ComposantVueDto,
  MenuItemDto,
  PageDetailArmeDto,
} from '../types.js';
import { ApiError } from '../middleware/errorHandler.js';
import type { QueryExecutor } from '../db/pool.js';

const composantSchema: z.ZodType<ComposantVueDto, z.ZodTypeDef, unknown> = z.lazy(() =>
  z.object({
    identifiant: z.string().min(1),
    nom: z.string().min(1),
    nomNoeud3D: z.string().min(1),
    materiau: z.string().default('Non spécifié'),
    poidsGrammes: z.number().int().min(0).default(0),
    poidsCumuleGrammes: z.number().int().min(0).default(0),
    fonctionTechnique: z.string().default(''),
    description: z.string().default(''),
    niveauProfondeur: z.number().int().min(1).default(1),
    aSousComposants: z.boolean().default(false),
    urlModeleSpecifique: z.string().default(''),
    eclatementX: z.number().default(0),
    eclatementY: z.number().default(0),
    eclatementZ: z.number().default(0),
    sousPieces: z.array(composantSchema).default([]),
  }),
);

export const armeSchema = z.object({
  identifiant: z.string().min(1),
  titre: z.string().min(1),
  sousTitre: z.string().default(''),
  calibre: z.string().min(1),
  fabricant: z.string().default(''),
  nomCategorie: z.string().min(1),
  slugCategorie: z.string().min(1),
  paysOrigine: z.string().default('Non précisé'),
  resume: z.string().default(''),
  anneeIntroduction: z.number().int().default(0),
  longueurMm: z.number().int().default(0),
  capaciteChargeur: z.number().int().default(0),
  systemeFonctionnement: z.string().default(''),
  porteeEfficaceM: z.number().int().default(0),
  cadenceTirCpm: z.number().int().default(0),
  poidsTotalGrammes: z.number().int().min(0).default(0),
  nbComposants: z.number().int().min(1).default(1),
  scene3D: z.object({
    urlModele: z.string().min(1),
    formatWeb: z.enum(['GLB', 'GLTF', 'OBJ']).default('GLB'),
    echelle: z.number().positive().default(1.0),
    posX: z.number().default(0),
    posY: z.number().default(0),
    posZ: z.number().default(0),
  }),
  fichesComposants: z.array(composantSchema).min(2),
});

export const catalogueImportSchema = z.object({
  titreSite: z.string().min(1).default('Armurerie 3D ENSPD'),
  nbTotalArmes: z.number().int().min(0).optional(),
  categories: z.array(
    z.object({
      libelle: z.string().min(1),
      slug: z.string().min(1),
      nbArmes: z.number().int().min(0).optional(),
      description: z.string().default(''),
    }),
  ),
  armes: z.array(armeSchema),
});

export function slugify(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

function asArray<T>(val: T | T[] | undefined): T[] {
  if (!val) return [];
  return Array.isArray(val) ? val : [val];
}

function mapXmiComponent(raw: Record<string, unknown>, depth: number): ComposantVueDto {
  const sousRaw = asArray(raw.sousPieces as Record<string, unknown> | Record<string, unknown>[]);
  const sousPieces = sousRaw.map((sc) => mapXmiComponent(sc, depth + 1));
  const nom = String(raw['@_nom'] ?? 'Composant');
  const poids = Number(raw['@_poidsGrammes'] ?? 0);
  const poidsCumule =
    Number(raw['@_poidsCumuleGrammes'] ?? 0) ||
    poids + sousPieces.reduce((acc, s) => acc + s.poidsCumuleGrammes, 0);

  return {
    identifiant: String(raw['@_identifiant'] ?? slugify(nom)),
    nom,
    nomNoeud3D: String(raw['@_nomNoeud3D'] ?? `node_${slugify(nom)}`),
    materiau: String(raw['@_materiau'] ?? 'Non spécifié'),
    poidsGrammes: poids,
    poidsCumuleGrammes: poidsCumule,
    fonctionTechnique: String(raw['@_fonctionTechnique'] ?? ''),
    description: String(raw['@_description'] ?? ''),
    niveauProfondeur: Number(raw['@_niveauProfondeur'] ?? depth),
    aSousComposants: sousPieces.length > 0,
    urlModeleSpecifique: String(raw['@_urlModeleSpecifique'] ?? ''),
    eclatementX: Number(raw['@_eclatementX'] ?? 0),
    eclatementY: Number(raw['@_eclatementY'] ?? 0),
    eclatementZ: Number(raw['@_eclatementZ'] ?? 0),
    sousPieces,
  };
}

export function parseXmiCatalogue(xmlString: string): CataloguePayloadDto {
  const parser = new XMLParser({
    ignoreAttributes: false,
    attributeNamePrefix: '@_',
    removeNSPrefix: true,
  });
  const parsed = parser.parse(xmlString) as Record<string, unknown>;
  const root = (parsed.SiteWebArmurerie ?? parsed) as Record<string, unknown>;
  if (!root || (!root.pagesArmes && !root.categoriesMenu)) {
    throw new ApiError(400, 'ERR_XMI_INVALID', 'Structure XMI armurerieweb invalide.');
  }

  const categories = asArray(root.categoriesMenu as Record<string, unknown>[]).map((cat) => ({
    libelle: String(cat['@_libelle'] ?? ''),
    slug: String(cat['@_slug'] ?? slugify(String(cat['@_libelle'] ?? ''))),
    nbArmes: Number(cat['@_nbArmes'] ?? 0),
    description: String(cat['@_description'] ?? ''),
  }));

  const armes = asArray(root.pagesArmes as Record<string, unknown>[]).map((a) => {
    const s3d = (a.scene3D ?? {}) as Record<string, unknown>;
    const comps = asArray(a.fichesComposants as Record<string, unknown>[]).map((c) =>
      mapXmiComponent(c, 1),
    );
    const fmt = String(s3d['@_formatWeb'] ?? 'GLB').toUpperCase();
    return {
      identifiant: String(a['@_identifiant'] ?? ''),
      titre: String(a['@_titre'] ?? ''),
      sousTitre: String(a['@_sousTitre'] ?? ''),
      calibre: String(a['@_calibre'] ?? ''),
      fabricant: String(a['@_fabricant'] ?? ''),
      nomCategorie: String(a['@_nomCategorie'] ?? ''),
      slugCategorie: String(a['@_slugCategorie'] ?? ''),
      paysOrigine: String(a['@_paysOrigine'] ?? 'Non précisé'),
      resume: String(a['@_resume'] ?? ''),
      anneeIntroduction: Number(a['@_anneeIntroduction'] ?? 0),
      longueurMm: Number(a['@_longueurMm'] ?? 0),
      capaciteChargeur: Number(a['@_capaciteChargeur'] ?? 0),
      systemeFonctionnement: String(a['@_systemeFonctionnement'] ?? ''),
      porteeEfficaceM: Number(a['@_porteeEfficaceM'] ?? 0),
      cadenceTirCpm: Number(a['@_cadenceTirCpm'] ?? 0),
      poidsTotalGrammes: Number(a['@_poidsTotalGrammes'] ?? 0),
      nbComposants: Number(a['@_nbComposants'] ?? comps.length),
      scene3D: {
        urlModele: String(s3d['@_urlModele'] ?? 'models/glock19.glb'),
        formatWeb: (fmt === 'GLTF' || fmt === 'OBJ' ? fmt : 'GLB') as 'GLB' | 'GLTF' | 'OBJ',
        echelle: Number(s3d['@_echelle'] ?? 1.0) || 1.0,
        posX: Number(s3d['@_posX'] ?? 0),
        posY: Number(s3d['@_posY'] ?? 0),
        posZ: Number(s3d['@_posZ'] ?? 0),
      },
      fichesComposants: comps,
    };
  });

  return {
    titreSite: String(root['@_titreSite'] ?? 'Armurerie 3D ENSPD'),
    nbTotalArmes: armes.length,
    categories,
    armes,
  };
}

interface ComposantRow {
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

export function buildComponentTree(rows: ComposantRow[]): ComposantVueDto[] {
  const byId = new Map<number, ComposantVueDto & { _parentId: number | null }>();
  for (const row of rows) {
    byId.set(row.id, {
      identifiant: row.identifiant,
      nom: row.nom,
      nomNoeud3D: row.nom_noeud_3d,
      materiau: row.materiau,
      poidsGrammes: row.poids_grammes,
      poidsCumuleGrammes: row.poids_cumule_grammes,
      fonctionTechnique: row.fonction_technique,
      description: row.description,
      niveauProfondeur: row.niveau_profondeur,
      aSousComposants: false,
      urlModeleSpecifique: row.url_modele_specifique,
      eclatementX: row.eclatement_x,
      eclatementY: row.eclatement_y,
      eclatementZ: row.eclatement_z,
      sousPieces: [],
      _parentId: row.parent_id,
    });
  }

  const roots: ComposantVueDto[] = [];
  for (const node of byId.values()) {
    if (node._parentId !== null && byId.has(node._parentId)) {
      const parent = byId.get(node._parentId)!;
      parent.sousPieces.push(node);
      parent.aSousComposants = true;
    } else {
      roots.push(node);
    }
  }

  const stripMeta = (n: ComposantVueDto & { _parentId?: number | null }): ComposantVueDto => {
    delete n._parentId;
    n.sousPieces = n.sousPieces.map((sc) => stripMeta(sc));
    return n;
  };
  return roots.map(stripMeta);
}

export async function listCategories(db: QueryExecutor): Promise<MenuItemDto[]> {
  const res = await db.query<{
    libelle: string;
    slug: string;
    description: string;
    nb_armes: string;
  }>(`
    SELECT c.nom AS libelle, c.code_categorie AS slug, c.description, COUNT(a.id)::text AS nb_armes
    FROM categories c
    LEFT JOIN armes a ON a.categorie_id = c.id
    GROUP BY c.id
    ORDER BY c.id ASC
  `);
  return res.rows.map((r) => ({
    libelle: r.libelle,
    slug: r.slug,
    description: r.description || '',
    nbArmes: Number(r.nb_armes),
  }));
}

export interface ArmeFilterQuery {
  categorie?: string;
  calibre?: string;
  fabricant?: string;
  pays?: string;
  search?: string;
  page?: number;
  size?: number;
}

export async function listArmes(
  db: QueryExecutor,
  query: ArmeFilterQuery,
): Promise<{
  items: PageDetailArmeDto[];
  total: number;
  page: number;
  size: number;
}> {
  const page = Math.max(1, Number(query.page || 1));
  const size = Math.min(100, Math.max(1, Number(query.size || 50)));
  const offset = (page - 1) * size;

  const where: string[] = [];
  const params: unknown[] = [];

  if (query.categorie && query.categorie !== 'all') {
    params.push(query.categorie);
    where.push(`c.code_categorie = $${params.length}`);
  }
  if (query.calibre) {
    params.push(query.calibre);
    where.push(`a.calibre = $${params.length}`);
  }
  if (query.fabricant) {
    params.push(query.fabricant);
    where.push(`a.fabricant = $${params.length}`);
  }
  if (query.pays) {
    params.push(query.pays);
    where.push(`a.pays_origine = $${params.length}`);
  }
  if (query.search && query.search.trim()) {
    params.push(`%${query.search.trim()}%`);
    const p = `$${params.length}`;
    where.push(
      `(a.nom ILIKE ${p} OR a.calibre ILIKE ${p} OR a.fabricant ILIKE ${p} OR a.pays_origine ILIKE ${p})`,
    );
  }

  const whereSql = where.length ? `WHERE ${where.join(' AND ')}` : '';
  const countRes = await db.query<{ count: string }>(
    `SELECT COUNT(*)::text AS count FROM armes a JOIN categories c ON c.id = a.categorie_id ${whereSql}`,
    params,
  );
  const total = Number(countRes.rows[0]?.count ?? 0);

  const listParams = [...params, size, offset];
  const armesRes = await db.query<Record<string, unknown>>(
    `
    SELECT a.*, c.nom AS nom_categorie, c.code_categorie AS slug_categorie,
           m.chemin_fichier, m.format, m.echelle, m.pos_x, m.pos_y, m.pos_z
    FROM armes a
    JOIN categories c ON c.id = a.categorie_id
    LEFT JOIN modeles_3d m ON m.arme_id = a.id AND m.composant_id IS NULL
    ${whereSql}
    ORDER BY c.id ASC, a.nom ASC
    LIMIT $${listParams.length - 1} OFFSET $${listParams.length}
    `,
    listParams,
  );

  const ids = armesRes.rows.map((r) => String(r.id));
  const compMap = new Map<string, ComposantRow[]>();
  if (ids.length > 0) {
    const compRes = await db.query<ComposantRow>(
      `SELECT * FROM composants WHERE arme_id = ANY($1) ORDER BY niveau_profondeur ASC, ordre ASC, id ASC`,
      [ids],
    );
    for (const row of compRes.rows) {
      const arr = compMap.get(row.arme_id) ?? [];
      arr.push(row);
      compMap.set(row.arme_id, arr);
    }
  }

  const items: PageDetailArmeDto[] = armesRes.rows.map((r) => {
    const id = String(r.id);
    const rows = compMap.get(id) ?? [];
    const tree = buildComponentTree(rows);
    const poidsTotal = tree.reduce((acc, cp) => acc + cp.poidsCumuleGrammes, 0);
    return {
      identifiant: id,
      titre: String(r.nom),
      sousTitre: `${r.calibre}${r.fabricant ? ` - ${r.fabricant}` : ''}`,
      calibre: String(r.calibre),
      fabricant: String(r.fabricant || ''),
      nomCategorie: String(r.nom_categorie),
      slugCategorie: String(r.slug_categorie),
      paysOrigine: String(r.pays_origine || 'Non précisé'),
      resume: String(r.description || ''),
      anneeIntroduction: Number(r.annee_introduction || 0),
      longueurMm: Number(r.longueur_mm || 0),
      capaciteChargeur: Number(r.capacite_chargeur || 0),
      systemeFonctionnement: String(r.systeme_fonctionnement || ''),
      porteeEfficaceM: Number(r.portee_efficace_m || 0),
      cadenceTirCpm: Number(r.cadence_tir_cpm || 0),
      poidsTotalGrammes: poidsTotal,
      nbComposants: rows.length,
      scene3D: {
        urlModele: String(r.chemin_fichier || 'models/glock19.glb'),
        formatWeb: (String(r.format || 'GLB') as 'GLB' | 'GLTF' | 'OBJ'),
        echelle: Number(r.echelle || 1.0),
        posX: Number(r.pos_x || 0),
        posY: Number(r.pos_y || 0),
        posZ: Number(r.pos_z || 0),
      },
      fichesComposants: tree,
    };
  });

  return { items, total, page, size };
}

export async function getArmeById(
  db: QueryExecutor,
  id: string,
): Promise<PageDetailArmeDto | null> {
  const armeRes = await db.query<Record<string, unknown>>(
    `
    SELECT a.*, c.nom AS nom_categorie, c.code_categorie AS slug_categorie,
           m.chemin_fichier, m.format, m.echelle, m.pos_x, m.pos_y, m.pos_z
    FROM armes a
    JOIN categories c ON c.id = a.categorie_id
    LEFT JOIN modeles_3d m ON m.arme_id = a.id AND m.composant_id IS NULL
    WHERE a.id = $1
    `,
    [id],
  );
  if (armeRes.rows.length === 0) return null;
  const r = armeRes.rows[0];
  const compRes = await db.query<ComposantRow>(
    `SELECT * FROM composants WHERE arme_id = $1 ORDER BY niveau_profondeur ASC, ordre ASC, id ASC`,
    [id],
  );
  const tree = buildComponentTree(compRes.rows);
  const poidsTotal = tree.reduce((acc, cp) => acc + cp.poidsCumuleGrammes, 0);
  return {
    identifiant: String(r.id),
    titre: String(r.nom),
    sousTitre: `${r.calibre}${r.fabricant ? ` - ${r.fabricant}` : ''}`,
    calibre: String(r.calibre),
    fabricant: String(r.fabricant || ''),
    nomCategorie: String(r.nom_categorie),
    slugCategorie: String(r.slug_categorie),
    paysOrigine: String(r.pays_origine || 'Non précisé'),
    resume: String(r.description || ''),
    anneeIntroduction: Number(r.annee_introduction || 0),
    longueurMm: Number(r.longueur_mm || 0),
    capaciteChargeur: Number(r.capacite_chargeur || 0),
    systemeFonctionnement: String(r.systeme_fonctionnement || ''),
    porteeEfficaceM: Number(r.portee_efficace_m || 0),
    cadenceTirCpm: Number(r.cadence_tir_cpm || 0),
    poidsTotalGrammes: poidsTotal,
    nbComposants: compRes.rows.length,
    scene3D: {
      urlModele: String(r.chemin_fichier || 'models/glock19.glb'),
      formatWeb: (String(r.format || 'GLB') as 'GLB' | 'GLTF' | 'OBJ'),
      echelle: Number(r.echelle || 1.0),
      posX: Number(r.pos_x || 0),
      posY: Number(r.pos_y || 0),
      posZ: Number(r.pos_z || 0),
    },
    fichesComposants: tree,
  };
}

async function insertComposantRecursif(
  client: pg.PoolClient,
  armeId: string,
  parentId: number | null,
  comp: ComposantVueDto,
  depth: number,
  ordre: number,
): Promise<void> {
  const poidsCumule =
    comp.poidsCumuleGrammes ||
    comp.poidsGrammes + comp.sousPieces.reduce((acc, s) => acc + s.poidsCumuleGrammes, 0);

  const res = await client.query<{ id: number }>(
    `
    INSERT INTO composants (
      arme_id, parent_id, identifiant, nom, nom_noeud_3d, materiau,
      poids_grammes, poids_cumule_grammes, fonction_technique, description,
      niveau_profondeur, url_modele_specifique, eclatement_x, eclatement_y, eclatement_z, ordre
    ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16)
    RETURNING id
    `,
    [
      armeId,
      parentId,
      comp.identifiant,
      comp.nom,
      comp.nomNoeud3D,
      comp.materiau,
      comp.poidsGrammes,
      poidsCumule,
      comp.fonctionTechnique,
      comp.description,
      depth,
      comp.urlModeleSpecifique || '',
      comp.eclatementX || 0,
      comp.eclatementY || 0,
      comp.eclatementZ || 0,
      ordre,
    ],
  );
  const newId = res.rows[0].id;
  for (let i = 0; i < comp.sousPieces.length; i++) {
    await insertComposantRecursif(client, armeId, newId, comp.sousPieces[i], depth + 1, i);
  }
}

export async function upsertArmeInTx(
  client: pg.PoolClient,
  arme: PageDetailArmeDto,
): Promise<void> {
  let catRes = await client.query<{ id: number }>(
    `SELECT id FROM categories WHERE code_categorie = $1`,
    [arme.slugCategorie],
  );
  if (catRes.rows.length === 0) {
    catRes = await client.query<{ id: number }>(
      `INSERT INTO categories (code_categorie, nom, description) VALUES ($1, $2, '') RETURNING id`,
      [arme.slugCategorie, arme.nomCategorie],
    );
  }
  const categorieId = catRes.rows[0].id;

  await client.query(
    `
    INSERT INTO armes (
      id, nom, calibre, fabricant, pays_origine, description,
      annee_introduction, longueur_mm, capacite_chargeur,
      systeme_fonctionnement, portee_efficace_m, cadence_tir_cpm, categorie_id
    ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
    ON CONFLICT (id) DO UPDATE SET
      nom = EXCLUDED.nom,
      calibre = EXCLUDED.calibre,
      fabricant = EXCLUDED.fabricant,
      pays_origine = EXCLUDED.pays_origine,
      description = EXCLUDED.description,
      annee_introduction = EXCLUDED.annee_introduction,
      longueur_mm = EXCLUDED.longueur_mm,
      capacite_chargeur = EXCLUDED.capacite_chargeur,
      systeme_fonctionnement = EXCLUDED.systeme_fonctionnement,
      portee_efficace_m = EXCLUDED.portee_efficace_m,
      cadence_tir_cpm = EXCLUDED.cadence_tir_cpm,
      categorie_id = EXCLUDED.categorie_id
    `,
    [
      arme.identifiant,
      arme.titre,
      arme.calibre,
      arme.fabricant,
      arme.paysOrigine,
      arme.resume,
      arme.anneeIntroduction || 0,
      arme.longueurMm || 0,
      arme.capaciteChargeur || 0,
      arme.systemeFonctionnement || '',
      arme.porteeEfficaceM || 0,
      arme.cadenceTirCpm || 0,
      categorieId,
    ],
  );

  await client.query(`DELETE FROM modeles_3d WHERE arme_id = $1`, [arme.identifiant]);
  await client.query(
    `
    INSERT INTO modeles_3d (arme_id, composant_id, chemin_fichier, format, echelle, pos_x, pos_y, pos_z)
    VALUES ($1, NULL, $2, $3, $4, $5, $6, $7)
    `,
    [
      arme.identifiant,
      arme.scene3D.urlModele,
      arme.scene3D.formatWeb,
      arme.scene3D.echelle || 1.0,
      arme.scene3D.posX || 0,
      arme.scene3D.posY || 0,
      arme.scene3D.posZ || 0,
    ],
  );

  await client.query(`DELETE FROM composants WHERE arme_id = $1`, [arme.identifiant]);
  for (let i = 0; i < arme.fichesComposants.length; i++) {
    await insertComposantRecursif(client, arme.identifiant, null, arme.fichesComposants[i], 1, i);
  }
}

export async function importCatalogueInTx(
  client: pg.PoolClient,
  payload: CataloguePayloadDto,
): Promise<{ categoriesCount: number; armesCount: number }> {
  for (const cat of payload.categories) {
    await client.query(
      `
      INSERT INTO categories (code_categorie, nom, description)
      VALUES ($1, $2, $3)
      ON CONFLICT (code_categorie) DO UPDATE SET
        nom = EXCLUDED.nom,
        description = EXCLUDED.description
      `,
      [cat.slug, cat.libelle, cat.description || ''],
    );
  }
  for (const arme of payload.armes) {
    await upsertArmeInTx(client, arme);
  }
  return {
    categoriesCount: payload.categories.length,
    armesCount: payload.armes.length,
  };
}
