#!/usr/bin/env python3
"""
Modélisation haute fidélité du Remington 870 Wingmaster / Police Magnum (Calibre 12 — 12/76) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier acier massif usiné bronzé satiné Remington : sommet galbé fluide, fenêtre d'éjection calibre 12
  (MANIFOLD) laissant briller la culasse chromée, puits de chargement inférieur + auget élévateur chromé,
  2 goupilles de platine, pontet arrondi, sûreté transversale à bague rouge et levier déverrouilleur avant-gauche
- Bloc culasse en acier chromé poli miroir + verrou supérieur basculant + glissière & percuteur axial avec ressort
- Pompe coulissante emblématique « corncob » en noyer américain huilé PBR à 8 gorges circonférentielles
  tournées + DOUBLE TRINGLE D'ARMEMENT PARALLÈLE en acier trempé (signature mécanique Remington 870 !)
- Canon lourd bronzé 508 mm (âme 18,5 mm) à guidon boule laiton sur rampe + hausse fixe + bague soudée
  et tube magasin prolongé 7 coups avec collier/anneau de bretelle et bouchon moleté
- Long ressort hélicoïdal de tube magasin + planchette élévatrice haute visibilité + 2 cartouches 12/76 rouge/laiton
- Crosse fixe ergonomique classique en noyer américain huilé à poignée demi-pistolet fluide, intercalaire blanc
  Remington, sabot amortisseur caoutchouc terre-cuite ventilé (4 alvéoles) et grenadière arrière

Préserve à 100 % les 7 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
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
BLEND_PATH = ROOT / "blender" / "remington-870.blend"
GLB_PATH = ROOT / "public" / "models" / "remington_870.glb"


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit un point glTF (X avant, Y haut, Z droite) en Blender (X avant, -Z, Y haut)."""
    return Vector((x, -z, y))


# ==================== TEXTURES PBR PROCÉDURALES PACKÉES ====================


def _make_image(name: str, rgba: np.ndarray, colorspace: str = "Non-Color") -> Any:
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True, float_buffer=False)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.pack()
    return img


