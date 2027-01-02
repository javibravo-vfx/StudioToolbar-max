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
    primaryVisibility = secondaryVisibility = castShadows = receiveShadows = renderable = True
    def addNode(self, n): n.layer = self
class Base:                                # what instances share
    def __init__(self, **p): self.p = p
class Node:
    count = 0
    def __init__(self, name, layer, cls="Editable_Poly", sup="GeometryClass", base=None, **p):
        Node.count += 1
        self.name, self.layer, self.cls, self.sup, self.handle = name, layer, cls, sup, Node.count
        self.baseObject = base or Base(**p); self._hid = False; self.buf = ""; self.animated = set(); self.parent = None; self._mtl = None
        self.renderByLayer = True           # as Max makes them; the rest are the node's own values
        self.primaryVisibility = self.secondaryVisibility = self.castShadows = self.receiveShadows = self.renderable = True
        SCENE.append(self)
    # as seen in Max with the 497 MorpherTargets: hiding an object of a layer that is off doesn't take
    isNodeHidden = property(lambda n: n._hid, lambda n, v: setattr(n, "_hid", v) if n._shows() else None)
    material = property(lambda n: n._mtl, lambda n, v: setattr(n, "_mtl", None if v is UNDEF else v))
    def rend(self):
        """What the renderer uses: the layer's values or the node's."""
        o = self.layer if self.renderByLayer else self
        return {k: getattr(o, k) for k in ("primaryVisibility", "secondaryVisibility", "castShadows", "receiveShadows", "renderable")}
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
class Mtl:
    """Materials, with the functions of the store (in Max they are MAXScript, on the scene's root)."""
    made = 0
    def __init__(self, name="Material", cls="VRayMtl", **p):
        Mtl.made += 1; self.h = 9000 + Mtl.made; self.name, self.cls, self.sup = name, cls, "material"; self.__dict__.update(p)
UNDEF = type("U", (), {"__str__": lambda s: "undefined"})()
STORE = dict(base=[], had=[], applied=[], rules=[]); MEDIT = []
def put(b, a): STORE["had"].append(b is not None); STORE["base"].append(a if b is None else b); STORE["applied"].append(a); return len(STORE["had"])
def keep_mtl(m):
    if m not in STORE["rules"]: STORE["rules"].append(m)
    return STORE["rules"].index(m) + 1
at = lambda k, i: STORE[k][i - 1] if i <= len(STORE[k]) else UNDEF
SCENE, RENDERS, PICKED = [], [], []
FAIL_ON = [None]
def set_prop(o, k, v):
    if FAIL_ON[0] == o.name: raise RuntimeError("setProperty failed")
    assert k in o.baseObject.p; o.baseObject.p[k] = v
