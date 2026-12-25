"""Camera Monitor, Cache Rig and Preflight: their numbers, versions on a fake disk, and their windows.
    QT_QPA_PLATFORM=offscreen python dev/test_previz_tools.py StudioToolbar-max.py [out_prefix]
"""
import sys, os, tempfile, types, struct, math
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
PREFIX = sys.argv[2] if len(sys.argv) > 2 else None
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))
    if not cond: fails.append(name)
near = lambda a, b, e=1e-3: abs(a - b) < e
def grab(w, name):
    if PREFIX:
        app.processEvents(); w.adjustSize() if name not in ("cacherig", "monitor_window") else None; app.processEvents(); w.grab().save(f"{PREFIX}{name}.png")
def touch(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)

# ── angles, speed, drift, timecode ──
def cam_axes(pan, tilt, roll):
    """right, up, back of a camera with those angles (the inverse of cm_angles, built apart)."""
    p, t, r = (math.radians(v) for v in (pan, tilt, roll))
    f = (math.sin(p) * math.cos(t), math.cos(p) * math.cos(t), math.sin(t))
    R0 = (math.cos(p), -math.sin(p), 0.0)
    U0 = (R0[1] * f[2] - R0[2] * f[1], R0[2] * f[0] - R0[0] * f[2], R0[0] * f[1] - R0[1] * f[0])
    R = tuple(math.cos(r) * a - math.sin(r) * b for a, b in zip(R0, U0))
    U = tuple(math.sin(r) * a + math.cos(r) * b for a, b in zip(R0, U0))
    return R, U, tuple(-c for c in f)
for a in ((0, 0, 0), (90, 0, 0), (215, -12.5, 4), (30, 40, -20), (300, -60, 10)):
    got = stm.cm_angles(*cam_axes(*a))
    check(f"angles {a}", all(near(g, w) for g, w in zip(got, a)), str(got))
check("roll + = its right side goes down", cam_axes(0, 0, 10)[0][2] < 0)
check("speed: 1 m per frame at 24 fps = 86.4 km/h", near(stm.cm_speed((0, 0, 0), (200, 0, 0), 2, 24, 0.01), 86.4))
check("drift: nose north, going east = 90 right", near(stm.cm_drift((0, 0, 0), (1, 0, 0), (0, 1, 0), 50), 90))
check("drift: nose north, going north-west = 45 left", near(stm.cm_drift((0, 0, 0), (-1, 1, 0), (0, 1, 0), 50), -45))
check("drift: still = none", stm.cm_drift((0, 0, 0), (0, 0, 0), (0, 1, 0), 0) is None)
check("timecode", stm.cm_timecode(1001, 24) == "00:00:41:17" and stm.cm_timecode(86400 * 1, 24) == "01:00:00:00", stm.cm_timecode(1001, 24))
check("frame fits", stm.cm_fit(1000, 1000, 2.0) == (0, 250, 1000, 500) and stm.cm_fit(2000, 500, 1.0) == (750, 0, 500, 500))
check("dial scale", [stm.cm_dial_max(v) for v in (0, 57, 58, 110, 500)] == [60, 60, 120, 120, 600])

# ── the monitor over a fake scene ──
P3 = lambda *v: types.SimpleNamespace(x=v[0], y=v[1], z=v[2])
clock = {"t": 1040.0}
class Node:
    def __init__(self, name, handle, tm, cls="Physical_Camera", **k):
        self.name, self.inode, self._tm, self.cls = name, types.SimpleNamespace(handle=handle), tm, cls
        self.__dict__.update(k)
    @property
    def transform(self):
        r, u, b, p = self._tm(clock["t"])
        return types.SimpleNamespace(row1=P3(*r), row2=P3(*u), row3=P3(*b), row4=P3(*p))
@contextlib.contextmanager
def attime(t):
    old, clock["t"] = clock["t"], float(t)
    try: yield
    finally: clock["t"] = old
pymxs.attime = attime
cam = Node("CAM_2500", 7, lambda t: cam_axes(312.4, -4.2, 2.6) + ((0.0, 0.0, 145.0),), film_width_mm=27.99, focal_length_mm=35.0,
           specify_fov=False, f_number=2.8, iso=800, shutter_length_seconds=0.5 / 24, specify_focus=True, focus_distance=820.0,
           white_balance_type=1, white_balance_kelvin=4300)
