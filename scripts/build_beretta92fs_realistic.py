#!/usr/bin/env python3
"""
Modélisation haute fidélité du Beretta 92FS (M9) dans Blender 5.3.1.
Produit :
  - blender/beretta-92fs.blend (scène éditable avec textures PBR packées & piste NLA Explode)
  - public/models/beretta92fs.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 10 noms `nomNoeud3D` et la hiérarchie récursive à 3 niveaux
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
BLEND_PATH = WEB_ROOT / "blender/beretta-92fs.blend"
GLB_PATH = WEB_ROOT / "public/models/beretta92fs.glb"

# Échelle de référence : 1 mm = 0.005 u (Beretta 92FS : 217 mm = 1.085 u, angle poignée 17°)
GRIP_ANGLE_DEG = 17.0
GRIP_TAN = math.tan(math.radians(GRIP_ANGLE_DEG))


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit un point du repère glTF (+X canon, +Y haut, +Z droite) vers Blender (+X, -Z, +Y)."""
    return Vector((x, -z, y))


def grip_cx(y: float) -> float:
    """Centre X de la poignée Beretta 92FS (angle 17°) en fonction de Y."""
    return -0.242 - (0.095 - y) * GRIP_TAN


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
    """Génère les textures PBR packées : quadrillage losange Beretta et acier Bruniton satiné."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(1985)

    # 1) Quadrillage diamant (diamond checkering) des plaquettes Beretta 92FS
    size = 256
    cells = 20
    u = np.linspace(0.0, cells, size, endpoint=False)
    v = np.linspace(0.0, cells, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    # Coordonnées tournées à 45° pour former des pyramides losanges nettes
    d1 = np.abs(((uu + vv) % 1.0) - 0.5) * 2.0
    d2 = np.abs(((uu - vv) % 1.0) - 0.5) * 2.0
    diamond = np.clip(1.0 - np.maximum(d1, d2) * 1.12, 0.0, 1.0)
    diamond = np.minimum(diamond * 1.35, 0.90)
    h_chk = np.clip(diamond + rng.normal(0.0, 0.025, (size, size)).astype(np.float32), 0.0, 1.0)

    textures["check_normal"] = _make_blender_image("Tex_B92_Check_Normal", _height_to_normal_rgba(h_chk, 4.0), "Non-Color")

    rough_chk = np.empty((size, size, 4), dtype=np.float32)
    r_val = np.clip(0.84 - 0.16 * diamond + rng.normal(0.0, 0.02, (size, size)), 0.50, 0.94)
    rough_chk[..., 0] = r_val
    rough_chk[..., 1] = r_val
    rough_chk[..., 2] = r_val
    rough_chk[..., 3] = 1.0
    textures["check_rough"] = _make_blender_image("Tex_B92_Check_Rough", rough_chk, "Non-Color")

    # 2) Finition Bruniton / acier bronzé italien — micro-grain satiné très fin
    s2 = 256
    noise = rng.normal(0.5, 0.10, (s2, s2)).astype(np.float32)
    brushed = (
        noise * 0.40
        + np.roll(noise, 1, axis=1) * 0.25
        + np.roll(noise, -1, axis=1) * 0.25
        + np.roll(noise, 2, axis=1) * 0.05
        + np.roll(noise, -2, axis=1) * 0.05
    )
    h_brun = np.clip(brushed, 0.0, 1.0)
    textures["brun_normal"] = _make_blender_image("Tex_B92_Bruniton_Normal", _height_to_normal_rgba(h_brun, 0.55), "Non-Color")

    rough_brun = np.empty((s2, s2, 4), dtype=np.float32)
    rb = np.clip(0.32 + (h_brun - 0.5) * 0.14, 0.22, 0.44)
    rough_brun[..., 0] = rb
    rough_brun[..., 1] = rb
    rough_brun[..., 2] = rb
    rough_brun[..., 3] = 1.0
    textures["brun_rough"] = _make_blender_image("Tex_B92_Bruniton_Rough", rough_brun, "Non-Color")

    return textures


# ==================== MATÉRIAUX BERETTA 92FS ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        "steel_bruniton": {
            "color": (0.015, 0.018, 0.024, 1.0),
            "metallic": 0.88,
            "roughness": 0.30,
            "coat": 0.18,
            "normal_tex": textures["brun_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["brun_rough"],
        },
        "barrel_blued": {
            "color": (0.012, 0.015, 0.021, 1.0),
            "metallic": 0.92,
            "roughness": 0.24,
            "coat": 0.22,
            "normal_tex": textures["brun_normal"],
            "normal_strength": 0.14,
        },
        "alu_anodized": {
            "color": (0.018, 0.021, 0.026, 1.0),
            "metallic": 0.72,
            "roughness": 0.42,
            "coat": 0.08,
            "normal_tex": textures["brun_normal"],
            "normal_strength": 0.16,
        },
        "steel_controls": {
            "color": (0.013, 0.016, 0.021, 1.0),
            "metallic": 0.86,
            "roughness": 0.34,
            "coat": 0.12,
        },
        "steel_chrome": {
            "color": (0.68, 0.71, 0.76, 1.0),
            "metallic": 0.96,
            "roughness": 0.16,
            "coat": 0.12,
        },
        "steel_spring": {
            "color": (0.38, 0.42, 0.48, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        "bore_chrome": {
            "color": (0.16, 0.18, 0.21, 1.0),
            "metallic": 0.85,
            "roughness": 0.35,
            "coat": 0.05,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.50,
            "roughness": 0.68,
            "coat": 0.0,
        },
        "grip_smooth": {
            "color": (0.010, 0.011, 0.014, 1.0),
            "metallic": 0.0,
            "roughness": 0.62,
            "coat": 0.08,
        },
        "grip_checkered": {
            "color": (0.008, 0.010, 0.013, 1.0),
            "metallic": 0.0,
            "roughness": 0.78,
            "coat": 0.02,
            "normal_tex": textures["check_normal"],
            "normal_strength": 0.95,
            "rough_tex": textures["check_rough"],
        },
        "mag_pvd": {
            "color": (0.014, 0.016, 0.020, 1.0),
            "metallic": 0.84,
            "roughness": 0.34,
            "coat": 0.10,
        },
        "red_enamel": {
            "color": (0.78, 0.04, 0.03, 1.0),
            "metallic": 0.0,
            "roughness": 0.22,
            "coat": 0.35,
            "emissive": (0.65, 0.04, 0.03, 1.0),
            "emissive_strength": 0.35,
        },
        "sight_white": {
            "color": (0.94, 0.96, 0.94, 1.0),
            "metallic": 0.0,
            "roughness": 0.22,
            "coat": 0.18,
            "emissive": (0.82, 0.94, 0.86, 1.0),
            "emissive_strength": 0.50,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_B92_{key}")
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
            bsdf.inputs["Emission Strength"].default_value = spec.get("emissive_strength", 0.4)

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
        mat_inner: str | None = "bore_chrome",
    ) -> None:
        sub = bmesh.new()
        half = length * 0.5
        out_f, out_b, in_f, in_b, cr_f = [], [], [], [], []
        r_mid = r_inner + (r_outer - r_inner) * 0.52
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
                sub.faces.new((cr_f[s], in_f[s], in_f[sn], cr_f[sn])).material_index = mi_in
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
        wire_r: float = 0.0042,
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
    mat: str = "steel_bruniton",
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


def beretta_arched_slide_section(
    x: float,
    y_bot: float,
    y_arch_center: float,
    hz: float,
    arch_h: float,
    n_arc: int = 12,
) -> list[tuple[float, float, float]]:
    """Section transversale italienne authentique du Beretta 92FS : flancs droits + voûte demi-cylindrique."""
    pts: list[tuple[float, float, float]] = [
        (x, y_bot, -hz + 0.004),
        (x, y_bot + 0.004, -hz),
    ]
    # Arc supérieur de -Z (pi) à +Z (0)
    for k in range(n_arc + 1):
        th = math.pi * (1.0 - k / n_arc)
        z = hz * math.cos(th)
        y = y_arch_center + arch_h * math.sin(th)
        pts.append((x, y, z))
    pts.extend([
        (x, y_bot + 0.004, hz),
        (x, y_bot, hz - 0.004),
    ])
    return pts


def frame_dust_section(x: float, y_bot: float, y_top: float, hz: float, ch: float = 0.007) -> list[tuple[float, float, float]]:
    return [
        (x, y_bot, -hz + ch),
        (x, y_bot + ch, -hz),
        (x, y_top - 0.003, -hz),
        (x, y_top, -hz + 0.003),
        (x, y_top, hz - 0.003),
        (x, y_top - 0.003, hz),
        (x, y_bot + ch, hz),
        (x, y_bot, hz - ch),
    ]


# ==================== SCULPTURE DES 10 COMPOSANTS BERETTA 92FS ====================


def build_b92_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Culasse ouverte emblématique Beretta 92FS : voûte arrondie, échancrure supérieure géante, 10 stries, organes 3 points."""
    mb = MeshBuilder("steel_bruniton", uv_scale=3.8)

    # Enveloppe externe voûtée étanche (X = -0.455 arrière à +0.525 nez avant)
    mb.loft_rings(
        [
            beretta_arched_slide_section(-0.455, 0.146, 0.204, 0.068, 0.056),
            beretta_arched_slide_section(-0.440, 0.142, 0.205, 0.070, 0.058),
            beretta_arched_slide_section(0.495, 0.142, 0.205, 0.070, 0.058),
            beretta_arched_slide_section(0.515, 0.144, 0.204, 0.068, 0.055),
            beretta_arched_slide_section(0.525, 0.148, 0.203, 0.063, 0.050),
        ],
        closed_caps=True,
        mat="steel_bruniton",
    )
    obj = mb.to_object("b92_culasse", mats, col)

    # Usinages Booléens CNC MANIFOLD
    # 1) Grande échancrure supérieure courbée typique Beretta 92FS (expose tout le canon au centre !)
    open_top_cut = MeshBuilder("steel_bruniton")
    open_top_cut.profile_xy(
        [
            (-0.075, 0.285),
            (0.415, 0.285),
            (0.388, 0.198),
            (0.350, 0.188),
            (-0.032, 0.188),
            (-0.060, 0.202),
        ],
        thickness=0.180,
        bevel=0.0,
        mat="steel_bruniton",
    )
    cuts: list[MeshBuilder] = [
        open_top_cut,
        # 2) Cavité inférieure interne (passage canon, bloc verrou oscillant, tige-guide et rails)
        _cut_box(0.585, 0.095, 0.102, (0.205, 0.175, 0.0), mat="steel_bruniton"),
        _cut_box(0.440, 0.048, 0.098, (-0.230, 0.156, 0.0), mat="steel_bruniton"),
        # 3) Encoche interne latérale pour les ailettes du bloc de verrouillage
        _cut_box(0.125, 0.036, 0.126, (0.068, 0.168, 0.0), mat="steel_bruniton"),
        # 4) Alésage frontal circulaire large pour le canon apparent dépassant devant
        _cut_cyl(0.0415, 0.160, 36, "x", (0.465, 0.212, 0.0), mat="bore_dark"),
        # 5) Alésage inférieur frontal pour la tige-guide du ressort récupérateur
        _cut_cyl(0.0220, 0.140, 28, "x", (0.475, 0.160, 0.0), mat="bore_dark"),
        # 6) Tunnel axial du percuteur dans la culasse arrière
        _cut_cyl(0.014, 0.420, 18, "x", (-0.260, 0.212, 0.0), mat="bore_dark"),
        # 7) Alésage transversal pour le tambour rotatif de sûreté/decocker
        _cut_cyl(0.022, 0.160, 24, "z", (-0.362, 0.216, 0.0), mat="bore_dark"),
        # 8) Échancrure arrière inférieure pour le passage du chien externe
        _cut_box(0.065, 0.070, 0.036, (-0.448, 0.176, 0.0), mat="steel_bruniton"),
        # 9) Encoche d'arrêtoir de culasse côté gauche (-Z)
        _cut_box(0.038, 0.022, 0.026, (0.042, 0.145, -0.066), (0.0, 0.0, 0.15), mat="steel_bruniton"),
        # 10) Rainure de hausse arrière à queue d'aronde
        _cut_box(0.036, 0.012, 0.150, (-0.412, 0.259, 0.0), mat="steel_bruniton"),
    ]
    # 11) 10 stries d'armement fines creusées à l'arrière (flancs gauche & droite)
    for k in range(10):
        sx = -0.340 + k * 0.0165
        cuts.append(_cut_box(0.0068, 0.066, 0.012, (sx, 0.184, 0.070), mat="steel_bruniton"))
        cuts.append(_cut_box(0.0068, 0.066, 0.012, (sx, 0.184, -0.070), mat="steel_bruniton"))

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # Accessoires fixes de la glissière : organes de visée 3 points, extracteur + point rouge, point rouge de sûreté
    acc = MeshBuilder("steel_controls", uv_scale=6.0)
    # Hausse combat arrière crantée (X = -0.412) avec 2 points blancs
    acc.box(0.036, 0.012, 0.088, (-0.412, 0.258, 0.0), bevel=0.0018, mat="steel_controls")
    acc.box(0.030, 0.024, 0.028, (-0.412, 0.272, -0.029), bevel=0.002, mat="steel_controls")
    acc.box(0.030, 0.024, 0.028, (-0.412, 0.272, 0.029), bevel=0.002, mat="steel_controls")
    acc.cylinder(0.0046, 0.0046, 0.004, 14, "x", (-0.427, 0.274, -0.026), mat="sight_white")
    acc.cylinder(0.0046, 0.0046, 0.004, 14, "x", (-0.427, 0.274, 0.026), mat="sight_white")
    # Guidon lame fixe forgé sur le pont avant de la glissière (X = +0.478) + point blanc
    acc.profile_xy(
        [(0.448, 0.254), (0.500, 0.254), (0.494, 0.285), (0.464, 0.285)],
        thickness=0.018,
        bevel=0.0018,
        segments=1,
        mat="steel_bruniton",
    )
    acc.cylinder(0.0052, 0.0052, 0.004, 14, "x", (0.463, 0.276, 0.0), mat="sight_white")
    # Extracteur externe latéral droit (+Z) avec témoin de chambre rouge Beretta
    acc.box(0.095, 0.018, 0.012, (-0.088, 0.194, 0.067), bevel=0.0018, mat="steel_controls")
    acc.box(0.018, 0.006, 0.006, (-0.056, 0.204, 0.068), bevel=0.0008, mat="red_enamel")
    # Pastilles rouges "FEU" (red fire-ready dots) sur les deux flancs sous les leviers de sûreté
    for side in (-1.0, 1.0):
        acc.cylinder(0.0062, 0.0062, 0.004, 16, "z", (-0.312, 0.214, side * 0.0695), mat="red_enamel")

    acc_obj = acc.to_object("__slide_acc", mats, col)
    return _join_into(obj, [acc_obj])


