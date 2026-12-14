#!/usr/bin/env python3
"""
Modélisation haute fidélité du Glock 19 Gen 4/5 dans Blender 5.3.1.
Produit :
  - blender/glock-19.blend (scène éditable avec textures PBR packées & piste NLA Explode)
  - public/models/glock19.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
  - 4 rendus studio d'inspection (optionnel via --render-dir <path>)

Respecte exactement les 15 noms `nomNoeud3D` et la hiérarchie récursive à 3 niveaux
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
BLEND_PATH = WEB_ROOT / "blender/glock-19.blend"
GLB_PATH = WEB_ROOT / "public/models/glock19.glb"

# Échelle de référence : 1 mm = 0.005 unité glTF/Blender (longueur totale 185 mm = 0.925 u)
GRIP_ANGLE_DEG = 22.0
GRIP_TAN = math.tan(math.radians(GRIP_ANGLE_DEG))


def g2b(x: float, y: float, z: float) -> Vector:
    """Convertit un point du repère glTF (+X canon, +Y haut, +Z droite) vers Blender (+X, -Z, +Y)."""
    return Vector((x, -z, y))


def grip_cx(y: float) -> float:
    """Centre X de la poignée (inclinaison réelle Glock 22°) en fonction de Y."""
    return -0.228 - (0.095 - y) * GRIP_TAN


# ==================== GÉNÉRATION DE TEXTURES PBR PACKÉES ====================


def _make_blender_image(name: str, rgba: np.ndarray, colorspace: str = "sRGB") -> Any:
    """Crée une image Blender packée à partir d'un tableau numpy float32 (H, W, 4)."""
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.pack()
    return img


def _height_to_normal_rgba(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    """Convertit une heightmap périodique (H, W) en normal map tangent-space RGBA."""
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
    """Génère des textures PBR réalistes packées : stippling RTF Glock et acier brossé nDLC."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(1988)

    # 1) Glock Gen 4/5 RTF (Rough Textured Frame) — grille de micro-pyramides carrées
    size = 256
    cells = 24
    u = np.linspace(0.0, cells, size, endpoint=False)
    v = np.linspace(0.0, cells, size, endpoint=False)
    uu, vv = np.meshgrid(u, v)
    fx = np.abs((uu % 1.0) - 0.5) * 2.0
    fy = np.abs((vv % 1.0) - 0.5) * 2.0
    # Pyramide tronquée façon Glock Gen4/5
    pyr = np.clip(1.0 - np.maximum(fx, fy) * 1.18, 0.0, 1.0)
    pyr = np.minimum(pyr * 1.45, 0.85)
    micro = rng.normal(0.0, 0.035, (size, size)).astype(np.float32)
    h_rtf = np.clip(pyr + micro, 0.0, 1.0)

    textures["rtf_normal"] = _make_blender_image("Tex_G19_RTF_Normal", _height_to_normal_rgba(h_rtf, 3.8), "Non-Color")

    rough_rtf = np.empty((size, size, 4), dtype=np.float32)
    r_val = np.clip(0.86 - 0.14 * pyr + rng.normal(0.0, 0.02, (size, size)), 0.55, 0.96)
    rough_rtf[..., 0] = r_val
    rough_rtf[..., 1] = r_val
    rough_rtf[..., 2] = r_val
    rough_rtf[..., 3] = 1.0
    textures["rtf_rough"] = _make_blender_image("Tex_G19_RTF_Rough", rough_rtf, "Non-Color")

    # 2) Finition acier nDLC / Tenifer — micro-grain mat satiné légèrement directionnel
    s2 = 256
    base_noise = rng.normal(0.5, 0.12, (s2, s2)).astype(np.float32)
    # Lissage directionnel léger le long de X (usinage CNC)
    brushed = (
        base_noise * 0.4
        + np.roll(base_noise, 1, axis=1) * 0.25
        + np.roll(base_noise, -1, axis=1) * 0.25
        + np.roll(base_noise, 2, axis=1) * 0.05
        + np.roll(base_noise, -2, axis=1) * 0.05
    )
    h_ndlc = np.clip(brushed, 0.0, 1.0)
    textures["ndlc_normal"] = _make_blender_image("Tex_G19_nDLC_Normal", _height_to_normal_rgba(h_ndlc, 0.65), "Non-Color")

    rough_ndlc = np.empty((s2, s2, 4), dtype=np.float32)
    rn = np.clip(0.36 + (h_ndlc - 0.5) * 0.16, 0.26, 0.48)
    rough_ndlc[..., 0] = rn
    rough_ndlc[..., 1] = rn
    rough_ndlc[..., 2] = rn
    rough_ndlc[..., 3] = 1.0
    textures["ndlc_rough"] = _make_blender_image("Tex_G19_nDLC_Rough", rough_ndlc, "Non-Color")

    return textures


# ==================== BIBLIOTHÈQUE MATÉRIAUX GLOCK 19 ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        "slide_ndlc": {
            "color": (0.016, 0.019, 0.024, 1.0),
            "metallic": 0.86,
            "roughness": 0.38,
            "coat": 0.10,
            "normal_tex": textures["ndlc_normal"],
            "normal_strength": 0.24,
            "rough_tex": textures["ndlc_rough"],
        },
        "barrel_tenifer": {
            "color": (0.014, 0.017, 0.022, 1.0),
            "metallic": 0.90,
            "roughness": 0.30,
            "coat": 0.14,
            "normal_tex": textures["ndlc_normal"],
            "normal_strength": 0.18,
        },
        "steel_controls": {
            "color": (0.012, 0.014, 0.018, 1.0),
            "metallic": 0.84,
            "roughness": 0.40,
            "coat": 0.06,
        },
        "steel_bright": {
            "color": (0.64, 0.67, 0.72, 1.0),
            "metallic": 0.95,
            "roughness": 0.20,
            "coat": 0.10,
        },
        "steel_spring": {
            "color": (0.38, 0.42, 0.48, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.55,
            "roughness": 0.65,
            "coat": 0.0,
        },
        "polymer_frame": {
            "color": (0.011, 0.013, 0.016, 1.0),
            "metallic": 0.0,
            "roughness": 0.78,
            "coat": 0.03,
        },
        "polymer_grip_rtf": {
            "color": (0.009, 0.011, 0.014, 1.0),
            "metallic": 0.0,
            "roughness": 0.85,
            "coat": 0.0,
            "normal_tex": textures["rtf_normal"],
            "normal_strength": 0.90,
            "rough_tex": textures["rtf_rough"],
        },
        "polymer_mag": {
            "color": (0.012, 0.014, 0.018, 1.0),
            "metallic": 0.02,
            "roughness": 0.70,
            "coat": 0.04,
        },
        "follower_orange": {
            "color": (0.78, 0.18, 0.02, 1.0),
            "metallic": 0.0,
            "roughness": 0.48,
            "coat": 0.10,
        },
        "sight_white": {
            "color": (0.92, 0.95, 0.92, 1.0),
            "metallic": 0.0,
            "roughness": 0.25,
            "coat": 0.15,
            "emissive": (0.75, 0.96, 0.82, 1.0),
            "emissive_strength": 0.45,
        },
        "tritium_dot": {
            "color": (0.88, 0.98, 0.90, 1.0),
            "metallic": 0.0,
            "roughness": 0.20,
            "coat": 0.20,
            "emissive": (0.22, 0.95, 0.48, 1.0),
            "emissive_strength": 0.95,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_G19_{key}")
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


# ==================== OUTILS GÉOMÉTRIQUES HARD-SURFACE ====================


def assign_box_uvs(bm: Any, scale: float = 4.5) -> None:
    """Projette des coordonnées UV tri-planaires propres sur chaque face du BMesh."""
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
    """Constructeur hard-surface haute précision avec UV automatiques et multi-matériaux."""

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
        segments: int = 36,
        axis: str = "x",
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        crown: float = 0.0,
        mat_outer: str | None = None,
        mat_inner: str | None = "bore_dark",
    ) -> None:
        """Tube creux haute résolution avec couronne de bouche chanfreinée optionnelle."""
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
        turns: float = 10.0,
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
        """Extrude un fil cylindrique continu le long d'une polyligne 3D (ressort en Z de chargeur)."""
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
    cut_specs: list[Any],
    mats: dict[str, Any],
    col: Any,
    solver: str = "MANIFOLD",
) -> None:
    """Applique une liste de coupeurs Booléens individuels étanches (zéro auto-intersection)."""
    # Vérifie que la cible a des normales parfaitement orientées vers l'extérieur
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

    # Recalcule les normales et UVs propres après tous les usinages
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
    mat: str = "slide_ndlc",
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


