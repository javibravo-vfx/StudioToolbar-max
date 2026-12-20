"""
Offline test of Lookdev Rig · Shading (tools/lookdev/studio_lookdev_max/shading.py + shared studio_shading/rig.py)
with a fake pymxs: objects with materials (V-Ray with maps, a Multi/Sub), user props, a .mat library.

    python dev/test_shading.py <path to the shared folder>
"""

import contextlib
import copy
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SHARED = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "..", "shared"))
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond:
        fails.append(name)


# ── fake runtime ─────────────────────────────────────────────────────────────
class Name(str):
    def __new__(cls, s): return str.__new__(cls, str(s).lstrip("#"))


class Color:
    def __init__(self, r, g, b): self.r, self.g, self.b = r, g, b


class Point3:
    def __init__(self, x, y, z): self.x, self.y, self.z = x, y, z


class Array(list):
    pass


class Cls:
    def __init__(self, name): self.name = name
    def __str__(self): return self.name
    def __eq__(self, o): return isinstance(o, Cls) and o.name == self.name
    def __hash__(self): return hash(self.name)


MATERIAL, TEXMAP, GEOM, SHAPE, OTHER = Cls("material"), Cls("textureMap"), Cls("GeometryClass"), Cls("shape"), Cls("x")


class Obj:
    CLASS, SUPER = "Obj", OTHER
    def __init__(self, **p):
        self.__dict__["_p"] = dict(self.DEFAULTS) if hasattr(self, "DEFAULTS") else {}
        self.__dict__["_p"].update(p)
        self.__dict__.setdefault("name", p.get("name", self.CLASS))
    def __setattr__(self, k, v):
        if k == "name": self.__dict__["name"] = v
        else: self._p[k] = v
    def __getattr__(self, k):
        if k in self.__dict__.get("_p", {}): return self._p[k]
        raise AttributeError(k)


class VRayMtl(Obj):
    CLASS, SUPER = "VRayMtl", MATERIAL
    DEFAULTS = {"diffuse": None, "reflection": None, "reflection_glossiness": 1.0, "texmap_diffuse": None,
                "texmap_bump": None, "texmap_bump_multiplier": 30.0}
    def __init__(self, name, **p):
        super().__init__(**p)
        if self._p["diffuse"] is None: self._p["diffuse"] = Color(128, 128, 128)
        if self._p["reflection"] is None: self._p["reflection"] = Color(0, 0, 0)
        self.__dict__["name"] = name


class Bitmaptexture(Obj):
    CLASS, SUPER = "Bitmaptexture", TEXMAP
    DEFAULTS = {"fileName": "", "bitmap": "<bitmap>"}
    def __init__(self, fileName="", **p):
        super().__init__(fileName=fileName, **p); self.__dict__["name"] = "Map"


class Multimaterial(Obj):
    CLASS, SUPER = "Multimaterial", MATERIAL
    def __init__(self, name, mats):
        super().__init__(materialList=Array(mats), materialIDList=Array(range(1, len(mats) + 1)))
        self.__dict__["name"] = name


class XRef_Material(Obj):
    CLASS, SUPER = "XRef_Material", MATERIAL
    def __init__(self, src, file="T:/VFX-ERSO/assets/amb/amb_model_v012.max"):
        super().__init__(srcFileName=file, srcItemName=src.name, overrideMaterial=None)
        self.__dict__["name"] = src.name; self.__dict__["_src"] = src
    def GetSourceMaterial(self, nested=True): return self._src


class Node:
    def __init__(self, name, material=None):
        self.name, self.material, self.props = name, material, {}


_CLASSES = {VRayMtl: "VRayMtl", Bitmaptexture: "Bitmaptexture", Multimaterial: "Multimaterial"}


def classOf(v):
    for t in (Color, Point3, Name, Array):
        if isinstance(v, t): return t
    if isinstance(v, Obj): return Cls(v.CLASS)
    if isinstance(v, Node): return Cls("Editable_Poly")
    return Cls(type(v).__name__)


