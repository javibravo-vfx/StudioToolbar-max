"""Render Passes: engine and window on a fake scene (nodes with a real user property buffer, V-Ray style lights,
elements and outputs).
    QT_QPA_PLATFORM=offscreen python dev/test_renderpasses.py StudioToolbar-max.py [out prefix for PNGs]
Checks the logic, not how V-Ray renders."""
import sys, os, copy, json, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
PREFIX = sys.argv[2] if len(sys.argv) > 2 else ""
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))
    if not cond: fails.append(name)

# ── fake scene ───────────────────────────────────────────────────────────────
class Layer:
    all = {}
    def __init__(self, name, parent=None): self.name, self.parent, self.on = name, parent, True; Layer.all[name] = self
    def getParent(self): return self.parent
    def addNode(self, n): n.layer = self
class Base:                                # what instances share
    def __init__(self, **p): self.p = p
class Node:
    count = 0
    def __init__(self, name, layer, cls="Editable_Poly", sup="GeometryClass", base=None, **p):
        Node.count += 1
        self.name, self.layer, self.cls, self.sup, self.handle = name, layer, cls, sup, Node.count
        self.baseObject = base or Base(**p); self._hid = False; self.buf = ""; self.animated = set()
        SCENE.append(self)
    # as seen in Max with the 497 MorpherTargets: hiding an object of a layer that is off doesn't take
    isNodeHidden = property(lambda n: n._hid, lambda n, v: setattr(n, "_hid", v) if n._shows() else None)
    def _shows(self):
        l = self.layer
        while l is not None:
            if not l.on: return False
            l = l.parent
        return True
class El:
    def __init__(self, n, on=True): self.elementName, self.enabled = n, on
class Mgr:
    def __init__(self, els): self.els = els; self.files = [""] * len(els)
    def NumRenderElements(self): return len(self.els)
    def GetRenderElement(self, i): return self.els[i]
    def GetRenderElementFilename(self, i): return self.files[i]
    def SetRenderElementFilename(self, i, f): self.files[i] = f
class FileProps:
    def __init__(self): self.d = {}
    def findProperty(self, c, k): return list(self.d).index(k) + 1 if k in self.d else 0
    def getPropertyValue(self, c, i): return list(self.d.values())[i - 1]
    def addProperty(self, c, k, v): self.d[k] = v
class Ctl:
    def __init__(self, a): self.isAnimated = a
SCENE, RENDERS = [], []
FAIL_ON = [None]
def set_prop(o, k, v):
    if FAIL_ON[0] == o.name: raise RuntimeError("setProperty failed")
    assert k in o.baseObject.p; o.baseObject.p[k] = v
def execute(s):
    if "currentTime" in s: return 1019
    if "render camera" in s:
        RENDERS.append(dict(cmd=s, state=snapshot(), w=rt.renderWidth, active=P.active()))
        return CANCEL[0] == len(RENDERS)
CANCEL = [0]
rt.execute = execute
rt.objects = SCENE
rt.classOf = lambda o: getattr(o, "cls", "V_Ray_7")
rt.superClassOf = lambda o: getattr(o, "sup", "Value")
rt.getUserPropBuffer = lambda n: n.buf
rt.setUserPropBuffer = lambda n, b: setattr(n, "buf", b)
rt.getPropNames = lambda n: ["#" + k for k in n.baseObject.p]
rt.getProperty = lambda n, k: n.baseObject.p[k]
rt.setProperty = set_prop
rt.getHandleByAnim = lambda b: id(b)
rt.getPropertyController = lambda n, k: Ctl(k in n.animated)
rt.fileProperties = FileProps()
rt.LayerManager = types.SimpleNamespace(getLayerFromName=lambda n: Layer.all.get(n), newLayerFromName=lambda n: Layer(n))
OUTDIR = os.path.join(tempfile.mkdtemp(), "ERSO_5027_3100_WAN_lighting_v012"); os.makedirs(OUTDIR)
BASE_OUT = os.path.join(OUTDIR, "ERSO_5027_3100_WAN_lighting_v012_.exr")
rt.rendOutputFilename, rt.rendSaveFile = BASE_OUT, True
REN = types.SimpleNamespace(cls="V_Ray_7", output_saveRawFile=True, output_rawFileName=BASE_OUT,
                            output_splitgbuffer=False, output_splitfilename="")
