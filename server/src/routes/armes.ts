import { Router } from 'express';
import type { QueryExecutor } from '../db/pool.js';
import { ApiError } from '../middleware/errorHandler.js';
import { getArmeById, listArmes } from '../services/catalogService.js';

export function createArmesRouter(db: QueryExecutor): Router {
  const router = Router();

  router.get('/', async (req, res, next) => {
    try {
      const page = req.query.page ? Number(req.query.page) : 1;
      const size = req.query.size ? Number(req.query.size) : 50;
      if (Number.isNaN(page) || Number.isNaN(size) || page < 1 || size < 1) {
        throw new ApiError(400, 'ERR_BAD_PAGINATION', 'Paramètres page ou size invalides.');
      }

      const result = await listArmes(db, {
        categorie: typeof req.query.categorie === 'string' ? req.query.categorie : undefined,
        calibre: typeof req.query.calibre === 'string' ? req.query.calibre : undefined,
        fabricant: typeof req.query.fabricant === 'string' ? req.query.fabricant : undefined,
        pays: typeof req.query.pays === 'string' ? req.query.pays : undefined,
        search: typeof req.query.search === 'string' ? req.query.search : undefined,
        page,
        size,
      });
      res.json(result);
    } catch (err) {
      next(err);
    }
  });

  router.get('/:id', async (req, res, next) => {
    try {
      const arme = await getArmeById(db, req.params.id);
      if (!arme) {
        throw new ApiError(404, 'ERR_WEAPON_NOT_FOUND', `Arme '${req.params.id}' introuvable.`);
      }
      res.json({ arme });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
