#!/usr/bin/env python3
"""
Modélisation haute fidélité de l'AKM (AK-47 modernisé Izhmash 1959) dans Blender 5.3.1.
Produit :
  - blender/akm-47.blend (scène éditable avec textures PBR bois lamellé / bakélite / acier packées & NLA Explode)
  - public/models/akm47.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 10 noms `nomNoeud3D` et la hiérarchie récursive à 4 niveaux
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
BLEND_PATH = WEB_ROOT / "blender/akm-47.blend"
GLB_PATH = WEB_ROOT / "public/models/akm47.glb"


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit glTF (+X bouche, +Y haut, +Z droite) vers Blender (+X, -Z, +Y)."""
    return Vector((x, -z, y))


# ==================== TEXTURES PBR PACKÉES (BOIS LAMELLÉ, BAKÉLITE, ACIER) ====================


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
    """Génère les textures PBR packées : bois de bouleau lamellé russe, bakélite quadrillée et acier parkérisé."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(1959)

    # 1) Bois de bouleau lamellé-collé verni russe (veinage droit organique + strates subtiles vernis gomme-laque)
    w_sz = 256
    u = np.linspace(0.0, 1.0, w_sz, endpoint=False)
    v = np.linspace(0.0, 1.0, w_sz, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    # Ondulation très douce et naturelle (zéro effet zébré artificiel)
    warp = 0.010 * np.sin(2.0 * math.pi * uu * 1.0 + 0.6) + 0.005 * np.sin(2.0 * math.pi * uu * 3.0 + 1.4)
    plies = np.sin(2.0 * math.pi * (vv * 9.0 + warp * 5.0)) * 0.5 + 0.5
    fine_grain = np.sin(2.0 * math.pi * (vv * 36.0 + warp * 10.0)) * 0.5 + 0.5
    pores = rng.normal(0.0, 0.075, (w_sz, w_sz)).astype(np.float32)
    # Étire les pores finement le long de l'axe longitudinal du bois (u)
    for shift in (1, 2, 3, -1, -2):
        pores = pores + np.roll(pores, shift, axis=1) * 0.45
    pores = pores / 3.2
    wood_t = np.clip(0.52 * plies + 0.24 * fine_grain + pores + 0.14, 0.0, 1.0)

    # Palette vernis russe ambre-acajou chaleureux et réaliste
    wood_col = np.empty((w_sz, w_sz, 4), dtype=np.float32)
    wood_col[..., 0] = 0.11 + 0.20 * wood_t
    wood_col[..., 1] = 0.026 + 0.072 * (wood_t ** 1.15)
    wood_col[..., 2] = 0.006 + 0.018 * (wood_t ** 1.30)
    wood_col[..., 3] = 1.0
    textures["wood_albedo"] = _make_blender_image("Tex_AKM_Wood_Albedo", wood_col, "sRGB")
    textures["wood_normal"] = _make_blender_image("Tex_AKM_Wood_Normal", _height_to_normal_rgba(wood_t, 1.1), "Non-Color")

    wood_r = np.empty((w_sz, w_sz, 4), dtype=np.float32)
    wr = np.clip(0.34 + 0.14 * (1.0 - wood_t), 0.26, 0.52)
    wood_r[..., 0] = wr
    wood_r[..., 1] = wr
    wood_r[..., 2] = wr
    wood_r[..., 3] = 1.0
    textures["wood_rough"] = _make_blender_image("Tex_AKM_Wood_Rough", wood_r, "Non-Color")

    # 2) Bakélite soviétique quadrillée (poignée pistolet Izhmash rouge-brun)
    b_sz = 256
    cells = 18
    ub = np.linspace(0.0, cells, b_sz, endpoint=False)
    vb = np.linspace(0.0, cells, b_sz, endpoint=False)
    uub, vvb = np.meshgrid(ub, vb)
    d1 = np.abs(((uub + vvb) % 1.0) - 0.5) * 2.0
    d2 = np.abs(((uub - vvb) % 1.0) - 0.5) * 2.0
    diam = np.clip(1.0 - np.maximum(d1, d2) * 1.15, 0.0, 1.0)
    swirl = 0.5 + 0.5 * np.sin(2.0 * math.pi * (uub * 0.12 + 0.35 * np.sin(vvb * 0.25)))
    bak_col = np.empty((b_sz, b_sz, 4), dtype=np.float32)
    bak_col[..., 0] = 0.22 + 0.14 * swirl
    bak_col[..., 1] = 0.045 + 0.035 * swirl
    bak_col[..., 2] = 0.015 + 0.012 * swirl
    bak_col[..., 3] = 1.0
    textures["bak_albedo"] = _make_blender_image("Tex_AKM_Bakelite_Albedo", bak_col, "sRGB")
    textures["bak_normal"] = _make_blender_image("Tex_AKM_Bakelite_Normal", _height_to_normal_rgba(diam, 3.6), "Non-Color")

    # 3) Acier embouti parkérisé / peint au four noir russe (micro-grain mat légèrement usé)
    s_sz = 256
    st_noise = rng.normal(0.5, 0.12, (s_sz, s_sz)).astype(np.float32)
    st_smooth = (
        st_noise * 0.45
        + np.roll(st_noise, 1, axis=1) * 0.15
        + np.roll(st_noise, -1, axis=1) * 0.15
        + np.roll(st_noise, 1, axis=0) * 0.125
        + np.roll(st_noise, -1, axis=0) * 0.125
    )
    h_st = np.clip(st_smooth, 0.0, 1.0)
    textures["steel_normal"] = _make_blender_image("Tex_AKM_Steel_Normal", _height_to_normal_rgba(h_st, 0.85), "Non-Color")

    st_r = np.empty((s_sz, s_sz, 4), dtype=np.float32)
    sr = np.clip(0.42 + (h_st - 0.5) * 0.20, 0.30, 0.56)
    st_r[..., 0] = sr
    st_r[..., 1] = sr
    st_r[..., 2] = sr
    st_r[..., 3] = 1.0
    textures["steel_rough"] = _make_blender_image("Tex_AKM_Steel_Rough", st_r, "Non-Color")

    return textures


# ==================== MATÉRIAUX AKM ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        "steel_stamped": {
            "color": (0.018, 0.020, 0.024, 1.0),
            "metallic": 0.84,
            "roughness": 0.42,
            "coat": 0.08,
            "normal_tex": textures["steel_normal"],
            "normal_strength": 0.28,
            "rough_tex": textures["steel_rough"],
        },
        "steel_parkerized": {
            "color": (0.026, 0.029, 0.034, 1.0),
            "metallic": 0.78,
            "roughness": 0.50,
            "coat": 0.04,
            "normal_tex": textures["steel_normal"],
            "normal_strength": 0.32,
            "rough_tex": textures["steel_rough"],
        },
        "steel_barrel": {
            "color": (0.015, 0.017, 0.022, 1.0),
            "metallic": 0.88,
            "roughness": 0.34,
            "coat": 0.10,
            "normal_tex": textures["steel_normal"],
            "normal_strength": 0.18,
        },
        "steel_chrome": {
            "color": (0.66, 0.69, 0.74, 1.0),
            "metallic": 0.96,
            "roughness": 0.20,
            "coat": 0.12,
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
            "roughness": 0.70,
            "coat": 0.0,
        },
        "wood_birch": {
            "color": (0.35, 0.12, 0.03, 1.0),
            "metallic": 0.0,
            "roughness": 0.36,
            "coat": 0.32,
            "albedo_tex": textures["wood_albedo"],
            "normal_tex": textures["wood_normal"],
            "normal_strength": 0.45,
            "rough_tex": textures["wood_rough"],
        },
        "bakelite_smooth": {
            "color": (0.24, 0.055, 0.018, 1.0),
            "metallic": 0.0,
            "roughness": 0.40,
            "coat": 0.24,
            "albedo_tex": textures["bak_albedo"],
        },
        "bakelite_checkered": {
            "color": (0.22, 0.050, 0.016, 1.0),
            "metallic": 0.0,
            "roughness": 0.56,
            "coat": 0.12,
            "albedo_tex": textures["bak_albedo"],
            "normal_tex": textures["bak_normal"],
            "normal_strength": 0.90,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_AKM_{key}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = spec["color"]
        bsdf.inputs["Metallic"].default_value = spec["metallic"]
        bsdf.inputs["Roughness"].default_value = spec["roughness"]
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = spec.get("coat", 0.0)

        has_tex = any(k in spec for k in ("albedo_tex", "normal_tex", "rough_tex"))
        if has_tex:
            uv_node = nt.nodes.new("ShaderNodeTexCoord")
            uv_node.location = (-780, -80)
            map_node = nt.nodes.new("ShaderNodeMapping")
            map_node.location = (-580, -80)
            nt.links.new(uv_node.outputs["UV"], map_node.inputs["Vector"])

            if "albedo_tex" in spec:
                tex_a = nt.nodes.new("ShaderNodeTexImage")
                tex_a.image = spec["albedo_tex"]
                tex_a.location = (-360, 220)
                nt.links.new(map_node.outputs["Vector"], tex_a.inputs["Vector"])
                nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Base Color"])

            if "rough_tex" in spec:
                tex_r = nt.nodes.new("ShaderNodeTexImage")
                tex_r.image = spec["rough_tex"]
                tex_r.location = (-360, -20)
                nt.links.new(map_node.outputs["Vector"], tex_r.inputs["Vector"])
                nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

            if "normal_tex" in spec:
                tex_n = nt.nodes.new("ShaderNodeTexImage")
                tex_n.image = spec["normal_tex"]
                tex_n.location = (-360, -280)
                nmap = nt.nodes.new("ShaderNodeNormalMap")
                nmap.inputs["Strength"].default_value = spec.get("normal_strength", 0.5)
                nmap.location = (-120, -280)
                nt.links.new(map_node.outputs["Vector"], tex_n.inputs["Vector"])
                nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
                nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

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
        wire_r: float = 0.0040,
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
    uv_scale: float = 2.6,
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
    mat: str = "steel_stamped",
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


def arched_dust_cover_section(x: float, y_bot: float, y_shoulder: float, hz: float, arch_h: float, n_arc: int = 12) -> list[tuple[float, float, float]]:
    """Section voûtée semi-cylindrique du capot supérieur nervuré AKM."""
    pts: list[tuple[float, float, float]] = [
        (x, y_bot, -hz),
        (x, y_shoulder, -hz),
    ]
    for k in range(n_arc + 1):
        th = math.pi * (1.0 - k / n_arc)
        z = hz * math.cos(th)
        y = y_shoulder + arch_h * math.sin(th)
        pts.append((x, y, z))
    pts.extend([
        (x, y_shoulder, hz),
        (x, y_bot, hz),
    ])
    return pts


def mag_curve_pose(t: float) -> tuple[float, float, float]:
    """Courbe banane authentique du chargeur 30 coups 7.62x39mm (t=0 sommet -> t=1 talon)."""
    # Arc de cercle de rayon R = 0.72, balayant de -5° (haut vertical) à +38° (bas incliné avant)
    ang = math.radians(-4.0 + 44.0 * t)
    r = 0.72
    cx0, cy0 = 0.77, 0.055
    x = cx0 - r * math.cos(ang)
    y = cy0 - r * math.sin(ang)
    return x, y, ang


def mag_ring_at(t: float, half_len: float, half_w: float, chamfer: float = 0.006, rib_bump: float = 0.0) -> list[tuple[float, float, float]]:
    """Anneau de section du chargeur banane AKM perpendiculaire à l'arc."""
    cx, cy, ang = mag_curve_pose(t)
    # Vecteur radial (vers l'avant/arrière du chargeur) = (cos(ang), sin(ang))
    nx, ny = math.cos(ang), math.sin(ang)
    hw = half_w + rib_bump
    c = min(chamfer, half_len * 0.4, hw * 0.4)
    local_pts = [
        (half_len - c, hw),
        (half_len, hw - c),
        (half_len, -hw + c),
        (half_len - c, -hw),
        (-half_len + c, -hw),
        (-half_len, -hw + c),
        (-half_len, hw - c),
        (-half_len + c, hw),
    ]
    return [(cx + lx * nx, cy + lx * ny, lz) for lx, lz in local_pts]


