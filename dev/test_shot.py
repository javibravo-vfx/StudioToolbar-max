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
cache = lambda n, st, v, latest, xref="", pub=0, other=None: dict(name=n, state=st, version=v, latest=latest, xref=xref, published=pub, other=other, path="T:/" + n, nodes=["a", "b"], kinds=["AlembicObject"])
got = rows(([dict(name="AMB", versions={1}, latest=3, changed=2, missing=0, errors=0, main=True)], ["LGT_a"]),
           [dict(name="car", version=4, latest=4, kept=[], changes=0), dict(name="road", version=None, latest=2, kept=[], changes=0), dict(name="box", version=None, latest=None, kept=[], changes=0)],
           [cache("a.abc", "missing", 1, 2), cache("b.abc", "update", 1, 2), cache("c.abc", "update", 1, 2, "T:/fx.max"), cache("d.abc", "ok", 3, 3)],
           [dict(quality="final", name="ERSO", version=1, latest=2, changed=None), dict(quality="preview", name="ERSO", version=1, latest=1, changed=3)])
check("list: states", [r["state"] for r in got] == ["update", "none", "ok", "none", "none", "problem", "update", "none", "ok", "update", "ok"], [(r["name"], r["state"]) for r in got])
check("list: words", [got[i]["text"] for i in (0, 2, 3, 4, 7, 9, 10)] == ["v003 available  ·  2 local changes", "Latest version", "Not linked  ·  v002 published",
      "Not published", "v002 available  ·  in fx.max", "v002 available", "3 local changes"], [r["text"] for r in got])
many = rows(([], []), [], [cache(f"{i}.abc", "ok", 1, 1) for i in range(50)] + [cache("z.abc", "update", 1, 2)], [])
check("list: many caches up to date share a row", [r["name"] for r in many if r["part"] == "Caches"] == ["z.abc", "50 caches more"], [r["name"] for r in many])
check("list: what each one is", got[1]["inside"] == [("LGT_a", "")] and got[5]["detail"] == "2 objects  ·  Alembic", [r["detail"] for r in got])
check("list: a part that can't be read says so", [r["state"] for r in rows()] == ["problem"] * 4)

