"""ORNA Cage Check — penilaian otomatis caging & rigging Roblox Layered Clothing.

Jalankan (butuh modul bpy):
    python analyzer/analyze.py input/baju.fbx --out site/data
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from poses import POSES  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R15 = ["LowerTorso", "UpperTorso", "Head",
       "LeftUpperArm", "LeftLowerArm", "LeftHand",
       "RightUpperArm", "RightLowerArm", "RightHand",
       "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
       "RightUpperLeg", "RightLowerLeg", "RightFoot"]
R15_PARENT = {"UpperTorso": "LowerTorso", "Head": "UpperTorso",
              "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
              "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
              "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
              "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg"}
ATTACHMENTS = ["BodyBack", "BodyFront", "FaceCenter", "FaceFront", "Hair", "Hat", "LeftCollar",
               "LeftFoot", "LeftGrip", "LeftShoulder", "Neck", "RightCollar", "RightFoot",
               "RightGrip", "RightShoulder", "Root", "WaistBack", "WaistCenter", "WaistFront"]
TRI_LIMIT = 4000
FPS = 24
HOLD, MOVE = 8, 16  # frame tahan & transisi per pose di animasi viewer


# ---------------------------------------------------------------- util blender
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load(path):
    reset()
    if path.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)


def world_mesh(obj, evaluated=True):
    """Kembalikan (verts Nx3 world, polys list, loops_uv) dari mesh (opsional ter-deform)."""
    dg = bpy.context.evaluated_depsgraph_get()
    src = obj.evaluated_get(dg) if evaluated else obj
    me = src.to_mesh()
    mw = np.array(src.matrix_world)
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    polys = [tuple(p.vertices) for p in me.polygons]
    uv = None
    if me.uv_layers:
        uv = np.empty(len(me.loops) * 2)
        me.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
    src.to_mesh_clear()
    return co, polys, uv


def edges_of(polys):
    s = set()
    for p in polys:
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            s.add((a, b) if a < b else (b, a))
    return np.array(sorted(s), dtype=np.int64)


def open_edges(v, polys):
    """Jumlah edge terbuka (hanya 1 face) setelah vertex digabung per posisi = tepi lubang."""
    key, remap = {}, []
    for x in np.round(v, 4):
        remap.append(key.setdefault(tuple(x), len(key)))
    cnt = {}
    for p in polys:
        for i in range(len(p)):
            a, b = remap[p[i]], remap[p[(i + 1) % len(p)]]
            e = (a, b) if a < b else (b, a)
            cnt[e] = cnt.get(e, 0) + 1
    return sum(1 for c in cnt.values() if c == 1)


def tris_of(polys):
    t = []
    for p in polys:
        for i in range(1, len(p) - 1):
            t.append((p[0], p[i], p[i + 1]))
    return np.array(t, dtype=np.int64)


def tri_area(v, t):
    return 0.5 * np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1)


def vertex_normals(v, polys):
    n = np.zeros_like(v)
    t = tris_of(polys)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    for k in range(3):
        np.add.at(n, t[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    ln[ln == 0] = 1
    return n / ln


def signed_dist(points, verts, polys, lateral_cos=0.0):
    """Jarak bertanda titik ke permukaan (positif = di sisi normal / luar).
    lateral_cos>0: titik yang arahnya terlalu menyamping dari normal ditandai NaN
    (misal di ujung lengan baju yang terbuka)."""
    bvh = BVHTree.FromPolygons([Vector(x) for x in verts], polys, all_triangles=False)
    out = np.empty(len(points))
    for i, p in enumerate(points):
        loc, nor, idx, d = bvh.find_nearest(Vector(p))
        if loc is None:
            out[i] = np.nan
            continue
        dv = Vector(p) - loc
        s = dv.dot(nor)
        if lateral_cos > 0 and d > 1e-6 and abs(s) / d < lateral_cos:
            out[i] = np.nan
        else:
            out[i] = math.copysign(d, s) if d > 1e-9 else 0.0
    return out


def ray_cover(points, normals, verts, polys, out_dist=0.6, in_dist=0.35):
    """Untuk tiap titik badan: (tertutup, tembus).
    tertutup = sinar ke luar (arah normal badan) kena baju dalam out_dist.
    tembus   = tidak tertutup, tapi sinar ke dalam kena baju dalam in_dist (baju ada di bawah kulit)."""
    bvh = BVHTree.FromPolygons([Vector(x) for x in verts], polys, all_triangles=False)
    cov = np.zeros(len(points), bool)
    poke = np.zeros(len(points), bool)
    for i, (p, n) in enumerate(zip(points, normals)):
        o, d = Vector(p), Vector(n)
        hit = bvh.ray_cast(o - d * 0.005, d, out_dist)[0]
        if hit is not None:
            cov[i] = True
        else:
            back = bvh.ray_cast(o + d * 0.005, -d, in_dist)[0]
            poke[i] = back is not None
    return cov, poke


def nearest_index(points, verts):
    from mathutils.kdtree import KDTree
    kd = KDTree(len(verts))
    for i, v in enumerate(verts):
        kd.insert(Vector(v), i)
    kd.balance()
    return np.array([kd.find(Vector(p))[1] for p in points]), np.array([kd.find(Vector(p))[2] for p in points])


# ---------------------------------------------------------------- referensi
def load_template(path):
    load(path)
    out = {}
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        key = "inner" if o.name.endswith("_InnerCage") else "outer" if o.name.endswith("_OuterCage") else None
        if key:
            v, p, uv = world_mesh(o, evaluated=False)
            out[key] = {"v": v, "p": p, "uv": uv}
    return out


def load_body(path):
    """Badan mannequin: dict part->verts (studs, world) + polys."""
    load(path)
    parts = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.endswith("_Geo"):
            continue
        part = o.name[:-4]
        if part not in R15:
            continue
        v, p, _ = world_mesh(o, evaluated=False)
        parts[part] = (v, p)
    return parts


def build_test_body(template, body_parts, smooth_iters=4):
    """InnerCage template + weight otomatis: label bagian badan dari mannequin terdekat,
    lalu dihaluskan di sambungan antar bagian."""
    v, p = template["inner"]["v"], template["inner"]["p"]
    allv = np.vstack([bv for bv, _ in body_parts.values()])
    labels = np.concatenate([[k] * len(bv) for k, (bv, _) in body_parts.items()])
    idx, _ = nearest_index(v, allv)
    lab = labels[idx]
    W = {b: (lab == b).astype(float) for b in R15}
    E = edges_of(p)
    for _ in range(smooth_iters):
        for b in R15:
            w = W[b]
            acc = np.zeros_like(w)
            cnt = np.zeros_like(w)
            np.add.at(acc, E[:, 0], w[E[:, 1]])
            np.add.at(acc, E[:, 1], w[E[:, 0]])
            np.add.at(cnt, E[:, 0], 1)
            np.add.at(cnt, E[:, 1], 1)
            W[b] = 0.5 * w + 0.5 * acc / np.maximum(cnt, 1)
    tot = sum(W.values())
    tot[tot == 0] = 1
    return {"v": v, "p": p, "w": {b: W[b] / tot for b in R15}}


# ---------------------------------------------------------------- scoring
def lin(value, good, bad):
    """1.0 bila value <= good, 0.0 bila >= bad (atau kebalikannya bila good > bad)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0.0
    if good == bad:
        return 1.0 if value == good else 0.0
    t = (value - good) / (bad - good)
    return float(min(1.0, max(0.0, 1.0 - t)))