def superClassOf(v):
    if isinstance(v, Obj): return v.SUPER
    if isinstance(v, Node): return GEOM
    return OTHER


MATLIBS = {}


class FileProps:
    def __init__(self): self.d = {}
    def findProperty(self, kind, key): return list(self.d).index(key) + 1 if key in self.d else 0
    def getPropertyValue(self, kind, i): return list(self.d.values())[i - 1]
    def addProperty(self, kind, key, value): self.d[key] = value


def set_prop(o, p, v):
    if p not in o._p: raise RuntimeError("Unknown property: %s" % p)
    o._p[p] = v


def replace_instances(old, new):
    for n in rt.objects:
        if n.material is old: n.material = new


def save_lib(lib, path):
    MATLIBS[path] = copy.deepcopy(list(lib)); open(path, "w").write("mat"); return True


rt = types.SimpleNamespace(
    material=MATERIAL, textureMap=TEXMAP, GeometryClass=GEOM, shape=SHAPE, undefined=None,
    Color=Color, Point3=Point3, Name=Name, Array=Array,
    classOf=classOf, superClassOf=superClassOf,
    getPropNames=lambda o: [Name(k) for k in o._p],
    getProperty=lambda o, p: getattr(o, p) if isinstance(o, Node) else o._p[p], setProperty=set_prop,
    getUserProp=lambda n, k: n.props.get(k), setUserProp=lambda n, k, v: n.props.__setitem__(k, v),
    getUserPropBuffer=lambda n: "\r\n".join("%s=%s" % kv for kv in n.props.items()),
    setUserPropBuffer=lambda n, b: (n.props.clear(), n.props.update(
        dict(l.split("=", 1) for l in b.split("\r\n") if "=" in l))),
    append=lambda a, x: a.append(x), objects=[], sceneMaterials=[],
    materialLibrary=lambda: Array(), saveTempMaterialLibrary=save_lib,
    loadTempMaterialLibrary=lambda p: Array(copy.deepcopy(MATLIBS[p])),
    replaceInstances=replace_instances, fileProperties=FileProps(), maxFileName="ERSO_5027_0200_WAN_shaders_v001.max",
    select=lambda nodes: setattr(rt, "selection", list(nodes)), clearSelection=lambda: setattr(rt, "selection", []),
    selection=[])
EDITED = []


class _View:
    def GetNodeByRef(self, m): return None
    def CreateNode(self, m, pos): EDITED.append(("slate", m.name))


rt.MatEditor = types.SimpleNamespace(mode=Name("advanced"), Open=lambda: EDITED.append(("compact-open", None)))
rt.sme = types.SimpleNamespace(Open=lambda: None, activeView=1, GetView=lambda i: _View(),
                               SetMtlInParamEditor=lambda m: EDITED.append(("param", m.name)))
rt.Point2 = lambda x, y: (x, y)
rt.copy = lambda m: copy.deepcopy(m)
rt.activeMeditSlot = 1
rt.setMeditMaterial = lambda slot, m: EDITED.append(("compact", m.name))
pymxs = types.ModuleType("pymxs")
pymxs.runtime = rt
pymxs.undo = lambda *a: contextlib.nullcontext()
sys.modules["pymxs"] = pymxs
sys.path.insert(0, os.path.join(SHARED, "python"))
sys.path.insert(0, os.path.join(REPO, "tools", "lookdev"))
from studio_lookdev_max import shading as S  # noqa: E402
from studio_shading import rig as R  # noqa: E402

tmp = tempfile.mkdtemp()
root = os.path.join(tmp, "VFX-ERSO", ".lookrig")


def car():
    body = VRayMtl("AMB_body_MTL", reflection_glossiness=0.85,
                   texmap_diffuse=Bitmaptexture(r"T:\VFX-ERSO\assets\amb\amb_body_BCOL.exr"))
    glass = VRayMtl("AMB_glass_MTL", reflection=Color(255, 255, 255), reflection_glossiness=1.0)
    rub = VRayMtl("AMB_rubber_MTL", diffuse=Color(20, 20, 20), reflection_glossiness=0.4)
    rim = VRayMtl("AMB_rim_MTL", reflection=Color(200, 200, 200))
    wheel = Multimaterial("AMB_wheel_MTL", [rub, rim])
    nodes = [Node("amb_body", body), Node("amb_door_L", body), Node("amb_glass", glass),
             Node("amb_wheel_FL", wheel), Node("amb_wheel_FR", wheel)]
    return nodes