rt.renderers = types.SimpleNamespace(current=REN)
MGR = Mgr([El("VRayDiffuseFilter"), El("LS_farol"), El("VRayCryptomatte"), El("VRayZDepth", False)])
rt.maxOps = types.SimpleNamespace(GetCurRenderElementMgr=lambda: MGR)
rt.renderSceneDialog = types.SimpleNamespace(isOpen=lambda: False)
rt.rendTimeType, rt.rendNThFrame, rt.rendStart, rt.rendEnd, rt.rendPickupFrames = 3, 1, 1001, 1040, "1001,1005-1010"
rt.xrefs = types.SimpleNamespace(getXRefFileCount=lambda: 0)

fx = Layer("FX")
names = {n: Layer(n, fx if n.startswith("FX_") else None) for n in
         ("AMB_v011", "FX_ESCOMBROS", "FX_PASTO", "FX_PLANTAS_SIM", "FX_PASTO_ATRAS", "FX_VUELO", "FX_PISO", "FX_POLVO", "FX_BRUMA",
          "LGT_ERSO", "CAM", "props_extra")}
amb = Node("ambulancia_body", names["AMB_v011"]); wheel = Node("ambulancia_rueda", names["AMB_v011"])
for l in ("FX_ESCOMBROS", "FX_PASTO", "FX_PLANTAS_SIM", "FX_PASTO_ATRAS", "FX_VUELO", "FX_PISO", "props_extra"):
    Node(l + "_mesh", names[l])
veg = next(n for n in SCENE if n.name == "FX_PASTO_mesh"); piso = next(n for n in SCENE if n.name == "FX_PISO_mesh")
extra = next(n for n in SCENE if n.name == "props_extra_mesh")
polvo = Node("VDB_polvo", names["FX_POLVO"], "VRayVolumeGrid"); bruma = Node("VDB_bruma", names["FX_BRUMA"], "VRayVolumeGrid")
wheel.buf = "mi_prop = 3\r\nVRay_GI_Generate = True\r\nVRay_Matte_Enable = False\r\nVRay_Matte_Alpha = 1.000000"
key = Node("KEY_luna", names["LGT_ERSO"], "VRayLight", "light", on=True, multiplier=30.0)
farol = Base(on=True, multiplier=100.0)
fl = Node("farol_L", names["LGT_ERSO"], "VRayLight", "light", farol); fr = Node("farol_R", names["LGT_ERSO"], "VRayLight", "light", farol)
off = Node("fill_apagada", names["LGT_ERSO"], "VRayLight", "light", on=False, multiplier=5.0)
flick = Node("baliza", names["LGT_ERSO"], "VRayLight", "light", on=True, multiplier=8.0); flick.animated.add("multiplier")
park = Node("otra_setup", names["LGT_ERSO"], "VRayLight", "light", on=False, multiplier=1.0); park.buf = "lightrig_parked_v1 = 9/x"
cam = Node("ERSO_5027_3100_camera_v002", names["CAM"], "VRayPhysicalCamera", "camera")
rt.getActiveCamera = lambda: cam

def snapshot():
    return dict(layers={n: l.on for n, l in Layer.all.items()}, nodes={n.name: (n.isNodeHidden, n.buf) for n in SCENE}, lights={n.name: dict(n.baseObject.p) for n in SCENE if n.sup == "light"},
                els=[e.enabled for e in MGR.els], files=list(MGR.files), out=rt.rendOutputFilename, raw=REN.output_rawFileName)
sys.path.insert(0, stm.PATH_PASSES)
P = stm._passes_module()
mode = lambda n: ("off" if n.isNodeHidden else "matte" if "VRay_Matte_Enable = True" in n.buf else "visible")

