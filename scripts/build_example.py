"""Esempio completo: statuetta Mini Pop dal modello base, con occhi, colori e base col nome.

Prerequisito: i modelli base in references/basemesh/ (vedi CREDITS.md).
Uso:
    blender -b --factory-startup --python scripts/build_example.py -- [male|female] [Nome]
Risultato: renders/example_<gender>_front.png e blender/example_<gender>.blend
Per un personaggio vero copia questo file in scripts/build_<nome>.py e aggiungi capelli,
vestiti, pieghe (scripts/depth_from_ref.py) e accessori seguendo la sua scheda.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import importlib  # noqa: E402

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import basemesh as BM  # noqa: E402
import mp_lib as L  # noqa: E402

importlib.reload(L)
importlib.reload(BM)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GENDER = ARGS[0] if ARGS else "male"
LABEL = ARGS[1] if len(ARGS) > 1 else "Mini Pop"
P = f"example_{GENDER}"


def add_eyes(head, hc, iris="#2B6CB0", r=0.058, sep=0.112, dz=-0.045):
    m_eye = L.eye_mat(P, iris)
    m_hl = L.mat("eye_highlight", "#FFFFFF", rough=0.2, emission=2.0)
    for sx in (-1, 1):
        pt, nrm = L.surface_point(head, sx * sep, hc.z + dz)
        center = pt - nrm * r * 0.25
        eye = L.sphere(f"{P}_eye_{'r' if sx < 0 else 'l'}", center, (r, r * 0.55, r), m_eye)
        fwd = (Vector((0, -1, 0)) * 0.6 + nrm * 0.4).normalized()
        L.look_rot(eye, fwd, axis="-Y")
        front = center + fwd * r * 0.55
        L.sphere(f"{eye.name}_hl1", front + Vector((-0.32 * r, -0.005, 0.34 * r)), r * 0.2, m_hl, seg=16)
        L.sphere(f"{eye.name}_hl2", front + Vector((0.3 * r, -0.005, -0.3 * r)), r * 0.09, m_hl, seg=12)


def build():
    L.clear_scene()
    L.set_collection(P)
    parts = BM.import_base(GENDER, P)
    info = BM.adapt(parts)
    for k in ("eyes",):  # gli occhi del modello base sono dischi piatti: uso i nostri
        if k in parts:
            bpy.data.objects.remove(parts.pop(k))
    BM.smooth_all(parts)

    skin = L.mat(f"{P}_skin", "#F6B482", rough=0.5, sss=0.25)
    colors = {"upper": L.mat(f"{P}_shirt", "#3A7BD5", rough=0.7),
              "lower": L.mat(f"{P}_pants", "#2E2B33", rough=0.75)}
    for k, o in parts.items():
        o.data.materials.clear()
        o.data.materials.append(colors.get(k, skin))

    add_eyes(parts["head"], info["head_center"])
    L.base_with_name(P, LABEL)
    root = L.empty(f"{P}_root")
    for ob in L.collection(P).objects:
        if ob.parent is None and ob is not root:
            ob.parent = root


if __name__ == "__main__":
    build()
    L.studio()
    L.camera_front()
    L.render_settings()
    L.render(os.path.join(L.PROJECT, "renders", f"{P}_front.png"))
    L.save(os.path.join(L.PROJECT, "blender", f"{P}.blend"))
