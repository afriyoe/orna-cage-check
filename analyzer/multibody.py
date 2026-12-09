"""Tes baju di banyak badan Roblox.

Cara kerja (meniru WrapLayer Roblox):
1. InnerCage baju dipasangkan ke OuterCage badan target lewat UV (UV cage Roblox wajib sama).
2. Mesh baju ikut bergeser mengikuti cage (Surface Deform) → baju "terpakai" di badan itu.
3. Baju di-skin ke rig badan target (nama bone R15 sama), lalu digerakkan dengan pose tes.
4. Diukur: badan tembus keluar baju, baju masuk ke badan, baju ketarik.
"""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

import analyze as A
from poses import POSES

ROOT = A.ROOT
BODY_POSES = ["idle", "walk_a", "run_a", "arms_up", "hug", "bend_fwd", "twist_l", "hip_l", "head",
              "squat", "sit", "kick", "split"]


def load_bodies():
    p = os.path.join(ROOT, "bodies", "bodies.json")
    return json.load(open(p)) if os.path.isfile(p) else []


def vert_uv(n, polys, uv):
    out = np.zeros((n, 2))
    li = 0
    for poly in polys:
        for vi in poly:
            out[vi] = uv[li]
            li += 1
    return out


def _override(obj):
    return bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                                     selected_editable_objects=[obj])


