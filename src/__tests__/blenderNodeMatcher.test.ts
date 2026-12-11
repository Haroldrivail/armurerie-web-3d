import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import {
  findObjectByBlenderName,
  normalizeBlenderName,
} from '../utils/blenderNodeMatcher';

describe('blenderNodeMatcher', () => {
  it('normalise les suffixes automatiques Blender, tirets, espaces et accents', () => {
    expect(normalizeBlenderName('g19_culasse.001')).toBe('g19_culasse');
    expect(normalizeBlenderName('G19-Culasse_Mesh')).toBe('g19_culasse');
    expect(normalizeBlenderName('  Organes Visée.002 ')).toBe('organes_visee');
  });

  it('trouve les nœuds Blender par correspondance exacte, normalisée ou suffixe', () => {
    const root = new THREE.Group();

    const exact = new THREE.Group();
    exact.name = 'g19_canon';

    const suffixed = new THREE.Group();
    suffixed.name = 'g19_culasse.001';

    const prefixed = new THREE.Group();
    prefixed.name = 'Glock_g19_percuteur';

    const viaExtra = new THREE.Group();
    viaExtra.name = 'Object_42';
    viaExtra.userData = { componentId: 'g19_extracteur' };

    root.add(exact, suffixed, prefixed, viaExtra);

    expect(findObjectByBlenderName(root, 'g19_canon')).toBe(exact);
    expect(findObjectByBlenderName(root, 'g19_culasse')).toBe(suffixed);
    expect(findObjectByBlenderName(root, 'g19_percuteur')).toBe(prefixed);
    expect(findObjectByBlenderName(root, 'g19_extracteur')).toBe(viaExtra);
    expect(findObjectByBlenderName(root, 'inexistant')).toBeNull();
  });
});
