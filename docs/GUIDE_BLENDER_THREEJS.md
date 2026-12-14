# Guide d'intégration Blender → Three.js (Armurerie 3D)

## 1. Principe : Blender et Three.js travaillent ensemble

- **Blender** sert à **modéliser, texturer, découper en pièces et exporter** des modèles `.glb` réalistes et optimisés (compression Draco).
- **Three.js** (`Viewer3D.tsx`) reste le **moteur WebGL** qui charge vos fichiers `.glb` dans le navigateur et gère l'interactivité (raycasting, surbrillance, vue éclatée, isolation récursive sur N niveaux et fiche technique).

Pour que Three.js reconnaisse automatiquement chaque pièce et sous-pièce d'un modèle Blender, il suffit que les objets dans l'Outliner Blender respectent la hiérarchie et les noms `nomNoeud3D` définis dans `src/generated/catalogue.generated.json`.

---

## 2. Ouvrir ou régénérer les scènes `.blend` existantes

Les **15 scènes Blender éditables** du catalogue se trouvent déjà dans `blender/<identifiant>.blend` (avec matériaux PBR `Principled BSDF`, chanfreins, hiérarchie Outliner complète et piste NLA `Explode`).

Pour régénérer tous les `.blend` et exporter automatiquement les 15 `.glb` compressés **Draco** depuis Blender :

```bash
blender --background --python scripts/build_blender_assets.py
```

Pour préparer uniquement un squelette d'`Empty` pré-nommés via [blender_export_template.py](../scripts/blender_export_template.py) :

1. Ouvrez Blender → onglet **Scripting** → ouvrez `scripts/blender_export_template.py`.
2. Changez `WEAPON_ID = "glock-19"` (ou l'identifiant d'une autre arme) et cliquez sur **Run Script** (ou en ligne de commande : `blender --background --python scripts/blender_export_template.py -- --weapon glock-19 --save-blend glock19.blend`).
3. Dans l'Outliner, vous obtenez l'arbre complet (`g19_culasse` → `g19_percuteur` → `g19_ressort_percuteur`, etc.).

---

## 3. Découper un modèle existant (ex. `glock19_original.glb`)

Si vous partez du modèle monolithique archivé dans `public/models/external/glock19_original.glb` (37 Mo) :

1. **Importer** : `File → Import → glTF 2.0 (.glb/.gltf)`.
2. **Découper les pièces** : passez en **Edit Mode (`Tab`)**, sélectionnez les sommets d'une pièce (touche `L` pour sélectionner des îlots liés), puis `P → Selection` pour la séparer en un objet distinct.
3. **Parentage dans l'Outliner** : glissez chaque maillage sous son `Empty` correspondant (ou renommez directement le maillage avec le `nomNoeud3D` exact et utilisez `Ctrl+P → Object (Keep Transform)` pour respecter la hiérarchie parent/sous-pièce).
   > *Astuce :* le chargeur et `Viewer3D.tsx` tolèrent aussi les suffixes `.001` ajoutés par Blender et les tirets/casse grâce à `blenderNodeMatcher.ts`.
4. **Centrer l'origine & appliquer les transformations** : sélectionnez chaque objet → `Object → Set Origin → Origin to Geometry`, puis `Ctrl+A → All Transforms`.
5. **Alléger à moins de 5 Mo** :
   - Ajoutez un modificateur **Decimate** sur les maillages trop denses pour viser ~15 000 à 40 000 triangles au total.
   - Réduisez les textures (PNG/JPEG 1024×1024 ou 2048×2048 max).

---

## 4. Animation d'éclatement optionnelle dans Blender

Par défaut, Three.js utilise les vecteurs `(eclatementX, eclatementY, eclatementZ)` définis dans votre modèle Ecore/DSL à tous les niveaux d'isolation.

Si vous souhaitez piloter l'éclatement complet directement par une animation Blender :
- Créez une **Action** nommée `Explode` (image 1 = arme assemblée, image 60 = pièces éclatées).
- À l'export `.glb`, `Viewer3D.tsx` détecte automatiquement le clip `Explode` et le relie au curseur **Vue éclatée (0%–100%)** !

---

## 5. Paramètres d'export `.glb` recommandés (Blender 4.x)

`File → Export → glTF 2.0 (.glb)` :
- **Format** : `glTF Binary (.glb)`
- **Include** : cochez `Custom Properties` (si utilisées)
- **Transform** : cochez `+Y Up`
- **Data → Mesh** : cochez `Apply Modifiers`
- **Data → Compression** : cochez **Draco** (niveau `6`) — *les décodeurs Draco sont servis localement depuis `public/draco/` sans dépendance Internet.*

---

## 6. Valider et intégrer le `.glb`

Avant de copier le fichier dans `public/models/` (ou de le téléverser via le Panneau Administration de l'application), exécutez le validateur :

```bash
python3 scripts/validate_blender_glb.py public/models/glock19.glb --weapon glock-19
```

Pour vérifier tous les modèles du catalogue :

```bash
python3 scripts/validate_blender_glb.py --all
```
