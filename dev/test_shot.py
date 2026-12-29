"""Shot window: the list, its tools as pages, updating from it, and working next to the tools' own windows.
The real toolbar's widgets with the scene of test_light_selects.py (same dependencies).
    QT_QPA_PLATFORM=offscreen PYTHONPATH=<shared>/python python dev/test_shot.py StudioToolbar-max.py [prefix for PNGs]"""
import os, sys, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(sys.argv[1]); PRE = sys.argv[2] if len(sys.argv) > 2 else ""
sys.argv = ["x", SRC, "/dev/null"]
exec(open(os.path.join(HERE, "render_toolbar.py")).read().replace("pix.save(OUT)", "pass").replace('print("saved"', '0 and print("saved"'))
sys.path.insert(0, HERE)
sys.argv = ["x"]
import test_light_selects as B
from test_light_selects import L, R, W, QtCore, nodes, props, ELEMENTS, Element, BOXES, STEP, by, lamp, mix, panel, publish, RP, VRAY
from test_rig_workflow import S, ShadingTab, NS
from pathlib import Path
import stm_rig_ui

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))
    if not cond: fails.append(name)
def pump():
    for _ in range(6): app.processEvents(); QtCore.QThread.msleep(5)
def grab(w, name):
    if PRE: pump(); w.grab().save(f"{PRE}{name}.png")

# ── the list, on its own ──
rows = stm.shot_rows
cache = lambda n, st, v, latest, xref="", pub=0, other=None: dict(name=n, state=st, version=v, latest=latest, xref=xref, published=pub, other=other, path="T:/" + n)
got = rows(([dict(name="AMB", versions={1}, latest=3, changed=2, missing=0, errors=0, main=True)], 1),
           [dict(name="car", version=4, latest=4, kept=0), dict(name="road", version=None, latest=2, kept=0), dict(name="box", version=None, latest=None, kept=0)],
           [cache("a.abc", "missing", 1, 2), cache("b.abc", "update", 1, 2), cache("c.abc", "update", 1, 2, "T:/fx.max"), cache("d.abc", "ok", 3, 3)],
           [dict(quality="final", name="ERSO", version=1, latest=2, changed=None), dict(quality="preview", name="ERSO", version=1, latest=1, changed=3)])
check("list: states", [r["state"] for r in got] == ["update", "none", "ok", "none", "none", "problem", "update", "none", "ok", "update", "ok"], [(r["name"], r["state"]) for r in got])
check("list: words", [got[i]["text"] for i in (0, 2, 3, 4, 7, 9, 10)] == ["v003 available  ·  2 local changes", "Latest version", "Not linked  ·  v002 published",
      "Not published", "v002 available  ·  in fx.max", "v002 available", "3 local changes"], [r["text"] for r in got])
many = rows(([], 0), [], [cache(f"{i}.abc", "ok", 1, 1) for i in range(9)] + [cache("z.abc", "update", 1, 2)], [])
check("list: many caches up to date share a row", [r["name"] for r in many if r["part"] == "Caches"] == ["z.abc", "9 caches more"], [r["name"] for r in many])
check("list: a part that can't be read says so", [r["state"] for r in rows()] == ["problem"] * 4)

# ── a scene: rig v001 with v002 published, asset, caches, profile ──
root, proj = tempfile.mkdtemp(), tempfile.mkdtemp()
B.root = root; B.proj = proj; B.T.root = root
RIG = "ERSO_5027_3100_AMB"
publish(root, RIG, [1.0, 2.0, 3.0]); publish(root, RIG, [1.0, 2.5, 3.0])
Classic = stm.LightRigDialog; Classic.MIX_ICON = stm.G_LIGHTRIG
CTX = dict(shot="ERSO_5027_3100", root=root, project_dir=proj, seq="5027", project_root=str(Path(proj) / "look"), seq_root=None, projects=str(Path(proj) / "set"), project="ERSO")
Classic._context = lambda self: dict(CTX)
stm.SceneLightsDialog = lambda parent=None: panel.build(stm.StmToolDialog, Classic, L, stm_rig_ui)(parent)
B.open_scene("ERSO_5027_3100")
mix.SceneMix(L, root).import_lights(RIG, 1, ["0", "1", "2"])
by("Lamp2").multiplier = 9.0
RP.publish(CTX, "ERSO", "final", RP.quality_only(RP.capture(L)), "", 0)
RP.sync(L, CTX, {"final": ["ERSO", 1]})
VRAY.samples = 48; RP.publish(CTX, "ERSO", "final", RP.quality_only(RP.capture(L)), "", 1); VRAY.samples = 24