def rounded_rect_ring(
    cx: float,
    cy: float,
    cz: float,
    hx: float,
    hz: float,
    chamfer: float = 0.014,
    back_bulge: float = 0.0,
    front_bulge: float = 0.0,
    n_corner: int = 3,
) -> list[tuple[float, float, float]]:
    """Anneau horizontal ergonomique à coins arrondis (poignée & chargeur Glock)."""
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
            # Galbe ergonomique subtil sur le dos (palm swell) et devant
            if px < 0 and back_bulge != 0.0:
                px -= back_bulge * math.cos(math.pi * 0.5 * min(1.0, abs(pz) / max(hz, 1e-4)))
            if px > 0 and front_bulge != 0.0:
                px += front_bulge * math.cos(math.pi * 0.5 * min(1.0, abs(pz) / max(hz, 1e-4)))
            pts.append((cx + px, cy, cz + pz))
    return pts


def slide_section(x: float, y_bot: float, y_top: float, hz: float, top_chamfer: float, bot_chamfer: float = 0.003) -> list[tuple[float, float, float]]:
    """Section transversale authentique d'une glissière Glock (flancs droits + biseaux supérieurs 45°)."""
    return [
        (x, y_bot, -hz + bot_chamfer),
        (x, y_bot + bot_chamfer, -hz),
        (x, y_top - top_chamfer, -hz),
        (x, y_top, -hz + top_chamfer),
        (x, y_top, hz - top_chamfer),
        (x, y_top - top_chamfer, hz),
        (x, y_bot + bot_chamfer, hz),
        (x, y_bot, hz - bot_chamfer),
    ]


# ==================== SCULPTURE DES 15 COMPOSANTS GLOCK 19 ====================