def check(cid, label, value, good, bad, unit="", weight=1.0, hint="", fmt=None):
    s = lin(value, good, bad)
    status = "pass" if s >= 0.85 else "warn" if s >= 0.4 else "fail"
    if fmt is None:
        disp = value if isinstance(value, (int, str)) else (round(value, 3) if value is not None else None)
    else:
        disp = fmt
    return {"id": cid, "label": label, "value": disp, "unit": unit, "score": round(s, 3),
            "status": status, "weight": weight, "hint": hint if status != "pass" else ""}


def bool_check(cid, label, ok, weight=1.0, hint="", value=None):
    return {"id": cid, "label": label, "value": value if value is not None else ("ya" if ok else "tidak"),
            "unit": "", "score": 1.0 if ok else 0.0, "status": "pass" if ok else "fail",
            "weight": weight, "hint": "" if ok else hint}


def cat_score(checks):
    w = sum(c["weight"] for c in checks) or 1
    return round(100 * sum(c["score"] * c["weight"] for c in checks) / w, 1)


def grade(score):
    return "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 65 else "D" if score >= 50 else "E"


# ---------------------------------------------------------------- pose engine
class Rig:
    def __init__(self, arm, factor):
        self.arm = arm
        mw = arm.matrix_world
        self.A = mw.to_3x3().normalized()
        self.Ainv = self.A.inverted()
        self.studs_per_unit = mw.to_scale()[0] * factor
        self.U = Vector((0, 0, 1))
        self.F = Vector((0, -1, 0))
        bf, bb = bpy.data.objects.get("BodyFront_Att"), bpy.data.objects.get("BodyBack_Att")
        if bf and bb:
            f = bf.matrix_world.translation - bb.matrix_world.translation
            f.z = 0
            if f.length > 1e-9:
                self.F = f.normalized()
        self.L = self.U.cross(self.F).normalized()
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"

    def _axis(self, bone, op):
        name = bone.name
        is_limb = any(k in name for k in ("Arm", "Hand", "Leg", "Foot"))
        d = -self.U if is_limb else self.U
        side = self.L if name.startswith("Left") else (-self.L if name.startswith("Right") else self.L)
        if op == "fwd":
            ax = d.cross(self.F)
        elif op == "out":
            ax = d.cross(side)
        elif op == "twist":
            ax = self.U.copy()
        elif op == "side":
            ax = d.cross(self.L) if not is_limb else (-d).cross(self.L)
        else:
            raise ValueError(op)
        return (self.Ainv @ ax.normalized()).normalized()

    def apply(self, pose_ops, extra=None):
        arm = self.arm
        G = {}
        bones = [b for b in arm.data.bones]
        order = []

        def visit(b):
            order.append(b)
            for c in b.children:
                visit(c)
        for b in bones:
            if b.parent is None:
                visit(b)
        for b in order:
            head = b.head_local
            R = Matrix.Identity(4)
            for op, deg in pose_ops.get(b.name, []):
                R = Matrix.Rotation(math.radians(deg), 4, self._axis(b, op)) @ R
            local = Matrix.Translation(head) @ R @ Matrix.Translation(-head)
            if b.name in ("LowerTorso",) and extra and extra.get("up"):
                local = Matrix.Translation(self.Ainv @ (self.U * (extra["up"] / self.studs_per_unit))) @ local
            G[b.name] = (G[b.parent.name] if b.parent else Matrix.Identity(4)) @ local
        for b in order:
            pb = arm.pose.bones[b.name]
            Mp = G[b.name] @ b.matrix_local
            if b.parent:
                Mpp = G[b.parent.name] @ b.parent.matrix_local
                rel = b.parent.matrix_local.inverted() @ b.matrix_local
                basis = rel.inverted() @ Mpp.inverted() @ Mp
            else:
                basis = b.matrix_local.inverted() @ Mp
            pb.matrix_basis = basis
        bpy.context.view_layer.update()

    def rest(self):
        for pb in self.arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()