def build_b92_surete(mats: dict[str, Any], col: Any) -> Any:
    """Sûreté / decocker ambidextre montée sur culasse : axe cylindrique + ailettes striées gauche & droite."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)
    # Tambour cylindrique traversant la glissière à X = -0.362, Y = +0.216
    mb.cylinder(0.0205, 0.0205, 0.148, 28, "z", (-0.362, 0.216, 0.0), mat="steel_controls")
    # Leviers ailettes Beretta ergonomiques inclinés sur LES DEUX côtés (-Z et +Z)
    for side in (-1.0, 1.0):
        z_arm = side * 0.078
        mb.profile_xy(
            [
                (-0.382, 0.205),
                (-0.344, 0.202),
                (-0.292, 0.218),
                (-0.286, 0.232),
                (-0.304, 0.238),
                (-0.362, 0.234),
                (-0.386, 0.222),
            ],
            thickness=0.016,
            z_center=z_arm,
            bevel=0.0025,
            segments=2,
            mat="steel_controls",
        )
        # Rebord supérieur strié pour le pouce
        mb.box(0.048, 0.012, 0.018, (-0.314, 0.234, side * 0.084), (0.0, 0.0, 0.18), bevel=0.0018, mat="steel_controls")
        for k in range(5):
            mb.box(
                0.004,
                0.008,
                0.014,
                (-0.330 + k * 0.0085, 0.239 + k * 0.0014, side * 0.086),
                bevel=0.0006,
                mat="steel_controls",
            )
    return mb.to_object("b92_surete", mats, col)


def build_b92_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur en deux parties (sécurité anti-choc Beretta) : tige avant à ressort + tambour arrière."""
    mb = MeshBuilder("steel_chrome", uv_scale=7.0)
    # 1) Tige avant de percussion + pointe fine + ressort de rappel
    mb.cylinder(0.0048, 0.0075, 0.055, 16, "x", (-0.072, 0.212, 0.0), mat="steel_chrome")
    mb.cylinder(0.0095, 0.0095, 0.205, 18, "x", (-0.200, 0.212, 0.0), mat="steel_chrome")
    mb.spring(0.0122, 0.0026, 0.115, turns=10.0, axis="x", pos=(-0.195, 0.212, 0.0), mat="steel_spring")
    # 2) Tambour / piston arrière désolidarisable logé derrière l'axe de sûreté
    mb.cylinder(0.0115, 0.0115, 0.068, 20, "x", (-0.415, 0.212, 0.0), mat="steel_controls")
    mb.box(0.022, 0.018, 0.014, (-0.375, 0.212, 0.0), bevel=0.0015, mat="steel_chrome")
    return mb.to_object("b92_percuteur", mats, col)


