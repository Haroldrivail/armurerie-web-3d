export interface SceneWebGLDto {
  urlModele: string;
  formatWeb: 'GLB' | 'GLTF' | 'OBJ';
  echelle: number;
  posX: number;
  posY: number;
  posZ: number;
}

export interface ComposantVueDto {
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
  sousPieces: ComposantVueDto[];
}

export interface PageDetailArmeDto {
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
  scene3D: SceneWebGLDto;
  fichesComposants: ComposantVueDto[];
}

export interface MenuItemDto {
  libelle: string;
  slug: string;
  nbArmes: number;
  description: string;
}

export interface CataloguePayloadDto {
  titreSite: string;
  nbTotalArmes: number;
  categories: MenuItemDto[];
  armes: PageDetailArmeDto[];
}

export interface JwtUserPayload {
  userId: number;
  email: string;
  nom: string;
  role: 'USER' | 'ADMIN';
}
