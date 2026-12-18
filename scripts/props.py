"""Accessori e attrezzi riusabili. Ogni oggetto da impugnare è costruito con il manico lungo
l'asse Z locale e la presa nell'origine: poi rig.hold(arm, side, objs) lo mette nel pugno.

trowel(prefix)          frattazzo dentato (manico giallo/nero, lama d'acciaio con denti)
tile(prefix, size)      piastrella di marmo (presa sul bordo basso)
tape_measure(prefix)    metro a nastro giallo
screwdriver(prefix)     cacciavite giallo/nero
ring(prefix, ...)       anello (fede) attorno a un dito
"""
import math

import bmesh
from mathutils import Matrix, Vector

import mp_lib as L


def _m(name, hex_color, **kw):
    return L.mat(name, hex_color, **kw)


def steel():
    return _m("steel", "#80868D", rough=0.45, metal=0.35)


def tool_yellow():
    return _m("tool_yellow", "#F2B705", rough=0.35, coat=0.3)


def tool_black():
    return _m("tool_black", "#1C1C1E", rough=0.5)


def marble(hex_color="#E3D2BC"):
    return _m("tile_marble", hex_color, rough=0.35, bump=0.12, bump_scale=18, color2="#C9B597")


def trowel(prefix, blade=(0.095, 0.13), teeth=6):
    """Frattazzo dentato. Manico lungo Z (presa in 0), lama sopra, nel piano locale YZ."""
    objs = [
        L.tube(f"{prefix}_trowel_grip", [(0, 0, -0.05), (0, 0, 0.0), (0, 0, 0.04)],
               [0.016, 0.018, 0.016], tool_yellow()),
        L.tube(f"{prefix}_trowel_cap", [(0, 0, -0.068), (0, 0, -0.05)], [0.017, 0.017], tool_black()),
        L.tube(f"{prefix}_trowel_band", [(0, 0, -0.012), (0, 0, 0.012)], [0.0185, 0.0185], tool_black()),
        L.tube(f"{prefix}_trowel_neck", [(0, 0, 0.04), (0, 0, 0.065)], [0.008, 0.006], steel()),
    ]
    w, h = blade
    bc = Vector((0, 0.01, 0.065 + h / 2))
    objs.append(L.rbox(f"{prefix}_trowel_blade", bc, (0.004, w, h), 0.006, steel(), segs=2))
    tw = w / (teeth * 2 - 1)
    for i in range(teeth):  # denti sul bordo alto
        y = bc.y - w / 2 + tw / 2 + i * 2 * tw
        objs.append(L.rbox(f"{prefix}_trowel_tooth{i}", (0, y, bc.z + h / 2 + 0.006),
                           (0.004, tw, 0.014), 0.0015, steel(), segs=1))
    for i in range(teeth - 1):  # e sul fianco esterno
        z = bc.z + h / 2 - tw * 1.5 - i * 2 * tw
        objs.append(L.rbox(f"{prefix}_trowel_side{i}", (0, bc.y + w / 2 + 0.006, z),
                           (0.004, 0.014, tw), 0.0015, steel(), segs=1))
    return objs


def tile(prefix, name="tile", size=(0.12, 0.15, 0.024), grip_at_edge=True, material=None):
    """Piastrella: spessore lungo X locale, larghezza lungo Y, altezza lungo Z.
    Con grip_at_edge la presa (origine) è vicino al bordo basso, così il pugno la stringe sul bordo."""
    t, w, h = size[2], size[0], size[1]
    zc = h / 2 - 0.02 if grip_at_edge else 0.0
    return [L.rbox(f"{prefix}_{name}", (0, 0, zc), (t, w, h), 0.006, material or marble(), segs=3)]


def tape_measure(prefix, size=0.05):
    """Metro a nastro: corpo giallo arrotondato, centro nero, linguetta metallica. Faccia verso -Y."""
    s = size
    objs = [L.rbox(f"{prefix}_tape_body", (0, 0, 0), (s, s * 0.7, s), s * 0.3, tool_yellow(), segs=4),
            L.tube(f"{prefix}_tape_center", [(0, -s * 0.35, 0), (0, -s * 0.38, 0)], [s * 0.2, s * 0.2],
                   tool_black(), subsurf=0),
            L.rbox(f"{prefix}_tape_tip", (s * 0.52, 0, -s * 0.38), (s * 0.12, s * 0.3, s * 0.12), 0.002,
                   steel(), segs=1)]
    return objs


