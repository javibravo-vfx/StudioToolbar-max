"""Tool windows (Overscan, Bake Camera), Image Plane menu and the menus' look.
    QT_QPA_PLATFORM=offscreen python dev/test_tools.py StudioToolbar-max.py
"""
import sys, os, math, types, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
from PySide6 import QtWidgets, QtCore

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)

import re
def source_version(path):
    with open(path, encoding="utf-8-sig") as src:
        return re.search(r'^VERSION\s*=\s*"([^"]+)"', src.read(), re.M).group(1)

check("Rig panel version matches toolbar",
      source_version(SRC) == source_version(os.path.join(os.path.dirname(SRC), "tools", "stm_rig_ui.py")))

captured = {}
pick = {"text": None}
_RM = QtWidgets.QMenu
class FM(_RM):
    def exec(self, *a, **k):
        out = []
        for x in self.actions():
            w = x.defaultWidget() if isinstance(x, QtWidgets.QWidgetAction) else None
            out.append(" ".join(l.text() for l in w.findChildren(QtWidgets.QLabel)) if w is not None else x.text())
        captured["items"] = out
        captured["acts"] = list(self.actions())
        if pick["text"]:
            for x in self.actions():
                if x.text().startswith(pick["text"]) and x.isEnabled():
                    x.trigger(); return x
        return None
QtWidgets.QMenu = FM

@contextlib.contextmanager
def nullctx(*a, **k): yield
pymxs.undo = nullctx
pymxs.animate = nullctx

class Cam:
    def __init__(self, name, **p):
        self.name = name
        for k, v in p.items(): setattr(self, k, v)
rt.camera = "CAMERA"
rt.superClassOf = lambda o: "CAMERA" if isinstance(o, Cam) else "GEOMETRY"
rt.redrawViews = lambda: None
mgr = stm.StudioToolbar(parent=MAIN)

# 1 — Overscan math: Free camera widens FOV, Physical / V-Ray widen the film back
free = Cam("free", fov=40.0)
stm.overscan_camera(free, 1.1)
exp = math.degrees(2 * math.atan(math.tan(math.radians(40) / 2) * 1.1))
check("overscan: Free camera FOV", abs(free.fov - exp) < 1e-9, str(free.fov))
phys = Cam("phys", film_width_mm=36.0, focal_length_mm=35.0, fov=54.0)
stm.overscan_camera(phys, 1.1)
check("overscan: Physical widens film, keeps focal and FOV param", abs(phys.film_width_mm - 39.6) < 1e-9 and phys.focal_length_mm == 35.0 and phys.fov == 54.0)
vray = Cam("vray", film_width=36.0, focal_length=40.0)
stm.overscan_camera(vray, 1.2)
check("overscan: V-Ray widens film_width", abs(vray.film_width - 43.2) < 1e-9 and vray.focal_length == 40.0)

wide = lambda f, k: math.degrees(2 * math.atan(math.tan(math.radians(f) / 2) * k))
for nm, fw in (("Physical", "film_width_mm"), ("V-Ray", "film_width")):
    c = Cam("spec", focal_length=40.0, focal_length_mm=40.0, specify_fov=True, fov=50.0, **{fw: 36.0})
    stm.overscan_camera(c, 1.1)
    check(f"overscan: {nm} with Specify FOV widens the FOV and the film", abs(c.fov - wide(50.0, 1.1)) < 1e-9 and abs(getattr(c, fw) - 39.6) < 1e-9)
    c = Cam("nospec", focal_length=40.0, focal_length_mm=40.0, specify_fov=False, fov=50.0, **{fw: 36.0})
    stm.overscan_camera(c, 1.1)
    check(f"overscan: {nm} without it leaves the FOV value alone", c.fov == 50.0)
sh = Cam("sh", film_width_mm=36.0, focal_length_mm=35.0, fov=54.0, horizontal_shift=10.0, vertical_shift=-5.0)
stm.overscan_camera(sh, 1.25)
check("overscan: Physical lens shift keeps its offset in mm", abs(sh.horizontal_shift * sh.film_width_mm - 360.0) < 1e-9 and abs(sh.vertical_shift * sh.film_width_mm + 180.0) < 1e-9)

