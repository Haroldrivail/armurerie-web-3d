#!/usr/bin/env python3
"""
Modélisation haute fidélité du Benelli M4 Super 90 / M1014 (Calibre 12 — 12/76) dans Blender 5.3.1.

Caractéristiques emblématiques fidèles à la réalité :
- Boîtier alliage aluminium Ergal anodisé profilé Benelli : rail Picatinny 11 encoches, hausse Ghost Ring
  à œilleton circulaire protégé par 2 ailettes + 2 points blancs, fenêtre d'éjection calibre 12 (MANIFOLD),
  planchette élévatrice inférieure chromée, pontet + sûreté à bague rouge + bouton d'arrêtoir rond droit
- Culasse rotative Benelli (transporteur + levier d'armement cylindrique moleté M4) et tête de verrouillage
  chromée à 2 gros tenons radiaux + percuteur axial (niveau 3)
- Canon lourd calibre 12 (470 mm, âme 18,5 mm) avec porte-guidon tactique à ailettes et point blanc,
  choke tactique cranté, collier de tube magasin et 2 cylindres parallèles A.R.G.O. soudés sous le canon
- Double piston court inoxydable A.R.G.O. (Auto-Regulating Gas-Operated) à segments d'étanchéité et ressorts
- Tube magasin acier pleine longueur 7 coups (bouchon frontal moleté + anneau bretelle + 2 cartouches
  calibre 12 rouge & laiton) enveloppé du célèbre garde-main polymère ergonomique Benelli M4 à stries obliques
- Crosse télescopique tactique emblématique Benelli M4/M1014 : poignée pistolet caoutchoutée, tube tampon
  apparent à 3 crans, crosse coulissante à appui-joue incliné, bouton de réglage inférieur, fente bretelle
  MANIFOLD et sabot amortisseur caoutchouc strié

Préserve à 100 % les 7 nomNoeud3D et la hiérarchie 3 niveaux du catalogue IDM + animation NLA Explode.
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
BLEND_PATH = ROOT / "blender" / "benelli-m4.blend"
GLB_PATH = ROOT / "public" / "models" / "benelli_m4.glb"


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
    """Génère les textures PBR : polymère tactique Benelli grain fin + Ergal/acier phosphaté mat."""
    size = 256
    rng = np.random.default_rng(1999)

    # 1) Polymère micro-texturé Benelli (garde-main, poignée pistolet, crosse télescopique)
    h_poly = rng.normal(0.0, 0.32, (size, size))
    px = (np.roll(h_poly, -1, axis=1) - np.roll(h_poly, 1, axis=1)) * 0.68
    py = (np.roll(h_poly, -1, axis=0) - np.roll(h_poly, 1, axis=0)) * 0.68
    pz = np.ones_like(px)
    pinv = 1.0 / np.sqrt(px * px + py * py + pz * pz)
    poly_norm = np.stack([0.5 - px * pinv * 0.5, 0.5 - py * pinv * 0.5, 0.5 + pz * pinv * 0.5, np.ones_like(px)], axis=-1)
    r_poly = np.clip(0.72 + h_poly * 0.08, 0.60, 0.84)
    poly_rough = np.stack([r_poly, r_poly, r_poly, np.ones_like(r_poly)], axis=-1)

    # 2) Acier phosphaté & aluminium Ergal anodisé mat
    v = np.linspace(0.0, 1.0, size, endpoint=False)
    _, vv = np.meshgrid(v, v)
    h_met = rng.normal(0.0, 0.24, (size, size)) + np.sin(2.0 * np.pi * vv * 46.0) * 0.04
    mx = (np.roll(h_met, -1, axis=1) - np.roll(h_met, 1, axis=1)) * 0.40
    my = (np.roll(h_met, -1, axis=0) - np.roll(h_met, 1, axis=0)) * 0.40
    mz = np.ones_like(mx)
    minv = 1.0 / np.sqrt(mx * mx + my * my + mz * mz)
    met_norm = np.stack([0.5 - mx * minv * 0.5, 0.5 - my * minv * 0.5, 0.5 + mz * minv * 0.5, np.ones_like(mx)], axis=-1)

    return {
        "poly_normal": _make_image("BM4_Poly_Normal", poly_norm, "Non-Color"),
        "poly_rough": _make_image("BM4_Poly_Rough", poly_rough, "Non-Color"),
        "metal_normal": _make_image("BM4_Metal_Normal", met_norm, "Non-Color"),
    }


def build_materials(textures: dict[str, Any]) -> dict[str, Any]:
    specs: dict[str, dict[str, Any]] = {
        # Aluminium Ergal anodisé gris-noir satiné Benelli (boîtier & tube tampon)
        "ergal_receiver": {
            "color": (0.044, 0.048, 0.056, 1.0),
            "metallic": 0.85,
            "roughness": 0.38,
            "coat": 0.10,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.16,
        },
        # Acier phosphaté mat sombre (canon 470 mm, tube magasin, rail, mires Ghost Ring)
        "steel_parkerized": {
            "color": (0.032, 0.035, 0.042, 1.0),
            "metallic": 0.88,
            "roughness": 0.40,
            "coat": 0.08,
            "normal_tex": textures["metal_normal"],
            "normal_strength": 0.18,
        },
        # Polymère tactique noir profond Benelli M4 (crosse télescopique & garde-main ergonomique)
        "benelli_polymer": {
            "color": (0.018, 0.020, 0.024, 1.0),
            "metallic": 0.0,
            "roughness": 0.72,
            "coat": 0.04,
            "normal_tex": textures["poly_normal"],
            "normal_strength": 0.20,
            "rough_tex": textures["poly_rough"],
        },
        # Caoutchouc mat (surmoulage poignée pistolet & sabot amortisseur strié)
        "rubber_grip": {
            "color": (0.013, 0.014, 0.017, 1.0),
            "metallic": 0.0,
            "roughness": 0.88,
            "coat": 0.0,
        },
        # Acier traité culasse
        "steel_bolt": {
            "color": (0.28, 0.31, 0.36, 1.0),
            "metallic": 0.92,
            "roughness": 0.24,
            "coat": 0.10,
        },
        # Acier inoxydable / chromé poli (double piston ARGO, tête rotative, planchette élévatrice)
        "steel_chrome": {
            "color": (0.68, 0.71, 0.76, 1.0),
            "metallic": 0.97,
            "roughness": 0.15,
            "coat": 0.16,
        },
        "steel_spring": {
            "color": (0.40, 0.44, 0.50, 1.0),
            "metallic": 0.90,
            "roughness": 0.26,
            "coat": 0.04,
        },
        # Cartouche calibre 12 rouge vif Benelli/Fiocchi + culot haut laiton !
        "shell_red": {
            "color": (0.68, 0.035, 0.030, 1.0),
            "metallic": 0.0,
            "roughness": 0.36,
            "coat": 0.18,
        },
        "brass": {
            "color": (0.72, 0.48, 0.11, 1.0),
            "metallic": 0.94,
            "roughness": 0.22,
            "coat": 0.10,
        },
        # Points tritium blancs sur Ghost Ring & guidon avant
        "sight_white": {
            "color": (0.94, 0.96, 0.98, 1.0),
            "metallic": 0.0,
            "roughness": 0.22,
            "coat": 0.15,
            "emissive": (0.75, 0.85, 0.92, 1.0),
            "emissive_strength": 0.30,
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
        mat = bpy.data.materials.new(name=f"Mat_BM4_{key}")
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

    def picatinny_rail(
        self,
        x_start: float,
        x_end: float,
        y: float,
        z: float = 0.0,
        width: float = 0.044,
        slots: int = 11,
        mat: str | None = "steel_parkerized",
    ) -> None:
        total_len = x_end - x_start
        cx = (x_start + x_end) * 0.5
        step = total_len / max(1, slots)
        tooth_len = step * 0.54
        self.box(total_len, 0.010, width * 0.72, (cx, y + 0.002, z), bevel=0.001, mat=mat)
        for k in range(slots):
            tx = x_start + (k + 0.5) * step
            self.box(tooth_len, 0.008, width, (tx, y + 0.009, z), bevel=0.001, mat=mat)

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
    mat: str = "ergal_receiver",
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


# ==================== SCULPTURE DES 7 COMPOSANTS BENELLI M4 SUPER 90 ====================


def build_bm4_boitier(mats: dict[str, Any], col: Any) -> Any:
    """Boîtier aluminium Ergal profilé Benelli M4, rail Picatinny 11 encoches, hausse Ghost Ring à ailettes + points blancs,
    fenêtre d'éjection calibre 12, planchette élévatrice chromée, pontet & arrêtoir rond."""
    # 1) Boîtier aluminium Ergal profilé à sommet arrondi (X = -0.34 à +0.23, Y = +0.018 à +0.165) -> MANIFOLD !
    rec = MeshBuilder("ergal_receiver", uv_scale=3.8)
    section_yz = [
        (0.018, -0.044),
        (0.118, -0.044),
        (0.145, -0.036),
        (0.162, -0.022),
        (0.166, 0.0),
        (0.162, 0.022),
        (0.145, 0.036),
        (0.118, 0.044),
        (0.018, 0.044),
    ]
    rec.loft_rings(
        [
            [(-0.340, y, z) for y, z in section_yz],
            [(0.235, y, z) for y, z in section_yz],
        ],
        closed_caps=True,
        mat="ergal_receiver",
    )
    obj = rec.to_object("bm4_boitier", mats, col)

    # Découpes MANIFOLD : cavité interne de culasse, grande fenêtre d'éjection calibre 12 droite (+Z) & puits de chargement inférieur !
    apply_boolean_cut_list(
        obj,
        [
            _cut_box(0.540, 0.115, 0.060, (-0.045, 0.092, 0.0), mat="bore_dark"),
            # Grande fenêtre d'éjection calibre 12 droite (+Z)
            _cut_box(0.195, 0.056, 0.056, (0.045, 0.106, 0.036), mat="ergal_receiver"),
            # Puits de chargement inférieur (laisse apparaître la planchette élévatrice chromée !)
            _cut_box(0.215, 0.042, 0.052, (0.055, 0.020, 0.0), mat="bore_dark"),
        ],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Rail Picatinny supérieur, hausse Ghost Ring à ailettes + 2 points blancs, planchette chromée,
    #    pontet polymère + détente + sûreté à bague rouge + bouton d'arrêtoir rond droit !
    det = MeshBuilder("steel_parkerized", uv_scale=4.5)

    # Rail Picatinny 11 encoches au sommet du boîtier (X = -0.20 à +0.18, Y = +0.164)
    det.picatinny_rail(-0.200, 0.185, 0.164, 0.0, width=0.044, slots=11, mat="steel_parkerized")

    # HAUSSE GHOST RING EMBLÉMATIQUE BENELLI M4 (X = -0.280, Y = +0.166..+0.218) !
    # Embase + 2 ailettes protectrices inclinées + anneau dioptre Ghost Ring + 2 points blancs tritium !
    det.box(0.072, 0.018, 0.054, (-0.278, 0.172, 0.0), bevel=0.0025, mat="steel_parkerized")
    for side in (-1.0, 1.0):
        det.profile_xy(
            [(-0.312, 0.175), (-0.244, 0.175), (-0.258, 0.222), (-0.300, 0.222)],
            thickness=0.008,
            z_center=side * 0.026,
            bevel=0.0015,
            mat="steel_parkerized",
        )
        # 2 points blancs tritium sur les côtés de l'œilleton Ghost Ring
        det.cylinder(0.0042, 0.0042, 0.005, 12, "x", (-0.302, 0.204, side * 0.022), mat="sight_white")
    det.hollow_tube(0.0175, 0.0125, 0.022, 24, "x", (-0.280, 0.204, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")

    # Planchette élévatrice inférieure chromée (signature du Benelli M4)
    det.box(0.185, 0.010, 0.042, (0.050, 0.026, 0.0), (0.0, 0.0, 0.05), bevel=0.002, mat="steel_chrome")

    # Pontet tactique Benelli M4 + queue de détente + sûreté transversale à bague rouge + goupille
    det.profile_xy(
        [
            (-0.305, 0.020),
            (-0.285, -0.068),
            (-0.088, -0.068),
            (-0.062, 0.020),
            (-0.078, 0.020),
            (-0.102, -0.054),
            (-0.268, -0.054),
            (-0.288, 0.020),
        ],
        thickness=0.036,
        bevel=0.003,
        mat="benelli_polymer",
    )
    det.profile_xy(
        [(-0.200, 0.022), (-0.178, 0.022), (-0.190, -0.018), (-0.172, -0.046), (-0.188, -0.048), (-0.206, -0.016)],
        thickness=0.015,
        bevel=0.0018,
        mat="steel_parkerized",
    )
    # Bouton de sûreté transversale discret derrière le pontet avec bague rouge
    det.cylinder(0.0075, 0.0075, 0.042, 14, "z", (-0.278, -0.018, 0.0), mat="steel_parkerized")
    det.cylinder(0.0080, 0.0080, 0.005, 14, "z", (-0.278, -0.018, -0.019), mat="safety_red")
    # Bouton rond d'arrêtoir de culasse côté droit (+Z, sous la fenêtre d'éjection)
    det.cylinder(0.013, 0.013, 0.014, 18, "z", (0.115, 0.055, 0.046), mat="steel_parkerized")
    # Goupille de groupe détente
    det.cylinder(0.008, 0.008, 0.094, 14, "z", (-0.135, 0.036, 0.0), mat="steel_parkerized")

    det_obj = det.to_object("__bm4_boitier_det", mats, col)
    return _join_into(obj, [det_obj])


def build_bm4_culasse(mats: dict[str, Any], col: Any) -> Any:
    """Culasse Benelli M4 (transporteur + bielle arrière + célèbre levier d'armement rond moleté M4)."""
    mb = MeshBuilder("steel_bolt", uv_scale=5.0)
    # Corps du transporteur visible par la fenêtre d'éjection (X = -0.18 à +0.10, Y = +0.105)
    mb.box(0.275, 0.058, 0.052, (-0.042, 0.105, 0.0), bevel=0.005, mat="steel_bolt")
    # Bielle arrière articulée s'engageant dans le tube tampon de la crosse (X = -0.44 à -0.17)
    mb.box(0.265, 0.018, 0.022, (-0.305, 0.088, 0.0), (0.0, 0.0, 0.08), bevel=0.002, mat="steel_chrome")
    # CÉLÈBRE LEVIER D'ARMEMENT ROND MOLETÉ BENELLI M4 CÔTÉ DROIT (+Z) !
    mb.cylinder(0.0085, 0.0085, 0.042, 16, "z", (0.022, 0.104, 0.042), mat="steel_parkerized")
    mb.cylinder(0.0155, 0.0145, 0.044, 20, "z", (0.022, 0.104, 0.078), mat="steel_parkerized")
    return mb.to_object("bm4_culasse", mats, col)


def build_bm4_tete_rotative(mats: dict[str, Any], col: Any) -> Any:
    """Tête de verrouillage rotative chromée à 2 gros tenons radiaux + came hélicoïdale + percuteur axial."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    # Corps cylindrique chromé de tête rotative calibre 12 (X = +0.095 à +0.195, Y = +0.112)
    mb.cylinder(0.022, 0.022, 0.092, 26, "x", (0.142, 0.112, 0.0), mat="steel_chrome")
    # 2 GROS TENONS DE VERROUILLAGE RADIAUX OPPOSÉS (signature Benelli Inertia/ARGO !)
    for side in (-1.0, 1.0):
        mb.box(0.032, 0.024, 0.016, (0.168, 0.112, side * 0.026), bevel=0.002, mat="steel_chrome")
    # Griffe d'extracteur latérale + percuteur axial avec ressort
    mb.box(0.052, 0.014, 0.010, (0.155, 0.112, 0.028), bevel=0.0015, mat="steel_parkerized")
    mb.cylinder(0.0045, 0.0045, 0.210, 14, "x", (0.065, 0.112, 0.0), mat="steel_chrome")
    mb.spring(0.0075, 0.0018, 0.095, turns=14.0, axis="x", pos=(0.065, 0.112, 0.0), mat="steel_spring")
    return mb.to_object("bm4_tete_rotative", mats, col)


def build_bm4_canon_argo(mats: dict[str, Any], col: Any) -> Any:
    """Canon lourd calibre 12 (470 mm, âme 18,5 mm), porte-guidon tactique à ailettes + point blanc,
    choke tactique cranté, collier de tube magasin & 2 cylindres parallèles A.R.G.O. soudés sous le canon."""
    mb = MeshBuilder("steel_parkerized", uv_scale=3.8)
    # 1) Canon calibre 12 massif (X = +0.20 à +1.22, axe Y = +0.112, grosse âme 18,5 mm !)
    mb.hollow_tube(0.0275, 0.0195, 1.020, 36, "x", (0.710, 0.112, 0.0), crown=0.004, mat_outer="steel_parkerized", mat_inner="bore_dark")
    # Renfort de chambre arrière & extension
    mb.cylinder(0.0325, 0.0325, 0.145, 32, "x", (0.265, 0.112, 0.0), mat="steel_parkerized")
    # Choke tactique cranté frontal
    mb.hollow_tube(0.0295, 0.0195, 0.044, 32, "x", (1.222, 0.112, 0.0), crown=0.004, mat_outer="ergal_receiver", mat_inner="bore_dark")

    # 2) DOUBLE CYLINDRE PARALLÈLE A.R.G.O. SOUDÉ SOUS LE CANON (X = +0.27 à +0.52, Y = +0.068, Z = ±0.032) !
    for side in (-1.0, 1.0):
        mb.hollow_tube(0.0155, 0.0110, 0.245, 22, "x", (0.395, 0.068, side * 0.032), mat_outer="steel_parkerized", mat_inner="bore_dark")
        # Bouchon frontal vissé de chaque cylindre ARGO
        mb.cylinder(0.016, 0.016, 0.022, 16, "x", (0.520, 0.068, side * 0.032), mat="ergal_receiver")
    # Pont de liaison soudé entre canon et double cylindre ARGO
    mb.box(0.220, 0.032, 0.056, (0.395, 0.088, 0.0), bevel=0.003, mat="steel_parkerized")

    # 3) Collier de soutien canon / tube magasin (X = +0.865)
    mb.box(0.036, 0.062, 0.032, (0.865, 0.084, 0.0), bevel=0.003, mat="steel_parkerized")
    mb.hollow_tube(0.031, 0.026, 0.036, 28, "x", (0.865, 0.056, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")

    # 4) PORTE-GUIDON TACTIQUE BENELLI M4 À AILETTES PROTECTRICES & POINT BLANC TRITIUM (X = +1.135) !
    mb.box(0.068, 0.036, 0.042, (1.135, 0.145, 0.0), bevel=0.003, mat="steel_parkerized")
    for side in (-1.0, 1.0):
        mb.profile_xy(
            [(1.102, 0.155), (1.168, 0.155), (1.158, 0.220), (1.116, 0.220)],
            thickness=0.007,
            z_center=side * 0.020,
            bevel=0.0015,
            mat="steel_parkerized",
        )
    # Lame de guidon centrale + point blanc tritium orienté vers le tireur (-X)
    mb.box(0.018, 0.044, 0.008, (1.138, 0.186, 0.0), bevel=0.001, mat="steel_parkerized")
    mb.cylinder(0.0042, 0.0042, 0.005, 12, "x", (1.128, 0.200, 0.0), mat="sight_white")

    return mb.to_object("bm4_canon_argo", mats, col)


def build_bm4_pistons(mats: dict[str, Any], col: Any) -> Any:
    """Double piston court inoxydable A.R.G.O. (2 soupapes parallèles auto-nettoyantes + segments + ressorts)."""
    mb = MeshBuilder("steel_chrome", uv_scale=6.0)
    for side in (-1.0, 1.0):
        z_p = side * 0.032
        # Tête de piston inox courte à 3 segments d'étanchéité (X = +0.38 à +0.49, Y = +0.068)
        mb.cylinder(0.0102, 0.0102, 0.098, 20, "x", (0.435, 0.068, z_p), mat="steel_chrome")
        for gx in (0.460, 0.470, 0.480):
            mb.cylinder(0.0090, 0.0090, 0.004, 18, "x", (gx, 0.068, z_p), mat="steel_parkerized")
        # Tige-poussoir courte transmettant l'impulsion au transporteur + ressort de rappel
        mb.cylinder(0.0052, 0.0052, 0.145, 14, "x", (0.315, 0.068, z_p), mat="steel_chrome")
        mb.spring(0.0082, 0.0018, 0.115, turns=12.0, axis="x", pos=(0.315, 0.068, z_p), mat="steel_spring")
    return mb.to_object("bm4_pistons", mats, col)


def build_bm4_mag(mats: dict[str, Any], col: Any) -> Any:
    """Tube magasin acier pleine longueur 7 coups (bouchon moleté + 2 cartouches calibre 12 rouge/laiton)
    & célèbre garde-main tactique polymère Benelli M4 à stries de préhension obliques."""
    mb = MeshBuilder("steel_parkerized", uv_scale=4.0)
    # 1) TUBE MAGASIN PLEINE LONGUEUR 7 COUPS CALIBRE 12 (X = +0.22 à +1.15, axe Y = +0.056)
    mb.hollow_tube(0.0255, 0.0210, 0.930, 32, "x", (0.685, 0.056, 0.0), mat_outer="steel_parkerized", mat_inner="bore_dark")
    # Bouchon frontal moleté vissé + anneau de bretelle latéral gauche
    mb.cylinder(0.0285, 0.0275, 0.052, 28, "x", (1.168, 0.056, 0.0), mat="ergal_receiver")
    mb.box(0.018, 0.016, 0.022, (0.895, 0.056, -0.034), bevel=0.002, mat="steel_parkerized")

    # 2) GARDE-MAIN TACTIQUE POLYMÈRE BENELLI M4 GALBÉ (X = +0.235 à +0.760) !
    # Enveloppe organique galbée englobant le tube magasin et les 2 cylindres ARGO + 6 nervures obliques par flanc !
    hg_rings = []
    for x, y_top, y_bot, rz in (
        (0.235, 0.132, 0.016, 0.054),
        (0.380, 0.132, 0.014, 0.058),
        (0.610, 0.128, 0.018, 0.056),
        (0.760, 0.118, 0.024, 0.044),
    ):
        yc = (y_top + y_bot) * 0.5
        ry = (y_top - y_bot) * 0.5
        ring = []
        for s in range(24):
            th = 2.0 * math.pi * s / 24
            ring.append((x, yc + ry * math.cos(th), rz * math.sin(th)))
        hg_rings.append(ring)
    mb.loft_rings(hg_rings, closed_caps=True, mat="benelli_polymer", uv_scale=4.2)

    # 6 stries de préhension obliques caractéristiques de chaque côté du garde-main Benelli M4 !
    for side in (-1.0, 1.0):
        for k in range(6):
            sx = 0.355 + k * 0.062
            mb.box(0.018, 0.044, 0.008, (sx, 0.074, side * 0.057), (0.0, 0.0, -0.35), bevel=0.002, mat="rubber_grip")

    # 3) 2 CARTOUCHES CALIBRE 12/76 ROUGE VIF + CULOT HAUT LAITON visibles à l'entrée arrière du tube en vue éclatée !
    for cx in (0.195, 0.340):
        mb.cylinder(0.0195, 0.0195, 0.032, 20, "x", (cx - 0.042, 0.056, 0.0), mat="brass")
        mb.cylinder(0.0192, 0.0192, 0.088, 20, "x", (cx + 0.016, 0.056, 0.0), mat="shell_red")

    return mb.to_object("bm4_mag", mats, col)


def build_bm4_crosse(mats: dict[str, Any], col: Any) -> Any:
    """Crosse télescopique tactique emblématique Benelli M4/M1014 : poignée pistolet caoutchoutée, tube tampon apparent,
    crosse coulissante 3 positions à bouton inférieur, fente bretelle MANIFOLD et sabot caoutchouc strié."""
    # 1) Corps principal de la crosse télescopique Benelli M4 (X = -1.03 à -0.58) -> découpe fente bretelle MANIFOLD !
    butt = MeshBuilder("benelli_polymer", uv_scale=3.8)
    butt.profile_xy(
        [
            (-1.020, 0.098),
            (-0.625, 0.110),
            (-0.585, 0.092),
            (-0.585, 0.020),
            (-0.665, -0.008),
            (-0.755, -0.052),
            (-0.985, -0.155),
            (-1.020, -0.155),
        ],
        thickness=0.072,
        bevel=0.010,
        segments=2,
        mat="benelli_polymer",
    )
    obj_butt = butt.to_object("bm4_crosse", mats, col)

    # Découpe MANIFOLD : fente de bretelle rectangulaire traversante caractéristique de la crosse M1014 !
    apply_boolean_cut_list(
        obj_butt,
        [_cut_box(0.028, 0.088, 0.110, (-0.955, -0.045, 0.0), mat="benelli_polymer")],
        mats,
        col,
        solver="MANIFOLD",
    )

    # 2) Poignée pistolet caoutchoutée, tube tampon métallique apparent à 3 crans, bouton de verrouillage M1014 & sabot !
    det = MeshBuilder("benelli_polymer", uv_scale=4.5)

    # Tube tampon cylindrique apparent sortant de la poignée (X = -0.70 à -0.33, axe Y = +0.068) — signature visuelle M4 !
    det.cylinder(0.025, 0.025, 0.375, 24, "x", (-0.515, 0.068, 0.0), mat="ergal_receiver")
    # Rail inférieur de crans de réglage 3 positions sous le tube tampon
    det.box(0.285, 0.016, 0.022, (-0.545, 0.042, 0.0), bevel=0.002, mat="steel_parkerized")

    # POIGNÉE PISTOLET CAOUTCHOUTÉE ERGONOMIQUE & COL DE CYGNE GALBÉ BENELLI M4 (raccord fluide au boîtier !)
    det.profile_xy(
        [
            (-0.340, 0.142),
            (-0.382, 0.125),
            (-0.422, 0.095),
            (-0.448, 0.045),
            (-0.495, -0.205),
            (-0.435, -0.228),
            (-0.392, -0.215),
            (-0.358, -0.050),
            (-0.340, 0.022),
        ],
        thickness=0.068,
        bevel=0.015,
        segments=3,
        mat="rubber_grip",
    )

    # Bouton poussoir de déverrouillage télescopique incliné sous le nez de la crosse M1014 (X = -0.66, Y = -0.012)
    det.box(0.072, 0.032, 0.054, (-0.665, -0.010, 0.0), (0.0, 0.0, 0.25), bevel=0.005, mat="rubber_grip")
    det.cylinder(0.011, 0.011, 0.064, 14, "z", (-0.655, -0.005, 0.0), mat="steel_parkerized")

    # Sabot amortisseur caoutchouc strié épais à l'arrière (X = -1.045, Y = -0.030)
    det.box(0.042, 0.262, 0.076, (-1.036, -0.028, 0.0), bevel=0.009, segments=2, mat="rubber_grip")
    for k in range(7):
        ry = -0.125 + k * 0.032
        det.box(0.010, 0.012, 0.064, (-1.056, ry, 0.0), bevel=0.0015, mat="benelli_polymer")

    det_obj = det.to_object("__bm4_crosse_det", mats, col)
    return _join_into(obj_butt, [det_obj])


BUILDERS = {
    "bm4_boitier": build_bm4_boitier,
    "bm4_culasse": build_bm4_culasse,
    "bm4_tete_rotative": build_bm4_tete_rotative,
    "bm4_canon_argo": build_bm4_canon_argo,
    "bm4_pistons": build_bm4_pistons,
    "bm4_mag": build_bm4_mag,
    "bm4_crosse": build_bm4_crosse,
}


# ==================== RENDUS STUDIO D'INSPECTION ====================


def render_inspection_views(render_dir: Path, col: Any) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 820
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("BM4StudioWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.018, 0.024, 0.034, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    scene.world = world

    lights_spec = [
        ("KeyLight", (2.5, -3.4, 2.6), (54, 0, 38), 490.0, 2.6, (1.0, 0.98, 0.94)),
        ("FillLight", (-2.6, -2.4, 1.4), (68, 0, -48), 220.0, 3.0, (0.80, 0.88, 1.0)),
        ("RimLight", (-0.9, 3.2, 2.2), (122, 0, -158), 360.0, 2.0, (0.76, 0.90, 1.0)),
        ("BottomBounce", (0.1, -0.5, -2.2), (165, 0, 0), 85.0, 3.0, (0.88, 0.90, 0.95)),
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

    # 1) Vue 3/4 Droit complète (crosse télescopique M1014, tube tampon, rail Picatinny + Ghost Ring, levier M4, garde-main, tube 7 coups, guidon)
    aim_and_render("bm4_hd_right.png", (0.55, 0.30, 4.15), (0.08, 0.04, 0.0), frame=1)
    # 2) Vue 3/4 Gauche complète
    aim_and_render("bm4_hd_left.png", (-0.55, 0.30, -4.15), (0.08, 0.04, 0.0), frame=1)
    # 3) Gros plan 3/4 avant-droit (fenêtre éjection, culasse & levier rond M4, rail Picatinny, Ghost Ring, garde-main strié & guidon)
    aim_and_render("bm4_hd_detail.png", (0.95, 0.42, 1.55), (0.02, 0.10, 0.0), frame=1)
    # 4) Vue éclatée complète (frame 40 : 7 pièces incluant double piston inox ARGO, tête rotative 2 tenons, cartouches calibre 12 rouges & crosse M1014)
    aim_and_render("bm4_hd_exploded.png", (0.75, 0.42, 6.20), (0.12, 0.04, 0.0), frame=40)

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
    arme = next((a for a in catalogue["armes"] if a["identifiant"] == "benelli-m4"), None)
    if not arme:
        raise RuntimeError("Arme 'benelli-m4' introuvable dans catalogue.generated.json")

    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.name = "Explode"
    scene.frame_start = 1
    scene.frame_end = 40
    scene.frame_set(1)

    col = bpy.data.collections.new("Armurerie3D_benelli-m4")
    scene.collection.children.link(col)

    ld = bpy.data.lights.new(name="StudioKey", type="AREA")
    ld.energy = 280.0
    ld.size = 2.6
    lo = bpy.data.objects.new(name="StudioKey", object_data=ld)
    lo.location = (2.5, -3.0, 2.6)
    lo.rotation_euler = (math.radians(48), 0.0, math.radians(38))
    col.objects.link(lo)

    textures = generate_pbr_textures()
    mats = build_materials(textures)

    root_empty = bpy.data.objects.new("weapon_benelli-m4", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.06
    root_empty["weaponId"] = "benelli-m4"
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
    print(f"[BENELLI M4 HD] Sauvegardé : {BLEND_PATH} + {GLB_PATH} ({size_kb:.1f} Ko, {total_tris} triangles)")

    if render_dir:
        render_inspection_views(render_dir, col)
        print(f"[BENELLI M4 HD] 4 rendus d'inspection générés dans {render_dir}")


if __name__ == "__main__":
    main()
