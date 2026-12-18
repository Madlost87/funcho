"""Modifiche ai vestiti del modello base, fatte sul corpo a riposo prima dello scheletro
(da passare a basemesh.build_base(..., prep=fn)), così i pesi si calcolano sulla forma finale.

cut_sleeves(upper, frac, hem)  maniche corte: dal taglio in giù il braccio diventa pelle,
                               con un orlo in rilievo (geometria vera, non texture).
belly(upper, amount, ...)      pancetta: spinge in avanti la parte bassa della maglia.
cut_shoes(lower, top, sole)    scarpe/scarponcini: zona 1 = tomaia, zona 2 = suola, con orlo dei
                               pantaloni che ricade sulla scarpa.
widen_legs(lower, amount)      pantaloni più larghi (cargo), soprattutto attorno al ginocchio.
--- dopo la posa (oggetti rigidi attaccati alle ossa) ---
belt(prefix, arm, objs, z, ...) cintura che segue il giro vita reale del corpo in posa.
kneepad(prefix, arm, lower, side, ...) ginocchiera sul davanti del ginocchio piegato.
Le parti di pelle sono segnate nell'attributo di faccia "mp_skin", le altre zone in "mp_zone"
(vedi basemesh.paint).
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import mp_lib as L
import rig as R


def _mirror(v, sx):
    return Vector((v[0] * sx, v[1], v[2]))


def _arm_axis(joints, sx, frac):
    """Punto e direzione del taglio: frac 0 = spalla, 1 = gomito, 2 = polso."""
    sh, el, wr = (_mirror(joints[k], sx) for k in ("shoulder", "elbow", "wrist"))
    if frac <= 1:
        return sh + (el - sh) * frac, (el - sh).normalized()
    return el + (wr - el) * (frac - 1), (wr - el).normalized()


def _arm_faces(bm, skin, c, ax, sx, reach):
    """Facce del braccio sotto il piano (c, ax): partendo dalla pelle della mano di quel lato,
    si allarga alle facce vicine finché toccano la zona sotto il piano (t > -reach).
    Così si segue la superficie del braccio senza saltare sul fianco del busto."""
    seen = {f for f in bm.faces if f[skin] == 1 and f.calc_center_median().x * sx > 0}
    stack = list(seen)
    while stack:
        f = stack.pop()
        for e in f.edges:
            for g in e.link_faces:
                if g in seen:
                    continue
                if max((v.co - c).dot(ax) for v in g.verts) > -reach:
                    seen.add(g)
                    stack.append(g)
    return seen


def cut_sleeves(upper, frac=0.6, hem=0.004, hem_w=0.005, joints=None):
    """Maniche corte (dopo basemesh.weld_hands, che segna la pelle delle mani).
    Taglia il braccio con un piano perpendicolare all'osso a `frac` (0 spalla, 1 gomito,
    2 polso): sotto è pelle, sopra è manica. Le facce del braccio si trovano risalendo dalla
    mano (_arm_faces), non con un cilindro: a riposo il braccio tocca quasi il fianco.
    L'orlo è un anello stretto (largo hem_w) spinto fuori di `hem`: col Subsurf diventa un bordino."""
    J = joints or R.JOINTS_MALE
    bm = bmesh.new()
    bm.from_mesh(upper.data)
    skin = bm.faces.layers.int.get("mp_skin")
    assert skin is not None, "prima basemesh.weld_hands (segna la pelle delle mani)"
    for sx in (1, -1):
        c, ax = _arm_axis(J, sx, frac)
        for off in (0.0, -hem_w):  # due tagli: bordo della pelle e bordo alto dell'orlo
            faces = _arm_faces(bm, skin, c, ax, sx, hem_w + 0.004)
            geom = list(faces) + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=c + ax * off, plane_no=ax, dist=1e-5)
        faces = _arm_faces(bm, skin, c, ax, sx, hem_w + 1e-4)
        hem_vs = set()
        for f in faces:
            t = (f.calc_center_median() - c).dot(ax)
            if t > 0:
                f[skin] = 1
            else:
                hem_vs.update(v for v in f.verts if -hem_w - 1e-4 < (v.co - c).dot(ax) < -1e-4)
        for v in hem_vs:  # anello alto dell'orlo: fuori, lontano dall'asse del braccio
            d = v.co - c
            perp = d - d.dot(ax) * ax
            v.co += perp.normalized() * hem
        n = sum(1 for f in faces if f[skin] == 1)
        print(f"cut_sleeves lato {'L' if sx > 0 else 'R'}: {n} facce di pelle, {len(hem_vs)} vertici d'orlo")
    bm.to_mesh(upper.data)
    bm.free()
    upper.data.update()