# 2 — Overscan window: +10% in add mode, apply on a copy of the viewport camera
rt.renderWidth, rt.renderHeight = 1920, 1080
vcam = Cam("CAM_010", fov=50.0)
copies, setcam = [], []
def fake_copy(c):
    n = Cam(c.name, **{k: v for k, v in c.__dict__.items() if k != "name"}); copies.append(n); return n
rt.copy = fake_copy
rt.viewport = types.SimpleNamespace(getCamera=lambda: vcam, setCamera=lambda c: setcam.append(c))
dlg = mgr._open_overscan()
check("overscan window opens", isinstance(dlg, stm.OverscanDialog) and dlg.isVisible())
check("overscan: shows current size and camera", "1920 × 1080" in dlg.cur_lbl.text() and "CAM_010" in dlg.cam_lbl.text(), dlg.cam_lbl.text())
dlg._add_percent(10)
check("overscan: +10% → +192 × +108", (dlg.sp_w.value(), dlg.sp_h.value()) == (192, 108), f"{dlg.sp_w.value()} {dlg.sp_h.value()}")
dlg.mode_abs.setChecked(True)
check("overscan: final size mode shows 2112 × 1188", (dlg.sp_w.value(), dlg.sp_h.value()) == (2112, 1188))
dlg.mode_add.setChecked(True)
dlg._apply()
check("overscan: render size set", (rt.renderWidth, rt.renderHeight) == (2112, 1188))
check("overscan: copy made, renamed, put in the viewport, original untouched",
      copies and copies[0].name == "CAM_010_overscan" and setcam == [copies[0]] and vcam.fov == 50.0
      and abs(copies[0].fov - math.degrees(2 * math.atan(math.tan(math.radians(50) / 2) * 1.1))) < 1e-9)
check("overscan: same window when opened again", mgr._open_overscan() is dlg)
dlg.close()

# 3 — Bake Camera window over the MAXScript functions
inis = {}
rt.execute = lambda c: None
rt.fileIn = lambda p: None
rt.STM_BakeCam_ini = "x.ini"
rt.getINISetting = lambda f, s, k: inis.get(k, "")
rt.setINISetting = lambda f, s, k, v: inis.__setitem__(k, v)
rt.STM_BakeCam_types = lambda: [["Standard (Free Camera)", "free"], ["Physical Camera", "phys"]]
rt.Name = lambda n: n
src = Cam("abc_cam", film_width_mm=24.89)
rt.STM_BakeCam_source = lambda: src
rt.classOf = lambda o: "AlembicCamera"
rt.animationRange = types.SimpleNamespace(start=types.SimpleNamespace(frame=1001.0), end=types.SimpleNamespace(frame=1100.0))
calls = []
baked = Cam("abc_cam_BAKED")
rt.STM_BakeCam_bake = lambda *a: (calls.append(a), [baked, True, 100])[1]
rt.select = lambda o: None
bd = mgr._open_bake_camera()
check("bake window opens with the source", isinstance(bd, stm.BakeCameraDialog) and bd.src_lbl.text() == "abc_cam")
check("bake: frames from the animation range", (bd.sp_s.value(), bd.sp_e.value()) == (1001, 1100))
check("bake: film from a physical source", abs(bd.sp_film.value() - 24.89) < 1e-6)
check("bake: film off for Standard", not bd.sp_film.isEnabled())
bd.cb_type.setCurrentIndex(1)
check("bake: film on for Physical, type remembered", bd.sp_film.isEnabled() and inis.get("Type") == "phys")
bd._bake()
check("bake: calls STM_BakeCam_bake with the settings", calls and calls[-1][1] == "phys" and calls[-1][3:5] == (1001, 1100), str(calls[-1][1:5]))
check("bake: result line", "100 frames" in bd.info.text() and "FOV keys" in bd.info.text(), bd.info.text())
rt.STM_BakeCam_source = lambda: None
bd._refresh_source()
check("bake: no source → button off", not bd.bake_btn.isEnabled())
bd.close()

