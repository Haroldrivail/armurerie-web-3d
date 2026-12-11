export const openApiSpec = {
  openapi: '3.0.3',
  info: {
    title: 'API REST Armurerie 3D ENSPD',
    version: '1.0.0',
    description:
      'API 3 tiers du catalogue encyclopédique 3D généré depuis la chaîne IDM Eclipse (Ecore, OCL, Xtext, ATL, Acceleo).',
  },
  servers: [{ url: '/api/v1' }],
  components: {
    securitySchemes: {
      bearerAuth: { type: 'http', scheme: 'bearer', bearerFormat: 'JWT' },
    },
  },
  paths: {
    '/health': {
      get: { summary: 'État du service API', responses: { '200': { description: 'OK' } } },
    },
    '/categories': {
      get: {
        summary: 'Lister les catégories et le nombre d\'armes associées',
        responses: { '200': { description: 'Liste des catégories' } },
      },
    },
    '/armes': {
      get: {
        summary: 'Lister/filtrer les armes',
        parameters: [
          { name: 'categorie', in: 'query', schema: { type: 'string' } },
          { name: 'calibre', in: 'query', schema: { type: 'string' } },
          { name: 'fabricant', in: 'query', schema: { type: 'string' } },
          { name: 'pays', in: 'query', schema: { type: 'string' } },
          { name: 'search', in: 'query', schema: { type: 'string' } },
          { name: 'page', in: 'query', schema: { type: 'integer', default: 1 } },
          { name: 'size', in: 'query', schema: { type: 'integer', default: 50 } },
        ],
        responses: { '200': { description: 'Liste paginée d\'armes' }, '400': { description: 'Requête invalide' } },
      },
    },
    '/armes/{id}': {
      get: {
        summary: 'Fiche complète, modèle 3D et arbre récursif des composants',
        parameters: [{ name: 'id', in: 'path', required: true, schema: { type: 'string' } }],
        responses: { '200': { description: 'Détail arme' }, '404': { description: 'Arme introuvable' } },
      },
    },
    '/auth/login': {
      post: {
        summary: 'Authentification et émission du jeton JWT',
        responses: { '200': { description: 'Jeton JWT' }, '401': { description: 'Échec' } },
      },
    },
    '/auth/register': {
      post: {
        summary: 'Création d\'un compte chercheur/étudiant',
        responses: { '201': { description: 'Compte créé' }, '409': { description: 'Email existant' } },
      },
    },
    '/favoris': {
      get: {
        summary: 'Lister les favoris de l\'utilisateur connecté',
        security: [{ bearerAuth: [] }],
        responses: { '200': { description: 'Identifiants favoris' } },
      },
    },
    '/admin/import': {
      post: {
        summary: 'Importer un catalogue JSON ou XMI généré depuis ATL/Acceleo',
        security: [{ bearerAuth: [] }],
        responses: { '201': { description: 'Importé' }, '400': { description: 'Invalide' }, '403': { description: 'Interdit' } },
      },
    },
    '/admin/armes': {
      post: {
        summary: 'Créer ou mettre à jour une arme',
        security: [{ bearerAuth: [] }],
        responses: { '201': { description: 'Enregistré' }, '403': { description: 'Interdit' } },
      },
    },
  },
};
