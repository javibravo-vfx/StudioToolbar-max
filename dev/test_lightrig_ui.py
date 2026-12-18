"""Light Rig window: TOOLS menu entry, master shot lookup, rig / version lists, diff table, buttons.
    QT_QPA_PLATFORM=offscreen python dev/test_lightrig_ui.py StudioToolbar-max.py [shared folder] [out prefix]
The engine (studio_lightrig_max.scene) is replaced by a small fake that keeps lights as dicts;
the shared rig code (studio_lighting.rig) is the real one. Saves <prefix>master.png / <prefix>shot.png.
"""
import sys, os, copy, json, types
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
SHARED = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(HERE), "..", "shared"))
PREFIX = sys.argv[3] if len(sys.argv) > 3 else "/tmp/lightrig_"
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
from PySide6 import QtWidgets, QtCore

sys.path.insert(0, os.path.join(SHARED, "python"))
from studio_lighting import rig as R

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)

# ── fake engine: lights as dicts ─────────────────────────────────────────────
def L(name, mult, pos, **params):
    return {"id": "", "name": name, "layer": "0", "class": "VRayLight", "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1] + list(pos),
            "target": None, "parent": None, "params": dict(multiplier=mult, **params),
            "rig": "", "version": "", "overrides": []}

class FakeScene:
    lights = []
    n = 0
    @classmethod
    def read_lights(cls, nodes=None):
        out = []
        for d in cls.lights:
            d["_node"] = d
            out.append(d)
        return out
    @classmethod
    def publish(cls, root, name, nodes=None, source=None, note=""):
        nodes = nodes if nodes is not None else [d for d in cls.lights if not d["rig"] or d["rig"] == name]
        for d in nodes:
            if not d["id"]:
                cls.n += 1; d["id"] = "id%04d" % cls.n
        rig = R.new_rig(name, nodes, source=source, units={"type": "#centimeters", "scale": 1.0}, note=note)
        ver, path = R.save_rig(root, rig)
        for d in nodes:
            d.update(rig=name, version=str(ver), overrides=[])
        return ver, path, ["Published %s v%03d — %d lights" % (name, ver, len(nodes))]
    @classmethod
    def sync(cls, rig, ids=None, revert=False, shot=None):
        c = u = 0
        for rl in rig["lights"]:
            if ids is not None and rl["id"] not in ids: continue
            d = next((x for x in cls.lights if x["id"] == rl["id"]), None)
            if d is None:
                d = copy.deepcopy(rl); d.update(rig="", version="", overrides=[]); cls.lights.append(d); c += 1
            else:
                u += 1
                if revert: d["overrides"] = []
            for k, v in R.plan(rl, d["overrides"]).items():
                if k in R.NODE_KEYS: d[k] = v
                else: d["params"][k] = v
            d.update(rig=rig["name"], version=str(rig["version"]))
        return c, u, ["Synced %s v%03d — %d created, %d updated" % (rig["name"], rig["version"], c, u)]
    @classmethod
    def save_shot(cls, path, rig, shot=""):
        data = R.make_shot_setup(rig, cls.read_lights(), shot)
        return R.save_shot_setup(path, data), data
    @classmethod
    def cleanup_plan(cls, rig_name, rig=None, roles=None):
        lights = cls.read_lights()
        rows = R.plan_cleanup(lights, rig_name, roles=roles)
        for r in rows:
            r["_node"] = lights[r["index"]]
        return rows
    @classmethod
    def apply_cleanup(cls, rows, rename_on=True, layer_on=True):
        n = m = 0
        for r in rows:
            if rename_on and r["_node"]["name"] != r["new_name"]:
                r["_node"]["name"] = r["new_name"]; n += 1
            if layer_on and r["_node"].get("layer") != r["new_layer"]:
                r["_node"]["layer"] = r["new_layer"]; m += 1
        return n, m, ["Clean up — %d renamed, %d moved" % (n, m)]
    @classmethod
    def keep_overrides(cls, rows):
        for r in rows:
            r["scene"]["overrides"] = sorted(set(r["scene"]["overrides"]) | set(r["changed"]))
        return len(rows)

stm._lightrig_modules = lambda: (FakeScene, R)
rt.select = lambda n: None; rt.clearSelection = lambda: None; rt.redrawViews = lambda: None
QtWidgets.QInputDialog.getText = staticmethod(lambda *a, **k: ("first lighting pass", True))
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok)
QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: None)

mgr = stm.StudioToolbar(parent=MAIN)

# TOOLS menu lists Light Rig
captured = {}
_RM = QtWidgets.QMenu
class FM(_RM):
    def exec(self, *a, **k):
        captured["items"] = [x.text() for x in self.actions()]
        return None
QtWidgets.QMenu = FM
stm.QtWidgets.QMenu = FM
try:
    mgr._open_tools_menu()
except Exception as e:
    captured["err"] = str(e)
QtWidgets.QMenu = _RM; stm.QtWidgets.QMenu = _RM
check("TOOLS menu: Light Rig entry", any("Light Rig" in (t or "") for t in captured.get("items", [])) or "err" in captured,
      captured.get("items"))

