# =====================================================================
#  NIGHT CIRCUIT SURROUNDINGS for the portfolio race (Blender 4.2+ / 5.x)
#  Original set inspired by a modern desert night circuit: white tensile
#  canopies over the grandstands, a glass-fronted pit building lit floor by
#  floor, floodlight masts, catch fencing, a start arch, palms and a far
#  skyline. Sponsor boards carry the owner's own names: CJ, SEYJEY,
#  IBAYA RACING and the project names. No real brands.
#
#  Matches the race layout in race.json (straight along +Z in the web
#  scene, right-hand Turn 1, exit along -X; pit lane + garage at GO).
#  Run in Blender's Scripting tab, or headless:
#     python3 tools/blender_track.py      (with the bpy module)
#  Writes  track_env.blend  and  env.glb  next to this file's parent.
# =====================================================================
import bpy, bmesh, math, json, os, random
from mathutils import Vector
random.seed(7)

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else os.getcwd()
SITE = os.path.join(HERE, "..")
RACE = json.load(open(os.path.join(SITE, "race.json")))
L, R, H = RACE["track"]["straight"], RACE["track"]["radius"], RACE["track"]["half"]
GO = (70.0, -90.0)                     # garage box (web coordinates x, z)
SAVE_BLEND = os.path.join(SITE, "track_env.blend")
EXPORT_GLB = os.path.join(SITE, "env.glb")
NAMES = ["CJ", "SEYJEY", "IBAYA RACING", "TINIG TURO", "PAWSCONNECT", "FAIRPLAY", "VOCALMIRROR"]

# ---------- scene reset ----------
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.collections):
    for it in list(blk): blk.remove(it)
COL = bpy.data.collections.new("Surroundings"); bpy.context.scene.collection.children.link(COL)
bpy.context.scene.unit_settings.system = 'METRIC'

def B(x, y, z):            # web (three.js, Y up) -> Blender (Z up); glTF export maps it back
    return Vector((x, -z, y))

# ---------- materials (glTF-friendly: base colour, roughness, metallic, emission) ----------
def hexc(h):
    h = h.lstrip('#'); f = lambda v: (int(v, 16) / 255) ** 2.2
    return (f(h[0:2]), f(h[2:4]), f(h[4:6]), 1)
def mat(name, color, rough=0.6, metal=0.0, emit=None, strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexc(color); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if emit:
        for k in ("Emission Color", "Emission"):
            if k in b.inputs: b.inputs[k].default_value = hexc(emit); break
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try: m.blend_method = 'BLEND'
        except Exception: pass
    return m
M = {
    "concrete":  mat("Concrete", "#5b5d63", 0.9),
    "structure": mat("Structure", "#d9dbe0", 0.5, 0.2),
    "dark":      mat("DarkSteel", "#1a1c22", 0.45, 0.6),
    "seat":      mat("Crowd", "#2a3550", 0.8),                                   # web swaps in a crowd texture
    "sail":      mat("Sail", "#f4f2ec", 0.6, 0.0, "#fff3e0", 0.35),             # canopy lit from below
    "glass":     mat("GlassLit", "#2a2418", 0.15, 0.3, "#ffd9a8", 2.2),         # pit building floors, lights on
    "glassCool": mat("GlassCool", "#1b2433", 0.15, 0.3, "#9fc6ff", 1.4),
    "lamp":      mat("LampStrip", "#ffffff", 0.3, 0.0, "#ffffff", 8.0),
    "flood":     mat("FloodHead", "#ffffff", 0.3, 0.0, "#eef4ff", 18.0),
    "banner":    mat("Banner", "#10131c", 0.6),                                  # web swaps in the name banners
    "board":     mat("BoardLED", "#0c0f18", 0.4, 0.0, "#ffffff", 0.0),          # web swaps in the arch board
    "fence":     mat("Fence", "#9aa3ad", 0.5, 0.6, alpha=0.28),
    "palmTrunk": mat("PalmTrunk", "#3a2d22", 0.9),
    "palmLeaf":  mat("PalmLeaf", "#1d3a26", 0.8),
    "city":      mat("CityGlow", "#0e1320", 0.8, 0.0, "#f6c98a", 1.2),
    "cityCool":  mat("CityGlowCool", "#0e1320", 0.8, 0.0, "#8fb7ff", 0.9),
    "teal":      mat("TealRunoff", "#14a39b", 0.6),
    "red":       mat("SignalRed", "#d3122f", 0.5),
}

def obj_from(name, bm, m):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); COL.objects.link(o)
    if m: me.materials.append(m)
    return o
