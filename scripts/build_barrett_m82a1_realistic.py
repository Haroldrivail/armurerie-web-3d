#!/usr/bin/env python3
"""
Modélisation haute fidélité du Barrett M82A1 (12,7×99 mm OTAN / .50 BMG) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier supérieur et inférieur deux demi-coques en acier embouti/soudé à ligne droite intégrale (crosse inline),
  sabot amortisseur Sorbothane épais, découpe arrière porte-main/sac, poignée pistolet M16A2 quadrillée PBR,
  puits de chargeur massif .50 BMG, 2 grosses goupilles de démontage, rail Picatinny 27 MOA pleine longueur,
  poignée de transport Barrett inclinée et 12 ouïes d'aération latérales usinées en MANIFOLD
- Bipied lourd type mitrailleuse amovible sous le fût avant à jambes tubulaires télescopiques et griffes crantées
- Ensemble mobile massif (transporteur carré + levier d'armement latéral droit + double ressort récupérateur)
  et tête de culasse rotative surdimensionnée à 3 tenons
- Canon lourd mobile 737 mm (profil conique continu) à 8 VRAIES CANNELURES longitudinales MANIFOLD
- Frein de bouche flèche en V double chambre emblématique du M82A1 à 2 grandes chicanes inclinées MANIFOLD
- Paire de ressorts d'amortissement du canon mobile sur tiges-guides parallèles
- Lunette tactique 10×42 renforcée sur colliers Barrett Zero-Gap 6 vis + lentilles saphir ED + tourelles BDC 1800 m
- Chargeur acier embouti 10 coups double pile .50 BMG nervuré + 2 grosses cartouches .50 BMG laiton/cuivre au sommet

Préserve à 100 % les 10 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
GEN_JSON_PATH = ROOT / "src" / "generated" / "catalogue.generated.json"
BLEND_PATH = ROOT / "blender" / "barrett-m82a1.blend"
GLB_PATH = ROOT / "public" / "models" / "barrett_m82a1.glb"


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit un point glTF (X avant, Y haut, Z droite) en Blender (X avant, -Z, Y haut)."""
    return Vector((x, -z, y))


# ==================== TEXTURES PBR PROCÉDURALES PACKÉES ====================


def _make_image(name: str, rgba: np.ndarray, colorspace: str = "Non-Color") -> Any:
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True, float_buffer=False)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    img.pack()
    return img