# 4 — Image Plane menu
class Mod:
    def __init__(s, n): s.name = n
icam = Cam("CAM_A", modifiers=[])
rt.selection = [icam]
mgr._open_image_plane_menu()
check("image plane: banner with the camera, create enabled",
      any("CAM_A" in t and "no image plane" in t for t in captured["items"])
      and next(a for a in captured["acts"] if a.text().startswith("Create")).isEnabled()
      and not next(a for a in captured["acts"] if a.text().startswith("Delete")).isEnabled())
called = []
rt.STM_IP_create = lambda: (called.append("create"), "Image Plane added: pick the image in the modifier")[1]
pick["text"] = "Create"; mgr._open_image_plane_menu(); pick["text"] = None
check("image plane: create runs STM_IP_create, status", called == ["create"] and "added" in mgr.status_lbl.text().lower() or "Image Plane" in mgr.status_lbl.text())
icam.modifiers = [Mod("Image Plane")]
mgr._open_image_plane_menu()
check("image plane: with a plane → controls + delete enabled, create off",
      not next(a for a in captured["acts"] if a.text().startswith("Create")).isEnabled()
      and next(a for a in captured["acts"] if a.text().startswith("Delete")).isEnabled())
rt.selection = []
mgr._open_image_plane_menu()
check("image plane: no camera → note, all off", any("Select one camera" in t for t in captured["items"])
      and not any(a.isEnabled() for a in captured["acts"] if a.text()))

# 5 — the bar: every panel the same height
panels = [f for f in mgr.findChildren(QtWidgets.QFrame) if f.objectName() == "stm_panel"]
check("bar: 7 panels, all PANEL_H tall", len(panels) == 7 and all(p.height() == stm.PANEL_H or p.maximumHeight() == stm.PANEL_H for p in panels),
      str([p.maximumHeight() for p in panels]))

# 6 — presets: 💾 inside the field only when there is something new; ×2 / ½ / delete in the menu
mgr.res_w.setValue(1998); mgr.res_h.setValue(1080); app = QtWidgets.QApplication.instance(); app.processEvents()
mgr.res_note.setText("Flat 1.85")
check("res: save icon shows for a new label", mgr.res_save_act.isVisible())
mgr._manual_save_res()
check("res: save icon hides once saved", not mgr.res_save_act.isVisible())
mgr._show_res_menu()
check("res menu: scale + this size + delete", any(t.startswith("Double") for t in captured["items"]) and any(t.startswith("Half") for t in captured["items"])
      and any("Delete preset “Flat 1.85”" in t for t in captured["items"]), str(captured["items"][:8]))
pick["text"] = "Double"; mgr._show_res_menu(); pick["text"] = None
check("res menu: double from the menu", (mgr.res_w.value(), mgr.res_h.value()) == (3996, 2160))
mgr.film_spin.setValue(30.0); mgr.film_note.setText("My lens"); app.processEvents()
check("film: save icon for a new label", mgr.film_save_act.isVisible())
pick["text"] = "Save as"; mgr._show_film_menu(); pick["text"] = None
check("film: saved from the menu, icon hides", not mgr.film_save_act.isVisible()
      and any(abs(p["v"] - 30.0) < 1e-6 and p["n"] == "My lens" for p in mgr.state["film_presets"]))
check("no save / delete / ×2 / ½ buttons on the bar", not any(hasattr(mgr, a) for a in ("res_s", "res_d", "film_s", "film_d", "res_x2_btn", "res_d2_btn")))
check("pipeline combos: icon on every entry", all(cb.count() == 0 or not cb.itemIcon(0).isNull()
      for cb in (mgr.project_cb, mgr.sequence_cb, mgr.shot_cb, mgr.task_cb)))

# 7 — SuperAttach window over tools/STM_SuperAttach.ms
class Obj:
    def __init__(s, n, sup): s.name, s._sup = n, sup
