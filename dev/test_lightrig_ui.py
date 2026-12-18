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
from studio_lighting import render as RR

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)

# ── fake engine: lights as dicts ─────────────────────────────────────────────
def L(name, mult, pos, **params):
    return {"id": "", "name": name, "layer": "0", "class": "VRayLight", "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1] + list(pos),
            "target": None, "parent": None, "params": dict(multiplier=mult, **params),
            "rig": "", "version": "", "overrides": []}

def fresh_render(w=1280, h=720):
    return {"resolution": [w, h, 1.0], "renderer_class": "V_Ray_7",
            "renderer": {"dmc_earlyTermination_threshold": 0.01, "gi_on": True}, "passes": []}

class FakeScene:
    lights = []
    n = 0
    render = fresh_render()
    fp = {}
    @classmethod
    def read_render(cls):
        return copy.deepcopy(cls.render)
    @classmethod
    def get_quality(cls): return cls.fp.get("q", "final")
    @classmethod
    def set_quality(cls, q): cls.fp["q"] = q
    @classmethod
    def get_render_overrides(cls): return list(cls.fp.get("rovr", []))
    @classmethod
    def set_render_overrides(cls, k): cls.fp["rovr"] = sorted(set(k))
    @classmethod
    def keep_render_overrides(cls, keys): cls.set_render_overrides(cls.get_render_overrides() + list(keys))
    UP_FINAL_SNAP = "snap"
    @classmethod
    def _set_file_prop(cls, k, v): cls.fp[k] = v
    @classmethod
    def _write(cls, values):
        r = cls.render
        for k, v in values.items():
            if k == RR.RES: r["resolution"] = list(v)
            elif k.startswith(RR.RP): r["renderer"][k[2:]] = v
            elif k.startswith(RR.PP):
                name = k[5:]
                p = next((x for x in r["passes"] if x["name"] == name), None)
                if p is None:
                    p = {"name": name}; r["passes"].append(p)
                p.update(copy.deepcopy(v))
    osc = None
    @classmethod
    def overscan_camera(cls): return cls.osc
    @classmethod
    def get_sync_what(cls):
        v = cls.fp.get("what", "lights,render"); return {"lights": "lights" in v, "render": "render" in v}
    @classmethod
    def set_sync_what(cls, lights=True, render=True):
        cls.fp["what"] = ",".join(x for x, on in (("lights", lights), ("render", render)) if on) or "none"
    @classmethod
    def would_change(cls, project, rig_render, keys=None):
        want = RR.plan(RR.expected(project, rig_render, RR.FINAL, res_owner=cls.osc), cls.get_render_overrides())
        sc = RR.flat(cls.render)
        if cls.get_quality() == "preview":
            sc.update(json.loads(cls.fp.get("snap") or "{}"))
        return [(k, sc[k], v) for k, v in want.items() if (keys is None or k in keys) and k in sc and RR.differs(k, v, sc[k])]
    @classmethod
    def sync_render(cls, project, rig_render, quality=None, keys=None, revert=False, shot=None):
        q = quality or cls.get_quality()
        if revert:
            cls.set_render_overrides([] if keys is None else [k for k in cls.get_render_overrides() if k not in keys])
        want = RR.plan(RR.expected(project, rig_render, q, res_owner=cls.osc), cls.get_render_overrides())
        if keys is not None:
            want = {k: v for k, v in want.items() if k in keys}
        before = {p["name"] for p in cls.render["passes"]}
        cls._write(want)
        created = len({p["name"] for p in cls.render["passes"]} - before)
        return created, len(want), ["Render — %d pass(es) created" % created]
    @classmethod
    def to_preview(cls, project):
        pv = project.get("preview") or {}
        sc = RR.flat(cls.render); snap = {}; vals = {}
        pres = RR.preview_for(project, sc.get(RR.RES))
        if pres and list(pres)[:2] != list(sc[RR.RES])[:2]:
            snap[RR.RES] = sc[RR.RES]; vals[RR.RES] = pres
        for k, v in (pv.get("renderer") or {}).items():
            snap[RR.RP + k] = sc.get(RR.RP + k); vals[RR.RP + k] = v
        for k in [k for k in sc if k.startswith(RR.PP)] if cls.get_preview_passes_off() else []:
            if sc[k].get("enabled", True):
                snap[k] = sc[k]; vals[k] = dict(sc[k], enabled=False)
        cls.fp["snap"] = json.dumps(snap); cls._write(vals); cls.set_quality("preview")
        return ["Preview"]
    @classmethod
    def to_final(cls):
        cls._write(json.loads(cls.fp.get("snap") or "{}")); cls.fp["snap"] = "{}"; cls.set_quality("final")
        return ["Final"]
    @classmethod
    def mark_final(cls):
        cls.fp["snap"] = "{}"; cls.set_quality("final")
    @classmethod
    def read_lights(cls, nodes=None):
        for d in cls.lights:
            d["_node"] = d
        return list(cls.lights)
    @classmethod
    def publish(cls, root, name, nodes=None, source=None, note="", render=None):
        nodes = nodes if nodes is not None else [d for d in cls.lights if not d["rig"] or d["rig"] == name]
        for d in nodes:
            if not d["id"]:
                cls.n += 1; d["id"] = "id%04d" % cls.n
        rig = R.new_rig(name, nodes, source=source, units={"type": "#centimeters", "scale": 1.0}, note=note, render=render)
        if render is not None:
            cls.set_render_overrides([k for k in cls.get_render_overrides() if k == RR.RES])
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
    UP_VER = "version"
    @classmethod
    def get_excluded(cls, rig): return json.loads(cls.fp.get("excl_" + rig, "[]"))
    @classmethod
    def make_shot_only(cls, node, rig, key=False):
        if not key and node["rig"]:
            cls.fp["excl_" + rig] = json.dumps(cls.get_excluded(rig) + [node["id"]]); node["from"] = node["id"]
            cls.n += 1; node["id"] = "own%04d" % cls.n
        node.update(rig="", overrides=[], shot_only=True, layer="LGT_%s_shot" % rig)
    @classmethod
    def make_global(cls, node, rig):
        if node.get("from"):
            cls.fp["excl_" + rig] = json.dumps([i for i in cls.get_excluded(rig) if i != node["from"]])
            node.update(id=node["from"], rig=rig, version="1"); node["from"] = ""
        node.update(shot_only=False, layer="LGT_" + rig)
    @classmethod
    def set_tag(cls, node, key, v): node[key] = str(v)
    @classmethod
    def get_overrides(cls, node): return list(node["overrides"])
    @classmethod
    def set_overrides(cls, node, keys): node["overrides"] = sorted(set(keys))
    @classmethod
    def tag_published(cls, node, rig, ver): node.update(rig=rig, version=str(ver), overrides=[])
    @classmethod
    def get_preview_passes_off(cls): return cls.fp.get("pvp", "off") != "on"
    @classmethod
    def set_preview_passes_off(cls, off=True): cls.fp["pvp"] = "off" if off else "on"
    @classmethod
    def write_render(cls, values, log, renderer_class=""):
        cls._write(values); return 0, len(values)
    @classmethod
    def import_light(cls, item, rig_name, log):
        sl = item["light"]
        d = next((x for x in cls.lights if sl.get("id") and x["id"] == sl["id"]), None)
        if d is not None and (item.get("values_only") or d["rig"]):
            for k, v in R.light_values(sl).items():
                if k in ("name", "layer"): continue
                if k in R.NODE_KEYS: d[k] = v
                else: d["params"][k] = v
            log.append("  %s: values" % d["name"]); return d
        nd = copy.deepcopy(sl); nd.update(rig="", version="", overrides=[])
        if d is not None or item.get("values_only"):
            cls.n += 1; nd["id"] = "imp%04d" % cls.n
        nd.setdefault("layer", "0"); cls.lights.append(nd)
        log.append("  %s: imported" % nd["name"]); return nd
    @classmethod
    def save_shot(cls, path, rig, shot="", mode="shot"):
        for d in cls.lights:
            if not d["id"] and not d["rig"]:
                cls.n += 1; d["id"] = "own%04d" % cls.n
        sc = RR.flat(cls.render)
        data = R.make_shot_setup(rig, cls.read_lights(), shot, mode,
                                 render_overrides={k: sc[k] for k in cls.get_render_overrides() if k in sc}, quality=cls.get_quality())
        return R.save_shot_setup(path, data), data
    @classmethod
    def cleanup_plan(cls, rig_name, rig=None, roles=None, key=False):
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
    if w is None:
        import traceback; stm.LightRigDialog(mgr)
    w._test_standard = ([3840, 2160, 1.0], 50)
    w._test_confirm = "apply"
    w._test_update_skip = []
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
_items = []
_orig_pick = dlg._pick_update
dlg._pick_update = lambda title, items: (_items.extend(items), set())[1]
dlg._update()
check("update says what changes", any(t.startswith("LGT_key: multiplier") for _, t, _ in _items)
      and any(t.startswith("LGT_dome: multiplier") for _, t, _ in _items), _items)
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