# ---------------------------------------------------------------- analisis
def analyze(path, out_dir, template, body_parts, test_body):
    name = os.path.splitext(os.path.basename(path))[0]
    load(path)
    objs = list(bpy.data.objects)
    arm = next((o for o in objs if o.type == "ARMATURE"), None)
    inner = next((o for o in objs if o.type == "MESH" and o.name.endswith("_InnerCage")), None)
    outer = next((o for o in objs if o.type == "MESH" and o.name.endswith("_OuterCage")), None)
    atts = [o for o in objs if o.type == "MESH" and o.name.endswith("_Att")]
    cloth_cands = [o for o in objs if o.type == "MESH" and o not in (inner, outer) and o not in atts]
    cloth = max(cloth_cands, key=lambda o: len(o.data.vertices)) if cloth_cands else None
    issues = []

    # skala ke studs (pakai tinggi inner cage vs template)
    factor = 1.0
    if inner is not None:
        iv, _, _ = world_mesh(inner, evaluated=False)
        h = np.ptp(iv[:, 2])
        factor = float(np.ptp(template["inner"]["v"][:, 2]) / h) if h > 0 else 1.0

    # ---------------- STRUKTUR
    S = []
    S.append(bool_check("has_mesh", "Mesh baju ada", cloth is not None, 3, "Mesh baju tidak ditemukan."))
    S.append(bool_check("has_arm", "Armature R15 ada", arm is not None, 3, "Armature tidak ditemukan."))
    S.append(bool_check("has_cages", "InnerCage & OuterCage ada", inner is not None and outer is not None, 3,
                        "Butuh objek <Nama>_InnerCage dan <Nama>_OuterCage."))
    if cloth and inner and outer:
        base = cloth.name
        ok = inner.name == f"{base}_InnerCage" and outer.name == f"{base}_OuterCage"
        S.append(bool_check("naming", "Nama cage = nama mesh", ok, 1,
                            f"Ganti nama cage jadi {base}_InnerCage / {base}_OuterCage.",
                            value=f"{inner.name}, {outer.name}"))
    bone_names = [b.name for b in arm.data.bones] if arm else []
    missing = [b for b in R15 if b not in bone_names]
    S.append(check("r15_bones", "Bone R15 lengkap", len(missing), 0, 1, "hilang", 2,
                   "Bone hilang: " + ", ".join(missing), fmt=f"{15 - len(missing)}/15"))
    extra = [b for b in bone_names if b not in R15 + ["Root", "HumanoidRootNode"]]
    S.append(check("extra_bones", "Bone tambahan (_end/leaf)", len(extra), 0, 12, "bone", 0.5,
                   "Matikan 'Add Leaf Bones' saat export FBX dari Blender: " + ", ".join(extra[:6])))
    att_names = {o.name[:-4] for o in atts}
    miss_att = [a for a in ATTACHMENTS if a not in att_names]
    S.append(check("attachments", "Attachment (_Att) lengkap", len(miss_att), 0, 6, "hilang", 1,
                   "Attachment hilang: " + ", ".join(miss_att), fmt=f"{len(ATTACHMENTS) - len(miss_att)}/{len(ATTACHMENTS)}"))
    tri = 0
    if cloth:
        cloth.data.calc_loop_triangles()
        tri = len(cloth.data.loop_triangles)
        if tri > TRI_LIMIT:
            S.append(bool_check("tris", "Jumlah segitiga (maks 4000)", False, 2,
                                "Roblox menolak layered clothing > 4000 segitiga — kurangi (Decimate).", value=tri))
        else:
            S.append(check("tris", "Jumlah segitiga (maks 4000)", tri, 3900, 4150, "tris", 2,
                           "Mepet batas 4000 segitiga; sisakan ruang agar aman saat upload."))
        sc = cloth.scale
        unapplied = abs(sc[0] - 1) > 1e-3 or abs(sc[1] - 1) > 1e-3 or abs(sc[2] - 1) > 1e-3
        S.append(bool_check("scale", "Transform mesh sudah di-apply", not unapplied, 0.5,
                            "Ctrl+A > All Transforms pada mesh baju sebelum export.",
                            value=f"scale {sc[0]:.3f}"))
        S.append(bool_check("uv", "Mesh punya UV", len(cloth.data.uv_layers) > 0, 1, "Mesh baju belum punya UV."))
        S.append(check("materials", "Jumlah material", len(cloth.data.materials), 1, 3, "", 0.5,
                       "Roblox hanya pakai 1 material/tekstur per mesh."))

    report = {"name": name, "file": os.path.basename(path), "analyzed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "objects": {"mesh": cloth.name if cloth else None, "armature": arm.name if arm else None,
                          "inner_cage": inner.name if inner else None, "outer_cage": outer.name if outer else None},
              "stats": {"tris": tri, "verts": len(cloth.data.vertices) if cloth else 0,
                        "bones": len(bone_names), "studs_factor": round(factor, 4)}}

    if not (cloth and arm and inner and outer):
        cats = {"struktur": {"label": "Struktur", "score": cat_score(S), "checks": S}}
        report.update({"score": round(cats["struktur"]["score"] * 0.3, 1), "grade": "E", "categories": cats, "poses": []})
        report["grade"] = grade(report["score"])
        return report

    # ---------------- data geometri (studs)
    cv, cp, _ = world_mesh(cloth)  # rest (armature di pose rest)
    cv *= factor
    iv, ip, iuv = world_mesh(inner, evaluated=False)
    ov, op_, ouv = world_mesh(outer, evaluated=False)
    iv *= factor
    ov *= factor
    tin, tout = template["inner"], template["outer"]

    # ---------------- CAGE
    C = []
    nverts_ok = len(iv) == len(tin["v"]) and len(ov) == len(tout["v"])
    C.append(bool_check("cage_vcount", "Jumlah vertex cage = template", nverts_ok, 3,
                        "Jangan tambah/hapus vertex cage — pakai cage template Roblox.",
                        value=f"inner {len(iv)}, outer {len(ov)} (template {len(tin['v'])})"))
    topo_ok = nverts_ok and ip == tin["p"] and op_ == tout["p"]
    C.append(bool_check("cage_topo", "Topologi cage = template", topo_ok, 2,
                        "Urutan face/vertex cage berubah; pakai ulang cage template lalu geser vertexnya saja."))
    if topo_ok and iuv is not None and tin["uv"] is not None and len(iuv) == len(tin["uv"]):
        duv = max(float(np.abs(iuv - tin["uv"]).max()), float(np.abs(ouv - tout["uv"]).max()))
        C.append(check("cage_uv", "UV cage tidak diubah", duv, 0.001, 0.05, "selisih", 3,
                       "UV cage wajib sama dengan template; jangan unwrap/edit UV cage."))
    if nverts_ok:
        dev = np.linalg.norm(iv - tin["v"], axis=1)
        C.append(check("inner_dev", "Inner cage dekat template (rata2)", float(dev.mean()), 0.02, 0.15, "studs", 1,
                       "Inner cage banyak digeser dari template; inner cage seharusnya menempel ke badan mannequin."))
        # outer harus di luar inner
        n_in = vertex_normals(iv, ip)
        off = np.einsum("ij,ij->i", ov - iv, n_in)
        neg = float((off < -0.005).mean() * 100)
        C.append(check("outer_vs_inner", "OuterCage di luar InnerCage", neg, 0.5, 8, "% vertex terbalik", 3,
                       "Ada vertex OuterCage yang masuk ke dalam InnerCage → baju bisa ketarik ke dalam badan."))
        # vertex outer cage yang tidak digeser sama sekali padahal ada baju di dekatnya
        moved = np.linalg.norm(ov - iv, axis=1)
        report["stats"]["outer_offset_max"] = round(float(moved.max()), 3)
        report["stats"]["outer_offset_mean"] = round(float(moved[moved > 0.005].mean()) if (moved > 0.005).any() else 0.0, 3)
    # baju di antara cage
    so = signed_dist(cv, ov, op_, lateral_cos=0.3)
    si = signed_dist(cv, iv, ip, lateral_cos=0.3)
    out_pct = float(np.nanmean(so > 0.02) * 100) if np.isfinite(so).any() else 0.0
    in_pct = float(np.nanmean(si < -0.02) * 100) if np.isfinite(si).any() else 0.0
    C.append(check("cloth_in_outer", "Mesh baju di dalam OuterCage", out_pct, 2, 20, "% vertex keluar", 3,
                   "Bagian baju keluar dari OuterCage → di Roblox lapisan baju di atasnya akan tembus/terdorong."))
    C.append(check("cloth_out_inner", "Mesh baju di luar InnerCage", in_pct, 1, 10, "% vertex masuk", 3,
                   "Bagian baju masuk ke dalam InnerCage (badan) → akan tembus/bolong saat dipakai."))
    tg = tris_of(ip)
    deg_c = int((tri_area(ov, tris_of(op_)) < 1e-7).sum() + (tri_area(iv, tg) < 1e-7).sum())
    holes_t = open_edges(tin["v"], tin["p"]) + open_edges(tout["v"], tout["p"])
    holes_f = open_edges(iv, ip) + open_edges(ov, op_)
    report["stats"]["cage_open_edges"] = holes_f
    report["stats"]["cage_open_edges_template"] = holes_t
    C.append(check("cage_holes", "Lubang cage baru (dibanding template)", max(0, holes_f - holes_t), 0, 12, "edge", 2,
                   "Cage punya tepi terbuka/lubang yang tidak ada di template (vertex terpisah atau face terhapus).",
                   fmt=f"{max(0, holes_f - holes_t)} (tepi terbuka {holes_f}, template {holes_t})"))
    C.append(check("cage_degenerate", "Face cage rusak (luas 0)", deg_c, 0, 10, "face", 1,
                   "Ada face cage yang kolaps (vertex bertumpuk)."))

    # ---------------- RIG / SKIN
    Rk = []
    vg_names = {g.index: g.name for g in cloth.vertex_groups}
    nb = len(cloth.data.vertices)
    infl = np.zeros(nb, dtype=int)
    wsum = np.zeros(nb)
    dom = np.empty(nb, dtype=object)
    bone_set = set(bone_names)
    bad_bone_w = 0
    W = {}
    for v in cloth.data.vertices:
        best, bw = None, 0
        for g in v.groups:
            gname = vg_names.get(g.group)
            if g.weight <= 1e-4 or gname not in bone_set:
                continue
            infl[v.index] += 1
            wsum[v.index] += g.weight
            W.setdefault(gname, np.zeros(nb))[v.index] = g.weight
            if gname not in R15:
                bad_bone_w += 1
            if g.weight > bw:
                best, bw = gname, g.weight
        dom[v.index] = best
    unweighted = int((wsum <= 1e-4).sum())
    Rk.append(check("unweighted", "Vertex tanpa weight", unweighted, 0, 20, "vertex", 3,
                    "Vertex tanpa weight akan diam di tempat saat avatar bergerak (melar/bolong)."))
    over4 = int((infl > 4).sum())
    Rk.append(check("max_influence", "Maks 4 bone per vertex", over4, 0, 50, "vertex >4", 2,
                    "Roblox hanya pakai 4 influence; Weights > Limit Total (4) lalu Normalize All."))
    nonnorm = float((np.abs(wsum[wsum > 1e-4] - 1) > 0.02).mean() * 100) if (wsum > 1e-4).any() else 100.0
    Rk.append(check("normalized", "Weight ter-normalisasi", nonnorm, 5, 60, "% vertex", 0.5,
                    "Total weight per vertex sebaiknya 1.0 (Weight Paint > Weights > Normalize All). Roblox/Blender menormalisasi otomatis, tapi weight yang sangat kecil bikin hasil tidak terduga."))
    Rk.append(check("bad_bones", "Weight ke bone non-R15", bad_bone_w, 0, 30, "vertex", 1,
                    "Ada weight ke Root/HumanoidRootNode/_end — pindahkan ke bone R15."))
    # kesesuaian area: bone dominan vs bagian badan terdekat
    allv = np.vstack([v for v, _ in body_parts.values()])
    labels = np.concatenate([[k] * len(v) for k, (v, _) in body_parts.items()])
    nidx, ndist = nearest_index(cv, allv)
    near_part = labels[nidx]
    mism = []
    for i in range(nb):
        d, e = dom[i], near_part[i]
        if d is None:
            continue
        ok = d == e or R15_PARENT.get(e) == d or R15_PARENT.get(d) == e
        if not ok:
            mism.append(i)
    mism_pct = len(mism) / nb * 100
    Rk.append(check("region", "Weight sesuai bagian badan", mism_pct, 2, 15, "% vertex salah area", 3,
                    "Ada vertex yang ikut bone yang jauh (mis. paha kiri ikut kaki kanan) → ketarik saat gerak."))
    # kehalusan weight antar vertex bertetangga
    E = edges_of(cp)
    jumps = np.zeros(len(E))
    for wv in W.values():
        jumps = np.maximum(jumps, np.abs(wv[E[:, 0]] - wv[E[:, 1]]))
    rough = float((jumps > 0.6).mean() * 100)
    Rk.append(check("smooth", "Weight halus di sambungan", rough, 3, 15, "% edge loncat", 2,
                    "Weight loncat tajam antar vertex bertetangga → lipatan keras/ketarik di siku, lutut, pinggul. Pakai Smooth weight."))

    # ---------------- TES GERAK
    rig = Rig(arm, factor)
    # badan uji = InnerCage template yang di-skin ke armature baju (bentuk badan standar Roblox)
    me = bpy.data.meshes.new("Body")
    me.from_pydata((test_body["v"] / factor).tolist(), [], test_body["p"])
    me.update()
    body = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(body)
    for bname, w in test_body["w"].items():
        if bname not in bone_set:
            continue
        vg = body.vertex_groups.new(name=bname)
        for i in np.nonzero(w > 1e-3)[0]:
            vg.add([int(i)], float(w[i]), "REPLACE")
    mod = body.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    sub = body.modifiers.new("Sampling", "SUBSURF")  # sampling badan lebih rapat
    sub.subdivision_type = "SIMPLE"
    sub.levels = sub.render_levels = 1
    bpy.context.view_layer.update()

    rig.rest()
    bv0, bp, _ = world_mesh(body)
    bv0 *= factor
    cv0 = cv
    # titik badan yang tertutup baju saat diam
    cover, rest_poke = ray_cover(bv0, vertex_normals(bv0, bp), cv0, cp)
    cover = cover | rest_poke
    T = tris_of(cp)
    a0 = tri_area(cv0, T)
    l0 = np.linalg.norm(cv0[E[:, 0]] - cv0[E[:, 1]], axis=1)
    heat = np.zeros(nb)
    poke_to_cloth, _ = nearest_index(bv0, cv0)

    def frame_metrics(bv, cvp):
        _, pk = ray_cover(bv, vertex_normals(bv, bp), cvp, cp)
        poke = cover & pk
        sunk_sd = signed_dist(cvp, bv, bp)
        sunk = np.isfinite(sunk_sd) & (sunk_sd < -0.03)
        l1 = np.linalg.norm(cvp[E[:, 0]] - cvp[E[:, 1]], axis=1)
        ratio = l1 / np.maximum(l0, 1e-9)
        a1 = tri_area(cvp, T)
        ar = a1 / np.maximum(a0, 1e-12)
        return poke, sunk, ratio, ar

    poses_out = []
    for pid, label, ops, extra in [("rest", "Pose template", {}, {})] + POSES:
        rig.apply(ops, extra)
        bv, _, _ = world_mesh(body)
        cvp, _, _ = world_mesh(cloth)
        bv *= factor
        cvp *= factor
        poke, sunk, ratio, ar = frame_metrics(bv, cvp)
        poke_pct = float(poke.sum() / max(cover.sum(), 1) * 100)
        sunk_pct = float(sunk.mean() * 100)
        stretch_pct = float(((ratio > 1.35) | (ratio < 0.7)).mean() * 100)
        collapse_pct = float((ar < 0.2).mean() * 100)
        sc = 100 * (0.4 * lin(poke_pct, 1, 12) + 0.25 * lin(sunk_pct, 1, 10)
                    + 0.25 * lin(stretch_pct, 1, 8) + 0.1 * lin(collapse_pct, 0.2, 3))
        poses_out.append({"id": pid, "label": label, "poke_pct": round(poke_pct, 2), "sunk_pct": round(sunk_pct, 2),
                          "stretch_pct": round(stretch_pct, 2), "max_stretch": round(float(ratio.max()), 2),
                          "collapse_pct": round(collapse_pct, 2), "score": round(sc, 1)})
        # heat per vertex baju
        h = np.zeros(nb)
        np.maximum.at(h, poke_to_cloth[poke], 1.0)
        h = np.maximum(h, sunk.astype(float) * 0.9)
        dev = np.clip((np.abs(np.log(np.maximum(ratio, 1e-6))) - math.log(1.2)) / (math.log(1.8) - math.log(1.2)), 0, 1)
        np.maximum.at(h, E[:, 0], dev * 0.8)
        np.maximum.at(h, E[:, 1], dev * 0.8)
        heat = np.maximum(heat, h)
    rig.rest()

    moving = [p for p in poses_out if p["id"] != "rest"]
    M = []
    rest = poses_out[0]
    M.append(check("rest_clip", "Tembus di pose diam", rest["poke_pct"], 0.5, 6, "% area badan", 2,
                   "Badan mannequin sudah tembus keluar baju walau tidak bergerak."))
    M.append(check("poke_avg", "Badan tembus saat gerak (rata2)", float(np.mean([p["poke_pct"] for p in moving])),
                   2, 12, "%", 3, "Badan menembus baju saat bergerak; tambah jarak baju dari badan atau perbaiki weight di area merah."))
    worst = max(moving, key=lambda p: p["poke_pct"])
    M.append(check("poke_worst", f"Tembus terparah ({worst['label']})", worst["poke_pct"], 5, 25, "%", 2,
                   "Cek area merah di viewer pada pose ini."))
    M.append(check("sunk_avg", "Baju masuk ke badan (rata2)", float(np.mean([p["sunk_pct"] for p in moving])),
                   1, 10, "% vertex", 2, "Vertex baju tenggelam ke badan — biasanya weight kurang mengikuti bone."))
    M.append(check("stretch_avg", "Baju ketarik/kempes (rata2)", float(np.mean([p["stretch_pct"] for p in moving])),
                   1.5, 8, "% edge", 2, "Edge memanjang >35% atau memendek <70% — haluskan weight di sambungan."))
    wst = max(moving, key=lambda p: p["max_stretch"])
    M.append(check("stretch_max", f"Tarikan maksimum ({wst['label']})", wst["max_stretch"], 1.6, 3.0, "×", 1,
                   "Ada edge yang melar sangat panjang (spike) — cek vertex yang ikut bone salah."))
    M.append(check("collapse", "Face kolaps (rata2)", float(np.mean([p["collapse_pct"] for p in moving])),
                   0.3, 3, "% face", 1, "Face mengecil hampir 0 → kelihatan bolong/kusut."))

    cats = {
        "struktur": {"label": "Struktur file", "score": cat_score(S), "checks": S},
        "cage": {"label": "Caging", "score": cat_score(C), "checks": C},
        "rig": {"label": "Rigging / skin weight", "score": cat_score(Rk), "checks": Rk},
        "gerak": {"label": "Tes gerak (tembus/ketarik)", "score": cat_score(M), "checks": M},
    }
    weights = {"struktur": 0.15, "cage": 0.3, "rig": 0.25, "gerak": 0.3}
    total = round(sum(cats[k]["score"] * w for k, w in weights.items()), 1)
    # hukuman keras untuk kegagalan fatal (Roblox akan menolak)
    fatal = [c for c in S + C if c["id"] in ("cage_vcount", "cage_topo", "cage_uv", "tris") and c["status"] == "fail"]
    if fatal:
        total = min(total, 49.0)
    report.update({"score": total, "grade": grade(total), "categories": cats, "poses": poses_out,
                   "fatal": [c["label"] for c in fatal]})

    # ---------------- export viewer GLB
    export_glb(out_dir, name, cloth, inner, outer, body, arm, rig, heat, atts, report)
    return report