# ── engine ───────────────────────────────────────────────────────────────────
base = snapshot()
P.switch("", lambda st: st.update(passes=P.starter(P.scan()[2])))
check("starter: three passes, Base untouched", [p["name"] for p in P.load()["passes"]] == ["AMB", "VEG", "FX"] and snapshot() == base)
check("starter: only the unknown layer has no rule", P.unset_layers(P.load()["passes"][0], P.scan()[2]) == ["props_extra"], str(P.unset_layers(P.load()["passes"][0], P.scan()[2])))
notes = P.switch("AMB")
check("AMB: ambulance visible, vegetation matte, volumes off", (mode(amb), mode(veg), mode(polvo)) == ("visible", "matte", "off"))
check("AMB: the ground catches shadows", "VRay_Matte_Shadows = True" in piso.buf and "VRay_Matte_Shadows = False" in veg.buf)
check("a layer without rule is reported and stays visible", mode(extra) == "visible" and any("props_extra" in n and n.startswith("!") for n in notes), str(notes))
want = os.path.join(OUTDIR, "AMB", "ERSO_5027_3100_WAN_lighting_AMB_v012_.exr")
check("output: folder per pass, version last", rt.rendOutputFilename == want == REN.output_rawFileName, rt.rendOutputFilename)
check("elements: the ones that are on follow, the others don't", MGR.files[1].endswith("lighting_AMB_v012_LS_farol_.exr") and MGR.files[3] == "", str(MGR.files))
P.switch("VEG")
check("AMB → VEG straight: nothing piles up", (mode(amb), mode(wheel), mode(veg), mode(piso)) == ("matte", "matte", "visible", "matte") and "Shadows = True" not in piso.buf)
check("other user properties and their order stay", wheel.buf.startswith("mi_prop = 3\r\nVRay_GI_Generate = True\r\nVRay_Matte_Enable = True\r\nVRay_Matte_Alpha = -1.0"), repr(wheel.buf))
P.switch("")
check("back to Base: identical to the start", snapshot() == base, str(next((k for k in base if snapshot()[k] != base[k]), "")))

def rule(**kw):
    def fn(st):
        for k, v in kw.items(): P.find(st, "VEG")[k] = v
    return fn
P.edit(rule(lights={"*": {"mult": 1.5}, "KEY_luna": {"mult": 2.0}, "fill_apagada": {"on": True}, "farol_L": {"on": False}, "farol_R": {"on": False}}, elements={"VRayCryptomatte": False}))
check("editing rules in Base changes nothing in the scene", snapshot() == base)
notes = P.switch("VEG")
check("lights: All × own", key.baseObject.p["multiplier"] == 90.0)
check("lights: off in Base, on in the pass", off.baseObject.p["on"] is True and off.baseObject.p["multiplier"] == 7.5)
check("lights: instances multiplied once", farol.p == {"on": False, "multiplier": 150.0}, str(farol.p))
check("lights: animated intensity left alone, with a note", flick.baseObject.p["multiplier"] == 8.0 and any("baliza" in n for n in notes))
check("lights: the ones Light Rig parked aren't touched", park.buf == "lightrig_parked_v1 = 9/x")
check("elements: off in this pass", MGR.els[2].enabled is False)
check("nothing pending right after switching", P.pending() == 0, str(P.pending()))
key.baseObject.p["multiplier"] = 120.0                # by hand, in VEG
amb.isNodeHidden = True                               # by hand: common to all
P.switch("AMB")
check("a light adjusted in VEG becomes VEG's own", abs(P.find(P.load(), "VEG")["lights"]["KEY_luna"]["mult"] - 2.6667) < 1e-3 and key.baseObject.p["multiplier"] == 30.0)
check("an object hidden by hand stays hidden in every pass", amb.isNodeHidden)
amb.isNodeHidden = False
P.switch("VEG"); check("…and VEG brings it back", abs(key.baseObject.p["multiplier"] - 120) < .01)
P.switch("VEG"); P.switch("VEG")
check("reapplying doesn't drift", abs(P.find(P.load(), "VEG")["lights"]["KEY_luna"]["mult"] - 2.6667) < 1e-3)
P.switch("")
key.baseObject.p["multiplier"] = 60.0
P.switch("VEG"); check("Base light up → the pass follows", abs(key.baseObject.p["multiplier"] - 240) < .01)
P.switch(""); key.baseObject.p["multiplier"] = 30.0
check("Base again identical", snapshot() == base)

P.switch("VEG")
late = Node("ambulancia_puerta", names["AMB_v011"])
check("imported while a pass is on: pending", P.pending() == 1, str(P.pending()))
P.switch("VEG"); check("reapply gives it the rule", mode(late) == "matte" and P.pending() == 0)
P.switch(""); SCENE.remove(late)