def build_b92_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon apparent de 125 mm dépassant de 12 mm devant la culasse + chambre + tige-guide et ressort récupérateur."""
    mb = MeshBuilder("barrel_blued", uv_scale=4.5)

    # 1) Tube principal du canon apparent (X = +0.115 à +0.585 — dépasse de 12 mm devant la glissière !)
    mb.hollow_tube(
        r_outer=0.0385,
        r_inner=0.0225,
        length=0.470,
        segments=44,
        axis="x",
        pos=(0.350, 0.212, 0.0),
        crown=0.006,
        mat_outer="barrel_blued",
        mat_inner="bore_chrome",
    )
    # 2) Bloc chambre cylindro-étagé arrière visible dans la culasse ouverte (X = -0.052 à +0.130)
    mb.hollow_tube(
        r_outer=0.0445,
        r_inner=0.0248,
        length=0.180,
        segments=40,
        axis="x",
        pos=(0.038, 0.212, 0.0),
        crown=0.0,
        mat_outer="barrel_blued",
        mat_inner="bore_chrome",
    )
    # Cône de transition fluide entre la chambre (r=0.0445) et le tube du canon (r=0.0385)
    mb.cylinder(0.0385, 0.0445, 0.026, 40, "x", (0.132, 0.212, 0.0), mat="barrel_blued")
    # Rampe d'alimentation acier chromé poli à l'arrière inférieur de la chambre
    mb.profile_xy(
        [(-0.072, 0.160), (-0.036, 0.184), (-0.036, 0.170), (-0.062, 0.150)],
        thickness=0.036,
        bevel=0.002,
        segments=1,
        mat="steel_chrome",
    )
    # Tenon inférieur du canon recevant le bloc de verrouillage et la tige-guide
    mb.box(0.155, 0.034, 0.046, (0.042, 0.172, 0.0), bevel=0.0025, mat="barrel_blued")

    # 3) Tige-guide et ressort récupérateur logés sous le canon (nez visible sous la bouche)
    mb.cylinder(0.0105, 0.0105, 0.435, 22, "x", (0.312, 0.160, 0.0), mat="steel_controls")
    mb.cylinder(0.0190, 0.0190, 0.016, 24, "x", (0.520, 0.160, 0.0), mat="steel_controls")
    mb.cylinder(0.0220, 0.0220, 0.014, 24, "x", (0.105, 0.160, 0.0), mat="steel_controls")
    mb.spring(0.0180, 0.0036, 0.370, turns=18.0, axis="x", pos=(0.312, 0.160, 0.0), mat="steel_spring")

    return mb.to_object("b92_canon", mats, col)


def build_b92_bloc_verrou(mats: dict[str, Any], col: Any) -> Any:
    """Bloc de verrouillage oscillant Beretta/Walther à deux ailettes latérales + poussoir acier."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    # Corps central berceau en U embrassant le dessous de la chambre
    mb.box(0.098, 0.032, 0.056, (0.068, 0.158, 0.0), bevel=0.0025, mat="steel_controls")
    # Deux ailettes latérales de verrouillage (locking lugs) venant s'engager dans la glissière
    for side in (-1.0, 1.0):
        mb.profile_xy(
            [(0.025, 0.152), (0.112, 0.152), (0.105, 0.184), (0.036, 0.184)],
            thickness=0.022,
            z_center=side * 0.044,
            bevel=0.0025,
            segments=2,
            mat="steel_chrome",
        )
    # Poussoir cylindrique axial de déverrouillage à l'arrière du bloc
    mb.cylinder(0.0085, 0.0085, 0.055, 16, "x", (0.005, 0.158, 0.0), mat="steel_chrome")
    return mb.to_object("b92_bloc_verrou", mats, col)


