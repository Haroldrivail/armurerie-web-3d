-- Schéma PostgreSQL 16 — Armurerie 3D ENSPD (conforme section 3.5)

CREATE TABLE IF NOT EXISTS categories (
  id SERIAL PRIMARY KEY,
  code_categorie VARCHAR(80) UNIQUE NOT NULL,
  nom VARCHAR(120) NOT NULL,
  description TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS armes (
  id VARCHAR(80) PRIMARY KEY,
  nom VARCHAR(150) NOT NULL,
  calibre VARCHAR(80) NOT NULL,
  fabricant VARCHAR(120) DEFAULT '',
  pays_origine VARCHAR(100) DEFAULT '',
  description TEXT DEFAULT '',
  annee_introduction INT DEFAULT 0,
  longueur_mm INT DEFAULT 0,
  capacite_chargeur INT DEFAULT 0,
  systeme_fonctionnement VARCHAR(200) DEFAULT '',
  portee_efficace_m INT DEFAULT 0,
  cadence_tir_cpm INT DEFAULT 0,
  categorie_id INT NOT NULL REFERENCES categories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS composants (
  id SERIAL PRIMARY KEY,
  arme_id VARCHAR(80) NOT NULL REFERENCES armes(id) ON DELETE CASCADE,
  parent_id INT REFERENCES composants(id) ON DELETE CASCADE,
  identifiant VARCHAR(120) NOT NULL,
  nom VARCHAR(150) NOT NULL,
  nom_noeud_3d VARCHAR(150) NOT NULL,
  materiau VARCHAR(120) DEFAULT '',
  poids_grammes INT NOT NULL DEFAULT 0 CHECK (poids_grammes >= 0),
  poids_cumule_grammes INT NOT NULL DEFAULT 0 CHECK (poids_cumule_grammes >= 0),
  fonction_technique TEXT DEFAULT '',
  description TEXT DEFAULT '',
  niveau_profondeur INT NOT NULL DEFAULT 1,
  url_modele_specifique VARCHAR(255) DEFAULT '',
  eclatement_x DOUBLE PRECISION NOT NULL DEFAULT 0,
  eclatement_y DOUBLE PRECISION NOT NULL DEFAULT 0,
  eclatement_z DOUBLE PRECISION NOT NULL DEFAULT 0,
  ordre INT NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_composants_arme ON composants(arme_id);
CREATE INDEX IF NOT EXISTS idx_composants_parent ON composants(parent_id);

CREATE TABLE IF NOT EXISTS modeles_3d (
  id SERIAL PRIMARY KEY,
  arme_id VARCHAR(80) REFERENCES armes(id) ON DELETE CASCADE,
  composant_id INT REFERENCES composants(id) ON DELETE CASCADE,
  chemin_fichier VARCHAR(255) NOT NULL,
  format VARCHAR(10) NOT NULL DEFAULT 'GLB' CHECK (format IN ('GLTF', 'GLB', 'OBJ')),
  echelle DOUBLE PRECISION NOT NULL DEFAULT 1.0 CHECK (echelle > 0),
  pos_x DOUBLE PRECISION NOT NULL DEFAULT 0,
  pos_y DOUBLE PRECISION NOT NULL DEFAULT 0,
  pos_z DOUBLE PRECISION NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS utilisateurs (
  id SERIAL PRIMARY KEY,
  nom VARCHAR(120) NOT NULL,
  email VARCHAR(180) UNIQUE NOT NULL,
  mot_de_passe_hash VARCHAR(255) NOT NULL,
  role VARCHAR(20) NOT NULL DEFAULT 'USER' CHECK (role IN ('USER', 'ADMIN')),
  failed_attempts INT NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  date_creation TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS favoris (
  utilisateur_id INT NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
  arme_id VARCHAR(80) NOT NULL REFERENCES armes(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (utilisateur_id, arme_id)
);
