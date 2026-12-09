"""Daftar pose tes gerak (mirip animasi avatar Roblox + gerakan stres).

Format tiap pose: (id, label, {bone: [(op, derajat), ...]}, {"up": studs})
op:
  fwd   = ayun ke depan (negatif = ke belakang). Lutut/siku menekuk pakai tanda +/-.
  out   = buka ke samping menjauhi badan (negatif = merapat ke badan)
  twist = putar badan/kepala ke kiri (negatif = ke kanan)
  side  = miring ke kiri (negatif = ke kanan)
Sudut relatif ke pose template (lengan A-pose ~36 derajat dari badan).
"""

ARMS_DOWN = {"LeftUpperArm": [("out", -30)], "RightUpperArm": [("out", -30)]}


def arms(l_fwd=0, l_out=-30, r_fwd=0, r_out=-30, l_elbow=0, r_elbow=0):
    return {
        "LeftUpperArm": [("out", l_out), ("fwd", l_fwd)],
        "RightUpperArm": [("out", r_out), ("fwd", r_fwd)],
        "LeftLowerArm": [("fwd", l_elbow)],
        "RightLowerArm": [("fwd", r_elbow)],
    }


def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out.setdefault(k, []).extend(v)
    return out


POSES = [
    ("idle", "Idle (lengan turun)", arms(), {}),
    ("walk_a", "Jalan A", merge(arms(l_fwd=-28, r_fwd=28, l_elbow=10, r_elbow=20), {
        "LeftUpperLeg": [("fwd", 30)], "LeftLowerLeg": [("fwd", -15)],
        "RightUpperLeg": [("fwd", -22)], "RightLowerLeg": [("fwd", -30)],
        "UpperTorso": [("twist", 8)], "LowerTorso": [("twist", -5)]}), {}),
    ("walk_b", "Jalan B", merge(arms(l_fwd=28, r_fwd=-28, l_elbow=20, r_elbow=10), {
        "RightUpperLeg": [("fwd", 30)], "RightLowerLeg": [("fwd", -15)],
        "LeftUpperLeg": [("fwd", -22)], "LeftLowerLeg": [("fwd", -30)],
        "UpperTorso": [("twist", -8)], "LowerTorso": [("twist", 5)]}), {}),
    ("run_a", "Lari A", merge(arms(l_fwd=-50, r_fwd=60, l_elbow=70, r_elbow=85), {
        "LeftUpperLeg": [("fwd", 65)], "LeftLowerLeg": [("fwd", -85)],
        "RightUpperLeg": [("fwd", -35)], "RightLowerLeg": [("fwd", -70)],
        "UpperTorso": [("fwd", 12), ("twist", 12)], "LowerTorso": [("twist", -8)]}), {}),
    ("run_b", "Lari B", merge(arms(l_fwd=60, r_fwd=-50, l_elbow=85, r_elbow=70), {
        "RightUpperLeg": [("fwd", 65)], "RightLowerLeg": [("fwd", -85)],
        "LeftUpperLeg": [("fwd", -35)], "LeftLowerLeg": [("fwd", -70)],
        "UpperTorso": [("fwd", 12), ("twist", -12)], "LowerTorso": [("twist", 8)]}), {}),
    ("t_pose", "T-pose", arms(l_out=54, r_out=54), {}),
    ("arms_up", "Tangan ke atas", arms(l_out=135, r_out=135, l_elbow=10, r_elbow=10), {}),
    ("arms_fwd", "Tangan ke depan", arms(l_fwd=90, r_fwd=90), {}),
    ("hug", "Silang dada / peluk", merge(arms(l_fwd=80, r_fwd=80, l_out=-55, r_out=-55,
                                               l_elbow=60, r_elbow=60)), {}),
    ("bend_fwd", "Bungkuk ke depan", merge(arms(l_fwd=30, r_fwd=30), {
        "UpperTorso": [("fwd", 40)], "LowerTorso": [("fwd", 20)],
        "LeftUpperLeg": [("fwd", 20)], "RightUpperLeg": [("fwd", 20)],
        "Head": [("fwd", 15)]}), {}),
    ("lean_back", "Condong ke belakang", merge(arms(), {
        "UpperTorso": [("fwd", -25)], "Head": [("fwd", -20)]}), {}),
    ("twist_l", "Putar badan kiri", merge(arms(), {
        "UpperTorso": [("twist", 40)], "LowerTorso": [("twist", 10)], "Head": [("twist", 30)],
        "LeftUpperLeg": [("twist", -10)], "RightUpperLeg": [("twist", -10)]}), {}),
    ("twist_r", "Putar badan kanan", merge(arms(), {
        "UpperTorso": [("twist", -40)], "LowerTorso": [("twist", -10)], "Head": [("twist", -30)],
        "LeftUpperLeg": [("twist", 10)], "RightUpperLeg": [("twist", 10)]}), {}),
    ("side_l", "Miring kiri", merge(arms(r_out=-10), {
        "UpperTorso": [("side", 28)], "Head": [("side", 12)]}), {}),
    ("hip_l", "Goyang pinggul kiri", merge(arms(), {
        "LowerTorso": [("side", -14), ("twist", 15)], "UpperTorso": [("side", 18)],
        "LeftUpperLeg": [("side", 14)], "RightUpperLeg": [("side", 14)]}), {}),
    ("hip_r", "Goyang pinggul kanan", merge(arms(), {
        "LowerTorso": [("side", 14), ("twist", -15)], "UpperTorso": [("side", -18)],
        "LeftUpperLeg": [("side", -14)], "RightUpperLeg": [("side", -14)]}), {}),
    ("head", "Kepala nunduk + toleh", merge(arms(), {"Head": [("fwd", 30), ("twist", 35)]}), {}),
    ("squat", "Jongkok", merge(arms(l_fwd=70, r_fwd=70), {
        "LeftUpperLeg": [("fwd", 100), ("out", 12)], "RightUpperLeg": [("fwd", 100), ("out", 12)],
        "LeftLowerLeg": [("fwd", -125)], "RightLowerLeg": [("fwd", -125)],
        "LeftFoot": [("fwd", 25)], "RightFoot": [("fwd", 25)],
        "UpperTorso": [("fwd", 25)]}), {"up": -1.4}),
    ("sit", "Duduk", merge(arms(l_fwd=20, r_fwd=20), {
        "LeftUpperLeg": [("fwd", 90)], "RightUpperLeg": [("fwd", 90)],
        "LeftLowerLeg": [("fwd", -90)], "RightLowerLeg": [("fwd", -90)]}), {"up": -1.0}),
    ("kick", "Tendang tinggi", merge(arms(l_out=40, r_out=20), {
        "RightUpperLeg": [("fwd", 105)], "RightLowerLeg": [("fwd", -10)],
        "UpperTorso": [("fwd", -10)]}), {}),
    ("split", "Buka kaki lebar", merge(arms(l_out=30, r_out=30), {
        "LeftUpperLeg": [("out", 42)], "RightUpperLeg": [("out", 42)],
        "LeftLowerLeg": [("out", -10)], "RightLowerLeg": [("out", -10)]}), {"up": -0.5}),
    ("jump", "Lompat", merge(arms(l_out=140, r_out=140), {
        "LeftUpperLeg": [("fwd", 45)], "RightUpperLeg": [("fwd", 30)],
        "LeftLowerLeg": [("fwd", -70)], "RightLowerLeg": [("fwd", -55)]}), {"up": 0.8}),
]
