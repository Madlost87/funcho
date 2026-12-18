"""Scheletro semplice per i modelli base adattati e pose con cinematica inversa (IK).

detect_fingers(hands)      trova base e punta di ogni dito sulla mesh delle mani (taglio a quote).
build_rig(prefix, joints, fingers)  crea l'armatura (bacino, busto, collo, braccia, gambe, dita).
skin(arm, objs, sync)      pesi automatici + pesi copiati nelle sovrapposizioni tra pezzi
                           (sync_weights) + correttivi per pieghe morbide (add_correctives).
grip_frame / hold          oggetti impugnati: seguono il pugno e la posa.
pose(arm, targets)         mette in posa: polsi/caviglie verso i punti dati, gomiti/ginocchia
                           piegati verso i "poli"; mani, piedi e dita (pugno) a parte.
Le giunture di default (JOINTS_MALE) sono misurate sul modello base maschile adattato
(adulto 1.0 m, viso verso -Y). Lato L = +X (sinistra del personaggio), R = -X.
"""
import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import mp_lib as L

JOINTS_MALE = dict(
    pelvis=(0, 0.0, 0.27), spine=(0, 0.0, 0.36), chest=(0, 0.0, 0.47), neck=(0, 0.0, 0.58),
    head=(0, 0.0, 0.64), head_top=(0, 0.0, 0.95),
    shoulder=(0.145, 0.0, 0.54), elbow=(0.19, 0.012, 0.44), wrist=(0.205, 0.0, 0.36),
    hand_end=(0.205, 0.0, 0.20),
    hip=(0.07, 0.0, 0.27), knee=(0.08, -0.012, 0.15), ankle=(0.09, 0.0, 0.06),
    ball=(0.093, -0.06, 0.03), toe=(0.095, -0.115, 0.025),
)


def _mirror(v, sx):
    return Vector((v[0] * sx, v[1], v[2]))


def _mode(obj, mode):
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.view_layer.objects:
        o.select_set(o is obj)
    bpy.ops.object.mode_set(mode=mode)


FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def detect_fingers(hands, cuts=None):
    """Per ogni mano (R: x<0, L: x>0) taglia la mesh a quote decrescenti finché le dita
    risultano separate (5 pezzi), poi restituisce {lato: {dito: (base, punta)}} in coord. mondo.
    Pollice = il pezzo più lontano dagli altri; le altre dita ordinate da davanti (-Y) a dietro."""
    mw = hands.matrix_world
    bm = bmesh.new()
    bm.from_mesh(hands.data)
    bm.verts.ensure_lookup_table()
    out = {}
    for side, sx in (("R", -1), ("L", 1)):
        side_v = [v for v in bm.verts if v.co.x * sx > 0]
        zmax = max(v.co.z for v in side_v)
        zmin = min(v.co.z for v in side_v)
        found = None
        for t in [i / 40 for i in range(8, 30)]:  # quote dal 20% al 75% dell'altezza della mano
            zc = zmin + (zmax - zmin) * t
            sel = {v.index for v in side_v if v.co.z < zc}
            seen, comps = set(), []
            for i in sel:
                if i in seen:
                    continue
                stack, comp = [i], []
                while stack:
                    j = stack.pop()
                    if j in seen:
                        continue
                    seen.add(j)
                    comp.append(j)
                    for e in bm.verts[j].link_edges:
                        k = e.other_vert(bm.verts[j]).index
                        if k in sel and k not in seen:
                            stack.append(k)
                comps.append(comp)
            comps = [c for c in comps if len(c) >= 6]
            if len(comps) == 5:
                found = (zc, comps)  # continua a salire: la quota più alta con 5 dita separate
        if not found:
            raise RuntimeError(f"dita non trovate sulla mano {side}")
        zc, comps = found
        info = []
        for c in comps:
            pts = [mw @ bm.verts[i].co for i in c]
            ring = [p for p in pts if p.z > zc - 0.012] or pts
            base = sum(ring, Vector()) / len(ring) + Vector((0, 0, 0.008))
            tip = min(pts, key=lambda p: p.z)
            info.append((base, tip))
        cx = sorted(b.x for b, _ in info)[2]
        thumb = max(info, key=lambda bt: abs(bt[0].x - cx))
        rest = sorted([bt for bt in info if bt is not thumb], key=lambda bt: bt[0].y)
        out[side] = dict(zip(FINGERS, [thumb] + rest))
    bm.free()
    return out


