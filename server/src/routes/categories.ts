import { Router } from 'express';
import type { QueryExecutor } from '../db/pool.js';
import { listCategories } from '../services/catalogService.js';

export function createCategoriesRouter(db: QueryExecutor): Router {
  const router = Router();

  router.get('/', async (_req, res, next) => {
    try {
      const categories = await listCategories(db);
      res.json({ categories });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
