# Autopilotclaim factory line, kit v3: the things on the line are the real things.
#   exec(open('/Users/chunhee/apc-3d-scene/build_kit_v3.py').read())
# Builds on build_kit_v2.py (same folder): one case is now a CAR with its number plate, the worker is a Mac mini with its screen,
# every station has a screen the page draws on (objects named Cv*), the user stands at a laptop / phone, the parts are car parts.
import bpy, math, os, traceback
HERE = "/Users/chunhee/apc-3d-scene"
_src = open(os.path.join(HERE, "build_kit_v2.py")).read().split("\ntry:\n    main()")[0]
for a, b in (
    ('P(80, A_B, 1.35, 1.32, True); P(84, A_B, 1.35, 1.32, False)', 'P(80, A_B, 1.35, 1.68, True); P(84, A_B, 1.35, 1.68, False)'),
    ('figure("S4Person", r, (-0.2, -1.78, 0), rad(90))', 'figure("S4Person", r, (-0.2, -1.78, 0), rad(90), False)'),
    ('cyl("S5Gear", 0.13, 0.05, (0, 0, 0), "steel", part, verts=10, bevel=0.008); cyl("S5GearHub", 0.06, 0.07, (0, 0, 0), "blue", part, verts=14)',
     'cyl("S5Tyre", 0.14, 0.1, (0, 0, 0), "rubber", part, verts=28, bevel=0.03); cyl("S5Rim", 0.085, 0.104, (0, 0, 0), "alu", part, verts=20); cyl("S5RimHub", 0.03, 0.11, (0, 0, 0), "dark", part, verts=10)'),
    ('for i in range(10): box(f"S5Tooth{i}"', 'for i in range(0): box(f"S5Tooth{i}"'),
    ('for y in (-0.5, 0, 0.5): box(f"S7Runner{y}"', 'for y in (): box(f"S7Runner{y}"'),
    ('for i in range(6): box(f"S7Slat{i}"', 'for i in range(0): box(f"S7Slat{i}"'),
    ('"vest" if vest else "white"', '"vest" if vest else "shirt"'),
    ('    cyl(prefix + "Helmet", 0.125,', '    if vest: cyl(prefix + "Helmet", 0.125,'),
    ('empty("Stack", r, (0.1, 0.1, 0.275))', 'empty("Stack", r, (0.0, 0.25, 0.135))'),
):
    if a not in _src: raise RuntimeError("v2 changed, patch not found: " + a[:50])
    _src = _src.replace(a, b)
exec(_src)
OUT = os.path.join(HERE, "v3"); os.makedirs(OUT, exist_ok=True)
LOG.clear()

def mats3():
    M.update(
        paint=mat("CarPaint", "#e9ecf0", 0.28, 0.35), carglass=mat("CarGlass", "#18222d", 0.08, 0.2), headlamp=mat("HeadLamp", "#ffffff", 0.2, 0, "#fff6d8", 3),
        taillamp=mat("TailLamp", "#b3211a", 0.3, 0, "#ff2a1c", 1.2), blinker=mat("Indicator", "#b36a00", 0.3), macalu=mat("MacAlu", "#e4e6ea", 0.22, 1.0),
        macdark=mat("MacDark", "#2a2d33", 0.5, 0.3), led=mat("WorkerLed", "#0d4526", 0.3), pdf=mat("PdfRed", "#e5352b", 0.5), shirt=mat("Shirt", "#0071e3", 0.6),
    )

def display(prefix, r, loc, w, h, cv, rotz=-30, tilt=-8, stand=True, body="dark"):
    """A screen on a floor stand. The page draws on the plane named `cv` (see screens in scene.ts)."""
    x, y, z = loc
    if stand:
        cyl(prefix + "Foot", 0.2, 0.03, (x, y, 0.015), "dark", r, verts=24, bevel=0.008)
        cyl(prefix + "Pole", 0.03, z - 0.02, (x, y, (z - 0.02) / 2), "alu", r, verts=14)
    e = empty(prefix, r, (x, y, z), (rad(tilt), 0, rad(rotz)))
    box(prefix + "Body", (w + 0.07, 0.05, h + 0.07), (0, 0, 0), body, e, 0.02)
    box(prefix + "Back", (w * 0.4, 0.06, h * 0.4), (0, 0.04, 0), "dark", e, 0.02)
    plane(cv, w, h, (0, -0.027, 0), "screen", e, (rad(90), 0, 0))
    return e