def build_rig(prefix, joints=None, fingers=None):
    J = {k: Vector(v) for k, v in (joints or JOINTS_MALE).items()}
    data = bpy.data.armatures.new(f"{prefix}_rig")
    arm = L._link(bpy.data.objects.new(f"{prefix}_rig", data))
    _mode(arm, "EDIT")
    eb = data.edit_bones

    def bone(name, head, tail, parent=None, connect=False, inherit_rot=True):
        b = eb.new(name)
        b.head, b.tail = head, tail
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        b.use_inherit_rotation = inherit_rot
        return b

    bone("root", Vector((0, 0, 0)), Vector((0, -0.12, 0)))       # sposta tutta la figura
    bone("hips", J["pelvis"], J["spine"], "root")                  # bacino
    bone("spine", J["spine"], J["chest"], "hips", True)            # colonna bassa
    bone("chest", J["chest"], J["neck"], "spine", True)            # torace
    bone("neck", J["neck"], J["head"], "chest", True)              # collo
    bone("head", J["head"], J["head_top"], "neck", True)           # testa (rigida)
    for s, sx in (("L", 1), ("R", -1)):
        m = lambda k: _mirror(J[k], sx)  # noqa: E731
        bone(f"shoulder.{s}", J["neck"] + Vector((0, 0, -0.03)), m("shoulder"), "chest")
        bone(f"upper_arm.{s}", m("shoulder"), m("elbow"), f"shoulder.{s}", True)
        bone(f"forearm.{s}", m("elbow"), m("wrist"), f"upper_arm.{s}", True)
        if fingers:
            fs = fingers[s]
            knuckles = sum((fs[f][0] for f in FINGERS[1:]), Vector()) / 4
            hand = bone(f"hand.{s}", m("wrist"), knuckles, f"forearm.{s}", True)
            palm_n = Vector((-sx, 0, 0))  # il palmo guarda verso il corpo
            hand.align_roll(palm_n)
            for f in FINGERS:
                base, tip = fs[f]
                mid = base.lerp(tip, 0.5)
                par = f"hand.{s}"
                for i, (a, b) in enumerate(((base, mid), (mid, tip))):
                    fb = bone(f"{f}{i + 1}.{s}", a, b, par, i > 0)
                    # asse Z locale verso il palmo: ruotare su X piega il dito verso il palmo
                    # pollice: si chiude all'indietro (+Y) sopra le dita piegate
                    fb.align_roll(palm_n if f != "thumb" else Vector((0, 1, 0)))
                    par = fb.name
        else:
            bone(f"hand.{s}", m("wrist"), m("hand_end"), f"forearm.{s}", True)
        bone(f"thigh.{s}", m("hip"), m("knee"), "hips")                    # anca -> ginocchio
        bone(f"shin.{s}", m("knee"), m("ankle"), f"thigh.{s}", True)       # ginocchio -> caviglia
        # il piede non eredita la rotazione: resta appoggiato a terra quando la gamba si piega
        bone(f"foot.{s}", m("ankle"), m("ball"), f"shin.{s}", True, inherit_rot=False)
        bone(f"toe.{s}", m("ball"), m("toe"), f"foot.{s}", True)           # punta del piede
    _mode(arm, "OBJECT")
    arm.data.display_type = "STICK"
    return arm


def skin(arm, objs, sync=(), correct=True):
    """Pesi automatici (heat) per ogni mesh, poi:
    - sync: coppie (principale, secondario) di pezzi che si sovrappongono (es. braccio/mano,
      busto/pantaloni): nella zona di sovrapposizione il secondario copia i pesi del principale,
      così i due pezzi si muovono insieme senza strappi né compenetrazioni;
    - correct: "conserva volume" + smussatura correttiva, per pieghe morbide a gomiti e ginocchia."""
    for o in objs:
        bpy.context.view_layer.objects.active = arm
        for x in bpy.context.view_layer.objects:
            x.select_set(x is o or x is arm)
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        if not o.vertex_groups:
            print("ATTENZIONE: pesi automatici non riusciti su", o.name)
    for src, dst in sync:
        sync_weights(src, dst)
    if correct:
        for o in objs:
            add_correctives(o)


