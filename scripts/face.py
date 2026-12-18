"""Viso Mini Pop sul modello base, guidato dalla reference.

L'idea: i tratti del viso si indicano in PIXEL sulla reference (dove sono sopracciglia, bocca,
rughe) e si portano sul 3D con un raggio dalla camera (RefMap). Le rughe e le pieghe si possono
anche scolpire in automatico dalla mappa di dettaglio di scripts/depth_from_ref.py.

densify(obj, levels)                 rende il mesh fitto (applica la suddivisione) per poterlo scolpire
RefMap(head, ref_size, ref_chin, ref_top_y, ref_row)
                                     abbina pixel della reference e punti 3D (taratura su mento e fronte)
add_eyes(prefix, head, hc, ...)      occhi lucidi (posizione libera o da pixel con RefMap.eyes)
eye_sockets(head, rm, eyes_px, r_px, depth)  orbite a fondo piatto dove appoggiare gli occhi
eyelids(prefix, eye, material, ...)  palpebra superiore (e inferiore) a guscio sopra l'occhio
tube_on_surface(name, rm, head, px, radii, material, lift)
                                     tubo che segue la superficie (sopracciglia, rughe in rilievo)
carve(head, rm, px, depth, width, ...) incide un solco lungo una curva (bocca, pieghe)
bump(head, rm, px, radius_px, height, ...) rilievo (o conca se height < 0) tondo: naso, narici,
                                     guance, fossette — scolpiti nella testa, senza pezzi separati
relief_from_map(head, rm, detail_png, crop, amp, ...)
                                     scolpisce sul viso il dettaglio stimato dalle ombre della reference
hair_mask(ref_png, ...)              dove la reference mostra capelli (colore dei capelli)
hair_shell(prefix, head, rm, mask, back_z, ...)
                                     capelli corti a guscio: davanti dalla reference, dietro da una quota
"""
import math

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

import mp_lib as L


# ------------------------------------------------------------------ mesh
def densify(obj, levels=4):
    """Applica una suddivisione Catmull-Clark al mesh (geometria vera, scolpibile) e toglie
    i Subsurf. Va fatto prima di scolpire: 418 vertici della testa base non bastano per le rughe."""
    for m in [m for m in obj.modifiers if m.type == "SUBSURF"]:
        obj.modifiers.remove(m)
    m = obj.modifiers.new("densify", "SUBSURF")
    m.levels = m.render_levels = levels
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    obj.modifiers.remove(m)
    old = obj.data
    obj.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    print(f"densify {obj.name}: {len(me.vertices)} vertici")
    return obj


def _verts(obj):
    """Posizioni e normali dei vertici in coordinate mondo (array N x 3), lette TUTTE prima di
    modificare qualcosa: se si legge v.normal mentre si spostano i vertici, Blender ricalcola le
    normali sulla superficie già in parte spostata e il risultato si accartoccia."""
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    no = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    me.vertices.foreach_get("normal", no)
    m = np.array(obj.matrix_world)
    r = m[:3, :3]
    co = co.reshape(-1, 3) @ r.T + m[:3, 3]
    nr = no.reshape(-1, 3) @ np.linalg.inv(r)  # normali: inversa trasposta
    nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-12
    return co, nr


def _set_verts(obj, co_world):
    m = np.array(obj.matrix_world.inverted())
    loc = co_world @ m[:3, :3].T + m[:3, 3]
    obj.data.vertices.foreach_set("co", loc.ravel())
    obj.data.update()



