# Armurerie 3D ENSPD

Plateforme web interactive de présentation et d'exploration mécanique d'armes en 3D, connectée à une chaîne d'Ingénierie Dirigée par les Modèles (Eclipse EMF/Ecore, OCL, Xtext, ATL, Acceleo 4).

## Fonctionnalités

- Catalogue de 15 armes classées en 6 catégories avec recherche et filtrage dynamique (catégorie, calibre, fabricant, pays, favoris, ...).
- Visualisation et manipulation 3D temps réel avec Three.js et modèles Blender `.glb` compressés Draco.
- Survol et clic sur chaque composant avec isolation récursive multi-niveaux, mode Rayon-X et vue éclatée continue (`0 %` à `100 %`).
- Mode plein écran natif intégrant un cadre d'arborescence flottant au survol (épinglable) et une mini-fiche technique.
- Fiche technique détaillée pour chaque arme ou composant sélectionné (matériau, masse, fonction mécanique, caractéristiques) et export PDF.
- Authentification JWT, gestion des favoris et espace d'administration (import de modèles JSON ou `catalogue_web.xmi`, gestion des armes et upload de fichiers `.glb`).

## Technologies

- **Chaîne IDM** : Eclipse Ecore, OCL, Xtext (`.arm`), ATL (`catalogue_web.xmi`), Acceleo 4.
- **Modélisation 3D** : Blender, glTF 2.0 binaire (`.glb`), compression Draco.
- **Frontend** : React 18, TypeScript, Tailwind CSS, Three.js, Vite, jsPDF.
- **Backend** : Node.js, Express, TypeScript, JWT, BCrypt, Swagger/OpenAPI.
- **Données** : PostgreSQL 16 (avec bascule automatique sur une base JSON locale en développement sans Docker).

## Structure du projet

- `src/` : interface React, visionneuse Three.js (`Viewer3D`), arborescence des pièces, fiches techniques et catalogue généré (`src/generated/`).
- `server/` : API REST Express (`/api/v1`), schéma SQL, seed et base locale de secours.
- `public/models/` et `public/draco/` : modèles 3D `.glb` et décodeurs Draco locaux.
- `blender/` : fichiers sources `.blend` des 15 armes.
- `scripts/` : scripts Python de synchronisation IDM, de génération Blender et de validation des modèles `.glb`.
- `docs/GUIDE_BLENDER_THREEJS.md` : guide d'intégration entre Blender et Three.js.

## Prérequis

- Node.js 20+ et npm 10+
- Docker et Docker Compose (optionnel, pour lancer PostgreSQL 16 et Nginx)
- Python 3.10+ et Blender (optionnel, uniquement pour régénérer les modèles 3D)

## Installation et lancement

### En local (sans Docker)

```bash
npm install
cd server && npm install && cd ..
npm run dev
```

L'application s'ouvre sur `http://localhost:5173` et démarre automatiquement l'API sur `http://localhost:4000`. Si PostgreSQL n'est pas configuré sur la machine, une base locale persistante (`server/data/local-db.json`) prend automatiquement le relais.

### Avec Docker Compose (PostgreSQL 16 + API + Nginx)

```bash
docker compose up --build
```

- Application web : `http://localhost:8080`
- Documentation API Swagger : `http://localhost:4000/api/v1/docs`

## Comptes de démonstration

- **Administrateur** : `admin@armurerie-enspd.cm` / `Admin123!`
- **Chercheur** : `chercheur@armurerie-enspd.cm` / `Chercheur123!`

## Commandes utiles

- `npm run dev` : lance le frontend Vite et l'API backend.
- `npm test` : exécute les tests unitaires et d'intégration (frontend et API).
- `npm run typecheck` : vérifie le typage TypeScript.
- `npm run build` : génère le build de production dans `dist/`.
- `python3 scripts/build_idm_catalog.py` : synchronise les modèles IDM (`.arm`, `.xmi`, JSON/TS et SQL).
- `blender --background --python scripts/build_blender_assets.py` : régénère les scènes `.blend` et exporte les `.glb`.
- `python3 scripts/validate_blender_glb.py --all` : vérifie la conformité des 15 modèles `.glb`.