def execute(s):
    if "currentTime" in s: return 1019
    if "for o in selection" in s: return [n.name for n in PICKED if n.sup == "light"]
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
rt.getHandleByAnim = lambda b: getattr(b, "h", None) or id(b)
rt.undefined = UNDEF
rt.stmPM_put, rt.stmPM_keep = put, keep_mtl
rt.stmPM_base = lambda i: at("base", i) if i <= len(STORE["had"]) and STORE["had"][i - 1] else UNDEF
rt.stmPM_applied, rt.stmPM_rule = (lambda i: at("applied", i)), (lambda i: at("rules", i))
def clear_store(): STORE.update(base=[], had=[], applied=[])
rt.stmPM_clear = clear_store
rt.meditMaterials = MEDIT
rt.VRayMtl = Mtl; rt.Color = lambda *a: a
rt.Multimaterial = lambda numsubs=0: Mtl("Multi", "Multimaterial", materialList=[None] * numsubs, materialIDList=None)
rt.getPropertyController = lambda n, k: Ctl(k in n.animated)
rt.fileProperties = FileProps()
rt.LayerManager = types.SimpleNamespace(getLayerFromName=lambda n: Layer.all.get(n), newLayerFromName=lambda n: Layer(n))
OUTDIR = os.path.join(tempfile.mkdtemp(), "ERSO_5027_3100_WAN_lighting_v012"); os.makedirs(OUTDIR)
BASE_OUT = os.path.join(OUTDIR, "ERSO_5027_3100_WAN_lighting_v012_.exr")
rt.rendOutputFilename, rt.rendSaveFile = BASE_OUT, True
REN = types.SimpleNamespace(cls="V_Ray_7", output_on=False, output_saveRawFile=True, output_rawFileName=BASE_OUT,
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
    return dict(layers={n: l.on for n, l in Layer.all.items()}, nodes={n.name: (n.isNodeHidden, n.buf, n.renderByLayer, n.primaryVisibility, n.castShadows, n.material) for n in SCENE}, lights={n.name: dict(n.baseObject.p) for n in SCENE if n.sup == "light"},
                els=[e.enabled for e in MGR.els], files=list(MGR.files), out=rt.rendOutputFilename, raw=REN.output_rawFileName)
type(rt).sceneMaterials = property(lambda s: list({id(n.material): n.material for n in SCENE if n.material}.values())) if not isinstance(rt, types.SimpleNamespace) else None
sys.path.insert(0, stm.PATH_PASSES)
P = stm._passes_module()
mode = lambda n: ("off" if n.isNodeHidden else "matte" if "VRay_Matte_Enable = True" in n.buf else "visible")

# ── engine ───────────────────────────────────────────────────────────────────
base = snapshot()
P.switch("", lambda st: st.update(passes=P.starter(P.scan()[2])))
check("starter: three passes, Base untouched", [p["name"] for p in P.load()["passes"]] == ["HERO", "ENV", "FX"] and snapshot() == base)
P.edit(lambda st: [p.update(name={"HERO": "AMB", "ENV": "VEG"}.get(p["name"], p["name"])) for p in st["passes"]])      # as in the scenes made before 4.21
check("starter: only the unknown layer has no rule", P.unset_layers(P.load()["passes"][0], P.scan()[2]) == ["props_extra"], str(P.unset_layers(P.load()["passes"][0], P.scan()[2])))
notes = P.switch("AMB")
check("AMB: ambulance visible, vegetation matte, volumes off", (mode(amb), mode(veg), mode(polvo)) == ("visible", "matte", "off"))
check("AMB: the ground cuts out, without catching shadows", mode(piso) == "matte" and "VRay_Matte_Shadows = True" not in piso.buf)
check("a layer without rule is reported and stays visible", mode(extra) == "visible" and any("props_extra" in n and n.startswith("!") for n in notes), str(notes))
want = os.path.join(OUTDIR, "AMB", "ERSO_5027_3100_WAN_lighting_AMB_v012_.exr")
check("output: folder per pass, version last", rt.rendOutputFilename == want == REN.output_rawFileName, rt.rendOutputFilename)
check("elements: the ones that are on follow, the others don't", MGR.files[1].endswith("lighting_AMB_v012_LS_farol_.exr") and MGR.files[3] == "", str(MGR.files))
P.switch("VEG")
check("AMB → VEG straight: nothing piles up", (mode(amb), mode(wheel), mode(veg), mode(piso)) == ("matte", "matte", "visible", "visible") and "Shadows = True" not in piso.buf)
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
RENDERS.clear(); REN.output_on = True; RAWS = []; was_exec = rt.execute
rt.execute = lambda s: (RAWS.append(REN.output_rawFileName) if "render camera" in s else None, was_exec(s))[1]
P.render_passes(["AMB", "VEG"], cam); rt.execute = was_exec
check("render: with the V-Ray Frame Buffer saving, Max doesn't save too, even with Save File on", rt.rendSaveFile and all("outputfile" not in x["cmd"] for x in RENDERS) and RAWS[1].endswith(os.path.join("VEG", "ERSO_5027_3100_WAN_lighting_VEG_v012_.exr")), str(RAWS))
REN.output_on = False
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

# ── invisible ──
P.edit(lambda st: P.find(st, "VEG")["lights"].clear())
wheel.renderByLayer = False; wheel.secondaryVisibility = False; names["AMB_v011"].receiveShadows = False
solo = Node("ambulancia_vidrio", names["AMB_v011"]); solo.renderByLayer = False; solo.primaryVisibility = False
b0 = snapshot()
P.edit(lambda st: P.find(st, "VEG")["layers"].update(AMB_v011="invisible", FX_POLVO="invisible"))
notes = P.switch("VEG")
check("invisible: the camera doesn't see it, it still casts shadows, and it is no matte", all(n.rend()["primaryVisibility"] is False and n.rend()["castShadows"] and not n.isNodeHidden and mode(n) == "visible" for n in (amb, wheel)))
check("invisible: By Layer keeps what the layer was giving", amb.rend()["receiveShadows"] is False and amb.rend()["secondaryVisibility"] is True, str(amb.rend()))
check("invisible: By Object keeps its own", wheel.rend()["secondaryVisibility"] is False and wheel.rend()["receiveShadows"] is True)
check("invisible: nothing pending", P.pending() == 0, str(P.pending()))
check("invisible: volumes are switched off", mode(polvo) == "off" and any("Volumes" in n for n in notes), str(notes))
P.switch("VEG"); P.switch("AMB")
check("invisible → visible straight", amb.rend()["primaryVisibility"] and amb.renderByLayer and mode(amb) == "visible" and solo.primaryVisibility is False)
P.switch("VEG"); P.switch(""); check("invisible: Base identical", snapshot() == b0, str([(k, v, snapshot()["nodes"][k]) for k, v in b0["nodes"].items() if v != snapshot()["nodes"][k]]))
P.switch("VEG"); P.switch("VEG", lambda st: P.find(st, "VEG")["layers"].update(AMB_v011="matte"))
check("invisible → matte", mode(amb) == "matte" and amb.rend()["primaryVisibility"]); P.switch("")
FAIL_ON[0] = "KEY_luna"; P.edit(lambda st: P.find(st, "VEG").update(layers={**P.find(st, "VEG")["layers"], "AMB_v011": "invisible"}, lights={"*": {"mult": 2.0}}))
try: P.switch("VEG")
except RuntimeError: pass
FAIL_ON[0] = None; check("invisible: an error half way leaves Base as it was", snapshot() == b0 and P.active() == "")
pre2 = os.path.join(tempfile.mkdtemp(), "x.json"); P.write_preset(pre2, P.load())
check("invisible: saved in presets", P.read_preset(pre2)[1]["layers"]["AMB_v011"] == "invisible")
P.edit(lambda st: P.find(st, "VEG")["layers"].update(AMB_v011="matte", FX_POLVO="off"))
SCENE.remove(solo); wheel.renderByLayer = True; wheel.secondaryVisibility = True; names["AMB_v011"].receiveShadows = True

# ── over a plate ──
keep = json.loads(json.dumps(P.load()["passes"]))
root = types.SimpleNamespace(name="AMB_ROOT", parent=None)
ies = Node("VRayIES001", names["LGT_ERSO"], "VRayIES", "light", on=True, power=1700.0); ies.parent = root
ps, notes, rows = P.plate_starter(P.scan()[2], P.scan()[1])
check("plate: four passes", [p["name"] for p in ps] == ["HERO", "SHADOW", "LIGHT", "FX"])
check("plate: without a copy of the ground it uses the ground, with a row ready in Materials", any("Materials" in n and n[0] == "!" for n in notes) and rows == ["layer:FX_PISO"] and ps[2]["layers"]["FX_PISO"] == "visible")
names["PISO_LUZ"] = Layer("PISO_LUZ"); copia = Node("Ruta_luz", names["PISO_LUZ"]); names["PISO_LUZ"].on = False; b0 = snapshot()
ps, notes, rows = P.plate_starter(P.scan()[2], P.scan()[1]); P.switch("", lambda st: st.update(passes=ps))
check("plate: lights of the vehicle, by name and by parent", {"farol_L", "farol_R", "VRayIES001", "baliza"} == set(P.lamps(P.scan()[1])), str(P.lamps(P.scan()[1])))
on = lambda n: n.baseObject.p["on"]
P.switch("HERO"); check("plate HERO: ambulance and plants, ground matte without shadows", (mode(amb), mode(veg), mode(piso)) == ("visible", "visible", "matte") and "Shadows = True" not in piso.buf and not shows(copia) and on(ies) and on(key))
P.switch("SHADOW"); check("plate SHADOW: ground catches, the rest invisible, vehicle lights off", "VRay_Matte_Shadows = True" in piso.buf and not amb.rend()["primaryVisibility"] and not veg.rend()["primaryVisibility"] and not on(ies) and not on(fl) and on(key) and not shows(copia))
P.switch("LIGHT"); check("plate LIGHT: only the copy, only the vehicle's lights", shows(copia) and mode(piso) == "off" and not amb.rend()["primaryVisibility"] and on(ies) and on(fl) and not on(key) and mode(polvo) == "off")
P.switch("FX"); check("plate FX: the dust, cut out by the rest", mode(polvo) == "visible" and mode(amb) == mode(piso) == "matte" and amb.rend()["primaryVisibility"] and not shows(copia) and P.pending() == 0)
P.switch(""); check("plate: Base identical", snapshot() == b0)
check("HERO · ENV · FX leaves the copy off", all(p["layers"]["PISO_LUZ"] == "off" for p in P.starter(P.scan()[2])))
P.switch("", lambda st: st.update(passes=keep))
SCENE.remove(copia); SCENE.remove(ies); Layer.all.pop("PISO_LUZ")

# ── MAIN · FX · FG ──
ps, notes = P.main_starter(P.scan()[2])
check("main: without a near layer FG is unticked, and it says so", [p["name"] for p in ps] == ["MAIN", "FX", "FG"] and not ps[2]["render"] and notes[0][0] == "!")
names["FX_PASTO_CERCA"] = Layer("FX_PASTO_CERCA"); cerca = Node("Pasto_cerca", names["FX_PASTO_CERCA"]); names["FX_PASTO_CERCA"].on = False; b0 = snapshot()
ps, notes = P.main_starter(P.scan()[2]); P.switch("", lambda st: st.update(passes=ps))
check("main: the near layer goes to FG", ps[2]["render"] and "FX_PASTO_CERCA" in notes[0])
P.switch("MAIN"); check("MAIN: everything but dust and near plants", mode(amb) == mode(veg) == mode(piso) == "visible" and mode(polvo) == "off" and not shows(cerca))
P.switch("FX"); check("MAIN's FX: the dust, cut out by the rest", mode(polvo) == "visible" and mode(amb) == mode(piso) == mode(veg) == "matte" and not shows(cerca))
P.switch("FG"); check("FG: the near plants, though their layer is off in Base; the rest only casts shadows", shows(cerca) and mode(cerca) == "visible" and not amb.rend()["primaryVisibility"] and not piso.rend()["primaryVisibility"] and mode(polvo) == "off")
P.switch(""); check("main: Base identical, the near layer off again", snapshot() == b0 and not names["FX_PASTO_CERCA"].on)
kind = lambda n: next((k for k, rx in P.GUESS if P.re.search(rx, n, P.re.I)), None)
check("names of the FX packages", [kind(n) for n in ("FX_HOJAS", "FX_TERRONES", "FX_TIERRA_REMOVIDA", "FX_CHAMPAS_TIERRA", "FX_PASTO_RELLENO", "FX_VUELO_CERCA", "FX_PISO", "FX_VDB_POLVO_ADELANTE", "linear")] == ["veg", "veh", "veg", "veg", "veg", "fg", "ground", "fx", None])
check("names in English", [kind(n) for n in ("Grass_near", "GRASS_filler", "dry_leaves", "Weeds", "branches", "dirt_clumps", "rocks", "stones", "Ambulance", "ground_CG", "dust_front", "FG_plants", "foreground")] == ["fg", "veg", "veg", "veg", "veg", "veg", "veh", "veh", "veh", "ground", "fx", "fg", "fg"], str([kind(n) for n in ("Grass_near", "dry_leaves", "rocks", "FG_plants")]))
P.switch("", lambda st: st.update(passes=keep)); SCENE.remove(cerca); Layer.all.pop("FX_PASTO_CERCA")

# ── materials ──
paint, dirt, plate = Mtl("AMB_paint"), Mtl("TIERRA"), Mtl("MTL_PLATE")
leaf = Mtl("HOJA", texmap_opacity="hoja_mask"); leaf2 = Mtl("HOJA_2S", "VRay2SidedMtl", frontMtl=leaf)
multi = Mtl("PLANTA", "Multimaterial", materialList=[dirt, leaf], materialIDList=[1, 5])
amb.material = wheel.material = paint; piso.material = dirt; veg.material = leaf2; extra.material = multi; MEDIT.extend([plate, Mtl("07 - Default")])
seen = [n for n, _m in P.list_materials()]
check("materials: the scene's and the Material Editor's, without the empty slots", seen == ["AMB_paint", "HOJA_2S", "MTL_PLATE", "PLANTA", "TIERRA"], str(seen))
def mats(name, **kw):
    def fn(st): P.find(st, name)["materials"] = {k.replace("__", ":"): (v if isinstance(v, str) else P.remember(st, v)) for k, v in kw.items()}
    P.edit(fn)
b0 = snapshot()
mats("VEG", layer__FX_PISO=plate)
check("materials: a rule changes nothing in Base", snapshot() == b0)
P.switch("VEG"); check("materials: the layer wears it, the rest their own", piso.material is plate and amb.material is paint and P.pending() == 0, str(P.pending()))
MEDIT.remove(plate); late = Node("piso_2", names["FX_PISO"]); check("materials: imported later, pending", P.pending() == 1); SCENE.remove(late)
P.switch("AMB"); check("materials: back when going to another pass", piso.material is dirt)
P.switch("VEG"); check("materials: found though nothing wears it any more", piso.material is plate); P.switch("")
check("materials: Base identical, store empty", snapshot() == b0 and STORE["base"] == [], str(STORE))
mats("VEG", layer__AMB_v011=P.CLAY, object__ambulancia_rueda=plate, layer__FX=P.CLAY)
P.switch("VEG"); check("materials: the object's own wins over its layer's", wheel.material is plate and amb.material.name == "STM_clay")
check("materials: clay reaches the sublayers and keeps the cut-out", veg.material.texmap_opacity == "hoja_mask" and veg.material.diffuse == (128, 128, 128) and piso.material is amb.material)
bare = next(n for n in SCENE if n.name == "FX_VUELO_mesh"); check("materials: one without material too", bare.material is amb.material)
P.switch(""); check("materials: …and Base identical", snapshot() == b0 and bare.material is None)
mats("VEG", layer__props_extra=P.CLAY); P.switch("VEG"); m = extra.material
check("clay of a Multi/Sub: IDs and cut-out kept", m.cls == "Multimaterial" and m.materialIDList == [1, 5] and m.materialList[0].name == "STM_clay" and m.materialList[1].texmap_opacity == "hoja_mask"); P.switch("")
mats("VEG", layer__FX_PISO=plate); P.switch("VEG"); piso.material = paint; notes = P.switch("")
check("materials: one given by hand in a pass stays, and it says so", piso.material is paint and any("FX_PISO_mesh" in n for n in notes), str(notes)); piso.material = dirt
plate.name = "MTL_PLATE_v2"; P.switch("VEG"); check("materials: renamed, still the same", piso.material is plate and P.material_label(P.load(), "MTL_PLATE") == ("MTL_PLATE_v2", True)); P.switch(""); plate.name = "MTL_PLATE"
twin = Mtl("MTL_PLATE"); st = P.load(); check("materials: two with one name", P.remember(st, twin) == "MTL_PLATE#2" and P.remember(st, plate) == "MTL_PLATE")
P.edit(lambda st: P.find(st, "VEG")["materials"].update({"layer:FX_PISO": "NO_ESTA"})); notes = P.switch("VEG")
check("materials: missing, keeps its own and says so", piso.material is dirt and any("NO_ESTA" in n and n[0] == "!" for n in notes) and P.pending() == 0); P.switch("")
mats("VEG", layer__AMB_v011=P.CLAY); P.edit(lambda st: P.find(st, "VEG").update(lights={"*": {"mult": 2.0}})); FAIL_ON[0] = "KEY_luna"
try: P.switch("VEG")
except RuntimeError: pass
FAIL_ON[0] = None; check("materials: an error half way leaves Base as it was", snapshot() == b0 and P.active() == "" and STORE["base"] == [])
P.edit(lambda st: P.find(st, "VEG").update(lights={}))
P.switch("VEG"); amb.buf = amb.buf.replace(P.load()["mat_token"], "deadbeef"); notes = P.switch("")
check("materials: an object merged with a pass on isn't given somebody else's", amb.material.name == "STM_clay" and any("another scene" in n for n in notes)); amb.material = paint
P.write_preset(pre2, P.load()); check("materials: saved in presets, by name", P.read_preset(pre2)[1]["materials"] == {"layer:AMB_v011": "*clay"} and "mats" not in json.load(open(pre2)))
mats("VEG"); check("materials: Base identical at the end", snapshot() == b0)
P.edit(lambda st: st.update(mat_rows=[], mats={}))
for n in SCENE: n.material = None

# ── window ───────────────────────────────────────────────────────────────────
mgr = stm.StudioToolbar(parent=MAIN)
QM = stm.QtWidgets.QMessageBox
QM.question = staticmethod(lambda *a, **k: QM.Yes); boxes = []
QM.critical = staticmethod(lambda *a, **k: boxes.append(a[-1])); QM.information = staticmethod(lambda *a, **k: boxes.append(a[-1]))
P.switch("", lambda st: P.find(st, "VEG").update(lights={"*": {"mult": 1.5}, "fill_apagada": {"on": True}, "baliza": {"on": False}}))
QS = stm.QtCore.QSettings
for f in (QS.NativeFormat, QS.IniFormat): QS.setPath(f, QS.UserScope, tempfile.mkdtemp())
flags = (REN.output_on, REN.output_saveRawFile, REN.output_splitgbuffer); got = []
for f in ((True, True, False), (True, False, True), (True, False, False), (False, True, False)):
    REN.output_on, REN.output_saveRawFile, REN.output_splitgbuffer = f; got.append(mgr._vfb_saves())
check("Set Render: knows when the V-Ray Frame Buffer saves", got == [True, True, False, False], str(got)); REN.output_on, REN.output_saveRawFile, REN.output_splitgbuffer = flags
REN.output_on, REN.output_saveRawFile, REN.output_splitgbuffer, REN.fileName_addDot = True, True, True, True; keep_raw = REN.output_rawFileName
mgr._set_renderer_outputs("T:\\VFX-ERSO\\3_publish\\ERSO_lighting_v010", "ERSO_lighting_v010", "_")
check("Set Render: no dot before the frame, absolute path", REN.output_rawFileName == REN.output_splitfilename == os.path.join("T:\\VFX-ERSO\\3_publish\\ERSO_lighting_v010", "ERSO_lighting_v010_.exr") and REN.fileName_addDot is False, REN.output_rawFileName)
REN.fileName_addDot = True; mgr._set_renderer_outputs("T:/x", "ERSO_lighting_v010", ""); check("Set Render: without a separator the dot stays", REN.fileName_addDot is True)
proj = rt.pathConfig.getCurrentProjectFolder; rt.pathConfig.getCurrentProjectFolder = lambda: "/T/VFX-ERSO/3D/8_lighting"
REN.output_rawFileName, REN.output_splitfilename = "..\\3_publish\\Shot_v010_.exr", "T:\\x\\Shot_.exr"
check("Render Passes: reads a relative V-Ray path as absolute", P._outputs()["output_rawFileName"] == "/T/VFX-ERSO/3D/3_publish/Shot_v010_.exr" and P._outputs()["output_splitfilename"] == "T:\\x\\Shot_.exr", str(P._outputs()))
mgr._absolute_vray_outputs(); check("on open: V-Ray's relative path goes back to absolute, with its capitals", REN.output_rawFileName == "/T/VFX-ERSO/3D/3_publish/Shot_v010_.exr" and REN.output_splitfilename == "T:\\x\\Shot_.exr", REN.output_rawFileName)
rt.pathConfig.getCurrentProjectFolder = proj
check("Render Passes: \\ and / are the same path", P._same_path("T:\\VFX\\a.exr", "T:/VFX/a.exr") and not P._same_path(None, "x"))
REN.output_rawFileName, REN.output_splitfilename = keep_raw, ""; REN.output_on, REN.output_saveRawFile, REN.output_splitgbuffer = flags
for i in range(len(MGR.files)): MGR.files[i] = ""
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
# the light itself, out of the camera: lights the same, comes back as it was
key.baseObject.p["invisible"] = False; farol.p["invisible"] = False; I_ = lambda n: n.baseObject.p["invisible"]
T_ = lambda n: w.t_lights.item(w._light_rows().index(n), 1).text(); R_ = lambda: P.find(P.load(), "VEG")["lights"]
before_ = json.dumps(R_(), sort_keys=True); P.switch("VEG"); w.refresh()
w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True); w._set_lights({"cam": False})
check("light invisible to cam: still on, same intensity", I_(key) is True and key.baseObject.p["on"] and key.baseObject.p["multiplier"] == 45.0 and T_("KEY_luna").endswith("Invisible to cam"), T_("KEY_luna"))
w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True); w._set_lights({"mult": 2.0})
check("…with a multiplier, both", I_(key) and key.baseObject.p["multiplier"] == 90.0 and T_("KEY_luna") == "×2 · Invisible to cam", T_("KEY_luna")); shot("lights_cam")
P.switch("AMB"); check("…only in that pass", I_(key) is False)
P.switch("VEG"); P.switch("VEG"); P.switch(""); check("…and Base as it was", I_(key) is False and key.baseObject.p["multiplier"] == 30.0)
was2_ = json.loads(json.dumps(R_())); P.edit(lambda st: P.find(st, "VEG").update(lights={"*": {"cam": False}, "KEY_luna": {"cam": True}, "baliza": {"cam": False}}))
n2_ = P.switch("VEG"); w.refresh()
check("All lights invisible to cam, one of them visible", I_(farol_ := fl) is True and I_(key) is False and T_("farol_L") == "Invisible to cam  ↑" and T_("KEY_luna") == "Visible to cam", str((T_("farol_L"), T_("KEY_luna"))))
check("All lights invisible: a light off in Base stays off", off.baseObject.p["on"] is False)
check("a light without that option says so, without an error", any("baliza has no Invisible" in x for x in n2_), str(n2_))
key.baseObject.p["invisible"] = True; P.switch(""); check("Invisible ticked by hand in a pass: that pass's own", R_()["KEY_luna"]["cam"] is False and I_(key) is False)
P.switch("VEG")
for n in (key, fl, fr):                                # a record written by a version before this one
    rec_ = json.loads(P._props(n.buf)["stm_pass"]); rec_["l"].pop("invisible"); rec_["k"] = rec_["k"][:2]; n.buf = P.edit_buffer(n.buf, {"stm_pass": json.dumps(rec_, separators=(",", ":"))}); n.baseObject.p["invisible"] = False