# ------------------------------------------------------------------ reference <-> 3D
class RefMap:
    """Abbina i pixel della reference (larga W x H) ai punti 3D visti dalla camera della scena.
    La camera deve avere le stesse proporzioni della reference; differenze di inquadratura
    (scala e spostamento) vengono tarate su due misure del viso: il mento e la larghezza della
    fronte a una certa riga. Uso: rm.hit(head, (x, y)) -> (punto, normale) sulla superficie."""

    def __init__(self, head, ref_size, ref_chin, ref_top_y, ref_row, scene=None):
        """ref_chin = (x, y) del mento; ref_top_y = riga della cima del cranio (sotto i capelli):
        danno la scala. ref_row = (y, x_sinistra, x_destra): bordi del viso a una riga senza capelli
        né orecchie (guance): danno il centro orizzontale. La larghezza NON si usa per la scala:
        è proprio dove la forma del nostro viso differisce di più dalla reference."""
        self.sc = scene or bpy.context.scene
        self.cam = self.sc.camera
        self.W, self.H = ref_size
        bpy.context.view_layer.update()
        co = np.array([(head.matrix_world @ v.co)[:] for v in head.data.vertices])
        chin = Vector(co[co[:, 2].argmin()])
        top = Vector(co[co[:, 2].argmax()])
        fy, fxl, fxr = ref_row
        # scala dall'altezza cima-mento (dipende poco dalla forma del viso), centro dalla riga
        pt, pc = self.project(top), self.project(chin)
        self.s = (pc.y - pt.y) / (ref_chin[1] - ref_top_y)
        f = (ref_chin[1] - fy) / (ref_chin[1] - ref_top_y)
        z = chin.z + f * (top.z - chin.z)
        band = co[np.abs(co[:, 2] - z) < 0.004]
        mid = (self.project(Vector(band[band[:, 0].argmin()])) + self.project(Vector(band[band[:, 0].argmax()]))) / 2
        self.t = Vector((mid.x - self.s * (fxl + fxr) / 2, pc.y - self.s * ref_chin[1]))
        self.px_world = (top.z - chin.z) / (ref_chin[1] - ref_top_y)  # metri per pixel al viso
        print(f"RefMap: scala {self.s:.3f}, spostamento ({self.t.x:.1f}, {self.t.y:.1f}) px, "
              f"{self.px_world * 1000:.2f} mm/px")

    def project(self, p):
        """Punto 3D -> pixel della nostra camera (a risoluzione della reference)."""
        c = world_to_camera_view(self.sc, self.cam, Vector(p))
        return Vector((c.x * self.W, (1 - c.y) * self.H))

    def project_many(self, pts):
        """Come project, per un array N x 3 (vettoriale)."""
        cam = self.cam
        m = np.array(cam.matrix_world.inverted())
        c = pts @ m[:3, :3].T + m[:3, 3]
        fr = [Vector(v) for v in cam.data.view_frame(scene=self.sc)]
        d0 = -fr[0].z
        xs, ys = [v.x for v in fr], [v.y for v in fr]
        z = -c[:, 2]
        if cam.data.type == "ORTHO":
            x, y = c[:, 0], c[:, 1]
        else:
            x, y = c[:, 0] * d0 / z, c[:, 1] * d0 / z
        u = (x - min(xs)) / (max(xs) - min(xs))
        v = (y - min(ys)) / (max(ys) - min(ys))
        return np.stack([u * self.W, (1 - v) * self.H], axis=1)

    def ref_px_many(self, pts):
        """Punti 3D (N x 3) -> pixel della reference (N x 2)."""
        mp = self.project_many(pts)
        return (mp - np.array(self.t[:])) / self.s

    def facing(self, co, nr):
        """Quanto ogni vertice guarda la camera (coseno, N)."""
        o = np.array(self.cam.matrix_world.translation[:])
        d = o - co
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        return (nr * d).sum(1)

    def to_model_px(self, ref_px):
        return Vector(ref_px) * self.s + self.t

    def to_ref_px(self, model_px):
        return (Vector(model_px) - self.t) / self.s

    def ray(self, ref_px):
        m = self.to_model_px(ref_px)
        u, v = m.x / self.W, m.y / self.H
        tr, br, bl, tl = self.cam.data.view_frame(scene=self.sc)
        p = tl + (tr - tl) * u + (bl - tl) * v
        o = self.cam.matrix_world.translation
        return o, ((self.cam.matrix_world @ p) - o).normalized()

    def hit(self, obj, ref_px):
        o, d = self.ray(ref_px)
        inv = obj.matrix_world.inverted()
        ok, loc, nrm, _ = obj.ray_cast(inv @ o, inv.to_3x3() @ d)
        if not ok:
            raise RuntimeError(f"RefMap: nessuna superficie di {obj.name} al pixel {ref_px}")
        return obj.matrix_world @ loc, (obj.matrix_world.to_3x3() @ nrm).normalized()