# ── 10 · render: project standard from a key shot, look published, empty shot gets the passes ──
FakeScene.lights = [L("LGT_key", 10.0, (0, 0, 0))]
FakeScene.fp = {}
FakeScene.render = fresh_render(1920, 1080)
FakeScene.render["passes"] = [{"name": "VRayDiffuseFilter", "class": "VRayDiffuseFilter", "enabled": True, "props": {}},
                              {"name": "VRayCryptomatte", "class": "VRayCryptomatte", "enabled": True, "props": {"mode": 2}}]
dlg = open_shot("ERSO_5027_0200_WAN", seq="107")
os.makedirs(os.path.join(ROOT, "VFX-ERSO", "107", "ERSO_5027_0000_WAN", "3D"), exist_ok=True)
dlg.refresh()
check("render tab and project tab", dlg.tabs.count() == 3 and dlg.tabs.tabText(2) == "Project")
check("no project standard yet", "not set" in dlg.proj_lbl.text(), dlg.proj_lbl.text())
dlg._make_standard()
pf = RR.project_file(os.path.join(ROOT, "VFX-ERSO"))
check("project standard saved at the project", os.path.isfile(pf) and RR.final_res(RR.load_project(os.path.join(ROOT, "VFX-ERSO"))) == [1920, 1080, 1.0])
check("project tab shows it", "1920 × 1080" in dlg.proj_lbl.text() and "VRayDiffuseFilter" in dlg.proj_lbl.text(), dlg.proj_lbl.text())
# the look: a Light Select and lower threshold, published from the key shot
FakeScene.render["passes"].append({"name": "LS_key", "class": "VRayLightSelect", "enabled": True,
                                   "props": {"lights": {"light_ids": ["idX"]}}})
FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] = 0.005
dlg.cb_rig.setCurrentText("SEQ107")
dlg._refresh_diff()
pg = dlg.rtree.topLevelItem(2)
check("key shot: the new Light Select reads New", any(pg.child(i).text(0) == "LS_key" and pg.child(i).text(1) == "New"
      for i in range(pg.childCount())), [(pg.child(i).text(0), pg.child(i).text(1)) for i in range(pg.childCount())])
check("publish with render", dlg._publish() is True)
rig107 = R.load_rig(R.latest(dlg.root, "SEQ107")[1])
check("rig keeps the look: renderer + Light Select, not the standard passes", rig107["render"]["renderer"]["dmc_earlyTermination_threshold"] == 0.005
      and [p["name"] for p in rig107["render"]["passes"]] == ["LS_key"])
# Preview profile from the key shot
FakeScene.render["resolution"] = [960, 540, 1.0]
FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] = 0.05
next(p for p in FakeScene.render["passes"] if p["name"] == "VRayCryptomatte")["enabled"] = False
dlg._test_size = {"by": "width", "value": 960}
dlg._make_preview()
dlg._test_size = None
pv = RR.load_project(os.path.join(ROOT, "VFX-ERSO"))["preview"]
check("preview profile: 960 wide (of the plate), threshold, cryptomatte off", pv.get("size") == {"by": "width", "value": 960}
      and RR.preview_res(RR.load_project(os.path.join(ROOT, "VFX-ERSO")))[:2] == [960, 540] and pv["renderer"] == {"dmc_earlyTermination_threshold": 0.05}
      and pv["passes_off"] == ["VRayCryptomatte"], pv)
check("scene counts as Preview now", FakeScene.get_quality() == "preview" and dlg.btn_prev.isChecked())
_v0 = R.latest(dlg.root, "SEQ107")[0]
check("publish in Preview works", dlg._publish() is not False)
_rp = R.load_rig(R.latest(dlg.root, "SEQ107")[1])
check("…with the Final look (not the preview settings), and the shot stays in Preview",
      R.latest(dlg.root, "SEQ107")[0] == _v0 + 1 and _rp["render"]["renderer"].get("dmc_earlyTermination_threshold") == 0.005
      and all(p.get("enabled", True) for p in _rp["render"].get("passes", []))
      and FakeScene.get_quality() == "preview" and FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] == 0.05,
      (_rp["render"]["renderer"], FakeScene.get_quality()))
dlg._set_quality("final")
check("Final puts the look back", FakeScene.render["resolution"][:2] == [1920, 1080] and
      FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] == 0.005 and dlg.btn_final.isChecked())
