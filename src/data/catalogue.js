export const catalogueData = {
  titreSite: "Armurerie 3D ENSPD",
  nbTotalArmes: 3,
  categories: [
    {
      libelle: "Pistolets",
      slug: "pistolets",
      nbArmes: 2,
      description: "Armes de poing semi-automatiques"
    }
,    {
      libelle: "Fusils d'assaut",
      slug: "fusils-d-assaut",
      nbArmes: 1,
      description: "Fusils d'épaule à tir sélectif"
    }
  ],
  armes: [
    {
      identifiant: "glock-19",
      titre: "Glock 19",
      sousTitre: "9x19mm â Glock",
      nomCategorie: "Pistolets",
      slugCategorie: "pistolets",
      paysOrigine: "Autriche",
      resume: "Pistolet compact à carcasse polymère.",
      poidsTotalGrammes: 485,
      nbComposants: 3,
      scene3D: {
        urlModele: "models/glock19.glb",
        formatWeb: "GLB",
        echelle: 0.2,
        posX: 0.0,
        posY: 0.0,
        posZ: 0.0
      },
      fichesComposants: [
        {
          nom: "Canon",
          materiau: "Acier",
          poidsGrammes: 120,
          description: "Canon rayé de précision",
          niveauProfondeur: 1,
          aSousComposants: false,
          urlModeleSpecifique: "",
          sousPieces: [
          ]
        }
,        {
          nom: "Culasse",
          materiau: "Acier traité",
          poidsGrammes: 350,
          description: "Glissière supérieure usinée",
          niveauProfondeur: 1,
          aSousComposants: true,
          urlModeleSpecifique: "",
          sousPieces: [
            {
              nom: "Percuteur",
              materiau: "Acier trempé",
              poidsGrammes: 15,
              description: "Pièce de percussion interne",
              niveauProfondeur: 2,
              aSousComposants: false,
              urlModeleSpecifique: "",
              sousPieces: [
              ]
            }
          ]
        }
      ]
    }
,    {
      identifiant: "cz-75-sp01",
      titre: "CZ 75 SP-01",
      sousTitre: "9x19mm â Česká zbrojovka",
      nomCategorie: "Pistolets",
      slugCategorie: "pistolets",
      paysOrigine: "République tchèque",
      resume: "Pistolet tout acier ergonomique.",
      poidsTotalGrammes: 785,
      nbComposants: 3,
      scene3D: {
        urlModele: "models/cz75.glb",
        formatWeb: "GLB",
        echelle: 0.2,
        posX: 0.0,
        posY: 0.0,
        posZ: 0.0
      },
      fichesComposants: [
        {
          nom: "Carcasse",
          materiau: "Acier forgé",
          poidsGrammes: 620,
          description: "Châssis inférieur",
          niveauProfondeur: 1,
          aSousComposants: false,
          urlModeleSpecifique: "",
          sousPieces: [
          ]
        }
,        {
          nom: "Chargeur",
          materiau: "Acier inoxydable",
          poidsGrammes: 140,
          description: "Chargeur haute capacité",
          niveauProfondeur: 1,
          aSousComposants: true,
          urlModeleSpecifique: "",
          sousPieces: [
            {
              nom: "Ressort élévateur",
              materiau: "Acier à ressort",
              poidsGrammes: 25,
              description: "Ressort de planchette",
              niveauProfondeur: 2,
              aSousComposants: false,
              urlModeleSpecifique: "",
              sousPieces: [
              ]
            }
          ]
        }
      ]
    }
,    {
      identifiant: "hk416-a5",
      titre: "HK416 A5",
      sousTitre: "5.56x45mm OTAN â Heckler & Koch",
      nomCategorie: "Fusils d'assaut",
      slugCategorie: "fusils-d-assaut",
      paysOrigine: "Allemagne",
      resume: "Fusil d'assaut à piston court.",
      poidsTotalGrammes: 980,
      nbComposants: 3,
      scene3D: {
        urlModele: "models/hk416.glb",
        formatWeb: "GLB",
        echelle: 0.2,
        posX: 0.0,
        posY: 0.0,
        posZ: 0.0
      },
      fichesComposants: [
        {
          nom: "Garde-main",
          materiau: "Aluminium aéronautique",
          poidsGrammes: 410,
          description: "Garde-main flottant",
          niveauProfondeur: 1,
          aSousComposants: false,
          urlModeleSpecifique: "",
          sousPieces: [
          ]
        }
,        {
          nom: "Ensemble mobile",
          materiau: "Acier allié",
          poidsGrammes: 540,
          description: "Porteur et tête de culasse",
          niveauProfondeur: 1,
          aSousComposants: true,
          urlModeleSpecifique: "",
          sousPieces: [
            {
              nom: "Extracteur",
              materiau: "Acier trempé",
              poidsGrammes: 30,
              description: "Griffe d'extraction",
              niveauProfondeur: 2,
              aSousComposants: false,
              urlModeleSpecifique: "",
              sousPieces: [
              ]
            }
          ]
        }
      ]
    }
  ]
};