def build_g19_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Glissière CNC Glock 19 Gen 5 : biseaux bullnose, stries avant/arrière creusées, fenêtre d'éjection ouverte."""
    mb = MeshBuilder("slide_ndlc", uv_scale=3.8)

    # Corps externe de glissière avec nez bullnose Gen 5
    mb.loft_rings(
        [
            slide_section(-0.420, 0.146, 0.252, 0.064, 0.0115),
            slide_section(-0.414, 0.145, 0.253, 0.064, 0.0115),
            slide_section(0.415, 0.145, 0.253, 0.064, 0.0115),
            slide_section(0.438, 0.146, 0.251, 0.062, 0.0145),
            slide_section(0.450, 0.150, 0.246, 0.056, 0.0165),
        ],
        closed_caps=True,
        mat="slide_ndlc",
    )

    obj = mb.to_object("g19_culasse", mats, col)

    # Usinages Booléens CNC individuels (solver MANIFOLD étanche, zéro disparition)
    cuts: list[MeshBuilder] = [
        # 1) Cavité interne avant/centrale (parois latérales 3,2 mm, face avant 3,8 mm)
        _cut_box(0.415, 0.100, 0.094, (0.222, 0.184, 0.0), mat="slide_ndlc"),
        # 2) Rail inférieur arrière (passage châssis carcasse)
        _cut_box(0.425, 0.044, 0.092, (-0.195, 0.156, 0.0), mat="slide_ndlc"),
        # 3) Canal axial interne du percuteur
        _cut_cyl(0.020, 0.440, 20, "x", (-0.200, 0.207, 0.0), mat="bore_dark"),
        # 4) Ouverture avant pour le canon (alésage circulaire net)
        _cut_cyl(0.0378, 0.060, 32, "x", (0.442, 0.209, 0.0), mat="bore_dark"),
        # 5) Ouverture avant inférieure pour la tige-guide du ressort récupérateur (bien centrée dans le nez)
        _cut_cyl(0.0200, 0.060, 28, "x", (0.442, 0.165, 0.0), mat="bore_dark"),
        # 6) VRAIE fenêtre d'éjection ouverte sur le dessus et le flanc droit (+Z)
        _cut_box(0.144, 0.074, 0.120, (0.096, 0.230, 0.022), mat="slide_ndlc"),
        # 9) Logement de l'extracteur sur le flanc droit (+Z)
        _cut_box(0.088, 0.024, 0.022, (-0.015, 0.210, 0.059), mat="slide_ndlc"),
        # 10) Encoches d'arrêtoir de culasse gauche (-Z) et droite (+Z Gen 5)
        _cut_box(0.036, 0.022, 0.026, (0.004, 0.148, -0.060), (0.0, 0.0, 0.18), mat="slide_ndlc"),
        _cut_box(0.036, 0.022, 0.026, (0.004, 0.148, 0.060), (0.0, 0.0, 0.18), mat="slide_ndlc"),
        # 11) Rainure de queue d'aronde arrière pour la hausse
        _cut_box(0.034, 0.010, 0.132, (-0.376, 0.253, 0.0), mat="slide_ndlc"),
    ]
    # 7) 7 stries d'armement arrière CREUSÉES (flancs gauche & droite)
    for k in range(7):
        sx = -0.388 + k * 0.021
        cuts.append(_cut_box(0.0085, 0.082, 0.014, (sx, 0.195, 0.064), mat="slide_ndlc"))
        cuts.append(_cut_box(0.0085, 0.082, 0.014, (sx, 0.195, -0.064), mat="slide_ndlc"))
    # 8) 5 stries d'armement avant Gen 5 CREUSÉES (flancs gauche & droite)
    for k in range(5):
        sx = 0.258 + k * 0.021
        cuts.append(_cut_box(0.0085, 0.080, 0.013, (sx, 0.195, 0.064), mat="slide_ndlc"))
        cuts.append(_cut_box(0.0085, 0.080, 0.013, (sx, 0.195, -0.064), mat="slide_ndlc"))

    apply_boolean_cut_list(obj, cuts, mats, col, solver="MANIFOLD")

    # Ajout de la plaque arrière de glissière (backplate polymère striée) fusionnée proprement
    bp = MeshBuilder("polymer_frame")
    bp.box(0.012, 0.086, 0.090, (-0.417, 0.200, 0.0), bevel=0.002, mat="polymer_frame")
    for r in range(5):
        bp.box(0.004, 0.005, 0.076, (-0.422, 0.168 + r * 0.014, 0.0), bevel=0.0008, mat="polymer_frame")
    bp_obj = bp.to_object("__backplate", mats, col)

    # Joindre la plaque arrière à g19_culasse
    bpy.ops.object.select_all(action="DESELECT")
    bp_obj.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.join()
    obj.select_set(False)

    return obj


def _join_into(target: Any, extras: list[Any]) -> Any:
    bpy.ops.object.select_all(action="DESELECT")
    for e in extras:
        e.select_set(True)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    target.select_set(False)
    return target