dlg.grab().save(PREFIX + "render_key.png")
dlg.close()
# an empty shot of the sequence: Sync → lights + every pass + resolution
FakeScene.lights = []; FakeScene.fp = {}; FakeScene.render = fresh_render(1280, 720)
dlg = open_shot("ERSO_5027_0300_WAN", seq="107")
dlg.tabs.setCurrentIndex(1)
rs = RR.summary(dlg.rrows)
check("empty shot: 3 passes missing, resolution changed", rs["missing"] == 3 and rs["changed"] >= 1, rs)
dlg.tabs.setCurrentIndex(0)
dlg._sync()
names = sorted(p["name"] for p in FakeScene.render["passes"])
check("sync: passes created, resolution and look set", names == ["LS_key", "VRayCryptomatte", "VRayDiffuseFilter"] and
      FakeScene.render["resolution"][:2] == [1920, 1080] and FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] == 0.005, names)
check("render in step", RR.summary(dlg.rrows)["changed"] + RR.summary(dlg.rrows)["missing"] == 0, RR.summary(dlg.rrows))
dlg.tabs.setCurrentIndex(1); app.processEvents()
dlg.grab().save(PREFIX + "render_shot.png")
# a shot's own render change → override (Shot mode), Check
FakeScene.render["renderer"]["gi_on"] = False
dlg._refresh_diff()
check("shot mode: a look setting changed here is an override", FakeScene.get_render_overrides() == ["r:gi_on"])
FakeScene.render["resolution"] = [1000, 500, 1.0]
dlg._refresh_diff()
check("project resolution is not auto-overridden", "res" not in FakeScene.get_render_overrides()
      and any(r["key"] == "res" and r["status"] == "changed" for r in dlg.rrows))
dlg._set_quality("preview")
msgs = []
QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: msgs.append(a[2]))
issues = dlg._check()
check("check: preview + resolution", any("Preview" in i for i in issues) and any("Resolution" in i for i in issues), issues)
dlg._set_quality("final"); dlg._sync()
QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[2]))
issues = dlg._check()
check("check after sync: ready", issues == [], issues)
# Sync while in Preview: synced as Final, Preview again; Final then gives the synced values, not the old ones
FakeScene.render["resolution"] = [1000, 500, 1.0]
dlg._set_quality("preview")
dlg._sync()
check("sync in Preview stays in Preview, at the preview size", FakeScene.get_quality() == "preview"
      and FakeScene.render["resolution"][:2] == [960, 540], FakeScene.render["resolution"])
dlg._set_quality("final")
check("…and Final gives the synced resolution (not the old 1000×500)", FakeScene.render["resolution"][:2] == [1920, 1080],
      FakeScene.render["resolution"])
# a selection syncs only what's selected, in the tab you're on
FakeScene.render["passes"] = [p for p in FakeScene.render["passes"] if p["name"] != "VRayDiffuseFilter"]
light("LGT_key")["params"]["multiplier"] = 99.0
dlg._refresh_diff()
dlg.tabs.setCurrentIndex(1)
for i in range(dlg.rtree.topLevelItemCount()):
    g = dlg.rtree.topLevelItem(i)
    for j in range(g.childCount()):
        it = g.child(j)
        k = it.data(0, QtCore.Qt.UserRole)
        it.setSelected(k is not None and dlg.rrows[k]["key"] == "pass:VRayDiffuseFilter")
dlg._sync()
check("render tab, one pass selected: only that one synced", any(p["name"] == "VRayDiffuseFilter" for p in FakeScene.render["passes"])
      and light("LGT_key")["params"]["multiplier"] == 99.0)
dlg.rtree.clearSelection(); dlg.tabs.setCurrentIndex(0); dlg.tree.clearSelection()
sf = R.load_shot_setup(R.shot_file(dlg.ctx["projects"], "SEQ107"))
check("shot file keeps the render override value", sf["render_overrides"] == {"r:gi_on": False}, sf.get("render_overrides"))
dlg.close()

# ── 11 · Sync: Lights · Render checks, asks before changing the shot's render, own size, Overscan Modifier ──
FakeScene.lights = []; FakeScene.fp = {}; FakeScene.render = fresh_render(1280, 720)
FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] = 0.03
dlg = open_shot("ERSO_5027_0400_WAN", seq="107")
check("project line: plate, Final, Preview", "Plate 3840×2160" in dlg.proj_line.text() and "Final 50% → 1920×1080" in dlg.proj_line.text(),
      dlg.proj_line.text())
