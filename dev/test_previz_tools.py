"""Cache Rig and Preflight: their checks, versions on a fake disk, and their windows.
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
        app.processEvents(); w.adjustSize() if name not in ("cacherig", "cacherig_xref", "cacherig_xref2", "monitor_window") else None; app.processEvents(); w.grab().save(f"{PREFIX}{name}.png")
def touch(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)

# ── a fake scene ──
def cam_axes(pan, tilt, roll):
    """right, up, back of a camera with those angles."""
    p, t, r = (math.radians(v) for v in (pan, tilt, roll))
    f = (math.sin(p) * math.cos(t), math.cos(p) * math.cos(t), math.sin(t))
    R0 = (math.cos(p), -math.sin(p), 0.0)
    U0 = (R0[1] * f[2] - R0[2] * f[1], R0[2] * f[0] - R0[0] * f[2], R0[0] * f[1] - R0[1] * f[0])
    R = tuple(math.cos(r) * a - math.sin(r) * b for a, b in zip(R0, U0))
    U = tuple(math.sin(r) * a + math.cos(r) * b for a, b in zip(R0, U0))
    return R, U, tuple(-c for c in f)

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
stm.PIPE_DIR = tempfile.mkdtemp(); 
mgr = stm.StudioToolbar(parent=MAIN)
mgr._meters_per_unit = lambda: 0.01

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
# a delivery like ERSO 2900: version folder › abc › files; HUECO didn't come in v008; FX.max is an XRef Scene
fx = lambda n, v: P(f"ERSO_5027_2900_FX_v{v:03d}", "abc", f"ERSO_5027_2900_FX_{n}_v{v:03d}.abc")
for n, v in (("PISO", 7), ("PISO", 8), ("HUECO", 7), ("AMBULANCIA", 7), ("AMBULANCIA", 8)): touch(fx(n, v))
os.makedirs(P("ERSO_5027_2900_FX_v009", "abc"))                                          # empty: still being written
FXMAX = "T:/VFX-ERSO/fx/ERSO_5027_2900_WAN_fx_v012.max"
old, scan = scan, [[1, 11, "ambulancia", "Alembic_Object", fx("AMBULANCIA", 7), ""], [2, 0, "piso", "Alembic_Object", fx("PISO", 7), FXMAX],
                   [3, 0, "hueco", "Alembic_Object", fx("HUECO", 7), FXMAX], [4, 12, "piso", "Alembic_Object", fx("PISO", 7), ""]]
rt.STM_CR_scan = lambda: scan
sets.clear(); c = mgr._open_cacherig()
check("Cache Rig: XRef caches in their own rows", [(r["name"][18:-9], r["state"], bool(r["xref"])) for r in c.rows] ==
      [("AMBULANCIA", "update", False), ("PISO", "update", False), ("PISO", "update", True), ("HUECO", "absent", True)], str([(r["name"], r["state"], r["xref"]) for r in c.rows]))
check("Cache Rig: not in the last version, said so", c.view.topLevelItem(3).text(2) == "Not in v008" and c.view.topLevelItem(3).text(3) == "ERSO_5027_2900_WAN_fx_v012.max")
c._all_latest(); grab(c, "cacherig_xref")
check("Cache Rig: an XRef is never changed from here", len(c._changes()) == 2 and not c.combos[2].isEnabled())
c._apply(); check("Cache Rig: only the scene's own", sorted(x[0] for x in sets) == [[1], [4]], str(sets))
c.close()
# XRef Objects: movement here, geometry in FX.max; FX went to v008 and this scene stayed on v007
scan = [[1, 11, "AMB_portHinge", "AlembicXform", fx("AMBULANCIA", 7), ""], [2, 0, "AMB_portHinge", "AlembicObject", fx("AMBULANCIA", 8), FXMAX],
        [3, 0, "FX_PISO", "AlembicObject", fx("PISO", 8), FXMAX]]
sets.clear(); c = mgr._open_cacherig(); 
picked = []; rt.STM_CR_select = lambda hs: (picked.append(sorted(hs)), len(hs) - 1)[1]
scan[1][1] = 11; scan[2][1] = 30; c.refresh(); c.view.topLevelItem(2).setSelected(True); grab(c, "cacherig_xref2")
c.view.clearSelection(); c.view.topLevelItem(0).setSelected(True); c.view.topLevelItem(2).setSelected(True)
c.view.itemDoubleClicked.emit(c.view.topLevelItem(2), 0)
check("Cache Rig: double click selects, XRef Objects too", picked == [[11, 30]] and c.info.text() == "1 object selected  ·  1 hidden or frozen", str(picked) + c.info.text())
c.view.setColumnWidth(0, 411); c.resize(777, 555); c.close(); app.processEvents(); c = mgr._open_cacherig()
check("Cache Rig: opens as it was left", c.view.columnWidth(0) == 411 and (c.width(), c.height()) == (777, 555), str((c.view.columnWidth(0), c.width(), c.height())))
check("Cache Rig: movement and geometry on different versions", [r["state"] for r in c.rows] == ["mismatch", "ok", "ok"] and c.view.topLevelItem(0).text(2) == "XRef on v008", str([(r["name"], r["state"]) for r in c.rows]))
c._all_latest(); c._apply(); check("Cache Rig: and together again", [r["state"] for r in c.rows] == ["ok"] * 3 and sets == [([1], fx("AMBULANCIA", 8))], str(sets))
scan = old; c.close()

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
m = stm.styled_menu(mgr); mgr._add_builtin_tools(m); names = [a.text() for a in m.actions()]
check("TOOLS ▾ lists both, and no Camera Monitor", all(t in names for t in ("Cache Rig", "Preflight")) and "Camera Monitor" not in names, str(names))
mgr._shortcut_keys = lambda: ["camera_monitor", "send_to"]; mgr._build_shortcuts()
check("a saved button of a tool that is gone is skipped", list(mgr._sc_buttons) == ["send_to"], str(list(mgr._sc_buttons)))
print("\n%d failures" % len(fails), fails)
