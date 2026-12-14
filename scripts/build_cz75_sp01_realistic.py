#!/usr/bin/env python3
"""
Modélisation haute fidélité du CZ 75 SP-01 (Česká zbrojovka) dans Blender 5.3.1.
Produit :
  - blender/cz-75-sp01.blend (scène éditable avec textures PBR packées & piste NLA Explode)
  - public/models/cz75.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 12 noms `nomNoeud3D` et la hiérarchie récursive à 3 niveaux
définis dans src/generated/catalogue.generated.json.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bpy  # type: ignore
import bmesh  # type: ignore
import numpy as np  # type: ignore
from mathutils import Euler, Matrix, Vector  # type: ignore

WEB_ROOT = Path(__file__).resolve().parent.parent
GEN_JSON_PATH = WEB_ROOT / "src/generated/catalogue.generated.json"
BLEND_PATH = WEB_ROOT / "blender/cz-75-sp01.blend"
GLB_PATH = WEB_ROOT / "public/models/cz75.glb"

# Échelle de référence : 1 mm = 0.005 u (CZ 75 SP-01 : 207 mm = 1.035 u, angle poignée 18°)
GRIP_ANGLE_DEG = 18.0
GRIP_TAN = math.tan(math.radians(GRIP_ANGLE_DEG))


def g2b(x: float, y: float, z: float) -> Vector:
    return Vector((x, -z, y))


def grip_cx(y: float) -> float:
    """Centre X de la poignée CZ 75 SP-01 (angle 18°) en fonction de Y."""
    return -0.238 - (0.095 - y) * GRIP_TAN


# ==================== TEXTURES PBR PACKÉES ====================


def _make_blender_image(name: str, rgba: np.ndarray, colorspace: str = "sRGB") -> Any:
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.pack()
    return img


def _height_to_normal_rgba(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    out = np.empty((height.shape[0], height.shape[1], 4), dtype=np.float32)
    out[..., 0] = (nx / norm) * 0.5 + 0.5
    out[..., 1] = (ny / norm) * 0.5 + 0.5
    out[..., 2] = (nz / norm) * 0.5 + 0.5
    out[..., 3] = 1.0
    return out


def generate_pbr_textures() -> dict[str, Any]:
    """Génère les textures PBR packées : grain caoutchouc quadrillé CZ SP-01 et polycoat acier tchèque."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(2005)

    # 1) Plaquettes caoutchouc ergonomiques CZ SP-01 : quadrillage losange serré + grain tactile
    size = 256
    cells = 22
    u = np.linspace(0.0, cells, size, endpoint=False)
    v = np.linspace(0.0, cells, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    d1 = np.abs(((uu + vv) % 1.0) - 0.5) * 2.0
    d2 = np.abs(((uu - vv) % 1.0) - 0.5) * 2.0
    diamond = np.clip(1.0 - np.maximum(d1, d2) * 1.15, 0.0, 1.0)
    pebble = rng.normal(0.0, 0.055, (size, size)).astype(np.float32)
    h_grip = np.clip(diamond * 0.85 + pebble, 0.0, 1.0)

    textures["grip_normal"] = _make_blender_image("Tex_CZ_Grip_Normal", _height_to_normal_rgba(h_grip, 3.8), "Non-Color")

    rough_g = np.empty((size, size, 4), dtype=np.float32)
    rg = np.clip(0.90 - 0.14 * diamond + rng.normal(0.0, 0.02, (size, size)), 0.62, 0.96)
    rough_g[..., 0] = rg
    rough_g[..., 1] = rg
    rough_g[..., 2] = rg
    rough_g[..., 3] = 1.0
    textures["grip_rough"] = _make_blender_image("Tex_CZ_Grip_Rough", rough_g, "Non-Color")

    # 2) Finition Polycoat / acier nitruré CZ — micro-grain satiné uniforme
    s2 = 256
    base = rng.normal(0.5, 0.11, (s2, s2)).astype(np.float32)
    poly = (
        base * 0.45
        + np.roll(base, 1, axis=1) * 0.15
        + np.roll(base, -1, axis=1) * 0.15
        + np.roll(base, 1, axis=0) * 0.125
        + np.roll(base, -1, axis=0) * 0.125
    )
    h_poly = np.clip(poly, 0.0, 1.0)
    textures["poly_normal"] = _make_blender_image("Tex_CZ_Polycoat_Normal", _height_to_normal_rgba(h_poly, 0.70), "Non-Color")

    rough_p = np.empty((s2, s2, 4), dtype=np.float32)
    rp = np.clip(0.38 + (h_poly - 0.5) * 0.16, 0.28, 0.50)
    rough_p[..., 0] = rp
    rough_p[..., 1] = rp
    rough_p[..., 2] = rp
    rough_p[..., 3] = 1.0
    textures["poly_rough"] = _make_blender_image("Tex_CZ_Polycoat_Rough", rough_p, "Non-Color")

    return textures


# ==================== MATÉRIAUX CZ 75 SP-01 ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        "steel_polycoat": {
            "color": (0.015, 0.018, 0.022, 1.0),
            "metallic": 0.80,
            "roughness": 0.38,
            "coat": 0.12,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.22,
            "rough_tex": textures["poly_rough"],
        },
        "slide_nitride": {
            "color": (0.018, 0.021, 0.027, 1.0),
            "metallic": 0.88,
            "roughness": 0.32,
            "coat": 0.14,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.18,
            "rough_tex": textures["poly_rough"],
        },
        "steel_controls": {
            "color": (0.012, 0.014, 0.018, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.08,
        },
        "steel_match": {
            "color": (0.66, 0.69, 0.74, 1.0),
            "metallic": 0.96,
            "roughness": 0.18,
            "coat": 0.12,
        },
        "steel_spring": {
            "color": (0.38, 0.42, 0.48, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        "bore_dark": {
            "color": (0.006, 0.007, 0.009, 1.0),
            "metallic": 0.55,
            "roughness": 0.62,
            "coat": 0.0,
        },
        "rubber_smooth": {
            "color": (0.009, 0.010, 0.013, 1.0),
            "metallic": 0.0,
            "roughness": 0.84,
            "coat": 0.02,
        },
        "rubber_checkered": {
            "color": (0.008, 0.009, 0.012, 1.0),
            "metallic": 0.0,
            "roughness": 0.88,
            "coat": 0.0,
            "normal_tex": textures["grip_normal"],
            "normal_strength": 0.92,
            "rough_tex": textures["grip_rough"],
        },
        "mag_stainless": {
            "color": (0.48, 0.51, 0.56, 1.0),
            "metallic": 0.94,
            "roughness": 0.24,
            "coat": 0.10,
        },
        "follower_blue": {
            "color": (0.04, 0.18, 0.42, 1.0),
            "metallic": 0.0,
            "roughness": 0.52,
            "coat": 0.08,
        },
        "red_enamel": {
            "color": (0.80, 0.04, 0.03, 1.0),
            "metallic": 0.0,
            "roughness": 0.22,
            "coat": 0.30,
            "emissive": (0.68, 0.04, 0.03, 1.0),
            "emissive_strength": 0.35,
        },
        "tritium_dot": {
            "color": (0.86, 0.98, 0.88, 1.0),
            "metallic": 0.0,
            "roughness": 0.20,
            "coat": 0.20,
            "emissive": (0.18, 0.95, 0.42, 1.0),
            "emissive_strength": 0.95,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_CZ_{key}")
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

        if "normal_tex" in spec or "rough_tex" in spec:
            uv_node = nt.nodes.new("ShaderNodeTexCoord")
            uv_node.location = (-780, -120)
            map_node = nt.nodes.new("ShaderNodeMapping")
            map_node.location = (-580, -120)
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


def assign_box_uvs(bm: Any, scale: float = 4.5) -> None:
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
    def __init__(self, base_mat: str, uv_scale: float = 4.5) -> None:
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
        bevel: float = 0.002,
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
        bevel: float = 0.002,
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
        segments: int = 40,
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
        turns: float = 12.0,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: str | None = "steel_spring",
    ) -> None:
        sub = bmesh.new()
        steps = int(max(64, turns * 12))
        sides = 8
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

    def sweep_wire(
        self,
        points: list[tuple[float, float, float]],
        wire_r: float = 0.0044,
        sides: int = 8,
        mat: str | None = "steel_spring",
    ) -> None:
        if len(points) < 2:
            return
        sub = bmesh.new()
        vecs = [Vector(p) for p in points]
        rings = []
        up_ref = Vector((0.0, 0.0, 1.0))
        for idx, pt in enumerate(vecs):
            if idx == 0:
                t = (vecs[1] - vecs[0]).normalized()
            elif idx == len(vecs) - 1:
                t = (vecs[-1] - vecs[-2]).normalized()
            else:
                t = ((vecs[idx] - vecs[idx - 1]).normalized() + (vecs[idx + 1] - vecs[idx]).normalized())
                t = t.normalized() if t.length > 1e-6 else (vecs[idx + 1] - vecs[idx]).normalized()
            ref = up_ref if abs(t.dot(up_ref)) < 0.92 else Vector((1.0, 0.0, 0.0))
            n = t.cross(ref).normalized()
            b = t.cross(n).normalized()
            ring = []
            for s in range(sides):
                phi = 2.0 * math.pi * s / sides
                off = (n * math.cos(phi) + b * math.sin(phi)) * wire_r
                ring.append(sub.verts.new(pt + off))
            rings.append(ring)
        for k in range(len(rings) - 1):
            for s in range(sides):
                sn = (s + 1) % sides
                sub.faces.new((rings[k][s], rings[k + 1][s], rings[k + 1][sn], rings[k][sn]))
        sub.faces.new(tuple(reversed(rings[0])))
        sub.faces.new(tuple(rings[-1]))
        self._merge(sub, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), mat)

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
    assign_box_uvs(bm, 4.5)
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
    mat: str = "slide_nitride",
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
    mat: str = "bore_dark",
) -> MeshBuilder:
    c = MeshBuilder(mat)
    c.cylinder(r, r, length, segments, axis, pos, mat=mat)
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


def rounded_rect_ring(
    cx: float,
    cy: float,
    cz: float,
    hx: float,
    hz: float,
    chamfer: float = 0.015,
    back_bulge: float = 0.0,
    front_bulge: float = 0.0,
    n_corner: int = 4,
) -> list[tuple[float, float, float]]:
    c = min(chamfer, hx * 0.45, hz * 0.45)
    corners = [
        (hx - c, hz - c, 0.0, math.pi * 0.5),
        (-hx + c, hz - c, math.pi * 0.5, math.pi),
        (-hx + c, -hz + c, math.pi, math.pi * 1.5),
        (hx - c, -hz + c, math.pi * 1.5, math.pi * 2.0),
    ]
    pts: list[tuple[float, float, float]] = []
    for ox, oz, a0, a1 in corners:
        for k in range(n_corner):
            th = a0 + (a1 - a0) * (k / max(1, n_corner - 1))
            px = ox + c * math.cos(th)
            pz = oz + c * math.sin(th)
            if px < 0 and back_bulge != 0.0:
                px -= back_bulge * math.cos(math.pi * 0.5 * min(1.0, abs(pz) / max(hz, 1e-4)))
            if px > 0 and front_bulge != 0.0:
                px += front_bulge * math.cos(math.pi * 0.5 * min(1.0, abs(pz) / max(hz, 1e-4)))
            pts.append((cx + px, cy, cz + pz))
    return pts


def cz_low_profile_slide_section(
    x: float,
    y_bot: float,
    y_shoulder: float,
    y_top: float,
    hz_bot: float,
    hz_top: float,
) -> list[tuple[float, float, float]]:
    """Section fine à profil bas CZ 75 SP-01 : glissière étroite coulissant DANS la carcasse + sommet arrondi chanfreiné."""
    return [
        (x, y_bot, -hz_bot + 0.003),
        (x, y_bot + 0.003, -hz_bot),
        (x, y_shoulder, -hz_bot),
        (x, y_top - 0.008, -hz_top),
        (x, y_top, -hz_top * 0.58),
        (x, y_top, hz_top * 0.58),
        (x, y_top - 0.008, hz_top),
        (x, y_shoulder, hz_bot),
        (x, y_bot + 0.003, hz_bot),
        (x, y_bot, hz_bot - 0.003),
    ]


def frame_inverted_rail_section(x: float, y_bot: float, y_top: float, hz: float, ch_bot: float = 0.008) -> list[tuple[float, float, float]]:
    return [
        (x, y_bot, -hz + ch_bot),
        (x, y_bot + ch_bot, -hz),
        (x, y_top - 0.003, -hz),
        (x, y_top, -hz + 0.004),
        (x, y_top, hz - 0.004),
        (x, y_top - 0.003, hz),
        (x, y_bot + ch_bot, hz),
        (x, y_bot, hz - ch_bot),
    ]


# ==================== SCULPTURE DES 12 COMPOSANTS CZ 75 SP-01 ====================


def build_cz_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Culasse fine à profil bas CZ 75 SP-01 (coulisse DANS la carcasse) : stries inclinées avant/arrière + fenêtre d'éjection."""
    mb = MeshBuilder("slide_nitride", uv_scale=4.0)

    # Glissière étroite (hz = 0.0565 < carcasse 0.068) avec épaulement avant typique CZ 75 !
    mb.loft_rings(
        [
            cz_low_profile_slide_section(-0.422, 0.145, 0.212, 0.252, 0.0565, 0.044),
            cz_low_profile_slide_section(0.240, 0.145, 0.212, 0.252, 0.0565, 0.044),
            # Épaulement effilé avant signature CZ 75 !
            cz_low_profile_slide_section(0.285, 0.145, 0.210, 0.250, 0.0550, 0.039),
            cz_low_profile_slide_section(0.495, 0.145, 0.210, 0.250, 0.0550, 0.039),
            cz_low_profile_slide_section(0.515, 0.148, 0.208, 0.246, 0.0510, 0.036),
        ],
        closed_caps=True,
        mat="slide_nitride",
    )
    obj = mb.to_object("cz_culasse", mats, col)

    # Usinages Booléens CNC MANIFOLD
    cuts: list[MeshBuilder] = [
        # 1) Cavité interne avant/centrale (canon match + ressort récupérateur)
        _cut_box(0.545, 0.088, 0.082, (0.220, 0.180, 0.0), mat="slide_nitride"),
        # 2) Canal inférieur arrière + tunnel de percuteur
        _cut_box(0.415, 0.038, 0.078, (-0.210, 0.156, 0.0), mat="slide_nitride"),
        _cut_cyl(0.014, 0.420, 18, "x", (-0.215, 0.208, 0.0), mat="bore_dark"),
        # 3) Ouverture avant pour le canon match (et bague barrel bushing)
        _cut_cyl(0.0368, 0.060, 32, "x", (0.505, 0.208, 0.0), mat="bore_dark"),
        # 4) Ouverture avant inférieure pour la tige-guide du ressort récupérateur
        _cut_cyl(0.0195, 0.060, 24, "x", (0.505, 0.162, 0.0), mat="bore_dark"),
        # 5) Vraie fenêtre d'éjection ouverte sur le dessus et le flanc droit (+Z)
        _cut_box(0.146, 0.068, 0.110, (0.072, 0.228, 0.024), mat="slide_nitride"),
        # 6) Échancrure arrière inférieure pour le chien squelettisé
        _cut_box(0.055, 0.055, 0.034, (-0.415, 0.175, 0.0), mat="slide_nitride"),
        # 7) Encoche d'arrêtoir de culasse côté gauche (-Z)
        _cut_box(0.032, 0.018, 0.022, (0.048, 0.166, -0.054), (0.0, 0.0, 0.15), mat="slide_nitride"),
        # 8) Rainures de hausse et guidon à queue d'aronde
        _cut_box(0.038, 0.010, 0.120, (-0.370, 0.252, 0.0), mat="slide_nitride"),
        _cut_box(0.032, 0.008, 0.100, (0.468, 0.250, 0.0), mat="slide_nitride"),
    ]
    # 9) 11 stries d'armement arrière INCLINÉES vers l'avant (signature SP-01)
    tilt = math.radians(-12.0)
    for k in range(11):
        sx = -0.378 + k * 0.0155
        cuts.append(_cut_box(0.0062, 0.060, 0.012, (sx, 0.198, 0.056), (0.0, 0.0, tilt), mat="slide_nitride"))
        cuts.append(_cut_box(0.0062, 0.060, 0.012, (sx, 0.198, -0.056), (0.0, 0.0, tilt), mat="slide_nitride"))
    # 10) 6 stries d'armement avant INCLINÉES SP-01
    for k in range(6):
        sx = 0.308 + k * 0.0155
        cuts.append(_cut_box(0.0062, 0.056, 0.012, (sx, 0.198, 0.054), (0.0, 0.0, tilt), mat="slide_nitride"))
        cuts.append(_cut_box(0.0062, 0.056, 0.012, (sx, 0.198, -0.054), (0.0, 0.0, tilt), mat="slide_nitride"))

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # Accessoires intégrés à la glissière : extracteur externe latéral droit + bague frontale (bushing)
    acc = MeshBuilder("steel_controls", uv_scale=6.0)
    acc.box(0.092, 0.017, 0.010, (-0.038, 0.212, 0.055), bevel=0.0018, mat="steel_controls")
    acc.hollow_tube(0.041, 0.0355, 0.016, 32, "x", (0.514, 0.208, 0.0), mat_outer="steel_controls", mat_inner="bore_dark")
    acc_obj = acc.to_object("__cz_slide_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_cz_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur inertiel CZ 75 + ressort hélicoïdal + poussoir de sûreté automatique."""
    mb = MeshBuilder("steel_match", uv_scale=7.0)
    mb.cylinder(0.0046, 0.0072, 0.065, 16, "x", (-0.032, 0.208, 0.0), mat="steel_match")
    mb.cylinder(0.0092, 0.0092, 0.260, 18, "x", (-0.192, 0.208, 0.0), mat="steel_match")
    mb.spring(0.0122, 0.0025, 0.145, turns=12.0, axis="x", pos=(-0.180, 0.208, 0.0), mat="steel_spring")
    # Piston vertical de blocage automatique de percuteur (firing pin block)
    mb.cylinder(0.010, 0.010, 0.032, 16, "y", (-0.115, 0.196, 0.014), mat="steel_controls")
    return mb.to_object("cz_percuteur", mats, col)


def build_cz_visee(mats: dict[str, Any], col: Any) -> Any:
    """Organes de visée combat CZ SP-01 à queue d'aronde + 3 points tritium vert haute visibilité."""
    mb = MeshBuilder("steel_controls", uv_scale=7.0)
    # Hausse combat inclinée (type Novak / CZ SP-01) montée à queue d'aronde à X = -0.370
    mb.box(0.042, 0.010, 0.076, (-0.370, 0.254, 0.0), bevel=0.0018, mat="steel_controls")
    mb.profile_xy(
        [(-0.394, 0.256), (-0.346, 0.256), (-0.362, 0.282), (-0.392, 0.282)],
        thickness=0.025,
        z_center=-0.025,
        bevel=0.002,
        mat="steel_controls",
    )
    mb.profile_xy(
        [(-0.394, 0.256), (-0.346, 0.256), (-0.362, 0.282), (-0.392, 0.282)],
        thickness=0.025,
        z_center=0.025,
        bevel=0.002,
        mat="steel_controls",
    )
    # 2 points tritium verts arrière
    mb.cylinder(0.0046, 0.0046, 0.004, 14, "x", (-0.393, 0.271, -0.024), mat="tritium_dot")
    mb.cylinder(0.0046, 0.0046, 0.004, 14, "x", (-0.393, 0.271, 0.024), mat="tritium_dot")
    # Guidon avant rampe inclinée SP-01 + point tritium vert
    mb.profile_xy(
        [(0.448, 0.249), (0.488, 0.249), (0.482, 0.280), (0.456, 0.280)],
        thickness=0.018,
        bevel=0.0018,
        segments=1,
        mat="steel_controls",
    )
    mb.cylinder(0.0052, 0.0052, 0.004, 14, "x", (0.455, 0.269, 0.0), mat="tritium_dot")
    return mb.to_object("cz_visee", mats, col)


def build_cz_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd match 114 mm acier poli inox : bouche couronnée, double tenon supérieur + chambre & rampe."""
    mb = MeshBuilder("steel_match", uv_scale=4.5)
    # Tube match 114 mm affleurant la bague avant (X = +0.140 à +0.520)
    mb.hollow_tube(
        r_outer=0.0345,
        r_inner=0.0225,
        length=0.380,
        segments=40,
        axis="x",
        pos=(0.330, 0.208, 0.0),
        crown=0.0055,
        mat_outer="steel_match",
        mat_inner="bore_dark",
    )
    # Double tenon supérieur de verrouillage Browning-Petter (visible en vue éclatée / isolation !)
    for lx in (0.172, 0.212):
        mb.cylinder(0.0385, 0.0385, 0.018, 32, "x", (lx, 0.211, 0.0), mat="steel_match")
    # Bloc chambre carré poli verrouillé dans la fenêtre d'éjection (X = +0.000 à +0.145)
    mb.box(0.144, 0.076, 0.074, (0.072, 0.210, 0.0), bevel=0.004, segments=2, mat="steel_match")
    # Tenon inférieur camming kidney lug + rampe d'alimentation polie
    mb.profile_xy(
        [(0.012, 0.174), (0.120, 0.174), (0.112, 0.142), (0.032, 0.142)],
        thickness=0.044,
        bevel=0.003,
        mat="steel_match",
    )
    mb.profile_xy(
        [(-0.022, 0.150), (0.012, 0.178), (0.012, 0.164), (-0.012, 0.142)],
        thickness=0.036,
        bevel=0.002,
        mat="steel_match",
    )
    obj = mb.to_object("cz_canon", mats, col)

    # Perçage de la chambre 9x19mm
    apply_boolean_cut_list(
        obj,
        [_cut_cyl(0.0246, 0.165, 32, "x", (0.072, 0.208, 0.0), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )
    return obj


def build_cz_ressort_recup(mats: dict[str, Any], col: Any) -> Any:
    """Tige-guide pleine longueur + ressort récupérateur hélicoïdal sous le canon match."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)
    mb.cylinder(0.0095, 0.0095, 0.405, 20, "x", (0.312, 0.162, 0.0), mat="steel_controls")
    mb.cylinder(0.0185, 0.0185, 0.014, 24, "x", (0.112, 0.162, 0.0), mat="steel_controls")
    mb.cylinder(0.0175, 0.0175, 0.014, 24, "x", (0.510, 0.162, 0.0), mat="steel_controls")
    mb.spring(0.0170, 0.0034, 0.355, turns=17.0, axis="x", pos=(0.312, 0.162, 0.0), mat="steel_spring")
    return mb.to_object("cz_ressort_recup", mats, col)


def build_cz_carcasse(mats: dict[str, Any], col: Any) -> Any:
    """Carcasse tout acier CZ 75 SP-01 : RAILS INTERNES INVERSÉS (enveloppant la glissière !), dust cover Picatinny 3 slots, longue queue de castor."""
    # 1) Châssis supérieur & dust cover pleine longueur ENVELOPPANT LA GLISSIÈRE (hz = 0.068 > slide 0.0565 !)
    mb_upper = MeshBuilder("steel_polycoat", uv_scale=4.5)
    mb_upper.loft_rings(
        [
            frame_inverted_rail_section(-0.422, 0.104, 0.172, 0.068, 0.008),
            frame_inverted_rail_section(-0.180, 0.094, 0.172, 0.068, 0.008),
            frame_inverted_rail_section(0.220, 0.094, 0.172, 0.068, 0.008),
            frame_inverted_rail_section(0.505, 0.092, 0.172, 0.066, 0.008),
            frame_inverted_rail_section(0.524, 0.102, 0.168, 0.060, 0.008),
        ],
        closed_caps=True,
        mat="steel_polycoat",
    )
    obj_upper = mb_upper.to_object("cz_carcasse", mats, col)

    # Usinages Booléens MANIFOLD sur le châssis acier :
    # - Vrai canal interne de rails inversés (la glissière de largeur 0.113 coulisse DEDANS !)
    # - 3 encoches Picatinny MIL-STD-1913 + rainures latérales sur le dust cover lourd pleine longueur !
    frame_cuts: list[MeshBuilder] = [
        # Canal supérieur recevant la glissière interne CZ (largeur 0.115 dans la carcasse de 0.136 !)
        _cut_box(0.980, 0.060, 0.115, (0.060, 0.168, 0.0), mat="steel_polycoat"),
        # Cavité interne basse (détente, bloc canon, ressort)
        _cut_box(0.620, 0.044, 0.074, (0.045, 0.126, 0.0), mat="steel_polycoat"),
        # Fente passage détente
        _cut_box(0.095, 0.042, 0.036, (0.048, 0.090, 0.0), mat="steel_polycoat"),
        # Rainures latérales Picatinny sur le dust cover lourd (X = +0.255 à +0.525)
        _cut_box(0.275, 0.012, 0.018, (0.390, 0.108, 0.065), mat="steel_polycoat"),
        _cut_box(0.275, 0.012, 0.018, (0.390, 0.108, -0.065), mat="steel_polycoat"),
    ]
    # 3 encoches transversales Picatinny authentiques du SP-01 !
    for sx in (0.305, 0.375, 0.445):
        frame_cuts.append(_cut_box(0.022, 0.016, 0.145, (sx, 0.092, 0.0), mat="steel_polycoat"))

    apply_boolean_cut_list(obj_upper, frame_cuts, mats, col, solver="MANIFOLD")

    # 2) Poignée tout acier CZ 75 SP-01 (angle ergonomique 18°, puits de chargeur creux MANIFOLD)
    mb_grip = MeshBuilder("steel_polycoat", uv_scale=4.5)
    grip_stations = [
        (0.105, 0.132, 0.061, 0.018, 0.006, 0.002),
        (0.045, 0.116, 0.056, 0.020, 0.000, -0.008),  # dégagement profond sous la queue de castor & undercut CZ !
        (-0.025, 0.128, 0.060, 0.020, 0.012, 0.004),
        (-0.115, 0.136, 0.062, 0.020, 0.022, 0.006),  # célèbre renflement palmaire CZ 75 !
        (-0.220, 0.132, 0.061, 0.020, 0.018, 0.004),
        (-0.320, 0.128, 0.060, 0.019, 0.010, 0.002),
        (-0.368, 0.132, 0.062, 0.016, 0.006, 0.002),
    ]
    mb_grip.loft_rings(
        [
            rounded_rect_ring(grip_cx(y), y, 0.0, hx, hz, ch, bb, fb, n_corner=4)
            for (y, hx, hz, ch, bb, fb) in grip_stations
        ],
        closed_caps=True,
        mat="steel_polycoat",
    )
    obj_grip = mb_grip.to_object("__cz_grip", mats, col)
    magwell_cut = MeshBuilder("steel_polycoat")
    magwell_cut.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.115) + 0.008, 0.115, 0.0, 0.088, 0.046, 0.008, n_corner=2),
            rounded_rect_ring(grip_cx(-0.382) + 0.008, -0.382, 0.0, 0.090, 0.047, 0.008, n_corner=2),
        ],
        closed_caps=True,
    )
    apply_boolean_cut_list(obj_grip, [magwell_cut], mats, col, solver="MANIFOLD")

    # 3) Longue queue de castor remontante SP-01, pontet carré strié, détente SA/DA, sûreté ambidextre sur carcasse
    det = MeshBuilder("steel_polycoat", uv_scale=5.0)

    # Longue queue de castor remontante signature CZ 75 SP-01 (courbe gracieuse vers l'arrière-haut)
    det.profile_xy(
        [
            (-0.502, 0.156),
            (-0.478, 0.166),
            (-0.422, 0.164),
            (-0.300, 0.158),
            (-0.295, 0.070),
            (-0.365, 0.064),
            (-0.398, 0.098),
            (-0.445, 0.124),
            (-0.495, 0.142),
        ],
        thickness=0.106,
        bevel=0.011,
        segments=3,
        mat="steel_polycoat",
    )

    # Pontet SP-01 légèrement carré à face avant striée et undercut prononcé
    det.profile_xy(
        [
            (0.202, 0.104),
            (0.224, 0.104),
            (0.204, -0.014),
            (0.180, -0.014),
        ],
        thickness=0.048,
        bevel=0.004,
        segments=2,
        mat="steel_polycoat",
    )
    for s in range(5):
        det.box(0.004, 0.007, 0.040, (0.210 - s * 0.0028, 0.072 - s * 0.016, 0.0), bevel=0.0008, mat="steel_polycoat")
    det.profile_xy(
        [
            (-0.152, 0.014),
            (-0.114, -0.014),
            (0.200, -0.014),
            (0.194, 0.006),
            (-0.088, 0.006),
            (-0.124, 0.036),
        ],
        thickness=0.048,
        bevel=0.004,
        segments=2,
        mat="steel_polycoat",
    )

    # Queue de détente SA/DA très courbée caractéristique du CZ 75 SP-01
    det.profile_xy(
        [
            (0.032, 0.106),
            (0.064, 0.106),
            (0.046, 0.062),
            (0.062, 0.022),
            (0.092, 0.002),
            (0.068, -0.002),
            (0.034, 0.032),
            (0.026, 0.072),
        ],
        thickness=0.022,
        bevel=0.003,
        segments=2,
        mat="steel_controls",
    )

    # Quadrillage avant & arrière sur la poignée tout acier SP-01
    for k in range(5):
        z_s = -0.024 + k * 0.012
        det.box(0.006, 0.245, 0.004, (grip_cx(-0.175) + 0.130, -0.175, z_s), (0.0, 0.0, math.radians(-18.0)), bevel=0.0008, mat="steel_polycoat")
        det.box(0.006, 0.235, 0.004, (grip_cx(-0.175) - 0.144, -0.175, z_s), (0.0, 0.0, math.radians(-18.0)), bevel=0.0008, mat="steel_polycoat")

    # Commandes métalliques SP-01 montées sur la carcasse :
    # 1) Sûreté manuelle ambidextre sur CARCASSE (signature CZ 75 SP-01 !) + pastilles rouges
    det.cylinder(0.015, 0.015, 0.148, 20, "z", (-0.345, 0.148, 0.0), mat="steel_controls")
    for side in (-1.0, 1.0):
        det.box(0.066, 0.016, 0.014, (-0.312, 0.150, side * 0.074), (0.0, 0.0, 0.10), bevel=0.002, mat="steel_controls")
        det.cylinder(0.0055, 0.0055, 0.004, 14, "z", (-0.285, 0.156, side * 0.068), mat="red_enamel")
    # 2) Long arrêtoir de culasse profilé côté gauche (-Z, son axe traverse la carcasse pour le démontage)
    det.cylinder(0.012, 0.012, 0.142, 18, "z", (0.048, 0.142, 0.0), mat="steel_controls")
    det.box(0.142, 0.018, 0.010, (-0.018, 0.144, -0.072), bevel=0.002, mat="steel_controls")
    det.box(0.046, 0.020, 0.016, (-0.078, 0.144, -0.077), bevel=0.002, mat="steel_controls")
    # 3) Bouton de verrouillage de chargeur quadrillé encastré côté gauche (-Z)
    det.cylinder(0.018, 0.018, 0.114, 22, "z", (-0.178, 0.024, -0.005), mat="steel_controls")
    det.cylinder(0.020, 0.020, 0.012, 22, "z", (-0.178, 0.024, -0.066), mat="steel_controls")
    # 4) Goupilles acier transversales (détente, chien)
    det.cylinder(0.0085, 0.0085, 0.136, 16, "z", (0.048, 0.106, 0.0), mat="steel_controls")
    det.cylinder(0.009, 0.009, 0.134, 16, "z", (-0.398, 0.142, 0.0), mat="steel_controls")

    det_obj = det.to_object("__cz_details", mats, col)
    return _join_into(obj_upper, [obj_grip, det_obj])


