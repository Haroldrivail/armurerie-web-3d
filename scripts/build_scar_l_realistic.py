#!/usr/bin/env python3
"""
Modélisation haute fidélité du FN SCAR-L (Mk 16 Mod 0 — FN Herstal) dans Blender 5.3.1.
Produit :
  - blender/fn-scar-l.blend (scène éditable avec textures PBR multi-tons FDE packées & NLA Explode)
  - public/models/fn_scar_l.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 9 noms `nomNoeud3D` et la hiérarchie récursive à 4 niveaux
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
BLEND_PATH = WEB_ROOT / "blender/fn-scar-l.blend"
GLB_PATH = WEB_ROOT / "public/models/fn_scar_l.glb"


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit glTF (+X bouche, +Y haut, +Z droite) vers Blender (+X, -Z, +Y)."""
    return Vector((x, -z, y))


# ==================== TEXTURES PBR PACKÉES (ALUMINIUM ANODISÉ FDE, POLYMÈRE GRENÉ) ====================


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
    """Génère les textures PBR packées : aluminium extrudé brossé FDE, polymère micro-grain et grip quadrillé."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(2009)

    # 1) Aluminium extrudé anodisé FDE (micro-brossage longitudinal d'extrusion CNC)
    sz = 256
    base = rng.normal(0.5, 0.10, (sz, sz)).astype(np.float32)
    extruded = (
        base * 0.35
        + np.roll(base, 1, axis=1) * 0.25
        + np.roll(base, -1, axis=1) * 0.25
        + np.roll(base, 2, axis=1) * 0.075
        + np.roll(base, -2, axis=1) * 0.075
    )
    h_alu = np.clip(extruded, 0.0, 1.0)
    textures["alu_normal"] = _make_blender_image("Tex_SCAR_Alu_Normal", _height_to_normal_rgba(h_alu, 0.70), "Non-Color")

    r_alu = np.empty((sz, sz, 4), dtype=np.float32)
    ra = np.clip(0.36 + (h_alu - 0.5) * 0.14, 0.26, 0.48)
    r_alu[..., 0] = ra
    r_alu[..., 1] = ra
    r_alu[..., 2] = ra
    r_alu[..., 3] = 1.0
    textures["alu_rough"] = _make_blender_image("Tex_SCAR_Alu_Rough", r_alu, "Non-Color")

    # 2) Polymère militaire FN micro-grené (lower & crosse)
    poly_n = rng.normal(0.5, 0.14, (sz, sz)).astype(np.float32)
    poly_s = (
        poly_n * 0.50
        + np.roll(poly_n, 1, axis=0) * 0.125
        + np.roll(poly_n, -1, axis=0) * 0.125
        + np.roll(poly_n, 1, axis=1) * 0.125
        + np.roll(poly_n, -1, axis=1) * 0.125
    )
    textures["poly_normal"] = _make_blender_image("Tex_SCAR_Poly_Normal", _height_to_normal_rgba(np.clip(poly_s, 0, 1), 1.3), "Non-Color")

    # 3) Quadrillage losange fin pour la poignée pistolet SCAR
    cells = 22
    u = np.linspace(0.0, cells, sz, endpoint=False)
    v = np.linspace(0.0, cells, sz, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    d1 = np.abs(((uu + vv) % 1.0) - 0.5) * 2.0
    d2 = np.abs(((uu - vv) % 1.0) - 0.5) * 2.0
    diam = np.clip(1.0 - np.maximum(d1, d2) * 1.15, 0.0, 1.0)
    textures["grip_normal"] = _make_blender_image("Tex_SCAR_Grip_Normal", _height_to_normal_rgba(diam, 3.8), "Non-Color")

    return textures


# ==================== MATÉRIAUX "50 SHADES OF FDE" FN SCAR-L ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Upper aluminium extrudé FDE : bronze-sable métallisé satiné (teinte #1)
        "fde_upper_alu": {
            "color": (0.31, 0.215, 0.105, 1.0),
            "metallic": 0.68,
            "roughness": 0.36,
            "coat": 0.12,
            "normal_tex": textures["alu_normal"],
            "normal_strength": 0.24,
            "rough_tex": textures["alu_rough"],
        },
        # Lower polymère FDE : sable clair mat non métallique (teinte #2)
        "fde_lower_poly": {
            "color": (0.42, 0.31, 0.175, 1.0),
            "metallic": 0.0,
            "roughness": 0.76,
            "coat": 0.03,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.32,
        },
        # Crosse polymère FDE : sable chaud légèrement plus soutenu (teinte #3)
        "fde_stock_poly": {
            "color": (0.36, 0.255, 0.135, 1.0),
            "metallic": 0.0,
            "roughness": 0.74,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.28,
        },
        # Appui-joue & poignée pistolet FDE quadrillée (teinte #4)
        "fde_grip_checkered": {
            "color": (0.39, 0.28, 0.155, 1.0),
            "metallic": 0.0,
            "roughness": 0.84,
            "coat": 0.0,
            "normal_tex": textures["grip_normal"],
            "normal_strength": 0.90,
        },
        # Chargeur acier STANAG traité FDE bronze-doré (teinte #5)
        "fde_mag_steel": {
            "color": (0.34, 0.245, 0.130, 1.0),
            "metallic": 0.78,
            "roughness": 0.38,
            "coat": 0.08,
            "normal_tex": textures["alu_normal"],
            "normal_strength": 0.18,
        },
        # Rails Picatinny, vis Torx, canon, organes, commandes en noir tactique contrastant
        "steel_black": {
            "color": (0.015, 0.017, 0.021, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.08,
            "normal_tex": textures["alu_normal"],
            "normal_strength": 0.18,
        },
        "alu_rail_black": {
            "color": (0.020, 0.022, 0.027, 1.0),
            "metallic": 0.74,
            "roughness": 0.44,
            "coat": 0.06,
        },
        "polymer_black": {
            "color": (0.012, 0.013, 0.016, 1.0),
            "metallic": 0.0,
            "roughness": 0.82,
            "coat": 0.02,
        },
        "rubber_black": {
            "color": (0.009, 0.010, 0.012, 1.0),
            "metallic": 0.0,
            "roughness": 0.92,
            "coat": 0.0,
        },
        "steel_carrier": {
            "color": (0.14, 0.15, 0.17, 1.0),
            "metallic": 0.90,
            "roughness": 0.28,
            "coat": 0.10,
        },
        "steel_stainless": {
            "color": (0.64, 0.67, 0.72, 1.0),
            "metallic": 0.95,
            "roughness": 0.20,
            "coat": 0.10,
        },
        "steel_spring": {
            "color": (0.36, 0.40, 0.46, 1.0),
            "metallic": 0.90,
            "roughness": 0.28,
            "coat": 0.04,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.45,
            "roughness": 0.72,
            "coat": 0.0,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_SCAR_{key}")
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

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.048,
        slots: int = 24,
        facing: str = "top",
        mat: str | None = "fde_upper_alu",
    ) -> None:
        """Rail MIL-STD-1913 Picatinny orientable (top, bottom, left, right)."""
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
    mat: str = "fde_upper_alu",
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


def scar_upper_section(x: float, y_bot: float = 0.068, y_top: float = 0.226, hz: float = 0.049) -> list[tuple[float, float, float]]:
    """Section octogonale extrudée authentique du boîtier supérieur monolithique FN SCAR-L."""
    return [
        (x, y_bot, -hz + 0.011),
        (x, y_bot + 0.014, -hz),
        (x, y_top - 0.032, -hz),
        (x, y_top - 0.014, -hz + 0.011),
        (x, y_top, -hz + 0.018),
        (x, y_top, hz - 0.018),
        (x, y_top - 0.014, hz - 0.011),
        (x, y_top - 0.032, hz),
        (x, y_bot + 0.014, hz),
        (x, y_bot, hz - 0.011),
    ]


# ==================== SCULPTURE DES 9 COMPOSANTS FN SCAR-L ====================


def build_scar_upper(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier supérieur monolithique aluminium extrudé FDE : 4 rails Picatinny, 6 vis Torx, ouïes d'aération, hausse rabattable."""
    mb = MeshBuilder("fde_upper_alu", uv_scale=3.0)
    mb.loft_rings(
        [
            scar_upper_section(-0.365, 0.068, 0.224, 0.047),
            scar_upper_section(-0.352, 0.068, 0.226, 0.049),
            scar_upper_section(0.578, 0.068, 0.226, 0.049),
            scar_upper_section(0.592, 0.072, 0.222, 0.046),
        ],
        closed_caps=True,
        mat="fde_upper_alu",
    )
    obj = mb.to_object("scar_upper", mats, col)

    # Usinages Booléens CNC MANIFOLD : cavité interne, fenêtre d'éjection, rainures de levier, 4 ouïes d'aération
    cuts: list[MeshBuilder] = [
        # 1) Canal interne longitudinal recevant l'ensemble mobile, le canon et le piston
        _cut_box(0.920, 0.125, 0.068, (0.125, 0.128, 0.0), mat="fde_upper_alu"),
        # 2) Fenêtre d'éjection côté droit (+Z)
        _cut_box(0.185, 0.056, 0.060, (0.045, 0.128, 0.038), mat="fde_upper_alu"),
        # 3) Rainures horizontales bilatérales du levier d'armement réversible SCAR !
        _cut_box(0.320, 0.020, 0.120, (0.135, 0.164, 0.0), mat="fde_upper_alu"),
        # 4) Ouverture frontale du tunnel de canon & piston gaz
        _cut_cyl(0.030, 0.080, 28, "x", (0.585, 0.114, 0.0), mat="bore_dark"),
        _cut_cyl(0.020, 0.080, 24, "x", (0.585, 0.170, 0.0), mat="bore_dark"),
    ]
    # 5) 4 ouïes d'aération oblongues signature FN SCAR placées proprement au-dessus du rail latéral !
    for vx in (0.355, 0.415, 0.475, 0.535):
        cuts.append(_cut_box(0.036, 0.016, 0.120, (vx, 0.172, 0.0), mat="fde_upper_alu"))

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # Accessoires CNC montés sur l'upper :
    # - Rail Picatinny supérieur continu FDE (30 crans)
    # - Rails latéraux gauche/droite & rail inférieur NOIRS (contraste tactique SCAR)
    # - 6 vis Torx de maintien rapide du canon (3 par flanc)
    # - Déflecteur d'étuis polymère noir, hausse rabattable arrière SCAR, boucles de bretelle acier
    acc = MeshBuilder("fde_upper_alu", uv_scale=4.5)
    acc.picatinny_rail(-0.352, 0.578, 0.226, 0.0, width=0.050, slots=30, facing="top", mat="fde_upper_alu")
    acc.picatinny_rail(0.335, 0.560, 0.118, 0.049, width=0.040, slots=8, facing="right", mat="alu_rail_black")
    acc.picatinny_rail(0.335, 0.560, 0.118, -0.049, width=0.040, slots=8, facing="left", mat="alu_rail_black")
    acc.picatinny_rail(0.245, 0.560, 0.068, 0.0, width=0.046, slots=11, facing="bottom", mat="alu_rail_black")

    # 6 vis Torx en acier noir de maintien rapide du canon (3 par côté !)
    for side in (-1.0, 1.0):
        for tx in (0.215, 0.275, 0.335):
            acc.cylinder(0.011, 0.011, 0.008, 16, "z", (tx, 0.088, side * 0.0495), mat="steel_black")
            acc.cylinder(0.0055, 0.0055, 0.009, 6, "z", (tx, 0.088, side * 0.0505), mat="bore_dark")

    # Déflecteur d'étuis polymère noir juste derrière la fenêtre d'éjection (+Z)
    acc.profile_xy(
        [(-0.082, 0.100), (-0.046, 0.100), (-0.052, 0.156), (-0.078, 0.156)],
        thickness=0.022,
        z_center=0.056,
        bevel=0.003,
        mat="polymer_black",
    )

    # Hausse combat rabattable arrière FN SCAR montée sur le rail supérieur (X = -0.305)
    acc.box(0.068, 0.018, 0.056, (-0.305, 0.244, 0.0), bevel=0.002, mat="steel_black")
    acc.profile_xy(
        [(-0.332, 0.248), (-0.285, 0.248), (-0.296, 0.306), (-0.324, 0.306)],
        thickness=0.044,
        bevel=0.0025,
        mat="steel_black",
    )
    # Tambour de réglage en élévation + œilleton dioptre
    acc.cylinder(0.015, 0.015, 0.020, 18, "x", (-0.312, 0.286, 0.0), mat="steel_carrier")
    acc.cylinder(0.0075, 0.0075, 0.024, 14, "x", (-0.312, 0.286, 0.0), mat="bore_dark")

    # Boucles de bretelle avant/arrière en acier noir
    for side in (-1.0, 1.0):
        acc.box(0.026, 0.028, 0.010, (0.558, 0.168, side * 0.052), bevel=0.002, mat="steel_black")
        acc.box(0.026, 0.028, 0.010, (-0.340, 0.168, side * 0.052), bevel=0.002, mat="steel_black")

    acc_obj = acc.to_object("__scar_upper_acc", mats, col)
    return _join_into(obj, [acc_obj])


