"""Import e adattamento dei modelli base Funko (Louqeekon, Sketchfab, CC BY 4.0).

Fonti: references/basemesh/{male,female}/source/*.fbx
  - "Funko Base Male"   https://sketchfab.com/3d-models/funko-base-male-33f0e00315224e099519af6dac9d5569
  - "Funko Base Female" https://sketchfab.com/3d-models/funko-base-female-951d2ed7d6264019adc835d6e80d92cd
  Autore: Louqeekon — licenza CC BY 4.0 (citare l'autore nei crediti).

import_base(gender, prefix) importa, gira il viso verso -Y, porta i pezzi nelle nostre unità
e restituisce un dict {head, ears, eyes, nose, hands, upper, lower}.
adapt(parts, ...) deforma le proporzioni Funko in quelle della guida di stile (characters/_STYLE.md).
"""
import math
import os

import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

import mp_lib as L

BASE_DIR = os.path.join(L.PROJECT, "references", "basemesh")
KEYS = (("upper", "upper"), ("lower", "lower"), ("hand", "hands"), ("ear", "ears"),
        ("eye", "eyes"), ("nose", "nose"), ("head", "head"))


def _part_key(name):
    n = name.lower()
    for kw, key in KEYS:
        if kw in n:
            return key
    return "nose"  # nel maschio il naso si chiama solo "M"


def import_base(gender, prefix):
    folder = os.path.join(BASE_DIR, gender, "source")
    fbx = next(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".fbx"))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx)
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    # il viso guarda +X: ruoto di -90° su Z per farlo guardare -Y
    rot = Matrix.Rotation(math.radians(-90), 4, "Z")
    mws = {o.name: rot @ o.matrix_world.copy() for o in new}  # prima di toccare i genitori
    parts = {}
    for o in new:
        if o.type != "MESH":
            continue
        mw = mws[o.name]
        o.parent = None
        # ricostruisco una mesh pulita (solo vertici e facce): i dati FBX originali
        # (scala negativa, normali personalizzate) non si renderizzano dopo la trasformazione
        verts = [(mw @ v.co)[:] for v in o.data.vertices]
        faces = [tuple(p.vertices) for p in o.data.polygons]
        if mw.determinant() < 0:
            faces = [tuple(reversed(f)) for f in faces]
        me = bpy.data.meshes.new("tmp")
        me.from_pydata(verts, [], faces)
        me.update()
        # oggetto nuovo: quelli importati portano impostazioni FBX che li nascondono al render
        key = _part_key(o.name)
        name = f"{prefix}_{key}"
        me.name = name
        parts[key] = L._link(bpy.data.objects.new(name, me))
    for o in new:
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    return parts


def bbox(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    mn = Vector([min(p[i] for p in pts) for i in range(3)])
    mx = Vector([max(p[i] for p in pts) for i in range(3)])
    return mn, mx


def _xform(objs, fn):
    for o in objs:
        for v in o.data.vertices:
            v.co = fn(v.co.copy())
        o.data.update()


def adapt(parts, height=1.0, head_ratio=0.44, head_w=0.44, head_d=0.39, roundness=0.55,
          jaw_taper=0.06, body_w=1.55, body_d=1.35, hand_scale=1.3):
    """Porta le proporzioni Funko (testa 50%, corpo esile) a quelle Mini Pop (testa ~44%, corpo robusto)."""
    head_objs = [parts[k] for k in ("head", "ears", "eyes", "nose") if k in parts]
    body_objs = [parts[k] for k in ("upper", "lower", "hands") if k in parts]

    # 1) scala uniforme: larghezza testa = head_w, piedi a z=0, centrato
    hmn, hmx = bbox([parts["head"]])
    f = head_w / (hmx.x - hmn.x)
    amn, _ = bbox(head_objs + body_objs)
    cx = (hmn.x + hmx.x) / 2
    cy = (hmn.y + hmx.y) / 2
    _xform(head_objs + body_objs,
           lambda v: Vector(((v.x - cx) * f, (v.y - cy) * f, (v.z - amn.z) * f)))

    # 2) testa: altezza e profondità giuste, poi più tonda (verso un ellissoide) e mento
    hmn, hmx = bbox([parts["head"]])
    chin = hmn.z
    head_h = height * head_ratio
    sz = head_h / (hmx.z - hmn.z)
    sy = head_d / (hmx.y - hmn.y)
    hc_old = (hmn + hmx) / 2
    hc = Vector((0, hc_old.y * sy, height - head_h / 2))
    a, b, c = head_w / 2, head_d / 2, head_h / 2

    def affine(v):
        return Vector((v.x, (v.y - hc_old.y) * sy + hc.y, (v.z - hc_old.z) * sz + hc.z))

    def morph(v):
        d = v - hc
        if d.length > 1e-6:
            n = d.normalized()
            t = 1 / math.sqrt((n.x / a) ** 2 + (n.y / b) ** 2 + (n.z / c) ** 2)
            v = v.lerp(hc + n * t, roundness)
        k = max(0.0, -(v.z - hc.z) / c)
        v.x = hc.x + (v.x - hc.x) * (1 - jaw_taper * k * k)
        return v

    _xform(head_objs, affine)
    head = parts["head"]
    old = [v.co.copy() for v in head.data.vertices]
    _xform([head], morph)
    kd = KDTree(len(old))
    for i, co in enumerate(old):
        kd.insert(co, i)
    kd.balance()
    # orecchie (e altri pezzi): ogni lato segue lo spostamento del punto di testa più vicino
    for o in head_objs:
        if o is head:
            continue
        for side in (-1, 0, 1):
            vs = [v for v in o.data.vertices
                  if (side == 0 and abs(v.co.x) < 0.02) or (side and v.co.x * side >= 0.02)]
            if not vs:
                continue
            cen = sum((v.co for v in vs), Vector()) / len(vs)
            _, i, _ = kd.find(cen)
            delta = head.data.vertices[i].co - old[i]
            for v in vs:
                v.co += delta
        o.data.update()

    # 3) corpo: altezza fino al mento, più largo e profondo (statuetta robusta)
    bmn, bmx = bbox(body_objs)
    body_top = height - head_h + 0.03   # il collo entra un po' nella testa
    szb = body_top / (chin - bmn.z) if chin > bmn.z else 1.0

    def body_fn(v):
        return Vector((v.x * body_w, v.y * body_d, (v.z - bmn.z) * szb))

    _xform(body_objs, body_fn)

    # 4) mani più grandi, scalate attorno al proprio centro (una per lato)
    if "hands" in parts:
        hands = parts["hands"]
        for side in (-1, 1):
            vs = [v for v in hands.data.vertices if v.co.x * side > 0]
            if not vs:
                continue
            cen = sum((v.co for v in vs), Vector()) / len(vs)
            for v in vs:
                v.co = cen + (v.co - cen) * hand_scale
        hands.data.update()

    return {"head_center": hc, "head_h": head_h, "chin": height - head_h}


def smooth_all(parts, levels=2):
    for o in parts.values():
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        if not any(m.type == "SUBSURF" for m in o.modifiers):
            m = o.modifiers.new("Subsurf", "SUBSURF")
            m.levels = m.render_levels = levels