P.switch("AMB")
new = BASE_OUT.replace("v012", "v013"); os.makedirs(os.path.dirname(new)); rt.rendOutputFilename = REN.output_rawFileName = new
P.retarget()
check("Set Render with a pass on: its folder in the new version", rt.rendOutputFilename.endswith(os.path.join("v013", "AMB", "ERSO_5027_3100_WAN_lighting_AMB_v013_.exr")), rt.rendOutputFilename)
P.switch(""); check("…and the new version is the Base output", rt.rendOutputFilename == new == REN.output_rawFileName)
rt.rendOutputFilename = REN.output_rawFileName = BASE_OUT

FAIL_ON[0] = "KEY_luna"
try: P.switch("VEG"); ok = False
except RuntimeError: ok = True
FAIL_ON[0] = None
if P.active(): P.switch("")
check("an error half way: back in Base, rules intact", ok and snapshot() == base and abs(P.find(P.load(), "VEG")["lights"]["KEY_luna"]["mult"] - 2.6667) < 1e-3, P.active())

rt.rendTimeType = 4
check("frames: Render Setup's list", P.frames() == ([(1001, 1001), (1005, 1010)], 1)); rt.rendTimeType = 3
res = P.render_passes(["AMB", "VEG", "FX"], cam)
check("render: three passes, in order, each in its state", [r["active"] for r in RENDERS] == ["AMB", "VEG", "FX"] and len(res["done"]) == 3)
check("render: range, camera and its own file", "fromframe:1001 toframe:1040 nthframe:1" in RENDERS[0]["cmd"] and f"getNodeByHandle {cam.handle}" in RENDERS[0]["cmd"] and "lighting_VEG_v012_.exr" in RENDERS[1]["cmd"])
check("render: Base at the end", snapshot() == base and P.active() == "")
RENDERS.clear(); P.render_passes(["AMB"], cam, still=True, scale=50)
check("preview: one frame, half size, apart from the finals", "frame:1019" in RENDERS[0]["cmd"] and os.path.join("_preview", "AMB") in RENDERS[0]["cmd"] and RENDERS[0]["w"] == 960 and rt.renderWidth == 1920, RENDERS[0]["cmd"])
RENDERS.clear(); CANCEL[0] = 2; res = P.render_passes(["AMB", "VEG", "FX"], cam); CANCEL[0] = 0
check("cancel: stops the queue and goes back to Base", res["cancelled"] and len(RENDERS) == 2 and len(res["done"]) == 1 and snapshot() == base)
check("no renders yet: nothing to overwrite (folders alone don't count)", P.existing(["AMB"]) == [])
open(os.path.join(OUTDIR, "AMB", "x.exr"), "w").close(); check("renders there: asks", P.existing(["AMB", "VEG"]) == ["AMB"])

pre = os.path.join(tempfile.mkdtemp(), "sub", "ambulancia.json"); P.write_preset(pre, P.load())
check("preset: round trip", P.read_preset(pre) == P.load()["passes"])
for bad in ("Base", "amb", "a/b", ""):
    try: P.check_name(P.load(), bad); check(f"name refused: {bad!r}", False)
    except ValueError: check(f"name refused: {bad!r}", True)
names["FX_NEW"] = Layer("FX_NEW", fx); kid = Node("nuevo", names["FX_NEW"])
P.edit(lambda st: P.find(st, "VEG")["layers"].update(FX="off"))
P.switch("VEG"); check("a layer without rule follows its parent layer", mode(kid) == "off"); P.switch(""); SCENE.remove(kid)
P.edit(lambda st: P.find(st, "VEG")["layers"].pop("FX"))