def build_scar_ensemble_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Transporteur lourd monobloc FN SCAR + levier d'armement latéral gauche + ressort récupérateur supérieur intégré."""
    mb = MeshBuilder("steel_carrier", uv_scale=4.5)
    # Bloc massif supérieur du transporteur SCAR (visible à travers la fenêtre d'éjection)
    mb.box(0.365, 0.072, 0.058, (-0.065, 0.142, 0.0), bevel=0.004, segments=2, mat="steel_carrier")
    # Face avant de poussée du piston court
    mb.box(0.095, 0.042, 0.046, (0.155, 0.168, 0.0), bevel=0.003, mat="steel_carrier")
    # Levier d'armement réversible incliné SCAR côté gauche (-Z) sortant proprement par la rainure !
    mb.box(0.028, 0.018, 0.088, (0.165, 0.164, -0.066), (0.0, 0.0, 0.0), bevel=0.0025, mat="steel_black")
    mb.cylinder(0.011, 0.012, 0.052, 16, "z", (0.165, 0.164, -0.105), mat="steel_black")
    # Ressort récupérateur intégré supérieur + tige guide + tampon amortisseur arrière
    mb.cylinder(0.006, 0.006, 0.425, 14, "x", (-0.125, 0.184, 0.0), mat="steel_stainless")
    mb.spring(0.0125, 0.0028, 0.375, turns=22.0, axis="x", pos=(-0.135, 0.184, 0.0), mat="steel_spring")
    mb.box(0.032, 0.052, 0.052, (-0.338, 0.166, 0.0), bevel=0.003, mat="polymer_black")
    return mb.to_object("scar_ensemble_mobile", mats, col)