P.switch(""); check("a scene saved with a pass on by an older version goes back to Base", key.baseObject.p["on"] is True and key.baseObject.p["multiplier"] == 30.0 and R_()["KEY_luna"]["cam"] is False)
key.baseObject.p["invisible"] = True; P.edit(lambda st: P.find(st, "VEG").update(lights={"KEY_luna": {"cam": True}})); P.switch("VEG"); a_ = I_(key); P.switch(""); check("Invisible in Base, visible in one pass", a_ is False and I_(key) is True)
P.edit(lambda st: P.find(st, "VEG").update(lights=json.loads(before_)))
for n in (key, fl): n.baseObject.p.pop("invisible")
P.switch("VEG"); w.refresh()
# a click on the name selects the light; rules that come from All lights are shown
SEL = []; rt.select = lambda ns: SEL.append([n.name for n in ns])
from PySide6 import QtTest as QT0
def name_click(row, mod=stm.QtCore.Qt.NoModifier):
    hd = w.t_lights.head; w.t_lights.scrollTo(w.t_lights.model().index(row, 0)); app.processEvents(); QT0.QTest.mouseClick(hd.viewport(), stm.QtCore.Qt.LeftButton, mod, stm.QtCore.QPoint(60, hd.sectionViewportPosition(row) + 8)); app.processEvents()