def generate_pbr_textures() -> dict[str, Any]:
    """Génère les textures PBR packées : noyer américain huilé Remington + acier bronzé poli/satiné."""
    size = 256
    u = np.linspace(0.0, 1.0, size, endpoint=False)
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    # 1) Noyer américain noir huilé Remington Wingmaster (veinage organique profond chocolat-ambré)
    rng_w = np.random.default_rng(1950)
    pores = rng_w.normal(0.0, 0.055, (size, size)).astype(np.float32)
    for sh in (1, 2, 3, -1, -2):
        pores = pores + np.roll(pores, sh, axis=1) * 0.45
    pores /= 3.2
    warp = 0.018 * np.sin(2.0 * np.pi * uu * 1.5 + 0.4) + 0.008 * np.sin(2.0 * np.pi * uu * 4.0 + 1.1)
    grain1 = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 11.0 + warp * 2.2))
    grain2 = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 38.0 + warp * 3.5))
    walnut_t = np.clip(0.56 * grain1 + 0.28 * grain2 + pores + 0.14, 0.0, 1.0)

    # Palette noyer américain riche chocolat-miel huilé (valeurs sRGB riches)
    r_c = np.clip(0.11 + 0.21 * walnut_t, 0.0, 1.0)
    g_c = np.clip(0.042 + 0.095 * (walnut_t ** 1.12), 0.0, 1.0)
    b_c = np.clip(0.016 + 0.038 * (walnut_t ** 1.25), 0.0, 1.0)
    wood_albedo = np.stack([r_c, g_c, b_c, np.ones_like(r_c)], axis=-1)

    wx = (np.roll(walnut_t, -1, axis=1) - np.roll(walnut_t, 1, axis=1)) * 0.40
    wy = (np.roll(walnut_t, -1, axis=0) - np.roll(walnut_t, 1, axis=0)) * 0.58
    wz = np.ones_like(wx)
    winv = 1.0 / np.sqrt(wx * wx + wy * wy + wz * wz)
    wood_norm = np.stack([0.5 - wx * winv * 0.5, 0.5 - wy * winv * 0.5, 0.5 + wz * winv * 0.5, np.ones_like(wx)], axis=-1)

    r_wood = np.clip(0.32 + 0.14 * (1.0 - walnut_t), 0.24, 0.48)
    wood_rough = np.stack([r_wood, r_wood, r_wood, np.ones_like(r_wood)], axis=-1)

    # 2) Acier bronzé brossé fin Remington (reflet bleu-acier profond)
    rng_m = np.random.default_rng(870)
    h_met = rng_m.normal(0.0, 0.16, (size, size)) + np.sin(2.0 * np.pi * vv * 64.0) * 0.05
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.30
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.30
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "wood_albedo": _make_image("R870_Walnut_Albedo", wood_albedo, "sRGB"),
        "wood_normal": _make_image("R870_Walnut_Normal", wood_norm, "Non-Color"),
        "wood_rough": _make_image("R870_Walnut_Rough", wood_rough, "Non-Color"),
        "metal_normal": _make_image("R870_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Noyer américain huilé Remington Wingmaster (crosse fixe & pompe corncob !)
        "wood_walnut": {
            "color": (0.28, 0.13, 0.05, 1.0),
            "albedo_tex": textures["wood_albedo"],
            "metallic": 0.0,
            "roughness": 0.36,
            "coat": 0.28,
            "normal_tex": textures["wood_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["wood_rough"],
        },
        # Acier massif bronzé bleu-noir satiné Remington (boîtier, canon, tube magasin)
        "steel_blued": {
            "color": (0.036, 0.042, 0.054, 1.0),
            "metallic": 0.90,
            "roughness": 0.30,
            "coat": 0.16,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.12,
        },
        # Acier sombre mat (pontet, tringles d'action, bouchon, collier)
        "steel_dark": {
            "color": (0.024, 0.028, 0.035, 1.0),
            "metallic": 0.88,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Acier chromé poli miroir (célèbre culasse brillante Wingmaster & auget élévateur !)
        "steel_chrome": {
            "color": (0.76, 0.79, 0.84, 1.0),
            "metallic": 0.98,
            "roughness": 0.10,
            "coat": 0.20,
        },
        "steel_spring": {
            "color": (0.40, 0.44, 0.50, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Sabot caoutchouc amortisseur classique Remington terre-cuite/bordeaux ventilé !
        "pad_terracotta": {
            "color": (0.19, 0.055, 0.036, 1.0),
            "metallic": 0.0,
            "roughness": 0.84,
            "coat": 0.02,
        },
        "spacer_white": {
            "color": (0.90, 0.91, 0.93, 1.0),
            "metallic": 0.0,
            "roughness": 0.35,
            "coat": 0.08,
        },
        # Cartouches calibre 12/76 rouge vif & laiton + guidon boule laiton poli !
        "shell_red": {
            "color": (0.68, 0.035, 0.030, 1.0),
            "metallic": 0.0,
            "roughness": 0.34,
            "coat": 0.18,
        },
        "follower_orange": {
            "color": (0.86, 0.28, 0.02, 1.0),
            "metallic": 0.0,
            "roughness": 0.38,
            "coat": 0.10,
        },
        "brass": {
            "color": (0.76, 0.52, 0.12, 1.0),
            "metallic": 0.95,
            "roughness": 0.20,
            "coat": 0.12,
        },
        "safety_red": {
            "color": (0.85, 0.05, 0.04, 1.0),
            "metallic": 0.0,
            "roughness": 0.28,
            "coat": 0.15,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.45,
            "roughness": 0.74,
            "coat": 0.0,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_R870_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)

        if any(k in spec for k in ("albedo_tex", "normal_tex", "rough_tex")):
            uv_node = nt.nodes.new("ShaderNodeTexCoord")
            uv_node.location = (-780, -100)
            map_node = nt.nodes.new("ShaderNodeMapping")
            map_node.location = (-580, -100)
            nt.links.new(uv_node.outputs["UV"], map_node.inputs["Vector"])

            if "albedo_tex" in spec:
                tex_a = nt.nodes.new("ShaderNodeTexImage")
                tex_a.image = spec["albedo_tex"]
                tex_a.location = (-360, 220)
                nt.links.new(map_node.outputs["Vector"], tex_a.inputs["Vector"])
                nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Base Color"])

            if "normal_tex" in spec:
                tex_n = nt.nodes.new("ShaderNodeTexImage")
                tex_n.image = spec["normal_tex"]
                tex_n.location = (-360, -260)
                nmap = nt.nodes.new("ShaderNodeNormalMap")
                nmap.inputs["Strength"].default_value = spec.get("normal_strength", 0.3)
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


def assign_box_uvs(bm: Any, scale: float = 2.6) -> None:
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
    def __init__(self, base_mat: str, uv_scale: float = 2.6) -> None:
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

    def sphere(
        self,
        radius: float,
        pos: tuple[float, float, float],
        segments: int = 16,
        rings: int = 12,
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        bmesh.ops.create_uvsphere(sub, u_segments=segments, v_segments=rings, radius=radius)
        self._merge(sub, pos, (0.0, 0.0, 0.0), mat)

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
        steps = int(max(60, turns * 9))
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
    mat: str = "steel_blued",
) -> MeshBuilder:
    c = MeshBuilder(mat)
    c.box(sx, sy, sz, pos, rot, bevel=0.0, mat=mat)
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


# ==================== SCULPTURE DES 7 COMPOSANTS REMINGTON 870 ====================


def build_r870_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier acier massif usiné bronzé Remington 870 : sommet galbé fluide, fenêtre calibre 12 (MANIFOLD),
    auget élévateur chromé, 2 goupilles, pontet arrondi, sûreté bague rouge & levier déverrouilleur avant-gauche."""
    # 1) Boîtier acier massif à dos arrondi typique Remington 870 (X = -0.325 à +0.215, Y = +0.015 à +0.162) -> MANIFOLD !
    rec = MeshBuilder("steel_blued", uv_scale=3.6)
    def r870_section(x: float, y_top: float, y_bot: float, hz: float) -> list[tuple[float, float, float]]:
        return [
            (x, y_bot, -hz),
            (x, y_top - 0.044, -hz),
            (x, y_top - 0.016, -hz * 0.80),
            (x, y_top - 0.003, -hz * 0.42),
            (x, y_top, 0.0),
            (x, y_top - 0.003, hz * 0.42),
            (x, y_top - 0.016, hz * 0.80),
            (x, y_top - 0.044, hz),
            (x, y_bot, hz),
        ]

    # Transition arrière fuyante emblématique du boîtier Remington 870 vers la crosse en noyer !
    rec.loft_rings(
        [
            r870_section(-0.330, 0.130, 0.018, 0.039),
            r870_section(-0.240, 0.160, 0.018, 0.042),
            r870_section(0.215, 0.162, 0.018, 0.042),
        ],
        closed_caps=True,
        mat="steel_blued",
    )
    obj = rec.to_object("r870_boitier", mats, col)

    # Découpes MANIFOLD : cavité culasse, grande fenêtre d'éjection calibre 12 droite (+Z) & puits de chargement inférieur !
    apply_boolean_cut_list(
        obj,
        [
            _cut_box(0.510, 0.112, 0.056, (-0.040, 0.092, 0.0), mat="bore_dark"),
            # Fenêtre d'éjection droite (+Z) aux coins adoucis laissant briller la culasse chromée Wingmaster !
            _cut_box(0.188, 0.054, 0.056, (0.042, 0.106, 0.034), mat="steel_blued"),
            # Puits de chargement inférieur (laisse voir l'auget élévateur chromé)
            _cut_box(0.210, 0.042, 0.048, (0.048, 0.020, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Auget élévateur chromé, 2 goupilles de platine, pontet classique, détente, sûreté bague rouge & déverrouilleur !
    det = MeshBuilder("steel_dark", uv_scale=4.5)

    # Auget élévateur chromé visible sous le boîtier
    det.box(0.185, 0.010, 0.040, (0.045, 0.026, 0.0), (0.0, 0.0, 0.05), bevel=0.002, mat="steel_chrome")

    # 2 grosses goupilles latérales de maintien de la platine détente (signature immédiate du Remington 870 !)
    for px in (-0.215, -0.055):
        det.cylinder(0.0085, 0.0085, 0.088, 16, "z", (px, 0.044, 0.0), mat="steel_dark")

    # Pontet classique arrondi + queue de détente + sûreté arrière + levier déverrouilleur de pompe avant-gauche (-Z) !
    det.profile_xy(
        [
            (-0.290, 0.020),
            (-0.268, -0.066),
            (-0.082, -0.066),
            (-0.058, 0.020),
            (-0.074, 0.020),
            (-0.096, -0.052),
            (-0.252, -0.052),
            (-0.272, 0.020),
        ],
        thickness=0.034,
        bevel=0.003,
        mat="steel_dark",
    )
    det.profile_xy(
        [(-0.192, 0.022), (-0.172, 0.022), (-0.182, -0.018), (-0.165, -0.044), (-0.180, -0.046), (-0.198, -0.016)],
        thickness=0.014,
        bevel=0.0018,
        mat="steel_blued",
    )
    # Bouton de sûreté transversale derrière le pontet (affleurant) + bague rouge
    det.cylinder(0.0072, 0.0072, 0.040, 14, "z", (-0.260, -0.018, 0.0), mat="steel_dark")
    det.cylinder(0.0078, 0.0078, 0.005, 14, "z", (-0.260, -0.018, -0.018), mat="safety_red")
    # Levier déverrouilleur de pompe (Action Bar Lock) avant-gauche devant le pontet (-Z)
    det.profile_xy(
        [(-0.064, 0.018), (-0.048, 0.018), (-0.045, -0.028), (-0.062, -0.030)],
        thickness=0.010,
        z_center=-0.022,
        bevel=0.0015,
        mat="steel_chrome",
    )

    det_obj = det.to_object("__r870_boitier_det", mats, col)
    return _join_into(obj, [det_obj])


def build_r870_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Bloc culasse en acier chromé poli miroir Wingmaster + verrou supérieur basculant + glissière d'action."""
    mb = MeshBuilder("steel_chrome", uv_scale=5.0)
    # Bloc culasse chromé poli visible dans la fenêtre d'éjection (X = -0.08 à +0.13, Y = +0.108)
    mb.box(0.215, 0.052, 0.050, (0.025, 0.108, 0.0), bevel=0.006, segments=2, mat="steel_chrome")
    # VERROU SUPÉRIEUR BASCULANT (signature mécanique Remington 870 se verrouillant dans l'extension de canon !)
    mb.profile_xy(
        [(0.005, 0.128), (0.088, 0.128), (0.095, 0.148), (0.018, 0.146)],
        thickness=0.028,
        bevel=0.0025,
        mat="steel_dark",
    )
    # Glissière inférieure (slide block) couplée aux 2 tringles parallèles de la pompe
    mb.box(0.145, 0.026, 0.052, (0.035, 0.072, 0.0), bevel=0.003, mat="steel_dark")
    # Griffe d'extracteur latérale droite
    mb.box(0.056, 0.014, 0.010, (0.105, 0.108, 0.026), bevel=0.0015, mat="steel_dark")
    return mb.to_object("r870_culasse", mats, col)


def build_r870_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur axial en acier trempé poli + ressort de rappel."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    mb.cylinder(0.0028, 0.0050, 0.044, 14, "x", (0.118, 0.108, 0.0), mat="steel_chrome")
    mb.cylinder(0.0055, 0.0055, 0.165, 14, "x", (0.018, 0.108, 0.0), mat="steel_chrome")
    mb.spring(0.0080, 0.0018, 0.095, turns=14.0, axis="x", pos=(0.022, 0.108, 0.0), mat="steel_spring")
    return mb.to_object("r870_percuteur", mats, col)


def build_r870_pompe(mats: dict[str, Any], col: Any) -> Any:
    """Pompe coulissante emblématique 'corncob' en noyer américain huilé à 8 gorges tournées + DOUBLE TRINGLE acier."""
    mb = MeshBuilder("wood_walnut", uv_scale=2.4)

    # 1) FÛT COULISSANT 'CORNCOB' EN NOYER AMÉRICAIN (X = +0.34 à +0.76, axe Y = +0.056) !
    # Profil révolutionné à 8 GORGES CIRCONFÉRENTIELLES TOURNÉES emblématiques du Remington 870 Police / Wingmaster !
    rings = []
    segs = 28
    # Génère un profil fluide avec bourrelet central et 8 anneaux/gorges sculptées en relief !
    x_pts = np.linspace(0.345, 0.765, 42)
    for x in x_pts:
        t = (x - 0.345) / (0.765 - 0.345)
        # Enveloppe fuseau douce du garde-main bois
        r_base = 0.036 + 0.012 * math.sin(math.pi * t) ** 0.72
        # 8 gorges circonférentielles 'corncob' sur la partie centrale (t ∈ [0.12, 0.88])
        if 0.12 <= t <= 0.88:
            u = (t - 0.12) / 0.76
            groove = -0.0038 * (0.5 - 0.5 * math.cos(2.0 * math.pi * 8.0 * u))
        else:
            groove = 0.0
        r = r_base + groove
        ring = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            # Aplatissement subtil sur le dessus pour épouser le canon sans interférence
            ry = r * (0.86 if math.cos(th) > 0.25 else 1.0)
            ring.append((float(x), 0.056 + ry * math.cos(th), r * math.sin(th)))
        rings.append(ring)
    mb.loft_rings(rings, closed_caps=True, mat="wood_walnut", uv_scale=2.4)

    # Tube acier interne de pompe + bague frontale crantée
    mb.hollow_tube(0.030, 0.0255, 0.440, 24, "x", (0.555, 0.056, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
    mb.cylinder(0.033, 0.033, 0.018, 24, "x", (0.772, 0.056, 0.0), mat="steel_dark")

    # 2) DOUBLE TRINGLE D'ARMEMENT PARALLÈLE EMBLÉMATIQUE DU REMINGTON 870 (Z = ±0.030, X = +0.02 à +0.36) !
    for side in (-1.0, 1.0):
        mb.box(0.360, 0.016, 0.006, (0.185, 0.068, side * 0.030), bevel=0.001, mat="steel_dark")

    return mb.to_object("r870_pompe", mats, col)


def build_r870_canon_mag(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd bronzé 508 mm (calibre 12, âme 18,5 mm) à guidon boule laiton sur rampe, bague soudée
    et tube magasin prolongé 7 coups avec collier de maintien & bouchon moleté."""
    mb = MeshBuilder("steel_blued", uv_scale=3.6)

    # 1) Canon bronzé 508 mm (X = +0.20 à +1.28, axe Y = +0.112, âme calibre 12 = 18,5 mm)
    mb.hollow_tube(0.0268, 0.0195, 1.080, 36, "x", (0.740, 0.112, 0.0), crown=0.004, mat_outer="steel_blued", mat_inner="bore_dark")
    # Renfort de chambre conique arrière
    mb.cylinder(0.0275, 0.0320, 0.145, 32, "x", (0.272, 0.112, 0.0), mat="steel_blued")

    # 2) Bague de guidage soudée sous le canon (X = +0.865) + collier de rallonge de tube magasin (X = +1.135)
    mb.box(0.034, 0.056, 0.028, (0.865, 0.084, 0.0), bevel=0.003, mat="steel_blued")
    mb.hollow_tube(0.030, 0.0245, 0.034, 28, "x", (0.865, 0.056, 0.0), mat_outer="steel_blued", mat_inner="bore_dark")
    # Collier frontal tactique de rallonge 7 coups avec vis de serrage & anneau bretelle
    mb.box(0.038, 0.098, 0.036, (1.135, 0.084, 0.0), bevel=0.004, mat="steel_dark")
    mb.cylinder(0.007, 0.007, 0.044, 14, "z", (1.135, 0.084, 0.0), mat="steel_chrome")
    mb.cylinder(0.011, 0.011, 0.010, 14, "z", (1.135, 0.056, -0.026), mat="steel_dark")

    # 3) ORGANES DE VISÉE CLASSIQUES REMINGTON 870 : hausse arrière basse + RAMPE & BOULE LAITON POLI À LA BOUCHE !
    mb.box(0.048, 0.014, 0.022, (0.340, 0.144, 0.0), bevel=0.002, mat="steel_dark")
    mb.profile_xy(
        [(1.195, 0.136), (1.258, 0.136), (1.255, 0.156), (1.236, 0.156)],
        thickness=0.014,
        bevel=0.002,
        mat="steel_blued",
    )
    mb.sphere(0.0072, (1.246, 0.162, 0.0), segments=16, rings=12, mat="brass")

    # 4) TUBE MAGASIN ACIER BRONZÉ 7 COUPS SOUS LE CANON (X = +0.215 à +1.215, axe Y = +0.056) + bouchon moleté !
    mb.hollow_tube(0.0245, 0.0205, 1.000, 32, "x", (0.715, 0.056, 0.0), mat_outer="steel_blued", mat_inner="bore_dark")
    mb.cylinder(0.0275, 0.0265, 0.048, 28, "x", (1.235, 0.056, 0.0), mat="steel_dark")

    return mb.to_object("r870_canon_mag", mats, col)


def build_r870_ressort_mag(mats: dict[str, Any], col: Any) -> Any:
    """Long ressort hélicoïdal de tube magasin + godet élévateur orange haute visibilité + 2 cartouches 12/76 rouge/laiton."""
    mb = MeshBuilder("steel_spring", uv_scale=6.0)
    # Long ressort de magasin (X = +0.52 à +1.18, Y = +0.056)
    mb.spring(0.0175, 0.0024, 0.650, turns=28.0, axis="x", pos=(0.850, 0.056, 0.0), mat="steel_spring")
    # Godet élévateur haute visibilité orange-vif poussant les cartouches vers l'auget
    mb.cylinder(0.0195, 0.0195, 0.036, 20, "x", (0.505, 0.056, 0.0), mat="follower_orange")
    # 2 cartouches calibre 12/76 rouge vif & culot haut laiton alignées derrière le godet !
    for cx in (0.285, 0.420):
        mb.cylinder(0.0195, 0.0195, 0.032, 20, "x", (cx - 0.042, 0.056, 0.0), mat="brass")
        mb.cylinder(0.0192, 0.0192, 0.088, 20, "x", (cx + 0.016, 0.056, 0.0), mat="shell_red")
    return mb.to_object("r870_ressort_mag", mats, col)


def build_r870_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse fixe ergonomique classique en noyer américain huilé à poignée demi-pistolet fluide,
    intercalaire blanc Remington, sabot caoutchouc terre-cuite ventilé (4 alvéoles) & grenadière arrière."""
    # 1) Crosse galbée monobloc en noyer américain (X = -1.045 à -0.320) — coupe profilée organique !
    # Sections ovales lissées le long de la crosse pour un galbe de vrai fusil de chasse/police en noyer !
    mb = MeshBuilder("wood_walnut", uv_scale=2.2)
    stations = [
        # (x, y_top, y_bot, rz)
        (-0.322, 0.128, 0.020, 0.038),  # raccord exact au boîtier
        (-0.385, 0.095, -0.012, 0.034), # col fin de poignée demi-pistolet
        (-0.465, 0.068, -0.062, 0.035), # paume / bec demi-pistolet
        (-0.545, 0.062, -0.072, 0.036), # creux sous poignée
        (-0.665, 0.070, -0.088, 0.037), # début du dos de crosse (comb)
        (-0.860, 0.055, -0.142, 0.038), # corps de crosse
        (-1.045, 0.038, -0.195, 0.039), # talon avant intercalaire blanc
    ]
    rings = []
    segs = 24
    for x, yt, yb, rz in stations:
        yc = (yt + yb) * 0.5
        ry = (yt - yb) * 0.5
        ring = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            ring.append((x, yc + ry * math.cos(th), rz * math.sin(th)))
        rings.append(ring)
    mb.loft_rings(rings, closed_caps=True, mat="wood_walnut", uv_scale=2.2)

    # 2) Intercalaire blanc signature Remington Wingmaster + sabot amortisseur caoutchouc terre-cuite ventilé !
    mb.box(0.010, 0.236, 0.078, (-1.050, -0.078, 0.0), (0.0, 0.0, 0.06), bevel=0.002, mat="spacer_white")
    obj_stock = mb.to_object("r870_crosse", mats, col)

    # Sabot caoutchouc terre-cuite classique percé de 4 alvéoles d'amortissement (MANIFOLD) !
    pad = MeshBuilder("pad_terracotta", uv_scale=4.0)
    pad.box(0.044, 0.238, 0.078, (-1.076, -0.078, 0.0), (0.0, 0.0, 0.06), bevel=0.008, segments=2, mat="pad_terracotta")
    obj_pad = pad.to_object("__r870_pad", mats, col)
    vent_cuts = [
        _cut_box(0.022, 0.022, 0.105, (-1.074, -0.155 + k * 0.050, 0.0), mat="pad_terracotta")
        for k in range(4)
    ]
    apply_boolean_cut_list(obj_pad, vent_cuts, mats, col, solver="MANIFOLD")

    # Grenadière arrière acier sous la crosse
    stud = MeshBuilder("steel_dark", uv_scale=5.0)
    stud.cylinder(0.007, 0.007, 0.022, 14, "y", (-0.945, -0.175, 0.0), mat="steel_dark")
    stud_obj = stud.to_object("__r870_stud", mats, col)

    return _join_into(obj_stock, [obj_pad, stud_obj])


BUILDERS = {
    "r870_boitier": build_r870_boitier,
    "r870_culasse": build_r870_culasse,
    "r870_percuteur": build_r870_percuteur,
    "r870_pompe": build_r870_pompe,
    "r870_canon_mag": build_r870_canon_mag,
    "r870_ressort_mag": build_r870_ressort_mag,
    "r870_crosse": build_r870_crosse,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("R870StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.5, -3.4, 2.6), (54, 0, 38), 500.0, 2.6, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.4, 1.4), (68, 0, -48), 220.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-0.9, 3.2, 2.2), (122, 0, -158), 360.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.1, -0.5, -2.2), (165, 0, 0), 85.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (crosse noyer + sabot terre-cuite, boîtier bronzé + culasse chromée, pompe corncob, tube 7 coups, boule laiton)
    aim_and_render("r870_hd_right.png", (0.55, 0.30, 4.25), (0.08, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète
    aim_and_render("r870_hd_left.png", (-0.55, 0.30, -4.25), (0.08, 0.02, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-droit (boîtier acier massif, culasse chromée Wingmaster, pompe corncob noyer 8 gorges & col de crosse)
    aim_and_render("r870_hd_detail.png", (0.95, 0.42, 1.55), (0.14, 0.08, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 7 pièces incluant double tringle d'action, culasse + verrou basculant, long ressort + cartouches 12/76 rouges)
    aim_and_render("r870_hd_exploded.png", (0.85, 0.42, 6.60), (0.18, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "remington-870"), None)
    if not arme:
        raise RuntimeError("Arme 'remington-870' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_remington-870")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 280.0
    ld.size = 2.6
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.5, -3.0, 2.6)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_remington-870", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "remington-870"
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
    print(f"[REMINGTON 870 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[REMINGTON 870 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
