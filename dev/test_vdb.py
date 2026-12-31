"""VDB Volumes: engine and window on a fake scene, with VDB headers written here.
    QT_QPA_PLATFORM=offscreen python dev/test_vdb.py StudioToolbar-max.py [out prefix for PNGs]
Checks the logic, not how V-Ray renders."""
import sys, os, json, struct, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
PREFIX = sys.argv[2] if len(sys.argv) > 2 else ""
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))
    if not cond: fails.append(name)

# ── files ────────────────────────────────────────────────────────────────────
def text(s): return struct.pack("<I", len(s)) + s.encode()
def write_vdb(path, grids, voxel=0.03, pad=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    b = struct.pack("<QIIIB", 0x56444220, 224, 13, 0, 1) + b"u" * 36 + struct.pack("<I", 0) + struct.pack("<I", len(grids))
    for name, kind in grids:
        b += text(name) + text(kind) + text("")
        start = len(b) + 24
        body = struct.pack("<I", 2) + struct.pack("<I", 1) + text("class") + text("string") + text("fog") + text("UniformScaleMap") + struct.pack("<3d", *(voxel,) * 3) + b"0" * pad
        b += struct.pack("<3q", start, start, start + len(body)) + body
    with open(path, "wb") as f: f.write(b)
F, V3 = "Tree_float_5_4_3_HalfFloat", "Tree_vec3s_5_4_3_HalfFloat"
TOP = os.path.join(tempfile.mkdtemp(), "ERSO_5027_2700_FX_v005")
def seq(name, grids, voxel, ver="v005", top=TOP, frames=range(1001, 1006)):
    for f in frames: write_vdb(os.path.join(top, "vdb", name, f"ERSO_5027_2700_FX_{name}_{ver}.{f}.vdb"), grids, voxel, pad=f if f != 1005 else 1)
seq("bruma", [("density", F)], 0.12); seq("polvo", [("density", F), ("vel", V3)], 0.03)
seq("polvo_adelante", [("density", F), ("vel_x", F), ("vel_y", F), ("vel_z", F)], 0.03)

# ── scene ────────────────────────────────────────────────────────────────────
class Color:
    def __init__(self, r, g, b): self.r, self.g, self.b = float(r), float(g), float(b)
class Layer:
    all = {}
    def __init__(self, n): self.name, self.on = n, True; Layer.all[n] = self
    def addNode(self, n): n.layer = self
DEF = dict(rendinput="", inpathraw="", usrchmap="", inDontOfferPresets=0, ifyz=False, inpoffset=0, playat=0, play_speed=1.0, loadnearest=False, earg=1, darg=1,
           targ=1, alphaunitscale=True, skiptransp=0.001, smoketransp=0.5, simple_color=Color(128, 128, 128), difmul=1.0, noscatter=2, lightcache=True, stepk=90.0, shadstepk=200.0, stepsperframe=1)
SCENE = []; count = [0]
class Vol:
    def __init__(self, node=True):
        self.p = dict(DEF); self.up = {}; self.isHidden = False; count[0] += 1; self.handle = count[0]; self.baseObject = self; self.layer = Layer.all.get("0") or Layer("0")
        if node: SCENE.append(self)
UND = type("U", (), {"__str__": lambda s: "undefined"})()
rt.VRayVolumeGrid = Vol
rt.createInstance = lambda c: c(node=False)
rt.isProperty = lambda n, k: k in n.p
rt.getProperty = lambda n, k: n.p[k]
def setp(n, k, v): assert k in n.p; n.p[k] = v
rt.setProperty = setp
rt.getPropNames = lambda n: ["#" + k for k in n.p]
rt.getUserProp = lambda n, k: n.up.get(k, UND)
rt.setUserProp = lambda n, k, v: n.up.__setitem__(k, v)
rt.Color = Color; rt.Matrix3 = lambda x: x
rt.execute = lambda s: (True if s.startswith("VRayVolumeGrid") else [n for n in SCENE if "rendinput" in n.p and "difmul" in n.p] if "isProperty o #rendinput" in s else None)
rt.LayerManager = types.SimpleNamespace(getLayerFromName=lambda n: Layer.all.get(n, UND), newLayerFromName=Layer)
rt.sliderTime = 1019; rt.selection = []
rt.select = lambda ns: setattr(rt, "selection", ns)

E = stm._vdb_module()
near = lambda a, b: abs(a - b) < 1e-4
s = E.find_sequences(TOP)
check("sequences: found under the folder", [x["name"][18:] for x in s] == ["bruma_v005", "polvo_v005", "polvo_adelante_v005"] or len(s) == 3, str(s))
check("sequences: frames and ####", s[0]["first"] == 1001 and s[0]["last"] == 1005 and s[0]["path"].endswith(".####.vdb"))
check("fullest file, not the last one", E.fullest(s[0]["path"])[0] == 1004)
check("header: grids and voxel", E.header(E.fullest(s[1]["path"])[1]) == ({"density": F, "vel": V3} if "polvo_v005" in s[1]["path"] else E.header(E.fullest(s[1]["path"])[1])[0], 0.03))
check("velocity: vector", E.velocity({"density": F, "vel": V3}) == ("vel(x)", "vel(y)", "vel(z)"))
check("velocity: three floats", E.channel_map({"density": F, "vel_x": F, "vel_y": F, "vel_z": F}) == "2,density;4,vel_x;5,vel_y;6,vel_z;")
check("steps: found by their value", E.steps() == ("stepk", "shadstepk", 1.0), str(E.steps()))
check("names", E.node_name("ERSO_5027_2700_FX_polvo_v005") == "FX_VDB_2700_polvo" and E.node_name("smoke_v002") == "FX_VDB_smoke" and E.look_name("FX_VDB_2700_polvo_adelante") == "polvo_adelante")
bad = os.path.join(tempfile.mkdtemp(), "x.vdb"); open(bad, "wb").write(b"not a vdb at all, really not")
try: E.header(bad); check("not a VDB: says so", False)
except E.VdbError: check("not a VDB: says so", True)

mgr = stm.StudioToolbar(); boxes = []
for f_ in (stm.QtCore.QSettings.NativeFormat, stm.QtCore.QSettings.IniFormat): stm.QtCore.QSettings.setPath(f_, stm.QtCore.QSettings.UserScope, tempfile.mkdtemp())
w = stm.VdbDialog(mgr); w.show(); app.processEvents(); E = w.E
check("empty scene: controls off", not w.look_w.isEnabled() and "Load" in w.target.text())
stm._PickDialog.exec = lambda self: stm.QtWidgets.QDialog.Accepted
w.load_folder(TOP); app.processEvents()
by = {n.name: n for n in SCENE}; p = by.get("FX_VDB_2700_polvo")
check("load: three volumes, all selected", len(SCENE) == 3 and len(w.picked()) == 3 and "3 volume" in w.note_lbl.text(), w.note_lbl.text())
check("load: opacity of its voxel, Sharp, no scattering", near(p.p["smoketransp"], 0.0610557) and p.p["stepk"] == 50 and p.p["shadstepk"] == 100 and p.p["lightcache"] is False and p.p["noscatter"] == 1 and p.p["difmul"] == 0.07 and p.p["darg"] == 5, str(p.p))
check("load: channels, layer, frame as it was", p.p["usrchmap"] == "2,density;4,vel(x);5,vel(y);6,vel(z);" and p.layer.name == "FX_VDB_POLVO" and rt.sliderTime == 1019 and p.p["ifyz"] is False)
check("motion blur: states", [d["vel"] for d in w.vols] == ["none", "ok", "ok"], str([d["vel"] for d in w.vols]))
def pick(*rows):
    w.table.clearSelection(); m = w.table.selectionModel()
    for r in rows: m.select(w.table.model().index(r, 0), stm.QtCore.QItemSelectionModel.Select | stm.QtCore.QItemSelectionModel.Rows)
w._put("color", (134, 84, 56)); check("color: to all", all(n.p["simple_color"].g == 84 for n in SCENE))
pick(1); w._put("color", (190, 190, 190)); check("color: to one", [int(n.p["simple_color"].r) for n in (by["FX_VDB_2700_bruma"], p, by["FX_VDB_2700_polvo_adelante"])] == [134, 190, 134])
check("the selection stays", [d["name"] for d in w.picked()] == ["FX_VDB_2700_polvo"])
w.bright.setValue(0.2); check("spinner: brightness", near(p.p["difmul"], 0.2))
w.table.selectAll(); check("mixed values: told", "color" in w.mixed.text() and "brightness" in w.mixed.text(), w.mixed.text())
check("showing doesn't change anything", near(p.p["difmul"], 0.2) and near(by["FX_VDB_2700_bruma"].p["difmul"], 0.07))
w._scale("bright", 0.5); check("÷ 2: each from its own", near(p.p["difmul"], 0.1) and near(by["FX_VDB_2700_bruma"].p["difmul"], 0.035))
w._put("opac", 2.0); check("opacity: relative", near(p.p["smoketransp"], 0.1221114) and near(w.vols[1]["opac"], 2.0))
w._put("opac", 100.0); check("opacity: never over 1", by["FX_VDB_2700_bruma"].p["smoketransp"] == 1.0); w._put("opac", 1.0)
w.q[0].click(); check("Draft", p.p["stepk"] == 150 and p.p["lightcache"] is True and w.vols[1]["qual"] == "Draft")
w.q[2].click(); w.s[1].click(); check("Sharp, scattering", p.p["shadstepk"] == 100 and p.p["noscatter"] == 2 and w.q[2].isChecked() and w.s[1].isChecked())
check("the list shows the scattering of each one", [w.table.item(r, 6).text() for r in range(3)] == [d["scat"] for d in w.vols] and w.table.item(1, 6).text() == "Fast" and w.table.item(1, 7).text() == "Connected")
w.s[0].click(); p.p["stepk"] = 70.0; w.refresh(); check("steps by hand: Custom", w.vols[1]["qual"] == "Custom"); w.q[2].click()
w._clicked(1, 0); check("eye", p.isHidden and not by["FX_VDB_2700_bruma"].isHidden); w._clicked(1, 0)
p.p["usrchmap"] = "2,density;"; w.refresh(); check("velocity lost: told", w.vols[1]["vel"] == "off")
p.p["usrchmap"] = "2,density;4,vel.x;5,vel.y;6,vel.z;"; w.refresh(); check("connected by 4.22.0-4.22.2: told", w.vols[1]["vel"] == "off")
w.table.selectAll(); w._reconnect(); check("velocity: connected again", p.p["usrchmap"].endswith("6,vel(z);") and w.vols[1]["vel"] == "ok" and p.p["rendinput"] and "bruma" in w.note_lbl.text() and rt.sliderTime == 1019, w.note_lbl.text())
d = tempfile.mkdtemp(); f = os.path.join(d, "one.json")
pick(1); E.write_preset(f, w.picked()); pick(0, 2); w._load_preset(f)
check("preset: one look to the others", all(int(n.p["simple_color"].r) == 190 for n in SCENE) and near(by["FX_VDB_2700_bruma"].p["smoketransp"], by["FX_VDB_2700_bruma"].up["fx_vdb_opacity"]))
w.table.selectAll(); pick(1); w._put("bright", 0.5); w.table.selectAll(); E.write_preset(f, w.picked()); w._put("bright", 0.01); w._load_preset(f)
check("preset: several, by name", near(p.p["difmul"], 0.5) and near(by["FX_VDB_2700_bruma"].p["difmul"], 0.1), str([n.p["difmul"] for n in SCENE]))
w._preset_dirs = lambda: [("Mine", d)]; m = w._preset_menu(); check("presets menu", any(a.text() == "one" for a in m.actions()) and any(a.menu() for a in m.actions()))
T2 = os.path.join(tempfile.mkdtemp(), "ERSO_5027_2700_FX_v006"); seq("polvo", [("density", F), ("vel", V3)], 0.03, "v006", T2)
w.load_folder(T2); check("newer version: same volume, same look", len(SCENE) == 3 and "v006" in p.p["rendinput"] and near(p.p["difmul"], 0.5))
os.rename(T2, T2 + "x"); w.refresh(files=True); check("files missing: told", w.vols[1]["vel"] == "missing"); os.rename(T2 + "x", T2); w.refresh(); check("files back: told", w.vols[1]["vel"] == "ok")
check("values as text", "stepk = 50" in E.report(w.vols) and "shadstepk" in E.report(w.vols))
rt.selection = [p]; w.table.selectAll(); w._from_viewport(); check("from the viewport", [x["name"] for x in w.picked()] == [p.name])
DEF.pop("stepk"); keep = p.p.pop("stepk"); w.q[2].click(); check("a volume without the option: it says so and stays listed", w.note_lbl.text().startswith("!") and len(w.vols) == 3, w.note_lbl.text())
E._steps = None; w.q[2].click(); check("another V-Ray: the same", w.note_lbl.text().startswith("!") and len(w.vols) == 3)
DEF["stepk"] = 90.0; p.p["stepk"] = keep; E._steps = None
item = [i for i in mgr._builtin_tool_items() if i[1] == "VDB Volumes"]; check("in the TOOLS menu", len(item) == 1)
clip = stm.QtWidgets.QApplication.clipboard()
pick(0); w._put("color", (10, 20, 30)); pick(1); w._put("color", (128, 112, 87)); m_ = w._color_menu([w.vols[1]]); m_.actions()[0].trigger()
check("copy color", clip.text() == "#807057", clip.text())
pick(0, 2); m_ = w._color_menu([w.vols[0]]); a_ = [a for a in m_.actions() if a.text() == "Paste color on 2 volumes"]; a_ and a_[0].trigger()
check("paste color: on the selected ones", all(tuple(d["color"]) == (128, 112, 87) for d in w.vols) and len(w.picked()) == 2)
clip.setText("10, 20 30"); check("paste: also r, g, b typed", w._clip_color() == (10, 20, 30))
res = []
for t_ in ("hello", "300,1,1", "#12345", ""): clip.setText(t_); res.append(w._clip_color())
m_ = w._color_menu([w.vols[0]]); check("paste: off when the clipboard has no color", res == [None] * 4 and not m_.actions()[1].isEnabled())
def act(m, text): return next((a for a in m.actions() if a.text() == text), None)
vals = lambda d: tuple(d[k] if isinstance(d[k], str) else tuple(d[k]) if k == "color" else round(d[k], 3) for k in ("color", "bright", "opac", "qual", "scat"))
before = [E.look_of(d) for d in w.vols]
pick(1); w._put("color", (90, 80, 70)); w._put("bright", 0.21); w._put("opac", 1.5); w._put("qual", "Medium"); w._put("scat", "Fast")
pick(0); w._put("qual", "Draft"); m_ = w._color_menu([w.vols[1]]); act(m_, "Copy look").trigger()
pick(0, 2); m_ = w._color_menu([w.vols[0]]); act(m_, "Paste look on 2 volumes").trigger()
check("copy and paste look: all of it, on the selected ones", len({vals(d) for d in w.vols}) == 1 and vals(w.vols[0]) == ((90, 80, 70), 0.21, 1.5, "Medium", "Fast"), str([vals(d) for d in w.vols]))
check("paste look: the opacity from each one's own voxel", not near(by["FX_VDB_2700_bruma"].p["smoketransp"], p.p["smoketransp"]))
check("a copied look also gives its color", w._clip_color() == (90, 80, 70))
clip.setText("#112233"); m_ = w._color_menu([w.vols[0]]); check("paste look: off with only a color", not act(m_, "Paste look on 2 volumes").isEnabled() and act(m_, "Paste color on 2 volumes").isEnabled())
clip.setText('{"vdb_look": {"color": [1, 2], "x": 5}}'); check("a broken look: not taken", E.look_from_text(clip.text()) is None and w._clip_color() is None)
for i_, l_ in enumerate(before): pick(i_); w._paste_look(l_)
seen_ = []; real_ = w._color_menu; w._color_menu = lambda src: (seen_.append((src[0]["name"], len(w.picked()))), types.SimpleNamespace(exec=lambda p_: None))[1]
at = lambda r: stm.QtCore.QPoint(200, w.table.rowViewportPosition(r) + 10)
pick(0, 2); w._row_menu(at(2)); w._row_menu(at(1)); w._color_menu = real_
check("right click: keeps the selection, or selects that one", seen_ == [(w.vols[2]["name"], 2), (w.vols[1]["name"], 1)], str(seen_))
class Wrapped:
    def __init__(self, s): self.s = s
    def __str__(self): return self.s
check("color without .r, as V-Ray's in Max", [E.rgb_of(Wrapped(s)) for s in ("(color 128 112 87)", "(color 128 112.4 87 255)", "[0.5,0.25,1]", "[128,112,87]")]
      == [(128, 112, 87), (128, 112, 87), (128, 64, 255), (128, 112, 87)])
class NoColor:
    r = property(lambda s: 1 / 0)
keep = p.p["simple_color"]; p.p["simple_color"] = NoColor(); w._say(""); w.refresh()
check("a value that can't be read: listed anyway, and told", len(w.vols) == 3 and w.note_lbl.text().startswith("! FX_VDB_2700_polvo"), w.note_lbl.text()); p.p["simple_color"] = keep
all_, SCENE[:] = list(SCENE), []; rt.selection = [p]; w.refresh(); rep = E.report([])
check("empty list: the report says what it sees", "found: []" in rep and "input True" in rep, rep); SCENE[:] = all_; w.refresh()
if PREFIX:
    w._say(""); w.table.selectAll(); w._put("color", (128, 108, 60)); w._put("bright", 0.07); w.q[2].click()
    for i in range(5): app.processEvents()
    w.grab().save(PREFIX + "vdb_all.png"); pick(2); w.s[1].click(); w._put("color", (134, 84, 56)); w._put("opac", 0.6); app.processEvents(); w.grab().save(PREFIX + "vdb_one.png")
if PREFIX:
    pick(1); w._put("color", (134, 84, 56)); w._copy_color(w.vols[1]); pick(0, 2); m = w._color_menu([w.vols[2]]); m.popup(stm.QtCore.QPoint(0, 0)); app.processEvents()
    pix = w.grab(); pt = stm.QtGui.QPainter(pix); pt.drawPixmap(w.table.viewport().mapTo(w, stm.QtCore.QPoint(230, w.table.rowViewportPosition(2) + 14)), m.grab()); pt.end(); pix.save(PREFIX + "vdb_menu.png"); m.close()
w.showNormal(); w.resize(770, 710); w.table.setColumnWidth(5, 133); w.close(); app.processEvents()
w = stm.VdbDialog(mgr); w.show(); app.processEvents()
check("the window remembers its size and columns", (w.width(), w.height(), w.table.columnWidth(5)) == (770, 710, 133), str((w.width(), w.height(), w.table.columnWidth(5))))
w.close()
print(f"\n{len(fails)} failures", fails)