# ── 1 · asset from the selection, read ──
rt.objects = car()
n = S.tag_nodes("Ambulancia 1940", rt.objects)
check("asset from the selection: 5 objects tagged", n == 5 and S.assets_in_scene() == ["Ambulancia_1940"])
objs, flat, mats = S.read_asset("Ambulancia_1940")
check("read: 5 objects, 4 materials (Multi/Sub counts once)", len(objs) == 5 and sorted(flat) ==
      ["AMB_body_MTL", "AMB_glass_MTL", "AMB_wheel_MTL"] and len(mats) == 3, sorted(flat))
bp = flat["AMB_body_MTL"]["params"]
check("material as paths: color, map ref, the map's file", bp["diffuse"] == {"color": [128, 128, 128]}
      and bp["texmap_diffuse"] == {"ref": "Bitmaptexture"} and bp["texmap_diffuse/fileName"].endswith("amb_body_BCOL.exr")
      and "texmap_diffuse/bitmap" not in bp, list(bp))
wp = flat["AMB_wheel_MTL"]["params"]
check("Multi/Sub: sub-materials by index", wp["materialList[0]"] == {"ref": "VRayMtl"} and
      wp["materialList[1]/reflection"] == {"color": [200, 200, 200]} and wp["materialIDList"] == {"array": [1, 2]}, list(wp))

# ── 2 · publish v001 (project scope) ──
ver, path, log = S.publish(root, "Ambulancia_1940", scope=R.PROJECT, shot="ERSO_5027_0200_WAN")
rig1 = R.load_rig(path)
check("v001 published: json + mat", ver == 1 and os.path.isfile(R.matlib_path(path)) and rig1["scope"] == "project"
      and len(rig1["objects"]) == 5, log)
check("found in the project scope", R.find_asset("Ambulancia_1940", {"project": root, "sequence": None})[0] == "project")

# ── 3 · another shot: the same car, older materials, one wheel without a material ──
key_scene = rt.objects
rt.objects = car()
for o_src, o in zip(key_scene, rt.objects):
    o.props = dict(o_src.props)
rt.objects[0].material.reflection_glossiness = 0.6           # body differs
rt.objects[3].material = None                                 # a wheel lost its material
rt.objects[2].material.texmap_bump = Bitmaptexture("glass_bump.exr")   # glass: an extra map → rebuild
objs, flat, _ = S.read_asset("Ambulancia_1940")
d = R.diff(rig1, objs, flat, S.get_overrides("Ambulancia_1940"))
st_o = {r["name"]: r["status"] for r in d["objects"]}
st_m = {r["name"]: r["status"] for r in d["materials"]}
check("diff objects: wheel changed (no material), rest ok", st_o["amb_wheel_FL"] == "changed" and st_o["amb_body"] == "ok", st_o)
check("diff materials: body changed (glossiness), glass needs a rebuild", st_m["AMB_body_MTL"] == "changed"
      and st_m["AMB_glass_MTL"] == "rebuild" and next(r for r in d["materials"] if r["name"] == "AMB_body_MTL")["changed"]
      == ["reflection_glossiness"], d["materials"])
reb, wr, log = S.sync(rig1, path)
objs, flat, _ = S.read_asset("Ambulancia_1940")
d = R.diff(rig1, objs, flat, S.get_overrides("Ambulancia_1940"))
check("sync: everything in step", all(r["status"] == "ok" for r in d["objects"] + d["materials"]), d)
check("sync: glass brought from the .mat, body value set, wheel assigned", reb == 1 and
      rt.objects[0].material.reflection_glossiness == 0.85 and rt.objects[3].material is rt.objects[4].material, log)

