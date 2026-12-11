import path from 'node:path';
import fs from 'node:fs/promises';
import { Router } from 'express';
import multer from 'multer';
import type pg from 'pg';
import { ApiError } from '../middleware/errorHandler.js';
import { requireAdmin } from '../middleware/auth.js';
import type { QueryExecutor } from '../db/pool.js';
import {
  armeSchema,
  catalogueImportSchema,
  importCatalogueInTx,
  parseXmiCatalogue,
  slugify,
  upsertArmeInTx,
} from '../services/catalogService.js';

const MAX_MODEL_SIZE = 5 * 1024 * 1024; // 5 Mo max (section 2.3)

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: MAX_MODEL_SIZE },
  fileFilter: (_req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase();
    if (ext === '.glb' || ext === '.gltf') {
      cb(null, true);
    } else {
      cb(new ApiError(400, 'ERR_INVALID_MIME', 'Seuls les fichiers .glb et .gltf sont autorisés.'));
    }
  },
});

export function createAdminRouter(
  db: QueryExecutor,
  runTx: <T>(fn: (client: pg.PoolClient) => Promise<T>) => Promise<T>,
  modelsDir: string,
): Router {
  const router = Router();

  router.post('/import', requireAdmin, async (req, res, next) => {
    try {
      let payload;
      if (typeof req.body?.xmi === 'string') {
        payload = parseXmiCatalogue(req.body.xmi);
      } else {
        const parsed = catalogueImportSchema.safeParse(req.body);
        if (!parsed.success) {
          throw new ApiError(
            400,
            'ERR_IMPORT_VALIDATION',
            'Catalogue JSON non conforme au métamodèle armurerieweb.',
            parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
          );
        }
        payload = {
          titreSite: parsed.data.titreSite,
          nbTotalArmes: parsed.data.armes.length,
          categories: parsed.data.categories.map((c) => ({
            ...c,
            nbArmes: c.nbArmes ?? 0,
          })),
          armes: parsed.data.armes,
        };
      }

      const result = await runTx((client) => importCatalogueInTx(client, payload));
      res.status(201).json({
        message: 'Catalogue importé avec succès.',
        ...result,
      });
    } catch (err) {
      next(err);
    }
  });

  router.post('/armes', requireAdmin, async (req, res, next) => {
    try {
      const parsed = armeSchema.safeParse(req.body);
      if (!parsed.success) {
        throw new ApiError(
          400,
          'ERR_VALIDATION',
          'Fiche arme invalide.',
          parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
        );
      }
      await runTx((client) => upsertArmeInTx(client, parsed.data));
      res.status(201).json({ message: 'Arme enregistrée.', identifiant: parsed.data.identifiant });
    } catch (err) {
      next(err);
    }
  });

  router.put('/armes/:id', requireAdmin, async (req, res, next) => {
    try {
      const bodyWithId = { ...req.body, identifiant: req.params.id };
      const parsed = armeSchema.safeParse(bodyWithId);
      if (!parsed.success) {
        throw new ApiError(
          400,
          'ERR_VALIDATION',
          'Données de mise à jour invalides.',
          parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
        );
      }
      await runTx((client) => upsertArmeInTx(client, parsed.data));
      res.json({ message: 'Arme mise à jour.', identifiant: parsed.data.identifiant });
    } catch (err) {
      next(err);
    }
  });

  router.delete('/armes/:id', requireAdmin, async (req, res, next) => {
    try {
      const delRes = await db.query('DELETE FROM armes WHERE id = $1 RETURNING id', [req.params.id]);
      if (delRes.rows.length === 0) {
        throw new ApiError(404, 'ERR_WEAPON_NOT_FOUND', `Arme '${req.params.id}' introuvable.`);
      }
      res.json({ message: 'Arme supprimée.', identifiant: req.params.id });
    } catch (err) {
      next(err);
    }
  });

  router.post('/models/upload', requireAdmin, upload.single('model'), async (req, res, next) => {
    try {
      if (!req.file) {
        throw new ApiError(400, 'ERR_NO_FILE', 'Aucun fichier .glb/.gltf fourni.');
      }
      const ext = path.extname(req.file.originalname).toLowerCase();
      if (ext === '.glb') {
        const magic = req.file.buffer.subarray(0, 4).toString('ascii');
        if (magic !== 'glTF') {
          throw new ApiError(400, 'ERR_INVALID_GLB', 'Signature binaire glTF invalide.');
        }
      }
      const base = slugify(path.basename(req.file.originalname, ext)) || `model-${Date.now()}`;
      const filename = `${base}${ext}`;
      await fs.mkdir(modelsDir, { recursive: true });
      await fs.writeFile(path.join(modelsDir, filename), req.file.buffer);
      res.status(201).json({
        urlModele: `models/${filename}`,
        formatWeb: ext === '.gltf' ? 'GLTF' : 'GLB',
        sizeBytes: req.file.size,
      });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
