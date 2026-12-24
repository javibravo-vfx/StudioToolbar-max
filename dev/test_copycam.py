"""Copy Cam checks: the Nuke / After Effects / Max texts rebuild the same camera.
Each test camera projects random world points; the camera read back from the
generated text must land them on the same pixels.
    QT_QPA_PLATFORM=offscreen python dev/test_copycam.py StudioToolbar-max.py
"""
import sys, os, math, random, types, re
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
sys.argv = ['x', SRC, '/dev/null']
code = open(os.path.join(HERE, 'render_toolbar.py')).read()
exec(code.replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
from PySide6 import QtWidgets, QtCore

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)

def rx(a): c, s = math.cos(a), math.sin(a); return [[1,0,0],[0,c,-s],[0,s,c]]
def ry(a): c, s = math.cos(a), math.sin(a); return [[c,0,s],[0,1,0],[-s,0,c]]
def rz(a): c, s = math.cos(a), math.sin(a); return [[c,-s,0],[s,c,0],[0,0,1]]
def mm(A, B): return [[sum(A[i][k]*B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def col(R, j): return tuple(R[i][j] for i in range(3))
def dot(a, b): return sum(x*y for x, y in zip(a, b))
def sub(a, b): return tuple(x-y for x, y in zip(a, b))

W, H, FILM = 1920, 1080, 36.0
MPU = 0.01   # centimeters

def rand_sample(frame, rng):
    R = mm(rz(rng.uniform(-3.1, 3.1)), mm(ry(rng.uniform(-1.2, 1.2)), rx(rng.uniform(0.2, 2.9))))
    return {"frame": frame, "x": col(R, 0), "y": col(R, 1), "z": col(R, 2),
            "pos": tuple(rng.uniform(-800, 800) for _ in range(3)), "hfov": rng.uniform(20, 80)}

def max_project(s, p):
    d = sub(p, s["pos"])
    xc, yc, zc = dot(d, s["x"]), dot(d, s["y"]), -dot(d, s["z"])
    if zc <= 50: return None
    t = math.tan(math.radians(s["hfov"]) / 2)
    return (W/2 + (W/2) * xc / zc / t, H/2 - (W/2) * yc / zc / t)

def pts_in_front(s, rng, n=8):
    out = []
    while len(out) < n:
        p = tuple(rng.uniform(-3000, 3000) for _ in range(3))
        a = max_project(s, p)
        if a and -W < a[0] < 2 * W and -H < a[1] < 2 * H: out.append(p)
    return out

# ── parse helpers ────────────────────────────────────────────────────────────
def nk_knob(txt, knob):
    m = re.search(r"^ %s (.*)$" % knob, txt, re.M).group(1)
    return m
def nk_vals(expr, i, n):
    """value of a knob expression at sample i."""
    expr = expr.strip()
    if expr.startswith("{curve"):
        vals = expr[1:-1].split()[2:]
        return float(vals[i])
    return float(expr)
def nk_vec(txt, knob, i):
    s = nk_knob(txt, knob)[1:-1]
    parts = re.findall(r"\{curve[^}]*\}|[-\d.e]+", s)
    return [nk_vals(p, i, 0) for p in parts]

def ae_block(txt, prop):
    lines = txt.splitlines()
    k = next(i for i, l in enumerate(lines) if l.endswith("\t" + prop))
    rows = []
    for l in lines[k+2:]:
        if not l.strip(): break
        rows.append([float(x) for x in l.strip().split("\t")])
    return rows

rng = random.Random(7)
# 1 — Euler round trip (Nuke ZXY = Ry·Rx·Rz)
ok = True
for _ in range(200):
    a, b, c = rng.uniform(-1.5, 1.5), rng.uniform(-3, 3), rng.uniform(-3, 3)
    R = mm(ry(b), mm(rx(a), rz(c)))
    e = [math.radians(v) for v in stm._euler_zxy(R)]
    R2 = mm(ry(e[1]), mm(rx(e[0]), rz(e[2])))
    ok &= all(abs(R[i][j] - R2[i][j]) < 1e-9 for i in range(3) for j in range(3))
check("Euler ZXY round trip (200 rotations)", ok)

# 2 — Nuke: projection matches
worst = 0.0
for t in range(30):
    samples = [rand_sample(1001 + i, rng) for i in range(3)]
    txt = stm.cam_to_nuke(samples, "CAM_A", FILM, W / H, MPU)
    for i, s in enumerate(samples):
        tr, ro = nk_vec(txt, "translate", i), [math.radians(v) for v in nk_vec(txt, "rotate", i)]
        focal = nk_vals(nk_knob(txt, "focal"), i, 0)
        R = mm(ry(ro[1]), mm(rx(ro[0]), rz(ro[2])))
        for p in pts_in_front(s, rng):
            q = tuple(c * MPU for c in stm._nuke_from_max(p))
            d = sub(q, tr)
            xc, yc, zc = dot(d, col(R, 0)), dot(d, col(R, 1)), -dot(d, col(R, 2))
            sx = W/2 + (W/2) * xc / zc * (2 * focal / FILM)
            sy = H/2 - (W/2) * yc / zc * (2 * focal / FILM)
            a = max_project(s, p)
            worst = max(worst, abs(sx - a[0]), abs(sy - a[1]))
check("Nuke camera projects like the Max camera", worst < 0.01, f"max error {worst:.5f} px")

# 3 — After Effects: one-node camera, R = Rx·Ry·Rz (AE axes), projects the same
worst = 0.0
ok = True
for _ in range(200):
    a_, b_, c_ = rng.uniform(-3, 3), rng.uniform(-1.5, 1.5), rng.uniform(-3, 3)
    R = mm(rx(a_), mm(ry(b_), rz(c_)))
    e = [math.radians(v) for v in stm._euler_ae(R)]
    R2 = mm(rx(e[0]), mm(ry(e[1]), rz(e[2])))
    ok &= all(abs(R[i][j] - R2[i][j]) < 1e-9 for i in range(3) for j in range(3))
check("AE Euler round trip (Rx·Ry·Rz)", ok)
def ae_keys(txt):
    return _json.loads(re.search(r"var ITEMS = (.*);", txt).group(1))[0]["keys"]
import json as _json
for t in range(30):
    samples = [rand_sample(1001 + i, rng) for i in range(3)]
    K = ae_keys(stm.cam_to_ae_jsx(samples, "CAM", 24, W, H, MPU))
    for i, s in enumerate(samples):
        k = K[i]
        p0 = (W/2 + k[1], H/2 + k[2], k[3]); zoom = (W/2) * k[7]
        R = mm(rx(math.radians(k[4])), mm(ry(math.radians(k[5])), rz(math.radians(k[6]))))
        r, d, f = col(R, 0), col(R, 1), col(R, 2)
        kk = MPU * stm.AE_PX_PER_M
        for p in pts_in_front(s, rng):
            q = stm._ae_from_max(p); q = (q[0]*kk + W/2, q[1]*kk + H/2, q[2]*kk)
            v = sub(q, p0)
            sx = W/2 + zoom * dot(v, r) / dot(v, f)
            sy = H/2 + zoom * dot(v, d) / dot(v, f)
            a = max_project(s, p)
            worst = max(worst, abs(sx - a[0]), abs(sy - a[1]))
check("After Effects camera projects like the Max camera", worst < 0.05, f"max error {worst:.5f} px")
jsx = stm.cam_to_ae_jsx(samples, "CAM 1", 24, W, H, MPU)
check("AE script: one-node camera, keys at frames, undo group",
      "NO_AUTO_ORIENT" in jsx and "setValuesAtTimes" in jsx and "beginUndoGroup" in jsx and '"name":"CAM_1"' in jsx
      and [k[0] for k in ae_keys(jsx)] == [1001, 1002, 1003])

# default AE camera: Max front-view camera at y=-26.6667 m → AE default (960,540,-2666.67), zoom 2666.67, no rotation
hf = math.degrees(2 * math.atan((W/2) / 2666.6667))
front = {"frame": 0, "x": (1,0,0), "y": (0,0,1), "z": (0,-1,0), "pos": (0, -2666.6667, 0), "hfov": hf}
k = ae_keys(stm.cam_to_ae_jsx([front, dict(front, frame=1)], "C", 24, W, H, MPU))
check("AE: static camera → one key", len(k) == 1)
k = k[0]
check("AE: front camera = AE default camera", abs(k[1]) < 1e-3 and abs(k[2]) < 1e-3 and abs(k[3]+2666.6667) < 1e-2
      and abs(k[7]*W/2-2666.6667) < 1e-2 and all(abs(x) < 1e-6 for x in k[4:7]), str(k))
down = {"frame": 0, "x": (1,0,0), "y": (0,1,0), "z": (0,0,1), "pos": (0, 0, 500), "hfov": hf}
k = ae_keys(stm.cam_to_ae_jsx([down], "C", 24, W, H, MPU))[0]
check("AE: top-down camera = X Rotation -90", abs(k[4] + 90) < 1e-6 and abs(k[5]) < 1e-6 and abs(k[6]) < 1e-6, str(k))
nk = stm.cam_to_nuke([front], "CAM", FILM, W/H, MPU)
check("Nuke: front camera has no rotation, static values", "rotate {0 0 0}" in nk and "curve" not in nk, nk_knob(nk, "rotate"))

# 3b — Houdini: one line, valid Python, Y-up rows in meters
samples = [rand_sample(1001 + i, rng) for i in range(3)]
hl = stm.cam_to_houdini(samples, "CAM A", FILM, W, H, MPU)
check("Houdini: a single line", "\n" not in hl and hl.startswith("exec("))
HOUD = lambda line: _json.loads(re.search(r"^ITEMS = (.*)$", ast.literal_eval(line[5:line.index(")  # Studio")]), re.M).group(1))
import ast
inner = ast.literal_eval(hl[5:hl.index(")  # Studio Toolbar")])
compile(inner, "houcam", "exec")
import json as _json
D = HOUD(hl)[0]
k0 = D["keys"][0]
exp = [c * MPU for c in stm._nuke_from_max(samples[0]["pos"])]
check("Houdini: code compiles, 3 keys, position in meters Y-up",
      len(D["keys"]) == 3 and all(abs(a - b) < 1e-6 for a, b in zip(k0[1][3], exp)) and D["name"] == "CAM_A")
check("Houdini: focal from FOV", abs(k0[2] - stm._focal_from_hfov(samples[0]["hfov"], FILM)) < 1e-5)
hs = stm.cam_to_houdini([front, dict(front, frame=1)], "C", FILM, W, H, MPU)
check("Houdini: static camera → one key (set, not keyed)", len(HOUD(hs)[0]["keys"]) == 1)

# 4 — Max: rows / fov / static vs animated
samples = [rand_sample(1 + i, rng) for i in range(3)]
mx = stm.cam_to_max(samples, "CAM 01", FILM, MPU, "Studio Toolbar · Send To · CAM 01 · 1-3")
check("Max script header read by Paste Cam", stm.StudioToolbar._camera_source(mx) == "Studio Toolbar")
check("Max script animated keys", mx.count("at time ") == 3 and "with animate on" in mx)
mx1 = stm.cam_to_max(samples[:1], "CAM 01", FILM, MPU, "Studio Toolbar · Send To · CAM 01 · 1")
check("Max script static camera has no keys", "animate" not in mx1 and "c.fov =" in mx1)
check("Max script name sanitised", 'uniqueName "CAM_01_"' in mx)

# 5 — the toolbar: menu, clipboard, status, Alembic guard
class V3:
    def __init__(s, x, y, z): s.x, s.y, s.z = x, y, z
class TM:
    def __init__(s, smp):
        s.row1, s.row2, s.row3 = (V3(*smp[k]) for k in ("x", "y", "z")); s.row4 = V3(*smp["pos"])
CURRENT = {"f": 0}
anim = {f: rand_sample(f, rng) for f in range(10, 15)}
class FreeCam:
    name = "CAM_shot_010"
    fovType = 1
    @property
    def transform(self): return TM(anim[CURRENT["f"]])
    @property
    def fov(self): return anim[CURRENT["f"]]["hfov"]
cam = FreeCam()
import contextlib
@contextlib.contextmanager
def attime(f):
    old = CURRENT["f"]; CURRENT["f"] = int(f); yield; CURRENT["f"] = old
pymxs.attime = attime
rt.camera = "CAMERA"
rt.superClassOf = lambda o: "CAMERA" if isinstance(o, FreeCam) else "GEOMETRY"
rt.classOf = lambda o: "Freecamera"
rt.selection = [cam]
rt.animationRange = types.SimpleNamespace(start=types.SimpleNamespace(frame=10.0), end=types.SimpleNamespace(frame=14.0))
rt.sliderTime = types.SimpleNamespace(frame=12.0)
rt.renderPixelAspect = 1.0
rt.units = types.SimpleNamespace(SystemType="#centimeters", SystemScale=1.0)
rt.frameRate = 25

mgr = stm.StudioToolbar(parent=MAIN)
check("Send To shortcut next to Paste From (default)", list(mgr._sc_buttons)[:2] == ["paste_from", "send_to"])
captured = {}
_Real = QtWidgets.QMenu
class FakeMenu(_Real):
    def exec(self, *a, **k):
        items = []
        for x in self.actions():
            w = x.defaultWidget() if isinstance(x, QtWidgets.QWidgetAction) else None
            if w is not None:
                items.append(" ".join(l.text() for l in w.findChildren(QtWidgets.QLabel) if l.text()) or (w.text() if hasattr(w, "text") else ""))
            elif x.text():
                items.append(x.text())
        captured["items"] = items
        return None
QtWidgets.QMenu = FakeMenu
mgr._open_copy_cam_menu()
check("menu lists the camera and the targets",
      any("SEND TO" in t and "CAM_shot_010" in t for t in captured["items"]) and any(t.startswith("Nuke") for t in captured["items"])
      and any(t.startswith("After Effects") for t in captured["items"]) and any(t.startswith("3ds Max") for t in captured["items"])
      and any(t.startswith("Houdini") for t in captured["items"]),
      str(captured["items"]))
clip = QtWidgets.QApplication.clipboard()
mgr._copy_camera("nuke")
t = clip.text()
check("Nuke text in clipboard", t.startswith("set cut_paste_input") and "Camera2 {" in t and "{curve x10 " in t, t[:80])
check("status says Nuke", "Nuke" in mgr.status_lbl.text(), mgr.status_lbl.text())
import subprocess, tempfile
launched = []
subprocess.Popen = lambda args, **k: launched.append(args)
stm.find_after_effects = lambda: r"C:\AE\AfterFX.exe"
clip.setText("keep")
mgr._copy_camera("ae")
jsx_path = os.path.join(tempfile.gettempdir(), "StudioToolbar_CopyCam.jsx")
check("AE: runs AfterFX.exe -r <script>, clipboard untouched",
      launched == [[r"C:\AE\AfterFX.exe", "-r", jsx_path]] and clip.text() == "keep", str(launched))
K = ae_keys(open(jsx_path, encoding="utf-8").read())
check("AE script: 25 fps, 5 keys", "fps = 25," in open(jsx_path).read() and len(K) == 5)
mgr._copy_camera("houdini")
check("Houdini line in clipboard", clip.text().startswith("exec(") and "Houdini" in mgr.status_lbl.text())
mgr._copy_cam_current_only = True
mgr._copy_camera("max")
t = clip.text()
check("Max text, current frame only (12)", t.startswith("-- Studio Toolbar · Send To · CAM_shot_010 · 12") and "animate" not in t, t[:70])
mgr._copy_cam_current_only = False
executed = []
rt.execute = lambda c: executed.append(c)
mgr._paste_camera_pin()
check("Paste Cam runs a Copy Cam script", executed == [t])

class _Box(QtWidgets.QMessageBox):
    LOG = []
    @staticmethod
    def warning(*a, **k): _Box.LOG.append("warning"); return 0
    @staticmethod
    def critical(*a, **k): _Box.LOG.append("critical"); return 0
QtWidgets.QMessageBox = _Box
clip.setText("keep")
rt.classOf = lambda o: "AlembicCamera"
mgr._copy_camera("nuke")
# Paste From menu: shows what's in the clipboard
clip.setText(mx1 if False else stm.cam_to_max(samples[:1], "CAM 01", FILM, MPU, "Studio Toolbar · Send To · CAM 01 · 1"))
mgr._open_paste_menu()
check("Paste From menu: source, names and the paste item",
      any("PASTE FROM" in t and "Studio Toolbar" in t and "CAM 01" in t for t in captured["items"])
      and any(t.startswith("Paste into the scene") for t in captured["items"]), str(captured["items"][:3]))
clip.setText("hello")
mgr._open_paste_menu()
check("Paste From menu: empty clipboard → no paste item",
      not any(t.startswith("Paste into") for t in captured["items"]) and any("Nothing to paste" in t for t in captured["items"]))
clip.setText("keep")
check("Alembic camera → warning, clipboard untouched", _Box.LOG == ["warning"] and clip.text() == "keep")
rt.classOf = lambda o: "Freecamera"
rt.selection = []
mgr._copy_camera("nuke")
check("no camera → warning", _Box.LOG == ["warning", "warning"] and clip.text() == "keep")

# vertical fov type converts to horizontal
FreeCam.fovType = 2
rt.selection = [cam]
CURRENT["f"] = 10
h, film = mgr._cam_lens(cam)
v = anim[10]["hfov"]
exp = math.degrees(2 * math.atan(math.tan(math.radians(v) / 2) * 1920 / 1080))
check("vertical FOV → horizontal", abs(h - exp) < 1e-9 and film == 36.0)


# 6 — any selection: lights, objects (cards), helpers (nulls), several at once
class Col:
    def __init__(s, r, g, b): s.r, s.g, s.b = r, g, b
class BB:
    def __init__(s, x, y, z): s.x, s.y, s.z = x, y, z
class Node:
    def __init__(s, name, cls, sup, smp, bbox=(0, 0), **props):
        s.name, s._cls, s._sup, s._smp, s._bbox = name, cls, sup, smp, bbox
        for k, v in props.items(): setattr(s, k, v)
    @property
    def transform(s): return TM(s._smp[CURRENT["f"]])
def sc_sample(f, sc):
    d = dict(anim[f]); d["x"] = tuple(c * sc[0] for c in d["x"]); d["y"] = tuple(c * sc[1] for c in d["y"]); d["z"] = tuple(c * sc[2] for c in d["z"]); return d
spot = Node("Spot01", "TargetSpot", "LIGHT", {f: anim[f] for f in anim}, rgb=Col(255, 128, 0), multiplier=2.0, falloff=40.0, hotspot=30.0)
omni = Node("Omni01", "Omnilight", "LIGHT", {f: anim[10] for f in anim}, rgb=Col(255, 255, 255), multiplier=1.0)
plane = Node("Plane01", "Plane", "GEOMETRY", {f: sc_sample(f, (2, 3, 1)) for f in anim}, bbox=(200, 100))
dummy = Node("Point01", "Point", "HELPER", {f: anim[f] for f in anim})
tgt = Node("Spot01.Target", "Targetobject", "HELPER", {f: anim[f] for f in anim})
rt.light = "LIGHT"
rt.superClassOf = lambda o: "CAMERA" if isinstance(o, FreeCam) else getattr(o, "_sup", "GEOMETRY")
rt.classOf = lambda o: "Freecamera" if isinstance(o, FreeCam) else o._cls
rt.nodeGetBoundingBox = lambda o, tm: [BB(-o._bbox[0] / 2, -o._bbox[1] / 2, 0), BB(o._bbox[0] / 2, o._bbox[1] / 2, 0)]
FreeCam.fovType = 1
rt.selection = [cam, spot, omni, plane, dummy, tgt]
sel = mgr._copy_selection()
check("kinds: camera, spot light, omni, card, null; target skipped",
      [k for _, k in sel] == ["camera", "light", "light", "card", "null"], str([k for _, k in sel]))
mgr._open_copy_cam_menu()
check("menu header counts the kinds", any("1 camera" in t and "2 lights" in t and "1 card" in t and "1 null" in t for t in captured["items"]),
      str(captured["items"][:1]))
mgr._copy_camera("nuke")
nk = clip.text()
check("Nuke: Camera2 + 2 Light2 + Card2 + Axis2",
      nk.count("Camera2 {") == 1 and nk.count("Light2 {") == 2 and nk.count("Card2 {") == 1 and nk.count("Axis2 {") == 1)
check("Nuke: spot light type, cone, color", "light_type spot" in nk and "cone_angle 40" in nk and "cone_penumbra_angle -10" in nk
      and "color {1 0.501961 0}" in nk and "intensity 2" in nk)
check("Nuke: omni is a point light, static", "light_type point" in nk)
blk = nk[nk.index("Card2 {"):]
check("Nuke: card 2 m × 3 m scaled by object scale (2×1 m local · 2,3)", "scaling {4 3 1}" in blk, blk[:300])
mgr._copy_camera("ae")
js = open(jsx_path, encoding="utf-8").read()
IT = _json.loads(re.search(r"var ITEMS = (.*);", js).group(1))
check("AE: 5 layers, solid 200×100 px, light spot", [d["kind"] for d in IT] == ["camera", "light", "light", "card", "null"]
      and IT[3]["w"] == 200 and IT[3]["h"] == 100 and IT[1]["ltype"] == "spot")
k = IT[1]["keys"][0]
check("AE light: color, intensity 200 %, cone 40, feather 25 %", k[7:13] == [1.0, 0.50196, 0.0, 200.0, 40.0, 25.0], str(k[7:]))
check("AE solid scale 200 % / 300 %", IT[3]["keys"][0][7:10] == [200.0, 300.0, 100.0], str(IT[3]["keys"][0][7:]))
mgr._copy_camera("houdini")
H_ = HOUD(clip.text())
check("Houdini: cam, hlight ×2, null ×2 with types", [d["kind"] for d in H_] == ["camera", "light", "light", "card", "null"]
      and H_[1]["set"]["coneenable"] == 1 and H_[3]["keys"][0][2:] == [4.0, 3.0, 1.0])
mgr._copy_camera("max")
mx = clip.text()
check("Max: 1 camera + 4 Point helpers, Paste Cam reads it", mx.count("Freecamera") == 1 and mx.count("Point name:") == 4
      and stm.StudioToolbar._camera_source(mx) == "Studio Toolbar")
open("/tmp/multi.jsx", "w").write(js)

# Physical camera framing: Autodesk's default FOV (36 mm film, 40 mm, target at 196.85 in, breathing 1) is 48.112
class Phys: pass
def phys(**k):
    c = Phys()
    c.__dict__.update(dict(film_width_mm=36.0, focal_length_mm=40.0, specify_fov=False, zoom_factor=1.0, lens_breathing_amount=1.0,
                           specify_focus=0, targeted=False, target_distance=500.0, focus_distance=127.0), **k)
    return mgr._cam_lens(c)[0]
plain = lambda f: math.degrees(2 * math.atan(18.0 / f))
check("Physical: Lens Breathing gives Autodesk's 48.112", abs(phys() - 48.112) < 5e-4, "%.4f" % phys())
check("Physical: breathing 0 = the plain focal", abs(phys(lens_breathing_amount=0.0) - plain(40)) < 1e-9)
check("Physical: Zoom 2 = twice the focal", abs(phys(lens_breathing_amount=0.0, zoom_factor=2.0) - plain(80)) < 1e-9)
check("Physical: custom focus distance", phys(specify_focus=1) < phys())
P = lambda x: types.SimpleNamespace(row4=types.SimpleNamespace(x=x, y=0.0, z=0.0))
check("Physical: targeted, distance to the target", abs(phys(targeted=True, transform=P(0.0), target=types.SimpleNamespace(transform=P(127.0))) - phys(specify_focus=1)) < 1e-9)

# lens shift: Max moves the picture right / up (+); Nuke and Houdini move the window, so the sign flips
c = Phys(); c.film_width_mm, c.horizontal_shift, c.vertical_shift = 36.0, 10.0, 5.0
check("shift: % of the film width", mgr._cam_shift(c) == (0.1, 0.05))
v = Phys(); v.film_width, v.focal_length, v.horizontal_offset, v.vertical_offset, v.horizontal_shift = 36.0, 40.0, 0.25, 0.1, 0.9
asp = mgr._image_aspect()[0]
check("shift: V-Ray Shift = *_offset, both in frame widths, + = right / up; Tilt ignored", mgr._cam_shift(v) == (0.25, 0.1), str(mgr._cam_shift(v)))
nv = stm.cam_to_nuke([dict(rand_sample(1, random.Random(5)), shift=(0.25, 0.1))], "V", FILM, 16 / 9, MPU)
check("shift, Nuke: 2 = the frame width on both axes", " win_translate {-0.5 -0.2}" in nv, [l for l in nv.splitlines() if "win_" in l])
s_ = dict(rand_sample(1, random.Random(5)), shift=mgr._cam_shift(c))
t_ = stm.cam_to_nuke([s_], "CAM_shift", FILM, W / H, MPU)
check("shift, Nuke: win_translate to the other side", " win_translate {-0.2 -0.1}" in t_, t_)
k_ = HOUD(stm.cam_to_houdini([s_], "CAM_shift", FILM, W, H, MPU))[0]
check("shift, Houdini: winx / winy", k_["extra"] == ["focal", "winx", "winy"] and abs(k_["keys"][0][3] + 0.1) < 1e-6
      and abs(k_["keys"][0][4] + 0.05 * W / H) < 1e-6, str(k_["keys"][0][2:]))
check("no shift: no win_translate", "win_translate" not in stm.cam_to_nuke([rand_sample(1, random.Random(5))], "C", FILM, W / H, MPU))

# the toolbar's Overscan: the shift keeps its offset in mm
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "overscan", "ui.py"), encoding="utf-8").read()
_ns = {"math": math}
exec(compile(ast.Module([n for n in ast.parse(_src).body if getattr(n, "name", "") == "overscan_camera"], []), "ui", "exec"), _ns)

class _VR:                                             # V-Ray 7: *_offset and *_shift are the same parameter
    film_width, focal_length, specify_fov, fov, h, v_ = 23.76, 23.1, False, 54.4, 0.25, 0.1
    horizontal_offset = property(lambda o: o.h, lambda o, x: setattr(o, "h", x))
    horizontal_shift = horizontal_offset
    vertical_offset = property(lambda o: o.v_, lambda o, x: setattr(o, "v_", x))
    vertical_shift = vertical_offset
o_ = _VR(); _ns["overscan_camera"](o_, 1.5)
check("Overscan, V-Ray: shift divided once", abs(o_.h - 0.25 / 1.5) < 1e-9 and abs(o_.v_ - 0.1 / 1.5) < 1e-9 and abs(o_.film_width - 35.64) < 1e-9, (o_.h, o_.v_))
o_ = types.SimpleNamespace(film_width=23.76, focal_length=23.1, horizontal_offset=0.25, vertical_offset=0.1, horizontal_shift=0.3, vertical_shift=0.2)
_ns["overscan_camera"](o_, 1.5)
check("Overscan, V-Ray with a separate Tilt: only the shift", abs(o_.horizontal_offset - 0.25 / 1.5) < 1e-9 and (o_.horizontal_shift, o_.vertical_shift) == (0.3, 0.2))
o_ = types.SimpleNamespace(film_width_mm=36.0, horizontal_shift=25.0, vertical_shift=5.0)
_ns["overscan_camera"](o_, 1.5)
check("Overscan, Physical: shift divided", abs(o_.horizontal_shift - 25 / 1.5) < 1e-9 and abs(o_.vertical_shift - 5 / 1.5) < 1e-9)

print("\n%d failures" % len(fails), fails)
