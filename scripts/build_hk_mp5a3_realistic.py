#!/usr/bin/env python3
"""
Modélisation haute fidélité du Heckler & Koch MP5A3 (9×19 mm Parabellum) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier tubulaire supérieur en acier embouti soudé à finition noir-anthracite satinée HK :
  tube d'armement supérieur avec célèbre fente HK en L (MANIFOLD) + levier d'armement rabattable à gauche,
  fenêtre d'éjection droite, tambour de hausse dioptre rotatif à 4 ouvertures, bossettes de montage à griffes,
  puits de chargeur évasé avec palette & bouton latéral, et rainures latérales de crosse A3
- Mécanisme emblématique à retardement par galets (Roller-delayed blowback) :
  transporteur + ressort récupérateur, paire de galets cylindriques en acier à roulement poli encadrant la pièce
  de verrouillage angulaire (niveau 3), et percuteur axial chromé avec ressort (niveau 3)
- Bloc poignée polymère "Navy" ergonomique avec pictogrammes rouge/blanc ambidextres (sûreté/semi/auto)
  et détente courbe dans pontet arrondi
- Canon 225 mm avec porte-guidon circulaire à tunnel fermé, fixation rapide Tri-Lug (3 tenons à 120°),
  bague filetée frontale et célèbre garde-main polymère galbé "Tropical"
- Crosse rétractable MP5A3 à deux branches acier parallèles déployées + embase à levier + sabot courbe caoutchouc
- Chargeur courbe banane acier 30 coups 9×19 mm nervuré + 2 cartouches 9 mm laiton/cuivre au sommet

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
BLEND_PATH = ROOT / "blender" / "hk-mp5a3.blend"
GLB_PATH = ROOT / "public" / "models" / "hk_mp5a3.glb"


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
    """Génère les textures PBR : polymère mat satiné HK (garde-main tropical / poignée Navy) & acier HK."""
    size = 256
    rng = np.random.default_rng(1966)

    # 1) Polymère finement grainé HK (isotrope sans couture UV)
    h_poly = rng.normal(0.0, 0.30, (size, size))
    px = (np.roll(h_poly, -1, axis=1) - np.roll(h_poly, 1, axis=1)) * 0.65
    py = (np.roll(h_poly, -1, axis=0) - np.roll(h_poly, 1, axis=0)) * 0.65
    pz = np.ones_like(px)
    pinv = 1.0 / np.sqrt(px * px + py * py + pz * pz)
    poly_norm = np.stack([0.5 - px * pinv * 0.5, 0.5 - py * pinv * 0.5, 0.5 + pz * pinv * 0.5, np.ones_like(px)], axis=-1)
    r_poly = np.clip(0.68 + h_poly * 0.08, 0.56, 0.80)
    poly_rough = np.stack([r_poly, r_poly, r_poly, np.ones_like(r_poly)], axis=-1)

    # 2) Acier embouti peint au four / nitruré satiné Heckler & Koch
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    _, vv = np.meshgrid(v, v)
    h_met = rng.normal(0.0, 0.22, (size, size)) + np.sin(2.0 * np.pi * vv * 50.0) * 0.04
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.38
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.38
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "poly_normal": _make_image("MP5_Poly_Normal", poly_norm, "Non-Color"),
        "poly_rough": _make_image("MP5_Poly_Rough", poly_rough, "Non-Color"),
        "metal_normal": _make_image("MP5_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Acier embouti HK gris-noir satiné (boîtier tubulaire, canon, chargeur courbe, branches crosse)
        "hk_steel": {
            "color": (0.046, 0.050, 0.058, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.12,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        # Acier sombre contrasté (tambour dioptre, guidon, Tri-Lug, rails crosse, goupilles)
        "hk_steel_dark": {
            "color": (0.026, 0.029, 0.035, 1.0),
            "metallic": 0.88,
            "roughness": 0.34,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Polymère renforcé noir profond HK (garde-main tropical galbé & bloc poignée Navy)
        "hk_polymer": {
            "color": (0.014, 0.015, 0.018, 1.0),
            "metallic": 0.0,
            "roughness": 0.72,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.18,
            "rough_tex": textures["poly_rough"],
        },
        # Caoutchouc mat (sabot de crosse A3 & embout de levier d'armement)
        "rubber_black": {
            "color": (0.015, 0.016, 0.019, 1.0),
            "metallic": 0.0,
            "roughness": 0.88,
            "coat": 0.0,
        },
        # Acier cémenté culasse & pièce de verrouillage
        "steel_bolt": {
            "color": (0.28, 0.31, 0.36, 1.0),
            "metallic": 0.92,
            "roughness": 0.26,
            "coat": 0.10,
        },
        # Acier à roulement poli brillant (LES 2 GALETS EMBLÉMATIQUES & percuteur !)
        "steel_roller": {
            "color": (0.72, 0.75, 0.80, 1.0),
            "metallic": 0.98,
            "roughness": 0.12,
            "coat": 0.18,
        },
        "steel_spring": {
            "color": (0.40, 0.44, 0.50, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Pictogrammes HK Navy rouge & blanc
        "hk_red": {
            "color": (0.84, 0.05, 0.04, 1.0),
            "metallic": 0.0,
            "roughness": 0.28,
            "coat": 0.15,
            "emissive": (0.55, 0.04, 0.03, 1.0),
            "emissive_strength": 0.22,
        },
        "hk_white": {
            "color": (0.92, 0.94, 0.96, 1.0),
            "metallic": 0.0,
            "roughness": 0.30,
            "coat": 0.08,
        },
        "brass": {
            "color": (0.72, 0.48, 0.11, 1.0),
            "metallic": 0.94,
            "roughness": 0.22,
            "coat": 0.10,
        },
        "copper": {
            "color": (0.64, 0.23, 0.08, 1.0),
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
        mat = bpy.data.materials.new(name=f"Mat_MP5_{key}")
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
            bsdf.inputs["Emission Strength"].default_value = spec.get("emissive_strength", 0.3)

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


def assign_box_uvs(bm: Any, scale: float = 3.0) -> None:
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
    def __init__(self, base_mat: str, uv_scale: float = 3.2) -> None:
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
    uv_scale: float = 3.2,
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
    mat: str = "hk_steel",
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


# ==================== SCULPTURE DES 8 COMPOSANTS HK MP5A3 ====================


def build_mp5_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier tubulaire supérieur en acier embouti soudé, tube d'armement à fente HK en L (MANIFOLD) + levier rabattable,
    tambour de hausse dioptre rotatif à 4 ouvertures, puits de chargeur évasé et rainures de crosse A3."""
    # 1) Boîtier supérieur embouti en forme de "trou de serrure" emblématique HK (X = -0.34 à +0.34) -> MANIFOLD !
    # Profil en coupe YZ : tube arrondi au sommet (Y = +0.11..+0.195) + flancs parallèles inférieurs (Y = +0.058..+0.125)
    rec = MeshBuilder("hk_steel", uv_scale=3.8)
    section_yz = [
        (0.056, -0.044),
        (0.118, -0.044),
        (0.145, -0.038),
        (0.172, -0.028),
        (0.190, -0.014),
        (0.195, 0.0),
        (0.190, 0.014),
        (0.172, 0.028),
        (0.145, 0.038),
        (0.118, 0.044),
        (0.056, 0.044),
    ]
    rec.loft_rings(
        [
            [(-0.345, y, z) for y, z in section_yz],
            [(0.340, y, z) for y, z in section_yz],
        ],
        closed_caps=True,
        mat="hk_steel",
    )
    obj_rec = rec.to_object("mp5_boitier", mats, col)

    # Découpes MANIFOLD du boîtier supérieur : cavité interne culasse, fenêtre d'éjection droite (+Z) & rainures latérales crosse A3 !
    apply_boolean_cut_list(
        obj_rec,
        [
            _cut_box(0.680, 0.088, 0.058, (-0.005, 0.112, 0.0), mat="bore_dark"),
            # Fenêtre d'éjection droite (+Z) laissant entrevoir la culasse à galets
            _cut_box(0.148, 0.048, 0.048, (0.048, 0.124, 0.034), mat="hk_steel_dark"),
            # Rainures longitudinales d'emboutissage guidant les 2 branches de la crosse rétractable A3 !
            _cut_box(0.540, 0.024, 0.012, (-0.105, 0.092, 0.044), mat="hk_steel_dark"),
            _cut_box(0.540, 0.024, 0.012, (-0.105, 0.092, -0.044), mat="hk_steel_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) TUBE D'ARMEMENT SUPÉRIEUR EMBLÉMATIQUE DU MP5 (X = +0.32 à +0.76, Y = +0.168) + FENTE EN L (MANIFOLD) !
    tube = MeshBuilder("hk_steel", uv_scale=4.2)
    tube.hollow_tube(0.0245, 0.0175, 0.440, 28, "x", (0.540, 0.168, 0.0), mat_outer="hk_steel", mat_inner="bore_dark")
    obj_tube = tube.to_object("__mp5_cocking_tube", mats, col)

    apply_boolean_cut_list(
        obj_tube,
        [
            # Fente longitudinale gauche (-Z) + encoche verticale "HK Slap" en L !
            _cut_box(0.265, 0.014, 0.030, (0.525, 0.168, -0.018), mat="bore_dark"),
            _cut_box(0.026, 0.030, 0.030, (0.405, 0.180, -0.018), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 3) PUITS DE CHARGEUR ÉVASÉ (MANIFOLD) (X = +0.145 à +0.305, Y = -0.025 à +0.072)
    magw = MeshBuilder("hk_steel", uv_scale=4.2)
    magw.profile_xy(
        [(0.142, 0.072), (0.305, 0.072), (0.322, -0.018), (0.158, -0.026)],
        thickness=0.070,
        bevel=0.004,
        segments=2,
        mat="hk_steel",
    )
    obj_magw = magw.to_object("__mp5_magwell", mats, col)
    apply_boolean_cut_list(
        obj_magw,
        [_cut_box(0.132, 0.125, 0.050, (0.232, 0.020, 0.0), (0.0, 0.0, 0.14), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 4) Détails externes emblématiques HK MP5 :
    #    - Levier d'armement HK rabattable gauche (-Z) avec embout caoutchouc cranté
    #    - Tambour de hausse dioptre rotatif à 4 ouvertures (castle drum) + protecteurs latéraux
    #    - Bossettes de montage optique à griffes HK sur le dos du boîtier
    #    - Palette de déverrouillage chargeur + bouton latéral droit + bouchon avant de tube d'armement
    det = MeshBuilder("hk_steel_dark", uv_scale=5.0)

    # Bouchon frontal du tube d'armement (X = +0.762)
    det.cylinder(0.0255, 0.0255, 0.024, 24, "x", (0.762, 0.168, 0.0), mat="hk_steel_dark")

    # LEVIER D'ARMEMENT "HK SLAP" CÔTÉ GAUCHE (-Z) EN POSITION REPLIÉE/SEMI-SORTIE (X = +0.625, Y = +0.168) !
    det.cylinder(0.010, 0.010, 0.042, 16, "z", (0.625, 0.168, -0.036), mat="hk_steel_dark")
    det.cylinder(0.0125, 0.0105, 0.092, 18, "x", (0.662, 0.172, -0.056), (0.0, 0.22, 0.0), mat="rubber_black")

    # TAMBOUR DE HAUSSE DIOPTRE ROTATIF EMBLÉMATIQUE HK (X = -0.205, Y = +0.195) !
    # Embase soudée + protecteurs latéraux biseautés + tambour rotatif incliné à 4 crans dioptriques !
    det.box(0.088, 0.026, 0.052, (-0.205, 0.198, 0.0), bevel=0.003, mat="hk_steel_dark")
    for side in (-1.0, 1.0):
        det.profile_xy(
            [(-0.245, 0.202), (-0.165, 0.202), (-0.178, 0.242), (-0.232, 0.242)],
            thickness=0.008,
            z_center=side * 0.025,
            bevel=0.0015,
            mat="hk_steel_dark",
        )
    det.cylinder(0.025, 0.025, 0.034, 24, "y", (-0.205, 0.224, 0.0), (0.0, 0.0, -0.45), mat="hk_steel")
    det.cylinder(0.010, 0.010, 0.038, 16, "y", (-0.205, 0.228, 0.0), (0.0, 0.0, -0.45), mat="bore_dark")

    # 4 bossettes soudées HK sur le sommet du boîtier (montage à griffes Claw Mount)
    for bx in (-0.095, 0.095):
        for side in (-1.0, 1.0):
            det.box(0.038, 0.012, 0.012, (bx, 0.186, side * 0.024), bevel=0.002, mat="hk_steel")

    # Palette de chargeur HK derrière le puits + bouton poussoir droit (+Z)
    det.profile_xy(
        [(0.125, 0.028), (0.145, 0.028), (0.152, -0.044), (0.132, -0.046)],
        thickness=0.026,
        bevel=0.002,
        mat="hk_steel_dark",
    )
    det.cylinder(0.011, 0.011, 0.012, 16, "z", (0.205, 0.026, 0.038), mat="hk_steel_dark")

    det_obj = det.to_object("__mp5_boitier_det", mats, col)
    return _join_into(obj_rec, [obj_tube, obj_magw, det_obj])


def build_mp5_tete_galets(mats: dict[str, Any], col: Any) -> Any:
    """Culasse à retardement par galets (transporteur + tête de culasse + tige & ressort récupérateur)."""
    mb = MeshBuilder("steel_bolt", uv_scale=5.0)
    # Corps du transporteur massif dans le boîtier supérieur (X = -0.22 à +0.11, Y = +0.124)
    mb.box(0.320, 0.056, 0.048, (-0.058, 0.126, 0.0), bevel=0.005, mat="steel_bolt")
    # Tige supérieure de liaison vers le tube d'armement
    mb.cylinder(0.0125, 0.0125, 0.340, 18, "x", (0.185, 0.168, 0.0), mat="steel_bolt")
    # Corps de tête de culasse à l'avant du transporteur (X = +0.10 à +0.19)
    mb.cylinder(0.022, 0.022, 0.088, 24, "x", (0.142, 0.118, 0.0), mat="steel_bolt")
    # Griffe d'extracteur latérale droite + ressort récupérateur interne
    mb.box(0.054, 0.012, 0.010, (0.145, 0.120, 0.024), bevel=0.0015, mat="hk_steel_dark")
    mb.cylinder(0.006, 0.006, 0.260, 14, "x", (-0.190, 0.150, 0.0), mat="steel_roller")
    mb.spring(0.012, 0.0026, 0.240, turns=20.0, axis="x", pos=(-0.190, 0.150, 0.0), mat="steel_spring")
    return mb.to_object("mp5_tete_galets", mats, col)


def build_mp5_galets(mats: dict[str, Any], col: Any) -> Any:
    """Paire de galets cylindriques en acier à roulement poli & pièce de verrouillage angulaire (signature mécanique HK !)."""
    mb = MeshBuilder("steel_roller", uv_scale=6.0)
    # Pièce de verrouillage centrale à coin angulaire (X = +0.105 à +0.172, Y = +0.118)
    mb.cylinder(0.011, 0.014, 0.068, 20, "x", (0.136, 0.118, 0.0), mat="steel_bolt")
    mb.profile_xy(
        [(0.126, 0.132), (0.168, 0.126), (0.168, 0.110), (0.126, 0.104)],
        thickness=0.032,
        bevel=0.002,
        mat="steel_bolt",
    )
    # LES 2 GALETS CYLINDRIQUES EN ACIER À ROULEMENT POLI MIROIR (±Z) !
    for side in (-1.0, 1.0):
        mb.cylinder(0.0115, 0.0115, 0.026, 22, "y", (0.148, 0.118, side * 0.024), mat="steel_roller")
    return mb.to_object("mp5_galets", mats, col)


def build_mp5_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur axial en acier trempé poli + ressort de rappel."""
    mb = MeshBuilder("steel_roller", uv_scale=6.0)
    mb.cylinder(0.0024, 0.0046, 0.042, 14, "x", (0.172, 0.118, 0.0), mat="steel_roller")
    mb.cylinder(0.0052, 0.0052, 0.185, 14, "x", (0.062, 0.118, 0.0), mat="steel_roller")
    mb.spring(0.0075, 0.0018, 0.095, turns=14.0, axis="x", pos=(0.065, 0.118, 0.0), mat="steel_spring")
    return mb.to_object("mp5_percuteur", mats, col)


def build_mp5_poignee(mats: dict[str, Any], col: Any) -> Any:
    """Bloc poignée polymère HK 'Navy' ergonomique + sélecteurs ambidextres & pictogrammes rouge/blanc (S/1/A)."""
    mb = MeshBuilder("hk_polymer", uv_scale=4.0)
    # 1) Boîtier inférieur polymère épousant exactement le bas du boîtier supérieur (X = -0.345 à +0.145, Y = -0.015 à +0.064)
    mb.box(0.485, 0.072, 0.076, (-0.100, 0.024, 0.0), bevel=0.008, segments=2, mat="hk_polymer")

    # 2) Poignée pistolet ergonomique galbée HK Navy inclinée vers l'arrière avec talon arrondi
    mb.profile_xy(
        [
            (-0.238, 0.010),
            (-0.125, 0.010),
            (-0.152, -0.080),
            (-0.188, -0.254),
            (-0.235, -0.262),
            (-0.300, -0.238),
            (-0.268, -0.145),
            (-0.252, -0.068),
        ],
        thickness=0.064,
        bevel=0.014,
        segments=2,
        mat="hk_polymer",
    )

    # 3) Pontet polymère arrondi HK + queue de détente acier courbe
    mb.profile_xy(
        [
            (-0.145, -0.006),
            (-0.122, -0.102),
            (0.092, -0.102),
            (0.125, -0.006),
            (0.106, -0.006),
            (0.078, -0.086),
            (-0.106, -0.086),
            (-0.126, -0.006),
        ],
        thickness=0.036,
        bevel=0.004,
        mat="hk_polymer",
    )
    mb.profile_xy(
        [(-0.042, 0.002), (-0.018, 0.002), (-0.030, -0.042), (-0.010, -0.074), (-0.028, -0.078), (-0.048, -0.038)],
        thickness=0.016,
        bevel=0.002,
        mat="hk_steel_dark",
    )

    # 4) SÉLECTEURS DE TIR AMBIDEXTRES HK NAVY + PICTOGRAMMES ROUGE/BLANC DES 2 CÔTÉS !
    for side in (-1.0, 1.0):
        z_s = side * 0.040
        mb.cylinder(0.015, 0.015, 0.012, 18, "z", (-0.118, 0.024, z_s), mat="hk_steel_dark")
        mb.box(0.044, 0.015, 0.010, (-0.136, 0.024, z_s + side * 0.005), bevel=0.002, mat="hk_steel_dark")
        # Pictogramme Sûreté (blanc), Semi (1 balle rouge), Auto (bandeau rouge) gravés autour de l'axe !
        mb.box(0.012, 0.006, 0.003, (-0.100, 0.042, z_s), bevel=0.0005, mat="hk_white")
        mb.box(0.014, 0.006, 0.003, (-0.090, 0.026, z_s), bevel=0.0005, mat="hk_red")
        mb.box(0.018, 0.006, 0.003, (-0.095, 0.010, z_s), bevel=0.0005, mat="hk_red")
        # Goupille de démontage avant du bloc poignée
        mb.cylinder(0.009, 0.009, 0.012, 14, "z", (0.112, 0.036, z_s), mat="hk_steel_dark")

    return mb.to_object("mp5_poignee", mats, col)


def build_mp5_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon 225 mm 9 mm avec fixation rapide Tri-Lug (3 tenons à 120°), porte-guidon circulaire à tunnel fermé
    et célèbre garde-main polymère galbé 'Tropical'."""
    mb = MeshBuilder("hk_steel", uv_scale=3.8)
    # 1) Canon 225 mm (X = +0.18 à +0.92, axe Y = +0.118, alésage 9 mm)
    mb.hollow_tube(0.0215, 0.0105, 0.740, 32, "x", (0.550, 0.118, 0.0), crown=0.004, mat_outer="hk_steel", mat_inner="bore_dark")
    # Manchon de chambre arrière
    mb.cylinder(0.028, 0.028, 0.120, 24, "x", (0.240, 0.118, 0.0), mat="hk_steel_dark")

    # 2) FIXATION RAPIDE TRI-LUG EMBLÉMATIQUE DU MP5 (3 tenons radiaux à 120° à X = +0.855) + protecteur filetage !
    for k in range(3):
        ang = 2.0 * math.pi * k / 3
        ly = 0.118 + 0.0235 * math.cos(ang)
        lz = 0.0235 * math.sin(ang)
        mb.box(0.028, 0.012, 0.012, (0.855, ly, lz), (ang, 0.0, 0.0), bevel=0.0015, mat="hk_steel_dark")
    mb.hollow_tube(0.0235, 0.0105, 0.038, 28, "x", (0.912, 0.118, 0.0), crown=0.003, mat_outer="hk_steel_dark", mat_inner="bore_dark")

    # 3) PORTE-GUIDON CIRCULAIRE À TUNNEL FERMÉ EMBLÉMATIQUE HK MP5 (X = +0.768) !
    # Collier entourant le canon et rejoignant le tube d'armement supérieur + anneau de tunnel circulaire + lame de guidon
    mb.box(0.046, 0.095, 0.036, (0.768, 0.148, 0.0), bevel=0.004, mat="hk_steel_dark")
    mb.profile_xy(
        [(0.742, 0.178), (0.794, 0.178), (0.786, 0.214), (0.752, 0.214)],
        thickness=0.024,
        bevel=0.002,
        mat="hk_steel_dark",
    )
    mb.hollow_tube(0.0255, 0.0205, 0.044, 28, "x", (0.770, 0.228, 0.0), mat_outer="hk_steel_dark", mat_inner="bore_dark")
    mb.cylinder(0.0026, 0.0032, 0.028, 10, "y", (0.770, 0.222, 0.0), mat="steel_roller")
    # Passant de bretelle latéral gauche sur le porte-guidon
    mb.cylinder(0.012, 0.012, 0.010, 14, "z", (0.768, 0.125, -0.026), mat="hk_steel_dark")

    # 4) CÉLÈBRE GARDE-MAIN POLYMÈRE GALBÉ "TROPICAL" HK MP5 (X = +0.325 à +0.742) !
    # Section organique arrondie triangulaire-ovale plus large en bas pour la prise de main, effilée vers l'avant !
    hg_rings = []
    for x, y_top, y_bot, z_top, z_bot in (
        (0.325, 0.168, 0.056, 0.042, 0.054),
        (0.510, 0.168, 0.052, 0.041, 0.056),
        (0.665, 0.166, 0.064, 0.036, 0.048),
        (0.740, 0.164, 0.078, 0.030, 0.036),
    ):
        yc = (y_top + y_bot) * 0.5
        ry = (y_top - y_bot) * 0.5
        ring = []
        for s in range(24):
            th = 2.0 * math.pi * s / 24
            ct, st = math.cos(th), math.sin(th)
            # Profil galbé plus ventru vers le bas (ct < 0) — signature ergonomique du garde-main Tropical MP5 !
            rz = z_top if ct >= 0 else (z_top + (z_bot - z_top) * (-ct))
            ring.append((x, yc + ry * ct, rz * st))
        hg_rings.append(ring)
    mb.loft_rings(hg_rings, closed_caps=True, mat="hk_polymer", uv_scale=4.2)
    # Goupille de retenue frontale du garde-main
    mb.cylinder(0.0085, 0.0085, 0.078, 14, "z", (0.718, 0.118, 0.0), mat="hk_steel_dark")

    return mb.to_object("mp5_canon", mats, col)


def build_mp5_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse rétractable MP5A3 à deux branches acier parallèles déployées + embase arrière + sabot caoutchouc courbe."""
    mb = MeshBuilder("hk_steel_dark", uv_scale=4.2)
    # 1) Embase arrière enveloppant la queue du boîtier (X = -0.415 à -0.335, Y = +0.052 à +0.195)
    mb.box(0.078, 0.145, 0.094, (-0.376, 0.124, 0.0), bevel=0.008, segments=2, mat="hk_steel_dark")
    # Grosse goupille arrière de démontage + levier inférieur de déverrouillage de la crosse A3 + passant bretelle
    mb.cylinder(0.011, 0.011, 0.104, 16, "z", (-0.358, 0.068, 0.0), mat="hk_steel")
    mb.box(0.042, 0.022, 0.044, (-0.388, 0.044, 0.0), bevel=0.003, mat="hk_steel")

    # 2) LES 2 BRANCHES PARALLÈLES ACIER COULISSANTES EMBLÉMATIQUES DU MP5A3 (X = -0.995 à -0.340, Z = ±0.044, Y = +0.092) !
    for side in (-1.0, 1.0):
        mb.box(0.655, 0.020, 0.010, (-0.668, 0.092, side * 0.044), bevel=0.002, mat="hk_steel")
        # Encoche de verrouillage sur chaque rail
        mb.box(0.018, 0.008, 0.012, (-0.540, 0.082, side * 0.044), bevel=0.001, mat="hk_steel_dark")

    # 3) SABOT DE CROSSE COURBE CAOUTCHOUTÉ MP5A3 (X = -1.045 à -0.965, Y = -0.075 à +0.145)
    mb.profile_xy(
        [
            (-1.028, 0.145),
            (-0.975, 0.145),
            (-0.972, -0.055),
            (-1.025, -0.075),
            (-1.048, -0.045),
            (-1.036, 0.038),
            (-1.046, 0.118),
        ],
        thickness=0.098,
        bevel=0.010,
        segments=2,
        mat="rubber_black",
    )
    # Pont de renfort inférieur entre les 2 branches devant le sabot
    mb.box(0.048, 0.024, 0.088, (-0.975, 0.092, 0.0), bevel=0.003, mat="hk_steel_dark")

    return mb.to_object("mp5_crosse", mats, col)


def build_mp5_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur courbe banane acier 30 coups 9×19 mm Parabellum + 2 cartouches 9 mm laiton/cuivre."""
    mb = MeshBuilder("hk_steel", uv_scale=4.5)
    # Arc cintré élégant à 10 stations (signature visuelle immédiate du MP5 ! X = +0.18 -> +0.39, Y = +0.068 -> -0.355)
    rings = []
    n_seg = 10
    for k in range(n_seg + 1):
        t = k / n_seg
        ang = t * 0.36  # courbure douce vers l'avant
        cx = 0.232 + 0.085 * t + 0.075 * (t ** 2)
        cy = 0.065 - 0.415 * t
        hx = 0.054
        hz = 0.022
        ca, sa = math.cos(ang), math.sin(ang)
        # Section rectangulaire chanfreinée orientée perpendiculairement à la courbe
        pts_local = [
            (-hx, -hz + 0.004),
            (-hx + 0.004, -hz),
            (hx - 0.004, -hz),
            (hx, -hz + 0.004),
            (hx, hz - 0.004),
            (hx - 0.004, hz),
            (-hx + 0.004, hz),
            (-hx, hz - 0.004),
        ]
        ring = [(cx + lx * ca, cy + lx * sa, lz) for lx, lz in pts_local]
        rings.append(ring)
    mb.loft_rings(rings, closed_caps=True, mat="hk_steel")

    # Talon acier évasé au pied de la courbe + 2 cartouches 9×19 mm Parabellum laiton/cuivre au sommet !
    mb.box(0.122, 0.016, 0.052, (0.394, -0.354, 0.0), (0.0, 0.0, 0.35), bevel=0.003, mat="hk_steel_dark")
    # Lèvres d'alimentation + 2 cartouches 9 mm en quinconce visibles en vue éclatée / isolation
    for z_off, y_off in ((-0.006, 0.064), (0.006, 0.072)):
        mb.cylinder(0.0085, 0.0088, 0.044, 14, "x", (0.215, y_off, z_off), mat="brass")
        mb.cylinder(0.0042, 0.0082, 0.020, 14, "x", (0.246, y_off, z_off), mat="copper")

    return mb.to_object("mp5_chargeur", mats, col)


BUILDERS = {
    "mp5_boitier": build_mp5_boitier,
    "mp5_tete_galets": build_mp5_tete_galets,
    "mp5_galets": build_mp5_galets,
    "mp5_percuteur": build_mp5_percuteur,
    "mp5_poignee": build_mp5_poignee,
    "mp5_canon": build_mp5_canon,
    "mp5_crosse": build_mp5_crosse,
    "mp5_chargeur": build_mp5_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("MP5StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.4, -3.2, 2.5), (54, 0, 38), 480.0, 2.5, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.2, 1.4), (68, 0, -48), 220.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-0.8, 3.0, 2.2), (122, 0, -158), 350.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.1, -0.5, -2.0), (165, 0, 0), 85.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (crosse A3 deux branches, poignée Navy + pictogrammes, chargeur courbe 30 coups, garde-main Tropical, Tri-Lug)
    aim_and_render("mp5a3_hd_right.png", (0.48, 0.30, 3.45), (-0.04, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (levier d'armement HK Slap + fente en L, pictogrammes Navy, crosse A3, guidon tunnel)
    aim_and_render("mp5a3_hd_left.png", (-0.48, 0.30, -3.45), (-0.04, 0.02, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-gauche (tube d'armement fente L + levier HK, garde-main Tropical, tambour dioptre, guidon tunnel & Tri-Lug)
    aim_and_render("mp5a3_hd_detail.png", (-0.65, 0.42, -1.65), (0.28, 0.12, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 8 pièces incluant culasse, paire de galets polis + coin, percuteur, bloc poignée Navy, crosse A3, chargeur courbe)
    aim_and_render("mp5a3_hd_exploded.png", (0.65, 0.42, 5.45), (-0.02, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "hk-mp5a3"), None)
    if not arme:
        raise RuntimeError("Arme 'hk-mp5a3' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_hk-mp5a3")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 280.0
    ld.size = 2.5
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.4, -2.8, 2.5)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_hk-mp5a3", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "hk-mp5a3"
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
    print(f"[HK MP5A3 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[HK MP5A3 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
