"""Light Rig: list of changes on publish, updates with new lights, what a version switch loses, retired versions
and Light Selects. Same dependencies as test_scene_mix.py.
    python dev/test_rig_changes.py [prefix for PNGs]"""
import copy, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS

PREFIX = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = sys.argv[:1]
from test_scene_mix import L, Light, W, QtCore, QtGui, rt, nodes, props, publish, shift, mix, panel, folder
from studio_lightrig_max import changes, versions
import os

R = L.R
app = W.QApplication.instance() or W.QApplication([])


class Arr(list):
    kind = "Array"


class Element:
    kind = "VRayLightSelect"

    def __init__(self, name, lights):
        self.elementName, self.enabled, self.lights = name, True, Arr(lights)


rt.Array = Arr
rt.append = lambda a, n: a.append(n)
ELEMENTS = []
L._elements = lambda: ELEMENTS
names_of = rt.getPropNames
rt.getPropNames = lambda o: ["lights"] if isinstance(o, Element) else names_of(o)
kill = rt.delete


def delete(n):                       # like Max: a deleted light leaves the lists
    kill(n)
    for e in ELEMENTS:
        e.lights = Arr(x for x in e.lights if x is not n)


rt.delete = delete
root = tempfile.mkdtemp()
NAME = "R2700"
read = lambda: mix.SceneMix(L, root)


def made_in(shot, name=NAME, v=1):
    path = Path(R.version_path(root, name, v))
    d = json.loads(path.read_text())
    d["source"] = dict(d.get("source") or {}, shot=shot)
    path.write_text(json.dumps(d))


def lib(v, name=NAME):
    return {d["name"]: d["params"]["multiplier"] for d in R.load_rig(R.version_path(root, name, v))["lights"]}


def lamp(name, value):
    n = Light()
    n.name, n.multiplier, n.normalizeColor = name, value, 3
    return n


def scene(v=1, ids=None):
    nodes.clear(); props.clear(); ELEMENTS.clear()
    read().import_lights(NAME, v, ids or [str(i) for i in range(3)])


def by(name):
    return next(n for n in nodes if n.name == name)


def rows():
    return {r["name"]: r for r in read().rows.values()}


# ── the window ───────────────────────────────────────────────────────────────
class Base(W.QDialog):
    def __init__(self, *a):
        super().__init__()
        self.outer = W.QVBoxLayout(self); self.foot = W.QHBoxLayout(); self.outer.addLayout(self.foot)
    def card(self, *a):
        box = W.QVBoxLayout(); self.outer.insertLayout(self.outer.count() - 1, box); return box
    def flat_button(self, name, fn, *a):
        b = W.QPushButton(name); b.clicked.connect(fn); return b
    main_button = flat_button
    label = lambda self, s, *a: W.QLabel(s)


scope = dict(os=os, sys=sys, json=json, QtCore=QtCore, QtWidgets=W, QtGui=QtGui, PIPE_DIR=root, StmToolDialog=Base,
             IC_ACCENT="#4ec9c9", IC_ACCENT2="#d4b44a", G_LIGHTRIG="", rt=rt)
exec((folder.parent / "tools/lightrig/ui.py").read_text(encoding="utf8"), scope)
Classic = scope["LightRigDialog"]
Classic.MIX_ICON = ""
SHOT = ["ERSO_5027_3100_WAN"]
Classic._context = lambda self: dict(shot=SHOT[0], root=root)
sys.path.insert(0, str(folder.parent / "tools"))
import stm_rig_ui

L.read_render = lambda: dict(resolution=[1920, 1080, 1.0], renderer={}, passes=[])
L.overscan_camera = lambda: None
DARK = "QWidget{background:#2b2b2b;color:#dddddd;font-size:9pt} QPushButton{border:1px solid #4a4a4a;padding:5px 12px;border-radius:3px}"
BOXES = []
W.QMessageBox.critical = staticmethod(lambda *a, **k: BOXES.append(a[-1]))
W.QMessageBox.information = staticmethod(lambda *a, **k: BOXES.append(a[-1]))
P = panel.build(Base, Classic, L, stm_rig_ui)
STEP = [None]


def run(dlg):
    if isinstance(dlg, W.QMessageBox):
        BOXES.append(dlg.text()); return 1
    return 1 if STEP[0](dlg) is not False else 0


panel.run_dialog = run


def shot(dlg, name):
    if PREFIX:
        dlg.setStyleSheet(DARK); dlg.ensurePolished(); dlg.show(); app.processEvents(); dlg.grab().save(PREFIX + name + ".png"); dlg.hide()


