# =====================================================================
#  ORIGINAL GROUND-EFFECT F1 CAR  -  assembled + exploded view
#  Blender 4.2 LTS or newer (tested on 5.x). Run in the Scripting tab.
#  Everything is built procedurally: no add-ons, no image textures.
#  Livery: glossy navy / red / white / black with an original chevron
#  emblem. No real team's logos or sponsor marks.
# =====================================================================

# ==== CONFIG ==========================================================
FPS = 30
FRAMES = 180
RES = (1920, 1080)
ENGINE = "CYCLES"           # "CYCLES" (best quality) or "EEVEE" (fast)
SAMPLES = 256               # Cycles samples (denoised); 128 = faster drafts
STUDIO = "STUDIO_FLOOR"     # "STUDIO_FLOOR" (dark glossy studio), "SHADOW_ONLY", or "NONE"
DEPTH_OF_FIELD = True       # soft background focus on the hero cameras
TURNTABLE = False           # True = whole car spins 360 over the animation
ADD_HAZE = False            # True = light studio haze (Cycles, slower renders)
ADD_INTERIOR = True         # cockpit seat/wheel + power unit under the cover
ADD_ANIMATION = True        # assembled -> exploded -> re-assembled
ORBIT_CAMERA = True         # gentle camera swing around the car
ORBIT_DEGREES = 50
SAVE_BLEND_PATH = ""        # e.g. "//F1_Master.blend" ; empty = don't save

# ---- Web export (portfolio site: Three.js + GSAP ScrollTrigger) ----
EXPORT_GLB = True           # write a .glb of the assembled car after building
EXPORT_GLB_PATH = "//car.glb"   # "//" = next to the saved .blend (unsaved -> home folder)
GLB_NOSE_MINUS_Y = True     # export with the nose pointing -Y (as in the masterplan)
EXPORT_DRACO = False        # True = Draco-compressed meshes (smaller file; needs DRACOLoader on the site)

BODY_COLOR   = "#0f1c3f"    # glossy navy bodywork
ACCENT_COLOR = "#c8102e"    # glossy red nose tip + accents
DECAL_WHITE  = "#f4f6f8"
CARBON_A     = "#08090a"    # carbon weave dark
CARBON_B     = "#16171a"    # carbon weave light
TIRE_COLOR   = "#060606"
HALO_COLOR   = "#0b0b0c"

# Exploded-view distances (meters)
EXPLODE_NOSE      = 0.50    # nose + front wing forward
EXPLODE_REAR_WING = 0.50    # rear wing backward
EXPLODE_COVER     = 0.55    # engine cover upward
EXPLODE_WHEELS    = 0.38    # each wheel outward along its axle
EXPLODE_SIDEPODS  = 0.35    # each sidepod outward

# Timing (frames)
T_EXPLODE_START    = 40     # parts start separating
T_REASSEMBLE_START = 125    # parts start returning
MOVE_FRAMES        = 40     # length of each part's move
STILL_ASSEMBLED    = 1      # good frame for the assembled still
STILL_EXPLODED     = 110    # good frame for the exploded still
# =====================================================================

import bpy, bmesh, math, random, os
from mathutils import Vector
random.seed(42)

# ---------- scene reset ----------
def reset_scene():
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.curves,
                bpy.data.lights, bpy.data.cameras, bpy.data.actions,
                bpy.data.node_groups):
        for item in list(blk):
            blk.remove(item)
    for m in list(bpy.context.scene.timeline_markers):
        bpy.context.scene.timeline_markers.remove(m)

