"""Import e adattamento dei modelli base Funko (Louqeekon, Sketchfab, CC BY 4.0).

Fonti: references/basemesh/{male,female}/source/*.fbx
  - "Funko Base Male"   https://sketchfab.com/3d-models/funko-base-male-33f0e00315224e099519af6dac9d5569
  - "Funko Base Female" https://sketchfab.com/3d-models/funko-base-female-951d2ed7d6264019adc835d6e80d92cd
  Autore: Louqeekon — licenza CC BY 4.0 (citare l'autore nei crediti).

build_base(gender, prefix)  tutto in uno: import + proporzioni + mani saldate + scheletro + pesi.
import_base(gender, prefix) importa, gira il viso verso -Y, porta i pezzi nelle nostre unità
e restituisce un dict {head, ears, eyes, nose, hands, upper, lower}.
adapt(parts, ...) deforma le proporzioni Funko in quelle della guida di stile (characters/_STYLE.md).
paint(parts, skin, clothes)  materiali (vestito/pelle) rispettando le mani saldate.
tweak_ears(parts, scale, dz, out)  orecchie più grandi / basse / sporgenti.
close_seams(obj)  salda i gusci della testa (davanti/dietro), aperti nel modello base.
weld_hands(parts)  salda le mani al busto in un'unica superficie (niente strappi al polso).
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

import mp_lib as L
import rig as R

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


def tweak_ears(parts, scale=1.0, dz=0.0, out=0.0):
    """Orecchie più grandi/basse/sporgenti: ognuna scalata attorno al proprio centro, abbassata
    di dz (negativo = più in basso) e allontanata dalla testa di `out`. Prima dello scheletro."""
    ears = parts.get("ears")
    if not ears:
        return
    me = ears.data
    for side in (-1, 1):
        vs = [v for v in me.vertices if v.co.x * side > 0]
        cen = sum((v.co for v in vs), Vector()) / len(vs)
        for v in vs:
            v.co = cen + (v.co - cen) * scale + Vector((side * out, 0, dz))
    me.update()


def close_seams(obj, dist=0.003):
    """Salda i bordi aperti che combaciano (entro `dist`). La testa del modello base è fatta di due
    gusci, davanti e dietro, separati da una fessura di ~1.5 mm sul piano laterale: con la
    suddivisione e la scultura la fessura si apre. Tocca solo i vertici di bordo."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bv = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bv, dist=dist)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    print(f"close_seams {obj.name}: saldati {n0 - len(obj.data.vertices)} vertici")


def _boundary_loops(bm):
    """Anelli di bordo aperti: lista di (vertici, spigoli)."""
    seen, loops = set(), []
    for e in bm.edges:
        if not e.is_boundary or e in seen:
            continue
        stack, edges = [e], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            edges.append(x)
            for v in x.verts:
                stack += [y for y in v.link_edges if y.is_boundary and y not in seen]
        loops.append(({v for x in edges for v in x.verts}, edges))
    return loops


def weld_hands(parts, gap=0.006):
    """Salda le mani al busto: il polsino della mano del modello base è un tubo separato che sale
    nascosto dentro la manica fin oltre il gomito, e ai polsi piegati si stacca o buca la manica.
    Per lato: taglia la mano con un piano `gap` sotto l'anello aperto della manica, la unisce
    al busto e collega i due anelli con un ponte di facce. Le facce della mano
    (non quelle del ponte, che fa da bordo della manica) sono segnate nell'attributo di faccia "mp_skin" = 1 (material_index si perde finché il mesh
    non ha slot): paint() lo usa per mettere la pelle. parts["hands"] viene tolto."""
    up, hands = parts["upper"], parts.pop("hands")
    assert up.matrix_world == Matrix() and hands.matrix_world == Matrix(), "matrici non identità"
    bm = bmesh.new()
    bm.from_mesh(up.data)
    skin_l = bm.faces.layers.int.get("mp_skin") or bm.faces.layers.int.new("mp_skin")
    wrist = [lp for lp in _boundary_loops(bm) if abs(sum(v.co.x for v in lp[0]) / len(lp[0])) > 0.1]
    hb = bmesh.new()
    hb.from_mesh(hands.data)
    planes = []
    for vs, _ in wrist:
        c = sum((v.co for v in vs), Vector()) / len(vs)
        pts = [v.co for v in vs]
        # normale del piano dell'anello (metodo di Newell, l'anello va ordinato attorno al centro)
        u = (pts[0] - c).normalized()
        w0 = Vector((0, 0, 1)).cross(u)
        pts.sort(key=lambda p: math.atan2((p - c).dot(w0), (p - c).dot(u)))
        n = Vector()
        for i, p in enumerate(pts):
            q = pts[(i + 1) % len(pts)]
            n += Vector(((p.y - q.y) * (p.z + q.z), (p.z - q.z) * (p.x + q.x), (p.x - q.x) * (p.y + q.y)))
        n.normalize()
        if n.z > 0:  # verso la mano (in basso)
            n = -n
        planes.append((c, n))
        side = [g for g in hb.verts[:] + hb.edges[:] + hb.faces[:]
                if (g.co if isinstance(g, bmesh.types.BMVert) else
                    sum((v.co for v in g.verts), Vector()) / len(g.verts)).x * c.x > 0]
        bmesh.ops.bisect_plane(hb, geom=side, plane_co=c + n * gap, plane_no=-n, clear_outer=True)
    tmp = bpy.data.meshes.new("_hands_cut")
    hb.to_mesh(tmp)
    hb.free()
    nv, nf = len(bm.verts), len(bm.faces)
    bm.from_mesh(tmp)
    bpy.data.meshes.remove(tmp)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    for f in bm.faces[nf:]:
        f[skin_l] = 1
    new = set(bm.verts[nv:])
    for c, n in planes:
        hand_loop = min((lp for lp in _boundary_loops(bm) if lp[0] & new),
                        key=lambda lp: (sum((v.co for v in lp[0]), Vector()) / len(lp[0]) - c).length)
        arm_loop = min((lp for lp in _boundary_loops(bm) if not lp[0] & new),
                       key=lambda lp: (sum((v.co for v in lp[0]), Vector()) / len(lp[0]) - c).length)
        res = bmesh.ops.bridge_loops(bm, edges=hand_loop[1] + arm_loop[1])
        for f in res["faces"]:  # il ponte è manica: il confine pelle/vestito resta sul taglio piano
            f[skin_l] = 0
            f.smooth = True
    bm.to_mesh(up.data)
    bm.free()
    up.data.update()
    bpy.data.objects.remove(hands)
    print(f"weld_hands: mani saldate a {up.name}, {len(planes)} polsi")