# ── layers off in Base ──
names["FX_PASTO"].on = False; names["props_extra"].on = False
b0 = snapshot(); shows = lambda n: not n.isNodeHidden and all(Layer.all[x].on for x in P._chain(n.layer.name))
check("off in Base: known, and not reported as missing a rule", P.scan()[2]["FX_PASTO"]["off"] and "props_extra" not in P.unset_layers(P.load()["passes"][0], P.scan()[2]))
P.switch("VEG"); check("off in Base: Visible switches it on", shows(veg) and P.pending() == 0, str(P.pending()))
check("off in Base: without a rule it stays off, untouched", not shows(extra) and extra.buf == "")
P.switch("AMB"); check("off in Base: Matte switches it on too", shows(veg) and mode(veg) == "matte" and P.pending() == 0)
P.edit(lambda st: P.find(st, "FX")["layers"].update(FX_PASTO="off"))
P.switch("FX"); check("off in Base: Off leaves it off", not shows(veg) and P.scan()[2]["FX_PASTO"]["off"])
P.switch(""); check("off in Base: off again in Base", snapshot() == b0)
fx.on = False; names["FX_PASTO"].on = True; names["FX_NUEVO"] = Layer("FX_NUEVO", fx); kid = Node("nuevo", names["FX_NUEVO"]); b0 = snapshot()
P.switch("VEG"); check("parent layer off: opened for the layers with a rule, not for the others", shows(veg) and not shows(kid) and P.pending() == 0, str(P.pending()))
P.switch("AMB"); P.switch(""); check("parent layer off: Base identical", snapshot() == b0)
fx.on = True; SCENE.remove(kid); names["props_extra"].on = True
veg2 = Node("pasto_oculto", names["FX_PASTO"]); veg2.isNodeHidden = True
P.switch("VEG"); check("one object hidden in a layer that shows: stays hidden", not shows(veg2) and shows(veg)); P.switch("")
veg.isNodeHidden = True; b0 = snapshot()
P.switch("VEG"); check("every object hidden one by one: the pass shows them", shows(veg) and shows(veg2) and P.pending() == 0)
P.switch(""); check("…and Base hides them again", snapshot() == b0)
veg.isNodeHidden = False; SCENE.remove(veg2); names["FX_PASTO"].on = False
FAIL_ON[0] = "farol_L"; P.edit(lambda st: P.find(st, "VEG")["lights"].update({"farol_L": {"on": False}}))
b0 = snapshot()
try: P.switch("VEG")
except RuntimeError: pass
FAIL_ON[0] = None; check("an error half way: the layer goes off again", snapshot() == b0 and P.active() == "")
names["FX_PASTO"].on = True

# ── window ───────────────────────────────────────────────────────────────────
mgr = stm.StudioToolbar(parent=MAIN)
QM = stm.QtWidgets.QMessageBox
QM.question = staticmethod(lambda *a, **k: QM.Yes); boxes = []
QM.critical = staticmethod(lambda *a, **k: boxes.append(a[-1])); QM.information = staticmethod(lambda *a, **k: boxes.append(a[-1]))
P.switch("", lambda st: P.find(st, "VEG").update(lights={"*": {"mult": 1.5}, "fill_apagada": {"on": True}, "baliza": {"on": False}}))
QS = stm.QtCore.QSettings
for f in (QS.NativeFormat, QS.IniFormat): QS.setPath(f, QS.UserScope, tempfile.mkdtemp())
w = mgr._open_render_passes(); P = w.P
check("window opens", w is not None and w.pass_cb.count() == 4 and not boxes, str(boxes))
def shot(n):
    for _ in range(5): app.processEvents()
    if PREFIX: w.grab().save(PREFIX + n + ".png")
names["FX_PASTO"].on = False; w.refresh(); shot("off_in_base"); names["FX_PASTO"].on = True
w.go("VEG"); check("dropdown switches the scene", mode(amb) == "matte" and w.pass_cb.currentData() == "VEG")
shot("objects")
row = w._layer_rows().index("props_extra"); w.t_layers.clearSelection()
for c in range(3): w.t_layers.item(row, c).setSelected(True)
w._set_layers("off"); check("grid: rule for a whole row, applied right away", mode(extra) == "off" and all(p["layers"]["props_extra"] == "off" for p in P.load()["passes"]))
check("grid: the selection stays", len(w.t_layers.selectedIndexes()) == 3)
w.tabs.setCurrentIndex(1); r = w._light_rows().index("KEY_luna"); w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True)
w.mult.setValue(2); w._set_lights({"mult": 2.0}); check("grid: light multiplier live", key.baseObject.p["multiplier"] == 90.0)
shot("lights")
w._set_lights(None); check("grid: As Base", key.baseObject.p["multiplier"] == 45.0)
# right click
menus = []
def fake_exec(menu, where):
    menus.append([x.text() for x in menu.actions() if x.text()])
    if PICK[0]: next(x for x in menu.actions() if x.text() == PICK[0]).trigger()
