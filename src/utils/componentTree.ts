import type { ComposantVue, FilterState, PageDetailArme } from '../types/armurerie';

/**
 * Retourne le chemin complet [niveau1, niveau2, ..., cible] menant à un composant donné.
 */
export function findPathToComponent(
  roots: ComposantVue[],
  targetId: string,
): ComposantVue[] {
  for (const node of roots) {
    if (node.identifiant === targetId) {
      return [node];
    }
    if (node.sousPieces.length > 0) {
      const subPath = findPathToComponent(node.sousPieces, targetId);
      if (subPath.length > 0) {
        return [node, ...subPath];
      }
    }
  }
  return [];
}

/**
 * Recherche un composant par son identifiant ou son nomNoeud3D n'importe où dans l'arbre.
 */
export function findComponentById(
  roots: ComposantVue[],
  targetId: string | null,
): ComposantVue | null {
  if (!targetId) return null;
  for (const node of roots) {
    if (node.identifiant === targetId || node.nomNoeud3D === targetId) {
      return node;
    }
    const found = findComponentById(node.sousPieces, targetId);
    if (found) return found;
  }
  return null;
}

/**
 * Aplatit récursivement l'arbre des composants pour l'export PDF ou les compteurs.
 */
export function flattenComponents(roots: ComposantVue[]): ComposantVue[] {
  const result: ComposantVue[] = [];
  for (const node of roots) {
    result.push(node);
    if (node.sousPieces.length > 0) {
      result.push(...flattenComponents(node.sousPieces));
    }
  }
  return result;
}

/**
 * Filtre dynamique multi-critères du catalogue d'armes.
 */
export function filterArmes(
  armes: PageDetailArme[],
  filters: FilterState,
  favoriteIds: string[] = [],
): PageDetailArme[] {
  const q = filters.search.trim().toLowerCase();
  return armes.filter((arme) => {
    if (filters.categorie !== 'all' && arme.slugCategorie !== filters.categorie) {
      return false;
    }
    if (filters.calibre !== 'all' && arme.calibre !== filters.calibre) {
      return false;
    }
    if (filters.fabricant !== 'all' && arme.fabricant !== filters.fabricant) {
      return false;
    }
    if (filters.pays !== 'all' && arme.paysOrigine !== filters.pays) {
      return false;
    }
    if (filters.onlyFavorites && !favoriteIds.includes(arme.identifiant)) {
      return false;
    }
    if (!q) return true;

    const matchArme =
      arme.titre.toLowerCase().includes(q) ||
      arme.calibre.toLowerCase().includes(q) ||
      arme.fabricant.toLowerCase().includes(q) ||
      arme.paysOrigine.toLowerCase().includes(q) ||
      arme.nomCategorie.toLowerCase().includes(q) ||
      arme.resume.toLowerCase().includes(q);
    if (matchArme) return true;

    // Recherche également dans les noms de composants
    return flattenComponents(arme.fichesComposants).some((c) =>
      c.nom.toLowerCase().includes(q),
    );
  });
}

/**
 * Extrait les valeurs uniques triées pour les menus déroulants de filtrage.
 */
export function extractFacets(armes: PageDetailArme[]): {
  calibres: string[];
  fabricants: string[];
  pays: string[];
} {
  const calibres = new Set<string>();
  const fabricants = new Set<string>();
  const pays = new Set<string>();
  for (const a of armes) {
    if (a.calibre) calibres.add(a.calibre);
    if (a.fabricant) fabricants.add(a.fabricant);
    if (a.paysOrigine && a.paysOrigine !== 'Non précisé') pays.add(a.paysOrigine);
  }
  const sortFr = (s: Set<string>) => [...s].sort((a, b) => a.localeCompare(b, 'fr'));
  return {
    calibres: sortFr(calibres),
    fabricants: sortFr(fabricants),
    pays: sortFr(pays),
  };
}