# ---------------------------------------------------------------- one case = one car, with its number plate over the roof
def build_car():
    r = empty("Car")
    box("CarSkid", (0.94, 0.5, 0.02), (0, 0, 0.01), "steel", r, 0.004)
    for s in (-1, 1): box(f"CarSkidEdge{s}", (0.94, 0.03, 0.024), (0, s * 0.235, 0.012), "hazard", r, 0.004)
    g = empty("CarBody", r, (0, 0, 0.02))
    box("CarLower", (0.86, 0.4, 0.15), (0, 0, 0.155), "paint", g, 0.05)
    box("CarSill", (0.6, 0.405, 0.03), (0, 0, 0.085), "dark", g, 0.008)
    box("CarCabin", (0.46, 0.36, 0.15), (-0.05, 0, 0.285), "paint", g, 0.055)
    box("CarSideGlass", (0.34, 0.366, 0.08), (-0.05, 0, 0.295), "carglass", g, 0.02)
    box("CarEndGlass", (0.468, 0.29, 0.08), (-0.05, 0, 0.295), "carglass", g, 0.02)
    box("CarPillar", (0.03, 0.368, 0.085), (-0.05, 0, 0.295), "paint", g, 0.004)
    box("CarRoof", (0.3, 0.3, 0.012), (-0.05, 0, 0.362), "paint", g, 0.005)
    for sx, n in ((1, "F"), (-1, "R")):
        box(f"CarBumper{n}", (0.04, 0.39, 0.05), (sx * 0.418, 0, 0.105), "dark", g, 0.015)
        for sy in (-1, 1):
            box(f"CarLamp{n}{sy}", (0.014, 0.085, 0.036), (sx * 0.428, sy * 0.135, 0.19), "headlamp" if sx > 0 else "taillamp", g, 0.006)
            box(f"CarBlink{n}{sy}", (0.016, 0.03, 0.03), (sx * 0.422, sy * 0.187, 0.19), "blinker", g, 0.006)
            w = empty(f"CarWheel{n}{sy}", g, (sx * 0.27, sy * 0.185, 0.075))
            cyl(f"CarTyre{n}{sy}", 0.078, 0.07, (0, 0, 0), "rubber", w, "y", 22, 0.015)
            cyl(f"CarRim{n}{sy}", 0.046, 0.074, (0, 0, 0), "alu", w, "y", 14)
            cyl(f"CarArch{n}{sy}", 0.095, 0.02, (sx * 0.27, sy * 0.192, 0.085), "dark", g, "y", 22)
    box("CarGrille", (0.014, 0.17, 0.03), (0.428, 0, 0.15), "dark", g, 0.004)
    box("CarPlateR", (0.01, 0.12, 0.035), (-0.432, 0, 0.15), "paper", g, 0.002)
    for sy in (-1, 1):
        box(f"CarMirror{sy}", (0.035, 0.03, 0.025), (0.13, sy * 0.21, 0.245), "paint", g, 0.008)
        for x in (-0.05, 0.17, -0.27): box(f"CarSeam{sy}{x}", (0.004, 0.004, 0.11), (x, sy * 0.2005, 0.165), "dark", g, 0)
        for x in (0.1, -0.12): box(f"CarHandle{sy}{x}", (0.04, 0.006, 0.01), (x, sy * 0.201, 0.215), "dark", g, 0.002)
    cyl("CarAerial", 0.005, 0.21, (0, 0, 0.47), "steel", r, verts=6)
    empty("Label", r, (0, 0, 0.66))
    return r