def coll(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c

# ---------- color + material helpers ----------
def hex_to_linear(h, a=1.0):
    h = h.lstrip('#')
    def ch(v):
        v = int(v, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (ch(h[0:2]), ch(h[2:4]), ch(h[4:6]), a)

_BSDF_ALIASES = {
    "Subsurface": ["Subsurface Weight", "Subsurface"],
    "Specular": ["Specular IOR Level", "Specular"],
    "Transmission": ["Transmission Weight", "Transmission"],
    "Emission": ["Emission Color", "Emission"],
    "Coat": ["Coat Weight", "Clearcoat"],
    "Sheen": ["Sheen Weight", "Sheen"],
}

def bsdf_set(bsdf, key, value):
    for name in _BSDF_ALIASES.get(key, [key]):
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return True
    return False

def make_mat(name, color="#cccccc", rough=0.5, metal=0.0, **extra):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf_set(bsdf, "Base Color", hex_to_linear(color))
    bsdf_set(bsdf, "Roughness", rough)
    bsdf_set(bsdf, "Metallic", metal)
    for k, v in extra.items():
        bsdf_set(bsdf, k.replace('_', ' '), v)
    return m

def carbon_mat(name="Carbon_Satin"):
    """Woven carbon fibre: alternating tows (2x2 weave) that catch the light
    differently, with matching bump and roughness, under a satin clear coat."""
    m = make_mat(name, CARBON_A, rough=0.3, Coat=0.6)
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N.get("Principled BSDF")
    if "Coat Roughness" in bsdf.inputs: bsdf.inputs["Coat Roughness"].default_value = 0.12
    def M(op, a, b=None, val=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        if isinstance(a, (int, float)): n.inputs[0].default_value = a
        else: L.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)): n.inputs[1].default_value = b
            else: L.new(b, n.inputs[1])
        return n.outputs[0]
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (140, 140, 140)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(mp.outputs["Vector"], sep.inputs[0])
    u = M('ADD', sep.outputs["X"], sep.outputs["Z"])          # works on any face direction
    v = M('SUBTRACT', sep.outputs["Y"], sep.outputs["Z"])
    parity = M('ABSOLUTE', M('MODULO', M('ADD', M('FLOOR', u), M('FLOOR', v)), 2.0))
    tow_u = M('SINE', M('MULTIPLY', M('FRACT', u), math.pi))
    tow_v = M('SINE', M('MULTIPLY', M('FRACT', v), math.pi))
    weave = M('ADD', M('MULTIPLY', tow_u, parity), M('MULTIPLY', tow_v, M('SUBTRACT', 1.0, parity)))
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hex_to_linear(CARBON_A)
    ramp.color_ramp.elements[1].color = hex_to_linear(CARBON_B)
    L.new(weave, ramp.inputs["Fac"]); L.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    rr = N.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.42; rr.inputs["To Max"].default_value = 0.22
    L.new(weave, rr.inputs["Value"]); L.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12
    L.new(weave, bump.inputs["Height"]); L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m

def car_paint(name, color, flake=0.25, base_rough=0.32):
    """Glossy automotive paint: metallic flake base under a mirror clear coat."""
    m = make_mat(name, color, rough=base_rough, metal=flake, Coat=1.0)
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N.get("Principled BSDF")
    if "Coat Roughness" in bsdf.inputs: bsdf.inputs["Coat Roughness"].default_value = 0.03
    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 1800
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.035
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    L.new(vor.outputs["Distance"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m

def rubber_mat(name="Tire_Rubber"):
    m = make_mat(name, TIRE_COLOR, rough=0.82, Specular=0.22)
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N.get("Principled BSDF")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 300
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.58; mr.inputs["To Max"].default_value = 0.82
    L.new(nz.outputs["Fac"], mr.inputs["Value"])
    L.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    tc = N.new("ShaderNodeTexCoord")
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = 'RINGS'; wv.inputs["Scale"].default_value = 45
    sc = N.new("ShaderNodeTexNoise"); sc.inputs["Scale"].default_value = 40; sc.inputs["Detail"].default_value = 6
    hgt = N.new("ShaderNodeMath"); hgt.operation = 'ADD'
    L.new(tc.outputs["Object"], wv.inputs["Vector"]); L.new(tc.outputs["Object"], sc.inputs["Vector"])
    L.new(wv.outputs["Fac"], hgt.inputs[0]); L.new(sc.outputs["Fac"], hgt.inputs[1])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.04
    L.new(hgt.outputs[0], bump.inputs["Height"]); L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m

# ---------- mesh helpers (no viewport context needed) ----------
def _obj_from_bm(name, bm, collection, loc, rot, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    if mat: ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = smooth and len(p.vertices) <= 4   # ngon caps stay flat
    return ob

def add_bevel(ob, width=0.01, segs=2):
    b = ob.modifiers.new("Bevel", 'BEVEL'); b.width = width; b.segments = segs
    b.limit_method = 'ANGLE'
    return b

def add_subsurf(ob, levels=2):
    m = ob.modifiers.new("Subsurf", 'SUBSURF'); m.levels = levels; m.render_levels = levels + 1

def box(name, size=(1,1,1), loc=(0,0,0), rot=(0,0,0), mat=None, col=None, bevel=0.0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    ob = _obj_from_bm(name, bm, col, loc, rot, mat, smooth=False)
    if bevel: add_bevel(ob, bevel)
    return ob

def cylinder(name, r=0.5, depth=1.0, verts=48, loc=(0,0,0), rot=(0,0,0), mat=None, col=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=depth)
    return _obj_from_bm(name, bm, col, loc, rot, mat)

def sphere(name, r=0.5, loc=(0,0,0), mat=None, col=None, subdiv=3):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=r)
    return _obj_from_bm(name, bm, col, loc, (0,0,0), mat)

def rod(name, p1, p2, r, mat, col):
    p1, p2 = Vector(p1), Vector(p2); d = p2 - p1
    ob = cylinder(name, r, d.length, 12, loc=(p1 + p2) / 2, mat=mat, col=col)
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = d.to_track_quat('Z', 'Y')
    return ob

def empty(name, loc=(0,0,0), col=None):
    e = bpy.data.objects.new(name, None); col.objects.link(e)
    e.location = loc; e.empty_display_size = 0.3
    return e

def parent(child, par):
    # All assembly empties sit at the world origin, so no inverse is needed.
    child.parent = par

def cut(target, cutter):
    m = target.modifiers.new(f"Bool_{cutter.name}", 'BOOLEAN')
    m.operation = 'DIFFERENCE'; m.object = cutter; m.solver = 'EXACT'
    cutter.hide_render = True; cutter.display_type = 'WIRE'
    return m

# ---------- body-shaping helpers ----------
def superellipse_ring(cx, cz, w, h, n, y, ring, inset=0.0, side=0):
    """One cross-section of the body. n>2 = boxier, n=2 = ellipse.
    inset>0 pulls the lower outboard edge inward = sidepod undercut."""
    pts = []
    for i in range(ring):
        t = 2 * math.pi * i / ring
        c, s = math.cos(t), math.sin(t)
        sx = math.copysign(abs(c) ** (2.0 / n), c)
        sz = math.copysign(abs(s) ** (2.0 / n), s)
        lx = w * sx
        if inset and sz < 0 and side * sx > 0:
            lx *= (1 - inset * (-sz) ** 0.8)
        pts.append((cx + lx, y, cz + h * sz))
    return pts

def loft(name, sections, ring=40, mat=None, col=None, subsurf=1,
         inset=0.0, side=0, front_cap_mat=None):
    """Skin a list of sections (y, cx, cz, half_w, half_h, n) into a body."""
    bm = bmesh.new(); rings = []
    for (y, cx, cz, w, h, n) in sections:
        rings.append([bm.verts.new(p) for p in
                      superellipse_ring(cx, cz, w, h, n, y, ring, inset, side)])
    for a, b in zip(rings, rings[1:]):
        for i in range(ring):
            j = (i + 1) % ring
            bm.faces.new((a[i], a[j], b[j], b[i]))
    f0 = bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # front cap = the section with the largest y
    front = f0 if sections[0][0] > sections[-1][0] else bm.faces[-1]
    if front_cap_mat: front.material_index = 1
    ob = _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat)
    if front_cap_mat: ob.data.materials.append(front_cap_mat)
    if subsurf: add_subsurf(ob, subsurf)
    return ob

def airfoil_profile(chord, thick, camber, aoa_deg, n=14):
    """Inverted (downforce) airfoil in the YZ plane, leading edge at y=0, TE at y=-chord."""
    up, lo = [], []
    ta = math.tan(math.radians(aoa_deg))
    for i in range(n + 1):
        u = (1 - math.cos(math.pi * i / n)) / 2
        yt = 5 * thick * (0.2969 * math.sqrt(u) - 0.126 * u - 0.3516 * u**2
                          + 0.2843 * u**3 - 0.1036 * u**4)
        yc = camber * 4 * u * (1 - u)
        y = -u * chord; zt = u * chord * ta
        up.append((y, (yc + yt) * chord + zt)); lo.append((y, (yc - yt) * chord + zt))
    return up + list(reversed(lo[1:-1]))

def wing(name, chord, thick, camber, aoa, span, y_le, z_le, mat, col, x_center=0.0):
    prof = airfoil_profile(chord, thick, camber, aoa)
    bm = bmesh.new()
    Lv = [bm.verts.new((x_center - span/2, y_le + py, z_le + pz)) for py, pz in prof]
    Rv = [bm.verts.new((x_center + span/2, y_le + py, z_le + pz)) for py, pz in prof]
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((Lv[i], Lv[j], Rv[j], Rv[i]))
    bm.faces.new(Lv); bm.faces.new(list(reversed(Rv)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat)
    te = (y_le - chord, z_le + chord * math.tan(math.radians(aoa)))
    return ob, te

def prism_xy(name, outline, z0, z1, mat, col):
    """Extrude a convex XY outline between z0 and z1 (floor plates)."""
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in outline]
    top = [bm.verts.new((x, y, z1)) for x, y in outline]
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(list(reversed(bot))); bm.faces.new(top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat, smooth=False)

def prism_yz(name, outline, x_half, mat, col, x_center=0.0):
    """Extrude a YZ outline along X (fins, endplates)."""
    bm = bmesh.new()
    a = [bm.verts.new((x_center - x_half, y, z)) for y, z in outline]
    b = [bm.verts.new((x_center + x_half, y, z)) for y, z in outline]
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(a))); bm.faces.new(b)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat, smooth=False)

def decal(name, quad_yz, side, x_guess, target, mat, col, res=6):
    """A thin livery panel that shrink-wraps onto a curved body side."""
    (y0, z0), (y1, z1), (y2, z2), (y3, z3) = quad_yz
    bm = bmesh.new(); g = []
    for i in range(res + 1):
        row = []
        for j in range(res + 1):
            u, v = i / res, j / res
            y = (1-u)*(1-v)*y0 + u*(1-v)*y1 + u*v*y2 + (1-u)*v*y3
            z = (1-u)*(1-v)*z0 + u*(1-v)*z1 + u*v*z2 + (1-u)*v*z3
            row.append(bm.verts.new((side * x_guess, y, z)))
        g.append(row)
    for i in range(res):
        for j in range(res):
            bm.faces.new((g[i][j], g[i+1][j], g[i+1][j+1], g[i][j+1]))
    ob = _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat)
    sw = ob.modifiers.new("Wrap", 'SHRINKWRAP')
    sw.target = target; sw.wrap_method = 'NEAREST_SURFACEPOINT'
    sw.wrap_mode = 'ABOVE_SURFACE'; sw.offset = 0.003
    return ob