def box(name, center, size, m, yaw=0.0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    o = obj_from(name, bm, m); o.location = center; o.rotation_euler = (0, 0, yaw); return o
def quad(name, corners, m, uv_repeat=(1, 1), flip=False):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(c) for c in corners], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap"); ru, rv = uv_repeat
    pat = [(ru, 0), (0, 0), (0, rv), (ru, rv)] if flip else [(0, 0), (ru, 0), (ru, rv), (0, rv)]   # flip = text reads correctly from the other side
    for li, (u, v) in zip(me.loops, pat): uv.data[li.index].uv = (u, v)
    o = bpy.data.objects.new(name, me); COL.objects.link(o); me.materials.append(m); return o
def text_mesh(name, body, size, center, yaw, m, extrude=0.05):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = body; cu.size = size; cu.extrude = extrude; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
    o = bpy.data.objects.new(name, cu); COL.objects.link(o); cu.materials.append(m)
    o.location = center; o.rotation_euler = (math.radians(90), 0, yaw); return o

# ---------- track helpers (same centreline as race.json) ----------
def centre(s):
    arc = R * math.pi / 2
    if s <= L: return 0.0, s, 1.0, 0.0
    if s <= L + arc: th = (s - L) / R; return -R + R * math.cos(th), L + R * math.sin(th), math.cos(th), math.sin(th)
    return -R - (s - L - arc), L + R, 0.0, 1.0
def at(s, d):
    x, z, nx, nz = centre(s); return x + nx * d, z + nz * d
def heading(s):           # yaw (Blender, about Z) so a local +X axis runs along the track
    x, z, nx, nz = centre(s); tx, tz = -nz, nx
    return math.atan2(-tz, tx)

# ---------- tensile canopy (a sail with sagging edges) ----------
def sail(name, cx, cz, base_y, w, d, h, yaw=0.0, n=8):
    bm = bmesh.new(); verts = {}
    for i in range(n + 1):
        for j in range(n + 1):
            u, v = i / n * 2 - 1, j / n * 2 - 1
            r = max(abs(u), abs(v)); edge_sag = 0.25 * h * (1 - abs(u if abs(u) < abs(v) else v))   # edges dip between the masts
            z = h * (1 - r) ** 1.7 - (edge_sag if r > 0.98 else 0) * 0.0
            verts[i, j] = bm.verts.new((u * w / 2, v * d / 2, z))
    for i in range(n):
        for j in range(n):
            bm.faces.new((verts[i, j], verts[i + 1, j], verts[i + 1, j + 1], verts[i, j + 1]))
    o = obj_from(name, bm, M["sail"]); o.location = B(cx, base_y, cz); o.rotation_euler = (0, 0, yaw)
    for p in o.data.polygons: p.use_smooth = True
    sol = o.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.12
    box(name + "_mast", B(cx, base_y + h + 2.0, cz), (0.25, 0.25, 4.0), M["structure"])
    return o