def build_g19_carcasse(mats: dict[str, Any], col: Any) -> Any:
    """Carcasse polymère Glock 19 Gen 4/5 : angle 22°, rail accessoire, pontet carré évidé, stippling RTF."""
    # 1) Châssis supérieur & dust cover avant (corps étanche unique -> usinages MANIFOLD parfaits)
    mb_upper = MeshBuilder("polymer_frame", uv_scale=5.0)
    mb_upper.loft_rings(
        [
            slide_section(-0.405, 0.098, 0.142, 0.056, 0.005, 0.006),
            slide_section(-0.180, 0.090, 0.143, 0.059, 0.004, 0.006),
            slide_section(0.180, 0.090, 0.143, 0.059, 0.004, 0.006),
            slide_section(0.418, 0.087, 0.142, 0.056, 0.004, 0.007),
            slide_section(0.440, 0.094, 0.140, 0.052, 0.005, 0.007),
        ],
        closed_caps=True,
        mat="polymer_frame",
    )
    obj_upper = mb_upper.to_object("g19_carcasse", mats, col)
    apply_boolean_cut_list(
        obj_upper,
        [
            # Rainures latérales & encoche transversale du rail d'accessoires Glock (dust cover)
            _cut_box(0.185, 0.011, 0.016, (0.352, 0.101, 0.056), mat="polymer_frame"),
            _cut_box(0.185, 0.011, 0.016, (0.352, 0.101, -0.056), mat="polymer_frame"),
            _cut_box(0.022, 0.016, 0.130, (0.352, 0.088, 0.0), mat="polymer_frame"),
            # Cavité interne supérieure (passage bloc détente, rampe, ressort récupérateur)
            _cut_box(0.560, 0.048, 0.072, (0.045, 0.130, 0.0), mat="polymer_frame"),
            # Fente centrale de passage de la queue de détente au plafond du pontet
            _cut_box(0.095, 0.042, 0.036, (0.032, 0.088, 0.0), mat="polymer_frame"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Poignée ergonomique multi-sections à angle authentique Glock 22° (corps étanche unique -> puits creux MANIFOLD)
    mb_grip = MeshBuilder("polymer_frame", uv_scale=5.0)
    grip_stations = [
        # (y, hx, hz, chamfer, back_bulge, front_bulge)
        (0.102, 0.124, 0.057, 0.016, 0.006, 0.002),
        (0.052, 0.114, 0.056, 0.018, 0.002, -0.004),  # dégagement haut sous queue de castor & undercut
        (0.005, 0.119, 0.062, 0.018, 0.008, 0.003),
        (-0.065, 0.123, 0.066, 0.019, 0.014, 0.005),  # renflement palmaire (palm swell)
        (-0.155, 0.123, 0.065, 0.019, 0.013, 0.004),
        (-0.255, 0.123, 0.064, 0.018, 0.009, 0.003),
        (-0.326, 0.125, 0.064, 0.017, 0.006, 0.002),
        (-0.346, 0.132, 0.069, 0.015, 0.007, 0.003),  # lèvre magwell Gen 5 subtilement évasée
    ]
    mb_grip.loft_rings(
        [
            rounded_rect_ring(grip_cx(y), y, 0.0, hx, hz, ch, bb, fb, n_corner=4)
            for (y, hx, hz, ch, bb, fb) in grip_stations
        ],
        closed_caps=True,
        mat="polymer_frame",
    )
    obj_grip = mb_grip.to_object("__grip_body", mats, col)
    magwell_cut = MeshBuilder("polymer_frame")
    magwell_cut.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.115) + 0.010, 0.115, 0.0, 0.084, 0.046, 0.008, n_corner=2),
            rounded_rect_ring(grip_cx(-0.365) + 0.010, -0.365, 0.0, 0.086, 0.047, 0.008, n_corner=2),
        ],
        closed_caps=True,
    )
    apply_boolean_cut_list(obj_grip, [magwell_cut], mats, col, solver="MANIFOLD")

    # 3) Éléments additionnels polymère (beavertail, pontet carré strié, panneaux RTF) + quincaillerie métal
    mb_det = MeshBuilder("polymer_frame", uv_scale=5.0)
    # Queue de castor (beavertail) ergonomique courbée en arc doux reliant châssis et dos de poignée
    mb_det.profile_xy(
        [
            (-0.434, 0.133),
            (-0.375, 0.139),
            (-0.275, 0.139),
            (-0.270, 0.068),
            (-0.345, 0.058),
            (-0.372, 0.088),
            (-0.402, 0.106),
            (-0.428, 0.118),
            (-0.436, 0.126),
        ],
        thickness=0.106,
        bevel=0.010,
        segments=3,
        mat="polymer_frame",
    )
    # Pontet carré signature Glock avec double undercut et face avant striée
    mb_det.profile_xy(
        [
            (0.194, 0.104),
            (0.214, 0.104),
            (0.194, -0.014),
            (0.172, -0.014),
        ],
        thickness=0.048,
        bevel=0.0035,
        segments=2,
        mat="polymer_frame",
    )
    for s in range(5):
        mb_det.box(0.005, 0.008, 0.040, (0.200 - s * 0.0028, 0.072 - s * 0.016, 0.0), bevel=0.001, mat="polymer_frame")
    mb_det.profile_xy(
        [
            (-0.145, 0.012),
            (-0.110, -0.014),
            (0.190, -0.014),
            (0.186, 0.006),
            (-0.088, 0.006),
            (-0.118, 0.032),
        ],
        thickness=0.048,
        bevel=0.0035,
        segments=2,
        mat="polymer_frame",
    )
    # Panneaux latéraux + avant/arrière de STIPPLING RTF Glock (normales pyramidales packées)
    for side in (-1.0, 1.0):
        z_pan = side * 0.0628
        mb_det.profile_xy(
            [
                (grip_cx(-0.025) - 0.088, -0.025),
                (grip_cx(-0.025) + 0.076, -0.025),
                (grip_cx(-0.305) + 0.080, -0.305),
                (grip_cx(-0.305) - 0.088, -0.305),
            ],
            thickness=0.008,
            z_center=z_pan,
            bevel=0.002,
            segments=1,
            mat="polymer_grip_rtf",
            uv_scale=6.8,
        )
        # Repose-pouce texturé (memory pad) au-dessus du pontet
        mb_det.box(
            0.095,
            0.020,
            0.007,
            (0.175, 0.116, side * 0.0568),
            bevel=0.0018,
            segments=1,
            mat="polymer_grip_rtf",
            uv_scale=7.5,
        )
    mb_det.loft_rings(
        [
            rounded_rect_ring(grip_cx(y) - 0.098, y, 0.0, 0.034, 0.046, 0.014, 0.006, 0.0, n_corner=3)
            for y in (-0.035, -0.105, -0.195, -0.295)
        ],
        closed_caps=True,
        mat="polymer_grip_rtf",
        uv_scale=6.8,
    )
    mb_det.loft_rings(
        [
            rounded_rect_ring(grip_cx(y) + 0.092, y, 0.0, 0.032, 0.044, 0.014, 0.0, 0.004, n_corner=3)
            for y in (-0.030, -0.115, -0.205, -0.295)
        ],
        closed_caps=True,
        mat="polymer_grip_rtf",
        uv_scale=6.8,
    )
    obj_det = mb_det.to_object("__frame_details", mats, col)

    # 4) Quincaillerie métallique authentique intégrée à la carcasse
    hw = MeshBuilder("steel_controls", uv_scale=6.0)
    hw.cylinder(0.0095, 0.0095, 0.118, 16, "z", (0.025, 0.124, 0.0), mat="steel_controls")
    hw.cylinder(0.0105, 0.0105, 0.118, 16, "z", (-0.006, 0.098, 0.0), mat="steel_controls")
    hw.cylinder(0.0085, 0.0085, 0.116, 16, "z", (-0.285, 0.106, 0.0), mat="steel_controls")
    hw.box(0.026, 0.015, 0.128, (0.160, 0.116, 0.0), bevel=0.002, mat="steel_controls")
    for k in range(3):
        hw.box(0.004, 0.012, 0.131, (0.153 + k * 0.007, 0.116, 0.0), bevel=0.0006, mat="steel_controls")
    for side, z_len in ((-1.0, 0.016), (1.0, 0.012)):
        z_pos = side * 0.0615
        hw.box(0.115, 0.014, 0.007, (-0.035, 0.134, z_pos), bevel=0.0015, mat="steel_controls")
        hw.box(0.042, 0.016, z_len, (-0.072, 0.134, side * (0.061 + z_len * 0.35)), bevel=0.002, mat="steel_controls")
    for side in (-1.0, 1.0):
        hw.box(0.078, 0.012, 0.010, (0.095, 0.146, side * 0.044), bevel=0.001, mat="steel_bright")
        hw.box(0.062, 0.012, 0.010, (-0.255, 0.146, side * 0.044), bevel=0.001, mat="steel_bright")
    hw.box(0.056, 0.004, 0.040, (0.286, 0.088, 0.0), bevel=0.0008, mat="steel_bright")
    obj_hw = hw.to_object("__frame_hw", mats, col)

    return _join_into(obj_upper, [obj_grip, obj_det, obj_hw])


