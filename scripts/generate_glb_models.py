#!/usr/bin/env python3
"""
Générateur de modèles 3D glTF 2.0 binaires (.glb) multi-nœuds légers (< 500 Ko).
Lit `src/generated/catalogue.generated.json` et génère un fichier .glb par arme
avec une hiérarchie de nœuds glTF identique à l'arbre `fichesComposants` (niveaux 1, 2, 3),
permettant le raycasting par pièce, la surbrillance, la vue éclatée et l'isolation récursive.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

import numpy as np

WEB_ROOT = Path("/home/harold/eclipse-workspace/armurerie-web-3d")
GEN_JSON_PATH = WEB_ROOT / "src/generated/catalogue.generated.json"


# ==================== PRIMITIVES GÉOMÉTRIQUES 3D ====================


def _transform_mesh(
    verts: np.ndarray,
    norms: np.ndarray,
    translate: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotate_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> tuple[np.ndarray, np.ndarray]:
    v = verts.copy() * np.array(scale, dtype=np.float32)
    n = norms.copy()
    rx, ry, rz = rotate_xyz
    rot = np.eye(3, dtype=np.float32)
    if abs(rx) > 1e-6:
        c, s = math.cos(rx), math.sin(rx)
        rot = np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float32) @ rot
    if abs(ry) > 1e-6:
        c, s = math.cos(ry), math.sin(ry)
        rot = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32) @ rot
    if abs(rz) > 1e-6:
        c, s = math.cos(rz), math.sin(rz)
        rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float32) @ rot
    v = v @ rot.T + np.array(translate, dtype=np.float32)
    n = n @ rot.T
    lens = np.linalg.norm(n, axis=1, keepdims=True)
    lens[lens < 1e-8] = 1.0
    n = n / lens
    return v, n


def make_box(
    sx: float,
    sy: float,
    sz: float,
    pos: tuple[float, float, float] = (0, 0, 0),
    rot: tuple[float, float, float] = (0, 0, 0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    faces = [
        ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-hx, -hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
    ]
    verts, norms, idx = [], [], []
    for fi, (nrm, quad) in enumerate(faces):
        base = fi * 4
        verts.extend(quad)
        norms.extend([nrm] * 4)
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    v = np.array(verts, dtype=np.float32)
    n = np.array(norms, dtype=np.float32)
    i = np.array(idx, dtype=np.uint32)
    v, n = _transform_mesh(v, n, pos, rot)
    return v, n, i


def make_cylinder(
    radius_top: float,
    radius_bot: float,
    length: float,
    segments: int = 16,
    axis: str = "x",
    pos: tuple[float, float, float] = (0, 0, 0),
    rot: tuple[float, float, float] = (0, 0, 0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cylindre centré à l'origine, aligné sur l'axe y par défaut puis orienté selon `axis`."""
    half = length * 0.5
    verts, norms, idx = [], [], []
    # Anneau latéral
    for s in range(segments + 1):
        theta = 2.0 * math.pi * s / segments
        ct, st = math.cos(theta), math.sin(theta)
        verts.append((radius_bot * ct, -half, radius_bot * st))
        norms.append((ct, 0.0, st))
        verts.append((radius_top * ct, half, radius_top * st))
        norms.append((ct, 0.0, st))
    for s in range(segments):
        a = s * 2
        b = a + 1
        c = a + 2
        d = a + 3
        idx.extend([a, b, c, b, d, c])
    # Capuchons
    if radius_top > 1e-5:
        top_center = len(verts)
        verts.append((0.0, half, 0.0))
        norms.append((0.0, 1.0, 0.0))
        ring_start = len(verts)
        for s in range(segments + 1):
            theta = 2.0 * math.pi * s / segments
            verts.append((radius_top * math.cos(theta), half, radius_top * math.sin(theta)))
            norms.append((0.0, 1.0, 0.0))
        for s in range(segments):
            idx.extend([top_center, ring_start + s + 1, ring_start + s])
    if radius_bot > 1e-5:
        bot_center = len(verts)
        verts.append((0.0, -half, 0.0))
        norms.append((0.0, -1.0, 0.0))
        ring_start = len(verts)
        for s in range(segments + 1):
            theta = 2.0 * math.pi * s / segments
            verts.append((radius_bot * math.cos(theta), -half, radius_bot * math.sin(theta)))
            norms.append((0.0, -1.0, 0.0))
        for s in range(segments):
            idx.extend([bot_center, ring_start + s, ring_start + s + 1])

    v = np.array(verts, dtype=np.float32)
    n = np.array(norms, dtype=np.float32)
    i = np.array(idx, dtype=np.uint32)
    axis_rot = (0.0, 0.0, 0.0)
    if axis == "x":
        axis_rot = (0.0, 0.0, -math.pi * 0.5)
    elif axis == "z":
        axis_rot = (math.pi * 0.5, 0.0, 0.0)
    v, n = _transform_mesh(v, n, (0, 0, 0), axis_rot)
    v, n = _transform_mesh(v, n, pos, rot)
    return v, n, i


