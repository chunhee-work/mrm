# Autopilotclaim factory-line kit. Run inside Blender: builds the parts, exports one GLB per part, saves the .blend and a preview render.
import bpy, math, os
OUT = "/Users/chunhee/apc-3d-scene"
log = []
try:
    bpy.ops.object.mode_set(mode="OBJECT")
except Exception:
    pass
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)

def mat(name, rgb, rough=0.55, metal=0.0, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    return m

def hexc(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

M = {
    "body": mat("Body", hexc("#eef1f5"), 0.45),
    "frame": mat("Frame", hexc("#9aa4b2"), 0.4, 0.6),
    "dark": mat("Dark", hexc("#262b33"), 0.7),
    "belt": mat("Belt", hexc("#30353d"), 0.85),
    "accent": mat("Accent", hexc("#2f6bff"), 0.4),
    "screen": mat("Screen", hexc("#0f1722"), 0.25),
    "beacon": mat("Beacon", hexc("#21c07a"), 0.3, 0, hexc("#21c07a")),
    "card": mat("Cardboard", hexc("#d7a86e"), 0.8),
    "tape": mat("Tape", hexc("#b98548"), 0.6),
    "label": mat("Label", hexc("#ffffff"), 0.6),
    "wood": mat("Wood", hexc("#c79a62"), 0.85),
    "yellow": mat("Yellow", hexc("#ffb020"), 0.5),
}

def root(name):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    return e

def finish(o, name, m, parent, bevel=0.0, smooth=False):
    o.name = name
    o.data.name = name
    o.data.materials.append(M[m])
    if bevel:
        md = o.modifiers.new("Bevel", "BEVEL")
        md.width = bevel
        md.segments = 2
        md.limit_method = "ANGLE"
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    if parent:
        o.parent = parent
    return o

def box(name, size, loc, m, parent, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, m, parent, bevel)

def cyl(name, r, depth, loc, m, parent, rot=(0, 0, 0), verts=24, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
    return finish(bpy.context.active_object, name, m, parent, bevel, smooth=True)

def sphere(name, r, loc, m, parent):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=20, ring_count=12)
    return finish(bpy.context.active_object, name, m, parent, 0, smooth=True)

X90 = (math.pi / 2, 0, 0)   # cylinder axis along Y
Y90 = (0, math.pi / 2, 0)   # cylinder axis along X

# ---- 1. Belt segment: 2 m long (X), 1 m wide (Y), top at z = 0.8. Tiles end to end.
def build_belt():
    r = root("BeltSeg")
    box("BeltRailL", (2.0, 0.06, 0.16), (0, 0.53, 0.74), "frame", r, 0.015)
    box("BeltRailR", (2.0, 0.06, 0.16), (0, -0.53, 0.74), "frame", r, 0.015)
    box("BeltTop", (2.0, 1.0, 0.04), (0, 0, 0.78), "belt", r, 0)
    box("BeltUnder", (2.0, 0.96, 0.08), (0, 0, 0.68), "dark", r, 0)
    for x in (-0.8, 0.8):
        for y in (-0.5, 0.5):
            box(f"BeltLeg_{x}_{y}", (0.07, 0.07, 0.68), (x, y, 0.34), "frame", r, 0.01)
            box(f"BeltFoot_{x}_{y}", (0.16, 0.16, 0.03), (x, y, 0.015), "dark", r, 0.005)
        box(f"BeltBrace_{x}", (0.05, 1.0, 0.05), (x, 0, 0.25), "frame", r, 0.01)
    for i in range(8):
        cyl(f"Roller_{i}", 0.045, 1.0, (-0.875 + i * 0.25, 0, 0.715), "frame", r, X90, 12)
    box("BeltStripeL", (2.0, 0.062, 0.03), (0, 0.53, 0.80), "accent", r, 0.005)
    box("BeltStripeR", (2.0, 0.062, 0.03), (0, -0.53, 0.80), "accent", r, 0.005)
    return r

# ---- 2. Station: a portal over the belt. Screen (label), Beacon (status lamp), Head (moves down to "work").
def build_station():
    r = root("Station")
    for y, n in ((0.82, "L"), (-0.82, "R")):
        box(f"Pillar{n}", (0.5, 0.3, 2.3), (0, y, 1.15), "body", r, 0.04)
        box(f"PillarBase{n}", (0.62, 0.4, 0.12), (0, y, 0.06), "dark", r, 0.02)
        box(f"PillarBand{n}", (0.52, 0.32, 0.08), (0, y, 1.6), "accent", r, 0.01)
    box("Housing", (0.9, 2.05, 0.6), (0, 0, 2.55), "body", r, 0.06)
    box("HousingTrim", (0.94, 2.09, 0.07), (0, 0, 2.27), "accent", r, 0.01)
    box("Screen", (0.03, 1.5, 0.4), (-0.465, 0, 2.58), "screen", r, 0.005)
    box("ScreenBack", (0.03, 1.5, 0.4), (0.465, 0, 2.58), "screen", r, 0.005)
    cyl("BeaconBase", 0.12, 0.08, (0, 0, 2.89), "dark", r)
    cyl("Beacon", 0.1, 0.22, (0, 0, 3.04), "beacon", r, verts=20, bevel=0.03)
    cyl("BeaconCap", 0.11, 0.03, (0, 0, 3.165), "dark", r)
    head = root("Head")
    head.parent = r
    head.location = (0, 0, 2.2)
    cyl("HeadRod", 0.07, 0.7, (0, 0, -0.15), "frame", head)
    box("HeadPlate", (0.6, 0.7, 0.1), (0, 0, -0.55), "dark", head, 0.02)
    box("HeadGlow", (0.5, 0.6, 0.02), (0, 0, -0.61), "accent", head, 0)
    return r

# ---- 3. Robot arm beside the belt: ArmBase > ArmTurn > ArmLower > ArmUpper > ArmHand
def build_arm():
    r = root("Robot")
    cyl("ArmBase", 0.32, 0.18, (0, 0, 0.09), "dark", r, bevel=0.02)
    turn = root("ArmTurn"); turn.parent = r; turn.location = (0, 0, 0.18)
    cyl("ArmTurret", 0.24, 0.3, (0, 0, 0.15), "yellow", turn, bevel=0.03)
    lower = root("ArmLower"); lower.parent = turn; lower.location = (0, 0, 0.32)
    cyl("ArmJoint1", 0.15, 0.36, (0, 0, 0), "frame", lower, X90)
    box("ArmLowerBar", (0.18, 0.2, 0.95), (0, 0, 0.47), "yellow", lower, 0.04)
    upper = root("ArmUpper"); upper.parent = lower; upper.location = (0, 0, 0.95)
    cyl("ArmJoint2", 0.13, 0.32, (0, 0, 0), "frame", upper, X90)
    box("ArmUpperBar", (0.85, 0.16, 0.15), (0.42, 0, 0), "yellow", upper, 0.035)
    hand = root("ArmHand"); hand.parent = upper; hand.location = (0.85, 0, 0)
    cyl("ArmWrist", 0.09, 0.2, (0, 0, 0), "frame", hand, X90)
    cyl("ArmTool", 0.05, 0.3, (0, 0, -0.15), "dark", hand)
    box("ArmGripL", (0.04, 0.05, 0.16), (0, 0.09, -0.36), "dark", hand, 0.008)
    box("ArmGripR", (0.04, 0.05, 0.16), (0, -0.09, -0.36), "dark", hand, 0.008)
    box("ArmGripBar", (0.06, 0.26, 0.04), (0, 0, -0.29), "dark", hand, 0.008)
    lower.rotation_euler = (0, math.radians(-25), 0)
    upper.rotation_euler = (0, math.radians(35), 0)
    return r

# ---- 4. Crate = one case. CrateLabel is a thin plate on top for the car plate text.
def build_crate():
    r = root("Crate")
    box("CrateBody", (0.62, 0.5, 0.42), (0, 0, 0.21), "card", r, 0.025)
    box("CrateTape", (0.63, 0.09, 0.425), (0, 0, 0.211), "tape", r, 0.005)
    box("CrateLabel", (0.46, 0.3, 0.012), (0, 0, 0.425), "label", r, 0)
    box("CrateTag", (0.012, 0.3, 0.16), (-0.312, 0, 0.24), "label", r, 0)
    return r

# ---- 5. Pallet (for stacks) and 6. bin at the end of the line
def build_pallet():
    r = root("Pallet")
    for y in (-0.5, 0, 0.5):
        box(f"PalletRunner_{y}", (1.3, 0.1, 0.1), (0, y, 0.05), "wood", r, 0.008)
    for i in range(5):
        box(f"PalletSlat_{i}", (0.2, 1.1, 0.03), (-0.55 + i * 0.275, 0, 0.115), "wood", r, 0.005)
    return r

def build_dock():
    r = root("Dock")
    box("DockFloor", (1.8, 1.6, 0.1), (0, 0, 0.05), "dark", r, 0.02)
    box("DockPad", (1.5, 1.3, 0.02), (0, 0, 0.11), "beacon", r, 0)
    for y in (-0.78, 0.78):
        box(f"DockWall_{y}", (1.8, 0.06, 0.5), (0, y, 0.35), "body", r, 0.015)
    box("DockBack", (0.06, 1.6, 0.5), (0.87, 0, 0.35), "body", r, 0.015)
    return r

parts = [build_belt(), build_station(), build_arm(), build_crate(), build_pallet(), build_dock()]

def tree(o):
    out = [o]
    for c in o.children:
        out += tree(c)
    return out

for p in parts:
    bpy.ops.object.select_all(action="DESELECT")
    for o in tree(p):
        o.select_set(True)
    bpy.context.view_layer.objects.active = p
    path = os.path.join(OUT, p.name.lower() + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB", export_apply=True, export_yup=True, export_animations=False)
    log.append(f"{p.name}: {os.path.getsize(path)} bytes, {len(tree(p))} objects")

# ---- preview layout + render: a short line with every part in place
belt, station, arm, crate, pallet, dock = parts
def dup(p, loc, rotz=0):
    m = {}
    for o in tree(p):
        c = o.copy()
        bpy.context.scene.collection.objects.link(c)
        m[o] = c
    for o, c in m.items():
        if o.parent in m:
            c.parent = m[o.parent]
    m[p].location = loc
    m[p].rotation_euler = (0, 0, rotz)
    return m[p]
belt.location = (-4, 0, 0)
for i in range(1, 5):
    dup(belt, (-4 + 2 * i, 0, 0))
station.location = (-3, 0, 0)
dup(station, (1, 0, 0))
arm.location = (-1, 1.25, 0); arm.rotation_euler = (0, 0, -math.pi / 2)
crate.location = (-3, 0, 0.8)
dup(crate, (-0.4, 0, 0.8), 0.15); dup(crate, (2.6, 0, 0.8), -0.1)
dock.location = (6, 0, 0)
pallet.location = (1.5, -2.2, 0)
dup(crate, (1.2, -2.3, 0.13)); dup(crate, (1.85, -2.1, 0.13), 0.2); dup(crate, (1.5, -2.2, 0.55), 0.1)

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
fl = bpy.context.active_object; fl.name = "PreviewFloor"
fm = mat("Floor", hexc("#e9edf2"), 0.9); fl.data.materials.append(fm)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sun.data.energy = 3.5; sun.data.angle = 0.2
sun.rotation_euler = (math.radians(50), 0, math.radians(35)); bpy.context.scene.collection.objects.link(sun)
w = bpy.context.scene.world or bpy.data.worlds.new("World"); bpy.context.scene.world = w
w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.93, 0.97, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.9
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); bpy.context.scene.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = 15
cam.location = (-9, -14, 12); cam.rotation_euler = (math.radians(58), 0, math.radians(-35))
from mathutils import Vector
d = Vector((1.0, 0, 1.0)) - cam.location
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
sc = bpy.context.scene; sc.camera = cam
sc.render.resolution_x = 1600; sc.render.resolution_y = 900
sc.render.filepath = os.path.join(OUT, "preview.png")
try:
    bpy.ops.render.render(write_still=True)
    log.append("render ok")
except Exception as e:
    log.append("render failed: " + repr(e))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "factory-kit.blend"))
log.append("saved blend")
open(os.path.join(OUT, "log.txt"), "w").write("\n".join(log))
print("\n".join(log))