def screwdriver(prefix, length=0.1):
    """Cacciavite verticale, punta in basso, manico in alto (origine a metà manico)."""
    return [L.tube(f"{prefix}_screwdriver_handle", [(0, 0, -0.022), (0, 0, 0.0), (0, 0, 0.022)],
                   [0.009, 0.011, 0.009], tool_yellow()),
            L.tube(f"{prefix}_screwdriver_ring", [(0, 0, -0.026), (0, 0, -0.022)], [0.008, 0.008], tool_black()),
            L.tube(f"{prefix}_screwdriver_shaft", [(0, 0, -0.026), (0, 0, -0.026 - length * 0.6)],
                   [0.003, 0.003], steel(), subsurf=0)]


def ring(prefix, center, axis, radius=0.0085, thickness=0.0022, hex_color="#E2B33C"):
    """Anello (fede) attorno a un dito: center/axis in coordinate mondo."""
    m = _m("gold", hex_color, rough=0.2, metal=1.0)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, segments=32, radius=radius)
    obj = L._obj_from_bm(f"{prefix}_ring", bm)
    rot = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized()).to_matrix().to_4x4()
    obj.matrix_world = Matrix.Translation(Vector(center)) @ rot
    obj.data.materials.append(m)
    obj.modifiers.new("Skin", "SKIN")
    for v in obj.data.skin_vertices[0].data:
        v.radius = (thickness, thickness)
    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = sub.render_levels = 1
    return obj


def place(objs, matrix):
    """Applica una trasformazione (Matrix 4x4) agli oggetti senza genitore."""
    for o in objs:
        if o.parent is None:
            o.matrix_world = matrix @ o.matrix_world
    return objs


def stack_tiles(prefix, at, n=2, size=(0.13, 0.1, 0.022), turn=4.0, material=None):
    """Piastrelle impilate (es. sulla base), leggermente ruotate tra loro."""
    out = []
    for i in range(n):
        o = L.rbox(f"{prefix}_tile_stack{i}", (0, 0, 0), size, 0.005, material or marble(), segs=3)
        o.matrix_world = (Matrix.Translation(Vector(at) + Vector((0.004 * i, 0.003 * i, size[2] * (i + 0.5))))
                          @ Matrix.Rotation(math.radians(turn * i), 4, "Z"))
        out.append(o)
    return out



def buckle(prefix, size=(0.034, 0.03), material=None):
    """Fibbia rettangolare (cornice + ardiglione), davanti verso -Y, centro nell'origine."""
    m = material or steel()
    w, h = size
    t, b = 0.006, 0.005
    objs = [L.rbox(f"{prefix}_buckle_{k}", c, s, 0.0015, m, segs=1) for k, c, s in (
        ("top", (0, 0, h / 2 - b / 2), (w, t, b)), ("bot", (0, 0, -h / 2 + b / 2), (w, t, b)),
        ("l", (-w / 2 + b / 2, 0, 0), (b, t, h)), ("r", (w / 2 - b / 2, 0, 0), (b, t, h)))]
    objs.append(L.rbox(f"{prefix}_buckle_prong", (0, -0.001, 0), (w * 0.6, 0.003, 0.003), 0.001, m, segs=1))
    return objs


def pouch(prefix, size=(0.06, 0.03, 0.085), material=None):
    """Borsello da cintura in cuoio con patta; l'origine è al centro del bordo alto, sul retro
    (va appoggiato alla cintura), davanti verso -Y."""
    m = material or _m("leather", "#5A3B26", rough=0.55)
    w, d, h = size
    body = L.rbox(f"{prefix}_pouch", (0, -d / 2, -h / 2), (w, d, h), 0.008, m, segs=3)
    flap = L.rbox(f"{prefix}_pouch_flap", (0, -d - 0.002, -h * 0.18), (w * 1.02, 0.006, h * 0.4), 0.004, m, segs=2)
    return [body, flap]