app.processEvents(); name_click(r); check("click on a light's name: selected in Max", SEL[-1:] == [["KEY_luna"]] and "KEY_luna" in w.note_lbl.text(), str(SEL))
name_click(1, stm.QtCore.Qt.ControlModifier); check("ctrl + click: several", len(SEL[-1]) == 2, str(SEL[-1]))
n_ = len(SEL); w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True); check("a cell doesn't select in Max", len(SEL) == n_)
# and the other way round: selected in Max → selected in the grid
S_ = lambda: {(w._light_rows()[i.row()], i.column()) for i in w.t_lights.selectedIndexes()}; w.show(); app.processEvents(); n_ = len(SEL)
def pick_(*ns): PICKED[:] = ns; w._follow_selection()
w.t_lights.clearSelection(); pick_(fl, fr); check("lights selected in Max: their rows", S_() == {(n, c) for n in ("farol_L", "farol_R") for c in range(3)}, str(S_()))
w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True); pick_(fl, fr, amb); w.seen_lights = None; pick_(fl, fr, amb)
check("…only in the pass that had cells selected", S_() == {("farol_L", 1), ("farol_R", 1)}, str(S_()))
pick_(amb); check("something that isn't a light: the grid stays", S_() == {("farol_L", 1), ("farol_R", 1)})
pick_(key); w.refresh(); check("…follows the next one, and a refresh keeps it", S_() == {("KEY_luna", 1)}, str(S_()))
w.t_lights.clearSelection(); w.t_lights.item(1, 0).setSelected(True); w._follow_selection(); check("the same selection in Max doesn't undo what I select here", S_() == {(w._light_rows()[1], 0)}, str(S_()))
w.tabs.setCurrentIndex(0); pick_(fl); w.tabs.setCurrentIndex(1); w._follow_selection(); check("…selected while in another tab", S_() == {("farol_L", 0)}, str(S_()))
check("following never selects in Max", len(SEL) == n_); check("asks only while the window is open", w.pick_timer.isActive()); w.hide(); check("…and stops", not w.pick_timer.isActive()); w.show()
PICKED.clear(); w._follow_selection(); w.t_lights.clearSelection(); w.t_lights.item(r, 1).setSelected(True)
ed_ = lambda rule: P.edit(lambda st: P.find(st, "VEG").update(lights=rule)); was_ = dict(P.find(P.load(), "VEG")["lights"])
ed_({"*": {"on": False}, "baliza": {"on": True}, "KEY_luna": {"mult": 2.0}}); w.refresh(); L_ = lambda n: w.t_lights.item(w._light_rows().index(n), 1).text()
check("All lights Off: the ones without a switch of their own say so", (L_("KEY_luna"), L_("farol_L"), L_("baliza"), L_("*")) == ("Off  ↑", "Off  ↑", "On", "Off"), str((L_("KEY_luna"), L_("farol_L"), L_("baliza"), L_("*"))))
ed_({"*": {"mult": 1.5}}); w.refresh(); check("All lights ×1.5: shown on each", L_("farol_L") == "×1.5  ↑", L_("farol_L")); ed_(was_); w.refresh()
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
check("right click: the same choices as the buttons", all(x in menus[-1] for x in ("Visible", "Matte", "Invisible to cam", "Shadow catcher", "Hide", "Clear")))
w.t_layers.clearSelection()
for c in (0, 2): w.t_layers.item(rows.index("props_extra"), c).setSelected(True)
PICK[0] = "Shadow catcher"; rclick(w.t_layers, rows.index("props_extra"), 2)
check("right click on the selection: all of it", (L("props_extra", "AMB"), L("props_extra", "VEG"), L("props_extra", "FX")) == ("shadow", "matte", "shadow"))
h = w.t_layers.verticalHeader(); PICK[0] = "Hide"
h.customContextMenuRequested.emit(stm.QtCore.QPoint(10, h.sectionViewportPosition(rows.index("props_extra")) + 5))
check("right click on a title: the whole row", all(L("props_extra", p) == "off" for p in ("AMB", "VEG", "FX")))
w.tabs.setCurrentIndex(1); app.processEvents(); PICK[0] = "× 2"; rclick(w.t_lights, w._light_rows().index("KEY_luna"), 1)
check("right click on a light", key.baseObject.p["multiplier"] == 90.0); PICK[0] = "As Base"; rclick(w.t_lights, w._light_rows().index("KEY_luna"), 1)
w.tabs.setCurrentIndex(3); app.processEvents(); PICK[0] = "Off"; rclick(w.t_elements, 0, 1)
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

