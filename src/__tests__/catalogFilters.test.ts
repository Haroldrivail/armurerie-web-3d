import { describe, expect, it } from 'vitest';
import { catalogueData } from '../generated/catalogue.generated';
import {
  extractFacets,
  filterArmes,
  flattenComponents,
  findComponentById,
  findPathToComponent,
} from '../utils/componentTree';
import type { FilterState } from '../types/armurerie';

const BASE_FILTERS: FilterState = {
  categorie: 'all',
  calibre: 'all',
  fabricant: 'all',
  pays: 'all',
  search: '',
  onlyFavorites: false,
};

describe('Catalogue IDM & Utilitaires arborescence 3D', () => {
  it('contient exactement 15 armes réparties dans 6 catégories', () => {
    expect(catalogueData.nbTotalArmes).toBe(15);
    expect(catalogueData.armes).toHaveLength(15);
    expect(catalogueData.categories).toHaveLength(6);
  });

  it('filtre par catégorie et par critères multiples (calibre, pays, texte)', () => {
    const pistols = filterArmes(catalogueData.armes, {
      ...BASE_FILTERS,
      categorie: 'pistolets',
    });
    expect(pistols).toHaveLength(3);

    const belgian = filterArmes(catalogueData.armes, {
      ...BASE_FILTERS,
      pays: 'Belgique',
    });
    expect(belgian.map((a) => a.identifiant)).toEqual(
      expect.arrayContaining(['fn-scar-l', 'fn-p90', 'fn-minimi']),
    );

    const byComponent = filterArmes(catalogueData.armes, {
      ...BASE_FILTERS,
      search: 'Percuteur',
    });
    expect(byComponent.length).toBeGreaterThan(0);
  });

  it('trouve le chemin récursif multi-niveaux jusqu’à un sous-sous-composant (niveau 3)', () => {
    const glock = catalogueData.armes.find((a) => a.identifiant === 'glock-19')!;
    const path = findPathToComponent(glock.fichesComposants, 'g19-ressort-percuteur');
    expect(path.map((n) => n.nom)).toEqual([
      'Culasse',
      'Percuteur',
      'Ressort de percuteur',
    ]);
    expect(path[2].niveauProfondeur).toBe(3);

    const direct = findComponentById(glock.fichesComposants, 'g19_percuteur');
    expect(direct?.identifiant).toBe('g19-percuteur');
  });

  it('aplatit les composants et extrait les facettes', () => {
    const facets = extractFacets(catalogueData.armes);
    expect(facets.calibres).toContain('9x19mm Parabellum');
    expect(facets.pays).toContain('Allemagne');

    const hk = catalogueData.armes.find((a) => a.identifiant === 'hk416-a5')!;
    expect(flattenComponents(hk.fichesComposants).length).toBe(hk.nbComposants);
  });
});
