"""Light Selects travel with the rig, quality with the shared profile. Two shots, two rigs, one profile.
Same dependencies as test_scene_mix.py.
    python dev/test_light_selects.py [prefix for PNGs]"""
import sys, json, tempfile
from types import SimpleNamespace as NS

PRE = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = sys.argv[:1]
from test_scene_mix import L as S0
real_read = S0.read_render
import test_rig_changes as T
from test_rig_changes import (L, R, W, QtCore, rt, nodes, props, ELEMENTS, Element, BOXES, STEP, by, lamp, mix, panel, publish)
from studio_lightrig_max import selects, render_profiles as RP

T.PREFIX = PRE
L.read_render = real_read
FILES = {}
proj = tempfile.mkdtemp()
root = tempfile.mkdtemp()


class Pass:
    def __init__(self, kind="VRayZDepth", name=""):
        self.kind, self.elementName, self.enabled = kind, name or kind, True


MGR = NS(on=True, GetElementsActive=lambda: MGR.on, SetElementsActive=lambda f: setattr(MGR, "on", f),
         NumRenderElements=lambda: len(ELEMENTS), GetRenderElement=lambda i: ELEMENTS[i], AddRenderElement=ELEMENTS.append)
VRAY = NS(kind="VRay", samples=24, noise=0.01, gi_on=True, moblur_on=True)
rt.maxOps = NS(GetCurRenderElementMgr=lambda: MGR)
rt.renderers = NS(current=VRAY)
rt.VRayLightSelect = lambda: Element("", [])
rt.VRayZDepth = Pass
rt.Color, rt.Name = "Color", str
rt.renderWidth, rt.renderHeight, rt.renderPixelAspect = 1920, 1080, 1.0
older = rt.getPropNames
rt.getPropNames = lambda o: list(vars(o)) if o is VRAY else ["enabled"] if isinstance(o, Pass) else older(o)

SHOT = [""]
T.Classic._context = lambda self: dict(shot=SHOT[0], root=root, project_dir=proj, seq="5027")
W.QMessageBox.question = staticmethod(lambda *a, **k: (BOXES.append(a[2]), W.QMessageBox.Yes)[1])


def open_scene(shot):
    nodes.clear(); props.clear(); ELEMENTS.clear(); BOXES.clear()
    SHOT[0] = shot
    VRAY.samples, VRAY.noise, VRAY.gi_on = 24, 0.01, True


def window():
    p = T.P(); p.confirm = lambda *a: True
    assert p.model, p.sum_lbl.text()
    return p


def listed():
    return {e.elementName: sorted(n.name for n in e.lights) for e in ELEMENTS if isinstance(e, Element)}


def ticks(d):
    return {i.text(0): (i.text(1), i.text(2), i.text(3), i.checkState(0) == QtCore.Qt.Checked) for i, _ in d.leaves}


# ── the rig carries its Light Selects and nothing else of the render ─────────
publish(root, "AMB", [1.0, 2.0, 3.0]); T.root = root
R_path = R.version_path(root, "AMB", 1)
open_scene("S2700")
mix.SceneMix(L, root).import_lights("AMB", 1, ["0", "1", "2"])
ELEMENTS += [Element("LS_faros", [by("Lamp0"), by("Lamp1")]), Element("LS_dome", [by("Lamp2")]), Pass("VRayZDepth", "Z")]
p = window(); seen = {}
STEP[0] = lambda d: (seen.update(ticks(d)), T.shot(d, "rig_selects") if d.leaves else 0)[0]
p.publish()
assert not BOXES, BOXES
assert seen == {"LS_faros": ("—", "Lamp0, Lamp1", "New", True), "LS_dome": ("—", "Lamp2", "New", True)}, seen
rig = R.load_rig(R.version_path(root, "AMB", 2))
assert rig["render"]["renderer"] == {} and set(selects.published(rig)) == {"LS_faros", "LS_dome"} == {x["name"] for x in rig["render"]["passes"]}
seen.clear(); p.publish(); assert not seen, seen
print("PASS the rig publishes its Light Selects, no samples and no other passes")

# ── another shot imports it: elements are created, with its lights ───────────
open_scene("S2900")
mix.SceneMix(L, root).import_lights("AMB", 2, [d["id"] for d in rig["lights"]])
ELEMENTS.append(Element("LS_dome", []))
own = lamp("LGT_local", 5.0); ELEMENTS[0].lights.append(own)
p = window(); seen.clear(); STEP[0] = lambda d: (seen.update(ticks(d)), T.shot(d, "rig_selects_add"))[0]
p.check_lists([])
assert listed() == {"LS_faros": ["Lamp0", "Lamp1"], "LS_dome": ["LGT_local", "Lamp2"]}, (listed(), BOXES)
seen.clear(); p.check_lists([]); assert not seen
print("PASS importing brings the Light Selects, and local lights already in one stay")