# ---------------------------------------------------------------- the worker: a Mac mini with its screen
def build_worker():
    r = empty("Worker")
    box("WkFloor", (3.2, 2.2, 0.012), (0, 0, 0.006), "dark", r, 0)
    for i in range(13): box(f"WkHz{i}", (0.2, 0.06, 0.004), (-1.5 + i * 0.25, 1.06, 0.014), "hazard", r, 0, (0, 0, rad(45)))
    box("WkPlinth", (1.5, 1.5, 0.62), (-0.7, 0, 0.31), "white", r, 0.05)
    box("WkPlinthBase", (1.56, 1.56, 0.08), (-0.7, 0, 0.04), "dark", r, 0.01)
    box("WkPlinthBand", (1.52, 1.52, 0.04), (-0.7, 0, 0.5), "blue", r, 0.006)
    m = empty("MacMini", r, (-0.7, 0, 0.62))
    cyl("MacFoot", 0.42, 0.05, (0, 0, 0.025), "macdark", m, verts=48)
    body = box("MacBody", (1.12, 1.12, 0.3), (0, 0, 0.2), "macalu", m, 0)
    md = body.modifiers.new("Bevel", "BEVEL"); md.width = 0.15; md.segments = 8; md.limit_method = "ANGLE"; md.angle_limit = rad(40)
    for p in body.data.polygons: p.use_smooth = True
    cyl("MacTopRing", 0.2, 0.004, (0, 0, 0.351), "alu", m, verts=40)
    for i, x in enumerate((-0.2, -0.08)): box(f"MacUsb{i}", (0.07, 0.01, 0.024), (x, -0.561, 0.2), "macdark", m, 0.008)
    cyl("MacJack", 0.017, 0.01, (0.06, -0.561, 0.2), "macdark", m, "y", 14)
    cyl("WorkerLed", 0.014, 0.012, (0.36, -0.561, 0.2), "led", m, "y", 14)
    for i in range(7): box(f"MacVent{i}", (0.05, 0.01, 0.012), (-0.3 + i * 0.1, 0.561, 0.12), "macdark", m, 0.003)
    for i, x in enumerate((-0.3, -0.18, -0.06, 0.2)): box(f"MacPort{i}", (0.07, 0.01, 0.03), (x, 0.561, 0.2), "macdark", m, 0.008)
    # a ring of light that turns under the glass plate while it works
    halo = empty("WkHalo", r, (-0.7, 0, 0.64))
    torus("WkHaloRing", 0.62, 0.012, (0, 0, 0), "e_blue", halo)
    for i in range(3): ball(f"WkHaloBead{i}", 0.035, (0.62 * math.cos(i * 2.094), 0.62 * math.sin(i * 2.094), 0), "e_blue", halo)
    for fr, a in ((1, 0), (121, 120)): kf(halo, fr, rot=(0, 0, rad(a)))
    # cables out of the back, into the floor duct
    for i, x in enumerate((-0.9, -0.74, -0.58)):
        cyl(f"WkCable{i}", 0.016, 0.34, (x, 0.74, 0.86), "rubber", r, "y", 10)
        cyl(f"WkCableDrop{i}", 0.016, 0.86, (x, 0.9, 0.43), "rubber", r, verts=10)
    box("WkDuct", (3.0, 0.16, 0.05), (0, 0.93, 0.025), "steel", r, 0.01)
    # its screen: the browser it drives
    display("WkScreen", r, (0.85, 0.1, 1.5), 1.5, 0.94, "CvWorker", rotz=-24, tilt=-6)
    box("WkDesk", (1.2, 0.5, 0.05), (0.85, -0.25, 0.7), "white", r, 0.015)
    for x in (0.32, 1.38): box(f"WkDeskLeg{x}", (0.05, 0.44, 0.68), (x, -0.25, 0.34), "grey", r, 0.01)
    box("WkKeys", (0.5, 0.16, 0.016), (0.8, -0.3, 0.733), "macalu", r, 0.006)
    box("WkPad", (0.18, 0.14, 0.008), (1.22, -0.3, 0.729), "macalu", r, 0.004)
    empty("Tag", r, (-0.7, 0, 1.55))
    return r

# ---------------------------------------------------------------- what v3 adds to each station
def _wrap(fn, extra):
    def go():
        r = fn(); extra(r); return r
    return go