def build_cz_plaquettes(mats: dict[str, Any], col: Any) -> Any:
    """Plaquettes ergonomiques CZ 75 SP-01 en caoutchouc texturé avec palm swell, encoche pouce et vis centrale unique."""
    mb = MeshBuilder("rubber_smooth", uv_scale=6.0)
    for side in (-1.0, 1.0):
        z_base = side * 0.064
        z_chk = side * 0.071
        # Coque ergonomique bombée épousant la paume (avec échancrure haute pour le pouce)
        mb.profile_xy(
            [
                (grip_cx(0.045) - 0.090, 0.045),
                (grip_cx(0.015) + 0.076, 0.015),
                (grip_cx(-0.045) + 0.096, -0.045),
                (grip_cx(-0.335) + 0.094, -0.335),
                (grip_cx(-0.348) - 0.098, -0.348),
                (grip_cx(-0.140) - 0.122, -0.140),
                (grip_cx(-0.015) - 0.105, -0.015),
            ],
            thickness=0.016,
            z_center=z_base,
            bevel=0.005,
            segments=2,
            mat="rubber_smooth",
        )
        # Zone centrale de grip texturé quadrillé (normal/roughness map packée)
        mb.profile_xy(
            [
                (grip_cx(-0.025) - 0.078, -0.025),
                (grip_cx(-0.035) + 0.074, -0.035),
                (grip_cx(-0.305) + 0.074, -0.305),
                (grip_cx(-0.312) - 0.078, -0.312),
            ],
            thickness=0.006,
            z_center=z_chk,
            bevel=0.002,
            segments=1,
            mat="rubber_checkered",
            uv_scale=6.5,
        )
        # Vis unique centrale signature CZ 75 (tête acier creuse fraisée à mi-hauteur basse)
        vy = -0.185
        vx = grip_cx(vy) + 0.002
        mb.cylinder(0.014, 0.014, 0.009, 20, "z", (vx, vy, side * 0.071), mat="steel_controls")
        mb.box(0.020, 0.0034, 0.003, (vx, vy, side * 0.0758), (0.0, 0.0, 0.45), bevel=0.0005, mat="bore_dark")
    return mb.to_object("cz_plaquettes", mats, col)