S._file_prop = lambda k, v="": props.get(k, v); S._set_file_prop = lambda k, v: props.update({k: v})
S.rt.saveTempMaterialLibrary = lambda lib, p: Path(p).write_text(json.dumps([vars(m) for m in lib]))
S.rt.loadTempMaterialLibrary = lambda p: [NS(**d) for d in json.loads(Path(p).read_text())] if Path(p).exists() else []
S.read_material = lambda m: {"class": "VRayMtl", "params": {"roughness": m.roughness}}
S.rt.selection = []; S.rt.redrawViews = lambda: None
S.rt.objects = [NS(name=k, material=NS(name="MTL_" + k, roughness=.2), props={S.UP_ASSET: "Ambulance", S.UP_ID: k}) for k in ("body_paint", "glass", "chrome")]
S.publish(CTX["project_root"], "Ambulance", shot="2700")
props["lookrig_pin_Ambulance"] = json.dumps(dict(shot=CTX["shot"], version=1))
S.rt.objects[0].material.roughness = .6; S.publish(CTX["project_root"], "Ambulance", shot="2700", expected=1); S.rt.objects[0].material.roughness = .2
props["lookrig_pin_Ambulance"] = json.dumps(dict(shot=CTX["shot"], version=1))
ShadingTab._context = lambda self: dict(CTX, shots=[CTX["shot"]], seq_master=None)

disk = tempfile.mkdtemp()
def touch(*p):
    f = os.path.join(disk, *p); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").close(); return f
drift = [touch(f"drift_v{v:03d}", f"drift_v{v:03d}.abc") for v in (6, 7, 8)]
dust = touch("dust_v003", "dust_v003.vdb")
scan = [[1, 11, "ambulance", "AlembicObject", drift[1]], [2, 12, "dust", "VRayVolumeGrid", dust]]
stm.rt.STM_CR_scan = lambda: scan
stm.rt.Array = lambda *a: list(a)
def cr_set(ids, path):
    for s in scan:
        if s[0] in ids: s[4] = path
    return []
stm.rt.STM_CR_set = cr_set
stm.rt.redrawViews = lambda: None
PASS = [""]
L.active_pass = lambda: (PASS[0], {})
YES = [True]
W.QMessageBox.question = staticmethod(lambda *a, **k: (BOXES.append(a[2]), W.QMessageBox.Yes if YES[0] else W.QMessageBox.Cancel)[1])

BOXES.clear()
mgr = stm.StudioToolbar(parent=MAIN)
d = mgr._open_shot(); pump()
check("opens", d is not None and not d.errors and not BOXES, (d and d.errors, BOXES))
line = lambda: {(r["part"], r["name"]): (r["version"], r["state"], r["text"]) for r in d.rows}
want = {("Lights", RIG): ("v001", "update", "v002 available  ·  1 local change"), ("Shading", "Ambulance"): ("v001", "update", "v002 available"),
        ("Caches", "drift_v007.abc"): ("v007", "update", "v008 available"), ("Caches", "dust_v003.vdb"): ("v003", "ok", "Latest version"),
        ("Render", "ERSO  ·  Final"): ("v001", "update", "v002 available")}
check("the scene in one list", line() == want, line())
check("Update all counts them", d.btn_all.text() == "Update all  ·  4" and d.btn_all.isEnabled(), d.btn_all.text())
check("a dot on each tab with something newer", [d.bar.tabIcon(i).isNull() for i in range(5)] == [True, False, False, False, False])
check("Shading isn't read until it is needed", not hasattr(d.shading, "_loaded_file"))
check("one top bar: shot, Preview and Final", d.light.head.isVisible() and d.light.btn_final.isVisible() and d.light.shot.text() == CTX["shot"])
grab(d, "1_shot")

# ── pages ──
for name, w in (("Lights", d.light), ("Shading", d.shading), ("Caches", d.caches), ("Render", d.light)):
    d.go(name); pump()
    check(f"page {name}", d.stack.currentWidget() is w and w.isVisible() and not w.isWindow() and w.width() == d.stack.width() and w.pos().x() == 0, (w.isWindow(), w.size(), w.pos()))
    check(f"page {name}: no Close of its own", not [b for b in w.findChildren(W.QPushButton) if b.text() == "Close" and b.isVisible()])
    grab(d, {"Lights": "2_lights", "Shading": "3_shading", "Caches": "4_caches", "Render": "5_render"}[name])
check("Render shows its settings, with Project next to it", d.light.tabs.currentIndex() == 1 and d.light.tabs.tabBar().isVisible() and not d.light.tabs.isTabVisible(0))
d.go("Lights"); pump(); check("Lights hides them", d.light.tabs.currentIndex() == 0 and not d.light.tabs.tabBar().isVisible())
d.go("Shot"); pump()
d.view.itemDoubleClicked.emit(d.view.topLevelItem(1), 0); pump()
check("double click opens the tool on that asset", d.bar.currentIndex() == 2 and d.shading._asset() == "Ambulance")
d.go("Shot"); pump()