def belly(upper, amount=0.02, center=(0.0, 0.40), radius=(0.09, 0.07)):
    """Pancetta: sposta in avanti (-Y) la parte frontale della maglia, con un ovale
    centrato in (x, z) = center, semiassi `radius` (x, z)."""
    cx, cz = center
    rx, rz = radius
    me = upper.data
    for v in me.vertices:
        if v.co.y >= 0:
            continue
        q = ((v.co.x - cx) / rx) ** 2 + ((v.co.z - cz) / rz) ** 2
        if q < 4:
            front = min(1.0, -v.co.y / 0.06)
            v.co.y -= amount * math.exp(-q) * front
    me.update()


def _leg_center(J, sx, z):
    """Asse della gamba a riposo alla quota z (spezzata anca-ginocchio-caviglia)."""
    hip, knee, ank = (_mirror(J[k], sx) for k in ("hip", "knee", "ankle"))
    for a, b in ((knee, hip), (ank, knee)):
        if b.z >= z >= a.z or (a is ank and z < a.z):
            t = (z - a.z) / (b.z - a.z) if b.z != a.z else 0.0
            return a.lerp(b, max(0.0, min(1.0, t)))
    return hip


def cut_shoes(lower, top=0.10, sole=0.016, hem=0.006, hem_w=0.008, scale=1.0, joints=None):
    """Scarpe dal piede del modello base. Taglio orizzontale a `top`: sotto è scarpa (mp_zone 1),
    sotto `sole` è suola (mp_zone 2). L'anello appena sopra il taglio (largo hem_w) esce di `hem`:
    è l'orlo del pantalone che ricade sulla scarpa. scale > 1 = scarpe più massicce (in pianta,
    attorno al centro del piede; sfuma a zero sopra `top`)."""
    J = joints or R.JOINTS_MALE
    if scale != 1.0:
        for sx in (1, -1):
            vs = [v for v in lower.data.vertices if v.co.x * sx > 0 and v.co.z < top * 1.6]
            low = [v.co for v in vs if v.co.z < top * 0.5]
            c = sum(low, Vector()) / len(low)
            for v in vs:
                k = 1.0 if v.co.z < top else 1 - (v.co.z - top) / (top * 0.6)
                f = 1 + (scale - 1) * k
                v.co.x = c.x + (v.co.x - c.x) * f
                v.co.y = c.y + (v.co.y - c.y) * f
                v.co.z *= 1 + (scale - 1) * 0.4 * k
        lower.data.update()
    bm = bmesh.new()
    bm.from_mesh(lower.data)
    zone = bm.faces.layers.int.get("mp_zone") or bm.faces.layers.int.new("mp_zone")
    for z in (sole, top, top + hem_w):
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1), dist=1e-5)
    for f in bm.faces:
        cz = f.calc_center_median().z
        f[zone] = 2 if cz < sole else (1 if cz < top else 0)
    for v in bm.verts:
        if abs(v.co.z - (top + hem_w)) < 1e-4:
            sx = 1 if v.co.x >= 0 else -1
            c = _leg_center(J, sx, v.co.z)
            d = Vector((v.co.x - c.x, v.co.y - c.y, 0))
            if d.length > 1e-6:
                v.co += d.normalized() * hem
    bm.to_mesh(lower.data)
    bm.free()
    lower.data.update()


def widen_legs(lower, amount=0.012, z0=0.10, z1=0.27, peak=0.16, inner=0.35, joints=None):
    """Pantaloni più larghi: spinge i vertici delle gambe lontano dall'asse della gamba, con un
    massimo a quota `peak` e zero a z0/z1. Verso l'altra gamba spinge meno (`inner`)."""
    J = joints or R.JOINTS_MALE
    for v in lower.data.vertices:
        z = v.co.z
        if not (z0 < z < z1):
            continue
        k = (z - z0) / (peak - z0) if z < peak else (z1 - z) / (z1 - peak)
        k = math.sin(max(0.0, min(1.0, k)) * math.pi / 2)
        sx = 1 if v.co.x >= 0 else -1
        c = _leg_center(J, sx, z)
        d = Vector((v.co.x - c.x, v.co.y - c.y, 0))
        if d.length < 1e-6:
            continue
        w = 1.0 if d.x * sx > 0 else inner
        v.co += d.normalized() * amount * k * w
    lower.data.update()


def _hit_outer(objs, origin, direction):
    """Primo punto colpito arrivando da fuori (sugli oggetti in posa): (distanza, punto, normale)."""
    dg = bpy.context.evaluated_depsgraph_get()
    best = None
    for o in objs:
        inv = o.matrix_world.inverted()
        ok, loc, nrm, _ = o.evaluated_get(dg).ray_cast(inv @ origin, inv.to_3x3() @ direction)
        if ok:
            p = o.matrix_world @ loc
            dist = (p - origin).length
            if best is None or dist < best[0]:
                best = (dist, p, (o.matrix_world.to_3x3() @ nrm).normalized())
    return best


