import type * as THREE from 'three';

/**
 * Normalise un nom d'objet issu de Blender pour tolérer les suffixes automatiques (.001, _mesh),
 * la casse, les accents, les espaces et les tirets.
 */
export function normalizeBlenderName(name: string): string {
  return name
    .trim()
    .replace(/\.\d{3,}$/g, '')
    .replace(/_mesh$/i, '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[\s-]+/g, '_');
}

/**
 * Recherche un Object3D dans une scène glTF exportée depuis Blender :
 * 1) correspondance exacte sur `name` ou `userData.componentId`
 * 2) correspondance après normalisation Blender (.001, tirets, casse)
 * 3) correspondance par suffixe normalisé (ex: `Arme_g19_culasse` -> `g19_culasse`)
 */
export function findObjectByBlenderName(
  root: THREE.Object3D,
  expectedNodeName: string,
): THREE.Object3D | null {
  if (!expectedNodeName) return null;
  const expectedNorm = normalizeBlenderName(expectedNodeName);

  let exactMatch: THREE.Object3D | null = null;
  let normMatch: THREE.Object3D | null = null;
  let suffixMatch: THREE.Object3D | null = null;

  root.traverse((obj) => {
    if (exactMatch) return;

    if (
      obj.name === expectedNodeName ||
      obj.userData?.componentId === expectedNodeName
    ) {
      exactMatch = obj;
      return;
    }

    if (!obj.name) return;
    const objNorm = normalizeBlenderName(obj.name);
    if (!normMatch && objNorm === expectedNorm) {
      normMatch = obj;
      return;
    }

    if (!suffixMatch && expectedNorm.length >= 3 && objNorm.endsWith(`_${expectedNorm}`)) {
      suffixMatch = obj;
    }
  });

  return exactMatch ?? normMatch ?? suffixMatch;
}
