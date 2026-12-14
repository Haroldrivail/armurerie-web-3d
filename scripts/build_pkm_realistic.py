#!/usr/bin/env python3
"""
Modélisation haute fidélité de la PKM (7,62×54 mm R — Usine Degtiarev ZID) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier en acier embouti riveté (10 rivets latéraux) : couloir d'alimentation de bande CÔTÉ DROIT (+Z)
  authentique de la PKM, fenêtre d'éjection gauche (-Z), levier d'armement AK droit, poignée pistolet
  en bakélite rouge-brun russe, pontet + sûreté rotative gauche et long tube de gaz inférieur sous le canon
- Capot supérieur nervuré articulé (5 nervures transversales) avec hausse tangentielle russe graduée
  à 1500 m et plateau interne d'alimentation de bande continue
- Ensemble mobile à culasse ouverte (architecture Kalachnikov inversée) : porte-culasse forgé,
  griffe supérieure d'extraction à deux temps (spécifique au bourrelet 7,62×54 mm R), long piston de gaz
  inférieur chromé, ressort récupérateur et tête de culasse rotative à 2 tenons + percuteur (niveau 3)
- Canon lourd interchangeable 605 mm muni de sa célèbre POIGNÉE DE TRANSPORT EN BOIS/BAKÉLITE inclinée
  à gauche, bloc gaz à régulateur 3 positions, porte-guidon russe à oreilles protectrices,
  CACHE-FLAMME CONIQUE LONG À 4 FENTES MANIFOLD et bipied léger intégré fixé au tube de gaz
- Crosse squelette évidée emblématique en bois de bouleau lamellé russe verni PBR (découpe MANIFOLD),
  plaque de couche acier et appui-épaule métallique rabattable sur le dos
- Boîte à bande 100 coups en aluminium/acier embouti VERT OLIVE SOVIÉTIQUE nervurée sous le boîtier
  avec BANDE MÉTALLIQUE CONTINUE de 9 grosses cartouches à bourrelet 7,62×54 mm R montant en arche à droite (+Z) !

Préserve à 100 % les 8 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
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
BLEND_PATH = ROOT / "blender" / "pkm.blend"
GLB_PATH = ROOT / "public" / "models" / "pkm.glb"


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
    """Génère les textures PBR packées : bouleau lamellé russe verni, bakélite rouge-brun & acier ZID."""
    size = 256
    u = np.linspace(0.0, 1.0, size, endpoint=False)
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    # 1) Bois de bouleau lamellé russe verni (crosse squelette PKM & poignée de transport canon)
    rng_w = np.random.default_rng(1969)
    fine_noise = rng_w.normal(0.0, 0.04, (size, size))
    warp = 0.014 * np.sin(2.0 * np.pi * uu * 2.0 + 0.5) + 0.007 * np.sin(2.0 * np.pi * uu * 5.0)
    lam = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 15.0 + warp * 1.4))
    grain = 0.5 + 0.5 * np.sin(2.0 * np.pi * (vv * 48.0 + warp * 2.0))
    wood_val = np.clip(0.58 * lam + 0.30 * grain + 0.12 + fine_noise, 0.0, 1.0)

    r_c = np.clip(0.18 + 0.28 * wood_val, 0.0, 1.0)
    g_c = np.clip(0.055 + 0.115 * (wood_val ** 1.15), 0.0, 1.0)
    b_c = np.clip(0.012 + 0.032 * (wood_val ** 1.30), 0.0, 1.0)
    wood_albedo = np.stack([r_c, g_c, b_c, np.ones_like(r_c)], axis=-1)

    wx = (np.roll(wood_val, -1, axis=1) - np.roll(wood_val, 1, axis=1)) * 0.42
    wy = (np.roll(wood_val, -1, axis=0) - np.roll(wood_val, 1, axis=0)) * 0.62
    wz = np.ones_like(wx)
    winv = 1.0 / np.sqrt(wx * wx + wy * wy + wz * wz)
    wood_norm = np.stack([0.5 - wx * winv * 0.5, 0.5 - wy * winv * 0.5, 0.5 + wz * winv * 0.5, np.ones_like(wx)], axis=-1)

    r_wood = np.clip(0.30 + 0.12 * (1.0 - wood_val), 0.22, 0.46)
    wood_rough = np.stack([r_wood, r_wood, r_wood, np.ones_like(r_wood)], axis=-1)

    # 2) Acier embouti peint au four noir-gris soviétique ZID
    rng_m = np.random.default_rng(76254)
    h_met = rng_m.normal(0.0, 0.24, (size, size)) + np.sin(2.0 * np.pi * vv * 46.0) * 0.04
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.40
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.40
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "wood_albedo": _make_image("PKM_Birch_Albedo", wood_albedo, "sRGB"),
        "wood_normal": _make_image("PKM_Birch_Normal", wood_norm, "Non-Color"),
        "wood_rough": _make_image("PKM_Birch_Rough", wood_rough, "Non-Color"),
        "metal_normal": _make_image("PKM_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Bois de bouleau lamellé russe verni (crosse squelette PKM & poignée de transport canon !)
        "wood_birch": {
            "color": (0.48, 0.24, 0.08, 1.0),
            "albedo_tex": textures["wood_albedo"],
            "metallic": 0.0,
            "roughness": 0.34,
            "coat": 0.30,
            "normal_tex": textures["wood_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["wood_rough"],
        },
        # Bakélite soviétique AG-4S rouge-acajou profonde (poignée pistolet PKM)
        "bakelite": {
            "color": (0.135, 0.024, 0.011, 1.0),
            "metallic": 0.0,
            "roughness": 0.34,
            "coat": 0.28,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Acier embouti émail noir-anthracite soviétique ZID (boîtier, capot, canon, bipied)
        "steel_zid": {
            "color": (0.044, 0.048, 0.056, 1.0),
            "metallic": 0.86,
            "roughness": 0.38,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        "steel_dark": {
            "color": (0.024, 0.027, 0.032, 1.0),
            "metallic": 0.88,
            "roughness": 0.36,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Aluminium/acier peint VERT OLIVE SOVIÉTIQUE (boîte à bande 100 coups PKM !)
        "can_soviet_green": {
            "color": (0.048, 0.086, 0.038, 1.0),
            "metallic": 0.48,
            "roughness": 0.48,
            "coat": 0.06,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.18,
        },
        # Acier chromé / inox (piston long, tête de culasse 2 tenons, griffe d'extraction)
        "steel_chrome": {
            "color": (0.64, 0.68, 0.74, 1.0),
            "metallic": 0.96,
            "roughness": 0.18,
            "coat": 0.14,
        },
        "steel_bolt": {
            "color": (0.30, 0.33, 0.38, 1.0),
            "metallic": 0.92,
            "roughness": 0.26,
            "coat": 0.10,
        },
        "steel_spring": {
            "color": (0.40, 0.44, 0.50, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Cartouches à bourrelet 7,62×54 mm R laiton/cuivre sur la bande métallique continue !
        "brass": {
            "color": (0.76, 0.52, 0.11, 1.0),
            "metallic": 0.95,
            "roughness": 0.20,
            "coat": 0.12,
        },
        "copper": {
            "color": (0.66, 0.24, 0.08, 1.0),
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
        mat = bpy.data.materials.new(name=f"Mat_PKM_{key}")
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
    mat: str = "steel_zid",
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


# ==================== SCULPTURE DES 8 COMPOSANTS PKM ====================


def build_pkm_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier acier embouti riveté PKM (couloir de bande DROIT +Z, éjection GAUCHE -Z, 10 rivets,
    poignée bakélite rouge-brun, levier d'armement droit & long tube de gaz inférieur)."""
    # 1) Boîtier embouti rectangulaire riveté PKM (X = -0.36 à +0.34, Y = -0.01 à +0.165, largeur 0.102) -> MANIFOLD !
    rec = MeshBuilder("steel_zid", uv_scale=3.4)
    rec.box(0.700, 0.172, 0.102, (-0.010, 0.078, 0.0), bevel=0.006, segments=2, mat="steel_zid")
    obj = rec.to_object("pkm_boitier", mats, col)

    apply_boolean_cut_list(
        obj,
        [
            # Cavité interne de l'ensemble mobile à deux temps
            _cut_box(0.650, 0.130, 0.076, (-0.005, 0.096, 0.0), mat="bore_dark"),
            # Couloir d'entrée de bande continue CÔTÉ DROIT (+Z — signature authentique PKM !)
            _cut_box(0.195, 0.048, 0.056, (0.085, 0.138, 0.046), mat="steel_dark"),
            # Fenêtre d'éjection & sortie de bande CÔTÉ GAUCHE (-Z)
            _cut_box(0.185, 0.068, 0.056, (0.035, 0.095, -0.046), mat="steel_dark"),
            # Rainure du levier d'armement côté droit (+Z)
            _cut_box(0.320, 0.018, 0.048, (-0.155, 0.056, 0.046), mat="steel_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) 10 rivets emboutis, poignée pistolet bakélite rouge-brun russe, pontet + sûreté, levier d'armement droit,
    #    crochet de caissette & long tube de gaz inférieur sous le canon nu (signature silhouette PKM !)
    det = MeshBuilder("steel_dark", uv_scale=4.2)

    # 10 rivets d'assemblage caractéristiques du boîtier embouti PKM (5 par flanc)
    for side in (-1.0, 1.0):
        for rx, ry in ((-0.315, 0.035), (-0.315, 0.125), (-0.060, 0.025), (0.240, 0.035), (0.295, 0.125)):
            det.cylinder(0.0075, 0.0075, 0.008, 12, "z", (rx, ry, side * 0.053), mat="steel_dark")
        # Nervure emboutie d'allègement sur la partie arrière du boîtier
        det.box(0.245, 0.038, 0.006, (-0.175, 0.102, side * 0.052), bevel=0.0015, mat="steel_zid")

    # LONG TUBE DE GAZ SOUS LE CANON NU (X = +0.32 à +0.92, axe Y = +0.052 — la PKM n'a pas de garde-main bois !)
    det.hollow_tube(0.021, 0.0155, 0.600, 24, "x", (0.620, 0.052, 0.0), mat_outer="steel_zid", mat_inner="bore_dark")
    # Renfort nervuré avant du boîtier au raccord du canon & du tube de gaz
    det.box(0.068, 0.145, 0.078, (0.355, 0.088, 0.0), bevel=0.005, mat="steel_dark")

    # Levier d'armement AK droit (+Z) dans sa rainure avec pommeau ergonomique recourbé
    det.box(0.036, 0.015, 0.048, (-0.115, 0.056, 0.068), bevel=0.0025, mat="steel_dark")
    det.cylinder(0.0125, 0.0105, 0.048, 18, "z", (-0.122, 0.056, 0.098), (0.0, 0.16, 0.0), mat="steel_dark")
    det.cylinder(0.014, 0.012, 0.014, 18, "z", (-0.126, 0.056, 0.122), (0.0, 0.16, 0.0), mat="steel_zid")

    # Volet anti-poussière d'éjection côté gauche (-Z)
    det.box(0.195, 0.014, 0.012, (0.035, 0.132, -0.054), bevel=0.002, mat="steel_dark")

    # POIGNÉE PISTOLET BAKÉLITE ROUGE-ACAJOU RUSSE (galbée + virole acier supérieure + embase) + PONTET + DÉTENTE !
    det.box(0.106, 0.016, 0.064, (-0.284, -0.008, 0.0), bevel=0.003, mat="steel_dark")
    det.profile_xy(
        [
            (-0.334, -0.010),
            (-0.236, -0.010),
            (-0.258, -0.092),
            (-0.298, -0.236),
            (-0.394, -0.220),
            (-0.348, -0.084),
        ],
        thickness=0.062,
        bevel=0.015,
        segments=3,
        mat="bakelite",
    )
    det.box(0.090, 0.012, 0.052, (-0.346, -0.232, 0.0), (0.0, 0.0, -0.16), bevel=0.003, mat="steel_dark")
    det.profile_xy(
        [
            (-0.242, -0.006),
            (-0.224, -0.102),
            (-0.048, -0.102),
            (-0.028, -0.006),
            (-0.044, -0.006),
            (-0.060, -0.088),
            (-0.210, -0.088),
            (-0.226, -0.006),
        ],
        thickness=0.034,
        bevel=0.003,
        mat="steel_dark",
    )
    det.profile_xy(
        [(-0.148, -0.004), (-0.128, -0.004), (-0.138, -0.045), (-0.120, -0.074), (-0.136, -0.078), (-0.155, -0.042)],
        thickness=0.014,
        bevel=0.0018,
        mat="steel_zid",
    )
    # Levier de sûreté rotatif côté gauche (-Z) au-dessus de la poignée
    det.cylinder(0.010, 0.010, 0.012, 14, "z", (-0.235, 0.024, -0.054), mat="steel_dark")
    det.box(0.042, 0.014, 0.008, (-0.255, 0.024, -0.058), bevel=0.0015, mat="steel_dark")
    # Crochet d'accroche inférieur pour la boîte 100 coups
    det.box(0.165, 0.020, 0.068, (0.075, -0.016, 0.0), bevel=0.002, mat="steel_dark")

    det_obj = det.to_object("__pkm_boitier_det", mats, col)
    return _join_into(obj, [det_obj])


def build_pkm_capot(mats: dict[str, Any], col: Any) -> Any:
    """Capot d'alimentation supérieur nervuré articulé PKM (5 nervures), hausse tangentielle 1500 m & plateau de bande."""
    mb = MeshBuilder("steel_zid", uv_scale=3.8)
    # Coque supérieure articulée (X = -0.35 à +0.26, Y = +0.165 à +0.205)
    mb.box(0.610, 0.038, 0.104, (-0.045, 0.184, 0.0), bevel=0.007, segments=2, mat="steel_zid")
    # 5 NERVURES TRANSVERSALES EMBOUTIES EMBLÉMATIQUES DU CAPOT PKM !
    for k in range(5):
        rx = -0.220 + k * 0.095
        mb.box(0.018, 0.012, 0.108, (rx, 0.204, 0.0), bevel=0.003, mat="steel_zid")
    # Charnière frontale + bouton-poussoir arrière de verrouillage du capot
    mb.cylinder(0.013, 0.013, 0.114, 16, "z", (0.262, 0.172, 0.0), mat="steel_dark")
    mb.box(0.036, 0.028, 0.042, (-0.362, 0.178, 0.0), bevel=0.003, mat="steel_dark")

    # HAUSSE TANGENTIELLE HAUTE PKM GRADUÉE À 1500 m (X = -0.285, Y = +0.204..+0.262) !
    mb.box(0.115, 0.024, 0.052, (-0.275, 0.214, 0.0), bevel=0.003, mat="steel_dark")
    mb.box(0.108, 0.012, 0.030, (-0.270, 0.236, 0.0), (0.0, 0.0, 0.12), bevel=0.002, mat="steel_zid")
    # Curseur coulissant + molette latérale de dérive au vent
    mb.box(0.026, 0.022, 0.040, (-0.255, 0.242, 0.0), bevel=0.002, mat="steel_chrome")
    mb.cylinder(0.012, 0.012, 0.018, 16, "z", (-0.315, 0.244, 0.024), mat="steel_dark")

    # Plateau interne de guidage de la bande métallique continue (visible en vue éclatée !)
    mb.box(0.245, 0.012, 0.092, (0.085, 0.160, 0.0), bevel=0.002, mat="steel_dark")
    mb.box(0.042, 0.016, 0.048, (0.085, 0.152, 0.022), bevel=0.002, mat="steel_chrome")

    return mb.to_object("pkm_capot", mats, col)


def build_pkm_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Ensemble mobile PKM : porte-culasse forgé, GRIFFE SUPÉRIEURE D'EXTRACTION À DEUX TEMPS,
    long piston inférieur chromé & ressort récupérateur."""
    mb = MeshBuilder("steel_bolt", uv_scale=5.0)
    # Porte-culasse forgé (X = -0.26 à +0.14, Y = +0.088)
    mb.box(0.385, 0.062, 0.058, (-0.062, 0.088, 0.0), bevel=0.005, mat="steel_bolt")
    # GRIFFE SUPÉRIEURE D'EXTRACTION À DEUX TEMPS (arrache la cartouche 7,62×54mmR à bourrelet vers l'arrière !)
    mb.profile_xy(
        [(0.015, 0.118), (0.125, 0.118), (0.135, 0.148), (0.085, 0.148), (0.072, 0.132), (0.015, 0.132)],
        thickness=0.026,
        bevel=0.002,
        mat="steel_chrome",
    )
    # LONG PISTON DE GAZ INFÉRIEUR CHROMÉ (architecture AK inversée, X = +0.08 à +0.86, Y = +0.052) !
    mb.cylinder(0.011, 0.011, 0.760, 20, "x", (0.470, 0.052, 0.0), mat="steel_chrome")
    mb.cylinder(0.0145, 0.0145, 0.072, 22, "x", (0.835, 0.052, 0.0), mat="steel_chrome")
    # Tige-guide & gros ressort récupérateur arrière
    mb.cylinder(0.006, 0.006, 0.280, 14, "x", (-0.235, 0.095, 0.0), mat="steel_chrome")
    mb.spring(0.013, 0.0028, 0.260, turns=18.0, axis="x", pos=(-0.235, 0.095, 0.0), mat="steel_spring")
    return mb.to_object("pkm_ensemble_mobile", mats, col)


def build_pkm_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Tête de culasse rotative cémentée à 2 gros tenons symétriques (7,62×54 mm R) & percuteur intégré."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    mb.cylinder(0.021, 0.021, 0.098, 24, "x", (0.145, 0.118, 0.0), mat="steel_chrome")
    for side in (-1.0, 1.0):
        mb.box(0.028, 0.020, 0.015, (0.172, 0.118, side * 0.024), bevel=0.0018, mat="steel_chrome")
    # Percuteur axial intégré
    mb.cylinder(0.0032, 0.0052, 0.115, 14, "x", (0.118, 0.118, 0.0), mat="steel_dark")
    return mb.to_object("pkm_culasse", mats, col)


def build_pkm_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd interchangeable 605 mm, POIGNÉE DE TRANSPORT EN BOIS/BAKÉLITE inclinée à gauche,
    bloc gaz 3 positions, porte-guidon russe à oreilles & CACHE-FLAMME CONIQUE LONG À 4 FENTES MANIFOLD."""
    # 1) Canon lourd conique continu 605 mm (X = +0.20 à +1.29, axe Y = +0.118, alésage 7,62 mm)
    mb = MeshBuilder("steel_zid", uv_scale=3.6)
    sub = bmesh.new()
    segments = 36
    r_in = 0.0095
    stations = [
        (0.200, 0.0325),
        (0.420, 0.0305),
        (0.560, 0.0255),
        (0.950, 0.0235),
        (1.290, 0.0210),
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

    mi_out = mb.mat_idx("steel_zid")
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

    # 2) CÉLÈBRE POIGNÉE DE TRANSPORT DU CANON PKM (inclinée à gauche -Z juste devant le boîtier, manchon bois lamellé !)
    mb.cylinder(0.034, 0.034, 0.034, 24, "x", (0.395, 0.118, 0.0), mat="steel_dark")
    mb.box(0.022, 0.118, 0.016, (0.395, 0.175, -0.036), (-0.52, 0.0, 0.0), bevel=0.002, mat="steel_dark")
    mb.cylinder(0.010, 0.010, 0.195, 16, "x", (0.495, 0.225, -0.064), mat="steel_dark")
    mb.cylinder(0.020, 0.020, 0.155, 22, "x", (0.512, 0.225, -0.064), mat="wood_birch", uv_scale=3.2)

    # 3) BLOC GAZ + RÉGULATEUR 3 POSITIONS (X = +0.925) & PORTE-GUIDON RUSSE À OREILLES + TAMBOUR (X = +1.215) !
    mb.box(0.072, 0.118, 0.044, (0.925, 0.088, 0.0), bevel=0.004, mat="steel_dark")
    mb.cylinder(0.0185, 0.0185, 0.058, 18, "x", (0.970, 0.052, 0.0), mat="steel_chrome")
    mb.cylinder(0.022, 0.022, 0.016, 18, "x", (0.992, 0.052, 0.0), mat="steel_dark")
    # Porte-guidon PKM haut profilé avec tambour cylindrique de réglage en dérive & 2 oreilles protectrices
    mb.profile_xy(
        [(1.182, 0.130), (1.252, 0.130), (1.236, 0.232), (1.198, 0.232)],
        thickness=0.030,
        bevel=0.0035,
        mat="steel_dark",
    )
    mb.cylinder(0.014, 0.014, 0.042, 18, "z", (1.218, 0.230, 0.0), mat="steel_zid")
    for side in (-1.0, 1.0):
        mb.box(0.032, 0.048, 0.007, (1.218, 0.254, side * 0.016), bevel=0.0015, mat="steel_dark")
    mb.cylinder(0.0028, 0.0032, 0.034, 10, "y", (1.218, 0.252, 0.0), mat="steel_chrome")

    obj_bar = mb.to_object("pkm_canon", mats, col)

    # 4) CACHE-FLAMME CONIQUE LONG EMBLÉMATIQUE DE LA PKM À 4 FENTES LONGITUDINALES MANIFOLD (X = +1.285 à +1.445) !
    fh = MeshBuilder("steel_dark", uv_scale=5.0)
    fh.hollow_tube(0.0255, 0.0120, 0.165, 32, "x", (1.365, 0.118, 0.0), crown=0.005, mat_outer="steel_dark", mat_inner="bore_dark")
    obj_fh = fh.to_object("__pkm_fh", mats, col)
    fh_cuts = []
    for k in range(4):
        ang = 2.0 * math.pi * k / 4 + math.pi / 4
        sy = 0.118 + 0.020 * math.cos(ang)
        sz = 0.020 * math.sin(ang)
        fh_cuts.append(_cut_box(0.098, 0.022, 0.011, (1.372, sy, sz), (ang, 0.0, 0.0), mat="bore_dark"))
    apply_boolean_cut_list(obj_fh, fh_cuts, mats, col, solver="MANIFOLD")

    return _join_into(obj_bar, [obj_fh])


def build_pkm_bipied(mats: dict[str, Any], col: Any) -> Any:
    """Bipied léger intégré PKM fixé directement sur le tube de gaz inférieur : jambes embouties fines & patins courbes."""
    mb = MeshBuilder("steel_dark", uv_scale=4.5)
    # Collier fixé sur le tube de gaz devant le boîtier (X = +0.865, Y = +0.052)
    mb.hollow_tube(0.028, 0.021, 0.052, 24, "x", (0.865, 0.052, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
    mb.box(0.050, 0.040, 0.094, (0.865, 0.010, 0.0), bevel=0.003, mat="steel_zid")

    # 2 longues jambes embouties fines PKM déployées (±26° en Z, +10° vers l'avant) jusqu'au sol (Y = -0.36)
    for side in (-1.0, 1.0):
        rx = side * math.radians(-26.0)
        rz = math.radians(10.0)
        mb.cylinder(0.013, 0.013, 0.024, 16, "x", (0.865, -0.002, side * 0.048), mat="steel_dark")
        # Jambe emboutie en U caractéristique de la PKM (légère et longue)
        mb.box(0.022, 0.375, 0.016, (0.896, -0.175, side * 0.132), (rx, 0.0, rz), bevel=0.0025, mat="steel_dark")
        # Patins courbes emboutis PKM au sol
        fx, fy, fz = 0.930, -0.356, side * 0.214
        mb.box(0.072, 0.016, 0.052, (fx, fy, fz), bevel=0.003, mat="steel_dark")
        mb.box(0.012, 0.022, 0.050, (fx + 0.030, fy - 0.010, fz), (0.0, 0.0, 0.25), bevel=0.002, mat="steel_dark")

    return mb.to_object("pkm_bipied", mats, col)


def build_pkm_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse squelette évidée emblématique en bois de bouleau lamellé russe verni PBR (découpe MANIFOLD),
    plaque de couche acier & appui-épaule articulé rabattable sur le dos."""
    # 1) Crosse bois de bouleau lamellé PKM (X = -1.03 à -0.355) -> GRANDE DÉCOUPE SQUELETTE MANIFOLD !
    stock = MeshBuilder("wood_birch", uv_scale=2.2)
    stock.profile_xy(
        [
            (-1.020, 0.122),
            (-0.460, 0.122),
            (-0.355, 0.135),
            (-0.355, 0.015),
            (-0.455, -0.012),
            (-0.560, -0.088),
            (-0.985, -0.165),
            (-1.020, -0.165),
        ],
        thickness=0.068,
        bevel=0.011,
        segments=2,
        mat="wood_birch",
    )
    obj_st = stock.to_object("pkm_crosse", mats, col)

    # Grand évidement triangulaire-ovale emblématique de la crosse bois PKM (allègement + prise de main tir couché) !
    hole_cut = MeshBuilder("wood_birch")
    hole_cut.profile_xy(
        [
            (-0.925, 0.070),
            (-0.535, 0.078),
            (-0.505, 0.028),
            (-0.615, -0.052),
            (-0.925, -0.105),
        ],
        thickness=0.125,
        bevel=0.0,
        mat="wood_birch",
    )
    apply_boolean_cut_list(obj_st, [hole_cut], mats, col, solver="MANIFOLD", uv_scale=2.2)

    # 2) Plaque de couche acier, appui-épaule articulé métallique rabattable sur le dos & grenadière !
    det = MeshBuilder("steel_dark", uv_scale=4.5)
    det.box(0.020, 0.295, 0.070, (-1.030, -0.022, 0.0), bevel=0.004, mat="steel_dark")
    # Appui-épaule métallique rabattable sur le dos de la crosse PKM
    det.box(0.245, 0.014, 0.064, (-0.885, 0.134, 0.0), bevel=0.003, mat="steel_zid")
    det.cylinder(0.009, 0.009, 0.076, 14, "z", (-1.012, 0.126, 0.0), mat="steel_dark")
    # Grenadière arrière
    det.box(0.020, 0.032, 0.014, (-0.985, -0.178, 0.0), bevel=0.002, mat="steel_dark")

    det_obj = det.to_object("__pkm_crosse_det", mats, col)
    return _join_into(obj_st, [det_obj])


def build_pkm_boite(mats: dict[str, Any], col: Any) -> Any:
    """Boîte à bande 100 coups en aluminium/acier embouti VERT OLIVE SOVIÉTIQUE nervurée sous le boîtier
    + BANDE MÉTALLIQUE CONTINUE de 9 grosses cartouches à bourrelet 7,62×54 mm R montant en arche CÔTÉ DROIT (+Z) !"""
    mb = MeshBuilder("can_soviet_green", uv_scale=3.6)
    # 1) BOÎTE À BANDE 100 COUPS SOVIÉTIQUE VERT OLIVE (X = -0.04 à +0.24, Y = -0.25 à -0.015, Z = -0.068 à +0.118)
    mb.box(0.285, 0.230, 0.186, (0.100, -0.135, 0.025), bevel=0.010, segments=2, mat="can_soviet_green")
    # Couvercle supérieur articulé, goulotte de sortie de bande côté droit (+Z) & crochet d'accroche sous le boîtier
    mb.box(0.292, 0.022, 0.194, (0.100, -0.022, 0.025), bevel=0.004, mat="can_soviet_green")
    mb.box(0.185, 0.018, 0.032, (0.075, -0.010, 0.108), (0.18, 0.0, 0.0), bevel=0.0025, mat="steel_dark")
    mb.box(0.145, 0.022, 0.064, (0.075, -0.012, 0.0), bevel=0.002, mat="steel_dark")
    # Verrou avant de couvercle & poignée filaire repliée sur la face avant
    mb.box(0.016, 0.042, 0.036, (0.246, -0.042, 0.025), bevel=0.002, mat="steel_dark")
    mb.box(0.014, 0.048, 0.032, (-0.046, -0.042, 0.025), bevel=0.002, mat="steel_dark")

    # 3 grandes nervures horizontales d'emboutissage sur les flancs de la boîte soviétique PKM !
    for side in (-1.0, 1.0):
        for k in range(3):
            ry = -0.195 + k * 0.056
            mb.box(0.235, 0.016, 0.008, (0.100, ry, 0.025 + side * 0.095), bevel=0.002, mat="can_soviet_green")

    # 2) BANDE MÉTALLIQUE CONTINUE SPECTACULAIRE DE 9 GROSSES CARTOUCHES À BOURRELET 7,62×54 mm R MONTANT À DROITE (+Z) !
    # Courbe fluide sortant proprement de la goulotte droite (Y = -0.004, Z = +0.106) vers le couloir droit (Y = +0.138, Z = +0.044) !
    n_rds = 9
    for k in range(n_rds):
        t = k / (n_rds - 1)
        cy = -0.004 + t * 0.142
        cz = 0.106 + 0.022 * math.sin(math.pi * t) - t * 0.062
        rot_x = math.radians(16.0 - 34.0 * t)
        # Grosse cartouche russe 7,62×54 mm R (bourrelet arrière + étui laiton + collet + longue ogive cuivre !)
        mb.cylinder(0.0112, 0.0112, 0.006, 14, "x", (0.004, cy, cz), (rot_x, 0.0, 0.0), mat="brass")
        mb.cylinder(0.0094, 0.0105, 0.092, 14, "x", (0.054, cy, cz), (rot_x, 0.0, 0.0), mat="brass")
        mb.cylinder(0.0064, 0.0094, 0.018, 14, "x", (0.109, cy, cz), (rot_x, 0.0, 0.0), mat="brass")
        mb.cylinder(0.0020, 0.0064, 0.042, 14, "x", (0.139, cy, cz), (rot_x, 0.0, 0.0), mat="copper")
        # Maillon acier noir de la bande continue PKM
        mb.hollow_tube(0.0124, 0.0098, 0.036, 14, "x", (0.068, cy, cz), (rot_x, 0.0, 0.0), mat_outer="steel_dark", mat_inner="steel_dark")

    return mb.to_object("pkm_boite", mats, col)


BUILDERS = {
    "pkm_boitier": build_pkm_boitier,
    "pkm_capot": build_pkm_capot,
    "pkm_ensemble_mobile": build_pkm_ensemble_mobile,
    "pkm_culasse": build_pkm_culasse,
    "pkm_canon": build_pkm_canon,
    "pkm_bipied": build_pkm_bipied,
    "pkm_crosse": build_pkm_crosse,
    "pkm_boite": build_pkm_boite,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("PKMStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.6, -3.5, 2.6), (54, 0, 38), 510.0, 2.6, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.4, 1.4), (68, 0, -48), 230.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-0.9, 3.2, 2.2), (122, 0, -158), 360.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.1, -0.5, -2.2), (165, 0, 0), 90.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (BANDE CONTINUE 7,62×54mmR à droite, crosse squelette bois lamellé, boîte vert olive, bipied, cache-flamme conique)
    aim_and_render("pkm_hd_right.png", (0.65, 0.34, 4.55), (0.16, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (poignée de transport bois inclinée à gauche, éjection gauche, bakélite, crosse squelette)
    aim_and_render("pkm_hd_left.png", (-0.65, 0.34, -4.55), (0.16, 0.02, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-droit (arche bande 7,62×54mmR laiton/cuivre à droite, capot nervuré + hausse 1500 m, poignée bois & boîte soviétique)
    aim_and_render("pkm_hd_detail.png", (1.05, 0.50, 1.70), (0.12, 0.08, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 8 pièces incluant capot nervuré, ensemble mobile + griffe 2 temps + piston long, tête 2 tenons, crosse bois, boîte + bande)
    aim_and_render("pkm_hd_exploded.png", (0.95, 0.48, 7.20), (0.24, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "pkm"), None)
    if not arme:
        raise RuntimeError("Arme 'pkm' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_pkm")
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

    root_empty = bpy.data.objects.new("weapon_pkm", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "pkm"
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
    print(f"[PKM HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[PKM HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