def x_upload(r):
    # the user at a laptop: files fly from the screen up into the hopper
    box("S1UDesk", (1.0, 0.55, 0.05), (-0.75, -1.55, 0.95), "white", r, 0.015)
    for x in (-1.2, -0.3): box(f"S1UDeskLeg{x}", (0.05, 0.5, 0.93), (x, -1.55, 0.465), "grey", r, 0.01)
    box("S1ULapBase", (0.62, 0.42, 0.025), (-0.75, -1.58, 0.99), "macalu", r, 0.01)
    box("S1ULapKeys", (0.5, 0.2, 0.004), (-0.75, -1.53, 1.004), "macdark", r, 0)
    lid = empty("S1ULid", r, (-0.75, -1.37, 1.0), (rad(-14), 0, 0))
    box("S1ULidBody", (0.62, 0.02, 0.42), (0, 0, 0.21), "macalu", lid, 0.01)
    plane("S1ULidFace", 0.57, 0.37, (0, -0.011, 0.215), "e_blue", lid, (rad(90), 0, 0))
    display("S1Web", r, (0.55, -1.6, 1.6), 1.15, 0.747, "CvUpload")
    ph = empty("S1UPhone", r, (-0.22, -1.62, 1.07), (rad(-20), 0, rad(-14)))
    box("S1UPhoneBody", (0.11, 0.014, 0.21), (0, 0, 0), "dark", ph, 0.01); plane("S1UPhoneFace", 0.095, 0.19, (0, -0.008, 0), "e_blue", ph, (rad(90), 0, 0))
    box("S1UMat", (1.0, 0.7, 0.015), (-0.75, -2.15, 0.008), "rubber", r, 0.004)
    g, head, arms = figure("S1User", r, (-0.75, -2.15, 0), rad(90), False)
    for (a, f), s in zip(arms, (-1, 1)):
        for fr in (1, 31, 61, 91, 121):
            w = math.sin(fr / 120 * 2 * math.pi * 2 + s)
            kf(a, fr, rot=(0, rad(-42 + 4 * w), 0)); kf(f, fr, rot=(0, rad(-58 - 8 * w), 0))
    for fr, a in ((1, 0), (40, 6), (80, -5), (121, 0)): kf(head, fr, rot=(rad(-6), 0, rad(a)))
    for i in range(3):
        fl = empty(f"S1UFile{i}", r)
        box(f"S1UFilePage{i}", (0.22, 0.012, 0.29), (0, 0, 0), "paper", fl, 0.004)
        box(f"S1UFileBand{i}", (0.22, 0.014, 0.07), (0, 0, -0.09), "pdf" if i != 1 else "blue", fl, 0.003)
        for k in range(3): box(f"S1UFileLine{i}{k}", (0.15, 0.014, 0.012), (-0.02, 0, 0.1 - k * 0.04), "grey", fl, 0)
        t0 = 1 + i * 40
        a, b, c, d = (-0.75, -1.4, 1.35), (-0.5, -0.4, 2.7), (-0.15, 1.0, 3.5), (0, 1.62, 3.05)
        if t0 > 1: kf(fl, 1, loc=a, scale=0.01)
        kf(fl, t0, loc=a, rot=(0, 0, 0), scale=0.01); kf(fl, t0 + 6, loc=(a[0], a[1], a[2] + 0.25), scale=1)
        kf(fl, t0 + 18, loc=b, rot=(rad(-25), 0, rad(20))); kf(fl, t0 + 30, loc=c, rot=(rad(-70), 0, rad(-10)), scale=1)
        kf(fl, t0 + 38, loc=d, rot=(rad(-90), 0, 0), scale=0.3); kf(fl, t0 + 40, loc=d, scale=0.01)
        kf(fl, 121, loc=a if t0 > 1 else d, scale=0.01)

def x_read(r):
    # the roof screen: the documents being read, field by field
    for x in (-0.55, 0.55): box(f"S2SignPost{x}", (0.05, 0.05, 0.5), (x, -0.55, 2.4), "alu", r, 0.006)
    display("S2Sign", r, (0, -0.6, 3.05), 1.5, 0.9, "CvRead", rotz=-18, tilt=-6, stand=False)

def x_create(r):
    display("S3Web", r, (0.75, -1.45, 1.55), 1.15, 0.72, "CvMerimen")

def x_photos(r):
    # a big phone beside the user: the photo naming page
    cyl("S4PhFoot", 0.2, 0.03, (0.95, -1.55, 0.015), "dark", r, verts=24, bevel=0.008)
    cyl("S4PhPole", 0.03, 0.8, (0.95, -1.55, 0.4), "alu", r, verts=14)
    e = empty("S4Phone", r, (0.95, -1.55, 1.42), (rad(-8), 0, rad(-30)))
    box("S4PhoneBody", (0.62, 0.05, 1.2), (0, 0, 0), "dark", e, 0.05)
    box("S4PhoneBtn", (0.012, 0.03, 0.14), (0.316, 0, 0.25), "steel", e, 0.004)
    plane("CvPhotos", 0.56, 1.13, (0, -0.027, 0), "screen", e, (rad(90), 0, 0))