car = Node("CTRL_body", 9, lambda t: ((math.cos(.6), math.sin(.6), 0), (-math.sin(.6), math.cos(.6), 0), (0, 0, 1), (-480 + (t - 1040) * 68, 520 + (t - 1040) * -20, 0)), "Dummy")
rt.maxOps = types.SimpleNamespace(getNodeByHandle=lambda h: {7: cam, 9: car}.get(h))
rt.isValidNode = lambda n: n is not None
rt.classOf = lambda o: getattr(o, "cls", "V_Ray"); rt.superClassOf = lambda o: "camera"
rt.renderPixelAspect = 1.0
class Slider:
    @property
    def frame(self): return clock["t"]
Runtime.sliderTime = property(lambda s: Slider(), lambda s, v: clock.update(t=float(v)))
rt.animationRange = types.SimpleNamespace(start=types.SimpleNamespace(frame=1038.0), end=types.SimpleNamespace(frame=1042.0))
rt.viewport.getCamera = lambda: cam
rt.getViewSize = lambda: types.SimpleNamespace(x=800, y=600)
pt = lambda x, y: types.SimpleNamespace(x=x, y=y)
rt.mouse = types.SimpleNamespace(screenposUnscaled=pt(300, 260), posUnscaled=pt(200, 160), screenpos=pt(0, 0), pos=pt(0, 0))
rt.displaySafeFrames = False; rt.redrawViews = lambda: None; rt.isAnimPlaying = lambda: False
stm.PIPE_DIR = tempfile.mkdtemp(); stm.CameraMonitorDialog.CFG = os.path.join(stm.PIPE_DIR, "cm.json")
mgr = stm.StudioToolbar(parent=MAIN)
mgr._meters_per_unit = lambda: 0.01
w = mgr._open_cameramonitor()
check("monitor window opens", isinstance(w, stm.CameraMonitorDialog))
rt.selection = [car]; w._use("object")
check("speedometer object by name", w.lbl_obj.text() == "CTRL_body")
w._peak(); check("top speed", near(w.o["peak"], math.hypot(68, 20) * .01 * 24 * 3.6, .01), str(w.o["peak"]))
geo, c = stm.cm_viewport()
check("viewport place from the mouse", geo == (100, 100, 800, 600) and c is cam, str(geo))
w.seg_mode.button(2).setChecked(True); w._toggle(); live = lambda: stm.CameraMonitorDialog.OVERLAY; ov = live()
check("over the viewport: on, safe frames on, in its place", isinstance(ov, stm.CamOverlay) and ov.timer.isActive() and rt.displaySafeFrames is True and ov.isVisible()
      and (ov.x(), ov.y(), ov.width(), ov.height()) == (100, 100, 800, 600) and not ov.error, ov.error)
d = ov.data
check("data: pan / tilt / roll", (round(d["pan"], 1), round(d["tilt"], 1), round(d["roll"], 1)) == (312.4, -4.2, 2.6))
want = {"lens": "35 mm", "focus": "8.20 m", "height": "1.45 m", "distance": "7.22 m", "tc": "00:00:43:08", "frame": 1040, "camera": "CAM_2500"}
check("data: camera", {k: d.get(k) for k in want} == want, str({k: d.get(k) for k in want}))
check("data: only what the scene has", not {"nd", "ei", "wb", "shutter", "iris", "letter", "rec", "film", "size"} & set(d), str(sorted(d)))
hud = stm.CamHud(w.o); cells = hud._top(d) + hud._left(d) + hud._right(d) + hud._foot(d)
check("cells around the image", [c[0] for c in cells] == ["LENS", "FOCUS", "HEIGHT", "ASPECT", "TILT", "ROLL", "PAN", "DIST", "KM/H", "DRIFT", "", "", "FRAME", "TC"], str(cells))
check("amber: only a roll or a drift", [c[0] for c in cells if c[2]] == ["ROLL", "DRIFT"])
check("data: speed", near(d["kmh"], 61.24, .05), str(d["kmh"]))
w._set("imperial", True); ov.tick(); check("imperial", ov.data["height"] == "4.8 ft" and ov.data["speed_unit"] == "mph"); w._set("imperial", False)
car.name = "other"; ov.tick(); check("another object with that handle isn't used", ov.data["kmh"] is None); car.name = "CTRL_body"
rt.viewport.getCamera = lambda: None; w._set("object", 0); ov.tick(); check("no camera, no object: hidden", not ov.isVisible())
w._use("object"); w._peak(); ov.tick(); check("no camera: the speedometer alone", ov.isVisible() and ov.data["camera"] is None)
rt.viewport.getCamera = lambda: cam; w._refresh()