# ── one quality profile, two shots with different rigs ───────────────────────
publish(root, "AMB_3100", [9.0, 8.0])
open_scene("S2700b")
mix.SceneMix(L, root).import_lights("AMB", 2, [d["id"] for d in rig["lights"]])
ELEMENTS += [Element("LS_faros", [by("Lamp0")]), Pass("VRayZDepth", "Z")]
ctx = dict(shot="S2700b", root=root, project_dir=proj, seq="5027")
p = window(); STEP[0] = lambda d: d.profile.setEditText("ERSO")
p.publish_profile("final")
assert not BOXES, BOXES
f = RP.load(ctx, "final", ["ERSO", 1])["frame"]
raw = "".join(x.read_text() for x in __import__("pathlib").Path(proj).rglob("*.json"))
assert [x["name"] for x in f["render"]["passes"]] == ["Z"] and "LS_faros" not in raw and f["render"]["renderer"]["samples"] == 24

open_scene("S3100")
mix.SceneMix(L, root).import_lights("AMB_3100", 1, ["0", "1"])
ELEMENTS.append(Element("LS_sirena", [by("Lamp0")]))
VRAY.samples = 8
ctx["shot"] = "S3100"
RP.sync(L, ctx, {"final": ["ERSO", 1]})
assert VRAY.samples == 24 and listed() == {"LS_sirena": ["Lamp0"]} and ELEMENTS[0].enabled and len(ELEMENTS) == 2
print("PASS a shot with another rig takes the quality, and its own Light Selects aren't touched")

# in Preview the lights change, back in Final the lists are the ones of now
RP.switch(L, {}, "preview", ctx); VRAY.samples = 4
n = lamp("LGT_new", 1.0); ELEMENTS[0].lights.append(n)
RP.switch(L, {}, "final", ctx)
assert VRAY.samples == 24 and listed() == {"LS_sirena": ["LGT_new", "Lamp0"]} and ELEMENTS[0].enabled, (VRAY.samples, listed())
print("PASS lights added to a Light Select in Preview are still there in Final")

# ── publish: what changed, one by one ────────────────────────────────────────
VRAY.samples, VRAY.noise = 32, 0.005
p = window(); seen.clear()


def one(d):
    seen.update(ticks(d)); seen["ok"] = d.ok.text(); T.shot(d, "profile_publish")
    for i, e in d.leaves:
        if e["data"][0] == "r:noise": i.setCheckState(0, QtCore.Qt.Unchecked)
    d.note.setText("less noise in the fog")


STEP[0] = one
p._load_sources("current"); p.publish_profile("final")
assert not BOXES, (BOXES, p.sum_lbl.text())
diff = {k: v for k, v in seen.items() if k != "ok"}
assert len(diff) == 2 and all(v[3] for v in diff.values()) and seen["ok"] == "Publish v002  ·  2 changes", seen
d = RP.load(ctx, "final", ["ERSO", 2])
assert (d["frame"]["render"]["renderer"]["samples"], d["frame"]["render"]["renderer"]["noise"]) == (32, 0.01) and d["note"]
assert VRAY.noise == 0.005 and "r:noise" in L.get_render_overrides() and RP.state(L)["pins"]["final"] == ["ERSO", 2]
RP.sync(L, ctx, {"final": ["ERSO", 2]}); assert VRAY.noise == 0.005
print("PASS profile publish lists each change, unticked stays as this shot's")

# ── a newer version: notice, and what someone else changed isn't overwritten ─
RP.sync(L, ctx, {"final": ["ERSO", 1]}); L.set_render_overrides([]); VRAY.noise = 0.01
assert VRAY.samples == 24
p = window()
assert p.profile_news.isVisibleTo(p) and p.profile_news.text() == "Final v002 available", p.profile_news.text()
if PRE: T.shot(p, "header")
VRAY.gi_on = False
seen.clear(); STEP[0] = lambda d: (seen.update(ticks(d)), T.shot(d, "profile_theirs"), False)[2]
p._load_sources("current"); p.publish_profile("final")
assert sorted((v[3], v[2]) for v in seen.values()) == [(False, "Newer in the profile"), (True, "")], seen
VRAY.gi_on = True; BOXES.clear(); p.take_news()
assert VRAY.samples == 32 and not p.profile_news.isVisibleTo(p), (VRAY.samples, BOXES)
assert "24  →  32" in BOXES[0], BOXES
print("PASS newer version: header notice, their change is marked, one click takes it")

