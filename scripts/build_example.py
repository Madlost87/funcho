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

import basemesh as BM  # noqa: E402
import face as F  # noqa: E402
import mp_lib as L  # noqa: E402
import rig as R  # noqa: E402

importlib.reload(L)
importlib.reload(R)
importlib.reload(BM)
importlib.reload(F)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GENDER = ARGS[0] if ARGS else "male"
LABEL = ARGS[1] if len(ARGS) > 1 else "Mini Pop"
P = f"example_{GENDER}"


def build():
    L.clear_scene()
    L.set_collection(P)
    parts, info, arm = BM.build_base(GENDER, P)
    # posa di esempio: braccia leggermente piegate, mani socchiuse
    R.pose(arm, {"wrist.R": (-0.22, -0.05, 0.36), "wrist.L": (0.22, -0.05, 0.36),
                 "elbow_pole.R": (-0.4, 0.3, 0.3), "elbow_pole.L": (0.4, 0.3, 0.3),
                 "fist.R": 35, "fist.L": 35})

    skin = L.mat(f"{P}_skin", "#F6B482", rough=0.5, sss=0.25)
    colors = {"upper": L.mat(f"{P}_shirt", "#3A7BD5", rough=0.7),
              "lower": L.mat(f"{P}_pants", "#2E2B33", rough=0.75)}
    BM.paint(parts, skin, colors)

    R.attach(arm, F.add_eyes(P, parts["head"], info["head_center"]), "head")
    L.base_with_name(P, LABEL)


if __name__ == "__main__":
    build()
    L.studio()
    L.camera_front()
    L.render_settings()
    L.render(os.path.join(L.PROJECT, "renders", f"{P}_front.png"))
    L.save(os.path.join(L.PROJECT, "blender", f"{P}.blend"))