# ── 4 · shot overrides: more dirt on the body, another material on the door ──
rt.objects[0].material.reflection_glossiness = 0.5
dirt = VRayMtl("AMB_body_dirty_MTL", reflection_glossiness=0.3)
rt.objects[1].material = dirt
objs, flat, _ = S.read_asset("Ambulancia_1940")
d = R.diff(rig1, objs, flat, S.get_overrides("Ambulancia_1940"))
S.keep_overrides("Ambulancia_1940", d)
ovr = S.get_overrides("Ambulancia_1940")
check("keep: door's material + body glossiness are this shot's", len(ovr["assign"]) == 1 and
      ovr["mats"] == {"AMB_body_MTL": ["reflection_glossiness"]}, ovr)
S.sync(rig1, path)
check("sync keeps the overrides", rt.objects[0].material.reflection_glossiness == 0.5 and rt.objects[1].material is dirt)
sf = os.path.join(tmp, "shot", "lookrig", "Ambulancia_1940_shot.json")
p, data = S.save_shot(sf, rig1, "Ambulancia_1940", shot="ERSO_5027_0300_WAN")
check("shot file: overrides with their values", data["values"] == {"AMB_body_MTL": {"reflection_glossiness": 0.5}}
      and list(data["assign"].values()) == ["AMB_body_dirty_MTL"], data)
# rebuilt scene: overrides come back from the shot file
rt.fileProperties.d.clear()
rt.objects[0].material.reflection_glossiness = 0.85
rt.objects[1].material = rt.objects[0].material
rt.sceneMaterials = [dirt]
S.sync(rig1, path, shot=R.load_shot_setup(sf))
check("rebuilt scene: overrides back from the shot file", rt.objects[0].material.reflection_glossiness == 0.5
      and rt.objects[1].material is dirt and S.get_overrides("Ambulancia_1940")["mats"] == {"AMB_body_MTL": ["reflection_glossiness"]})
# revert the body material
S.sync(rig1, path, materials=["AMB_body_MTL"], revert=True)
check("revert the body: glossiness back, the door keeps its own", rt.objects[0].material.reflection_glossiness == 0.85
      and rt.objects[1].material is dirt)

# ── 5 · v002 from the key shot, Update changes ──
rt.objects = key_scene
key_scene[2].material.reflection_glossiness = 0.95
key_scene.append(Node("amb_light_bar", VRayMtl("AMB_lightbar_MTL")))
S.tag_nodes("Ambulancia_1940", [key_scene[-1]])
ver2, path2, _ = S.publish(root, "Ambulancia_1940", scope=R.PROJECT)
rig2 = R.load_rig(path2)
ch = R.rig_changes(rig1, rig2)
kinds = {(c["kind"], c["status"], c["name"]) for c in ch}
check("v002 changes: glass value, new material, new object", ("material", "changed", "AMB_glass_MTL") in kinds and
      ("material", "added", "AMB_lightbar_MTL") in kinds and ("object", "added", "amb_light_bar") in kinds, kinds)

# a shot publishes only the dirty body material (piece)
rt.objects = car()
for o_src, o in zip(key_scene, rt.objects):
    o.props = dict(o_src.props)
rt.objects[0].material.reflection_glossiness = 0.33
ver3, path3, log = S.publish_piece(root, path2, "Ambulancia_1940", materials=["AMB_body_MTL"], shot="ERSO_5027_0300_WAN")
rig3 = R.load_rig(path3)
check("piece: v003 with the body from this shot, the rest from v002", ver3 == 3 and
      rig3["materials"]["AMB_body_MTL"]["params"]["reflection_glossiness"] == 0.33 and
      rig3["materials"]["AMB_glass_MTL"]["params"]["reflection_glossiness"] == 0.95 and len(rig3["objects"]) == 6
      and "AMB_lightbar_MTL" in [m.name for m in MATLIBS[R.matlib_path(path3)]], log)