# ── Preview first, Final some day: the shots that took Preview hear about it ──
RP.publish(ctx, "SOLO", "preview", RP.quality_only(RP.capture(L)), "", 0)
open_scene("S4000")
mix.SceneMix(L, root).import_lights("AMB_3100", 1, ["0", "1"])
ctx["shot"] = "S4000"; VRAY.samples = 11
RP.sync(L, ctx, {"preview": ["SOLO", 1]})
p = window(); assert not p.news() and not p.profile_news.isVisibleTo(p)
VRAY.samples = 50; final = RP.quality_only(RP.capture(L)); VRAY.samples = 11
RP.publish(ctx, "SOLO", "final", final, "", 0)
RP.switch(L, {}, "preview", ctx)
p = window(); assert p.profile_news.text() == "Final v001 available", p.profile_news.text()
BOXES.clear(); p.take_news()
assert len(BOXES) == 1 and not p.profile_news.isVisibleTo(p) and L.get_quality() == "preview", BOXES
RP.switch(L, {}, "final", ctx); assert VRAY.samples == 50
print("PASS a Final published later is offered to the shots that only had Preview")

# ── in Preview: its settings, published as Final ─────────────────────────────
open_scene("S2500"); ctx["shot"] = "S2500"
mix.SceneMix(L, root).import_lights("AMB_3100", 1, ["0", "1"])
ELEMENTS += [Element("LS_faros", [by("Lamp0")]), Pass("VRayZDepth", "Z")]
VRAY.samples = 99; RP.publish(ctx, "TRY", "final", RP.quality_only(RP.capture(L)), "a test", 0)
VRAY.samples = 99; RP.sync(L, ctx, {"final": ["TRY", 1]})
RP.switch(L, {}, "preview", ctx); VRAY.samples, VRAY.noise = 16, 0.02
p = window(); p._load_sources("current"); seen.clear(); BOXES.clear()
def texts():
    p.show_profiles(); T.Classic.RenderControls._refresh_render(p); p.fill_render()
    return [b.text() for b in p.rtree.findChildren(W.QPushButton)]


assert "Publish as Final…" in texts(), texts()


def as_final(d):
    seen.update(ticks(d)); seen["title"] = d.windowTitle(); T.shot(d, "publish_as_final")


STEP[0] = as_final; p.publish_profile("final")
assert not BOXES, (BOXES, p.sum_lbl.text())
assert "Preview" in seen.pop("title") and len(seen) == 2, seen
d = RP.load(ctx, "final", ["TRY", 2])
assert (d["frame"]["render"]["renderer"]["samples"], d["frame"]["render"]["renderer"]["noise"], d["frame"]["off"]) == (16, 0.02, False)
assert RP.load(ctx, "final", ["TRY", 1])["frame"]["render"]["renderer"]["samples"] == 99
assert L.get_quality() == "preview" and VRAY.samples == 16 and RP.versions(ctx, "TRY", "preview") == [] and "still in Preview" in p.sum_lbl.text()
RP.switch(L, {}, "final", ctx)
assert (VRAY.samples, VRAY.noise) == (16, 0.02) and listed() == {"LS_faros": ["Lamp0"]} and all(e.enabled for e in ELEMENTS), (VRAY.samples, listed())
VRAY.samples = 24; RP.switch(L, {}, "preview", ctx); assert VRAY.samples == 16
RP.switch(L, {}, "final", ctx); assert VRAY.samples == 24
print("PASS Preview published as Final: the shot stays in Preview, Final finds it, the old version stays")

# unticked: Final keeps its own; passes off in Preview don't go off in Final
RP.switch(L, {}, "preview", ctx); L.toggle_preview_passes(False); assert not any(e.enabled for e in ELEMENTS)
VRAY.samples, VRAY.noise = 5, 0.5
p = window(); p._load_sources("current")


def keep_noise(d):
    for i, e in d.leaves:
        if e["data"][0] == "r:noise": i.setCheckState(0, QtCore.Qt.Unchecked)


STEP[0] = keep_noise; p.publish_profile("final"); assert not BOXES, BOXES
RP.switch(L, {}, "final", ctx)
assert (VRAY.samples, VRAY.noise) == (5, 0.02) and all(e.enabled for e in ELEMENTS), (VRAY.samples, VRAY.noise, [e.enabled for e in ELEMENTS])
print("PASS unticked stays as in Final, and the passes switched off in Preview are on in Final")