def add_correctives(o, factor=0.5, iterations=8):
    am = next((m for m in o.modifiers if m.type == "ARMATURE"), None)
    if am is None:
        return
    am.use_deform_preserve_volume = True  # niente "tubo strizzato" alle articolazioni
    cs = o.modifiers.new("CorrectiveSmooth", "CORRECTIVE_SMOOTH")
    cs.factor, cs.iterations = factor, iterations
    cs.smooth_type = "LENGTH_WEIGHTED"
    cs.rest_source = "ORCO"
    o.modifiers.move(len(o.modifiers) - 1, list(o.modifiers).index(am) + 1)


def sync_weights(src, dst, r0=0.012, r1=0.03):
    """I vertici di dst entro r0 dalla superficie di src prendono i pesi di src (interpolati
    sulla faccia più vicina); tra r0 e r1 sfumano verso i propri pesi."""
    from mathutils.bvhtree import BVHTree
    sme, dme = src.data, dst.data
    bvh = BVHTree.FromPolygons([src.matrix_world @ v.co for v in sme.vertices],
                               [tuple(p.vertices) for p in sme.polygons])
    sname = {g.index: g.name for g in src.vertex_groups}
    sw = [{sname[g.group]: g.weight for g in v.groups} for v in sme.vertices]
    changed = 0
    for v in dme.vertices:
        co = dst.matrix_world @ v.co
        loc, _, fi, dist = bvh.find_nearest(co)
        if loc is None or dist > r1:
            continue
        poly = sme.polygons[fi]
        acc, tot = {}, 0.0
        for vi in poly.vertices:
            w = 1.0 / ((src.matrix_world @ sme.vertices[vi].co - loc).length + 1e-5)
            tot += w
            for n, x in sw[vi].items():
                acc[n] = acc.get(n, 0.0) + w * x
        src_w = {n: x / tot for n, x in acc.items()}
        t = 1.0 if dist <= r0 else (r1 - dist) / (r1 - r0)
        own = {dst.vertex_groups[g.group].name: g.weight for g in v.groups}
        for n in set(own) | set(src_w):
            val = (1 - t) * own.get(n, 0.0) + t * src_w.get(n, 0.0)
            vg = dst.vertex_groups.get(n) or dst.vertex_groups.new(name=n)
            if val > 1e-4:
                vg.add([v.index], val, "REPLACE")
            elif n in own:
                vg.remove([v.index])
        changed += 1
    print(f"sync_weights {src.name} -> {dst.name}: {changed} vertici")


def attach(arm, objs, bone):
    """Attacca oggetti rigidi (testa, occhi, accessori) a un osso, senza deformarli."""
    bpy.context.view_layer.update()
    for o in objs:
        mw = o.matrix_world.copy()
        o.parent = arm
        o.parent_type = "BONE"
        o.parent_bone = bone
        bpy.context.view_layer.update()
        o.matrix_world = mw


def grip_frame(arm, side, along=0.55, palm=0.022):
    """Sistema di riferimento della presa nel pugno (dopo pose): origine al centro del pugno,
    colonne X = asse della presa (attraverso il palmo), Y = verso le nocche, Z = verso il palmo.
    Un oggetto impugnato ha il manico lungo X."""
    bpy.context.view_layer.update()
    pb = arm.pose.bones[f"hand.{side}"]
    m = arm.matrix_world @ pb.matrix
    x, y, z = (m.to_3x3().col[i].normalized() for i in range(3))
    c = m.translation + y * pb.length * along + z * palm
    f = Matrix.Identity(4)
    for i, v in enumerate((x, y, z)):
        f.col[i][:3] = v
    f.col[3][:3] = c
    return f


def hold(arm, side, objs, up=(0, 0, 1), along=0.55, palm=0.022):
    """Mette in mano oggetti costruiti con il manico lungo il loro asse Z locale e la presa
    nell'origine: l'asse Z va lungo l'asse della presa, verso `up` (es. lama del frattazzo in alto).
    Gli oggetti vengono poi attaccati all'osso della mano e seguono la posa."""
    f = grip_frame(arm, side, along, palm)
    x, y, z = (f.col[i].to_3d() for i in range(3))
    if x.dot(Vector(up)) < 0:
        x, z = -x, -z
    rot = Matrix.Identity(4)
    for i, v in enumerate((y, z, x)):  # locale X -> nocche, Y -> palmo, Z -> asse presa
        rot.col[i][:3] = v
    rot.col[3][:3] = f.col[3].to_3d()
    for o in objs:
        if o.parent is None:
            o.matrix_world = rot @ o.matrix_world
    attach(arm, [o for o in objs if o.parent is None], f"hand.{side}")