def backdrop(W, H):
    from PySide6.QtGui import QImage, QPainter, QLinearGradient, QColor, QPolygonF
    from PySide6.QtCore import QPointF
    im = QImage(W, H, QImage.Format_RGB32); p = QPainter(im); p.setRenderHint(QPainter.Antialiasing)
    p.translate(W/2, H/2); p.rotate(-2.6); p.translate(-W/2, -H/2)
    hz = H * .42
    g = QLinearGradient(0, 0, 0, hz); g.setColorAt(0, QColor("#4b5a68")); g.setColorAt(1, QColor("#b5a78f")); p.fillRect(-W, -H, 3*W, int(H+hz), g)
    g = QLinearGradient(0, hz, 0, H); g.setColorAt(0, QColor("#7d735f")); g.setColorAt(1, QColor("#40392f")); p.fillRect(-W, int(hz), 3*W, 2*H, g)
    p.setPen(QtCore.Qt.NoPen); p.setBrush(QColor("#53534f")); p.drawPolygon(QPolygonF([QPointF(W*.46, hz), QPointF(W*.52, hz), QPointF(W*1.05, H*1.1), QPointF(W*.02, H*1.1)]))
    p.setBrush(QColor("#c9c3ad"))
    for a, b in ((.5, .55), (.62, .7), (.8, .93)):
        q = lambda t, s: QPointF(W*(.49 + .045*(t-.42)/.58) + s*W*.008*(t-.42)/.2, H*t)
        p.drawPolygon(QPolygonF([q(a, -1), q(a, 1), q(b, 1), q(b, -1)]))
    p.setBrush(QColor("#8b9298")); p.drawRect(int(W*.36), int(H*.47), int(W*.17), int(H*.13)); p.setBrush(QColor("#6d7479")); p.drawRect(int(W*.53), int(H*.51), int(W*.05), int(H*.09))
    p.setBrush(QColor("#1d1e20")); p.drawEllipse(QPointF(W*.405, H*.6), W*.018, W*.018); p.drawEllipse(QPointF(W*.54, H*.6), W*.018, W*.018)
    p.end(); return im
def still(W, H, name, **o):
    opt = dict(w.o, **o); d = ov.reader.read(cam, opt); d["clip"] = o.get("clip", d["clip"])
    im = stm.CameraMonitorDialog.compose(stm.CamHud(opt), backdrop(W, H), d)
    if PREFIX: im.save(f"{PREFIX}{name}.png")
    return im
im = still(1920, 1080, "hud", clip="ERSO_5027_2500_WAN_animation_v012")
cw, ch, cx, cy = stm.cm_canvas(1920, 1080)
check("composed: the image keeps its size, the data goes around it", (im.width(), im.height()) == (cw, ch) and cx > 90 and cy > 80 and cw % 2 == 0 and ch % 2 == 0
      and im.pixelColor(cx + 900, cy + 300) == backdrop(1920, 1080).pixelColor(900, 300), f"{cw} {ch} {cx} {cy}")
rt.renderWidth, rt.renderHeight = 2048, 858; still(2048, 858, "hud_scope", rec=True, dial=False)
rt.renderWidth, rt.renderHeight = 1080, 1920; still(608, 1080, "hud_vertical")
rt.renderWidth, rt.renderHeight = 1920, 1080
for a in (16 / 9, 2.39, 9 / 16):
    x, y, iw, ih = stm.cm_place(1000, 700, a); sw, sh = stm.cm_screen(iw, ih); _, sd, tp, ft = stm.cm_bands(sw, sh)
    X, Y = x - (sw - iw) / 2, y - (sh - ih) / 2
    check(f"window: a 16:9 screen with the image inside ({a:.2f})", near(iw / ih, a, .01) and near(sw / sh, 16 / 9, .01) and X - sd > -1 and Y - tp > -1 and X + sw + sd < 1001 and Y + sh + ft < 701)