def paint(parts, skin, clothes=None, zones=None):
    """Materiali del modello base. clothes = {"upper": mat, "lower": mat}; tutto il resto è pelle.
    Slot: 0 = vestito, 1 = pelle (facce con "mp_skin" = 1, es. mani e braccia dopo weld_hands e
    garments.cut_sleeves), poi le zone: zones = {"lower": {1: scarpe, 2: suole}} secondo
    l'attributo di faccia "mp_zone" (garments.cut_shoes)."""
    clothes, zones = clothes or {}, zones or {}
    for k, o in parts.items():
        me = o.data
        me.materials.clear()
        me.materials.append(clothes.get(k, skin))
        sk, zn = me.attributes.get("mp_skin"), me.attributes.get("mp_zone")
        if sk is None and zn is None:
            continue
        me.materials.append(skin)
        n = len(me.polygons)
        idx = [0] * n
        if zn is not None and k in zones:
            zv = [0] * n
            zn.data.foreach_get("value", zv)
            slot = {}
            for z, m in sorted(zones[k].items()):
                me.materials.append(m)
                slot[z] = len(me.materials) - 1
            idx = [slot.get(z, 0) for z in zv]
        if sk is not None:
            sv = [0] * n
            sk.data.foreach_get("value", sv)
            idx = [1 if s else i for s, i in zip(sv, idx)]
        me.polygons.foreach_set("material_index", idx)

def smooth_all(parts, levels=2):
    for o in parts.values():
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        if not any(m.type == "SUBSURF" for m in o.modifiers):
            m = o.modifiers.new("Subsurf", "SUBSURF")
            m.levels = m.render_levels = levels


def build_base(gender, prefix, rigged=True, joints=None, prep=None, **adapt_kw):
    """Modello base pronto per un personaggio: importato, adattato alle proporzioni,
    con scheletro completo (bacino, colonna, collo, testa, braccia, dita, gambe, piedi)
    e pesi automatici. Restituisce (parts, info, arm); arm è None se rigged=False.
    Gli occhi del modello base (dischi piatti) vengono tolti: si usano quelli di face.py.
    prep(parts): modifiche alla forma (maniche, pancia… vedi garments.py) fatte a riposo,
    dopo la saldatura delle mani e prima dei pesi."""
    parts = import_base(gender, prefix)
    info = adapt(parts, **adapt_kw)
    close_seams(parts["head"])
    if "eyes" in parts:
        bpy.data.objects.remove(parts.pop("eyes"))
    arm = None
    if rigged:
        fingers = R.detect_fingers(parts["hands"])
        weld_hands(parts)
        if prep:
            prep(parts)
        arm = R.build_rig(prefix, joints, fingers)
        R.skin(arm, [parts["upper"], parts["lower"]], sync=[(parts["upper"], parts["lower"])])
        R.attach(arm, [parts[k] for k in ("head", "ears", "nose") if k in parts], "head")
        arm.hide_render = True
    smooth_all(parts)
    return parts, info, arm