rt.GeometryClass = "GEOMETRY"; rt.Shape = "SHAPE"
rt.superClassOf = lambda o: getattr(o, "_sup", "CAMERA" if isinstance(o, Cam) else "GEOMETRY")
rt.selection = [Obj("a", "GEOMETRY"), Obj("b", "GEOMETRY"), Obj("s", "SHAPE")]
runs, norms = [], []
rt.STM_SA_run = lambda *a: (runs.append(a), "Attached into a")[1]
rt.STM_SA_normals = lambda m: (norms.append(m), "Normals specified: a")[1]
sa = mgr._open_superattach()
check("superattach window opens, counts the selection", isinstance(sa, stm.SuperAttachDialog) and sa.sel_lbl.text() == "3 objects"
      and "2 geometry" in sa.sel_sub.text() and "1 shape" in sa.sel_sub.text(), sa.sel_sub.text())
check("superattach: normals off with 3 selected", not sa.btn_spec.isEnabled())
sa.seg_method.button(2).setChecked(True); sa.chk_layer.setChecked(True); sa.sp_seq.setValue(150)
sa._attach()
check("superattach: STM_SA_run(type, method, shapes, layer, seq)", runs and runs[-1] == (1, 2, False, True, 150), str(runs[-1:]))
check("superattach: result line + status", sa.info.text() == "Attached into a" and "Attached" in mgr.status_lbl.text())
sa.seg_type.button(3).setChecked(True)
check("superattach: splines turn method + shapes off", not sa.seg_method.button(2).isEnabled() and not sa.chk_shapes.isEnabled())
sa._attach()
check("superattach: splines always method 1", runs[-1][:2] == (3, 1))
rt.selection = [Obj("a", "GEOMETRY")]; sa._refresh()
check("superattach: normals on with one object", sa.btn_spec.isEnabled())
sa._normals("specify")
check("superattach: normals call", norms == ["specify"] and "specified" in sa.info.text())
sa.close()
sa2 = mgr._open_superattach()
check("superattach: settings remembered", sa2.seg_type.checkedId() == 3 and sa2.chk_layer.isChecked() and sa2.sp_seq.value() == 150)
sa2.close()
import tempfile, json
# Scripts: your scripts (scripts\ and the old max\tools), the toolbar's own tool folders skipped
td = tempfile.mkdtemp(); open(os.path.join(td, "STM_DrivingLab.ms"), "w").close(); open(os.path.join(td, "Other.ms"), "w").close()
os.makedirs(os.path.join(td, "superattach")); open(os.path.join(td, "superattach", "superattach.ms"), "w").close()
os.makedirs(os.path.join(td, "MyStuff")); open(os.path.join(td, "MyStuff", "Thing.ms"), "w").close()
opened, ran = [], []
mgr._open_drivinglab = lambda folder=None: opened.append(("dl", folder))
mgr._run_smart_script = lambda p: ran.append(p)
m2 = stm.styled_menu(mgr); mgr._fill_tools_menu(m2, td, skip=stm.BUILTIN_TOOLS)
names = [a.text() for a in m2.actions()]
check("Scripts: the toolbar's tool folders are skipped in max\\tools", "Superattach" not in names and "superattach" not in names, str(names))
check("Scripts: your subfolders stay as submenus", "My Stuff" in names or "MyStuff" in names, str(names))
for a in m2.actions():
    if a.text() == "Driving Lab": a.trigger()
    if a.text() == "Other": a.trigger()
open(os.path.join(td, "drivinglab_ui.py"), "w").close()
m3 = stm.styled_menu(mgr); mgr._fill_tools_menu(m3, td)
check("TOOLS: *_ui.py (a tool's window file) is not listed", not any("ui" in a.text().lower() for a in m3.actions()), str([a.text() for a in m3.actions()]))
check("Scripts: DrivingLab opens its window from its folder, other scripts run",
      opened == [("dl", td)] and ran and ran[-1].endswith("Other.ms"), f"{opened} {ran}")
td2 = tempfile.mkdtemp(); open(os.path.join(td2, "DrivingLab.ms"), "w").close()
opened.clear(); m4 = stm.styled_menu(mgr); mgr._fill_tools_menu(m4, td2)
for a in m4.actions():
    if a.text() == "Driving Lab": a.trigger()