rt.renderWidth, rt.renderHeight = 2048, 858; im = still(2048, 858, "hud_scope"); cw, ch, cx, cy = stm.cm_canvas(2048, 858)
check("2.39 render: black bars up to 16:9, no lines", near((ch - 2 * 0) / cw, (1152 + 2048 * .096) / (2048 * 1.114), .01) and im.pixelColor(cx + 1000, cy - 60).name() == "#000000"
      and im.pixelColor(cx + 1000, cy + 2) == backdrop(2048, 858).pixelColor(1000, 2), f"{cw}x{ch} {im.pixelColor(cx + 1000, cy - 60).name()}")
check("its aspect in the data", stm.CamHud({})._top(ov.reader.read(cam, {}))[-1][1] == "2.39")
rt.renderWidth, rt.renderHeight = 1920, 1080; still(1920, 1080, "hud_framed", ratio=2.39)
if PREFIX:
    for size, name in (((1000, 562), "over_full"), ((1120, 700), "over_room")):
        base = QtGui.QImage(*size, QtGui.QImage.Format_RGB32); base.fill(QtGui.QColor("#4b4b4b"))
        r = stm.cm_image_rect(*size); p = QtGui.QPainter(base); p.drawImage(QtCore.QRectF(*r), backdrop(1920, 1080))
        stm.CamHud(w.o).paint(p, (0, 0) + size, r, ov.reader.read(cam, w.o)); p.end(); base.save(f"{PREFIX}{name}.png")

grabbed = []
stm.CamWindow.grab_screen = staticmethod(lambda geo: (grabbed.append(geo), QtGui.QPixmap.fromImage(backdrop(800, 450)))[1])
w.seg_mode.button(1).setChecked(True); ov = live(); app.processEvents()
check("its own window: replaces the layer, copies the frame of the viewport", isinstance(ov, stm.CamWindow) and ov.isVisible() and ov.timer.isActive()
      and tuple(grabbed[0]) == (100, 175, 800, 450) and rt.displaySafeFrames is True, str(grabbed[:1]))
grab(ov, "monitor_window"); grab(w, "window")
rt.viewport.getCamera = lambda: None; ov.tick(); check("window: asks for a camera", "camera" in ov.note); rt.viewport.getCamera = lambda: cam
ov.close(); w._refresh(); check("window closed on its own: off, safe frames back", w.btn_on.text() == "Turn on" and rt.displaySafeFrames is False)
w._toggle(); ov = live()

shots = []
def fake_capture(path):
    shots.append(clock["t"]); backdrop(800, 600).save(path); return True
stm.capture_viewport_to_file = fake_capture
out = os.path.join(tempfile.mkdtemp(), "rev_v001")
n = w.save_review(cam, out, "rev_v001"); files = sorted(os.listdir(out))
im = QtGui.QImage(os.path.join(out, files[0]))
check("review: a jpg per frame, cropped to the frame", n == 5 and files[0] == "rev_v001.1038.jpg" and (im.width(), im.height()) == stm.cm_canvas(800, 450)[:2], f"{n} {files} {im.size()}")
check("review: time slider and monitor back", clock["t"] == 1040.0 and live().timer.isActive())
w._toggle(); check("off: safe frames as they were", live() is None and rt.displaySafeFrames is False)
w.close()
import json
check("saved options carry nothing of the scene", not {"object", "object_name", "peak", "_safe"} & set(json.load(open(stm.CameraMonitorDialog.CFG))))

# ── versions of the caches ──
disk = tempfile.mkdtemp()
pub = os.path.join(disk, "ERSO_5027_2700_WAN", "3D", "7_fx", "3_publish")
for v in (1, 2, 4): touch(os.path.join(pub, f"ERSO_2700_dust_v{v:03d}", f"ERSO_2700_dust_v{v:03d}.abc"))
os.makedirs(os.path.join(pub, "ERSO_2700_dust_v005"))                                   # still being written
touch(os.path.join(pub, "ERSO_2700_dustBig_v009", "ERSO_2700_dustBig_v009.abc"))        # another cache
for v in (1, 2):
    for f in (1001, 1002): touch(os.path.join(pub, f"smoke_v{v:03d}", f"smoke_v{v:03d}.{f}.vdb"))