def belt(prefix, arm, objs, z, material, height=0.026, thickness=0.007, gap=0.001, n=72,
         bone="hips"):
    """Cintura: anello a sezione rettangolare che segue il giro vita del corpo in posa alla quota z
    (raggi dall'esterno verso l'asse del corpo). Attaccata all'osso `bone`. Restituisce
    (oggetto, punti) — i punti (posizione, normale) servono per fibbia, passanti, borselli."""
    bpy.context.view_layer.update()
    ctr = arm.matrix_world @ arm.pose.bones[bone].head
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        d = Vector((math.sin(a), -math.cos(a), 0))  # i = 0 davanti (-Y)
        hit = _hit_outer(objs, Vector((ctr.x, ctr.y, z)) + d * 0.6, -d)
        if hit:
            pts.append((hit[1], Vector((hit[2].x, hit[2].y, 0)).normalized()))
    bm = bmesh.new()
    rings = []
    for p, nrm in pts:
        o_in, o_out = p + nrm * gap, p + nrm * (gap + thickness)
        rings.append([bm.verts.new(o_in + Vector((0, 0, -height / 2))),
                      bm.verts.new(o_out + Vector((0, 0, -height / 2))),
                      bm.verts.new(o_out + Vector((0, 0, height / 2))),
                      bm.verts.new(o_in + Vector((0, 0, height / 2)))])
    for i in range(len(rings)):
        r0, r1 = rings[i], rings[(i + 1) % len(rings)]
        for k in range(4):
            bm.faces.new((r0[k], r0[(k + 1) % 4], r1[(k + 1) % 4], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    obj = L._obj_from_bm(f"{prefix}_belt", bm)
    obj.data.materials.append(material)
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = thickness * 0.3, 2
    for p in obj.data.polygons:
        p.use_smooth = True
    R.attach(arm, [obj], bone)
    return obj, pts


def surface_frame(p, n, up=(0, 0, 1)):
    """Matrice per appoggiare un oggetto su una superficie: locale -Y = normale uscente n,
    Z = verso l'alto, X = tangente. (Gli oggetti di props.py hanno il davanti verso -Y.)"""
    n, up = Vector(n).normalized(), Vector(up)
    t = up.cross(n).normalized()
    up = n.cross(t).normalized()
    m = Matrix((t, -n, up)).transposed().to_4x4()
    m.translation = p
    return m


def kneepad(prefix, arm, lower, side, material, size=(0.075, 0.09, 0.026), lift=0.012, dome=0.9):
    """Ginocchiera: cuscinetto arrotondato sul davanti del ginocchio in posa (direzione esterna
    della piega), appoggiato alla superficie dei pantaloni. Attaccata all'osso della tibia."""
    import bpy
    import mp_lib as L
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    th, sh = arm.pose.bones[f"thigh.{side}"], arm.pose.bones[f"shin.{side}"]
    knee = mw @ sh.head
    a = (mw @ th.tail - mw @ th.head).normalized()
    b = (mw @ sh.tail - mw @ sh.head).normalized()
    front = a - b
    if front.length < 0.2:
        front = Vector((0, -1, 0))
    front = (front - front.dot(b) * b).normalized() if abs(front.dot(b)) < 0.99 else front.normalized()
    up = (-b + -a).normalized()
    hit = _hit_outer([lower], knee + front * 0.3, -front)
    base = hit[1] if hit else knee + front * 0.04
    w, h, t = size
    pad = L.rbox(f"{prefix}_kneepad_{side.lower()}", (0, 0, 0), (w, t, h), t * 0.45, material, segs=4)
    bm = bmesh.new()  # bombatura: il centro sporge, i bordi restano appoggiati
    bm.from_mesh(pad.data)
    for v in bm.verts:
        r = (v.co.x / (w / 2)) ** 2 + (v.co.z / (h / 2)) ** 2
        if v.co.y < 0:
            v.co.y -= t * dome * max(0.0, 1 - r)
    bm.to_mesh(pad.data)
    bm.free()
    x = up.cross(-front).normalized()
    rot = Matrix((x, -front, up)).transposed().to_4x4()
    pad.matrix_world = Matrix.Translation(base + front * t * 0.35 + up * lift) @ rot
    sub = pad.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = sub.render_levels = 2
    for p in pad.data.polygons:
        p.use_smooth = True
    objs = [pad]
    R.attach(arm, objs, f"shin.{side}")
    return objs