def build_scar_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Tête de culasse rotative multi-tenons (7 tenons radiaux) + extracteur + axe de came."""
    mb = MeshBuilder("steel_stainless", uv_scale=6.0)
    mb.cylinder(0.020, 0.020, 0.125, 24, "x", (0.118, 0.114, 0.0), mat="steel_carrier")
    # 7 tenons radiaux de verrouillage autour de la tête
    for k in range(7):
        ang = 2.0 * math.pi * k / 7
        ly = 0.114 + 0.0225 * math.cos(ang)
        lz = 0.0225 * math.sin(ang)
        mb.box(0.022, 0.009, 0.009, (0.168, ly, lz), (ang, 0.0, 0.0), bevel=0.001, mat="steel_stainless")
    # Extracteur large + pion de came supérieur
    mb.box(0.056, 0.011, 0.012, (0.142, 0.118, 0.022), bevel=0.0015, mat="steel_black")
    mb.cylinder(0.007, 0.007, 0.024, 14, "y", (0.095, 0.136, 0.0), mat="steel_stainless")
    return mb.to_object("scar_culasse", mats, col)


def build_scar_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur axial SCAR avec collerette et ressort anti-rebond."""
    mb = MeshBuilder("steel_stainless", uv_scale=7.0)
    mb.cylinder(0.0036, 0.0052, 0.048, 12, "x", (0.158, 0.114, 0.0), mat="steel_stainless")
    mb.cylinder(0.0058, 0.0058, 0.145, 14, "x", (0.068, 0.114, 0.0), mat="steel_stainless")
    mb.cylinder(0.0115, 0.0115, 0.008, 16, "x", (-0.004, 0.114, 0.0), mat="steel_stainless")
    mb.spring(0.0082, 0.0018, 0.068, turns=10.0, axis="x", pos=(0.098, 0.114, 0.0), mat="steel_spring")
    return mb.to_object("scar_percuteur", mats, col)