def build_b92_carcasse(mats: dict[str, Any], col: Any) -> Any:
    """Carcasse aluminium anodisé 7075 Beretta 92FS : dust cover lisse, pontet combat concave, plaquettes quadrillées à 4 vis."""
    # 1) Châssis supérieur & dust cover aluminium lisse (étanche -> MANIFOLD)
    mb_upper = MeshBuilder("alu_anodized", uv_scale=4.5)
    mb_upper.loft_rings(
        [
            frame_dust_section(-0.425, 0.100, 0.143, 0.060, 0.008),
            frame_dust_section(-0.180, 0.094, 0.144, 0.062, 0.008),
            frame_dust_section(0.200, 0.094, 0.144, 0.062, 0.008),
            frame_dust_section(0.495, 0.096, 0.143, 0.058, 0.009),
            frame_dust_section(0.516, 0.104, 0.141, 0.052, 0.009),
        ],
        closed_caps=True,
        mat="alu_anodized",
    )
    obj_upper = mb_upper.to_object("b92_carcasse", mats, col)
    apply_boolean_cut_list(
        obj_upper,
        [
            # Cavité interne supérieure (passage bloc verrou, ressort récupérateur, détente)
            _cut_box(0.640, 0.052, 0.078, (0.055, 0.132, 0.0), mat="alu_anodized"),
            # Fente de passage de la queue de détente
            _cut_box(0.105, 0.044, 0.036, (0.048, 0.092, 0.0), mat="alu_anodized"),
            # Rainure latérale droite usinée pour loger la tringle de détente externe
            _cut_box(0.360, 0.022, 0.012, (-0.115, 0.116, 0.060), mat="alu_anodized"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Poignée alliage 7075 à angle européen 17° (corps étanche -> puits de chargeur creux MANIFOLD)
    mb_grip = MeshBuilder("alu_anodized", uv_scale=4.5)
    grip_stations = [
        (0.102, 0.132, 0.059, 0.018, 0.005, 0.002),
        (0.048, 0.120, 0.056, 0.020, 0.002, -0.005),  # échancrure ergonomique sous le pontet et le tang
        (-0.020, 0.128, 0.060, 0.020, 0.010, 0.004),
        (-0.110, 0.134, 0.062, 0.020, 0.018, 0.006),  # galbe palmaire généreux typique 92FS
        (-0.215, 0.132, 0.061, 0.020, 0.015, 0.004),
        (-0.315, 0.130, 0.060, 0.019, 0.008, 0.002),
        (-0.365, 0.132, 0.061, 0.016, 0.005, 0.002),
    ]
    mb_grip.loft_rings(
        [
            rounded_rect_ring(grip_cx(y), y, 0.0, hx, hz, ch, bb, fb, n_corner=4)
            for (y, hx, hz, ch, bb, fb) in grip_stations
        ],
        closed_caps=True,
        mat="alu_anodized",
    )
    obj_grip = mb_grip.to_object("__b92_grip", mats, col)
    magwell_cut = MeshBuilder("alu_anodized")
    magwell_cut.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.115) + 0.008, 0.115, 0.0, 0.088, 0.046, 0.008, n_corner=2),
            rounded_rect_ring(grip_cx(-0.380) + 0.008, -0.380, 0.0, 0.090, 0.047, 0.008, n_corner=2),
        ],
        closed_caps=True,
    )
    apply_boolean_cut_list(obj_grip, [magwell_cut], mats, col, solver="MANIFOLD")

    # 3) Queue de castor fluide, pontet combat concave 92FS, plaquettes quadrillées losange + 4 vis + contrôles
    det = MeshBuilder("alu_anodized", uv_scale=5.0)

    # Queue de castor galbée typique Beretta (protège la main sous le chien externe)
    det.profile_xy(
        [
            (-0.492, 0.126),
            (-0.440, 0.138),
            (-0.310, 0.140),
            (-0.300, 0.068),
            (-0.370, 0.064),
            (-0.408, 0.094),
            (-0.452, 0.108),
            (-0.492, 0.116),
        ],
        thickness=0.106,
        bevel=0.010,
        segments=3,
        mat="alu_anodized",
    )

    # Pontet combat Beretta 92FS à face avant CONCAVE striée pour l'index d'appui
    det.profile_xy(
        [
            (0.212, 0.104),
            (0.236, 0.104),
            (0.214, 0.062),
            (0.212, 0.022),
            (0.224, -0.016),
            (0.194, -0.016),
            (0.188, 0.024),
            (0.192, 0.066),
        ],
        thickness=0.048,
        bevel=0.004,
        segments=2,
        mat="alu_anodized",
    )
    # Fines stries horizontales sur la face avant concave du pontet
    for s in range(5):
        det.box(0.004, 0.006, 0.040, (0.216, 0.066 - s * 0.014, 0.0), bevel=0.0008, mat="alu_anodized")
    # Branche inférieure fluide du pontet rejoignant la poignée
    det.profile_xy(
        [
            (-0.155, 0.014),
            (-0.115, -0.016),
            (0.218, -0.016),
            (0.208, 0.006),
            (-0.088, 0.006),
            (-0.125, 0.036),
        ],
        thickness=0.048,
        bevel=0.004,
        segments=2,
        mat="alu_anodized",
    )

    # Stries verticales classiques sur le dos et le devant de la poignée en aluminium
    for k in range(5):
        z_s = -0.024 + k * 0.012
        det.box(0.006, 0.255, 0.004, (grip_cx(-0.175) + 0.130, -0.175, z_s), (0.0, 0.0, math.radians(-17.0)), bevel=0.0008, mat="alu_anodized")
        det.box(0.006, 0.240, 0.004, (grip_cx(-0.175) - 0.140, -0.175, z_s), (0.0, 0.0, math.radians(-17.0)), bevel=0.0008, mat="alu_anodized")

    # Anneau de dragonne (lanyard loop) discret au talon arrière de la crosse
    heel_x = grip_cx(-0.365) - 0.105
    det.cylinder(0.015, 0.015, 0.016, 16, "z", (heel_x, -0.370, 0.0), mat="steel_controls")

    # PLAQUETTES DE CROSSE SCULPTÉES BERETTA (gauche & droite) : cadre lisse + champ quadrillé losange + médaillon + 4 vis fendues
    for side in (-1.0, 1.0):
        z_base = side * 0.063
        z_chk = side * 0.0685
        # Contour lisse biseauté de la plaquette (forme trapézoïdale enveloppante Beretta 92FS)
        det.profile_xy(
            [
                (grip_cx(0.045) - 0.095, 0.045),
                (grip_cx(0.025) + 0.082, 0.025),
                (grip_cx(-0.040) + 0.098, -0.040),
                (grip_cx(-0.335) + 0.095, -0.335),
                (grip_cx(-0.345) - 0.102, -0.345),
                (grip_cx(-0.140) - 0.118, -0.140),
                (grip_cx(-0.015) - 0.108, -0.015),
            ],
            thickness=0.014,
            z_center=z_base,
            bevel=0.004,
            segments=2,
            mat="grip_smooth",
        )
        # Champ central QUADRILLÉ LOSANGE (normal/roughness map packée)
        det.profile_xy(
            [
                (grip_cx(-0.015) - 0.080, -0.015),
                (grip_cx(-0.025) + 0.078, -0.025),
                (grip_cx(-0.305) + 0.078, -0.305),
                (grip_cx(-0.310) - 0.080, -0.310),
            ],
            thickness=0.006,
            z_center=z_chk,
            bevel=0.0018,
            segments=1,
            mat="grip_checkered",
            uv_scale=6.2,
        )
        # Médaillon circulaire lisse central (style logo 3 flèches Beretta)
        med_y = -0.155
        med_x = grip_cx(med_y) - 0.004
        det.cylinder(0.030, 0.030, 0.008, 28, "z", (med_x, med_y, side * 0.0695), mat="grip_smooth")
        det.cylinder(0.024, 0.024, 0.009, 28, "z", (med_x, med_y, side * 0.070), mat="alu_anodized")
        # 2 vis de plaquette acier bruni à tête fendue (haut et bas de chaque plaquette)
        for vy, dx in ((-0.018, 0.015), (-0.308, -0.006)):
            vx = grip_cx(vy) + dx
            det.cylinder(0.0135, 0.0135, 0.009, 20, "z", (vx, vy, side * 0.069), mat="steel_controls")
            det.box(0.022, 0.0032, 0.003, (vx, vy, side * 0.0738), (0.0, 0.0, 0.35), bevel=0.0005, mat="bore_dark")

    # Commandes métalliques emblématiques sur la carcasse
    # 1) Levier de démontage rotatif à gauche (-Z) + bouton poussoir circulaire à droite (+Z)
    det.cylinder(0.014, 0.014, 0.132, 20, "z", (0.180, 0.118, 0.0), mat="steel_controls")
    det.box(0.066, 0.015, 0.012, (0.152, 0.118, -0.067), bevel=0.002, mat="steel_controls")
    det.cylinder(0.016, 0.016, 0.012, 20, "z", (0.180, 0.118, 0.064), mat="steel_controls")
    # 2) Arrêtoir de culasse profilé et strié côté gauche (-Z)
    det.box(0.118, 0.016, 0.009, (0.002, 0.130, -0.066), bevel=0.002, mat="steel_controls")
    det.box(0.044, 0.018, 0.018, (-0.042, 0.130, -0.071), bevel=0.002, mat="steel_controls")
    # 3) Bouton circulaire quadrillé de déverrouillage du chargeur encastré dans le haut de poignée côté gauche (-Z)
    det.cylinder(0.017, 0.017, 0.114, 22, "z", (-0.178, 0.022, -0.005), mat="steel_controls")
    det.cylinder(0.019, 0.019, 0.012, 22, "z", (-0.178, 0.022, -0.064), mat="steel_controls")
    # 4) Goupilles de mécanisme (axe de chien, axe de détente)
    det.cylinder(0.009, 0.009, 0.126, 16, "z", (0.045, 0.108, 0.0), mat="steel_controls")
    det.cylinder(0.009, 0.009, 0.124, 16, "z", (-0.335, 0.104, 0.0), mat="steel_controls")

    det_obj = det.to_object("__b92_details", mats, col)
    return _join_into(obj_upper, [obj_grip, det_obj])


