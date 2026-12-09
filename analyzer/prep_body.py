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


def main(src, bid, label, group):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if src.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=src)
    else:
        bpy.ops.import_scene.fbx(filepath=src)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not arms:
        sys.exit("Badan tidak punya armature (rig) — tidak bisa dites gerak.")
    arm = max(arms, key=lambda a: len(a.data.bones))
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