check("Scripts: DrivingLab.ms (2.7.2+, no STM_) opens its window too", opened == [("dl", td2)], f"{opened} {[a.text() for a in m4.actions()]}")

# Built-in tools by kind of work
sa_open = []
mgr._open_superattach = lambda: sa_open.append(1)
m4 = stm.styled_menu(mgr); mgr._add_builtin_tools(m4)
names = [a.text() for a in m4.actions() if a.text()]
for t in ("Overscan", "Bake Camera", "Remove Background", "PBR Material Builder", "HDRI Library", "Turntable", "Shot Rig", "Render Passes", "Preflight", "Magic Tools", "Super Attach",
          "Studio Library", "Show Textures (toggle)"):
    check(f"TOOLS ▾ lists {t}", t in names, str(names))
for a in m4.actions():
    if a.text() == "Super Attach": a.trigger()
    if a.text() == "Studio Library": a.trigger()
check("Super Attach opens its window; Studio Library runs its script",
      sa_open == [1] and ran[-1] == stm.PATH_LIBRARY, f"{sa_open} {ran[-1]}")

# Add-ons: <root>\addons\<name>\addon.json
ad = tempfile.mkdtemp()
os.makedirs(os.path.join(ad, "Max2ALL")); os.makedirs(os.path.join(ad, "StudioOutliner")); os.makedirs(os.path.join(ad, "NoManifest"))
json.dump({"name": "Max2ALL", "version": "1.2.0", "entry": "Max2ALL.ms", "description": "Send to other apps"},
          open(os.path.join(ad, "Max2ALL", "addon.json"), "w"))
json.dump({"name": "Studio Outliner", "command": "StudioOutliner.toggle()", "glyph": "magic"},
          open(os.path.join(ad, "StudioOutliner", "addon.json"), "w"))
found = stm.StudioToolbar.list_addons(ad)
check("add-ons: only folders with addon.json", [d["name"] for _, d in found] == ["Max2ALL", "Studio Outliner"], str(found))
stm.ADDONS_DIR = ad
executed = []
_exec = rt.execute
rt.execute = lambda c: executed.append(c)
m5 = stm.styled_menu(mgr); n = mgr._add_addons(m5)
for a in m5.actions():
    if a.text().split("\t")[0] == "Max2ALL": a.trigger()
    if a.text() == "Studio Outliner": a.trigger()
rt.execute = _exec
check("add-ons: listed with their version", n == 2 and "Max2ALL\tv1.2.0" in [a.text() for a in m5.actions()], str([a.text() for a in m5.actions()]))
check("add-ons: entry runs as a script, command runs as MAXScript",
      ran[-1].endswith(os.path.join("Max2ALL", "Max2ALL.ms")) and executed == ["StudioOutliner.toggle()"], f"{ran[-1]} {executed}")
stm.ADDONS_DIR = os.path.join(tempfile.mkdtemp(), "none")
m6 = stm.styled_menu(mgr)
check("add-ons: no folder → no section", mgr._add_addons(m6) == 0)

