#!/usr/bin/env python3
"""
Script de synchronisation de la chaîne IDM Armurerie 3D.
Génère de façon 100 % cohérente et UTF-8 à partir d'une source unique (15 armes, 6 catégories,
arborescence à 2-3 niveaux de composants) :
  1. org.enspd.armurerie.dsl/models/mon_catalogue.arm
  2. Armurerie3D/model/model/test_catalogue.xmi
  3. org.enspd.armurerie.atl/models/catalogue_web.xmi
  4. armurerie-web-3d/src/generated/catalogue.generated.json
  5. armurerie-web-3d/src/generated/catalogue.generated.ts
  6. armurerie-web-3d/src/generated/siteConfig.generated.ts
  7. armurerie-web-3d/server/db/seed.generated.sql
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path("/home/harold/eclipse-workspace")
DSL_ARM_PATH = ROOT / "org.enspd.armurerie.dsl/models/mon_catalogue.arm"
PIM_XMI_PATH = ROOT / "Armurerie3D/model/model/test_catalogue.xmi"
PSM_XMI_PATH = ROOT / "org.enspd.armurerie.atl/models/catalogue_web.xmi"
WEB_ROOT = ROOT / "armurerie-web-3d"
GEN_JSON_PATH = WEB_ROOT / "src/generated/catalogue.generated.json"
GEN_TS_PATH = WEB_ROOT / "src/generated/catalogue.generated.ts"
GEN_CFG_PATH = WEB_ROOT / "src/generated/siteConfig.generated.ts"
SEED_SQL_PATH = WEB_ROOT / "server/db/seed.generated.sql"


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text.strip().lower())
    ascii_str = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", ascii_str).strip("-")


def c(
    cid: str,
    nom: str,
    node: str,
    materiau: str,
    poids: int,
    fonction: str,
    desc: str,
    explode: tuple[float, float, float] = (0.0, 0.0, 0.0),
    sous: list[dict[str, Any]] | None = None,
    url_spec: str = "",
) -> dict[str, Any]:
    return {
        "id": cid,
        "nom": nom,
        "nomNoeud3D": node,
        "materiau": materiau,
        "poidsGrammes": poids,
        "fonctionTechnique": fonction,
        "description": desc,
        "eclatementX": float(explode[0]),
        "eclatementY": float(explode[1]),
        "eclatementZ": float(explode[2]),
        "urlModeleSpecifique": url_spec,
        "sousComposants": sous or [],
    }


CATEGORIES = [
    {
        "nom": "Pistolets",
        "description": "Armes de poing semi-automatiques à culasse mobile ou carcasse compacte.",
    },
    {
        "nom": "Fusils d'assaut",
        "description": "Fusils d'épaule modulaires à tir sélectif chambrés en calibres intermédiaires.",
    },
    {
        "nom": "Fusils de précision",
        "description": "Armes longues de précision à verrou ou semi-automatiques équipées d'optiques.",
    },
    {
        "nom": "Pistolets-mitrailleurs",
        "description": "Armes automatiques compactes utilisant des munitions de pistolet ou PDW.",
    },
    {
        "nom": "Fusils à pompe",
        "description": "Fusils à canon lisse à réarmement manuel par pompe ou semi-automatique.",
    },
    {
        "nom": "Mitrailleuses légères",
        "description": "Armes d'appui collectif alimentées par bande à haute capacité.",
    },
]


ARMES: list[dict[str, Any]] = [
    # ==================== 1. PISTOLETS ====================
    {
        "id": "glock-19",
        "nom": "Glock 19",
        "categorie": "Pistolets",
        "calibre": "9x19mm Parabellum",
        "fabricant": "Glock Ges.m.b.H.",
        "paysOrigine": "Autriche",
        "anneeIntroduction": 1988,
        "longueurMm": 185,
        "capaciteChargeur": 15,
        "systemeFonctionnement": "Court recul du canon (culasse calée, percussion lancée Safe Action)",
        "porteeEfficaceM": 50,
        "cadenceTirCpm": 40,
        "description": "Pistolet semi-automatique compact à carcasse polymère reconnu pour sa modularité mécanique et son système de sécurité intégré.",
        "modele3D": {"cheminFichier": "models/glock19.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "g19-carcasse", "Carcasse", "g19_carcasse", "Polymère haute résistance", 190,
                "Support structurel et guidage mécanique",
                "Châssis inférieur intégrant le rail d'accessoires Picatinny, la poignée texturée et les inserts acier.",
                (0.0, -0.35, 0.0),
                [
                    c(
                        "g19-detente", "Bloc détente Safe Action", "g19_bloc_detente", "Acier embouti & polymère", 42,
                        "Libération séquentielle des sécurités internes",
                        "Mécanisme à trois sécurités automatiques empêchant tout départ involontaire.",
                        (0.0, -0.25, 0.18),
                        [
                            c(
                                "g19-ressort-detente", "Ressort de rappel détente", "g19_ressort_detente", "Acier à ressort", 4,
                                "Remise en position de la queue de détente",
                                "Ressort hélicoïdal assurant le retour franc et le poids de départ constant.",
                                (0.0, -0.18, 0.15),
                            )
                        ],
                    ),
                    c(
                        "g19-verrou-chargeur", "Verrou de chargeur", "g19_verrou_chargeur", "Polymère renforcé", 6,
                        "Maintien et éjection du chargeur",
                        "Bouton latéral réversible verrouillant le puits de chargeur.",
                        (0.0, 0.0, 0.2),
                    ),
                ],
            ),
            c(
                "g19-culasse", "Culasse", "g19_culasse", "Acier traité Tenifer", 340,
                "Obturation, extraction et réarmement",
                "Glissière supérieure usinée CNC abritant le canal du percuteur et la fenêtre d'éjection.",
                (0.0, 0.42, 0.0),
                [
                    c(
                        "g19-percuteur", "Percuteur", "g19_percuteur", "Acier trempé", 14,
                        "Mise à feu de l'amorce",
                        "Tige usinée à percussion lancée circulant dans le canal axial de la culasse.",
                        (-0.35, 0.18, 0.0),
                        [
                            c(
                                "g19-ressort-percuteur", "Ressort de percuteur", "g19_ressort_percuteur", "Acier à ressort", 5,
                                "Stockage et restitution de l'énergie de percussion",
                                "Ressort hélicoïdal comprimé lors du cycle de réarmement.",
                                (-0.28, 0.12, 0.0),
                            )
                        ],
                    ),
                    c(
                        "g19-extracteur", "Extracteur externe", "g19_extracteur", "Acier allié", 9,
                        "Extraction de l'étui et indicateur de chambre",
                        "Griffe latérale saisissant la gorge de la douille après le tir.",
                        (0.0, 0.15, 0.24),
                    ),
                    c(
                        "g19-visee", "Organes de visée", "g19_organes_visee", "Acier luminescent", 16,
                        "Alignement optique de la ligne de mire",
                        "Ensemble guidon fixe et hausse crantée montés à queue d'aronde sur la glissière.",
                        (0.0, 0.25, 0.0),
                    ),
                ],
            ),
            c(
                "g19-canon", "Canon", "g19_canon", "Acier martelé à froid", 115,
                "Guidage et mise en rotation du projectile",
                "Tube à rayures polygonales optimisant l'étanchéité des gaz et la longévité.",
                (0.45, 0.15, 0.0),
                [
                    c(
                        "g19-chambre", "Chambre & rampe d'alimentation", "g19_chambre", "Acier traité", 35,
                        "Logement de la cartouche et verrouillage Browning",
                        "Bloc culasse-canon verrouillé dans la fenêtre d'éjection.",
                        (-0.15, 0.12, 0.0),
                    ),
                    c(
                        "g19-tige-guide", "Ensemble tige-guide & ressort récupérateur", "g19_tige_guide", "Acier & polymère", 24,
                        "Amortissement du recul et retour en batterie",
                        "Double ressort concentrique logé sous le canon.",
                        (0.25, -0.18, 0.0),
                    ),
                ],
            ),
            c(
                "g19-chargeur", "Chargeur 15 coups", "g19_chargeur", "Polymère à âme acier", 72,
                "Alimentation verticale en munitions",
                "Boîtier double colonne amovible à fenêtre témoin de capacité.",
                (-0.15, -0.55, 0.0),
                [
                    c(
                        "g19-ressort-charg", "Ressort élévateur", "g19_ressort_chargeur", "Acier à ressort", 18,
                        "Poussée ascendante des cartouches",
                        "Ressort en Z à haute endurance mécanique.",
                        (0.0, -0.22, 0.0),
                        [
                            c(
                                "g19-planchette", "Planchette élévatrice", "g19_planchette", "Polymère haute densité", 6,
                                "Interface de poussée et activation de l'arrêtoir",
                                "Pièce supérieure guidant la dernière cartouche et bloquant la culasse en fin de chargeur.",
                                (0.0, 0.22, 0.0),
                            )
                        ],
                    )
                ],
            ),
        ],
    },
    {
        "id": "cz-75-sp01",
        "nom": "CZ 75 SP-01",
        "categorie": "Pistolets",
        "calibre": "9x19mm Parabellum",
        "fabricant": "Česká zbrojovka",
        "paysOrigine": "République tchèque",
        "anneeIntroduction": 2005,
        "longueurMm": 207,
        "capaciteChargeur": 18,
        "systemeFonctionnement": "Court recul du canon, platine simple/double action (SA/DA)",
        "porteeEfficaceM": 50,
        "cadenceTirCpm": 40,
        "description": "Pistolet tout acier à rails internes inversés offrant un relèvement réduit et une ergonomie de référence.",
        "modele3D": {"cheminFichier": "models/cz75.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "cz-carcasse", "Carcasse tout acier", "cz_carcasse", "Acier forgé", 520,
                "Châssis lourd absorbant le recul",
                "Carcasse avec rail Picatinny intégral et queue de castor prolongée.",
                (0.0, -0.35, 0.0),
                [
                    c(
                        "cz-marteau", "Chien externe & platine SA/DA", "cz_marteau", "Acier usiné", 55,
                        "Percussion par marteau externe",
                        "Ensemble chien squelettisé et gâchette permettant le tir en simple ou double action.",
                        (-0.28, 0.15, 0.0),
                        [
                            c(
                                "cz-ressort-chien", "Grand ressort de chien", "cz_ressort_chien", "Acier à ressort", 12,
                                "Énergie de basculement du chien",
                                "Ressort hélicoïdal logé dans le dos de la crosse.",
                                (0.0, -0.25, 0.0),
                            )
                        ],
                    ),
                    c(
                        "cz-plaquettes", "Plaquettes de crosse", "cz_plaquettes", "Caoutchouc / Aluminium", 48,
                        "Préhension ergonomique antidérapante",
                        "Panneaux latéraux vissés épousant la paume.",
                        (0.0, -0.1, 0.25),
                    ),
                ],
            ),
            c(
                "cz-culasse", "Culasse à profil bas", "cz_culasse", "Acier allié nitruré", 310,
                "Guidage sur rails internes de la carcasse",
                "Glissière fine coulissant à l'intérieur des rails du châssis pour abaisser l'axe du canon.",
                (0.0, 0.42, 0.0),
                [
                    c(
                        "cz-percuteur", "Percuteur inertiel", "cz_percuteur", "Acier trempé", 12,
                        "Transmission de l'impact du chien à l'amorce",
                        "Percuteur protégé par une sûreté de blocage automatique.",
                        (-0.3, 0.15, 0.0),
                    ),
                    c(
                        "cz-visee", "Hausse & guidon tritium", "cz_visee", "Acier phosphaté", 18,
                        "Visée haute visibilité",
                        "Organes métalliques 3 points à queue d'aronde.",
                        (0.0, 0.25, 0.0),
                    ),
                ],
            ),
            c(
                "cz-canon", "Canon lourd match", "cz_canon", "Acier forgé à froid", 135,
                "Précision balistique accrue",
                "Canon de 114 mm à verrouillage par double tenon supérieur.",
                (0.45, 0.15, 0.0),
                [
                    c(
                        "cz-ressort-recup", "Tige-guide & ressort récupérateur", "cz_ressort_recup", "Acier", 25,
                        "Rappel de culasse",
                        "Ressort principal calibré pour munitions 9mm OTAN.",
                        (0.25, -0.18, 0.0),
                    )
                ],
            ),
            c(
                "cz-chargeur", "Chargeur acier 18 coups", "cz_chargeur", "Acier inoxydable", 95,
                "Alimentation haute capacité",
                "Chargeur métallique à talon polymère élargi.",
                (-0.15, -0.55, 0.0),
                [
                    c(
                        "cz-ressort-charg", "Ressort élévateur", "cz_ressort_chargeur", "Acier à ressort", 22,
                        "Élévation régulière des cartouches",
                        "Ressort spiral en acier traité.",
                        (0.0, -0.2, 0.0),
                        [
                            c(
                                "cz-planchette", "Planchette anti-bascule", "cz_planchette", "Polymère haute densité", 8,
                                "Guidage et maintien d'alignement",
                                "Évite le coincement de la pile de cartouches.",
                                (0.0, 0.2, 0.0),
                            )
                        ],
                    )
                ],
            ),
        ],
    },
    {
        "id": "beretta-92fs",
        "nom": "Beretta 92FS",
        "categorie": "Pistolets",
        "calibre": "9x19mm Parabellum",
        "fabricant": "Fabbrica d'Armi Pietro Beretta",
        "paysOrigine": "Italie",
        "anneeIntroduction": 1985,
        "longueurMm": 217,
        "capaciteChargeur": 15,
        "systemeFonctionnement": "Verrouillage par bloc tombant, culasse ouverte, SA/DA",
        "porteeEfficaceM": 50,
        "cadenceTirCpm": 40,
        "description": "Pistolet réglementaire célèbre pour sa culasse largement ouverte supprimant presque tout défaut d'éjection.",
        "modele3D": {"cheminFichier": "models/beretta92fs.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "b92-carcasse", "Carcasse alliage léger", "b92_carcasse", "Aluminium aéronautique 7075", 330,
                "Structure allégée et pontet de combat",
                "Carcasse anodisée noire intégrant le pontet carré et la crosse ouverte.",
                (0.0, -0.35, 0.0),
                [
                    c(
                        "b92-detente", "Ensemble détente & tringle", "b92_detente", "Acier bruni", 45,
                        "Actionnement SA/DA",
                        "Tringle latérale apparente reliant la queue de détente au mécanisme de chien.",
                        (0.0, -0.2, 0.2),
                    ),
                    c(
                        "b92-chien", "Chien externe", "b92_chien", "Acier forgé", 38,
                        "Percussion mécanique",
                        "Marteau externe muni d'un cran de demi-armé.",
                        (-0.3, 0.15, 0.0),
                    ),
                ],
            ),
            c(
                "b92-culasse", "Culasse ouverte", "b92_culasse", "Acier chromé-molybdène", 345,
                "Dégagement maximal de l'éjection",
                "Glissière évidée sur le dessus laissant apparaître le canon lors du cycle.",
                (0.0, 0.42, 0.0),
                [
                    c(
                        "b92-surete", "Sûreté ambidextre / decocking", "b92_surete", "Acier", 24,
                        "Désarmement sécurisé du chien",
                        "Levier bilatéral escamotant le percuteur rotatif.",
                        (-0.28, 0.12, 0.2),
                        [
                            c(
                                "b92-percuteur", "Percuteur en deux parties", "b92_percuteur", "Acier trempé", 11,
                                "Sécurité anti-percussion accidentelle",
                                "Tige avant et tambour arrière désolidarisés en position de sûreté.",
                                (-0.25, 0.15, 0.0),
                            )
                        ],
                    )
                ],
            ),
            c(
                "b92-canon", "Canon à verrou tombant", "b92_canon", "Acier chromé intérieurement", 155,
                "Mouvement axial linéaire sans basculement",
                "Canon guidé en ligne droite avec bloc oscillant inférieur.",
                (0.45, 0.15, 0.0),
                [
                    c(
                        "b92-bloc-verrou", "Bloc de verrouillage oscillant", "b92_bloc_verrou", "Acier haute ténacité", 32,
                        "Solidarisation canon-culasse au départ du coup",
                        "Pièce à deux ailettes basculant verticalement sous le canon.",
                        (-0.1, -0.18, 0.0),
                    )
                ],
            ),
            c(
                "b92-chargeur", "Chargeur 15 coups", "b92_chargeur", "Acier traité PVD", 82,
                "Stockage des munitions",
                "Chargeur bimétal à corps percé de trous témoins.",
                (-0.15, -0.55, 0.0),
                [
                    c(
                        "b92-ressort-charg", "Ressort élévateur", "b92_ressort_chargeur", "Acier à ressort", 18,
                        "Poussée verticale",
                        "Ressort plat spiral.",
                        (0.0, -0.2, 0.0),
                    )
                ],
            ),
        ],
    },

    # ==================== 2. FUSILS D'ASSAUT ====================
    {
        "id": "hk416-a5",
        "nom": "HK416 A5",
        "categorie": "Fusils d'assaut",
        "calibre": "5.56x45mm OTAN",
        "fabricant": "Heckler & Koch",
        "paysOrigine": "Allemagne",
        "anneeIntroduction": 2013,
        "longueurMm": 805,
        "capaciteChargeur": 30,
        "systemeFonctionnement": "Emprunt de gaz à piston court, culasse rotative à 7 tenons",
        "porteeEfficaceM": 400,
        "cadenceTirCpm": 850,
        "description": "Fusil d'assaut modulaire à piston à course courte limitant l'encrassement du boîtier et la chauffe de la culasse.",
        "modele3D": {"cheminFichier": "models/hk416.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "hk416-boitier", "Boîtier supérieur & inférieur", "hk416_boitier", "Aluminium forgé 7075-T6", 780,
                "Châssis principal et commandes ambidextres",
                "Ensemble Upper/Lower usiné avec rail Picatinny continu STANAG 4694.",
                (0.0, 0.15, 0.0),
                [
                    c(
                        "hk416-ensemble-mobile", "Ensemble mobile (Bolt Carrier Group)", "hk416_ensemble_mobile", "Acier allié", 340,
                        "Cyclage, chambrage et verrouillage",
                        "Transporteur monobloc recevant la poussée du piston.",
                        (-0.25, 0.28, 0.18),
                        [
                            c(
                                "hk416-tete-culasse", "Tête de culasse rotative", "hk416_tete_culasse", "Acier cémenté", 95,
                                "Verrouillage par rotation à 7 tenons",
                                "Tête rotative supportant les pressions d'épreuve 5.56mm.",
                                (0.25, 0.1, 0.15),
                                [
                                    c(
                                        "hk416-extracteur", "Griffe d'extracteur", "hk416_extracteur", "Acier trempé", 14,
                                        "Extraction positive de la douille",
                                        "Griffe renforcée avec ressort double spire.",
                                        (0.0, 0.12, 0.18),
                                    )
                                ],
                            ),
                            c(
                                "hk416-percuteur", "Percuteur principal", "hk416_percuteur", "Acier chrome-vanadium", 18,
                                "Mise à feu axiale",
                                "Tige traversant le transporteur jusqu'à l'amorce.",
                                (-0.25, 0.12, 0.0),
                            ),
                        ],
                    ),
                    c(
                        "hk416-detente", "Bloc détente & sélecteur", "hk416_detente", "Acier trempé", 110,
                        "Sélection sûreté / semi / rafale",
                        "Commandes ambidextres utilisables même chien désarmé.",
                        (0.0, -0.22, 0.0),
                    ),
                ],
            ),
            c(
                "hk416-canon-piston", "Ensemble canon & piston court", "hk416_canon_piston", "Acier martelé à froid", 890,
                "Propulsion balistique et régulation des gaz",
                "Canon flottant de 14,5 pouces associé au régulateur d'emprunt de gaz à 2 positions.",
                (0.55, 0.18, 0.0),
                [
                    c(
                        "hk416-piston", "Piston à course courte", "hk416_piston", "Acier inoxydable", 145,
                        "Transmission mécanique sans gaz chauds dans le boîtier",
                        "Piston et tige-poussoir isolant les résidus de poudre.",
                        (0.0, 0.26, 0.0),
                    ),
                    c(
                        "hk416-cache-flamme", "Cache-flamme à 4 fentes", "hk416_cache_flamme", "Acier phosphaté", 65,
                        "Réduction de la signature lumineuse",
                        "Monté sur filetage M15x1 en bout de bouche.",
                        (0.35, 0.0, 0.0),
                    ),
                ],
            ),
            c(
                "hk416-gardemain", "Garde-main Quad-Rail flottant", "hk416_gardemain", "Aluminium anodisé", 390,
                "Interface accessoires sans contrainte sur le canon",
                "Garde-main démontable via vis captive de verrouillage.",
                (0.38, 0.0, 0.25),
            ),
            c(
                "hk416-crosse", "Crosse télescopique 6 positions", "hk416_crosse", "Polymère renforcé fibre de verre", 340,
                "Appui épaule réglable et logement tampon",
                "Crosse Slim Line intégrant le tube tampon et son ressort amortisseur.",
                (-0.55, 0.0, 0.0),
                [
                    c(
                        "hk416-tampon", "Tampon & ressort récupérateur", "hk416_tampon", "Acier & tungstène", 130,
                        "Amortissement de fin de course",
                        "Masse interne anti-rebond dans le tube de crosse.",
                        (-0.25, 0.15, 0.0),
                    )
                ],
            ),
            c(
                "hk416-chargeur", "Chargeur STANAG 30 coups", "hk416_chargeur", "Polymère translucide / acier", 145,
                "Alimentation 5.56x45mm",
                "Chargeur compatible norme OTAN à fenêtre latérale.",
                (0.0, -0.5, 0.0),
                [
                    c(
                        "hk416-ressort-charg", "Ressort de chargeur", "hk416_ressort_chargeur", "Acier inoxydable", 28,
                        "Poussée de la colonne de 30 cartouches",
                        "Ressort multi-spires traité anticorrosion.",
                        (0.0, -0.2, 0.0),
                    )
                ],
            ),
        ],
    },
    {
        "id": "akm-47",
        "nom": "AKM (AK-47)",
        "categorie": "Fusils d'assaut",
        "calibre": "7.62x39mm",
        "fabricant": "Kalashnikov Concern (Izhmash)",
        "paysOrigine": "Russie",
        "anneeIntroduction": 1959,
        "longueurMm": 880,
        "capaciteChargeur": 30,
        "systemeFonctionnement": "Emprunt de gaz à piston long, culasse rotative à 2 tenons",
        "porteeEfficaceM": 350,
        "cadenceTirCpm": 600,
        "description": "Fusil d'assaut emblématique à boîtier en tôle emboutie, conçu pour une tolérance mécanique extrême aux environnements hostiles.",
        "modele3D": {"cheminFichier": "models/akm47.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "akm-boitier", "Boîtier en tôle emboutie", "akm_boitier", "Acier embouti 1 mm", 820,
                "Structure centrale à capot supérieur amovible",
                "Boîtier riveté avec rail latéral de maintien des guides de culasse.",
                (0.0, 0.1, 0.0),
                [
                    c(
                        "akm-piston-mobile", "Ensemble mobile & piston long", "akm_piston_mobile", "Acier chromé", 410,
                        "Cycles d'ouverture, extraction et réarmement",
                        "Transporteur solidaire de la longue tige de piston à gaz.",
                        (0.0, 0.35, 0.2),
                        [
                            c(
                                "akm-culasse", "Tête de culasse à 2 tenons", "akm_culasse", "Acier forgé", 105,
                                "Verrouillage rotatif robuste",
                                "Culasse cylindrique à extracteur large et percuteur flottant.",
                                (0.2, 0.1, 0.15),
                                [
                                    c(
                                        "akm-percuteur", "Percuteur libre", "akm_percuteur", "Acier trempé", 15,
                                        "Impact sur l'amorce Berdan/Boxer",
                                        "Percuteur maintenu par goupille transversale.",
                                        (-0.2, 0.12, 0.0),
                                    )
                                ],
                            )
                        ],
                    ),
                    c(
                        "akm-ressort-recup", "Ressort récupérateur télescopique", "akm_ressort_recup", "Acier à ressort", 75,
                        "Guidage et retour de l'ensemble mobile",
                        "Guide articulé verrouillant également le capot supérieur.",
                        (-0.25, 0.25, 0.0),
                    ),
                ],
            ),
            c(
                "akm-canon", "Canon & tube à gaz", "akm_canon", "Acier chromé", 940,
                "Balistique 7.62x39mm et guidage du piston",
                "Canon de 415 mm muni d'un compensateur biseauté en bouche.",
                (0.55, 0.12, 0.0),
                [
                    c(
                        "akm-compensateur", "Compensateur biseauté", "akm_compensateur", "Acier phosphaté", 45,
                        "Compensation du relèvement latéral",
                        "Embout vissé orienté pour contrer le couple au tir.",
                        (0.32, 0.0, 0.0),
                    )
                ],
            ),
            c(
                "akm-garnitures", "Crosse & garde-main en bois lamellé", "akm_garnitures", "Bois de bouleau lamellé-collé", 520,
                "Isolation thermique et ergonomie",
                "Crosse fixe inclinée et fût bois assurant la prise en main.",
                (-0.5, -0.08, 0.0),
            ),
            c(
                "akm-chargeur", "Chargeur courbe 30 coups", "akm_chargeur", "Acier nervuré", 320,
                "Alimentation des munitions coniques 7.62x39mm",
                "Chargeur banane emblématique en acier embouti nervuré.",
                (0.0, -0.52, 0.0),
                [
                    c(
                        "akm-ressort-charg", "Ressort élévateur", "akm_ressort_chargeur", "Acier à ressort", 35,
                        "Alimentation fiable sous forte courbure",
                        "Ressort spiral à haute tension.",
                        (0.0, -0.22, 0.0),
                    )
                ],
            ),
        ],
    },
    {
        "id": "fn-scar-l",
        "nom": "FN SCAR-L",
        "categorie": "Fusils d'assaut",
        "calibre": "5.56x45mm OTAN",
        "fabricant": "FN Herstal",
        "paysOrigine": "Belgique",
        "anneeIntroduction": 2009,
        "longueurMm": 850,
        "capaciteChargeur": 30,
        "systemeFonctionnement": "Emprunt de gaz à piston court, boîtier supérieur monolithique",
        "porteeEfficaceM": 500,
        "cadenceTirCpm": 625,
        "description": "Fusil d'assaut modulaire à boîtier supérieur en aluminium extrudé et changement rapide de canon.",
        "modele3D": {"cheminFichier": "models/fn_scar_l.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "scar-upper", "Boîtier supérieur monolithique", "scar_upper", "Aluminium extrudé FDE", 860,
                "Colonne vertébrale rigide avec rail continu",
                "Upper monobloc intégrant quatre rails Picatinny et le canal de glissement de culasse.",
                (0.0, 0.28, 0.0),
                [
                    c(
                        "scar-ensemble-mobile", "Transporteur de culasse", "scar_ensemble_mobile", "Acier traité", 360,
                        "Masse oscillante et régularité de cadence",
                        "Ensemble mobile lourd intégrant le ressort récupérateur supérieur.",
                        (-0.2, 0.25, 0.18),
                        [
                            c(
                                "scar-culasse", "Tête de culasse multi-tenons", "scar_culasse", "Acier haute résistance", 92,
                                "Verrouillage et éjection",
                                "Culasse rotative à éjecteur à ressort.",
                                (0.22, 0.1, 0.14),
                                [
                                    c(
                                        "scar-percuteur", "Percuteur", "scar_percuteur", "Acier trempé", 16,
                                        "Percussion axiale",
                                        "Percuteur monté avec ressort anti-rebond.",
                                        (-0.2, 0.12, 0.0),
                                    )
                                ],
                            )
                        ],
                    )
                ],
            ),
            c(
                "scar-lower", "Boîtier inférieur & bloc détente", "scar_lower", "Polymère FDE haute densité", 380,
                "Logement du bloc détente et puits de chargeur",
                "Lower polymère allégé à sélecteur de tir ambidextre.",
                (0.0, -0.25, 0.0),
            ),
            c(
                "scar-canon", "Canon interchangeable & bloc gaz", "scar_canon", "Acier martelé à froid", 840,
                "Changement rapide de longueur de canon",
                "Canon fixé par 6 vis Torx avec régulateur à 2 crans.",
                (0.55, 0.12, 0.0),
                [
                    c(
                        "scar-piston", "Piston à gaz réglable", "scar_piston", "Acier inoxydable", 130,
                        "Adaptation standard ou réducteur de son",
                        "Régulateur rotatif frontal accessible sans outil.",
                        (0.0, 0.25, 0.0),
                    )
                ],
            ),
            c(
                "scar-crosse", "Crosse pliante & télescopique", "scar_crosse", "Polymère FDE", 430,
                "Réglage longueur et appui-joue",
                "Crosse repliable latéralement avec appui-joue réglable en hauteur.",
                (-0.55, 0.0, 0.0),
            ),
            c(
                "scar-chargeur", "Chargeur acier 30 coups", "scar_chargeur", "Acier traité sable", 180,
                "Alimentation 5.56mm",
                "Chargeur type STANAG à revêtement basse friction.",
                (0.0, -0.5, 0.0),
            ),
        ],
    },

    # ==================== 3. FUSILS DE PRÉCISION ====================
    {
        "id": "ai-awm",
        "nom": "Accuracy International AWM",
        "categorie": "Fusils de précision",
        "calibre": ".338 Lapua Magnum",
        "fabricant": "Accuracy International",
        "paysOrigine": "Royaume-Uni",
        "anneeIntroduction": 1996,
        "longueurMm": 1230,
        "capaciteChargeur": 5,
        "systemeFonctionnement": "Répétition manuelle à verrou rotatif à 6 tenons",
        "porteeEfficaceM": 1500,
        "cadenceTirCpm": 15,
        "description": "Fusil de précision longue distance bâti sur un châssis poutre en aluminium avec crosse polymère verte emblématique.",
        "modele3D": {"cheminFichier": "models/awm.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "awm-chassis", "Châssis poutre & crosse", "awm_chassis", "Aluminium 6082 & polymère olive", 1950,
                "Rigidité absolue de l'action et bedding aluminium",
                "Poutre centrale usinée sur laquelle sont boulonnées les coques polymère et le bipied.",
                (0.0, -0.3, 0.0),
                [
                    c(
                        "awm-bipied", "Bipied réglable frontal", "awm_bipied", "Acier & aluminium", 480,
                        "Stabilisation au sol sur poste de tir",
                        "Bipied repliable à jambes télescopiques crantées.",
                        (0.45, -0.35, 0.0),
                    ),
                    c(
                        "awm-detente", "Détente match réglable", "awm_detente", "Acier rectifié", 120,
                        "Départ net à double bossette",
                        "Mécanisme réglable de 1,5 à 2 kg.",
                        (-0.1, -0.25, 0.0),
                    ),
                ],
            ),
            c(
                "awm-boitier-verrou", "Boîtier de culasse & verrou", "awm_verrou", "Acier usiné haute résistance", 980,
                "Verrouillage manuel de précision à 60°",
                "Boîtier à fond plat collé et vissé au châssis aluminium.",
                (-0.1, 0.3, 0.0),
                [
                    c(
                        "awm-culasse-corps", "Corps de culasse à 6 tenons", "awm_culasse_corps", "Acier inoxydable", 390,
                        "Verrouillage symétrique haute pression",
                        "Culasse cannelée anti-givre à ouverture à 60 degrés.",
                        (0.0, 0.25, 0.22),
                        [
                            c(
                                "awm-percuteur", "Percuteur & ressort haute vitesse", "awm_percuteur", "Acier au chrome", 58,
                                "Temps de percussion ultra-court (lock time)",
                                "Réduit les micro-mouvements entre le lâcher et la mise à feu.",
                                (-0.25, 0.15, 0.0),
                            )
                        ],
                    )
                ],
            ),
            c(
                "awm-canon", "Canon lourd flottant cannelé", "awm_canon", "Acier inoxydable match", 2150,
                "Stabilité vibratoire et dissipation thermique",
                "Canon de 686 mm entièrement flottant terminé par un frein de bouche double chambre.",
                (0.6, 0.15, 0.0),
                [
                    c(
                        "awm-frein-bouche", "Frein de bouche double chicane", "awm_frein_bouche", "Acier allié", 190,
                        "Réduction du recul du .338 Lapua",
                        "Déflecteurs latéraux diminuant l'énergie ressentie de plus de 40 %.",
                        (0.35, 0.0, 0.0),
                    )
                ],
            ),
            c(
                "awm-lunette", "Lunette tactique 5-25x56", "awm_lunette", "Aluminium aéronautique & verre ED", 960,
                "Visée optique longue portée",
                "Optique à grossissement variable montée sur rail 20 MOA.",
                (0.0, 0.55, 0.0),
                [
                    c(
                        "awm-tube-optique", "Tube optique & lentilles traitées", "awm_tube_optique", "Verre multicouche & aluminium", 640,
                        "Transmission lumineuse et clarté à 1500 m",
                        "Ensemble objectif 56 mm et oculaire à réglage dioptrique.",
                        (0.0, 0.22, 0.0),
                        [
                            c(
                                "awm-tourelles", "Tourelles micrométriques (Mil)", "awm_tourelles", "Laiton & aluminium anodisé", 140,
                                "Correction balistique élévation/dérive",
                                "Tambours gradués par clics de 0,1 mrad.",
                                (0.0, 0.22, 0.15),
                            )
                        ],
                    )
                ],
            ),
            c(
                "awm-chargeur", "Chargeur acier 5 coups", "awm_chargeur", "Acier embouti", 220,
                "Alimentation linéaire en .338 LM",
                "Chargeur amovible simple pile.",
                (0.0, -0.45, 0.0),
            ),
        ],
    },
    {
        "id": "barrett-m82a1",
        "nom": "Barrett M82A1",
        "categorie": "Fusils de précision",
        "calibre": "12.7x99mm OTAN (.50 BMG)",
        "fabricant": "Barrett Firearms Manufacturing",
        "paysOrigine": "États-Unis",
        "anneeIntroduction": 1989,
        "longueurMm": 1448,
        "capaciteChargeur": 10,
        "systemeFonctionnement": "Semi-automatique à long recul du canon",
        "porteeEfficaceM": 1800,
        "cadenceTirCpm": 25,
        "description": "Fusil anti-matériel de gros calibre utilisant le recul du canon sur ressorts amortisseurs pour absorber l'énergie du .50 BMG.",
        "modele3D": {"cheminFichier": "models/barrett_m82a1.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "m82-chassis", "Boîtier supérieur & inférieur", "m82_chassis", "Acier embouti & usiné", 4200,
                "Guidage du long recul du canon",
                "Structure en deux demi-coques assemblées par goupilles.",
                (0.0, 0.0, 0.0),
                [
                    c(
                        "m82-ensemble-mobile", "Culasse massive & transporteur", "m82_ensemble_mobile", "Acier allié", 1350,
                        "Verrouillage et absorption cinétique",
                        "Ensemble mobile guidé par deux ressorts récupérateurs parallèles.",
                        (-0.3, 0.3, 0.18),
                        [
                            c(
                                "m82-tete-culasse", "Tête rotative à 3 tenons", "m82_tete_culasse", "Acier cémenté", 310,
                                "Maintien de la pression .50 BMG",
                                "Tête de verrouillage surdimensionnée.",
                                (0.2, 0.1, 0.15),
                            )
                        ],
                    ),
                    c(
                        "m82-bipied", "Bipied lourd amovible", "m82_bipied", "Acier tubulaire", 1100,
                        "Support frontal haute charge",
                        "Bipied dérivé de supports de mitrailleuse.",
                        (0.45, -0.4, 0.0),
                    ),
                ],
            ),
            c(
                "m82-canon", "Canon lourd mobile 737 mm", "m82_canon", "Acier chrome-molybdène", 3800,
                "Recul contrôlé sur double ressort amortisseur",
                "Canon cannelé reculant d'environ 25 mm au tir.",
                (0.65, 0.15, 0.0),
                [
                    c(
                        "m82-frein-bouche", "Frein de bouche flèche double chambre", "m82_frein_bouche", "Acier forgé", 680,
                        "Dissipation de près de 65 % de l'énergie de recul",
                        "Déflecteur massif en V caractéristique du M82A1.",
                        (0.4, 0.0, 0.0),
                    ),
                    c(
                        "m82-ressorts-canon", "Ressorts d'amortissement du canon", "m82_ressorts_canon", "Acier à ressort", 240,
                        "Freinage et rappel du canon mobile",
                        "Paire de ressorts logés sous le manchon de boîtier.",
                        (-0.2, -0.15, 0.0),
                    ),
                ],
            ),
            c(
                "m82-lunette", "Lunette longue portée 10x42", "m82_lunette", "Aluminium aéronautique & verre", 850,
                "Visée et correction balistique lourde",
                "Optique renforcée résistant aux accélérations inverses.",
                (0.0, 0.55, 0.0),
                [
                    c(
                        "m82-tourelles", "Tourelles d'élévation BDC", "m82_tourelles", "Aluminium anodisé", 120,
                        "Réglage jusqu'à 1800 m",
                        "Tambours gradués pour projectile de 660 grains.",
                        (0.0, 0.2, 0.15),
                    )
                ],
            ),
            c(
                "m82-chargeur", "Chargeur acier 10 coups", "m82_chargeur", "Acier embouti", 820,
                "Alimentation .50 BMG",
                "Chargeur détachable double pile.",
                (0.0, -0.5, 0.0),
            ),
        ],
    },
    {
        "id": "svd-dragunov",
        "nom": "SVD Dragunov",
        "categorie": "Fusils de précision",
        "calibre": "7.62x54mmR",
        "fabricant": "Izhmash",
        "paysOrigine": "Russie",
        "anneeIntroduction": 1963,
        "longueurMm": 1225,
        "capaciteChargeur": 10,
        "systemeFonctionnement": "Semi-automatique, emprunt de gaz à piston à course courte",
        "porteeEfficaceM": 800,
        "cadenceTirCpm": 30,
        "description": "Fusil de tireur d'élite semi-automatique conçu autour d'un boîtier usiné et d'une lunette PSO-1 déportée.",
        "modele3D": {"cheminFichier": "models/svd_dragunov.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "svd-boitier", "Boîtier usiné & crosse squelette", "svd_boitier", "Acier usiné & bois lamellé", 1650,
                "Structure rigide et prise en main pouce-passant",
                "Boîtier fraisé avec rail latéral queue d'aronde pour montage optique.",
                (-0.15, 0.0, 0.0),
                [
                    c(
                        "svd-ensemble-mobile", "Culasse & transporteur", "svd_ensemble_mobile", "Acier chromé", 380,
                        "Verrouillage à 3 tenons",
                        "Ensemble mobile allégé actionné par un piston indépendant.",
                        (0.0, 0.3, 0.2),
                        [
                            c(
                                "svd-percuteur", "Percuteur flottant", "svd_percuteur", "Acier trempé", 16,
                                "Mise à feu 7.62x54mmR",
                                "Percuteur logé dans la tête de culasse à 3 tenons.",
                                (-0.2, 0.12, 0.0),
                            )
                        ],
                    ),
                    c(
                        "svd-bloc-detente", "Bloc détente amovible", "svd_detente", "Acier usiné", 140,
                        "Démontage rapide sans outil",
                        "Platine complète extractible par rotation du levier de sûreté.",
                        (0.0, -0.25, 0.0),
                    ),
                ],
            ),
            c(
                "svd-canon", "Canon de précision 620 mm", "svd_canon", "Acier chromé", 1280,
                "Balistique tendue longue distance",
                "Canon long à 4 rayures au pas de 240 mm avec cache-flamme à 5 fentes.",
                (0.55, 0.12, 0.0),
                [
                    c(
                        "svd-piston", "Piston court & tige-poussoir", "svd_piston", "Acier inoxydable", 125,
                        "Impulsion courte limitant les vibrations du canon",
                        "Contrairement à l'AKM, le piston se désolidarise après quelques millimètres.",
                        (0.0, 0.25, 0.0),
                    )
                ],
            ),
            c(
                "svd-lunette", "Lunette PSO-1 4x24", "svd_lunette", "Alliage magnésium & verre", 620,
                "Optique stadimétrique à montage latéral",
                "Lunette militaire déportée à gauche permettant l'usage des hausses mécaniques.",
                (-0.05, 0.45, 0.22),
                [
                    c(
                        "svd-reticule", "Bloc réticule illuminé", "svd_reticule", "Verre gravé & laiton", 95,
                        "Évaluation de distance jusqu'à 1000 m",
                        "Télémètre stadimétrique intégré dans le champ optique.",
                        (0.0, 0.18, 0.15),
                    )
                ],
            ),
            c(
                "svd-chargeur", "Chargeur acier 10 coups", "svd_chargeur", "Acier embouti", 210,
                "Alimentation à bourrelet 7.62x54mmR",
                "Chargeur à double colonne quinconce.",
                (0.0, -0.45, 0.0),
            ),
        ],
    },

    # ==================== 4. PISTOLETS-MITRAILLEURS ====================
    {
        "id": "hk-mp5a3",
        "nom": "HK MP5A3",
        "categorie": "Pistolets-mitrailleurs",
        "calibre": "9x19mm Parabellum",
        "fabricant": "Heckler & Koch",
        "paysOrigine": "Allemagne",
        "anneeIntroduction": 1966,
        "longueurMm": 680,
        "capaciteChargeur": 30,
        "systemeFonctionnement": "Culasse fermée à retardement par galets (Roller-delayed blowback)",
        "porteeEfficaceM": 200,
        "cadenceTirCpm": 800,
        "description": "Pistolet-mitrailleur de référence utilisant un verrouillage par galets offrant une grande stabilité en tir automatique.",
        "modele3D": {"cheminFichier": "models/hk_mp5a3.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "mp5-boitier", "Boîtier tubulaire supérieur", "mp5_boitier", "Acier embouti soudé", 920,
                "Guidage du levier d'armement et de l'ensemble mobile",
                "Boîtier recevant la célèbre fente d'armement HK en L sur le tube supérieur.",
                (0.0, 0.18, 0.0),
                [
                    c(
                        "mp5-tete-galets", "Culasse à retardement par galets", "mp5_tete_galets", "Acier cémenté", 310,
                        "Retardement d'ouverture mécanique à culasse fermée",
                        "Deux galets cylindriques verrouillant la tête dans l'extension de canon.",
                        (-0.15, 0.3, 0.2),
                        [
                            c(
                                "mp5-galets", "Paire de galets & pièce de verrouillage", "mp5_galets", "Acier à roulement", 38,
                                "Régulation de la vitesse d'ouverture selon la pression",
                                "Coin angulaire repoussant les deux galets dans leurs logements.",
                                (0.15, 0.12, 0.16),
                            ),
                            c(
                                "mp5-percuteur", "Percuteur", "mp5_percuteur", "Acier trempé", 14,
                                "Percussion centrale",
                                "Tige axiale actionnée par le chien interne.",
                                (-0.2, 0.12, 0.0),
                            ),
                        ],
                    )
                ],
            ),
            c(
                "mp5-poignee", "Bloc poignée & sélecteur Navy", "mp5_poignee", "Polymère renforcé", 340,
                "Groupe détente modulaire à 3 modes",
                "Boîtier polymère inférieur à pictogrammes (sûreté, coup par coup, rafale).",
                (0.0, -0.25, 0.0),
            ),
            c(
                "mp5-canon", "Canon 225 mm & garde-main tropical", "mp5_canon", "Acier & polymère", 580,
                "Précision et fixation rapide Tri-Lug",
                "Canon à 3 tenons frontaux pour montage rapide de modérateur de son.",
                (0.5, 0.1, 0.0),
            ),
            c(
                "mp5-crosse", "Crosse rétractable à deux branches", "mp5_crosse", "Acier & polymère", 480,
                "Compacité maximale en transport",
                "Crosse coulissant le long des rainures latérales du boîtier.",
                (-0.52, 0.0, 0.0),
            ),
            c(
                "mp5-chargeur", "Chargeur courbe 30 coups", "mp5_chargeur", "Acier traité", 170,
                "Alimentation fluide de la munition 9mm",
                "Chargeur cintré éliminant les frottements d'alimentation.",
                (0.0, -0.5, 0.0),
            ),
        ],
    },
    {
        "id": "fn-p90",
        "nom": "FN P90",
        "categorie": "Pistolets-mitrailleurs",
        "calibre": "5.7x28mm SS190",
        "fabricant": "FN Herstal",
        "paysOrigine": "Belgique",
        "anneeIntroduction": 1990,
        "longueurMm": 505,
        "capaciteChargeur": 50,
        "systemeFonctionnement": "Bullpup, culasse non calée, éjection vers le bas",
        "porteeEfficaceM": 200,
        "cadenceTirCpm": 900,
        "description": "Arme de défense personnelle (PDW) à architecture bullpup intégralement ambidextre avec chargeur horizontal rotatif de 50 coups.",
        "modele3D": {"cheminFichier": "models/fn_p90.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "p90-carcasse", "Carcasse bullpup monobloc", "p90_carcasse", "Polymère composite haute ténacité", 1180,
                "Ergonomie ambidextre et logement arrière de la mécanique",
                "Coque profilée intégrant la poignée pistolet avant et le conduit d'éjection vertical.",
                (0.0, -0.25, 0.0),
                [
                    c(
                        "p90-culasse", "Culasse arrière & ressorts doubles", "p90_culasse", "Acier usiné", 490,
                        "Cyclage à 900 coups/min derrière la poignée",
                        "Bloc culasse guidé par deux tiges-guides parallèles.",
                        (-0.35, 0.2, 0.15),
                        [
                            c(
                                "p90-percuteur", "Percuteur & extracteur", "p90_percuteur", "Acier trempé", 22,
                                "Mise à feu et éjection vers le bas",
                                "Mécanisme orientant les douilles vides dans le puits inférieur.",
                                (-0.2, 0.15, 0.0),
                            )
                        ],
                    )
                ],
            ),
            c(
                "p90-chargeur", "Chargeur horizontal 50 coups", "p90_chargeur", "Polycarbonate translucide", 185,
                "Stockage parallèle au canon avec rampe hélicoïdale",
                "Chargeur supérieur retournant chaque cartouche de 90° avant l'introduction en chambre.",
                (0.05, 0.45, 0.0),
                [
                    c(
                        "p90-rampe-rotative", "Rampe hélicoïdale d'orientation", "p90_rampe_rotative", "Polymère autolubrifiant", 35,
                        "Rotation de 90° des cartouches 5.7x28mm",
                        "Gorge spirale guidant la munition de l'horizontale vers l'axe du canon.",
                        (0.25, 0.12, 0.0),
                    )
                ],
            ),
            c(
                "p90-canon-visee", "Bloc canon & viseur réflexe", "p90_canon_visee", "Acier & aluminium", 640,
                "Ensemble canon 263 mm et rail optique surélevé",
                "Canon logé sur toute la longueur du boîtier avec levier d'armement bilatéral.",
                (0.45, 0.18, 0.0),
            ),
        ],
    },

    # ==================== 5. FUSILS À POMPE ====================
    {
        "id": "remington-870",
        "nom": "Remington 870",
        "categorie": "Fusils à pompe",
        "calibre": "Calibre 12 (12/76)",
        "fabricant": "Remington Arms",
        "paysOrigine": "États-Unis",
        "anneeIntroduction": 1950,
        "longueurMm": 1060,
        "capaciteChargeur": 7,
        "systemeFonctionnement": "Répétition manuelle à pompe avec double tringle d'armement",
        "porteeEfficaceM": 50,
        "cadenceTirCpm": 25,
        "description": "Fusil à pompe classique à boîtier en acier massif usiné et double barre d'action empêchant tout coincement de la pompe.",
        "modele3D": {"cheminFichier": "models/remington_870.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "r870-boitier", "Boîtier acier massif", "r870_boitier", "Acier forgé et fraisé", 980,
                "Verrouillage et chargement par le bas",
                "Boîtier monobloc résistant aux plus fortes charges Magnum.",
                (0.0, 0.1, 0.0),
                [
                    c(
                        "r870-culasse", "Bloc culasse & verrou basculant", "r870_culasse", "Acier chromé", 310,
                        "Verrouillage dans l'extension de canon",
                        "Culasse guidée par la glissière des deux tringles.",
                        (0.0, 0.28, 0.2),
                        [
                            c(
                                "r870-percuteur", "Percuteur & ressort", "r870_percuteur", "Acier trempé", 18,
                                "Percussion centrale calibre 12",
                                "Percuteur guidé avec ressort de rappel.",
                                (-0.2, 0.1, 0.0),
                            )
                        ],
                    )
                ],
            ),
            c(
                "r870-pompe", "Pompe coulissante & double tringle", "r870_pompe", "Polymère / Bois & acier", 390,
                "Réarmement manuel positif à double barre",
                "Fût mobile relié au transporteur par deux tringles parallèles.",
                (0.35, -0.25, 0.0),
            ),
            c(
                "r870-canon-mag", "Canon 508 mm & tube magasin", "r870_canon_mag", "Acier bronzé", 1180,
                "Tir des cartouches et stockage tubulaire inférieur",
                "Canon cylindrique surmontant le tube magasin sous-canon à ressort.",
                (0.55, 0.15, 0.0),
                [
                    c(
                        "r870-ressort-mag", "Ressort de tube magasin", "r870_ressort_mag", "Acier à ressort", 65,
                        "Poussée des 7 cartouches vers l'auget élévateur",
                        "Long ressort hélicoïdal logé dans le tube inférieur.",
                        (0.25, -0.18, 0.0),
                    )
                ],
            ),
            c(
                "r870-crosse", "Crosse fixe ergonomique", "r870_crosse", "Noyer / Polymère", 540,
                "Absorption du recul calibre 12",
                "Crosse dotée d'une plaque de couche amortissante.",
                (-0.55, -0.1, 0.0),
            ),
        ],
    },
    {
        "id": "benelli-m4",
        "nom": "Benelli M4 Super 90",
        "categorie": "Fusils à pompe",
        "calibre": "Calibre 12 (12/76)",
        "fabricant": "Benelli Armi S.p.A.",
        "paysOrigine": "Italie",
        "anneeIntroduction": 1999,
        "longueurMm": 1010,
        "capaciteChargeur": 7,
        "systemeFonctionnement": "Semi-automatique à double piston auto-régulé (ARGO)",
        "porteeEfficaceM": 50,
        "cadenceTirCpm": 180,
        "description": "Fusil tactique semi-automatique employant le système ARGO à deux pistons courts directement devant la chambre.",
        "modele3D": {"cheminFichier": "models/benelli_m4.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "bm4-boitier", "Boîtier alliage & rail Picatinny", "bm4_boitier", "Aluminium Ergal anodisé", 850,
                "Châssis léger recevant le groupe ARGO",
                "Boîtier équipé d'un rail supérieur et d'œilleton Ghost Ring.",
                (0.0, 0.15, 0.0),
                [
                    c(
                        "bm4-culasse", "Culasse rotative à 2 tenons", "bm4_culasse", "Acier traité", 360,
                        "Verrouillage mécanique sûr quel que soit le chargement",
                        "Ensemble mobile recevant l'impulsion des deux pistons ARGO.",
                        (-0.15, 0.28, 0.2),
                        [
                            c(
                                "bm4-tete-rotative", "Tête de verrouillage & percuteur", "bm4_tete_rotative", "Acier trempé", 115,
                                "Obturation et percussion",
                                "Tête rotative pilotée par came hélicoïdale.",
                                (0.2, 0.12, 0.15),
                            )
                        ],
                    )
                ],
            ),
            c(
                "bm4-canon-argo", "Canon 470 mm & double piston ARGO", "bm4_canon_argo", "Acier chromé", 1220,
                "Auto-régulation des gaz sans réglage manuel",
                "Deux pistons inoxydables courts situés sous le canon près de la chambre.",
                (0.55, 0.15, 0.0),
                [
                    c(
                        "bm4-pistons", "Double piston inox ARGO", "bm4_pistons", "Acier inoxydable", 140,
                        "Auto-nettoyage et fiabilité tout type de cartouche",
                        "Soupapes parallèles évacuant automatiquement l'excès de pression.",
                        (0.0, -0.2, 0.15),
                    )
                ],
            ),
            c(
                "bm4-mag", "Tube magasin & garde-main", "bm4_mag", "Acier & polymère", 450,
                "Alimentation tubulaire 7 cartouches",
                "Tube inférieur surmonté de deux coques de prise en main.",
                (0.35, -0.22, 0.0),
            ),
            c(
                "bm4-crosse", "Crosse télescopique tactique", "bm4_crosse", "Polymère renforcé", 610,
                "Poignée pistolet et appui-épaule ajustable",
                "Crosse réglable à 3 positions autour du tube tampon.",
                (-0.55, -0.05, 0.0),
            ),
        ],
    },

    # ==================== 6. MITRAILLEUSES LÉGÈRES ====================
    {
        "id": "fn-minimi",
        "nom": "FN Minimi (M249)",
        "categorie": "Mitrailleuses légères",
        "calibre": "5.56x45mm OTAN",
        "fabricant": "FN Herstal",
        "paysOrigine": "Belgique",
        "anneeIntroduction": 1974,
        "longueurMm": 1040,
        "capaciteChargeur": 200,
        "systemeFonctionnement": "Emprunt de gaz à piston long, tir culasse ouverte, double alimentation bande/chargeur",
        "porteeEfficaceM": 800,
        "cadenceTirCpm": 800,
        "description": "Mitrailleuse légère de section offrant un changement rapide du canon et une double alimentation par bande désintégrable ou chargeur STANAG.",
        "modele3D": {"cheminFichier": "models/fn_minimi.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "minimi-boitier", "Boîtier acier & capot d'alimentation", "minimi_boitier", "Acier soudé haute résistance", 2650,
                "Entraînement de la bande et guidage du tir culasse ouverte",
                "Carcasse robuste avec capot supérieur articulé à griffes d'entraînement.",
                (0.0, 0.1, 0.0),
                [
                    c(
                        "minimi-capot", "Capot d'alimentation à cliquets", "minimi_capot", "Acier embouti", 540,
                        "Avancement pas à pas de la bande M27",
                        "Système de leviers actionné par un tenon de l'ensemble mobile.",
                        (0.0, 0.42, 0.0),
                        [
                            c(
                                "minimi-cliquets", "Panneau à cliquets d'entraînement", "minimi_cliquets", "Acier traité", 130,
                                "Indexation de la cartouche suivante",
                                "Double griffe à ressort empêchant le recul de la bande.",
                                (0.0, 0.2, 0.18),
                            )
                        ],
                    ),
                    c(
                        "minimi-ensemble-mobile", "Ensemble mobile & piston long", "minimi_ensemble_mobile", "Acier allié", 720,
                        "Cyclage continu à culasse ouverte",
                        "Porte-culasse lourd avec culasse rotative à 2 tenons.",
                        (-0.25, 0.15, 0.25),
                    ),
                ],
            ),
            c(
                "minimi-canon", "Canon à changement rapide & bipied", "minimi_canon", "Acier chromé Stellite", 1650,
                "Remplacement en quelques secondes face à la surchauffe",
                "Canon muni d'une poignée de transport et d'un régulateur de gaz.",
                (0.6, 0.15, 0.0),
                [
                    c(
                        "minimi-bipied", "Bipied repliable télescopique", "minimi_bipied", "Acier embouti", 520,
                        "Appui de tir continu en rafale",
                        "Bipied fixé au tube de gaz avec pivotement latéral.",
                        (0.35, -0.35, 0.0),
                    )
                ],
            ),
            c(
                "minimi-crosse", "Crosse tubulaire & tampon hydraulique", "minimi_crosse", "Polymère & acier", 780,
                "Régularisation de la cadence et amortissement",
                "Crosse intégrant un amortisseur hydraulique de fin de course.",
                (-0.58, -0.05, 0.0),
            ),
            c(
                "minimi-boite", "Boîte souple / rigide 200 coups", "minimi_boite", "Polymère haute densité", 560,
                "Stockage protégé de la bande de munitions",
                "Caissette clipsable sous le boîtier guidant la bande maillée.",
                (0.0, -0.52, 0.0),
            ),
        ],
    },
    {
        "id": "pkm",
        "nom": "PKM",
        "categorie": "Mitrailleuses légères",
        "calibre": "7.62x54mmR",
        "fabricant": "Usine Degtiarev (ZID)",
        "paysOrigine": "Russie",
        "anneeIntroduction": 1969,
        "longueurMm": 1192,
        "capaciteChargeur": 100,
        "systemeFonctionnement": "Emprunt de gaz à piston long, tir culasse ouverte, extraction à deux temps",
        "porteeEfficaceM": 1000,
        "cadenceTirCpm": 650,
        "description": "Mitrailleuse polyvalente légère réputée pour sa masse contenue et son mécanisme d'extraction à deux temps adapté aux douilles à bourrelet.",
        "modele3D": {"cheminFichier": "models/pkm.glb", "format": "GLB", "echelle": 1.0},
        "composants": [
            c(
                "pkm-boitier", "Boîtier & mécanisme à deux temps", "pkm_boitier", "Acier embouti riveté", 2850,
                "Extraction arrière hors bande puis chambrage avant",
                "Architecture spécifique arrachant la cartouche à bourrelet vers l'arrière avant de la descendre face à la chambre.",
                (0.0, 0.1, 0.0),
                [
                    c(
                        "pkm-capot", "Capot d'alimentation & plateau", "pkm_capot", "Acier traité", 620,
                        "Guidage de la bande métallique continue",
                        "Plateau d'alimentation avec levier d'extraction.",
                        (0.0, 0.4, 0.0),
                    ),
                    c(
                        "pkm-ensemble-mobile", "Ensemble mobile & griffe d'extraction", "pkm_ensemble_mobile", "Acier forgé", 790,
                        "Double action d'extraction et de verrouillage rotatif",
                        "Transporteur solidaire du piston inférieur.",
                        (-0.2, 0.15, 0.25),
                        [
                            c(
                                "pkm-culasse", "Tête de culasse rotative", "pkm_culasse", "Acier cémenté", 210,
                                "Verrouillage symétrique 7.62x54mmR",
                                "Culasse robuste avec percuteur intégré.",
                                (0.2, 0.1, 0.15),
                            )
                        ],
                    ),
                ],
            ),
            c(
                "pkm-canon", "Canon lourd interchangeable 605 mm", "pkm_canon", "Acier chromé", 2400,
                "Tenue thermique en tir soutenu",
                "Canon à paroi épaisse doté d'une poignée de démontage rapide et cache-flamme conique.",
                (0.62, 0.14, 0.0),
                [
                    c(
                        "pkm-bipied", "Bipied léger intégré", "pkm_bipied", "Acier embouti", 560,
                        "Stabilisation au sol",
                        "Bipied fixé directement sur le tube d'emprunt de gaz.",
                        (0.35, -0.35, 0.0),
                    )
                ],
            ),
            c(
                "pkm-crosse", "Crosse évidée en bois lamellé", "pkm_crosse", "Bois lamellé-collé", 680,
                "Épaulement et appui de tir couché",
                "Crosse allégée avec appui-épaule articulé.",
                (-0.58, -0.05, 0.0),
            ),
            c(
                "pkm-boite", "Boîte à bande 100 coups", "pkm_boite", "Aluminium embouti", 490,
                "Ravitaillement sous le boîtier",
                "Caissette latérale/inférieure verrouillée par crochet à ressort.",
                (0.0, -0.5, 0.0),
            ),
        ],
    },
]


def poids_recursif(comp: dict[str, Any]) -> int:
    return int(comp.get("poidsGrammes", 0)) + sum(
        poids_recursif(sc) for sc in comp.get("sousComposants", [])
    )


def nb_pieces_recursif(comp: dict[str, Any]) -> int:
    return 1 + sum(nb_pieces_recursif(sc) for sc in comp.get("sousComposants", []))


def to_composant_vue(comp: dict[str, Any], depth: int = 1) -> dict[str, Any]:
    sous = comp.get("sousComposants", [])
    return {
        "identifiant": comp["id"],
        "nom": comp["nom"],
        "nomNoeud3D": comp["nomNoeud3D"],
        "materiau": comp["materiau"],
        "poidsGrammes": comp["poidsGrammes"],
        "poidsCumuleGrammes": poids_recursif(comp),
        "fonctionTechnique": comp["fonctionTechnique"],
        "description": comp["description"],
        "niveauProfondeur": depth,
        "aSousComposants": len(sous) > 0,
        "urlModeleSpecifique": comp.get("urlModeleSpecifique", ""),
        "eclatementX": comp.get("eclatementX", 0.0),
        "eclatementY": comp.get("eclatementY", 0.0),
        "eclatementZ": comp.get("eclatementZ", 0.0),
        "sousPieces": [to_composant_vue(sc, depth + 1) for sc in sous],
    }


def build_web_json() -> dict[str, Any]:
    cat_counts: dict[str, int] = {c_item["nom"]: 0 for c_item in CATEGORIES}
    for arme in ARMES:
        cat_counts[arme["categorie"]] = cat_counts.get(arme["categorie"], 0) + 1

    categories_menu = [
        {
            "libelle": cat["nom"],
            "slug": slugify(cat["nom"]),
            "nbArmes": cat_counts.get(cat["nom"], 0),
            "description": cat["description"],
        }
        for cat in CATEGORIES
    ]

    pages_armes = []
    for arme in ARMES:
        poids_total = sum(poids_recursif(cp) for cp in arme["composants"])
        nb_comp = sum(nb_pieces_recursif(cp) for cp in arme["composants"])
        m3d = arme["modele3D"]
        pages_armes.append(
            {
                "identifiant": arme["id"],
                "titre": arme["nom"],
                "sousTitre": f"{arme['calibre']} - {arme['fabricant']}",
                "calibre": arme["calibre"],
                "fabricant": arme["fabricant"],
                "nomCategorie": arme["categorie"],
                "slugCategorie": slugify(arme["categorie"]),
                "paysOrigine": arme["paysOrigine"],
                "resume": arme["description"],
                "anneeIntroduction": arme["anneeIntroduction"],
                "longueurMm": arme["longueurMm"],
                "capaciteChargeur": arme["capaciteChargeur"],
                "systemeFonctionnement": arme["systemeFonctionnement"],
                "porteeEfficaceM": arme["porteeEfficaceM"],
                "cadenceTirCpm": arme["cadenceTirCpm"],
                "poidsTotalGrammes": poids_total,
                "nbComposants": nb_comp,
                "scene3D": {
                    "urlModele": m3d["cheminFichier"],
                    "formatWeb": m3d["format"],
                    "echelle": m3d["echelle"],
                    "posX": 0.0,
                    "posY": 0.0,
                    "posZ": 0.0,
                },
                "fichesComposants": [to_composant_vue(cp, 1) for cp in arme["composants"]],
            }
        )

    return {
        "titreSite": "Armurerie 3D ENSPD",
        "nbTotalArmes": len(ARMES),
        "categories": categories_menu,
        "armes": pages_armes,
    }


def write_arm_dsl() -> None:
    def q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def render_comp(comp: dict[str, Any], indent: str) -> list[str]:
        lines = [f'{indent}composant {q(comp["nom"])} {{']
        lines.append(f'{indent}\tid {q(comp["id"])}')
        lines.append(f'{indent}\tnoeud3D {q(comp["nomNoeud3D"])}')
        lines.append(f'{indent}\tmateriau {q(comp["materiau"])}')
        lines.append(f'{indent}\tpoids {comp["poidsGrammes"]} g')
        lines.append(f'{indent}\tfonction {q(comp["fonctionTechnique"])}')
        lines.append(f'{indent}\tdescription {q(comp["description"])}')
        lines.append(
            f'{indent}\teclatement ({comp["eclatementX"]}, {comp["eclatementY"]}, {comp["eclatementZ"]})'
        )
        for sc in comp.get("sousComposants", []):
            lines.extend(render_comp(sc, indent + "\t"))
        lines.append(f"{indent}}}")
        return lines

    out: list[str] = ['catalogue "Armurerie 3D ENSPD" {']
    for cat in CATEGORIES:
        out.append(f'\tcategorie {q(cat["nom"])} description {q(cat["description"])}')
    out.append("")
    for arme in ARMES:
        out.append(f'\tarme {q(arme["id"])} {q(arme["nom"])} {{')
        out.append(f'\t\tcategorie {q(arme["categorie"])}')
        out.append(f'\t\tcalibre {q(arme["calibre"])}')
        out.append(f'\t\tfabricant {q(arme["fabricant"])}')
        out.append(f'\t\tpays {q(arme["paysOrigine"])}')
        out.append(f'\t\tannee {arme["anneeIntroduction"]}')
        out.append(f'\t\tlongueur {arme["longueurMm"]} mm')
        out.append(f'\t\tcapacite {arme["capaciteChargeur"]}')
        out.append(f'\t\tsysteme {q(arme["systemeFonctionnement"])}')
        out.append(f'\t\tportee {arme["porteeEfficaceM"]} m')
        out.append(f'\t\tcadence {arme["cadenceTirCpm"]}')
        out.append(f'\t\tdescription {q(arme["description"])}')
        m3d = arme["modele3D"]
        out.append(
            f'\t\tmodele3D {q(m3d["cheminFichier"])} format {m3d["format"]} echelle {m3d["echelle"]}'
        )
        for cp in arme["composants"]:
            out.extend(render_comp(cp, "\t\t"))
        out.append("\t}")
    out.append("}")
    DSL_ARM_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def write_pim_xmi() -> None:
    cat_index = {c_item["nom"]: i for i, c_item in enumerate(CATEGORIES)}
    cat_armes: dict[str, list[str]] = {c_item["nom"]: [] for c_item in CATEGORIES}
    for arme in ARMES:
        cat_armes[arme["categorie"]].append(arme["id"])

    def render_comp(comp: dict[str, Any], indent: str, tag: str) -> list[str]:
        attrs = (
            f'id="{escape(comp["id"])}" '
            f'nom="{escape(comp["nom"])}" '
            f'nomNoeud3D="{escape(comp["nomNoeud3D"])}" '
            f'materiau="{escape(comp["materiau"])}" '
            f'poidsGrammes="{comp["poidsGrammes"]}" '
            f'fonctionTechnique="{escape(comp["fonctionTechnique"])}" '
            f'description="{escape(comp["description"])}" '
            f'eclatementX="{comp["eclatementX"]}" '
            f'eclatementY="{comp["eclatementY"]}" '
            f'eclatementZ="{comp["eclatementZ"]}"'
        )
        sous = comp.get("sousComposants", [])
        if not sous:
            return [f"{indent}<{tag} {attrs}/>"]
        lines = [f"{indent}<{tag} {attrs}>"]
        for sc in sous:
            lines.extend(render_comp(sc, indent + "  ", "sousComposants"))
        lines.append(f"{indent}</{tag}>")
        return lines

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<armurerie:Catalogue',
        '    xmi:version="2.0"',
        '    xmlns:xmi="http://www.omg.org/XMI"',
        '    xmlns:armurerie="http://fr.univ.armes3d/armurerie"',
        '    nom="Armurerie 3D ENSPD">',
    ]
    for cat in CATEGORIES:
        ids = " ".join(cat_armes[cat["nom"]])
        lines.append(
            f'  <categories nom="{escape(cat["nom"])}" description="{escape(cat["description"])}" armes="{escape(ids)}"/>'
        )
    for arme in ARMES:
        cidx = cat_index[arme["categorie"]]
        lines.append(
            f'  <armes id="{escape(arme["id"])}" nom="{escape(arme["nom"])}" '
            f'calibre="{escape(arme["calibre"])}" fabricant="{escape(arme["fabricant"])}" '
            f'paysOrigine="{escape(arme["paysOrigine"])}" description="{escape(arme["description"])}" '
            f'anneeIntroduction="{arme["anneeIntroduction"]}" longueurMm="{arme["longueurMm"]}" '
            f'capaciteChargeur="{arme["capaciteChargeur"]}" systemeFonctionnement="{escape(arme["systemeFonctionnement"])}" '
            f'porteeEfficaceM="{arme["porteeEfficaceM"]}" cadenceTirCpm="{arme["cadenceTirCpm"]}" '
            f'categorie="//@categories.{cidx}">'
        )
        for cp in arme["composants"]:
            lines.extend(render_comp(cp, "    ", "composants"))
        m3d = arme["modele3D"]
        lines.append(
            f'    <modele3D cheminFichier="{escape(m3d["cheminFichier"])}" format="{m3d["format"]}" echelle="{m3d["echelle"]}"/>'
        )
        lines.append("  </armes>")
    lines.append("</armurerie:Catalogue>")
    PIM_XMI_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_psm_xmi(data: dict[str, Any]) -> None:
    def render_cv(cv: dict[str, Any], indent: str, tag: str) -> list[str]:
        attrs = (
            f'identifiant="{escape(cv["identifiant"])}" '
            f'nom="{escape(cv["nom"])}" '
            f'nomNoeud3D="{escape(cv["nomNoeud3D"])}" '
            f'materiau="{escape(cv["materiau"])}" '
            f'poidsGrammes="{cv["poidsGrammes"]}" '
            f'poidsCumuleGrammes="{cv["poidsCumuleGrammes"]}" '
            f'fonctionTechnique="{escape(cv["fonctionTechnique"])}" '
            f'description="{escape(cv["description"])}" '
            f'niveauProfondeur="{cv["niveauProfondeur"]}" '
            f'aSousComposants="{"true" if cv["aSousComposants"] else "false"}" '
            f'urlModeleSpecifique="{escape(cv["urlModeleSpecifique"])}" '
            f'eclatementX="{cv["eclatementX"]}" '
            f'eclatementY="{cv["eclatementY"]}" '
            f'eclatementZ="{cv["eclatementZ"]}"'
        )
        sous = cv.get("sousPieces", [])
        if not sous:
            return [f"{indent}<{tag} {attrs}/>"]
        lines = [f"{indent}<{tag} {attrs}>"]
        for sc in sous:
            lines.extend(render_cv(sc, indent + "  ", "sousPieces"))
        lines.append(f"{indent}</{tag}>")
        return lines

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<armurerieweb:SiteWebArmurerie xmi:version="2.0" xmlns:xmi="http://www.omg.org/XMI" '
        f'xmlns:armurerieweb="http://fr.univ.armes3d/armurerieweb" '
        f'titreSite="{escape(data["titreSite"])}" nbTotalArmes="{data["nbTotalArmes"]}">',
    ]
    for cat in data["categories"]:
        lines.append(
            f'  <categoriesMenu libelle="{escape(cat["libelle"])}" slug="{escape(cat["slug"])}" '
            f'nbArmes="{cat["nbArmes"]}" description="{escape(cat["description"])}"/>'
        )
    for arme in data["armes"]:
        lines.append(
            f'  <pagesArmes identifiant="{escape(arme["identifiant"])}" titre="{escape(arme["titre"])}" '
            f'sousTitre="{escape(arme["sousTitre"])}" calibre="{escape(arme["calibre"])}" '
            f'fabricant="{escape(arme["fabricant"])}" nomCategorie="{escape(arme["nomCategorie"])}" '
            f'slugCategorie="{escape(arme["slugCategorie"])}" paysOrigine="{escape(arme["paysOrigine"])}" '
            f'resume="{escape(arme["resume"])}" anneeIntroduction="{arme["anneeIntroduction"]}" '
            f'longueurMm="{arme["longueurMm"]}" capaciteChargeur="{arme["capaciteChargeur"]}" '
            f'systemeFonctionnement="{escape(arme["systemeFonctionnement"])}" '
            f'porteeEfficaceM="{arme["porteeEfficaceM"]}" cadenceTirCpm="{arme["cadenceTirCpm"]}" '
            f'poidsTotalGrammes="{arme["poidsTotalGrammes"]}" nbComposants="{arme["nbComposants"]}">'
        )
        s3d = arme["scene3D"]
        lines.append(
            f'    <scene3D urlModele="{escape(s3d["urlModele"])}" formatWeb="{escape(s3d["formatWeb"])}" '
            f'echelle="{s3d["echelle"]}" posX="{s3d["posX"]}" posY="{s3d["posY"]}" posZ="{s3d["posZ"]}"/>'
        )
        for cp in arme["fichesComposants"]:
            lines.extend(render_cv(cp, "    ", "fichesComposants"))
        lines.append("  </pagesArmes>")
    lines.append("</armurerieweb:SiteWebArmurerie>")
    PSM_XMI_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_web_artifacts(data: dict[str, Any]) -> None:
    for path in (GEN_JSON_PATH, GEN_TS_PATH, GEN_CFG_PATH, SEED_SQL_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)

    json_str = json.dumps(data, ensure_ascii=False, indent=2)
    GEN_JSON_PATH.write_text(json_str + "\n", encoding="utf-8")

    ts_content = (
        "import type { CatalogueData } from '../types/armurerie';\n\n"
        "// Fichier généré automatiquement par la chaîne IDM (Acceleo 4 / catalogue_web.xmi).\n"
        f"export const catalogueData: CatalogueData = {json_str};\n"
    )
    GEN_TS_PATH.write_text(ts_content, encoding="utf-8")

    cfg_content = (
        "export const generatedSiteConfig = {\n"
        f'  titreSite: "{data["titreSite"]}",\n'
        f'  nbTotalArmes: {data["nbTotalArmes"]},\n'
        "  // [protected ('custom-config')]\n"
        '  academicBanner: "Plateforme académique ENSPD — Vocation exclusivement pédagogique et encyclopédique (aucune vente).",\n'
        '  defaultHighlightColor: "#06b6d4",\n'
        '  selectedHighlightColor: "#f59e0b"\n'
        "  // [/protected]\n"
        "};\n"
    )
    GEN_CFG_PATH.write_text(cfg_content, encoding="utf-8")

    def sql_s(val: str) -> str:
        return val.replace("'", "''")

    sql_lines = ["-- Script SQL généré depuis le catalogue IDM", "BEGIN;"]
    for cat in data["categories"]:
        sql_lines.append(
            f"INSERT INTO categories (code_categorie, nom, description) "
            f"VALUES ('{sql_s(cat['slug'])}', '{sql_s(cat['libelle'])}', '{sql_s(cat['description'])}') "
            f"ON CONFLICT (code_categorie) DO UPDATE SET nom = EXCLUDED.nom, description = EXCLUDED.description;"
        )
    for arme in data["armes"]:
        sql_lines.append(
            "INSERT INTO armes (id, nom, calibre, fabricant, pays_origine, description, "
            "annee_introduction, longueur_mm, capacite_chargeur, systeme_fonctionnement, "
            "portee_efficace_m, cadence_tir_cpm, categorie_id) "
            f"SELECT '{sql_s(arme['identifiant'])}', '{sql_s(arme['titre'])}', '{sql_s(arme['calibre'])}', "
            f"'{sql_s(arme['fabricant'])}', '{sql_s(arme['paysOrigine'])}', '{sql_s(arme['resume'])}', "
            f"{arme['anneeIntroduction']}, {arme['longueurMm']}, {arme['capaciteChargeur']}, "
            f"'{sql_s(arme['systemeFonctionnement'])}', {arme['porteeEfficaceM']}, {arme['cadenceTirCpm']}, "
            f"id FROM categories WHERE code_categorie = '{sql_s(arme['slugCategorie'])}' "
            "ON CONFLICT (id) DO UPDATE SET nom = EXCLUDED.nom, calibre = EXCLUDED.calibre, "
            "fabricant = EXCLUDED.fabricant, pays_origine = EXCLUDED.pays_origine, description = EXCLUDED.description;"
        )
    sql_lines.append("COMMIT;")
    SEED_SQL_PATH.write_text("\n".join(sql_lines) + "\n", encoding="utf-8")


def main() -> None:
    data = build_web_json()
    write_arm_dsl()
    write_pim_xmi()
    write_psm_xmi(data)
    write_web_artifacts(data)
    print(f"Synchronisation réussie : {data['nbTotalArmes']} armes, {len(data['categories'])} catégories.")


if __name__ == "__main__":
    main()