touch(os.path.join(pub, "v001", "grass.abc")); touch(os.path.join(pub, "v002", "grass.abc"))
touch(os.path.join(pub, "loose_v01.abc")); touch(os.path.join(pub, "loose_v02.abc")); touch(os.path.join(pub, "plain.abc"))
P = lambda *a: os.path.join(pub, *a)
V = stm.cr_versions
check("versions: folder and file together, unfinished folder left out", V(P("ERSO_2700_dust_v001", "ERSO_2700_dust_v001.abc")) ==
      {v: P(f"ERSO_2700_dust_v{v:03d}", f"ERSO_2700_dust_v{v:03d}.abc") for v in (1, 2, 4)}, str(V(P("ERSO_2700_dust_v001", "ERSO_2700_dust_v001.abc"))))
check("versions: sequence with ####", V(P("smoke_v001", "smoke_v001.####.vdb")) == {v: P(f"smoke_v{v:03d}", f"smoke_v{v:03d}.####.vdb") for v in (1, 2)})
check("versions: only the folder", sorted(V(P("v001", "grass.abc"))) == [1, 2])
check("versions: only the file, two digits", V(P("loose_v01.abc")) == {1: P("loose_v01.abc"), 2: P("loose_v02.abc")})
check("versions: none", V(P("plain.abc")) == {})
check("a missing cache still finds the others", sorted(V(P("ERSO_2700_dust_v003", "ERSO_2700_dust_v003.abc"))) == [1, 2, 4])
dust, smoke = P("ERSO_2700_dust_v002", "ERSO_2700_dust_v002.abc"), P("smoke_v002", "smoke_v002.####.vdb")
lost = P("rocks_v001", "rocks_v001.abc")
scan = [[1, 11, "dust_A", "AlembicObject", dust], [2, 11, "dust_A", "AlembicXform", dust], [3, 12, "dust_B", "AlembicObject", dust],
        [4, 13, "smoke_GRD", "VRayVolumeGrid", smoke], [5, 14, "rocks", "AlembicObject", lost]]
rt.STM_CR_scan = lambda: scan
rt.Array = lambda *a: list(a)
sets = []
def cr_set(ids, path):
    sets.append((ids, path))
    for s in scan:
        if s[0] in ids: s[4] = path
    return []
rt.STM_CR_set = cr_set
c = mgr._open_cacherig(); c.resize(820, 520)
check("Cache Rig: a row per file, what needs attention first", [r["state"] for r in c.rows] == ["missing", "update", "ok"], str([(r["name"], r["state"]) for r in c.rows]))
check("Cache Rig: objects of a file together", c.rows[1]["nodes"] == ["dust_A", "dust_B"] and c.rows[1]["refs"] == [1, 2, 3])
check("Cache Rig: nothing to apply yet", not c.btn_apply.isEnabled())
c._all_latest(); grab(c, "cacherig")
check("Cache Rig: latest chosen", c.btn_apply.text() == "Apply 1 change" and c._changes()[0][1] == 4)
c._apply()
check("Cache Rig: every reference changed", sets == [([1, 2, 3], P("ERSO_2700_dust_v004", "ERSO_2700_dust_v004.abc"))] and c.rows[1]["state"] == "ok", str(sets))
c.close()

# ── preflight ──
def exr(w, h):
    attr = lambda n, t, d: n + b"\0" + t + b"\0" + struct.pack("<i", len(d)) + d
    return b"\x76\x2f\x31\x01" + struct.pack("<i", 2) + attr(b"compression", b"compression", b"\0") + attr(b"dataWindow", b"box2i", struct.pack("<4i", -10, -10, w + 9, h + 9)) + attr(b"displayWindow", b"box2i", struct.pack("<4i", 0, 0, w - 1, h - 1)) + b"\0"