def build_b92_detente(mats: dict[str, Any], col: Any) -> Any:
    """Détente SA/DA courbée + TRINGLE DE DÉTENTE EXTERNE APPARENTE côté droit (+Z, signature Beretta 92FS)."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)

    # Queue de détente acier courbée ergonomique SA/DA
    mb.profile_xy(
        [
            (0.028, 0.108),
            (0.062, 0.108),
            (0.048, 0.066),
            (0.060, 0.024),
            (0.082, 0.004),
            (0.058, 0.000),
            (0.032, 0.034),
            (0.024, 0.074),
        ],
        thickness=0.024,
        bevel=0.003,
        segments=2,
        mat="steel_controls",
    )
    # Axe pivot reliant la queue de détente à la tringle latérale externe
    mb.cylinder(0.0085, 0.0085, 0.122, 16, "z", (0.045, 0.104, 0.008), mat="steel_controls")

    # TRINGLE DE DÉTENTE EXTERNE APPARENTE sur le flanc droit (+Z = +0.062) au-dessus de la plaquette !
    mb.profile_xy(
        [
            (-0.295, 0.112),
            (-0.210, 0.112),
            (-0.185, 0.126),
            (-0.075, 0.126),
            (-0.045, 0.114),
            (0.058, 0.114),
            (0.058, 0.098),
            (-0.052, 0.098),
            (-0.082, 0.110),
            (-0.180, 0.110),
            (-0.205, 0.098),
            (-0.295, 0.098),
        ],
        thickness=0.011,
        z_center=0.0625,
        bevel=0.0018,
        segments=2,
        mat="steel_controls",
    )
    # Bras interne de gâchette logé derrière la tringle externe et relié au chien
    mb.box(0.032, 0.024, 0.068, (-0.282, 0.106, 0.018), bevel=0.002, mat="steel_chrome")

    return mb.to_object("b92_detente", mats, col)


def build_b92_chien(mats: dict[str, Any], col: Any) -> Any:
    """Chien externe forgé Beretta 92FS à crête arrondie striée + tige de ressort principal."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)
    # Corps du chien externe profilé avec crête arrière recourbée (position armée/repos réaliste)
    mb.profile_xy(
        [
            (-0.428, 0.124),
            (-0.388, 0.146),
            (-0.398, 0.214),
            (-0.428, 0.228),
            (-0.464, 0.222),
            (-0.506, 0.206),
            (-0.514, 0.192),
            (-0.494, 0.182),
            (-0.468, 0.178),
            (-0.456, 0.142),
        ],
        thickness=0.026,
        bevel=0.003,
        segments=2,
        mat="steel_controls",
    )
    # Stries fines antidérapantes sur la crête du chien
    for k in range(5):
        mb.box(
            0.005,
            0.005,
            0.024,
            (-0.464 - k * 0.0095, 0.220 - k * 0.0042, 0.0),
            (0.0, 0.0, 0.35),
            bevel=0.0008,
            mat="steel_controls",
        )
    # Tige interne (hammer strut) articulée solidement à la base du chien et logée à l'intérieur du dos de poignée
    mb.box(0.014, 0.140, 0.011, (-0.372, 0.088, 0.0), (0.0, 0.0, math.radians(-26.0)), bevel=0.0015, mat="steel_chrome")
    return mb.to_object("b92_chien", mats, col)