def build_g19_bloc_detente(mats: dict[str, Any], col: Any) -> Any:
    """Bloc détente Safe Action : queue courbe + pédale de sûreté centrale + tringle cruciforme inox + boîtier éjecteur."""
    mb = MeshBuilder("polymer_frame", uv_scale=6.0)

    # Queue de détente polymère courbée ergonomique
    mb.profile_xy(
        [
            (0.022, 0.092),
            (0.052, 0.092),
            (0.042, 0.060),
            (0.052, 0.022),
            (0.066, 0.004),
            (0.044, 0.002),
            (0.024, 0.032),
            (0.018, 0.068),
        ],
        thickness=0.028,
        bevel=0.003,
        segments=2,
        mat="polymer_frame",
    )
    # Pédale centrale de sécurité Safe Action (dépassement authentique sur la face avant de la queue)
    mb.profile_xy(
        [
            (0.044, 0.062),
            (0.064, 0.052),
            (0.072, 0.014),
            (0.056, 0.010),
            (0.044, 0.036),
        ],
        thickness=0.009,
        bevel=0.0015,
        segments=1,
        mat="polymer_frame",
    )

    # Tringle de détente acier inoxydable embouti (trigger bar) + came aileron de requin + cruciforme arrière
    mb.box(0.310, 0.016, 0.007, (-0.120, 0.114, 0.025), bevel=0.001, mat="steel_bright")
    # Came verticale "shark fin" déverrouillant la sûreté de percuteur
    mb.profile_xy(
        [(-0.130, 0.118), (-0.098, 0.146), (-0.072, 0.146), (-0.065, 0.118)],
        thickness=0.007,
        z_center=0.025,
        bevel=0.001,
        mat="steel_bright",
    )
    # Plaque cruciforme arrière (sear)
    mb.box(0.046, 0.012, 0.052, (-0.275, 0.118, 0.004), bevel=0.001, mat="steel_bright")

    # Boîtier arrière de détente polymère + éjecteur acier inoxydable
    mb.box(0.088, 0.074, 0.062, (-0.290, 0.092, 0.0), bevel=0.003, mat="polymer_frame")
    mb.box(0.092, 0.012, 0.007, (-0.220, 0.136, -0.020), (0.0, 0.0, 0.08), bevel=0.001, mat="steel_bright")

    return mb.to_object("g19_bloc_detente", mats, col)


def build_g19_ressort_detente(mats: dict[str, Any], col: Any) -> Any:
    """Ressort de rappel détente hélicoïdal avec crochets d'ancrage, logé dans le boîtier détente."""
    mb = MeshBuilder("steel_spring", uv_scale=8.0)
    mb.spring(0.0085, 0.0026, 0.068, turns=7.0, axis="x", pos=(-0.242, 0.098, 0.014), mat="steel_spring")
    # Crochets S avant/arrière
    mb.cylinder(0.0026, 0.0026, 0.016, 8, "x", (-0.280, 0.098, 0.014), mat="steel_spring")
    mb.cylinder(0.0026, 0.0026, 0.016, 8, "x", (-0.204, 0.098, 0.014), mat="steel_spring")
    return mb.to_object("g19_ressort_detente", mats, col)


