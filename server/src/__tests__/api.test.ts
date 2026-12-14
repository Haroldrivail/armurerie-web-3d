import { describe, expect, it } from 'vitest';
import request from 'supertest';
import jwt from 'jsonwebtoken';
import bcrypt from 'bcryptjs';
import type pg from 'pg';
import { createApp } from '../app.js';
import { createEmbeddedLocalDb } from '../db/localStore.js';
import { getJwtSecret } from '../middleware/auth.js';
import { parseXmiCatalogue } from '../services/catalogService.js';
import type { QueryExecutor } from '../db/pool.js';

function createMockDb(): QueryExecutor {
  const adminHash = bcrypt.hashSync('Admin123!', 4);
  return {
    async query(text: string, params: unknown[] = []) {
      if (text.includes('SELECT 1')) {
        return { rows: [{ '?column?': 1 }] } as unknown as pg.QueryResult<never>;
      }
      if (text.includes('FROM categories c')) {
        return {
          rows: [
            { libelle: 'Pistolets', slug: 'pistolets', description: 'Armes de poing', nb_armes: '3' },
            { libelle: "Fusils d'assaut", slug: 'fusils-d-assaut', description: "Fusils d'épaule", nb_armes: '3' },
          ],
        } as unknown as pg.QueryResult<never>;
      }
      if (text.includes('SELECT COUNT(*)::text AS count FROM armes')) {
        return { rows: [{ count: '1' }] } as unknown as pg.QueryResult<never>;
      }
      if (text.includes('FROM armes a')) {
        if (text.includes('WHERE a.id = $1') && params[0] === 'missing') {
          return { rows: [] } as unknown as pg.QueryResult<never>;
        }
        return {
          rows: [
            {
              id: 'glock-19',
              nom: 'Glock 19',
              calibre: '9x19mm Parabellum',
              fabricant: 'Glock Ges.m.b.H.',
              pays_origine: 'Autriche',
              description: 'Pistolet compact',
              annee_introduction: 1988,
              longueur_mm: 185,
              capacite_chargeur: 15,
              systeme_fonctionnement: 'Court recul',
              portee_efficace_m: 50,
              cadence_tir_cpm: 40,
              nom_categorie: 'Pistolets',
              slug_categorie: 'pistolets',
              chemin_fichier: 'models/glock19.glb',
              format: 'GLB',
              echelle: 1.0,
              pos_x: 0,
              pos_y: 0,
              pos_z: 0,
            },
          ],
        } as unknown as pg.QueryResult<never>;
      }
      if (text.includes('FROM composants')) {
        return {
          rows: [
            {
              id: 1,
              arme_id: 'glock-19',
              parent_id: null,
              identifiant: 'g19-culasse',
              nom: 'Culasse',
              nom_noeud_3d: 'g19_culasse',
              materiau: 'Acier traité',
              poids_grammes: 340,
              poids_cumule_grammes: 354,
              fonction_technique: 'Obturation',
              description: 'Glissière supérieure',
              niveau_profondeur: 1,
              url_modele_specifique: '',
              eclatement_x: 0,
              eclatement_y: 0.4,
              eclatement_z: 0,
              ordre: 0,
            },
            {
              id: 2,
              arme_id: 'glock-19',
              parent_id: 1,
              identifiant: 'g19-percuteur',
              nom: 'Percuteur',
              nom_noeud_3d: 'g19_percuteur',
              materiau: 'Acier trempé',
              poids_grammes: 14,
              poids_cumule_grammes: 14,
              fonction_technique: 'Mise à feu',
              description: 'Percuteur interne',
              niveau_profondeur: 2,
              url_modele_specifique: '',
              eclatement_x: -0.3,
              eclatement_y: 0.2,
              eclatement_z: 0,
              ordre: 0,
            },
          ],
        } as unknown as pg.QueryResult<never>;
      }
      if (text.includes('FROM utilisateurs WHERE email')) {
        if (params[0] === 'admin@armurerie-enspd.cm') {
          return {
            rows: [
              {
                id: 1,
                nom: 'Admin',
                email: 'admin@armurerie-enspd.cm',
                mot_de_passe_hash: adminHash,
                role: 'ADMIN',
                failed_attempts: 0,
                locked_until: null,
              },
            ],
          } as unknown as pg.QueryResult<never>;
        }
        return { rows: [] } as unknown as pg.QueryResult<never>;
      }
      return { rows: [] } as unknown as pg.QueryResult<never>;
    },
  };
}