# Materials tab
piso.material = dirt; amb.material = paint; app.processEvents(); T = 2; w.tabs.setCurrentIndex(T); w.refresh()
check("materials tab: starts empty", w.tabs.tabText(T) == "Materials" and w.t_mats.rowCount() == 0 and not w.btn_mat_del.isEnabled())
rt.selection = [amb, polvo, key]; w._add_mat_objects()
w._pick = lambda title, names_, many=False: [names_.index("FX_PISO")] if many else [names_.index("TIERRA")]
w._add_mat_layers(); check("materials tab: only the rows I add, without lights or volumes", w.mat_rows == ["layer:FX_PISO", "object:ambulancia_body"], str(w.mat_rows))
MEDIT.append(plate); w._pick = lambda title, names_, many=False: [names_.index("MTL_PLATE")]
w.t_mats.clearSelection(); w.t_mats.item(0, 1).setSelected(True); w._choose_material(); w.t_mats.clearSelection(); w.t_mats.item(1, 1).setSelected(True); w._set_materials(w.P.CLAY)
w.go("VEG"); check("materials tab: chosen for one pass", piso.material is plate and amb.material.name == "STM_clay" and w.t_mats.item(0, 1).text() == "MTL_PLATE" and w.t_mats.item(1, 1).text() == "Clay", w.t_mats.item(0, 1).text()); shot("materials")
w._set_materials(None); check("materials tab: As Base with the pass on, the row stays", amb.material is paint and len(w.mat_rows) == 2)
w.t_mats.selectAll(); w._remove_mat_rows(); check("materials tab: Remove takes the rules too", w.mat_rows == [] and piso.material is dirt and P.find(P.load(), "VEG")["materials"] == {} and not boxes, str(boxes)); w.go("")
dlg = stm._PickDialog(w, "Material", ["AMB_paint", "MTL_PLATE", "TIERRA"]); dlg.find.setText("pla"); dlg.list.item(1).setSelected(True)
check("picker: filter and choice", [dlg.list.item(i).isHidden() for i in range(3)] == [True, False, True] and dlg.picked() == [1] and dlg.ok.isEnabled())
if PREFIX: dlg.show(); app.processEvents(); dlg.grab().save(PREFIX + "picker.png")
dlg.close(); w.tabs.setCurrentIndex(0)

