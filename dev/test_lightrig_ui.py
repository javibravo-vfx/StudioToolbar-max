"""Light Rig window: key shot / sequence shot / shot mode, pinned versions and Update, sequence shot created as a
pipeline shot, clean-up, delete.
    QT_QPA_PLATFORM=offscreen python dev/test_lightrig_ui.py StudioToolbar-max.py [shared folder] [out prefix]
The engine (studio_lightrig_max.scene) is replaced by a small fake that keeps lights as dicts; the shared rig code
(studio_lighting.rig) is the real one. Saves <prefix>key.png / <prefix>shot.png / <prefix>update.png / <prefix>cleanup.png.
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
        for d in cls.lights:
            d["_node"] = d
        return list(cls.lights)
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
                d = copy.deepcopy(rl); d.update(rig="", version="", overrides=[]); d.setdefault("layer", "0"); cls.lights.append(d); c += 1
            else:
                u += 1
                if revert: d["overrides"] = []
            for k, v in R.plan(rl, d["overrides"]).items():
                if k in R.NODE_KEYS: d[k] = v
                else: d["params"][k] = v
            d.update(rig=rig["name"], version=str(rig["version"]))
        return c, u, ["Synced %s v%03d — %d created, %d updated" % (rig["name"], rig["version"], c, u)]
    @classmethod
    def save_shot(cls, path, rig, shot="", mode="shot"):
        data = R.make_shot_setup(rig, cls.read_lights(), shot, mode)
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
    @classmethod
    def forget_rig(cls, name):
        n = 0
        for d in cls.lights:
            if d["rig"].lower() == name.lower():
                d.update(id="", rig="", version="", overrides=[]); n += 1
        return n

stm._lightrig_modules = lambda: (FakeScene, R)
rt.select = lambda n: None; rt.clearSelection = lambda: None; rt.redrawViews = lambda: None
QtWidgets.QInputDialog.getText = staticmethod(lambda *a, **k: ("base pass", True))
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok)
QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: None)
QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: None)
# message boxes with buttons of their own: pick the button whose text has CHOICE["text"]
CHOICE = {"text": ""}
def _fake_exec(self):
    self._fake = next((b for b in self.buttons() if CHOICE["text"] and CHOICE["text"] in b.text()), None)
    return QtWidgets.QMessageBox.Yes if CHOICE["text"] == "YES" else 0
QtWidgets.QMessageBox.exec = _fake_exec
QtWidgets.QMessageBox.clickedButton = lambda self: getattr(self, "_fake", None)

mgr = stm.StudioToolbar(parent=MAIN)
SEQ = os.path.join(ROOT, "VFX-ERSO", "105")

def open_shot(shot, seq="105"):
    d = os.path.join(ROOT, "VFX-ERSO", seq, shot, "3D", "8_lighting", "1_projects")
    os.makedirs(d, exist_ok=True)
    rt.maxFilePath = d + "/"; rt.maxFileName = f"{shot}_lighting_v001.max"
    w = mgr._open_lightrig()
    w.refresh()
    return w

def light(name):
    return next(d for d in FakeScene.lights if d["name"] == name)

# ── 1 · key shot 0010, the rig kept in the 0000 ──────────────────────────────
FakeScene.lights = [L("LGT_key", 30.0, (100, -200, 150)), L("LGT_fill", 4.0, (-150, -80, 90)),
                    L("LGT_rim", 12.0, (0, 250, 180)), L("LGT_dome", 0.6, (0, 0, 0), type=1)]
dlg = open_shot("ERSO_5027_0010_WAN")
check("sequence shot = the 0000 (pattern)", dlg.ctx["master"] == "ERSO_5027_0000_WAN" and dlg.seq_how.text().startswith("matches"))
check("first shot lit, no rig yet → Key shot", dlg.mode == "key" and dlg.badge.text() == "KEY SHOT" and dlg.btn_main.text() == "Publish…")
dlg.cb_rig.setCurrentText("SEQ105 INT noche")
check("key shot: new lights read as New (unpublished)", "4 unpublished" in dlg.sum_lbl.text(), dlg.sum_lbl.text())
check("publish from the key shot", dlg._publish() is True)
pub0000 = os.path.join(SEQ, "ERSO_5027_0000_WAN", "3D", "8_lighting", "3_publish", "lightrig", "SEQ105_INT_noche")
check("v001 kept in the 0000", os.path.isfile(os.path.join(pub0000, "SEQ105_INT_noche_v001.json")))
check("rig says key shot 0010", "key shot ERSO_5027_0010_WAN" in dlg.rig_info.text(), dlg.rig_info.text())
check("key shot: everything published", dlg.sum_lbl.text().startswith("Published") or "Everything published" in dlg.sum_lbl.text(), dlg.sum_lbl.text())
light("LGT_key")["params"]["multiplier"] = 25.0
dlg._refresh_diff()
check("key shot: a change is Unpublished, not an override", any(dlg.tree.topLevelItem(i).text(1) == "Unpublished" for i in range(dlg.tree.topLevelItemCount()))
      and light("LGT_key")["overrides"] == [])
dlg.grab().save(PREFIX + "key.png")

# ── 2 · this is the base → Shot mode, keep the unpublished change as override ─
CHOICE["text"] = "keep them as overrides"
dlg._switch_mode("shot")
check("switched to Shot, pinned v001", dlg.mode == "shot" and dlg.pinned == 1 and dlg.badge.text() == "SHOT" and dlg.btn_main.text() == "Sync")
check("the unpublished change became an override", light("LGT_key")["overrides"] == ["multiplier"], light("LGT_key")["overrides"])
sf10 = R.load_shot_setup(R.shot_file(dlg.ctx["projects"], "SEQ105_INT_noche"))
check("shot file: mode shot, pinned v001, override value", sf10["mode"] == "shot" and sf10["based_on"] == 1 and
      any(o["values"].get("multiplier") == 25.0 for o in sf10["overrides"].values()), sf10)
light("LGT_rim")["params"]["multiplier"] = 18.0
dlg._refresh_diff()
check("shot mode: a change is an override on its own", light("LGT_rim")["overrides"] == ["multiplier"]
      and R.summary(dlg.rows)["changed"] == 0 and R.summary(dlg.rows)["override"] == 2, R.summary(dlg.rows))
dlg.close()
lights_0010 = copy.deepcopy(FakeScene.lights)

# ── 3 · shot 0020, empty: Shot mode, sync pins it ────────────────────────────
FakeScene.lights = []
dlg = open_shot("ERSO_5027_0020_WAN")
check("another shot opens in Shot mode", dlg.mode == "shot" and dlg.badge.text() == "SHOT")
check("nothing pinned yet: 4 missing", dlg.pinned is None and R.summary(dlg.rows)["missing"] == 4)
dlg._sync()
check("sync pins v001", dlg.pinned == 1 and R.summary(dlg.rows)["ok"] == 4 and light("LGT_key")["params"]["multiplier"] == 30.0)
light("LGT_fill")["params"]["multiplier"] = 2.0
dlg._refresh_diff()
check("0020's own fill is an override", light("LGT_fill")["overrides"] == ["multiplier"])
dlg.close()
lights_0020 = copy.deepcopy(FakeScene.lights)

# ── 4 · back in 0010 as key shot: drop its overrides, change the base, v002 ──
FakeScene.lights = lights_0010
dlg = open_shot("ERSO_5027_0010_WAN")
check("0010 remembers Shot mode", dlg.mode == "shot" and dlg.pinned == 1)
CHOICE["text"] = "Drop them"
dlg._switch_mode("key")
check("key shot again, overrides dropped", dlg.mode == "key" and light("LGT_key")["params"]["multiplier"] == 30.0
      and light("LGT_rim")["params"]["multiplier"] == 12.0)
light("LGT_key")["params"]["multiplier"] = 22.0
light("LGT_dome")["params"]["multiplier"] = 0.8
dlg._publish()
check("v002 published", R.latest(os.path.dirname(pub0000), "SEQ105_INT_noche")[0] == 2)
CHOICE["text"] = ""
dlg._switch_mode("shot")
check("no unpublished changes: straight to Shot, pinned v002", dlg.mode == "shot" and dlg.pinned == 2)
dlg.close()

# ── 5 · 0020 pinned to v001 sees v002, Update keeps its override ─────────────
FakeScene.lights = lights_0020
dlg = open_shot("ERSO_5027_0020_WAN")
check("still pinned to v001 (compared with it)", dlg.pinned == 1 and dlg.rig["version"] == 1 and
      light("LGT_key")["params"]["multiplier"] == 30.0)
check("v002 available shown", dlg.btn_update.isVisibleTo(dlg) and "v002 available" in dlg.update_lbl.text(), dlg.update_lbl.text())
check("pinned version marked in the list", any("pinned" in dlg.cb_ver.itemText(i) for i in range(dlg.cb_ver.count())))
dlg.grab().save(PREFIX + "update.png")
msgs = []
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: msgs.append(a[2]) or QtWidgets.QMessageBox.Ok)
dlg._update()
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok)
check("update says what changes", msgs and "LGT_key: multiplier" in msgs[0] and "LGT_dome: multiplier" in msgs[0], msgs)
check("updated: key 22 from v002, own fill kept", dlg.pinned == 2 and light("LGT_key")["params"]["multiplier"] == 22.0
      and light("LGT_fill")["params"]["multiplier"] == 2.0 and not dlg.btn_update.isVisibleTo(dlg))
dlg.grab().save(PREFIX + "shot.png")
dlg.close()

# ── 6 · sequence 106 without a 0000: Publish creates it as a pipeline shot ───
FakeScene.lights = [L("LGT_key", 10.0, (0, 0, 0))]
os.makedirs(os.path.join(ROOT, "VFX-ERSO", "106", "ERSO_5027_0600_WAN", "3D"), exist_ok=True)
dlg = open_shot("ERSO_5027_0500_WAN", seq="106")
check("no sequence shot: offered to create ERSO_5027_0000_WAN", dlg.ctx["master"] is None and
      any("ERSO_5027_0000_WAN" in dlg.cb_seq.itemText(i) for i in range(dlg.cb_seq.count())))
dlg.cb_rig.setCurrentText("SEQ106_EXT")
CHOICE["text"] = "Create ERSO_5027_0000_WAN"
check("publish", dlg._publish() is True)
s106 = os.path.join(ROOT, "VFX-ERSO", "106", "ERSO_5027_0000_WAN", "3D", "8_lighting")
check("0000 created as a pipeline shot (lighting task + folders)", os.path.isdir(os.path.join(s106, "1_projects", "lightrig"))
      and os.path.isdir(os.path.join(s106, "3_publish")))
check("rig kept in the new 0000", os.path.isfile(os.path.join(s106, "3_publish", "lightrig", "SEQ106_EXT", "SEQ106_EXT_v001.json"))
      and os.path.isfile(os.path.join(s106, "3_publish", "lightrig", "MASTER.json")))
check("0500 is the key shot, not the sequence shot", dlg.mode == "key" and dlg.ctx["master"] == "ERSO_5027_0000_WAN")
dlg.close()

# ── 7 · pick another sequence shot in the list ───────────────────────────────
FakeScene.lights = lights_0020
dlg = open_shot("ERSO_5027_0020_WAN")
idx = dlg.cb_seq.findData("ERSO_5027_0010_WAN")
dlg._seq_picked(idx)
check("0010 keeps the rigs now, versions copied", dlg.ctx["master"] == "ERSO_5027_0010_WAN" and dlg.seq_how.text() == "chosen"
      and R.latest(dlg.root, "SEQ105_INT_noche")[0] == 2)
check("0020 stays in Shot mode, pinned v002", dlg.mode == "shot" and dlg.pinned == 2)

# ── 8 · clean up ─────────────────────────────────────────────────────────────
FakeScene.lights.append(L("VRayLight007", 3.0, (0, 0, 0)))
cl = stm.LightRigCleanupDialog(dlg, "SEQ105_INT_noche")
cl.show(); app.processEvents()
names = [cl.tree.topLevelItem(i).text(2) for i in range(cl.tree.topLevelItemCount())]
check("clean-up preview", "LGT_light" in names and all(n.startswith("LGT_") for n in names), names)
cl.grab().save(PREFIX + "cleanup.png")
cl._apply()
check("clean-up applied, Shot mode message", light("LGT_light")["layer"] == "LGT_SEQ105_INT_noche" and "Shot mode" in dlg.sum_lbl.text(), dlg.sum_lbl.text())

# ── 9 · delete the rig from the whole sequence ───────────────────────────────
def traces():
    out = []
    for dp, dn, fn in os.walk(SEQ):
        out += [os.path.join(dp, f) for f in fn if f.startswith("SEQ105_INT_noche")]
    return out
check("before delete: versions in 0000 + 0010, shot files", len(traces()) >= 6, len(traces()))
CHOICE["text"] = "YES"
dlg._delete_rig()
CHOICE["text"] = ""
check("delete: nothing of the rig left in the sequence", traces() == [], traces())
check("delete: tags off this scene's lights", all(not d["rig"] for d in FakeScene.lights))
check("delete: sequence shot mark kept", os.path.isfile(os.path.join(dlg.root, "MASTER.json")))
dlg.close()

print("\n%d failures %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