def decal_xy(name, quad_xy, z_guess, target, mat, col, res=10):
    """A livery panel seen from above, shrink-wrapped onto the top of a body."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = quad_xy
    bm = bmesh.new(); g = []
    for i in range(res + 1):
        row = []
        for j in range(res + 1):
            u, v = i / res, j / res
            x = (1-u)*(1-v)*x0 + u*(1-v)*x1 + u*v*x2 + (1-u)*v*x3
            y = (1-u)*(1-v)*y0 + u*(1-v)*y1 + u*v*y2 + (1-u)*v*y3
            row.append(bm.verts.new((x, y, z_guess)))
        g.append(row)
    for i in range(res):
        for j in range(res):
            bm.faces.new((g[i][j], g[i+1][j], g[i+1][j+1], g[i][j+1]))
    ob = _obj_from_bm(name, bm, col, (0,0,0), (0,0,0), mat)
    sw = ob.modifiers.new("Wrap", 'SHRINKWRAP')
    sw.target = target; sw.wrap_method = 'NEAREST_SURFACEPOINT'
    sw.wrap_mode = 'ABOVE_SURFACE'; sw.offset = 0.003
    return ob

def studio(col):
    """Dark seamless studio: glossy concrete-like floor curving up into a backdrop."""
    if STUDIO == "NONE": return None
    prof = [(14.0, 0.0), (-5.0, 0.0)]
    for i in range(1, 9):
        a = math.radians(90 * i / 8); r = 4.0
        prof.append((-5.0 - r * math.sin(a), r - r * math.cos(a)))
    prof.append((-9.0, 12.0))
    bm = bmesh.new()
    A = [bm.verts.new((-22, y, z)) for y, z in prof]
    B = [bm.verts.new((22, y, z)) for y, z in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((A[i], A[i+1], B[i+1], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = make_mat("Studio_Floor", "#0a0b0d", rough=0.3, Specular=0.12)
    nt = m.node_tree; N = nt.nodes; L = nt.links; bsdf = N.get("Principled BSDF")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 8
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.18; mr.inputs["To Max"].default_value = 0.42
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    fl = _obj_from_bm("Studio_Floor", bm, col, (0, 0, 0), (0, 0, 0), m)
    if STUDIO == "SHADOW_ONLY":
        fl.is_shadow_catcher = True
    return fl

def tire(name, center, width, mat, col, r_out=0.36, r_in=0.235):
    """Slick tyre: rounded cross-section spun around the axle (X axis)."""
    hw = width / 2
    half = [(r_in, -hw*0.93), (r_in+0.015, -hw), (r_out-0.045, -hw*0.995), (r_out-0.022, -hw*0.965),
            (r_out-0.009, -hw*0.91), (r_out-0.002, -hw*0.80), (r_out, -hw*0.62), (r_out, -hw*0.2)]
    prof = half + [(r, -a) for r, a in reversed(half)]
    me = bpy.data.meshes.new(name)
    n = len(prof)
    me.from_pydata([(x, 0, z) for x, z in prof], [(i, (i+1) % n) for i in range(n)], [])
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    ob.location = center; ob.rotation_euler = (0, math.radians(90), 0)
    s = ob.modifiers.new("Screw", 'SCREW'); s.steps = 72; s.render_steps = 72
    s.use_merge_vertices = True; s.use_smooth_shade = True; s.use_normal_calculate = True
    ob.data.materials.append(mat)
    return ob

# ---------- animation helpers (version-safe) ----------
def key(ob, path, frame, value=None):
    if value is not None:
        setattr(ob, path, value)
    ob.keyframe_insert(data_path=path, frame=frame)

def _fcurves(ob):
    ad = ob.animation_data
    if not ad or not ad.action: return []
    act = ad.action
    if hasattr(act, "layers") and len(act.layers):
        out = []
        for layer in act.layers:
            for strip in layer.strips:
                cb = strip.channelbag(ad.action_slot) if hasattr(strip, "channelbag") else None
                if cb: out.extend(cb.fcurves)
        if out: return out
    return list(getattr(act, "fcurves", []))

def ease(ob, interp='BEZIER', easing='EASE_IN_OUT'):
    for fc in _fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = interp; kp.easing = easing

# ---------- camera, lights, render ----------
def camera(name, loc, target, lens=50, col=None):
    cd = bpy.data.cameras.new(name); cd.lens = lens
    cam = bpy.data.objects.new(name, cd); col.objects.link(cam)
    cam.location = loc
    t = target if isinstance(target, bpy.types.Object) else empty(name + "_Target", target, col)
    c = cam.constraints.new('TRACK_TO'); c.target = t
    c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
    return cam

def area_light(name, loc, target, power=500, size=2.0, color="#ffffff", col=None, size_y=None):
    ld = bpy.data.lights.new(name, 'AREA'); ld.energy = power; ld.size = size
    if size_y: ld.shape = 'RECTANGLE'; ld.size_y = size_y
    ld.color = hex_to_linear(color)[:3]
    lo = bpy.data.objects.new(name, ld); col.objects.link(lo)
    lo.location = loc
    lo.rotation_mode = 'QUATERNION'
    lo.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y')
    return lo

def world(color="#1c1f26", strength=0.3):
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = hex_to_linear(color); bg.inputs[1].default_value = strength

def set_engine(name):
    items = bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items.keys()
    if name == "EEVEE":
        for cand in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if cand in items:
                bpy.context.scene.render.engine = cand; return
    bpy.context.scene.render.engine = 'CYCLES'
    bpy.context.scene.cycles.samples = 128

def render_setup():
    s = bpy.context.scene
    set_engine(ENGINE)
    s.render.resolution_x, s.render.resolution_y = RES
    s.render.fps = FPS; s.frame_start = 1; s.frame_end = FRAMES
    try: s.view_settings.view_transform = 'AgX'
    except TypeError: s.view_settings.view_transform = 'Filmic'
    for look in ("AgX - Medium High Contrast", "AgX - Punchy", "Medium High Contrast"):
        try: s.view_settings.look = look; break
        except TypeError: pass
    s.render.resolution_percentage = 100
    s.unit_settings.system = 'METRIC'
    if s.render.engine == 'CYCLES':
        s.cycles.samples = SAMPLES
        s.cycles.use_adaptive_sampling = True
        s.cycles.use_denoising = True
        s.cycles.max_bounces = 12; s.cycles.glossy_bounces = 6
        s.cycles.caustics_reflective = False; s.cycles.caustics_refractive = False
        s.cycles.blur_glossy = 0.5
    else:
        ee = s.eevee
        for attr, val in (("use_raytracing", True), ("use_shadows", True), ("taa_render_samples", 128),
                          ("use_gtao", True), ("use_ssr", True)):
            if hasattr(ee, attr):
                try: setattr(ee, attr, val)
                except Exception: pass

# =====================================================================
# ---------- smooth section-loft (F1 bodywork) ----------
def _cr(p0, p1, p2, p3, t):
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t)

def profile_loft(name, stations, mat, col, mirror=True, steps=4, subsurf=2,
                 front_cap_mat=None, paint_mat=None, paint_pred=None, paints=None):
    """stations: [(y, [(x,z),...])]. With mirror=True the list is a half profile
    from top-centre down the +X side to bottom-centre; it is mirrored to -X.
    Stations are smoothed along the length with Catmull-Rom curves."""
    rings = []
    for y, pts in stations:
        full = list(pts) + ([(-x, z) for x, z in reversed(pts[1:-1])] if mirror else [])
        rings.append([Vector((x, y, z)) for x, z in full])
    K = len(rings[0]); n = len(rings)
    dense = []
    for i in range(n - 1):
        r0, r1, r2, r3 = rings[max(i - 1, 0)], rings[i], rings[i + 1], rings[min(i + 2, n - 1)]
        for s in range(steps):
            t = s / steps
            dense.append([_cr(r0[k], r1[k], r2[k], r3[k], t) for k in range(K)])
    dense.append(rings[-1])
    bm = bmesh.new()
    vr = [[bm.verts.new(p) for p in ring] for ring in dense]
    for a, b in zip(vr, vr[1:]):
        for k in range(K):
            j = (k + 1) % K
            bm.faces.new((a[k], a[j], b[j], b[k]))
    c0 = bm.faces.new(list(reversed(vr[0]))); c1 = bm.faces.new(vr[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mats = [mat]
    if front_cap_mat:
        mats.append(front_cap_mat)
        (c0 if dense[0][0].y > dense[-1][0].y else c1).material_index = len(mats) - 1
    paints = list(paints or []) + ([(paint_mat, paint_pred)] if paint_mat and paint_pred else [])
    for pm, pp in paints:
        mats.append(pm); idx = len(mats) - 1
        for f in bm.faces:
            if len(f.verts) == 4 and pp(f.calc_center_median()):
                f.material_index = idx
    ob = _obj_from_bm(name, bm, col, (0, 0, 0), (0, 0, 0), None)
    for m in mats: ob.data.materials.append(m)
    if subsurf: add_subsurf(ob, subsurf)
    return ob

def tub_half(w, top, bot, sh=0.06):
    m = (top + bot) / 2
    return [(0, top), (w * 0.55, top), (w * 0.9, top - sh * 0.4), (w, top - sh),
            (w, m), (w * 0.95, bot + 0.04), (w * 0.7, bot), (0, bot)]

def cover_half(hw, top, wb, zs, zb):
    return [(0, top), (hw * 0.7, top - 0.005), (hw, top - 0.05), (hw + 0.03, zs + 0.06),
            (wb * 0.85, zs + 0.01), (wb, zs - 0.03), (wb * 0.9, zb), (0, zb)]

def sidepod_ring(xi, xo, zt, zm, xu, zb, side):
    pts = [(xi, zt + 0.02), (xo - 0.08, zt), (xo - 0.015, zt - 0.035), (xo, zt - 0.09),
           (xo - 0.01, zm), (xu + 0.06, zb + 0.05), (xu, zb), (xi, zb)]
    if side < 0: pts = list(reversed(pts))
    return [(side * x, z) for x, z in pts]

def wing_span(name, xs, fn, mat, col):
    """Airfoil swept along X; fn(x) -> (chord, thick, camber, aoa, y_le, z_le)
    so chord, height and angle can change across the span."""
    bm = bmesh.new(); rings = []
    for x in xs:
        c, t, cb, a, yl, zl = fn(x)
        rings.append([bm.verts.new((x, yl + py, zl + pz)) for py, pz in airfoil_profile(c, t, cb, a)])
    K = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for k in range(K):
            j = (k + 1) % K
            bm.faces.new((a[k], a[j], b[j], b[k]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj_from_bm(name, bm, col, (0, 0, 0), (0, 0, 0), mat)

def gurney(name, xs, fn, mat, col, h=0.016):
    """Small vertical lip along a wing's trailing edge."""
    bm = bmesh.new(); lo, hi = [], []
    for x in xs:
        c, t, cb, a, yl, zl = fn(x)
        ty, tz = yl - c, zl + c * math.tan(math.radians(a))
        lo.append(bm.verts.new((x, ty, tz))); hi.append(bm.verts.new((x, ty + 0.002, tz + h)))
    for i in range(len(xs) - 1):
        bm.faces.new((lo[i], lo[i+1], hi[i+1], hi[i]))
    ob = _obj_from_bm(name, bm, col, (0, 0, 0), (0, 0, 0), mat)
    so = ob.modifiers.new("Solidify", 'SOLIDIFY'); so.thickness = 0.003
    return ob