# Shot Rig › Shading reads the Base material while a pass changes it
sh = open(os.path.join(HERE, "..", "tools", "lookdev", "studio_lookdev_max", "shading.py"), encoding="utf-8").read(); import re
a, b = sh.index("def pass_materials("), sh.index("def _is_mtl("); ns = {"json": json, "re": re, "rt": rt, "_undef": P._undef, "_file_prop": P._file_prop}
exec(sh[a:b], ns); was = rt.execute
def base_of(s):
    if "custAttributes" not in s: return was(s)
    i = int(re.search(r"c\.base\[(\d+)\]", s).group(1)); return STORE["base"][i - 1] if STORE["had"][i - 1] else None
rt.execute = base_of; getp = rt.getProperty; rt.getProperty = lambda n, k: n.material if k == "material" else getp(n, k)
P.edit(lambda st: P.find(st, "VEG").update(materials={"layer:FX_PISO": P.CLAY}))
check("Shading: in Base there is nothing to stop", ns["pass_materials"]() == "" and ns["_get"](piso, "material") is dirt)
P.switch("VEG"); check("Shading: reads the Base material, and knows the pass", piso.material is not dirt and ns["_get"](piso, "material") is dirt and ns["_get"](amb, "material") is paint and ns["pass_materials"]() == "VEG")
P.switch("AMB"); check("Shading: a pass without materials doesn't stop it", ns["pass_materials"]() == ""); P.switch("")
P.edit(lambda st: P.find(st, "VEG").update(materials={})); rt.execute, rt.getProperty = was, getp
for n in SCENE: n.material = None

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
size = (w.width() + 60, w.height() - 40)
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
SCENE += [copia, ies]; Layer.all["PISO_LUZ"] = names["PISO_LUZ"]
w4 = stm.RenderPassesDialog(mgr); w4.show(); app.processEvents(); w4._load_plate()
check("window: the plate preset", [p["name"] for p in w4.st["passes"]] == ["HERO", "SHADOW", "LIGHT", "FX"] and w4.t_layers.columnCount() == 4 and not boxes, str(boxes))
if PREFIX:
    w4.go("LIGHT"); w4.tabs.setCurrentIndex(0); w4.t_layers.scrollToTop(); w4.resize(1000, 860)
    for i in range(5): app.processEvents()
    w4.grab().save(PREFIX + "plate.png"); w4.tabs.setCurrentIndex(1); app.processEvents(); w4.grab().save(PREFIX + "plate_lights.png"); w4.go("")