# ------------------------------------------------------------------ occhi e palpebre
def add_eyes(prefix, head, hc, iris="#2B6CB0", r=0.058, sep=0.112, dz=-0.045, depth=0.55,
             centers=None, sink=0.15, material=None):
    """Occhi: ellissoidi schiacciati (profondità `depth` del raggio) mezzo affondati nel viso
    (`sink` del raggio), puntati un po' in avanti e un po' secondo la normale del viso.
    centers = [(punto, normale), (punto, normale)] (destro, sinistro) per posizionarli da
    RefMap.hit; altrimenti simmetrici con sep/dz. Restituisce gli oggetti."""
    m_eye = material or L.eye_mat(prefix, iris)
    m_hl = L.mat("eye_highlight", "#FFFFFF", rough=0.2, emission=2.0)
    objs = []
    for i, sx in enumerate((-1, 1)):
        pt, nrm = centers[i] if centers else L.surface_point(head, sx * sep, hc.z + dz)
        center = pt - nrm * r * sink
        eye = L.sphere(f"{prefix}_eye_{'r' if sx < 0 else 'l'}", center, (r, r * depth, r), m_eye)
        fwd = (Vector((0, -1, 0)) * 0.6 + nrm * 0.4).normalized()
        L.look_rot(eye, fwd, axis="-Y")
        front = center + fwd * r * depth
        objs += [eye,
                 L.sphere(f"{eye.name}_hl1", front + Vector((-0.32 * r, -0.005, 0.34 * r)), r * 0.2, m_hl, seg=16),
                 L.sphere(f"{eye.name}_hl2", front + Vector((0.3 * r, -0.005, -0.3 * r)), r * 0.09, m_hl, seg=12)]
    return objs


def eye_sockets(head, rm, eyes_px, r_px, depth=0.5, rim=1.06):
    """Orbite: conche a fondo piatto (profilo alto) grandi `rim` volte l'occhio, profonde
    depth * raggio dell'occhio. Vanno scavate DOPO guance e rughe e PRIMA di add_eyes: così la
    pelle attorno non copre l'occhio, che resta tutto visibile con un bordino."""
    for p in eyes_px:
        bump(head, rm, p, r_px * rim, -depth * r_px * rm.px_world, power=6.0)


def eyelids(prefix, eye, material, upper=0.32, tilt=12.0, lower=0.0, gap=1.04, thick=0.004):
    """Palpebre a guscio: calotta di sfera poco più grande dell'occhio (`gap`), tenuta sopra un
    piano. upper = quanto copre dall'alto (0 niente, 1 metà occhio); tilt in gradi, positivo =
    angolo interno più basso (sguardo corrucciato). lower = copertura dal basso."""
    out = []
    r = eye.scale.x
    side = 1 if eye.matrix_world.translation.x > 0 else -1
    for k, (cover, sign) in enumerate(((upper, 1), (lower, -1))):
        if cover <= 0:
            continue
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
        a = math.radians(tilt) * (-side)
        h = 1 - 2 * cover  # quota del bordo sulla sfera unitaria
        kill = [v for v in bm.verts
                if sign * (v.co.z * math.cos(a) + v.co.x * math.sin(a)) < h or v.co.y > 0.35]
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        o = L._obj_from_bm(f"{eye.name}_lid{'_lo' if k else ''}", bm)
        o.matrix_world = eye.matrix_world.copy()
        o.scale = (r * gap, r * gap * 0.62, r * gap)
        o.data.materials.append(material)
        sol = o.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness, sol.offset = thick / r, 1.0
        sub = o.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = sub.render_levels = 2
        for p in o.data.polygons:
            p.use_smooth = True
        out.append(o)
    return out


# ------------------------------------------------------------------ tratti lungo curve
def _resample(pts, step):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int((b - a).length / step))
        out += [a.lerp(b, (i + 1) / n) for i in range(n)]
    return out