# ── Escape inside a page doesn't leave it empty ──
ev = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
closed = []; keep_close = d.close; d.close = lambda: closed.append(1)
app.sendEvent(d.light, ev); check("Escape closes the window, not the page", closed == [1] and not d.light.isHidden() or d.stack.currentWidget() is not d.light and closed == [1])
d.close = keep_close

# ── next to the tools' own windows ──
other = stm.SceneLightsDialog(mgr); other.show(); pump()
STEP[0] = lambda dlg: None
other.updates(); pump()
check("Light Rig's own window updated the rig", {r["version"] for r in other.model.rows.values()} == {2})
d.activateWindow(); pump(); app.sendEvent(d, QtCore.QEvent(QtCore.QEvent.ActivationChange)); app.sendEvent(d.light, QtCore.QEvent(QtCore.QEvent.ActivationChange)); pump()
check("Shot sees it when it comes back", line()[("Lights", RIG)] == ("v002", "ok", "1 local change"), line()[("Lights", RIG)])
d.go("Lights"); pump()
other.act("local", [r for r in other.model.rows.values() if r["name"] == "Lamp0"]); pump()
app.sendEvent(d.light, QtCore.QEvent(QtCore.QEvent.ActivationChange)); pump()
check("and so does its Lights page", next(r for r in d.light.model.rows.values() if r["name"] == "Lamp0")["status"] == "Local")
by_name = lambda p, n: next(r for r in p.model.rows.values() if r["name"] == n)
d.light.act("remove", [by_name(d.light, "Lamp0")]); pump(); other.activateWindow(); pump()
app.sendEvent(other, QtCore.QEvent(QtCore.QEvent.ActivationChange)); pump()
other.close()
c = mgr._open_cacherig(); pump(); c._all_latest(); c._apply(); c.close()
d.go("Shot"); app.sendEvent(d, QtCore.QEvent(QtCore.QEvent.ActivationChange)); pump(); d._back()
check("a cache changed in Cache Rig", line().get(("Caches", "drift_v008.abc")) == ("v008", "ok", "Latest version"), line())

# ── updating from the list ──
scan[0][4] = drift[0]; d.refresh()
YES[0] = False; BOXES.clear(); d.update_rows([r for r in d.rows if r["part"] == "Caches" and r["state"] == "update"])
check("cancel changes nothing", scan[0][4] == drift[0] and "v006  →  v008" in BOXES[-1], BOXES)
YES[0] = True; BOXES.clear()
shown = []; d.shading._test_update_skip = set(); d.shading._test_yes = True
pending = [r["part"] for r in d.rows if r["state"] == "update"]
d.update_all(); pump()
check("Update all: shading, caches and render", pending == ["Shading", "Caches", "Render"] and [r["state"] for r in d.rows if r["state"] == "update"] == [], line())
check("each one really changed", S.rt.objects[0].material.roughness == .6 and scan[0][4] == drift[2] and VRAY.samples == 48 and RP.state(L)["pins"]["final"] == ["ERSO", 2])
check("nothing left to update", not d.btn_all.isEnabled() and d.bar.tabIcon(2).isNull())
grab(d, "6_updated")

# ── render pass on ──
PASS[0] = "FX"; d.draw(); pump()
check("a render pass on is said", d.pass_bar.isVisible() and "FX" in d.pass_lbl.text()); grab(d, "7_pass")
stm._passes_module = lambda fresh=False: NS(switch=lambda n: PASS.__setitem__(0, n) or [])
d.to_base(); check("Back to Base", not d.pass_bar.isVisible() and PASS[0] == "")

# ── another scene, and a tool that fails ──
stm.rt.maxFileName = "other.max"; L.rt.maxFileName = "other.max"; scan.clear(); d._back()
check("another scene: read again", not [r for r in d.rows if r["part"] == "Caches" and r["name"] != "No caches"])
d.close(); pump()
good = stm.CacheRigDialog
class Broken: 
    def __init__(self, *a): raise RuntimeError("no cacherig.ms")
stm.CacheRigDialog = Broken
d = mgr._open_shot(); pump(); d.go("Caches"); pump()
check("a tool that can't start says why, the rest works", "no cacherig.ms" in d.wait.text() and d.light is not None and [r["state"] for r in d.rows if r["part"] == "Caches"] == ["problem"])
stm.CacheRigDialog = good; d.close(); pump()
print(len(fails), "failures", fails); sys.exit(bool(fails))
