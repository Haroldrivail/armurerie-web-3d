export interface SceneWebGL {
  urlModele: string;
  formatWeb: 'GLB' | 'GLTF' | 'OBJ';
  echelle: number;
  posX: number;
  posY: number;
  posZ: number;
}

export interface ComposantVue {
  identifiant: string;
  nom: string;
  nomNoeud3D: string;
  materiau: string;
  poidsGrammes: number;
  poidsCumuleGrammes: number;
  fonctionTechnique: string;
  description: string;
  niveauProfondeur: number;
  aSousComposants: boolean;
  urlModeleSpecifique: string;
  eclatementX: number;
  eclatementY: number;
  eclatementZ: number;
  sousPieces: ComposantVue[];
}

export interface PageDetailArme {
  identifiant: string;
  titre: string;
  sousTitre: string;
  calibre: string;
  fabricant: string;
  nomCategorie: string;
  slugCategorie: string;
  paysOrigine: string;
  resume: string;
  anneeIntroduction: number;
  longueurMm: number;
  capaciteChargeur: number;
  systemeFonctionnement: string;
  porteeEfficaceM: number;
  cadenceTirCpm: number;
  poidsTotalGrammes: number;
  nbComposants: number;
  scene3D: SceneWebGL;
  fichesComposants: ComposantVue[];
}

export interface MenuItem {
  libelle: string;
  slug: string;
  nbArmes: number;
  description: string;
}

export interface CatalogueData {
  titreSite: string;
  nbTotalArmes: number;
  categories: MenuItem[];
  armes: PageDetailArme[];
}

export interface FilterState {
  categorie: string;
  calibre: string;
  fabricant: string;
  pays: string;
  search: string;
  onlyFavorites: boolean;
}

export interface UserProfile {
  id: number;
  nom: string;
  email: string;
  role: 'USER' | 'ADMIN';
}

export interface AuthResponse {
  token: string;
  user: UserProfile;
}
