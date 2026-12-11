import type { NextFunction, Request, Response } from 'express';
import jwt from 'jsonwebtoken';
import type { JwtUserPayload } from '../types.js';
import { ApiError } from './errorHandler.js';

export interface AuthenticatedRequest extends Request {
  user?: JwtUserPayload;
}

export function getJwtSecret(): string {
  return process.env.JWT_SECRET || 'armurerie-3d-enspd-dev-secret-change-me';
}

export function requireAuth(
  req: AuthenticatedRequest,
  _res: Response,
  next: NextFunction,
): void {
  const header = req.headers.authorization;
  if (!header || !header.startsWith('Bearer ')) {
    next(new ApiError(401, 'ERR_UNAUTHORIZED', 'Jeton d\'authentification manquant.'));
    return;
  }
  const token = header.slice('Bearer '.length).trim();
  try {
    const decoded = jwt.verify(token, getJwtSecret()) as JwtUserPayload;
    req.user = decoded;
    next();
  } catch {
    next(new ApiError(401, 'ERR_TOKEN_INVALID', 'Jeton JWT invalide ou expiré.'));
  }
}

export function requireAdmin(
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
): void {
  requireAuth(req, res, (err) => {
    if (err) {
      next(err);
      return;
    }
    if (req.user?.role !== 'ADMIN') {
      next(new ApiError(403, 'ERR_FORBIDDEN', 'Droits administrateur requis.'));
      return;
    }
    next();
  });
}
