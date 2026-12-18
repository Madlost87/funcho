"""Corpo base procedurale Mini Pop (da primitive).

build_body(prefix, **params) crea testa, viso, collo, busto, braccia, mani, gambe e scarpe
in stile vinyl toy. Tutte le misure sono parametri: i valori di default sono quelli
misurati su una reference di adulto (figura alta 1.0 m, piedi a z=0, fronte verso -Y).
Nota: superato dai modelli base (scripts/basemesh.py), che danno forme più armoniche.
Ogni personaggio passa le sue variazioni e poi aggiunge capelli, abiti e accessori.
"""
import math

from mathutils import Vector

import mp_lib as L

DEFAULTS = dict(
    height=1.0,          # piedi -> sommità testa
    head_ratio=0.44,     # altezza testa / altezza figura
    head_w=0.44, head_d=0.39,
    head_round=0.5,     # 0.5 = quasi ellissoide, più basso = più squadrata
    jaw_taper=0.16,      # restringimento verso il mento
    body_w=1.0,          # moltiplicatore larghezze del corpo
    belly=0.0,           # 0 = niente pancia, 1 = pancetta
    skin="#F6B482",
    iris="#137A2C",
    eye_r=0.06, eye_sep=0.118, eye_z=-0.05,   # z relativo al centro testa
    eye_sclera=0.88,
    brow="#6B4A30", brow_r=0.011, brow_frown=0.012, brow_gap=0.052,
    nose_z=-0.10, mouth_z=-0.153, mouth_w=0.05, mouth_smile=0.012,
    mouth_color="#8A3B2A",
    ear_z=-0.075,
    shirt="#2F7A52", sleeves="short",   # short | long | none
    pants="#3A3536", shoes="#4F4744", soles="#6E6560",
    # posa (coord. mondo, adulto). r = destra del personaggio = -X
    shoulder_r=(-0.14, 0.0, 0.525), elbow_r=(-0.215, 0.0, 0.41), hand_r=(-0.24, -0.12, 0.45),
    shoulder_l=(0.14, 0.0, 0.525), elbow_l=(0.215, 0.01, 0.41), hand_l=(0.265, -0.11, 0.44),
    foot_r=(-0.13, -0.04), foot_l=(0.12, 0.04),
    knee_bend=0.025,
)


def _scale_body(p, v):
    """Le coordinate del corpo sono date per un adulto (corpo 0.58 m, figura 1.0 m):
    le adatto ad altezza/proporzioni del personaggio."""
    body_h = p["height"] * (1 - p["head_ratio"])
    sz = body_h / 0.58
    return Vector((v[0] * p["body_w"], v[1] * p["body_w"], v[2] * sz))