# ── 6 · scope: move to a sequence ──
seq_root = os.path.join(tmp, "VFX-ERSO", "107", "ERSO_5027_0000_WAN", "3D", "5_shaders", "3_publish", "lookrig")
R.move_asset("Ambulancia_1940", root, seq_root)
check("moved to the sequence: versions + .mat there", R.find_asset("Ambulancia_1940", {"project": root, "sequence": seq_root})
      == ("sequence", seq_root) and os.path.isfile(R.matlib_path(R.version_path(seq_root, "Ambulancia_1940", 2))))
check("all assets: listed with their scope", R.all_assets({"project": root, "sequence": seq_root}) == [("Ambulancia_1940", "sequence")])

# ── materials ↔ objects, Material Editor ──
rt.objects = key_scene
check("objects with a material", [o.name for o in S.nodes_with_material("Ambulancia_1940", ["AMB_wheel_MTL"])] ==
      ["amb_wheel_FL", "amb_wheel_FR"])
S.select_material_objects("Ambulancia_1940", ["AMB_body_MTL"])
check("select a material's objects", [o.name for o in rt.selection] == ["amb_body", "amb_door_L"])
check("selected ids of the asset", len(S.selected_ids("Ambulancia_1940")) == 2)
EDITED.clear(); S.edit_material("Ambulancia_1940", "AMB_glass_MTL")
check("Slate: node in the active view + parameter editor", ("slate", "AMB_glass_MTL") in EDITED and ("param", "AMB_glass_MTL") in EDITED, EDITED)
rt.MatEditor.mode = Name("basic"); EDITED.clear(); S.edit_material("Ambulancia_1940", "AMB_glass_MTL")
check("Compact: active slot + open", ("compact", "AMB_glass_MTL") in EDITED and ("compact-open", None) in EDITED, EDITED)
rt.MatEditor.mode = Name("advanced")

# ── XRef materials → local ──
xs = car()
for o_src, o in zip(key_scene, xs):
    o.props = dict(o_src.props)
src_body = xs[0].material
xb = XRef_Material(src_body)
xs[0].material = xb; xs[1].material = xb                          # body + door: one XRef material
xs[3].material.materialList[0] = XRef_Material(xs[3].material.materialList[0])   # a wheel's rubber: XRef inside the Multi
rt.objects = xs
xr = S.xref_materials("Ambulancia_1940")
check("XRef materials found (incl. inside a Multi/Sub)", sorted({m for _, m in xr}) == ["AMB_body_MTL", "AMB_wheel_MTL"]
      and len(xr) == 4, xr)
n, log = S.make_local("Ambulancia_1940")
check("made local: 2 copies, instances kept, names kept", n == 2 and xs[0].material is xs[1].material
      and xs[0].material.CLASS == "VRayMtl" and xs[0].material.name == "AMB_body_MTL"
      and xs[3].material.materialList[0].CLASS == "VRayMtl" and S.xref_materials("Ambulancia_1940") == [], log)
check("its values are the source's", xs[0].material.reflection_glossiness == src_body.reflection_glossiness)
# the source in the XRef file has another name, and Max's copy renames it: the local copy keeps this scene's name
ys = car()
for o_src, o in zip(key_scene, ys):
    o.props = dict(o_src.props)
other = VRayMtl("Material #25", reflection_glossiness=0.42)
xg = XRef_Material(other); xg.__dict__["name"] = "AMB_glass_MTL"
ys[2].material = xg
rt.objects = ys
_copy0 = rt.copy
rt.copy = lambda m: (lambda c: (c.__dict__.__setitem__("name", m.name + "001"), c)[1])(copy.deepcopy(m))
S.make_local("Ambulancia_1940")
rt.copy = _copy0
check("local copy keeps the name this scene shows", ys[2].material.name == "AMB_glass_MTL" and ys[2].material.CLASS == "VRayMtl"
      and ys[2].material.reflection_glossiness == 0.42, ys[2].material.name)
rt.objects = key_scene

# ── 7 · untag ──
S.untag_nodes(S.asset_nodes("Ambulancia_1940"))
check("untag: no asset left in the scene", S.assets_in_scene() == [])

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failed %s" % (len(fails), fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)
