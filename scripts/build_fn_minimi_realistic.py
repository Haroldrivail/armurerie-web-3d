#!/usr/bin/env python3
"""
Modélisation haute fidélité de la FN Minimi / M249 SAW (5,56×45 mm OTAN — FN Herstal) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier acier soudé rectangulaire M249 : couloir d'alimentation gauche + puits de chargeur STANAG
  incliné à 45° à gauche, fenêtre d'éjection droite, levier d'armement rabattable droit, garde-main inférieur
  polymère ventilé, pare-chaleur acier perforé (12 ouïes MANIFOLD), poignée pistolet SAW & tube de gaz
- Capot supérieur articulé à rail Picatinny 13 encoches, hausse tambour réglable M249 à oreilles protectrices
  et double verrou arrière, abritant le panneau interne à cliquets d'entraînement de bande M27 (niveau 3)
- Ensemble mobile à culasse ouverte : porte-culasse lourd + tête rotative 2 tenons + long piston de gaz chromé
  + ressort récupérateur hélicoïdal
- Canon lourd 465 mm à changement rapide muni de sa célèbre POIGNÉE DE TRANSPORT RABATTABLE inclinée à droite,
  régulateur de gaz, guidon protégé à ailettes, cache-flamme 5 fentes MANIFOLD et bipied lourd télescopique
  déployé à larges patins crantés SAW
- Crosse M249 SAW ajourée (découpe triangulaire MANIFOLD) à tampon hydraulique interne chromé et appui-épaule
  métallique rabattable sur le dos
- Caissette rigide 200 coups en polymère VERT OLIVE MILITAIRE nervurée sous le boîtier avec BANDE MAÎLLÉE M27
  SPECTACULAIRE de 9 cartouches 5,56×45 mm laiton/cuivre montant en arche vers le couloir d'alimentation gauche !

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
BLEND_PATH = ROOT / "blender" / "fn-minimi.blend"
GLB_PATH = ROOT / "public" / "models" / "fn_minimi.glb"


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
    """Génère les textures PBR : acier parkérisé militaire M249 & polymère micro-grainé (crosse / caissette OD)."""
    size = 256
    rng = np.random.default_rng(1974)

    # 1) Polymère militaire micro-grainé isotrope
    h_poly = rng.normal(0.0, 0.34, (size, size))
    px = (np.roll(h_poly, -1, axis=1) - np.roll(h_poly, 1, axis=1)) * 0.72
    py = (np.roll(h_poly, -1, axis=0) - np.roll(h_poly, 1, axis=0)) * 0.72
    pz = np.ones_like(px)
    pinv = 1.0 / np.sqrt(px * px + py * py + pz * pz)
    poly_norm = np.stack([0.5 - px * pinv * 0.5, 0.5 - py * pinv * 0.5, 0.5 + pz * pinv * 0.5, np.ones_like(px)], axis=-1)
    r_poly = np.clip(0.76 + h_poly * 0.08, 0.64, 0.88)
    poly_rough = np.stack([r_poly, r_poly, r_poly, np.ones_like(r_poly)], axis=-1)

    # 2) Acier soudé parkérisé mat FN Herstal
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    _, vv = np.meshgrid(v, v)
    h_met = rng.normal(0.0, 0.25, (size, size)) + np.sin(2.0 * np.pi * vv * 48.0) * 0.04
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.42
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.42
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "poly_normal": _make_image("M249_Poly_Normal", poly_norm, "Non-Color"),
        "poly_rough": _make_image("M249_Poly_Rough", poly_rough, "Non-Color"),
        "metal_normal": _make_image("M249_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Acier soudé parkérisé gris-charbon militaire FN M249
        "steel_parkerized": {
            "color": (0.048, 0.052, 0.060, 1.0),
            "metallic": 0.86,
            "roughness": 0.40,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.18,
        },
        # Acier sombre contrasté (canon, bipied, rail Picatinny, pare-chaleur, maillons M27)
        "steel_dark": {
            "color": (0.026, 0.029, 0.035, 1.0),
            "metallic": 0.88,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.14,
        },
        # Polymère noir mat FN (crosse SAW, poignée pistolet, garde-main, poignée de transport canon)
        "polymer_black": {
            "color": (0.018, 0.020, 0.024, 1.0),
            "metallic": 0.0,
            "roughness": 0.74,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["poly_rough"],
        },
        # Polymère VERT OLIVE OTAN emblématique de la caissette 200 coups M249 SAW !
        "box_od_green": {
            "color": (0.045, 0.082, 0.036, 1.0),
            "metallic": 0.0,
            "roughness": 0.72,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.24,
            "rough_tex": textures["poly_rough"],
        },
        "rubber_black": {
            "color": (0.013, 0.014, 0.017, 1.0),
            "metallic": 0.0,
            "roughness": 0.90,
            "coat": 0.0,
        },
        # Acier allié / chromé (piston long, culasse, tampon hydraulique, cliquets d'alimentation)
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
        # Cartouches 5,56×45 mm OTAN de la bande maillée M27 (laiton brillant + ogive cuivre !)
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
        mat = bpy.data.materials.new(name=f"Mat_M249_{key}")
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

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.048,
        slots: int = 13,
        mat: str | None = "steel_dark",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.54
        self.box(total_len, 0.011, width * 0.72, (cx, y + 0.002, z), bevel=0.001, mat=mat)
        for k in range(slots):
            tx = x_start + (k + 0.5) * step
            self.box(tooth_len, 0.009, width, (tx, y + 0.010, z), bevel=0.001, mat=mat)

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


# ==================== SCULPTURE DES 8 COMPOSANTS FN MINIMI (M249) ====================


def build_minimi_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier acier soudé rectangulaire M249, couloir bande + puits STANAG 45° gauche, garde-main inférieur ventilé,
    pare-chaleur supérieur perforé (12 ouïes MANIFOLD), tube de gaz, poignée SAW & levier d'armement droit."""
    # 1) Boîtier acier soudé massif (X = -0.37 à +0.34, Y = -0.015 à +0.165, largeur 0.112) -> MANIFOLD !
    rec = MeshBuilder("steel_parkerized", uv_scale=3.4)
    rec.box(0.710, 0.178, 0.112, (-0.015, 0.075, 0.0), bevel=0.007, segments=2, mat="steel_parkerized")
    obj_rec = rec.to_object("minimi_boitier", mats, col)

    apply_boolean_cut_list(
        obj_rec,
        [
            # Cavité interne culasse & plateau d'alimentation
            _cut_box(0.660, 0.132, 0.084, (-0.010, 0.095, 0.0), mat="bore_dark"),
            # Couloir latéral d'entrée de bande M27 à gauche (-Z)
            _cut_box(0.185, 0.048, 0.060, (0.085, 0.138, -0.050), mat="steel_dark"),
            # Fenêtre d'éjection des douilles & maillons à droite (+Z)
            _cut_box(0.175, 0.068, 0.060, (0.045, 0.085, 0.050), mat="steel_dark"),
            # Rainure du levier d'armement droit (+Z)
            _cut_box(0.360, 0.020, 0.050, (-0.125, 0.062, 0.052), mat="steel_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) PARE-CHALEUR SUPÉRIEUR ACIER PERFORÉ EMBLÉMATIQUE DE LA M249 SAW (X = +0.28 à +0.69) -> 12 ouïes MANIFOLD !
    hs = MeshBuilder("steel_dark", uv_scale=4.2)
    hs.box(0.410, 0.062, 0.078, (0.485, 0.145, 0.0), bevel=0.010, segments=2, mat="steel_dark")
    obj_hs = hs.to_object("__minimi_heatshield", mats, col)

    hs_cuts: list[MeshBuilder] = [
        _cut_cyl(0.028, 0.450, 20, "x", (0.485, 0.120, 0.0), mat="bore_dark"),
    ]
    for k in range(6):
        hx = 0.330 + k * 0.062
        hs_cuts.append(_cut_cyl(0.0105, 0.110, 14, "z", (hx, 0.152, 0.0), mat="bore_dark"))
        hs_cuts.append(_cut_cyl(0.0095, 0.060, 14, "y", (hx, 0.176, 0.0), mat="bore_dark"))
    apply_boolean_cut_list(obj_hs, hs_cuts, mats, col, solver="MANIFOLD")

    # 3) GARDE-MAIN INFÉRIEUR POLYMÈRE VENTILÉ M249 SAW (X = +0.28 à +0.72, Y = -0.025 à +0.082) -> 6 fentes MANIFOLD !
    hg = MeshBuilder("polymer_black", uv_scale=4.0)
    hg.box(0.440, 0.092, 0.094, (0.500, 0.032, 0.0), bevel=0.010, segments=2, mat="polymer_black")
    obj_hg = hg.to_object("__minimi_hg", mats, col)
    hg_cuts: list[MeshBuilder] = [
        _cut_box(0.470, 0.062, 0.066, (0.500, 0.056, 0.0), mat="bore_dark"),
    ]
    for k in range(5):
        gx = 0.365 + k * 0.068
        hg_cuts.append(_cut_box(0.028, 0.026, 0.120, (gx, 0.032, 0.0), mat="polymer_black"))
    apply_boolean_cut_list(obj_hg, hg_cuts, mats, col, solver="MANIFOLD")

    # 4) Détails externes signature M249 :
    #    - Puits de chargeur STANAG 5,56 mm incliné à 45° côté gauche (-Z) + volet anti-poussière !
    #    - Poignée pistolet M249 SAW + pontet + queue de détente + sûreté transversale bague rouge
    #    - Levier d'armement rabattable côté droit (+Z) + tube de gaz sous canon + glissière d'accroche caissette !
    det = MeshBuilder("steel_dark", uv_scale=4.5)

    # Puits de chargeur STANAG incliné à 45° sur le flanc gauche (devant le couloir de bande — zéro chevauchement !)
    det.box(0.115, 0.088, 0.048, (0.235, 0.032, -0.070), (0.68, 0.0, 0.0), bevel=0.004, mat="steel_parkerized")
    det.box(0.108, 0.014, 0.044, (0.235, -0.002, -0.098), (0.68, 0.0, 0.0), bevel=0.002, mat="steel_dark")

    # Tube de gaz cylindrique sous le canon allant du boîtier jusqu'au bloc gaz / bipied (X = +0.25 à +0.77, Y = +0.052)
    det.hollow_tube(0.022, 0.015, 0.520, 24, "x", (0.510, 0.052, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")

    # Levier d'armement rabattable droit (+Z) dans sa rainure
    det.box(0.038, 0.018, 0.056, (0.045, 0.062, 0.076), bevel=0.003, mat="steel_dark")
    det.cylinder(0.012, 0.012, 0.068, 16, "x", (0.020, 0.062, 0.104), mat="polymer_black")

    # Rail Picatinny court sous le garde-main avant + sabot d'accroche de la caissette 200 coups
    det.box(0.240, 0.014, 0.044, (0.520, -0.018, 0.0), bevel=0.002, mat="steel_dark")
    det.box(0.185, 0.020, 0.078, (0.065, -0.020, 0.0), bevel=0.002, mat="steel_dark")

    # POIGNÉE PISTOLET M249 SAW + PONTET LOURD + DÉTENTE + SÛRETÉ BAGUE ROUGE !
    det.profile_xy(
        [
            (-0.345, -0.010),
            (-0.238, -0.010),
            (-0.268, -0.095),
            (-0.312, -0.245),
            (-0.415, -0.232),
            (-0.365, -0.088),
        ],
        thickness=0.066,
        bevel=0.011,
        segments=2,
        mat="polymer_black",
    )
    det.profile_xy(
        [
            (-0.250, -0.010),
            (-0.232, -0.108),
            (-0.045, -0.108),
            (-0.025, -0.010),
            (-0.042, -0.010),
            (-0.058, -0.092),
            (-0.218, -0.092),
            (-0.234, -0.010),
        ],
        thickness=0.036,
        bevel=0.003,
        mat="steel_dark",
    )
    det.profile_xy(
        [(-0.155, -0.006), (-0.132, -0.006), (-0.144, -0.048), (-0.125, -0.078), (-0.142, -0.082), (-0.162, -0.044)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_parkerized",
    )
    det.cylinder(0.008, 0.008, 0.084, 14, "z", (-0.235, 0.010, 0.0), mat="steel_dark")
    det.cylinder(0.0088, 0.0088, 0.006, 14, "z", (-0.235, 0.010, -0.040), mat="safety_red")

    det_obj = det.to_object("__minimi_boitier_det", mats, col)
    return _join_into(obj_rec, [obj_hs, obj_hg, det_obj])


def build_minimi_capot(mats: dict[str, Any], col: Any) -> Any:
    """Capot d'alimentation supérieur articulé M249 : rail Picatinny 13 encoches, hausse tambour à oreilles & double verrou."""
    mb = MeshBuilder("steel_parkerized", uv_scale=3.8)
    # Coque du capot supérieur articulé posée sur le boîtier (X = -0.355 à +0.265, Y = +0.165 à +0.206)
    mb.box(0.620, 0.040, 0.114, (-0.045, 0.184, 0.0), bevel=0.006, segments=2, mat="steel_parkerized")
    # Charnière frontale + double bouton-verrou latéral arrière de déverrouillage du capot
    mb.cylinder(0.014, 0.014, 0.122, 16, "z", (0.265, 0.172, 0.0), mat="steel_dark")
    for side in (-1.0, 1.0):
        mb.box(0.048, 0.032, 0.016, (-0.335, 0.184, side * 0.062), bevel=0.003, mat="steel_dark")

    # Rail Picatinny 13 encoches intégré au sommet du capot M249 (X = -0.18 à +0.24, Y = +0.204)
    mb.picatinny_rail(-0.185, 0.245, 0.204, 0.0, width=0.048, slots=13, mat="steel_dark")

    # HAUSSE ARRIÈRE RÉGLABLE EMBLÉMATIQUE M249 SAW (tambour d'élévation & dérive + oreilles protectrices à X = -0.275) !
    mb.box(0.095, 0.032, 0.066, (-0.275, 0.218, 0.0), bevel=0.003, mat="steel_dark")
    for side in (-1.0, 1.0):
        mb.profile_xy(
            [(-0.315, 0.228), (-0.235, 0.228), (-0.248, 0.282), (-0.302, 0.282)],
            thickness=0.008,
            z_center=side * 0.028,
            bevel=0.0015,
            mat="steel_dark",
        )
    # Tambour gradué de réglage de hausse + molette de dérive
    mb.cylinder(0.018, 0.018, 0.026, 20, "z", (-0.275, 0.252, 0.0), mat="steel_parkerized")
    mb.cylinder(0.014, 0.014, 0.018, 16, "z", (-0.275, 0.252, 0.038), mat="steel_dark")

    return mb.to_object("minimi_capot", mats, col)


def build_minimi_cliquets(mats: dict[str, Any], col: Any) -> Any:
    """Panneau interne à cliquets d'entraînement de la bande M27 (levier de came + double griffe indexeuse acier)."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    # Platine interne sous le capot (X = -0.12 à +0.18, Y = +0.160)
    mb.box(0.285, 0.012, 0.088, (0.030, 0.160, 0.0), bevel=0.002, mat="steel_bolt")
    # Levier de came courbe actionné par l'ensemble mobile + 2 griffes/cliquets d'entraînement de bande M27 !
    mb.box(0.185, 0.014, 0.022, (0.045, 0.150, 0.0), (0.0, 0.22, 0.0), bevel=0.002, mat="steel_chrome")
    for px in (0.025, 0.115):
        mb.box(0.034, 0.024, 0.032, (px, 0.146, -0.022), bevel=0.002, mat="steel_chrome")
        mb.spring(0.006, 0.0016, 0.042, turns=10.0, axis="z", pos=(px, 0.152, 0.018), mat="steel_spring")
    return mb.to_object("minimi_cliquets", mats, col)


def build_minimi_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Ensemble mobile tir culasse ouverte : porte-culasse lourd + culasse rotative 2 tenons + piston long chromé + ressort."""
    mb = MeshBuilder("steel_bolt", uv_scale=5.0)
    # Porte-culasse lourd rectangulaire (X = -0.26 à +0.14, Y = +0.088) + tête rotative chromée 2 tenons
    mb.box(0.385, 0.068, 0.062, (-0.065, 0.090, 0.0), bevel=0.005, mat="steel_bolt")
    mb.cylinder(0.020, 0.020, 0.088, 22, "x", (0.145, 0.118, 0.0), mat="steel_chrome")
    for side in (-1.0, 1.0):
        mb.box(0.026, 0.018, 0.014, (0.172, 0.118, side * 0.022), bevel=0.0015, mat="steel_chrome")
    # LONG PISTON DE GAZ CHROMÉ SOUS LE PORTE-CULASSE (X = +0.08 à +0.72, Y = +0.052) !
    mb.cylinder(0.011, 0.011, 0.620, 20, "x", (0.400, 0.052, 0.0), mat="steel_chrome")
    mb.cylinder(0.014, 0.014, 0.065, 22, "x", (0.695, 0.052, 0.0), mat="steel_chrome")
    # Tige-guide & gros ressort récupérateur arrière
    mb.cylinder(0.006, 0.006, 0.280, 14, "x", (-0.235, 0.095, 0.0), mat="steel_chrome")
    mb.spring(0.013, 0.0028, 0.260, turns=18.0, axis="x", pos=(-0.235, 0.095, 0.0), mat="steel_spring")
    return mb.to_object("minimi_ensemble_mobile", mats, col)


def build_minimi_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd 465 mm à changement rapide, POIGNÉE DE TRANSPORT RABATTABLE inclinée à droite,
    bloc gaz + régulateur, guidon protégé à ailettes & cache-flamme 5 fentes MANIFOLD."""
    # 1) Canon lourd 465 mm (X = +0.20 à +1.18, axe Y = +0.118, alésage 5,56 mm)
    mb = MeshBuilder("steel_dark", uv_scale=3.8)
    mb.hollow_tube(0.0245, 0.0085, 0.960, 32, "x", (0.680, 0.118, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
    # Manchon de chambre massif + levier de verrouillage rapide du canon
    mb.cylinder(0.032, 0.032, 0.145, 28, "x", (0.275, 0.118, 0.0), mat="steel_parkerized")

    # 2) BLOC GAZ, RÉGULATEUR 2 POSITIONS & GUIDON PROTÉGÉ M249 (X = +0.785) !
    mb.box(0.068, 0.118, 0.042, (0.785, 0.092, 0.0), bevel=0.004, mat="steel_dark")
    mb.cylinder(0.018, 0.018, 0.058, 18, "x", (0.835, 0.052, 0.0), mat="steel_parkerized")
    # Tour de guidon haute + 2 oreilles protectrices inclinées + lame de guidon
    mb.profile_xy(
        [(0.752, 0.145), (0.822, 0.145), (0.808, 0.272), (0.768, 0.272)],
        thickness=0.032,
        bevel=0.003,
        mat="steel_dark",
    )
    for side in (-1.0, 1.0):
        mb.box(0.036, 0.052, 0.007, (0.788, 0.278, side * 0.018), bevel=0.0015, mat="steel_dark")
    mb.cylinder(0.0028, 0.0032, 0.034, 10, "y", (0.788, 0.276, 0.0), mat="steel_chrome")

    # 3) CÉLÈBRE POIGNÉE DE TRANSPORT DU CANON M249 SAW (inclinée à +30° côté droit +Z, X = +0.52 à +0.74) !
    mb.cylinder(0.030, 0.030, 0.036, 24, "x", (0.735, 0.118, 0.0), mat="steel_parkerized")
    mb.box(0.022, 0.125, 0.016, (0.735, 0.180, 0.038), (0.52, 0.0, 0.0), bevel=0.002, mat="steel_parkerized")
    mb.cylinder(0.010, 0.010, 0.185, 16, "x", (0.640, 0.232, 0.068), mat="steel_parkerized")
    # Manchon de préhension cylindrique polymère noir nervuré de la poignée de transport M249 !
    mb.cylinder(0.021, 0.021, 0.155, 22, "x", (0.625, 0.232, 0.068), mat="polymer_black")
    for k in range(5):
        mb.cylinder(0.0225, 0.0225, 0.010, 22, "x", (0.568 + k * 0.028, 0.232, 0.068), mat="rubber_black")

    obj_bar = mb.to_object("minimi_canon", mats, col)

    # 4) CACHE-FLAMME CAGE D'OISEAU M249 À 5 FENTES LONGITUDINALES USINÉES EN MANIFOLD (X = +1.155 à +1.275) !
    fh = MeshBuilder("steel_dark", uv_scale=5.0)
    fh.hollow_tube(0.0235, 0.0115, 0.125, 28, "x", (1.215, 0.118, 0.0), crown=0.004, mat_outer="steel_dark", mat_inner="bore_dark")
    obj_fh = fh.to_object("__minimi_fh", mats, col)
    fh_cuts = []
    for k in range(5):
        ang = 2.0 * math.pi * k / 5 + math.pi / 2
        sy = 0.118 + 0.018 * math.cos(ang)
        sz = 0.018 * math.sin(ang)
        fh_cuts.append(_cut_box(0.064, 0.018, 0.009, (1.222, sy, sz), (ang, 0.0, 0.0), mat="bore_dark"))
    apply_boolean_cut_list(obj_fh, fh_cuts, mats, col, solver="MANIFOLD")

    return _join_into(obj_bar, [obj_fh])


def build_minimi_bipied(mats: dict[str, Any], col: Any) -> Any:
    """Bipied lourd M249 SAW déployé sur collier de tube de gaz : jambes embouties télescopiques & larges patins crantés."""
    mb = MeshBuilder("steel_dark", uv_scale=4.5)
    # Collier pivotant solidement fixé sous le tube de gaz (X = +0.725, Y = +0.052)
    mb.hollow_tube(0.030, 0.022, 0.054, 24, "x", (0.725, 0.052, 0.0), mat_outer="steel_dark", mat_inner="bore_dark")
    mb.box(0.056, 0.044, 0.105, (0.725, 0.006, 0.0), bevel=0.004, mat="steel_parkerized")

    # 2 jambes télescopiques crantées déployées (±26° en Z, +10° vers l'avant) jusqu'au sol (Y = -0.36)
    for side in (-1.0, 1.0):
        rx = side * math.radians(-26.0)
        rz = math.radians(10.0)
        mb.cylinder(0.015, 0.015, 0.026, 16, "x", (0.725, -0.004, side * 0.054), mat="steel_dark")
        # Jambe emboutie supérieure (section U / rectangulaire caractéristique M249 !)
        mb.box(0.026, 0.210, 0.022, (0.742, -0.098, side * 0.102), (rx, 0.0, rz), bevel=0.003, mat="steel_dark")
        # Collier cranté + tube coulissant inférieur
        mb.box(0.030, 0.026, 0.026, (0.760, -0.192, side * 0.148), (rx, 0.0, rz), bevel=0.002, mat="steel_parkerized")
        mb.cylinder(0.011, 0.011, 0.175, 16, "y", (0.776, -0.275, side * 0.188), (rx, 0.0, rz), mat="steel_chrome")
        # LARGES PATINS CRANTÉS COURBES SAW (spade feet) !
        fx, fy, fz = 0.796, -0.358, side * 0.228
        mb.box(0.072, 0.018, 0.058, (fx, fy, fz), bevel=0.003, mat="steel_dark")
        mb.box(0.014, 0.024, 0.056, (fx + 0.030, fy - 0.012, fz), (0.0, 0.0, 0.22), bevel=0.002, mat="steel_dark")
        mb.box(0.014, 0.024, 0.056, (fx - 0.030, fy - 0.012, fz), (0.0, 0.0, -0.22), bevel=0.002, mat="steel_dark")

    return mb.to_object("minimi_bipied", mats, col)


def build_minimi_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse fixe ajourée M249 SAW (découpe triangulaire MANIFOLD), tampon hydraulique chromé interne,
    appui-épaule rabattable acier sur le dos & sabot amortisseur caoutchouc strié."""
    # 1) Corps de crosse polymère noir M249 SAW (X = -1.03 à -0.37) -> découpe triangulaire allégée MANIFOLD !
    stock = MeshBuilder("polymer_black", uv_scale=3.8)
    stock.profile_xy(
        [
            (-1.020, 0.125),
            (-0.370, 0.145),
            (-0.370, 0.012),
            (-0.460, -0.020),
            (-0.985, -0.155),
            (-1.020, -0.155),
        ],
        thickness=0.088,
        bevel=0.010,
        segments=2,
        mat="polymer_black",
    )
    obj_st = stock.to_object("minimi_crosse", mats, col)

    # Grande découpe triangulaire emblématique de la crosse M249 SAW !
    tri_cut = MeshBuilder("polymer_black")
    tri_cut.profile_xy(
        [
            (-0.920, 0.058),
            (-0.565, 0.078),
            (-0.565, 0.018),
            (-0.920, -0.082),
        ],
        thickness=0.140,
        bevel=0.0,
        mat="polymer_black",
    )
    apply_boolean_cut_list(obj_st, [tri_cut], mats, col, solver="MANIFOLD")

    # 2) Tampon hydraulique interne chromé (visible en vue éclatée !), appui-épaule fil acier rabattable & sabot strié !
    det = MeshBuilder("steel_dark", uv_scale=4.5)
    # Tampon hydraulique cylindrique chromé s'emboîtant à l'arrière du boîtier (X = -0.58 à -0.32)
    det.cylinder(0.026, 0.026, 0.255, 22, "x", (-0.445, 0.088, 0.0), mat="steel_chrome")
    det.cylinder(0.014, 0.014, 0.045, 18, "x", (-0.305, 0.088, 0.0), mat="rubber_black")
    # 2 grosses goupilles de fixation de crosse
    for py in (0.122, 0.036):
        det.cylinder(0.010, 0.010, 0.102, 16, "z", (-0.388, py, 0.0), mat="steel_dark")

    # Appui-épaule métallique rabattable emblématique sur le dos de la crosse M249 SAW !
    det.box(0.245, 0.014, 0.076, (-0.880, 0.142, 0.0), (0.0, 0.0, 0.03), bevel=0.003, mat="steel_parkerized")
    det.cylinder(0.010, 0.010, 0.088, 14, "z", (-1.005, 0.132, 0.0), mat="steel_dark")

    # Sabot caoutchouc amortisseur strié épais
    det.box(0.038, 0.288, 0.092, (-1.036, -0.016, 0.0), bevel=0.008, segments=2, mat="rubber_black")

    det_obj = det.to_object("__minimi_crosse_det", mats, col)
    return _join_into(obj_st, [det_obj])


def build_minimi_boite(mats: dict[str, Any], col: Any) -> Any:
    """Caissette 200 coups polymère VERT OLIVE OTAN nervurée sous le boîtier + BANDE MAILLÉE M27 de 9 cartouches 5,56×45 mm !"""
    mb = MeshBuilder("box_od_green", uv_scale=3.8)
    # 1) CAISSETTE 200 COUPS POLYMÈRE VERT OLIVE MILITAIRE (X = -0.085 à +0.235, Y = -0.265 à -0.025, Z = -0.105 à +0.095)
    mb.box(0.320, 0.235, 0.198, (0.075, -0.148, -0.005), bevel=0.014, segments=2, mat="box_od_green")
    # Couvercle supérieur noir + clip métallique d'accroche sous le boîtier
    mb.box(0.326, 0.026, 0.204, (0.075, -0.032, -0.005), bevel=0.006, mat="polymer_black")
    mb.box(0.145, 0.024, 0.068, (0.065, -0.015, 0.0), bevel=0.002, mat="steel_dark")

    # 5 nervures de renfort verticales moulées sur chaque flanc de la caissette OD Green M249 !
    for side in (-1.0, 1.0):
        for k in range(5):
            rx = -0.035 + k * 0.055
            mb.box(0.016, 0.185, 0.008, (rx, -0.152, -0.005 + side * 0.101), bevel=0.002, mat="box_od_green")

    # 2) BANDE DÉSINTÉGRABLE M27 SPECTACULAIRE DE 9 CARTOUCHES 5,56×45 mm OTAN LAITON/CUIVRE MONTANT EN ARCHE À GAUCHE (-Z) !
    # Courbe fluide sortant du haut-gauche de la caissette (Y = -0.02, Z = -0.098) vers le plateau d'alimentation (Y = +0.138, Z = -0.048) !
    n_rds = 9
    for k in range(n_rds):
        t = k / (n_rds - 1)
        # Trajectoire en arc tendu le long du flanc gauche (-Z)
        cy = -0.020 + t * 0.158
        cz = -0.098 - 0.024 * math.sin(math.pi * t) + t * 0.050
        # Inclinaison naturelle suivant la tangente de l'arche
        rot_x = math.radians(-18.0 + 36.0 * t)
        # Cartouche 5,56×45 mm OTAN (étui laiton + collet + ogive cuivre FMJ pointant vers l'avant +X)
        mb.cylinder(0.0082, 0.0092, 0.088, 14, "x", (0.055, cy, cz), (rot_x, 0.0, 0.0), mat="brass")
        mb.cylinder(0.0055, 0.0082, 0.016, 14, "x", (0.107, cy, cz), (rot_x, 0.0, 0.0), mat="brass")
        mb.cylinder(0.0018, 0.0055, 0.032, 14, "x", (0.131, cy, cz), (rot_x, 0.0, 0.0), mat="copper")
        # Maillon acier noir M27 enserrant chaque cartouche !
        mb.hollow_tube(0.0108, 0.0086, 0.034, 14, "x", (0.072, cy, cz), (rot_x, 0.0, 0.0), mat_outer="steel_dark", mat_inner="steel_dark")

    return mb.to_object("minimi_boite", mats, col)


BUILDERS = {
    "minimi_boitier": build_minimi_boitier,
    "minimi_capot": build_minimi_capot,
    "minimi_cliquets": build_minimi_cliquets,
    "minimi_ensemble_mobile": build_minimi_ensemble_mobile,
    "minimi_canon": build_minimi_canon,
    "minimi_bipied": build_minimi_bipied,
    "minimi_crosse": build_minimi_crosse,
    "minimi_boite": build_minimi_boite,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("M249StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.6, -3.4, 2.6), (54, 0, 38), 500.0, 2.6, (1.0, 0.98, 0.94)),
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

    # 1) Vue 3/4 Droit complète (crosse ajourée SAW, caissette 200 coups OD Green, poignée canon inclinée, bipied déployé, cache-flamme)
    aim_and_render("m249_hd_right.png", (0.58, 0.34, 4.35), (0.08, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (BANDE MAILLÉE M27 5,56 mm laiton/cuivre montant dans le couloir, puits STANAG 45°, caissette OD Green)
    aim_and_render("m249_hd_left.png", (-0.58, 0.34, -4.35), (0.08, 0.02, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-gauche (bande maillée M27 laiton/cuivre, capot Picatinny + hausse tambour, pare-chaleur perforé & poignée canon)
    aim_and_render("m249_hd_detail.png", (-0.95, 0.50, -1.65), (0.12, 0.08, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 8 pièces incluant capot, panneau cliquets, piston long chromé, canon/bipied, tampon hydraulique, caissette + bande)
    aim_and_render("m249_hd_exploded.png", (0.85, 0.48, 6.75), (0.14, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "fn-minimi"), None)
    if not arme:
        raise RuntimeError("Arme 'fn-minimi' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_fn-minimi")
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

    root_empty = bpy.data.objects.new("weapon_fn-minimi", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "fn-minimi"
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
    print(f"[FN MINIMI M249 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[FN MINIMI M249 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