# ==================== SCULPTURE DES 10 COMPOSANTS AKM (AK-47) ====================


def build_akm_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier embouti 1mm riveté + capot supérieur nervuré AKM + sélecteur droit + rail latéral + poignée bakélite."""
    # 1) Caisson embouti inférieur (corps étanche -> cavité interne + puits chargeur + alvéoles MANIFOLD)
    mb_rec = MeshBuilder("steel_stamped", uv_scale=3.0)
    mb_rec.loft_rings(
        [
            rounded_rect_yz(-0.455, -0.022, 0.106, 0.043, 0.006),
            rounded_rect_yz(0.180, -0.022, 0.106, 0.043, 0.006),
        ],
        closed_caps=True,
        mat="steel_stamped",
    )
    obj_rec = mb_rec.to_object("akm_boitier", mats, col)

    rec_cuts: list[MeshBuilder] = [
        # Cavité interne supérieure recevant la culasse et le ressort récupérateur
        _cut_box(0.585, 0.098, 0.068, (-0.145, 0.072, 0.0), mat="steel_stamped"),
        # Puits de chargeur traversant le fond du boîtier
        _cut_box(0.142, 0.055, 0.060, (0.045, -0.015, 0.0), mat="steel_stamped"),
        # Fente passage détente
        _cut_box(0.060, 0.040, 0.024, (-0.165, -0.015, 0.0), mat="steel_stamped"),
        # Alvéoles ovales embouties de stabilisation de chargeur (SIGNATURE AKM des deux côtés !)
        _cut_box(0.072, 0.022, 0.010, (0.045, 0.014, 0.043), mat="steel_stamped"),
        _cut_box(0.072, 0.022, 0.010, (0.045, 0.014, -0.043), mat="steel_stamped"),
    ]
    apply_boolean_cut_list(obj_rec, rec_cuts, mats, col, solver="MANIFOLD")

    # 2) Capot supérieur embouti NERVURÉ AKM (corps étanche -> cavité interne + fenêtre d'éjection droite MANIFOLD)
    mb_cov = MeshBuilder("steel_stamped", uv_scale=3.0)
    # 5 nervures transversales embouties typiques du capot AKM !
    rib_xs = [-0.365, -0.295, -0.225, -0.155, -0.085]
    cov_rings = [arched_dust_cover_section(-0.455, 0.102, 0.124, 0.040, 0.040)]
    cov_rings.append(arched_dust_cover_section(-0.435, 0.102, 0.128, 0.044, 0.044))
    for rx in rib_xs:
        cov_rings.append(arched_dust_cover_section(rx - 0.016, 0.102, 0.128, 0.044, 0.044))
        cov_rings.append(arched_dust_cover_section(rx - 0.006, 0.102, 0.130, 0.0465, 0.0475))
        cov_rings.append(arched_dust_cover_section(rx + 0.006, 0.102, 0.130, 0.0465, 0.0475))
        cov_rings.append(arched_dust_cover_section(rx + 0.016, 0.102, 0.128, 0.044, 0.044))
    cov_rings.append(arched_dust_cover_section(0.172, 0.102, 0.128, 0.044, 0.044))
    cov_rings.append(arched_dust_cover_section(0.184, 0.102, 0.124, 0.041, 0.039))
    mb_cov.loft_rings(cov_rings, closed_caps=True, mat="steel_stamped")
    obj_cov = mb_cov.to_object("__akm_cover", mats, col)

    apply_boolean_cut_list(
        obj_cov,
        [
            # Creux interne du capot (laisse tôle emboutie de ~2,5 mm)
            _cut_box(0.618, 0.068, 0.072, (-0.138, 0.124, 0.0), mat="steel_stamped"),
            # VRAIE fenêtre d'éjection & rail de levier d'armement côté droit (+Z)
            _cut_box(0.285, 0.056, 0.052, (0.012, 0.118, 0.038), mat="steel_stamped"),
            # Encoche arrière pour le bouton poussoir du ressort récupérateur
            _cut_box(0.030, 0.024, 0.024, (-0.455, 0.128, 0.0), mat="steel_stamped"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 3) Accessoires authentiques du boîtier : rivets bombés, sélecteur droit emblématique, pontet + levier chargeur,
    #    rail optique latéral gauche AKMN, bloc hausse tangentielle + poignée pistolet BAKÉLITE quadrillée !
    det = MeshBuilder("steel_parkerized", uv_scale=4.5)

    # Rivets bombés de trunnions avant & arrière (6 avant + 4 arrière + axes détente/marteau)
    for side in (-1.0, 1.0):
        z_r = side * 0.0445
        for rx, ry in ((0.145, 0.082), (0.145, 0.015), (0.095, 0.074), (-0.422, 0.080), (-0.422, 0.016)):
            det.cylinder(0.0085, 0.0095, 0.006, 14, "z", (rx, ry, z_r), mat="steel_parkerized")
    # Axes transversaux marteau & détente
    det.cylinder(0.008, 0.008, 0.092, 14, "z", (-0.145, 0.038, 0.0), mat="steel_parkerized")
    det.cylinder(0.008, 0.008, 0.092, 14, "z", (-0.235, 0.038, 0.0), mat="steel_parkerized")

    # GRAND SÉLECTEUR DE TIR / CACHE-POUSSIÈRE CÔTÉ DROIT (+Z) — signature AKM !
    det.cylinder(0.016, 0.016, 0.010, 18, "z", (-0.345, 0.068, 0.046), mat="steel_parkerized")
    det.profile_xy(
        [
            (-0.358, 0.056),
            (-0.330, 0.056),
            (0.005, 0.038),
            (0.030, 0.054),
            (0.018, 0.072),
            (-0.015, 0.062),
            (-0.342, 0.080),
            (-0.362, 0.074),
        ],
        thickness=0.006,
        z_center=0.049,
        bevel=0.0012,
        mat="steel_parkerized",
    )
    # Languette d'indexation repliée à l'avant du sélecteur
    det.box(0.028, 0.022, 0.018, (0.022, 0.054, 0.056), (0.0, 0.0, 0.10), bevel=0.0018, mat="steel_parkerized")

    # Rail optique latéral soviétique à queue d'aronde riveté côté gauche (-Z)
    det.profile_xy(
        [(-0.380, 0.018), (-0.125, 0.018), (-0.115, 0.064), (-0.370, 0.064)],
        thickness=0.011,
        z_center=-0.048,
        bevel=0.0018,
        mat="steel_parkerized",
    )
    det.box(0.240, 0.016, 0.016, (-0.248, 0.042, -0.052), bevel=0.002, mat="steel_stamped")

    # Bloc de hausse avant (Rear Sight Block) + planchette de hausse tangentielle graduée AKM (X = +0.175 à +0.315)
    det.profile_xy(
        [
            (0.175, 0.052),
            (0.318, 0.052),
            (0.318, 0.162),
            (0.265, 0.184),
            (0.175, 0.174),
        ],
        thickness=0.068,
        bevel=0.003,
        mat="steel_parkerized",
    )
    # Planchette de hausse tangentielle inclinée + curseur réglable
    det.box(0.122, 0.014, 0.032, (0.242, 0.184, 0.0), (0.0, 0.0, -0.06), bevel=0.0015, mat="steel_stamped")
    det.box(0.026, 0.020, 0.044, (0.215, 0.188, 0.0), bevel=0.0018, mat="steel_parkerized")

    # Pontet embouti AKM + levier de verrouillage chargeur (rock-and-lock paddle) + queue de détente courbée
    det.profile_xy(
        [
            (-0.270, -0.018),
            (-0.260, -0.088),
            (-0.078, -0.090),
            (-0.062, -0.018),
            (-0.076, -0.018),
            (-0.090, -0.076),
            (-0.246, -0.074),
            (-0.256, -0.018),
        ],
        thickness=0.034,
        bevel=0.002,
        mat="steel_stamped",
    )
    # Levier palette de déverrouillage chargeur juste devant le pontet
    det.profile_xy(
        [(-0.066, -0.015), (-0.046, -0.015), (-0.036, -0.092), (-0.056, -0.094)],
        thickness=0.028,
        bevel=0.002,
        mat="steel_parkerized",
    )
    # Queue de détente acier courbée AKM
    det.profile_xy(
        [(-0.176, -0.014), (-0.154, -0.014), (-0.168, -0.048), (-0.148, -0.076), (-0.166, -0.078), (-0.184, -0.046)],
        thickness=0.016,
        bevel=0.002,
        mat="steel_parkerized",
    )

    # POIGNÉE PISTOLET BAKÉLITE SOVIÉTIQUE ROUGE-BRUN (angle 24°, panneaux quadrillés + virole métal)
    def grip_pt(y: float) -> float:
        return -0.335 - (-0.020 - y) * math.tan(math.radians(24.0))

    grip_rings = []
    for y, hx, hz in (
        (-0.018, 0.050, 0.028),
        (-0.065, 0.046, 0.026),
        (-0.135, 0.050, 0.030),
        (-0.215, 0.048, 0.029),
        (-0.268, 0.052, 0.031),
    ):
        cx = grip_pt(y)
        c = 0.009
        grip_rings.append([
            (cx + hx - c, y, hz),
            (cx + hx, y, hz - c),
            (cx + hx, y, -hz + c),
            (cx + hx - c, y, -hz),
            (cx - hx + c, y, -hz),
            (cx - hx, y, -hz + c),
            (cx - hx, y, hz - c),
            (cx - hx + c, y, hz),
        ])
    det.loft_rings(grip_rings, closed_caps=True, mat="bakelite_smooth", uv_scale=4.0)
    # Virole supérieure acier + panneaux latéraux bakélite quadrillée
    det.box(0.106, 0.016, 0.062, (-0.335, -0.024, 0.0), bevel=0.002, mat="steel_stamped")
    for side in (-1.0, 1.0):
        det.profile_xy(
            [
                (grip_pt(-0.065) - 0.032, -0.065),
                (grip_pt(-0.065) + 0.030, -0.065),
                (grip_pt(-0.240) + 0.032, -0.240),
                (grip_pt(-0.240) - 0.032, -0.240),
            ],
            thickness=0.006,
            z_center=side * 0.0295,
            bevel=0.0015,
            mat="bakelite_checkered",
            uv_scale=5.8,
        )

    obj_det = det.to_object("__akm_boitier_det", mats, col)
    return _join_into(obj_rec, [obj_cov, obj_det])


def build_akm_piston_mobile(mats: dict[str, Any], col: Any) -> Any:
    """Ensemble mobile chromé AKM : transporteur usiné, levier d'armement recourbé droit et longue tige-piston à 3 segments."""
    mb = MeshBuilder("steel_chrome", uv_scale=4.5)
    # Corps principal du transporteur de culasse (visible dans la fenêtre d'éjection côté droit +Z !)
    mb.box(0.320, 0.056, 0.058, (-0.025, 0.114, 0.002), bevel=0.004, segments=2, mat="steel_chrome")
    # Renflement supérieur tubulaire reliant le transporteur au piston à gaz
    mb.cylinder(0.021, 0.023, 0.240, 24, "x", (0.045, 0.144, 0.0), mat="steel_chrome")
    # LEVIER D'ARMEMENT RECOURBÉ VERS LE HAUT côté droit (+Z) — crochet ergonomique fidèle AKM
    mb.loft_rings(
        [
            [(0.072, 0.104, 0.028), (0.118, 0.104, 0.028), (0.118, 0.124, 0.028), (0.072, 0.124, 0.028)],
            [(0.080, 0.106, 0.068), (0.116, 0.106, 0.068), (0.116, 0.125, 0.068), (0.080, 0.125, 0.068)],
            [(0.086, 0.114, 0.094), (0.114, 0.114, 0.094), (0.114, 0.136, 0.094), (0.086, 0.136, 0.094)],
            [(0.090, 0.128, 0.108), (0.112, 0.128, 0.108), (0.112, 0.148, 0.108), (0.090, 0.148, 0.108)],
        ],
        closed_caps=True,
        mat="steel_chrome",
    )
    # LONGUE TIGE DE PISTON À GAZ chromée (s'étend jusqu'au bloc d'emprunt à X = +0.755 !)
    mb.cylinder(0.0095, 0.011, 0.560, 20, "x", (0.435, 0.146, 0.0), mat="steel_chrome")
    # Tête de piston chromée à 3 gorges d'étanchéité de gaz
    mb.cylinder(0.0165, 0.0165, 0.078, 24, "x", (0.720, 0.146, 0.0), mat="steel_chrome")
    for gx in (0.700, 0.720, 0.740):
        mb.cylinder(0.0176, 0.0176, 0.007, 24, "x", (gx, 0.146, 0.0), mat="steel_parkerized")
    return mb.to_object("akm_piston_mobile", mats, col)