def export_glb(out_dir, name, cloth, inner, outer, body, arm, rig, heat, atts, report):
    # warna heatmap
    me = cloth.data
    attr = me.color_attributes.new("Heat", "FLOAT_COLOR", "POINT")
    cols = []
    for h in heat:
        h = float(min(1, max(0, h)))
        if h < 0.5:
            c = (0.2 + 1.6 * h * 0.5, 0.75, 0.35)
        else:
            c = (0.95, 0.75 - (h - 0.5) * 1.3, 0.2)
        cols.append((*c, 1.0))
    for i, c in enumerate(cols):
        attr.data[i].color = c
    me.color_attributes.active_color = attr
    report["heat_vertices_pct"] = round(float((heat >= 0.5).mean() * 100), 2)

    for o in atts:
        bpy.data.objects.remove(o, do_unlink=True)
    inner.name, outer.name = "InnerCage", "OuterCage"
    cloth.name, body.name = "Clothing", "Mannequin"

    # animasi: rangkaian pose
    action = bpy.data.actions.new("StressTest")
    arm.animation_data_create()
    arm.animation_data.action = action
    frame = 1
    timeline = []
    seq = [("rest", {}, {})] + [(p[0], p[2], p[3]) for p in POSES] + [("rest", {}, {})]
    for pid, ops, extra in seq:
        for f in (frame, frame + HOLD):
            rig.apply(ops, extra)
            for pb in arm.pose.bones:
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        timeline.append({"id": pid, "t": round((frame - 1) / FPS, 3)})
        frame += HOLD + MOVE
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frame - MOVE
    bpy.context.scene.render.fps = FPS
    rig.rest()
    report["timeline"] = timeline[:-1]
    report["duration"] = round((frame - MOVE - 1) / FPS, 3)

    for a in list(bpy.data.actions):
        if a != action:
            bpy.data.actions.remove(a)
    for img in bpy.data.images:  # kecilkan tekstur untuk viewer
        if img.size[0] > 1024 or img.size[1] > 1024:
            k = 1024 / max(img.size)
            img.scale(max(1, int(img.size[0] * k)), max(1, int(img.size[1] * k)))
    os.makedirs(os.path.join(out_dir, name), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for m in list(body.modifiers):
        if m.type == "SUBSURF":
            body.modifiers.remove(m)
    for o in (cloth, inner, outer, body, arm):
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, name, "model.glb"), export_format="GLB",
                              use_selection=True, export_animations=True, export_skins=True,
                              export_vertex_color="ACTIVE", export_yup=True, export_apply=False,
                              export_animation_mode="ACTIVE_ACTIONS", export_force_sampling=True,
                              export_image_format="JPEG", export_jpeg_quality=82)


