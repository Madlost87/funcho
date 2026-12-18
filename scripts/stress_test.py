"""Test di stress delle articolazioni: posa estrema + primi piani fissi di gomito, polso,
ginocchio e spalla, per vedere pieghe innaturali, compenetrazioni o pezzi che mancano.

  blender -b --factory-startup -noaudio --python scripts/stress_test.py -- [male|female] [out_prefix]

Senza out_prefix scrive in renders/stress/<gender>_*.png e un foglio unico <gender>_sheet.png.
Va rilanciato dopo ogni modifica a basemesh.py / rig.py e su ogni personaggio vestito
(per un personaggio: importa il suo build e chiama shots() con le sue parti e il suo scheletro).
"""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basemesh as BM  # noqa: E402
import mp_lib as L  # noqa: E402
import rig as R  # noqa: E402

STRESS_POSE = {
    "wrist.R": (-0.17, -0.08, 0.52), "elbow_pole.R": (-0.3, 0.3, 0.3),
    "wrist.L": (0.21, -0.19, 0.52), "elbow_pole.L": (0.5, 0.2, 0.4),
    "ankle.R": (-0.08, 0.02, 0.17), "knee_pole.R": (-0.1, -0.5, 0.35),
    "ankle.L": (0.09, 0.0, 0.06),
    "fist.R": 85, "fist.L": 85, "chest_rot": (0, 0, 15),
}


def shots(arm, out, hide=(), size=420):
    """Render Workbench (forma pura, senza colori) dei primi piani; restituisce i file."""
    for o in hide:
        o.hide_render = True
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "SINGLE"
    sc.display.shading.single_color = (0.85, 0.65, 0.55)
    sc.display.shading.show_cavity = True
    sc.render.resolution_x = sc.render.resolution_y = size
    cd = bpy.data.cameras.new("stress_cam")
    cd.type = "ORTHO"
    cam = L._link(bpy.data.objects.new("stress_cam", cd))
    sc.camera = cam
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    head = lambda b: mw @ arm.pose.bones[b].head  # noqa: E731
    views = [
        ("full", Vector((0, 0, 0.35)), (0.5, -1, 0.25), 0.75),
        ("elbow_out", head("forearm.R"), (-1, 0.2, 0.1), 0.2),
        ("elbow_in", head("forearm.R"), (0.3, -1, 0.2), 0.2),
        ("wrist_R", head("hand.R"), (-0.3, -1, 0.2), 0.16),
        ("wrist_L", head("hand.L"), (1, -0.6, 0.2), 0.16),
        ("knee", head("shin.R"), (-1, -0.3, 0.1), 0.25),
        ("shoulder", head("upper_arm.L"), (0.6, -1, 0.4), 0.22),
    ]
    files = []
    for name, c, d, scale in views:
        cam.location = c + Vector(d).normalized()
        cd.ortho_scale = scale
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (c - cam.location).to_track_quat("-Z", "Y")
        sc.render.filepath = f"{out}_{name}.png"
        bpy.ops.render.render(write_still=True)
        files.append(sc.render.filepath)
    return files


def sheet(files, path):
    imgs = [bpy.data.images.load(f) for f in files]
    w, h = imgs[0].size
    out = bpy.data.images.new("stress_sheet", w * len(imgs), h, alpha=False)
    px = [0.0] * (w * len(imgs) * h * 4)
    for i, im in enumerate(imgs):
        src = list(im.pixels)
        for y in range(h):
            row = src[y * w * 4:(y + 1) * w * 4]
            o = (y * w * len(imgs) + i * w) * 4
            px[o:o + w * 4] = row
    out.pixels = px
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    gender = args[0] if args else "male"
    out = args[1] if len(args) > 1 else os.path.join(L.PROJECT, "renders", "stress", gender)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    L.clear_scene()
    L.set_collection("stress")
    parts, info, arm = BM.build_base(gender, "stress")
    R.pose(arm, STRESS_POSE)
    files = shots(arm, out, hide=[parts[k] for k in ("head", "ears", "nose") if k in parts])
    sheet(files, f"{out}_sheet.png")
    print("STRESS", f"{out}_sheet.png")