def build_g19_verrou_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Bouton rectangulaire élargi quadrillé Gen 4/5 du verrou de chargeur (encastré dans la paroi, saillant à gauche -Z)."""
    mb = MeshBuilder("polymer_frame", uv_scale=8.0)
    # Corps encastré dans le haut de la poignée juste derrière le pontet (affleure à droite +Z à +0.056)
    mb.box(0.036, 0.038, 0.114, (-0.158, 0.022, -0.004), bevel=0.0028, mat="polymer_frame")
    # Face poussoir élargie côté gauche (-Z) avec stries verticales antidérapantes
    mb.box(0.042, 0.042, 0.012, (-0.158, 0.022, -0.063), bevel=0.0022, mat="polymer_frame")
    for k in range(5):
        mb.box(0.0036, 0.034, 0.0035, (-0.172 + k * 0.007, 0.022, -0.070), bevel=0.0006, mat="polymer_frame")
    return mb.to_object("g19_verrou_chargeur", mats, col)


def build_g19_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon Glock 19 martelé à froid : bouche couronnée 11° affleurante + rayures polygonales internes."""
    mb = MeshBuilder("barrel_tenifer", uv_scale=4.5)
    # Tube cylindrique principal avec couronne encastrée à la bouche (X = +0.165 à +0.453)
    mb.hollow_tube(
        r_outer=0.036,
        r_inner=0.0225,
        length=0.288,
        segments=40,
        axis="x",
        pos=(0.309, 0.209, 0.0),
        crown=0.0055,
        mat_outer="barrel_tenifer",
        mat_inner="bore_dark",
    )
    # 6 rayures polygonales subtiles internes en acier sombre
    for k in range(6):
        ang = 2.0 * math.pi * k / 6
        ry = 0.209 + 0.0224 * math.cos(ang)
        rz = 0.0224 * math.sin(ang)
        mb.cylinder(0.0014, 0.0014, 0.258, 6, "x", (0.298, ry, rz), mat="steel_controls")
    return mb.to_object("g19_canon", mats, col)