def make_helix_spring(
    coil_radius: float,
    wire_radius: float,
    length: float,
    turns: float = 8.0,
    steps: int = 72,
    tube_sides: int = 6,
    axis: str = "x",
    pos: tuple[float, float, float] = (0, 0, 0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ressort hélicoïdal 3D réaliste le long de Y puis réorienté."""
    verts, norms, idx = [], [], []
    half = length * 0.5
    for k in range(steps + 1):
        t = k / steps
        ang = 2.0 * math.pi * turns * t
        cx = coil_radius * math.cos(ang)
        cz = coil_radius * math.sin(ang)
        cy = -half + t * length
        tx, ty, tz = -coil_radius * math.sin(ang), length / (2.0 * math.pi * turns), coil_radius * math.cos(ang)
        tlen = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
        tx, ty, tz = tx / tlen, ty / tlen, tz / tlen
        nx, ny, nz = math.cos(ang), 0.0, math.sin(ang)
        bx = ty * nz - tz * ny
        by = tz * nx - tx * nz
        bz = tx * ny - ty * nx
        for s in range(tube_sides):
            phi = 2.0 * math.pi * s / tube_sides
            cp, sp = math.cos(phi), math.sin(phi)
            dnx = nx * cp + bx * sp
            dny = ny * cp + by * sp
            dnz = nz * cp + bz * sp
            verts.append((cx + wire_radius * dnx, cy + wire_radius * dny, cz + wire_radius * dnz))
            norms.append((dnx, dny, dnz))
    for k in range(steps):
        for s in range(tube_sides):
            s_next = (s + 1) % tube_sides
            a = k * tube_sides + s
            b = k * tube_sides + s_next
            c = (k + 1) * tube_sides + s
            d = (k + 1) * tube_sides + s_next
            idx.extend([a, c, b, b, c, d])
    v = np.array(verts, dtype=np.float32)
    n = np.array(norms, dtype=np.float32)
    i = np.array(idx, dtype=np.uint32)
    axis_rot = (0.0, 0.0, -math.pi * 0.5) if axis == "x" else ((math.pi * 0.5, 0.0, 0.0) if axis == "z" else (0.0, 0.0, 0.0))
    v, n = _transform_mesh(v, n, (0, 0, 0), axis_rot)
    v, n = _transform_mesh(v, n, pos)
    return v, n, i


def merge_parts(parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if not parts:
        return make_box(0.05, 0.05, 0.05)
    vs, ns, is_ = [], [], []
    offset = 0
    for v, n, i in parts:
        vs.append(v)
        ns.append(n)
        is_.append(i + offset)
        offset += len(v)
    return np.vstack(vs), np.vstack(ns), np.concatenate(is_)


# ==================== MATÉRIAUX PBR ====================


MATERIALS_PALETTE = {
    "steel_dark": ([0.14, 0.16, 0.19, 1.0], 0.85, 0.34),
    "steel_bright": ([0.62, 0.65, 0.70, 1.0], 0.92, 0.22),
    "steel_spring": ([0.40, 0.44, 0.52, 1.0], 0.88, 0.28),
    "aluminum": ([0.22, 0.25, 0.29, 1.0], 0.72, 0.38),
    "polymer_black": ([0.08, 0.09, 0.11, 1.0], 0.08, 0.78),
    "polymer_fde": ([0.62, 0.52, 0.36, 1.0], 0.08, 0.72),
    "polymer_olive": ([0.20, 0.28, 0.18, 1.0], 0.10, 0.72),
    "wood": ([0.38, 0.21, 0.10, 1.0], 0.04, 0.62),
    "brass": ([0.78, 0.60, 0.22, 1.0], 0.88, 0.26),
    "optic_glass": ([0.12, 0.52, 0.72, 1.0], 0.15, 0.08),
    "accent_cyan": ([0.20, 0.68, 0.88, 1.0], 0.55, 0.30),
}


def pick_material_key(materiau: str, weapon_id: str, node_name: str) -> str:
    m = (materiau or "").lower()
    if "verre" in m or "optique" in m or "lentille" in m:
        return "optic_glass"
    if "laiton" in m:
        return "brass"
    if "bois" in m or "noyer" in m or "bouleau" in m:
        return "wood"
    if "ressort" in m:
        return "steel_spring"
    if "fde" in m or "sable" in m:
        return "polymer_fde"
    if "olive" in m:
        return "polymer_olive"
    if "polymère" in m or "polycarbonate" in m or "caoutchouc" in m:
        if "scar" in weapon_id:
            return "polymer_fde"
        return "polymer_black"
    if "inox" in m or "chromé" in m or "chrome" in m:
        return "steel_bright"
    if "aluminium" in m or "ergal" in m or "magnésium" in m:
        if "scar" in weapon_id:
            return "polymer_fde"
        return "aluminum"
    if "acier" in m:
        if "percuteur" in node_name or "galet" in node_name or "extracteur" in node_name:
            return "steel_bright"
        return "steel_dark"
    return "steel_dark"


# ==================== GÉNÉRATEURS PAR FAMILLE D'ARME ====================


def geom_pistol(comp: dict[str, Any], weapon_id: str, out: dict[str, tuple[list, str]]) -> None:
    """Construit la géométrie multi-nœuds réaliste d'un pistolet (Carcasse, Culasse, Canon, Chargeur...)."""
    node = comp["nomNoeud3D"]
    mat = pick_material_key(comp["materiau"], weapon_id, node)
    is_beretta = "beretta" in weapon_id
    is_cz = "cz" in weapon_id

    if "carcasse" in node:
        parts = [
            make_box(0.86, 0.13, 0.14, (0.04, 0.08, 0.0)),  # dustcover / rail
            make_box(0.24, 0.44, 0.135, (-0.28, -0.18, 0.0), (0, 0, 0.24)),  # poignée
            make_box(0.22, 0.03, 0.06, (0.02, -0.06, 0.0)),  # pontet bas
            make_box(0.03, 0.12, 0.06, (0.12, 0.0, 0.0)),    # pontet avant
        ]
        # Rails Picatinny sous l'avant
        for k in range(3):
            parts.append(make_box(0.04, 0.025, 0.12, (0.28 + k * 0.07, 0.0, 0.0)))
        out[node] = (parts, mat)
    elif "detente" in node:
        out[node] = ([
            make_box(0.04, 0.10, 0.03, (0.03, -0.01, 0.0), (0, 0, 0.35)),
            make_box(0.18, 0.04, 0.04, (-0.06, 0.05, 0.0)),
        ], mat)
    elif "ressort_detente" in node:
        out[node] = ([make_helix_spring(0.016, 0.005, 0.12, 6, pos=(-0.12, 0.03, 0.0))], mat)
    elif "verrou_chargeur" in node:
        out[node] = ([make_box(0.05, 0.05, 0.16, (-0.16, -0.02, 0.0))], mat)
    elif "marteau" in node or "chien" in node:
        out[node] = ([
            make_cylinder(0.055, 0.055, 0.04, 14, "z", (-0.38, 0.17, 0.0)),
            make_box(0.08, 0.05, 0.035, (-0.42, 0.21, 0.0), (0, 0, -0.5)),
        ], mat)
    elif "ressort_chien" in node:
        out[node] = ([make_helix_spring(0.02, 0.006, 0.22, 8, axis="y", pos=(-0.33, -0.15, 0.0), )], mat)
    elif "plaquettes" in node:
        out[node] = ([
            make_box(0.18, 0.34, 0.025, (-0.28, -0.18, 0.075), (0, 0, 0.24)),
            make_box(0.18, 0.34, 0.025, (-0.28, -0.18, -0.075), (0, 0, 0.24)),
        ], mat)
    elif "culasse" in node:
        if is_beretta:
            # Glissière ouverte Beretta
            parts = [
                make_box(0.95, 0.09, 0.15, (0.04, 0.21, 0.0)),
                make_box(0.32, 0.13, 0.15, (-0.27, 0.25, 0.0)),
                make_box(0.14, 0.13, 0.15, (0.44, 0.25, 0.0)),
            ]
        else:
            # Deux flancs + dessus permettant de voir l'intérieur en transparence
            parts = [
                make_box(0.96 if not is_cz else 1.02, 0.15, 0.035, (0.04, 0.24, 0.062)),
                make_box(0.96 if not is_cz else 1.02, 0.15, 0.035, (0.04, 0.24, -0.062)),
                make_box(0.68, 0.035, 0.155, (-0.10, 0.305, 0.0)),
                make_box(0.18, 0.035, 0.155, (0.43, 0.305, 0.0)),
            ]
        # Stries de préhension arrière
        for k in range(5):
            parts.append(make_box(0.018, 0.11, 0.165, (-0.38 + k * 0.04, 0.24, 0.0)))
        out[node] = (parts, mat)
    elif "percuteur" in node:
        out[node] = ([
            make_cylinder(0.015, 0.015, 0.34, 12, "x", (-0.14, 0.24, 0.0)),
            make_box(0.06, 0.04, 0.03, (-0.28, 0.24, 0.0)),
        ], mat)
    elif "ressort_percuteur" in node:
        out[node] = ([make_helix_spring(0.022, 0.005, 0.22, 10, axis="x", pos=(-0.18, 0.24, 0.0))], mat)
    elif "extracteur" in node:
        out[node] = ([make_box(0.14, 0.035, 0.03, (0.05, 0.25, 0.08))], mat)
    elif "surete" in node:
        out[node] = ([
            make_box(0.08, 0.04, 0.18, (-0.34, 0.26, 0.0)),
            make_cylinder(0.025, 0.025, 0.18, 12, "z", (-0.34, 0.26, 0.0)),
        ], mat)
    elif "visee" in node:
        out[node] = ([
            make_box(0.05, 0.04, 0.11, (-0.38, 0.34, 0.0)),  # hausse
            make_box(0.04, 0.04, 0.025, (0.45, 0.34, 0.0)),  # guidon
        ], "accent_cyan")
    elif "canon" in node:
        out[node] = ([
            make_cylinder(0.038, 0.038, 0.72, 18, "x", (0.20, 0.23, 0.0)),
        ], mat)
    elif "chambre" in node or "bloc_verrou" in node:
        out[node] = ([make_box(0.18, 0.10, 0.09, (0.04, 0.23, 0.0))], mat)
    elif "tige_guide" in node or "ressort_recup" in node:
        out[node] = ([
            make_cylinder(0.015, 0.015, 0.42, 12, "x", (0.24, 0.16, 0.0)),
            make_helix_spring(0.024, 0.006, 0.36, 12, axis="x", pos=(0.24, 0.16, 0.0)),
        ], mat)
    elif "chargeur" in node and "ressort" not in node:
        out[node] = ([
            make_box(0.17, 0.44, 0.095, (-0.29, -0.22, 0.0), (0, 0, 0.24)),
            make_box(0.21, 0.04, 0.115, (-0.35, -0.43, 0.0), (0, 0, 0.24)),
        ], mat)
    elif "ressort_chargeur" in node:
        out[node] = ([
            make_helix_spring(0.035, 0.007, 0.32, 9, axis="y", pos=(-0.29, -0.24, 0.0)),
        ], mat)
    elif "planchette" in node:
        out[node] = ([make_box(0.13, 0.04, 0.075, (-0.25, -0.05, 0.0), (0, 0, 0.24))], "polymer_fde")
    else:
        out[node] = ([make_box(0.12, 0.08, 0.08, (0.0, 0.2, 0.0))], mat)

    for sc in comp.get("sousPieces", []):
        geom_pistol(sc, weapon_id, out)


def geom_long_gun(comp: dict[str, Any], weapon_id: str, family: str, out: dict[str, tuple[list, str]]) -> None:
    """Construit la géométrie multi-nœuds réaliste pour fusils d'assaut, précision, PM, pompe, mitrailleuses."""
    node = comp["nomNoeud3D"]
    mat = pick_material_key(comp["materiau"], weapon_id, node)
    is_bullpup = "p90" in weapon_id
    is_sniper = family == "sniper"
    is_lmg = family == "lmg"
    is_shotgun = family == "shotgun"
    is_ak_or_svd = "akm" in weapon_id or "svd" in weapon_id

    if is_bullpup:
        # Silhouette futuriste FN P90
        if "carcasse" in node:
            out[node] = ([
                make_box(1.15, 0.24, 0.15, (-0.05, 0.02, 0.0)),
                make_box(0.18, 0.30, 0.13, (0.20, -0.14, 0.0), (0, 0, 0.18)),
                make_box(0.20, 0.30, 0.14, (-0.48, -0.04, 0.0)),
            ], mat)
        elif "culasse" in node:
            out[node] = ([make_box(0.32, 0.11, 0.09, (-0.34, 0.06, 0.0))], mat)
        elif "percuteur" in node:
            out[node] = ([
                make_cylinder(0.015, 0.015, 0.22, 10, "x", (-0.32, 0.06, 0.0)),
                make_helix_spring(0.022, 0.005, 0.14, 7, axis="x", pos=(-0.35, 0.06, 0.0)),
            ], mat)
        elif "chargeur" in node:
            out[node] = ([make_box(0.68, 0.075, 0.14, (0.02, 0.18, 0.0))], mat)
        elif "rampe_rotative" in node:
            out[node] = ([make_cylinder(0.04, 0.04, 0.14, 14, "y", (0.30, 0.16, 0.0))], mat)
        elif "canon" in node:
            out[node] = ([
                make_cylinder(0.03, 0.03, 0.72, 16, "x", (0.34, 0.08, 0.0)),
                make_box(0.24, 0.09, 0.08, (0.28, 0.26, 0.0)),  # viseur réflexe
            ], mat)
        else:
            out[node] = ([make_box(0.2, 0.1, 0.1, (0.0, 0.0, 0.0))], mat)
        for sc in comp.get("sousPieces", []):
            geom_long_gun(sc, weapon_id, family, out)
        return

    # Armes longues classiques
    if "boitier" in node or "chassis" in node or "upper" in node:
        parts = [
            make_box(0.76, 0.18, 0.14, (-0.02, 0.06, 0.0)),
            make_box(0.14, 0.28, 0.11, (-0.22, -0.14, 0.0), (0, 0, 0.25)),  # poignée
        ]
        if is_sniper or is_lmg:
            parts.append(make_box(0.60, 0.14, 0.13, (0.52, 0.02, 0.0)))
        if "lower" not in node:
            # Rail picatinny supérieur
            for k in range(10):
                parts.append(make_box(0.04, 0.025, 0.09, (-0.30 + k * 0.065, 0.165, 0.0)))
        if "boitier" in node and ("svd" in weapon_id or "r870" in weapon_id):
            parts.append(make_box(0.55, 0.18, 0.11, (-0.64, -0.02, 0.0)))
        out[node] = (parts, mat)
    elif "lower" in node:
        out[node] = ([
            make_box(0.62, 0.12, 0.13, (-0.04, -0.05, 0.0)),
            make_box(0.14, 0.28, 0.11, (-0.22, -0.18, 0.0), (0, 0, 0.25)),
        ], mat)
    elif "capot" in node:
        out[node] = ([make_box(0.42, 0.05, 0.14, (-0.02, 0.18, 0.0))], mat)
    elif "cliquet" in node:
        out[node] = ([make_box(0.18, 0.025, 0.11, (0.02, 0.20, 0.0))], mat)
    elif "ensemble_mobile" in node or "piston_mobile" in node or "verrou" in node or "culasse" in node and "tete" not in node:
        out[node] = ([
            make_cylinder(0.038, 0.038, 0.42, 16, "x", (-0.06, 0.09, 0.0)),
            make_box(0.08, 0.03, 0.10, (-0.15, 0.10, 0.08)),  # levier d'armement
        ], mat)
    elif "tete" in node or "culasse" in node or "galets" in node:
        out[node] = ([
            make_cylinder(0.032, 0.032, 0.16, 12, "x", (0.14, 0.09, 0.0)),
            make_box(0.05, 0.06, 0.07, (0.18, 0.09, 0.0)),
        ], mat)
    elif "percuteur" in node:
        out[node] = ([
            make_cylinder(0.012, 0.012, 0.28, 10, "x", (-0.04, 0.09, 0.0)),
            make_helix_spring(0.018, 0.004, 0.16, 8, axis="x", pos=(-0.08, 0.09, 0.0)),
        ], mat)
    elif "extracteur" in node:
        out[node] = ([make_box(0.08, 0.02, 0.025, (0.18, 0.10, 0.04))], mat)
    elif "ressort_recup" in node or "tampon" in node or "ressorts_canon" in node:
        out[node] = ([
            make_cylinder(0.028, 0.028, 0.34, 12, "x", (-0.42, 0.06, 0.0)),
            make_helix_spring(0.032, 0.006, 0.32, 12, axis="x", pos=(-0.42, 0.06, 0.0)),
        ], mat)
    elif "detente" in node or "poignee" in node:
        out[node] = ([
            make_box(0.18, 0.09, 0.08, (-0.08, -0.06, 0.0)),
            make_box(0.03, 0.08, 0.025, (-0.12, -0.10, 0.0), (0, 0, 0.3)),
        ], mat)
    elif "canon" in node:
        barrel_len = 1.25 if is_sniper else (1.05 if is_lmg else 0.92)
        bx = 0.72 if is_sniper else 0.58
        parts = [make_cylinder(0.036, 0.036, barrel_len, 18, "x", (bx, 0.09, 0.0))]
        if is_shotgun:
            # Tube magasin inférieur
            parts.append(make_cylinder(0.030, 0.030, barrel_len * 0.85, 16, "x", (bx - 0.06, 0.01, 0.0)))
        elif is_ak_or_svd or is_lmg:
            # Tube d'emprunt de gaz
            parts.append(make_cylinder(0.022, 0.022, barrel_len * 0.52, 12, "x", (bx - 0.18, 0.15, 0.0)))
        out[node] = (parts, mat)
    elif "piston" in node:
        out[node] = ([make_cylinder(0.02, 0.02, 0.28, 12, "x", (0.48, 0.15, 0.0))], mat)
    elif "cache_flamme" in node or "frein_bouche" in node or "compensateur" in node:
        mx = 1.38 if is_sniper else 1.08
        if "m82" in weapon_id:
            parts = [make_box(0.22, 0.10, 0.16, (mx, 0.09, 0.0))]
        else:
            parts = [make_cylinder(0.048, 0.042, 0.16, 14, "x", (mx, 0.09, 0.0))]
        out[node] = (parts, mat)
    elif "gardemain" in node or "garnitures" in node or "pompe" in node or "mag" in node:
        parts = [make_box(0.56, 0.14, 0.14, (0.52, 0.06, 0.0))]
        if "garnitures" in node:
            parts.append(make_box(0.52, 0.18, 0.10, (-0.64, -0.02, 0.0), (0, 0, 0.12)))
        out[node] = (parts, mat)
    elif "ressort_mag" in node:
        out[node] = ([make_helix_spring(0.022, 0.005, 0.55, 16, axis="x", pos=(0.50, 0.01, 0.0))], mat)
    elif "crosse" in node:
        out[node] = ([
            make_box(0.56, 0.17, 0.10, (-0.66, 0.02, 0.0)),
            make_box(0.08, 0.26, 0.11, (-0.92, -0.02, 0.0)),
        ], mat)
    elif "bipied" in node:
        out[node] = ([
            make_cylinder(0.02, 0.02, 0.36, 10, "y", (0.85, -0.14, 0.14), (0.35, 0, 0)),
            make_cylinder(0.02, 0.02, 0.36, 10, "y", (0.85, -0.14, -0.14), (-0.35, 0, 0)),
        ], mat)
    elif "lunette" in node:
        out[node] = ([
            make_box(0.06, 0.08, 0.09, (-0.12, 0.20, 0.0)),
            make_box(0.06, 0.08, 0.09, (0.14, 0.20, 0.0)),
        ], mat)
    elif "tube_optique" in node:
        out[node] = ([
            make_cylinder(0.042, 0.042, 0.52, 16, "x", (0.02, 0.26, 0.0)),
            make_cylinder(0.062, 0.042, 0.16, 16, "x", (0.32, 0.26, 0.0)),
            make_cylinder(0.042, 0.052, 0.14, 16, "x", (-0.26, 0.26, 0.0)),
        ], mat)
    elif "tourelles" in node or "reticule" in node:
        out[node] = ([
            make_cylinder(0.032, 0.032, 0.06, 12, "y", (0.02, 0.32, 0.0)),
            make_cylinder(0.028, 0.028, 0.06, 12, "z", (0.02, 0.26, 0.05)),
        ], mat)
    elif "chargeur" in node and "ressort" not in node:
        if is_sniper:
            out[node] = ([make_box(0.18, 0.24, 0.09, (0.14, -0.14, 0.0))], mat)
        else:
            out[node] = ([
                make_box(0.16, 0.24, 0.09, (0.14, -0.14, 0.0), (0, 0, -0.12)),
                make_box(0.16, 0.22, 0.09, (0.18, -0.32, 0.0), (0, 0, -0.32)),
            ], mat)
    elif "boite" in node:
        out[node] = ([make_box(0.28, 0.32, 0.22, (0.10, -0.18, 0.04))], mat)
    elif "ressort_chargeur" in node:
        out[node] = ([make_helix_spring(0.028, 0.006, 0.34, 10, axis="y", pos=(0.16, -0.22, 0.0))], mat)
    else:
        out[node] = ([make_box(0.16, 0.10, 0.10, (0.0, 0.05, 0.0))], mat)

    for sc in comp.get("sousPieces", []):
        geom_long_gun(sc, weapon_id, family, out)


def detect_family(slug_cat: str) -> str:
    if "pistolet-mitrailleur" in slug_cat or "pistolets-mitrailleurs" in slug_cat:
        return "smg"
    if "pistolet" in slug_cat:
        return "pistol"
    if "precision" in slug_cat:
        return "sniper"
    if "pompe" in slug_cat:
        return "shotgun"
    if "mitrailleuse" in slug_cat:
        return "lmg"
    return "assault"


# ==================== ENCODEUR GLB (glTF 2.0 BINAIRE) ====================


def build_glb_for_weapon(arme: dict[str, Any]) -> bytes:
    family = detect_family(arme["slugCategorie"])
    geom_map: dict[str, tuple[list, str]] = {}
    for cp in arme["fichesComposants"]:
        if family == "pistol":
            geom_pistol(cp, arme["identifiant"], geom_map)
        else:
            geom_long_gun(cp, arme["identifiant"], family, geom_map)

    bin_chunks: list[bytes] = []
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    meshes: list[dict[str, Any]] = []
    materials: list[dict[str, Any]] = []
    mat_index_map: dict[str, int] = {}
    nodes: list[dict[str, Any]] = []

    def get_material_index(key: str) -> int:
        if key not in mat_index_map:
            base, metal, rough = MATERIALS_PALETTE.get(key, MATERIALS_PALETTE["steel_dark"])
            mat_index_map[key] = len(materials)
            materials.append({
                "name": key,
                "pbrMetallicRoughness": {
                    "baseColorFactor": base,
                    "metallicFactor": metal,
                    "roughnessFactor": rough,
                },
            })
        return mat_index_map[key]

    def append_bin(raw: bytes) -> tuple[int, int]:
        offset = sum(len(c) for c in bin_chunks)
        pad = (4 - (len(raw) % 4)) % 4
        bin_chunks.append(raw + b"\x00" * pad)
        return offset, len(raw)

    def add_mesh(name: str, parts: list, mat_key: str) -> int:
        v, n, idx = merge_parts(parts)
        v = np.ascontiguousarray(v, dtype=np.float32)
        n = np.ascontiguousarray(n, dtype=np.float32)
        idx = np.ascontiguousarray(idx, dtype=np.uint32)

        v_off, v_len = append_bin(v.tobytes())
        n_off, n_len = append_bin(n.tobytes())
        i_off, i_len = append_bin(idx.tobytes())

        bv_v = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": v_off, "byteLength": v_len, "target": 34962})
        bv_n = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": n_off, "byteLength": n_len, "target": 34962})
        bv_i = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": i_off, "byteLength": i_len, "target": 34963})

        vmin = [float(x) for x in v.min(axis=0)]
        vmax = [float(x) for x in v.max(axis=0)]

        acc_v = len(accessors)
        accessors.append({
            "bufferView": bv_v, "componentType": 5126, "count": len(v), "type": "VEC3",
            "min": vmin, "max": vmax,
        })
        acc_n = len(accessors)
        accessors.append({
            "bufferView": bv_n, "componentType": 5126, "count": len(n), "type": "VEC3",
        })
        acc_i = len(accessors)
        accessors.append({
            "bufferView": bv_i, "componentType": 5125, "count": len(idx), "type": "SCALAR",
        })

        mesh_idx = len(meshes)
        meshes.append({
            "name": name,
            "primitives": [{
                "attributes": {"POSITION": acc_v, "NORMAL": acc_n},
                "indices": acc_i,
                "material": get_material_index(mat_key),
            }],
        })
        return mesh_idx

    def add_comp_node(comp: dict[str, Any]) -> int:
        node_name = comp["nomNoeud3D"]
        parts, mat_key = geom_map.get(node_name, ([make_box(0.08, 0.08, 0.08)], "steel_dark"))
        mesh_idx = add_mesh(node_name, parts, mat_key)
        child_indices = [add_comp_node(sc) for sc in comp.get("sousPieces", [])]
        node_obj: dict[str, Any] = {
            "name": node_name,
            "mesh": mesh_idx,
            "extras": {
                "componentId": comp["identifiant"],
                "nom": comp["nom"],
                "niveauProfondeur": comp["niveauProfondeur"],
                "explode": [comp["eclatementX"], comp["eclatementY"], comp["eclatementZ"]],
            },
        }
        if child_indices:
            node_obj["children"] = child_indices
        idx = len(nodes)
        nodes.append(node_obj)
        return idx

    top_children = [add_comp_node(cp) for cp in arme["fichesComposants"]]
    root_idx = len(nodes)
    nodes.append({
        "name": f"weapon_{arme['identifiant']}",
        "children": top_children,
        "extras": {"weaponId": arme["identifiant"], "titre": arme["titre"]},
    })

    bin_data = b"".join(bin_chunks)
    gltf = {
        "asset": {"version": "2.0", "generator": "Armurerie3D ENSPD Multi-Node GLB Builder"},
        "scene": 0,
        "scenes": [{"name": arme["titre"], "nodes": [root_idx]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_data)}],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * json_pad

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_data)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    json_chunk = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    bin_chunk = struct.pack("<I4s", len(bin_data), b"BIN\x00") + bin_data
    return header + json_chunk + bin_chunk


def collect_expected_nodes(comps: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for cp in comps:
        names.append(cp["nomNoeud3D"])
        names.extend(collect_expected_nodes(cp.get("sousPieces", [])))
    return names


def main() -> None:
    data = json.loads(GEN_JSON_PATH.read_text(encoding="utf-8"))
    models_dir = WEB_ROOT / "public/models"
    models_dir.mkdir(parents=True, exist_ok=True)

    for arme in data["armes"]:
        out_path = WEB_ROOT / "public" / arme["scene3D"]["urlModele"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        glb_bytes = build_glb_for_weapon(arme)
        out_path.write_bytes(glb_bytes)

        # Validation immédiate de l'entête glTF et de tous les nœuds hiérarchiques
        magic, version, length = struct.unpack("<4sII", glb_bytes[:12])
        assert magic == b"glTF" and version == 2 and length == len(glb_bytes)
        assert len(glb_bytes) <= 5 * 1024 * 1024, f"{out_path} dépasse 5 Mo"

        jlen, jtype = struct.unpack("<I4s", glb_bytes[12:20])
        assert jtype == b"JSON"
        gltf_json = json.loads(glb_bytes[20 : 20 + jlen].decode("utf-8"))
        present = {n["name"] for n in gltf_json["nodes"]}
        expected = set(collect_expected_nodes(arme["fichesComposants"]))
        missing = expected - present
        assert not missing, f"Nœuds manquants dans {out_path}: {missing}"
        print(
            f"[OK] {out_path.name:20s} | {len(glb_bytes)/1024:6.1f} Ko | {len(gltf_json['nodes']):2d} nœuds"
        )


if __name__ == "__main__":
    main()