# ---------- grandstand: stepped tiers + crowd + columns + sails ----------
def grandstand(name, s0, s1, d0, steps=9, depth=3.4, rise=1.35, side=1, sails=True, base=1.2):
    """Built along the track between s0..s1, starting d0 from the centreline (side +1 = left, -1 = right)."""
    s = s0; k = 0
    while s < s1:
        seg = min(9.0, s1 - s); sm = s + seg / 2; yaw = heading(sm)
        for i in range(steps):
            d = d0 + side * (i * depth + depth / 2); x, z = at(sm, d)
            y = base + i * rise
            box(f"{name}_tier{k}_{i}", B(x, y / 2, z), (seg, depth, y), M["seat"] if i else M["concrete"], yaw)
        dback = d0 + side * (steps * depth + 0.6); x, z = at(sm, dback)
        box(f"{name}_back{k}", B(x, (base + steps * rise + 3) / 2, z), (seg, 1.0, base + steps * rise + 3), M["structure"], yaw)
        x, z = at(sm, d0 + side * steps * depth * 0.5)
        if sails:
            topy = base + steps * rise + 2.2
            sail(f"{name}_sail{k}", x, z, topy, seg * 1.02, steps * depth * 1.05, 4.2, yaw)
            for dd in (d0 + side * 0.6, dback):
                cx, cz = at(s, dd); box(f"{name}_col{k}_{dd:.0f}", B(cx, topy / 2 + 1, cz), (0.35, 0.35, topy + 2), M["structure"])
            lx, lz = at(sm, d0 + side * 1.2); box(f"{name}_lamp{k}", B(lx, topy - 0.2, lz), (seg * 0.9, 0.25, 0.12), M["lamp"], yaw)
        # fascia banner (web: names)
        fx, fz = at(sm, d0 - side * 0.05); bx, bz = at(s, d0 - side * 0.05); ex, ez = at(s + seg, d0 - side * 0.05)
        quad(f"{name}_fascia{k}", [B(bx, 0.35, bz), B(ex, 0.35, ez), B(ex, base + 0.25, ez), B(bx, base + 0.25, bz)], M["banner"], (seg / 6, 1), flip=side < 0)
        s += seg; k += 1