# SCRIPTS ▾: plugins (addon.json) + your scripts in scripts\max; the 3.0 folders until the installer moves them
root = tempfile.mkdtemp()
smax = os.path.join(root, "scripts", "max"); os.makedirs(os.path.join(smax, "Max2ALL")); os.makedirs(os.path.join(smax, "mis_cosas"))
json.dump({"name": "Max2ALL", "version": "1.0.0", "entry": "launch.py"}, open(os.path.join(smax, "Max2ALL", "addon.json"), "w"))
open(os.path.join(smax, "Max2ALL", "launch.py"), "w").write("#")
open(os.path.join(smax, "rename_all.ms"), "w").write("-- renames")
open(os.path.join(smax, "mis_cosas", "fix_uvs.py"), "w").write("#")
os.makedirs(os.path.join(root, "scripts", "blender")); open(os.path.join(root, "scripts", "blender", "b.py"), "w").write("#")
open(os.path.join(root, "scripts", "old_loose.ms"), "w").write("--")
os.makedirs(os.path.join(root, "addons", "DrivingLab"))
json.dump({"name": "DrivingLab", "version": "2.7.1", "entry": "STM_DrivingLab.ms"}, open(os.path.join(root, "addons", "DrivingLab", "addon.json"), "w"))
stm.SCRIPTS_ROOT, stm.SCRIPTS_DIR, stm.ADDONS_DIR = os.path.join(root, "scripts"), smax, smax
stm.LEGACY_ADDONS_DIR = os.path.join(root, "addons")
_tools0 = stm.TOOLS_DIR; stm.TOOLS_DIR = os.path.join(root, "none")
made = []
_sm = stm.styled_menu
stm.styled_menu = lambda parent: made.append(_sm(parent)) or made[-1]
_exec0 = QtWidgets.QMenu.exec
QtWidgets.QMenu.exec = lambda self, *a: None
mgr._open_scripts_menu()
QtWidgets.QMenu.exec = _exec0; stm.styled_menu = _sm
def texts(m):
    out = []
    for a in m.actions():
        w = a.defaultWidget() if isinstance(a, QtWidgets.QWidgetAction) else None
        lab = w if isinstance(w, QtWidgets.QLabel) else (w.findChild(QtWidgets.QLabel) if w else None)
        out.append(lab.text() if lab is not None else a.text().split("\t")[0])
        if a.menu():
            out += ["  " + t for t in texts(a.menu())]
    return out
tx = texts(made[-1])
print("SCRIPTS ▾:", tx)
check("SCRIPTS ▾: no plugins there (they are in TOOLS ▾)", "Max2ALL" not in tx and "DrivingLab" not in tx, tx)
check("SCRIPTS ▾: your scripts (loose, in a folder, the 3.0 scripts folder)", any("rename" in t.lower() for t in tx)
      and any("fix" in t.lower() for t in tx) and any("old" in t.lower() for t in tx), tx)
check("SCRIPTS ▾: a first-level folder is a title (no submenu), no other DCC's scripts",
      "MIS COSAS" in tx and not any(t.startswith("  ") for t in tx) and not any(t.strip().upper() == "BLENDER" or t.strip() == "B" for t in tx), tx)
check("SCRIPTS ▾: loose scripts before the titles", tx.index("MIS COSAS") > max(i for i, t in enumerate(tx) if "rename" in t.lower()), tx)
# only the first level is read; same folder name in scripts\max and max\tools: one title
os.makedirs(os.path.join(smax, "rigging", "deep")); open(os.path.join(smax, "rigging", "deep", "hidden.ms"), "w").write("--")
open(os.path.join(smax, "rigging", "wheel_tool.ms"), "w").write("--")
old_tools = os.path.join(root, "max", "tools"); os.makedirs(os.path.join(old_tools, "Rigging"))
open(os.path.join(old_tools, "Rigging", "old_rig.ms"), "w").write("--")
stm.TOOLS_DIR = old_tools
gr = mgr._script_groups()
print("groups:", [(t, [x[0] for x in it]) for t, it in gr])
rig = [it for t, it in gr if t.lower() == "rigging"]
check("SCRIPTS ▾: one title per folder name, its scripts merged", len(rig) == 1 and len(rig[0]) == 2, str(gr))
check("SCRIPTS ▾: deeper folders are not read", not any("hidden" in x[1] for _, it in gr for x in it), str(gr))
made.clear(); stm.styled_menu = lambda parent: made.append(_sm(parent)) or made[-1]
QtWidgets.QMenu.exec = lambda self, *a: None
mgr._open_tools_menu()
QtWidgets.QMenu.exec = _exec0; stm.styled_menu = _sm
tt = texts(made[-1])
print("TOOLS ▾:", tt)
check("TOOLS ▾: Image Plane, Paste From, Send To, Shortcuts…; no scripts there",
      all(x in tt for x in ("Image Plane", "Paste From", "Send To", "Shortcuts…")) and not any("rename" in t.lower() for t in tt), tt)