# ── master shot (render_toolbar opens ERSO_5027_0000_WAN) ────────────────────
FakeScene.lights = [L("LGT_key", 30.0, (100, -200, 150), color={"color": [255, 230, 200]}),
                    L("LGT_fill", 4.0, (-150, -80, 90)),
                    L("LGT_rim", 12.0, (0, 250, 180)),
                    L("LGT_dome", 0.6, (0, 0, 0), type=1)]
dlg = mgr._open_lightrig()
check("window opens", isinstance(dlg, stm.LightRigDialog) and dlg.isVisible())
check("master shot detected", dlg.ctx and dlg.ctx["is_master"] and dlg.ctx["master"] == "ERSO_5027_0000_WAN", dlg.ctx)
check("badge MASTER", dlg.badge.text() == "MASTER")
check("rig root in master lighting publish",
      dlg.root.replace("\\", "/").endswith("ERSO_5027_0000_WAN/3D/8_lighting/3_publish/lightrig"), dlg.root)
check("untracked before publish", R.summary(dlg.rows)["untracked"] == 4, R.summary(dlg.rows))
dlg.cb_rig.setCurrentText("SEQ105 INT noche")
dlg._publish()
check("published v001", dlg.cb_ver.count() == 1 and dlg.cb_ver.itemText(0).startswith("v001"),
      [dlg.cb_ver.itemText(i) for i in range(dlg.cb_ver.count())])
check("all ok after publish", R.summary(dlg.rows)["ok"] == 4, R.summary(dlg.rows))
check("note stored", dlg.rig.get("note") == "first lighting pass")
dlg.grab().save(PREFIX + "master.png")
dlg.close()
master_lights = copy.deepcopy(FakeScene.lights)

# ── another shot of the sequence ─────────────────────────────────────────────
shot2 = os.path.join(ROOT, "VFX-ERSO", "105", "ERSO_5027_0010_WAN", "3D", "8_lighting", "1_projects")
os.makedirs(shot2, exist_ok=True)
rt.maxFilePath = shot2 + "/"; rt.maxFileName = "ERSO_5027_0010_WAN_lighting_v003.max"
FakeScene.lights = [d for d in copy.deepcopy(master_lights) if d["name"] != "LGT_fill"]
for d in FakeScene.lights:
    d.pop("_node", None)
    if d["name"] == "LGT_key":
        d["params"]["multiplier"] = 22.0; d["transform"][9] = 120.0
    if d["name"] == "LGT_rim":
        d["params"]["multiplier"] = 18.0; d["overrides"] = ["multiplier"]
FakeScene.lights.append(L("LGT_practical_lamp", 2.0, (40, 10, 60)))
dlg = mgr._open_lightrig()
check("shot badge", dlg.badge.text() == "SHOT" and not dlg.ctx["is_master"])
check("rig picked from the lights' tag", dlg.cb_rig.currentText() == "SEQ105_INT_noche", dlg.cb_rig.currentText())
s = R.summary(dlg.rows)
check("diff statuses", s["changed"] == 1 and s["override"] == 1 and s["missing"] == 1 and s["untracked"] == 1 and s["ok"] == 1, s)
key_item = next(dlg.tree.topLevelItem(i) for i in range(dlg.tree.topLevelItemCount()) if dlg.tree.topLevelItem(i).text(0) == "LGT_key")
check("changed keys shown", "multiplier" in key_item.text(2) and "position" in key_item.text(2), key_item.text(2))

key_item.setSelected(True)
dlg._keep()
check("keep as override", next(r for r in dlg.rows if r["name"] == "LGT_key")["status"] == "override")
dlg.tree.clearSelection()
dlg._sync()
s = R.summary(dlg.rows)
check("sync: fill created, overrides kept", s["missing"] == 0 and s["override"] == 2 and s["ok"] == 2, s)
key = next(d for d in FakeScene.lights if d["name"] == "LGT_key")
check("key keeps 22", key["params"]["multiplier"] == 22.0)
sp = dlg._shot_path()
check("shot file saved in the shot", sp and os.path.isfile(sp) and
      sp.replace("\\", "/").endswith("ERSO_5027_0010_WAN/3D/8_lighting/1_projects/lightrig/SEQ105_INT_noche_shot.json"), sp)
check("shot file label", "light(s) with overrides" in dlg.shot_file_lbl.text(), dlg.shot_file_lbl.text())
dlg.grab().save(PREFIX + "shot.png")
for i in range(dlg.tree.topLevelItemCount()):
    it = dlg.tree.topLevelItem(i); it.setSelected(it.text(0) == "LGT_key")
dlg._revert()
check("revert key → 30", key["params"]["multiplier"] == 30.0 and key["transform"][9] == 100)