def test_on_body(fbx, body, work_dir, name, template):
    A.load(fbx)
    objs = list(bpy.data.objects)
    inner = next(o for o in objs if o.type == "MESH" and o.name.endswith("_InnerCage"))
    outer = next(o for o in objs if o.type == "MESH" and o.name.endswith("_OuterCage"))
    atts = [o for o in objs if o.type == "MESH" and o.name.endswith("_Att")]
    cands = [o for o in objs if o.type == "MESH" and o not in (inner, outer) and o not in atts]
    cloth = max(cands, key=lambda o: len(o.data.vertices))
    iv, ip, iuv = A.world_mesh(inner, evaluated=False)
    factor_c = float(np.ptp(template["inner"]["v"][:, 2]) / np.ptp(iv[:, 2]))
    iv = iv * factor_c

    # badan target
    path = os.path.join(ROOT, "bodies", body["file"])
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    for o in dst.objects:
        bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    barm = next(o for o in dst.objects if o.type == "ARMATURE")
    bcages = [o for o in dst.objects if o.name.startswith("BODYCAGE_")]
    bgeos = [o for o in dst.objects if o.name.startswith("BODYGEO_")]
    fb = 1.0 / barm.matrix_world.to_scale()[0]  # studs per unit dunia badan

    # 1) pasangan InnerCage baju -> OuterCage badan lewat UV
    BV, BU = [], []
    for o in bcages:
        v, p, uv = A.world_mesh(o, evaluated=False)
        BV.append(v * fb)
        BU.append(vert_uv(len(v), p, uv))
    BV, BU = np.vstack(BV), np.vstack(BU)
    kd = KDTree(len(BU))
    for i, u in enumerate(BU):
        kd.insert(Vector((u[0], u[1], 0)), i)
    kd.balance()
    tuv = vert_uv(len(iv), ip, iuv)
    match = np.array([kd.find(Vector((u[0], u[1], 0)))[1] for u in tuv])
    uv_err = max(kd.find(Vector((u[0], u[1], 0)))[2] for u in tuv)
    target = BV[match]

    # 2) wrap dihitung dalam satuan stud (Surface Deform tidak akurat di skala sangat kecil),
    #    lalu hasilnya dikecilkan ke satuan dunia badan
    for m in list(cloth.modifiers):
        cloth.modifiers.remove(m)
    mw = cloth.matrix_world.copy()
    cloth.parent = None
    cloth.data.transform(Matrix.Scale(factor_c, 4) @ mw)  # -> stud
    cloth.matrix_world = Matrix.Identity(4)
    cv_rest = np.array([v.co[:] for v in cloth.data.vertices])

    wm = bpy.data.meshes.new("WrapCage")
    wm.from_pydata(iv.tolist(), [], ip)
    wm.update()
    wrap = bpy.data.objects.new("WrapCage", wm)
    bpy.context.scene.collection.objects.link(wrap)
    sd = cloth.modifiers.new("Wrap", "SURFACE_DEFORM")
    sd.target = wrap
    sd.falloff = 4.0
    bpy.context.view_layer.objects.active = cloth
    with _override(cloth):
        bpy.ops.object.surfacedeform_bind(modifier="Wrap")
    if not sd.is_bound:
        raise RuntimeError("Surface Deform gagal bind ke cage")
    for i, v in enumerate(wm.vertices):
        v.co = target[i]
    wm.update()
    bpy.context.view_layer.update()
    wrapped, cp, _ = A.world_mesh(cloth)
    if not np.isfinite(wrapped).all():
        raise RuntimeError("wrap gagal")
    cloth.modifiers.remove(sd)
    cloth.data.vertices.foreach_set("co", (wrapped / fb).ravel())
    cloth.data.update()
    bpy.data.objects.remove(wrap, do_unlink=True)

    # 3) skin baju ke rig badan
    am = cloth.modifiers.new("Armature", "ARMATURE")
    am.object = barm
    for o in (inner, outer, *atts):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()

    # gabung mesh badan jadi satu (lebih mudah diukur & diexport)
    for o in bgeos:
        o.select_set(False)
    bpy.context.view_layer.objects.active = bgeos[0]
    with bpy.context.temp_override(active_object=bgeos[0], object=bgeos[0], selected_objects=bgeos,
                                   selected_editable_objects=bgeos):
        bpy.ops.object.join()
    body_obj = bgeos[0]
    body_obj.name = "Mannequin"

    rig = A.Rig(barm, fb)
    rig.rest()
    bv0, bp, _ = A.world_mesh(body_obj)
    bv0 *= fb
    cv0, _, _ = A.world_mesh(cloth)
    cv0 *= fb
    cover, _ = A.ray_cover(bv0, A.vertex_normals(bv0, bp), cv0, cp)
    E = A.edges_of(cp)
    T = A.tris_of(cp)
    a0 = A.tri_area(cv0, T)
    l0 = np.linalg.norm(cv0[E[:, 0]] - cv0[E[:, 1]], axis=1)
    nb = len(cv0)
    poke_to_cloth, _ = A.nearest_index(bv0, cv0)
    heat = np.zeros(nb)
    poses = {p[0]: p for p in POSES}
    seq = [("rest", "Pose template", {}, {})] + [poses[i] for i in BODY_POSES if i in poses]
    out = []
    for pid, label, ops, extra in seq:
        rig.apply(ops, extra)
        bv, _, _ = A.world_mesh(body_obj)
        cvp, _, _ = A.world_mesh(cloth)
        bv *= fb
        cvp *= fb
        cov_now, pk = A.ray_cover(bv, A.vertex_normals(bv, bp), cvp, cp)
        poke = (cover | (pid == "rest")) & pk
        base_cover = max(int((cover | pk).sum()) if pid == "rest" else int(cover.sum()), 1)
        sunk_sd = A.signed_dist(cvp, bv, bp)
        sunk = np.isfinite(sunk_sd) & (sunk_sd < -0.03)
        ratio = np.linalg.norm(cvp[E[:, 0]] - cvp[E[:, 1]], axis=1) / np.maximum(l0, 1e-9)
        ar = A.tri_area(cvp, T) / np.maximum(a0, 1e-12)
        poke_pct = float(poke.sum() / base_cover * 100)
        sunk_pct = float(sunk.mean() * 100)
        stretch_pct = float(((ratio > 1.35) | (ratio < 0.7)).mean() * 100)
        collapse_pct = float((ar < 0.2).mean() * 100)
        sc = 100 * (0.4 * A.lin(poke_pct, 1, 12) + 0.25 * A.lin(sunk_pct, 1, 10)
                    + 0.25 * A.lin(stretch_pct, 1, 8) + 0.1 * A.lin(collapse_pct, 0.2, 3))
        out.append({"id": pid, "label": label, "poke_pct": round(poke_pct, 2), "sunk_pct": round(sunk_pct, 2),
                    "stretch_pct": round(stretch_pct, 2), "max_stretch": round(float(ratio.max()), 2),
                    "collapse_pct": round(collapse_pct, 2), "score": round(sc, 1)})
        h = np.zeros(nb)
        np.maximum.at(h, poke_to_cloth[poke], 1.0)
        h = np.maximum(h, sunk.astype(float) * 0.9)
        dev = np.clip((np.abs(np.log(np.maximum(ratio, 1e-6))) - math.log(1.2)) / (math.log(1.8) - math.log(1.2)), 0, 1)
        np.maximum.at(h, E[:, 0], dev * 0.8)
        np.maximum.at(h, E[:, 1], dev * 0.8)
        heat = np.maximum(heat, h)
    rig.rest()

    moving = [p for p in out if p["id"] != "rest"]
    score = round(0.3 * out[0]["score"] + 0.7 * float(np.mean([p["score"] for p in moving])), 1)
    worst = min(moving, key=lambda p: p["score"])
    res = {"id": body["id"], "label": body["label"], "group": body.get("group", ""), "score": score,
           "grade": A.grade(score), "rest_poke_pct": out[0]["poke_pct"], "rest_sunk_pct": out[0]["sunk_pct"],
           "worst": worst["label"], "poses": out, "studs_factor": round(float(fb), 6), "uv_match_err": round(float(uv_err), 5),
           "wrap_shift_mean": round(float(np.linalg.norm(wrapped - cv_rest, axis=1).mean()), 3),
           "heat_vertices_pct": round(float((heat >= 0.5).mean() * 100), 2)}

    # 4) export viewer
    me = cloth.data
    attr = me.color_attributes.new("Heat", "FLOAT_COLOR", "POINT")
    for i, hv in enumerate(heat):
        hv = float(min(1, max(0, hv)))
        c = (0.2 + 0.8 * hv, 0.75, 0.35) if hv < 0.5 else (0.95, 0.75 - (hv - 0.5) * 1.3, 0.2)
        attr.data[i].color = (*c, 1.0)
    me.color_attributes.active_color = attr
    cloth.name = "Clothing"
    action = bpy.data.actions.new("StressTest")
    barm.animation_data_create()
    barm.animation_data.action = action
    for pb in barm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    frame, timeline = 1, []
    for pid, label, ops, extra in seq + [("rest", "", {}, {})]:
        for f in (frame, frame + A.HOLD):
            rig.apply(ops, extra)
            for pb in barm.pose.bones:
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        timeline.append({"id": pid, "t": round((frame - 1) / A.FPS, 3)})
        frame += A.HOLD + A.MOVE
    rig.rest()
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, frame - A.MOVE
    bpy.context.scene.render.fps = A.FPS
    res["timeline"] = timeline[:-1]
    for a in list(bpy.data.actions):
        if a != action:
            bpy.data.actions.remove(a)
    for img in bpy.data.images:
        if img.size[0] > 1024 or img.size[1] > 1024:
            k = 1024 / max(img.size)
            img.scale(max(1, int(img.size[0] * k)), max(1, int(img.size[1] * k)))
    d = os.path.join(work_dir, name)
    os.makedirs(d, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in (cloth, body_obj, barm):
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(d, f"model_{body['id']}.glb"), export_format="GLB",
                              use_selection=True, export_animations=True, export_skins=True,
                              export_vertex_color="ACTIVE", export_yup=True, export_apply=False,
                              export_animation_mode="ACTIVE_ACTIONS", export_force_sampling=True,
                              export_image_format="JPEG", export_jpeg_quality=82)
    return res


def run_all(fbx, work_dir, name, template, only=None):
    results = []
    for b in load_bodies():
        if only and b["id"] not in only:
            continue
        try:
            r = test_on_body(fbx, b, work_dir, name, template)
        except Exception as e:  # badan gagal jangan menghentikan semuanya
            import traceback
            traceback.print_exc()
            r = {"id": b["id"], "label": b["label"], "group": b.get("group", ""), "score": 0, "grade": "E",
                 "error": str(e), "poses": []}
        print(f"   [{b['id']}] skor {r['score']}", r.get("error", ""), flush=True)
        results.append(r)
    return results