def lines(dlg):
    return {(i.parent().text(0) if e["data"][0] in ("changed", "take") else "", i.text(0)): i.checkState(0) == QtCore.Qt.Checked
            for i, e in dlg.leaves}


def window(name="ERSO_5027_2700_WAN"):
    SHOT[0] = name
    p = P(); p.confirm = lambda *a: True
    assert p.model, p.sum_lbl.text()
    return p


# ── 1 + 4: publishing from another shot ──────────────────────────────────────
publish(root, NAME, [1.0, 2.0, 3.0]); made_in("ERSO_5027_2700_WAN")
scene()
by("Lamp1").multiplier = 99.0                    # the dome of the 3100
lamp("LGT_tail_L", 7.0); lamp("LGT_tail_R", 8.0)
p = window("ERSO_5027_3100_WAN")
seen = {}


def step(dlg):
    seen.update(lines(dlg)); seen["banner"] = dlg.banner.isVisibleTo(dlg); seen["ok"] = dlg.ok.text(); shot(dlg, "publish_foreign")


STEP[0] = step
p.publish()
assert not BOXES, BOXES
assert seen["banner"] and seen[("Lamp1", "multiplier")] is False and seen[("", "LGT_tail_L")], seen
assert lib(2) == {"Lamp0": 1.0, "Lamp1": 2.0, "Lamp2": 3.0, "LGT_tail_L": 7.0, "LGT_tail_R": 8.0}, lib(2)
r = rows()
assert r["Lamp1"]["status"] == "Override" and r["Lamp1"]["version"] == 2 and by("Lamp1").multiplier == 99.0
assert r["LGT_tail_L"]["rig"] == NAME and r["LGT_tail_L"]["version"] == 2
print("PASS publishing from another shot: warned, its changes stay out unless ticked, new lights go in")

called = []
p.save_new = lambda: called.append(1)
STEP[0] = lambda d: (next(b for b in d.banner.findChildren(W.QPushButton)).click(), False)[1]
p.publish()
assert called and R.latest(root, NAME)[0] == 2
print("PASS the warning leads to a rig of its own")

# ── 2: the other shot gets the new lights ────────────────────────────────────
scene(1)
by("Lamp2").multiplier = 33.0                    # edited in the 2700
p = window("ERSO_5027_2700_WAN")
seen.clear()
STEP[0] = lambda d: (seen.update(lines(d)), shot(d, "updates"))[0]
p.updates()
assert not BOXES, BOXES
assert seen == {("", "LGT_tail_L"): True, ("", "LGT_tail_R"): True}, seen
m = read()
assert len(nodes) == 5 and len(m.groups) == 1 and {x["version"] for x in m.rows.values()} == {2}
assert by("Lamp2").multiplier == 33.0 and rows()["Lamp2"]["status"] == "Override" and by("LGT_tail_L").multiplier == 7.0
print("PASS updates bring the new lights into the same instance, and keep local edits")

# a light taken out of the shot on purpose isn't pushed back, one gone from the rig isn't an error
m = read(); m.detach([rows_ for n, rows_ in rows().items() if n == "LGT_tail_R"], "remove")
rig = R.load_rig(R.version_path(root, NAME, 2)); rig["lights"] = [d for d in rig["lights"] if d["name"] != "Lamp0"]
rig["lights"][0]["params"]["multiplier"] = 20.0; R.save_rig(root, rig)
p = window(); seen.clear(); STEP[0] = lambda d: seen.update(lines(d))
p.updates()
assert not BOXES, BOXES
assert seen == {("Lamp1", "multiplier"): True, ("", "Lamp0"): False, ("", "LGT_tail_R"): False}, seen
assert by("Lamp1").multiplier == 20.0 and rows()["Lamp0"]["version"] == 2 and "LGT_tail_R" not in rows()
print("PASS updates: removed on purpose stays out, no longer in the rig stays until ticked")

# ── 5: publish over a version this scene never took ──────────────────────────
scene(1)
by("Lamp2").multiplier = 44.0
p = window(); seen.clear()


def mine(dlg):
    seen.update(lines(dlg)); seen["note"] = [i.text(3) for i, e in dlg.leaves if i.text(3)]; shot(dlg, "publish_theirs")
    dlg.preset(lambda e: e["data"][0] != "removed")


