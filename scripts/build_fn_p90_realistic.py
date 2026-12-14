#!/usr/bin/env python3
"""
Modélisation haute fidélité du FN P90 (5,7×28 mm SS190 — FN Herstal) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Carcasse bullpup monobloc en polymère composite noir-anthracite FN Herstal :
  silhouette ergonomique sculptée, DOUBLE évidement arrondi (trou de pouce arrière + boucle avant
  garde-main/détente) usiné en MANIFOLD, canal supérieur de chargeur encastré, conduit d'éjection
  vertical inférieur, sabot caoutchouc strié, détente linéaire, sélecteur rotatif S/1/A sous la détente
  et verrous de chargeur ambidextres
- Culasse arrière massive non calée guidée par deux tiges-guides et deux ressorts récupérateurs parallèles,
  plus percuteur & extracteur orienté vers le puits d'éjection inférieur
- Chargeur horizontal supérieur 50 coups en polycarbonate fumé translucide (alpha BLEND glTF) laissant
  voir les cartouches 5,7×28 mm laiton/cuivre alignées perpendiculairement + planchette élévatrice rouge
- Rampe hélicoïdale circulaire frontale d'orientation à 90° avec 3 cartouches en cours de pivotement !
- Bloc canon 263 mm & pont récepteur supérieur aluminium avec viseur réflexe intégré Ring Sight
  (lentilles saphir, collecteur fibre optique supérieur, rails latéraux accessoires, leviers d'armement
  bilatéraux et compensateur de bouche oblique P90 à 4 évents usinés en MANIFOLD)

Préserve à 100 % les 6 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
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
BLEND_PATH = ROOT / "blender" / "fn-p90.blend"
GLB_PATH = ROOT / "public" / "models" / "fn_p90.glb"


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
    """Génère les textures PBR : polymère composite grain fin FN Herstal + aluminium anodisé micro-brossé."""
    size = 256
    rng = np.random.default_rng(1990)

    # 1) Polymère composite micro-texturé FN Herstal (grain isotrope mat sans couture UV)
    h_poly = rng.normal(0.0, 0.34, (size, size))
    px = (np.roll(h_poly, -1, axis=1) - np.roll(h_poly, 1, axis=1)) * 0.72
    py = (np.roll(h_poly, -1, axis=0) - np.roll(h_poly, 1, axis=0)) * 0.72
    pz = np.ones_like(px)
    pinv = 1.0 / np.sqrt(px * px + py * py + pz * pz)
    poly_norm = np.stack([0.5 - px * pinv * 0.5, 0.5 - py * pinv * 0.5, 0.5 + pz * pinv * 0.5, np.ones_like(px)], axis=-1)
    r_poly = np.clip(0.76 + h_poly * 0.08, 0.64, 0.88)
    poly_rough = np.stack([r_poly, r_poly, r_poly, np.ones_like(r_poly)], axis=-1)

    # 2) Aluminium anodisé & acier usiné micro-grenu
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    _, vv = np.meshgrid(v, v)
    h_met = rng.normal(0.0, 0.22, (size, size)) + np.sin(2.0 * np.pi * vv * 52.0) * 0.05
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.40
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.40
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "poly_normal": _make_image("P90_Poly_Normal", poly_norm, "Non-Color"),
        "poly_rough": _make_image("P90_Poly_Rough", poly_rough, "Non-Color"),
        "metal_normal": _make_image("P90_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Polymère composite noir-charbon mat FN Herstal authentique (sleek tactical black-charcoal)
        "fn_polymer": {
            "color": (0.022, 0.024, 0.028, 1.0),
            "metallic": 0.0,
            "roughness": 0.72,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["poly_rough"],
        },
        # Polymère noir profond (détente, commandes, verrous, rampe hélicoïdale autolubrifiante)
        "fn_polymer_dark": {
            "color": (0.018, 0.020, 0.024, 1.0),
            "metallic": 0.0,
            "roughness": 0.66,
            "coat": 0.06,
        },
        # Sabot caoutchouc arrière mat
        "rubber_pad": {
            "color": (0.014, 0.015, 0.018, 1.0),
            "metallic": 0.0,
            "roughness": 0.90,
            "coat": 0.0,
        },
        # Récepteur supérieur aluminium anodisé gris-noir satiné FN
        "alu_receiver": {
            "color": (0.058, 0.064, 0.074, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        # Canon & compensateur acier phosphaté sombre
        "steel_barrel": {
            "color": (0.032, 0.036, 0.042, 1.0),
            "metallic": 0.88,
            "roughness": 0.34,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Culasse acier usiné & tiges-guides chromées
        "steel_bolt": {
            "color": (0.34, 0.37, 0.42, 1.0),
            "metallic": 0.92,
            "roughness": 0.26,
            "coat": 0.10,
        },
        "steel_chrome": {
            "color": (0.64, 0.67, 0.72, 1.0),
            "metallic": 0.96,
            "roughness": 0.18,
            "coat": 0.12,
        },
        "steel_spring": {
            "color": (0.40, 0.44, 0.50, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Polycarbonate fumé TRANSLUCIDE emblématique du chargeur 50 coups FN P90 !
        "polycarb_smoke": {
            "color": (0.14, 0.13, 0.11, 1.0),
            "metallic": 0.05,
            "roughness": 0.14,
            "coat": 0.75,
            "alpha": 0.36,
        },
        # Planchette élévatrice rouge-orange haute visibilité à l'intérieur du chargeur P90
        "follower_red": {
            "color": (0.76, 0.08, 0.04, 1.0),
            "metallic": 0.0,
            "roughness": 0.42,
            "coat": 0.12,
        },
        # Collecteur fibre optique ambre-vert du viseur Ring Sight FN P90
        "fiber_optic": {
            "color": (0.18, 0.86, 0.42, 1.0),
            "metallic": 0.0,
            "roughness": 0.12,
            "coat": 0.80,
            "emissive": (0.12, 0.78, 0.36, 1.0),
            "emissive_strength": 0.55,
        },
        # Lentilles saphir du viseur réflexe intégré
        "optic_glass": {
            "color": (0.04, 0.28, 0.46, 1.0),
            "metallic": 0.40,
            "roughness": 0.03,
            "coat": 1.0,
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
        "mark_white": {
            "color": (0.90, 0.92, 0.95, 1.0),
            "metallic": 0.0,
            "roughness": 0.35,
            "coat": 0.05,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_P90_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)
        if "alpha" in spec:
            bsdf.inputs["Alpha"].default_value = spec["alpha"]
            if hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"
        if "emissive" in spec and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = spec["emissive"]
            bsdf.inputs["Emission Strength"].default_value = spec.get("emissive_strength", 0.4)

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
    def __init__(self, base_mat: str, uv_scale: float = 3.0) -> None:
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
        bevel: float = 0.0025,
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
        bevel: float = 0.004,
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

    def picatinny_side(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float,
        side: float,
        slots: int = 6,
        mat: str | None = "alu_receiver",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.52
        self.box(total_len, 0.028, 0.010, (cx, y, z + side * 0.004), bevel=0.001, mat=mat)
        for k in range(slots):
            tx = x_start + (k + 0.5) * step
            self.box(tooth_len, 0.036, 0.009, (tx, y, z + side * 0.012), bevel=0.001, mat=mat)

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
    uv_scale: float = 3.0,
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
    mat: str = "fn_polymer",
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


# ==================== SCULPTURE DES 6 COMPOSANTS FN P90 ====================


def _chaikin_closed(pts: list[tuple[float, float]], iterations: int = 2) -> list[tuple[float, float]]:
    """Lisse un polygone 2D fermé par subdivision de Chaikin pour des courbes ergonomiques fluides (FN P90)."""
    cur = list(pts)
    for _ in range(iterations):
        nxt: list[tuple[float, float]] = []
        n = len(cur)
        for i in range(n):
            p0 = cur[i]
            p1 = cur[(i + 1) % n]
            nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        cur = nxt
    return cur


def build_p90_carcasse(mats: dict[str, Any], col: Any) -> Any:
    """Carcasse bullpup monobloc ergonomique FN P90 à DOUBLE évidement lissé (trou de pouce + boucle avant),
    conduit d'éjection inférieur, détente linéaire, sélecteur rotatif S/1/A encastré et verrous ambidextres."""
    # 1) Coque polymère monolithique profilée FN P90 (X = -0.82 à +0.58, Y = -0.34 à +0.168) -> découpes MANIFOLD !
    body = MeshBuilder("fn_polymer", uv_scale=2.8)
    body.profile_xy(
        [
            (-0.800, 0.168),   # haut crosse arrière
            (0.240, 0.168),    # bord supérieur canal chargeur
            (0.320, 0.145),    # épaule sous le récepteur optique
            (0.555, 0.132),    # nez supérieur avant sous le canon
            (0.576, 0.088),    # bout arrondi avant
            (0.542, -0.020),   # garde-main avant courbé
            (0.562, -0.068),   # butée garde-main avant anti-glisse (handstop signature P90 !)
            (0.528, -0.105),
            (0.470, -0.255),   # bord avant de la boucle de main faible
            (0.415, -0.312),   # talon avant arrondi
            (0.260, -0.324),   # dessous boucle avant
            (0.115, -0.324),   # base poignée pistolet
            (-0.080, -0.332),  # dessous trou de pouce arrière
            (-0.365, -0.315),  # ventre arrière incliné
            (-0.660, -0.338),  # talon inférieur crosse
            (-0.785, -0.332),
            (-0.815, -0.220),
        ],
        thickness=0.160,
        bevel=0.018,
        segments=3,
        mat="fn_polymer",
    )
    obj = body.to_object("p90_carcasse", mats, col)

    # 2) DÉCOUPES MANIFOLD EMBLÉMATIQUES DU FN P90 (courbes organiques lissées Chaikin !) :
    rear_hole = MeshBuilder("fn_polymer")
    rear_hole.profile_xy(
        _chaikin_closed(
            [
                (-0.355, -0.005),
                (-0.180, 0.025),
                (-0.020, 0.022),
                (0.025, -0.030),
                (-0.035, -0.225),
                (-0.115, -0.258),
                (-0.310, -0.248),
                (-0.380, -0.155),
            ],
            iterations=2,
        ),
        thickness=0.220,
        bevel=0.0,
        mat="fn_polymer",
    )
    front_hole = MeshBuilder("fn_polymer")
    front_hole.profile_xy(
        _chaikin_closed(
            [
                (0.165, 0.005),
                (0.320, 0.020),
                (0.415, -0.015),
                (0.435, -0.095),
                (0.380, -0.225),
                (0.280, -0.252),
                (0.155, -0.248),
                (0.115, -0.155),
            ],
            iterations=2,
        ),
        thickness=0.220,
        bevel=0.0,
        mat="fn_polymer",
    )

    apply_boolean_cut_list(
        obj,
        [
            rear_hole,
            front_hole,
            # Canal supérieur encastré recevant le chargeur horizontal 50 coups (X = -0.77 à +0.24)
            _cut_box(1.030, 0.095, 0.132, (-0.265, 0.165, 0.0), mat="fn_polymer_dark"),
            # Logement arrière interne pour la culasse & les doubles ressorts
            _cut_box(0.640, 0.130, 0.110, (-0.450, 0.045, 0.0), mat="bore_dark"),
            # Puits d'éjection vertical traversant sous la crosse arrière (éjection vers le bas !)
            _cut_box(0.175, 0.280, 0.068, (-0.545, -0.225, 0.0), mat="bore_dark"),
            # Fente avant pour le berceau du canon & récepteur aluminium
            _cut_box(0.380, 0.110, 0.092, (0.410, 0.115, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
        uv_scale=2.8,
    )

    # 3) Détails externes signature FN P90 :
    #    - Plaque de couche caoutchouc striée + bouton de démontage
    #    - Détente linéaire P90 + sélecteur rotatif 3 positions (S / 1 / A) sous la détente !
    #    - Verrous de chargeur crantés ambidextres sur les 2 flancs
    #    - Nervures de renfort latérales & fente de bretelle arrière
    det = MeshBuilder("fn_polymer_dark", uv_scale=4.5)

    # Plaque de couche caoutchouc striée arrière (X = -0.825)
    det.box(0.036, 0.500, 0.162, (-0.820, -0.085, 0.0), (0.0, 0.0, 0.04), bevel=0.008, segments=2, mat="rubber_pad")
    for k in range(11):
        ry = -0.295 + k * 0.042
        det.box(0.014, 0.016, 0.145, (-0.836, ry, 0.0), bevel=0.002, mat="fn_polymer_dark")

    # DÉTENTE LINÉAIRE P90 (coulissante vers l'arrière dans la boucle avant) + boîtier d'embase
    det.profile_xy(
        [(0.172, 0.012), (0.236, 0.012), (0.230, -0.088), (0.186, -0.088)],
        thickness=0.034,
        bevel=0.004,
        mat="fn_polymer_dark",
    )
    # SÉLECTEUR DE TIR ROTATIF 3 POSITIONS (S / 1 / A) ENCASTRÉ DANS LA PAROI DE POIGNÉE SOUS LA DÉTENTE !
    det.box(0.075, 0.052, 0.072, (0.140, -0.100, 0.0), bevel=0.005, mat="fn_polymer_dark")
    det.cylinder(0.024, 0.024, 0.056, 20, "x", (0.170, -0.100, 0.0), mat="fn_polymer_dark")
    det.box(0.036, 0.012, 0.074, (0.170, -0.100, 0.0), bevel=0.002, mat="alu_receiver")
    # Pastilles de marquage rouge/blanc sur le sélecteur rotatif
    for side in (-1.0, 1.0):
        det.cylinder(0.0065, 0.0065, 0.006, 12, "z", (0.172, -0.100, side * 0.038), mat="follower_red")
        det.cylinder(0.0050, 0.0050, 0.006, 12, "z", (0.155, -0.100, side * 0.038), mat="mark_white")

    # VERROUS DE CHARGEUR AMBIDEXTRES CRANTÉS (de chaque côté au sommet arrière du récepteur)
    for side in (-1.0, 1.0):
        det.box(0.072, 0.038, 0.020, (0.190, 0.140, side * 0.088), bevel=0.003, mat="fn_polymer_dark")
        # 3 stries de préhension sur chaque verrou ambidextre
        for dx in (-0.018, 0.0, 0.018):
            det.box(0.008, 0.032, 0.006, (0.190 + dx, 0.140, side * 0.098), bevel=0.001, mat="alu_receiver")
        # Nervure de moulage longitudinale caractéristique sur les flancs arrière de la coque P90
        det.box(0.460, 0.022, 0.008, (-0.545, 0.065, side * 0.082), bevel=0.002, mat="fn_polymer")
        # Passant de bretelle moulé arrière
        det.box(0.026, 0.064, 0.012, (-0.745, -0.085, side * 0.082), bevel=0.002, mat="fn_polymer_dark")

    # Garde-boue / déflecteur de trappe d'éjection inférieure
    det.box(0.185, 0.014, 0.082, (-0.545, -0.335, 0.0), bevel=0.002, mat="fn_polymer_dark")

    det_obj = det.to_object("__p90_carcasse_det", mats, col)
    return _join_into(obj, [det_obj])


def build_p90_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Culasse arrière massive non calée (900 cpm) guidée par 2 tiges-guides et 2 ressorts récupérateurs parallèles."""
    mb = MeshBuilder("steel_bolt", uv_scale=5.0)
    # Bloc culasse acier usiné massif (X = -0.52 à -0.14, Y = +0.055)
    mb.box(0.365, 0.092, 0.086, (-0.330, 0.058, 0.0), bevel=0.006, segments=2, mat="steel_bolt")
    # Cuvette frontale 5,7×28 mm + rampe de réalimentation inférieure
    mb.cylinder(0.024, 0.024, 0.036, 22, "x", (-0.135, 0.082, 0.0), mat="steel_chrome")
    # Double tige-guide acier chromé + double ressort récupérateur parallèle (X = -0.76 à -0.50)
    for side in (-1.0, 1.0):
        mb.cylinder(0.0065, 0.0065, 0.290, 14, "x", (-0.615, 0.065, side * 0.026), mat="steel_chrome")
        mb.spring(0.0135, 0.0030, 0.250, turns=16.0, axis="x", pos=(-0.615, 0.065, side * 0.026), mat="steel_spring")
    # Plaque amortisseur arrière polymère guidant les 2 tiges
    mb.box(0.028, 0.105, 0.094, (-0.755, 0.058, 0.0), bevel=0.004, mat="fn_polymer_dark")
    return mb.to_object("p90_culasse", mats, col)


def build_p90_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur haute vitesse & extracteur orienté vers le puits d'éjection inférieur."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    # Percuteur axial chromé + ressort de sécurité (X = -0.44 à -0.14, Y = +0.082)
    mb.cylinder(0.0032, 0.0055, 0.055, 14, "x", (-0.165, 0.082, 0.0), mat="steel_chrome")
    mb.cylinder(0.0065, 0.0065, 0.255, 14, "x", (-0.315, 0.082, 0.0), mat="steel_chrome")
    mb.spring(0.010, 0.0022, 0.130, turns=14.0, axis="x", pos=(-0.310, 0.082, 0.0), mat="steel_spring")
    # Griffe d'extracteur & éjecteur supérieur poussant la douille vers le bas !
    mb.box(0.068, 0.016, 0.018, (-0.172, 0.102, 0.0), bevel=0.002, mat="steel_barrel")
    return mb.to_object("p90_percuteur", mats, col)


def build_p90_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur horizontal supérieur 50 coups en polycarbonate fumé translucide avec rangée de cartouches 5,7×28 mm
    alignées perpendiculairement au canon + planchette élévatrice rouge haute visibilité !"""
    # 1) COQUE TRANSLUCIDE FUMÉE EN POLYCARBONATE (X = -0.76 à +0.16, Y = +0.118 à +0.222, largeur 0.128)
    shell = MeshBuilder("polycarb_smoke", uv_scale=3.2)
    shell.box(0.910, 0.098, 0.128, (-0.305, 0.172, 0.0), bevel=0.012, segments=2, mat="polycarb_smoke")
    obj_shell = shell.to_object("p90_chargeur", mats, col)

    # Évidement interne (MANIFOLD) pour obtenir de vraies parois translucides laissant voir les cartouches !
    apply_boolean_cut_list(
        obj_shell,
        [_cut_box(0.860, 0.076, 0.106, (-0.295, 0.172, 0.0), mat="polycarb_smoke")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) INTÉRIEUR EMBLÉMATIQUE DU CHARGEUR P90 :
    #    - 26 cartouches 5,7×28 mm SS190 (laiton + ogive cuivre pointue) alignées TRANSVERSALEMENT (axe Z) !
    #    - Planchette élévatrice rouge-orange à l'arrière + ressort poussoir + talon noir arrière !
    inner = MeshBuilder("fn_polymer_dark", uv_scale=5.0)

    # Talon arrière noir amovible + graduations blanches 10 / 25 / 50
    inner.box(0.042, 0.104, 0.132, (-0.768, 0.172, 0.0), bevel=0.008, mat="fn_polymer_dark")
    for gx in (-0.580, -0.350, -0.120):
        inner.box(0.008, 0.004, 0.026, (gx, 0.222, 0.044), bevel=0.001, mat="mark_white")

    # Planchette élévatrice rouge-orange poussant les cartouches vers l'avant (X = -0.62) + ressort interne
    inner.box(0.036, 0.068, 0.098, (-0.615, 0.172, 0.0), bevel=0.004, mat="follower_red")
    inner.spring(0.014, 0.0028, 0.115, turns=10.0, axis="x", pos=(-0.690, 0.172, 0.0), mat="steel_spring")

    # RANGÉE SPECTACULAIRE DE CARTOUCHES 5,7×28 mm ALIGNÉES TRANSVERSALEMENT (axe Z, double niveau quinconce) !
    # Chaque cartouche 5.7×28mm est très élancée (étui laiton + ogive cuivre pointue vers +Z) !
    for k in range(24):
        cx = -0.575 + k * 0.029
        cy = 0.156 if (k % 2 == 0) else 0.188
        inner.cylinder(0.0072, 0.0078, 0.062, 12, "z", (cx, cy, -0.014), mat="brass")
        inner.cylinder(0.0048, 0.0072, 0.012, 12, "z", (cx, cy, 0.023), mat="brass")
        inner.cylinder(0.0016, 0.0048, 0.024, 12, "z", (cx, cy, 0.041), mat="copper")

    inner_obj = inner.to_object("__p90_mag_inner", mats, col)
    return _join_into(obj_shell, [inner_obj])


def build_p90_rampe_rotative(mats: dict[str, Any], col: Any) -> Any:
    """Rampe hélicoïdale circulaire frontale d'orientation à 90° + 3 cartouches 5,7×28 mm en cours de pivotement !"""
    mb = MeshBuilder("fn_polymer_dark", uv_scale=5.0)
    # Tambour circulaire noir autolubrifiant à l'avant du chargeur (X = +0.165, Y = +0.168)
    mb.hollow_tube(0.066, 0.046, 0.096, 32, "y", (0.168, 0.168, 0.0), mat_outer="fn_polymer_dark", mat_inner="bore_dark")
    # Noyau central hélicoïdal & gorges de guidage
    mb.cylinder(0.030, 0.036, 0.092, 24, "y", (0.168, 0.168, 0.0), mat="fn_polymer")
    # Couvercle translucide supérieur sur la spirale rotative
    mb.cylinder(0.066, 0.066, 0.012, 32, "y", (0.168, 0.218, 0.0), mat="polycarb_smoke")
    # 3 cartouches 5,7×28 mm illustrant la rotation emblématique 0° -> 45° -> 90° vers l'axe du canon !
    for deg, cy in ((15.0, 0.194), (52.0, 0.168), (88.0, 0.140)):
        rad = math.radians(deg)
        # Orientation progressive de l'axe Z (transversal) vers l'axe +X (canon) via rotation autour de Y !
        mb.cylinder(0.0070, 0.0076, 0.056, 12, "z", (0.168, cy, 0.0), (0.0, rad, 0.0), mat="brass")
        ox = 0.168 + 0.038 * math.sin(rad)
        oz = 0.038 * math.cos(rad)
        mb.cylinder(0.0018, 0.0052, 0.022, 12, "z", (ox, cy, oz), (0.0, rad, 0.0), mat="copper")

    return mb.to_object("p90_rampe_rotative", mats, col)


def build_p90_canon_visee(mats: dict[str, Any], col: Any) -> Any:
    """Bloc canon 263 mm, compensateur oblique P90 à 4 évents MANIFOLD, récepteur supérieur aluminium,
    viseur réflexe intégré Ring Sight (fibre optique + lentilles saphir), rails latéraux & leviers d'armement bilatéraux."""
    # 1) Pont récepteur supérieur aluminium + boîtier viseur réflexe Ring Sight (X = +0.20 à +0.57, Y = +0.06 à +0.34)
    rec = MeshBuilder("alu_receiver", uv_scale=3.8)
    # Base massive du récepteur avant entourant le canon et s'emboîtant sur la carcasse
    rec.profile_xy(
        [
            (0.205, 0.165),
            (0.245, 0.265),
            (0.290, 0.342),
            (0.465, 0.342),
            (0.515, 0.255),
            (0.562, 0.175),
            (0.562, 0.052),
            (0.250, 0.052),
            (0.205, 0.095),
        ],
        thickness=0.118,
        bevel=0.009,
        segments=2,
        mat="alu_receiver",
    )
    obj_rec = rec.to_object("p90_canon_visee", mats, col)

    # Découpes MANIFOLD du récepteur supérieur :
    # - Fenêtre de visée traversante du Ring Sight (X = +0.26 à +0.50, Y = +0.295)
    # - Arche ouverte sous le pont optique (laisse passer l'avant du chargeur & la lumière !)
    # - Passage du canon (Y = +0.088)
    # - Rainures bilatérales des leviers d'armement
    apply_boolean_cut_list(
        obj_rec,
        [
            _cut_cyl(0.030, 0.320, 24, "x", (0.385, 0.296, 0.0), mat="bore_dark"),
            _cut_box(0.165, 0.058, 0.160, (0.380, 0.212, 0.0), mat="alu_receiver"),
            _cut_cyl(0.026, 0.440, 24, "x", (0.385, 0.088, 0.0), mat="bore_dark"),
            _cut_box(0.215, 0.026, 0.150, (0.425, 0.135, 0.0), mat="steel_barrel"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) COMPENSATEUR DE BOUCHE OBLIQUE EMBLÉMATIQUE DU FN P90 (biseau diagonal + 4 évents MANIFOLD) !
    comp = MeshBuilder("steel_barrel", uv_scale=5.0)
    # Corps du compensateur P90 (X = +0.565 à +0.715, axe canon Y = +0.088)
    comp.hollow_tube(0.0285, 0.0115, 0.155, 32, "x", (0.640, 0.088, 0.0), crown=0.004, mat_outer="steel_barrel", mat_inner="bore_dark")
    obj_comp = comp.to_object("__p90_comp", mats, col)

    # Coupe diagonale nette de la bouche P90 (biseau 28° réaliste) + 4 évents latéraux/supérieurs (MANIFOLD) !
    apply_boolean_cut_list(
        obj_comp,
        [
            # Biseau diagonal réaliste sur le nez du compensateur P90 (réduit le relèvement) !
            _cut_box(0.072, 0.110, 0.110, (0.742, 0.132, 0.0), (0.0, 0.0, -0.50), mat="steel_barrel"),
            # 2 paires d'évents latéraux/supérieurs
            _cut_box(0.030, 0.018, 0.095, (0.618, 0.095, 0.0), mat="bore_dark"),
            _cut_box(0.030, 0.018, 0.095, (0.660, 0.095, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 3) Canon interne 263 mm, lentilles saphir du Ring Sight, collecteur fibre optique supérieur,
    #    rails Picatinny latéraux courts & leviers d'armement ambidextres !
    acc = MeshBuilder("steel_barrel", uv_scale=4.5)
    # Canon acier forgé à froid 263 mm (X = -0.140 à +0.575, Y = +0.088)
    acc.hollow_tube(0.0215, 0.0085, 0.715, 32, "x", (0.218, 0.088, 0.0), mat_outer="steel_barrel", mat_inner="bore_dark")
    # Manchon de chambre renforcé arrière
    acc.cylinder(0.028, 0.028, 0.115, 24, "x", (-0.082, 0.088, 0.0), mat="steel_bolt")

    # Lentilles saphir avant & arrière du viseur réflexe intégré Ring Sight (Y = +0.296)
    acc.cylinder(0.0285, 0.0285, 0.008, 28, "x", (0.455, 0.296, 0.0), mat="optic_glass")
    acc.cylinder(0.0265, 0.0265, 0.008, 28, "x", (0.298, 0.296, 0.0), mat="optic_glass")
    # Collecteur de lumière fibre optique vert-ambre au sommet du viseur Ring Sight + mires de secours
    acc.box(0.105, 0.012, 0.026, (0.378, 0.344, 0.0), bevel=0.003, mat="fiber_optic")
    for side in (-1.0, 1.0):
        # Mires mécaniques d'urgence intégrées sur les flancs du pont optique
        acc.box(0.018, 0.018, 0.012, (0.455, 0.344, side * 0.048), bevel=0.002, mat="alu_receiver")
        acc.box(0.018, 0.018, 0.012, (0.295, 0.344, side * 0.048), bevel=0.002, mat="alu_receiver")
        # Mini-rails Picatinny latéraux (5 encoches) placés proprement au-dessus de l'arche ouverte !
        acc.picatinny_side(0.300, 0.460, 0.284, side * 0.058, side, slots=5, mat="alu_receiver")
        # LEVIERS D'ARMEMENT AMBIDEXTRES NOIRS CRANTÉS SUR LES 2 FLANCS (X = +0.445, Y = +0.135) !
        acc.box(0.064, 0.028, 0.026, (0.445, 0.135, side * 0.072), bevel=0.004, mat="fn_polymer_dark")
        for dx in (-0.016, 0.0, 0.016):
            acc.box(0.006, 0.024, 0.006, (0.445 + dx, 0.135, side * 0.086), bevel=0.001, mat="alu_receiver")

    acc_obj = acc.to_object("__p90_barrel_acc", mats, col)
    return _join_into(obj_rec, [obj_comp, acc_obj])


BUILDERS = {
    "p90_carcasse": build_p90_carcasse,
    "p90_culasse": build_p90_culasse,
    "p90_percuteur": build_p90_percuteur,
    "p90_chargeur": build_p90_chargeur,
    "p90_rampe_rotative": build_p90_rampe_rotative,
    "p90_canon_visee": build_p90_canon_visee,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("P90StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.4, -3.2, 2.5), (54, 0, 38), 460.0, 2.4, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.2, 1.4), (68, 0, -48), 210.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-0.8, 3.0, 2.2), (122, 0, -158), 340.0, 2.0, (0.76, 0.90, 1.0)),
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

    # 1) Vue 3/4 Droit complète (silhouette bullpup double trou, chargeur translucide 50 coups, Ring Sight, compensateur oblique)
    aim_and_render("p90_hd_right.png", (0.45, 0.36, 2.85), (-0.06, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète
    aim_and_render("p90_hd_left.png", (-0.45, 0.36, -2.85), (-0.06, 0.02, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-haut (chargeur polycarbonate fumé translucide laissant voir les 5.7×28mm, rampe 90°, Ring Sight, compensateur)
    aim_and_render("p90_hd_detail.png", (0.85, 0.82, 1.35), (0.05, 0.14, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 6 composants incluant chargeur 50 coups, rampe rotative 90°, culasse double ressort, percuteur, bloc canon/Ring Sight)
    aim_and_render("p90_hd_exploded.png", (0.65, 0.48, 4.65), (0.05, 0.06, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "fn-p90"), None)
    if not arme:
        raise RuntimeError("Arme 'fn-p90' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_fn-p90")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 280.0
    ld.size = 2.4
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.4, -2.8, 2.5)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_fn-p90", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "fn-p90"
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
    print(f"[FN P90 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[FN P90 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