def tube_on_surface(name, rm, head, px, radii, material, lift=0.002, step=4.0):
    """Tubo che segue la superficie della testa lungo una curva in pixel della reference
    (sopracciglia, rughe in rilievo). radii: lista di raggi (metri) distribuiti lungo la curva."""
    pts = [Vector(p) for p in px]
    pts = _resample(pts, step)
    hits = [rm.hit(head, p) for p in pts]
    n = len(hits)
    rr = [float(np.interp(i / (n - 1), np.linspace(0, 1, len(radii)), radii)) for i in range(n)]
    path = [p + nrm * (lift + r * 0.6) for (p, nrm), r in zip(hits, rr)]
    return L.tube(name, path, rr, material)


def _seg_dist(p, a, b):
    """Distanza di ogni punto p (N x 3) dalla spezzata a->b (M segmenti): (distanza, parametro t
    lungo la curva 0..1)."""
    best = np.full(len(p), np.inf)
    tpar = np.zeros(len(p))
    lens = np.linalg.norm(b - a, axis=1)
    cum = np.concatenate([[0], np.cumsum(lens)])
    tot = cum[-1] or 1.0
    for j in range(len(a)):
        ab = b[j] - a[j]
        L2 = float(ab @ ab) or 1e-12
        u = np.clip(((p - a[j]) @ ab) / L2, 0, 1)
        d = np.linalg.norm(p - (a[j] + u[:, None] * ab), axis=1)
        m = d < best
        best[m] = d[m]
        tpar[m] = (cum[j] + u[m] * lens[j]) / tot
    return best, tpar


def carve(head, rm, px, depth=0.003, width=0.004, bulge=0.0, bulge_side=1, taper=0.25):
    """Incide un solco nella testa lungo una curva (pixel della reference): ogni vertice vicino
    alla curva rientra lungo la normale con profilo gaussiano (larghezza `width`, profondità
    `depth`). bulge > 0 aggiunge un rilievo a fianco del solco (es. guancia sopra la bocca) dal
    lato `bulge_side` (+1 = sopra). taper: frazione della curva in cui sfuma alle estremità."""
    pts = np.array([rm.hit(head, p)[0][:] for p in _resample([Vector(p) for p in px], 3.0)])
    co, nr = _verts(head)
    reach = width * 3 + (width * 5 if bulge else 0)
    lo, hi = pts.min(0) - reach, pts.max(0) + reach
    sel = np.where(np.all((co > lo) & (co < hi), axis=1))[0]
    d, t = _seg_dist(co[sel], pts[:-1], pts[1:])
    k = np.minimum(1.0, np.minimum(t, 1 - t) / taper) if taper > 0 else np.ones_like(t)
    k = np.sin(np.clip(k, 0, 1) * np.pi / 2)
    off = -depth * np.exp(-(d / width) ** 2) * k
    if bulge:
        # lato del rilievo: sopra/sotto la curva rispetto alla verticale
        _, idx = _nearest_idx(co[sel], pts)
        above = (co[sel, 2] - pts[idx, 2]) * bulge_side > 0
        off += np.where(above, bulge * np.exp(-((d - width * 2.2) / (width * 1.6)) ** 2) * k, 0)
    off[d > reach] = 0
    co[sel] += nr[sel] * off[:, None]
    _set_verts(head, co)


def _nearest_idx(p, pts):
    d = np.linalg.norm(p[:, None, :] - pts[None, :, :], axis=2)
    i = d.argmin(1)
    return d[np.arange(len(p)), i], i


def bump(head, rm, px, radius_px, height, squash=(1.0, 1.0), power=2.0, along=None):
    """Rilievo arrotondato scolpito nella testa attorno al pixel `px` della reference:
    spostamento lungo la normale (o lungo `along`, vettore mondo) = height * profilo, dove il
    profilo vale 1 al centro e 0 a radius_px (ellisse: squash = scala x, y in pixel).
    power > 2 = più piatto in cima (bulbo), < 2 = più a punta. height < 0 = conca."""
    co, nr = _verts(head)
    rp = rm.ref_px_many(co)
    dx = (rp[:, 0] - px[0]) / squash[0]
    dy = (rp[:, 1] - px[1]) / squash[1]
    q = np.hypot(dx, dy) / radius_px
    m = (q < 1) & (rm.facing(co, nr) > 0.05)
    prof = (1 - q[m] ** power) ** 2
    d = np.array(Vector(along).normalized()[:])[None, :] if along else nr[m]
    co[m] += d * (height * prof)[:, None]
    _set_verts(head, co)