# ── Light Selects to a shot whose lights have the same names ─────────────────
rt.objects = nodes if isinstance(nodes, list) else list(nodes.values())
W.QApplication.clipboard().setText("nothing"); assert selects.from_text("nothing") == selects.from_text('{"a": 1}') == []
open_scene("A"); a1, a2, a3 = lamp("LGT_faro_L", 1.0), lamp("LGT_faro_R", 1.0), lamp("LGT_luna", 1.0); four = lamp("LGT_solo_A", 1.0)
ELEMENTS += [Element("LS_faros", [a1, a2]), Element("LS_entorno", [a3, four]), Element("LS_otra", [four])]
text, n = selects.to_text(L); assert n == 3
open_scene("B"); b1, b2, b3 = lamp("LGT_faro_L", 1.0), lamp("LGT_faro_R", 1.0), lamp("LGT_luna", 1.0); own = lamp("LGT_solo_B", 1.0)
rt.objects = nodes if isinstance(nodes, list) else list(nodes.values())
ELEMENTS += [Element("LS_entorno", [own, b1]), Pass("VRayZDepth", "Z")]; ELEMENTS[0].enabled = False
W.QApplication.clipboard().setText(text)
p = window(); BOXES.clear(); assert "Light Selects ▾" in texts() and [(a.text(), a.isEnabled()) for a in p.selects_menu().actions()] == [("Copy Light Selects", True), ("Paste Light Selects  (3)", True)]
p.paste_selects()
assert listed() == {"LS_faros": ["LGT_faro_L", "LGT_faro_R"], "LS_entorno": ["LGT_luna", "LGT_solo_B"]}, (listed(), BOXES)
assert ELEMENTS[0].enabled is False and len(ELEMENTS) == 3
assert "LGT_solo_A" in BOXES[0] and "leave it: LGT_faro_L" in BOXES[0] and "LS_otra:  none of its lights" in BOXES[0], BOXES[0]
p.paste_selects(); assert len(ELEMENTS) == 3 and listed()["LS_faros"] == ["LGT_faro_L", "LGT_faro_R"]
print("PASS Light Selects pasted in another shot by the names of the lights: no light in two, local ones stay")

# ── a MultiMatte lists objects of its shot: it goes to the others without them ──
class Matte:
    """A MultiMatte, with the objects of its red channel."""
    kind = "MultiMatteElement"

    def __init__(self, name="MM", red=()):
        self.elementName, self.enabled, self.rbuf_id, self.red_includeList = name, True, 1, rt.Array(red)


def fresh(name):
    open_scene(name); ctx["shot"] = name
    rt.objects = nodes if isinstance(nodes, list) else list(nodes.values())


rt.MultiMatteElement = Matte
prev = L._prop_names
L._prop_names = lambda o: ["elementName", "enabled", "rbuf_id", "red_includeList"] if isinstance(o, Matte) else prev(o)
fresh("MM_A"); dust = lamp("FX_dust_A", 1.0); mm = Matte("MM_vdb", [dust]); mm.rbuf_id = 7; ELEMENTS.append(mm)
entry = next(p_ for p_ in L.read_render()["passes"] if p_["name"] == "MM_vdb")
assert entry["props"] == {"rbuf_id": 7}, entry
live = RP.capture(L); RP.publish(ctx, "MMP", "final", RP.quality_only(live), "", 0)
old = copy_ = json.loads(json.dumps(live))                  # as 4.26.0 and before published it
next(p_ for p_ in old["render"]["passes"] if p_["name"] == "MM_vdb")["props"]["red_includeList"] = {"light_ids": ["gone"], "names": ["FX_dust_A"]}
f_ = RP.publish(ctx, "MMP", "final", old, "", 1)
raw = json.loads((RP.folder(ctx, "MMP", "final") / "v002.json").read_text(encoding="utf8"))
assert "red_includeList" in json.dumps(raw), "the test needs a profile with the list"
for v_ in (1, 2):
    fresh(f"MM_B{v_}"); RP.sync(L, ctx, {"final": ["MMP", v_]})
    got = [e for e in ELEMENTS if L._element_name(e) == "MM_vdb"]
    assert len(got) == 1 and got[0].rbuf_id == 7 and not list(got[0].red_includeList), got
    own = lamp("FX_dust_B", 1.0); got[0].red_includeList = rt.Array([own]); got[0].rbuf_id = 1
    RP.sync(L, ctx, {"final": ["MMP", v_]})
    assert got[0].rbuf_id == 7 and [n.name for n in got[0].red_includeList] == ["FX_dust_B"], [n.name for n in got[0].red_includeList]
print("PASS a MultiMatte goes to another shot without its objects, old profiles too, and each shot keeps its own")
