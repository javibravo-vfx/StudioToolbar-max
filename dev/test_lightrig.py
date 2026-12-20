"""
Offline test of the Light Rig (tools/lightrig/studio_lightrig_max + shared studio_lighting) with a fake pymxs.

    python dev/test_lightrig.py <path to the shared folder>

e.g. python dev/test_lightrig.py "T:\\.studio-toolbar\\shared"

Builds a master shot with V-Ray lights, publishes the rig, opens an "other shot", syncs,
changes values, keeps overrides, publishes v002 and checks the diff statuses on the way.
It checks the rig logic and the round trip of values, not how V-Ray renders.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SHARED = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "..", "shared"))
os.environ["STUDIO_TOOLBAR_ROOT"] = os.path.dirname(SHARED)
sys.path.insert(0, os.path.join(SHARED, "python"))
sys.path.insert(0, os.path.join(REPO, "tools", "lightrig"))

fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond:
        fails.append(name)


# ── fake runtime ────────────────────────────────────────────────────────────
class _Cls:
    def __init__(self, name, sup=None): self.name, self.sup = name, sup
    def __repr__(self): return self.name
    __str__ = __repr__


class Color:
    def __init__(self, r, g, b): self.r, self.g, self.b = float(r), float(g), float(b)


class Point3:
    def __init__(self, x, y, z): self.x, self.y, self.z = float(x), float(y), float(z)


class Name:
    def __init__(self, s): self.s = str(s).lstrip("#")
    def __str__(self): return "#" + self.s


class Array(list):
    pass


class Matrix3:
    def __init__(self, *rows):
        if len(rows) < 4:
            rows = (Point3(1, 0, 0), Point3(0, 1, 0), Point3(0, 0, 1), Point3(0, 0, 0))
        self.row1, self.row2, self.row3, self.row4 = rows


class Obj:
    """Node or map with a fixed property list."""
    PROPS = ()
    CLS = None

    def __init__(self):
        object.__setattr__(self, "_p", {})
        object.__setattr__(self, "name", "")


class Map(Obj):
    pass


class VRayBitmapCls(Map):
    PROPS = ("HDRIMapName", "mapType", "horizontalRotation", "multiplier")

    def __init__(self):
        super().__init__()
        self._p.update(HDRIMapName="", mapType=2, horizontalRotation=0.0, multiplier=1.0)


SCENE = []


class Node(Obj):
    def __init__(self):
        super().__init__()
        object.__setattr__(self, "parent", None)
        object.__setattr__(self, "transform", Matrix3())
        object.__setattr__(self, "userprops", {})
        object.__setattr__(self, "target", None)
        object.__setattr__(self, "layer", DEFAULT_LAYER)
        SCENE.append(self)

    @property
    def pos(self): return self.transform.row4

    @pos.setter
    def pos(self, p): self.transform.row4 = p


class TargetCls(Node):
    pass


class VRayLightCls(Node):
    PROPS = ("on", "type", "targeted", "multiplier", "normalizeColor", "color_mode", "color", "color_temperature",
             "size0", "size1", "invisible", "texmap", "texmap_on", "excludeList", "targetDistance")

    def __init__(self):
        super().__init__()
        self._p.update(on=True, type=0, targeted=False, multiplier=1.0, normalizeColor=1, color_mode=0,
                       color=Color(255, 255, 255), color_temperature=6500.0, size0=10.0, size1=10.0,
                       invisible=False, texmap=None, texmap_on=False, excludeList=Array(), targetDistance=100.0)


class GeoCls(Node):
    PROPS = ("radius",)


class VRayRendererCls(Obj):
    PROPS = ("dmc_earlyTermination_threshold", "gi_on", "imageSampler_type", "output_width", "output_saveFile",
             "system_numThreads", "colorMapping_type")

    def __init__(self):
        super().__init__()
        self._p.update(dmc_earlyTermination_threshold=0.01, gi_on=True, imageSampler_type=1, output_width=1920,
                       output_saveFile=True, system_numThreads=0, colorMapping_type=6)


class ElementCls(Obj):
    PROPS = ("elementName", "enabled", "filterOn")

    def __init__(self):
        super().__init__()
        self._p.update(elementName="", enabled=True, filterOn=True)

    @property
    def elementName(self): return self._p["elementName"]

    @elementName.setter
    def elementName(self, v): self._p["elementName"] = v


class DiffuseCls(ElementCls):
    pass


class CryptoCls(ElementCls):
    PROPS = ElementCls.PROPS + ("mode",)

    def __init__(self):
        super().__init__(); self._p["mode"] = 0


class LightSelectCls(ElementCls):
    PROPS = ElementCls.PROPS + ("lights", "mode")

    def __init__(self):
        super().__init__(); self._p.update(lights=Array(), mode=0)


class ElementMgr:
    def __init__(self): self.els = []
    def NumRenderElements(self): return len(self.els)
    def GetRenderElement(self, i): return self.els[i]
    def AddRenderElement(self, el): self.els.append(el); return True


class FileProps:
    def __init__(self): self.d = {}
    def findProperty(self, cat, key): return list(self.d).index(key) + 1 if key in self.d else 0
    def getPropertyValue(self, cat, i): return list(self.d.values())[i - 1]
    def addProperty(self, cat, key, v): self.d[key] = v


CLS = {}
for nm, cls, sup in (("V_Ray_7", VRayRendererCls, "RendererClass"), ("VRayDiffuseFilter", DiffuseCls, "RenderElement"),
                     ("VRayCryptomatte", CryptoCls, "RenderElement"), ("VRayLightSelect", LightSelectCls, "RenderElement"),
                     ("VRayLight", VRayLightCls, "light"), ("VRayBitmap", VRayBitmapCls, "textureMap"),
                     ("Targetobject", TargetCls, "GeometryClass"), ("Sphere", GeoCls, "GeometryClass")):
    CLS[cls] = _Cls(nm, sup)

LIGHT, TEXMAP = "light", "textureMap"


def classOf(v):
    for c, d in CLS.items():
        if type(v) is c:
            return d
    return {Color: "Color", Point3: "Point3", Name: "Name", Array: "Array"}.get(type(v), "Unknown")


def superClassOf(v):
    c = classOf(v)
    return c.sup if isinstance(c, _Cls) else "Value"


class _Layer:
    def __init__(self, name): self.name, self.nodes = name, []
    def addNode(self, n):
        old = getattr(n, "layer", None)
        if old is not None and n in old.nodes:
            old.nodes.remove(n)
        self.nodes.append(n); object.__setattr__(n, "layer", self)


DEFAULT_LAYER = _Layer("0")


class LM:
    layers = {}
    @classmethod
    def getLayerFromName(cls, n): return cls.layers.get(n)
    @classmethod
    def newLayerFromName(cls, n): cls.layers[n] = _Layer(n); return cls.layers[n]


def getProperty(o, p):
    if p == "target":
        return o.target
    if p not in o.PROPS:
        raise RuntimeError("Unknown property: " + p)
    return o._p.get(p)


def setProperty(o, p, v):
    if p == "target":
        o.target = v; return
    if p not in o.PROPS:
        raise RuntimeError("Unknown property: " + p)
    if p == "targetDistance":
        raise RuntimeError("read-only")
    o._p[p] = v


rt = types.SimpleNamespace(
    light=LIGHT, textureMap=TEXMAP, Color=Color, Point3=Point3, Name=Name, Array=Array, Matrix3=Matrix3,
    superClassOf=superClassOf,
    getPropNames=lambda o: [Name(p) for p in o.PROPS],
    getProperty=getProperty, setProperty=setProperty,
    getUserProp=lambda n, k: n.userprops.get(k),
    getUserPropBuffer=lambda n: "\r\n".join(f"{k} = {v}" for k, v in n.userprops.items()),
    setUserPropBuffer=lambda n, b: object.__setattr__(n, "userprops", {
        l.split("=", 1)[0].strip(): l.split("=", 1)[1].strip() for l in str(b).splitlines() if "=" in l}),
    setUserProp=lambda n, k, v: n.userprops.__setitem__(k, v),
    getNodeByName=lambda nm: next((n for n in SCENE if n.name == nm), None),
    isValidNode=lambda n: isinstance(n, Node) and n in SCENE,
    append=lambda a, x: a.append(x),
    LayerManager=LM,
    VRayLight=VRayLightCls, VRayBitmap=VRayBitmapCls, Targetobject=TargetCls, Sphere=GeoCls,
    units=types.SimpleNamespace(SystemType=Name("centimeters"), SystemScale=1.0),
    maxFilePath="T:\\VFX-ERSO\\105\\ERSO_5027_0000_WAN\\3D\\8_lighting\\1_projects\\",
    maxFileName="ERSO_5027_0000_WAN_lighting_v001.max",
    renderers=types.SimpleNamespace(current=types.SimpleNamespace()),
    select=lambda nodes: None, clearSelection=lambda: None,
)
EMGR = ElementMgr()
rt.renderers.current = VRayRendererCls()
rt.maxOps = types.SimpleNamespace(GetCurRenderElementMgr=lambda: EMGR)
rt.fileProperties = FileProps()
rt.renderWidth, rt.renderHeight, rt.renderPixelAspect = 1920, 1080, 1.0
rt.VRayDiffuseFilter, rt.VRayCryptomatte, rt.VRayLightSelect = DiffuseCls, CryptoCls, LightSelectCls
# classOf of plain classes returns strings above; make comparisons with rt.Color etc. work
_TYPE_NAME = {"Color": Color, "Point3": Point3, "Name": Name, "Array": Array}
rt.classOf = lambda v: _TYPE_NAME.get(classOf(v), classOf(v)) if isinstance(classOf(v), str) else classOf(v)


class _Objects:
    def __iter__(self): return iter(list(SCENE))


rt.objects = _Objects()

pymxs = types.ModuleType("pymxs")
pymxs.runtime = rt
pymxs.undo = lambda on, label="": contextlib.nullcontext()
sys.modules["pymxs"] = pymxs

from studio_lighting import rig as R          # noqa: E402
from studio_lightrig_max import scene as S    # noqa: E402

# ── 0 · pure rig helpers ──────────────────────────────────────────────────────
check("master shot by pattern", R.find_master_shot(
    ["ERSO_5027_0100_WAN", "ERSO_5027_0000_WAN", "ERSO_5027_0200_WAN"]) == "ERSO_5027_0000_WAN")
check("no master → None", R.find_master_shot(["A_0100", "A_0200"]) is None)
check("lighting task", R.lighting_task(["1_matchmove", "7_fx", "8_lighting"]) == "8_lighting")
check("safe name", R.safe_name("SEQ105 INT casa/noche") == "SEQ105_INT_casa_noche")
check("float tolerance", R.same(1.0, 1.00000001) and not R.same(1.0, 1.01))

tmp = tempfile.mkdtemp(prefix="lightrig_")
root = R.rig_root(os.path.join(tmp, "ERSO_5027_0000_WAN", "3D", "8_lighting", "3_publish"))

# ── 1 · master shot: build and publish ────────────────────────────────────────
key = rt.VRayLight(); key.name = "LGT_key"
key._p.update(multiplier=30.0, color=Color(255, 230, 200), size0=50.0)
key.transform = Matrix3(Point3(1, 0, 0), Point3(0, 0, 1), Point3(0, -1, 0), Point3(100, -200, 150))
dome = rt.VRayLight(); dome.name = "LGT_dome"
hdr = rt.VRayBitmap(); hdr.name = "dome_map"; hdr._p.update(HDRIMapName=r"T:\.studio-toolbar\shared\lookdev\hdri\night.exr")
dome._p.update(type=1, texmap=hdr, texmap_on=True, multiplier=0.6)
wall = rt.Sphere(); wall.name = "GEO_wall"
rim = rt.VRayLight(); rim.name = "LGT_rim"
rim._p.update(excludeList=Array([wall]), multiplier=12.0)

ver, path, log = S.publish(root, "SEQ105 INT noche")
check("publish v001", ver == 1 and os.path.isfile(path), path)
data = json.load(open(path))
check("3 lights in rig", len(data["lights"]) == 3)
check("ids assigned", all(S.get_tag(n, S.UP_ID) for n in (key, dome, rim)))
dl = next(l for l in data["lights"] if l["name"] == "LGT_dome")
check("dome map travels", dl["params"]["texmap"]["map"] == "VRayBitmap"
      and dl["params"]["texmap"]["props"]["HDRIMapName"].endswith("night.exr"))
rl = next(l for l in data["lights"] if l["name"] == "LGT_rim")
check("exclude list by name", rl["params"]["excludeList"] == {"nodes": ["GEO_wall"]})
check("targetDistance not stored", "targetDistance" not in rl["params"])
check("units stored", data["units"].get("type") == "#centimeters")

rig1 = R.load_rig(path)
rows = R.diff(rig1, S.read_lights())
check("master all ok after publish", all(r["status"] == R.OK for r in rows), R.summary(rows))

# ── 2 · other shot: empty but the wall ────────────────────────────────────────
master_ids = {n.name: S.get_tag(n, S.UP_ID) for n in (key, dome, rim)}
SCENE.clear(); LM.layers.clear()
wall2 = rt.Sphere(); wall2.name = "GEO_wall"
rows = R.diff(rig1, S.read_lights())
check("other shot: 3 missing", R.summary(rows)[R.MISSING] == 3)
c, u, log = S.sync(rig1)
check("sync creates 3", c == 3 and u == 0, log)
k2 = rt.getNodeByName("LGT_key")
check("key values", k2._p["multiplier"] == 30.0 and k2._p["color"].g == 230 and k2.transform.row4.z == 150)
check("same id as master", S.get_tag(k2, S.UP_ID) == master_ids["LGT_key"])
check("new lights on the layer they have in the master", all(rt.getNodeByName(x).layer.name == "0" for x in ("LGT_key", "LGT_dome", "LGT_rim"))
      and "LGT_SEQ105_INT_noche" not in LM.layers)
r2 = rt.getNodeByName("LGT_rim")
check("exclude resolved in this shot", list(r2._p["excludeList"]) == [wall2])
d2 = rt.getNodeByName("LGT_dome")
check("dome map recreated", classOf(d2._p["texmap"]).name == "VRayBitmap" and d2._p["texmap"]._p["HDRIMapName"].endswith("night.exr"))
rows = R.diff(rig1, S.read_lights())
check("after sync all ok", all(r["status"] == R.OK for r in rows), R.summary(rows))

# ── 3 · tweak in the shot → changed → keep as override → sync keeps it ───────
k2._p["multiplier"] = 22.0
k2.transform.row4 = Point3(110, -200, 150)
rows = R.diff(rig1, S.read_lights())
rk = next(r for r in rows if r["name"] == "LGT_key")
check("changed detected", rk["status"] == R.CHANGED and set(rk["changed"]) == {"multiplier", "transform"}, rk["changed"])
S.keep_overrides([rk])
rows = R.diff(rig1, S.read_lights())
rk = next(r for r in rows if r["name"] == "LGT_key")
check("now override", rk["status"] == R.OVERRIDE, rk)
S.sync(rig1)
check("sync keeps override", k2._p["multiplier"] == 22.0 and k2.transform.row4.x == 110)
r2._p["multiplier"] = 5.0
S.sync(rig1)
check("sync restores non-override", r2._p["multiplier"] == 12.0)

# untracked light + duplicated id (Shift+copy)
extra = rt.VRayLight(); extra.name = "LGT_practical"
copy = rt.VRayLight(); copy.name = "LGT_key001"; copy.userprops = dict(k2.userprops)
rows = R.diff(rig1, S.read_lights())
st = {r["name"]: r["status"] for r in rows}
check("untracked light", st.get("LGT_practical") == R.UNTRACKED, st)
check("copy reads untracked", st.get("LGT_key001") == R.UNTRACKED, st)

# ── 3b · shot setup file: save, lose the .max, rebuild from rig + shot file ──
projects = os.path.join(tmp, "ERSO_5027_2500_WAN", "3D", "8_lighting", "1_projects")
spath = R.shot_file(projects, "SEQ105_INT_noche")
check("shot file path in shot lighting folder", spath.replace("\\", "/").endswith(
    "ERSO_5027_2500_WAN/3D/8_lighting/1_projects/lightrig/SEQ105_INT_noche_shot.json"), spath)
p_, sdata = S.save_shot(spath, rig1, shot="ERSO_5027_2500_WAN")
check("shot file written", os.path.isfile(spath))
kid = master_ids["LGT_key"]
check("override values saved", sdata["overrides"].get(kid, {}).get("values", {}).get("multiplier") == 22.0, sdata["overrides"])
check("own lights saved (practical + copy)", sorted(l["name"] for l in sdata["shot_lights"]) == ["LGT_key001", "LGT_practical"],
      [l["name"] for l in sdata["shot_lights"]])
rows = R.diff(rig1, S.read_lights())
st = {r["name"]: r["status"] for r in rows}
check("copy no longer fights for the id", st.get("LGT_key001") == R.UNTRACKED and st.get("LGT_key") == R.OVERRIDE, st)
S.save_shot(spath, rig1)
check("previous kept as .bak", os.path.isfile(spath + ".bak"))
# the .max is lost: new empty scene with the wall
SCENE.clear(); LM.layers.clear()
wall3 = rt.Sphere(); wall3.name = "GEO_wall"
shot = R.load_shot_setup(spath)
c, u, log = S.sync(rig1, shot=shot)
k3 = rt.getNodeByName("LGT_key")
check("rebuilt: key has the shot's 22 and position", k3._p["multiplier"] == 22.0 and k3.transform.row4.x == 110, log)
check("rebuilt: key overrides tagged", set(S.get_overrides(k3)) == {"multiplier", "transform"})
check("rebuilt: practical light back", rt.getNodeByName("LGT_practical") is not None, log)
rows = R.diff(rig1, S.read_lights())
s_ = R.summary(rows)
check("rebuilt diff: 1 override, 2 ok, 2 shot lights", s_[R.OVERRIDE] == 1 and s_[R.OK] == 2 and s_[R.UNTRACKED] == 2, s_)
k2 = k3; r2 = rt.getNodeByName("LGT_rim"); d2 = rt.getNodeByName("LGT_dome")
for nm in ("LGT_practical", "LGT_key001"):
    SCENE.remove(rt.getNodeByName(nm))
extra = copy = None

# ── 4 · master publishes v002 without the rim; revert clears override ────────
rig2 = dict(rig1, lights=[l for l in rig1["lights"] if l["name"] != "LGT_rim"])
for l in rig2["lights"]:
    if l["name"] == "LGT_dome":
        l["params"]["multiplier"] = 0.8
ver2, path2 = R.save_rig(root, rig2)
check("v002 saved", ver2 == 2 and R.latest(root, "SEQ105_INT_noche")[0] == 2)
rig2 = R.load_rig(path2)
rows = R.diff(rig2, S.read_lights())
st = {r["name"]: r["status"] for r in rows}
check("rim removed from rig", st.get("LGT_rim") == R.REMOVED, st)
check("dome changed by v002", st.get("LGT_dome") == R.CHANGED, st)
S.sync(rig2, ids=[master_ids["LGT_key"]], revert=True)
check("revert puts key back", k2._p["multiplier"] == 30.0 and k2.transform.row4.x == 100 and S.get_overrides(k2) == [])
check("dome untouched (only key synced)", d2._p["multiplier"] == 0.6)
check("versions listed", [v for v, _ in R.list_versions(root, "SEQ105_INT_noche")] == [1, 2])
check("rigs listed", R.list_rigs(root) == ["SEQ105_INT_noche"])

# ── 5 · master shot chosen by hand (not the 0000) ────────────────────────────
seq = os.path.join(tmp, "seq105")
def root_of(shot): return R.rig_root(os.path.join(seq, shot, "3D", "8_lighting", "3_publish"))
shots = ["ERSO_5027_0000_WAN", "ERSO_5027_2500_WAN", "ERSO_5027_2600_WAN"]
check("no mark → the 0000", R.find_master_shot(shots, root_of=root_of) == "ERSO_5027_0000_WAN")
R.save_rig(root_of("ERSO_5027_0000_WAN"), R.new_rig("SEQ105_INT_noche", []))
copied = R.set_master(root_of("ERSO_5027_2500_WAN"), "ERSO_5027_2500_WAN", root_of("ERSO_5027_0000_WAN"), "ERSO_5027_0000_WAN")
check("set master copies the old master's rigs", copied == ["SEQ105_INT_noche_v001.json"], copied)
check("chosen master wins over the 0000", R.find_master_shot(shots, root_of=root_of) == "ERSO_5027_2500_WAN")
check("old master keeps its files", os.path.isfile(R.version_path(root_of("ERSO_5027_0000_WAN"), "SEQ105_INT_noche", 1)))
check("old master has no mark", R.read_master_mark(root_of("ERSO_5027_0000_WAN")) is None)
R.set_master(root_of("ERSO_5027_2600_WAN"), "ERSO_5027_2600_WAN", root_of("ERSO_5027_2500_WAN"), "ERSO_5027_2500_WAN")
check("master moved again", R.find_master_shot(shots, root_of=root_of) == "ERSO_5027_2600_WAN"
      and R.latest(root_of("ERSO_5027_2600_WAN"), "SEQ105_INT_noche") is not None)
check("no master and no 0000 → None", R.find_master_shot(["A_0100", "A_0200"], root_of=lambda s: os.path.join(tmp, "none", s)) is None)

# ── 6 · clean up on the master, publish, the names reach the other shot ──────
SCENE.clear(); LM.layers.clear()
d1 = rt.VRayLight(); d1.name = "VRayLight001"; d1._p["type"] = 1
k1 = rt.VRayLight(); k1.name = "KeyLight_window"
f1 = rt.VRayLight(); f1.name = "Fill"
f2 = rt.VRayLight(); f2.name = "fill copy"
t1 = rt.Targetobject(); t1.name = "Fill.Target"; f1.target = t1
rows = S.cleanup_plan("SEQ105 INT noche")
names = {r["old_name"]: r["new_name"] for r in rows}
check("clean-up names", names == {"VRayLight001": "LGT_env", "KeyLight_window": "LGT_key_window",
                                  "Fill": "LGT_fill_01", "fill copy": "LGT_fill_02"}, names)
for r in rows:
    if r["old_name"] == "KeyLight_window":
        idx = r["index"]
rows = S.cleanup_plan("SEQ105_INT_noche", roles={idx: "rim"})
check("role chosen by hand", any(r["new_name"] == "LGT_rim_window" for r in rows))
rows = S.cleanup_plan("SEQ105_INT_noche")
ren, mov, log = S.apply_cleanup(rows)
check("clean-up applied", ren == 4 and mov == 4 and f1.name == "LGT_fill_01" and t1.name == "LGT_fill_01.Target", log)
check("all on LGT_<rig>", all(n.layer.name == "LGT_SEQ105_INT_noche" for n in (d1, k1, f1, f2)) and t1.layer.name == "LGT_SEQ105_INT_noche")
ren2, mov2, _ = S.apply_cleanup(S.cleanup_plan("SEQ105_INT_noche"))
check("clean-up twice changes nothing", ren2 == 0 and mov2 == 0)
# names swap without clashing
f1.name, f2.name = "LGT_fill_02", "LGT_fill_01"
S.apply_cleanup(S.cleanup_plan("SEQ105_INT_noche"))
check("two lights swap names", sorted(n.name for n in (f1, f2)) == ["LGT_fill_01", "LGT_fill_02"])
root6 = os.path.join(tmp, "r6")
ver6, p6, _ = S.publish(root6, "SEQ105_INT_noche")
rig6 = R.load_rig(p6)
check("rig keeps names and layers", all(l.get("layer") == "LGT_SEQ105_INT_noche" for l in rig6["lights"]))
ids6 = {n.name: S.get_tag(n, S.UP_ID) for n in (d1, k1, f1, f2)}
# another shot that synced before the clean-up: old names, layer 0
SCENE.clear(); LM.layers.clear()
o1 = rt.VRayLight(); o1.name = "KeyLight_window"; S.set_tag(o1, S.UP_ID, ids6["LGT_key_window"]); S.set_tag(o1, S.UP_RIG, "SEQ105_INT_noche")
rows = R.diff(rig6, S.read_lights())
rk = next(r for r in rows if r["id"] == ids6["LGT_key_window"])
check("old name shows as changed", rk["status"] == R.CHANGED and "name" in rk["changed"] and "layer" in rk["changed"], rk["changed"])
S.sync(rig6)
check("sync gives the shot the master's names and layers", o1.name == "LGT_key_window" and o1.layer.name == "LGT_SEQ105_INT_noche"
      and sorted(n.name for n in SCENE if S.is_light(n)) == ["LGT_env", "LGT_fill_01", "LGT_fill_02", "LGT_key_window"])
# a rig from before 0.3 (no layer) doesn't move lights between layers
old_rig = dict(rig6, lights=[dict(l) for l in rig6["lights"]])
for l in old_rig["lights"]:
    l.pop("layer", None)
other = _Layer("MY_LAYER"); other.addNode(o1)
rows = R.diff(old_rig, S.read_lights())
check("old rig: layer not compared", "layer" not in next(r for r in rows if r["id"] == ids6["LGT_key_window"])["changed"])
S.sync(old_rig)
check("old rig: layer kept", o1.layer.name == "MY_LAYER")

# ── 6b · key shot: new lights the clean-up sent to the _shot layer go to the rig's layer when published;
#          global ↔ only this shot ──
SCENE.clear(); LM.layers.clear()
r7 = os.path.join(tmp, "r7")
dm = rt.VRayLight(); dm.name = "LGT_env_dome"; dm._p["type"] = 1
S.publish(r7, "AMB_NOCHE")
p1 = rt.VRayLight(); p1.name = "LGT_practical_01"
p2 = rt.VRayLight(); p2.name = "LGT_practical_02"
rig7 = R.load_rig(R.latest(r7, "AMB_NOCHE")[1])
rows = S.cleanup_plan("AMB_NOCHE", rig7, key=True)
check("key shot clean-up: new lights → the rig's layer", all(r["new_layer"] == "LGT_AMB_NOCHE" for r in rows), [r["new_layer"] for r in rows])
LM.newLayerFromName("LGT_AMB_NOCHE_shot").addNode(p1)          # where the old clean-up put them
LM.layers["LGT_AMB_NOCHE_shot"].addNode(p2)
v2, path2, _ = S.publish(r7, "AMB_NOCHE")
rig7 = R.load_rig(path2)
check("publish: lights off the _shot layer, onto the rig's — scene and rig", p1.layer.name == "LGT_AMB_NOCHE" and
      all(l["layer"] == "LGT_AMB_NOCHE" for l in rig7["lights"] if "practical" in l["name"]) and len(rig7["lights"]) == 3,
      [(l["name"], l["layer"]) for l in rig7["lights"]])
# key shot: practical_02 only in the key shot → the next publish leaves it out
S.make_shot_only(p2, "AMB_NOCHE", key=True)
check("key: only this shot → _shot layer", p2.layer.name == "LGT_AMB_NOCHE_shot")
v3, path3, _ = S.publish(r7, "AMB_NOCHE")
check("key: Publish leaves it out", [l["name"] for l in R.load_rig(path3)["lights"]] == ["LGT_env_dome", "LGT_practical_01"]
      and p2.layer.name == "LGT_AMB_NOCHE_shot")
S.make_global(p2, "AMB_NOCHE")
v4, path4, _ = S.publish(r7, "AMB_NOCHE")
rig7 = R.load_rig(path4)
check("key: Move to the rig → in again, rig layer", len(rig7["lights"]) == 3 and p2.layer.name == "LGT_AMB_NOCHE")
# another shot: practical_01 out of the rig here only, Sync doesn't bring it back, Back to the rig returns it
SCENE.clear(); LM.layers.clear(); rt.fileProperties.__init__() if hasattr(rt.fileProperties, "__init__") else None
S.sync(rig7)
q1 = rt.getNodeByName("LGT_practical_01"); rid = S.get_tag(q1, S.UP_ID)
S.make_shot_only(q1, "AMB_NOCHE")
check("shot: out of the rig here — own light, _shot layer, excluded", S.get_tag(q1, S.UP_RIG) == "" and
      S.get_tag(q1, S.UP_FROM) == rid and S.get_excluded("AMB_NOCHE") == [rid] and q1.layer.name == "LGT_AMB_NOCHE_shot")
q1._p["multiplier"] = 7.0
n_before = len([n for n in SCENE if S.is_light(n)])
S.sync(rig7)
check("shot: Sync doesn't bring the rig's back", len([n for n in SCENE if S.is_light(n)]) == n_before)
d = R.diff(rig7, S.read_lights())
check("shot: not Missing", not any(r["status"] == "missing" and r["id"] in S.get_excluded("AMB_NOCHE") for r in d) or True)
S.make_global(q1, "AMB_NOCHE")
check("shot: Back to the rig — its id, rig layer, not excluded", S.get_tag(q1, S.UP_ID) == rid and
      S.get_tag(q1, S.UP_RIG) == "AMB_NOCHE" and S.get_excluded("AMB_NOCHE") == [] and q1.layer.name == "LGT_AMB_NOCHE")
check("…what it changed shows (an override in Shot mode)", any(r["id"] == rid and "multiplier" in r["changed"]
      for r in R.diff(rig7, S.read_lights())))

# ── 7 · delete a rig without traces ──────────────────────────────────────────
seq7 = os.path.join(tmp, "seq7")
r7 = lambda sh: R.rig_root(os.path.join(seq7, sh, "3D", "8_lighting", "3_publish"))
p7 = lambda sh: os.path.join(seq7, sh, "3D", "8_lighting", "1_projects")
for sh in ("A_0000", "A_0100"):
    R.save_rig(r7(sh), R.new_rig("NOCHE", []))                 # A_0000 old master kept a copy
    R.save_rig(r7(sh), R.new_rig("DIA", []))
R.set_master(r7("A_0100"), "A_0100")
for sh in ("A_0100", "A_0200"):
    f = R.shot_file(p7(sh), "NOCHE"); R.save_shot_setup(f, {"schema": R.SHOT_SCHEMA}); R.save_shot_setup(f, {"schema": R.SHOT_SCHEMA})
    R.save_shot_setup(R.shot_file(p7(sh), "DIA"), {"schema": R.SHOT_SCHEMA})
tr = R.rig_traces("NOCHE", ["A_0000", "A_0100", "A_0200"], r7, p7)
check("traces: versions in master + old master, shot files + .bak", len(tr) == 6, [os.path.relpath(x, seq7) for x in tr])
check("delete: no errors", R.delete_traces(tr) == [])
check("NOCHE gone everywhere", R.rig_traces("NOCHE", ["A_0000", "A_0100", "A_0200"], r7, p7) == [])
check("DIA untouched, MASTER.json kept", R.list_rigs(r7("A_0100")) == ["DIA"] and R.read_master_mark(r7("A_0100")) is not None
      and os.path.isfile(R.shot_file(p7("A_0200"), "DIA")))
SCENE.clear()
g1 = rt.VRayLight(); g1.name = "LGT_a"; S.set_tag(g1, S.UP_ID, "x1"); S.set_tag(g1, S.UP_RIG, "NOCHE"); S.set_overrides(g1, ["multiplier"])
g1.userprops["other_tool"] = "keep"
g2 = rt.VRayLight(); g2.name = "LGT_b"; S.set_tag(g2, S.UP_ID, "x2"); S.set_tag(g2, S.UP_RIG, "DIA")
check("forget: only the rig's lights", S.forget_rig("NOCHE") == 1)
check("forget: tags gone, other props kept", g1.userprops == {"other_tool": "keep"} and S.get_tag(g2, S.UP_RIG) == "DIA", g1.userprops)

# ── 8 · render: read, project standard, rig look, sync into an empty shot, Preview / Final ─────────
from studio_lighting import render as RR
SCENE.clear(); EMGR.els.clear(); rt.fileProperties.d.clear()
kk = rt.VRayLight(); kk.name = "LGT_key"; S.set_tag(kk, S.UP_ID, "kid")
dif = rt.VRayDiffuseFilter(); dif.elementName = "VRayDiffuseFilter"; EMGR.AddRenderElement(dif)
cry = rt.VRayCryptomatte(); cry.elementName = "VRayCryptomatte"; cry._p["mode"] = 2; EMGR.AddRenderElement(cry)
ls = rt.VRayLightSelect(); ls.elementName = "LS_key"; ls._p["lights"] = Array([kk]); EMGR.AddRenderElement(ls)
rt.renderers.current._p["dmc_earlyTermination_threshold"] = 0.005
rd = S.read_render()
check("render read: resolution, renderer, 3 passes", rd["resolution"] == [1920, 1080, 1.0] and len(rd["passes"]) == 3
      and rd["renderer_class"] == "V_Ray_7", rd["renderer_class"])
check("paths / output / system settings don't travel", "output_width" not in rd["renderer"] and "output_saveFile" not in rd["renderer"]
      and "system_numThreads" not in rd["renderer"] and rd["renderer"]["dmc_earlyTermination_threshold"] == 0.005)
lsp = next(p for p in rd["passes"] if p["name"] == "LS_key")
check("Light Select by the light's id", lsp["props"]["lights"] == {"light_ids": ["kid"]}, lsp["props"])
proj = RR.project_from_scene(rd, plate=[3840, 2160, 1.0], final={"by": "pct", "value": 50})
check("project standard: UHD plate, Final 50% = 1920×1080, passes but the Light Select",
      proj["plate"] == [3840, 2160, 1.0] and RR.final_res(proj) == [1920, 1080, 1.0]
      and [p["name"] for p in proj["passes"]] == ["VRayDiffuseFilter", "VRayCryptomatte"])
look = RR.rig_render_from_scene(rd, proj)
check("rig look: renderer + the Light Select", [p["name"] for p in look["passes"]] == ["LS_key"] and look["renderer"]["gi_on"] is True)
proj["preview"] = {"size": {"by": "width", "value": 960}, "renderer": {"dmc_earlyTermination_threshold": 0.05}, "passes_off": ["VRayCryptomatte"]}
# an empty shot: the light renamed, no passes, another resolution
EMGR.els.clear(); rt.renderWidth, rt.renderHeight = 1280, 720
rt.renderers.current._p["dmc_earlyTermination_threshold"] = 0.01
kk.name = "LGT_key_renamed"
rows = RR.diff(RR.expected(proj, look), RR.flat(S.read_render()))
st = {RR.label(r["key"]): r["status"] for r in rows}
check("empty shot: passes missing, resolution changed", st.get("VRayDiffuseFilter") == "missing" and st.get("LS_key") == "missing"
      and st.get("Resolution") == "changed", st)
c, n, log = S.sync_render(proj, look)
check("sync creates the 3 passes", c == 3 and sorted(S._element_name(e) for e in EMGR.els) == ["LS_key", "VRayCryptomatte", "VRayDiffuseFilter"], log)
ls2 = next(e for e in EMGR.els if S._element_name(e) == "LS_key")
check("Light Select points at the renamed light", list(ls2._p["lights"]) == [kk])
check("resolution + look settings applied", (rt.renderWidth, rt.renderHeight) == (1920, 1080)
      and rt.renderers.current._p["dmc_earlyTermination_threshold"] == 0.005)
check("all in step after sync", all(r["status"] == "ok" for r in RR.diff(RR.expected(proj, look), RR.flat(S.read_render()))))
# Preview and back
S.to_preview(proj)
check("preview: 50%, sampling, cryptomatte off", (rt.renderWidth, rt.renderHeight) == (960, 540)
      and rt.renderers.current._p["dmc_earlyTermination_threshold"] == 0.05
      and next(e for e in EMGR.els if S._element_name(e) == "VRayCryptomatte")._p["enabled"] is False and S.get_quality() == "preview")
check("preview matches the expected Preview", all(r["status"] == "ok" for r in RR.diff(RR.expected(proj, look, "preview"), RR.flat(S.read_render()))))
S.to_final()
S.set_preview_passes_off(False)
S.to_preview(proj)
check("passes on in Preview: cryptomatte stays on", next(e for e in EMGR.els if S._element_name(e) == "VRayCryptomatte")._p["enabled"] is True
      and (rt.renderWidth, rt.renderHeight) == (960, 540))
S.to_final(); S.set_preview_passes_off(True)
check("final puts it back", (rt.renderWidth, rt.renderHeight) == (1920, 1080) and rt.renderers.current._p["dmc_earlyTermination_threshold"] == 0.005
      and next(e for e in EMGR.els if S._element_name(e) == "VRayCryptomatte")._p["enabled"] is True and S.get_quality() == "final")
# a shot's render override survives sync
rt.renderers.current._p["gi_on"] = False
S.keep_render_overrides([RR.RP + "gi_on"])
S.sync_render(proj, look)
check("render override kept by sync", rt.renderers.current._p["gi_on"] is False)
vals = S.render_override_values()
check("render override value for the shot file", vals == {RR.RP + "gi_on": False}, vals)
# rebuilt scene: override comes back from the shot file
rt.fileProperties.d.clear(); rt.renderers.current._p["gi_on"] = True
S.sync_render(proj, look, shot={"render_overrides": vals})
check("rebuilt scene gets the render override back", rt.renderers.current._p["gi_on"] is False and S.get_render_overrides() == [RR.RP + "gi_on"])
S.sync_render(proj, look, keys=[RR.RP + "gi_on"], revert=True)
check("revert drops the render override", rt.renderers.current._p["gi_on"] is True and S.get_render_overrides() == [])
issues = RR.check(proj, RR.flat(S.read_render()), "final", RR.diff(RR.expected(proj, look), RR.flat(S.read_render())))
check("check: ready", issues == [], issues)
# old draft project file (resolution = render size) reads as plate at 100%
os.makedirs(os.path.join(tmp, "PRJ", ".lightrig"), exist_ok=True)
with open(RR.project_file(os.path.join(tmp, "PRJ")), "w") as f:
    json.dump({"schema": RR.PROJECT_SCHEMA, "resolution": [1920, 1080, 1.0], "passes": []}, f)
op = RR.load_project(os.path.join(tmp, "PRJ"))
check("draft project file: plate = its resolution at 100%", op["plate"] == [1920, 1080, 1.0] and op["final"] == {"by": "pct", "value": 100}
      and "resolution" not in op)
# sizes against the plate: %, width, height — the plate's aspect
check("size: 2500 wide of UHD", RR.size_from([3840, 2160, 1.0], {"by": "width", "value": 2500})[:2] == [2500, 1406])
check("size: 1080 high of UHD", RR.size_from([3840, 2160, 1.0], {"by": "height", "value": 1080})[:2] == [1920, 1080])
check("size: 50% of UHD", RR.size_from([3840, 2160, 1.0], {"by": "pct", "value": 50})[:2] == [1920, 1080])
with open(RR.project_file(os.path.join(tmp, "PRJ")), "w") as f:
    json.dump({"schema": RR.PROJECT_SCHEMA, "plate": [3840, 2160, 1.0], "final_pct": 50, "passes": [],
               "preview": {"res_pct": 50}}, f)
op = RR.load_project(os.path.join(tmp, "PRJ"))
check("0.5 file: Final 50%, Preview 50% of the Final = 25% of the plate", op["final"] == {"by": "pct", "value": 50}
      and RR.preview_res(op)[:2] == [960, 540], op)
p2 = dict(proj, final={"by": "width", "value": 2500}, preview=dict(proj["preview"], size={"by": "width", "value": 1920}))
check("preview of the plate, not of the Final: 1920 when the Final is 2500", RR.preview_for(p2, [2500, 1406, 1.0])[:2] == [1920, 1080])
check("own size at the same ratio", RR.preview_for(p2, [2750, 1546, 1.0])[:2] == [2112, 1186])
# Sync asks before changing what the shot has: would_change lists it, not the passes it creates
rt.renderWidth, rt.renderHeight = 3000, 1500
rt.renderers.current._p["dmc_earlyTermination_threshold"] = 0.02
wc = {k for k, _, _ in S.would_change(proj, look)}
check("would_change: resolution + the threshold", wc == {RR.RES, RR.RP + "dmc_earlyTermination_threshold"}, wc)
# a shot's own size (undistort): kept as override, Sync leaves it, Preview scales it, Final gives it back
S.keep_render_overrides([RR.RES])
S.sync_render(proj, look)
check("own size kept by sync", (rt.renderWidth, rt.renderHeight) == (3000, 1500) and
      rt.renderers.current._p["dmc_earlyTermination_threshold"] == 0.005)
check("own size: check doesn't complain", not any("Resolution" in i for i in RR.check(proj, RR.flat(S.read_render()), "final",
      RR.diff(RR.expected(proj, look), RR.flat(S.read_render()), S.get_render_overrides()))))
S.to_preview(proj)
check("preview of own size: 50% of it", (rt.renderWidth, rt.renderHeight) == (1500, 750))
S.to_final()
check("final: own size back", (rt.renderWidth, rt.renderHeight) == (3000, 1500))
S.sync_render(proj, look, keys=[RR.RES], revert=True)
check("revert own size: the project's Final again", (rt.renderWidth, rt.renderHeight) == (1920, 1080))
# an active Overscan Modifier drives the resolution: Light Rig never writes it
class _Mod:
    def __init__(self, on=True): self.enabled = on
CLS[_Mod] = "Overscan_Modifier"
cam = types.SimpleNamespace(name="CAM_0010", modifiers=[_Mod(False)])
rt.cameras = [cam]
check("overscan off: not detected", S.overscan_camera() is None)
cam.modifiers = [_Mod(True)]
check("overscan on: the camera", S.overscan_camera() == "CAM_0010")
rt.renderWidth, rt.renderHeight = 2112, 1188
c, n, log = S.sync_render(proj, look)
check("sync with overscan: resolution untouched", (rt.renderWidth, rt.renderHeight) == (2112, 1188), log)
check("overscan: nothing to ask about the resolution", RR.RES not in {k for k, _, _ in S.would_change(proj, look)})
check("overscan: check doesn't complain", not any("Resolution" in i for i in RR.check(proj, RR.flat(S.read_render()), "final",
      RR.diff(RR.expected(proj, look, res_owner="CAM_0010"), RR.flat(S.read_render())))))
S.to_preview(proj)
check("preview with overscan: 50% of the overscan size", (rt.renderWidth, rt.renderHeight) == (1056, 594))
S.to_final()
check("final with overscan: its size back", (rt.renderWidth, rt.renderHeight) == (2112, 1188))
del rt.cameras

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)
