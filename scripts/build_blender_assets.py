#!/usr/bin/env python3
"""
Générateur AAA réaliste d'assets Blender (.blend) et .glb compressés Draco pour Armurerie 3D.
Inspiré des vues d'inspection Gunsmith (Call of Duty / Escape from Tarkov) :
  - Maillages hard-surface multi-sections (`loft_rings`) pour poignées, crosses, garde-mains et glissières
  - Vraies découpes (pontets ajourés, crosses thumbhole ouvertes AWM/SVD/P90/PKM, fenêtres d'éjection)
  - Canons creux + cannelés (`fluted_barrel`), cache-flammes à fentes, freins de bouche à chicanes
  - Calibration PBR mate tactique + `EDGE_SPLIT` (aucun reflet miroir irréaliste)
  - Hiérarchie Outliner exacte (`nomNoeud3D` sur 2-3 niveaux) et piste NLA `Explode`
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bpy  # type: ignore
import bmesh  # type: ignore
from mathutils import Euler, Matrix, Vector  # type: ignore

WEB_ROOT = Path(__file__).resolve().parent.parent
GEN_JSON_PATH = WEB_ROOT / "src/generated/catalogue.generated.json"
BLEND_DIR = WEB_ROOT / "blender"


def gltf_to_blender_vec(x: float, y: float, z: float) -> Vector:
    return Vector((x, -z, y))


# ==================== MATÉRIAUX PBR TACTIQUES CALIBRÉS ====================

MATERIAL_DEFS: dict[str, dict[str, Any]] = {
    "steel_dark": {"color": (0.022, 0.025, 0.030, 1.0), "metallic": 0.72, "roughness": 0.44, "coat": 0.06},
    "steel_parkerized": {"color": (0.035, 0.039, 0.045, 1.0), "metallic": 0.68, "roughness": 0.52, "coat": 0.0},
    "steel_bright": {"color": (0.48, 0.51, 0.56, 1.0), "metallic": 0.92, "roughness": 0.24, "coat": 0.08},
    "steel_spring": {"color": (0.24, 0.27, 0.32, 1.0), "metallic": 0.88, "roughness": 0.28, "coat": 0.0},
    "bore_dark": {"color": (0.006, 0.006, 0.008, 1.0), "metallic": 0.30, "roughness": 0.90, "coat": 0.0},
    "aluminum": {"color": (0.030, 0.035, 0.042, 1.0), "metallic": 0.75, "roughness": 0.42, "coat": 0.06},
    "polymer_black": {"color": (0.014, 0.016, 0.020, 1.0), "metallic": 0.0, "roughness": 0.86, "coat": 0.0},
    "rubber_black": {"color": (0.010, 0.011, 0.013, 1.0), "metallic": 0.0, "roughness": 0.92, "coat": 0.0},
    "polymer_fde": {"color": (0.24, 0.17, 0.085, 1.0), "metallic": 0.02, "roughness": 0.78, "coat": 0.0},
    "polymer_olive": {"color": (0.045, 0.085, 0.032, 1.0), "metallic": 0.02, "roughness": 0.78, "coat": 0.0},
    "polymer_smoke": {"color": (0.05, 0.055, 0.065, 1.0), "metallic": 0.05, "roughness": 0.32, "coat": 0.25, "alpha": 0.58},
    "wood": {"color": (0.095, 0.028, 0.007, 1.0), "metallic": 0.0, "roughness": 0.48, "coat": 0.22},
    "bakelite": {"color": (0.18, 0.045, 0.012, 1.0), "metallic": 0.0, "roughness": 0.40, "coat": 0.18},
    "brass": {"color": (0.62, 0.42, 0.09, 1.0), "metallic": 0.92, "roughness": 0.24, "coat": 0.10},
    "copper": {"color": (0.58, 0.20, 0.08, 1.0), "metallic": 0.90, "roughness": 0.26, "coat": 0.05},
    "optic_glass": {"color": (0.03, 0.18, 0.38, 1.0), "metallic": 0.15, "roughness": 0.05, "coat": 0.65},
    "tritium_dot": {"color": (0.18, 0.92, 0.45, 1.0), "metallic": 0.0, "roughness": 0.30, "coat": 0.0, "emissive": (0.12, 0.85, 0.42, 1.0)},
}


def pick_material_key(materiau: str, weapon_id: str, node_name: str) -> str:
    m = (materiau or "").lower()
    if "tube_optique" in node_name or "lunette" in node_name:
        return "aluminum"
    if ("verre" in m and "fibre" not in m) or "optique" in m or "lentille" in m:
        return "optic_glass"
    if "laiton" in m:
        return "brass"
    if "bois" in m or "noyer" in m or "bouleau" in m:
        return "wood"
    if "ressort" in m:
        return "steel_spring"
    if "polycarbonate" in m:
        return "polymer_smoke"
    if "fde" in m or "sable" in m:
        return "polymer_fde"
    if "olive" in m:
        return "polymer_olive"
    if "caoutchouc" in m:
        return "rubber_black"
    if "polymère" in m:
        return "polymer_fde" if "scar" in weapon_id else "polymer_black"
    if "inox" in m or "chromé" in m or "chrome" in m:
        return "steel_bright"
    if "aluminium" in m or "ergal" in m or "magnésium" in m:
        return "polymer_fde" if "scar" in weapon_id else "aluminum"
    if "acier" in m:
        if any(k in node_name for k in ("percuteur", "galet", "extracteur")):
            return "steel_bright"
        if any(k in node_name for k in ("boitier", "capot", "chargeur")) and (
            "akm" in weapon_id or "pkm" in weapon_id or "minimi" in weapon_id
        ):
            return "steel_parkerized"
        return "steel_dark"
    return "steel_dark"


def get_or_create_material(key: str) -> Any:
    name = f"Mat_{key}"
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    spec = MATERIAL_DEFS.get(key, MATERIAL_DEFS["steel_dark"])
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)
        if "alpha" in spec and "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = spec["alpha"]
            if hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"
        if "emissive" in spec and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = spec["emissive"]
            bsdf.inputs["Emission Strength"].default_value = 0.85
    return mat


def rounded_rect_ring(
    cx: float,
    cy: float,
    cz: float,
    hx: float,
    hz: float,
    chamfer: float = 0.01,
    y_tilt: float = 0.0,
) -> list[tuple[float, float, float]]:
    """Anneau octogonal chanfreiné dans le plan XZ (horizontal) pour lissage de poignées/chargeurs."""
    c = min(chamfer, hx * 0.45, hz * 0.45)
    pts = [
        (hx - c, hz), (hx, hz - c),
        (hx, -hz + c), (hx - c, -hz),
        (-hx + c, -hz), (-hx, -hz + c),
        (-hx, hz - c), (-hx + c, hz),
    ]
    out: list[tuple[float, float, float]] = []
    for px, pz in pts:
        dy = px * math.tan(y_tilt) if abs(y_tilt) > 1e-5 else 0.0
        out.append((cx + px, cy + dy, cz + pz))
    return out


def oval_ring_xz(
    cx: float,
    cy: float,
    cz: float,
    rx: float,
    rz: float,
    n: int = 12,
    y_tilt: float = 0.0,
) -> list[tuple[float, float, float]]:
    """Anneau ovale ergonomique dans le plan XZ pour poignées/fûts."""
    out: list[tuple[float, float, float]] = []
    for i in range(n):
        th = 2.0 * math.pi * i / n
        px = rx * math.cos(th)
        pz = rz * math.sin(th)
        dy = px * math.tan(y_tilt) if abs(y_tilt) > 1e-5 else 0.0
        out.append((cx + px, cy + dy, cz + pz))
    return out


def x_section_ring(
    x: float,
    pts_yz: list[tuple[float, float]],
) -> list[tuple[float, float, float]]:
    """Anneau dans le plan YZ à une abscisse X donnée (pour glissières, crosses, garde-mains)."""
    return [(x, y, z) for y, z in pts_yz]


class PartBuilder:
    """Constructeur hard-surface avancé avec support multi-matériaux et lofting."""

    def __init__(self, base_mat_key: str) -> None:
        self.bm = bmesh.new()
        self.mat_keys: list[str] = [base_mat_key]

    def mat_idx(self, key: str | None) -> int:
        if not key:
            return 0
        if key not in self.mat_keys:
            self.mat_keys.append(key)
        return self.mat_keys.index(key)

    def _merge_sub(
        self,
        sub: Any,
        pos: tuple[float, float, float],
        rot: tuple[float, float, float],
        mat_key: str | None,
    ) -> None:
        rot_mat = Euler(rot, "XYZ").to_matrix().to_4x4()
        pos_vec = Vector(pos)
        for v in sub.verts:
            p = rot_mat @ v.co + pos_vec
            v.co = gltf_to_blender_vec(p.x, p.y, p.z)
        mi = self.mat_idx(mat_key)
        vmap: dict[Any, Any] = {sv: self.bm.verts.new(sv.co) for sv in sub.verts}
        for sf in sub.faces:
            nf = self.bm.faces.new(tuple(vmap[sv] for sv in sf.verts))
            nf.material_index = mi
        sub.free()

    def loft_rings(
        self,
        rings: list[list[tuple[float, float, float]]],
        closed_caps: bool = True,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        """Relie une séquence d'anneaux 3D (en repère glTF) en un solide propre."""
        if len(rings) < 2:
            return
        sub = bmesh.new()
        bm_rings = [[sub.verts.new(p) for p in ring] for ring in rings]
        n = len(bm_rings[0])
        for r in range(len(bm_rings) - 1):
            r0, r1 = bm_rings[r], bm_rings[r + 1]
            for i in range(n):
                j = (i + 1) % n
                sub.faces.new((r0[i], r0[j], r1[j], r1[i]))
        if closed_caps:
            sub.faces.new(tuple(reversed(bm_rings[0])))
            sub.faces.new(tuple(bm_rings[-1]))
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
        self._merge_sub(sub, pos, rot, mat)

    def box(
        self,
        sx: float,
        sy: float,
        sz: float,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.0025,
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        bmesh.ops.create_cube(sub, size=1.0)
        for v in sub.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
        if bevel > 0 and min(sx, sy, sz) > bevel * 3.5:
            bmesh.ops.bevel(
                sub, geom=list(sub.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True
            )
        self._merge_sub(sub, pos, rot, mat)

    def profile(
        self,
        pts_2d: list[tuple[float, float]],
        thickness: float,
        z_center: float = 0.0,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.0022,
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        half_z = thickness * 0.5
        front = [sub.verts.new((x, y, z_center + half_z)) for x, y in pts_2d]
        back = [sub.verts.new((x, y, z_center - half_z)) for x, y in pts_2d]
        sub.faces.new(tuple(front))
        sub.faces.new(tuple(reversed(back)))
        n = len(pts_2d)
        for i in range(n):
            j = (i + 1) % n
            sub.faces.new((front[i], back[i], back[j], front[j]))
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
        if bevel > 0 and thickness > bevel * 3.5:
            bmesh.ops.bevel(
                sub, geom=list(sub.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True
            )
        self._merge_sub(sub, pos, rot, mat)

    def cylinder(
        self,
        r_top: float,
        r_bot: float,
        length: float,
        segments: int = 24,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        bmesh.ops.create_cone(
            sub, cap_ends=True, cap_tris=False, segments=segments, radius1=r_bot, radius2=r_top, depth=length
        )
        m_ax = (
            Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix()
            if axis == "x"
            else (Euler((-math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix() if axis == "y" else Matrix.Identity(3))
        )
        for v in sub.verts:
            v.co = m_ax @ v.co
        self._merge_sub(sub, pos, rot, mat)

    def hollow_tube(
        self,
        r_outer: float,
        r_inner: float,
        length: float,
        segments: int = 24,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat_outer: str | None = None,
        mat_inner: str | None = "bore_dark",
    ) -> None:
        sub = bmesh.new()
        half = length * 0.5
        out_f, out_b, in_f, in_b = [], [], [], []
        for s in range(segments):
            th = 2.0 * math.pi * s / segments
            ct, st = math.cos(th), math.sin(th)
            out_f.append(sub.verts.new((r_outer * ct, r_outer * st, half)))
            out_b.append(sub.verts.new((r_outer * ct, r_outer * st, -half)))
            in_f.append(sub.verts.new((r_inner * ct, r_inner * st, half)))
            in_b.append(sub.verts.new((r_inner * ct, r_inner * st, -half)))

        mi_out = self.mat_idx(mat_outer)
        mi_in = self.mat_idx(mat_inner)
        for s in range(segments):
            sn = (s + 1) % segments
            sub.faces.new((out_b[s], out_f[s], out_f[sn], out_b[sn])).material_index = mi_out
            sub.faces.new((in_f[s], in_b[s], in_b[sn], in_f[sn])).material_index = mi_in
            sub.faces.new((out_f[s], in_f[s], in_f[sn], out_f[sn])).material_index = mi_out
            sub.faces.new((in_b[s], out_b[s], out_b[sn], in_b[sn])).material_index = mi_out
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)

        m_ax = (
            Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix()
            if axis == "x"
            else (Euler((-math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix() if axis == "y" else Matrix.Identity(3))
        )
        rot_mat = Euler(rot, "XYZ").to_matrix().to_4x4()
        pos_vec = Vector(pos)
        for v in sub.verts:
            p = rot_mat @ (m_ax @ v.co) + pos_vec
            v.co = gltf_to_blender_vec(p.x, p.y, p.z)
        vmap = {sv: self.bm.verts.new(sv.co) for sv in sub.verts}
        for sf in sub.faces:
            nf = self.bm.faces.new(tuple(vmap[sv] for sv in sf.verts))
            nf.material_index = sf.material_index
        sub.free()

    def fluted_barrel(
        self,
        r_outer: float,
        r_inner: float,
        length: float,
        flutes: int = 6,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        """Canon lourd cannelé réaliste (AWM, Barrett M82, PKM)."""
        self.hollow_tube(r_outer, r_inner, length, 24, "x", pos, mat_outer=mat)
        cx, cy, cz = pos
        flute_len = length * 0.62
        for k in range(flutes):
            ang = 2.0 * math.pi * k / flutes
            fy = cy + (r_outer * 0.92) * math.cos(ang)
            fz = cz + (r_outer * 0.92) * math.sin(ang)
            self.cylinder(r_outer * 0.14, r_outer * 0.14, flute_len, 8, "x", (cx + length * 0.05, fy, fz), mat="bore_dark")

    def slotted_flash_hider(
        self,
        r_outer: float,
        r_inner: float,
        length: float,
        prongs: int = 4,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        """Cache-flamme réaliste à branches ajourées."""
        cx, cy, cz = pos
        self.hollow_tube(r_outer, r_inner, length * 0.35, 18, "x", (cx - length * 0.32, cy, cz), mat_outer=mat)
        for k in range(prongs):
            ang = 2.0 * math.pi * k / prongs + math.pi / prongs
            py = cy + (r_outer * 0.78) * math.cos(ang)
            pz = cz + (r_outer * 0.78) * math.sin(ang)
            self.box(length * 0.68, r_outer * 0.36, r_outer * 0.36, (cx + length * 0.16, py, pz), (ang, 0, 0), bevel=0.001, mat=mat)

    def dual_baffle_brake(
        self,
        width: float,
        height: float,
        length: float,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        """Frein de bouche double chambre ajouré réaliste."""
        cx, cy, cz = pos
        self.hollow_tube(height * 0.38, height * 0.22, length, 18, "x", pos, mat_outer=mat)
        for dx in (-length * 0.36, 0.0, length * 0.36):
            self.box(length * 0.16, height, width, (cx + dx, cy, cz), bevel=0.002, mat=mat)
        self.box(length * 0.96, height * 0.18, width * 0.95, (cx, cy + height * 0.41, cz), bevel=0.001, mat=mat)
        self.box(length * 0.96, height * 0.18, width * 0.95, (cx, cy - height * 0.41, cz), bevel=0.001, mat=mat)

    def spring(
        self,
        coil_r: float,
        wire_r: float,
        length: float,
        turns: float = 8.0,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        steps = int(max(40, turns * 8))
        sides = 6
        half = length * 0.5
        rings = []
        for k in range(steps + 1):
            t = k / steps
            ang = 2.0 * math.pi * turns * t
            cx, cz, cy = coil_r * math.cos(ang), coil_r * math.sin(ang), -half + t * length
            tx, ty, tz = -coil_r * math.sin(ang), length / max(2.0 * math.pi * turns, 1e-4), coil_r * math.cos(ang)
            tlen = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
            tx, ty, tz = tx / tlen, ty / tlen, tz / tlen
            nx, ny, nz = math.cos(ang), 0.0, math.sin(ang)
            bx, by, bz = ty * nz - tz * ny, tz * nx - tx * nz, tx * ny - ty * nx
            ring = []
            for s in range(sides):
                phi = 2.0 * math.pi * s / sides
                cp, sp = math.cos(phi), math.sin(phi)
                ring.append(
                    sub.verts.new((
                        cx + wire_r * (nx * cp + bx * sp),
                        cy + wire_r * (ny * cp + by * sp),
                        cz + wire_r * (nz * cp + bz * sp),
                    ))
                )
            rings.append(ring)
        for k in range(steps):
            for s in range(sides):
                sn = (s + 1) % sides
                sub.faces.new((rings[k][s], rings[k + 1][s], rings[k + 1][sn], rings[k][sn]))
        sub.faces.new(tuple(reversed(rings[0])))
        sub.faces.new(tuple(rings[-1]))
        axis_rot = (0.0, 0.0, -math.pi * 0.5) if axis == "x" else ((math.pi * 0.5, 0.0, 0.0) if axis == "z" else (0.0, 0.0, 0.0))
        self._merge_sub(sub, pos, axis_rot, mat)

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.046,
        slots: int = 12,
        mat: str | None = None,
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        self.box(total_len, 0.010, width * 0.70, (cx, y - 0.003, z), bevel=0.001, mat=mat)
        step = total_len / max(1, slots)
        tooth_len = step * 0.52
        for k in range(slots):
            tx = x_start + (k + 0.5) * step
            self.box(tooth_len, 0.009, width, (tx, y + 0.005, z), bevel=0.001, mat=mat)

    def tactical_grip(
        self,
        top_pos: tuple[float, float, float],
        height: float = 0.24,
        angle: float = 0.34,
        rx: float = 0.056,
        rz: float = 0.036,
        mat: str | None = None,
    ) -> None:
        """Poignée pistolet ergonomique galbée multi-sections (jamais une simple brique)."""
        tx, ty, tz = top_pos
        rings = []
        for idx, (t, swell_x, swell_z) in enumerate([
            (0.0, 0.92, 0.90),
            (0.22, 0.88, 0.94),
            (0.55, 1.05, 1.06),
            (0.85, 0.98, 1.00),
            (1.0, 1.04, 1.05),
        ]):
            cy = ty - t * height
            cx = tx - math.tan(angle) * (t * height) - (0.008 if idx == 1 else 0.0)
            rings.append(oval_ring_xz(cx, cy, tz, rx * swell_x, rz * swell_z, 12, y_tilt=angle * 0.5))
        self.loft_rings(rings, closed_caps=True, mat=mat)


# ==================== SCULPTURE AAA DES PISTOLETS ====================


def sculpt_pistol(pb: PartBuilder, node_name: str, weapon_id: str) -> None:
    is_beretta = "beretta" in weapon_id
    is_cz = "cz" in weapon_id

    if "carcasse" in node_name:
        # Dustcover avant chanfreiné + rail tactique
        pb.loft_rings([
            x_section_ring(-0.42, [(0.145, -0.054), (0.145, 0.054), (0.095, 0.054), (0.082, 0.044), (0.082, -0.044), (0.095, -0.054)]),
            x_section_ring(0.16, [(0.145, -0.054), (0.145, 0.054), (0.095, 0.054), (0.082, 0.044), (0.082, -0.044), (0.095, -0.054)]),
            x_section_ring(0.45, [(0.145, -0.052), (0.145, 0.052), (0.098, 0.050), (0.086, 0.040), (0.086, -0.040), (0.098, -0.050)]),
            x_section_ring(0.47, [(0.140, -0.046), (0.140, 0.046), (0.102, 0.044), (0.092, 0.035), (0.092, -0.035), (0.102, -0.044)]),
        ])
        # Rail accessoire continu intégré sous le dustcover (plus de pattes flottantes)
        pb.box(0.17, 0.014, 0.100, (0.36, 0.080, 0.0), bevel=0.002)
        # Pontet fermé : montant avant + barre inférieure rejoignant l'avant de la poignée
        pb.box(0.018, 0.095, 0.044, (0.155, 0.042, 0.0), (0, 0, 0.14), bevel=0.002)
        pb.box(0.30, 0.016, 0.044, (0.01, -0.005, 0.0), bevel=0.002)
        # Poignée multi-sections arrondie avec empreinte de paume et beavertail
        pb.loft_rings([
            rounded_rect_ring(-0.27, 0.110, 0.0, 0.145, 0.055, 0.016),
            rounded_rect_ring(-0.23, 0.040, 0.0, 0.125, 0.054, 0.018),
            rounded_rect_ring(-0.26, -0.060, 0.0, 0.122, 0.056, 0.020),
            rounded_rect_ring(-0.29, -0.180, 0.0, 0.120, 0.055, 0.020),
            rounded_rect_ring(-0.33, -0.320, 0.0, 0.124, 0.054, 0.018),
            rounded_rect_ring(-0.34, -0.345, 0.0, 0.128, 0.056, 0.016),
        ])
        # Queue de castor + goupilles + arrêtoir de culasse discret
        pb.box(0.08, 0.026, 0.092, (-0.43, 0.126, 0.0), (0, 0, 0.10), bevel=0.004)
        pb.cylinder(0.010, 0.010, 0.114, 12, "z", (-0.12, 0.115, 0.0), mat="steel_dark")
        pb.cylinder(0.008, 0.008, 0.114, 12, "z", (0.04, 0.110, 0.0), mat="steel_dark")
        pb.box(0.085, 0.018, 0.014, (-0.11, 0.132, 0.058), bevel=0.002, mat="steel_dark")
    elif "detente" in node_name and "ressort" not in node_name:
        pb.profile([(0.020, 0.045), (0.044, 0.045), (0.016, -0.030), (-0.004, -0.030), (0.008, 0.012)], 0.020, pos=(0.01, 0.045, 0.0), bevel=0.002)
        pb.box(0.14, 0.018, 0.024, (-0.08, 0.095, 0.0), bevel=0.002)
    elif "ressort_detente" in node_name:
        pb.spring(0.010, 0.0030, 0.09, 6, "x", (-0.10, 0.108, 0.0))
    elif "verrou_chargeur" in node_name:
        pb.box(0.032, 0.030, 0.118, (-0.16, 0.01, 0.0), bevel=0.003)
    elif ("marteau" in node_name or "chien" in node_name) and "ressort" not in node_name:
        pb.hollow_tube(0.036, 0.016, 0.026, 16, "z", (-0.40, 0.175, 0.0))
        pb.box(0.06, 0.022, 0.024, (-0.435, 0.21, 0.0), (0, 0, -0.45), bevel=0.002)
    elif "ressort_chien" in node_name:
        pb.spring(0.014, 0.004, 0.20, 8, "y", (-0.34, -0.14, 0.0), (0, 0, 0.24))
    elif "plaquettes" in node_name:
        for sz in (0.056, -0.056):
            pb.loft_rings([
                oval_ring_xz(-0.26, -0.02, sz, 0.082, 0.012, 12),
                oval_ring_xz(-0.29, -0.15, sz, 0.088, 0.014, 12),
                oval_ring_xz(-0.32, -0.28, sz, 0.080, 0.012, 12),
            ], mat="rubber_black")
    elif "culasse" in node_name:
        if is_beretta:
            # Glissière ouverte Beretta 92FS avec dessus largement échancré
            pb.box(0.90, 0.055, 0.116, (0.02, 0.178, 0.0), bevel=0.004)
            pb.box(0.30, 0.115, 0.116, (-0.28, 0.210, 0.0), bevel=0.005)
            pb.box(0.14, 0.115, 0.116, (0.40, 0.210, 0.0), bevel=0.005)
        else:
            # Glissière trapézoïdale chanfreinée réaliste avec fenêtre d'éjection découpée
            slen = 0.94 if is_cz else 0.90
            sh = 0.095 if is_cz else 0.115
            # Flancs biseautés vers le haut
            flank_l = [(-slen * 0.5, 0.052), (-slen * 0.5, 0.044), (slen * 0.5, 0.044), (slen * 0.5, 0.052)]
            _ = flank_l
            pb.box(slen, sh, 0.020, (0.02, 0.205, 0.048), bevel=0.004)
            pb.box(slen, sh, 0.020, (0.02, 0.205, -0.048), bevel=0.004)
            # Dessus biseauté en 2 parties (avant et arrière autour de la fenêtre d'éjection)
            pb.loft_rings([
                x_section_ring(-0.43, [(0.240, -0.056), (0.240, 0.056), (0.268, 0.044), (0.268, -0.044)]),
                x_section_ring(0.08, [(0.240, -0.056), (0.240, 0.056), (0.268, 0.044), (0.268, -0.044)]),
            ])
            pb.loft_rings([
                x_section_ring(0.24, [(0.240, -0.056), (0.240, 0.056), (0.268, 0.044), (0.268, -0.044)]),
                x_section_ring(0.45, [(0.240, -0.056), (0.240, 0.056), (0.268, 0.044), (0.268, -0.044)]),
                x_section_ring(0.47, [(0.236, -0.050), (0.236, 0.050), (0.260, 0.038), (0.260, -0.038)]),
            ])
        for k in range(7):
            pb.box(0.010, 0.082, 0.120, (-0.38 + k * 0.026, 0.205, 0.0), bevel=0.001)
    elif "percuteur" in node_name and "ressort" not in node_name:
        pb.cylinder(0.010, 0.010, 0.28, 14, "x", (-0.15, 0.212, 0.0))
        pb.box(0.045, 0.028, 0.020, (-0.28, 0.212, 0.0), bevel=0.002)
    elif "ressort_percuteur" in node_name:
        pb.spring(0.015, 0.0038, 0.19, 10, "x", (-0.18, 0.212, 0.0))
    elif "extracteur" in node_name:
        pb.box(0.10, 0.020, 0.012, (0.06, 0.222, 0.056), bevel=0.002)
    elif "surete" in node_name:
        pb.cylinder(0.016, 0.016, 0.132, 14, "z", (-0.34, 0.225, 0.0))
        pb.box(0.068, 0.022, 0.142, (-0.34, 0.225, 0.0), (0, 0, -0.2), bevel=0.002)
    elif "visee" in node_name:
        pb.box(0.034, 0.024, 0.076, (-0.38, 0.278, 0.0), bevel=0.002, mat="steel_dark")
        pb.box(0.028, 0.024, 0.016, (0.42, 0.278, 0.0), bevel=0.002, mat="steel_dark")
        pb.cylinder(0.004, 0.004, 0.006, 8, "x", (-0.396, 0.280, 0.020), mat="tritium_dot")
        pb.cylinder(0.004, 0.004, 0.006, 8, "x", (-0.396, 0.280, -0.020), mat="tritium_dot")
        pb.cylinder(0.005, 0.005, 0.006, 8, "x", (0.405, 0.280, 0.0), mat="tritium_dot")
    elif "canon" in node_name:
        # Canon affleurant la face avant de la glissière (plus de dépassement irréaliste)
        pb.hollow_tube(0.028, 0.016, 0.62 if is_cz else 0.60, 24, "x", (0.18 if is_cz else 0.175, 0.210, 0.0))
    elif "chambre" in node_name or "bloc_verrou" in node_name:
        pb.box(0.15, 0.062, 0.068, (0.15, 0.220, 0.0), bevel=0.003)
    elif "tige_guide" in node_name or "ressort_recup" in node_name:
        pb.cylinder(0.010, 0.010, 0.36, 12, "x", (0.24, 0.158, 0.0))
        pb.spring(0.018, 0.0045, 0.32, 12, "x", (0.24, 0.158, 0.0))
    elif "chargeur" in node_name and "ressort" not in node_name:
        pb.loft_rings([
            rounded_rect_ring(-0.27, 0.04, 0.0, 0.072, 0.036, 0.008),
            rounded_rect_ring(-0.33, -0.34, 0.0, 0.072, 0.036, 0.008),
        ])
        pb.box(0.156, 0.024, 0.090, (-0.338, -0.352, 0.0), (0, 0, 0.15), bevel=0.003, mat="polymer_black")
    elif "ressort_chargeur" in node_name:
        pb.spring(0.022, 0.0045, 0.26, 9, "y", (-0.30, -0.15, 0.0))
    elif "planchette" in node_name:
        pb.box(0.098, 0.024, 0.056, (-0.27, 0.0, 0.0), (0, 0, 0.15), bevel=0.002)


# ==================== SCULPTURE AAA DES ARMES LONGUES ====================


def sculpt_long_gun(pb: PartBuilder, node_name: str, weapon_id: str, family: str) -> None:
    is_bullpup = "p90" in weapon_id
    is_sniper = family == "sniper"
    is_lmg = family == "lmg"
    is_shotgun = family == "shotgun"
    is_ak = "akm" in weapon_id
    is_svd = "svd" in weapon_id
    is_scar = "scar" in weapon_id
    is_mp5 = "mp5" in weapon_id

    if is_bullpup:
        if "carcasse" in node_name:
            # P90 profilé avec VRAI trou de pouce arrière et ouverture de poignée avant
            pb.box(0.98, 0.068, 0.115, (-0.02, 0.080, 0.0), bevel=0.008)  # poutre supérieure
            pb.box(0.42, 0.045, 0.110, (-0.34, -0.135, 0.0), bevel=0.006)  # bas crosse
            pb.box(0.11, 0.24, 0.114, (-0.50, -0.02, 0.0), bevel=0.006)  # plaque couche arrière
            pb.box(0.11, 0.20, 0.112, (-0.12, -0.02, 0.0), (0, 0, 0.22), bevel=0.006)  # montant central
            pb.tactical_grip((0.20, 0.04, 0.0), height=0.26, angle=0.18, rx=0.052, rz=0.038)
            pb.box(0.24, 0.042, 0.098, (0.31, -0.145, 0.0), (0, 0, 0.14), bevel=0.005)  # pont inférieur vers garde-main avant
            pb.box(0.09, 0.21, 0.105, (0.43, -0.04, 0.0), (0, 0, -0.12), bevel=0.006)  # nez avant jointif
        elif "culasse" in node_name:
            pb.box(0.26, 0.075, 0.068, (-0.30, 0.05, 0.0), bevel=0.003)
        elif "percuteur" in node_name:
            pb.cylinder(0.011, 0.011, 0.20, 12, "x", (-0.28, 0.05, 0.0))
            pb.spring(0.016, 0.004, 0.13, 7, "x", (-0.32, 0.05, 0.0))
        elif "chargeur" in node_name:
            pb.box(0.64, 0.048, 0.108, (-0.02, 0.142, 0.0), bevel=0.005)
            # Cartouches 5.7mm visibles à travers le polycarbonate fumé
            for k in range(12):
                pb.cylinder(0.008, 0.008, 0.068, 8, "z", (-0.26 + k * 0.042, 0.142, 0.0), mat="brass")
        elif "rampe_rotative" in node_name:
            pb.cylinder(0.036, 0.036, 0.095, 16, "y", (0.26, 0.132, 0.0))
        elif "canon" in node_name:
            pb.hollow_tube(0.022, 0.013, 0.64, 20, "x", (0.34, 0.070, 0.0))
            pb.slotted_flash_hider(0.028, 0.015, 0.075, 4, (0.68, 0.070, 0.0))
            # Pont optique profilé ancré directement dans le boîtier + viseur réflexe
            pb.box(0.048, 0.115, 0.068, (0.20, 0.175, 0.0), (0, 0, -0.18), bevel=0.004)
            pb.box(0.048, 0.115, 0.068, (0.40, 0.175, 0.0), (0, 0, 0.18), bevel=0.004)
            pb.box(0.24, 0.032, 0.068, (0.30, 0.228, 0.0), bevel=0.003)
            pb.box(0.08, 0.042, 0.042, (0.31, 0.265, 0.0), bevel=0.002)
            pb.box(0.008, 0.032, 0.034, (0.34, 0.265, 0.0), bevel=0.001, mat="optic_glass")
        return

    # --- BOÎTIERS & CHÂSSIS ---
    if "boitier" in node_name or "chassis" in node_name or "upper" in node_name:
        if "awm" in weapon_id:
            # AWM : châssis poutre vert olive avec VRAI trou de pouce ouvert + appui-joue
            pb.box(0.66, 0.10, 0.098, (0.18, 0.025, 0.0), bevel=0.006)
            pb.box(0.22, 0.105, 0.094, (-0.24, 0.025, 0.0), bevel=0.005)
            pb.tactical_grip((-0.26, 0.01, 0.0), height=0.20, angle=0.32, rx=0.048, rz=0.036, mat="polymer_olive")
            # Crosse thumbhole continue (poutre haute + poutre basse reliée grip -> plaque de couche)
            pb.box(0.58, 0.062, 0.080, (-0.64, 0.052, 0.0), bevel=0.005)
            pb.box(0.60, 0.048, 0.074, (-0.63, -0.125, 0.0), (0, 0, 0.16), bevel=0.005)
            pb.box(0.070, 0.245, 0.084, (-0.93, -0.025, 0.0), bevel=0.005, mat="rubber_black")
            pb.box(0.24, 0.036, 0.086, (-0.68, 0.115, 0.0), bevel=0.006)  # appui-joue
            pb.cylinder(0.010, 0.010, 0.05, 10, "y", (-0.60, 0.09, 0.0), mat="steel_dark")
            pb.cylinder(0.010, 0.010, 0.05, 10, "y", (-0.76, 0.09, 0.0), mat="steel_dark")
            pb.picatinny_rail(-0.22, 0.24, 0.118, slots=10, mat="steel_dark")
        elif is_svd:
            # SVD : crosse bois squelette ouverte + boîtier fin
            pb.box(0.54, 0.105, 0.086, (-0.02, 0.045, 0.0), bevel=0.004, mat="steel_dark")
            pb.tactical_grip((-0.23, 0.02, 0.0), height=0.20, angle=0.35, rx=0.044, rz=0.033)
            # Crosse thumbhole continue : poutres reliées au boîtier/poignée et à la plaque de couche
            pb.box(0.58, 0.046, 0.066, (-0.565, 0.055, 0.0), bevel=0.005)
            pb.box(0.60, 0.040, 0.064, (-0.57, -0.122, 0.0), (0, 0, 0.10), bevel=0.005)
            pb.box(0.06, 0.25, 0.074, (-0.86, -0.03, 0.0), bevel=0.004, mat="rubber_black")
            pb.box(0.20, 0.030, 0.076, (-0.62, 0.090, 0.0), bevel=0.006, mat="rubber_black")  # appui-joue cuir
        elif is_scar:
            # SCAR-L Upper monolithique FDE chanfreiné
            pb.loft_rings([
                x_section_ring(-0.28, [(0.045, -0.052), (0.045, 0.052), (0.165, 0.044), (0.165, -0.044)]),
                x_section_ring(0.54, [(0.045, -0.052), (0.045, 0.052), (0.165, 0.044), (0.165, -0.044)]),
            ])
            pb.picatinny_rail(-0.26, 0.52, 0.172, slots=17)
            for k in range(5):
                pb.box(0.030, 0.022, 0.108, (0.30 + k * 0.045, 0.105, 0.0), bevel=0.001, mat="steel_dark")
            pb.box(0.055, 0.018, 0.06, (0.06, 0.125, 0.055), bevel=0.002, mat="steel_dark")  # levier armement
            pb.box(0.036, 0.034, 0.040, (0.50, 0.196, 0.0), bevel=0.002, mat="polymer_black")  # guidon rabattable sur rail
            pb.box(0.040, 0.034, 0.044, (-0.20, 0.196, 0.0), bevel=0.002, mat="polymer_black")  # hausse rabattable sur rail
        elif is_mp5:
            # MP5 boîtier tubulaire + cocking tube + guidon tunnel + dioptre
            pb.cylinder(0.050, 0.050, 0.58, 22, "x", (-0.02, 0.095, 0.0))
            pb.cylinder(0.028, 0.028, 0.40, 18, "x", (0.24, 0.162, 0.0))
            pb.box(0.065, 0.020, 0.075, (0.35, 0.172, 0.058), (0, 0.35, 0), bevel=0.002)
            pb.cylinder(0.024, 0.024, 0.032, 14, "y", (-0.21, 0.162, 0.0))  # tambour dioptre
            pb.box(0.095, 0.075, 0.062, (0.14, 0.035, 0.0), bevel=0.003)  # puits de chargeur
            pb.hollow_tube(0.022, 0.016, 0.045, 16, "x", (0.42, 0.200, 0.0))  # tunnel de guidon sur le tube d'armement
            pb.box(0.006, 0.022, 0.004, (0.42, 0.190, 0.0), bevel=0.0)  # guidon
        elif is_shotgun:
            # Boîtier pompe à sommet arrondi + pontet fin
            pb.loft_rings([
                x_section_ring(-0.25, [(-0.02, -0.054), (-0.02, 0.054), (0.095, 0.052), (0.112, 0.032), (0.112, -0.032), (0.095, -0.052)]),
                x_section_ring(0.22, [(-0.02, -0.054), (-0.02, 0.054), (0.095, 0.052), (0.112, 0.032), (0.112, -0.032), (0.095, -0.052)]),
            ])
            pb.box(0.018, 0.07, 0.038, (-0.04, -0.05, 0.0), bevel=0.002)
            pb.box(0.14, 0.015, 0.038, (-0.11, -0.08, 0.0), bevel=0.002)
            pb.box(0.016, 0.065, 0.038, (-0.175, -0.05, 0.0), bevel=0.002)  # montant arrière : pontet fermé
            if "bm4" in node_name:
                pb.picatinny_rail(-0.20, 0.18, 0.116, slots=9)
        elif is_lmg:
            pb.box(0.74, 0.165, 0.132, (0.0, 0.04, 0.0), bevel=0.005)
            pb.tactical_grip((-0.20, -0.02, 0.0), height=0.22, angle=0.30, rx=0.050, rz=0.038, mat="polymer_black")
            # Bande articulée de cartouches montant de la boîte vers la fenêtre d'alimentation latérale
            for k in range(5):
                yk = 0.036 - k * 0.018
                zk = 0.075 + 0.014 * math.sin(k / 4.0 * math.pi * 0.5)
                pb.cylinder(0.0085, 0.0085, 0.070, 10, "x", (0.05, yk, zk), mat="brass")
                pb.cylinder(0.0045, 0.0085, 0.016, 10, "x", (0.093, yk, zk), mat="copper")  # ogive
            pb.box(0.026, 0.090, 0.010, (0.05, 0.0, 0.080), bevel=0.0, mat="steel_dark")  # maillons
            pb.box(0.06, 0.05, 0.012, (0.05, 0.055, 0.068), bevel=0.002)  # couvercle de fenêtre d'alimentation
        elif is_ak:
            # Boîtier AKM tôle emboutie + sélecteur latéral + poignée bakélite arrondie
            pb.box(0.60, 0.11, 0.098, (-0.02, 0.055, 0.0), bevel=0.004)
            pb.loft_rings([
                x_section_ring(-0.30, [(0.105, -0.048), (0.105, 0.048), (0.142, 0.032), (0.142, -0.032)]),
                x_section_ring(0.24, [(0.105, -0.048), (0.105, 0.048), (0.142, 0.032), (0.142, -0.032)]),
            ])  # capot bombé
            pb.box(0.24, 0.018, 0.010, (-0.06, 0.075, 0.053), (0, 0, -0.08), bevel=0.001, mat="steel_dark")  # sélecteur
            pb.tactical_grip((-0.21, 0.01, 0.0), height=0.22, angle=0.36, rx=0.046, rz=0.034, mat="bakelite")
            pb.box(0.15, 0.06, 0.088, (0.14, -0.01, 0.0), bevel=0.003)
        elif "m82" in weapon_id:
            pb.box(0.76, 0.14, 0.125, (0.08, 0.06, 0.0), bevel=0.004)
            pb.picatinny_rail(-0.28, 0.42, 0.138, slots=18)
            pb.tactical_grip((-0.22, 0.0, 0.0), height=0.22, angle=0.30, rx=0.048, rz=0.036, mat="polymer_black")
            pb.box(0.18, 0.08, 0.105, (0.18, -0.04, 0.0), bevel=0.003)
            # Crosse arrière M82 + plaque de couche caoutchouc épaisse
            pb.box(0.42, 0.14, 0.11, (-0.48, 0.04, 0.0), bevel=0.005)
            pb.box(0.06, 0.22, 0.115, (-0.70, 0.01, 0.0), bevel=0.005, mat="rubber_black")
        else:
            # HK416 A5 : Upper AR à dôme arrondi + déflecteur douilles + levier T arrière + mire rabattable
            pb.loft_rings([
                x_section_ring(-0.30, [(0.045, -0.052), (0.045, 0.052), (0.130, 0.048), (0.148, 0.032), (0.148, -0.032), (0.130, -0.048)]),
                x_section_ring(0.26, [(0.045, -0.052), (0.045, 0.052), (0.130, 0.048), (0.148, 0.032), (0.148, -0.032), (0.130, -0.048)]),
            ])
            pb.picatinny_rail(-0.28, 0.25, 0.155, slots=13)
            pb.box(0.032, 0.028, 0.022, (-0.04, 0.095, 0.056), (0, 0.35, 0), bevel=0.002)  # déflecteur douilles profilé
            pb.box(0.095, 0.032, 0.006, (0.04, 0.092, 0.050), bevel=0.001, mat="steel_dark")  # volet cache-poussière
            pb.box(0.035, 0.022, 0.088, (-0.31, 0.125, 0.0), bevel=0.002)  # levier T arrière
            pb.box(0.05, 0.035, 0.055, (-0.23, 0.175, 0.0), bevel=0.002, mat="polymer_black")  # hausse rabattable
            # Lower + magwell biseauté + poignée ergonomique + pontet ajouré
            pb.box(0.52, 0.068, 0.102, (-0.04, 0.012, 0.0), bevel=0.004)
            pb.box(0.16, 0.095, 0.096, (0.14, -0.032, 0.0), bevel=0.003)
            pb.box(0.015, 0.075, 0.036, (0.05, -0.035, 0.0), bevel=0.001)
            pb.box(0.14, 0.014, 0.036, (-0.02, -0.072, 0.0), bevel=0.001)
            pb.tactical_grip((-0.21, -0.01, 0.0), height=0.22, angle=0.34, rx=0.048, rz=0.036, mat="polymer_black")
    elif "lower" in node_name:
        pb.box(0.54, 0.072, 0.102, (-0.04, 0.012, 0.0), bevel=0.004)
        pb.box(0.16, 0.095, 0.096, (0.14, -0.032, 0.0), bevel=0.003)
        pb.tactical_grip((-0.21, -0.01, 0.0), height=0.22, angle=0.34, rx=0.048, rz=0.036, mat="polymer_black")
    elif "capot" in node_name:
        pb.box(0.46, 0.042, 0.126, (0.0, 0.142, 0.0), bevel=0.004)
        pb.picatinny_rail(-0.19, 0.19, 0.168, slots=10)
    elif "cliquet" in node_name:
        pb.box(0.16, 0.020, 0.092, (0.02, 0.166, 0.0), bevel=0.002)
    elif "ensemble_mobile" in node_name or "piston_mobile" in node_name or node_name.endswith("_verrou") or (is_shotgun and "culasse" in node_name):
        pb.cylinder(0.028, 0.028, 0.34, 18, "x", (-0.04, 0.095, 0.0))
        if is_sniper:
            # Levier de culasse recourbé à boule tactique
            pb.cylinder(0.012, 0.012, 0.08, 12, "z", (-0.13, 0.095, 0.065), (0, -0.35, 0))
            pb.cylinder(0.022, 0.022, 0.032, 14, "z", (-0.15, 0.095, 0.105))
        elif is_ak or is_svd or is_lmg:
            pb.box(0.045, 0.016, 0.065, (0.06, 0.095, 0.068), (0, 0.25, 0), bevel=0.002)
    elif "tete" in node_name or "culasse" in node_name or "galets" in node_name:
        if "corps" in node_name:
            # Corps de culasse AWM : cylindre interne + 3 tenons de verrouillage avant
            pb.cylinder(0.022, 0.022, 0.20, 16, "x", (0.02, 0.095, 0.0))
            for k in range(3):
                ang = 2.0 * math.pi * k / 3.0
                pb.box(0.026, 0.012, 0.012, (0.11, 0.095 + 0.024 * math.cos(ang), 0.024 * math.sin(ang)), bevel=0.0)
            return
        pb.cylinder(0.024, 0.024, 0.13, 16, "x", (0.14, 0.095, 0.0))
        pb.box(0.036, 0.044, 0.052, (0.18, 0.095, 0.0), bevel=0.002)
    elif "percuteur" in node_name:
        pb.cylinder(0.009, 0.009, 0.24, 12, "x", (-0.04, 0.095, 0.0))
        pb.spring(0.014, 0.0035, 0.14, 8, "x", (-0.08, 0.095, 0.0))
    elif "extracteur" in node_name:
        pb.box(0.070, 0.016, 0.020, (0.17, 0.102, 0.032), bevel=0.001)
    elif "ressort_recup" in node_name or "tampon" in node_name or "ressorts_canon" in node_name:
        rx = -0.08 if (is_ak or is_svd) else -0.42
        ry = 0.095 if (is_ak or is_svd) else 0.075
        pb.cylinder(0.016, 0.016, 0.24, 12, "x", (rx, ry, 0.0))
        pb.spring(0.020, 0.004, 0.22, 12, "x", (rx, ry, 0.0))
    elif "detente" in node_name or "poignee" in node_name:
        if is_mp5:
            # Boîte de détente + poignée MP5 fixées sous le boîtier tubulaire, pontet fermé
            pb.box(0.32, 0.062, 0.074, (-0.07, 0.022, 0.0), bevel=0.004)
            pb.tactical_grip((-0.17, 0.0, 0.0), height=0.20, angle=0.30, rx=0.044, rz=0.034)
            pb.box(0.17, 0.012, 0.030, (-0.065, -0.068, 0.0), bevel=0.002)
            pb.box(0.014, 0.074, 0.030, (0.015, -0.036, 0.0), bevel=0.002)
            pb.box(0.040, 0.012, 0.010, (-0.14, 0.030, 0.040), (0, 0, 0.5), bevel=0.0, mat="steel_dark")  # sélecteur
            trigger_x, recv_bottom = -0.07, -0.009
        else:
            # Mécanisme de détente seul (la poignée appartient au boîtier : plus de double poignée)
            if "awm" in weapon_id:
                gx, recv_bottom, guard = -0.26, -0.026, True
            elif is_svd:
                gx, recv_bottom, guard = -0.23, -0.0075, True
            else:
                gx, recv_bottom, guard = -0.21, -0.022, False
            trigger_x = gx + 0.10
            pb.box(0.11, 0.032, 0.040, (gx + 0.11, recv_bottom + 0.018, 0.0), bevel=0.002, mat="steel_dark")
            if guard:
                pb.box(0.18, 0.012, 0.030, (gx + 0.085, recv_bottom - 0.070, 0.0), bevel=0.002)
                pb.box(0.014, 0.076, 0.030, (gx + 0.168, recv_bottom - 0.034, 0.0), bevel=0.002)
        # Queue de détente galbée
        pb.profile(
            [(0.0, 0.0), (0.012, 0.0), (0.009, -0.026), (0.0, -0.048), (-0.010, -0.046), (-0.003, -0.024)],
            0.012, pos=(trigger_x, recv_bottom + 0.004, 0.0), bevel=0.0, mat="steel_dark",
        )
    elif "canon" in node_name:
        barrel_len = 1.22 if is_sniper else (0.98 if is_lmg else (0.48 if is_mp5 else 0.86))
        bx = 0.78 if is_sniper else (0.64 if is_lmg else (0.36 if is_mp5 else 0.56))
        r_out = 0.030 if is_sniper else 0.023
        if "awm" in weapon_id or "m82" in weapon_id or "pkm" in weapon_id:
            pb.fluted_barrel(r_out, r_out * 0.50, barrel_len, 6, (bx, 0.095, 0.0))
        else:
            pb.hollow_tube(r_out, r_out * 0.52, barrel_len, 24, "x", (bx, 0.095, 0.0))
        if is_shotgun:
            pb.hollow_tube(0.022, 0.014, barrel_len * 0.86, 20, "x", (bx - 0.05, 0.032, 0.0))
            pb.box(0.028, 0.088, 0.050, (bx + barrel_len * 0.32, 0.062, 0.0), bevel=0.002)
            pb.cylinder(0.007, 0.007, 0.012, 8, "y", (bx + barrel_len * 0.47, 0.125, 0.0), mat="brass")
        elif is_ak or is_svd or is_lmg:
            # Tube de gaz posé sur le canon (sous le canon pour les mitrailleuses) + bloc d'emprunt relié
            gas_len = barrel_len * 0.50
            gx = bx - 0.14
            gas_y = 0.095 - (r_out + 0.012) if is_lmg else 0.095 + (r_out + 0.012)
            pb.cylinder(0.015, 0.015, gas_len, 14, "x", (gx, gas_y, 0.0))
            pb.box(0.048, abs(gas_y - 0.095) + 0.034, 0.040, (gx + gas_len * 0.5, (gas_y + 0.095) * 0.5, 0.0), bevel=0.002)
            if not is_lmg:
                pb.cylinder(0.006, 0.006, barrel_len * 0.45, 8, "x", (bx + 0.12, 0.095 - r_out - 0.005, 0.0))  # tige nettoyage
            pb.box(0.036, 0.072, 0.028, (bx + barrel_len * 0.38, 0.128, 0.0), bevel=0.002)  # porte-guidon
            if is_lmg:
                pb.box(0.035, 0.115, 0.028, (bx - 0.10, 0.145, 0.0), (0, 0, 0.22), bevel=0.002)  # support poignée transport relié au canon
                pb.box(0.05, 0.03, 0.03, (bx - 0.12, 0.195, 0.0), bevel=0.002)  # poignée transport
                pb.cylinder(0.010, 0.010, 0.16, 10, "x", (bx - 0.18, 0.195, 0.0))
        elif is_sniper:
            pb.cylinder(0.030, 0.030, 0.045, 18, "x", (bx + 0.02, 0.095, 0.0), mat="steel_dark")  # collier renforcé de chambre
        elif is_mp5:
            pb.cylinder(0.028, 0.028, 0.036, 16, "x", (bx + barrel_len * 0.45, 0.095, 0.0))
        else:
            pb.box(0.050, 0.060, 0.042, (bx + 0.02, 0.108, 0.0), bevel=0.002)  # bloc gaz
            if not is_scar:
                pb.box(0.038, 0.035, 0.036, (0.69, 0.152, 0.0), bevel=0.002, mat="polymer_black")  # guidon rabattable ancré sur le rail
    elif "piston" in node_name:
        if is_shotgun:
            # Pistons ARGO entre canon et tube magasin
            pb.cylinder(0.011, 0.011, 0.16, 12, "x", (0.22, 0.063, 0.0))
        else:
            r_pis = 0.030 if is_sniper else 0.023
            pb.cylinder(0.013, 0.013, 0.26, 14, "x", (0.48, 0.095 + r_pis + 0.012, 0.0))
    elif "cache_flamme" in node_name or "frein_bouche" in node_name or "compensateur" in node_name:
        mx = 1.44 if is_sniper else 1.04
        if "m82" in weapon_id:
            arrow = [(-0.075, 0.058), (0.115, 0.038), (0.115, -0.038), (-0.075, -0.058), (-0.025, 0.0)]
            pb.profile(arrow, 0.14, pos=(mx, 0.095, 0.0), rot=(math.pi * 0.5, 0.0, 0.0), bevel=0.003)
        elif "awm" in weapon_id:
            pb.dual_baffle_brake(0.076, 0.060, 0.15, (mx, 0.095, 0.0))
        else:
            pb.slotted_flash_hider(0.028, 0.016, 0.12, 4, (mx, 0.095, 0.0))
    elif "ressort_mag" in node_name:
        pb.spring(0.012, 0.0030, 0.48, 16, "x", (0.50, 0.032, 0.0))
    elif any(k in node_name for k in ("gardemain", "garnitures", "pompe")) or node_name.endswith("_mag"):
        if is_mp5:
            # Garde-main tropical MP5 galbé multi-sections
            pb.loft_rings([
                oval_ring_xz(0.24, 0.080, 0.0, 0.042, 0.052, 12),
                oval_ring_xz(0.38, 0.072, 0.0, 0.048, 0.058, 12),
                oval_ring_xz(0.56, 0.088, 0.0, 0.038, 0.045, 12),
            ], closed_caps=True)
        elif is_ak or is_svd:
            # Fût bois galbé + bagues acier + tube gaz supérieur
            pb.loft_rings([
                x_section_ring(0.26, [(0.04, -0.042), (0.04, 0.042), (0.115, 0.046), (0.115, -0.046)]),
                x_section_ring(0.46, [(0.03, -0.048), (0.03, 0.048), (0.120, 0.046), (0.120, -0.046)]),
                x_section_ring(0.68, [(0.045, -0.038), (0.045, 0.038), (0.112, 0.038), (0.112, -0.038)]),
            ])
            pb.box(0.022, 0.082, 0.088, (0.68, 0.082, 0.0), bevel=0.002, mat="steel_dark")
            if "garnitures" in node_name:
                # Crosse bois inclinée AKM + plaque de couche acier
                pb.profile([(-0.30, 0.065), (-0.82, -0.01), (-0.82, -0.20), (-0.30, -0.02)], 0.068, bevel=0.006)
                pb.box(0.016, 0.19, 0.072, (-0.828, -0.105, 0.0), bevel=0.002, mat="steel_dark")
        elif is_shotgun and "pompe" in node_name:
            pb.cylinder(0.038, 0.038, 0.30, 18, "x", (0.42, 0.032, 0.0))
            for k in range(6):
                pb.cylinder(0.042, 0.042, 0.012, 18, "x", (0.31 + k * 0.042, 0.032, 0.0))
        elif is_shotgun:
            # Benelli M4 : fût polymère envelopant tube magasin et base du canon + évents
            fore = [(0.005, -0.040), (0.005, 0.040), (0.085, 0.046), (0.102, 0.030), (0.102, -0.030), (0.085, -0.046)]
            fore_tip = [(0.012, -0.034), (0.012, 0.034), (0.082, 0.040), (0.096, 0.026), (0.096, -0.026), (0.082, -0.040)]
            pb.loft_rings([x_section_ring(0.21, fore), x_section_ring(0.54, fore), x_section_ring(0.58, fore_tip)])
            for k in range(4):
                pb.box(0.040, 0.020, 0.094, (0.29 + k * 0.065, 0.060, 0.0), bevel=0.0, mat="bore_dark")
            pb.picatinny_rail(0.30, 0.46, 0.002, slots=5, mat="steel_dark")
        else:
            # Garde-main quad-rail octogonal ventilé (HK416 / M4)
            pb.loft_rings([
                x_section_ring(0.26, [(0.035, -0.048), (0.035, 0.048), (0.135, 0.048), (0.135, -0.048)]),
                x_section_ring(0.72, [(0.035, -0.048), (0.035, 0.048), (0.135, 0.048), (0.135, -0.048)]),
            ])
            pb.picatinny_rail(0.26, 0.72, 0.145, slots=11)
            pb.picatinny_rail(0.26, 0.72, 0.025, slots=11)
            for k in range(5):
                pb.box(0.042, 0.026, 0.102, (0.32 + k * 0.078, 0.088, 0.0), bevel=0.001, mat="bore_dark")
    elif "crosse" in node_name:
        if is_mp5:
            pb.cylinder(0.010, 0.010, 0.46, 12, "x", (-0.50, 0.095, 0.050), mat="steel_dark")
            pb.cylinder(0.010, 0.010, 0.46, 12, "x", (-0.50, 0.095, -0.050), mat="steel_dark")
            pb.box(0.045, 0.19, 0.082, (-0.74, 0.03, 0.0), bevel=0.004, mat="rubber_black")
        elif is_scar:
            # Crosse UGG boot SCAR + appui-joue + plaque caoutchouc
            pb.profile([(-0.28, 0.125), (-0.82, 0.105), (-0.86, -0.13), (-0.66, -0.13), (-0.54, -0.01), (-0.28, 0.025)], 0.078, bevel=0.005)
            pb.box(0.22, 0.038, 0.084, (-0.54, 0.138, 0.0), bevel=0.004)
            pb.box(0.025, 0.22, 0.082, (-0.85, -0.01, 0.0), bevel=0.004, mat="rubber_black")
        elif is_lmg:
            if "pkm" in weapon_id:
                # Vraie crosse bois squelette PKM
                pb.box(0.46, 0.044, 0.068, (-0.54, 0.04, 0.0), bevel=0.005)
                pb.box(0.42, 0.038, 0.064, (-0.52, -0.12, 0.0), (0, 0, 0.22), bevel=0.005)
                pb.box(0.055, 0.20, 0.074, (-0.78, -0.03, 0.0), bevel=0.004, mat="steel_dark")
            else:
                pb.cylinder(0.018, 0.018, 0.44, 14, "x", (-0.56, 0.04, 0.0))
                pb.box(0.065, 0.22, 0.088, (-0.79, -0.02, 0.0), bevel=0.005, mat="rubber_black")
        elif is_shotgun and "870" in weapon_id:
            pb.profile([(-0.24, 0.05), (-0.80, -0.03), (-0.80, -0.22), (-0.42, -0.10), (-0.24, -0.015)], 0.076, bevel=0.007)
            pb.box(0.025, 0.18, 0.078, (-0.81, -0.125, 0.0), bevel=0.004, mat="rubber_black")
        elif is_shotgun:
            # Benelli M4 : poignée pistolet + tube télescopique + crosse réglable avec appui-joue
            pb.tactical_grip((-0.18, 0.0, 0.0), height=0.20, angle=0.30, rx=0.046, rz=0.035, mat="polymer_black")
            pb.cylinder(0.026, 0.026, 0.42, 16, "x", (-0.45, 0.075, 0.0), mat="aluminum")
            pb.profile([(-0.46, 0.105), (-0.84, 0.105), (-0.84, -0.12), (-0.70, -0.12), (-0.50, 0.03), (-0.46, 0.04)], 0.074, bevel=0.005)
            pb.box(0.20, 0.030, 0.070, (-0.66, 0.122, 0.0), bevel=0.004)
            pb.box(0.024, 0.23, 0.078, (-0.85, -0.008, 0.0), bevel=0.004, mat="rubber_black")
        else:
            # Crosse HK Slim Line + tube tampon + castle nut + plaque caoutchouc
            pb.cylinder(0.028, 0.028, 0.40, 16, "x", (-0.50, 0.080, 0.0), mat="aluminum")
            pb.cylinder(0.035, 0.035, 0.032, 12, "x", (-0.32, 0.080, 0.0), mat="steel_dark")
            pb.profile([(-0.44, 0.112), (-0.82, 0.112), (-0.82, -0.115), (-0.66, -0.115), (-0.44, 0.025)], 0.076, bevel=0.005)
            pb.box(0.024, 0.22, 0.080, (-0.83, 0.0, 0.0), bevel=0.004, mat="rubber_black")
    elif "bipied" in node_name:
        # Bipied téléscopique : collier serré sur le canon + pivot + 2 jambes écartées + patins
        r_b = 0.030 if is_sniper else 0.023
        px, cy = 0.86, 0.095
        pb.hollow_tube(r_b + 0.010, r_b - 0.002, 0.055, 18, "x", (px, cy, 0.0), mat_inner="steel_dark")
        hy = cy - r_b - 0.024
        pb.box(0.075, 0.042, 0.072, (px, hy + 0.006, 0.0), bevel=0.003)
        pb.cylinder(0.008, 0.008, 0.09, 10, "z", (px, hy, 0.0), mat="steel_bright")
        ang = 0.30
        for side in (1.0, -1.0):
            hz = 0.028 * side
            rot = (-ang * side, 0.0, 0.0)

            def along(d: float, hz: float = hz, side: float = side) -> tuple[float, float, float]:
                return (px, hy - d * math.cos(ang), hz + side * d * math.sin(ang))

            pb.cylinder(0.013, 0.013, 0.18, 12, "y", along(0.09), rot)
            pb.cylinder(0.016, 0.016, 0.02, 12, "y", along(0.17), rot, mat="steel_bright")
            pb.cylinder(0.0095, 0.0095, 0.18, 12, "y", along(0.25), rot, mat="steel_bright")
            pb.cylinder(0.018, 0.018, 0.03, 12, "y", along(0.345), rot, mat="rubber_black")
    elif "lunette" in node_name:
        # Embases de colliers descendant jusqu'au rail (ou au boîtier SVD) : plus de lunette flottante
        rail_top = 0.0975 if is_svd else (0.1475 if "m82" in weapon_id else 0.1275)
        base_h = 0.188 - rail_top
        base_c = (0.186 + rail_top - 0.002) * 0.5
        for rx_ in (-0.11, 0.14):
            pb.hollow_tube(0.038, 0.028, 0.042, 18, "x", (rx_, 0.215, 0.0))
            pb.box(0.042, base_h, 0.062, (rx_, base_c, 0.0), bevel=0.002)
            pb.box(0.052, 0.010, 0.070, (rx_, rail_top + 0.004, 0.0), bevel=0.001, mat="steel_dark")
        if is_svd:
            pb.cylinder(0.028, 0.028, 0.34, 18, "x", (0.02, 0.212, 0.0))
            pb.cylinder(0.036, 0.028, 0.085, 18, "x", (0.22, 0.212, 0.0))
            pb.cylinder(0.032, 0.032, 0.01, 18, "x", (0.26, 0.212, 0.0), mat="optic_glass")
            pb.cylinder(0.034, 0.028, 0.06, 18, "x", (-0.17, 0.212, 0.0))
        elif "m82" in weapon_id:
            # Lunette M82 (sans nœud tube séparé) : tube + objectif + oculaire
            pb.cylinder(0.028, 0.028, 0.44, 24, "x", (0.02, 0.215, 0.0))
            pb.cylinder(0.050, 0.028, 0.14, 24, "x", (0.30, 0.215, 0.0))
            pb.hollow_tube(0.050, 0.043, 0.08, 24, "x", (0.40, 0.215, 0.0))
            pb.cylinder(0.041, 0.041, 0.01, 24, "x", (0.37, 0.215, 0.0), mat="optic_glass")
            pb.cylinder(0.028, 0.038, 0.12, 24, "x", (-0.24, 0.215, 0.0))
            pb.cylinder(0.034, 0.034, 0.01, 24, "x", (-0.30, 0.215, 0.0), mat="optic_glass")
    elif "tube_optique" in node_name:
        pb.cylinder(0.028, 0.028, 0.44, 24, "x", (0.02, 0.215, 0.0))
        pb.cylinder(0.050, 0.028, 0.14, 24, "x", (0.30, 0.215, 0.0))
        pb.hollow_tube(0.050, 0.043, 0.08, 24, "x", (0.40, 0.215, 0.0))
        pb.cylinder(0.041, 0.041, 0.01, 24, "x", (0.37, 0.215, 0.0), mat="optic_glass")
        pb.cylinder(0.028, 0.038, 0.12, 24, "x", (-0.24, 0.215, 0.0))
        pb.cylinder(0.034, 0.034, 0.01, 24, "x", (-0.30, 0.215, 0.0), mat="optic_glass")
    elif "tourelles" in node_name or "reticule" in node_name:
        pb.cylinder(0.024, 0.024, 0.048, 16, "y", (0.02, 0.262, 0.0))
        pb.cylinder(0.022, 0.022, 0.048, 16, "z", (0.02, 0.215, 0.045))
        pb.cylinder(0.022, 0.022, 0.048, 16, "z", (0.02, 0.215, -0.045))
    elif "chargeur" in node_name and "ressort" not in node_name:
        if is_sniper:
            pb.box(0.15, 0.18, 0.068, (0.14, -0.09, 0.0), bevel=0.003)
        elif is_ak:
            pb.loft_rings([
                rounded_rect_ring(0.13, 0.01, 0.0, 0.064, 0.032, 0.008),
                rounded_rect_ring(0.16, -0.14, 0.0, 0.064, 0.032, 0.008, y_tilt=-0.18),
                rounded_rect_ring(0.24, -0.32, 0.0, 0.064, 0.032, 0.008, y_tilt=-0.40),
            ])
            # Nervures de renfort embouties caractéristiques du chargeur AK
            for sz in (0.033, -0.033):
                pb.box(0.012, 0.25, 0.004, (0.19, -0.16, sz), (0, 0, 0.30), bevel=0.0)
        elif is_mp5:
            # Chargeur courbe 9 mm étroit du MP5 (inséré dans le puits)
            pb.loft_rings([
                rounded_rect_ring(0.14, 0.01, 0.0, 0.040, 0.022, 0.006),
                rounded_rect_ring(0.155, -0.13, 0.0, 0.040, 0.022, 0.006, y_tilt=-0.22),
                rounded_rect_ring(0.21, -0.26, 0.0, 0.040, 0.022, 0.006, y_tilt=-0.42),
            ])
        else:
            pb.loft_rings([
                rounded_rect_ring(0.14, 0.0, 0.0, 0.062, 0.031, 0.007),
                rounded_rect_ring(0.16, -0.15, 0.0, 0.062, 0.031, 0.007, y_tilt=-0.10),
                rounded_rect_ring(0.20, -0.30, 0.0, 0.062, 0.031, 0.007, y_tilt=-0.22),
            ])
    elif "boite" in node_name:
        pb.box(0.22, 0.24, 0.16, (0.08, -0.15, 0.02), bevel=0.008)
    elif "ressort_chargeur" in node_name:
        pb.spring(0.013, 0.0040, 0.24, 10, "y", (0.17, -0.145, 0.0))
    else:
        pb.box(0.12, 0.07, 0.07, (0.0, 0.05, 0.0))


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


def generate_weapon_blend_and_glb(arme: dict[str, Any]) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)

    weapon_id = arme["identifiant"]
    family = detect_family(arme["slugCategorie"])

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new(f"Armurerie3D_{weapon_id}")
    scene.collection.children.link(col)

    light_data = bpy.data.lights.new(name="StudioKey", type="AREA")
    light_data.energy = 140.0
    light_data.size = 2.0
    light_obj = bpy.data.objects.new(name="StudioKey", object_data=light_data)
    light_obj.location = (2.2, -2.5, 2.4)
    light_obj.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(light_obj)

    root_empty = bpy.data.objects.new(f"weapon_{weapon_id}", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.05
    root_empty["weaponId"] = weapon_id
    root_empty["titre"] = arme["titre"]
    col.objects.link(root_empty)

    def create_comp_object(comp: dict[str, Any], parent_obj: Any, is_top_level: bool) -> None:
        node_name = comp["nomNoeud3D"]
        base_mat = pick_material_key(comp["materiau"], weapon_id, node_name)
        pb = PartBuilder(base_mat)

        if family == "pistol":
            sculpt_pistol(pb, node_name, weapon_id)
        else:
            sculpt_long_gun(pb, node_name, weapon_id, family)

        bmesh.ops.recalc_face_normals(pb.bm, faces=pb.bm.faces)

        mesh_data = bpy.data.meshes.new(name=f"Mesh_{node_name}")
        pb.bm.to_mesh(mesh_data)
        pb.bm.free()

        for poly in mesh_data.polygons:
            poly.use_smooth = True

        for mk in pb.mat_keys:
            mesh_data.materials.append(get_or_create_material(mk))

        obj = bpy.data.objects.new(name=node_name, object_data=mesh_data)
        obj.parent = parent_obj
        obj.location = (0.0, 0.0, 0.0)
        obj["componentId"] = comp["identifiant"]
        obj["nom"] = comp["nom"]
        obj["materiau"] = comp["materiau"]
        obj["poidsGrammes"] = comp["poidsGrammes"]
        obj["explode"] = [comp["eclatementX"], comp["eclatementY"], comp["eclatementZ"]]
        col.objects.link(obj)

        es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)

        if is_top_level:
            ex = float(comp.get("eclatementX", 0.0))
            ey = float(comp.get("eclatementY", 0.0))
            ez = float(comp.get("eclatementZ", 0.0))
            if abs(ex) + abs(ey) + abs(ez) > 1e-4:
                obj.location = (0.0, 0.0, 0.0)
                obj.keyframe_insert(data_path="location", frame=1)
                obj.location = gltf_to_blender_vec(ex, ey, ez)
                obj.keyframe_insert(data_path="location", frame=40)
                if obj.animation_data and obj.animation_data.action:
                    act = obj.animation_data.action
                    track = obj.animation_data.nla_tracks.new()
                    track.name = "Explode"
                    strip = track.strips.new("Explode", int(act.frame_range[0]), act)
                    strip.name = "Explode"
                    obj.animation_data.action = None
                scene.frame_set(1)
                obj.location = (0.0, 0.0, 0.0)

        for sc in comp.get("sousPieces", []):
            create_comp_object(sc, obj, False)

    for top_comp in arme["fichesComposants"]:
        create_comp_object(top_comp, root_empty, True)

    scene.frame_set(1)

    BLEND_DIR.mkdir(parents=True, exist_ok=True)
    blend_path = BLEND_DIR / f"{weapon_id}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    glb_path = WEB_ROOT / "public" / arme["scene3D"]["urlModele"]
    glb_path.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_lights=False,
        export_materials="EXPORT",
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_merge_animation="NLA_TRACK",
        export_nla_strips_merged_animation_name="Explode",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=10,
    )
    size_kb = glb_path.stat().st_size / 1024.0
    print(f"[BLENDER AAA] {weapon_id:15s} -> {blend_path.name} + {glb_path.name} ({size_kb:5.1f} Ko)")


def main() -> None:
    data = json.loads(GEN_JSON_PATH.read_text(encoding="utf-8"))
    target_id: str | None = None
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1 :]
        if "--weapon" in argv:
            idx = argv.index("--weapon")
            if idx + 1 < len(argv):
                target_id = argv[idx + 1]

    armes = data["armes"]
    if target_id:
        armes = [a for a in armes if a["identifiant"] == target_id]
        if not armes:
            raise ValueError(f"Arme '{target_id}' introuvable.")

    for arme in armes:
        generate_weapon_blend_and_glb(arme)


if __name__ == "__main__":
    main()