PICK = [None]; w._popup = fake_exec
def rclick(t, r, c): t.customContextMenuRequested.emit(t.visualItemRect(t.item(r, c)).center()); app.processEvents()
w.tabs.setCurrentIndex(0); app.processEvents(); rows = w._layer_rows(); w.t_layers.clearSelection()
PICK[0] = "Matte"; rclick(w.t_layers, rows.index("props_extra"), 1)
L = lambda n, p: P.find(P.load(), p)["layers"].get(n)
check("right click: only that cell", (L("props_extra", "AMB"), L("props_extra", "VEG"), L("props_extra", "FX")) == ("off", "matte", "off") and mode(extra) == "matte", str(menus))
check("right click: the same choices as the buttons", all(x in menus[-1] for x in ("Visible", "Matte", "Shadow", "Off", "Clear")))
w.t_layers.clearSelection()
for c in (0, 2): w.t_layers.item(rows.index("props_extra"), c).setSelected(True)
PICK[0] = "Shadow"; rclick(w.t_layers, rows.index("props_extra"), 2)
check("right click on the selection: all of it", (L("props_extra", "AMB"), L("props_extra", "VEG"), L("props_extra", "FX")) == ("shadow", "matte", "shadow"))
h = w.t_layers.verticalHeader(); PICK[0] = "Off"
h.customContextMenuRequested.emit(stm.QtCore.QPoint(10, h.sectionViewportPosition(rows.index("props_extra")) + 5))
check("right click on a title: the whole row", all(L("props_extra", p) == "off" for p in ("AMB", "VEG", "FX")))
w.tabs.setCurrentIndex(1); app.processEvents(); PICK[0] = "× 2"; rclick(w.t_lights, w._light_rows().index("KEY_luna"), 1)
check("right click on a light", key.baseObject.p["multiplier"] == 90.0); PICK[0] = "As Base"; rclick(w.t_lights, w._light_rows().index("KEY_luna"), 1)
w.tabs.setCurrentIndex(2); app.processEvents(); PICK[0] = "Off"; rclick(w.t_elements, 0, 1)
check("right click on an element", MGR.els[0].enabled is False); PICK[0] = "As Base"; rclick(w.t_elements, 0, 1)
w.tabs.setCurrentIndex(0); app.processEvents()
if PREFIX:
    w.t_layers.clearSelection(); w.t_layers.item(3, 0).setSelected(True); w.t_layers.item(4, 0).setSelected(True)
    m = w._menu_for(w.t_layers); m.popup(stm.QtCore.QPoint(0, 0)); app.processEvents()
    pix = w.grab(); pt = stm.QtGui.QPainter(pix); pos = w.t_layers.viewport().mapTo(w, w.t_layers.visualItemRect(w.t_layers.item(4, 0)).center())
    pt.drawPixmap(pos, m.grab()); pt.end(); pix.save(PREFIX + "menu.png"); m.close()
w._ask = lambda *a, **k: "SOMBRAS"; w._add_pass()
check("+ Pass: copy of the active one, on", P.active() == "SOMBRAS" and P.find(P.load(), "SOMBRAS")["layers"] == P.find(P.load(), "VEG")["layers"])
w.tick["SOMBRAS"].setChecked(False); check("tick is remembered", P.find(P.load(), "SOMBRAS")["render"] is False)
RENDERS.clear(); w._render()
check("Render passes: only the ticked ones", [x["active"] for x in RENDERS] == ["AMB", "VEG", "FX"] and P.active() == "" and not boxes, str(boxes))
P.switch("VEG"); stm.retarget_render_passes(); P.switch("")
check("scene as at the start", {k: v for k, v in snapshot().items() if k != "layers"} == {k: v for k, v in base.items() if k != "layers"} and all(l.on for l in Layer.all.values()))