def file_hash(path):
    import hashlib
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def analyzer_version():
    import hashlib
    h = hashlib.sha1()
    d = os.path.dirname(os.path.abspath(__file__))
    for n in ("analyze.py", "poses.py", "multibody.py", os.path.join("..", "bodies", "bodies.json")):
        p = os.path.join(d, n)
        if os.path.isfile(p):
            h.update(open(p, "rb").read())
    return h.hexdigest()[:12]


def add_body_category(rep):
    bodies = [b for b in rep.get("bodies", []) if b.get("poses")]
    if not bodies or "categories" not in rep or "cage" not in rep["categories"]:
        return rep
    checks = []
    for b in rep["bodies"]:
        if b.get("error"):
            checks.append(bool_check(f"body_{b['id']}", b["label"], False, 1, "Gagal dites di badan ini: " + b["error"]))
            continue
        c = check(f"body_{b['id']}", b["label"], 100 - b["score"], 15, 50, "", 1,
                  f"Terparah di pose {b['worst']}. Pilih badan ini di viewer lalu pakai mode Kedalaman tembus / X-ray.",
                  fmt=f"{b['score']} ({b['grade']}) · diam tembus {b['rest_poke_pct']}% · terparah: {b['worst']}")
        checks.append(c)
    avg = float(np.mean([b["score"] for b in bodies]))
    worst = min(bodies, key=lambda b: b["score"])
    rep["categories"]["badan"] = {"label": f"Tes di {len(rep['bodies'])} badan Roblox", "score": cat_score(checks), "checks": checks}
    weights = {"struktur": 0.1, "cage": 0.25, "rig": 0.2, "gerak": 0.2, "badan": 0.25}
    total = round(sum(rep["categories"][k]["score"] * w for k, w in weights.items()), 1)
    if rep.get("fatal"):
        total = min(total, 49.0)
    rep["score"], rep["grade"] = total, grade(total)
    rep["stats"]["bodies_avg"] = round(avg, 1)
    rep["stats"]["bodies_worst"] = f"{worst['label']} ({worst['score']})"
    return rep


