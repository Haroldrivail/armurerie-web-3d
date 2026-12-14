#!/usr/bin/env python3
"""
Modélisation haute fidélité du SVD Dragunov (7,62×54 mm R — Izhmash) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Crosse squelette pouce-passant en bois de bouleau lamellé russe verni PBR (découpe thumbhole MANIFOLD),
  plaque de couche acier et appui-joue amovible rembourré en cuir brun avec pince métallique
- Garde-main deux coques en bois lamellé ventilé à 6 fentes d'aération par flanc (12 ouïes MANIFOLD)
  et colliers de retenue acier embouti avant/arrière
- Boîtier fraisé en acier avec poches d'allègement latérales, rail latéral queue d'aronde gauche,
  capot nervuré, sûreté courbe droite et hausse tangentielle graduée jusqu'à 1200 m
- Ensemble mobile acier chromé (transporteur + levier d'armement courbe + culasse 3 tenons + ressort)
  et percuteur flottant logé dans la tête de culasse
- Bloc détente amovible SVD extractible sans outil (pontet courbe + détente + platine interne)
- Canon long fin 620 mm avec bloc d'emprunt de gaz à régulateur 2 positions, porte-guidon à tunnel +
  tenon de baïonnette, et cache-flamme long Dragunov à 5 fentes longitudinales MANIFOLD
- Système à emprunt de gaz à piston court indépendant + tige-poussoir et ressort de rappel inox
- Lunette soviétique PSO-1 4×24 en alliage magnésium gris martelé déportée à gauche : montage latéral
  à levier, œilleton caoutchouc accordéon, pare-soleil, boîtier pile d'illumination et bloc réticule gravé
- Chargeur acier embouti 10 coups court nervuré (motif SVD) + 2 cartouches à bourrelet 7,62×54 mm R

Préserve à 100 % les 9 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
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
BLEND_PATH = ROOT / "blender" / "svd-dragunov.blend"
GLB_PATH = ROOT / "public" / "models" / "svd_dragunov.glb"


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
    """Génère les textures PBR packées : bouleau lamellé verni Izhmash, cuir appui-joue & acier/magnésium."""
    size = 256
    u = np.linspace(0.0, 1.0, size, endpoint=False)
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    # 1) Bois de bouleau lamellé russe verni (strates longitudinales droites et chaleureuses, faible ondulation)
    rng_w = np.random.default_rng(1963)
    fine_noise = rng_w.normal(0.0, 0.04, (size, size))
    warp = 0.015 * np.sin(2.0 * np.pi * uu * 2.0 + 0.6) + 0.008 * np.sin(2.0 * np.pi * uu * 5.0)
    lam = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 16.0 + warp * 1.4))
    grain = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 52.0 + warp * 2.0))
    wood_val = np.clip(0.58 * lam + 0.30 * grain + 0.12 + fine_noise, 0.0, 1.0)

    # Albedo bouleau lamellé ambré-acajou soviétique chaleureux (format linéaire pour sRGB packé)
    r_c = np.clip(0.18 + 0.28 * wood_val, 0.0, 1.0)
    g_c = np.clip(0.055 + 0.115 * (wood_val ** 1.15), 0.0, 1.0)
    b_c = np.clip(0.012 + 0.032 * (wood_val ** 1.30), 0.0, 1.0)
    wood_albedo = np.stack([r_c, g_c, b_c, np.ones_like(r_c)], axis=-1)

    wx = (np.roll(wood_val, -1, axis=1) - np.roll(wood_val, 1, axis=1)) * 0.45
    wy = (np.roll(wood_val, -1, axis=0) - np.roll(wood_val, 1, axis=0)) * 0.65
    wz = np.ones_like(wx)
    winv = 1.0 / np.sqrt(wx * wx + wy * wy + wz * wz)
    wood_norm = np.stack([0.5 - wx * winv * 0.5, 0.5 - wy * winv * 0.5, 0.5 + wz * winv * 0.5, np.ones_like(wx)], axis=-1)

    r_wood = np.clip(0.30 + 0.12 * (1.0 - wood_val), 0.22, 0.46)
    wood_rough = np.stack([r_wood, r_wood, r_wood, np.ones_like(r_wood)], axis=-1)

    # 2) Acier fraisé / peinture noire satinée Izhmash & alliage magnésium PSO-1 martelé
    rng_m = np.random.default_rng(762)
    grain_m = rng_m.normal(0.0, 0.26, (size, size))
    brush = np.sin(2.0 * np.pi * vv * 48.0) * 0.05
    h_met = grain_m + brush
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.42
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.42
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    # 3) Peinture martelée grise soviétique PSO-1
    hammer = (
        np.sin(2.0 * np.pi * uu * 18.0) * np.cos(2.0 * np.pi * vv * 18.0) * 0.35
        + rng_m.normal(0.0, 0.20, (size, size))
    )
    hx = (np.roll(hammer, -1, axis=1) - np.roll(hammer, 1, axis=1)) * 0.55
    hy = (np.roll(hammer, -1, axis=0) - np.roll(hammer, 1, axis=0)) * 0.55
    hz = np.ones_like(hx)
    hinv = 1.0 / np.sqrt(hx * hx + hy * hy + hz * hz)
    pso_norm = np.stack([0.5 - hx * hinv * 0.5, 0.5 - hy * hinv * 0.5, 0.5 + hz * hinv * 0.5, np.ones_like(hx)], axis=-1)

    return {
        "wood_albedo": _make_image("SVD_Birch_Albedo", wood_albedo, "sRGB"),
        "wood_normal": _make_image("SVD_Birch_Normal", wood_norm, "Non-Color"),
        "wood_rough": _make_image("SVD_Birch_Rough", wood_rough, "Non-Color"),
        "metal_normal": _make_image("SVD_Metal_Normal", met_norm, "Non-Color"),
        "pso_normal": _make_image("SVD_PSO_Normal", pso_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Bois de bouleau lamellé verni Izhmash (crosse squelette & garde-main ventilé)
        "wood_birch": {
            "color": (0.48, 0.24, 0.08, 1.0),
            "albedo_tex": textures["wood_albedo"],
            "metallic": 0.0,
            "roughness": 0.34,
            "coat": 0.32,
            "normal_tex": textures["wood_normal"],
            "normal_strength": 0.22,
            "rough_tex": textures["wood_rough"],
        },
        # Cuir rembourré brun foncé de l'appui-joue amovible SVD
        "leather_cheek": {
            "color": (0.095, 0.042, 0.018, 1.0),
            "metallic": 0.0,
            "roughness": 0.62,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        # Acier fraisé bronzé / émail noir Izhmash (boîtier, capot, canon, cache-flamme, chargeur)
        "steel_blued": {
            "color": (0.042, 0.046, 0.054, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        "steel_dark": {
            "color": (0.024, 0.027, 0.032, 1.0),
            "metallic": 0.88,
            "roughness": 0.38,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Acier chromé / inox brillant (transporteur SVD, culasse, piston court, percuteur)
        "steel_chrome": {
            "color": (0.64, 0.67, 0.72, 1.0),
            "metallic": 0.96,
            "roughness": 0.18,
            "coat": 0.14,
        },
        "steel_spring": {
            "color": (0.38, 0.42, 0.48, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Alliage magnésium gris martelé soviétique emblématique de la lunette PSO-1 !
        "pso_grey": {
            "color": (0.19, 0.205, 0.22, 1.0),
            "metallic": 0.76,
            "roughness": 0.38,
            "coat": 0.12,
            "normal_tex": textures["pso_normal"],
            "normal_strength": 0.20,
        },
        # Verre optique traité vert-saphir PSO-1
        "optic_glass": {
            "color": (0.04, 0.26, 0.38, 1.0),
            "metallic": 0.42,
            "roughness": 0.03,
            "coat": 1.0,
        },
        # Réticule illuminé gravé (lueur ambre-rouge soviétique)
        "reticle_glow": {
            "color": (0.92, 0.22, 0.06, 1.0),
            "metallic": 0.10,
            "roughness": 0.15,
            "coat": 0.40,
            "emissive": (0.95, 0.25, 0.05, 1.0),
            "emissive_strength": 0.85,
        },
        # Caoutchouc noir mat (œilleton accordéon PSO-1 & capuchon pile)
        "rubber_black": {
            "color": (0.015, 0.016, 0.019, 1.0),
            "metallic": 0.0,
            "roughness": 0.88,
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
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_SVD_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)
        if "emissive" in spec and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = spec["emissive"]
            bsdf.inputs["Emission Strength"].default_value = spec.get("emissive_strength", 0.5)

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
    mat: str = "wood_birch",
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


# ==================== SCULPTURE DES 9 COMPOSANTS SVD DRAGUNOV ====================


def build_svd_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier fraisé acier + crosse squelette bois lamellé russe à trou de pouce & appui-joue cuir + garde-main bois 12 ouïes."""
    # 1) CROSSE SQUELETTE EMBLÉMATIQUE DU SVD DRAGUNOV EN BOIS DE BOULEAU LAMELLÉ VERNI (X = -1.08 à -0.34) -> MANIFOLD !
    stock = MeshBuilder("wood_birch", uv_scale=2.2)
    stock.profile_xy(
        [
            (-1.075, 0.088),
            (-0.560, 0.088),
            (-0.425, 0.095),
            (-0.340, 0.095),
            (-0.340, 0.015),
            (-0.375, -0.020),
            (-0.430, -0.175),
            (-0.520, -0.188),
            (-0.585, -0.145),
            (-0.985, -0.175),
            (-1.075, -0.185),
        ],
        thickness=0.064,
        bevel=0.011,
        segments=2,
        mat="wood_birch",
    )
    obj_stock = stock.to_object("svd_boitier", mats, col)

    # GRAND ÉVIDEMENT SQUELETTE POUCE-PASSANT EMBLÉMATIQUE DU DRAGUNOV (MANIFOLD) !
    skel_cut = MeshBuilder("wood_birch")
    skel_cut.profile_xy(
        [
            (-0.975, 0.046),
            (-0.545, 0.048),
            (-0.478, 0.020),
            (-0.525, -0.118),
            (-0.625, -0.118),
            (-0.975, -0.135),
        ],
        thickness=0.120,
        bevel=0.0,
        mat="wood_birch",
    )
    apply_boolean_cut_list(obj_stock, [skel_cut], mats, col, solver="MANIFOLD", uv_scale=2.2)

    # 2) GARDE-MAIN BOIS LAMELLÉ VENTILÉ À 6 FENTES OBLIQUES PAR FLANC (X = +0.22 à +0.71, signature Dragunov !) -> MANIFOLD !
    hg = MeshBuilder("wood_birch", uv_scale=2.4)
    # Profil ovale effilé vers l'avant enveloppant proprement le canon et tout le piston court / ressort
    hg_rings = []
    for x, ry_top, ry_bot, rz in (
        (0.220, 0.178, 0.068, 0.042),
        (0.460, 0.175, 0.072, 0.039),
        (0.708, 0.170, 0.078, 0.035),
    ):
        yc = (ry_top + ry_bot) * 0.5
        ry = (ry_top - ry_bot) * 0.5
        ring = []
        for s in range(20):
            th = 2.0 * math.pi * s / 20
            ring.append((x, yc + ry * math.cos(th), rz * math.sin(th)))
        hg_rings.append(ring)
    hg.loft_rings(hg_rings, closed_caps=True, mat="wood_birch")
    obj_hg = hg.to_object("__svd_hg", mats, col)

    # Découpes MANIFOLD du garde-main : alésage interne canon/gaz + 6 FENTES D'AÉRATION OBLIQUES SUR CHAQUE FLANC !
    hg_cuts: list[MeshBuilder] = [
        _cut_cyl(0.024, 0.540, 20, "x", (0.465, 0.118, 0.0), mat="bore_dark"),
        _cut_cyl(0.014, 0.540, 16, "x", (0.465, 0.150, 0.0), mat="bore_dark"),
    ]
    for k in range(6):
        sx = 0.278 + k * 0.070
        hg_cuts.append(_cut_box(0.024, 0.044, 0.120, (sx, 0.124, 0.0), (0.0, 0.0, -0.22), mat="steel_dark"))

    apply_boolean_cut_list(obj_hg, hg_cuts, mats, col, solver="MANIFOLD", uv_scale=2.4)

    # 3) BOÎTIER FRAISÉ EN ACIER (X = -0.355 à +0.225, Y = +0.028 à +0.128) -> MANIFOLD !
    rec = MeshBuilder("steel_blued", uv_scale=3.6)
    rec.loft_rings(
        [
            rounded_rect_yz(-0.355, 0.028, 0.126, 0.036, 0.006),
            rounded_rect_yz(0.225, 0.028, 0.126, 0.036, 0.006),
        ],
        closed_caps=True,
        mat="steel_blued",
    )
    obj_rec = rec.to_object("__svd_rec", mats, col)

    apply_boolean_cut_list(
        obj_rec,
        [
            # Cavité interne de l'action & puits de chargeur 7.62×54mmR
            _cut_box(0.510, 0.072, 0.046, (-0.065, 0.095, 0.0), mat="bore_dark"),
            _cut_box(0.185, 0.095, 0.044, (0.072, 0.040, 0.0), mat="bore_dark"),
            # Longues poches d'allègement fraisées caractéristiques du boîtier SVD sur les 2 flancs !
            _cut_box(0.285, 0.028, 0.008, (-0.135, 0.074, 0.036), mat="steel_dark"),
            _cut_box(0.285, 0.028, 0.008, (-0.135, 0.074, -0.036), mat="steel_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 4) Capot nervuré amovible, appui-joue cuir brun + pince acier, rail latéral queue d'aronde gauche (-Z),
    #    sûreté courbe droite (+Z), hausse tangentielle 1200 m, colliers de garde-main & plaque de couche !
    det = MeshBuilder("steel_blued", uv_scale=4.2)

    # APPUI-JOUE AMOVIBLE REMBOURRÉ EN CUIR BRUN + PINCE MÉTALLIQUE NOIRE (signature absolue du Dragunov !)
    det.cylinder(0.036, 0.036, 0.300, 20, "x", (-0.775, 0.104, 0.0), mat="leather_cheek")
    det.box(0.305, 0.024, 0.074, (-0.775, 0.096, 0.0), bevel=0.008, segments=2, mat="leather_cheek")
    # Pince de serrage métallique en U sous le dos de crosse
    det.box(0.056, 0.036, 0.072, (-0.775, 0.066, 0.0), bevel=0.003, mat="steel_dark")
    det.cylinder(0.011, 0.011, 0.014, 14, "z", (-0.775, 0.062, 0.039), mat="steel_blued")

    # Plaque de couche acier striée + passant de bretelle arrière
    det.box(0.018, 0.278, 0.066, (-1.084, -0.048, 0.0), bevel=0.004, mat="steel_dark")
    det.box(0.022, 0.036, 0.014, (-1.030, -0.192, 0.0), bevel=0.002, mat="steel_dark")

    # CAPOT SUPÉRIEUR VOÛTÉ NERVURÉ AMOVIBLE DU SVD (X = -0.355 à +0.105)
    # Partie arrière fermée couvrant le ressort récupérateur (X = -0.355 à -0.095), partie avant dégagée pour l'éjection (+Z) !
    cap_back = []
    for x in (-0.355, -0.095):
        cap_back.append(
            [
                (x, 0.116, -0.034),
                (x, 0.158, -0.028),
                (x, 0.170, -0.012),
                (x, 0.170, 0.012),
                (x, 0.158, 0.028),
                (x, 0.116, 0.034),
            ]
        )
    det.loft_rings(cap_back, closed_caps=True, mat="steel_blued")
    cap_front = []
    for x in (-0.095, 0.105):
        cap_front.append(
            [
                (x, 0.116, -0.034),
                (x, 0.158, -0.028),
                (x, 0.170, -0.012),
                (x, 0.170, 0.012),
                (x, 0.158, 0.028),
                (x, 0.146, 0.034),  # dégagement fenêtre d'éjection droite !
            ]
        )
    det.loft_rings(cap_front, closed_caps=True, mat="steel_blued")
    # 2 nervures transversales d'emboutissage sur le capot + levier de verrouillage arrière droit
    for rx in (-0.275, -0.165):
        det.box(0.016, 0.054, 0.070, (rx, 0.146, 0.0), bevel=0.003, mat="steel_blued")
    det.cylinder(0.010, 0.010, 0.014, 14, "z", (-0.325, 0.102, 0.039), mat="steel_dark")

    # RAIL LATÉRAL QUEUE D'ARONDE SOVIÉTIQUE CÔTÉ GAUCHE (-Z) POUR LA LUNETTE PSO-1 !
    det.box(0.245, 0.032, 0.014, (-0.115, 0.095, -0.041), bevel=0.002, mat="steel_dark")
    det.box(0.245, 0.018, 0.008, (-0.115, 0.095, -0.048), bevel=0.001, mat="steel_blued")

    # SÛRETÉ LATÉRALE COURBE DROITE (+Z) EMBLÉMATIQUE DU SVD (levier embouti pivotant)
    det.cylinder(0.010, 0.010, 0.012, 14, "z", (-0.270, 0.068, 0.038), mat="steel_dark")
    det.profile_xy(
        [(-0.275, 0.062), (-0.085, 0.072), (-0.078, 0.092), (-0.275, 0.076)],
        thickness=0.007,
        z_center=0.041,
        bevel=0.0015,
        mat="steel_blued",
    )
    det.box(0.028, 0.014, 0.022, (-0.092, 0.084, 0.048), bevel=0.002, mat="steel_dark")

    # BLOC DE HAUSSE TANGENTIELLE (X = +0.105 à +0.225) + planchette graduée 1200 m
    det.box(0.125, 0.058, 0.058, (0.165, 0.144, 0.0), bevel=0.004, mat="steel_blued")
    det.box(0.115, 0.014, 0.026, (0.160, 0.176, 0.0), (0.0, 0.0, 0.05), bevel=0.002, mat="steel_dark")
    det.box(0.022, 0.018, 0.034, (0.175, 0.179, 0.0), bevel=0.0015, mat="steel_chrome")

    # Colliers de retenue acier embouti avant & arrière du garde-main bois + levier de chargeur
    det.box(0.022, 0.106, 0.088, (0.222, 0.118, 0.0), bevel=0.003, mat="steel_dark")
    det.box(0.026, 0.092, 0.074, (0.712, 0.120, 0.0), bevel=0.003, mat="steel_dark")
    # Passant de bretelle avant sous le collier de garde-main
    det.box(0.020, 0.026, 0.014, (0.712, 0.068, 0.0), bevel=0.002, mat="steel_dark")
    # Levier palette de chargeur juste devant le pontet
    det.profile_xy(
        [(-0.042, 0.026), (-0.024, 0.026), (-0.018, -0.045), (-0.038, -0.048)],
        thickness=0.024,
        bevel=0.002,
        mat="steel_dark",
    )

    det_obj = det.to_object("__svd_boitier_det", mats, col)
    return _join_into(obj_stock, [obj_hg, obj_rec, det_obj])


def build_svd_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Culasse rotative à 3 tenons & transporteur en acier chromé + levier d'armement courbe droit + ressort récupérateur."""
    mb = MeshBuilder("steel_chrome", uv_scale=5.0)
    # Corps du transporteur chromé visible dans la fenêtre d'éjection droite (X = -0.16 à +0.11, Y = +0.118)
    mb.box(0.275, 0.044, 0.044, (-0.025, 0.124, 0.006), bevel=0.004, mat="steel_chrome")
    # Tête de culasse rotative à 3 tenons à l'avant du transporteur (X = +0.10 à +0.20)
    mb.cylinder(0.018, 0.018, 0.095, 24, "x", (0.145, 0.118, 0.0), mat="steel_chrome")
    for k in range(3):
        ang = 2.0 * math.pi * k / 3 + math.pi / 6
        ly = 0.118 + 0.019 * math.cos(ang)
        lz = 0.019 * math.sin(ang)
        mb.box(0.024, 0.013, 0.012, (0.180, ly, lz), (ang, 0.0, 0.0), bevel=0.0015, mat="steel_chrome")

    # LEVIER D'ARMEMENT COURBE RELEVÉ VERS LE HAUT CÔTÉ DROIT (+Z) — signature Dragunov !
    mb.loft_rings(
        [
            [(-0.025, 0.114, 0.026), (0.005, 0.114, 0.026), (0.005, 0.132, 0.026), (-0.025, 0.132, 0.026)],
            [(-0.020, 0.116, 0.068), (0.004, 0.116, 0.068), (0.004, 0.132, 0.068), (-0.020, 0.132, 0.068)],
            [(-0.015, 0.135, 0.094), (0.005, 0.135, 0.094), (0.005, 0.150, 0.094), (-0.015, 0.150, 0.094)],
        ],
        closed_caps=True,
        mat="steel_chrome",
    )

    # Tige-guide & ressort récupérateur hélicoïdal arrière bien logés sous le capot fermé (X = -0.34 à -0.15)
    mb.cylinder(0.0045, 0.0045, 0.195, 12, "x", (-0.245, 0.124, -0.004), mat="steel_dark")
    mb.spring(0.0085, 0.0022, 0.185, turns=16.0, axis="x", pos=(-0.245, 0.124, -0.004), mat="steel_spring")
    return mb.to_object("svd_ensemble_mobile", mats, col)


def build_svd_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur flottant en acier trempé logé axialement dans la tête de culasse 3 tenons."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    mb.cylinder(0.0026, 0.0048, 0.042, 14, "x", (0.176, 0.118, 0.0), mat="steel_chrome")
    mb.cylinder(0.0052, 0.0052, 0.135, 14, "x", (0.088, 0.118, 0.0), mat="steel_chrome")
    mb.cylinder(0.0080, 0.0080, 0.018, 16, "x", (0.016, 0.118, 0.0), mat="steel_dark")
    return mb.to_object("svd_percuteur", mats, col)


def build_svd_detente(mats: dict[str, Any], col: Any) -> Any:
    """Bloc détente amovible SVD extractible sans outil (platine usinée + pontet courbe + queue de détente)."""
    mb = MeshBuilder("steel_dark", uv_scale=5.0)
    # Boîtier de platine amovible logé sous le boîtier (X = -0.32 à -0.05, Y = +0.022 à +0.064)
    mb.box(0.245, 0.040, 0.036, (-0.190, 0.044, 0.0), bevel=0.003, mat="steel_dark")
    # Chien interne profilé + ressort de marteau visible en vue éclatée
    mb.profile_xy(
        [(-0.155, 0.056), (-0.122, 0.056), (-0.115, 0.095), (-0.145, 0.098)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_chrome",
    )
    # Pontet courbe élégant du SVD (X = -0.315 à -0.068)
    mb.profile_xy(
        [
            (-0.315, 0.028),
            (-0.292, -0.052),
            (-0.088, -0.052),
            (-0.062, 0.028),
            (-0.078, 0.028),
            (-0.100, -0.038),
            (-0.278, -0.038),
            (-0.298, 0.028),
        ],
        thickness=0.030,
        bevel=0.0025,
        mat="steel_blued",
    )
    # Queue de détente fine et courbe
    mb.profile_xy(
        [(-0.210, 0.032), (-0.190, 0.032), (-0.200, -0.008), (-0.184, -0.034), (-0.198, -0.036), (-0.216, -0.006)],
        thickness=0.014,
        bevel=0.0018,
        mat="steel_chrome",
    )
    return mb.to_object("svd_detente", mats, col)


def build_svd_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon long fin 620 mm (7,62×54 mm R), bloc gaz à régulateur 2 positions, porte-guidon à tunnel, tenon baïonnette & cache-flamme 5 fentes MANIFOLD."""
    # 1) Canon long fin continu conique (X = +0.205 à +1.210, axe Y = +0.118)
    mb = MeshBuilder("steel_blued", uv_scale=3.8)
    sub = bmesh.new()
    segments = 36
    r_in = 0.0092
    stations = [
        (0.205, 0.0245),
        (0.320, 0.0220),
        (0.740, 0.0185),
        (1.210, 0.0165),
    ]
    out_rings = []
    for x, r_out in stations:
        ring = []
        for s in range(segments):
            th = 2.0 * math.pi * s / segments
            ring.append(sub.verts.new((x, 0.118 + r_out * math.cos(th), r_out * math.sin(th))))
        out_rings.append(ring)

    in_back, in_front = [], []
    for s in range(segments):
        th = 2.0 * math.pi * s / segments
        ct, st = math.cos(th), math.sin(th)
        in_back.append(sub.verts.new((stations[0][0], 0.118 + r_in * ct, r_in * st)))
        in_front.append(sub.verts.new((stations[-1][0], 0.118 + r_in * ct, r_in * st)))

    mi_out = mb.mat_idx("steel_blued")
    mi_in = mb.mat_idx("bore_dark")
    for idx in range(len(out_rings) - 1):
        r0, r1 = out_rings[idx], out_rings[idx + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            sub.faces.new((r0[s], r1[s], r1[sn], r0[sn])).material_index = mi_out
    for s in range(segments):
        sn = (s + 1) % segments
        sub.faces.new((in_front[s], in_back[s], in_back[sn], in_front[sn])).material_index = mi_in
        sub.faces.new((out_rings[-1][s], in_front[s], in_front[sn], out_rings[-1][sn])).material_index = mi_out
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
    obj_bar = mb.to_object("svd_canon", mats, col)

    # 2) CACHE-FLAMME LONG EMBLÉMATIQUE DU SVD DRAGUNOV À 5 FENTES LONGITUDINALES USINÉES EN MANIFOLD (X = +1.200 à +1.365) !
    fh = MeshBuilder("steel_dark", uv_scale=5.0)
    fh.hollow_tube(0.0225, 0.0115, 0.165, 32, "x", (1.282, 0.118, 0.0), crown=0.004, mat_outer="steel_dark", mat_inner="bore_dark")
    obj_fh = fh.to_object("__svd_fh", mats, col)

    fh_cuts: list[MeshBuilder] = []
    for k in range(5):
        ang = 2.0 * math.pi * k / 5 + math.pi / 2
        sy = 0.118 + 0.018 * math.cos(ang)
        sz = 0.018 * math.sin(ang)
        fh_cuts.append(_cut_box(0.092, 0.018, 0.0085, (1.298, sy, sz), (ang, 0.0, 0.0), mat="bore_dark"))
    apply_boolean_cut_list(obj_fh, fh_cuts, mats, col, solver="MANIFOLD")

    # 3) Bloc d'emprunt de gaz à régulateur 2 positions (X = +0.745), tube de gaz court,
    #    tenon de baïonnette SVD (X = +1.10) & porte-guidon à tunnel circulaire (X = +1.19) !
    acc = MeshBuilder("steel_blued", uv_scale=4.5)
    # Bloc gaz droit du SVD juste devant le garde-main bois (aligné sur axe piston Y = +0.152)
    acc.box(0.054, 0.064, 0.036, (0.748, 0.134, 0.0), bevel=0.003, mat="steel_blued")
    acc.cylinder(0.0145, 0.0145, 0.048, 18, "x", (0.748, 0.152, 0.0), mat="steel_dark")
    # Bouchon régulateur de gaz 2 positions cranté à l'avant du bloc gaz
    acc.cylinder(0.0125, 0.0125, 0.026, 16, "x", (0.780, 0.152, 0.0), mat="steel_chrome")
    # Cylindre/tube de gaz enveloppant le piston court au-dessus du canon (X = +0.58 à +0.74)
    acc.hollow_tube(0.013, 0.0095, 0.155, 20, "x", (0.660, 0.152, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")

    # Tenon de baïonnette caractéristique sous le canon SVD (X = +1.105)
    acc.box(0.044, 0.028, 0.022, (1.105, 0.094, 0.0), bevel=0.002, mat="steel_dark")
    # Porte-guidon avant Dragunov + tunnel circulaire de protection + lame de guidon (X = +1.188)
    acc.profile_xy(
        [(1.158, 0.128), (1.216, 0.128), (1.206, 0.186), (1.174, 0.186)],
        thickness=0.024,
        bevel=0.002,
        mat="steel_blued",
    )
    acc.hollow_tube(0.020, 0.0155, 0.036, 24, "x", (1.190, 0.194, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
    acc.cylinder(0.0024, 0.0028, 0.024, 10, "y", (1.190, 0.190, 0.0), mat="steel_chrome")

    acc_obj = acc.to_object("__svd_barrel_acc", mats, col)
    return _join_into(obj_bar, [obj_fh, acc_obj])


def build_svd_piston(mats: dict[str, Any], col: Any) -> Any:
    """Piston à course courte inoxydable + tige-poussoir indépendante & ressort de rappel SVD (logé dans le garde-main)."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    # Tête de piston courte à gorges d'étanchéité (X = +0.635 à +0.735, Y = +0.152)
    mb.cylinder(0.0092, 0.0092, 0.088, 20, "x", (0.688, 0.152, 0.0), mat="steel_chrome")
    for gx in (0.712, 0.722):
        mb.cylinder(0.0080, 0.0080, 0.005, 20, "x", (gx, 0.152, 0.0), mat="steel_dark")
    # Tige-poussoir indépendante + ressort court de rappel (X = +0.195 à +0.635, entièrement dissimulé dans le garde-main)
    mb.cylinder(0.0046, 0.0046, 0.440, 14, "x", (0.415, 0.152, 0.0), mat="steel_chrome")
    mb.spring(0.0080, 0.0020, 0.245, turns=20.0, axis="x", pos=(0.400, 0.152, 0.0), mat="steel_spring")
    return mb.to_object("svd_piston", mats, col)


def build_svd_lunette(mats: dict[str, Any], col: Any) -> Any:
    """Lunette soviétique PSO-1 4×24 en alliage magnésium gris martelé déportée à gauche :
    montage queue d'aronde à levier, œilleton caoutchouc accordéon, pare-soleil, tambours & boîtier pile."""
    mb = MeshBuilder("pso_grey", uv_scale=4.5)
    # Déport latéral authentique vers la gauche (Z = -0.014, axe optique Y = +0.244)
    oz = -0.014
    oy = 0.244

    # 1) MONTAGE LATÉRAL QUEUE D'ARONDE GAUCHE (-Z) AJOURÉ EN ALLIAGE MAGNÉSIUM GRIS MARTELÉ !
    # Mâchoire serrée sur le rail latéral du boîtier (Z = -0.052, Y = +0.095) + levier de verrouillage noir
    mb.box(0.215, 0.044, 0.022, (-0.115, 0.096, -0.052), bevel=0.003, mat="pso_grey")
    mb.box(0.072, 0.014, 0.012, (-0.155, 0.078, -0.066), (0.0, 0.0, -0.18), bevel=0.002, mat="steel_dark")
    # 2 montants arqués fins (avant & arrière) + pont supérieur formant le montage latéral ajouré PSO-1 !
    for mx0, mx1 in ((-0.195, -0.150), (-0.080, -0.035)):
        mb.loft_rings(
            [
                [(mx0, 0.114, -0.062), (mx1, 0.114, -0.062), (mx1, 0.114, -0.042), (mx0, 0.114, -0.042)],
                [(mx0 + 0.008, 0.186, -0.056), (mx1 + 0.002, 0.186, -0.056), (mx1 + 0.002, 0.186, -0.036), (mx0 + 0.008, 0.186, -0.036)],
                [(mx0 + 0.014, 0.228, oz - 0.020), (mx1 - 0.004, 0.228, oz - 0.020), (mx1 - 0.004, 0.228, oz + 0.020), (mx0 + 0.014, 0.228, oz + 0.020)],
            ],
            closed_caps=True,
            mat="pso_grey",
        )
    # Traverses d'arche horizontales
    mb.box(0.145, 0.018, 0.042, (-0.115, 0.224, oz), bevel=0.003, mat="pso_grey")

    # 2) ŒILLETON CAOUTCHOUC NOIR ACCORDÉON EMBLÉMATIQUE DE LA PSO-1 (X = -0.585 à -0.405) !
    mb.hollow_tube(0.036, 0.030, 0.065, 28, "x", (-0.548, oy, oz), mat_outer="rubber_black", mat_inner="bore_dark")
    # 3 plis d'accordéon souple
    for k in range(3):
        mb.cylinder(0.032, 0.026, 0.026, 28, "x", (-0.502 + k * 0.028, oy, oz), mat="rubber_black")
    mb.cylinder(0.031, 0.031, 0.034, 28, "x", (-0.422, oy, oz), mat="rubber_black")

    # 3) CORPS MÉTALLIQUE GRIS MARTELÉ DE LA PSO-1 (X = -0.405 à +0.165)
    # Oculaire métal + cône + tube principal 26 mm + bloc central de tourelles + objectif 24 mm & pare-soleil coulissant
    mb.cylinder(0.030, 0.030, 0.088, 32, "x", (-0.362, oy, oz), mat="pso_grey")
    mb.cylinder(0.024, 0.030, 0.034, 32, "x", (-0.302, oy, oz), mat="pso_grey")
    mb.cylinder(0.024, 0.024, 0.305, 32, "x", (-0.135, oy, oz), mat="pso_grey")
    mb.box(0.068, 0.056, 0.056, (-0.115, oy, oz), bevel=0.007, mat="pso_grey")
    # Cloche objectif 24 mm + pare-soleil coulissant avant (X = +0.015 à +0.175)
    mb.cylinder(0.031, 0.024, 0.058, 32, "x", (0.045, oy, oz), mat="pso_grey")
    mb.hollow_tube(0.031, 0.0265, 0.112, 32, "x", (0.125, oy, oz), mat_outer="pso_grey", mat_inner="bore_dark")

    # 4) Tambours de réglage PSO-1 (élévation 1-10 sur le dessus, dérive à droite) + BOÎTIER PILE D'ILLUMINATION !
    mb.cylinder(0.022, 0.022, 0.028, 24, "y", (-0.115, oy + 0.038, oz), mat="steel_dark")
    mb.cylinder(0.023, 0.023, 0.006, 24, "y", (-0.115, oy + 0.046, oz), mat="steel_chrome")
    mb.cylinder(0.020, 0.020, 0.024, 24, "z", (-0.115, oy, oz + 0.036), mat="steel_dark")
    # Logement cylindrique incliné de pile AA + interrupteur capuchon caoutchouc sous le flanc gauche
    mb.cylinder(0.014, 0.014, 0.066, 18, "y", (-0.042, oy - 0.044, oz - 0.024), (0.28, 0.0, -0.15), mat="pso_grey")
    mb.cylinder(0.015, 0.015, 0.016, 18, "y", (-0.036, oy - 0.078, oz - 0.032), (0.28, 0.0, -0.15), mat="rubber_black")

    # 5) Lentilles optiques traitées multicouches saphir-émeraude
    mb.cylinder(0.026, 0.026, 0.008, 28, "x", (0.145, oy, oz), mat="optic_glass")
    mb.cylinder(0.026, 0.026, 0.008, 28, "x", (-0.402, oy, oz), mat="optic_glass")

    return mb.to_object("svd_lunette", mats, col)


def build_svd_reticule(mats: dict[str, Any], col: Any) -> Any:
    """Bloc réticule stadimétrique illuminé (verre gravé + bague laiton + diode d'illumination ambre-rouge)."""
    mb = MeshBuilder("brass", uv_scale=6.0)
    oz = -0.014
    oy = 0.244
    # Bague optique laiton interne + lentille gravée illuminée + culot d'ampoule
    mb.hollow_tube(0.021, 0.0165, 0.042, 24, "x", (-0.115, oy, oz), mat_outer="brass", mat_inner="bore_dark")
    mb.cylinder(0.016, 0.016, 0.004, 24, "x", (-0.115, oy, oz), mat="optic_glass")
    # Chevrons stadimétriques illuminés ambre-rouge au centre du réticule
    mb.box(0.005, 0.024, 0.002, (-0.112, oy, oz), mat="reticle_glow")
    mb.box(0.005, 0.002, 0.024, (-0.112, oy, oz), mat="reticle_glow")
    mb.cylinder(0.006, 0.006, 0.026, 14, "y", (-0.115, oy - 0.024, oz), mat="brass")
    return mb.to_object("svd_reticule", mats, col)


def build_svd_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur acier embouti 10 coups court nervuré (motif SVD) + 2 cartouches à bourrelet 7,62×54 mm R."""
    mb = MeshBuilder("steel_blued", uv_scale=4.5)
    # Silhouette courte et légèrement courbée emblématique du chargeur 10 coups SVD (X = -0.015 à +0.165, Y = -0.145 à +0.065)
    mb.profile_xy(
        [
            (-0.015, 0.065),
            (0.165, 0.065),
            (0.192, -0.132),
            (0.012, -0.152),
        ],
        thickness=0.040,
        bevel=0.003,
        segments=2,
        mat="steel_blued",
    )
    obj = mb.to_object("svd_chargeur", mats, col)

    # Évidement interne (MANIFOLD)
    apply_boolean_cut_list(
        obj,
        [_cut_box(0.158, 0.195, 0.028, (0.085, -0.032, 0.0), (0.0, 0.0, 0.12), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Motif gaufré / nervures embouties caractéristiques du chargeur SVD + talon + 2 cartouches 7,62×54mmR !
    acc = MeshBuilder("steel_dark", uv_scale=5.5)
    acc.box(0.195, 0.014, 0.048, (0.104, -0.146, 0.0), (0.0, 0.0, 0.11), bevel=0.0025, mat="steel_dark")
    for side in (-1.0, 1.0):
        # 2 nervures horizontales + 1 nervure diagonale embouties sur chaque flanc
        for ry in (-0.015, -0.085):
            acc.box(0.138, 0.012, 0.0045, (0.086, ry, side * 0.021), (0.0, 0.0, 0.10), bevel=0.001, mat="steel_blued")
        acc.box(0.014, 0.145, 0.0045, (0.088, -0.052, side * 0.021), (0.0, 0.0, 0.12), bevel=0.001, mat="steel_blued")

    # 2 cartouches 7,62×54 mm R à bourrelet (étui laiton + bourrelet arrière + ogive cuivre) !
    for z_off, y_off in ((-0.008, 0.052), (0.008, 0.060)):
        # Bourrelet arrière caractéristique du 7,62×54mmR
        acc.cylinder(0.0115, 0.0115, 0.006, 16, "x", (0.002, y_off, z_off), mat="brass")
        acc.cylinder(0.0098, 0.0108, 0.088, 16, "x", (0.050, y_off, z_off), mat="brass")
        acc.cylinder(0.0065, 0.0098, 0.018, 16, "x", (0.103, y_off, z_off), mat="brass")
        acc.cylinder(0.0020, 0.0065, 0.042, 16, "x", (0.133, y_off, z_off), mat="copper")

    acc_obj = acc.to_object("__svd_mag_acc", mats, col)
    return _join_into(obj, [acc_obj])


BUILDERS = {
    "svd_boitier": build_svd_boitier,
    "svd_ensemble_mobile": build_svd_ensemble_mobile,
    "svd_percuteur": build_svd_percuteur,
    "svd_detente": build_svd_detente,
    "svd_canon": build_svd_canon,
    "svd_piston": build_svd_piston,
    "svd_lunette": build_svd_lunette,
    "svd_reticule": build_svd_reticule,
    "svd_chargeur": build_svd_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("SVDStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.6, -3.4, 2.6), (54, 0, 38), 500.0, 2.6, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.8, -2.4, 1.3), (68, 0, -48), 220.0, 3.2, (0.80, 0.88, 1.0)),
        ("RimLight", (-1.0, 3.2, 2.2), (122, 0, -158), 360.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.6, -2.2), (165, 0, 0), 90.0, 3.2, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (crosse squelette bouleau + appui-joue cuir, garde-main 6 fentes, PSO-1 grise, canon long + cache-flamme 5 fentes)
    aim_and_render("svd_hd_right.png", (0.62, 0.34, 4.45), (0.14, 0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (montage latéral queue d'aronde PSO-1 + boîtier pile, crosse squelette, garde-main)
    aim_and_render("svd_hd_left.png", (-0.62, 0.34, -4.45), (0.14, 0.04, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-gauche (montage latéral PSO-1 gris martelé, œilleton accordéon, appui-joue cuir, garde-main 6 fentes & bloc gaz)
    aim_and_render("svd_hd_detail.png", (-1.15, 0.44, -1.85), (0.02, 0.14, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 9 pièces incluant PSO-1, bloc réticule illuminé, culasse 3 tenons, percuteur, bloc détente, piston court, cartouches 7.62×54mmR)
    aim_and_render("svd_hd_exploded.png", (0.95, 0.45, 7.20), (0.22, 0.06, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "svd-dragunov"), None)
    if not arme:
        raise RuntimeError("Arme 'svd-dragunov' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_svd-dragunov")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 280.0
    ld.size = 2.6
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.6, -3.0, 2.6)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_svd-dragunov", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "svd-dragunov"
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
    print(f"[SVD DRAGUNOV HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[SVD DRAGUNOV HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
