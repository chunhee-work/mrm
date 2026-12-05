# Autopilotclaim factory line, kit v4: the Mac mini is modelled on the real machine (owner's photo, 2026-12-06).
#   exec(open('/Users/chunhee/apc-3d-scene/build_kit_v4.py').read())
# Builds on build_kit_v3.py (same folder, which builds on build_kit_v2.py). Only the Mac mini changes: a square body with wide round
# corners, 0.4 as tall as it is wide, a crisp top edge, a round foot under it, two upright USB-C ports and a headphone jack in front.
import os
HERE = "/Users/chunhee/apc-3d-scene"
_v3 = open(os.path.join(HERE, "build_kit_v3.py")).read()
_a = _v3.index('    cyl("MacFoot"'); _b = _v3.index('    # a ring of light that turns under the glass plate')
_mac = '''    mac_mini(m)
'''
_v3 = _v3[:_a] + _mac + _v3[_b:]
for a, b in (('OUT = os.path.join(HERE, "v3")', 'OUT = os.path.join(HERE, "v4")'), ('"factory-line-v3.blend"', '"factory-line-v4.blend"'),
             ('def build_worker():', '''def mac_mini(m):
    import bmesh
    W, H, R, Z0, SEG = 1.12, 0.45, 0.25, 0.04, 14  # width, height, corner radius in plan, underside, steps per corner
    h = W / 2 - R
    me = bpy.data.meshes.new("MacBody"); bm = bmesh.new()
    ring = []
    for cx, cy, a0 in ((h, h, 0), (-h, h, 90), (-h, -h, 180), (h, -h, 270)):
        for k in range(SEG + 1):
            a = rad(a0 + 90 * k / SEG); ring.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    lo = [bm.verts.new((x, y, Z0)) for x, y in ring]; hi = [bm.verts.new((x, y, Z0 + H)) for x, y in ring]
    n = len(ring)
    for i in range(n): bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
    bm.faces.new(hi); bm.faces.new(list(reversed(lo)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    body = bpy.data.objects.new("MacBody", me); bpy.context.scene.collection.objects.link(body)
    me.materials.append(M["macalu"]); body.parent = m
    md = body.modifiers.new("Bevel", "BEVEL"); md.width = 0.014; md.segments = 3; md.limit_method = "ANGLE"; md.angle_limit = rad(40)
    for p in me.polygons: p.use_smooth = True
    try:
        wn = body.modifiers.new("Normals", "WEIGHTED_NORMAL"); wn.keep_sharp = True
    except Exception: pass
    cyl("MacFoot", 0.4, Z0, (0, 0, Z0 / 2), "macdark", m, verts=48)
    F, zp = W / 2 + 0.001, Z0 + H * 0.46
    for i, x in enumerate((-0.3, -0.19)): box(f"MacUsb{i}", (0.03, 0.01, 0.075), (x, -F, zp), "macdark", m, 0.012)
    cyl("MacJack", 0.02, 0.01, (0.19, -F, zp), "macdark", m, "y", 16)
    cyl("WorkerLed", 0.012, 0.012, (0.3, -F, zp), "led", m, "y", 14)
    for i in range(9): box(f"MacVent{i}", (0.045, 0.01, 0.012), (-0.28 + i * 0.07, F, Z0 + 0.07), "macdark", m, 0.003)
    for i, x in enumerate((-0.27, -0.17, -0.07, 0.03)): box(f"MacPort{i}", (0.03, 0.01, 0.075), (x, F, Z0 + H * 0.55), "macdark", m, 0.012)
    box("MacHdmi", (0.09, 0.01, 0.035), (0.17, F, Z0 + H * 0.55), "macdark", m, 0.008)
    cyl("MacPower", 0.035, 0.01, (0.31, F, Z0 + H * 0.55), "macdark", m, "y", 16)

def build_worker():'''),
             ('render("preview-worker", (17.5, -4.4, 0.9), (17.5 - 6, -4.4 - 9, 8), 5.2, 40, (1100, 900))',
              'render("preview-worker", (17.5, -4.4, 0.9), (17.5 - 6, -4.4 - 9, 8), 5.2, 40, (1100, 900))\n    render("preview-mac", (16.8, -4.4, 0.85), (16.8 - 1.6, -4.4 - 3.4, 2.5), 2.1, 40, (1200, 900))')):
    if a not in _v3: raise RuntimeError("v3 changed, patch not found: " + a[:50])
    _v3 = _v3.replace(a, b)
exec(_v3)
