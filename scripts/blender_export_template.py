"""
Script Python Blender (`bpy`) pour Armurerie 3D ENSPD.
Génère automatiquement dans l'Outliner Blender la hiérarchie exacte d'Empty pré-nommés
(`nomNoeud3D` + Custom Properties) à partir de `src/generated/catalogue.generated.json`,
et fournit la fonction d'export `.glb` avec compression Draco optimisée pour Three.js.

Usage en ligne de commande :
  blender --background --python scripts/blender_export_template.py -- --weapon glock-19 --save-blend glock19_rig.blend

Usage dans l'éditeur Scripting de Blender :
  Modifiez WEAPON_ID ci-dessous puis cliquez sur Run Script.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import bpy  # type: ignore

WEAPON_ID = "glock-19"
CATALOG_JSON = Path(__file__).resolve().parent.parent / "src/generated/catalogue.generated.json"


def create_empty_node(
    name: str,
    collection: Any,
    parent_obj: Any | None,
    extras: dict[str, Any],
) -> Any:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.08
    collection.objects.link(obj)
    if parent_obj is not None:
        obj.parent = parent_obj
    for k, v in extras.items():
        obj[k] = v
    return obj


def build_weapon_outliner(weapon_id: str) -> Any:
    data = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    weapon = next((w for w in data["armes"] if w["identifiant"] == weapon_id), None)
    if weapon is None:
        raise ValueError(f"Arme '{weapon_id}' introuvable dans {CATALOG_JSON}")

    col_name = f"Armurerie3D_{weapon_id}"
    collection = bpy.data.collections.get(col_name) or bpy.data.collections.new(col_name)
    if collection.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(collection)

    root_obj = create_empty_node(
        f"weapon_{weapon_id}",
        collection,
        None,
        {"weaponId": weapon_id, "titre": weapon["titre"]},
    )

    def add_comp(comp: dict[str, Any], parent_obj: Any) -> None:
        node = create_empty_node(
            comp["nomNoeud3D"],
            collection,
            parent_obj,
            {
                "componentId": comp["identifiant"],
                "nom": comp["nom"],
                "materiau": comp["materiau"],
                "poidsGrammes": comp["poidsGrammes"],
                "explode": [comp["eclatementX"], comp["eclatementY"], comp["eclatementZ"]],
            },
        )
        for sc in comp.get("sousPieces", []):
            add_comp(sc, node)

    for top_comp in weapon["fichesComposants"]:
        add_comp(top_comp, root_obj)

    print(f"[Armurerie3D] Hiérarchie Blender créée dans la collection '{col_name}'.")
    return root_obj


def export_weapon_glb(output_glb: Path) -> None:
    """Exporte la scène Blender en .glb optimisé Draco + Y-Up + Custom Properties."""
    output_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(output_glb),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=10,
    )
    print(f"[Armurerie3D] Export GLB Draco terminé : {output_glb}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    target_weapon = WEAPON_ID
    save_blend: Path | None = None
    export_path: Path | None = None

    i = 0
    while i < len(argv):
        if argv[i] == "--weapon" and i + 1 < len(argv):
            target_weapon = argv[i + 1]
            i += 2
        elif argv[i] == "--save-blend" and i + 1 < len(argv):
            save_blend = Path(argv[i + 1])
            i += 2
        elif argv[i] == "--export-glb" and i + 1 < len(argv):
            export_path = Path(argv[i + 1])
            i += 2
        else:
            i += 1

    build_weapon_outliner(target_weapon)
    if save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(save_blend))
    if export_path:
        export_weapon_glb(export_path)