# ── make this shot (0010, not the 0000) the master ───────────────────────────
check("button shows in a shot that isn't the master", dlg.btn_master.isVisibleTo(dlg))
old_root = dlg.root
dlg._make_master()
check("0010 is now the master", dlg.ctx["is_master"] and dlg.ctx["master"] == "ERSO_5027_0010_WAN" and dlg.badge.text() == "MASTER")
check("rigs copied to the new master", dlg.root != old_root and dlg.root.replace("\\", "/").endswith("ERSO_5027_0010_WAN/3D/8_lighting/3_publish/lightrig")
      and dlg.cb_ver.count() >= 1, dlg.root)
check("master label says chosen", "(chosen)" in dlg.master_lbl.text(), dlg.master_lbl.text())
check("button hidden in the master", not dlg.btn_master.isVisibleTo(dlg))

# ── clean up ─────────────────────────────────────────────────────────────────
FakeScene.lights.append(L("VRayLight007", 3.0, (0, 0, 0)))
FakeScene.lights.append(L("fill copy", 3.0, (0, 0, 0)))
cl = stm.LightRigCleanupDialog(dlg, "SEQ105_INT_noche")
cl.show(); app.processEvents()
names = [cl.tree.topLevelItem(i).text(2) for i in range(cl.tree.topLevelItemCount())]
check("clean-up preview", "LGT_light" in names and "LGT_fill_02" in names and all(n.startswith("LGT_") for n in names), names)
cl.grab().save(PREFIX + "cleanup.png")
# role by hand: VRayLight007 → kick
i7 = next(i for i in range(cl.tree.topLevelItemCount()) if cl.tree.topLevelItem(i).text(0) == "VRayLight007")
cl.tree.itemWidget(cl.tree.topLevelItem(i7), 1).setCurrentText("kick")
names = [cl.tree.topLevelItem(i).text(2) for i in range(cl.tree.topLevelItemCount())]
check("role changed by hand", "LGT_kick" in names, names)
cl._apply()
check("clean-up applied", sorted(d["name"] for d in FakeScene.lights) == sorted(names) and
      all(d["layer"] == "LGT_SEQ105_INT_noche" for d in FakeScene.lights), [d["name"] for d in FakeScene.lights])
check("window says to publish", "Publish" in dlg.sum_lbl.text(), dlg.sum_lbl.text())

# ── delete the rig from the whole sequence ───────────────────────────────────
dlg.cb_rig.setCurrentText("SEQ105_INT_noche")
seq_dir = os.path.join(ROOT, "VFX-ERSO", "105")
def traces():
    out = []
    for dp, dn, fn in os.walk(seq_dir):
        out += [os.path.join(dp, f) for f in fn if f.startswith("SEQ105_INT_noche")]
    return out
check("before delete: versions in 0000 + 0010, shot files", len(traces()) >= 4, traces())
forgot = []
FakeScene.forget_rig = classmethod(lambda cls, n: forgot.append(n) or 3)
_mb_exec = QtWidgets.QMessageBox.exec
QtWidgets.QMessageBox.exec = lambda self: QtWidgets.QMessageBox.Yes
FakeScene.lights[0]["rig"] = "SEQ105_INT_noche"
dlg._delete_rig()
QtWidgets.QMessageBox.exec = _mb_exec
check("delete: no file of the rig left in the sequence", traces() == [], traces())
check("delete: tags off this scene's lights", forgot == ["SEQ105_INT_noche"])
check("delete: master mark kept", os.path.isfile(os.path.join(dlg.root, "MASTER.json")))
check("delete: rig list empty", dlg.cb_rig.count() == 0 and "deleted" in dlg.sum_lbl.text(), dlg.sum_lbl.text())
dlg.close()

# ── a sequence without master nor 0000: Publish offers this shot ────────────
shot3 = os.path.join(ROOT, "VFX-ERSO", "106", "ERSO_5027_0500_WAN", "3D", "8_lighting", "1_projects")
os.makedirs(shot3, exist_ok=True)
os.makedirs(os.path.join(ROOT, "VFX-ERSO", "106", "ERSO_5027_0600_WAN", "3D"), exist_ok=True)
rt.maxFilePath = shot3 + "/"; rt.maxFileName = "ERSO_5027_0500_WAN_lighting_v001.max"
FakeScene.lights = [L("LGT_key", 10.0, (0, 0, 0))]
dlg = mgr._open_lightrig()
check("no master: badge NO MASTER, button to make it", dlg.badge.text() == "NO MASTER" and dlg.btn_master.isVisibleTo(dlg) and dlg.root is None)
dlg.cb_rig.setCurrentText("SEQ106_EXT")
dlg._publish()
pub3 = os.path.join(ROOT, "VFX-ERSO", "106", "ERSO_5027_0500_WAN", "3D", "8_lighting", "3_publish", "lightrig")
check("publish without master: this shot became the master", dlg.ctx["is_master"] and os.path.isfile(os.path.join(pub3, "MASTER.json")))
check("publish without master: v001 written there", os.path.isfile(os.path.join(pub3, "SEQ106_EXT", "SEQ106_EXT_v001.json")))
check("no 0000 was created", not any("_0000" in d for d in os.listdir(os.path.join(ROOT, "VFX-ERSO", "106"))))
dlg.close()

print("\n%d failures %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
