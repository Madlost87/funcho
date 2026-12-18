"""Libreria comune Mini Pop: materiali, primitive morbide, base col nome,
luci da studio, camera e render. Da usare dentro Blender (bpy).

Convenzioni (vedi CLAUDE.md / characters/_STYLE.md):
- metri, figura adulta = 1.0 m, piedi a z=0, base sotto (z<0), fronte verso -Y.
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BASE = "/usr/share/fonts/noto/NotoSerif-ExtraBold.ttf"

BASE_HEIGHT = 0.08
BASE_R_TOP = 0.27
BASE_R_BOT = 0.29


# ---------------------------------------------------------------- scena

def clear_scene():
    """Svuota la scena corrente (oggetti, collezioni, dati) senza toccare le preferenze."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for datablocks in (bpy.data.meshes, bpy.data.materials, bpy.data.curves,
                       bpy.data.lights, bpy.data.cameras, bpy.data.worlds,
                       bpy.data.images, bpy.data.textures):
        for block in list(datablocks):
            datablocks.remove(block)
    _ACTIVE_COLL[0] = None


def collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    return coll


_ACTIVE_COLL = [None]


def set_collection(name):
    _ACTIVE_COLL[0] = collection(name)


def _link(obj):
    coll = _ACTIVE_COLL[0] or bpy.context.scene.collection
    coll.objects.link(obj)
    return obj


# ---------------------------------------------------------------- colori / materiali