def build_body(prefix, **overrides):
    p = dict(DEFAULTS)
    p.update(overrides)
    S = lambda v: _scale_body(p, v)  # noqa: E731
    sz = S((0, 0, 1)).z
    o = {}

    m_skin = L.mat(f"{prefix}_skin", p["skin"], rough=0.5, sss=0.25)
    m_shirt = L.mat(f"{prefix}_shirt", p["shirt"], rough=0.7)
    m_pants = L.mat(f"{prefix}_pants", p["pants"], rough=0.75)
    m_shoe = L.mat(f"{prefix}_shoes", p["shoes"], rough=0.45)
    m_sole = L.mat(f"{prefix}_soles", p["soles"], rough=0.6)

    # ---------------- testa
    h = p["height"]
    head_h = h * p["head_ratio"]
    hc = Vector((0, 0, h - head_h / 2))
    r = p["head_round"] * min(p["head_w"], p["head_d"], head_h)
    head = L.rbox(f"{prefix}_head", hc, (p["head_w"], p["head_d"], head_h), r, m_skin, segs=8)

    def jaw(v):
        t = max(0.0, -v.z / (head_h / 2))
        v.x *= 1 - p["jaw_taper"] * t * t
        v.y *= 1 - p["jaw_taper"] * 0.5 * t * t
        return v

    L.deform(head, jaw)
    o["head"] = head
    o["head_center"] = hc
    o["head_h"] = head_h

    # ---------------- occhi
    m_eye = L.eye_mat(prefix, p["iris"], p["eye_sclera"])
    m_hl = L.mat("eye_highlight", "#FFFFFF", rough=0.2, emission=2.0)
    for side, sx in (("r", -1), ("l", 1)):
        ex, ez = sx * p["eye_sep"], hc.z + p["eye_z"]
        pt, nrm = L.surface_point(head, ex, ez)
        er = p["eye_r"]
        center = pt - nrm * er * 0.25
        eye = L.sphere(f"{prefix}_eye_{side}", center, (er, er * 0.55, er), m_eye)
        fwd = (Vector((0, -1, 0)) * 0.6 + nrm * 0.4).normalized()
        L.look_rot(eye, fwd, axis="-Y")
        front = center + fwd * er * 0.55
        L.sphere(f"{prefix}_eye_{side}_hl1",
                 front + Vector((-0.32 * er, -0.005, 0.34 * er)), er * 0.2, m_hl, seg=16)
        L.sphere(f"{prefix}_eye_{side}_hl2",
                 front + Vector((0.3 * er, -0.005, -0.3 * er)), er * 0.09, m_hl, seg=12)
        o[f"eye_{side}"] = eye

        # sopracciglio: 3 punti sulla superficie, interno più basso se corrucciato
        m_brow = L.mat(f"{prefix}_brow", p["brow"], rough=0.8)
        bz = ez + er + p["brow_gap"] - er
        pts = []
        for t, dz in ((-1, 0), (0, 0.006), (1, 0)):
            bx = ex + sx * t * er * 0.85
            inner = (t * sx) < 0  # verso il naso
            dz2 = dz - (p["brow_frown"] if inner and t != 0 else 0)
            sp, sn = L.surface_point(head, bx, bz + dz2)
            pts.append(sp + sn * p["brow_r"] * 0.4)
        o[f"brow_{side}"] = L.tube(f"{prefix}_brow_{side}", pts,
                                   [p["brow_r"] * 0.7, p["brow_r"], p["brow_r"] * 0.8], m_brow)

        # orecchio
        ear_x = sx * (p["head_w"] / 2 * (1 - p["jaw_taper"] * 0.1) + 0.006)
        o[f"ear_{side}"] = L.sphere(f"{prefix}_ear_{side}",
                                    (ear_x, 0.015, hc.z + p["ear_z"]),
                                    (0.026, 0.036, 0.054), m_skin)

    # ---------------- naso e bocca
    np_, nn = L.surface_point(head, 0, hc.z + p["nose_z"])
    o["nose"] = L.sphere(f"{prefix}_nose", np_ + nn * 0.002, (0.021, 0.017, 0.018), m_skin)
    m_mouth = L.mat(f"{prefix}_mouth", p["mouth_color"], rough=0.6)
    pts = []
    for i in range(7):
        t = -1 + 2 * i / 6
        mx = t * p["mouth_w"]
        mz = hc.z + p["mouth_z"] + p["mouth_smile"] * t * t
        sp, sn = L.surface_point(head, mx, mz)
        pts.append(sp - sn * 0.001)
    o["mouth"] = L.tube(f"{prefix}_mouth", pts, [0.004, 0.0055, 0.006, 0.006, 0.006, 0.0055, 0.004],
                        m_mouth)

    # ---------------- collo, busto, pancia, fianchi
    o["neck"] = L.tube(f"{prefix}_neck", [S((0, 0.005, 0.53)), hc - Vector((0, -0.005, head_h * 0.4))],
                       [0.05 * p["body_w"], 0.05 * p["body_w"]], m_skin)
    torso = L.rbox(f"{prefix}_torso", S((0, 0, 0.455)), S((0.27, 0.19, 0.25)), 0.085 * p["body_w"],
                   m_shirt, segs=6)
    tz = S((0, 0, 0.125)).z

    def shoulders(v):
        v.x *= 1 + 0.07 * (v.z / tz)
        return v

    L.deform(torso, shoulders)
    if p["belly"] > 0:  # pancetta: spingo in avanti la parte bassa del davanti del busto
        half_w = S((0.135, 0, 0)).x

        def belly(v):
            if v.y < 0:
                fz = math.exp(-((v.z / tz + 0.35) / 0.45) ** 2)
                fx = max(0.0, 1 - (v.x / half_w) ** 2)
                v.y -= p["belly"] * 0.045 * fz * fx
            return v

        L.deform(torso, belly)
    o["torso"] = torso
    o["hips"] = L.rbox(f"{prefix}_hips", S((0, 0, 0.30)), S((0.28, 0.19, 0.12)), 0.05 * p["body_w"],
                       m_pants, segs=5)

    # ---------------- braccia e mani
    for side in ("r", "l"):
        sh = S(p[f"shoulder_{side}"])
        el = S(p[f"elbow_{side}"])
        hd = S(p[f"hand_{side}"])
        wr = el.lerp(hd, 0.82)
        o[f"arm_{side}"] = L.tube(f"{prefix}_arm_{side}", [sh, el, wr],
                                  [0.05 * p["body_w"], 0.047 * p["body_w"], 0.043 * p["body_w"]],
                                  m_skin if p["sleeves"] != "long" else m_shirt)
        if p["sleeves"] == "short":
            o[f"sleeve_{side}"] = L.tube(f"{prefix}_sleeve_{side}", [sh, sh.lerp(el, 0.5)],
                                         [0.054 * p["body_w"], 0.05 * p["body_w"]], m_shirt)
        hand = L.sphere(f"{prefix}_hand_{side}", hd, (0.058 * p["body_w"], 0.052 * p["body_w"],
                                                       0.062 * p["body_w"]), m_skin)
        o[f"hand_{side}"] = hand
        sx = -1 if side == "r" else 1
        # dita chiuse a pugno: 4 rotolini orizzontali sul davanti della mano
        bw = p["body_w"]
        for i, fz in enumerate((0.03, 0.01, -0.01, -0.03)):
            o[f"finger_{side}{i}"] = L.tube(
                f"{prefix}_finger_{side}{i}",
                [hd + Vector((-0.03, -0.035, fz)) * bw, hd + Vector((0.03, -0.035, fz)) * bw],
                [0.0135 * bw, 0.0135 * bw], m_skin, ring=12, cap_segs=4)
        # pollice chiuso sul davanti del pugno (lato interno)
        o[f"thumb_{side}"] = L.sphere(f"{prefix}_thumb_{side}",
                                      hd + Vector((-sx * 0.03, -0.04, 0.012)) * p["body_w"],
                                      (0.024 * p["body_w"], 0.02 * p["body_w"], 0.03 * p["body_w"]),
                                      m_skin)

    # ---------------- gambe e scarpe
    for side, hx in (("r", -0.072), ("l", 0.072)):
        fx, fy = p[f"foot_{side}"]
        hip = S((hx, 0, 0.30))
        ankle = S((fx * 0.92, fy, 0.075))
        knee = hip.lerp(ankle, 0.5) + Vector((0, -p["knee_bend"], 0))
        o[f"leg_{side}"] = L.tube(f"{prefix}_leg_{side}", [hip, knee, ankle],
                                  [0.076 * p["body_w"], 0.072 * p["body_w"], 0.064 * p["body_w"]],
                                  m_pants)
        o[f"knee_{side}"] = knee
        bw = p["body_w"]
        shoe_h = 0.075 * sz
        o[f"shoe_{side}"] = L.rbox(f"{prefix}_shoe_{side}", (fx, fy - 0.03 * bw, shoe_h / 2 + 0.008),
                                   (0.11 * bw, 0.17 * bw, shoe_h), 0.035 * bw, m_shoe, segs=5)
        o[f"sole_{side}"] = L.rbox(f"{prefix}_sole_{side}", (fx, fy - 0.03 * bw, 0.009),
                                   (0.116 * bw, 0.176 * bw, 0.018), 0.008, m_sole, segs=3)

    o["params"] = p
    return o