check("sync checks visible in Shot mode", dlg.chk_sync_l.isVisibleTo(dlg) and dlg.chk_sync_r.isVisibleTo(dlg))
dlg.chk_sync_r.setChecked(False)
check("render unticked: saved for the shot", FakeScene.get_sync_what() == {"lights": True, "render": False})
dlg._sync()
check("lights only: lights synced, render untouched", len(FakeScene.lights) == 1 and FakeScene.render["resolution"][:2] == [1280, 720]
      and FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] == 0.03)
dlg.chk_sync_r.setChecked(True)
dlg._test_confirm = "cancel"; dlg._asked = []
dlg._sync()
check("sync asks what it changes, cancel leaves it", any("Resolution" in l and "1280×720" in l for l in dlg._asked)
      and FakeScene.render["resolution"][:2] == [1280, 720], dlg._asked)
dlg._test_confirm = "keep"
dlg._sync()
check("keep this shot's: resolution + threshold stay, as overrides; missing passes created",
      FakeScene.render["resolution"][:2] == [1280, 720] and FakeScene.render["renderer"]["dmc_earlyTermination_threshold"] == 0.03
      and RR.RES in FakeScene.get_render_overrides() and len(FakeScene.render["passes"]) == 3, FakeScene.get_render_overrides())
dlg.tabs.setCurrentIndex(1); app.processEvents()
check("own size shown as Own", any(dlg.rtree.topLevelItem(0).child(i).text(1) == "Own" for i in range(dlg.rtree.topLevelItem(0).childCount())))
dlg.grab().save(PREFIX + "render_own.png")
# revert the resolution (undistort no more) → the project's Final
for i in range(dlg.rtree.topLevelItemCount()):
    g = dlg.rtree.topLevelItem(i)
    for j in range(g.childCount()):
        it = g.child(j); k = it.data(0, QtCore.Qt.UserRole)
        it.setSelected(k is not None and dlg.rrows[k]["key"] == RR.RES)
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok)
dlg._revert()
check("revert own size: 1920×1080", FakeScene.render["resolution"][:2] == [1920, 1080] and RR.RES not in FakeScene.get_render_overrides())
# Keep as this shot's button: an undistort's size
FakeScene.render["resolution"] = [2006, 1128, 1.0]
dlg._refresh_diff(); dlg.tabs.setCurrentIndex(1)
for i in range(dlg.rtree.topLevelItemCount()):
    g = dlg.rtree.topLevelItem(i)
    for j in range(g.childCount()):
        it = g.child(j); k = it.data(0, QtCore.Qt.UserRole)
        it.setSelected(k is not None and dlg.rrows[k]["key"] == RR.RES)
dlg._keep_render()
dlg._test_confirm = "apply"; dlg.rtree.clearSelection(); dlg._sync()
check("Keep as this shot's: the undistort size survives Sync", FakeScene.render["resolution"][:2] == [2006, 1128])
dlg._set_quality("preview")
check("preview of the own size: its %", FakeScene.render["resolution"][:2] == [1002, 564], FakeScene.render["resolution"])
dlg._set_quality("final")
check("final: own size back", FakeScene.render["resolution"][:2] == [2006, 1128])
dlg._sync(revert=True) if False else None
# Overscan Modifier on a camera: resolution is its, nothing asked, Preview scales it
FakeScene.set_render_overrides([]); FakeScene.render["resolution"] = [2112, 1188, 1.0]; FakeScene.osc = "CAM_0400"
dlg._refresh_diff(); dlg.tabs.setCurrentIndex(1); app.processEvents()
check("overscan row shown", any(dlg.rtree.topLevelItem(0).child(i).text(1) == "Overscan" for i in range(dlg.rtree.topLevelItem(0).childCount())))
check("project line names the overscan camera", "Overscan Modifier on CAM_0400" in dlg.proj_line.text())
dlg.grab().save(PREFIX + "render_overscan.png")
dlg._asked = []; dlg.rtree.clearSelection(); dlg._sync()
check("sync with overscan: resolution untouched, not asked", FakeScene.render["resolution"][:2] == [2112, 1188]
      and not any("Resolution" in l for l in dlg._asked))
check("check with overscan: no resolution issue", not any("Resolution" in i for i in dlg._check() or []))
FakeScene.osc = None
dlg.close()