# ------------------------------------------------------------------ rilievo dalla reference
def skin_mask(ref_png, crop, hue=(0.0, 45.0), sat=0.28, val=0.15, close=6, erode=4):
    """Maschera (ritaglio) della pelle nella reference: pixel con tinta tra hue[0] e hue[1] gradi e
    saturazione > sat, anche in ombra (le pieghe scure restano dentro). Esclude capelli grigi,
    occhi, sfondo. Le linee sottili si richiudono (closing di `close` px), poi erosa e sfumata."""
    from PIL import Image, ImageFilter
    im = Image.open(ref_png).convert("RGB").crop(crop)
    hsv = np.asarray(im.convert("HSV"), dtype=np.float32) / 255.0
    h = hsv[..., 0] * 360
    m = (h >= hue[0]) & (h <= hue[1]) & (hsv[..., 1] > sat) & (hsv[..., 2] > val)
    img = Image.fromarray(m.astype(np.uint8) * 255)
    k = close * 2 + 1
    img = img.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))
    img = img.filter(ImageFilter.MinFilter(erode * 2 + 1)).filter(ImageFilter.GaussianBlur(erode))
    return np.asarray(img, dtype=np.float32) / 255.0


def relief_from_map(head, rm, detail_png, crop=None, amp=0.0025, masks=(), front=0.25, clip=3.0,
                    mask=None):
    """Scolpisce sul viso il dettaglio fine stimato dalle ombre (scripts/depth_from_ref.py,
    file *_detail.png: 0.5 = neutro, scuro = solco). Per ogni vertice rivolto alla camera:
    pixel nostro -> pixel reference -> valore del dettaglio -> spostamento lungo la normale.
    crop = (x0, y0, x1, y1) del ritaglio usato per la stima (None = letto da *_meta.json). amp = spostamento (m) per una
    deviazione standard del dettaglio, limitato a ±clip deviazioni. masks = cerchi (cx, cy, r)
    in pixel della reference da escludere (occhi, naso separato…), con bordo sfumato.
    mask: array del ritaglio (0..1, es. skin_mask) che limita il rilievo alla pelle.
    front: solo i vertici con normale verso la camera oltre questa soglia (sfumati)."""
    from PIL import Image
    if crop is None:  # salvato da depth_from_ref.py accanto alle mappe
        import json
        with open(detail_png.replace("_detail.png", "_meta.json")) as f:
            crop = json.load(f)["crop"]
    img = np.asarray(Image.open(detail_png).convert("F"), dtype=np.float32) / 255.0
    det = img - 0.5
    sd = float(det[np.abs(det) > 1e-3].std()) or 1.0
    det /= sd
    x0, y0 = crop[0], crop[1]
    H, W = det.shape
    co, nr = _verts(head)
    rp = rm.ref_px_many(co)
    u, q = rp[:, 0] - x0, rp[:, 1] - y0
    fac = rm.facing(co, nr)
    ok = (fac > front) & (u >= 1) & (u < W - 2) & (q >= 1) & (q < H - 2)
    k = np.zeros(len(co))
    k[ok] = np.minimum(1.0, (fac[ok] - front) / 0.25)
    for cx, cy, r in masks:
        dd = np.hypot(rp[:, 0] - cx, rp[:, 1] - cy)
        k *= np.clip((dd - r) / (r * 0.25), 0, 1)
    iu = np.clip(u.astype(int), 0, W - 2)
    iq = np.clip(q.astype(int), 0, H - 2)
    if mask is not None:
        k *= mask[iq, iu]
    fu, fq = u - iu, q - iq
    val = (det[iq, iu] * (1 - fu) * (1 - fq) + det[iq, iu + 1] * fu * (1 - fq)
           + det[iq + 1, iu] * (1 - fu) * fq + det[iq + 1, iu + 1] * fu * fq)
    val = np.clip(val, -clip, clip)
    co += nr * (amp * val * k)[:, None]
    _set_verts(head, co)
    print(f"relief_from_map {head.name}: {int((k > 0).sum())} vertici scolpiti")