STEP[0] = mine
p.publish()
assert not BOXES, BOXES
assert seen[("Lamp1", "multiplier")] is False and seen[("Lamp2", "multiplier")] is True, seen
assert "Changed in v003, not here" in seen["note"], seen
assert lib(4) == {"Lamp0": 1.0, "Lamp1": 2.0, "Lamp2": 44.0, "LGT_tail_L": 7.0, "LGT_tail_R": 8.0}, lib(4)
assert {x["version"] for x in rows().values()} == {4}
print("PASS publishing without updating first: what others changed is marked, unticked removals stay in the rig")
STEP[0] = lambda d: d.preset(lambda e: True)
p.publish()
assert set(lib(5)) == {"Lamp0", "Lamp1", "Lamp2"}
print("PASS ticked removals leave the rig")

# ── 3 + 7: change version ────────────────────────────────────────────────────
scene(4, [d["id"] for d in R.load_rig(R.version_path(root, NAME, 4))["lights"]])
tail = {n.name: n for n in nodes}
ELEMENTS += [Element("LS_tail", [tail["LGT_tail_L"], tail["LGT_tail_R"]]), Element("LS_env", [tail["Lamp1"]]),
             Element("LS_mix", [tail["Lamp0"], tail["LGT_tail_L"]])]
by("Lamp1").multiplier = 77.0
old_env = by("Lamp1")
p = window(); seen.clear(); BOXES.clear()


def keep(dlg):
    seen.update({i.text(0): i.checkState(0) == QtCore.Qt.Checked for i, _ in dlg.leaves}); shot(dlg, "switch")
    for i, _ in dlg.leaves:
        if i.text(0) in ("LGT_tail_L", "Lamp1"): i.setCheckState(0, QtCore.Qt.Checked)


STEP[0] = keep
p.load_version(1)
assert seen == {"LGT_tail_L": False, "LGT_tail_R": False, "Lamp1": False}, seen
r = rows()
assert set(r) == {"Lamp0", "Lamp1", "Lamp2", "LGT_tail_L"} and r["LGT_tail_L"]["status"] == "Local", list(r)
assert by("Lamp1").multiplier == 77.0 and r["Lamp1"]["status"] == "Override" and by("Lamp2").multiplier == 3.0
assert by("Lamp1") is not old_env and [n.name for n in ELEMENTS[1].lights] == ["Lamp1"] and ELEMENTS[1].lights[0] is by("Lamp1")
assert [n.name for n in ELEMENTS[2].lights] == ["Lamp0", "LGT_tail_L"]
assert len(BOXES) == 1 and "LS_tail has 1 light(s) less" in BOXES[0], BOXES
assert "In no Light Select: Lamp2" in p.sum_lbl.text(), p.sum_lbl.text()
print("PASS version switch: shows what goes, keeps what is ticked, Light Selects follow the recreated lights")
BOXES.clear(); before = [(n.name, n.multiplier) for n in nodes]
STEP[0] = lambda d: False
by("Lamp0").multiplier = 5.5; p.refresh(); p.load_version(4)
assert by("Lamp0").multiplier == 5.5 and len(nodes) == 4 and p.sum_lbl.text() == "Version not changed."
print("PASS cancel leaves the scene as it was")

# ── 6: retire, bring back, make latest ───────────────────────────────────────
scene(5); p = window(); STEP[0] = lambda d: None; BOXES.clear()
p.retire(NAME, 5)
assert R.latest(root, NAME)[0] == 4 and 5 not in [v for v, _ in R.list_versions(root, NAME)]
assert {x["version"] for x in rows().values()} == {4} and len(nodes) == 5         # loaded the one before
scene(5); p = window()
assert "retired" in p.versions.currentText() and "was retired" in p.available.text(), p.versions.currentText()
assert all(x["status"] == "OK" for x in rows().values())                          # it still works where it is used
by("Lamp0").multiplier = 6.0; p.publish()
assert R.latest(root, NAME)[0] == 6 and {x["version"] for x in rows().values()} == {6}, R.latest(root, NAME)
p.make_latest(NAME, 1)
assert R.latest(root, NAME)[0] == 7 and lib(7) == lib(1)
p.bring_back(NAME, 5); assert 5 in [v for v, _ in R.list_versions(root, NAME)]
for v in (1, 2, 3, 4, 5, 6): versions.retire(R, root, NAME, v)
try: versions.retire(R, root, NAME, 7); assert False
except ValueError: pass
assert all(Path(R.version_path(root, NAME, v)).exists() for v in range(1, 8))
print("PASS retire, use a retired version, number never repeated, make latest, bring back, last one protected")
assert changes.brief({"map": "VRayBitmap", "props": {"HDRIMapName": "T:\\hdri\\noche_3100.exr"}}) == "noche_3100.exr"