check("TOOLS ▾: plugins by task — Max2ALL in Exchange (after Send To), DrivingLab in Rigging",
      tt.index("EXCHANGE") < tt.index("Send To") < tt.index("Max2ALL") < tt.index("RIGGING") < tt.index("DrivingLab"), tt)
check("TOOLS ▾: the shot first, then render and lookdev",
      tt[0] == "SHOT" and tt.index("Shot Rig") < tt.index("Render Passes") < tt.index("Preflight")
      < tt.index("LOOKDEV") < tt.index("HDRI Library") < tt.index("Turntable") < tt.index("CAMERA"), tt)
check("TOOLS ▾: the tabs of Shot Rig aren't listed again", not {"Light Rig", "Lookdev Rig", "Cache Rig", "RENDER"} & set(tt), tt)
mt = os.path.join(root, "max", "tools"); os.makedirs(os.path.join(mt, "StudioOutliner"), exist_ok=True)
json.dump({"name": "Studio Outliner", "version": "0.3.1", "command": "x"}, open(os.path.join(mt, "StudioOutliner", "addon.json"), "w"))
stm.ADDONS_DIR, stm.TOOLS_DIR = mt, mt
made.clear(); stm.styled_menu = lambda parent: made.append(_sm(parent)) or made[-1]
QtWidgets.QMenu.exec = lambda self, *a: None
mgr._open_tools_menu()
QtWidgets.QMenu.exec = _exec0; stm.styled_menu = _sm
tt = texts(made[-1])
check("TOOLS ▾: plugins of max\\tools (3.3) and of scripts\\max (until moved) — Studio Outliner in Scene",
      tt.index("SCENE") < tt.index("Studio Outliner") and "Max2ALL" in tt, tt)
gr = mgr._script_groups()
check("SCRIPTS ▾: a plugin folder of max\\tools is not a script folder", not any(t.lower().startswith("studio") for t, _ in gr), str(gr))
s1 = os.path.join(smax, "Thing"); os.makedirs(s1)
json.dump({"name": "Thing", "entry": "t.ms", "category": "lighting"}, open(os.path.join(s1, "addon.json"), "w"))
json.dump({"name": "NoCat", "entry": "n.ms"}, open(os.path.join(smax, "mis_cosas", "addon.json"), "w"))
made.clear(); stm.styled_menu = lambda parent: made.append(_sm(parent)) or made[-1]
QtWidgets.QMenu.exec = lambda self, *a: None
mgr._open_tools_menu()
QtWidgets.QMenu.exec = _exec0; stm.styled_menu = _sm
tt = texts(made[-1])
check("TOOLS ▾: addon.json › category puts it in that section; none → PLUGINS at the end",
      tt.index("LOOKDEV") < tt.index("Thing") < tt.index("CAMERA") and tt.index("PLUGINS") < tt.index("NoCat") < tt.index("Shortcuts…")
      and tt.index("PLUGINS") > tt.index("SCENE"), tt)
stm.TOOLS_DIR = _tools0

# the real add-ons (their zips unzipped into a folder by Studio Installer): STM_REAL_ADDONS=<that folder>
real = os.environ.get("STM_REAL_ADDONS")
if real:
    stm.ADDONS_DIR = real; stm.LEGACY_ADDONS_DIR = stm.SCRIPTS_DIR = os.path.join(real, "_none")
    found = stm.StudioToolbar.list_addons(real)
    executed = []
    _exec = rt.execute
    rt.execute = lambda c: executed.append(c)
    m7 = stm.styled_menu(mgr); n = mgr._add_addons(m7)
    for a in m7.actions():
        if a.text().split("\t")[0] in [d["name"] for _, d in found]:
            a.trigger()
    rt.execute = _exec
    print("real add-ons:", [(d["name"], d.get("version"), d.get("entry") or "command") for _, d in found], "ran:", ran[-2:], executed)
    check("real add-ons: all listed, entries / commands run", n == len(found) >= 1 and
          all(os.path.isfile(os.path.join(f, d["entry"])) for f, d in found if d.get("entry")))

print("\n%d failures" % len(fails), fails)
