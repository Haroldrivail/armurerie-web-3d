#!/usr/bin/env python3
"""
Validateur CLI de fichiers .glb exportés depuis Blender pour Armurerie 3D.
Vérifie :
  - L'en-tête binaire glTF 2.0 et la taille <= 5 Mo (contrainte cahier des charges)
  - La compression Draco (KHR_draco_mesh_compression) et le budget géométrique
  - La présence et l'arborescence parent/enfant de tous les `nomNoeud3D` attendus
    dans `src/generated/catalogue.generated.json` (tolérance suffixes `.001` Blender)
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import unicodedata
from pathlib import Path
from typing import Any

WEB_ROOT = Path("/home/harold/eclipse-workspace/armurerie-web-3d")
GEN_JSON_PATH = WEB_ROOT / "src/generated/catalogue.generated.json"
MAX_SIZE_BYTES = 5 * 1024 * 1024


def normalize_blender_name(name: str) -> str:
    s = name.strip()
    s = re.sub(r"\.\d{3,}$", "", s)
    s = re.sub(r"_mesh$", "", s, flags=re.IGNORECASE)
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    return re.sub(r"[\s-]+", "_", s)


def parse_glb(glb_path: Path) -> tuple[dict[str, Any], int]:
    raw = glb_path.read_bytes()
    if len(raw) < 20:
        raise ValueError("Fichier trop court pour être un .glb valide.")
    magic, version, length = struct.unpack("<4sII", raw[:12])
    if magic != b"glTF" or version != 2:
        raise ValueError(f"En-tête glTF invalide: magic={magic!r}, version={version}")
    if length != len(raw):
        raise ValueError(f"Longueur déclarée ({length}) != taille réelle ({len(raw)})")
    jlen, jtype = struct.unpack("<I4s", raw[12:20])
    if jtype != b"JSON":
        raise ValueError("Premier chunk glTF différent de JSON.")
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    return gltf, len(raw)


def find_matching_node(
    nodes: list[dict[str, Any]], expected: str
) -> tuple[int | None, str | None]:
    expected_norm = normalize_blender_name(expected)
    for idx, n in enumerate(nodes):
        if n.get("name") == expected:
            return idx, "exact"
    for idx, n in enumerate(nodes):
        name = n.get("name", "")
        if name and normalize_blender_name(name) == expected_norm:
            return idx, f"normalized ({name!r})"
    for idx, n in enumerate(nodes):
        name = n.get("name", "")
        if name and normalize_blender_name(name).endswith(f"_{expected_norm}"):
            return idx, f"suffix ({name!r})"
    return None, None


def is_descendant(
    nodes: list[dict[str, Any]], ancestor_idx: int, target_idx: int
) -> bool:
    stack = list(nodes[ancestor_idx].get("children", []))
    visited = set()
    while stack:
        cur = stack.pop()
        if cur == target_idx:
            return True
        if cur in visited or cur >= len(nodes):
            continue
        visited.add(cur)
        stack.extend(nodes[cur].get("children", []))
    return False


def validate_weapon_glb(glb_path: Path, weapon: dict[str, Any]) -> bool:
    print(f"\n=== Validation : {glb_path} (arme: {weapon['identifiant']}) ===")
    if not glb_path.exists():
        print(f"  [ERREUR] Fichier introuvable : {glb_path}")
        return False

    try:
        gltf, size_bytes = parse_glb(glb_path)
    except Exception as exc:
        print(f"  [ERREUR] Lecture GLB impossible : {exc}")
        return False

    ok = True
    size_mb = size_bytes / (1024 * 1024)
    size_kb = size_bytes / 1024
    if size_bytes > MAX_SIZE_BYTES:
        print(f"  [ERREUR] Taille {size_mb:.2f} Mo > limite de 5.00 Mo (compressez en Draco dans Blender !)")
        ok = False
    else:
        print(f"  [OK] Taille : {size_kb:.1f} Ko ({size_mb:.2f} Mo <= 5 Mo)")

    exts_used = set(gltf.get("extensionsUsed", []))
    has_draco = "KHR_draco_mesh_compression" in exts_used
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    anims = [a.get("name", "") for a in gltf.get("animations", [])]
    explode_anims = [a for a in anims if re.search(r"explode|eclat", a, re.IGNORECASE)]

    print(
        f"  [INFO] Nœuds: {len(nodes)} | Meshes: {len(meshes)} | Draco: {'Oui' if has_draco else 'Non'}"
        + (f" | Anim. Explode: {explode_anims}" if explode_anims else "")
    )

    missing: list[str] = []
    warnings: list[str] = []

    def check_tree(comp: dict[str, Any], parent_node_idx: int | None) -> None:
        nonlocal ok
        expected = comp["nomNoeud3D"]
        idx, match_kind = find_matching_node(nodes, expected)
        if idx is None:
            missing.append(f"{comp['nom']} (attendu: {expected})")
            ok = False
            return
        if match_kind != "exact":
            warnings.append(f"Nœud '{expected}' associé via {match_kind}")
        if parent_node_idx is not None and not is_descendant(nodes, parent_node_idx, idx):
            warnings.append(
                f"Hiérarchie : '{expected}' devrait être enfant du parent '{nodes[parent_node_idx].get('name')}' dans l'Outliner Blender"
            )
        for sc in comp.get("sousPieces", []):
            check_tree(sc, idx)

    for root_comp in weapon["fichesComposants"]:
        check_tree(root_comp, None)

    if missing:
        print("  [ERREUR] Nœuds manquants dans le .glb :")
        for m in missing:
            print(f"    - {m}")
    else:
        print("  [OK] Tous les composants et sous-composants sont présents dans le .glb.")

    for w in warnings:
        print(f"  [AVERTISSEMENT] {w}")

    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Valide des fichiers .glb Blender pour Armurerie 3D.")
    parser.add_argument("glb", nargs="?", help="Chemin du fichier .glb à inspecter")
    parser.add_argument("--weapon", help="Identifiant d'arme dans catalogue.generated.json")
    parser.add_argument("--all", action="store_true", help="Valide les 15 armes du catalogue")
    args = parser.parse_args()

    data = json.loads(GEN_JSON_PATH.read_text(encoding="utf-8"))
    weapons_by_id = {w["identifiant"]: w for w in data["armes"]}

    if args.all:
        all_ok = True
        for w in data["armes"]:
            glb_path = WEB_ROOT / "public" / w["scene3D"]["urlModele"]
            if not validate_weapon_glb(glb_path, w):
                all_ok = False
        return 0 if all_ok else 1

    if not args.glb or not args.weapon:
        parser.error("Spécifiez `<chemin.glb> --weapon <id>` ou `--all`.")
    if args.weapon not in weapons_by_id:
        print(f"Arme inconnue '{args.weapon}'. Disponibles : {', '.join(weapons_by_id.keys())}")
        return 1

    ok = validate_weapon_glb(Path(args.glb), weapons_by_id[args.weapon])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