# ---------- pit building (left of the straight, behind the pit wall) ----------
def pit_building():
    z0, z1, x0 = -62.0, 76.0, H + 10.0
    length = z1 - z0; zc = (z0 + z1) / 2
    box("Pit_garages", B(x0 + 6, 2.6, zc), (12, length, 5.2), M["dark"])
    for lvl, (y, mm) in enumerate([(7.6, M["glass"]), (12.0, M["glassCool"]), (16.2, M["glass"])]):
        box(f"Pit_floor{lvl}", B(x0 + 7.5 + lvl * 1.2, y, zc), (13 + lvl * 2.4, length, 0.5), M["structure"])
        box(f"Pit_glass{lvl}", B(x0 + 1.6 + lvl * 1.2, y + 2.0, zc), (0.2, length, 3.4), mm)
        for z in [z0 + 6 * i for i in range(int(length // 6) + 1)]:
            box(f"Pit_mull{lvl}_{z:.0f}", B(x0 + 1.5 + lvl * 1.2, y + 2.0, z), (0.3, 0.2, 3.4), M["structure"])
    # roof blades with light strips (the stepped overhang)
    for i in range(6):
        box(f"Pit_blade{i}", B(x0 + 3 + i * 2.2, 20.2 + i * 0.6, zc), (2.4, length, 0.3), M["structure"])
        box(f"Pit_bladeLamp{i}", B(x0 + 2.0 + i * 2.2, 20.0 + i * 0.6, zc), (0.12, length, 0.1), M["lamp"])
    # pit-wall banner + big lettering on the facade
    quad("Pit_banner", [B(x0 - 0.05, 4.2, z0), B(x0 - 0.05, 4.2, z1), B(x0 - 0.05, 5.3, z1), B(x0 - 0.05, 5.3, z0)], M["banner"], (length / 8, 1))
    text_mesh("Pit_sign", "IBAYA RACING  ·  CJ", 3.0, B(x0 - 0.2, 23.6, 6), math.radians(-90), M["lamp"])

# ---------- floodlight masts, fencing, palms, arch, skyline ----------
def flood_mast(name, x, z, h=28):
    box(name, B(x, h / 2, z), (0.6, 0.6, h), M["dark"])
    box(name + "_frame", B(x, h + 1.0, z), (4.0, 0.5, 2.0), M["dark"])
    for i in range(4):
        for j in range(2): box(f"{name}_h{i}{j}", B(x - 1.5 + i, h + 0.5 + j * 1.0, z), (0.75, 0.2, 0.75), M["flood"])
def fence(name, s0, s1, d, h=4.0):
    s = s0
    while s < s1:
        seg = min(12.0, s1 - s); a = at(s, d); b2 = at(s + seg, d)
        quad(f"{name}_{s:.0f}", [B(a[0], 1.1, a[1]), B(b2[0], 1.1, b2[1]), B(b2[0], 1.1 + h, b2[1]), B(a[0], 1.1 + h, a[1])], M["fence"])
        box(f"{name}_post{s:.0f}", B(a[0], (1.1 + h) / 2, a[1]), (0.15, 0.15, 1.1 + h), M["dark"])
        s += seg
def palm(name, x, z, h=7.0):
    box(name, B(x, h / 2, z), (0.35, 0.35, h), M["palmTrunk"])
    for k in range(7):
        a = k / 7 * math.tau; dx, dz = math.cos(a) * 1.8, math.sin(a) * 1.8
        quad(f"{name}_f{k}", [B(x, h, z), B(x + dx * 0.4 - dz * 0.25, h + 0.2, z + dz * 0.4 + dx * 0.25), B(x + dx, h - 0.9, z + dz), B(x + dx * 0.4 + dz * 0.25, h + 0.2, z + dz * 0.4 - dx * 0.25)], M["palmLeaf"])
def start_arch(s=34):
    x, z = at(s, 0); w = 2 * H + 5.8          # legs stand just clear of the pit wall and the catch fence
    box("Arch_legL", B(x + w / 2, 6, z), (1.0, 1.4, 12), M["structure"]); box("Arch_legR", B(x - w / 2, 6, z), (1.0, 1.4, 12), M["structure"])
    box("Arch_beam", B(x, 12.6, z), (w + 1.6, 1.8, 2.6), M["structure"])
    quad("Arch_board", [B(x + w / 2 - 1, 11.5, z - 0.95), B(x - w / 2 + 1, 11.5, z - 0.95), B(x - w / 2 + 1, 13.7, z - 0.95), B(x + w / 2 - 1, 13.7, z - 0.95)], M["board"])
def skyline():
    cx, cz = -40.0, 40.0
    for i in range(70):
        a = i / 70 * math.tau + random.uniform(-0.03, 0.03); r = random.uniform(330, 420)
        w, d, h = random.uniform(14, 34), random.uniform(14, 34), random.uniform(25, 140)
        x, z = cx + math.cos(a) * r, cz + math.sin(a) * r
        box(f"City{i}", B(x, h / 2, z), (w, d, h), M["city"] if i % 3 else M["cityCool"], a)

# ---------- build ----------
grandstand("GS_main", -50, 64, -(H + 8), side=-1)                  # right of the straight, facing the pit building
grandstand("GS_t1", L + 2, L + R * math.pi / 2 + 30, H + 14, side=1, steps=8)   # outside of Turn 1
pit_building()
start_arch(34)
for s in range(-40, 230, 36):
    for d in (-(H + 5.5), H + 6.5):
        if s < L and d > 0: continue                                # the pit building stands there
        if d < 0 and L - 12 < s < L + R * math.pi / 2 + 30: continue  # keep the inside of Turn 1 clear for the apex camera
        x, z = at(s, d); flood_mast(f"Flood_{s}_{d:.0f}", x, z)
fence("FenceR", -50, L - 12, -(H + 4.2)); fence("FenceT1", L - 4, L + 75, H + 5)
for i in range(14): x, z = at(L + R * math.pi / 2 + 8 + i * 9, -(H + 12)); palm(f"Palm_t{i}", x, z, 6 + (i % 3))
for i in range(10): palm(f"Palm_p{i}", GO[0] - 60 + i * 12, GO[1] - 22, 6.5 + (i % 2))
skyline()
# hospitality block + rooftop sails beside the garage row
box("Paddock_block", B(GO[0], 6, GO[1] + 24), (110, 26, 12), M["structure"])
box("Paddock_glass", B(GO[0], 7.5, GO[1] + 10.9), (108, 0.2, 5), M["glass"])
for i in range(8): sail(f"Paddock_sail{i}", GO[0] - 49 + i * 14, GO[1] + 24, 12.2, 13, 24, 4.0)

# ---------- save + export ----------
for o in COL.objects:
    if o.type == 'MESH':
        for p in o.data.polygons: p.use_smooth = False
try: bpy.ops.wm.save_as_mainfile(filepath=SAVE_BLEND)
except Exception as e: print("save failed:", e)
for o in bpy.context.view_layer.objects: o.select_set(False)
for o in COL.objects: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=EXPORT_GLB, export_format='GLB', use_selection=True, export_apply=True, export_yup=True,
                          export_cameras=False, export_lights=False, export_animations=False)
print("wrote", EXPORT_GLB, "objects:", len(COL.objects))