# ── 12 · sizes by width, passes in Preview, a shot's pieces to the rig / standard, Copy to…, Update à la carte ──
FakeScene.lights = []; FakeScene.fp = {}; FakeScene.render = fresh_render(1920, 1080)
dlg = open_shot("ERSO_5027_0500_WAN", seq="107")
dlg._sync()
dlg._test_size = {"by": "width", "value": 2500}
dlg._make_final()
prj = RR.load_project(os.path.join(ROOT, "VFX-ERSO"))
check("Make these settings Final: 2500 wide", prj["final"] == {"by": "width", "value": 2500}
      and FakeScene.render["resolution"][:2] == [2500, 1406], (prj["final"], FakeScene.render["resolution"]))
check("project line: Final 2500 wide, Preview", "Final 2500 wide → 2500×1406" in dlg.proj_line.text()
      and "Preview 960 wide → 960×540" in dlg.proj_line.text(), dlg.proj_line.text())
next(p for p in FakeScene.render["passes"] if p["name"] == "VRayCryptomatte")["enabled"] = False
dlg._test_size = {"by": "width", "value": 1920}
dlg._make_preview()
prj = RR.load_project(os.path.join(ROOT, "VFX-ERSO"))
check("Make these settings Preview: 1920 of the plate (not % of the Final)", RR.preview_res(prj)[:2] == [1920, 1080]
      and FakeScene.render["resolution"][:2] == [1920, 1080] and FakeScene.get_quality() == "preview", FakeScene.render["resolution"])
dlg._set_quality("final")
check("final: 2500 back", FakeScene.render["resolution"][:2] == [2500, 1406])
dlg._test_size = None
check("quality row shows the preview size", "1920×1080" in dlg.quality_lbl.text(), dlg.quality_lbl.text())
# passes in Preview
dlg._set_quality("preview")
cry = lambda: next(p for p in FakeScene.render["passes"] if p["name"] == "VRayCryptomatte")["enabled"]
check("preview: passes off (unticked)", cry() is False and all(not p["enabled"] for p in FakeScene.render["passes"])
      and dlg.chk_pv_passes.isVisibleTo(dlg) and not dlg.chk_pv_passes.isChecked())
_pv_keep = dict(dlg.project["preview"]); dlg.project["preview"]["passes_off"] = []; dlg._show_quality()
check("passes tick there even when the profile turns no pass off", dlg.chk_pv_passes.isVisibleTo(dlg))
dlg.project["preview"] = _pv_keep; dlg._show_quality()
dlg.chk_pv_passes.setChecked(True)
check("passes in Preview on: every pass on right away, still Preview", cry() is True and FakeScene.get_quality() == "preview"
      and all(p["enabled"] for p in FakeScene.render["passes"]))
dlg._set_quality("final"); dlg._set_quality("preview")
check("remembered: Preview keeps them on", cry() is True)
dlg.grab().save(PREFIX + "preview_passes.png")
dlg._set_quality("final")
# a pass added in this shot → published to the rig on its own
FakeScene.render["passes"].append({"name": "VRayZDepth", "class": "VRayZDepth", "enabled": True, "props": {"zdepth_max": 500.0}})
dlg._refresh_diff(); dlg.tabs.setCurrentIndex(1)
def sel_render(key):
    for i in range(dlg.rtree.topLevelItemCount()):
        g = dlg.rtree.topLevelItem(i)
        for j in range(g.childCount()):
            it = g.child(j); k = it.data(0, QtCore.Qt.UserRole)
            it.setSelected(k is not None and dlg.rrows[k]["key"] == key)
sel_render("pass:VRayZDepth")
dlg._test_menu = []; dlg._render_menu(QtCore.QPoint(5, 5))
check("render menu: publish to the rig, add to the standard", any(t.startswith("Publish to the rig SEQ107 (v") for t in dlg._test_menu)
      and "Add to the project standard…" in dlg._test_menu, dlg._test_menu)
dlg._test_menu = None
v_before = R.latest(dlg.root, "SEQ107")[0]
dlg._publish_piece(rkeys=["pass:VRayZDepth"])
rig_new = R.load_rig(R.latest(dlg.root, "SEQ107")[1])
check("pass published alone: new version with ZDepth, pinned to it", rig_new["version"] == v_before + 1 and dlg.pinned == rig_new["version"]
      and "VRayZDepth" in [p["name"] for p in rig_new["render"]["passes"]] and "from ERSO_5027_0500_WAN" in rig_new["note"], rig_new.get("note"))
