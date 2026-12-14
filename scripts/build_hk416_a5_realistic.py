#!/usr/bin/env python3
"""
Modélisation haute fidélité du Heckler & Koch HK416 A5 (14,5") dans Blender 5.3.1.
Produit :
  - blender/hk416-a5.blend (scène éditable avec textures PBR packées & piste NLA Explode)
  - public/models/hk416.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 14 noms `nomNoeud3D` et la hiérarchie récursive à 4 niveaux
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
BLEND_PATH = WEB_ROOT / "blender/hk416-a5.blend"
GLB_PATH = WEB_ROOT / "public/models/hk416.glb"


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit glTF (+X bouche, +Y haut, +Z droite) vers Blender (+X, -Z, +Y)."""
    return Vector((x, -z, y))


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
    """Génère les textures PBR packées : anodisation dure HK Type III et stippling Battle Grip V7."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(2013)

    # 1) Aluminium 7075-T6 anodisé dur noir HK (micro-sablage satiné très propre)
    sz = 256
    base = rng.normal(0.5, 0.10, (sz, sz)).astype(np.float32)
    anod = (
        base * 0.45
        + np.roll(base, 1, axis=1) * 0.15
        + np.roll(base, -1, axis=1) * 0.15
        + np.roll(base, 1, axis=0) * 0.125
        + np.roll(base, -1, axis=0) * 0.125
    )
    h_anod = np.clip(anod, 0.0, 1.0)
    textures["alu_normal"] = _make_blender_image("Tex_HK416_Alu_Normal", _height_to_normal_rgba(h_anod, 0.65), "Non-Color")

    r_alu = np.empty((sz, sz, 4), dtype=np.float32)
    ra = np.clip(0.36 + (h_anod - 0.5) * 0.16, 0.26, 0.48)
    r_alu[..., 0] = ra
    r_alu[..., 1] = ra
    r_alu[..., 2] = ra
    r_alu[..., 3] = 1.0
    textures["alu_rough"] = _make_blender_image("Tex_HK416_Alu_Rough", r_alu, "Non-Color")

    # 2) Stippling fin HK Battle Grip V7 (micro-grain haute adhérence)
    cells = 26
    u = np.linspace(0.0, cells, sz, endpoint=False)
    v = np.linspace(0.0, cells, sz, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    fx = np.abs((uu % 1.0) - 0.5) * 2.0
    fy = np.abs((vv % 1.0) - 0.5) * 2.0
    stip = np.clip(1.0 - np.sqrt(fx * fx + fy * fy) * 1.15, 0.0, 1.0)
    h_stip = np.clip(stip * 0.78 + rng.normal(0.0, 0.08, (sz, sz)).astype(np.float32), 0.0, 1.0)
    textures["grip_normal"] = _make_blender_image("Tex_HK416_Grip_Normal", _height_to_normal_rgba(h_stip, 3.4), "Non-Color")

    return textures


# ==================== MATÉRIAUX HK416 A5 ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        "alu_hk_black": {
            "color": (0.017, 0.019, 0.024, 1.0),
            "metallic": 0.78,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["alu_normal"],
            "normal_strength": 0.22,
            "rough_tex": textures["alu_rough"],
        },
        "alu_rail": {
            "color": (0.022, 0.025, 0.031, 1.0),
            "metallic": 0.80,
            "roughness": 0.40,
            "coat": 0.08,
            "normal_tex": textures["alu_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["alu_rough"],
        },
        "steel_barrel": {
            "color": (0.013, 0.015, 0.019, 1.0),
            "metallic": 0.88,
            "roughness": 0.32,
            "coat": 0.12,
        },
        "steel_parkerized": {
            "color": (0.024, 0.027, 0.032, 1.0),
            "metallic": 0.82,
            "roughness": 0.44,
            "coat": 0.05,
        },
        "steel_carrier": {
            "color": (0.11, 0.12, 0.14, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.10,
        },
        "steel_stainless": {
            "color": (0.64, 0.67, 0.72, 1.0),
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
        "tungsten": {
            "color": (0.16, 0.17, 0.20, 1.0),
            "metallic": 0.92,
            "roughness": 0.34,
            "coat": 0.06,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.45,
            "roughness": 0.72,
            "coat": 0.0,
        },
        "polymer_hk": {
            "color": (0.012, 0.014, 0.017, 1.0),
            "metallic": 0.0,
            "roughness": 0.76,
            "coat": 0.03,
        },
        "polymer_grip_stip": {
            "color": (0.010, 0.011, 0.014, 1.0),
            "metallic": 0.0,
            "roughness": 0.86,
            "coat": 0.0,
            "normal_tex": textures["grip_normal"],
            "normal_strength": 0.90,
        },
        "rubber_butt": {
            "color": (0.008, 0.009, 0.011, 1.0),
            "metallic": 0.0,
            "roughness": 0.92,
            "coat": 0.0,
        },
        "mag_window": {
            "color": (0.06, 0.065, 0.075, 1.0),
            "metallic": 0.05,
            "roughness": 0.22,
            "coat": 0.40,
            "alpha": 0.42,
        },
        "brass": {
            "color": (0.68, 0.46, 0.10, 1.0),
            "metallic": 0.94,
            "roughness": 0.22,
            "coat": 0.10,
        },
        "copper": {
            "color": (0.62, 0.22, 0.08, 1.0),
            "metallic": 0.92,
            "roughness": 0.24,
            "coat": 0.06,
        },
        "hk_red": {
            "color": (0.82, 0.04, 0.03, 1.0),
            "metallic": 0.0,
            "roughness": 0.25,
            "coat": 0.20,
            "emissive": (0.65, 0.04, 0.03, 1.0),
            "emissive_strength": 0.35,
        },
        "hk_white": {
            "color": (0.92, 0.94, 0.96, 1.0),
            "metallic": 0.0,
            "roughness": 0.25,
            "coat": 0.20,
            "emissive": (0.80, 0.85, 0.90, 1.0),
            "emissive_strength": 0.30,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_HK416_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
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


def assign_box_uvs(bm: Any, scale: float = 3.2) -> None:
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
        bevel: float = 0.0025,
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

    def sweep_wire(
        self,
        points: list[tuple[float, float, float]],
        wire_r: float = 0.0038,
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

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.048,
        slots: int = 16,
        facing: str = "top",
        mat: str | None = "alu_rail",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.54
        if facing in ("top", "bottom"):
            sgn = 1.0 if facing == "top" else -1.0
            self.box(total_len, 0.011, width * 0.72, (cx, y + sgn * 0.002, z), bevel=0.0012, mat=mat)
            for k in range(slots):
                tx = x_start + (k + 0.5) * step
                self.box(tooth_len, 0.009, width, (tx, y + sgn * 0.010, z), bevel=0.001, mat=mat)
        else:
            sgn = 1.0 if facing == "right" else -1.0
            self.box(total_len, width * 0.72, 0.011, (cx, y, z + sgn * 0.002), bevel=0.0012, mat=mat)
            for k in range(slots):
                tx = x_start + (k + 0.5) * step
                self.box(tooth_len, width, 0.009, (tx, y, z + sgn * 0.010), bevel=0.001, mat=mat)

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
    mat: str = "alu_hk_black",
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


def hk_upper_section(x: float, y_bot: float = 0.068, y_top: float = 0.214, hz: float = 0.044) -> list[tuple[float, float, float]]:
    """Section surélevée caractéristique du boîtier supérieur HK416 A5 (plus haut de 9mm qu'un M4)."""
    return [
        (x, y_bot, -hz + 0.006),
        (x, y_bot + 0.008, -hz),
        (x, y_top - 0.026, -hz),
        (x, y_top - 0.008, -hz + 0.012),
        (x, y_top, -hz + 0.016),
        (x, y_top, hz - 0.016),
        (x, y_top - 0.008, hz - 0.012),
        (x, y_top - 0.026, hz),
        (x, y_bot + 0.008, hz),
        (x, y_bot, hz - 0.006),
    ]


def hk_quadrail_section(x: float, y_bot: float = 0.056, y_top: float = 0.214, hz: float = 0.050) -> list[tuple[float, float, float]]:
    """Section octogonale robuste du garde-main Quad-Rail flottant HK416 A5."""
    return [
        (x, y_bot, -hz + 0.022),
        (x, y_bot + 0.022, -hz),
        (x, y_top - 0.024, -hz),
        (x, y_top, -hz + 0.022),
        (x, y_top, hz - 0.022),
        (x, y_top - 0.024, hz),
        (x, y_bot + 0.022, hz),
        (x, y_bot, hz - 0.022),
    ]


# ==================== SCULPTURE DES 14 COMPOSANTS HK416 A5 ====================


def build_hk416_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Upper + Lower 7075-T6 HK416 A5 : rail STANAG 4694, forward assist, déflecteur, levier T, Battle Grip V7 & visée HK."""
    # 1) Upper receiver surélevé (corps étanche -> cavité interne + fenêtre d'éjection MANIFOLD)
    mb_up = MeshBuilder("alu_hk_black", uv_scale=3.4)
    mb_up.loft_rings(
        [
            hk_upper_section(-0.345, 0.068, 0.214, 0.044),
            hk_upper_section(0.205, 0.068, 0.214, 0.044),
        ],
        closed_caps=True,
        mat="alu_hk_black",
    )
    obj_up = mb_up.to_object("hk416_boitier", mats, col)

    apply_boolean_cut_list(
        obj_up,
        [
            _cut_box(0.560, 0.112, 0.062, (-0.060, 0.128, 0.0), mat="alu_hk_black"),
            # Vraie fenêtre d'éjection côté droit (+Z)
            _cut_box(0.185, 0.052, 0.052, (0.028, 0.124, 0.036), mat="alu_hk_black"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Lower receiver forgé HK416 A5 (puits de chargeur incliné A5 + cavité détente MANIFOLD)
    mb_low = MeshBuilder("alu_hk_black", uv_scale=3.4)
    mb_low.profile_xy(
        [
            (-0.345, 0.069),
            (0.205, 0.069),
            (0.205, 0.034),
            (0.168, -0.046),
            (0.008, -0.046),
            (-0.018, 0.002),
            (-0.312, 0.002),
            (-0.345, 0.030),
        ],
        thickness=0.076,
        bevel=0.0045,
        segments=2,
        mat="alu_hk_black",
    )
    obj_low = mb_low.to_object("__hk_lower", mats, col)
    apply_boolean_cut_list(
        obj_low,
        [
            _cut_box(0.140, 0.135, 0.054, (0.088, 0.006, 0.0), mat="alu_hk_black"),
            _cut_box(0.280, 0.058, 0.050, (-0.168, 0.044, 0.0), mat="alu_hk_black"),
            _cut_box(0.055, 0.036, 0.022, (-0.118, 0.004, 0.0), mat="alu_hk_black"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 3) Tous les éléments iconiques HK416 A5 : rail STANAG 4694, forward assist, déflecteur, trappe ouverte,
    #    levier d'armement en T, commandes ambidextres, repères rouge/blanc HK, hausse rabattable & Battle Grip V7 !
    det = MeshBuilder("alu_hk_black", uv_scale=4.5)
    det.picatinny_rail(-0.340, 0.202, 0.214, 0.0, width=0.048, slots=17, facing="top", mat="alu_rail")

    # Brass deflector (déflecteur d'étuis) + Forward Assist (poussoir de culasse cylindrique incliné à droite +Z)
    det.profile_xy(
        [(-0.095, 0.094), (-0.060, 0.094), (-0.066, 0.154), (-0.092, 0.154)],
        thickness=0.026,
        z_center=0.052,
        bevel=0.0035,
        mat="alu_hk_black",
    )
    det.cylinder(0.022, 0.020, 0.088, 20, "x", (-0.185, 0.118, 0.048), (0.0, math.radians(-16.0), 0.0), mat="alu_hk_black")
    det.cylinder(0.017, 0.017, 0.036, 20, "x", (-0.235, 0.118, 0.060), (0.0, math.radians(-16.0), 0.0), mat="steel_parkerized")
    # Volet cache-poussière (ejection port dust cover) ouvert vers le bas sous la fenêtre (+Z)
    det.box(0.182, 0.040, 0.008, (0.028, 0.078, 0.048), (math.radians(-15.0), 0.0, 0.0), bevel=0.0015, mat="steel_parkerized")

    # Levier d'armement en T arrière (charging handle HK élargi) à X = -0.352, Y = +0.184
    det.box(0.042, 0.020, 0.116, (-0.355, 0.184, 0.0), bevel=0.003, mat="steel_parkerized")
    det.box(0.022, 0.016, 0.042, (-0.362, 0.184, -0.062), (0.0, 0.0, 0.0), bevel=0.002, mat="steel_barrel")

    # Pontet hiver élargi HK416 A5 + collerette puits de chargeur évasé
    det.box(0.172, 0.014, 0.084, (0.088, -0.044, 0.0), bevel=0.003, mat="alu_hk_black")
    det.profile_xy(
        [
            (-0.222, 0.006),
            (-0.205, -0.072),
            (0.006, -0.072),
            (0.022, -0.038),
            (0.005, -0.038),
            (-0.006, -0.058),
            (-0.192, -0.058),
            (-0.206, 0.006),
        ],
        thickness=0.034,
        bevel=0.003,
        mat="polymer_hk",
    )

    # Commandes ambidextres HK416 A5 + pictogrammes rouge/blanc HK de sélecteur !
    for side in (-1.0, 1.0):
        # Arrêtoirs de culasse ambidextres (bolt catch/release)
        det.box(0.026, 0.052, 0.010, (0.022, 0.056, side * 0.042), bevel=0.002, mat="steel_parkerized")
        # Boutons ambidextres de chargeur
        det.box(0.036, 0.022, 0.010, (0.028, 0.016, side * 0.041), bevel=0.002, mat="steel_parkerized")
        # Pastilles pictogrammes HK (blanc = Sûreté, rouge = Semi/Rafale) autour du sélecteur !
        det.cylinder(0.005, 0.005, 0.003, 12, "z", (-0.238, 0.040, side * 0.039), mat="hk_white")
        det.cylinder(0.005, 0.005, 0.003, 12, "z", (-0.214, 0.062, side * 0.039), mat="hk_red")
        det.cylinder(0.005, 0.005, 0.003, 12, "z", (-0.190, 0.040, side * 0.039), mat="hk_red")
    # Goupilles captives avant/arrière + embase arrière de tube tampon (endplate + castle nut)
    det.cylinder(0.011, 0.011, 0.088, 16, "z", (0.182, 0.054, 0.0), mat="steel_parkerized")
    det.cylinder(0.011, 0.011, 0.088, 16, "z", (-0.322, 0.054, 0.0), mat="steel_parkerized")
    det.cylinder(0.038, 0.038, 0.030, 24, "x", (-0.362, 0.122, 0.0), mat="steel_parkerized")

    # Hausse rabattable arrière HK416 A5 montée sur le rail (X = -0.295)
    det.box(0.064, 0.016, 0.054, (-0.295, 0.230, 0.0), bevel=0.002, mat="steel_parkerized")
    det.profile_xy(
        [(-0.318, 0.234), (-0.276, 0.234), (-0.286, 0.292), (-0.310, 0.292)],
        thickness=0.042,
        bevel=0.0025,
        mat="steel_parkerized",
    )
    det.cylinder(0.014, 0.014, 0.018, 18, "x", (-0.298, 0.272, 0.0), mat="steel_carrier")
    det.cylinder(0.007, 0.007, 0.022, 14, "x", (-0.298, 0.272, 0.0), mat="bore_dark")

    # POIGNÉE PISTOLET HK BATTLE GRIP V7 (angle redressé tactique 16°, palm swell, stippling PBR)
    def gp_x(y: float) -> float:
        return -0.268 - (0.004 - y) * math.tan(math.radians(16.0))

    gp_rings = []
    for y, hx, hz in (
        (0.006, 0.056, 0.032),
        (-0.045, 0.054, 0.031),
        (-0.115, 0.062, 0.036),  # palm swell ergonomique HK V7
        (-0.185, 0.060, 0.035),
        (-0.258, 0.064, 0.036),
    ):
        cx = gp_x(y)
        c = 0.011
        gp_rings.append([
            (cx + hx - c, y, hz), (cx + hx, y, hz - c),
            (cx + hx, y, -hz + c), (cx + hx - c, y, -hz),
            (cx - hx + c, y, -hz), (cx - hx, y, -hz + c),
            (cx - hx, y, hz - c), (cx - hx + c, y, hz),
        ])
    det.loft_rings(gp_rings, closed_caps=True, mat="polymer_hk", uv_scale=4.0)
    for side in (-1.0, 1.0):
        det.profile_xy(
            [
                (gp_x(-0.045) - 0.038, -0.045),
                (gp_x(-0.045) + 0.034, -0.045),
                (gp_x(-0.238) + 0.038, -0.238),
                (gp_x(-0.238) - 0.038, -0.238),
            ],
            thickness=0.006,
            z_center=side * 0.035,
            bevel=0.0018,
            mat="polymer_grip_stip",
            uv_scale=6.4,
        )

    obj_det = det.to_object("__hk_det", mats, col)
    return _join_into(obj_up, [obj_low, obj_det])


def build_hk416_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Transporteur monobloc HK416 : enclume supérieure massive de piston (pas de tube gaz AR) + patins anti-bascule."""
    mb = MeshBuilder("steel_carrier", uv_scale=5.0)
    # Corps cylindrique principal du transporteur (visible dans la fenêtre d'éjection)
    mb.cylinder(0.025, 0.025, 0.340, 26, "x", (-0.095, 0.122, 0.0), mat="steel_carrier")
    # Enclume supérieure monobloc frappée par la tige du piston court (signature mécanique HK416 !)
    mb.box(0.145, 0.032, 0.024, (-0.005, 0.156, 0.0), bevel=0.003, mat="steel_parkerized")
    # Crans latéraux de forward assist sur le flanc droit du transporteur
    for k in range(6):
        mb.box(0.008, 0.018, 0.006, (-0.065 + k * 0.015, 0.122, 0.026), bevel=0.001, mat="steel_barrel")
    # Patins arrière anti-bascule (anti-tilt ski)
    mb.box(0.085, 0.022, 0.042, (-0.235, 0.106, 0.0), bevel=0.0025, mat="steel_carrier")
    return mb.to_object("hk416_ensemble_mobile", mats, col)


def build_hk416_tete_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Tête de culasse rotative cémentée à 7 tenons + axe de came."""
    mb = MeshBuilder("steel_stainless", uv_scale=6.0)
    mb.cylinder(0.019, 0.019, 0.120, 24, "x", (0.105, 0.122, 0.0), mat="steel_carrier")
    for k in range(7):
        ang = 2.0 * math.pi * k / 7
        ly = 0.122 + 0.0215 * math.cos(ang)
        lz = 0.0215 * math.sin(ang)
        mb.box(0.020, 0.0085, 0.0085, (0.155, ly, lz), (ang, 0.0, 0.0), bevel=0.001, mat="steel_stainless")
    mb.cylinder(0.007, 0.007, 0.024, 14, "y", (0.080, 0.142, 0.0), mat="steel_stainless")
    return mb.to_object("hk416_tete_culasse", mats, col)


def build_hk416_extracteur(mats: dict[str, Any], col: Any) -> Any:
    """Griffe d'extracteur renforcée (niveau 4) avec axe pivot et ressort double spire."""
    mb = MeshBuilder("steel_parkerized", uv_scale=7.0)
    mb.box(0.062, 0.012, 0.013, (0.130, 0.126, 0.022), bevel=0.0018, mat="steel_parkerized")
    mb.box(0.014, 0.012, 0.016, (0.158, 0.126, 0.018), bevel=0.0015, mat="steel_stainless")
    mb.spring(0.0045, 0.0012, 0.014, turns=5.0, axis="z", pos=(0.112, 0.126, 0.014), mat="steel_spring")
    return mb.to_object("hk416_extracteur", mats, col)


def build_hk416_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur axial chrome-vanadium avec collerette arrière."""
    mb = MeshBuilder("steel_stainless", uv_scale=7.0)
    mb.cylinder(0.0035, 0.0052, 0.055, 12, "x", (0.145, 0.122, 0.0), mat="steel_stainless")
    mb.cylinder(0.0058, 0.0058, 0.245, 14, "x", (-0.005, 0.122, 0.0), mat="steel_stainless")
    mb.cylinder(0.012, 0.012, 0.010, 16, "x", (-0.128, 0.122, 0.0), mat="steel_stainless")
    return mb.to_object("hk416_percuteur", mats, col)


def build_hk416_detente(mats: dict[str, Any], col: Any) -> Any:
    """Bloc détente interne + chien interne + sélecteur de tir ambidextre HK416 A5."""
    mb = MeshBuilder("steel_parkerized", uv_scale=6.0)
    # Queue de détente courbée + bloc platine interne + chien interne
    mb.profile_xy(
        [(-0.132, 0.012), (-0.108, 0.012), (-0.122, -0.024), (-0.100, -0.056), (-0.118, -0.058), (-0.138, -0.022)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_barrel",
    )
    mb.box(0.145, 0.036, 0.036, (-0.135, 0.032, 0.0), bevel=0.0025, mat="steel_parkerized")
    mb.profile_xy(
        [(-0.075, 0.028), (-0.048, 0.028), (-0.068, 0.088), (-0.105, 0.088)],
        thickness=0.020,
        bevel=0.002,
        mat="steel_carrier",
    )
    # Sélecteur ambidextre HK (traversant le lower avec leviers ergonomiques gauche & droite)
    mb.cylinder(0.014, 0.014, 0.088, 18, "z", (-0.214, 0.040, 0.0), mat="steel_barrel")
    for side in (-1.0, 1.0):
        mb.box(0.048, 0.014, 0.010, (-0.196, 0.044, side * 0.044), (0.0, 0.0, 0.20), bevel=0.002, mat="steel_barrel")
    return mb.to_object("hk416_detente", mats, col)


def build_hk416_gardemain(mats: dict[str, Any], col: Any) -> Any:
    """Garde-main Quad-Rail flottant HK416 A5 : 4 rails Picatinny, 20 ouïes d'aération MANIFOLD, vis captive & guidon rabattable."""
    mb = MeshBuilder("alu_hk_black", uv_scale=3.4)
    mb.loft_rings(
        [
            hk_quadrail_section(0.206, 0.056, 0.214, 0.050),
            hk_quadrail_section(0.628, 0.056, 0.214, 0.050),
        ],
        closed_caps=True,
        mat="alu_hk_black",
    )
    obj = mb.to_object("hk416_gardemain", mats, col)

    # Usinages MANIFOLD : alésage interne flottant + 20 ouïes d'aération sur les 4 pans coupés à 45° !
    cuts: list[MeshBuilder] = [
        _cut_cyl(0.042, 0.460, 28, "x", (0.417, 0.128, 0.0), mat="bore_dark"),
        _cut_box(0.450, 0.068, 0.062, (0.417, 0.148, 0.0), mat="bore_dark"),
    ]
    # 5 ouïes oblongues sur chaque face diagonale (haut-gauche, haut-droit, bas-gauche, bas-droit) !
    for k in range(5):
        vx = 0.268 + k * 0.072
        cuts.append(_cut_box(0.042, 0.018, 0.040, (vx, 0.188, 0.036), (math.radians(45.0), 0.0, 0.0), mat="alu_hk_black"))
        cuts.append(_cut_box(0.042, 0.018, 0.040, (vx, 0.188, -0.036), (math.radians(-45.0), 0.0, 0.0), mat="alu_hk_black"))
        cuts.append(_cut_box(0.042, 0.018, 0.040, (vx, 0.076, 0.036), (math.radians(-45.0), 0.0, 0.0), mat="alu_hk_black"))
        cuts.append(_cut_box(0.042, 0.018, 0.040, (vx, 0.076, -0.036), (math.radians(45.0), 0.0, 0.0), mat="alu_hk_black"))

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # 4 rails Picatinny pleine longueur + vis captive de démontage HK + guidon rabattable A5 affleurant
    acc = MeshBuilder("alu_rail", uv_scale=4.5)
    acc.picatinny_rail(0.208, 0.626, 0.214, 0.0, width=0.048, slots=14, facing="top", mat="alu_rail")
    acc.picatinny_rail(0.220, 0.620, 0.056, 0.0, width=0.046, slots=13, facing="bottom", mat="alu_rail")
    acc.picatinny_rail(0.220, 0.620, 0.132, 0.050, width=0.042, slots=13, facing="right", mat="alu_rail")
    acc.picatinny_rail(0.220, 0.620, 0.132, -0.050, width=0.042, slots=13, facing="left", mat="alu_rail")
    # Vis captive inférieure signature HK416 permettant le démontage sans outil du garde-main
    acc.cylinder(0.014, 0.014, 0.068, 18, "z", (0.232, 0.066, 0.0), mat="steel_parkerized")
    # Guidon rabattable HK416 A5 monté en bout du rail supérieur (X = +0.585)
    acc.box(0.056, 0.016, 0.052, (0.585, 0.230, 0.0), bevel=0.002, mat="steel_parkerized")
    acc.profile_xy(
        [(0.568, 0.234), (0.602, 0.234), (0.598, 0.294), (0.572, 0.294)],
        thickness=0.032,
        bevel=0.002,
        mat="steel_parkerized",
    )
    acc_obj = acc.to_object("__hk_gm_acc", mats, col)

    # Ajoure le guidon rabattable en U/tunnel proprement
    apply_boolean_cut_list(
        acc_obj,
        [_cut_cyl(0.0125, 0.060, 18, "x", (0.585, 0.274, 0.0), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    pin = MeshBuilder("steel_barrel")
    pin.cylinder(0.0024, 0.0028, 0.020, 10, "y", (0.585, 0.268, 0.0), mat="steel_barrel")
    pin_obj = pin.to_object("__hk_fp", mats, col)

    return _join_into(obj, [acc_obj, pin_obj])


def build_hk416_canon_piston(mats: dict[str, Any], col: Any) -> Any:
    """Canon flottant martelé à froid 14,5\" + écrou de canon HK + bloc d'emprunt de gaz A5 avec régulateur frontal sans outil."""
    mb = MeshBuilder("steel_barrel", uv_scale=4.0)
    # Écrou de canon long HK (barrel nut logé dans le garde-main)
    mb.cylinder(0.035, 0.035, 0.088, 28, "x", (0.242, 0.122, 0.0), mat="steel_parkerized")
    # Canon étagé 14,5" (X = +0.165 à +0.975, axe Y = +0.122)
    mb.hollow_tube(0.025, 0.010, 0.450, 32, "x", (0.390, 0.122, 0.0), mat_outer="steel_barrel", mat_inner="bore_dark")
    mb.hollow_tube(0.0195, 0.010, 0.365, 32, "x", (0.795, 0.122, 0.0), crown=0.004, mat_outer="steel_barrel", mat_inner="bore_dark")
    # Bloc d'emprunt de gaz HK416 A5 (X = +0.638 à +0.728) + régulateur frontal 2 positions (N / S) + boucles bretelle
    mb.profile_xy(
        [(0.640, 0.092), (0.725, 0.092), (0.725, 0.194), (0.695, 0.204), (0.650, 0.204), (0.640, 0.188)],
        thickness=0.044,
        bevel=0.003,
        mat="steel_parkerized",
    )
    # Régulateur frontal rotatif sans outil HK416 A5 dépassant devant le bloc gaz !
    mb.cylinder(0.015, 0.015, 0.048, 22, "x", (0.742, 0.174, 0.0), mat="steel_barrel")
    mb.box(0.024, 0.036, 0.010, (0.766, 0.180, 0.0), bevel=0.002, mat="steel_barrel")
    # Tenon baïonnette & anneaux de bretelle latéraux sous le bloc gaz
    mb.box(0.046, 0.020, 0.018, (0.695, 0.084, 0.0), bevel=0.002, mat="steel_parkerized")
    for side in (-1.0, 1.0):
        mb.box(0.024, 0.022, 0.012, (0.682, 0.118, side * 0.028), bevel=0.002, mat="steel_barrel")

    return mb.to_object("hk416_canon_piston", mats, col)


def build_hk416_piston(mats: dict[str, Any], col: Any) -> Any:
    """Piston court en acier inoxydable + tige-poussoir et ressort de rappel HK416."""
    mb = MeshBuilder("steel_stainless", uv_scale=6.0)
    # Tige-poussoir inox courant du bloc gaz (X = +0.665) jusqu'à l'enclume du transporteur (X = +0.185)
    mb.cylinder(0.0075, 0.0075, 0.455, 20, "x", (0.425, 0.174, 0.0), mat="steel_stainless")
    # Tête de piston à 3 gorges d'étanchéité de gaz
    mb.cylinder(0.015, 0.015, 0.068, 24, "x", (0.635, 0.174, 0.0), mat="steel_stainless")
    for gx in (0.618, 0.635, 0.652):
        mb.cylinder(0.016, 0.016, 0.006, 24, "x", (gx, 0.174, 0.0), mat="steel_parkerized")
    # Ressort hélicoïdal de rappel de la tige-poussoir
    mb.spring(0.0125, 0.0024, 0.205, turns=16.0, axis="x", pos=(0.440, 0.174, 0.0), mat="steel_spring")
    return mb.to_object("hk416_piston", mats, col)


def build_hk416_cache_flamme(mats: dict[str, Any], col: Any) -> Any:
    """Cache-flamme HK416 A5 à 4 fentes radiales monté sur filetage M15x1."""
    mb = MeshBuilder("steel_parkerized", uv_scale=6.0)
    # Embase filetée + couronne avant + 4 branches ajourées
    mb.hollow_tube(0.0235, 0.012, 0.032, 24, "x", (0.988, 0.122, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")
    mb.hollow_tube(0.0235, 0.013, 0.020, 24, "x", (1.064, 0.122, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")
    for k in range(4):
        ang = 2.0 * math.pi * k / 4 + math.pi / 4
        py = 0.122 + 0.0185 * math.cos(ang)
        pz = 0.0185 * math.sin(ang)
        mb.box(0.064, 0.009, 0.009, (1.028, py, pz), (ang, 0.0, 0.0), bevel=0.0012, mat="steel_parkerized")
    return mb.to_object("hk416_cache_flamme", mats, col)


def build_hk416_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Tube tampon 6 positions + crosse télescopique HK416 A5 'Slim Line' à levier protégé, QD et sabot caoutchouc."""
    mb = MeshBuilder("polymer_hk", uv_scale=3.8)
    # 1) Tube tampon creux en aluminium anodisé (X = -0.355 à -0.825, axe Y = +0.122)
    mb.hollow_tube(0.030, 0.024, 0.470, 28, "x", (-0.590, 0.122, 0.0), mat_outer="alu_hk_black", mat_inner="bore_dark")
    # Rail inférieur de réglage 6 positions sous le tube
    mb.box(0.415, 0.018, 0.024, (-0.590, 0.090, 0.0), bevel=0.002, mat="alu_hk_black")

    # 2) Corps de crosse HK416 A5 'Slim Line' profilé (X = -0.520 à -0.925)
    mb.profile_xy(
        [
            (-0.520, 0.160),
            (-0.915, 0.164),
            (-0.932, -0.118),
            (-0.875, -0.130),
            (-0.790, -0.045),
            (-0.620, 0.042),
            (-0.520, 0.072),
        ],
        thickness=0.070,
        bevel=0.007,
        segments=2,
        mat="polymer_hk",
    )
    obj = mb.to_object("hk416_crosse", mats, col)

    # Évidement triangulaire central signature HK Slim Line protégeant le levier de réglage + passant bretelle !
    cut_tri = MeshBuilder("polymer_hk")
    cut_tri.profile_xy(
        [(-0.655, 0.074), (-0.825, 0.074), (-0.855, -0.055), (-0.795, -0.055)],
        thickness=0.110,
        bevel=0.0,
        mat="polymer_hk",
    )
    apply_boolean_cut_list(obj, [cut_tri], mats, col, solver="MANIFOLD")

    # Levier de réglage 6 positions protégé dans la fenêtre + port QD métal + sabot caoutchouc convexe HK Slim Line
    acc = MeshBuilder("rubber_butt", uv_scale=5.0)
    acc.box(0.105, 0.020, 0.032, (-0.735, 0.068, 0.0), (0.0, 0.0, 0.08), bevel=0.0025, mat="polymer_hk")
    for side in (-1.0, 1.0):
        acc.cylinder(0.014, 0.014, 0.008, 16, "z", (-0.862, 0.095, side * 0.036), mat="steel_parkerized")
        acc.cylinder(0.008, 0.008, 0.010, 14, "z", (-0.862, 0.095, side * 0.037), mat="bore_dark")
    # Sabot caoutchouc nervuré HK Slim Line (X = -0.918 à -0.954)
    acc.profile_xy(
        [(-0.915, 0.164), (-0.946, 0.158), (-0.955, -0.112), (-0.930, -0.122)],
        thickness=0.074,
        bevel=0.006,
        segments=2,
        mat="rubber_butt",
    )
    for k in range(7):
        acc.box(0.005, 0.014, 0.064, (-0.954, 0.125 - k * 0.038, 0.0), bevel=0.001, mat="rubber_butt")
    acc_obj = acc.to_object("__hk_stock_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_hk416_tampon(mats: dict[str, Any], col: Any) -> Any:
    """Tampon lourd tungstène anti-rebond + ressort récupérateur de crosse logés dans le tube tampon."""
    mb = MeshBuilder("tungsten", uv_scale=6.0)
    # Corps du tampon lourd tungstène (X = -0.385 à -0.545, axe Y = +0.122)
    mb.cylinder(0.021, 0.021, 0.022, 22, "x", (-0.392, 0.122, 0.0), mat="tungsten")
    mb.cylinder(0.0165, 0.0165, 0.135, 22, "x", (-0.468, 0.122, 0.0), mat="tungsten")
    # Butée arrière amortisseuse en polymère noir
    mb.cylinder(0.017, 0.015, 0.032, 20, "x", (-0.548, 0.122, 0.0), mat="polymer_hk")
    # Ressort récupérateur de crosse autour du tampon
    mb.spring(0.021, 0.0028, 0.375, turns=22.0, axis="x", pos=(-0.610, 0.122, 0.0), mat="steel_spring")
    return mb.to_object("hk416_tampon", mats, col)


def build_hk416_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur HK416 30 coups STANAG polymère noir à fenêtres latérales translucides laissant voir les cartouches 5.56mm."""
    mb = MeshBuilder("polymer_hk", uv_scale=4.2)

    def mag_ring(x: float, y: float, ang: float, half_len: float = 0.065, half_w: float = 0.0245) -> list[tuple[float, float, float]]:
        nx, ny = math.cos(ang), math.sin(ang)
        c = 0.005
        pts = [
            (half_len - c, half_w), (half_len, half_w - c),
            (half_len, -half_w + c), (half_len - c, -half_w),
            (-half_len + c, -half_w), (-half_len, -half_w + c),
            (-half_len, half_w - c), (-half_len + c, half_w),
        ]
        return [(x + lx * nx, y + lx * ny, lz) for lx, lz in pts]

    stations = [
        (0.088, 0.052, 0.0),
        (0.088, -0.048, 0.0),
        (0.094, -0.128, math.radians(6.0)),
        (0.107, -0.218, math.radians(12.0)),
        (0.127, -0.312, math.radians(17.0)),
        (0.150, -0.405, math.radians(20.0)),
    ]
    mb.loft_rings([mag_ring(x, y, a) for (x, y, a) in stations], closed_caps=True, mat="polymer_hk")
    obj = mb.to_object("hk416_chargeur", mats, col)

    # Évidement interne + 2 fenêtres témoins latérales translucides (MANIFOLD) !
    cav = MeshBuilder("bore_dark")
    cav_st = [
        (0.088, 0.070, 0.0),
        (0.088, -0.048, 0.0),
        (0.107, -0.218, math.radians(12.0)),
        (0.146, -0.392, math.radians(20.0)),
    ]
    cav.loft_rings([mag_ring(x, y, a, 0.055, 0.0185) for (x, y, a) in cav_st], closed_caps=True, mat="bore_dark")
    win_cut = _cut_box(0.040, 0.165, 0.068, (0.112, -0.228, 0.0), (0.0, 0.0, math.radians(13.0)), mat="polymer_hk")
    apply_boolean_cut_list(obj, [cav, win_cut], mats, col, solver="MANIFOLD")

    # Vitres latérales fumées translucides + cartouches 5.56mm laiton/cuivre visibles dans la fenêtre + talon HK !
    acc = MeshBuilder("polymer_hk", uv_scale=5.0)
    # Vitres latérales translucides
    for side in (-1.0, 1.0):
        acc.box(0.042, 0.168, 0.004, (0.112, -0.228, side * 0.023), (0.0, 0.0, math.radians(13.0)), bevel=0.0008, mat="mag_window")
    # 7 cartouches 5.56mm (étui laiton + ogive cuivre) visibles à travers la fenêtre latérale !
    for k in range(7):
        cy = -0.152 - k * 0.023
        cx = 0.098 + k * 0.0052
        ang = math.radians(11.0 + k * 1.1)
        acc.cylinder(0.0095, 0.0095, 0.072, 12, "x", (cx - 0.008, cy, 0.0), (0.0, 0.0, ang), mat="brass")
        acc.cylinder(0.0035, 0.0075, 0.032, 12, "x", (cx + 0.038, cy + 0.006, 0.0), (0.0, 0.0, ang), mat="copper")
    # Nervures de préhension horizontales & talon caoutchouté HK
    for k in range(4):
        acc.box(0.132, 0.008, 0.054, (0.138 + k * 0.003, -0.338 - k * 0.016, 0.0), (0.0, 0.0, math.radians(19.0)), bevel=0.0015, mat="polymer_hk")
    acc.box(0.148, 0.020, 0.058, (0.153, -0.413, 0.0), (0.0, 0.0, math.radians(20.0)), bevel=0.003, mat="rubber_butt")
    acc_obj = acc.to_object("__hk_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_hk416_ressort_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort élévateur inox en Z suivant la courbe STANAG + planchette anti-bascule."""
    mb = MeshBuilder("steel_spring", uv_scale=6.0)
    pts: list[tuple[float, float, float]] = []
    n_zigs = 11
    for k in range(n_zigs + 1):
        t = k / n_zigs
        y = -0.388 + 0.395 * t
        cx = 0.146 - 0.058 * (t ** 1.25)
        dx = 0.038 if (k % 2 == 0) else -0.038
        dz = 0.012 if (k % 2 == 0) else -0.012
        pts.append((cx + dx, y, -dz))
        pts.append((cx + dx, y, dz))
    mb.sweep_wire(pts, wire_r=0.0036, sides=8, mat="steel_spring")
    mb.box(0.104, 0.018, 0.034, (0.088, 0.024, 0.0), bevel=0.002, mat="polymer_hk")
    return mb.to_object("hk416_ressort_chargeur", mats, col)


BUILDERS = {
    "hk416_boitier": build_hk416_boitier,
    "hk416_ensemble_mobile": build_hk416_ensemble_mobile,
    "hk416_tete_culasse": build_hk416_tete_culasse,
    "hk416_extracteur": build_hk416_extracteur,
    "hk416_percuteur": build_hk416_percuteur,
    "hk416_detente": build_hk416_detente,
    "hk416_gardemain": build_hk416_gardemain,
    "hk416_canon_piston": build_hk416_canon_piston,
    "hk416_piston": build_hk416_piston,
    "hk416_cache_flamme": build_hk416_cache_flamme,
    "hk416_crosse": build_hk416_crosse,
    "hk416_tampon": build_hk416_tampon,
    "hk416_chargeur": build_hk416_chargeur,
    "hk416_ressort_chargeur": build_hk416_ressort_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("HK416StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.4, -3.0, 2.4), (54, 0, 38), 440.0, 2.4, (1.0, 0.98, 0.95)),
        ("FillLight", (-2.6, -2.2, 1.2), (68, 0, -48), 195.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-1.0, 3.0, 2.0), (122, 0, -158), 340.0, 1.8, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.6, -2.0), (165, 0, 0), 80.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (forward assist, déflecteur, Quad-Rail, fenêtre translucide + cartouches laiton, Slim Line)
    aim_and_render("hk416_hd_right.png", (0.56, 0.28, 3.75), (0.04, 0.02, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (pictogrammes rouge/blanc HK, sélecteur, bolt catch, crosse Slim Line, cache-flamme 4 fentes)
    aim_and_render("hk416_hd_left.png", (-0.56, 0.28, -3.75), (0.04, 0.02, 0.0), frame=1)
    # 3) Gros plan boîtier/Quad-Rail/bloc gaz A5/chargeur fenêtre
    aim_and_render("hk416_hd_detail.png", (1.35, 0.36, 1.48), (0.36, 0.12, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 14 pièces sur 4 niveaux)
    aim_and_render("hk416_hd_exploded.png", (0.78, 0.34, 5.75), (0.06, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "hk416-a5"), None)
    if not arme:
        raise RuntimeError("Arme 'hk416-a5' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_hk416-a5")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 260.0
    ld.size = 2.4
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.4, -2.8, 2.5)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_hk416-a5", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "hk416-a5"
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
    print(f"[HK416 A5 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[HK416 A5 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
