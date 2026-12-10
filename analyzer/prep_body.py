"""Siapkan badan Roblox (FBX/.blend dengan rig R15 + 15 *_OuterCage) jadi .blend ringan untuk tes multi-badan.

    python analyzer/prep_body.py <file badan> <id> "<Label>" "<Grup>"
Hasil: bodies/prepared/<id>.blend + entri di bodies/bodies.json
"""
import json, os, sys
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R15 = ["LowerTorso", "UpperTorso", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm",
       "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg",
       "RightLowerLeg", "RightFoot"]
SKIP = ("Eye", "Teeth", "Tongue", "Brow", "Lash")
PARENT = {"UpperTorso": "LowerTorso", "Head": "UpperTorso",
          "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
          "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
          "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
          "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg"}


def autorig(geos):
    """Buat rig R15 untuk patung/mannequin statis: sendi = titik temu antar bagian badan,
    tiap bagian di-skin kaku (weight 1) ke bone-nya."""
    import numpy as np
    from mathutils import Vector
    from mathutils.kdtree import KDTree
    part = {}
    for o in geos:
        name = o.name.split(".")[0][:-4]
        mw = o.matrix_world
        part[name] = (o, np.array([(mw @ v.co)[:] for v in o.data.vertices]))
    scale = geos[0].matrix_world.to_scale()[0]
    unit = 1.0 / scale  # 1 stud dalam satuan dunia = scale
    joint = {}
    for c, p in PARENT.items():
        cv, pv = part[c][1], part[p][1]
        kd = KDTree(len(pv))
        for i, v in enumerate(pv):
            kd.insert(Vector(v), i)
        kd.balance()
        d = np.array([kd.find(Vector(v))[2] for v in cv])
        near = cv[d < max(d.min() * 1.5, 0.12 * scale)]
        joint[c] = near.mean(0)
    up = np.array([0, 0, 1.0])
    front = np.array([0, -1.0, 0])

    def tip(name, direction):
        v = part[name][1]
        return v[np.argmax(v @ direction)]
    head_pos = {"LowerTorso": part["LowerTorso"][1].mean(0)}
    head_pos.update(joint)
    tail = {}
    for b in R15:
        kids = [c for c, p in PARENT.items() if p == b]
        if b == "LowerTorso":
            tail[b] = joint["UpperTorso"]
        elif b == "UpperTorso":
            tail[b] = joint["Head"]
        elif kids:
            tail[b] = joint[kids[0]]
        elif b == "Head":
            tail[b] = tip(b, up)
        elif b.endswith("Foot"):
            t = tip(b, front)
            tail[b] = np.array([t[0], t[1], head_pos[b][2]])
        else:  # tangan
            dvec = head_pos[b] - head_pos[PARENT[b]]
            tail[b] = tip(b, dvec / (np.linalg.norm(dvec) + 1e-9))
    adata = bpy.data.armatures.new("BODYARM")
    arm = bpy.data.objects.new("BODYARM", adata)
    bpy.context.scene.collection.objects.link(arm)
    arm.scale = (scale, scale, scale)
    bpy.context.view_layer.objects.active = arm
    with bpy.context.temp_override(active_object=arm, object=arm, selected_objects=[arm]):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = {}
        for b in R15:
            e = adata.edit_bones.new(b)
            e.head = Vector(head_pos[b] / scale)
            t = tail[b] / scale
            if np.linalg.norm(t - head_pos[b] / scale) < 1e-4:
                t = head_pos[b] / scale + np.array([0, 0, 0.1])
            e.tail = Vector(t)
            eb[b] = e
        for c, p in PARENT.items():
            eb[c].parent = eb[p]
        bpy.ops.object.mode_set(mode="OBJECT")
    for name, (o, _) in part.items():
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
        o.vertex_groups.clear()
        vg = o.vertex_groups.new(name=name)
        vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        m = o.modifiers.new("Armature", "ARMATURE")
        m.object = arm
    print("autorig: rig R15 dibuat dari", len(part), "bagian badan")
    return arm


def main(src, bid, label, group):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if src.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=src)
    else:
        bpy.ops.import_scene.fbx(filepath=src)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if arms:
        arm = max(arms, key=lambda a: len(a.data.bones))
    else:  # patung / mannequin statis: buat rig sendiri
        parts = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_Geo")
                 and o.name.split(".")[0][:-4] in R15]
        if len(parts) != 15:
            sys.exit("Badan tanpa rig dan bagian badannya tidak lengkap (butuh 15 *_Geo R15).")
        arm = autorig(parts)
    missing = [b for b in R15 if b not in arm.data.bones]
    if missing:
        sys.exit("Bone R15 tidak lengkap: " + ", ".join(missing))
    cages = [o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0][:-10] in R15
             and o.name.split(".")[0].endswith("_OuterCage")]
    if len(cages) != 15:
        sys.exit(f"Butuh 15 cage per bagian badan (*_OuterCage), ketemu {len(cages)}.")
    geos = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_Geo")
            and not any(k in o.name for k in SKIP)
            and any(m.type == "ARMATURE" for m in o.modifiers)]
    # lepas rig & cage dari objek induk (sering berskala 0.01) sambil menjaga posisi dunia
    for o in [arm] + cages:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    bpy.context.view_layer.update()
    keep = set([arm] + cages + geos)
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    for o in cages:
        o.name = "BODYCAGE_" + o.name.split(".")[0][:-10]
    for o in geos:
        for m in o.modifiers:
            if m.type == "ARMATURE":
                m.object = arm
        o.name = "BODYGEO_" + o.name.split(".")[0][:-4]
        o.data.materials.clear()
    arm.name = "BODYARM"
    arm.animation_data_clear()
    for coll in (bpy.data.images, bpy.data.materials, bpy.data.actions, bpy.data.textures):
        for d in list(coll):
            coll.remove(d)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.context.view_layer.update()
    print("cek skala: rig", round(arm.matrix_world.to_scale()[0], 4), "geo", round(geos[0].matrix_world.to_scale()[0], 4))
    out = os.path.join(ROOT, "bodies", "prepared", bid + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    cfg_path = os.path.join(ROOT, "bodies", "bodies.json")
    cfg = json.load(open(cfg_path)) if os.path.exists(cfg_path) else []
    cfg = [c for c in cfg if c["id"] != bid] + [{"id": bid, "label": label, "group": group, "file": f"prepared/{bid}.blend",
                                                 "source": os.path.basename(src)}]
    json.dump(cfg, open(cfg_path, "w"), indent=1, ensure_ascii=False)
    print("OK", bid, os.path.getsize(out) // 1024, "KB", "geos", len(geos), "bones", len(arm.data.bones))


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(*a)