def build_scar_lower(mats: dict[str, Any], col: Any) -> Any:
    """Lower polymère FDE sable clair : puits de chargeur STANAG évasé, commandes noires ambidextres et poignée A2/SCAR."""
    # 1) Corps principal polymère du lower + puits de chargeur STANAG (étanche -> puits creux MANIFOLD)
    mb_low = MeshBuilder("fde_lower_poly", uv_scale=4.0)
    mb_low.profile_xy(
        [
            (-0.358, 0.069),
            (0.228, 0.069),
            (0.228, 0.036),
            (0.188, -0.044),
            (0.012, -0.044),
            (-0.014, 0.002),
            (-0.312, 0.002),
            (-0.358, 0.028),
        ],
        thickness=0.078,
        bevel=0.005,
        segments=2,
        mat="fde_lower_poly",
    )
    obj_low = mb_low.to_object("scar_lower", mats, col)

    apply_boolean_cut_list(
        obj_low,
        [
            # Puits de chargeur STANAG 5.56mm creux
            _cut_box(0.142, 0.135, 0.056, (0.100, 0.005, 0.0), mat="fde_lower_poly"),
            # Cavité interne de bloc détente
            _cut_box(0.290, 0.060, 0.052, (-0.165, 0.046, 0.0), mat="fde_lower_poly"),
            # Fente passage détente
            _cut_box(0.058, 0.036, 0.022, (-0.115, 0.004, 0.0), mat="fde_lower_poly"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Pontet combat élargi, poignée pistolet SCAR FDE quadrillée, commandes noires ambidextres & détente
    det = MeshBuilder("fde_lower_poly", uv_scale=4.5)

    # Rainures horizontales de préhension à l'avant du puits de chargeur + lèvre évasée
    for k in range(5):
        det.box(0.006, 0.008, 0.064, (0.204 - k * 0.007, 0.026 - k * 0.014, 0.0), bevel=0.001, mat="fde_lower_poly")
    det.box(0.184, 0.014, 0.088, (0.100, -0.042, 0.0), bevel=0.003, mat="fde_lower_poly")

    # Pontet polymère élargi + queue de détente courbée acier noir
    det.profile_xy(
        [
            (-0.220, 0.006),
            (-0.205, -0.070),
            (0.014, -0.070),
            (0.028, -0.036),
            (0.010, -0.036),
            (0.000, -0.056),
            (-0.192, -0.056),
            (-0.204, 0.006),
        ],
        thickness=0.036,
        bevel=0.003,
        mat="fde_lower_poly",
    )
    det.profile_xy(
        [(-0.128, 0.008), (-0.106, 0.008), (-0.120, -0.026), (-0.098, -0.056), (-0.116, -0.058), (-0.136, -0.024)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_black",
    )

    # Poignée pistolet ergonomique FN SCAR / A2 FDE (angle 24°, ergot de doigt, panneaux quadrillés PBR)
    def gp_x(y: float) -> float:
        return -0.275 - (0.005 - y) * math.tan(math.radians(24.0))

    gp_rings = []
    for y, hx, hz in (
        (0.006, 0.058, 0.033),
        (-0.045, 0.054, 0.032),
        (-0.105, 0.060, 0.035),  # ergot A2 de séparation d'index
        (-0.175, 0.056, 0.034),
        (-0.255, 0.062, 0.035),
    ):
        cx = gp_x(y)
        c = 0.010
        gp_rings.append([
            (cx + hx - c, y, hz),
            (cx + hx, y, hz - c),
            (cx + hx, y, -hz + c),
            (cx + hx - c, y, -hz),
            (cx - hx + c, y, -hz),
            (cx - hx, y, -hz + c),
            (cx - hx, y, hz - c),
            (cx - hx + c, y, hz),
        ])
    det.loft_rings(gp_rings, closed_caps=True, mat="fde_lower_poly", uv_scale=4.0)
    for side in (-1.0, 1.0):
        det.profile_xy(
            [
                (gp_x(-0.045) - 0.036, -0.045),
                (gp_x(-0.045) + 0.034, -0.045),
                (gp_x(-0.235) + 0.038, -0.235),
                (gp_x(-0.235) - 0.038, -0.235),
            ],
            thickness=0.006,
            z_center=side * 0.034,
            bevel=0.0018,
            mat="fde_grip_checkered",
            uv_scale=6.2,
        )

    # Commandes tactiques NOIRES contrastantes sur le lower FDE :
    # 1) Sélecteur de tir ambidextre 45° SCAR (des deux côtés)
    det.cylinder(0.015, 0.015, 0.092, 18, "z", (-0.212, 0.038, 0.0), mat="polymer_black")
    for side in (-1.0, 1.0):
        det.box(0.052, 0.014, 0.012, (-0.194, 0.042, side * 0.046), (0.0, 0.0, 0.22), bevel=0.002, mat="polymer_black")
    # 2) Boutons ambidextres de déverrouillage chargeur + protections (fences)
    for side in (-1.0, 1.0):
        det.box(0.036, 0.022, 0.012, (0.036, 0.016, side * 0.042), bevel=0.002, mat="steel_black")
    # 3) Palette d'arrêtoir de culasse (bolt catch paddle) côté gauche (-Z)
    det.box(0.024, 0.054, 0.012, (0.038, 0.054, -0.043), bevel=0.002, mat="steel_black")
    # 4) Goupilles captives de démontage avant/arrière + axes détente
    det.cylinder(0.011, 0.011, 0.092, 16, "z", (0.202, 0.056, 0.0), mat="steel_black")
    det.cylinder(0.011, 0.011, 0.092, 16, "z", (-0.335, 0.056, 0.0), mat="steel_black")
    det.cylinder(0.007, 0.007, 0.086, 14, "z", (-0.115, 0.032, 0.0), mat="steel_black")
    det.cylinder(0.007, 0.007, 0.086, 14, "z", (-0.055, 0.032, 0.0), mat="steel_black")

    obj_det = det.to_object("__scar_lower_det", mats, col)
    return _join_into(obj_low, [obj_det])


def build_scar_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon flottant martelé à froid 5.56mm + extension 6 vis + bloc gaz à guidon rabattable + cache-flamme ajouré PWS/FN."""
    mb = MeshBuilder("steel_black", uv_scale=4.0)

    # 1) Extension de canon & berceau d'ancrage à 6 vis (logé dans l'upper, visible en vue éclatée)
    mb.box(0.185, 0.052, 0.060, (0.255, 0.112, 0.0), bevel=0.004, mat="steel_carrier")
    # 2) Canon étagé lourd flottant (X = +0.165 à +1.050, axe Y = +0.114)
    mb.hollow_tube(0.025, 0.010, 0.360, 32, "x", (0.345, 0.114, 0.0), mat_outer="steel_black", mat_inner="bore_dark")
    mb.hollow_tube(0.020, 0.010, 0.530, 32, "x", (0.785, 0.114, 0.0), crown=0.004, mat_outer="steel_black", mat_inner="bore_dark")

    # 3) Cache-flamme / compensateur FN SCAR PWS 3 branches ajouré (X = +1.048 à +1.158)
    mb.hollow_tube(0.024, 0.012, 0.032, 24, "x", (1.064, 0.114, 0.0), mat_outer="steel_black", mat_inner="bore_dark")
    for k in range(3):
        ang = 2.0 * math.pi * k / 3 + math.pi / 6
        py = 0.114 + 0.0185 * math.cos(ang)
        pz = 0.0185 * math.sin(ang)
        mb.box(0.082, 0.0095, 0.0095, (1.116, py, pz), (ang, 0.0, 0.0), bevel=0.0012, mat="steel_black")
    # Bague intermédiaire de frein de bouche à ports latéraux
    mb.hollow_tube(0.0235, 0.013, 0.016, 24, "x", (1.102, 0.114, 0.0), mat_outer="steel_black", mat_inner="bore_dark")

    obj_bar = mb.to_object("scar_canon", mats, col)

    # 4) BLOC GAZ FN SCAR + GUIDON RABATTABLE À TUNNEL PROTECTEUR (X = +0.605 à +0.708)
    gb = MeshBuilder("steel_black", uv_scale=4.5)
    gb.profile_xy(
        [
            (0.606, 0.084),
            (0.706, 0.084),
            (0.706, 0.194),
            (0.676, 0.214),
            (0.618, 0.214),
            (0.606, 0.190),
        ],
        thickness=0.048,
        bevel=0.003,
        mat="steel_black",
    )
    # Tour de guidon rabattable relevée au-dessus du bloc gaz (alignée sur Y = +0.286 de la hausse !)
    gb.profile_xy(
        [(0.630, 0.210), (0.674, 0.210), (0.668, 0.308), (0.636, 0.308)],
        thickness=0.036,
        bevel=0.0025,
        mat="steel_black",
    )
    obj_gb = gb.to_object("__scar_gb", mats, col)

    # Usinage MANIFOLD du tunnel circulaire du guidon SCAR + logement du piston !
    apply_boolean_cut_list(
        obj_gb,
        [
            _cut_cyl(0.0145, 0.080, 22, "x", (0.652, 0.286, 0.0), mat="bore_dark"),
            _cut_cyl(0.0165, 0.130, 22, "x", (0.656, 0.170, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Aiguille centrale du guidon + tenon de baïonnette sous le bloc gaz
    fp = MeshBuilder("steel_black", uv_scale=6.0)
    fp.cylinder(0.0026, 0.0030, 0.022, 10, "y", (0.652, 0.280, 0.0), mat="steel_black")
    fp.box(0.044, 0.018, 0.018, (0.675, 0.076, 0.0), bevel=0.002, mat="steel_black")
    obj_fp = fp.to_object("__scar_fp", mats, col)

    return _join_into(obj_bar, [obj_gb, obj_fp])


def build_scar_piston(mats: dict[str, Any], col: Any) -> Any:
    """Piston court en acier inoxydable + ressort de rappel + régulateur frontal 2 positions sans outil."""
    mb = MeshBuilder("steel_stainless", uv_scale=6.0)
    # Tige de piston court inox reliée solidement jusqu'au régulateur frontal (X = +0.345 à +0.715, Y = +0.170)
    mb.cylinder(0.0085, 0.0085, 0.350, 20, "x", (0.520, 0.170, 0.0), mat="steel_stainless")
    mb.cylinder(0.0145, 0.0145, 0.072, 22, "x", (0.612, 0.170, 0.0), mat="steel_stainless")
    mb.spring(0.0130, 0.0024, 0.175, turns=14.0, axis="x", pos=(0.455, 0.170, 0.0), mat="steel_spring")
    # Régulateur rotatif frontal à ailette (accessible devant le bloc gaz à X = +0.715 !)
    mb.cylinder(0.0155, 0.0155, 0.046, 22, "x", (0.710, 0.170, 0.0), mat="steel_black")
    mb.box(0.024, 0.036, 0.010, (0.732, 0.178, 0.0), (0.0, 0.0, 0.0), bevel=0.002, mat="steel_black")
    return mb.to_object("scar_piston", mats, col)


def build_scar_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse pliante & télescopique emblématique FN SCAR ('UGG boot') : charnière, appui-joue réglable et sabot caoutchouc."""
    mb = MeshBuilder("fde_stock_poly", uv_scale=3.4)

    # 1) Bloc charnière de pliage latéral droit + bouton poussoir noir gauche (X = -0.365 à -0.448)
    mb.box(0.086, 0.158, 0.088, (-0.405, 0.140, 0.0), bevel=0.006, segments=2, mat="fde_stock_poly")
    mb.cylinder(0.018, 0.018, 0.160, 18, "y", (-0.376, 0.140, 0.046), mat="steel_black")
    mb.box(0.034, 0.036, 0.012, (-0.412, 0.140, -0.048), bevel=0.0025, mat="polymer_black")

    # 2) Corps principal télescopique profil "botte SCAR" (manchon avant + crosse arrière à décrochement)
    mb.profile_xy(
        [
            (-0.442, 0.214),
            (-0.845, 0.208),
            (-0.845, 0.065),
            (-0.755, 0.052),
            (-0.565, 0.056),
            (-0.442, 0.068),
        ],
        thickness=0.072,
        bevel=0.007,
        segments=2,
        mat="fde_stock_poly",
    )
    # Section arrière "talon de botte" descendant gracieusement vers la plaque de couche caoutchouc
    mb.profile_xy(
        [
            (-0.775, 0.206),
            (-0.985, 0.202),
            (-0.992, -0.135),
            (-0.920, -0.148),
            (-0.855, -0.080),
            (-0.790, 0.045),
            (-0.755, 0.070),
        ],
        thickness=0.076,
        bevel=0.008,
        segments=2,
        mat="fde_stock_poly",
    )

    # 3) APPUI-JOUE RÉGLABLE EN HAUTEUR (cheek riser) profilé sur le dessus de la crosse + boutons noirs
    mb.profile_xy(
        [
            (-0.505, 0.206),
            (-0.835, 0.204),
            (-0.822, 0.236),
            (-0.525, 0.236),
        ],
        thickness=0.082,
        bevel=0.008,
        segments=2,
        mat="fde_lower_poly",
    )
    # Boutons de réglage noirs (longueur sous la crosse + hauteur appui-joue sur les côtés)
    mb.box(0.068, 0.022, 0.044, (-0.705, 0.052, 0.0), bevel=0.003, mat="polymer_black")
    for side in (-1.0, 1.0):
        mb.cylinder(0.015, 0.015, 0.008, 16, "z", (-0.675, 0.168, side * 0.039), mat="polymer_black")
    # Passant de bretelle arrière en acier noir
    mb.box(0.018, 0.052, 0.014, (-0.918, -0.025, -0.042), bevel=0.002, mat="steel_black")

    # 4) Sabot amortisseur en caoutchouc noir nervuré (X = -0.985 à -1.018)
    mb.profile_xy(
        [
            (-0.982, 0.202),
            (-1.012, 0.194),
            (-1.018, -0.128),
            (-0.986, -0.142),
        ],
        thickness=0.078,
        bevel=0.006,
        segments=2,
        mat="rubber_black",
    )
    for k in range(7):
        mb.box(0.005, 0.014, 0.068, (-1.018, 0.155 - k * 0.042, 0.0), bevel=0.001, mat="rubber_black")

    return mb.to_object("scar_crosse", mats, col)


def build_scar_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur acier 30 coups STANAG 5.56mm traité FDE : haut droit, légère courbe inférieure, nervures verticales, talon noir."""
    mb = MeshBuilder("fde_mag_steel", uv_scale=4.0)

    # Profil STANAG 5.56mm authentique : droit dans le puits puis courbe douce vers l'avant
    def stanag_ring(x: float, y: float, ang: float, half_len: float = 0.066, half_w: float = 0.025) -> list[tuple[float, float, float]]:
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
        (0.100, 0.055, 0.0),
        (0.100, -0.045, 0.0),
        (0.105, -0.125, math.radians(6.0)),
        (0.118, -0.215, math.radians(12.0)),
        (0.138, -0.310, math.radians(17.0)),
        (0.162, -0.405, math.radians(20.0)),
    ]
    mb.loft_rings([stanag_ring(x, y, a) for (x, y, a) in stations], closed_caps=True, mat="fde_mag_steel")
    obj = mb.to_object("scar_chargeur", mats, col)

    # Évidement interne du chargeur STANAG (MANIFOLD)
    cav = MeshBuilder("bore_dark")
    cav_st = [
        (0.100, 0.072, 0.0),
        (0.100, -0.045, 0.0),
        (0.118, -0.215, math.radians(12.0)),
        (0.158, -0.392, math.radians(20.0)),
    ]
    cav.loft_rings([stanag_ring(x, y, a, 0.056, 0.019) for (x, y, a) in cav_st], closed_caps=True, mat="bore_dark")
    apply_boolean_cut_list(obj, [cav], mats, col, solver="MANIFOLD")

    # Nervures verticales embouties STANAG + planchette anti-bascule noire + talon noir
    acc = MeshBuilder("fde_mag_steel", uv_scale=5.0)
    # 2 nervures verticales STANAG sur chaque flanc de la partie inférieure
    for side in (-1.0, 1.0):
        for dx in (-0.022, 0.022):
            acc.box(0.014, 0.285, 0.006, (0.126 + dx, -0.235, side * 0.0265), (0.0, 0.0, math.radians(14.0)), bevel=0.0015, mat="fde_mag_steel")
    # Talon polymère noir STANAG au bas du chargeur
    acc.box(0.146, 0.018, 0.058, (0.165, -0.412, 0.0), (0.0, 0.0, math.radians(20.0)), bevel=0.003, mat="polymer_black")
    # Planchette anti-bascule visible entre les lèvres d'alimentation
    acc.box(0.106, 0.016, 0.034, (0.100, 0.042, 0.0), bevel=0.002, mat="polymer_black")
    acc_obj = acc.to_object("__scar_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


BUILDERS = {
    "scar_upper": build_scar_upper,
    "scar_ensemble_mobile": build_scar_ensemble_mobile,
    "scar_culasse": build_scar_culasse,
    "scar_percuteur": build_scar_percuteur,
    "scar_lower": build_scar_lower,
    "scar_canon": build_scar_canon,
    "scar_piston": build_scar_piston,
    "scar_crosse": build_scar_crosse,
    "scar_chargeur": build_scar_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("SCARStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.4, -3.0, 2.4), (54, 0, 38), 420.0, 2.4, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.2, 1.2), (68, 0, -48), 185.0, 3.0, (0.82, 0.90, 1.0)),
        ("RimLight", (-1.0, 3.0, 2.0), (122, 0, -158), 320.0, 1.8, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.6, -2.0), (165, 0, 0), 75.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (50 Shades of FDE, fenêtre d'éjection + déflecteur, 6 vis Torx, 4 rails, crosse UGG-boot)
    aim_and_render("scar_l_hd_right.png", (0.58, 0.30, 3.85), (0.06, 0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (levier d'armement gauche, bolt catch, bouton pliage crosse, régulateur gaz)
    aim_and_render("scar_l_hd_left.png", (-0.58, 0.30, -3.85), (0.06, 0.04, 0.0), frame=1)
    # 3) Gros plan garde-main/rails/bloc gaz/cache-flamme 3 branches
    aim_and_render("scar_l_hd_detail.png", (1.42, 0.38, 1.55), (0.42, 0.14, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 9 pièces sur 4 niveaux)
    aim_and_render("scar_l_hd_exploded.png", (0.78, 0.36, 5.75), (0.06, 0.06, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "fn-scar-l"), None)
    if not arme:
        raise RuntimeError("Arme 'fn-scar-l' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_fn-scar-l")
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

    root_empty = bpy.data.objects.new("weapon_fn-scar-l", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "fn-scar-l"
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
    print(f"[FN SCAR-L HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[FN SCAR-L HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
