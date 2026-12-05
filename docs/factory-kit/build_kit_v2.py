# Autopilotclaim factory line, kit v2 (detailed, animated). Run inside Blender 4.2+/5.x:
#   exec(open('/Users/chunhee/apc-3d-scene/build_kit_v2.py').read())
# Builds 7 different stations (one per step of a case), the belt, the crate and the alert lamp; keys a 5 s loop per station;
# exports one GLB per part with its animation, renders previews, saves the .blend.
# Axes: belt runs along +X, the viewer stands at -Y, Z is up. Belt top is at z = 0.8. A station's origin is on the floor under the belt.
import bpy, math, os, traceback
from mathutils import Vector
OUT = "/Users/chunhee/apc-3d-scene/v2"
os.makedirs(OUT, exist_ok=True)
LOG = []
FPS, LOOP = 24, 120
rad = math.radians

def reset():
    try: bpy.ops.object.mode_set(mode="OBJECT")
    except Exception: pass
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.actions, bpy.data.cameras, bpy.data.lights):
        for b in list(coll):
            try: coll.remove(b)
            except Exception: pass
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end, sc.render.fps = 1, LOOP + 1, FPS
    sc.frame_set(1)

def lin(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def mat(name, col, rough=0.5, metal=0.0, emit=None, strength=2.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(col), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*lin(emit), 1); b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try: m.surface_render_method = "BLENDED"
        except Exception: pass
        try: m.blend_method = "BLEND"
        except Exception: pass
    return m

M = {}
def mats():
    M.update(
        white=mat("ShellWhite", "#f1f3f6", 0.38), grey=mat("ShellGrey", "#c9d0d9", 0.45), steel=mat("Steel", "#aab3bf", 0.32, 0.85),
        alu=mat("Aluminium", "#d5dae1", 0.28, 0.9), dark=mat("Graphite", "#23272e", 0.6), rubber=mat("Rubber", "#17191d", 0.9),
        belt=mat("Belt", "#2b3038", 0.85), blue=mat("BrandBlue", "#0071e3", 0.35), navy=mat("Navy", "#17324d", 0.5),
        yellow=mat("SafetyYellow", "#ffb400", 0.42), orange=mat("RobotOrange", "#ff7a1a", 0.38), red=mat("Red", "#e5352b", 0.4),
        green=mat("Green", "#12a150", 0.4), card=mat("Cardboard", "#d2a06a", 0.85), tape=mat("Tape", "#a8763e", 0.55),
        paper=mat("Paper", "#ffffff", 0.7), wood=mat("Wood", "#c69c68", 0.85), skin=mat("Figure", "#3d4653", 0.6), vest=mat("Vest", "#ff7a1a", 0.6),
        screen=mat("Screen", "#0c131c", 0.2), glass=mat("Glass", "#cfe6ff", 0.05, 0.0, None, 0, 0.22),
        e_blue=mat("EmitBlue", "#2f8fff", 0.3, 0, "#2f8fff", 6), e_green=mat("EmitGreen", "#25d07a", 0.3, 0, "#25d07a", 5),
        e_white=mat("EmitWhite", "#ffffff", 0.3, 0, "#ffffff", 6), e_red=mat("EmitRed", "#ff4a3d", 0.3, 0, "#ff4a3d", 6),
        lamp_r=mat("LampR", "#5a1512", 0.3), lamp_a=mat("LampA", "#5c430c", 0.3), lamp_g=mat("LampG", "#0d4526", 0.3),
        pad=mat("DockPad", "#1c8f55", 0.6), hazard=mat("Hazard", "#ffb400", 0.5),
    )

def empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    e = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(e)
    e.empty_display_size = 0.2; e.parent = parent; e.location = loc; e.rotation_euler = rot
    return e

def done(o, name, m, parent, bevel=0.0, smooth=False):
    o.name = name; o.data.name = name
    o.data.materials.append(M[m])
    if bevel:
        md = o.modifiers.new("Bevel", "BEVEL"); md.width = bevel; md.segments = 3; md.limit_method = "ANGLE"; md.angle_limit = rad(40)
    if smooth or bevel:
        for p in o.data.polygons: p.use_smooth = True
    if parent is not None: o.parent = parent
    return o

def box(name, size, loc, m, parent, bevel=0.012, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object; o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return done(o, name, m, parent, bevel)

def cyl(name, r, depth, loc, m, parent, axis="z", verts=28, bevel=0.0, r2=None):
    rot = {"z": (0, 0, 0), "x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0)}[axis]
    if r2 is None: bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
    else: bpy.ops.mesh.primitive_cone_add(radius1=r, radius2=r2, depth=depth, location=loc, rotation=rot, vertices=verts)
    return done(bpy.context.active_object, name, m, parent, bevel, smooth=True)

def ball(name, r, loc, m, parent, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=24, ring_count=14)
    o = bpy.context.active_object; o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return done(o, name, m, parent, 0, smooth=True)

def torus(name, R, r, loc, m, parent, axis="z"):
    rot = {"z": (0, 0, 0), "x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0)}[axis]
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, location=loc, rotation=rot, major_segments=40, minor_segments=10)
    return done(bpy.context.active_object, name, m, parent, 0, smooth=True)

def plane(name, w, h, loc, m, parent, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object; o.scale = (w, h, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return done(o, name, m, parent)

def bolts(prefix, pts, parent, axis="z", r=0.018, m="steel"):
    for i, p in enumerate(pts): cyl(f"{prefix}Bolt{i}", r, 0.02, p, m, parent, axis, 8)

def kf(o, frame, loc=None, rot=None, scale=None):
    if loc is not None: o.location = loc; o.keyframe_insert("location", frame=frame)
    if rot is not None: o.rotation_euler = rot; o.keyframe_insert("rotation_euler", frame=frame)
    if scale is not None: o.scale = (scale, scale, scale) if isinstance(scale, (int, float)) else scale; o.keyframe_insert("scale", frame=frame)

def leveling_foot(prefix, x, y, parent):
    cyl(prefix + "Pad", 0.06, 0.02, (x, y, 0.01), "rubber", parent, verts=16)
    cyl(prefix + "Thread", 0.014, 0.08, (x, y, 0.06), "steel", parent, verts=8)
    cyl(prefix + "Nut", 0.028, 0.02, (x, y, 0.09), "steel", parent, verts=6)

# ---------------------------------------------------------------- belt (2 m tile)
def build_belt():
    r = empty("Belt")
    for y, n in ((0.54, "B"), (-0.54, "F")):
        box(f"Rail{n}", (2.0, 0.05, 0.2), (0, y, 0.72), "alu", r, 0.01)
        box(f"RailSlot{n}", (2.0, 0.012, 0.03), (0, y + (0.026 if y > 0 else -0.026), 0.72), "dark", r, 0)
        box(f"RailCap{n}", (2.0, 0.07, 0.025), (0, y, 0.83), "blue", r, 0.006)
        box(f"Guide{n}", (2.0, 0.02, 0.05), (0, y * 0.985, 0.9), "steel", r, 0.006)
        for i, x in enumerate((-0.75, -0.25, 0.25, 0.75)):
            box(f"GuidePost{n}{i}", (0.025, 0.025, 0.1), (x, y, 0.87), "steel", r, 0.004)
            bolts(f"Rail{n}{i}", [(x - 0.08, y + (0.027 if y > 0 else -0.027), 0.66), (x + 0.08, y + (0.027 if y > 0 else -0.027), 0.66)], r, "y", 0.012)
    box("BeltTop", (2.0, 1.02, 0.03), (0, 0, 0.785), "belt", r, 0)
    box("BeltReturn", (2.0, 1.0, 0.02), (0, 0, 0.63), "belt", r, 0)
    box("Bed", (2.0, 1.0, 0.05), (0, 0, 0.745), "steel", r, 0)
    for i in range(10):
        cyl(f"Roller{i}", 0.04, 1.0, (-0.9 + i * 0.2, 0, 0.675), "alu", r, "y", 14)
    for x, n in ((-0.8, "A"), (0.8, "C")):
        for y in (-0.5, 0.5):
            box(f"Leg{n}{y}", (0.06, 0.06, 0.52), (x, y, 0.36), "alu", r, 0.008)
            box(f"LegSlot{n}{y}", (0.012, 0.062, 0.5), (x, y, 0.36), "dark", r, 0)
            leveling_foot(f"Foot{n}{y}", x, y, r)
            box(f"Gusset{n}{y}", (0.12, 0.012, 0.12), (x, y, 0.58), "steel", r, 0.004)
        box(f"Cross{n}", (0.05, 0.94, 0.05), (x, 0, 0.26), "alu", r, 0.008)
    box("Tray", (2.0, 0.14, 0.05), (0, 0.42, 0.5), "grey", r, 0.008)
    cyl("CableA", 0.014, 2.0, (0, 0.40, 0.535), "rubber", r, "x", 8); cyl("CableB", 0.014, 2.0, (0, 0.44, 0.535), "blue", r, "x", 8)
    box("Motor", (0.3, 0.18, 0.18), (0.45, -0.3, 0.5), "navy", r, 0.02)
    for i in range(6): box(f"MotorFin{i}", (0.012, 0.19, 0.19), (0.34 + i * 0.045, -0.3, 0.5), "dark", r, 0.003)
    cyl("Gearbox", 0.085, 0.14, (0.68, -0.3, 0.5), "steel", r, "x", 18, 0.01)
    cyl("Eye", 0.022, 0.06, (-0.5, -0.58, 0.88), "dark", r, "y", 12); cyl("EyeLens", 0.014, 0.01, (-0.5, -0.55, 0.88), "e_red", r, "y", 10)
    return r

# ---------------------------------------------------------------- shared station pieces
def status_mast(r, x=-1.55, y=1.05):
    """Stack light (red / amber / green) and the station's status screen, on a mast behind the belt."""
    cyl("MastFoot", 0.11, 0.03, (x, y, 0.015), "dark", r, verts=20)
    bolts("Mast", [(x + 0.08 * math.cos(a), y + 0.08 * math.sin(a), 0.035) for a in (0.8, 2.4, 3.9, 5.5)], r, "z", 0.012)
    cyl("Mast", 0.032, 2.65, (x, y, 1.33), "alu", r, verts=16)
    cyl("MastCollar", 0.045, 0.06, (x, y, 2.62), "dark", r, verts=16)
    for i, (n, m) in enumerate((("LampG", "lamp_g"), ("LampA", "lamp_a"), ("LampR", "lamp_r"))):
        z = 2.72 + i * 0.125
        cyl(n, 0.062, 0.105, (x, y, z), m, r, verts=24, bevel=0.012)
        cyl(n + "Ring", 0.066, 0.016, (x, y, z + 0.06), "dark", r, verts=24)
    cyl("LampCap", 0.066, 0.03, (x, y, 3.11), "dark", r, verts=24, bevel=0.01)
    scr = empty("ScreenArm", r, (x, y, 2.2), (0, 0, rad(-28)))
    box("ScreenBody", (0.9, 0.07, 0.36), (0.0, -0.09, 0), "dark", scr, 0.02)
    box("ScreenBracket", (0.08, 0.1, 0.1), (0, -0.03, 0), "steel", scr, 0.01)
    plane("Screen", 0.84, 0.3, (0, -0.127, 0), "screen", scr, (rad(90), 0, 0))
    empty("Tag", r, (0, 0.4, 3.25))

def cabinet(prefix, loc, r, size=(0.7, 0.42, 1.0)):
    x, y, z = loc; w, d, h = size
    box(prefix, (w, d, h), (x, y, h / 2 + 0.06), "white", r, 0.025)
    box(prefix + "Plinth", (w - 0.04, d - 0.04, 0.06), (x, y, 0.03), "dark", r, 0.005)
    box(prefix + "Door", (w - 0.1, 0.012, h - 0.14), (x, y - d / 2 - 0.004, h / 2 + 0.06), "grey", r, 0.008)
    box(prefix + "Handle", (0.02, 0.03, 0.16), (x + w / 2 - 0.12, y - d / 2 - 0.02, h / 2 + 0.1), "dark", r, 0.006)
    for i in range(5): box(f"{prefix}Vent{i}", (w * 0.4, 0.014, 0.012), (x - w * 0.12, y - d / 2 - 0.008, 0.22 + i * 0.035), "dark", r, 0)
    box(prefix + "Stripe", (w + 0.006, d + 0.006, 0.035), (x, y, h + 0.01), "blue", r, 0.004)
    cyl(prefix + "Estop", 0.035, 0.03, (x - w / 2 + 0.12, y - d / 2 - 0.02, h - 0.12), "yellow", r, "y", 16)
    cyl(prefix + "EstopBtn", 0.024, 0.03, (x - w / 2 + 0.12, y - d / 2 - 0.045, h - 0.12), "red", r, "y", 16, 0.006)

def figure(prefix, r, loc, rotz=0.0, vest=True):
    """A simple standing person (this step is done by a human)."""
    g = empty(prefix, r, loc, (0, 0, rotz))
    for s in (-1, 1):
        cyl(f"{prefix}Leg{s}", 0.065, 0.78, (0, s * 0.085, 0.39), "skin", g, verts=14, bevel=0.02)
        box(f"{prefix}Shoe{s}", (0.2, 0.09, 0.06), (0.03, s * 0.085, 0.03), "dark", g, 0.02)
    body = cyl(prefix + "Torso", 0.17, 0.56, (0, 0, 1.07), "vest" if vest else "white", g, verts=20, bevel=0.06)
    body.scale = (0.72, 1, 1)
    head = ball(prefix + "Head", 0.115, (0, 0, 1.53), "skin", g)
    cyl(prefix + "Neck", 0.045, 0.08, (0, 0, 1.39), "skin", g, verts=12)
    cyl(prefix + "Helmet", 0.125, 0.07, (0, 0, 1.6), "yellow", g, verts=20, bevel=0.03)
    arms = []
    for s in (-1, 1):
        a = empty(f"{prefix}Arm{s}", g, (0, s * 0.215, 1.3))
        cyl(f"{prefix}Upper{s}", 0.05, 0.3, (0, 0, -0.15), "vest" if vest else "white", a, verts=12, bevel=0.015)
        f = empty(f"{prefix}Fore{s}", a, (0, 0, -0.3))
        cyl(f"{prefix}ForeArm{s}", 0.043, 0.27, (0, 0, -0.135), "skin", f, verts=12, bevel=0.015)
        ball(f"{prefix}Hand{s}", 0.05, (0, 0, -0.29), "skin", f)
        arms.append((a, f))
    return g, head, arms

def ik(r_, z_, L1, L2):
    d = max(0.05, min(math.hypot(r_, z_), L1 + L2 - 0.01)); a = math.atan2(z_, r_)
    b = math.acos(max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
    t1 = a + b
    t2 = math.atan2(z_ - L1 * math.sin(t1), r_ - L1 * math.cos(t1))
    return t1, t2

def robot(prefix, r, loc, L1=0.95, L2=0.85, col="orange"):
    """A six-axis style arm. Returns its joints and pose(frame, azimuth, reach, tip height) that keys them (IK in the arm's plane)."""
    base = empty(prefix, r, loc)
    cyl(prefix + "Plinth", 0.3, 0.42, (0, 0, 0.21), "white", base, verts=28, bevel=0.03)
    cyl(prefix + "PlinthBand", 0.305, 0.05, (0, 0, 0.3), "hazard", base, verts=28)
    cyl(prefix + "Flange", 0.34, 0.03, (0, 0, 0.015), "dark", base, verts=28)
    bolts(prefix + "Fl", [(0.31 * math.cos(i * math.pi / 4), 0.31 * math.sin(i * math.pi / 4), 0.035) for i in range(8)], base, "z", 0.016)
    turn = empty(prefix + "Turn", base, (0, 0, 0.42))
    cyl(prefix + "Turret", 0.24, 0.2, (0, 0, 0.1), col, turn, verts=28, bevel=0.035)
    cyl(prefix + "TurretRing", 0.25, 0.03, (0, 0, 0.015), "dark", turn, verts=28)
    box(prefix + "Yoke", (0.26, 0.42, 0.34), (0, 0, 0.33), col, turn, 0.05)
    sh = empty(prefix + "Shoulder", turn, (0, 0, 0.42))
    cyl(prefix + "ShoulderMotor", 0.15, 0.5, (0, 0, 0), "dark", sh, "y", 24, 0.02)
    cyl(prefix + "ShoulderCap", 0.11, 0.54, (0, 0, 0), "steel", sh, "y", 20, 0.01)
    box(prefix + "UpperArm", (L1, 0.2, 0.22), (L1 / 2, 0, 0), col, sh, 0.06)
    box(prefix + "UpperInset", (L1 * 0.6, 0.205, 0.07), (L1 / 2, 0, 0), "dark", sh, 0.02)
    cyl(prefix + "Hose1", 0.022, L1 * 0.8, (L1 / 2, 0.125, 0.06), "rubber", sh, "x", 8)
    el = empty(prefix + "Elbow", sh, (L1, 0, 0))
    cyl(prefix + "ElbowMotor", 0.125, 0.42, (0, 0, 0), "dark", el, "y", 24, 0.02)
    cyl(prefix + "ElbowCap", 0.09, 0.46, (0, 0, 0), "steel", el, "y", 20, 0.01)
    cyl(prefix + "Forearm", 0.085, L2 - 0.1, (L2 / 2, 0, 0), col, el, "x", 20, 0.02, r2=0.065)
    box(prefix + "ForeBox", (0.3, 0.19, 0.17), (0.2, 0, 0), col, el, 0.045)
    wr = empty(prefix + "Wrist", el, (L2, 0, 0))
    cyl(prefix + "WristJoint", 0.075, 0.24, (0, 0, 0), "dark", wr, "y", 20, 0.015)
    cyl(prefix + "ToolFlange", 0.06, 0.1, (0, 0, -0.1), "steel", wr, verts=18)
    cyl(prefix + "ToolBody", 0.075, 0.1, (0, 0, -0.2), "dark", wr, verts=18, bevel=0.015)
    box(prefix + "GripBar", (0.07, 0.3, 0.04), (0, 0, -0.27), "steel", wr, 0.008)
    fingers = []
    for s in (-1, 1):
        f = box(f"{prefix}Finger{s}", (0.05, 0.03, 0.14), (0, s * 0.12, -0.35), "dark", wr, 0.008); fingers.append((f, s))
    tool = 0.42  # wrist centre to finger tips
    sh_z = loc[2] + 0.84
    def pose(frame, az, reach, tip_z, grip=None):
        t1, t2 = ik(reach, tip_z + tool - sh_z, L1, L2)
        kf(turn, frame, rot=(0, 0, az)); kf(sh, frame, rot=(0, -t1, 0)); kf(el, frame, rot=(0, -(t2 - t1), 0)); kf(wr, frame, rot=(0, t2, 0))
        if grip is not None:
            for f, s in fingers: kf(f, frame, loc=(0, s * (0.075 if grip else 0.12), -0.35))
    return dict(base=base, turn=turn, wrist=wr, pose=pose)

# ---------------------------------------------------------------- 1. Upload: documents slide down a chute into the case
def st_upload():
    r = empty("S1_Upload"); status_mast(r)
    cabinet("S1Cab", (0.95, -0.98, 0), r, (0.6, 0.4, 0.62))
    for x in (-0.55, 0.55):
        box(f"S1Post{x}", (0.09, 0.09, 2.5), (x, 1.75, 1.25), "alu", r, 0.01)
        box(f"S1PostSlot{x}", (0.015, 0.092, 2.4), (x, 1.75, 1.25), "dark", r, 0)
        leveling_foot(f"S1PF{x}", x, 1.75, r)
        box(f"S1Brace{x}", (0.06, 1.2, 0.06), (x, 1.2, 1.9), "alu", r, 0.008, (rad(-38), 0, 0))
    box("S1Top", (1.3, 0.12, 0.12), (0, 1.75, 2.5), "alu", r, 0.01)
    box("S1Hopper", (1.16, 0.62, 0.5), (0, 1.62, 2.72), "white", r, 0.05)
    box("S1HopperLip", (1.2, 0.66, 0.05), (0, 1.62, 2.98), "blue", r, 0.01)
    box("S1HopperMouth", (0.9, 0.4, 0.02), (0, 1.62, 3.0), "dark", r, 0)
    # arrow on the hopper front (up = "upload")
    box("S1ArrowStem", (0.09, 0.012, 0.2), (0, 1.3, 2.68), "blue", r, 0.004)
    for s in (-1, 1): box(f"S1ArrowHead{s}", (0.2, 0.012, 0.07), (s * 0.062, 1.3, 2.755), "blue", r, 0.004, (0, s * rad(42), 0))
    ang = rad(38)  # chute slope: from (y=1.5, z=2.45) down to (y=0.3, z=1.45)
    ch = empty("S1Chute", r, (0, 0.9, 1.95), (ang, 0, 0))
    box("S1ChuteBed", (0.9, 1.75, 0.03), (0, 0, 0), "steel", ch, 0.005)
    for s in (-1, 1): box(f"S1ChuteSide{s}", (0.03, 1.75, 0.16), (s * 0.46, 0, 0.065), "glass", ch, 0.005)
    for i in range(7): cyl(f"S1ChuteRoller{i}", 0.022, 0.86, (0, -0.75 + i * 0.25, 0.028), "alu", ch, "x", 10)
    box("S1Spout", (0.9, 0.06, 0.2), (0, 0.14, 1.42), "blue", r, 0.01, (rad(20), 0, 0))
    # paper sheets riding the chute, staggered, then dropping into the case under the spout
    for i in range(3):
        sh = empty(f"S1Sheet{i}", ch)
        box(f"S1Paper{i}", (0.3, 0.42, 0.012), (0, 0, 0), "paper", sh, 0.002)
        for k in range(4): box(f"S1Line{i}{k}", (0.2 - 0.04 * (k % 2), 0.02, 0.004), (-0.02 * (k % 2), 0.12 - k * 0.07, 0.008), "blue" if k == 0 else "grey", sh, 0)
        x = (-0.2, 0.18, -0.05)[i]; t0 = 1 + i * 36
        top = (x, 0.78, 0.05)
        if t0 > 1: kf(sh, 1, loc=top, rot=(0, 0, 0), scale=0.01)
        kf(sh, t0, loc=top, rot=(0, 0, rad((-8, 6, 3)[i])), scale=0.01)
        kf(sh, t0 + 5, loc=(x, 0.7, 0.05), scale=1)
        kf(sh, t0 + 34, loc=(x * 0.4, -0.86, 0.05), rot=(0, 0, rad((4, -3, -6)[i])), scale=1)
        kf(sh, t0 + 44, loc=(0, -1.2, -0.42), rot=(rad(-30), 0, 0), scale=0.75)
        kf(sh, t0 + 48, loc=(0, -1.28, -0.6), scale=0.01)
        kf(sh, 121, loc=top if t0 > 1 else (0, -1.28, -0.6), scale=0.01)
    return r

# ---------------------------------------------------------------- 2. Read documents: a scanner tunnel with a sweeping light
def st_read():
    r = empty("S2_Read"); status_mast(r)
    for y, n in ((0.82, "B"), (-0.82, "F")):
        box(f"S2Wall{n}", (1.9, 0.24, 1.75), (0, y, 0.93), "white", r, 0.05)
        box(f"S2WallBase{n}", (1.94, 0.28, 0.1), (0, y, 0.05), "dark", r, 0.01)
        box(f"S2WallBand{n}", (1.92, 0.25, 0.05), (0, y, 1.55), "blue", r, 0.006)
        for i in range(6): box(f"S2Vent{n}{i}", (0.5, 0.012, 0.016), (0.5, y + (0.122 if y > 0 else -0.122), 0.3 + i * 0.045), "dark", r, 0)
    box("S2Roof", (1.9, 1.9, 0.36), (0, 0, 1.98), "white", r, 0.08)
    box("S2RoofInset", (1.5, 1.5, 0.05), (0, 0, 2.17), "grey", r, 0.01)
    box("S2Window", (1.1, 0.02, 0.5), (0, -0.945, 1.25), "glass", r, 0.01)
    box("S2WindowFrame", (1.2, 0.012, 0.6), (0, -0.942, 1.25), "dark", r, 0.01)
    for s, n in ((-1, "In"), (1, "Out")):
        box(f"S2Portal{n}", (0.05, 1.42, 0.08), (s * 0.95, 0, 1.76), "dark", r, 0.01)
        for i in range(9):
            st = box(f"S2Strip{n}{i}", (0.012, 0.13, 0.5), (0, 0, -0.25), "rubber", None, 0.003)
            h = empty(f"S2StripH{n}{i}", r, (s * 0.96, -0.6 + i * 0.15, 1.74)); st.parent = h
            ph = i * 0.9 + (0 if s < 0 else 2)
            for fr in (1, 31, 61, 91, 121): kf(h, fr, rot=(0, rad(7) * math.sin(ph + fr / 120 * 2 * math.pi) * s, 0))
    # the scan head: a bar of light on a carriage that travels the tunnel and back
    box("S2RailL", (1.6, 0.03, 0.03), (0, 0.6, 1.74), "steel", r, 0.004); box("S2RailR", (1.6, 0.03, 0.03), (0, -0.6, 1.74), "steel", r, 0.004)
    car = empty("S2Carriage", r, (-0.65, 0, 1.7))
    box("S2CarBody", (0.16, 1.3, 0.08), (0, 0, 0), "dark", car, 0.015)
    box("S2ScanBar", (0.05, 1.1, 0.02), (0, 0, -0.05), "e_blue", car, 0.004)
    beam = plane("S2Beam", 0.9, 1.1, (0, 0, -0.5), "e_blue", car, (0, rad(90), 0))
    beam.data.materials[0] = mat("ScanBeam", "#2f8fff", 0.3, 0, "#2f8fff", 3, 0.28)
    for fr, x in ((1, -0.65), (56, 0.65), (66, 0.65), (116, -0.65), (121, -0.65)): kf(car, fr, loc=(x, 0, 1.7))
    # a document reader arm with a monitor, in front
    cyl("S2ArmPost", 0.03, 0.9, (-0.78, -1.05, 1.0), "alu", r, verts=14)
    cyl("S2ArmFoot", 0.1, 0.03, (-0.78, -1.05, 0.56), "dark", r, verts=18)
    box("S2Console", (0.5, 0.3, 0.5), (-0.78, -1.05, 0.28), "white", r, 0.03)
    mon = empty("S2Monitor", r, (-0.78, -1.08, 1.45), (rad(-12), 0, rad(14)))
    box("S2MonBody", (0.56, 0.04, 0.36), (0, 0, 0), "dark", mon, 0.012)
    plane("S2MonFace", 0.52, 0.32, (0, -0.021, 0), "screen", mon, (rad(90), 0, 0))
    for k in range(5):
        ln = box(f"S2MonLine{k}", (0.34, 0.004, 0.022), (-0.06, -0.024, 0.11 - k * 0.055), "e_blue", mon, 0)
        f0 = 1 + k * 18
        kf(ln, 1, scale=(0.02, 1, 1)); kf(ln, f0, scale=(0.02, 1, 1)); kf(ln, f0 + 14, scale=(1.0 - 0.15 * (k % 3), 1, 1)); kf(ln, 112, scale=(1.0 - 0.15 * (k % 3), 1, 1)); kf(ln, 121, scale=(0.02, 1, 1))
    return r

# ---------------------------------------------------------------- 3. Create case: a robot arm takes a case file from the rack and puts it on the case
def st_create():
    r = empty("S3_Create"); status_mast(r)
    cabinet("S3Cab", (-0.95, -0.98, 0), r, (0.6, 0.4, 0.62))
    # safety fence behind
    for x in (-1.1, 0.0, 1.1, 2.0):
        box(f"S3FencePost{x}", (0.05, 0.05, 1.5), (x, 2.25, 0.75), "yellow", r, 0.008)
    for i, x in enumerate((-0.55, 0.55, 1.55)):
        box(f"S3FencePanel{i}", (1.0 if i < 2 else 0.8, 0.02, 1.1), (x, 2.25, 0.85), "glass", r, 0.004)
        box(f"S3FenceRail{i}", (1.05 if i < 2 else 0.85, 0.03, 0.03), (x, 2.25, 1.42), "yellow", r, 0.004)
    # the rack of case files beside the robot
    box("S3Table", (0.7, 0.6, 0.06), (1.35, 1.35, 0.87), "steel", r, 0.012)
    for x in (1.05, 1.65):
        for y in (1.1, 1.6): box(f"S3TLeg{x}{y}", (0.05, 0.05, 0.84), (x, y, 0.42), "alu", r, 0.006)
    box("S3TShelf", (0.62, 0.52, 0.03), (1.35, 1.35, 0.3), "steel", r, 0.006)
    for i in range(6): box(f"S3Stack{i}", (0.34, 0.26, 0.022), (1.35, 1.35, 0.915 + i * 0.024), "blue" if i % 2 else "paper", r, 0.003, (0, 0, rad((3, -2, 4, 0, -3, 2)[i])))
    box("S3Zone", (2.9, 1.9, 0.012), (0.45, 1.4, 0.006), "dark", r, 0)
    for i in range(12): box(f"S3ZoneHz{i}", (0.2, 0.06, 0.004), (-0.9 + i * 0.245, 0.48, 0.014), "hazard", r, 0, (0, 0, rad(45)))
    box("S3Pendant", (0.22, 0.05, 0.3), (-0.95, -1.2, 0.86), "dark", r, 0.01, (rad(-25), 0, 0)); plane("S3PendantFace", 0.18, 0.2, (-0.95, -1.232, 0.885), "e_blue", r, (rad(65), 0, 0))
    rb = robot("S3Bot", r, (0, 1.35, 0))
    car = empty("S3Carried", rb["wrist"], (0, 0, -0.44))
    box("S3File", (0.34, 0.26, 0.03), (0, 0, 0), "blue", car, 0.004); box("S3FileTab", (0.12, 0.02, 0.032), (0.08, -0.13, 0), "paper", car, 0.002)
    P = rb["pose"]; A_T, A_B = 0.0, rad(-90)
    P(1, A_B, 1.2, 1.62, False); P(16, A_T, 1.3, 1.55, False); P(28, A_T, 1.35, 1.1, False); P(32, A_T, 1.35, 1.1, True)
    P(46, A_T, 1.3, 1.58, True); P(66, A_B, 1.25, 1.62, True); P(80, A_B, 1.35, 1.32, True); P(84, A_B, 1.35, 1.32, False)
    P(100, A_B, 1.22, 1.62, False); P(121, A_B, 1.2, 1.62, False)
    for fr, s in ((1, 0.01), (29, 0.01), (31, 1), (82, 1), (85, 0.01), (121, 0.01)): kf(car, fr, scale=s)
    return r

# ---------------------------------------------------------------- 4. Name photos: a camera rig takes pictures, a person at the desk names them
def st_photos():
    r = empty("S4_Photos"); status_mast(r)
    for x in (-0.8, 0.8):
        for y in (-0.78, 0.78):
            box(f"S4Post{x}{y}", (0.06, 0.06, 2.3), (x, y, 1.15), "alu", r, 0.008); leveling_foot(f"S4F{x}{y}", x, y, r)
    for y in (-0.78, 0.78): box(f"S4Beam{y}", (1.66, 0.06, 0.06), (0, y, 2.3), "alu", r, 0.008)
    for x in (-0.8, 0.8): box(f"S4Cross{x}", (0.06, 1.56, 0.06), (x, 0, 2.3), "alu", r, 0.008)
    for s, n in ((-1, "L"), (1, "R")):
        sb = empty(f"S4Softbox{n}", r, (s * 0.72, 0.0, 1.95), (0, s * rad(38), 0))
        box(f"S4SoftBody{n}", (0.1, 0.9, 0.5), (0, 0, 0), "dark", sb, 0.03)
        fl = plane(f"S4Flash{n}", 0.46, 0.86, (-s * 0.052, 0, 0), "e_white", sb, (0, rad(90), 0))
    slider = empty("S4Slider", r, (0, 0, 2.24))
    box("S4SliderRail", (1.5, 0.05, 0.04), (0, 0, 0.0), "steel", r, 0.006).location = (0, 0, 2.26)
    kf(slider, 1, loc=(-0.45, 0, 2.24)); kf(slider, 40, loc=(0.0, 0, 2.24)); kf(slider, 80, loc=(0.45, 0, 2.24)); kf(slider, 121, loc=(-0.45, 0, 2.24))
    box("S4Trolley", (0.2, 0.16, 0.08), (0, 0, -0.03), "dark", slider, 0.015)
    cyl("S4Drop", 0.022, 0.3, (0, 0, -0.2), "steel", slider, verts=10)
    cam = empty("S4Camera", slider, (0, 0, -0.42))
    box("S4CamBody", (0.26, 0.2, 0.17), (0, 0, 0), "dark", cam, 0.025)
    box("S4CamGrip", (0.07, 0.21, 0.19), (0.1, 0, 0), "rubber", cam, 0.02)
    cyl("S4Lens", 0.075, 0.14, (0, 0, -0.14), "dark", cam, verts=24, bevel=0.01)
    cyl("S4LensRing", 0.08, 0.025, (0, 0, -0.12), "steel", cam, verts=24)
    cyl("S4LensGlass", 0.058, 0.01, (0, 0, -0.213), "glass", cam, verts=20)
    ring = torus("S4RingLight", 0.14, 0.022, (0, 0, -0.2), "e_white", cam)
    for fr in (1, 38, 78, 121): kf(cam, fr, rot=(0, 0, 0))
    for base in (40, 80, 118):
        for o in (ring,):
            kf(o, base - 3, scale=1); kf(o, base, scale=1.35); kf(o, base + 4, scale=1)
    # operator desk in front-left, low so it does not hide the belt
    box("S4Desk", (0.9, 0.5, 0.05), (-0.2, -1.25, 0.72), "white", r, 0.015)
    for x in (-0.6, 0.2): box(f"S4DeskLeg{x}", (0.05, 0.44, 0.7), (x, -1.25, 0.35), "grey", r, 0.01)
    mon = empty("S4Mon", r, (-0.2, -1.1, 1.02), (rad(-8), 0, 0))
    box("S4MonBody", (0.6, 0.035, 0.38), (0, 0, 0), "dark", mon, 0.012); cyl("S4MonStand", 0.02, 0.2, (0, 0.02, -0.2), "steel", mon, verts=10)
    plane("S4MonFace", 0.56, 0.34, (0, -0.019, 0), "screen", mon, (rad(90), 0, 0))
    for i in range(6):
        th = box(f"S4Thumb{i}", (0.15, 0.004, 0.12), (-0.18 + (i % 3) * 0.18, -0.022, 0.075 - (i // 3) * 0.15), "e_blue" if i != 4 else "e_green", mon, 0)
        f0 = 6 + i * 17
        kf(th, 1, scale=0.02); kf(th, f0, scale=0.02); kf(th, f0 + 6, scale=1); kf(th, 114, scale=1); kf(th, 121, scale=0.02)
    box("S4Keyboard", (0.36, 0.13, 0.015), (-0.2, -1.36, 0.755), "dark", r, 0.005)
    box("S4Mat", (1.0, 0.7, 0.015), (-0.2, -1.78, 0.008), "rubber", r, 0.004)
    cyl("S4Mug", 0.03, 0.07, (0.15, -1.3, 0.78), "blue", r, verts=14)
    g, head, arms = figure("S4Person", r, (-0.2, -1.78, 0), rad(90))
    for (a, f), s in zip(arms, (-1, 1)):
        for fr in (1, 31, 61, 91, 121):
            w = math.sin(fr / 120 * 2 * math.pi * 2 + s)
            kf(a, fr, rot=(0, rad(-38 + 4 * w), 0)); kf(f, fr, rot=(0, rad(-62 - 8 * w), 0))
    for fr, a in ((1, 0), (30, 9), (60, 0), (90, -7), (121, 0)): kf(head, fr, rot=(rad(a * 0.4), 0, rad(a)))
    return r

# ---------------------------------------------------------------- 5. Parts & labour: a gantry picks parts from the bins and fits them
def st_parts():
    r = empty("S5_Parts"); status_mast(r, x=-1.75)
    cabinet("S5Cab", (0.95, -0.98, 0), r, (0.6, 0.4, 0.62))
    for x in (-0.95, 0.95):
        for y in (-0.8, 2.0):
            box(f"S5Col{x}{y}", (0.12, 0.12, 2.5), (x, y, 1.25), "white", r, 0.02); box(f"S5ColBase{x}{y}", (0.26, 0.26, 0.04), (x, y, 0.02), "dark", r, 0.006)
            bolts(f"S5Col{x}{y}", [(x + dx, y + dy, 0.045) for dx in (-0.09, 0.09) for dy in (-0.09, 0.09)], r, "z", 0.014)
        box(f"S5Runway{x}", (0.14, 3.0, 0.16), (x, 0.6, 2.5), "alu", r, 0.015)
        box(f"S5RunwayTrack{x}", (0.05, 2.9, 0.03), (x, 0.6, 2.595), "dark", r, 0.004)
        box(f"S5Hazard{x}", (0.145, 3.0, 0.04), (x, 0.6, 2.41), "hazard", r, 0.004)
    box("S5Zone", (2.3, 3.1, 0.012), (0, 0.6, 0.006), "dark", r, 0)
    for i in range(10): box(f"S5ZoneHz{i}", (0.2, 0.06, 0.004), (-1.0 + i * 0.222, -0.9, 0.014), "hazard", r, 0, (0, 0, rad(45)))
    for i in range(9): box(f"S5Chain{i}", (0.07, 0.1, 0.05), (1.07, -0.6 + i * 0.3, 2.66), "rubber", r, 0.008)
    bridge = empty("S5Bridge", r, (0, 1.45, 2.62))
    box("S5BridgeBeam", (2.1, 0.2, 0.18), (0, 0, 0.02), "white", bridge, 0.03)
    box("S5BridgeTrack", (1.9, 0.05, 0.03), (0, -0.11, 0.02), "dark", bridge, 0.004)
    for x in (-0.95, 0.95): box(f"S5Truck{x}", (0.2, 0.3, 0.12), (x, 0, -0.03), "navy", bridge, 0.02)
    car = empty("S5Trolley", bridge, (0, -0.13, 0))
    box("S5TrolleyBody", (0.3, 0.2, 0.26), (0, -0.04, 0), "navy", car, 0.03)
    cyl("S5ZTube", 0.06, 0.5, (0, -0.04, -0.3), "steel", car, verts=18)
    z = empty("S5Z", car, (0, -0.04, -0.45))
    cyl("S5ZRod", 0.035, 1.0, (0, 0, 0.1), "alu", z, verts=14)
    cyl("S5Chuck", 0.085, 0.12, (0, 0, -0.44), "dark", z, verts=20, bevel=0.015)
    spin = empty("S5Spin", z, (0, 0, -0.52))
    cyl("S5Driver", 0.03, 0.12, (0, 0, -0.04), "steel", spin, verts=6)
    for i in range(3): box(f"S5Jaw{i}", (0.03, 0.09, 0.07), (0.07 * math.cos(i * 2.094), 0.07 * math.sin(i * 2.094), -0.02), "steel", spin, 0.006, (0, 0, i * 2.094 + math.pi / 2))
    part = empty("S5Part", spin, (0, 0, -0.14))
    cyl("S5Gear", 0.13, 0.05, (0, 0, 0), "steel", part, verts=10, bevel=0.008); cyl("S5GearHub", 0.06, 0.07, (0, 0, 0), "blue", part, verts=14)
    for i in range(10): box(f"S5Tooth{i}", (0.05, 0.035, 0.05), (0.145 * math.cos(i * 0.628), 0.145 * math.sin(i * 0.628), 0), "steel", part, 0.004, (0, 0, i * 0.628))
    # parts bins on a rack behind
    box("S5Rack", (1.5, 0.5, 0.05), (0, 1.75, 1.0), "steel", r, 0.01); box("S5RackLow", (1.5, 0.5, 0.04), (0, 1.75, 0.45), "steel", r, 0.01)
    for x in (-0.72, 0.72):
        for y in (1.53, 1.97): box(f"S5RackLeg{x}{y}", (0.05, 0.05, 1.0), (x, y, 0.5), "alu", r, 0.006)
    for i, c in enumerate(("blue", "yellow", "red", "green")):
        x = -0.54 + i * 0.36
        box(f"S5Bin{i}", (0.3, 0.4, 0.18), (x, 1.75, 1.115), c, r, 0.02); box(f"S5BinIn{i}", (0.25, 0.35, 0.02), (x, 1.75, 1.2), "dark", r, 0)
        cyl(f"S5BinPart{i}", 0.07, 0.05, (x + 0.02, 1.72, 1.2), "steel", r, verts=10)
        box(f"S5LowBin{i}", (0.3, 0.4, 0.2), (x, 1.75, 0.57), "grey", r, 0.02)
    # Y travel (bridge), Z (rod), and the spinning driver
    Yb, Yk = 1.75 + 0.17, 0.17  # bridge y so the tool is over the bins / over the belt
    seq = [(1, Yk, 0.0), (18, Yb, 0.0), (28, Yb, -0.22), (34, Yb, -0.22), (46, Yb, 0.0), (66, Yk, 0.0), (78, Yk, -0.24), (100, Yk, -0.24), (110, Yk, 0.0), (121, Yk, 0.0)]
    for fr, y, dz in seq: kf(bridge, fr, loc=(0, y, 2.62)); kf(z, fr, loc=(0, -0.04, -0.45 + dz))
    for fr, x in ((1, 0.0), (18, -0.36), (46, -0.36), (66, 0.0), (121, 0.0)): kf(car, fr, loc=(x, -0.13, 0))
    for fr, s in ((1, 0.01), (30, 0.01), (33, 1), (99, 1), (102, 0.01), (121, 0.01)): kf(part, fr, scale=s)
    for fr, a in ((1, 0), (78, 0), (100, 720), (121, 720)): kf(spin, fr, rot=(0, 0, rad(a)))
    return r

# ---------------------------------------------------------------- 6. Final check: a ring of light scans the case, a tick lights up
def st_check():
    r = empty("S6_Check"); status_mast(r)
    cabinet("S6Cab", (-0.95, -0.98, 0), r, (0.6, 0.4, 0.62))
    for x in (-0.75, 0.75):
        arch = empty(f"S6Arch{x}", r, (x, 0, 0))
        for y in (-0.86, 0.86):
            box(f"S6Leg{x}{y}", (0.16, 0.16, 1.9), (0, y, 0.95), "white", arch, 0.03); box(f"S6LegBase{x}{y}", (0.26, 0.26, 0.05), (0, y, 0.025), "dark", arch, 0.008)
            box(f"S6LegLight{x}{y}", (0.02, 0.165, 1.2), (-0.075 if x < 0 else 0.075, y, 1.1), "e_green", arch, 0.003)
        box(f"S6Top{x}", (0.16, 1.88, 0.16), (0, 0, 1.98), "white", arch, 0.03)
        for i in range(5): cyl(f"S6Emitter{x}{i}", 0.025, 0.04, (0, -0.5 + i * 0.25, 1.89), "dark", arch, verts=10)
    for y in (-0.86, 0.86): box(f"S6Tie{y}", (1.5, 0.08, 0.08), (0, y, 1.98), "alu", r, 0.01)
    ringc = empty("S6RingCar", r, (-0.55, 0, 1.12))
    ring = empty("S6Ring", ringc)
    torus("S6RingBody", 0.62, 0.04, (0, 0, 0), "dark", ring, "x")
    torus("S6RingGlow", 0.57, 0.016, (0, 0, 0), "e_green", ring, "x")
    for i in range(8):
        a = i * math.pi / 4; cyl(f"S6Sensor{i}", 0.035, 0.07, (0, 0.62 * math.cos(a), 0.62 * math.sin(a)), "steel", ring, "x", 10)
    for fr, x in ((1, -0.55), (50, 0.55), (60, 0.55), (110, -0.55), (121, -0.55)): kf(ringc, fr, loc=(x, 0, 1.12))
    for fr, a in ((1, 0), (121, 360)): kf(ring, fr, rot=(rad(a), 0, 0))
    for i in range(3):
        lz = plane(f"S6Laser{i}", 1.3, 0.012, (0, 0, 1.3), "e_red", r, (0, 0, rad(90)))
        y0 = -0.3 + i * 0.3
        for fr, x in ((1, -0.5), (40 + i * 6, 0.5), (80 + i * 4, -0.2), (121, -0.5)): kf(lz, fr, loc=(x, y0 * 0, 1.24 + i * 0.002))
    # the big tick sign on top
    sign = empty("S6Sign", r, (0, 0.9, 2.55), (0, 0, rad(-12)))
    cyl("S6SignDisc", 0.36, 0.07, (0, 0, 0), "white", sign, "y", 36, 0.015); cyl("S6SignRim", 0.38, 0.05, (0, 0.005, 0), "green", sign, "y", 36)
    cyl("S6SignPole", 0.03, 0.5, (0, 0, -0.55), "alu", sign, verts=12)
    tick = empty("S6Tick", sign, (0, -0.045, -0.02))
    box("S6TickA", (0.17, 0.03, 0.06), (-0.1, 0, -0.04), "e_green", tick, 0.006, (0, rad(-45), 0)); box("S6TickB", (0.34, 0.03, 0.06), (0.07, 0, 0.03), "e_green", tick, 0.006, (0, rad(48), 0))
    for fr, s in ((1, 0.01), (104, 0.01), (110, 1.25), (114, 1.0), (119, 1.0), (121, 0.01)): kf(tick, fr, scale=s)
    return r

# ---------------------------------------------------------------- 7. Ready to submit: the cases wait on the dock for a person to send them
def st_ready():
    r = empty("S7_Ready")
    box("S7Stop", (0.08, 1.1, 0.25), (-1.38, 0, 0.9), "hazard", r, 0.015)
    box("S7Deck", (2.6, 2.4, 0.12), (0, 0, 0.06), "dark", r, 0.02)
    box("S7Pad", (2.3, 2.1, 0.02), (0, 0, 0.125), "pad", r, 0.004)
    for i in range(9): box(f"S7Hz{i}", (0.16, 0.02, 0.006), (-1.2 + i * 0.3, -1.16, 0.125), "hazard", r, 0, (0, 0, rad(45)))
    for x in (-1.25, 0, 1.25):
        box(f"S7RailPost{x}", (0.05, 0.05, 0.9), (x, 1.17, 0.57), "yellow", r, 0.008)
    for z in (0.55, 0.98): box(f"S7Rail{z}", (2.55, 0.035, 0.035), (0, 1.17, z), "yellow", r, 0.006)
    for y in (-1.17, 1.17): box(f"S7EndPost{y}", (0.05, 0.05, 0.9), (1.27, y, 0.57), "yellow", r, 0.008)
    for z in (0.55, 0.98): box(f"S7EndRail{z}", (0.035, 2.35, 0.035), (1.27, 0, z), "yellow", r, 0.006)
    # pallet where finished cases are stacked (the page stacks the crates here)
    pal = empty("S7Pallet", r, (0.1, 0.1, 0.135))
    for y in (-0.5, 0, 0.5): box(f"S7Runner{y}", (1.4, 0.1, 0.1), (0, y, 0.05), "wood", pal, 0.006)
    for i in range(6): box(f"S7Slat{i}", (0.18, 1.12, 0.025), (-0.6 + i * 0.24, 0, 0.113), "wood", pal, 0.004)
    empty("Stack", r, (0.1, 0.1, 0.275))
    # hand-over sign: a flag and a "send" arrow
    cyl("S7SignPole", 0.03, 2.4, (1.05, 1.0, 1.2), "alu", r, verts=12)
    sg = empty("S7Sign", r, (0.62, 0.98, 2.2), (0, 0, rad(-12)))
    box("S7SignPlate", (0.9, 0.05, 0.42), (0, 0, 0), "green", sg, 0.02)
    box("S7ArrowStem", (0.36, 0.02, 0.07), (-0.08, -0.03, 0), "paper", sg, 0.004)
    for s in (-1, 1): box(f"S7ArrowHead{s}", (0.2, 0.02, 0.07), (0.14, -0.03, s * 0.055), "paper", sg, 0.004, (0, s * rad(40), 0))
    empty("Tag", r, (0.2, 0.4, 2.75))
    # the person who submits, with a tablet
    g, head, arms = figure("S7Person", r, (-0.55, -0.82, 0.135), rad(55))
    tab = box("S7Tablet", (0.02, 0.26, 0.19), (0.3, 0, 1.12), "dark", g, 0.008, (0, rad(-25), 0))
    plane("S7TabletFace", 0.17, 0.24, (0.291, 0, 1.125), "e_blue", g, (0, rad(65), 0))
    for (a, f), s in zip(arms, (-1, 1)):
        for fr in (1, 41, 81, 121):
            w = math.sin(fr / 120 * 2 * math.pi + s)
            kf(a, fr, rot=(0, rad(-30 + 3 * w), rad(-s * 14))); kf(f, fr, rot=(0, rad(-75 - 5 * w), 0))
    for fr, a in ((1, 0), (40, -14), (70, 0), (100, 10), (121, 0)): kf(head, fr, rot=(rad(8), 0, rad(a)))
    # a slow beacon on the dock
    bc = empty("S7Beacon", r, (-1.2, 1.17, 1.05))
    cyl("S7BeaconBase", 0.06, 0.05, (0, 0, 0), "dark", bc, verts=16); cyl("S7BeaconDome", 0.05, 0.09, (0, 0, 0.07), "e_green", bc, verts=16, bevel=0.02)
    return r

# ---------------------------------------------------------------- crate (one case) and the alert that floats over a stuck case
def build_crate():
    r = empty("Crate")
    box("CrateBody", (0.62, 0.5, 0.4), (0, 0, 0.2), "card", r, 0.012)
    for s in (-1, 1):
        box(f"CrateFlap{s}", (0.62, 0.245, 0.012), (0, s * 0.1265, 0.406), "card", r, 0.003)
        box(f"CrateHandle{s}", (0.012, 0.14, 0.045), (s * 0.311, 0, 0.29), "tape", r, 0.008)
    box("CrateTape", (0.63, 0.075, 0.012), (0, 0, 0.409), "tape", r, 0.002)
    for s in (-1, 1): box(f"CrateTapeEnd{s}", (0.012, 0.075, 0.14), (s * 0.3115, 0, 0.34), "tape", r, 0.002)
    box("CrateSticker", (0.2, 0.004, 0.13), (-0.14, -0.2515, 0.22), "paper", r, 0)
    for i in range(9): box(f"CrateBar{i}", (0.008 + 0.006 * (i % 3 == 0), 0.005, 0.06), (-0.21 + i * 0.018, -0.2525, 0.235), "dark", r, 0)
    box("CrateStripe", (0.2, 0.0045, 0.02), (-0.14, -0.2523, 0.175), "blue", r, 0)
    for i, (dx, rot) in enumerate(((0.15, 0), (0.22, 0))):
        box(f"CrateUp{i}", (0.012, 0.004, 0.09), (dx, -0.2515, 0.22), "tape", r, 0)
        for s in (-1, 1): box(f"CrateUpH{i}{s}", (0.04, 0.004, 0.012), (dx + s * 0.012, -0.2515, 0.26), "tape", r, 0, (0, s * rad(-45), 0))
    empty("Label", r, (0, 0, 0.4165))
    return r

def build_alert():
    """A warning triangle that turns and bobs over a stuck case."""
    r = empty("Alert")
    spin = empty("AlertSpin", r)
    bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=0.34, depth=0.05, location=(0, 0, 0.06), rotation=(rad(90), 0, 0))
    done(bpy.context.active_object, "AlertPlate", "red", spin, 0.03)
    bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=0.25, depth=0.06, location=(0, 0, 0.06), rotation=(rad(90), 0, 0))
    done(bpy.context.active_object, "AlertFace", "paper", spin, 0.012)
    for s in (-1, 1):
        box(f"AlertBang{s}", (0.05, 0.012, 0.15), (0, s * 0.031, 0.09), "red", spin, 0.012); cyl(f"AlertDot{s}", 0.03, 0.012, (0, s * 0.031, -0.035), "red", spin, "y", 14)
    cyl("AlertStem", 0.012, 0.22, (0, 0, -0.2), "red", r, verts=8); ball("AlertTip", 0.03, (0, 0, -0.32), "red", r)
    for fr, a in ((1, 0), (121, 360)): kf(spin, fr, rot=(0, 0, rad(a)))
    for fr, z in ((1, 0), (30, 0.06), (60, 0), (90, 0.06), (121, 0)): kf(spin, fr, loc=(0, 0, z))
    return r

# ---------------------------------------------------------------- export + previews
def tree(o):
    out = [o]
    for c in o.children: out += tree(c)
    return out

def linear_cyclic():
    for a in bpy.data.actions:
        try: fcs = a.fcurves
        except Exception: fcs = []
        for fc in fcs:
            for k in fc.keyframe_points: k.interpolation = "BEZIER"

def export(root, fname, anim=True):
    bpy.ops.object.select_all(action="DESELECT")
    for o in tree(root): o.select_set(True)
    bpy.context.view_layer.objects.active = root
    path = os.path.join(OUT, fname + ".glb")
    kw = dict(filepath=path, use_selection=True, export_format="GLB", export_apply=True, export_yup=True)
    if anim: kw.update(export_animations=True, export_animation_mode="SCENE", export_frame_range=True, export_force_sampling=True, export_bake_animation=False, export_optimize_animation_size=True)
    else: kw.update(export_animations=False)
    try: bpy.ops.export_scene.gltf(**kw)
    except TypeError as e:
        LOG.append(f"{fname}: retry without some options ({e})")
        for k in ("export_bake_animation", "export_optimize_animation_size", "export_animation_mode"): kw.pop(k, None)
        bpy.ops.export_scene.gltf(**kw)
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in tree(root):
        if o.type == "MESH":
            me = o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); tris += len(me.loop_triangles); o.evaluated_get(dg).to_mesh_clear()
    LOG.append(f"{fname}: {os.path.getsize(path) // 1024} KB, {len(tree(root))} objects, {tris} triangles")

def render(name, target, cam_loc, ortho, frame=40, res=(1600, 1000)):
    sc = bpy.context.scene
    cam = bpy.data.objects.get("PreviewCam")
    if not cam:
        cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam")); sc.collection.objects.link(cam); cam.data.type = "ORTHO"
    cam.location = cam_loc; cam.data.ortho_scale = ortho
    cam.rotation_euler = (Vector(target) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam; sc.frame_set(frame); sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(OUT, name + ".png")
    try: bpy.ops.render.render(write_still=True); LOG.append(f"render {name} ok")
    except Exception as e: LOG.append(f"render {name} failed: {e!r}")

def main():
    reset(); mats()
    builders = [("belt", build_belt, False), ("s1-upload", st_upload, True), ("s2-read", st_read, True), ("s3-create", st_create, True), ("s4-photos", st_photos, True),
                ("s5-parts", st_parts, True), ("s6-check", st_check, True), ("s7-ready", st_ready, True), ("crate", build_crate, False), ("alert", build_alert, True)]
    roots = {}
    for fname, fn, anim in builders:
        try:
            roots[fname] = fn(); linear_cyclic(); export(roots[fname], fname, anim)
        except Exception:
            LOG.append(f"{fname}: FAILED\n{traceback.format_exc()}")
    # lay the line out for the preview renders
    SP = 5.0
    order = ["s1-upload", "s2-read", "s3-create", "s4-photos", "s5-parts", "s6-check", "s7-ready"]
    for i, k in enumerate(order):
        if k in roots: roots[k].location = (i * SP, 0, 0)
    def dup(p, loc):
        m = {}
        for o in tree(p):
            c = o.copy(); bpy.context.scene.collection.objects.link(c); m[o] = c
        for o, c in m.items():
            if o.parent in m: c.parent = m[o.parent]
        m[p].location = loc
        return m[p]
    if "belt" in roots:
        roots["belt"].location = (-2, 0, 0)
        for i in range(1, 15): dup(roots["belt"], (-2 + 2 * i, 0, 0))
    if "crate" in roots:
        roots["crate"].location = (0, 0, 0.8)
        for x in (5, 10, 9.1, 15, 20, 25): dup(roots["crate"], (x, 0, 0.8))
        for x, y, z in ((30.1, 0.1, 0.28), (29.5, -0.2, 0.28), (30.6, 0.4, 0.28), (30.0, 0.1, 0.69)): dup(roots["crate"], (x, y, z))
    if "alert" in roots: roots["alert"].location = (20, 0, 2.0)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(15, 0, 0)); fl = bpy.context.active_object; fl.name = "PreviewFloor"; fl.data.materials.append(mat("PreviewFloorMat", "#e7ebf0", 0.9))
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sun.data.energy = 3.2; sun.data.angle = 0.25; sun.rotation_euler = (rad(52), 0, rad(-28)); bpy.context.scene.collection.objects.link(sun)
    w = bpy.context.scene.world or bpy.data.worlds.new("World"); bpy.context.scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg: bg.inputs[0].default_value = (0.92, 0.95, 1, 1); bg.inputs[1].default_value = 1.0
    try: bpy.context.scene.view_settings.view_transform = "Standard"
    except Exception: pass
    render("preview-line", (15, 0.4, 1.0), (15 - 12, -30, 20), 36, 40, (2400, 900))
    for i, k in enumerate(order):
        render(f"preview-{k}", (i * SP, 0.5, 1.3), (i * SP - 6, -14, 9.5), 6.4, (40, 56, 80, 40, 90, 50, 40)[i], (1100, 1000))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "factory-line-v2.blend")); LOG.append("saved blend")

try:
    main()
except Exception:
    LOG.append("MAIN FAILED\n" + traceback.format_exc())
open(os.path.join(OUT, "log.txt"), "w").write("\n".join(LOG))
print("\n".join(LOG))