def generate_pbr_textures() -> dict[str, Any]:
    """Génère les textures PBR : quadrillage poignée M16A2 + acier parkérisé micro-grenu Barrett."""
    size = 256
    u = np.linspace(0.0, 1.0, size, endpoint=False)
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    # 1) Micro-stippling isotrope propre pour poignée M16A2 polymère (zéro couture UV tangente)
    rng_g = np.random.default_rng(1982)
    h_grip = rng_g.normal(0.0, 0.32, (size, size))
    gx = (np.roll(h_grip, -1, axis=1) - np.roll(h_grip, 1, axis=1)) * 0.75
    gy = (np.roll(h_grip, -1, axis=0) - np.roll(h_grip, 1, axis=0)) * 0.75
    gz = np.ones_like(gx)
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + gz * gz)
    grip_norm = np.stack([0.5 - gx * inv * 0.5, 0.5 - gy * inv * 0.5, 0.5 + gz * inv * 0.5, np.ones_like(gx)], axis=-1)
    r_grip = np.clip(0.82 + h_grip * 0.08, 0.70, 0.92)
    grip_rough = np.stack([r_grip, r_grip, r_grip, np.ones_like(r_grip)], axis=-1)

    # 2) Acier parkérisé mat micro-grenu Barrett (phosphate gris-anthracite + brossage léger)
    rng = np.random.default_rng(1989)
    grain = rng.normal(0.0, 0.28, (size, size))
    brush = np.sin(2.0 * np.pi * vv * 44.0) * 0.06 + np.sin(2.0 * np.pi * vv * 95.0) * 0.04
    h_met = grain + brush
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.50
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.50
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)
    r_met = np.clip(0.42 + grain * 0.08, 0.30, 0.55)
    met_rough = np.stack([r_met, r_met, r_met, np.ones_like(r_met)], axis=-1)

    return {
        "grip_normal": _make_image("M82_Grip_Normal", grip_norm, "Non-Color"),
        "grip_rough": _make_image("M82_Grip_Rough", grip_rough, "Non-Color"),
        "metal_normal": _make_image("M82_Metal_Normal", met_norm, "Non-Color"),
        "metal_rough": _make_image("M82_Metal_Rough", met_rough, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Acier parkérisé gris-anthracite militaire authentique Barrett M82A1 (lisible & contrasté)
        "steel_parkerized": {
            "color": (0.072, 0.078, 0.088, 1.0),
            "metallic": 0.84,
            "roughness": 0.44,
            "coat": 0.06,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.18,
            "rough_tex": textures["metal_rough"],
        },
        # Acier usiné sombre contrasté (rail 27 MOA, frein de bouche flèche, goupilles, bipied)
        "steel_dark": {
            "color": (0.040, 0.044, 0.052, 1.0),
            "metallic": 0.86,
            "roughness": 0.38,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Canon lourd chrome-molybdène gris canon satiné
        "steel_barrel": {
            "color": (0.055, 0.060, 0.070, 1.0),
            "metallic": 0.88,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        "steel_flute": {
            "color": (0.011, 0.013, 0.016, 1.0),
            "metallic": 0.82,
            "roughness": 0.48,
            "coat": 0.04,
        },
        # Acier allié poli / cémenté (tête de culasse 3 tenons, tiges-guides, détente)
        "steel_bright": {
            "color": (0.58, 0.62, 0.68, 1.0),
            "metallic": 0.96,
            "roughness": 0.20,
            "coat": 0.12,
        },
        "steel_spring": {
            "color": (0.36, 0.40, 0.46, 1.0),
            "metallic": 0.90,
            "roughness": 0.28,
            "coat": 0.04,
        },
        # Lunette Leupold Mark 4 / Barrett 10x42 aluminium anodisé noir satiné
        "scope_body": {
            "color": (0.013, 0.015, 0.019, 1.0),
            "metallic": 0.74,
            "roughness": 0.34,
            "coat": 0.16,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        "optic_glass": {
            "color": (0.03, 0.24, 0.42, 1.0),
            "metallic": 0.42,
            "roughness": 0.03,
            "coat": 1.0,
        },
        # Polymère noir mat M16A2 (poignée pistolet & poignée de transport) sans artefact de normale
        "polymer_grip": {
            "color": (0.026, 0.028, 0.032, 1.0),
            "metallic": 0.0,
            "roughness": 0.82,
            "coat": 0.02,
            "normal_tex": textures["grip_normal"],
            "normal_strength": 0.18,
            "rough_tex": textures["grip_rough"],
        },
        "polymer_black": {
            "color": (0.022, 0.024, 0.028, 1.0),
            "metallic": 0.0,
            "roughness": 0.78,
            "coat": 0.03,
        },
        # Sabot amortisseur Sorbothane épais mat
        "rubber_sorbothane": {
            "color": (0.018, 0.020, 0.024, 1.0),
            "metallic": 0.0,
            "roughness": 0.90,
            "coat": 0.0,
        },
        "brass": {
            "color": (0.68, 0.46, 0.10, 1.0),
            "metallic": 0.94,
            "roughness": 0.24,
            "coat": 0.10,
        },
        "copper": {
            "color": (0.62, 0.22, 0.08, 1.0),
            "metallic": 0.92,
            "roughness": 0.24,
            "coat": 0.06,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.45,
            "roughness": 0.74,
            "coat": 0.0,
        },
        "turret_tick": {
            "color": (0.92, 0.94, 0.96, 1.0),
            "metallic": 0.0,
            "roughness": 0.30,
            "coat": 0.10,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_M82_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)

        if "normal_tex" in spec or "rough_tex" in spec:
            uv_node = nt.nodes.new("ShaderNodeTexCoord")
            uv_node.location = (-780, -100)
            map_node = nt.nodes.new("ShaderNodeMapping")
            map_node.location = (-580, -100)
            nt.links.new(uv_node.outputs["UV"], map_node.inputs["Vector"])

            if "normal_tex" in spec:
                tex_n = nt.nodes.new("ShaderNodeTexImage")
                tex_n.image = spec["normal_tex"]
                tex_n.location = (-360, -260)
                nmap = nt.nodes.new("ShaderNodeNormalMap")
                nmap.inputs["Strength"].default_value = spec.get("normal_strength", 0.5)
                nmap.location = (-120, -260)
                nt.links.new(map_node.outputs["Vector"], tex_n.inputs["Vector"])
                nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
                nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

            if "rough_tex" in spec:
                tex_r = nt.nodes.new("ShaderNodeTexImage")
                tex_r.image = spec["rough_tex"]
                tex_r.location = (-360, 20)
                nt.links.new(map_node.outputs["Vector"], tex_r.inputs["Vector"])
                nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

        mats[key] = mat
    return mats


# ==================== CONSTRUCTEUR GÉOMÉTRIQUE ====================


def assign_box_uvs(bm: Any, scale: float = 2.8) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


class MeshBuilder:
    def __init__(self, base_mat: str, uv_scale: float = 2.8) -> None:
        self.bm = bmesh.new()
        self.mat_keys: list[str] = [base_mat]
        self.uv_scale = uv_scale

    def mat_idx(self, key: str | None) -> int:
        if not key:
            return 0
        if key not in self.mat_keys:
            self.mat_keys.append(key)
        return self.mat_keys.index(key)

    def _merge(
        self,
        sub: Any,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
        uv_scale: float | None = None,
    ) -> None:
        rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
        p_vec = Vector(pos)
        for v in sub.verts:
            p = rot_m @ v.co + p_vec
            v.co = g2b(p.x, p.y, p.z)
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
        assign_box_uvs(sub, uv_scale if uv_scale is not None else self.uv_scale)

        mi = self.mat_idx(mat)
        src_uv = sub.loops.layers.uv.verify()
        dst_uv = self.bm.loops.layers.uv.verify()
        vmap = {sv: self.bm.verts.new(sv.co) for sv in sub.verts}
        for sf in sub.faces:
            try:
                nf = self.bm.faces.new(tuple(vmap[sv] for sv in sf.verts))
            except ValueError:
                continue
            nf.material_index = mi
            for sl, dl in zip(sf.loops, nf.loops):
                dl[dst_uv].uv = sl[src_uv].uv
        sub.free()

    def box(
        self,
        sx: float,
        sy: float,
        sz: float,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.0022,
        segments: int = 2,
        mat: str | None = None,
        uv_scale: float | None = None,
    ) -> None:
        sub = bmesh.new()
        bmesh.ops.create_cube(sub, size=1.0)
        for v in sub.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
        if bevel > 0 and min(sx, sy, sz) > bevel * 2.6:
            bmesh.ops.bevel(
                sub, geom=list(sub.edges), offset=bevel, segments=segments, affect="EDGES", clamp_overlap=True
            )
        self._merge(sub, pos, rot, mat, uv_scale)

    def profile_xy(
        self,
        pts_2d: list[tuple[float, float]],
        thickness: float,
        z_center: float = 0.0,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.003,
        segments: int = 2,
        mat: str | None = None,
        uv_scale: float | None = None,
    ) -> None:
        sub = bmesh.new()
        hz = thickness * 0.5
        front = [sub.verts.new((x, y, z_center + hz)) for x, y in pts_2d]
        back = [sub.verts.new((x, y, z_center - hz)) for x, y in pts_2d]
        sub.faces.new(tuple(front))
        sub.faces.new(tuple(reversed(back)))
        n = len(pts_2d)
        for i in range(n):
            j = (i + 1) % n
            sub.faces.new((front[i], back[i], back[j], front[j]))
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
        if bevel > 0 and thickness > bevel * 2.6:
            bmesh.ops.bevel(
                sub, geom=list(sub.edges), offset=bevel, segments=segments, affect="EDGES", clamp_overlap=True
            )
        self._merge(sub, pos, rot, mat, uv_scale)

    def profile_xz(
        self,
        pts_xz: list[tuple[float, float]],
        height_y: float,
        y_center: float = 0.0,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.003,
        segments: int = 2,
        mat: str | None = None,
        uv_scale: float | None = None,
    ) -> None:
        """Extrude un profil 2D (X, Z) verticalement selon Y (idéal pour le frein de bouche en flèche V du M82A1)."""
        sub = bmesh.new()
        hy = height_y * 0.5
        top = [sub.verts.new((x, y_center + hy, z)) for x, z in pts_xz]
        bot = [sub.verts.new((x, y_center - hy, z)) for x, z in pts_xz]
        sub.faces.new(tuple(top))
        sub.faces.new(tuple(reversed(bot)))
        n = len(pts_xz)
        for i in range(n):
            j = (i + 1) % n
            sub.faces.new((top[i], bot[i], bot[j], top[j]))
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
        if bevel > 0 and height_y > bevel * 2.6:
            bmesh.ops.bevel(
                sub, geom=list(sub.edges), offset=bevel, segments=segments, affect="EDGES", clamp_overlap=True
            )
        self._merge(sub, pos, rot, mat, uv_scale)

    def loft_rings(
        self,
        rings: list[list[tuple[float, float, float]]],
        closed_caps: bool = True,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
        uv_scale: float | None = None,
    ) -> None:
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
        self._merge(sub, pos, rot, mat, uv_scale)

    def cylinder(
        self,
        r_top: float,
        r_bot: float,
        length: float,
        segments: int = 28,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = None,
        uv_scale: float | None = None,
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
        self._merge(sub, pos, rot, mat, uv_scale)

    def hollow_tube(
        self,
        r_outer: float,
        r_inner: float,
        length: float,
        segments: int = 36,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        crown: float = 0.0,
        mat_outer: str | None = None,
        mat_inner: str | None = "bore_dark",
    ) -> None:
        sub = bmesh.new()
        half = length * 0.5
        out_f, out_b, in_f, in_b, cr_f = [], [], [], [], []
        r_mid = r_inner + (r_outer - r_inner) * 0.55
        for s in range(segments):
            th = 2.0 * math.pi * s / segments
            ct, st = math.cos(th), math.sin(th)
            out_f.append(sub.verts.new((r_outer * ct, r_outer * st, half)))
            out_b.append(sub.verts.new((r_outer * ct, r_outer * st, -half)))
            if crown > 0:
                cr_f.append(sub.verts.new((r_mid * ct, r_mid * st, half)))
                in_f.append(sub.verts.new((r_inner * ct, r_inner * st, half - crown)))
            else:
                in_f.append(sub.verts.new((r_inner * ct, r_inner * st, half)))
            in_b.append(sub.verts.new((r_inner * ct, r_inner * st, -half)))

        mi_out = self.mat_idx(mat_outer)
        mi_in = self.mat_idx(mat_inner)
        for s in range(segments):
            sn = (s + 1) % segments
            sub.faces.new((out_b[s], out_f[s], out_f[sn], out_b[sn])).material_index = mi_out
            sub.faces.new((in_f[s], in_b[s], in_b[sn], in_f[sn])).material_index = mi_in
            if crown > 0:
                sub.faces.new((out_f[s], cr_f[s], cr_f[sn], out_f[sn])).material_index = mi_out
                sub.faces.new((cr_f[s], in_f[s], in_f[sn], cr_f[sn])).material_index = mi_out
            else:
                sub.faces.new((out_f[s], in_f[s], in_f[sn], out_f[sn])).material_index = mi_out
            sub.faces.new((in_b[s], out_b[s], out_b[sn], in_b[sn])).material_index = mi_out
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces)

        m_ax = (
            Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix()
            if axis == "x"
            else (Euler((-math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix() if axis == "y" else Matrix.Identity(3))
        )
        rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
        p_vec = Vector(pos)
        for v in sub.verts:
            p = rot_m @ (m_ax @ v.co) + p_vec
            v.co = g2b(p.x, p.y, p.z)
        assign_box_uvs(sub, self.uv_scale)
        src_uv = sub.loops.layers.uv.verify()
        dst_uv = self.bm.loops.layers.uv.verify()
        vmap = {sv: self.bm.verts.new(sv.co) for sv in sub.verts}
        for sf in sub.faces:
            nf = self.bm.faces.new(tuple(vmap[sv] for sv in sf.verts))
            nf.material_index = sf.material_index
            for sl, dl in zip(sf.loops, nf.loops):
                dl[dst_uv].uv = sl[src_uv].uv
        sub.free()

    def spring(
        self,
        coil_r: float,
        wire_r: float,
        length: float,
        turns: float = 16.0,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = "steel_spring",
    ) -> None:
        sub = bmesh.new()
        steps = int(max(64, turns * 10))
        sides = 7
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
                    sub.verts.new(
                        (
                            cx + wire_r * (nx * cp + bx * sp),
                            cy + wire_r * (ny * cp + by * sp),
                            cz + wire_r * (nz * cp + bz * sp),
                        )
                    )
                )
            rings.append(ring)
        for k in range(steps):
            for s in range(sides):
                sn = (s + 1) % sides
                sub.faces.new((rings[k][s], rings[k + 1][s], rings[k + 1][sn], rings[k][sn]))
        sub.faces.new(tuple(reversed(rings[0])))
        sub.faces.new(tuple(rings[-1]))

        ax_rot = Euler(
            (0.0, 0.0, -math.pi * 0.5)
            if axis == "x"
            else ((math.pi * 0.5, 0.0, 0.0) if axis == "z" else (0.0, 0.0, 0.0)),
            "XYZ",
        ).to_matrix()
        for v in sub.verts:
            v.co = ax_rot @ v.co
        self._merge(sub, pos, rot, mat)

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.050,
        slots: int = 24,
        mat: str | None = "steel_dark",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.54
        self.box(total_len, 0.012, width * 0.72, (cx, y + 0.002, z), bevel=0.0012, mat=mat)
        for k in range(slots):
            tx = x_start + (k + 0.5) * step
            self.box(tooth_len, 0.010, width, (tx, y + 0.011, z), bevel=0.001, mat=mat)

    def to_object(self, name: str, mats: dict[str, Any], collection: Any) -> Any:
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        mesh = bpy.data.meshes.new(name=f"Mesh_{name}")
        self.bm.to_mesh(mesh)
        self.bm.free()
        for poly in mesh.polygons:
            poly.use_smooth = True
        for mk in self.mat_keys:
            mesh.materials.append(mats[mk])
        obj = bpy.data.objects.new(name=name, object_data=mesh)
        collection.objects.link(obj)
        return obj


def apply_boolean_cut_list(
    target_obj: Any,
    cut_specs: list[MeshBuilder],
    mats: dict[str, Any],
    col: Any,
    solver: str = "MANIFOLD",
    uv_scale: float = 2.8,
) -> None:
    bm_t = bmesh.new()
    bm_t.from_mesh(target_obj.data)
    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    bm_t.to_mesh(target_obj.data)
    bm_t.free()

    for idx, cutter_mb in enumerate(cut_specs):
        cutter = cutter_mb.to_object(f"__cut_{target_obj.name}_{idx}", mats, col)
        bpy.context.view_layer.update()
        mod = target_obj.modifiers.new(name=f"BoolCut_{idx}", type="BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = solver
        mod.object = cutter
        bpy.context.view_layer.objects.active = target_obj
        target_obj.select_set(True)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        target_obj.select_set(False)
        bpy.data.objects.remove(cutter, do_unlink=True)

    bm = bmesh.new()
    bm.from_mesh(target_obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    assign_box_uvs(bm, uv_scale)
    bm.to_mesh(target_obj.data)
    bm.free()
    for poly in target_obj.data.polygons:
        poly.use_smooth = True


def _cut_box(
    sx: float,
    sy: float,
    sz: float,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat: str = "steel_parkerized",
) -> MeshBuilder:
    c = MeshBuilder(mat)
    c.box(sx, sy, sz, pos, rot, bevel=0.0, mat=mat)
    return c


def _cut_cyl(
    r: float,
    length: float,
    segments: int,
    axis: str,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat: str = "bore_dark",
) -> MeshBuilder:
    c = MeshBuilder(mat)
    c.cylinder(r, r, length, segments, axis, pos, rot, mat=mat)
    return c


def _join_into(target: Any, extras: list[Any]) -> Any:
    bpy.ops.object.select_all(action="DESELECT")
    for e in extras:
        e.select_set(True)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    target.select_set(False)
    return target


def rounded_rect_yz(x: float, y_bot: float, y_top: float, hz: float, ch: float = 0.008) -> list[tuple[float, float, float]]:
    return [
        (x, y_bot, -hz + ch),
        (x, y_bot + ch, -hz),
        (x, y_top - ch, -hz),
        (x, y_top, -hz + ch),
        (x, y_top, hz - ch),
        (x, y_top - ch, hz),
        (x, y_bot + ch, hz),
        (x, y_bot, hz - ch),
    ]


# ==================== SCULPTURE DES 10 COMPOSANTS BARRETT M82A1 ====================


def build_m82_chassis(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier supérieur & inférieur en acier embouti/soudé à crosse droite inline, sabot Sorbothane,
    poignée M16A2, puits .50 BMG, rail 27 MOA, poignée de transport Barrett & 12 ouïes MANIFOLD."""
    # 1) Demi-coque SUPÉRIEURE droite monolithique (X = -1.120 à +0.580, Y = +0.068 à +0.184) -> découpes MANIFOLD !
    up = MeshBuilder("steel_parkerized", uv_scale=2.8)
    up.loft_rings(
        [
            rounded_rect_yz(-1.120, 0.068, 0.184, 0.052, 0.009),
            rounded_rect_yz(0.580, 0.068, 0.184, 0.052, 0.009),
        ],
        closed_caps=True,
        mat="steel_parkerized",
    )
    obj_up = up.to_object("m82_chassis", mats, col)

    up_cuts: list[MeshBuilder] = [
        # Cavité interne du boîtier supérieur (guide culasse & manchon canon)
        _cut_box(1.660, 0.088, 0.076, (-0.250, 0.124, 0.0), mat="bore_dark"),
        # Alésage frontal de passage du canon lourd mobile (.50 BMG)
        _cut_cyl(0.036, 0.120, 28, "x", (0.575, 0.132, 0.0), mat="bore_dark"),
        # Grande fenêtre d'éjection droite (+Z) du M82A1
        _cut_box(0.245, 0.066, 0.060, (0.075, 0.134, 0.042), mat="steel_dark"),
        # Rainure longitudinale du levier d'armement (+Z, derrière la fenêtre d'éjection)
        _cut_box(0.320, 0.022, 0.060, (-0.185, 0.134, 0.042), mat="steel_dark"),
    ]
    # 6 paires de grandes ouïes d'aération rectangulaires traversantes sur la partie avant du boîtier supérieur !
    for k in range(6):
        vx = 0.255 + k * 0.054
        up_cuts.append(_cut_box(0.032, 0.046, 0.140, (vx, 0.132, 0.0), mat="steel_dark"))

    apply_boolean_cut_list(obj_up, up_cuts, mats, col, solver="MANIFOLD")

    # 2) Demi-coque INFÉRIEURE (crosse inférieure + découpe porte-main arrière + puits de chargeur .50 BMG) -> MANIFOLD !
    lo = MeshBuilder("steel_parkerized", uv_scale=2.8)
    lo.profile_xy(
        [
            (-1.120, 0.068),
            (0.560, 0.068),
            (0.560, 0.014),
            (0.265, 0.008),
            (0.245, -0.048),
            (-0.045, -0.048),
            (-0.065, 0.004),
            (-0.460, 0.004),
            (-0.560, -0.020),
            (-0.690, -0.145),
            (-1.050, -0.145),
            (-1.095, -0.115),
            (-1.120, -0.115),
        ],
        thickness=0.094,
        bevel=0.005,
        segments=2,
        mat="steel_parkerized",
    )
    obj_lo = lo.to_object("__m82_lower", mats, col)

    rear_cut = MeshBuilder("steel_parkerized")
    rear_cut.profile_xy(
        [
            (-1.015, 0.032),
            (-0.670, 0.032),
            (-0.730, -0.095),
            (-1.015, -0.095),
        ],
        thickness=0.140,
        bevel=0.0,
        mat="steel_parkerized",
    )
    apply_boolean_cut_list(
        obj_lo,
        [
            rear_cut,
            # Puits de chargeur massif .50 BMG creux
            _cut_box(0.256, 0.165, 0.068, (0.100, 0.008, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 3) Tous les détails externes emblématiques Barrett M82A1 :
    #    - Sabot amortisseur Sorbothane massif + plaque acier vissée à l'arrière
    #    - Rail Picatinny 27 MOA pleine longueur + mires métalliques rabattues
    #    - Poignée de transport Barrett inclinée à gauche (-Z) devant l'objectif de lunette
    #    - Poignée pistolet M16A2 quadrillée PBR + pontet + queue de détente + sélecteur sûreté
    #    - 2 grosses goupilles de démontage, bague frontale de recul, levier de chargeur & rail monopod arrière
    det = MeshBuilder("steel_dark", uv_scale=4.0)

    # Sabot amortisseur Sorbothane épais à l'arrière de la crosse droite (X = -1.120 à -1.190)
    det.box(0.016, 0.305, 0.104, (-1.128, 0.032, 0.0), bevel=0.004, mat="steel_dark")
    det.box(0.056, 0.312, 0.106, (-1.164, 0.032, 0.0), bevel=0.010, segments=2, mat="rubber_sorbothane")
    # Renfort repose-joue supérieur mat en polymère sur le dos du boîtier arrière
    det.box(0.460, 0.016, 0.096, (-0.840, 0.186, 0.0), bevel=0.005, mat="polymer_black")
    # Rail inférieur arrière M107 pour monopod sous la barre porte-main
    det.box(0.240, 0.014, 0.042, (-0.880, -0.150, 0.0), bevel=0.002, mat="steel_dark")

    # Ligne de jonction / boulons / rivets latéraux entre demi-coque supérieure et inférieure + 2 GROSSES GOUPILLES !
    for side in (-1.0, 1.0):
        det.box(1.660, 0.007, 0.005, (-0.280, 0.068, side * 0.052), bevel=0.001, mat="steel_dark")
        for gx in (-0.520, 0.275, -1.040):
            det.cylinder(0.014, 0.014, 0.014, 18, "z", (gx, 0.052, side * 0.052), mat="steel_dark")
            det.cylinder(0.007, 0.007, 0.016, 14, "z", (gx, 0.052, side * 0.053), mat="steel_bright")
        # Passants de bretelle lourde
        det.box(0.018, 0.046, 0.012, (-1.060, 0.015, side * 0.054), bevel=0.002, mat="steel_dark")

    # Bague frontale massive de guidage du canon mobile (nez du boîtier à X = +0.585)
    det.hollow_tube(0.046, 0.036, 0.042, 32, "x", (0.588, 0.132, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")

    # Rail Picatinny 27 MOA pleine longueur (X = -0.44 à +0.56, Y = +0.184)
    det.picatinny_rail(-0.440, 0.560, 0.184, 0.0, width=0.052, slots=26, mat="steel_dark")
    # Mire arrière rabattue (X = -0.46) & guidon rabattu (X = +0.565)
    det.box(0.036, 0.022, 0.046, (-0.465, 0.194, 0.0), bevel=0.003, mat="steel_dark")
    det.box(0.028, 0.024, 0.042, (0.562, 0.196, 0.0), bevel=0.003, mat="steel_dark")

    # POIGNÉE DE TRANSPORT BARRETT EMBLÉMATIQUE fixée sur l'avant du rail (inclinée à gauche -Z hors axe optique !)
    # Embase de serrage sur le rail (X = +0.345 à +0.525) + 2 montants obliques + poignée cylindrique polymère noire
    det.box(0.185, 0.020, 0.062, (0.435, 0.198, -0.004), bevel=0.002, mat="steel_dark")
    for hx in (0.365, 0.505):
        det.box(0.024, 0.072, 0.016, (hx, 0.228, -0.042), (-0.65, 0.0, 0.0), bevel=0.002, mat="steel_dark")
    det.cylinder(0.018, 0.018, 0.178, 20, "x", (0.435, 0.258, -0.072), mat="polymer_grip", uv_scale=8.0)

    # POIGNÉE PISTOLET M16A2 ERGONOMIQUE (authentique du M82A1 !) en profil solide propre avec ergot interdigital
    det.profile_xy(
        [
            (-0.398, 0.008),
            (-0.312, 0.008),
            (-0.338, -0.068),
            (-0.332, -0.088),  # ergot interdigital A2
            (-0.365, -0.112),
            (-0.405, -0.228),
            (-0.492, -0.214),
            (-0.432, -0.060),
        ],
        thickness=0.060,
        bevel=0.009,
        segments=2,
        mat="polymer_grip",
        uv_scale=4.5,
    )

    # Pontet large + queue de détente + levier sélecteur de sûreté AR/Barrett + palette de chargeur
    det.profile_xy(
        [
            (-0.315, 0.006),
            (-0.295, -0.096),
            (-0.085, -0.096),
            (-0.065, 0.004),
            (-0.082, 0.004),
            (-0.098, -0.082),
            (-0.280, -0.082),
            (-0.298, 0.006),
        ],
        thickness=0.036,
        bevel=0.0025,
        mat="steel_dark",
    )
    det.profile_xy(
        [(-0.215, 0.012), (-0.192, 0.012), (-0.205, -0.032), (-0.184, -0.070), (-0.202, -0.072), (-0.222, -0.030)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_bright",
    )
    # Levier de sûreté côté gauche (-Z) au-dessus de la poignée
    det.cylinder(0.011, 0.011, 0.012, 16, "z", (-0.315, 0.042, -0.052), mat="steel_dark")
    det.box(0.038, 0.013, 0.008, (-0.330, 0.042, -0.056), bevel=0.0015, mat="steel_dark")
    # Levier palette de déverrouillage du chargeur .50 BMG
    det.profile_xy(
        [(-0.058, -0.005), (-0.038, -0.005), (-0.032, -0.095), (-0.052, -0.098)],
        thickness=0.034,
        bevel=0.002,
        mat="steel_dark",
    )

    det_obj = det.to_object("__m82_chassis_det", mats, col)
    return _join_into(obj_up, [obj_lo, det_obj])


def build_m82_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Culasse massive & transporteur lourd carré + levier d'armement latéral droit + double ressort récupérateur."""
    mb = MeshBuilder("steel_dark", uv_scale=4.5)
    # Corps carré massif du transporteur de culasse à l'intérieur du boîtier supérieur (X = -0.36 à +0.11, Y = +0.132)
    mb.box(0.460, 0.066, 0.062, (-0.125, 0.132, 0.0), bevel=0.005, segments=2, mat="steel_dark")
    # Bande latérale brillante visible par la grande fenêtre d'éjection droite
    mb.box(0.220, 0.046, 0.008, (0.015, 0.132, 0.032), bevel=0.002, mat="steel_bright")
    # LEVIER D'ARMEMENT LATÉRAL DROIT EN L EMBLÉMATIQUE DU BARRETT M82A1 (sortant par la rainure +Z)
    mb.box(0.032, 0.016, 0.068, (-0.105, 0.134, 0.058), bevel=0.002, mat="steel_dark")
    mb.cylinder(0.014, 0.014, 0.058, 18, "x", (-0.128, 0.134, 0.094), mat="steel_dark")
    mb.cylinder(0.016, 0.016, 0.038, 18, "x", (-0.145, 0.134, 0.094), mat="polymer_black")
    # Double tige-guide & double ressort récupérateur parallèle à l'arrière du transporteur (X = -0.86 à -0.35)
    for side in (-1.0, 1.0):
        mb.cylinder(0.007, 0.007, 0.500, 14, "x", (-0.610, 0.132, side * 0.020), mat="steel_bright")
        mb.spring(0.014, 0.0032, 0.440, turns=22.0, axis="x", pos=(-0.600, 0.132, side * 0.020), mat="steel_spring")
    # Bloc amortisseur arrière de culasse
    mb.box(0.045, 0.072, 0.066, (-0.870, 0.132, 0.0), bevel=0.004, mat="rubber_sorbothane")
    return mb.to_object("m82_ensemble_mobile", mats, col)


def build_m82_tete_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Tête de culasse rotative surdimensionnée à 3 gros tenons cémentés pour pression .50 BMG."""
    mb = MeshBuilder("steel_bright", uv_scale=6.0)
    # Tige arrière de came + corps cylindrique massif (X = +0.085 à +0.215, Y = +0.132)
    mb.cylinder(0.016, 0.016, 0.060, 20, "x", (0.105, 0.132, 0.0), mat="steel_bright")
    mb.cylinder(0.026, 0.026, 0.088, 28, "x", (0.168, 0.132, 0.0), mat="steel_bright")
    # Cuvette de tir frontale .50 BMG
    mb.hollow_tube(0.026, 0.018, 0.018, 28, "x", (0.214, 0.132, 0.0), mat_outer="steel_bright", mat_inner="bore_dark")
    # 3 GROS TENONS DE VERROUILLAGE SYMÉTRIQUES À 120° !
    for k in range(3):
        ang = 2.0 * math.pi * k / 3 + math.pi / 6
        ly = 0.132 + 0.028 * math.cos(ang)
        lz = 0.028 * math.sin(ang)
        mb.box(0.036, 0.020, 0.018, (0.194, ly, lz), (ang, 0.0, 0.0), bevel=0.0022, mat="steel_bright")
    # Griffe d'extracteur massive côté droit
    mb.box(0.056, 0.016, 0.012, (0.192, 0.132, 0.028), bevel=0.0015, mat="steel_dark")
    return mb.to_object("m82_tete_culasse", mats, col)


def build_m82_bipied(mats: dict[str, Any], col: Any) -> Any:
    """Bipied lourd amovible dérivé de mitrailleuse M60 sous le fût avant : étrier massif, jambes tubulaires & griffes crantées."""
    mb = MeshBuilder("steel_dark", uv_scale=4.5)
    # Étrier de fixation lourd sous le boîtier avant (X = +0.485, Y = +0.008) + goupille rapide
    mb.box(0.082, 0.034, 0.108, (0.485, 0.004, 0.0), bevel=0.004, mat="steel_dark")
    mb.cylinder(0.020, 0.020, 0.120, 20, "z", (0.485, -0.022, 0.0), mat="steel_dark")
    mb.box(0.068, 0.044, 0.118, (0.485, -0.024, 0.0), bevel=0.004, mat="steel_parkerized")

    # 2 grosses jambes tubulaires télescopiques déployées (±26° en Z, +10° vers l'avant) jusqu'au sol (Y = -0.37)
    for side in (-1.0, 1.0):
        rx = side * math.radians(-26.0)
        rz = math.radians(10.0)
        # Charnière massive
        mb.cylinder(0.018, 0.018, 0.028, 16, "x", (0.485, -0.030, side * 0.064), mat="steel_dark")
        # Tube supérieur lourd
        mb.cylinder(0.017, 0.017, 0.215, 18, "y", (0.504, -0.125, side * 0.112), (rx, 0.0, rz), mat="steel_dark")
        # Bague crantée de verrouillage de hauteur
        mb.cylinder(0.021, 0.021, 0.028, 18, "y", (0.522, -0.220, side * 0.160), (rx, 0.0, rz), mat="steel_parkerized")
        # Tube inférieur coulissant acier
        mb.cylinder(0.013, 0.013, 0.165, 18, "y", (0.538, -0.295, side * 0.198), (rx, 0.0, rz), mat="steel_bright")
        # PATIN GRIFFE CRANTÉ DE MITRAILLEUSE AU PIED (signature du bipied Barrett M82A1 !)
        fx, fy, fz = 0.556, -0.370, side * 0.236
        mb.box(0.068, 0.022, 0.056, (fx, fy, fz), bevel=0.003, mat="steel_dark")
        # 2 griffes avant/arrière crantées vers le bas
        mb.box(0.014, 0.026, 0.054, (fx + 0.028, fy - 0.014, fz), (0.0, 0.0, 0.25), bevel=0.002, mat="steel_dark")
        mb.box(0.014, 0.026, 0.054, (fx - 0.028, fy - 0.014, fz), (0.0, 0.0, -0.25), bevel=0.002, mat="steel_dark")

    return mb.to_object("m82_bipied", mats, col)


def build_m82_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd mobile 737 mm (.50 BMG) conique continu à 8 VRAIES CANNELURES longitudinales MANIFOLD."""
    mb = MeshBuilder("steel_barrel", uv_scale=3.2)
    sub = bmesh.new()
    segments = 44
    r_in = 0.0175  # gros calibre .50 BMG (12,7 mm) !
    # Stations continues parfaitement manifold (X = +0.195 à +1.340, axe Y = +0.132)
    stations = [
        (0.195, 0.0410),  # manchon de culasse / extension de canon
        (0.320, 0.0395),
        (0.450, 0.0345),  # cône de raccordement sous manchon
        (0.610, 0.0335),
        (1.340, 0.0295),  # bouche lourde filetée pour frein flèche
    ]
    out_rings = []
    for x, r_out in stations:
        ring = []
        for s in range(segments):
            th = 2.0 * math.pi * s / segments
            ring.append(sub.verts.new((x, 0.132 + r_out * math.cos(th), r_out * math.sin(th))))
        out_rings.append(ring)

    in_back = []
    in_front = []
    crown_ring = []
    r_crown = r_in + (stations[-1][1] - r_in) * 0.55
    for s in range(segments):
        th = 2.0 * math.pi * s / segments
        ct, st = math.cos(th), math.sin(th)
        in_back.append(sub.verts.new((stations[0][0], 0.132 + r_in * ct, r_in * st)))
        crown_ring.append(sub.verts.new((stations[-1][0], 0.132 + r_crown * ct, r_crown * st)))
        in_front.append(sub.verts.new((stations[-1][0] - 0.005, 0.132 + r_in * ct, r_in * st)))

    mi_out = mb.mat_idx("steel_barrel")
    mi_in = mb.mat_idx("bore_dark")
    for idx in range(len(out_rings) - 1):
        r0, r1 = out_rings[idx], out_rings[idx + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            sub.faces.new((r0[s], r1[s], r1[sn], r0[sn])).material_index = mi_out
    for s in range(segments):
        sn = (s + 1) % segments
        sub.faces.new((in_front[s], in_back[s], in_back[sn], in_front[sn])).material_index = mi_in
        sub.faces.new((out_rings[-1][s], crown_ring[s], crown_ring[sn], out_rings[-1][sn])).material_index = mi_out
        sub.faces.new((crown_ring[s], in_front[s], in_front[sn], crown_ring[sn])).material_index = mi_out
        sub.faces.new((in_back[s], out_rings[0][s], out_rings[0][sn], in_back[sn])).material_index = mi_out

    bmesh.ops.recalc_face_normals(sub, faces=sub.faces)
    for v in sub.verts:
        v.co = g2b(v.co.x, v.co.y, v.co.z)
    assign_box_uvs(sub, mb.uv_scale)
    src_uv = sub.loops.layers.uv.verify()
    dst_uv = mb.bm.loops.layers.uv.verify()
    vmap = {sv: mb.bm.verts.new(sv.co) for sv in sub.verts}
    for sf in sub.faces:
        nf = mb.bm.faces.new(tuple(vmap[sv] for sv in sf.verts))
        nf.material_index = sf.material_index
        for sl, dl in zip(sf.loops, nf.loops):
            dl[dst_uv].uv = sl[src_uv].uv
    sub.free()

    obj = mb.to_object("m82_canon", mats, col)

    # 8 VRAIES CANNELURES LONGITUDINALES USINÉES EN MANIFOLD sur le canon lourd flottant (X = +0.62 à +1.28) !
    flute_cuts: list[MeshBuilder] = []
    for k in range(8):
        ang = 2.0 * math.pi * k / 8 + math.pi / 8
        fy = 0.132 + 0.0322 * math.cos(ang)
        fz = 0.0322 * math.sin(ang)
        flute_cuts.append(_cut_cyl(0.0056, 0.650, 14, "x", (0.955, fy, fz), mat="steel_flute"))

    apply_boolean_cut_list(obj, flute_cuts, mats, col, solver="MANIFOLD")

    # Bloc d'appui inférieur de ressorts / accélérateur de recul sous le tonnerre
    lug = MeshBuilder("steel_dark", uv_scale=4.5)
    lug.box(0.085, 0.048, 0.068, (0.310, 0.095, 0.0), bevel=0.003, mat="steel_dark")
    lug_obj = lug.to_object("__m82_barrel_lug", mats, col)
    return _join_into(obj, [lug_obj])


def build_m82_frein_bouche(mats: dict[str, Any], col: Any) -> Any:
    """Frein de bouche flèche en V double chambre emblématique du Barrett M82A1 (2 grandes chicanes inclinées MANIFOLD)."""
    # 1) Corps trapézoïdal massif en flèche V (vue de dessus XZ : ailes arrière larges ±0.106, nez ±0.056)
    mb = MeshBuilder("steel_dark", uv_scale=4.5)
    mb.profile_xz(
        [
            (1.345, -0.046),
            (1.385, -0.108),
            (1.560, -0.058),
            (1.560, 0.058),
            (1.385, 0.108),
            (1.345, 0.046),
        ],
        height_y=0.072,
        y_center=0.132,
        bevel=0.005,
        segments=2,
        mat="steel_dark",
    )
    obj = mb.to_object("m82_frein_bouche", mats, col)

    # 2) Usinages MANIFOLD : alésage central .50 BMG + 2 GRANDES CHAMBRES EN V INCLINÉES VERS L'ARRIÈRE (chicanes) !
    # Chaque chicane gauche/droite est inclinée à ±28° pour dévier 65 % des gaz vers l'arrière !
    cuts: list[MeshBuilder] = [
        _cut_cyl(0.0195, 0.280, 28, "x", (1.455, 0.132, 0.0), mat="bore_dark"),
    ]
    for cx in (1.425, 1.505):
        for side in (-1.0, 1.0):
            # En repère glTF (X avant, Y haut, Z droite), une rotation autour de Y incline la boîte dans le plan XZ !
            cuts.append(
                _cut_box(
                    0.044,
                    0.048,
                    0.135,
                    (cx, 0.132, side * 0.058),
                    (0.0, side * math.radians(-26.0), 0.0),
                    mat="steel_flute",
                )
            )

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # 3) Écrou de blocage hexagonal arrière sur le filetage du canon (X = +1.335)
    nut = MeshBuilder("steel_dark", uv_scale=5.0)
    nut.cylinder(0.036, 0.036, 0.028, 6, "x", (1.335, 0.132, 0.0), mat="steel_dark")
    nut_obj = nut.to_object("__m82_brake_nut", mats, col)
    return _join_into(obj, [nut_obj])


def build_m82_ressorts_canon(mats: dict[str, Any], col: Any) -> Any:
    """Paire de gros ressorts hélicoïdaux d'amortissement du canon mobile sur tiges-guides parallèles."""
    mb = MeshBuilder("steel_spring", uv_scale=6.0)
    # Platines d'appui avant & arrière + 2 gros ressorts parallèles de recul du canon (X = +0.25 à +0.55)
    mb.box(0.018, 0.036, 0.088, (0.250, 0.090, 0.0), bevel=0.002, mat="steel_dark")
    mb.box(0.018, 0.036, 0.088, (0.552, 0.090, 0.0), bevel=0.002, mat="steel_dark")
    for side in (-1.0, 1.0):
        mb.cylinder(0.0065, 0.0065, 0.305, 14, "x", (0.400, 0.090, side * 0.030), mat="steel_bright")
        mb.spring(0.0125, 0.0032, 0.285, turns=16.0, axis="x", pos=(0.400, 0.090, side * 0.030), mat="steel_spring")
    return mb.to_object("m82_ressorts_canon", mats, col)


def build_m82_lunette(mats: dict[str, Any], col: Any) -> Any:
    """Lunette longue portée renforcée 10×42 sur colliers tactiques Barrett Zero-Gap 6 vis + lentilles saphir ED."""
    mb = MeshBuilder("scope_body", uv_scale=4.2)
    # 1) Colliers tactiques ultra-robustes Barrett Zero-Gap (30 mm, 6 vis chacun) serrés sur le rail 27 MOA (Y = +0.194)
    for rx in (-0.215, 0.045):
        mb.box(0.054, 0.056, 0.056, (rx, 0.228, 0.0), bevel=0.003, mat="steel_dark")
        mb.cylinder(0.011, 0.011, 0.072, 14, "z", (rx, 0.206, 0.0), mat="steel_bright")
        mb.hollow_tube(0.043, 0.030, 0.054, 32, "x", (rx, 0.286, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
        mb.box(0.052, 0.018, 0.096, (rx, 0.286, 0.0), bevel=0.002, mat="steel_dark")
        for dx in (-0.018, 0.0, 0.018):
            for side in (-1.0, 1.0):
                mb.cylinder(0.0048, 0.0048, 0.026, 10, "y", (rx + dx, 0.288, side * 0.042), mat="steel_bright")

    # 2) Oculaire arrière (X = -0.465 à -0.280, axe optique Y = +0.286)
    mb.hollow_tube(0.042, 0.035, 0.145, 36, "x", (-0.395, 0.286, 0.0), mat_outer="scope_body", mat_inner="bore_dark")
    mb.cylinder(0.044, 0.044, 0.034, 32, "x", (-0.312, 0.286, 0.0), mat="rubber_sorbothane")
    mb.cylinder(0.030, 0.041, 0.038, 36, "x", (-0.276, 0.286, 0.0), mat="scope_body")

    # 3) Tube principal 30 mm + bloc central de tourelles (X = -0.260 à +0.125)
    mb.cylinder(0.030, 0.030, 0.385, 36, "x", (-0.068, 0.286, 0.0), mat="scope_body")
    mb.box(0.088, 0.070, 0.070, (-0.085, 0.286, 0.0), bevel=0.008, mat="scope_body")

    # 4) Cloche d'objectif 42 mm + pare-soleil tactique (X = +0.125 à +0.345 — bien dégagée de la poignée de transport !)
    mb.cylinder(0.048, 0.030, 0.092, 40, "x", (0.170, 0.286, 0.0), mat="scope_body")
    mb.hollow_tube(0.048, 0.042, 0.132, 40, "x", (0.280, 0.286, 0.0), mat_outer="scope_body", mat_inner="bore_dark")

    # 5) Lentilles traitées multicouches saphir ED
    mb.cylinder(0.0415, 0.0415, 0.010, 36, "x", (0.312, 0.286, 0.0), mat="optic_glass")
    mb.cylinder(0.0345, 0.0345, 0.008, 32, "x", (-0.455, 0.286, 0.0), mat="optic_glass")

    return mb.to_object("m82_lunette", mats, col)


def build_m82_tourelles(mats: dict[str, Any], col: Any) -> Any:
    """Tourelles d'élévation BDC graduées jusqu'à 1800 m (.50 BMG 660 gr), dérive et parallaxe latérale."""
    mb = MeshBuilder("scope_body", uv_scale=6.0)
    # 1) Gros tambour supérieur d'élévation BDC (X = -0.085, Y = +0.320..+0.382)
    mb.cylinder(0.027, 0.029, 0.014, 28, "y", (-0.085, 0.326, 0.0), mat="brass")
    mb.cylinder(0.033, 0.033, 0.044, 28, "y", (-0.085, 0.354, 0.0), mat="scope_body")
    mb.cylinder(0.0342, 0.0342, 0.006, 28, "y", (-0.085, 0.342, 0.0), mat="turret_tick")
    mb.cylinder(0.030, 0.032, 0.008, 28, "y", (-0.085, 0.380, 0.0), mat="brass")
    # 2) Tambour de dérive droit (+Z)
    mb.cylinder(0.024, 0.025, 0.014, 24, "z", (-0.085, 0.286, 0.040), mat="brass")
    mb.cylinder(0.028, 0.028, 0.032, 24, "z", (-0.085, 0.286, 0.062), mat="scope_body")
    # 3) Tambour de parallaxe gauche (-Z)
    mb.cylinder(0.024, 0.025, 0.014, 24, "z", (-0.085, 0.286, -0.040), mat="brass")
    mb.cylinder(0.029, 0.029, 0.036, 24, "z", (-0.085, 0.286, -0.064), mat="scope_body")
    return mb.to_object("m82_tourelles", mats, col)


def build_m82_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur acier embouti 10 coups double pile .50 BMG massif + 2 colossales cartouches .50 BMG laiton/cuivre."""
    mb = MeshBuilder("steel_parkerized", uv_scale=4.0)
    # Corps rectangulaire massif du chargeur 10 coups .50 BMG (X = -0.022 à +0.222, Y = -0.235 à +0.068)
    mb.profile_xy(
        [
            (-0.022, 0.068),
            (0.222, 0.068),
            (0.236, -0.228),
            (-0.008, -0.242),
        ],
        thickness=0.062,
        bevel=0.004,
        segments=2,
        mat="steel_parkerized",
    )
    obj = mb.to_object("m82_chargeur", mats, col)

    # Évidement interne du chargeur (MANIFOLD)
    apply_boolean_cut_list(
        obj,
        [_cut_box(0.218, 0.285, 0.048, (0.104, -0.072, 0.0), (0.0, 0.0, 0.05), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Nervures embouties doubles sur chaque flanc + talon acier + 2 GROSSES CARTOUCHES .50 BMG (138 mm) !
    acc = MeshBuilder("steel_dark", uv_scale=5.0)
    acc.box(0.264, 0.018, 0.074, (0.114, -0.240, 0.0), (0.0, 0.0, 0.055), bevel=0.003, mat="steel_dark")
    for side in (-1.0, 1.0):
        for rx in (0.055, 0.165):
            acc.box(0.018, 0.225, 0.006, (rx, -0.095, side * 0.032), (0.0, 0.0, 0.05), bevel=0.0015, mat="steel_parkerized")

    # 2 énormes cartouches .50 BMG (étui laiton massif + collet + ogive cuivre FMJ) en quinconce au sommet !
    for z_off, y_off in ((-0.013, 0.052), (0.013, 0.062)):
        acc.cylinder(0.0175, 0.0195, 0.132, 18, "x", (0.062, y_off, z_off), mat="brass")
        acc.cylinder(0.0115, 0.0175, 0.026, 18, "x", (0.141, y_off, z_off), mat="brass")
        acc.cylinder(0.0028, 0.0115, 0.056, 18, "x", (0.182, y_off, z_off), mat="copper")

    acc_obj = acc.to_object("__m82_mag_acc", mats, col)
    return _join_into(obj, [acc_obj])


BUILDERS = {
    "m82_chassis": build_m82_chassis,
    "m82_ensemble_mobile": build_m82_ensemble_mobile,
    "m82_tete_culasse": build_m82_tete_culasse,
    "m82_bipied": build_m82_bipied,
    "m82_canon": build_m82_canon,
    "m82_frein_bouche": build_m82_frein_bouche,
    "m82_ressorts_canon": build_m82_ressorts_canon,
    "m82_lunette": build_m82_lunette,
    "m82_tourelles": build_m82_tourelles,
    "m82_chargeur": build_m82_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("M82StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.8, -3.6, 2.8), (54, 0, 38), 520.0, 2.8, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.8, -2.6, 1.4), (68, 0, -48), 230.0, 3.2, (0.80, 0.88, 1.0)),
        ("RimLight", (-1.0, 3.4, 2.4), (122, 0, -158), 380.0, 2.2, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.6, -2.4), (165, 0, 0), 95.0, 3.4, (0.88, 0.90, 0.95)),
    ]
    temp_objs = []
    for lname, loc, rot_deg, energy, size, col_rgb in lights_spec:
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col_rgb
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        col.objects.link(lo)
        temp_objs.append(lo)

    cam_data = bpy.data.cameras.new("InspectCam")
    cam_data.lens = 55
    cam_obj = bpy.data.objects.new("InspectCam", cam_data)
    col.objects.link(cam_obj)
    scene.camera = cam_obj
    temp_objs.append(cam_obj)

    def aim_and_render(filename: str, cam_gltf: tuple[float, float, float], target_gltf: tuple[float, float, float], frame: int = 1) -> None:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        cam_obj.location = g2b(*cam_gltf)
        direction = g2b(*target_gltf) - cam_obj.location
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / filename)
        bpy.ops.render.render(write_still=True)

    # 1) Vue 3/4 Droit complète (boîtier inline, chargeur 10 coups .50 BMG, levier L, lunette 10x42, canon cannelé, frein flèche V, bipied)
    aim_and_render("m82a1_hd_right.png", (0.75, 0.36, 4.75), (0.18, 0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (poignée de transport Barrett inclinée, tourelle parallaxe, bipied griffes, frein en flèche)
    aim_and_render("m82a1_hd_left.png", (-0.75, 0.38, -4.75), (0.18, 0.04, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-droit (frein de bouche flèche V, 8 cannelures MANIFOLD, ouïes, poignée de transport, lunette & chargeur .50)
    aim_and_render("m82a1_hd_detail.png", (2.25, 0.65, 2.35), (0.62, 0.14, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 10 composants incluant tête 3 tenons, double ressort récupérateur, ressorts canon, frein V, cartouches .50)
    aim_and_render("m82a1_hd_exploded.png", (1.10, 0.45, 8.20), (0.40, 0.04, 0.0), frame=40)

    scene.frame_set(1)
    for o in temp_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    scene.world = None


# ==================== ASSEMBLAGE, ANIMATION & EXPORT ====================


def main() -> None:
    render_dir: Path | None = None
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1 :]
        if "--render-dir" in argv:
            idx = argv.index("--render-dir")
            if idx + 1 < len(argv):
                render_dir = Path(argv[idx + 1])

    catalogue = json.loads(GEN_JSON_PATH.read_text(encoding="utf-8"))
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "barrett-m82a1"), None)
    if not arme:
        raise RuntimeError("Arme 'barrett-m82a1' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_barrett-m82a1")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 300.0
    ld.size = 2.8
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.8, -3.2, 2.8)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_barrett-m82a1", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "barrett-m82a1"
    root_empty["titre"] = arme["titre"]
    col.objects.link(root_empty)

    def create_node(comp: dict[str, Any], parent_obj: Any, is_top_level: bool) -> None:
        node_name = comp["nomNoeud3D"]
        builder_fn = BUILDERS.get(node_name)
        if not builder_fn:
            raise KeyError(f"Constructeur manquant pour le nœud {node_name}")

        obj = builder_fn(mats, col)
        obj.parent = parent_obj
        obj.location = (0.0, 0.0, 0.0)
        obj["componentId"] = comp["identifiant"]
        obj["nom"] = comp["nom"]
        obj["materiau"] = comp["materiau"]
        obj["poidsGrammes"] = comp["poidsGrammes"]
        obj["explode"] = [comp["eclatementX"], comp["eclatementY"], comp["eclatementZ"]]

        es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)

        ex = float(comp.get("eclatementX", 0.0))
        ey = float(comp.get("eclatementY", 0.0))
        ez = float(comp.get("eclatementZ", 0.0))
        scale_lvl = 1.0 if is_top_level else 0.72
        if abs(ex) + abs(ey) + abs(ez) > 1e-4:
            obj.location = (0.0, 0.0, 0.0)
            obj.keyframe_insert(data_path="location", frame=1)
            obj.location = g2b(ex * scale_lvl, ey * scale_lvl, ez * scale_lvl)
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
            create_node(sc, obj, False)

    for top_comp in arme["fichesComposants"]:
        create_node(top_comp, root_empty, True)

    scene.frame_set(1)
    bpy.context.view_layer.update()

    BLEND_PATH.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))

    GLB_PATH.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(GLB_PATH),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_lights=False,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=85,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_merge_animation="NLA_TRACK",
        export_nla_strips_merged_animation_name="Explode",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=10,
    )

    size_kb = GLB_PATH.stat().st_size / 1024.0
    total_tris = sum(
        sum(len(p.vertices) - 2 for p in o.data.polygons)
        for o in bpy.data.objects
        if o.type == "MESH"
    )
    print(f"[BARRETT M82A1 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[BARRETT M82A1 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