def summary_of(r, item_id):
    return {"id": item_id, "name": r["name"], "file": r["file"], "score": r["score"], "grade": r["grade"],
            "analyzed_at": r["analyzed_at"], "tris": r["stats"].get("tris"),
            "categories": {k: v["score"] for k, v in r["categories"].items()}, "fatal": r.get("fatal", [])}


def item_id_of(name, locked):
    import hashlib
    return hashlib.sha256(("orna:" + name).encode()).hexdigest()[:16] if locked else name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", help="file FBX; kosong = semua di input/")
    ap.add_argument("--skip-unchanged", action="store_true", help="lewati file yang sudah dinilai dan tidak berubah")
    ap.add_argument("--out", default=os.path.join(ROOT, "site", "data"))
    ap.add_argument("--template", default=os.path.join(ROOT, "templates", "Clothing_Cage_Template.fbx"))
    ap.add_argument("--body", default=os.path.join(ROOT, "bodies", "RthroMannequin.fbx"))
    ap.add_argument("--no-bodies", action="store_true", help="lewati tes multi-badan")
    a = ap.parse_args()
    import shutil
    import tempfile
    files = a.files or sorted(os.path.join(ROOT, "input", f) for f in os.listdir(os.path.join(ROOT, "input"))
                              if f.lower().endswith(".fbx"))
    ver = analyzer_version()
    os.makedirs(a.out, exist_ok=True)
    lock_path = os.path.join(a.out, "lock.json")
    lock = json.load(open(lock_path)) if os.path.isfile(lock_path) else None
    locked = lock is not None
    cache_path = os.path.join(a.out, "cache.json")
    cache = json.load(open(cache_path)) if os.path.isfile(cache_path) else {}
    cache = cache.get("items", {}) if cache.get("locked") == locked else {}

    # hapus hasil untuk file yang sudah dihapus dari input/
    if not a.files:
        keep = {item_id_of(os.path.splitext(os.path.basename(f))[0], locked) for f in files}
        for n in os.listdir(a.out):
            if os.path.isdir(os.path.join(a.out, n)) and n not in keep:
                shutil.rmtree(os.path.join(a.out, n))
        cache = {k: v for k, v in cache.items() if k in keep}

    todo = []
    for f in files:
        iid = item_id_of(os.path.splitext(os.path.basename(f))[0], locked)
        c = cache.get(iid)
        if a.skip_unchanged and c and c.get("sha1") == file_hash(f) and c.get("analyzer") == ver \
                and os.path.isdir(os.path.join(a.out, iid)):
            print(f"-- lewati (tidak berubah): {f}")
            continue
        todo.append(f)

    if todo:
        template = load_template(a.template)
        body = load_body(a.body)
        test_body = build_test_body(template, body)
        work = tempfile.mkdtemp() if locked else a.out
        pub = None
        if locked:
            from vault import encrypt, load_pub
            pub = load_pub(lock)
        for f in todo:
            print(f"== {f}", flush=True)
            name = os.path.splitext(os.path.basename(f))[0]
            try:
                rep = analyze(f, work, template, body, test_body)
            except Exception as e:  # satu file rusak jangan menghentikan semuanya
                import traceback
                traceback.print_exc()
                rep = {"name": name, "file": os.path.basename(f), "score": 0, "grade": "E",
                       "analyzed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "error": str(e),
                       "stats": {"tris": 0, "verts": 0, "bones": 0}, "poses": [], "fatal": ["Gagal dianalisis: " + str(e)],
                       "categories": {k: {"label": k, "score": 0, "checks": []} for k in ("struktur", "cage", "rig", "gerak")}}
            if not a.no_bodies and "error" not in rep:
                import multibody
                print("   tes multi-badan…", flush=True)
                rep["bodies"] = multibody.run_all(f, work, name, template)
                add_body_category(rep)
            iid = item_id_of(name, locked)
            rep["id"] = iid
            rep["sha1"] = file_hash(f)
            rep["analyzer"] = ver
            print(f"   skor {rep['score']} ({rep['grade']})", {k: v["score"] for k, v in rep["categories"].items()}, flush=True)
            if locked:
                d = os.path.join(a.out, iid)
                shutil.rmtree(d, ignore_errors=True)
                os.makedirs(d)
                blobs = {"report.enc": json.dumps(rep, ensure_ascii=False).encode(),
                         "summary.enc": json.dumps(summary_of(rep, iid), ensure_ascii=False).encode()}
                wd = os.path.join(work, name)
                for fn in (os.listdir(wd) if os.path.isdir(wd) else []):
                    if fn.endswith(".glb"):
                        blobs[fn[:-4] + ".enc"] = open(os.path.join(wd, fn), "rb").read()
                for fn, data in blobs.items():
                    with open(os.path.join(d, fn), "wb") as fh:
                        fh.write(encrypt(data, pub))
            else:
                d = os.path.join(a.out, iid)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "report.json"), "w") as fh:
                    json.dump(rep, fh, indent=1, ensure_ascii=False)
            cache[iid] = {"sha1": rep["sha1"], "analyzer": ver, "analyzed_at": rep["analyzed_at"]}
        if locked:
            shutil.rmtree(work, ignore_errors=True)

    old = json.load(open(cache_path)) if os.path.isfile(cache_path) else {}
    if old.get("items") != cache or old.get("locked") != locked:  # tulis hanya bila berubah (hindari commit kosong)
        with open(cache_path, "w") as fh:
            json.dump({"locked": locked, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                       "items": cache}, fh, indent=1)
    if not locked:
        build_index(a.out)
    else:
        idx = os.path.join(a.out, "index.json")
        if os.path.exists(idx):
            os.remove(idx)


def build_index(out):
    items = []
    for n in sorted(os.listdir(out)):
        p = os.path.join(out, n, "report.json")
        if os.path.isfile(p):
            r = json.load(open(p))
            items.append(summary_of(r, n))
    with open(os.path.join(out, "index.json"), "w") as fh:
        json.dump({"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "items": items}, fh, indent=1)


if __name__ == "__main__":
    main()
