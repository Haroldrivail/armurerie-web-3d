import { Router } from 'express';
import type { QueryExecutor } from '../db/pool.js';
import { requireAuth, type AuthenticatedRequest } from '../middleware/auth.js';

export function createFavorisRouter(db: QueryExecutor): Router {
  const router = Router();

  router.get('/', requireAuth, async (req: AuthenticatedRequest, res, next) => {
    try {
      const rows = await db.query<{ arme_id: string }>(
        'SELECT arme_id FROM favoris WHERE utilisateur_id = $1 ORDER BY created_at DESC',
        [req.user!.userId],
      );
      res.json({ favoris: rows.rows.map((r) => r.arme_id) });
    } catch (err) {
      next(err);
    }
  });

  router.post('/:armeId', requireAuth, async (req: AuthenticatedRequest, res, next) => {
    try {
      await db.query(
        'INSERT INTO favoris (utilisateur_id, arme_id) VALUES ($1, $2) ON CONFLICT DO NOTHING',
        [req.user!.userId, req.params.armeId],
      );
      res.status(201).json({ armeId: req.params.armeId, favori: true });
    } catch (err) {
      next(err);
    }
  });

  router.delete('/:armeId', requireAuth, async (req: AuthenticatedRequest, res, next) => {
    try {
      await db.query(
        'DELETE FROM favoris WHERE utilisateur_id = $1 AND arme_id = $2',
        [req.user!.userId, req.params.armeId],
      );
      res.json({ armeId: req.params.armeId, favori: false });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