def hollow_rim(name, center, width, side, mat, col):
    """Open-backed rim barrel + face, so the brakes show from the inside."""
    hw = width / 2 * 0.82
    prof = [(0.212, -hw), (0.236, -hw + 0.01), (0.236, hw * 0.9), (0.222, hw), (0.205, hw * 0.78),
            (0.12, hw * 0.70), (0.05, hw * 0.66)]
    me = bpy.data.meshes.new(name)
    me.from_pydata([(r, 0, a) for r, a in prof], [(i, i + 1) for i in range(len(prof) - 1)], [])
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    ob.location = center; ob.rotation_euler = (0, math.radians(90 * side), 0)
    sc = ob.modifiers.new("Screw", 'SCREW'); sc.steps = 64; sc.render_steps = 64
    sc.use_smooth_shade = True; sc.use_normal_calculate = True
    so = ob.modifiers.new("Solidify", 'SOLIDIFY'); so.thickness = 0.008
    ob.data.materials.append(mat)
    return ob

def linspace(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]

def world_gradient(bottom="#101215", top="#5b6068", strength=0.8):
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w; w.use_nodes = True
    N = w.node_tree.nodes; L = w.node_tree.links
    bg = N.get("Background"); bg.inputs[1].default_value = strength
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.15; mr.inputs["From Max"].default_value = 0.9
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hex_to_linear(bottom)
    ramp.color_ramp.elements[1].color = hex_to_linear(top)
    L.new(tc.outputs["Generated"], sep.inputs[0]); L.new(sep.outputs["Z"], mr.inputs["Value"])
    L.new(mr.outputs["Result"], ramp.inputs["Fac"]); L.new(ramp.outputs["Color"], bg.inputs[0])

# =====================================================================
#  LAYOUT (meters). Car points +Y. Front axle y=+1.8, rear axle y=-1.8
#  (3.6 m wheelbase), overall length ~5.7 m, width 2.0 m.
# =====================================================================
FRONT_AXLE_Y, REAR_AXLE_Y = 1.8, -1.8
WHEEL_R = 0.36
FRONT_W, REAR_W = 0.305, 0.405            # rear tyres wider
FRONT_X, REAR_X = 0.85, 0.80              # wheel centre offsets

