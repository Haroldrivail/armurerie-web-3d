import { catalogueData as localCatalogue } from '../generated/catalogue.generated';
import type {
  AuthResponse,
  CatalogueData,
  MenuItem,
  PageDetailArme,
  UserProfile,
} from '../types/armurerie';

const API_BASE = import.meta.env.VITE_API_URL || '/api/v1';
const TOKEN_KEY = 'armurerie3d_jwt';

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignorer si storage indisponible
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.message || `Erreur HTTP ${res.status}`);
  }
  return data as T;
}

export async function loadCatalogue(): Promise<{
  data: CatalogueData;
  source: 'api' | 'local';
}> {
  try {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 1200);
    const healthRes = await fetch(`${API_BASE}/health`, { signal: controller.signal });
    const healthJson = (await healthRes.json().catch(() => ({}))) as {
      status?: string;
      offline?: boolean;
    };
    if (!healthRes.ok || healthJson.offline || healthJson.status === 'offline') {
      window.clearTimeout(timer);
      return { source: 'local', data: localCatalogue };
    }

    const [catRes, armesRes] = await Promise.all([
      fetch(`${API_BASE}/categories`, { signal: controller.signal }),
      fetch(`${API_BASE}/armes?page=1&size=100`, { signal: controller.signal }),
    ]);
    window.clearTimeout(timer);

    if (!catRes.ok || !armesRes.ok) {
      throw new Error('API non disponible');
    }
    const catJson = (await catRes.json()) as { categories: MenuItem[] };
    const armesJson = (await armesRes.json()) as { items: PageDetailArme[]; total: number };
    if (!armesJson.items || armesJson.items.length === 0) {
      throw new Error('Base vide');
    }
    return {
      source: 'api',
      data: {
        titreSite: localCatalogue.titreSite,
        nbTotalArmes: armesJson.total || armesJson.items.length,
        categories: catJson.categories,
        armes: armesJson.items,
      },
    };
  } catch {
    return { source: 'local', data: localCatalogue };
  }
}

export async function loginUser(email: string, password: string): Promise<AuthResponse> {
  const res = await apiFetch<AuthResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(res.token);
  return res;
}

export async function registerUser(
  nom: string,
  email: string,
  password: string,
): Promise<AuthResponse> {
  const res = await apiFetch<AuthResponse>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ nom, email, password }),
  });
  setStoredToken(res.token);
  return res;
}

export async function fetchCurrentUser(): Promise<UserProfile | null> {
  if (!getStoredToken()) return null;
  try {
    const res = await apiFetch<{ user: UserProfile & { userId?: number } }>('/auth/me');
    return {
      id: res.user.id ?? res.user.userId ?? 0,
      nom: res.user.nom,
      email: res.user.email,
      role: res.user.role,
    };
  } catch {
    setStoredToken(null);
    return null;
  }
}

export async function fetchFavorites(): Promise<string[]> {
  if (!getStoredToken()) return [];
  try {
    const res = await apiFetch<{ favoris: string[] }>('/favoris');
    return res.favoris;
  } catch {
    return [];
  }
}

export async function toggleFavoriteApi(armeId: string, isCurrentlyFav: boolean): Promise<void> {
  await apiFetch(`/favoris/${encodeURIComponent(armeId)}`, {
    method: isCurrentlyFav ? 'DELETE' : 'POST',
  });
}

export async function importCatalogueAdmin(payload: unknown): Promise<{
  message: string;
  categoriesCount: number;
  armesCount: number;
}> {
  return apiFetch('/admin/import', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function upsertArmeAdmin(arme: PageDetailArme, isNew: boolean): Promise<void> {
  await apiFetch(isNew ? '/admin/armes' : `/admin/armes/${encodeURIComponent(arme.identifiant)}`, {
    method: isNew ? 'POST' : 'PUT',
    body: JSON.stringify(arme),
  });
}

export async function deleteArmeAdmin(armeId: string): Promise<void> {
  await apiFetch(`/admin/armes/${encodeURIComponent(armeId)}`, {
    method: 'DELETE',
  });
}

export async function uploadGlbModelAdmin(file: File): Promise<{
  urlModele: string;
  formatWeb: 'GLB' | 'GLTF';
  sizeBytes: number;
}> {
  const form = new FormData();
  form.append('model', file);
  return apiFetch('/admin/models/upload', {
    method: 'POST',
    body: form,
  });
}