d = tempfile.mkdtemp(); w4._preset_dirs = lambda: [("Mine", d)]
subs = lambda: [a.menu() for a in w4._preset_menu().actions() if a.menu()]
check("presets: nothing saved, nothing to delete", subs() == [])
w4.P.write_preset(os.path.join(d, "ruta.json"), w4.P.load()); m = w4._preset_menu(); sm = [a.menu() for a in m.actions() if a.menu()]
if PREFIX: m.popup(stm.QtCore.QPoint(0, 0)); app.processEvents(); m.grab().save(PREFIX + "presets.png"); m.close()
check("presets: a saved one can be deleted", len(sm) == 1 and "ruta" in sm[0].actions()[0].text())
w4._delete_preset(os.path.join(d, "ruta.json")); check("presets: deleted, the scene keeps its passes", os.listdir(d) == [] and len(w4.P.load()["passes"]) == 4 and not boxes, str(boxes))

T_ = lambda n, *rest: stm.name_tint(n, (n,) + rest)
check("layer colors: FX_VDB_ together, the rest of FX_ together", T_("FX_VDB_POLVO") == T_("fx_vdb_bruma") != T_("FX_PASTO") == T_("FX_whatever") == T_("FX"))
check("layer colors: ENV_ and the ambulance have theirs", len({T_("ENV_trees"), T_("AMB_v011"), T_("FX_a"), T_("FX_VDB_a")}) == 4 and None not in (T_("ENV_trees"), T_("AMB_v011")))
check("layer colors: any other start shared by two; not one alone, nor a word that only begins alike", T_("ROC_a", "ROC_b") == T_("ROC_b", "ROC_a") is not None and T_("ROC_a") is None and T_("FXpasto") is None and T_("0") is None)
check("layer colors: in the table", {d["name"]: d["tint"] for d in w4.t_layers.head.rows}["FX_PASTO"] == T_("FX_PASTO"))
if PREFIX:
    for n_ in ("FX_VDB_BRUMA", "FX_VDB_POLVO", "FX_VDB_POLVO_ADELANTE", "ENV_arboles", "ENV_fondo"): names[n_] = Layer(n_); Node(n_ + "_o", names[n_])
    names["FX_VDB_BRUMA"].on = False; w4.refresh(); w4._load_main(); w4.tabs.setCurrentIndex(0); w4.resize(1000, 980); app.processEvents(); w4.t_layers.scrollToTop(); w4.grab().save(PREFIX + "colors.png")
    SCENE[:] = [n for n in SCENE if not (n.name.startswith("FX_VDB_") or n.name.startswith("ENV_"))]
    for n_ in ("FX_VDB_BRUMA", "FX_VDB_POLVO", "FX_VDB_POLVO_ADELANTE", "ENV_arboles", "ENV_fondo"): Layer.all.pop(n_)
    w4._load_plate()