def build():
    reset_scene()
    EXT, INT, LGT, CAM, RIG = (coll("Exterior"), coll("Interior"), coll("Lights"),
                               coll("Cameras"), coll("Animation_Rigs"))

    # --- materials ---
    M_BODY   = car_paint("Body_Gloss_Navy", BODY_COLOR, flake=0.35)
    M_ACCENT = car_paint("Accent_Gloss_Red", ACCENT_COLOR, flake=0.15, base_rough=0.25)
    M_WHITE  = car_paint("Gloss_White", DECAL_WHITE, flake=0.0, base_rough=0.2)
    M_CARBON = carbon_mat()
    M_TIRE   = rubber_mat()
    M_HALO   = make_mat("Halo_Gloss_Black", HALO_COLOR, rough=0.15, Coat=1.0)
    M_RIM    = make_mat("Rim_Gloss_Black", "#141518", rough=0.15, metal=0.6, Coat=1.0)
    M_METAL  = make_mat("Engine_Alloy", "#8a8f96", rough=0.4, metal=0.9)
    M_TITAN  = make_mat("Exhaust_Titanium", "#9b7f5c", rough=0.3, metal=1.0)
    M_INLET  = make_mat("Inlet_Black", "#030303", rough=0.95)
    M_DISC   = make_mat("Brake_Disc_CarbonCeramic", "#2b2b2d", rough=0.6, metal=0.3)
    M_CALIPER = car_paint("Brake_Caliper", "#141518", flake=0.2, base_rough=0.3)
    M_SEAT   = make_mat("Seat_Black", "#18191c", rough=0.85)
    M_SCREEN = make_mat("Wheel_Screen", "#0a2a2a", rough=0.3,
                        Emission=hex_to_linear("#7fd4ff"), **{"Emission Strength": 1.5})
    M_RAIN   = make_mat("Rain_Light", "#330000", rough=0.3,
                        Emission=hex_to_linear("#ff2020"), **{"Emission Strength": 6.0})

    # --- assembly empties (all at origin; animated by offset) ---
    # Group empties (names match the portfolio masterplan). Each one moves
    # as a unit; wheel empties sit on their axle centre so they can spin.
    root     = empty("CAR_ROOT", col=RIG)
    a_chas   = empty("Chassis", col=RIG)
    a_nose   = empty("FrontWing_Group", col=RIG)
    a_rwing  = empty("RearWing_Group", col=RIG)
    a_cover  = empty("EngineCover", col=RIG)
    sidepods = {t: empty(f"Sidepod_{t}", col=RIG) for t in ("L", "R")}
    wheels = {
        "FL": empty("FrontWheel_L", (-FRONT_X, FRONT_AXLE_Y, WHEEL_R), RIG),
        "FR": empty("FrontWheel_R", ( FRONT_X, FRONT_AXLE_Y, WHEEL_R), RIG),
        "RL": empty("RearWheel_L",  (-REAR_X,  REAR_AXLE_Y,  WHEEL_R), RIG),
        "RR": empty("RearWheel_R",  ( REAR_X,  REAR_AXLE_Y,  WHEEL_R), RIG),
    }
    for e in (a_chas, a_nose, a_rwing, a_cover, *sidepods.values(), *wheels.values()):
        parent(e, root)

    def P(objs, asm):
        for o in objs: parent(o, asm)

    # =================================================================
    #  CHASSIS (stays in the centre)
    # =================================================================
    chassis = []
    tub = profile_loft("Chassis_Tub", [
        (1.90, tub_half(0.16, 0.54, 0.24)),
        (1.40, tub_half(0.22, 0.62, 0.15)),
        (0.90, tub_half(0.29, 0.66, 0.10)),
        (0.50, tub_half(0.34, 0.68, 0.09)),
        (0.00, tub_half(0.35, 0.68, 0.09)),
        (-0.50, tub_half(0.31, 0.64, 0.09)),
        (-0.85, tub_half(0.24, 0.56, 0.10))], M_BODY, EXT)
    # padded cockpit rim
    pcu = bpy.data.curves.new("Cockpit_Rim", 'CURVE'); pcu.dimensions = '3D'
    pcu.bevel_depth = 0.022; pcu.bevel_resolution = 3
    psp = pcu.splines.new('BEZIER')
    rim_pts = [(0.0, 0.64), (0.22, 0.58), (0.245, 0.20), (0.23, -0.10),
               (-0.23, -0.10), (-0.245, 0.20), (-0.22, 0.58)]
    psp.bezier_points.add(len(rim_pts) - 1)
    for bp, (x, y) in zip(psp.bezier_points, rim_pts):
        bp.co = (x, y, 0.675); bp.handle_left_type = bp.handle_right_type = 'AUTO'
    psp.use_cyclic_u = True
    pcu.materials.append(make_mat("Cockpit_Padding", "#0b0b0d", rough=0.7))
    rim = bpy.data.objects.new("Cockpit_Rim", pcu); EXT.objects.link(rim)
    chassis.append(rim)
    cockpit_cutter = box("Cockpit_Cutter", (0.47, 0.74, 0.60), (0, 0.25, 0.63), col=RIG)
    cut(tub, cockpit_cutter)
    chassis += [tub, cockpit_cutter]
    chassis.append(decal_xy("Tub_CenterStripe", [(-0.018, 1.88), (-0.018, 0.72), (0.018, 0.72), (0.018, 1.88)],
                            0.75, tub, M_WHITE, EXT, res=14))

    # Sidepods: narrow letterbox inlet, high shoulder, deep undercut,
    # downward ramp toward the rear wheels.
    SP = [(0.46, .28, .60, .63, .57, .52, .46),
          (0.36, .28, .69, .65, .55, .44, .33),
          (0.05, .28, .75, .63, .51, .38, .25),
          (-0.45, .26, .71, .55, .45, .34, .20),
          (-0.95, .22, .57, .45, .37, .29, .16),
          (-1.40, .16, .34, .36, .30, .22, .14)]
    for side, tag in ((1, "R"), (-1, "L")):
        sp = profile_loft(f"Sidepod_{tag}_Body", [(y, sidepod_ring(xi, xo, zt, zm, xu, zb, side))
                                             for y, xi, xo, zt, zm, xu, zb in SP],
                          M_BODY, EXT, mirror=False, front_cap_mat=M_INLET)
        stalk = rod(f"Mirror_Stalk_{tag}", (side*0.50, 0.32, 0.62), (side*0.62, 0.42, 0.75), 0.012, M_HALO, EXT)
        mirror = box(f"Mirror_{tag}", (0.15, 0.05, 0.065), (side*0.65, 0.43, 0.77), mat=M_BODY, col=EXT, bevel=0.012)
        chassis += [stalk, mirror]
        sp_parts = [sp]
        # glossy white + red pinstripes along the sidepod shoulder
        sp_parts.append(decal(f"Sidepod_Stripe_W_{tag}", [(0.30, 0.565), (-0.85, 0.40), (-0.85, 0.42), (0.30, 0.59)],
                             side, 0.72, sp, M_WHITE, EXT, res=12))
        sp_parts.append(decal(f"Sidepod_Stripe_R_{tag}", [(0.30, 0.535), (-0.85, 0.375), (-0.85, 0.39), (0.30, 0.55)],
                             side, 0.72, sp, M_ACCENT, EXT, res=12))
        P(sp_parts, sidepods["R" if side > 0 else "L"])
        # floor fences / bargeboard fins under the sidepod front
        for i, x in enumerate((0.30, 0.38, 0.46)):
            chassis.append(prism_yz(f"Floor_Fence_{tag}_{i}",
                                    [(1.05 - i*0.05, 0.05), (0.35, 0.05), (0.40, 0.20), (0.95 - i*0.05, 0.13)],
                                    0.004, M_CARBON, EXT, x_center=side*x))

    # Floor, edge wings and diffuser (satin carbon)
    out_r = [(0.20, 1.80), (0.45, 1.15), (0.76, 0.60), (0.78, -1.40), (0.52, -1.95)]
    outline = out_r + [(-x, y) for x, y in reversed(out_r)]
    chassis.append(prism_xy("Floor", outline, 0.03, 0.05, M_CARBON, EXT))
    def curl(x0, side):
        pts = [(x0, 0.050), (x0 + 0.03, 0.058), (x0 + 0.052, 0.085), (x0 + 0.058, 0.125),
               (x0 + 0.050, 0.125), (x0 + 0.045, 0.088), (x0 + 0.026, 0.066), (x0, 0.058)]
        if side < 0: pts = list(reversed(pts))
        return [(side * x, z) for x, z in pts]
    for side, tag in ((1, "R"), (-1, "L")):
        chassis.append(profile_loft(f"Floor_EdgeCurl_{tag}",
                                    [(0.55, curl(0.755, side)), (0.0, curl(0.770, side)),
                                     (-0.8, curl(0.770, side)), (-1.38, curl(0.755, side))],
                                    M_CARBON, EXT, mirror=False, subsurf=1))
        for i, y in enumerate(linspace(0.30, -1.10, 6)):
            chassis.append(prism_yz(f"Floor_EdgeFin_{tag}_{i}", [(y + 0.10, 0.05), (y - 0.06, 0.05),
                                                                (y - 0.04, 0.10), (y + 0.06, 0.09)],
                                    0.003, M_CARBON, EXT, x_center=side * 0.70))

    chassis.append(box("Diffuser", (1.0, 0.56, 0.015), (0, -2.15, 0.175), (math.radians(-27), 0, 0), mat=M_CARBON, col=EXT))
    for i, x in enumerate((-0.45, -0.18, 0.18, 0.45)):
        chassis.append(prism_yz(f"Diffuser_Strake_{i}", [(-1.9, 0.05), (-2.40, 0.05), (-2.40, 0.31)],
                                0.006, M_CARBON, EXT, x_center=x))

    # Gearbox, crash structure, rain light
    chassis.append(box("Gearbox", (0.30, 0.58, 0.26), (0, -2.0, 0.26), mat=M_CARBON, col=EXT, bevel=0.02))
    chassis.append(box("Crash_Structure", (0.14, 0.22, 0.12), (0, -2.38, 0.30), mat=M_CARBON, col=EXT, bevel=0.015))
    chassis.append(box("Rain_Light", (0.08, 0.012, 0.04), (0, -2.495, 0.30), mat=M_RAIN, col=EXT))

    # Halo (black titanium hoop) - bezier tubes
    hcu = bpy.data.curves.new("Halo", 'CURVE'); hcu.dimensions = '3D'
    hcu.bevel_depth = 0.028; hcu.bevel_resolution = 4; hcu.use_fill_caps = True
    def spline(pts):
        sp = hcu.splines.new('BEZIER'); sp.bezier_points.add(len(pts) - 1)
        for bp, p in zip(sp.bezier_points, pts):
            bp.co = p; bp.handle_left_type = bp.handle_right_type = 'AUTO'
    spline([(0, 0.84, 0.65), (0, 0.74, 0.81), (0, 0.64, 0.90)])
    for s in (1, -1):
        spline([(0, 0.64, 0.90), (s*0.19, 0.50, 0.91), (s*0.27, 0.20, 0.88),
                (s*0.265, -0.05, 0.82), (s*0.25, -0.14, 0.70)])
    hcu.materials.append(M_HALO)
    halo = bpy.data.objects.new("Halo", hcu); EXT.objects.link(halo)
    chassis.append(halo)

    # Suspension: wishbones, pushrods, uprights, axle stubs
    # each corner's suspension + brakes travel with that wheel's assembly (the tyre itself spins on a child)
    corner = {k: [] for k in ("FL", "FR", "RL", "RR")}
    for side, tag in ((1, "R"), (-1, "L")):
        fx = side * 0.69
        FC, RC = corner["F" + tag], corner["R" + tag]
        for z_in, z_out in ((0.30, 0.27), (0.50, 0.47)):
            FC.append(rod(f"FWish_{tag}_{z_in}a", (side*0.15, 1.98, z_in), (fx, 1.8, z_out), 0.012, M_CARBON, EXT))
            FC.append(rod(f"FWish_{tag}_{z_in}b", (side*0.19, 1.62, z_in), (fx, 1.8, z_out), 0.012, M_CARBON, EXT))
        FC.append(rod(f"FPushrod_{tag}", (fx, 1.80, 0.27), (side*0.14, 1.72, 0.55), 0.010, M_CARBON, EXT))
        FC.append(box(f"FUpright_{tag}", (0.05, 0.12, 0.26), (fx, 1.8, 0.37), mat=M_RIM, col=EXT, bevel=0.01))
        for bx, by, nm in ((side * 0.79, FRONT_AXLE_Y, "F"), (side * 0.71, REAR_AXLE_Y, "R")):
            corner[nm + tag].append(cylinder(f"{nm}BrakeDisc_{tag}", 0.165, 0.032, 48, (bx, by, WHEEL_R), (0, math.radians(90), 0), M_DISC, EXT))
            corner[nm + tag].append(cylinder(f"{nm}BrakeHat_{tag}", 0.09, 0.04, 32, (bx + side * 0.02, by, WHEEL_R), (0, math.radians(90), 0), M_METAL, EXT))
            corner[nm + tag].append(box(f"{nm}Caliper_{tag}", (0.07, 0.15, 0.07), (bx, by - 0.09, WHEEL_R + 0.13),
                               (math.radians(-35), 0, 0), M_CALIPER, EXT, 0.012))
        FC.append(cylinder(f"FAxle_{tag}", 0.04, 0.12, 24, (side*0.75, FRONT_AXLE_Y, WHEEL_R), (0, math.radians(90), 0), M_METAL, EXT))
        rx = side * 0.57
        for z_in, z_out in ((0.20, 0.25), (0.42, 0.47)):
            RC.append(rod(f"RWish_{tag}_{z_in}a", (side*0.14, -1.62, z_in), (rx, -1.8, z_out), 0.012, M_CARBON, EXT))
            RC.append(rod(f"RWish_{tag}_{z_in}b", (side*0.14, -1.98, z_in), (rx, -1.8, z_out), 0.012, M_CARBON, EXT))
        RC.append(box(f"RUpright_{tag}", (0.05, 0.12, 0.26), (rx, -1.8, 0.36), mat=M_RIM, col=EXT, bevel=0.01))
        RC.append(cylinder(f"RAxle_{tag}", 0.04, 0.12, 24, (side*0.63, REAR_AXLE_Y, WHEEL_R), (0, math.radians(90), 0), M_METAL, EXT))

    # --- cockpit interior + power unit (revealed when cover lifts) ---
    if ADD_INTERIOR:
        chassis.append(box("Seat_Base", (0.34, 0.55, 0.05), (0, 0.15, 0.34), (math.radians(6), 0, 0), M_SEAT, INT, 0.015))
        chassis.append(box("Seat_Back", (0.34, 0.05, 0.34), (0, -0.10, 0.50), (math.radians(-22), 0, 0), M_SEAT, INT, 0.015))
        for s in (1, -1):
            chassis.append(box(f"Headrest_{s}", (0.06, 0.24, 0.12), (s*0.20, -0.02, 0.64), mat=M_SEAT, col=INT, bevel=0.02))
        sw_rot = (math.radians(-18), 0, 0)
        chassis.append(box("Steering_Wheel", (0.26, 0.03, 0.12), (0, 0.54, 0.61), sw_rot, M_CARBON, INT, 0.02))
        for s in (1, -1):
            chassis.append(cylinder(f"Wheel_Grip_{s}", 0.028, 0.11, 16, (s*0.15, 0.54, 0.61), sw_rot, M_SEAT, INT))
        chassis.append(box("Wheel_Screen", (0.09, 0.006, 0.05), (0, 0.522, 0.625), sw_rot, M_SCREEN, INT))
        chassis.append(rod("Steering_Column", (0, 0.56, 0.59), (0, 0.95, 0.50), 0.015, M_METAL, INT))
        chassis.append(box("PU_Block", (0.32, 0.62, 0.24), (0, -1.05, 0.26), mat=M_METAL, col=INT, bevel=0.02))
        for s in (1, -1):
            chassis.append(box(f"PU_Bank_{s}", (0.13, 0.58, 0.11), (s*0.11, -1.05, 0.42),
                               (0, math.radians(-s*30), 0), M_METAL, INT, 0.015))
        chassis.append(cylinder("PU_Plenum", 0.06, 0.55, 32, (0, -1.05, 0.50), (math.radians(90), 0, 0), M_CARBON, INT))
        chassis.append(sphere("PU_Turbo", 0.085, (0, -0.68, 0.38), M_TITAN, INT))
        chassis.append(rod("PU_Exhaust", (0, -1.40, 0.40), (0, -2.12, 0.48), 0.045, M_TITAN, INT))
    P(chassis, a_chas)

    # =================================================================
    #  NOSE + FRONT WING (moves forward as one assembly)
    # =================================================================
    nose = [profile_loft("Nose_Cone", [
        (1.88, tub_half(0.16, 0.54, 0.25)),
        (2.15, tub_half(0.155, 0.46, 0.21)),
        (2.45, tub_half(0.14, 0.37, 0.17)),
        (2.72, tub_half(0.12, 0.30, 0.14)),
        (2.92, tub_half(0.10, 0.25, 0.12)),
        (2.99, tub_half(0.07, 0.22, 0.125)),
        (3.02, tub_half(0.025, 0.19, 0.15))], M_BODY, EXT,
        paints=[(M_ACCENT, lambda c: c.y > 2.58), (M_WHITE, lambda c: 2.50 < c.y <= 2.58)])]

    nose.append(decal_xy("Nose_CenterStripe", [(-0.018, 2.50), (-0.018, 1.89), (0.018, 1.89), (0.018, 2.50)],
                         0.6, nose[0], M_WHITE, EXT, res=14))

    def fw_chain(ax):
        t = min(max((ax - 0.18) / 0.75, 0.0), 1.0)
        els = [(0.30, 4), (0.13 + 0.07*t, 10 + 8*t), (0.11 + 0.06*t, 18 + 10*t), (0.09 + 0.05*t, 26 + 12*t)]
        out, y, z = [], 2.99, 0.07 + 0.03*t
        for c, a in els:
            out.append((c, 0.07, -0.04, a, y, z))
            y, z = y - c + 0.04, z + c * math.tan(math.radians(a)) + 0.012
        return out
    nose.append(wing_span("FrontWing_Main", linspace(-0.95, 0.95, 21), lambda x: fw_chain(abs(x))[0], M_CARBON, EXT))
    for side, tag in ((1, "R"), (-1, "L")):
        xs = [side * v for v in linspace(0.17, 0.95, 10)]
        if side < 0: xs = list(reversed(xs))
        for e in (1, 2, 3):
            nose.append(wing_span(f"FrontWing_Flap{e}_{tag}", xs, lambda x, e=e: fw_chain(abs(x))[e], M_CARBON, EXT))
        nose.append(gurney(f"FrontWing_Gurney_{tag}", xs, lambda x: fw_chain(abs(x))[3], M_CARBON, EXT, h=0.012))
        nose.append(prism_yz(f"FW_Endplate_{tag}", [(3.00, 0.06), (2.38, 0.06), (2.30, 0.17), (2.33, 0.33),
                                                    (2.48, 0.385), (2.72, 0.34), (2.93, 0.24), (3.00, 0.14)],
                             0.008, M_CARBON, EXT, x_center=side*0.955))
        nose.append(box(f"FW_Endplate_Tip_{tag}", (0.02, 0.26, 0.02), (side*0.955, 2.56, 0.375), mat=M_ACCENT, col=EXT))
        nose.append(box(f"FW_Pylon_{tag}", (0.02, 0.22, 0.10), (side*0.07, 2.80, 0.14), mat=M_CARBON, col=EXT))
    P(nose, a_nose)

    # =================================================================
    #  ENGINE COVER (lifts straight up) + original livery emblem
    # =================================================================
    cover = []
    eng = profile_loft("Engine_Cover", [
        (-0.06, cover_half(0.12, 0.98, 0.17, 0.80, 0.64)),
        (-0.30, cover_half(0.15, 0.95, 0.30, 0.68, 0.52)),
        (-0.75, cover_half(0.14, 0.82, 0.33, 0.56, 0.40)),
        (-1.20, cover_half(0.12, 0.68, 0.27, 0.48, 0.34)),
        (-1.65, cover_half(0.08, 0.55, 0.17, 0.42, 0.30)),
        (-2.10, cover_half(0.04, 0.44, 0.09, 0.38, 0.32))], M_BODY, EXT, front_cap_mat=M_INLET,
        paints=[(M_WHITE, lambda c: c.z > 0.905 and c.y > -0.6)])
    cover.append(eng)
    cover.append(prism_yz("Shark_Fin", [(-0.50, 0.95), (-1.70, 0.62), (-1.70, 0.52), (-0.50, 0.80)],
                          0.004, M_BODY, EXT))
    for side in (1, -1):
        for i in range(6):
            yy = -1.02 - i * 0.065
            cover.append(decal_xy(f"Cover_Louvre_{side}_{i}",
                                  [(side*0.09, yy), (side*0.20, yy - 0.02), (side*0.20, yy - 0.032), (side*0.09, yy - 0.012)],
                                  0.70, eng, M_INLET, EXT, res=4))
    cover.append(box("T_Cam", (0.07, 0.10, 0.035), (0, -0.16, 0.995), mat=M_HALO, col=EXT, bevel=0.008))
    cover.append(rod("Antenna", (0.0, -0.40, 0.94), (0.0, -0.46, 1.10), 0.004, M_HALO, EXT))
    for side, tag in ((1, "R"), (-1, "L")):
        cover.append(decal(f"Cover_Sweep_R_{tag}", [(-0.30, 0.735), (-1.95, 0.415), (-1.95, 0.445), (-0.30, 0.775)],
                           side, 0.30, eng, M_ACCENT, EXT, res=14))
        cover.append(decal(f"Cover_Sweep_W_{tag}", [(-0.36, 0.705), (-1.95, 0.395), (-1.95, 0.405), (-0.36, 0.72)],
                           side, 0.30, eng, M_WHITE, EXT, res=14))
        for k, (yt, m) in enumerate(((-0.55, M_ACCENT), (-0.69, M_WHITE), (-0.83, M_ACCENT))):
            L, H, T, zc = 0.13, 0.065, 0.04, 0.66
            up = [(yt, zc), (yt - T, zc), (yt - T - L, zc + H), (yt - L, zc + H)]
            lo = [(yt, zc), (yt - L, zc - H), (yt - T - L, zc - H), (yt - T, zc)]
            cover.append(decal(f"Emblem_{tag}_{k}_Up", up, side, 0.25, eng, m, EXT))
            cover.append(decal(f"Emblem_{tag}_{k}_Lo", lo, side, 0.25, eng, m, EXT))
    P(cover, a_cover)

    # =================================================================
    #  REAR WING (moves straight back): spoon main plane + DRS flap
    # =================================================================
    def rw_chain(ax):
        t = (ax / 0.5) ** 2
        y, z = -2.22, 0.84 + 0.05 * t
        c0 = 0.36 - 0.06 * t
        main = (c0, 0.085, -0.05, 7, y, z)
        y2, z2 = y - c0 + 0.04, z + c0 * math.tan(math.radians(7)) + 0.015
        flap = (0.22 - 0.03 * t, 0.075, -0.04, 30, y2, z2)
        return main, flap
    xs = linspace(-0.495, 0.495, 13)
    rw = [wing_span("RearWing_Main", xs, lambda x: rw_chain(abs(x))[0], M_CARBON, EXT),
          wing_span("RearWing_Flap", xs, lambda x: rw_chain(abs(x))[1], M_CARBON, EXT)]
    w, _ = wing("Beam_Wing", 0.18, 0.08, -0.04, 10, 0.80, -2.20, 0.44, M_CARBON, EXT)
    rw.append(w)
    rw.append(gurney("RearWing_Gurney", xs, lambda x: rw_chain(abs(x))[1], M_CARBON, EXT, h=0.018))
    rw.append(box("DRS_Actuator", (0.04, 0.09, 0.075), (0, -2.50, 0.925), mat=M_CARBON, col=EXT, bevel=0.01))
    for side, tag in ((1, "R"), (-1, "L")):
        rw.append(prism_yz(f"RW_Endplate_{tag}", [(-2.18, 0.50), (-2.80, 0.48), (-2.85, 0.96), (-2.80, 1.04),
                                                  (-2.70, 1.07), (-2.36, 1.06), (-2.24, 0.98), (-2.19, 0.82)],
                           0.009, M_CARBON, EXT, x_center=side*0.507))
        rw.append(box(f"RW_Endplate_Tip_{tag}", (0.022, 0.44, 0.022), (side*0.507, -2.55, 1.065), mat=M_ACCENT, col=EXT))
        for i in range(5):
            rw.append(box(f"RW_Louvre_{tag}_{i}", (0.024, 0.16, 0.007), (side*0.507, -2.42, 0.62 + i*0.04),
                          (math.radians(-12), 0, 0), M_INLET, EXT))
        rw.append(rod(f"RW_SwanNeck_{tag}", (side*0.05, -2.32, 0.40), (side*0.05, -2.40, 0.86), 0.014, M_CARBON, EXT))
    P(rw, a_rwing)

    # =================================================================
    #  WHEELS (each moves outward along its own axle)
    # =================================================================
    def build_wheel(tag, x, y, width, asm):
        side = 1 if x > 0 else -1
        c = (x, y, WHEEL_R)
        parts = [tire(f"Tire_{tag}", c, width, M_TIRE, EXT)]
        parts.append(hollow_rim(f"Rim_{tag}", c, width, side, M_RIM, EXT))
        cov_x = x + side * (width / 2 - 0.035)
        parts.append(cylinder(f"WheelCover_{tag}", 0.226, 0.012, 48, (cov_x, y, WHEEL_R), (0, math.radians(90), 0), M_CARBON, EXT))
        parts.append(cylinder(f"WheelRing_{tag}", 0.205, 0.016, 64, (cov_x + side * 0.001, y, WHEEL_R), (0, math.radians(90), 0), M_ACCENT, EXT))
        parts.append(cylinder(f"WheelCoverInner_{tag}", 0.19, 0.020, 64, (cov_x + side * 0.002, y, WHEEL_R), (0, math.radians(90), 0), M_CARBON, EXT))
        parts.append(cylinder(f"WheelNut_{tag}", 0.04, 0.03, 6, (cov_x + side * 0.015, y, WHEEL_R), (0, math.radians(90), 0), M_ACCENT, EXT))
        # the tyre, rim and cover spin on <Wheel>_Spin (pivot on the axle); suspension + brakes sit on the assembly
        spin = empty(asm.name + "_Spin", (0, 0, 0), RIG); spin.parent = asm
        P(parts, spin)
        for o in parts:
            o.location = o.location - asm.location
        for o in corner[tag]:
            o.parent = asm; o.location = o.location - asm.location
    build_wheel("FL", -FRONT_X, FRONT_AXLE_Y, FRONT_W, wheels["FL"])
    build_wheel("FR",  FRONT_X, FRONT_AXLE_Y, FRONT_W, wheels["FR"])
    build_wheel("RL", -REAR_X,  REAR_AXLE_Y,  REAR_W,  wheels["RL"])
    build_wheel("RR",  REAR_X,  REAR_AXLE_Y,  REAR_W,  wheels["RR"])

    try: cockpit_cutter.hide_set(True)
    except Exception: pass

    # =================================================================
    #  ANIMATION: assembled -> exploded -> re-assembled
    # =================================================================
    scene = bpy.context.scene
    if ADD_ANIMATION:
        moves = [
            (a_nose,  (0,  EXPLODE_NOSE, 0), 0, 15),
            (a_rwing, (0, -EXPLODE_REAR_WING, 0), 5, 10),
            (a_cover, (0, 0, EXPLODE_COVER), 10, 5),
            (wheels["FL"], (-EXPLODE_WHEELS, 0, 0), 15, 0),
            (wheels["FR"], ( EXPLODE_WHEELS, 0, 0), 15, 0),
            (wheels["RL"], (-EXPLODE_WHEELS, 0, 0), 15, 0),
            (wheels["RR"], ( EXPLODE_WHEELS, 0, 0), 15, 0),
            (sidepods["L"], (-EXPLODE_SIDEPODS, 0, 0), 12, 3),
            (sidepods["R"], ( EXPLODE_SIDEPODS, 0, 0), 12, 3),
        ]
        back_len = int(MOVE_FRAMES * 0.75)
        for emp, off, s_out, s_back in moves:
            a = T_EXPLODE_START + s_out
            b = T_REASSEMBLE_START + s_back
            home = Vector(emp.location); out = home + Vector(off)
            key(emp, "location", a, home)
            key(emp, "location", a + MOVE_FRAMES, out)
            key(emp, "location", b, out)
            key(emp, "location", b + back_len, home)
            ease(emp)
        scene.timeline_markers.new("Assembled", frame=STILL_ASSEMBLED)
        scene.timeline_markers.new("Exploded", frame=STILL_EXPLODED)

    # =================================================================
    #  CAMERAS (low 3/4 front, like a studio launch shot)
    # =================================================================
    target = empty("Car_Focus", (0, 0.25, 0.38), CAM)
    pivot = empty("Orbit_Pivot", (0, 0, 0), CAM)
    main = camera("Main_Cam", (-5.6, 5.9, 1.35), target, lens=40, col=CAM)
    main.parent = pivot
    camera("Exploded_Cam", (-6.8, 6.2, 3.4), target, lens=38, col=CAM)
    camera("Front_Cam", (0.0, 8.5, 0.9), target, lens=50, col=CAM)
    camera("Side_Cam", (-9.5, 0.1, 1.0), target, lens=50, col=CAM)
    camera("Detail_Cam", (-2.6, 3.4, 1.0), (-0.95, 1.85, 0.36), lens=55, col=CAM)   # close-up: front wheel + brake
    camera("Interior_Cam", (0.0, -0.75, 1.55), (0, 0.45, 0.45), lens=30, col=CAM)
    if TURNTABLE:
        key(root, "rotation_euler", 1, (0, 0, 0))
        key(root, "rotation_euler", FRAMES + 1, (0, 0, 2 * math.pi))
        ease(root, 'LINEAR')
    if DEPTH_OF_FIELD:
        for cname, fstop in (("Main_Cam", 4.0), ("Front_Cam", 4.0), ("Side_Cam", 5.6), ("Exploded_Cam", 8.0)):
            cd = bpy.data.objects[cname].data
            cd.dof.use_dof = True; cd.dof.focus_object = target; cd.dof.aperture_fstop = fstop
    if ORBIT_CAMERA:
        half = math.radians(ORBIT_DEGREES) / 2
        key(pivot, "rotation_euler", 1, (0, 0, -half))
        key(pivot, "rotation_euler", FRAMES, (0, 0, half))
        ease(pivot, 'BEZIER', 'EASE_IN_OUT')
    scene.camera = main

    # =================================================================
    #  LIGHTS + WORLD + RENDER (studio softboxes, no ground, no stand)
    # =================================================================
    c = (0, 0, 0.4)
    # three long overhead strip lights draw clean reflections along the glossy body
    for i, y in enumerate((2.2, 0.0, -2.2)):
        area_light(f"Strip_{i}", (0.0, y, 4.2), (0.0, y, 0.0), 420, 4.5, "#ffffff", LGT, size_y=0.35)
    area_light("Key",     (-4.8, 4.2, 3.6),  c, 750, 4.0, "#fff3e6", LGT)
    area_light("Fill",    (5.0, 4.0, 1.6),   c, 180,  5.0, "#dfe8ff", LGT)
    area_light("Rim_L",   (-3.5, -6.0, 2.6), c, 1000, 2.5, "#ffffff", LGT)
    area_light("Rim_R",   (3.5, -6.0, 2.6),  c, 700, 2.5, "#ffffff", LGT)
    area_light("Kicker",  (-6.5, -0.5, 0.6), c, 400,  2.0, "#cfe0ff", LGT)
    floor = studio(LGT)
    # Light linking: only the centre strip lights the floor (for the contact shadow);
    # so the floor stays deep black with crisp reflections instead of a grey wash.
    if floor is not None:
        excl = bpy.data.collections.new("Floor_Exclude")
        excl.objects.link(floor)
        for ln in ("Strip_0", "Strip_2", "Key", "Fill", "Rim_L", "Rim_R", "Kicker"):
            try:
                lo = bpy.data.objects[ln]
                lo.light_linking.receiver_collection = excl
                for co in excl.collection_objects:
                    co.light_linking.link_state = 'EXCLUDE'
            except Exception:
                pass
    world_gradient("#050608", "#23262c", 0.6)
    if ADD_HAZE:
        w = bpy.context.scene.world; N = w.node_tree.nodes
        vs = N.new("ShaderNodeVolumeScatter"); vs.inputs["Density"].default_value = 0.012
        out = [n for n in N if n.type == 'OUTPUT_WORLD'][0]
        w.node_tree.links.new(vs.outputs[0], out.inputs["Volume"])
    render_setup()
    scene.frame_set(STILL_ASSEMBLED)

    if SAVE_BLEND_PATH:
        bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(SAVE_BLEND_PATH))
    if EXPORT_GLB:
        export_glb(root)