shot = os.path.join(disk, "ERSO_5027_2700_WAN")
for f in range(1001, 1051): touch(os.path.join(shot, "_input", "plate_v01", f"ERSO_plate_v01.{f}.exr"), exr(3840, 2160))
check("EXR size from its display window", stm.pf_image_size(os.path.join(shot, "_input", "plate_v01", "ERSO_plate_v01.1001.exr")) == (3840, 2160))
rt.maxFilePath = os.path.join(shot, "3D", "8_lighting", "1_projects") + os.sep; rt.maxFileName = "ERSO_5027_2700_WAN_lighting_v003.max"
renders = os.path.join(shot, "3D", "8_lighting", "3_publish", "beauty_v003"); os.makedirs(renders)
rt.getSaveRequired = lambda: False; rt.cameras = [cam]; rt.renderers = types.SimpleNamespace(current=types.SimpleNamespace(moblur_on=False))
tm = {"v": [3, 1001, 1040, 1, ""]}; rt.STM_PF_time = lambda: tm["v"]; rt.STM_PF_area = lambda: "view"
rt.rendSaveFile = True; rt.rendOutputFilename = os.path.join(renders, "beauty_v003.####.exr")
touch(os.path.join(disk, "tex", "body.1001.png"))
files = {"all": ["C:\\maps\\a.png", os.path.join(disk, "tex", "body.<UDIM>.png")], "missing": [os.path.join(disk, "tex", "body.<UDIM>.png")]}
rt.STM_PF_files = lambda: [files["all"], files["missing"]]
def run(): return {t: (s, x) for s, t, x, _ in stm.Preflight(mgr).run()}
r = run()
check("preflight: frames against the plate", r["Frames"][0] == "warn" and "1001–1050" in r["Frames"][1], str(r["Frames"]))
check("preflight: size, same proportion", r["Size"][0] == "ok" and "3840" in r["Size"][1], str(r["Size"]))
check("preflight: a UDIM that is there isn't missing", r["Textures and files"][0] == "ok", str(r["Textures and files"]))
check("preflight: motion blur off, missing cache, output fine", r["Motion blur"][0] == "warn" and r["Caches"][0] == "fail" and r["Output"][0] == "ok", str(r))
p = mgr._open_preflight(); grab(p, "preflight"); p.close()
tm["v"] = [3, 1001, 1050, 1, ""]; touch(os.path.join(renders, "beauty_v003.1001.exr")); files["missing"].append("T:/x/lost.exr")
r = run()
check("preflight: frames ok, overwriting, missing texture", r["Frames"][0] == "ok" and r["Output"][0] == "warn" and "lost.exr" in r["Textures and files"][1], str(r))
rt.rendOutputFilename = os.path.join(disk, "ERSO_5027_3100_WAN", "x.exr"); os.makedirs(os.path.join(disk, "ERSO_5027_3100_WAN"))
check("preflight: output of another shot", run()["Output"][0] == "fail")
rt.rendSaveFile = False; rt.viewport.getCamera = lambda: None; r = run()
check("preflight: no output, no camera", r["Output"][0] == "fail" and r["Camera"][0] == "fail")
check("preflight: no check broke", not any("Couldn't be checked" in x for _, x in r.values()), str(r))

fake = types.SimpleNamespace(load=lambda: {"active": "BTY", "passes": [1, 2]}, pending=lambda: 3, active=lambda: "BTY")
real = stm._passes_module; stm._passes_module = lambda fresh=False: fake
r = run(); check("preflight: a pass that isn't followed", r["Render passes"][0] == "warn" and "BTY" in r["Render passes"][1], str(r.get("Render passes")))
stm._passes_module = real
cam.zoom_factor = 0.8; lens = stm.CamReader(mgr)._lens(cam)
check("monitor: the lens as set, without zoom or overscan", lens == "35 mm", lens)
json.dump({"dial": True, "level": True, "t_nd": "0.6", "ratio": 2.0}, open(stm.CameraMonitorDialog.CFG, "w")); old = mgr._open_cameramonitor()
check("options of the first layout: the new one's defaults", old.o["dial"] is False and not old.o.get("ratio") and "t_nd" not in old.o); old.close()

m = stm.styled_menu(mgr); mgr._add_builtin_tools(m); names = [a.text() for a in m.actions()]
check("TOOLS ▾ lists the three", all(t in names for t in ("Camera Monitor", "Cache Rig", "Preflight")), str(names))
print("\n%d failures" % len(fails), fails)