def hex_to_linear(h):
    h = h.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def _principled(mat):
    try:
        mat.use_nodes = True
    except Exception:
        pass
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def _set(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def mat(name, hex_color, rough=0.55, sss=0.0, coat=0.0, metal=0.0,
        emission=0.0, bump=0.0, bump_scale=60.0, color2=None):
    """Materiale vinile: opaco satinato di default. Nome sempre MP_<name>."""
    full = f"MP_{name}"
    m = bpy.data.materials.get(full)
    if m:
        return m
    m = bpy.data.materials.new(full)
    bsdf = _principled(m)
    col = hex_to_linear(hex_color)
    _set(bsdf, "Base Color", col)
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Metallic", metal)
    if sss:
        _set(bsdf, "Subsurface Weight", sss)
        _set(bsdf, "Subsurface Radius", (0.12, 0.05, 0.03))
        _set(bsdf, "Subsurface Scale", 0.02)
    if coat:
        _set(bsdf, "Coat Weight", coat)
        _set(bsdf, "Coat Roughness", 0.05)
    if emission:
        _set(bsdf, "Emission Color", col)
        _set(bsdf, "Emission Strength", emission)
    if bump:
        nt = m.node_tree
        noise = nt.nodes.new("ShaderNodeTexNoise")
        _set(noise, "Scale", bump_scale)
        _set(noise, "Detail", 8.0)
        bmp = nt.nodes.new("ShaderNodeBump")
        _set(bmp, "Strength", bump)
        _set(bmp, "Distance", 0.002)
        nt.links.new(noise.outputs[0], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        if color2:  # colore variegato (capelli rasati, marmo)
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].position = 0.35
            ramp.color_ramp.elements[0].color = hex_to_linear(color2)
            ramp.color_ramp.elements[1].position = 0.65
            ramp.color_ramp.elements[1].color = col
            nt.links.new(noise.outputs[0], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    m.diffuse_color = col
    return m


def eye_mat(name, iris_hex, sclera_ring=0.88, pupil=0.36, sclera=True):
    """Occhio lucido stile Mini Pop su una sfera di raggio 1 (fronte = -Y locale):
    pupilla nera (raggio `pupil`), iride col colore dato (più chiara vicino alla pupilla),
    anello scuro a `sclera_ring`, poi sclera bianca; sclera=False = bordo nero fino in fondo
    (occhi tutto iride, come molte statuette)."""
    full = f"MP_eye_{name}"
    m = bpy.data.materials.get(full)
    if m:
        return m
    m = bpy.data.materials.new(full)
    bsdf = _principled(m)
    _set(bsdf, "Roughness", 0.04)
    _set(bsdf, "Coat Weight", 1.0)
    _set(bsdf, "Coat Roughness", 0.02)
    nt = m.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    length = nt.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Z"])
    nt.links.new(comb.outputs[0], length.inputs[0])
    nt.links.new(length.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    iris = hex_to_linear(iris_hex)
    light = tuple(min(1.0, c * 1.8) for c in iris[:3]) + (1.0,)
    dark = tuple(c * 0.35 for c in iris[:3]) + (1.0,)
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    white = (0.9, 0.9, 0.88, 1) if sclera else (0.004, 0.004, 0.004, 1)
    stops = [
        (0.0, (0.004, 0.004, 0.004, 1)),
        (pupil, (0.004, 0.004, 0.004, 1)),
        (pupil + 0.04, light),
        (0.70, iris),
        (sclera_ring - 0.04, dark),
        (sclera_ring, dark),
        (sclera_ring + 0.02, white),
        (1.0, white),
    ]
    cr.elements[0].position, cr.elements[0].color = stops[0]
    cr.elements[1].position, cr.elements[1].color = stops[-1]
    for pos, col in stops[1:-1]:
        e = cr.elements.new(pos)
        e.color = col
    m.diffuse_color = iris
    return m


# ---------------------------------------------------------------- primitive

def _finish(obj, material, smooth=True, subsurf=0):
    me = obj.data
    if smooth and hasattr(me, "polygons"):
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if material is not None:
        me.materials.append(material)
    if subsurf:
        mod = obj.modifiers.new("Subsurf", "SUBSURF")
        mod.levels = subsurf
        mod.render_levels = subsurf
    return obj


def _obj_from_bm(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return _link(bpy.data.objects.new(name, me))


def sphere(name, loc, scale, material, seg=48, subsurf=0):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    obj = _obj_from_bm(name, bm)
    obj.location = loc
    obj.scale = scale if hasattr(scale, "__len__") else (scale,) * 3
    return _finish(obj, material, subsurf=subsurf)


def rbox(name, loc, size, radius, material, segs=5, subsurf=0):
    """Box con spigoli arrotondati (size = dimensioni totali)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    r = min(radius, min(size) * 0.499)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, offset_type="OFFSET",
                    segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    obj = _obj_from_bm(name, bm)
    obj.location = loc
    return _finish(obj, material, subsurf=subsurf)


def tube(name, pts, radii, material, ring=24, cap_segs=6, caps=(True, True), subsurf=1):
    """Tubo morbido lungo una polilinea con raggi variabili e calotte semisferiche.
    Usato per braccia, gambe, sopracciglia, bocca, manici."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    tans = []
    for i in range(n):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        tans.append((b - a).normalized())
    up = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
    normal = tans[0].cross(up).normalized()
    frames = []
    for i in range(n):
        if i:
            q = tans[i - 1].rotation_difference(tans[i])
            normal = (q @ normal).normalized()
        frames.append((normal.copy(), tans[i].cross(normal).normalized()))

    verts, faces, rings = [], [], []

    def add_ring(center, r, nrm, bin_):
        idx = len(verts)
        for k in range(ring):
            a = 2 * math.pi * k / ring
            verts.append(center + r * (math.cos(a) * nrm + math.sin(a) * bin_))
        rings.append(idx)

    pole_start = pole_end = None
    if caps[0]:
        nrm, bin_ = frames[0]
        pole_start = len(verts)
        verts.append(pts[0] - tans[0] * radii[0])
        for k in range(1, cap_segs):
            phi = math.pi / 2 * (1 - k / cap_segs)
            add_ring(pts[0] - tans[0] * radii[0] * math.sin(phi), radii[0] * math.cos(phi), nrm, bin_)
    for i in range(n):
        add_ring(pts[i], radii[i], *frames[i])
    if caps[1]:
        nrm, bin_ = frames[-1]
        for k in range(1, cap_segs):
            phi = math.pi / 2 * k / cap_segs
            add_ring(pts[-1] + tans[-1] * radii[-1] * math.sin(phi), radii[-1] * math.cos(phi), nrm, bin_)
        pole_end = len(verts)
        verts.append(pts[-1] + tans[-1] * radii[-1])

    for r0, r1 in zip(rings, rings[1:]):
        for k in range(ring):
            k1 = (k + 1) % ring
            faces.append((r0 + k, r0 + k1, r1 + k1, r1 + k))
    if pole_start is not None:
        r0 = rings[0]
        for k in range(ring):
            faces.append((pole_start, r0 + (k + 1) % ring, r0 + k))
    if pole_end is not None:
        r1 = rings[-1]
        for k in range(ring):
            faces.append((r1 + k, r1 + (k + 1) % ring, pole_end))

    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    obj = _link(bpy.data.objects.new(name, me))
    return _finish(obj, material, subsurf=subsurf)


def deform(obj, fn):
    """Applica fn(Vector locale) -> Vector a ogni vertice."""
    for v in obj.data.vertices:
        v.co = fn(v.co.copy())
    obj.data.update()


def surface_point(obj, x, z, from_y=-5.0, direction=(0, 1, 0)):
    """Punto e normale della superficie di obj colpendo da -Y (coord. mondo)."""
    bpy.context.view_layer.update()
    inv = obj.matrix_world.inverted()
    o = inv @ Vector((x, from_y, z))
    d = (inv.to_3x3() @ Vector(direction)).normalized()
    hit, loc, nrm, _ = obj.ray_cast(o, d)
    if not hit:
        raise RuntimeError(f"nessuna superficie su {obj.name} a x={x} z={z}")
    return obj.matrix_world @ loc, (obj.matrix_world.to_3x3() @ nrm).normalized()


def look_rot(obj, direction, up=(0, 0, 1), axis="-Y"):
    """Ruota obj perché il suo asse `axis` punti verso direction."""
    q = Vector(direction).to_track_quat(axis, "Z")
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = q


def parent(children, par):
    for c in children:
        mw = c.matrix_world.copy()
        c.parent = par
        c.matrix_world = mw


def fuse(name, objs, voxel=0.004, smooth=8, factor=0.5):
    """Fonde più pezzi in un'unica superficie organica (remesh a voxel + smussatura),
    come una statuetta scolpita in un pezzo solo. Ogni faccia riprende il materiale
    del pezzo originale più vicino. I pezzi originali vengono eliminati."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    verts, faces, sources, mats = [], [], [], []
    for ob in objs:
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        me.transform(ob.matrix_world)
        off = len(verts)
        verts.extend(v.co.copy() for v in me.vertices)
        faces.extend(tuple(off + i for i in p.vertices) for p in me.polygons)
        m = ob.data.materials[0] if ob.data.materials else None
        if m not in mats:
            mats.append(m)
        sources.append((BVHTree.FromPolygons([v.co.copy() for v in me.vertices],
                                             [tuple(p.vertices) for p in me.polygons]),
                        mats.index(m)))
        bpy.data.meshes.remove(me)
    raw = bpy.data.meshes.new(name + "_raw")
    raw.from_pydata([tuple(v) for v in verts], [], faces)
    tmp = _link(bpy.data.objects.new(name + "_raw", raw))
    rm = tmp.modifiers.new("Remesh", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = voxel
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.meshes.remove(raw)
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=factor,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    idx = []
    for poly in me.polygons:
        best, bi = 1e9, 0
        for bvh, mi in sources:
            hit = bvh.find_nearest(poly.center)
            if hit[0] is not None and hit[3] < best:
                best, bi = hit[3], mi
        idx.append(bi)
    me.polygons.foreach_set("material_index", idx)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.name = name
    for ob in objs:
        bpy.data.objects.remove(ob, do_unlink=True)
    return _link(bpy.data.objects.new(name, me))


def empty(name, loc=(0, 0, 0)):
    e = _link(bpy.data.objects.new(name, None))
    e.location = loc
    return e


# ---------------------------------------------------------------- base col nome

def base_with_name(prefix, label, r_top=BASE_R_TOP, r_bot=BASE_R_BOT, h=BASE_HEIGHT,
                   text_size=0.064, extra_objs=()):
    m_base = mat("base_black", "#27221F", rough=0.45)
    m_txt = mat("base_text", "#F1E3C8", rough=0.4)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=128,
                          radius1=r_bot, radius2=r_top, depth=h)
    top = [e for e in bm.edges if all(v.co.z > h / 2 - 1e-5 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=top, offset=0.012, offset_type="OFFSET", segments=4,
                    profile=0.5, affect="EDGES", clamp_overlap=True)
    bot = [e for e in bm.edges if all(v.co.z < -h / 2 + 1e-5 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=bot, offset=0.004, offset_type="OFFSET", segments=2,
                    profile=0.5, affect="EDGES", clamp_overlap=True)
    base = _obj_from_bm(f"{prefix}_base", bm)
    base.location = (0, 0, -h / 2)
    _finish(base, m_base)
    try:
        base.data.set_sharp_from_angle(angle=math.radians(40))
    except Exception:
        pass

    # testo: creato piatto, poi avvolto sul fianco inclinato della base
    cu = bpy.data.curves.new(f"{prefix}_label_curve", "FONT")
    cu.body = label
    if os.path.exists(FONT_BASE):
        cu.font = bpy.data.fonts.load(FONT_BASE, check_existing=True)
    cu.size = text_size
    cu.extrude = 0.004
    cu.bevel_depth = 0.0012
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    tmp = bpy.data.objects.new("_tmp_text", cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)

    zc = -h / 2 - 0.004
    slope = (r_bot - r_top) / h

    def r_at(z):  # raggio del fianco alla quota z (mondo)
        return r_top + slope * (0 - z)

    for v in me.vertices:
        x, y, z = v.co
        zw = zc + y
        R = r_at(zw) - 0.003 + (z + 0.004)  # retro del testo appena dentro il fianco
        th = x / r_at(zc)
        v.co = Vector((R * math.sin(th), -R * math.cos(th), zw))
    me.update()
    label_obj = _link(bpy.data.objects.new(f"{prefix}_label", me))
    _finish(label_obj, m_txt, smooth=False)
    parent([label_obj, *extra_objs], base)
    return base


# ---------------------------------------------------------------- luci, camera, render

def studio(world_strength=0.15):
    world = bpy.data.worlds.new("MP_world")
    bpy.context.scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.6, 0.6, 0.62, 1)
    bg.inputs["Strength"].default_value = world_strength

    def area(name, loc, target, power, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = power
        ld.size = size
        ld.color = color
        ob = _link(bpy.data.objects.new(name, ld))
        ob.location = loc
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
        return ob

    area("MP_key", (-1.6, -2.4, 2.2), (0, 0, 0.5), 170, 1.6, (1.0, 0.95, 0.88))
    area("MP_fill", (2.2, -1.8, 1.0), (0, 0, 0.5), 60, 2.0, (0.92, 0.95, 1.0))
    area("MP_rim", (0.6, 2.4, 2.0), (0, 0, 0.6), 150, 1.2)
    area("MP_top", (0, -0.4, 3.0), (0, 0, 0.5), 40, 2.5)


def camera_front(name="MP_cam_front", target=(0, 0, 0.42), dist=2.9, height=1.02, lens=85):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cam = _link(bpy.data.objects.new(name, cd))
    cam.location = (0, -dist, height)
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(target) - cam.location).to_track_quat("-Z", "Y")
    bpy.context.scene.camera = cam
    return cam


def render_settings(res=(822, 900), samples=96):
    sc = bpy.context.scene
    try:
        sc.render.engine = "CYCLES"
    except TypeError as e:
        print("Cycles non disponibile:", e)
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
        sc.cycles.device = "CPU"
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    for vt in ("Standard", "AgX"):
        try:
            sc.view_settings.view_transform = vt
            break
        except TypeError:
            continue
    sc.view_settings.look = "None"


def render(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER:", path)


def save(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("SAVED:", path)