describe('API REST Armurerie 3D', () => {
  const db = createMockDb();
  const app = createApp({
    db,
    silentLogs: true,
    runTx: async (fn) => {
      const fakeClient = {
        query: async () => ({ rows: [{ id: 1 }] }),
      } as unknown as pg.PoolClient;
      return fn(fakeClient);
    },
  });

  it('GET /api/v1/categories retourne les catégories et compteurs', async () => {
    const res = await request(app).get('/api/v1/categories');
    expect(res.status).toBe(200);
    expect(res.body.categories).toHaveLength(2);
    expect(res.body.categories[0].nbArmes).toBe(3);
  });

  it('GET /api/v1/armes retourne les armes avec arbre récursif des composants', async () => {
    const res = await request(app).get('/api/v1/armes?page=1&size=12');
    expect(res.status).toBe(200);
    expect(res.body.items).toHaveLength(1);
    expect(res.body.items[0].fichesComposants[0].nom).toBe('Culasse');
    expect(res.body.items[0].fichesComposants[0].sousPieces[0].nom).toBe('Percuteur');
  });

  it('GET /api/v1/armes/missing retourne 404 normalisé', async () => {
    const res = await request(app).get('/api/v1/armes/missing');
    expect(res.status).toBe(404);
    expect(res.body.code).toBe('ERR_WEAPON_NOT_FOUND');
  });

  it('POST /api/v1/auth/login émet un JWT valide', async () => {
    const res = await request(app)
      .post('/api/v1/auth/login')
      .send({ email: 'admin@armurerie-enspd.cm', password: 'Admin123!' });
    expect(res.status).toBe(200);
    expect(res.body.token).toBeTruthy();
    expect(res.body.user.role).toBe('ADMIN');
  });

  it('POST /api/v1/admin/import refuse sans JWT (401) ou avec rôle USER (403)', async () => {
    const unauth = await request(app).post('/api/v1/admin/import').send({});
    expect(unauth.status).toBe(401);

    const userToken = jwt.sign(
      { userId: 2, email: 'user@test.cm', nom: 'User', role: 'USER' },
      getJwtSecret(),
    );
    const forbidden = await request(app)
      .post('/api/v1/admin/import')
      .set('Authorization', `Bearer ${userToken}`)
      .send({});
    expect(forbidden.status).toBe(403);
  });

  it('POST /api/v1/admin/import accepte un catalogue JSON valide avec rôle ADMIN', async () => {
    const adminToken = jwt.sign(
      { userId: 1, email: 'admin@armurerie-enspd.cm', nom: 'Admin', role: 'ADMIN' },
      getJwtSecret(),
    );
    const res = await request(app)
      .post('/api/v1/admin/import')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({
        titreSite: 'Test',
        categories: [{ libelle: 'Pistolets', slug: 'pistolets', description: '' }],
        armes: [],
      });
    expect(res.status).toBe(201);
    expect(res.body.categoriesCount).toBe(1);
  });

  it('parseXmiCatalogue parse correctement un modèle catalogue_web.xmi', () => {
    const xmi = `<?xml version="1.0" encoding="UTF-8"?>
      <armurerieweb:SiteWebArmurerie titreSite="Armurerie 3D" nbTotalArmes="1">
        <categoriesMenu libelle="Pistolets" slug="pistolets" nbArmes="1" description="Poing"/>
        <pagesArmes identifiant="g19" titre="Glock 19" calibre="9x19mm" nomCategorie="Pistolets" slugCategorie="pistolets">
          <scene3D urlModele="models/glock19.glb" formatWeb="GLB" echelle="1.0"/>
          <fichesComposants identifiant="c1" nom="Culasse" nomNoeud3D="g19_culasse" poidsGrammes="340">
            <sousPieces identifiant="c2" nom="Percuteur" nomNoeud3D="g19_percuteur" poidsGrammes="14"/>
          </fichesComposants>
        </pagesArmes>
      </armurerieweb:SiteWebArmurerie>`;
    const parsed = parseXmiCatalogue(xmi);
    expect(parsed.armes).toHaveLength(1);
    expect(parsed.armes[0].fichesComposants[0].sousPieces[0].nom).toBe('Percuteur');
  });

  it('base locale embarquée (fallback hors PostgreSQL) couvre health, 15 armes, login Admin/Chercheur et favoris', async () => {
    const embedded = await createEmbeddedLocalDb(false);
    const localApp = createApp({ db: embedded.executor, runTx: embedded.runTx, silentLogs: true });

    const health = await request(localApp).get('/api/v1/health');
    expect(health.status).toBe(200);
    expect(health.body.status).toBe('ok');

    const armes = await request(localApp).get('/api/v1/armes?page=1&size=100');
    expect(armes.status).toBe(200);
    expect(armes.body.items).toHaveLength(15);

    const login = await request(localApp)
      .post('/api/v1/auth/login')
      .send({ email: 'admin@armurerie-enspd.cm', password: 'Admin123!' });
    expect(login.status).toBe(200);
    expect(login.body.token).toBeTruthy();
    expect(login.body.user.role).toBe('ADMIN');

    const addFav = await request(localApp)
      .post('/api/v1/favoris/glock-19')
      .set('Authorization', `Bearer ${login.body.token}`);
    expect(addFav.status).toBe(201);

    const listFav = await request(localApp)
      .get('/api/v1/favoris')
      .set('Authorization', `Bearer ${login.body.token}`);
    expect(listFav.status).toBe(200);
    expect(listFav.body.favoris).toEqual(['glock-19']);
  });
});