def build_b92_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur acier PVD 15 coups incliné à 17° : corps creux, 3 trous témoins (5/10/15), lèvres et talon."""
    mb = MeshBuilder("mag_pvd", uv_scale=5.0)
    mb.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.075) + 0.008, 0.075, 0.0, 0.074, 0.035, 0.009, n_corner=3),
            rounded_rect_ring(grip_cx(0.025) + 0.008, 0.025, 0.0, 0.082, 0.042, 0.010, n_corner=3),
            rounded_rect_ring(grip_cx(-0.362) + 0.008, -0.362, 0.0, 0.083, 0.043, 0.010, n_corner=3),
        ],
        closed_caps=True,
        mat="mag_pvd",
    )
    obj = mb.to_object("b92_chargeur", mats, col)

    # Usinages Booléens MANIFOLD : cavité interne + 3 trous témoins Beretta (5, 10, 15 coups)
    mag_cav = MeshBuilder("bore_dark")
    mag_cav.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.092) + 0.008, 0.092, 0.0, 0.066, 0.030, 0.006, n_corner=2),
            rounded_rect_ring(grip_cx(-0.352) + 0.008, -0.352, 0.0, 0.072, 0.036, 0.006, n_corner=2),
        ],
        closed_caps=True,
    )
    mag_cuts: list[MeshBuilder] = [mag_cav]
    for hy in (-0.060, -0.170, -0.280):
        hx = grip_cx(hy) - 0.072
        mag_cuts.append(_cut_cyl(0.0085, 0.028, 16, "x", (hx, hy, 0.0), mat="bore_dark"))

    apply_boolean_cut_list(obj, mag_cuts, mats, col, solver="MANIFOLD")

    # Talon plat biseauté Beretta 92FS + lèvres d'alimentation acier
    acc = MeshBuilder("mag_pvd", uv_scale=6.0)
    base_cx = grip_cx(-0.376) + 0.012
    acc.box(0.194, 0.022, 0.098, (base_cx, -0.376, 0.0), (0.0, 0.0, 0.02), bevel=0.0035, segments=2, mat="grip_smooth")
    top_x = grip_cx(0.075) + 0.008
    for side in (-1.0, 1.0):
        acc.box(0.122, 0.024, 0.008, (top_x - 0.004, 0.080, side * 0.029), (side * -0.25, 0.0, 0.0), bevel=0.0015, mat="steel_chrome")
    acc_obj = acc.to_object("__b92_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_b92_ressort_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort élévateur plat en Z aligné à 17° + planchette élévatrice intégrée Beretta."""
    mb = MeshBuilder("steel_spring", uv_scale=7.0)
    pts: list[tuple[float, float, float]] = []
    n_zigs = 9
    y_bot, y_top = -0.346, 0.025
    for k in range(n_zigs + 1):
        t = k / n_zigs
        y = y_bot + (y_top - y_bot) * t
        cx = grip_cx(y) + 0.008
        dx = 0.046 if (k % 2 == 0) else -0.046
        dz = 0.022 if (k % 2 == 0) else -0.022
        pts.append((cx + dx, y, -dz))
        pts.append((cx + dx, y, dz))
    mb.sweep_wire(pts, wire_r=0.0044, sides=8, mat="steel_spring")
    # Planchette élévatrice polymère noire Beretta au sommet du ressort
    cx_top = grip_cx(0.048) + 0.008
    mb.box(0.122, 0.024, 0.058, (cx_top, 0.050, 0.0), (0.0, 0.0, 0.14), bevel=0.003, mat="grip_smooth")
    return mb.to_object("b92_ressort_chargeur", mats, col)