def _ik(arm, bone, target, pole, chain=2):
    t = L.empty(f"{arm.name}_ik_{bone}", target)
    p = L.empty(f"{arm.name}_pole_{bone}", pole)
    c = arm.pose.bones[bone].constraints.new("IK")
    c.target, c.pole_target, c.chain_count = t, p, chain
    return c


def _best_pole_angle(arm, c, mid_bone, pole):
    """Prova gli angoli di polo e tiene quello che porta gomito/ginocchio più vicino al polo."""
    best = None
    for deg in range(-180, 180, 15):
        c.pole_angle = math.radians(deg)
        bpy.context.view_layer.update()
        joint = arm.matrix_world @ arm.pose.bones[mid_bone].head
        d = (joint - Vector(pole)).length
        if best is None or d < best[0]:
            best = (d, deg)
    c.pole_angle = math.radians(best[1])
    bpy.context.view_layer.update()


def pose(arm, targets):
    """targets: dict con chiavi tra
       wrist.L/R, elbow_pole.L/R, ankle.L/R, knee_pole.L/R  -> posizioni (x, y, z)
       hand_aim.L/R                                          -> punto verso cui punta la mano
       fist.L/R                                              -> chiusura delle dita in gradi per falange
       hips_offset                                           -> spostamento del bacino (x, y, z) in metri
       hand_rot.L/R, foot_rot.L/R, toe_rot.L/R, hips_rot,
       spine_rot, chest_rot, neck_rot, head_rot              -> rotazioni XYZ in gradi
    """
    if "hips_offset" in targets:  # sposta il bacino (coordinate mondo): abbassarlo piega le ginocchia
        pb = arm.pose.bones["hips"]
        pb.location = pb.bone.matrix_local.to_3x3().inverted() @ Vector(targets["hips_offset"])
        bpy.context.view_layer.update()
    for s in ("L", "R"):
        if f"wrist.{s}" in targets:
            pole = targets.get(f"elbow_pole.{s}", (0.4 * (1 if s == "L" else -1), 0.3, 0.4))
            c = _ik(arm, f"forearm.{s}", targets[f"wrist.{s}"], pole)
            _best_pole_angle(arm, c, f"forearm.{s}", pole)
        if f"ankle.{s}" in targets:
            pole = targets.get(f"knee_pole.{s}", (0.1 * (1 if s == "L" else -1), -0.5, 0.15))
            c = _ik(arm, f"shin.{s}", targets[f"ankle.{s}"], pole)
            _best_pole_angle(arm, c, f"shin.{s}", pole)
    for s in ("L", "R"):  # mani che puntano verso un punto (pugni dritti, mani in avanti)
        if f"hand_aim.{s}" in targets:
            t = L.empty(f"{arm.name}_aim_hand.{s}", targets[f"hand_aim.{s}"])
            c = arm.pose.bones[f"hand.{s}"].constraints.new("DAMPED_TRACK")
            c.target = t
            c.track_axis = "TRACK_Y"
    for s in ("L", "R"):  # pugno: piega ogni falange dello stesso angolo (pollice a metà)
        if f"fist.{s}" in targets:
            ang = targets[f"fist.{s}"]
            for f in FINGERS:
                for i in (1, 2):
                    name = f"{f}{i}.{s}"
                    if name in arm.pose.bones:
                        pb = arm.pose.bones[name]
                        pb.rotation_mode = "XYZ"
                        pb.rotation_euler = Euler((math.radians(ang * (0.6 if f == "thumb" else 1)), 0, 0))
    for key, bone in (("hand_rot.L", "hand.L"), ("hand_rot.R", "hand.R"),
                      ("foot_rot.L", "foot.L"), ("foot_rot.R", "foot.R"),
                      ("chest_rot", "chest"), ("spine_rot", "spine"), ("hips_rot", "hips"),
                      ("neck_rot", "neck"), ("head_rot", "head"),
                      ("toe_rot.L", "toe.L"), ("toe_rot.R", "toe.R")):
        if key in targets:
            pb = arm.pose.bones[bone]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler([math.radians(a) for a in targets[key]])
    bpy.context.view_layer.update()