check("…the rest of the rig as it was", rig_new["render"]["renderer"] == R.load_rig(R.version_path(dlg.root, "SEQ107", v_before))["render"]["renderer"])
# a light of this shot → Copy to 0300, published to the rig
FakeScene.lights.append(L("LGT_kick_window", 4.0, (5, 0, 0)))
dlg._refresh_diff(); dlg.tabs.setCurrentIndex(0)
for i in range(dlg.tree.topLevelItemCount()):
    it = dlg.tree.topLevelItem(i); it.setSelected(it.text(0) == "LGT_kick_window")
dlg._test_menu = []; dlg._lights_menu(QtCore.QPoint(5, 5))
check("lights menu: publish, copy to", any(t.startswith("Publish to the rig") for t in dlg._test_menu) and "Copy to shots…" in dlg._test_menu, dlg._test_menu)
dlg._test_menu = None
dlg._test_shots = ["ERSO_5027_0300_WAN"]
dlg._copy_to(dlg._selected_rows())
inbox = R.read_inbox(dlg.ctx["projects_of"]("ERSO_5027_0300_WAN"))
check("copy to 0300: in its inbox", len(inbox) == 1 and inbox[0]["light"]["name"] == "LGT_kick_window" and inbox[0]["from"] == "ERSO_5027_0500_WAN")
kick = light("LGT_kick_window")
dlg._publish_piece(lights=[r for r in dlg.rows if r["name"] == "LGT_kick_window"])
rig_l = R.load_rig(R.latest(dlg.root, "SEQ107")[1])
check("light published alone: it's the rig's", "LGT_kick_window" in [l["name"] for l in rig_l["lights"]] and kick["rig"] == "SEQ107"
      and dlg.pinned == rig_l["version"])
dlg.close()
# 0300 opens: the inbox offers it; it's on an older version — Update à la carte
lights_0300 = [L("LGT_key", 10.0, (0, 0, 0))]
FakeScene.lights = lights_0300; FakeScene.fp = {}; FakeScene.render = fresh_render(1920, 1080)
dlg = open_shot("ERSO_5027_0300_WAN", seq="107")
check("inbox shown", dlg.inbox_box.isVisibleTo(dlg) and "LGT_kick_window" in dlg.inbox_lbl.text(), dlg.inbox_lbl.text())
dlg.grab().save(PREFIX + "inbox.png")
dlg._inbox_import()
check("imported as this shot's light, inbox empty", any(d["name"] == "LGT_kick_window" for d in FakeScene.lights) and
      not dlg.inbox_box.isVisibleTo(dlg) and R.read_inbox(dlg.ctx["projects"]) == [])
FakeScene.lights = [d for d in FakeScene.lights if d["name"] != "LGT_kick_window"]
dlg.close()
# pin 0300 to the version before the pieces, then Update leaving the ZDepth out
sf = R.shot_file(os.path.join(ROOT, "VFX-ERSO", "107", "ERSO_5027_0300_WAN", "3D", "8_lighting", "1_projects"), "SEQ107")
d300 = R.load_shot_setup(sf); d300["based_on"] = v_before; R.save_shot_setup(sf, d300)
dlg = open_shot("ERSO_5027_0300_WAN", seq="107")
dlg._sync()
check("0300 on the old version", dlg.pinned == v_before and dlg.btn_update.isVisibleTo(dlg), dlg.pinned)
_items = []
dlg._pick_update = lambda title, items: (_items.extend(items), {"K:pass:VRayZDepth"})[1]
dlg._update()
check("update lists the pass and the light", any(i == "K:pass:VRayZDepth" for i, _, _ in _items) and
      any(t.startswith("LGT_kick_window: new light") for _, t, _ in _items), _items)
check("update à la carte: the light comes, the ZDepth doesn't", any(d["name"] == "LGT_kick_window" for d in FakeScene.lights)
      and not any(p["name"] == "VRayZDepth" for p in FakeScene.render["passes"]) and dlg.pinned == R.latest(dlg.root, "SEQ107")[0])
dlg.close()

