"""Primo piano del viso da un .blend salvato, con la stessa direzione della camera frontale
(per confrontarlo con un ritaglio della reference).

    blender -b blender/<nome>.blend --python scripts/closeup.py -- <oggetto_testa> <out.png> [lens] [samples]
"""
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
head, out = bpy.data.objects[args[0]], args[1]
lens = float(args[2]) if len(args) > 2 else 240
samples = int(args[3]) if len(args) > 3 else 48
sc = bpy.context.scene
cam = sc.camera
dg = bpy.context.evaluated_depsgraph_get()
he = head.evaluated_get(dg)
pts = [head.matrix_world @ v.co for v in he.data.vertices]
c = sum(pts, Vector()) / len(pts)
d = (cam.matrix_world.translation - c)
cam.data.lens = lens
cam.rotation_mode = "QUATERNION"
cam.rotation_quaternion = (-d).to_track_quat("-Z", "Y")
sc.render.resolution_x = sc.render.resolution_y = 900
try:
    sc.cycles.samples = samples
except AttributeError:
    pass
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