def build_g19_chambre(mats: dict[str, Any], col: Any) -> Any:
    """Bloc chambre carré Glock verrouillé dans la fenêtre d'éjection + rampe polie + tenon Browning."""
    mb = MeshBuilder("barrel_tenifer", uv_scale=4.5)

    # Bloc culasse-canon carré qui affleure parfaitement dans la fenêtre d'éjection
    mb.box(0.140, 0.080, 0.076, (0.096, 0.212, 0.0), bevel=0.004, segments=2, mat="barrel_tenifer")
    # Collet de jonction rond vers le canon
    mb.cylinder(0.0365, 0.0365, 0.024, 32, "x", (0.168, 0.207, 0.0), mat="barrel_tenifer")
    # Tenon inférieur de verrouillage Browning (camming lug) avec épaulement pour tige-guide
    mb.profile_xy(
        [
            (0.032, 0.175),
            (0.132, 0.175),
            (0.125, 0.146),
            (0.088, 0.138),
            (0.042, 0.140),
        ],
        thickness=0.046,
        bevel=0.003,
        segments=2,
        mat="barrel_tenifer",
    )
    # Rampe d'alimentation en acier poli miroir inclinée à l'arrière
    mb.profile_xy(
        [
            (0.002, 0.152),
            (0.036, 0.178),
            (0.036, 0.164),
            (0.010, 0.144),
        ],
        thickness=0.036,
        bevel=0.002,
        segments=1,
        mat="steel_bright",
    )

    obj = mb.to_object("g19_chambre", mats, col)

    # Perçage de la chambre 9x19mm coaxiale au canon
    apply_boolean_cut_list(
        obj,
        [_cut_cyl(0.0248, 0.165, 32, "x", (0.095, 0.207, 0.0), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )
    return obj


def build_g19_tige_guide(mats: dict[str, Any], col: Any) -> Any:
    """Ensemble tige-guide télescopique & double ressort récupérateur captif Gen 4/5."""
    mb = MeshBuilder("polymer_frame", uv_scale=6.0)
    # Embase demi-lune arrière s'appuyant contre le tenon du canon
    mb.cylinder(0.021, 0.021, 0.014, 24, "x", (0.098, 0.165, 0.0), mat="polymer_frame")
    # Tige-guide télescopique en 2 étages (acier brillant + manchon polymère)
    mb.cylinder(0.0085, 0.0085, 0.340, 20, "x", (0.270, 0.165, 0.0), mat="steel_bright")
    mb.cylinder(0.0130, 0.0130, 0.160, 20, "x", (0.185, 0.165, 0.0), mat="polymer_frame")
    # Coupelle avant captive centrée proprement dans l'alésage inférieur de la glissière
    mb.cylinder(0.0185, 0.0185, 0.016, 28, "x", (0.440, 0.165, 0.0), mat="steel_controls")
    # Double ressort récupérateur concentrique (interne + externe)
    mb.spring(0.0178, 0.0034, 0.290, turns=15.0, axis="x", pos=(0.285, 0.165, 0.0), mat="steel_spring")
    mb.spring(0.0115, 0.0025, 0.210, turns=12.0, axis="x", pos=(0.245, 0.165, 0.0), mat="steel_bright")
    return mb.to_object("g19_tige_guide", mats, col)


def build_g19_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur plat usiné Glock avec pointe, corps étagé et tenon d'accrochage inférieur."""
    mb = MeshBuilder("steel_bright", uv_scale=6.0)
    # Pointe avant de percussion
    mb.cylinder(0.0055, 0.0075, 0.068, 16, "x", (-0.018, 0.207, 0.0), mat="steel_bright")
    # Tige centrale plate
    mb.box(0.245, 0.018, 0.011, (-0.172, 0.207, 0.0), bevel=0.0018, mat="steel_bright")
    # Tenon inférieur (striker lug) engagé par la plaque cruciforme
    mb.profile_xy(
        [(-0.225, 0.202), (-0.165, 0.202), (-0.172, 0.174), (-0.215, 0.174)],
        thickness=0.011,
        bevel=0.0015,
        mat="steel_bright",
    )
    # Manchon polymère arrière d'espacement
    mb.cylinder(0.015, 0.015, 0.065, 20, "x", (-0.320, 0.207, 0.0), mat="polymer_frame")
    return mb.to_object("g19_percuteur", mats, col)


def build_g19_ressort_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort hélicoïdal de percuteur + coupelles polymères de retenue."""
    mb = MeshBuilder("steel_spring", uv_scale=7.0)
    mb.spring(0.015, 0.0032, 0.185, turns=13.0, axis="x", pos=(-0.168, 0.207, 0.0), mat="steel_spring")
    # Coupelles de retenue avant (spring cups)
    mb.cylinder(0.0165, 0.014, 0.018, 20, "x", (-0.072, 0.207, 0.0), mat="polymer_frame")
    return mb.to_object("g19_ressort_percuteur", mats, col)


def build_g19_extracteur(mats: dict[str, Any], col: Any) -> Any:
    """Extracteur externe biseauté + indicateur tactile de chambre chargée (flanc droit +Z)."""
    mb = MeshBuilder("steel_controls", uv_scale=6.0)
    # Corps d'extracteur ajusté dans son fraisage latéral
    mb.box(0.084, 0.020, 0.014, (-0.015, 0.210, 0.058), bevel=0.002, mat="steel_controls")
    # Griffe avant recourbée vers la fenêtre d'éjection
    mb.box(0.016, 0.019, 0.018, (0.024, 0.210, 0.052), bevel=0.0015, mat="steel_controls")
    # Bossage indicateur de chambre chargée (LCI) légèrement saillant
    mb.box(0.022, 0.008, 0.005, (0.008, 0.212, 0.066), bevel=0.001, mat="steel_bright")
    return mb.to_object("g19_extracteur", mats, col)


def build_g19_organes_visee(mats: dict[str, Any], col: Any) -> Any:
    """Hausse crantée Glock à cadre en U blanc luminescent + guidon fixe à point tritium."""
    mb = MeshBuilder("steel_controls", uv_scale=7.0)

    # 1) Hausse arrière montée à queue d'aronde (X = -0.376) — 2 piliers + base formant un vrai cran en U
    mb.box(0.032, 0.009, 0.084, (-0.376, 0.255, 0.0), bevel=0.0015, mat="steel_controls")
    mb.box(0.028, 0.022, 0.028, (-0.376, 0.268, -0.028), bevel=0.002, mat="steel_controls")
    mb.box(0.028, 0.022, 0.028, (-0.376, 0.268, 0.028), bevel=0.002, mat="steel_controls")
    # Signature Glock : cadre blanc luminescent en "U" autour du cran de mire (face arrière -X)
    mb.box(0.003, 0.004, 0.036, (-0.391, 0.259, 0.0), bevel=0.0005, mat="sight_white")
    mb.box(0.003, 0.016, 0.0045, (-0.391, 0.268, -0.0165), bevel=0.0005, mat="sight_white")
    mb.box(0.003, 0.016, 0.0045, (-0.391, 0.268, 0.0165), bevel=0.0005, mat="sight_white")

    # 2) Guidon avant fixe trapézoïdal (X = +0.405) + point blanc/tritium face arrière
    mb.profile_xy(
        [(0.390, 0.251), (0.422, 0.251), (0.416, 0.278), (0.392, 0.278)],
        thickness=0.019,
        bevel=0.0018,
        segments=1,
        mat="steel_controls",
    )
    mb.cylinder(0.0052, 0.0052, 0.004, 16, "x", (0.390, 0.268, 0.0), mat="tritium_dot")

    return mb.to_object("g19_organes_visee", mats, col)


def build_g19_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur 15 coups double colonne : corps polymère à 10 trous témoins, lèvres acier et talon Glock."""
    # Corps étanche unique -> cavité + trous témoins MANIFOLD
    mb = MeshBuilder("polymer_mag", uv_scale=5.0)
    mb.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.072) + 0.010, 0.072, 0.0, 0.070, 0.034, 0.009, n_corner=3),
            rounded_rect_ring(grip_cx(0.030) + 0.010, 0.030, 0.0, 0.078, 0.042, 0.010, n_corner=3),
            rounded_rect_ring(grip_cx(-0.344) + 0.010, -0.344, 0.0, 0.079, 0.043, 0.010, n_corner=3),
        ],
        closed_caps=True,
        mat="polymer_mag",
    )
    obj = mb.to_object("g19_chargeur", mats, col)

    mag_cavity = MeshBuilder("bore_dark")
    mag_cavity.loft_rings(
        [
            rounded_rect_ring(grip_cx(0.088) + 0.010, 0.088, 0.0, 0.062, 0.030, 0.006, n_corner=2),
            rounded_rect_ring(grip_cx(-0.334) + 0.010, -0.334, 0.0, 0.068, 0.035, 0.006, n_corner=2),
        ],
        closed_caps=True,
    )
    mag_cuts: list[MeshBuilder] = [mag_cavity]
    for k in range(10):
        hy = -0.020 - k * 0.030
        hx = grip_cx(hy) - 0.066
        mag_cuts.append(_cut_cyl(0.0062, 0.026, 14, "x", (hx, hy, 0.0), mat="bore_dark"))

    apply_boolean_cut_list(obj, mag_cuts, mats, col, solver="MANIFOLD")

    # Talon de chargeur (floorplate) + lèvres d'alimentation acier ajoutés après usinage
    acc = MeshBuilder("polymer_mag", uv_scale=6.0)
    base_cx = grip_cx(-0.358) + 0.018
    acc.box(0.184, 0.025, 0.098, (base_cx, -0.358, 0.0), (0.0, 0.0, 0.04), bevel=0.0035, segments=2, mat="polymer_mag")
    acc.cylinder(0.012, 0.012, 0.006, 16, "y", (base_cx - 0.010, -0.371, 0.0), mat="polymer_frame")
    top_x = grip_cx(0.072) + 0.010
    for side in (-1.0, 1.0):
        acc.box(0.118, 0.024, 0.008, (top_x - 0.005, 0.078, side * 0.028), (side * -0.25, 0.0, 0.0), bevel=0.0015, mat="steel_bright")
    acc_obj = acc.to_object("__mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


def build_g19_ressort_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Ressort élévateur en Z (zigzag rectangulaire) authentique aligné sur l'angle 22° du chargeur."""
    mb = MeshBuilder("steel_spring", uv_scale=7.0)
    pts: list[tuple[float, float, float]] = []
    n_zigs = 9
    y_bot, y_top = -0.330, 0.022
    for k in range(n_zigs + 1):
        t = k / n_zigs
        y = y_bot + (y_top - y_bot) * t
        cx = grip_cx(y) + 0.010
        dx = 0.044 if (k % 2 == 0) else -0.044
        dz = 0.022 if (k % 2 == 0) else -0.022
        pts.append((cx + dx, y, -dz))
        pts.append((cx + dx, y, dz))
    mb.sweep_wire(pts, wire_r=0.0044, sides=8, mat="steel_spring")
    return mb.to_object("g19_ressort_chargeur", mats, col)


def build_g19_planchette(mats: dict[str, Any], col: Any) -> Any:
    """Planchette élévatrice haute visibilité orange Gen 5 anti-basculement avec ergot d'arrêtoir."""
    mb = MeshBuilder("follower_orange", uv_scale=6.0)
    cx = grip_cx(0.046) + 0.010
    # Selle principale inclinée guidant la cartouche supérieure
    mb.box(0.118, 0.024, 0.056, (cx, 0.048, 0.0), (0.0, 0.0, 0.14), bevel=0.003, segments=2, mat="follower_orange")
    # Jupes latérales anti-basculement descendant dans le tube du chargeur
    mb.box(0.108, 0.036, 0.052, (cx - 0.008, 0.026, 0.0), bevel=0.0025, mat="follower_orange")
    # Marche gauche activant l'arrêtoir de culasse en fin de chargeur
    mb.box(0.048, 0.014, 0.018, (cx + 0.026, 0.062, -0.016), bevel=0.0018, mat="follower_orange")
    return mb.to_object("g19_planchette", mats, col)


BUILDERS = {
    "g19_culasse": build_g19_culasse,
    "g19_carcasse": build_g19_carcasse,
    "g19_bloc_detente": build_g19_bloc_detente,
    "g19_ressort_detente": build_g19_ressort_detente,
    "g19_verrou_chargeur": build_g19_verrou_chargeur,
    "g19_canon": build_g19_canon,
    "g19_chambre": build_g19_chambre,
    "g19_tige_guide": build_g19_tige_guide,
    "g19_percuteur": build_g19_percuteur,
    "g19_ressort_percuteur": build_g19_ressort_percuteur,
    "g19_extracteur": build_g19_extracteur,
    "g19_organes_visee": build_g19_organes_visee,
    "g19_chargeur": build_g19_chargeur,
    "g19_ressort_chargeur": build_g19_ressort_chargeur,
    "g19_planchette": build_g19_planchette,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    # Monde studio sombre Gunsmith
    world = bpy.data.worlds.new("GlockStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    # Éclairage 3 points studio réaliste (key + fill + rim)
    lights_spec = [
        ("KeyLight", (1.6, -2.0, 1.8), (54, 0, 38), 260.0, 1.8, (1.0, 0.98, 0.95)),
        ("FillLight", (-1.8, -1.6, 0.9), (68, 0, -48), 110.0, 2.4, (0.78, 0.88, 1.0)),
        ("RimLight", (-0.8, 2.1, 1.5), (122, 0, -158), 220.0, 1.4, (0.72, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.5, -1.5), (165, 0, 0), 45.0, 2.5, (0.85, 0.90, 0.96)),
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

    # 1) Vue 3/4 Droit complète (fenêtre d'éjection, chambre, extracteur, stries, stippling)
    aim_and_render("glock19_hd_right.png", (0.62, 0.16, 1.82), (-0.02, -0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (arrêtoir de culasse, verrou chargeur quadrillé, hausse en U)
    aim_and_render("glock19_hd_left.png", (-0.72, 0.20, -1.78), (-0.02, -0.04, 0.0), frame=1)
    # 3) Gros plan bouche / rail / pontet / organes de visée
    aim_and_render("glock19_hd_muzzle.png", (1.12, 0.22, 0.78), (0.14, 0.08, 0.0), frame=1)
    # 4) Vue éclatée complète (image 40 : les 15 pièces récursives cadrées ensemble)
    aim_and_render("glock19_hd_exploded.png", (0.95, 0.22, 4.10), (0.04, 0.00, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "glock-19"), None)
    if not arme:
        raise RuntimeError("Arme 'glock-19' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_glock-19")
    scene.collection.children.link(col)

    # Lumière studio pour l'édition confortable dans Blender
    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 180.0
    ld.size = 2.0
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.2, -2.5, 2.4)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_glock-19", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.05
    root_empty["weaponId"] = "glock-19"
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

        # Edge Split net (35°) pour arêtes CNC impeccables sans perte de lissage courbe
        es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(35.0)

        # Animation NLA "Explode" (image 1 = assemblé, image 40 = éclaté) sur tous les niveaux !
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

    # Sauvegarde .blend éditable (textures packées)
    BLEND_PATH.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))

    # Export .glb compressé Draco pour Three.js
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
    print(f"[GLOCK 19 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[GLOCK 19 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