# ── a scene: rig v001 with v002 published, asset, caches, profile ──
root, proj = tempfile.mkdtemp(), tempfile.mkdtemp()
B.root = root; B.proj = proj; B.T.root = root
RIG = "ERSO_5027_3100_AMB"
publish(root, RIG, [1.0, 2.0, 3.0]); publish(root, RIG, [1.0, 2.5, 3.0])
Classic = stm.LightRigDialog; Classic.MIX_ICON = stm.G_LIGHTRIG
Classic.ROW_ICONS = {k: stm.menu_icon(g, base="#a8a8a8") for k, g in dict(profile=stm.G_RENDER, size=stm.G_OVERSCAN, quality=stm.G_QUALITY, settings=stm.G_GEAR, passes=stm.G_PASSES, dot=stm.G_DOT, engine=stm.G_ENGINE).items()}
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
def dot(i):
    im = d.bar.tabIcon(i).pixmap(56, 40).toImage(); c = im.pixelColor(im.width() * 5 // 56, im.height() // 2).name()
    return {"#efb75a": "newer", "#f28378": "check"}.get(c, "")
check("every tab has its icon, with a dot when something is newer", [dot(i) for i in range(5)] == ["", "newer", "newer", "newer", "newer"], [dot(i) for i in range(5)])
kids = lambda it: [it.child(i) for i in range(it.childCount())]
heads = lambda: [d.view.topLevelItem(i) for i in range(d.view.topLevelItemCount())]
check("the four tools, with their things", [(h.text(0), [k.text(0) for k in kids(h)]) for h in heads()] ==
      [("Lights", [RIG]), ("Shading", ["Ambulance"]), ("Caches", ["drift_v007.abc", "dust_v003.vdb"]), ("Render", ["ERSO  ·  Final"])], [[k.text(0) for k in kids(h)] for h in heads()])
check("what is newer has its button", [bool(d.view.itemWidget(k, 5)) for h in heads() for k in kids(h)] == [True, True, True, False, True])
check("what this shot changed, by name", [k.text(0) for k in kids(kids(heads()[0])[0])] == ["Lamp2"] and kids(kids(heads()[0])[0])[0].text(2) != "")
check("what it changed starts folded, and stays as left", not kids(heads()[0])[0].isExpanded())
kids(heads()[0])[0].setExpanded(True); d.draw(); check("opened by hand: stays open", kids(heads()[0])[0].isExpanded()); kids(heads()[0])[0].setExpanded(False)
walks = []; real_scan = S.assets_in_scene; S.assets_in_scene = lambda: (walks.append(1), real_scan())[1]
d._back(); d._later(); check("coming back doesn't go through every object", not walks and ("Shading", "Ambulance") in line())
d.refresh(); check("Refresh does", len(walks) == 1); S.assets_in_scene = real_scan
check("how many, and from where", d.rows[0]["detail"] == "3 lights" and d.rows[1]["detail"] == "3 objects  ·  3 materials" and d.rows[1]["made"].startswith("2700"), [(r["detail"], r["made"]) for r in d.rows])
heads()[2].setExpanded(False); d.draw(); check("a closed group stays closed", not heads()[2].isExpanded() and heads()[0].isExpanded()); heads()[2].setExpanded(True)
check("Shading isn't read until it is needed", not hasattr(d.shading, "_loaded_file"))
check("its icon and name on top", any(l.text() == "Shot Rig" and l.isVisible() for l in d.findChildren(W.QLabel, "tool_title")))
check("one title only", len([l for l in d.findChildren(W.QLabel, "tool_title") if l.isVisible()]) == 1)
check("one top bar: shot, Preview and Final", d.light.head.isVisible() and d.light.btn_final.isVisible() and d.light.shot.text() == CTX["shot"])
grab(d, "1_shot")

# ── pages ──
for name, w in (("Lights", d.light), ("Shading", d.shading), ("Caches", d.caches), ("Render", d.light)):
    d.go(name); pump()
    check(f"page {name}", d.stack.currentWidget() is w and w.isVisible() and not w.isWindow() and w.width() == d.stack.width() and w.pos().x() == 0, (w.isWindow(), w.size(), w.pos()))
    check(f"page {name}: no Close of its own", not [b for b in w.findChildren(W.QPushButton) if b.text() == "Close" and b.isVisible()])
    grab(d, {"Lights": "2_lights", "Shading": "3_shading", "Caches": "4_caches", "Render": "5_render"}[name])
def shades(name):
    """Page, box, list and header of that tab, as painted."""
    d.go(name); pump()
    tree = {"Shot": d.view, "Lights": d.light.list, "Shading": d.shading.t_mat, "Caches": d.caches.view, "Render": d.light.rtree}[name]
    im = d.grab().toImage(); at = lambda w, x, y: im.pixelColor(w.mapTo(d, QtCore.QPoint(x, y))).name()
    return (im.pixelColor(4, d.height() - 200).name(), at(tree, -6, tree.height() // 2), at(tree, tree.width() // 2, tree.height() - 40),
            at(tree.header(), tree.header().width() - 12, 4))
seen = {n: shades(n) for n in d.PAGES}
check("the five tabs have the same backgrounds", len(set(seen.values())) == 1, seen)
d.go("Render"); pump()
check("Render shows its settings, with Project next to it", d.light.tabs.currentIndex() == 1 and d.light.tabs.tabBar().isVisible() and not d.light.tabs.isTabVisible(0))
d.go("Lights"); pump(); check("the hint about lights is only there", "Right-click Rig" in d.light.sum_lbl.text())
d.go("Render"); pump(); check("Render doesn't talk about lights", not d.light.sum_lbl.text()); d.go("Lights"); pump()
check("Lights hides them", d.light.tabs.currentIndex() == 0 and not d.light.tabs.tabBar().isVisible())
d.go("Shot"); pump()
d.view.itemDoubleClicked.emit(kids(heads()[1])[0], 0); pump()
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
check("nothing left to update", not d.btn_all.isEnabled() and dot(2) == "")
grab(d, "6_updated")

# ── render pass on ──
PASS[0] = "FX"; d.draw(); pump()
check("a render pass on is said", d.pass_bar.isVisible() and "FX" in d.pass_lbl.text()); grab(d, "7_pass")
stm._passes_module = lambda fresh=False: NS(switch=lambda n: PASS.__setitem__(0, n) or [])
d.to_base(); check("Back to Base", not d.pass_bar.isVisible() and PASS[0] == "")

# ── the Render list ──
d.go("Render"); pump()
t = d.light.rtree
tops = lambda: {t.topLevelItem(i).text(0): t.topLevelItem(i) for i in range(t.topLevelItemCount())}
prof = {k.text(0): k for k in kids(tops()["Profiles"])}
check("Render: its groups", list(tops())[:4] == ["Profiles", "Engine", "Size", "Quality"] and "Other settings" in tops(), list(tops()))
check("Render: its icons", all(not i.icon(0).isNull() for i in tops().values()))
check("Render: both profiles, with their state", prof["ERSO  ·  Final"].text(2) == "Latest version" and "in use" in prof["ERSO  ·  Final"].text(3) and prof["Preview"].text(2) == "Not published yet", [(k, v.text(2)) for k, v in prof.items()])
VRAY.noise = 0.5; d.light._refresh_render()
rest = {k.text(0): k for k in kids(tops()["Other settings"])}
check("Render: what differs, with both values", (rest["noise"].text(2), rest["noise"].text(3), rest["noise"].text(4)) == ("Changed here", "0.5", "0.01"), [[k.text(c) for c in range(5)] for k in rest.values()])
VRAY.moblur_geomSamples = 5; VRAY.imageSampler_fireflyRemoval_on = True; VRAY.fireflyRemovalStrength = 0.5; d.light._refresh_render()
q = [k.text(0) for k in kids(tops()["Quality"])]
check("Render: motion blur samples and fireflies in Quality", q[-2:] == ["Firefly removal", "Firefly removal strength"] and q.index("Motion blur samples") == q.index("Motion blur") + 1, q)
check("Render: their values", {k.text(0): k.text(3) for k in kids(tops()["Quality"])}["Motion blur samples"] == "5")
del VRAY.moblur_geomSamples, VRAY.imageSampler_fireflyRemoval_on, VRAY.fireflyRemovalStrength; d.light._refresh_render()
rest = {k.text(0): k for k in kids(tops()["Other settings"])}
check("Render: the rest folded in one row", any(n.endswith(" settings") and not k.isExpanded() and k.childCount() for n, k in rest.items()), list(rest))
rest["noise"].setSelected(True); check("Render: a row still stands for its setting", d.light._render_keys_selected() == ["r:noise"], d.light._render_keys_selected())
VRAY.noise = 0.01
box = t.itemWidget({k.text(0): k for k in kids(tops()["Profiles"])}["ERSO  ·  Final"], 1)
box.setCurrentIndex(1); box.activated.emit(1); pump(); pump()
final = {k.text(0): k for k in kids(tops()["Profiles"])}["ERSO  ·  Final"]
check("Render: another version, chosen in its row", d.light.profile_refs["final"] == ["ERSO", 1] and final.text(2) == "v002 available", (d.light.profile_refs, final.text(2)))
cell = t.itemWidget(final, 5); check("Render: its buttons", [b.text() for b in cell.findChildren(W.QPushButton)] == ["Update…", "Publish…"])
d.light._load_sources("current")

import stm_rig_ui
check("the renderer's name", [stm_rig_ui.engine_name(c) for c in ("V_Ray_7__update_3_1", "V_Ray_GPU_7__update_3", "V_Ray_6_Hotfix_3", "Arnold", "")]
      == ["V-Ray CPU 7 · update 3.1", "V-Ray GPU 7 · update 3", "V-Ray CPU 6 Hotfix 3", "Arnold", ""], [stm_rig_ui.engine_name(c) for c in ("V_Ray_7__update_3_1", "V_Ray_GPU_7__update_3", "V_Ray_6_Hotfix_3")])
check("the renderer at the top and in Render", d.engine.text() == "VRay CPU" and tops()["Engine"].text(2) == "As in the profile", (d.engine.text(), tops()["Engine"].text(2)))
VRAY.kind = "V_Ray_GPU_7__update_3"; d._back(); d.light._refresh_render()
check("another renderer", d.engine.text() == "V-Ray GPU 7 · update 3" and tops()["Engine"].text(2) == "Another engine", (d.engine.text(), tops()["Engine"].text(2)))
VRAY.kind = "VRay"; d._back(); d.light._refresh_render()

# ── in Preview: publish it as Final, and the Light Selects ──
d.light._set_quality("preview"); d.light._refresh_render(); pump()
row = {k.text(0).split("  ·  ")[-1]: k for k in kids(tops()["Profiles"])}
label = lambda q: [b.text() for b in (t.itemWidget(row[q], 5) or W.QWidget()).findChildren(W.QPushButton)]
check("Render, in Preview: its button in the row of Final", label("Final")[-1:] == ["Publish Preview as Final…"] and label("Preview")[-1:] == ["Publish…"], (label("Final"), label("Preview")))
b = t.itemWidget(row["Final"], 5).findChildren(W.QPushButton)[-1]
check("Render: the button fits", b.width() >= b.sizeHint().width() and b.mapTo(t.viewport(), QtCore.QPoint(b.width(), 0)).x() <= t.viewport().width(), (b.width(), b.sizeHint().width(), t.viewport().width()))
grab(d, "8_preview_as_final"); d.light._set_quality("final"); d.light._refresh_render(); pump()

# ── columns and folders stay as they were left ──
d.go("Shot"); d.view.setColumnWidth(0, 411); heads()[2].setExpanded(False)
d.light.list.setColumnWidth(0, 277); d.caches.view.setColumnWidth(0, 333); d.shading.t_mat.setColumnWidth(0, 301); t.setColumnWidth(0, 345)
tops()["Size"].setExpanded(False); d.light._refresh_render(); check("a refresh keeps what is folded", not tops()["Size"].isExpanded())
size = (d.width(), d.height()); d.close(); pump()
d = mgr._open_shot(); pump(); t = d.light.rtree
check("columns as they were left", (d.view.columnWidth(0), d.light.list.columnWidth(0), d.caches.view.columnWidth(0), d.shading.t_mat.columnWidth(0), t.columnWidth(0)) == (411, 277, 333, 301, 345),
      (d.view.columnWidth(0), d.light.list.columnWidth(0), d.caches.view.columnWidth(0), d.shading.t_mat.columnWidth(0), t.columnWidth(0)))
check("folders as they were left", not heads()[2].isExpanded() and heads()[0].isExpanded()); d.go("Render"); pump(); check("also in Render", not tops()["Size"].isExpanded())
d.go("Shot"); heads()[2].setExpanded(True); pump()

# ── the buttons at the bottom ──
feet = {}
for name in d.PAGES:
    d.go(name); pump(); grab(d, "foot_" + name)
    f = next(w for w in d.findChildren(QtWidgets.QWidget, "footer") if w.isVisible())
    feet[name] = [(b.text(), b.height()) for b in f.findChildren(QtWidgets.QPushButton) if b.isVisible()]
check("bottom buttons: one height", {h for v in feet.values() for _, h in v} == {30}, feet)
check("bottom buttons: the lights' only in Lights", [t for t, _ in feet["Lights"]] == ["Rename lights…", "Backup ▾", "Refresh", "Publish version…", "Check updates…"] and [t.strip("● ") for t, _ in feet["Render"]] == ["Revert selected…", "Refresh", "Sync render…"], feet)

d.light._mark_render_sync(True); d.go("Render"); pump(); grab(d, "foot_pending")
check("Sync render: pending is a dot, same look as Sync", d.light.sync_render_button.text().startswith("●") and d.light.sync_render_button.styleSheet() == d.shading.b_main.styleSheet())
d.light._mark_render_sync(False)

# ── Rename lights: a button of Lights ──
d.go("Lights"); pump(); grab(d, "rename_button")
said = []
def shown(dlg): said.append([(r["old_name"], r["new_name"]) for r in dlg.rows]); grab(dlg, "rename"); dlg._apply()
stm.LightRigCleanupDialog.exec = shown
b = next((b for b in d.light.findChildren(QtWidgets.QPushButton) if b.text() == "Rename lights…"), None)
check("Rename lights is a visible button", b is not None and b.isVisible())
rigs = lambda: {k: (r["rig"], r["here"]) for k, r in d.light.model.rows.items()}
was = rigs(); b.click(); pump()
check("Rename lights: every light named", said and said[0] and {str(n.name) for n in L.all_light_nodes()} >= {x[1] for x in said[0]} and "renamed" in d.light.sum_lbl.text(), (said, d.light.sum_lbl.text()))
check("Rename lights: they stay in their rig", rigs().keys() == was.keys() and all(rigs()[k][0] == was[k][0] and rigs()[k][1] for k in was) and not any(r.get("error") for r in d.light.model.rows.values()), (was, rigs()))
m = d.light.model; names = {str(n.name) for n in nodes if L.is_light(n)}
check("Rename lights: a change of the shot, until it is published", all(R.NAME in r["keys"] for r in m.managed()), [(r["name"], r["keys"]) for r in m.managed()])
v = m.latest(RIG); new, mapped = m.publication(RIG, list(m.managed()), "ERSO_5027_3100"); m.commit_publication(new, mapped); d.light.refresh(); m = d.light.model
check("Rename lights: published with the new names", m.latest(RIG) == v + 1 and {l["name"] for l in m.library(RIG, v + 1).values()} >= names, (names, [l["name"] for l in m.library(RIG, m.latest(RIG)).values()]))
check("Rename lights: and nothing pending after", not any(R.NAME in r["keys"] for r in m.managed()), [(r["name"], r["keys"]) for r in m.managed()])
b.click(); check("Rename lights: twice changes nothing", all(a == z for a, z in said[-1]), said[-1])
d.go("Shot"); pump()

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