def build_akm_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Tête de culasse rotative forgée à 2 gros tenons opposés, came hélicoïdale et extracteur large."""
    mb = MeshBuilder("steel_parkerized", uv_scale=5.5)
    # Corps cylindrique de culasse (X = +0.020 à +0.165, axe canon Y = +0.082)
    mb.cylinder(0.020, 0.020, 0.142, 24, "x", (0.092, 0.082, 0.0), mat="steel_parkerized")
    # 2 gros tenons rotatifs opposés (gauche & droite)
    mb.box(0.032, 0.024, 0.062, (0.138, 0.082, 0.0), bevel=0.0025, mat="steel_chrome")
    # Tenon de came supérieur s'engageant dans la rainure du transporteur
    mb.box(0.022, 0.024, 0.016, (0.078, 0.104, 0.006), bevel=0.002, mat="steel_chrome")
    # Extracteur large monté sur le flanc droit de la tête de culasse
    mb.box(0.056, 0.012, 0.014, (0.135, 0.084, 0.022), bevel=0.0015, mat="steel_stamped")
    return mb.to_object("akm_culasse", mats, col)


def build_akm_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur libre plat triangulaire AKM maintenu par goupille transversale."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    mb.cylinder(0.0038, 0.0052, 0.045, 12, "x", (0.140, 0.082, 0.0), mat="steel_chrome")
    mb.box(0.105, 0.009, 0.007, (0.072, 0.082, 0.0), bevel=0.0012, mat="steel_chrome")
    return mb.to_object("akm_percuteur", mats, col)


def build_akm_ressort_recup(mats: dict[str, Any], col: Any) -> Any:
    """Ensemble ressort récupérateur télescopique + verrou arrière de capot supérieur."""
    mb = MeshBuilder("steel_spring", uv_scale=6.0)
    # Bouton poussoir rectangulaire arrière dépassant du capot (X = -0.458)
    mb.box(0.026, 0.022, 0.020, (-0.452, 0.128, 0.0), bevel=0.002, mat="steel_parkerized")
    # Tige guide télescopique double en fil d'acier
    mb.cylinder(0.0055, 0.0055, 0.365, 14, "x", (-0.265, 0.128, 0.0), mat="steel_parkerized")
    # Long ressort hélicoïdal récupérateur
    mb.spring(0.0125, 0.0028, 0.345, turns=22.0, axis="x", pos=(-0.260, 0.128, 0.0), mat="steel_spring")
    return mb.to_object("akm_ressort_recup", mats, col)


def build_akm_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon 415 mm chromé + bloc d'emprunt de gaz à 45° + tube à gaz + guidon à tunnel ajouré + baguette de nettoyage."""
    mb = MeshBuilder("steel_barrel", uv_scale=3.5)

    # 1) Canon principal 415 mm étagé avec âme creuse 7.62mm (X = +0.165 à +1.078)
    mb.hollow_tube(0.0235, 0.0115, 0.200, 28, "x", (0.265, 0.082, 0.0), mat_outer="steel_barrel", mat_inner="bore_dark")
    mb.hollow_tube(0.0195, 0.0115, 0.420, 28, "x", (0.575, 0.082, 0.0), mat_outer="steel_barrel", mat_inner="bore_dark")
    mb.hollow_tube(0.0175, 0.0115, 0.295, 28, "x", (0.930, 0.082, 0.0), mat_outer="steel_barrel", mat_inner="bore_dark")

    # 2) Tube à gaz supérieur reliant le bloc de hausse au bloc d'emprunt (X = +0.305 à +0.745, Y = +0.146)
    mb.hollow_tube(0.0195, 0.0155, 0.440, 24, "x", (0.525, 0.146, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")

    # 3) BLOC D'EMPRUNT DE GAZ INCLINÉ À 45° (signature AKM ! X = +0.715 à +0.798) + tenon baïonnette
    mb.profile_xy(
        [
            (0.718, 0.056),
            (0.795, 0.056),
            (0.795, 0.106),
            (0.758, 0.168),
            (0.722, 0.168),
            (0.718, 0.118),
        ],
        thickness=0.044,
        bevel=0.003,
        mat="steel_parkerized",
    )
    # Tenon inférieur de baïonnette & anneau de passage baguette
    mb.box(0.042, 0.022, 0.022, (0.768, 0.048, 0.0), bevel=0.002, mat="steel_parkerized")

    # 4) Embouts métalliques avant/arrière de maintien du garde-main + anneau de bretelle avant gauche
    mb.box(0.024, 0.068, 0.056, (0.696, 0.072, 0.0), bevel=0.0025, mat="steel_parkerized")
    mb.cylinder(0.014, 0.014, 0.006, 16, "x", (0.696, 0.066, -0.036), mat="steel_parkerized")

    # 5) BAGUETTE DE NETTOYAGE EN ACIER SOUS LE CANON (signature iconique de l'AKM !)
    mb.cylinder(0.0052, 0.0052, 0.720, 14, "x", (0.675, 0.054, 0.0), mat="steel_barrel")
    mb.cylinder(0.0078, 0.0062, 0.026, 14, "x", (1.036, 0.054, 0.0), mat="steel_parkerized")

    obj_bar = mb.to_object("akm_canon", mats, col)

    # 6) GUIDON AVANT AKM À TOUR TRIANGULAIRE ET TUNNEL PROTECTEUR OUVERT (X = +0.985 à +1.062)
    fsb = MeshBuilder("steel_parkerized", uv_scale=5.0)
    fsb.profile_xy(
        [
            (0.985, 0.044),
            (1.060, 0.044),
            (1.055, 0.115),
            (1.044, 0.214),
            (1.010, 0.214),
            (0.992, 0.115),
        ],
        thickness=0.036,
        bevel=0.0028,
        mat="steel_parkerized",
    )
    obj_fsb = fsb.to_object("__akm_fsb", mats, col)

    # Usinage MANIFOLD du tunnel circulaire ouvert du guidon AKM !
    apply_boolean_cut_list(
        obj_fsb,
        [
            _cut_cyl(0.0155, 0.080, 22, "x", (1.028, 0.194, 0.0), mat="bore_dark"),
            _cut_box(0.070, 0.024, 0.014, (1.028, 0.212, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Cylindre de réglage en dérive + aiguille de guidon au centre du tunnel
    post = MeshBuilder("steel_parkerized", uv_scale=6.0)
    post.cylinder(0.0095, 0.0095, 0.044, 16, "z", (1.028, 0.172, 0.0), mat="steel_stamped")
    post.cylinder(0.0028, 0.0032, 0.024, 10, "y", (1.028, 0.188, 0.0), mat="steel_stamped")
    obj_post = post.to_object("__akm_post", mats, col)

    return _join_into(obj_bar, [obj_fsb, obj_post])


def build_akm_compensateur(mats: dict[str, Any], col: Any) -> Any:
    """Compensateur biseauté AKM authentique : coupe diagonale à 45° en cuillère (MANIFOLD) + âme creuse."""
    mb = MeshBuilder("steel_parkerized", uv_scale=5.0)
    # Corps cylindrique fileté prolongeant la bouche (X = +1.076 à +1.158)
    mb.hollow_tube(0.0205, 0.0135, 0.082, 32, "x", (1.117, 0.082, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")
    # Collier arrière cranté de verrouillage sur le pion du guidon
    mb.hollow_tube(0.0225, 0.0135, 0.018, 28, "x", (1.084, 0.082, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")
    obj = mb.to_object("akm_compensateur", mats, col)

    # COUPE BISEAUTÉE DIAGONALE À 45° (orientée légèrement vers le haut-droit comme sur un vrai AKM !)
    apply_boolean_cut_list(
        obj,
        [
            _cut_box(
                0.095,
                0.065,
                0.075,
                (1.158, 0.106, 0.006),
                (math.radians(14.0), 0.0, math.radians(-42.0)),
                mat="steel_parkerized",
            ),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )
    return obj


def build_akm_garnitures(mats: dict[str, Any], col: Any) -> Any:
    """Crosse fixe droite AKM + garde-main inférieur à renflements palmaires + garde-main supérieur en bouleau lamellé verni."""
    mb = MeshBuilder("wood_birch", uv_scale=2.4)

    # 1) CROSSE FIXE EN BOULEAU LAMELLÉ AKM (ligne haute droite caractéristique AKM, ventre élancé, plaque de couche acier)
    stock_stations = [
        # (x, y_bot, y_top, hz, ch)
        (-0.448, -0.016, 0.096, 0.036, 0.008),
        (-0.520, -0.026, 0.086, 0.034, 0.010),
        (-0.660, -0.068, 0.068, 0.036, 0.012),
        (-0.840, -0.132, 0.044, 0.039, 0.013),
        (-1.018, -0.200, 0.020, 0.041, 0.012),
    ]
    mb.loft_rings(
        [rounded_rect_yz(x, yb, yt, hz, ch) for (x, yb, yt, hz, ch) in stock_stations],
        closed_caps=True,
        mat="wood_birch",
        uv_scale=2.2,
    )
    # Plaque de couche en acier embouti nervuré + trappe circulaire de kit de nettoyage + anneau de bretelle inférieur
    mb.loft_rings(
        [
            rounded_rect_yz(-1.016, -0.201, 0.021, 0.0415, 0.012),
            rounded_rect_yz(-1.032, -0.203, 0.022, 0.0405, 0.011),
        ],
        closed_caps=True,
        mat="steel_stamped",
    )
    mb.cylinder(0.016, 0.016, 0.006, 18, "x", (-1.033, -0.088, 0.0), mat="steel_parkerized")
    # Grenadière arrière (sling swivel) sous la crosse
    mb.box(0.038, 0.014, 0.014, (-0.915, -0.172, 0.0), (0.0, 0.0, 0.25), bevel=0.002, mat="steel_parkerized")
    mb.cylinder(0.015, 0.015, 0.007, 16, "z", (-0.918, -0.188, 0.0), mat="steel_parkerized")

    # 2) GARDE-MAIN INFÉRIEUR AKM EN BOIS LAMELLÉ AVEC RENFLEMENTS PALMAIRES (PALM SWELLS — signature AKM !)
    lower_hg_stations = [
        # (x, y_bot, y_top, hz, ch)
        (0.312, 0.036, 0.098, 0.036, 0.009),
        (0.375, 0.028, 0.100, 0.044, 0.013),
        (0.475, 0.024, 0.102, 0.052, 0.016),  # renflement palmaire prononcé AKM !
        (0.585, 0.028, 0.100, 0.045, 0.014),
        (0.686, 0.042, 0.096, 0.033, 0.009),
    ]
    mb.loft_rings(
        [rounded_rect_yz(x, yb, yt, hz, ch) for (x, yb, yt, hz, ch) in lower_hg_stations],
        closed_caps=True,
        mat="wood_birch",
        uv_scale=2.8,
    )

    # 3) GARDE-MAIN SUPÉRIEUR VOÛTÉ EN BOIS LAMELLÉ enveloppant le tube à gaz (X = +0.332 à +0.676)
    upper_hg_stations = [
        (0.332, 0.122, 0.146, 0.029, 0.027),
        (0.390, 0.120, 0.146, 0.033, 0.031),
        (0.505, 0.120, 0.146, 0.034, 0.032),
        (0.620, 0.120, 0.146, 0.032, 0.030),
        (0.676, 0.122, 0.146, 0.028, 0.026),
    ]
    mb.loft_rings(
        [arched_dust_cover_section(x, yb, ys, hz, ah, n_arc=12) for (x, yb, ys, hz, ah) in upper_hg_stations],
        closed_caps=True,
        mat="wood_birch",
        uv_scale=2.8,
    )

    return mb.to_object("akm_garnitures", mats, col)


def build_akm_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur banane 30 coups 7.62x39mm en acier embouti nervuré (courbe authentique + creux MANIFOLD + 5 nervures)."""
    mb = MeshBuilder("steel_parkerized", uv_scale=3.8)

    # Corps courbe 30 coups (16 tranches le long de l'arc banane pour intégrer les nervures horizontales embouties !)
    n_seg = 16
    rings = []
    rib_ts = (0.28, 0.44, 0.60, 0.76, 0.90)
    for k in range(n_seg + 1):
        t = k / n_seg
        bump = 0.0042 if any(abs(t - rt) < 0.032 for rt in rib_ts) else 0.0
        half_len = 0.068 + 0.006 * t
        half_w = 0.0265 + 0.002 * t
        rings.append(mag_ring_at(t, half_len, half_w, chamfer=0.006, rib_bump=bump))
    mb.loft_rings(rings, closed_caps=True, mat="steel_parkerized")
    obj = mb.to_object("akm_chargeur", mats, col)

    # Évidement interne courbe du chargeur (MANIFOLD)
    mag_cav = MeshBuilder("bore_dark")
    cav_rings = [mag_ring_at(k / 10.0, 0.056, 0.020, chamfer=0.004) for k in range(11)]
    # Prolonge légèrement le sommet pour ouvrir les lèvres d'alimentation
    cav_rings.insert(0, mag_ring_at(-0.04, 0.056, 0.020, chamfer=0.004))
    mag_cav.loft_rings(cav_rings, closed_caps=True, mat="bore_dark")
    apply_boolean_cut_list(obj, [mag_cav], mats, col, solver="MANIFOLD")

    # Talon embouti AKM au bas de la courbe + 5 NERVURES LATÉRALES EMBOUTIES NETTES + arête arrière soudée + ergots
    acc = MeshBuilder("steel_stamped", uv_scale=4.5)
    bx, by, bang = mag_curve_pose(1.015)
    acc.box(0.162, 0.018, 0.064, (bx, by, 0.0), (0.0, 0.0, bang), bevel=0.003, mat="steel_stamped")
    # 5 nervures de renfort horizontales embouties sur les deux flancs du chargeur banane AKM !
    for rt in (0.26, 0.42, 0.58, 0.74, 0.89):
        rx, ry, rang = mag_curve_pose(rt)
        acc.box(0.122, 0.011, 0.063, (rx, ry, 0.0), (0.0, 0.0, rang), bevel=0.0025, mat="steel_parkerized")
    # Ergots d'accrochage (rock-and-lock lugs) avant & arrière en haut du chargeur
    tx, ty, tang = mag_curve_pose(0.08)
    acc.box(0.024, 0.018, 0.042, (tx - 0.075, ty - 0.010, 0.0), (0.0, 0.0, tang), bevel=0.002, mat="steel_stamped")
    acc.box(0.020, 0.016, 0.040, (tx + 0.074, ty + 0.008, 0.0), (0.0, 0.0, tang), bevel=0.002, mat="steel_stamped")
    # Arête verticale arrière de renfort (spine rib) suivant la courbe
    for k in range(12):
        t0 = 0.14 + (0.84 * k / 12.0)
        sx, sy, sang = mag_curve_pose(t0)
        acc.box(
            0.012,
            0.046,
            0.018,
            (sx - 0.072 * math.cos(sang), sy - 0.072 * math.sin(sang), 0.0),
            (0.0, 0.0, sang),
            bevel=0.0018,
            mat="steel_stamped",
        )
    acc_obj = acc.to_object("__akm_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_akm_ressort_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort élévateur courbe en Z suivant l'arc banane 7.62x39mm + planchette acier."""
    mb = MeshBuilder("steel_spring", uv_scale=6.0)
    pts: list[tuple[float, float, float]] = []
    n_zigs = 13
    for k in range(n_zigs + 1):
        t = 0.94 - (0.84 * k / n_zigs)
        cx, cy, ang = mag_curve_pose(t)
        nx, ny = math.cos(ang), math.sin(ang)
        d = 0.040 if (k % 2 == 0) else -0.040
        dz = 0.014 if (k % 2 == 0) else -0.014
        pts.append((cx + d * nx, cy + d * ny, -dz))
        pts.append((cx + d * nx, cy + d * ny, dz))
    mb.sweep_wire(pts, wire_r=0.0038, sides=8, mat="steel_spring")
    # Planchette élévatrice acier au sommet du ressort courbe
    fx, fy, fang = mag_curve_pose(0.06)
    mb.box(0.106, 0.022, 0.036, (fx, fy, 0.0), (0.0, 0.0, fang + 0.12), bevel=0.0025, mat="steel_stamped")
    return mb.to_object("akm_ressort_chargeur", mats, col)


BUILDERS = {
    "akm_boitier": build_akm_boitier,
    "akm_piston_mobile": build_akm_piston_mobile,
    "akm_culasse": build_akm_culasse,
    "akm_percuteur": build_akm_percuteur,
    "akm_ressort_recup": build_akm_ressort_recup,
    "akm_canon": build_akm_canon,
    "akm_compensateur": build_akm_compensateur,
    "akm_garnitures": build_akm_garnitures,
    "akm_chargeur": build_akm_chargeur,
    "akm_ressort_chargeur": build_akm_ressort_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("AKMStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.4, -3.0, 2.4), (54, 0, 38), 420.0, 2.4, (1.0, 0.97, 0.92)),
        ("FillLight", (-2.6, -2.2, 1.2), (68, 0, -48), 185.0, 3.0, (0.80, 0.88, 1.0)),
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

    # 1) Vue 3/4 Droit complète (de la plaque de couche au compensateur biseauté 45°)
    aim_and_render("akm_hd_right.png", (0.55, 0.28, 3.85), (0.05, -0.06, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (rail optique latéral riveté, rivets, bois lamellé, poignée bakélite)
    aim_and_render("akm_hd_left.png", (-0.55, 0.28, -3.85), (0.05, -0.06, 0.0), frame=1)
    # 3) Gros plan boîtier/garde-main/bouche (sélecteur, capot nervuré, palm swells bois, bloc gaz 45°, guidon tunnel, frein 45°)
    aim_and_render("akm_hd_detail.png", (1.42, 0.34, 1.55), (0.38, 0.04, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : les 10 pièces récursives cadrées en entier)
    aim_and_render("akm_hd_exploded.png", (0.75, 0.32, 5.75), (0.08, -0.02, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "akm-47"), None)
    if not arme:
        raise RuntimeError("Arme 'akm-47' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_akm-47")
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

    root_empty = bpy.data.objects.new("weapon_akm-47", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "akm-47"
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
        es.split_angle = math.radians(38.0)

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
    print(f"[AKM-47 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[AKM-47 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