def build_cz_marteau(mats: dict[str, Any], col: Any) -> Any:
    """Chien externe squelettisé CZ 75 SP-01 (VRAI anneau ajouré MANIFOLD !) + tige interne logée dans la poignée."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)
    # Corps du chien combat arrondi (position repos/armé réaliste au-dessus de la queue de castor)
    mb.profile_xy(
        [
            (-0.410, 0.132),
            (-0.378, 0.156),
            (-0.388, 0.214),
            (-0.422, 0.236),
            (-0.464, 0.230),
            (-0.486, 0.204),
            (-0.474, 0.176),
            (-0.440, 0.160),
            (-0.428, 0.136),
        ],
        thickness=0.026,
        bevel=0.003,
        segments=2,
        mat="steel_controls",
    )
    obj = mb.to_object("cz_marteau", mats, col)

    # VRAI ajourage squelettisé ovale au cœur de l'anneau du chien combat CZ SP-01 !
    apply_boolean_cut_list(
        obj,
        [_cut_cyl(0.0155, 0.050, 22, "z", (-0.444, 0.202, 0.0), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Stries sur le dessus de l'anneau + tige interne (hammer strut) rentrée proprement dans la poignée
    acc = MeshBuilder("steel_controls", uv_scale=6.0)
    for k in range(4):
        acc.box(0.005, 0.004, 0.024, (-0.426 - k * 0.009, 0.236 - k * 0.0025, 0.0), bevel=0.0006, mat="steel_controls")
    acc.box(0.012, 0.115, 0.010, (-0.348, 0.102, 0.0), (0.0, 0.0, math.radians(-18.0)), bevel=0.0014, mat="steel_match")
    acc_obj = acc.to_object("__cz_hammer_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_cz_ressort_chien(mats: dict[str, Any], col: Any) -> Any:
    """Grand ressort hélicoïdal de chien logé dans le dos de la crosse (18°)."""
    mb = MeshBuilder("steel_spring", uv_scale=7.0)
    mb.spring(
        0.0125,
        0.0034,
        0.220,
        turns=13.0,
        axis="y",
        pos=(grip_cx(-0.145) - 0.092, -0.145, 0.0),
        rot=(0.0, 0.0, math.radians(-18.0)),
        mat="steel_spring",
    )
    return mb.to_object("cz_ressort_chien", mats, col)


def build_cz_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur inox 18 coups CZ SP-01 : corps acier creux à trous témoins, lèvres + talon caoutchouc épais +2."""
    mb = MeshBuilder("mag_stainless", uv_scale=5.0)
    mb.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.075) + 0.008, 0.075, 0.0, 0.074, 0.035, 0.009, n_corner=3),
            rounded_rect_ring(grip_cx(0.025) + 0.008, 0.025, 0.0, 0.082, 0.042, 0.010, n_corner=3),
            rounded_rect_ring(grip_cx(-0.372) + 0.008, -0.372, 0.0, 0.083, 0.043, 0.010, n_corner=3),
        ],
        closed_caps=True,
        mat="mag_stainless",
    )
    obj = mb.to_object("cz_chargeur", mats, col)

    mag_cav = MeshBuilder("bore_dark")
    mag_cav.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.092) + 0.008, 0.092, 0.0, 0.066, 0.030, 0.006, n_corner=2),
            rounded_rect_ring(grip_cx(-0.362) + 0.008, -0.362, 0.0, 0.072, 0.036, 0.006, n_corner=2),
        ],
        closed_caps=True,
    )
    mag_cuts: list[MeshBuilder] = [mag_cav]
    for hy in (-0.050, -0.145, -0.240, -0.335):
        hx = grip_cx(hy) - 0.072
        mag_cuts.append(_cut_cyl(0.0075, 0.028, 16, "x", (hx, hy, 0.0), mat="bore_dark"))

    apply_boolean_cut_list(obj, mag_cuts, mats, col, solver="MANIFOLD")

    # Signature CZ 75 SP-01 : talon caoutchouc/polymère ÉPAIS +2 (18 coups) profilé sous la crosse !
    acc = MeshBuilder("rubber_smooth", uv_scale=6.0)
    base_cx = grip_cx(-0.398) + 0.016
    acc.box(0.205, 0.056, 0.106, (base_cx, -0.398, 0.0), (0.0, 0.0, 0.04), bevel=0.008, segments=2, mat="rubber_smooth")
    top_x = grip_cx(0.075) + 0.008
    for side in (-1.0, 1.0):
        acc.box(0.122, 0.024, 0.008, (top_x - 0.004, 0.080, side * 0.029), (side * -0.25, 0.0, 0.0), bevel=0.0015, mat="steel_match")
    acc_obj = acc.to_object("__cz_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_cz_ressort_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort élévateur en Z acier aligné à 18° dans le chargeur 18 coups."""
    mb = MeshBuilder("steel_spring", uv_scale=7.0)
    pts: list[tuple[float, float, float]] = []
    n_zigs = 10
    y_bot, y_top = -0.356, 0.024
    for k in range(n_zigs + 1):
        t = k / n_zigs
        y = y_bot + (y_top - y_bot) * t
        cx = grip_cx(y) + 0.008
        dx = 0.046 if (k % 2 == 0) else -0.046
        dz = 0.022 if (k % 2 == 0) else -0.022
        pts.append((cx + dx, y, -dz))
        pts.append((cx + dx, y, dz))
    mb.sweep_wire(pts, wire_r=0.0044, sides=8, mat="steel_spring")
    return mb.to_object("cz_ressort_chargeur", mats, col)


def build_cz_planchette(mats: dict[str, Any], col: Any) -> Any:
    """Planchette anti-bascule polymère bleu-nuit CZ (signature chargeurs Mec-Gar / CZ SP-01)."""
    mb = MeshBuilder("follower_blue", uv_scale=6.0)
    cx = grip_cx(0.048) + 0.008
    mb.box(0.122, 0.024, 0.058, (cx, 0.050, 0.0), (0.0, 0.0, 0.14), bevel=0.003, segments=2, mat="follower_blue")
    mb.box(0.110, 0.036, 0.052, (cx - 0.008, 0.028, 0.0), bevel=0.0025, mat="follower_blue")
    mb.box(0.046, 0.014, 0.018, (cx + 0.026, 0.064, -0.016), bevel=0.0018, mat="follower_blue")
    return mb.to_object("cz_planchette", mats, col)


BUILDERS = {
    "cz_culasse": build_cz_culasse,
    "cz_percuteur": build_cz_percuteur,
    "cz_visee": build_cz_visee,
    "cz_canon": build_cz_canon,
    "cz_ressort_recup": build_cz_ressort_recup,
    "cz_carcasse": build_cz_carcasse,
    "cz_plaquettes": build_cz_plaquettes,
    "cz_marteau": build_cz_marteau,
    "cz_ressort_chien": build_cz_ressort_chien,
    "cz_chargeur": build_cz_chargeur,
    "cz_ressort_chargeur": build_cz_ressort_chargeur,
    "cz_planchette": build_cz_planchette,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("CZStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (1.7, -2.1, 1.9), (54, 0, 38), 270.0, 1.8, (1.0, 0.98, 0.95)),
        ("FillLight", (-1.9, -1.7, 0.9), (68, 0, -48), 115.0, 2.4, (0.78, 0.88, 1.0)),
        ("RimLight", (-0.8, 2.2, 1.5), (122, 0, -158), 230.0, 1.4, (0.74, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.5, -1.5), (165, 0, 0), 48.0, 2.5, (0.85, 0.90, 0.96)),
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
    cam_data.lens = 58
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

    # 1) Vue 3/4 Droit (rails inversés, culasse fine, canon inox apparent dans la fenêtre, dust cover 3 slots, talon épais)
    aim_and_render("cz75_hd_right.png", (0.68, 0.20, 2.05), (0.04, -0.05, 0.0), frame=1)
    # 2) Vue 3/4 Gauche (sûreté sur carcasse + point rouge, long arrêtoir, chien squelettisé ajouré, plaquettes CZ)
    aim_and_render("cz75_hd_left.png", (-0.75, 0.24, -1.98), (0.02, -0.05, 0.0), frame=1)
    # 3) Gros plan museau : glissière interne DANS la carcasse, rail Picatinny 3 encoches, canon match inox
    aim_and_render("cz75_hd_muzzle.png", (1.24, 0.30, 0.84), (0.20, 0.10, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 12 pièces incluant plaquettes séparées, canon à double tenon, chien squelettisé, chargeur inox + planchette bleue)
    aim_and_render("cz75_hd_exploded.png", (1.05, 0.24, 4.30), (0.04, -0.02, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "cz-75-sp01"), None)
    if not arme:
        raise RuntimeError("Arme 'cz-75-sp01' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_cz-75-sp01")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 180.0
    ld.size = 2.0
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.2, -2.5, 2.4)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_cz-75-sp01", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.05
    root_empty["weaponId"] = "cz-75-sp01"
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
    print(f"[CZ 75 SP-01 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[CZ 75 SP-01 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