def x_parts(r):
    display("S5Web", r, (-0.7, -1.5, 1.55), 1.15, 0.72, "CvParts")
    # car parts waiting by the rack: a door, a bumper, tyres
    d = empty("S5Door", r, (1.38, 1.6, 0.36), (rad(-12), 0, rad(90)))
    box("S5DoorSkin", (0.62, 0.035, 0.42), (0, 0, 0), "blue", d, 0.03); box("S5DoorGlass", (0.5, 0.02, 0.26), (0.02, 0, 0.33), "carglass", d, 0.03)
    box("S5DoorFrame", (0.56, 0.03, 0.3), (0.02, 0.012, 0.33), "blue", d, 0.02); box("S5DoorHandle", (0.1, 0.045, 0.025), (-0.18, 0, 0.1), "dark", d, 0.006)
    for i in range(3): cyl(f"S5TyreStack{i}", 0.2, 0.13, (1.4, 0.75, 0.07 + i * 0.135), "rubber", r, verts=28, bevel=0.04); cyl(f"S5TyreRim{i}", 0.11, 0.134, (1.4, 0.75, 0.07 + i * 0.135), "alu", r, verts=20)
    box("S5Bumper", (1.1, 0.12, 0.16), (0, 2.25, 0.3), "red", r, 0.05, (rad(15), 0, 0)); box("S5BumperGrille", (0.5, 0.02, 0.05), (0, 2.185, 0.3), "dark", r, 0.006, (rad(15), 0, 0))

def x_check(r):
    display("S6Web", r, (0.75, -1.45, 1.55), 1.15, 0.72, "CvCheck")

def x_ready(r):
    # parking bays for finished cases, and the screen with the button a person presses
    for y in (1.0, 0.5, 0.0, -0.5): box(f"S7Bay{y}", (2.1, 0.03, 0.004), (0, y, 0.137), "paper", r, 0)
    box("S7BayMid", (0.03, 1.5, 0.004), (0, 0.25, 0.137), "paper", r, 0)
    display("S7Web", r, (0.5, -1.55, 1.5), 1.05, 0.66, "CvSubmit", rotz=-30)

# ---------------------------------------------------------------- build, export, preview
def main3():
    reset(); mats(); mats3()
    builders = [("belt", build_belt, False), ("s1-upload", _wrap(st_upload, x_upload), True), ("s2-read", _wrap(st_read, x_read), True),
                ("s3-create", _wrap(st_create, x_create), True), ("s4-photos", _wrap(st_photos, x_photos), True), ("s5-parts", _wrap(st_parts, x_parts), True),
                ("s6-check", _wrap(st_check, x_check), True), ("s7-ready", _wrap(st_ready, x_ready), True), ("car", build_car, False),
                ("worker", build_worker, True), ("alert", build_alert, True)]
    roots = {}
    for fname, fn, anim in builders:
        try:
            roots[fname] = fn(); linear_cyclic(); export(roots[fname], fname, anim)
        except Exception:
            LOG.append(f"{fname}: FAILED\n" + traceback.format_exc())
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
    if "car" in roots:
        roots["car"].location = (0, 0, 0.8)
        for x in (5, 10, 9.0, 15, 20, 25): dup(roots["car"], (x, 0, 0.8))
        for x, y in ((29.5, 0.75), (30.5, 0.75), (29.5, 0.25)): dup(roots["car"], (x, y, 0.135))
    if "worker" in roots: roots["worker"].location = (17.5, -4.4, 0)
    if "alert" in roots: roots["alert"].location = (20, 0, 2.0)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(15, 0, 0)); fl = bpy.context.active_object; fl.name = "PreviewFloor"; fl.data.materials.append(mat("PreviewFloorMat", "#9aa3ad", 0.9))
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sun.data.energy = 2.2; sun.data.angle = 0.25; sun.rotation_euler = (rad(52), 0, rad(-28)); bpy.context.scene.collection.objects.link(sun)
    w = bpy.context.scene.world or bpy.data.worlds.new("World"); bpy.context.scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg: bg.inputs[0].default_value = (0.92, 0.95, 1, 1); bg.inputs[1].default_value = 0.6
    try: bpy.context.scene.view_settings.view_transform = "Standard"
    except Exception: pass
    render("preview-line", (15, -0.6, 1.0), (15 - 14, -30, 20), 37, 40, (2400, 1000))
    render("preview-worker", (17.5, -4.4, 0.9), (17.5 - 6, -4.4 - 9, 8), 5.2, 40, (1100, 900))
    render("preview-car", (5, 0, 1.0), (5 - 2.4, -3.4, 3.4), 1.9, 40, (1100, 900))
    render("preview-s1-upload", (0, -0.2, 1.5), (-6, -14, 9.5), 7.0, 30, (1100, 1000))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "factory-line-v3.blend")); LOG.append("saved blend")

try:
    main3()
except Exception:
    LOG.append("MAIN FAILED\n" + traceback.format_exc())
open(os.path.join(OUT, "log.txt"), "w").write("\n".join(LOG))
print("\n".join(LOG))