# Light Rig sees Base while a pass is on
sc = open(os.path.join(HERE, "..", "tools", "lightrig", "studio_lightrig_max", "scene.py"), encoding="utf-8").read()
ns = {"json": json, "rt": rt, "_undef": P._undef, "_file_prop": P._file_prop}
a = sc.index("def get_tag("); b = sc.index("def set_tag("); c = sc.index("def active_pass("); d = sc.index("def read_light(")
rt.getUserPropVal = lambda n, k, asString=True: P._props(n.buf).get(k)
exec(sc[a:b] + sc[c:d], ns)
P.switch("VEG")
check("Light Rig: reads the Base intensity while a pass is on", ns["_pass_base"](key) == {"on": True, "multiplier": 30.0} and key.baseObject.p["multiplier"] == 45.0)
check("Light Rig: knows a pass is on", ns["active_pass"]()[0] == "VEG" and ns["active_pass"]()[1]["VRayCryptomatte"] is True)
P.switch(""); check("Light Rig: nothing to correct in Base", ns["active_pass"]() == ("", {}) and ns["_pass_base"](key) == {})
size = (w.width() - 60, w.height() - 40)
w.resize(*size); w.tabs.setCurrentIndex(1); w.close(); app.processEvents()
w2 = stm.RenderPassesDialog(mgr); w2.show(); app.processEvents()
check("window: opens with the size and tab it was left with", (w2.width(), w2.height()) == size and w2.tabs.currentIndex() == 1, f"{w2.size()} {size}")
w2.close()
# sublayers, as in the 3100: Personas holds no objects, only the layer geo
pers = Layer("Personas"); geo = Layer("geo", pers); hans = Node("Hans", geo)
w3 = stm.RenderPassesDialog(mgr); w3.show(); app.processEvents(); rows = w3._layer_rows()
check("sublayers: under their parent, which is listed too", rows.index("geo") == rows.index("Personas") + 1 and ("geo", 1) in w3.tree, str(w3.tree))
check("layers with only lights or cameras: named under the grid", "LGT_ERSO" in w3.others_lbl.text() and "CAM" in w3.others_lbl.text(), w3.others_lbl.text())
w3.tabs.setCurrentIndex(0); w3.t_layers.clearSelection(); w3.t_layers.item(rows.index("Personas"), 0).setSelected(True); w3._set_layers("matte")
P.switch("AMB"); check("a rule on the parent reaches the sublayer", mode(hans) == "matte"); P.switch("")
check("start preset: knows Personas", P.starter(P.scan()[2])[0]["layers"].get("Personas") == "visible")
w3.refresh(); app.processEvents()
hd = w3.t_layers.head; rows = w3._layer_rows(); i = rows.index("Personas")
def hclick(what, row):
    a, e, g, n = hd._parts(row); x = {"arrow": a, "eye": e, "name": n}[what] + 8
    pos = stm.QtCore.QPointF(x, hd.sectionViewportPosition(row) + 12)
    hd.mousePressEvent(stm.QtGui.QMouseEvent(stm.QtCore.QEvent.MouseButtonPress, pos, pos, stm.QtCore.Qt.LeftButton, stm.QtCore.Qt.LeftButton, stm.QtCore.Qt.NoModifier)); app.processEvents()
w3.t_layers.scrollToBottom(); app.processEvents()
hclick("arrow", i); check("arrow: folds the sublayers", w3.t_layers.isRowHidden(rows.index("geo")))
hclick("arrow", i); check("arrow: opens them again", not w3.t_layers.isRowHidden(rows.index("geo")))
hclick("eye", rows.index("props_extra")); check("eye: switches the layer off in Base", not names["props_extra"].on and hd.rows[rows.index("props_extra")]["dim"])
hclick("eye", rows.index("props_extra")); check("eye: and on", names["props_extra"].on)
w3.go("AMB"); hclick("eye", rows.index("props_extra")); check("eye: in a pass it only explains", names["props_extra"].on and "AMB is on" in w3.note_lbl.text()); w3.go("")
if PREFIX:
    for n in ("FX_PASTO", "FX_PLANTAS_SIM", "FX_VUELO"): names[n].on = False
    w3.setFixedSize(960, 900); w3.t_layers.clearSelection(); w3.refresh(); w3.t_layers.item(5, 1).setSelected(True); w3.t_layers.scrollToTop(); app.processEvents(); w3.grab().save(PREFIX + "tree.png")
    w3.tabs.setCurrentIndex(1); app.processEvents(); w3.grab().save(PREFIX + "tree_lights.png")
    for n in ("FX_PASTO", "FX_PLANTAS_SIM", "FX_VUELO"): names[n].on = True
w3.close()
print(f"\n{len(fails)} failures", fails)
