#!/usr/bin/env python3
"""
Modélisation haute fidélité de l'Accuracy International AWM (.338 Lapua Magnum / L115A3) dans Blender 5.3.1.
Produit :
  - blender/ai-awm.blend (scène éditable avec textures PBR vert olive / acier / optique packées & NLA Explode)
  - public/models/awm.glb (glTF 2.0 binaire compressé Draco, 100% compatible Three.js)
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
BLEND_PATH = WEB_ROOT / "blender/ai-awm.blend"
GLB_PATH = WEB_ROOT / "public/models/awm.glb"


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
    """Génère les textures PBR packées : coques polymère vert olive micro-grené AI et acier match parkérisé."""
    textures: dict[str, Any] = {}
    rng = np.random.default_rng(1996)

    # 1) Polymère vert olive militaire AI (micro-grain sablé antidérapant)
    sz = 256
    p = rng.normal(0.5, 0.14, (sz, sz)).astype(np.float32)
    ps = (
        p * 0.50
        + np.roll(p, 1, axis=0) * 0.125
        + np.roll(p, -1, axis=0) * 0.125
        + np.roll(p, 1, axis=1) * 0.125
        + np.roll(p, -1, axis=1) * 0.125
    )
    h_p = np.clip(ps, 0.0, 1.0)
    textures["olive_normal"] = _make_blender_image("Tex_AWM_Olive_Normal", _height_to_normal_rgba(h_p, 1.4), "Non-Color")

    r_ol = np.empty((sz, sz, 4), dtype=np.float32)
    ro = np.clip(0.76 + (h_p - 0.5) * 0.14, 0.64, 0.88)
    r_ol[..., 0] = ro
    r_ol[..., 1] = ro
    r_ol[..., 2] = ro
    r_ol[..., 3] = 1.0
    textures["olive_rough"] = _make_blender_image("Tex_AWM_Olive_Rough", r_ol, "Non-Color")

    # 2) Acier match parkérisé / aluminium anodisé noir mat (brossage très fin)
    st = rng.normal(0.5, 0.10, (sz, sz)).astype(np.float32)
    sts = (
        st * 0.40
        + np.roll(st, 1, axis=1) * 0.25
        + np.roll(st, -1, axis=1) * 0.25
        + np.roll(st, 2, axis=1) * 0.05
        + np.roll(st, -2, axis=1) * 0.05
    )
    textures["metal_normal"] = _make_blender_image("Tex_AWM_Metal_Normal", _height_to_normal_rgba(np.clip(sts, 0, 1), 0.65), "Non-Color")

    return textures


# ==================== MATÉRIAUX ACCURACY INTERNATIONAL AWM ====================


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Vert olive britannique emblématique Accuracy International (L115A3 / AWM)
        "ai_olive": {
            "color": (0.052, 0.090, 0.038, 1.0),
            "metallic": 0.0,
            "roughness": 0.78,
            "coat": 0.03,
            "normal_tex": textures["olive_normal"],
            "normal_strength": 0.38,
            "rough_tex": textures["olive_rough"],
        },
        "alu_chassis": {
            "color": (0.022, 0.025, 0.030, 1.0),
            "metallic": 0.80,
            "roughness": 0.40,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.22,
        },
        "steel_action": {
            "color": (0.016, 0.018, 0.023, 1.0),
            "metallic": 0.88,
            "roughness": 0.34,
            "coat": 0.12,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.18,
        },
        "steel_barrel": {
            "color": (0.020, 0.023, 0.028, 1.0),
            "metallic": 0.86,
            "roughness": 0.36,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.20,
        },
        "steel_flute": {
            "color": (0.011, 0.013, 0.016, 1.0),
            "metallic": 0.80,
            "roughness": 0.48,
            "coat": 0.04,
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
        "scope_body": {
            "color": (0.014, 0.016, 0.020, 1.0),
            "metallic": 0.72,
            "roughness": 0.36,
            "coat": 0.14,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        "optic_glass": {
            "color": (0.03, 0.24, 0.42, 1.0),
            "metallic": 0.42,
            "roughness": 0.03,
            "coat": 1.0,
        },
        "brass": {
            "color": (0.68, 0.46, 0.10, 1.0),
            "metallic": 0.94,
            "roughness": 0.24,
            "coat": 0.10,
        },
        "copper": {
            "color": (0.62, 0.22, 0.08, 1.0),
            "metallic": 0.92,
            "roughness": 0.24,
            "coat": 0.06,
        },
        "polymer_black": {
            "color": (0.011, 0.012, 0.015, 1.0),
            "metallic": 0.0,
            "roughness": 0.78,
            "coat": 0.03,
        },
        "rubber_black": {
            "color": (0.008, 0.009, 0.011, 1.0),
            "metallic": 0.0,
            "roughness": 0.92,
            "coat": 0.0,
        },
        "bore_dark": {
            "color": (0.005, 0.006, 0.008, 1.0),
            "metallic": 0.45,
            "roughness": 0.72,
            "coat": 0.0,
        },
        "red_dot": {
            "color": (0.82, 0.04, 0.03, 1.0),
            "metallic": 0.0,
            "roughness": 0.24,
            "coat": 0.25,
            "emissive": (0.65, 0.04, 0.03, 1.0),
            "emissive_strength": 0.35,
        },
        "turret_tick": {
            "color": (0.92, 0.94, 0.96, 1.0),
            "metallic": 0.0,
            "roughness": 0.30,
            "coat": 0.10,
        },
    }

    mats: dict[str, Any] = {}
    for key, spec in specs.items():
        mat = bpy.data.materials.new(name=f"Mat_AWM_{key}")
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

    def sphere(
        self,
        radius: float,
        pos: tuple[float, float, float],
        segments: int = 20,
        rings: int = 14,
        mat: str | None = None,
    ) -> None:
        sub = bmesh.new()
        bmesh.ops.create_uvsphere(sub, u_segments=segments, v_segments=rings, radius=radius)
        self._merge(sub, pos, (0.0, 0.0, 0.0), mat)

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
        slots: int = 16,
        mat: str | None = "steel_action",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.54
        self.box(total_len, 0.011, width * 0.72, (cx, y + 0.002, z), bevel=0.0012, mat=mat)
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
    mat: str = "ai_olive",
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


# ==================== SCULPTURE DES 12 COMPOSANTS ACCURACY INTERNATIONAL AWM ====================


def build_awm_chassis(mats: dict[str, Any], col: Any) -> Any:
    """Châssis poutre aluminium 6082 + coques polymère VERT OLIVE emblématiques à trou de pouce ajouré + appui-joue réglable."""
    # 1) Coque polymère vert olive monolithique (crosse thumbhole + fût avant) -> découpes MANIFOLD !
    mb_ol = MeshBuilder("ai_olive", uv_scale=2.8)
    mb_ol.profile_xy(
        [
            (-1.050, 0.088),
            (-0.620, 0.092),
            (-0.415, 0.092),
            (-0.330, 0.092),
            (0.670, 0.092),
            (0.695, 0.068),
            (0.675, 0.004),
            (0.180, -0.010),
            (-0.045, -0.010),
            (-0.080, -0.004),
            (-0.275, -0.004),
            (-0.345, -0.215),
            (-0.465, -0.215),
            (-0.560, -0.155),
            (-0.805, -0.165),
            (-0.865, -0.105),
            (-0.985, -0.105),
            (-1.015, -0.168),
            (-1.050, -0.168),
        ],
        thickness=0.094,
        bevel=0.009,
        segments=2,
        mat="ai_olive",
    )
    obj_ol = mb_ol.to_object("awm_chassis", mats, col)

    # Découpes MANIFOLD signature Accuracy International AWM :
    # - GRAND TROU DE POUCE (thumbhole) ergonomique percé dans la crosse !
    # - Berceau supérieur pour le boîtier d'action & canon flottant !
    # - Puits de chargeur .338 LM creux !
    thumb_cut = MeshBuilder("ai_olive")
    thumb_cut.profile_xy(
        [
            (-0.745, 0.036),
            (-0.485, 0.038),
            (-0.415, 0.010),
            (-0.475, -0.125),
            (-0.585, -0.125),
            (-0.745, -0.095),
        ],
        thickness=0.150,
        bevel=0.0,
        mat="ai_olive",
    )
    apply_boolean_cut_list(
        obj_ol,
        [
            thumb_cut,
            # Berceau d'action & canal libre sous le canon flottant
            _cut_box(1.100, 0.056, 0.068, (0.200, 0.090, 0.0), mat="ai_olive"),
            # Puits de chargeur .338 LM creux
            _cut_box(0.188, 0.145, 0.052, (0.068, 0.015, 0.0), mat="ai_olive"),
            # Fente passage bloc détente match
            _cut_box(0.088, 0.060, 0.030, (-0.195, 0.018, 0.0), mat="ai_olive"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Poutre aluminium 6082 interne, appui-joue réglable à molettes, plaque de couche à cales,
    #    10 boulons latéraux des coques AI, pontet aluminium & spigot avant de bipied !
    det = MeshBuilder("alu_chassis", uv_scale=4.0)

    # Poutre châssis aluminium 6082 visible dans le berceau et sous le fût (rail UIT inférieur)
    det.box(0.980, 0.022, 0.056, (0.195, 0.064, 0.0), bevel=0.002, mat="alu_chassis")
    det.box(0.420, 0.012, 0.034, (0.435, -0.004, 0.0), bevel=0.0018, mat="alu_chassis")
    # Douille frontale acier (spigot socket) reliée solidement au bloc de bipied AI
    det.cylinder(0.017, 0.017, 0.082, 18, "x", (0.706, 0.044, 0.0), mat="steel_action")

    # APPUI-JOUE VERT OLIVE RÉGLABLE EN HAUTEUR + 2 colonnes acier + 2 molettes moletées côté droit (+Z) !
    det.profile_xy(
        [(-1.005, 0.094), (-0.675, 0.094), (-0.695, 0.138), (-0.988, 0.138)],
        thickness=0.092,
        bevel=0.009,
        segments=2,
        mat="ai_olive",
    )
    for px in (-0.920, -0.760):
        det.cylinder(0.010, 0.010, 0.048, 16, "y", (px, 0.088, 0.0), mat="steel_action")
        det.cylinder(0.016, 0.016, 0.014, 18, "z", (px, 0.072, 0.052), mat="polymer_black")

    # Sabot amortisseur caoutchouc noir + 3 cales intercalaires de longueur de crosse (X = -1.050 à -1.125)
    for k in range(3):
        det.box(0.012, 0.252, 0.092, (-1.058 - k * 0.014, -0.040, 0.0), bevel=0.003, mat="polymer_black")
    det.box(0.032, 0.256, 0.094, (-1.108, -0.040, 0.0), bevel=0.006, mat="rubber_black")

    # 10 vis six-pans creux noires boulonnant les 2 coques vert olive sur la poutre aluminium (5 par flanc !)
    for side in (-1.0, 1.0):
        for vx, vy in ((0.555, 0.048), (0.310, 0.048), (-0.090, 0.048), (-0.370, 0.052), (-0.920, -0.018)):
            det.cylinder(0.010, 0.010, 0.006, 14, "z", (vx, vy, side * 0.048), mat="steel_action")
            det.cylinder(0.005, 0.005, 0.007, 6, "z", (vx, vy, side * 0.049), mat="bore_dark")
        # Passants de bretelle acier AI avant & arrière
        det.box(0.016, 0.042, 0.010, (-0.985, 0.015, side * 0.050), bevel=0.002, mat="steel_action")
        det.box(0.016, 0.042, 0.010, (0.595, 0.048, side * 0.050), bevel=0.002, mat="steel_action")

    # Pontet aluminium élargi AI + levier palette de chargeur juste devant le pontet
    det.profile_xy(
        [
            (-0.290, -0.002),
            (-0.278, -0.088),
            (-0.078, -0.088),
            (-0.055, -0.006),
            (-0.072, -0.006),
            (-0.090, -0.074),
            (-0.262, -0.074),
            (-0.274, -0.002),
        ],
        thickness=0.040,
        bevel=0.003,
        mat="alu_chassis",
    )
    det.profile_xy(
        [(-0.055, -0.004), (-0.036, -0.004), (-0.028, -0.082), (-0.048, -0.084)],
        thickness=0.028,
        bevel=0.002,
        mat="steel_action",
    )

    det_obj = det.to_object("__awm_chassis_det", mats, col)
    return _join_into(obj_ol, [det_obj])


def build_awm_bipied(mats: dict[str, Any], col: Any) -> Any:
    """Bipied réglable frontal Accuracy International monté sur le spigot du châssis (jambes déployées stables)."""
    mb = MeshBuilder("steel_action", uv_scale=5.0)
    # Embase pivotante sur le spigot du châssis (X = +0.725, Y = +0.044)
    mb.cylinder(0.022, 0.022, 0.072, 20, "x", (0.725, 0.044, 0.0), mat="steel_action")
    mb.box(0.052, 0.052, 0.096, (0.725, 0.018, 0.0), bevel=0.004, mat="alu_chassis")
    # Molette de serrage du dévers sous le berceau
    mb.cylinder(0.015, 0.015, 0.036, 16, "y", (0.725, -0.022, 0.0), mat="polymer_black")

    # 2 jambes télescopiques crantées déployées vers le bas et l'extérieur (±25° en Z, +10° vers l'avant)
    for side in (-1.0, 1.0):
        # Articulation supérieure
        mb.cylinder(0.014, 0.014, 0.024, 16, "x", (0.725, 0.005, side * 0.052), mat="steel_action")
        # Jambe supérieure tubulaire + bague de verrouillage + jambe télescopique crantée + patin ski cranté !
        rz = math.radians(10.0)
        rx = side * math.radians(-24.0)
        # Centre de la jambe déployée depuis (0.725, 0.005, side*0.052) jusqu'au sol (Y = -0.34)
        mb.cylinder(0.0125, 0.0125, 0.215, 16, "y", (0.742, -0.092, side * 0.098), (rx, 0.0, rz), mat="steel_action")
        mb.cylinder(0.016, 0.016, 0.024, 16, "y", (0.760, -0.188, side * 0.142), (rx, 0.0, rz), mat="polymer_black")
        mb.cylinder(0.0095, 0.0095, 0.185, 16, "y", (0.774, -0.265, side * 0.178), (rx, 0.0, rz), mat="steel_stainless")
        # Patin ski cranté AI au pied de chaque jambe
        mb.box(0.058, 0.018, 0.044, (0.794, -0.352, side * 0.218), (0.0, 0.0, 0.0), bevel=0.003, mat="rubber_black")

    return mb.to_object("awm_bipied", mats, col)


def build_awm_detente(mats: dict[str, Any], col: Any) -> Any:
    """Détente match réglable double bossette AI logée dans la poutre aluminium."""
    mb = MeshBuilder("steel_action", uv_scale=6.0)
    mb.box(0.115, 0.044, 0.028, (-0.195, 0.032, 0.0), bevel=0.0025, mat="steel_action")
    # Queue de détente match large et rectifiée dans le pontet
    mb.profile_xy(
        [(-0.205, 0.012), (-0.182, 0.012), (-0.192, -0.026), (-0.174, -0.064), (-0.192, -0.066), (-0.212, -0.024)],
        thickness=0.018,
        bevel=0.002,
        mat="steel_stainless",
    )
    return mb.to_object("awm_detente", mats, col)


def build_awm_verrou(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier d'action acier à fond plat Accuracy International + fenêtre d'éjection + rail 20 MOA intégré."""
    mb = MeshBuilder("steel_action", uv_scale=3.8)
    # Profil octogonal massif à fond plat de l'action AI (X = -0.345 à +0.215, Y = +0.072 à +0.176)
    mb.loft_rings(
        [
            rounded_rect_yz(-0.345, 0.072, 0.176, 0.044, 0.012),
            rounded_rect_yz(0.215, 0.072, 0.176, 0.044, 0.012),
        ],
        closed_caps=True,
        mat="steel_action",
    )
    obj = mb.to_object("awm_verrou", mats, col)

    # Usinages MANIFOLD : alésage axial du verrou, fenêtre d'éjection/chargement droite et encoche de levier !
    apply_boolean_cut_list(
        obj,
        [
            _cut_cyl(0.027, 0.600, 28, "x", (-0.065, 0.126, 0.0), mat="bore_dark"),
            # Fenêtre d'éjection droite (+Z) laissant voir la culasse inox cannelée
            _cut_box(0.185, 0.056, 0.056, (0.048, 0.132, 0.036), mat="steel_action"),
            # Encoche arrière droite de fermeture du levier de culasse
            _cut_box(0.056, 0.042, 0.048, (-0.258, 0.118, 0.034), mat="steel_action"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Rail Picatinny 20 MOA boulonné au sommet du boîtier d'action
    rail = MeshBuilder("steel_action", uv_scale=4.5)
    rail.picatinny_rail(-0.335, 0.205, 0.176, 0.0, width=0.048, slots=17, mat="steel_action")
    rail_obj = rail.to_object("__awm_rail", mats, col)

    return _join_into(obj, [rail_obj])


def build_awm_culasse_corps(mats: dict[str, Any], col: Any) -> Any:
    """Corps de culasse inox cannelé anti-givre à 6 tenons (2×3) + levier balayé à boule tactique + sûreté 3 positions."""
    mb = MeshBuilder("steel_stainless", uv_scale=5.0)
    # Corps cylindrique inox massif (X = -0.320 à +0.165, Y = +0.126)
    mb.cylinder(0.0245, 0.0245, 0.485, 28, "x", (-0.078, 0.126, 0.0), mat="steel_stainless")
    # 6 cannelures longitudinales anti-givre contrastées autour du corps de culasse !
    for k in range(6):
        ang = 2.0 * math.pi * k / 6
        fy = 0.126 + 0.0235 * math.cos(ang)
        fz = 0.0235 * math.sin(ang)
        mb.cylinder(0.0042, 0.0042, 0.280, 8, "x", (-0.045, fy, fz), mat="steel_flute")

    # 6 GROS TENONS DE VERROUILLAGE SYMÉTRIQUES (2 rangées de 3 à 60° — signature mécanique AWM !)
    for rx in (0.118, 0.152):
        for k in range(3):
            ang = 2.0 * math.pi * k / 3 + math.pi / 6
            ly = 0.126 + 0.025 * math.cos(ang)
            lz = 0.025 * math.sin(ang)
            mb.box(0.022, 0.015, 0.015, (rx, ly, lz), (ang, 0.0, 0.0), bevel=0.0018, mat="steel_stainless")

    # NOIX ARRIÈRE DE CULASSE & SÛRETÉ 3 POSITIONS À DRAPEAU + POINT ROUGE
    mb.cylinder(0.0265, 0.025, 0.056, 24, "x", (-0.345, 0.126, 0.0), mat="steel_action")
    mb.box(0.036, 0.018, 0.048, (-0.338, 0.144, 0.022), (0.0, 0.0, 0.25), bevel=0.0025, mat="steel_action")
    mb.cylinder(0.0055, 0.0055, 0.004, 12, "z", (-0.335, 0.132, 0.027), mat="red_dot")

    # LEVIER DE CULASSE BALAYÉ VERS L'ARRIÈRE + GROSSE BOULE TACTIQUE POLYMÈRE NOIRE (signature AWM !)
    mb.loft_rings(
        [
            [(-0.268, 0.114, 0.020), (-0.244, 0.114, 0.020), (-0.244, 0.136, 0.020), (-0.268, 0.136, 0.020)],
            [(-0.282, 0.098, 0.068), (-0.260, 0.098, 0.068), (-0.260, 0.118, 0.068), (-0.282, 0.118, 0.068)],
            [(-0.305, 0.062, 0.102), (-0.286, 0.062, 0.102), (-0.286, 0.080, 0.102), (-0.305, 0.080, 0.102)],
        ],
        closed_caps=True,
        mat="steel_action",
    )
    mb.sphere(0.026, (-0.305, 0.056, 0.114), segments=22, rings=14, mat="polymer_black")

    return mb.to_object("awm_culasse_corps", mats, col)


def build_awm_percuteur(mats: dict[str, Any], col: Any) -> Any:
    """Percuteur haute vitesse chromé + ressort de percussion court (lock time réduit)."""
    mb = MeshBuilder("steel_stainless", uv_scale=6.0)
    mb.cylinder(0.0042, 0.0065, 0.075, 14, "x", (0.125, 0.126, 0.0), mat="steel_stainless")
    mb.cylinder(0.0075, 0.0075, 0.415, 16, "x", (-0.115, 0.126, 0.0), mat="steel_stainless")
    mb.box(0.044, 0.026, 0.018, (-0.315, 0.116, 0.0), bevel=0.002, mat="steel_action")
    mb.spring(0.0135, 0.0030, 0.255, turns=18.0, axis="x", pos=(-0.105, 0.126, 0.0), mat="steel_spring")
    return mb.to_object("awm_percuteur", mats, col)


def build_awm_canon(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd match 686 mm entièrement flottant, profil conique continu & 6 VRAIES CANNELURES longitudinales MANIFOLD."""
    # Tube creux conique monolithique parfaitement manifold (X = +0.205 à +1.245, axe Y = +0.126)
    mb = MeshBuilder("steel_barrel", uv_scale=3.5)
    sub = bmesh.new()
    segments = 40
    r_in = 0.0135
    # Stations (x, r_outer) : tonnerre -> cône de raccordement doux -> tube lourd conique -> bouche couronnée
    stations = [
        (0.205, 0.0330),
        (0.320, 0.0325),
        (0.410, 0.0295),
        (0.840, 0.0282),
        (1.245, 0.0265),
    ]
    out_rings = []
    for x, r_out in stations:
        ring = []
        for s in range(segments):
            th = 2.0 * math.pi * s / segments
            ring.append(sub.verts.new((x, 0.126 + r_out * math.cos(th), r_out * math.sin(th))))
        out_rings.append(ring)

    in_back = []
    in_front = []
    crown_ring = []
    r_crown = r_in + (stations[-1][1] - r_in) * 0.55
    for s in range(segments):
        th = 2.0 * math.pi * s / segments
        ct, st = math.cos(th), math.sin(th)
        in_back.append(sub.verts.new((stations[0][0], 0.126 + r_in * ct, r_in * st)))
        crown_ring.append(sub.verts.new((stations[-1][0], 0.126 + r_crown * ct, r_crown * st)))
        in_front.append(sub.verts.new((stations[-1][0] - 0.005, 0.126 + r_in * ct, r_in * st)))

    mi_out = mb.mat_idx("steel_barrel")
    mi_in = mb.mat_idx("bore_dark")
    for idx in range(len(out_rings) - 1):
        r0, r1 = out_rings[idx], out_rings[idx + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            sub.faces.new((r0[s], r1[s], r1[sn], r0[sn])).material_index = mi_out
    for s in range(segments):
        sn = (s + 1) % segments
        sub.faces.new((in_front[s], in_back[s], in_back[sn], in_front[sn])).material_index = mi_in
        sub.faces.new((out_rings[-1][s], crown_ring[s], crown_ring[sn], out_rings[-1][sn])).material_index = mi_out
        sub.faces.new((crown_ring[s], in_front[s], in_front[sn], crown_ring[sn])).material_index = mi_out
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

    obj = mb.to_object("awm_canon", mats, col)

    # 6 VRAIES CANNELURES LONGITUDINALES USINÉES EN MANIFOLD sur toute la longueur flottante (X = +0.44 à +1.19) !
    flute_cuts: list[MeshBuilder] = []
    for k in range(6):
        ang = 2.0 * math.pi * k / 6 + math.pi / 6
        fy = 0.126 + 0.0282 * math.cos(ang)
        fz = 0.0282 * math.sin(ang)
        flute_cuts.append(_cut_cyl(0.0056, 0.740, 14, "x", (0.815, fy, fz), mat="steel_flute"))

    apply_boolean_cut_list(obj, flute_cuts, mats, col, solver="MANIFOLD")
    return obj


def build_awm_frein_bouche(mats: dict[str, Any], col: Any) -> Any:
    """Frein de bouche double chicane emblématique Accuracy International (.338 LM) à 2 chambres ajourées MANIFOLD."""
    mb = MeshBuilder("steel_action", uv_scale=5.0)
    # Collier fileté arrière + bloc rectangulaire biseauté massif (X = +1.235 à +1.368, Y = +0.126)
    mb.cylinder(0.0285, 0.0285, 0.026, 28, "x", (1.248, 0.126, 0.0), mat="steel_action")
    mb.box(0.114, 0.062, 0.058, (1.312, 0.126, 0.0), bevel=0.005, segments=2, mat="steel_action")
    obj = mb.to_object("awm_frein_bouche", mats, col)

    # Usinages MANIFOLD : alésage central .338 + 2 GRANDES CHAMBRES LATÉRALES DE DÉFLEXION !
    apply_boolean_cut_list(
        obj,
        [
            _cut_cyl(0.0155, 0.180, 24, "x", (1.305, 0.126, 0.0), mat="bore_dark"),
            _cut_box(0.032, 0.038, 0.085, (1.286, 0.126, 0.0), mat="steel_flute"),
            _cut_box(0.032, 0.038, 0.085, (1.334, 0.126, 0.0), mat="steel_flute"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )
    return obj


def build_awm_lunette(mats: dict[str, Any], col: Any) -> Any:
    """Montage monobloc tactique Accuracy International sur rail 20 MOA : pont massif + 2 colliers 34 mm à vis."""
    mb = MeshBuilder("alu_chassis", uv_scale=4.5)
    # Poutre d'embase monobloc posée au ras du rail Picatinny (Y = +0.186 à +0.232)
    mb.box(0.375, 0.034, 0.054, (-0.055, 0.204, 0.0), bevel=0.003, mat="alu_chassis")
    # 3 boulons de serrage latéraux sur le rail Picatinny (côté gauche -Z)
    for bx in (-0.195, -0.055, 0.085):
        mb.cylinder(0.011, 0.011, 0.068, 14, "z", (bx, 0.196, 0.0), mat="steel_action")
    # 2 colliers tactiques robustes de 34 mm enserrant parfaitement le tube optique centré à Y = +0.278 !
    for rx in (-0.185, 0.075):
        mb.box(0.056, 0.055, 0.054, (rx, 0.238, 0.0), bevel=0.003, mat="alu_chassis")
        mb.hollow_tube(0.044, 0.0315, 0.056, 32, "x", (rx, 0.278, 0.0), mat_outer="alu_chassis", mat_inner="bore_dark")
        # Brides de serrage latérales avec 4 vis par collier
        mb.box(0.054, 0.018, 0.098, (rx, 0.278, 0.0), bevel=0.002, mat="alu_chassis")
        for dx in (-0.016, 0.016):
            for side in (-1.0, 1.0):
                mb.cylinder(0.0055, 0.0055, 0.026, 10, "y", (rx + dx, 0.280, side * 0.043), mat="steel_stainless")
    return mb.to_object("awm_lunette", mats, col)


def build_awm_tube_optique(mats: dict[str, Any], col: Any) -> Any:
    """Lunette Schmidt & Bender PM II 5-25x56 : tube 34 mm, cloche objectif 56 mm + pare-soleil, oculaire & lentilles ED."""
    mb = MeshBuilder("scope_body", uv_scale=4.2)
    # 1) Oculaire dioptrique arrière (X = -0.465 à -0.275, axe optique Y = +0.278)
    mb.hollow_tube(0.044, 0.037, 0.155, 36, "x", (-0.388, 0.278, 0.0), mat_outer="scope_body", mat_inner="bore_dark")
    # Bague de grossissement crantée 5-25x + ergot levier
    mb.cylinder(0.047, 0.047, 0.042, 32, "x", (-0.292, 0.278, 0.0), mat="rubber_black")
    mb.box(0.018, 0.022, 0.012, (-0.292, 0.326, 0.012), (0.0, 0.0, 0.0), bevel=0.002, mat="steel_action")
    # Cône oculaire -> tube 34 mm
    mb.cylinder(0.0315, 0.043, 0.042, 36, "x", (-0.252, 0.278, 0.0), mat="scope_body")

    # 2) Tube central 34 mm + bloc central de tourelles (X = -0.235 à +0.165)
    mb.cylinder(0.0315, 0.0315, 0.400, 36, "x", (-0.035, 0.278, 0.0), mat="scope_body")
    mb.box(0.092, 0.072, 0.072, (-0.055, 0.278, 0.0), bevel=0.008, mat="scope_body")

    # 3) Cloche d'objectif évasée 56 mm + pare-soleil long (X = +0.165 à +0.515)
    mb.cylinder(0.056, 0.0315, 0.115, 40, "x", (0.222, 0.278, 0.0), mat="scope_body")
    mb.hollow_tube(0.056, 0.049, 0.240, 40, "x", (0.398, 0.278, 0.0), mat_outer="scope_body", mat_inner="bore_dark")

    # 4) Lentilles traitées multicouches saphir ED (objectif 56 mm bien visible sous le pare-soleil court + oculaire)
    mb.cylinder(0.0485, 0.0485, 0.010, 36, "x", (0.455, 0.278, 0.0), mat="optic_glass")
    mb.cylinder(0.0365, 0.0365, 0.008, 32, "x", (-0.455, 0.278, 0.0), mat="optic_glass")

    return mb.to_object("awm_tube_optique", mats, col)


def build_awm_tourelles(mats: dict[str, Any], col: Any) -> Any:
    """Tourelles micrométriques Double-Turn (0,1 mrad) en aluminium/laiton : élévation, dérive et parallaxe."""
    mb = MeshBuilder("scope_body", uv_scale=6.0)
    # 1) Tourelle supérieure d'élévation haute (Double-Turn S&B) avec bague laiton graduée !
    mb.cylinder(0.028, 0.030, 0.016, 28, "y", (-0.055, 0.320, 0.0), mat="brass")
    mb.cylinder(0.032, 0.032, 0.046, 28, "y", (-0.055, 0.348, 0.0), mat="scope_body")
    mb.cylinder(0.0332, 0.0332, 0.006, 28, "y", (-0.055, 0.335, 0.0), mat="turret_tick")
    mb.cylinder(0.030, 0.032, 0.008, 28, "y", (-0.055, 0.375, 0.0), mat="brass")
    # 2) Tourelle latérale droite de dérive (+Z)
    mb.cylinder(0.025, 0.026, 0.014, 24, "z", (-0.055, 0.278, 0.042), mat="brass")
    mb.cylinder(0.028, 0.028, 0.034, 24, "z", (-0.055, 0.278, 0.064), mat="scope_body")
    # 3) Tambour latéral gauche de réglage de parallaxe (-Z)
    mb.cylinder(0.025, 0.026, 0.014, 24, "z", (-0.055, 0.278, -0.042), mat="brass")
    mb.cylinder(0.029, 0.029, 0.036, 24, "z", (-0.055, 0.278, -0.065), mat="scope_body")
    return mb.to_object("awm_tourelles", mats, col)


def build_awm_chargeur(mats: dict[str, Any], col: Any) -> Any:
    """Chargeur acier 5 coups simple pile .338 Lapua Magnum + grosse cartouche .338 LM laiton/cuivre au sommet."""
    mb = MeshBuilder("steel_action", uv_scale=4.5)
    # Boîtier droit massif en acier embouti pour cartouches longues .338 LM (X = -0.018 à +0.154, Y = -0.155 à +0.068)
    mb.box(0.172, 0.222, 0.044, (0.068, -0.044, 0.0), bevel=0.003, segments=2, mat="steel_action")
    obj = mb.to_object("awm_chargeur", mats, col)

    # Évidement interne du chargeur (MANIFOLD)
    apply_boolean_cut_list(
        obj,
        [_cut_box(0.152, 0.215, 0.032, (0.068, -0.032, 0.0), mat="bore_dark")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # Talon acier biseauté + nervures latérales + GROSSE CARTOUCHE .338 LAPUA MAGNUM (laiton + ogive cuivre) au sommet !
    acc = MeshBuilder("steel_action", uv_scale=5.5)
    acc.box(0.186, 0.018, 0.054, (0.068, -0.160, 0.0), bevel=0.003, mat="steel_action")
    for side in (-1.0, 1.0):
        acc.box(0.016, 0.165, 0.005, (0.068, -0.052, side * 0.023), bevel=0.001, mat="steel_action")
    # Cartouche .338 Lapua Magnum massive visible entre les lèvres d'alimentation
    acc.cylinder(0.0145, 0.0155, 0.115, 18, "x", (0.045, 0.056, 0.0), mat="brass")
    acc.cylinder(0.009, 0.0145, 0.024, 18, "x", (0.114, 0.056, 0.0), mat="brass")
    acc.cylinder(0.0025, 0.009, 0.042, 18, "x", (0.146, 0.056, 0.0), mat="copper")
    acc_obj = acc.to_object("__awm_mag_acc", mats, col)

    return _join_into(obj, [acc_obj])


BUILDERS = {
    "awm_chassis": build_awm_chassis,
    "awm_bipied": build_awm_bipied,
    "awm_detente": build_awm_detente,
    "awm_verrou": build_awm_verrou,
    "awm_culasse_corps": build_awm_culasse_corps,
    "awm_percuteur": build_awm_percuteur,
    "awm_canon": build_awm_canon,
    "awm_frein_bouche": build_awm_frein_bouche,
    "awm_lunette": build_awm_lunette,
    "awm_tube_optique": build_awm_tube_optique,
    "awm_tourelles": build_awm_tourelles,
    "awm_chargeur": build_awm_chargeur,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("AWMStudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.6, -3.4, 2.6), (54, 0, 38), 480.0, 2.6, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.8, -2.4, 1.3), (68, 0, -48), 210.0, 3.2, (0.80, 0.88, 1.0)),
        ("RimLight", (-1.0, 3.2, 2.2), (122, 0, -158), 360.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.2, -0.6, -2.2), (165, 0, 0), 85.0, 3.2, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (crosse vert olive thumbhole, levier boule AWM, lunette 5-25x56, canon cannelé, frein double chicane, bipied)
    aim_and_render("awm_hd_right.png", (0.62, 0.34, 4.35), (0.12, 0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète (boulons de coques, tourelle parallaxe, lunette, bipied déployé)
    aim_and_render("awm_hd_left.png", (-0.62, 0.34, -4.35), (0.12, 0.04, 0.0), frame=1)
    # 3) Gros plan boîtier/verrou/lunette/tourelles/canon cannelé/frein
    aim_and_render("awm_hd_detail.png", (1.28, 0.42, 1.65), (0.05, 0.16, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 12 pièces incluant lunette/tourelles, culasse 6 tenons, percuteur, bipied, frein)
    aim_and_render("awm_hd_exploded.png", (1.10, 0.45, 7.65), (0.32, 0.06, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "ai-awm"), None)
    if not arme:
        raise RuntimeError("Arme 'ai-awm' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_ai-awm")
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

    root_empty = bpy.data.objects.new("weapon_ai-awm", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "ai-awm"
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
    print(f"[AI AWM HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[AI AWM HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