BUILDERS = {
    "b92_culasse": build_b92_culasse,
    "b92_surete": build_b92_surete,
    "b92_percuteur": build_b92_percuteur,
    "b92_canon": build_b92_canon,
    "b92_bloc_verrou": build_b92_bloc_verrou,
    "b92_carcasse": build_b92_carcasse,
    "b92_detente": build_b92_detente,
    "b92_chien": build_b92_chien,
    "b92_chargeur": build_b92_chargeur,
    "b92_ressort_chargeur": build_b92_ressort_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("BerettaStudioWorld")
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

    # 1) Vue 3/4 Droit (culasse ouverte, canon apparent, tringle de détente externe, plaquette losange)
    aim_and_render("beretta92fs_hd_right.png", (0.68, 0.22, 2.05), (0.04, -0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche (levier démontage, arrêtoir culasse, sûreté decocker + point rouge, chien externe)
    aim_and_render("beretta92fs_hd_left.png", (-0.75, 0.24, -1.98), (0.02, -0.04, 0.0), frame=1)
    # 3) Gros plan culasse ouverte + canon dépassant + pontet combat concave
    aim_and_render("beretta92fs_hd_muzzle.png", (1.28, 0.34, 0.88), (0.20, 0.10, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : culasse ouverte, canon + bloc verrou oscillant, sûreté + percuteur 2 pièces, chien, chargeur)
    aim_and_render("beretta92fs_hd_exploded.png", (1.05, 0.26, 4.25), (0.04, 0.00, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "beretta-92fs"), None)
    if not arme:
        raise RuntimeError("Arme 'beretta-92fs' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_beretta-92fs")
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

    root_empty = bpy.data.objects.new("weapon_beretta-92fs", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.05
    root_empty["weaponId"] = "beretta-92fs"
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
    print(f"[BERETTA 92FS HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[BERETTA 92FS HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