# ---------- web export ----------
def _web_material(m):
    """glTF can't carry procedural nodes: keep the constant colour/roughness/
    metallic/clear-coat/emission values and drop the node textures."""
    w = m.copy(); w.name = m.name + "_web"
    b = w.node_tree.nodes.get("Principled BSDF") if w.node_tree else None
    if b:
        for inp in ("Base Color", "Roughness", "Metallic", "Normal"):
            if inp in b.inputs:
                for l in list(b.inputs[inp].links):
                    w.node_tree.links.remove(l)
    return w

def export_glb(root):
    scene = bpy.context.scene
    scene.frame_set(STILL_ASSEMBLED)                  # fitted (assembled) pose
    if EXPORT_GLB_PATH.startswith("//") and not bpy.data.filepath:
        path = os.path.join(os.path.expanduser("~"), EXPORT_GLB_PATH[2:])
    else:
        path = bpy.path.abspath(EXPORT_GLB_PATH)
    objs = [root] + [o for o in root.children_recursive if not o.name.startswith("Cockpit_Cutter")]
    # swap to web-safe materials for the export only
    cache, swaps = {}, []
    for o in objs:
        for slot in getattr(o, "material_slots", []):
            m = slot.material
            if not m: continue
            if m.name not in cache: cache[m.name] = _web_material(m)
            swaps.append((slot, m)); slot.material = cache[m.name]
    curve_mats = []
    for o in objs:
        if o.type == 'CURVE':
            for i, m in enumerate(o.data.materials):
                if m and m.name in cache:
                    curve_mats.append((o.data, i, m)); o.data.materials[i] = cache[m.name]
    # temporary wrapper turns the car so the nose points -Y
    wrap = bpy.data.objects.new("CAR_EXPORT", None); scene.collection.objects.link(wrap)
    if GLB_NOSE_MINUS_Y: wrap.rotation_euler[2] = math.pi
    root.parent = wrap
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in [wrap] + objs:
        try: o.select_set(True)
        except Exception: pass
    kw = dict(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
              export_animations=False, export_yup=True, export_cameras=False, export_lights=False)
    if EXPORT_DRACO:
        kw["export_draco_mesh_compression_enable"] = True
    try:
        bpy.ops.export_scene.gltf(**kw)
        print("GLB written to", path)
    finally:
        root.parent = None
        bpy.data.objects.remove(wrap, do_unlink=True)
        for slot, m in swaps: slot.material = m
        for data, i, m in curve_mats: data.materials[i] = m
        for w in cache.values(): bpy.data.materials.remove(w)

build()
print("F1 auto build finished.")