check("presets: ENV_ by its start, unless a word says more", [next((k for k, rx in w4.P.GUESS if w4.P.re.search(rx, n, w4.P.re.I)), None) for n in ("ENV_fondo", "ENV_piso", "ENV_near", "envase", "PROP_silla")] == ["veg", "ground", "fg", None, None])

# ── columns: order and width, with the mouse ──
from PySide6 import QtTest
QT_, QP = stm.QtCore.Qt, stm.QtCore.QPoint
def drag(widget, a, b, steps=8):
    zero = widget.mapToGlobal(QP(0, 0))         # the widget can move while it is dragged
    QtTest.QTest.mousePress(widget, QT_.LeftButton, QT_.NoModifier, a)
    for k in range(1, steps + 1):
        q = QP(a.x() + (b.x() - a.x()) * k // steps, a.y())
        app.sendEvent(widget, stm.QtGui.QMouseEvent(stm.QtCore.QEvent.MouseMove, stm.QtCore.QPointF(widget.mapFromGlobal(zero + q)), stm.QtCore.QPointF(zero + q), QT_.NoButton, QT_.LeftButton, QT_.NoModifier))
    QtTest.QTest.mouseRelease(widget, QT_.LeftButton, QT_.NoModifier, b); app.processEvents(); app.processEvents()
w4.go(""); w4.resize(1100, 860); w4.tabs.setCurrentIndex(0); app.processEvents()
P4 = w4.P; before = snapshot(); rules = {p["name"]: p["layers"] for p in P4.load()["passes"]}
h = w4.t_layers.horizontalHeader(); mid = lambda i: QP(h.sectionViewportPosition(i) + h.sectionSize(i) // 2, 12)
drag(h.viewport(), mid(3), QP(h.sectionViewportPosition(0) + 10, 12))
heads = lambda t: [t.horizontalHeaderItem(i).text() for i in range(t.columnCount())]
want = ["FX", "HERO", "SHADOW", "LIGHT"]
check("drag a pass: the order changes in the scene", [p["name"] for p in P4.load()["passes"]] == want, str([p["name"] for p in P4.load()["passes"]]))
check("drag a pass: in every tab, the list and the ticks", all(heads(t) == want for t in w4._tables()) and list(w4.tick) == want and [w4.pass_cb.itemData(i) for i in range(1, 5)] == want, str([heads(t) for t in w4._tables()]))
check("drag a pass: its rules go with it, the scene isn't touched", {p["name"]: p["layers"] for p in P4.load()["passes"]} == rules and snapshot() == before and [h.visualIndex(i) for i in range(4)] == [0, 1, 2, 3])
RENDERS.clear(); w4._render(); check("they render in that order", [x["active"] for x in RENDERS] == want, str([x["active"] for x in RENDERS]))
w4.go("HERO"); drag(h.viewport(), mid(1), QP(h.sectionViewportPosition(3) + h.sectionSize(3) - 10, 12))
check("drag the pass that is on: it stays on", P4.active() == "HERO" and [p["name"] for p in P4.load()["passes"]] == ["FX", "SHADOW", "LIGHT", "HERO"] and w4.pass_cb.currentData() == "HERO", str([p["name"] for p in P4.load()["passes"]])); w4.go("")
edge = QP(h.sectionViewportPosition(1) + h.sectionSize(1) - 1, 12); drag(h.viewport(), edge, QP(edge.x() + 60, 12))
check("drag an edge: wider, in every tab", all(t.columnWidth(1) == 192 for t in w4._tables()) and w4.t_layers.columnWidth(0) == 132, str([t.columnWidth(1) for t in w4._tables()]))
g = w4.t_layers.grip; w0 = w4.t_layers.head.width(); drag(g, QP(3, 12), QP(83, 12)); nw = w4.t_layers.head.width()
check("drag the edge of the layers", abs(nw - w0 - 80) <= 4 and w4.t_layers.names_w == nw and w4.t_lights.names_w == 0, str((w0, w4.t_layers.names_w, nw)))
w4._reorder(["SHADOW", "FX", "LIGHT", "HERO"]); check("the width follows the pass", w4.t_layers.columnWidth(0) == 192 and w4.t_layers.columnWidth(1) == 132)
if PREFIX: w4.t_layers.set_names_width(300); app.processEvents(); w4.grab().save(PREFIX + "columns.png")
w4.t_layers.set_names_width(260); nw = 260; w4.resize(760, 700); app.processEvents(); size = w4.size(); w4.close(); app.processEvents(); w4 = stm.RenderPassesDialog(mgr); w4.show(); app.processEvents()
check("the window remembers size, widths and order", w4.size() == size and (w4.t_layers.head.width(), w4.t_mats.columnWidth(0)) == (nw, 192) and heads(w4.t_layers) == ["SHADOW", "FX", "LIGHT", "HERO"], str((w4.width(), w4.height(), w4.t_layers.head.width(), nw, w4.t_mats.columnWidth(0))))
QtTest.QTest.mouseDClick(w4.t_layers.grip, QT_.LeftButton); check("double click: automatic width again", w4.t_layers.names_w == 0)
w4.close()
print(f"\n{len(fails)} failures", fails)