# ── 13 · Publish collects the textures its lights use into the sequence's library ──
FakeScene.lights = []; FakeScene.fp = {}; FakeScene.render = fresh_render(1920, 1080)
dlg = open_shot("ERSO_5027_0200_WAN", seq="107")
nas = os.path.join(ROOT, "NAS", "hdri"); os.makedirs(nas, exist_ok=True)
src_hdri = os.path.join(nas, "night_city_8k.exr"); open(src_hdri, "wb").write(b"exr")
src_box = os.path.join(nas, "softbox_strip.exr"); open(src_box, "wb").write(b"exr")
dome = L("LGT_env", 1.0, (0, 0, 0)); dome["class"] = "VRayLight"; dome["params"]["type"] = 1   # V-Ray dome
dome["params"]["texmap"] = {"map": "VRayBitmap", "mapname": "dome_map", "props": {"HDRIMapName": src_hdri}}
box = L("LGT_kick", 2.0, (1, 0, 0)); box["params"]["texmap"] = {"map": "Bitmaptexture", "props": {"fileName": src_box}}
lost = L("LGT_lost", 1.0, (2, 0, 0)); lost["params"]["texmap"] = {"map": "Bitmaptexture", "props": {"fileName": "Z:/gone/x.exr"}}
for i_, d_ in enumerate((dome, box, lost)):
    d_["id"] = "tx%d" % i_
FakeScene.lights = [dome, box, lost]
rig = R.new_rig("SEQ107", FakeScene.lights)
ver, path = R.save_rig(dlg.root, rig)
clog = dlg._collect_library(path)
newrig = R.load_rig(path)
lib = os.path.join(dlg.root, "_library")
pd = next(l for l in newrig["lights"] if l["name"] == "LGT_env")["params"]["texmap"]["props"]["HDRIMapName"]
pb = next(l for l in newrig["lights"] if l["name"] == "LGT_kick")["params"]["texmap"]["props"]["fileName"]
check("publish collects: the dome's HDRI → _library/hdri, the softbox → _library/lights",
      os.path.isfile(os.path.join(lib, "hdri", "night_city_8k.exr")) and os.path.isfile(os.path.join(lib, "lights", "softbox_strip.exr"))
      and os.path.dirname(pd) == os.path.join(lib, "hdri") and os.path.dirname(pb) == os.path.join(lib, "lights"), clog)
check("publish collects: a missing file is reported", any("not found" in l for l in clog), clog)
check("…and the key shot's lights point at the library", light("LGT_env")["params"]["texmap"]["props"]["HDRIMapName"] == pd)
check("the _library folder isn't a rig", "_library" not in R.list_rigs(dlg.root))
dlg.close()

# ── 14 · global ↔ only this shot (right-click) ──
FakeScene.lights = []; FakeScene.fp = {}; FakeScene.render = fresh_render(1920, 1080)
dlg = open_shot("ERSO_5027_0300_WAN", seq="107")
dlg._sync()
for i in range(dlg.tree.topLevelItemCount()):
    it = dlg.tree.topLevelItem(i); it.setSelected(it.text(0) == "LGT_key")
dlg._test_menu = []; dlg._lights_menu(QtCore.QPoint(3, 3))
check("menu: Only in this shot", "Only in this shot" in dlg._test_menu, dlg._test_menu)
dlg._test_menu = None
key_l = light("LGT_key")
dlg._move_scope([r for r in dlg.rows if r["name"] == "LGT_key"], False)
check("only in this shot: no Missing row, shown as Only this shot", not any(r["status"] == "missing" for r in dlg.rows)
      and any(dlg.tree.topLevelItem(i).text(1) == "Only this shot" for i in range(dlg.tree.topLevelItemCount())))
for i in range(dlg.tree.topLevelItemCount()):
    it = dlg.tree.topLevelItem(i); it.setSelected(it.text(0) == "LGT_key")
dlg._test_menu = []; dlg._lights_menu(QtCore.QPoint(3, 3))
check("menu: Back to the rig", "Back to the rig" in dlg._test_menu, dlg._test_menu)
dlg._test_menu = None
dlg._move_scope([r for r in dlg.rows if r["name"] == "LGT_key"], True)
check("back to the rig: the rig's light again", key_l["rig"] == "SEQ107" and FakeScene.get_excluded("SEQ107") == [])
dlg.close()

# pictures of the size dialogs
dlg = open_shot("ERSO_5027_0500_WAN", seq="107")
dlg._test_standard = None
_shots = iter(["dlg_standard", "dlg_preview"])
def _grab(self):
    self.resize(660, self.sizeHint().height()); self.show(); app.processEvents()
    self.grab().save(PREFIX + next(_shots) + ".png"); return 0
QtWidgets.QDialog.exec = _grab
dlg._standard_dialog([2500, 1406, 1.0], 2)
dlg._size_dialog("Light Rig · Preview size", "Preview size of project ERSO", {"by": "width", "value": 1920},
                 "Against the plate — 1920 wide, 50%… A shot of its own size (undistort, Overscan Modifier) gets it at the same ratio.")
dlg.close()

print("\n%d failures %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