# ------------------------------------------------------------------ capelli
def hair_mask(ref_png, hair_hex, tol=0.16, sat_max=0.25, close=5):
    """Maschera (immagine intera della reference) dei pixel del colore dei capelli: vicini al
    colore dato (distanza RGB normalizzata < tol) o, per capelli grigi/bianchi, poco saturi e
    chiari. Restituisce un array H x W in 0..1."""
    from PIL import Image, ImageFilter
    im = Image.open(ref_png).convert("RGBA")
    a = np.asarray(im, dtype=np.float32) / 255.0
    rgb, alpha = a[..., :3], a[..., 3]
    c = np.array([int(hair_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]) / 255.0
    near = np.linalg.norm(rgb - c, axis=2) < tol * math.sqrt(3)
    hsv = np.asarray(im.convert("RGB").convert("HSV"), dtype=np.float32) / 255.0
    grey = (hsv[..., 1] < sat_max) & (hsv[..., 2] > 0.45)
    m = (near | grey) & (alpha > 0.5)
    img = Image.fromarray(m.astype(np.uint8) * 255)
    k = close * 2 + 1
    img = img.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)).filter(ImageFilter.GaussianBlur(2))
    return np.asarray(img, dtype=np.float32) / 255.0


def hair_shell(prefix, head, rm, mask, material, back=(0.0, 0.62), top_z=0.95, front_cut=0.35,
               offset=0.0015, thickness=0.007, fluff=0.004, fluff_scale=180.0, exclude=()):
    """Capelli corti a guscio sulla testa. Una faccia è capelli se:
    - è visibile dalla camera (normale verso la camera > front_cut) e la reference lì mostra
      capelli (mask, da hair_mask), oppure
    - non è visibile (lati, dietro, sopra) e: sta dietro y > back[0] e sopra z > back[1]
      (nuca, dietro le orecchie), oppure sopra top_z (cima della testa). Coordinate mondo.
    exclude = cerchi (cx, cy, r) in pixel della reference da non coprire mai (es. sopracciglia).
    Il guscio è spesso `thickness` e mosso da un rumore (fluff) per sembrare pelo."""
    co, nr = _verts(head)
    rp = rm.ref_px_many(co)
    fac = rm.facing(co, nr)
    H, W = mask.shape
    iu = np.clip(rp[:, 0].astype(int), 0, W - 1)
    iq = np.clip(rp[:, 1].astype(int), 0, H - 1)
    in_ref = mask[iq, iu] > 0.5
    for cx, cy, r in exclude:
        in_ref &= np.hypot(rp[:, 0] - cx, rp[:, 1] - cy) > r
    vis = fac > front_cut
    behind = ((co[:, 1] > back[0]) & (co[:, 2] > back[1])) | (co[:, 2] > top_z)
    is_hair_v = np.where(vis, in_ref, behind)
    me = head.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    keep = {f for f in bm.faces if sum(is_hair_v[v.index] for v in f.verts) >= 3}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for v in bm.verts:
        v.co += v.normal * offset
    hm = bpy.data.meshes.new(f"{prefix}_hair")
    bm.to_mesh(hm)
    bm.free()
    obj = L._link(bpy.data.objects.new(f"{prefix}_hair", hm))
    obj.matrix_world = head.matrix_world.copy()
    hm.materials.append(material)
    hm.polygons.foreach_set("use_smooth", [True] * len(hm.polygons))
    sol = obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness, sol.offset = thickness, 1.0
    if fluff:
        tex = bpy.data.textures.new(f"{prefix}_hair_fluff", "CLOUDS")
        tex.noise_scale = 1.0 / fluff_scale
        tex.noise_depth = 2
        disp = obj.modifiers.new("Fluff", "DISPLACE")
        disp.texture, disp.strength, disp.mid_level = tex, fluff, 0.5
    print(f"hair_shell {obj.name}: {len(hm.polygons)} facce")
    return obj
