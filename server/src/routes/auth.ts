import { Router } from 'express';
import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { z } from 'zod';
import { ApiError } from '../middleware/errorHandler.js';
import { getJwtSecret, requireAuth, type AuthenticatedRequest } from '../middleware/auth.js';
import type { QueryExecutor } from '../db/pool.js';

const loginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(6),
});

const registerSchema = z.object({
  nom: z.string().min(2).max(120),
  email: z.string().email(),
  password: z.string().min(8).max(100),
});

export function createAuthRouter(db: QueryExecutor): Router {
  const router = Router();

  router.post('/register', async (req, res, next) => {
    try {
      const parsed = registerSchema.safeParse(req.body);
      if (!parsed.success) {
        throw new ApiError(
          400,
          'ERR_VALIDATION',
          'Données d\'inscription invalides.',
          parsed.error.issues.map((i) => i.message),
        );
      }
      const { nom, email, password } = parsed.data;
      const existing = await db.query<{ id: number }>(
        'SELECT id FROM utilisateurs WHERE email = $1',
        [email.toLowerCase()],
      );
      if (existing.rows.length > 0) {
        throw new ApiError(409, 'ERR_EMAIL_EXISTS', 'Un compte existe déjà avec cet e-mail.');
      }

      const hash = await bcrypt.hash(password, 12);
      const inserted = await db.query<{ id: number; nom: string; email: string; role: 'USER' | 'ADMIN' }>(
        `INSERT INTO utilisateurs (nom, email, mot_de_passe_hash, role)
         VALUES ($1, $2, $3, 'USER')
         RETURNING id, nom, email, role`,
        [nom.trim(), email.toLowerCase(), hash],
      );
      const user = inserted.rows[0];
      const token = jwt.sign(
        { userId: user.id, email: user.email, nom: user.nom, role: user.role },
        getJwtSecret(),
        { expiresIn: '24h' },
      );

      res.status(201).json({
        token,
        user: { id: user.id, nom: user.nom, email: user.email, role: user.role },
      });
    } catch (err) {
      next(err);
    }
  });

  router.post('/login', async (req, res, next) => {
    try {
      const parsed = loginSchema.safeParse(req.body);
      if (!parsed.success) {
        throw new ApiError(400, 'ERR_VALIDATION', 'Identifiants mal formés.');
      }
      const { email, password } = parsed.data;
      const userRes = await db.query<{
        id: number;
        nom: string;
        email: string;
        mot_de_passe_hash: string;
        role: 'USER' | 'ADMIN';
        failed_attempts: number;
        locked_until: string | null;
      }>(
        `SELECT id, nom, email, mot_de_passe_hash, role, failed_attempts, locked_until
         FROM utilisateurs WHERE email = $1`,
        [email.toLowerCase()],
      );

      if (userRes.rows.length === 0) {
        throw new ApiError(401, 'ERR_AUTH_FAILED', 'E-mail ou mot de passe incorrect.');
      }

      const user = userRes.rows[0];
      if (user.locked_until && new Date(user.locked_until).getTime() > Date.now()) {
        throw new ApiError(
          423,
          'ERR_ACCOUNT_LOCKED',
          'Compte temporairement bloqué après 5 tentatives échouées. Réessayez plus tard.',
        );
      }

      const valid = await bcrypt.compare(password, user.mot_de_passe_hash);
      if (!valid) {
        const nextAttempts = (user.failed_attempts || 0) + 1;
        const lockSql = nextAttempts >= 5 ? "NOW() + INTERVAL '15 minutes'" : 'NULL';
        await db.query(
          `UPDATE utilisateurs SET failed_attempts = $1, locked_until = ${lockSql} WHERE id = $2`,
          [nextAttempts, user.id],
        );
        throw new ApiError(401, 'ERR_AUTH_FAILED', 'E-mail ou mot de passe incorrect.');
      }

      await db.query(
        'UPDATE utilisateurs SET failed_attempts = 0, locked_until = NULL WHERE id = $1',
        [user.id],
      );

      const token = jwt.sign(
        { userId: user.id, email: user.email, nom: user.nom, role: user.role },
        getJwtSecret(),
        { expiresIn: '24h' },
      );

      res.json({
        token,
        user: { id: user.id, nom: user.nom, email: user.email, role: user.role },
      });
    } catch (err) {
      next(err);
    }
  });

  router.get('/me', requireAuth, (req: AuthenticatedRequest, res) => {
    res.json({ user: req.user });
  });

  return router;
}
