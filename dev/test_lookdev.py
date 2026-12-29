"""
Offline test of the Lookdev Rig (tools/lookdev/studio_lookdev_max) with a fake pymxs.

    python dev/test_lookdev.py <path to the shared folder>

e.g. python dev/test_lookdev.py "T:\\.studio-toolbar\\shared"

The fake runtime models just enough of 3ds Max (nodes, materials, user props, layers,
bounding boxes, the clay store) to run build / clay / remove end to end with the V-Ray
and Arnold adapters. It checks the rig logic, not how the engines render.
"""

import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SHARED = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "..", "shared"))
os.environ["STUDIO_TOOLBAR_ROOT"] = os.path.dirname(SHARED)

fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond:
        fails.append(name)


# ── fake runtime ────────────────────────────────────────────────────────────
class _Undef:
    def __repr__(self): return "undefined"


UNDEF = _Undef()


class Point3:
    def __init__(self, x, y, z): self.x, self.y, self.z = float(x), float(y), float(z)


class Matrix3:
    def __init__(self, *rows):
        if len(rows) == 1:
            rows = (Point3(1, 0, 0), Point3(0, 1, 0), Point3(0, 0, 1), Point3(0, 0, 0))
        self.row1, self.row2, self.row3, self.row4 = rows


class Color:
    def __init__(self, r, g, b): self.r, self.g, self.b = r, g, b


class MaxObj:
    """Material / texture with a fixed property list (anything else 'does not exist')."""
    PROPS = ()

    def __init__(self, **kw):
        self.name = ""
        for k, v in kw.items(): setattr(self, k, v)


def _mtl_class(cls_name, props):
    return type(cls_name, (MaxObj,), {"PROPS": tuple(props)})


SCENE = []
GEO, CAM, LIGHT, HELPER = "GeometryClass", "camera", "light", "helper"


class Node:
    SUPER = GEO

    def __init__(self, **kw):
        self.name, self.parent, self.material = "", None, UNDEF
        self.castShadows = self.receiveShadows = True
        self.isHidden = False
        self.transform = Matrix3(1)
        self.userprops = {}
        self.bbox = ((0, 0, 0), (0, 0, 0))
        for k, v in kw.items(): setattr(self, k, v)
        SCENE.append(self)

    @property
    def position(self): return self.transform.row4

    @position.setter
    def position(self, p): self.transform.row4 = p


def _node_class(cls_name, sup, extra=()):
    return type(cls_name, (Node,), {"SUPER": sup, "PROPS": tuple(extra)})


rt = types.SimpleNamespace()
rt.undefined = UNDEF
rt.Point3, rt.Matrix3, rt.Color = Point3, Matrix3, Color
rt.GeometryClass, rt.camera = GEO, CAM
rt.Dummy = _node_class("Dummy", HELPER, ("boxsize",))
rt.Freecamera = _node_class("Freecamera", CAM, ("fov", "fovType"))
rt.Physcam = _node_class("Physical", CAM, ("fov",))
rt.Sphere = _node_class("Sphere", GEO, ("radius", "segs"))
rt.Plane = _node_class("Plane", GEO, ("width", "length", "widthsegs", "lengthsegs"))
rt.Box = _node_class("Box", GEO)
rt.VRayLight = _node_class("VRayLight", LIGHT, ("type", "dome_spherical", "texmap", "texmap_on",
                                                "multiplier", "invisible", "texmap_locktolight",
                                                "affect_diffuse", "affect_specular",
                                                "affect_reflections"))
rt.Arnold_Light = _node_class("Arnold_Light", LIGHT, ("shapeType", "texmap", "texmapOn",
                                                      "useColor", "intensity", "exposure", "camera",
                                                      "diffuse", "specular", "sss", "indirect",
                                                      "volume", "transmission"))
rt.VRayBitmap = _mtl_class("VRayBitmap", ("HDRIMapName", "mapType", "horizontalRotation"))
rt.VRayMtl = _mtl_class("VRayMtl", ("diffuse", "reflection", "reflection_glossiness",
                                    "reflection_fresnel", "reflection_metalness", "diffuse_roughness"))
rt.VRayMtlWrapper = _mtl_class("VRayMtlWrapper", ("baseMtl", "matte_surface", "alpha_contribution",
                                                  "matte_shadows", "matte_shadowsAffectAlpha", "generateGI"))
rt.ai_standard_surface = _mtl_class("ai_standard_surface", ("base", "base_color", "metalness", "specular",
                                                            "specular_color", "specular_roughness",
                                                            "diffuse_roughness"))
rt.ai_image = _mtl_class("ai_image", ("filename",))
rt.ai_shadow_matte = _mtl_class("ai_shadow_matte", ("shadow_opacity",))
rt.LKD_ClayStoreCA = "LKD_ClayStoreCA"

rt.renderWidth, rt.renderHeight, rt.renderPixelAspect = 1920, 1080, 1.0
rt.backgroundColor = Color(10, 20, 30)
rt.useEnvironmentMap = True
rt.selection = []
rt.objects = SCENE
VIEW = {"cam": None}


class _Renderer: pass


def _renderer(name): r = _Renderer(); r.cls = name; return r


rt.renderers = types.SimpleNamespace(current=_renderer("V_Ray_7__update_1"))
rt.classOf = lambda o: getattr(o, "cls", type(o).__name__)
rt.superClassOf = lambda n: n.SUPER
rt.isProperty = lambda o, p: p in getattr(o, "PROPS", ())
rt.setProperty = setattr
rt.getProperty = getattr
rt.getPropNames = lambda o: list(getattr(o, "PROPS", ()))
rt.isValidNode = lambda n: isinstance(n, Node) and n in SCENE
rt.delete = lambda n: SCENE.remove(n)
rt.setUserProp = lambda n, k, v: n.userprops.__setitem__(k, v)
rt.getUserProp = lambda n, k: n.userprops.get(k, UNDEF)
rt.getNodeByName = lambda name: next((n for n in SCENE if n.name == name), UNDEF)
rt.nodeGetBoundingBox = lambda n, m: (Point3(*n.bbox[0]), Point3(*n.bbox[1]))
rt.redrawViews = lambda: None
rt.getViewFOV = lambda: VIEW["cam"].fov
rt.viewport = types.SimpleNamespace(setCamera=lambda c: VIEW.__setitem__("cam", c))
EXECUTED = []
rt.execute = lambda code: EXECUTED.append(code)


class _Layer:
    PROPS = ("isFrozen", "showFrozenInGray", "current")

    def __init__(self):
        self.nodes, self.isFrozen, self.showFrozenInGray, self.current = [], False, True, False

    def addNode(self, n): self.nodes.append(n)


LAYERS = {"0": _Layer()}


def _del_layer(name):
    lyr = LAYERS.get(name)
    if lyr is None or lyr.current or any(n in SCENE for n in lyr.nodes):
        return False
    del LAYERS[name]
    return True


rt.LayerManager = types.SimpleNamespace(
    getLayerFromName=lambda n: LAYERS.get(n, UNDEF),
    newLayerFromName=lambda n: LAYERS.setdefault(n, _Layer()),
    getLayer=lambda i: LAYERS["0"],
    deleteLayerByName=_del_layer)
rt.custAttributes = types.SimpleNamespace()


def _set_assets(store, arr): store.assets = list(arr); return len(arr)


def _clay_apply(store, clay):
    if store.clayNodes: return 0
    n = 0
    for a in store.assets:
        if not rt.isValidNode(a): continue
        had = a.material is not UNDEF
        store.clayNodes.append(a); store.clayHad.append(had)
        store.clayMtls.append(a.material if had else clay)
        a.material = clay; n += 1
    return n


def _clay_restore(store):
    n = 0
    for a, had, m in zip(store.clayNodes, store.clayHad, store.clayMtls):
        if rt.isValidNode(a):
            a.material = m if had else UNDEF; n += 1
    store.clayNodes, store.clayMtls, store.clayHad = [], [], []
    return n


rt.LKD_setAssets, rt.LKD_clayApply, rt.LKD_clayRestore = _set_assets, _clay_apply, _clay_restore


# Custom attribute tabs: MAXScript arrays expose .count
class _Tab(list):
    @property
    def count(self): return len(self)


rt.custAttributes.add = lambda node, ca: node.__dict__.update(
    assets=_Tab(), clayNodes=_Tab(), clayMtls=_Tab(), clayHad=_Tab())
_orig_apply, _orig_restore = _clay_apply, _clay_restore


def _apply(store, clay):
    n = _orig_apply(store, clay); store.clayNodes = _Tab(store.clayNodes); return n


def _restore(store):
    n = _orig_restore(store); store.clayNodes = _Tab(); return n


rt.LKD_clayApply, rt.LKD_clayRestore = _apply, _restore


class _Undo:
    def __init__(self, *a): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False


pymxs = types.ModuleType("pymxs")
pymxs.runtime = rt
pymxs.undo = _Undo
pymxs.animate = _Undo          # with pymxs.animate(False) / pymxs.attime(t): no keys in the fake
pymxs.attime = _Undo
rt.animationRange = types.SimpleNamespace(start=1001, end=1240)
sys.modules["pymxs"] = pymxs

sys.path.insert(0, os.path.join(REPO, "tools", "lookdev"))
sys.path.insert(0, os.path.join(SHARED, "python"))

# ── HDRI library in a temp folder ────────────────────────────────────────────
import tempfile, json  # noqa: E401,E402
tmp = tempfile.mkdtemp()
os.environ["STUDIO_LOOKDEV_DIR"] = os.path.join(tmp, "lookdev")
import shutil  # noqa: E402
shutil.copytree(os.path.join(SHARED, "lookdev"), os.environ["STUDIO_LOOKDEV_DIR"])
hdri_dir = os.path.join(os.environ["STUDIO_LOOKDEV_DIR"], "hdri")
open(os.path.join(hdri_dir, "studio_a.exr"), "wb").close()
json.dump({"rotation_offset_deg": 45, "intensity": 2.0}, open(os.path.join(hdri_dir, "studio_a.json"), "w"))
open(os.path.join(hdri_dir, "exterior_b.hdr"), "wb").close()
json.dump({"rotation_offset_deg": -30, "intensity": 0.5, "tags": ["sun"]},
          open(os.path.join(hdri_dir, "exterior_b.json"), "w"))

from studio_lookdev_max import builder  # noqa: E402
from studio_lookdev import core  # noqa: E402

# ── scene ────────────────────────────────────────────────────────────────────
asset = rt.Box(name="chair_geo", bbox=((-50, -40, 0), (50, 40, 120)))
asset_mtl = rt.VRayMtl(name="chair_mtl")
asset.material = asset_mtl
legs = rt.Box(name="chair_legs", bbox=((-50, -40, 0), (50, 40, 10)))   # no material
rt.selection = [asset, legs]

# 1. automatic camera, V-Ray
rig = builder.build("studio_a")
names = {n.name for n in SCENE}
check("build: root, cam, dome, store, shadow catcher",
      {"LKD_root", "LKD_cam", "LKD_dome", "LKD_store", "LKD_shadow_catcher"} <= names, sorted(names)[:8])
check("build: chrome, grey, chart + 24 patches",
      {"LKD_chrome", "LKD_grey18", "LKD_chart_board"} <= names
      and sum(1 for n in names if n.startswith("LKD_chart_")) == 25)
check("build: no warnings / missing props", not rig["warnings"] and not rig["log"], rig["log"][:3])
dome = rt.getNodeByName("LKD_dome")
check("dome: V-Ray dome with HDRI", dome.type == 1 and dome.texmap.HDRIMapName.endswith("studio_a.exr"))
check("dome: sidecar intensity", dome.multiplier == 2.0)
check("dome: V-Ray texture locked to icon (rotates with the node)", dome.texmap_locktolight is True)
ground = rt.getNodeByName("LKD_shadow_catcher")
check("ground: at the asset base", abs(ground.position.z - 0.0) < 1e-6, ground.position.z)
check("ground: V-Ray matte wrapper, no shadow cast",
      type(ground.material).__name__ == "VRayMtlWrapper" and ground.material.matte_surface
      and ground.material.alpha_contribution == -1.0 and not ground.castShadows)
check("ground: orbits with the rig", ground.parent is rt.getNodeByName("LKD_root"))
spin = rt.getNodeByName("LKD_hdri_spin")
check("dome under the HDRI spin pivot", dome.parent is spin and spin.parent is rt.getNodeByName("LKD_root"))
check("turntable spins the pivot, not the dome",
      any('spin.rotation.controller.Z_Rotation = -360.0' in c for c in EXECUTED)
      and not any('dome.rotation' in c for c in EXECUTED if 'with animate' in c))
check("refs parented to the camera",
      all(rt.getNodeByName(n).parent is rt.getNodeByName("LKD_cam")
          for n in ("LKD_chrome", "LKD_grey18", "LKD_chart_board")))
store = rt.getNodeByName("LKD_store")
check("store: hidden, remembers the asset", store.isHidden and list(store.assets) == [asset, legs])
check("turntable keyed with HDRI offset", any("Z_Rotation = 45.0" in c for c in EXECUTED))
check("asset untouched (material)", asset.material is asset_mtl)
check("rig on layer LOOKDEV_RIG", len(LAYERS["LOOKDEV_RIG"].nodes) == len(rig["nodes"]))
check("layer frozen, shown in colour", LAYERS["LOOKDEV_RIG"].isFrozen
      and all(getattr(n, "showFrozenInGray", True) is False for n in rig["nodes"]))

# 1b. live HDRI controls
st = builder.hdri_state()
check("live: state after build", st and st["hdri"] == "studio_a" and st["rotation"] == 45
      and st["exposure"] == 0 and st["bg_visible"], st)
EXECUTED.clear()
builder.set_rotation(90)
check("live: rotation on the dome, no rebuild",
      any('"LKD_dome").rotation.controller.Z_Rotation = 90.0' in c for c in EXECUTED)
      and builder.hdri_state()["rotation"] == 90 and rt.getNodeByName("LKD_dome") is dome)
builder.set_exposure(1.0)
check("live: +1 EV doubles intensity", abs(dome.multiplier - 4.0) < 1e-9, dome.multiplier)
builder.set_background_visible(False)
check("live: background off -> V-Ray dome invisible", dome.invisible is True
      and builder.hdri_state()["bg_visible"] is False)
builder.set_background_visible(True)
h = builder.set_hdri("exterior_b")
check("live: swap HDRI keeps the dome node", rt.getNodeByName("LKD_dome") is dome
      and dome.texmap.HDRIMapName.endswith("exterior_b.hdr"))
st = builder.hdri_state()
check("live: swap resets to the new sidecar", st["rotation"] == -30 and st["exposure"] == 0
      and abs(dome.multiplier - 0.5) < 1e-9, (st, dome.multiplier))
check("live: asset tag follows the swap", asset.userprops[core.USER_PROP_HDRI] == "exterior_b")
builder.set_rotation(12.5)
builder.set_exposure(-1.0)
saved = builder.save_hdri_defaults()
side = json.load(open(os.path.join(hdri_dir, "exterior_b.json")))
check("save default: sidecar rotation + intensity, other fields kept",
      side["rotation_offset_deg"] == 12.5 and abs(side["intensity"] - 0.25) < 1e-9
      and side["tags"] == ["sun"], side)
check("save default: EV folded (light unchanged)", builder.hdri_state()["exposure"] == 0
      and abs(dome.multiplier - 0.25) < 1e-9)
builder.set_hdri("studio_a")

# 1c. references: toggle, corner, chart swap — live, rig kept
cam = rt.getNodeByName("LKD_cam")
root_before = rt.getNodeByName("LKD_root")


def _cam_local(n):
    """Position of n in camera space (x right, y up)."""
    d = [n.transform.row4.x - cam.transform.row4.x, n.transform.row4.y - cam.transform.row4.y,
         n.transform.row4.z - cam.transform.row4.z]
    ax = cam.transform.row1; ay = cam.transform.row2
    return (d[0] * ax.x + d[1] * ax.y + d[2] * ax.z, d[0] * ay.x + d[1] * ay.y + d[2] * ay.z)


chrome_x0 = _cam_local(rt.getNodeByName("LKD_chrome"))[0]
r = builder.update_refs(items=["chrome", "colorchecker"])
check("refs: grey removed, rest of the rig kept",
      rt.getNodeByName("LKD_grey18") is UNDEF and rt.getNodeByName("LKD_root") is root_before
      and rt.getNodeByName("LKD_chart_board") is not UNDEF)
check("refs: chart packs into the freed slot",
      _cam_local(rt.getNodeByName("LKD_chart_board"))[0] > 0
      and abs(_cam_local(rt.getNodeByName("LKD_chrome"))[0] - chrome_x0) < 1e-6)
builder.update_refs(corner="top_left")
cx, cy = _cam_local(rt.getNodeByName("LKD_chrome"))
check("refs: top-left corner", cx < 0 and cy > 0, (cx, cy))
check("refs: state remembered", builder.refs_state() == {"items": ["chrome", "colorchecker"],
                                                         "corner": "top_left",
                                                         "chart": "colorchecker24", "size": "small"},
      builder.refs_state())
shutil.copy(os.path.join(os.environ["STUDIO_LOOKDEV_DIR"], "reference", "_TEMPLATE_chart.json"),
            os.path.join(os.environ["STUDIO_LOOKDEV_DIR"], "reference", "test_chart6.json"))
check("charts: listed from reference/", "test_chart6" in core.list_charts()
      and "_TEMPLATE_chart" not in core.list_charts())
builder.update_refs(chart="test_chart6")
patches = [n for n in SCENE if n.name.startswith("LKD_chart_") and n.name != "LKD_chart_board"]
board = rt.getNodeByName("LKD_chart_board")
check("charts: swap to a 3x2 chart (6 patches, 1.5:1 board)", len(patches) == 6
      and abs(board.width / board.length - 1.5) < 1e-6, (len(patches), board.width / board.length))
r_small = rt.getNodeByName("LKD_chrome").radius
h_small = rt.getNodeByName("LKD_chart_board").length
builder.update_refs(size="large")
check("refs size: large = 2x balls and chart", abs(rt.getNodeByName("LKD_chrome").radius - 2 * r_small) < 1e-6
      and abs(rt.getNodeByName("LKD_chart_board").length - 2 * h_small) < 1e-6
      and builder.refs_state()["size"] == "large")
builder.update_refs(size="medium")
check("refs size: medium = 1.5x, chart swap kept", abs(rt.getNodeByName("LKD_chrome").radius - 1.5 * r_small) < 1e-6
      and builder.refs_state()["chart"] == "test_chart6")
builder.update_refs(size="small")
check("refs size: back to small", abs(rt.getNodeByName("LKD_chrome").radius - r_small) < 1e-6)
builder.update_refs(items=[], corner="bottom_right", chart="colorchecker24")
check("refs: all off", not any(n.name in ("LKD_chrome", "LKD_grey18", "LKD_chart_board") for n in SCENE))
builder.update_refs(items=["chrome", "grey18", "colorchecker"])
check("refs: all back (24 patches)", sum(1 for n in SCENE if n.name.startswith("LKD_chart_")) == 25)

# 1d. background colour when the dome is hidden
builder.set_background_visible(False, color=(0.5, 0.25, 0.0))
check("bg colour: scene background set, env map off",
      abs(rt.backgroundColor.r - 127.5) < 1e-6 and rt.useEnvironmentMap is False)
builder.set_background_color((0.0, 0.0, 1.0))
check("bg colour: live change while hidden", rt.backgroundColor.b == 255.0)
builder.set_background_visible(True)
check("bg colour: scene background restored when the dome is visible again",
      rt.backgroundColor.r == 10 and rt.useEnvironmentMap is True)
builder.set_background_visible(False)
builder.remove_rig()
check("bg colour: delete rig restores the scene background",
      rt.backgroundColor.b == 30 and rt.useEnvironmentMap is True)
rig = builder.build("studio_a")
dome = rt.getNodeByName("LKD_dome")

# 1e. background modes
try:
    builder.set_background_mode("blur"); ok = False
except RuntimeError as e:
    ok = "Refresh library" in str(e)
check("bg mode: blur needs Refresh library first", ok)
os.makedirs(core.cache_dir(hdri_dir), exist_ok=True)
for n in ("studio_a", "exterior_b"):
    open(core.bg_cache_path(os.path.join(hdri_dir, n + ".exr")), "wb").close()
EXECUTED.clear()
builder.set_background_mode("blur")
bgd = rt.getNodeByName("LKD_dome_bg")
check("bg mode: blurred dome, camera only", bgd is not UNDEF and bgd.texmap.HDRIMapName.endswith("studio_a.bg.exr")
      and bgd.affect_diffuse is False and bgd.affect_reflections is False and bgd.invisible is False
      and dome.invisible is True)
check("bg mode: blurred dome follows rig (same pivot, same rotation)",
      bgd.parent is rt.getNodeByName("LKD_hdri_spin")
      and any('"LKD_dome_bg").rotation.controller.Z_Rotation = 45.0' in c for c in EXECUTED))
builder.set_rotation(60); builder.set_exposure(1.0)
check("bg mode: rotation / exposure drive both domes",
      any('"LKD_dome_bg").rotation.controller.Z_Rotation = 60.0' in c for c in EXECUTED)
      and bgd.multiplier == dome.multiplier == 4.0)
builder.set_exposure(0.0)
open(os.path.join(hdri_dir, "nobg_c.exr"), "wb").close()
builder.set_hdri("nobg_c")
check("bg mode: HDRI without blurred copy falls back to HDRI background",
      builder.hdri_state()["bg_mode"] == "hdri" and rt.getNodeByName("LKD_dome_bg") is UNDEF
      and dome.invisible is False)
os.remove(os.path.join(hdri_dir, "nobg_c.exr"))
builder.set_hdri("studio_a")
builder.set_background_mode("color", color=(0.2, 0.2, 0.2))
check("bg mode: colour removes the blurred dome",
      rt.getNodeByName("LKD_dome_bg") is UNDEF and rt.useEnvironmentMap is False)
builder.set_background_mode("hdri")
check("bg mode: back to HDRI restores the scene", rt.useEnvironmentMap is True and dome.invisible is False)
for n in ("studio_a", "exterior_b"):
    os.remove(core.bg_cache_path(os.path.join(hdri_dir, n + ".exr")))

# 2. clay
n = builder.set_clay(True)
check("clay on: both asset nodes", n == 2 and builder.clay_is_on())
check("clay on: grey material", asset.material.name == "LKD_mtl_clay" and legs.material.name == "LKD_mtl_clay")
check("clay on: refs untouched", rt.getNodeByName("LKD_chrome").material.name == "LKD_mtl_chrome")
check("clay on twice: no-op", builder.set_clay(True) == 0)
n = builder.set_clay(False)
check("clay off: original materials back", n == 2 and asset.material is asset_mtl and legs.material is UNDEF)

# 3. rebuild with clay on, then delete restores
builder.set_clay(True)
builder.build("studio_a")
check("rebuild: asset restored before rebuilding", asset.material is asset_mtl)
check("rebuild: single rig", sum(1 for n in SCENE if n.name == "LKD_root") == 1)
builder.set_clay(True)
builder.remove_rig()
check("remove_rig: materials restored", asset.material is asset_mtl and legs.material is UNDEF)
check("remove_rig: no LKD_ nodes left", not any(n.name.startswith("LKD_") for n in SCENE))
check("remove_rig: LOOKDEV_RIG layer deleted", "LOOKDEV_RIG" not in LAYERS)

# 4. selected camera -> copied framing
user_cam = rt.Physcam(name="CAM_approved", fov=30.0)
user_cam.transform = Matrix3(Point3(1, 0, 0), Point3(0, 0, 1), Point3(0, -1, 0), Point3(0, -900, 60))
rt.selection = [asset, user_cam]
rig = builder.build("studio_a", overrides={"turntable": {"enabled": False}})
cam = rt.getNodeByName("LKD_cam")
check("user cam: rig copies its FOV", abs(cam.fov - 30.0) < 1e-6, cam.fov)
check("user cam: rig copies its position", abs(cam.transform.row4.y + 900) < 1e-6)
check("user cam: original untouched", user_cam.parent is None and user_cam.fov == 30.0)
check("user cam: reported", rig["camera_source"] == "CAM_approved")
f = rig["frame"]
check("user cam: distance to asset along view", abs(f.distance - 900.0) < 1e-6, f.distance)
chrome = rt.getNodeByName("LKD_chrome")
dz = chrome.transform.row4.y - (-900)
check("user cam: refs in front of the lens", 0 < dz < 900, dz)
builder.remove_rig()

# 5. options off
rt.selection = [asset]
rig = builder.build("studio_a", overrides={"ground": {"shadow_catcher": False},
                                           "clay": {"enabled": True}})
check("no shadow catcher when disabled", rt.getNodeByName("LKD_shadow_catcher") is UNDEF)
check("clay from preset on build", builder.clay_is_on() and asset.material.name == "LKD_mtl_clay")
builder.remove_rig()

# 5b. camera options: orbit / height / distance / zoom, on build and live
rt.selection = [asset]
rig = builder.build("studio_a")
cam = rt.getNodeByName("LKD_cam")
auto = rig["frame"]
check("camera: default = preset framing (front, -Y)", abs(auto.position[0] - auto.target[0]) < 1e-6
      and auto.position[1] < auto.target[1] and builder.camera_state()["orbit"] == 0.0
      and builder.camera_state()["distance"] == 100.0, builder.camera_state())
d0, fov0 = auto.distance, cam.fov
builder.remove_rig()
rig = builder.build("studio_a", camera={"orbit": 90, "elevation": 30, "distance": 50, "focal": 100})
f = rig["frame"]
c = f.target
check("camera build: orbit 90 starts on +X", f.position[0] - c[0] > 0 and abs(f.position[1] - c[1]) < 1e-6,
      (f.position, c))
horiz = math.hypot(f.position[0] - c[0], f.position[1] - c[1])
check("camera build: height 30°", abs(math.degrees(math.atan2(f.position[2] - c[2], horiz)) - 30) < 1e-6)
d_auto30 = builder.camera_frame_custom(*builder._bounds([asset]), core.load_preset("turntable_default"),
                                       builder._render_aspect(), {"elevation": 30})[0].distance
check("camera build: distance 50 % of the automatic one", abs(f.distance - d_auto30 * 0.5) < 1e-6)
cam = rt.getNodeByName("LKD_cam")
check("camera build: 100 mm lens", abs(cam.fov - math.degrees(2 * math.atan(18.0 / 100))) < 1e-6, cam.fov)
check("camera build: options stored on the rig", builder.camera_state() == {
      "orbit": 90.0, "elevation": 30.0, "distance": 50.0, "focal": 100.0, "source": None},
      builder.camera_state())
EXECUTED.clear()
before = len(SCENE)
builder.set_camera(focal=35)
check("camera live: zoom changes only the FOV (camera stays)",
      abs(cam.fov - math.degrees(2 * math.atan(18.0 / 35))) < 1e-6
      and abs(cam.transform.row4.x - f.position[0]) < 1e-6 and rt.getNodeByName("LKD_cam") is cam)
check("camera live: refs re-laid, rig kept", len(SCENE) == before
      and rt.getNodeByName("LKD_chrome").parent is cam)
builder.set_camera(refs=False, orbit=0, distance=100)
check("camera live: back to the front, full distance",
      abs(cam.transform.row4.x - c[0]) < 1e-6 and cam.transform.row4.y < c[1]
      and abs(builder._prop_float(builder._store(), builder.UP_DIST, 0) - d_auto30) < 1e-6)
check("camera live: dist used by the refs follows", builder.camera_state()["distance"] == 100.0)

# 5c. dome values carried into a rebuild (Delete rig + Build keeps them)
builder.set_rotation(45 + 20)                     # studio_a default is 45
builder.set_exposure(1.5)
st = builder.hdri_state()
check("rotation default stored", st["rotation_default"] == 45 and st["rotation"] == 65)
builder.remove_rig()
rig = builder.build("studio_a", live={"rotation_delta": 20, "exposure": 1.5})
st = builder.hdri_state()
dome = rt.getNodeByName("LKD_dome")
check("rebuild: rotation and EV kept", st["rotation"] == 65 and st["exposure"] == 1.5
      and abs(dome.multiplier - 2.0 * 2 ** 1.5) < 1e-9, (st, dome.multiplier))
builder.remove_rig()
rig = builder.build("exterior_b", live={"rotation_delta": 20, "exposure": 0})
off_b = core.find_hdri("exterior_b", core.HDRI_DIR).rotation_offset   # 12.5 after "save default" above
check("rebuild on another HDRI: same turn over its own default",
      builder.hdri_state()["rotation"] == off_b + 20 and builder.hdri_state()["rotation_default"] == off_b,
      builder.hdri_state())
builder.remove_rig()

# 5d. turntable from the window: start, frames, direction — on build and live
rt.selection = [asset]
EXECUTED.clear()
rig = builder.build("studio_a", turntable={"start_frame": 1, "object_frames": 48, "hdri_frames": 0,
                                           "object_spin": "cw"})
ms = "\n".join(EXECUTED)
check("turntable build: object turn 1-49 clockwise, no HDRI turn",
      "at time 1  root.rotation.controller.Z_Rotation = 0.0" in ms
      and "at time 49 root.rotation.controller.Z_Rotation = 360.0" in ms
      and "spin.rotation.controller.Z_Rotation = 360" not in ms and "interval 1 48" in ms, ms[-600:])
check("turntable build: range and state", rig["render_range"] == (1, 48)
      and builder.turntable_state()["object_spin"] == "cw", builder.turntable_state())
EXECUTED.clear()
tt = builder.set_turntable(start_frame=1001, object_frames=0, hdri_frames=96, object_spin="ccw")
ms = "\n".join(EXECUTED)
check("turntable live: old keys removed, HDRI turn only",
      "deleteKeys n.rotation.controller[3].controller #allKeys" in ms
      and "root.rotation.controller.Z_Rotation = -360" not in ms
      and "at time 1097 spin.rotation.controller.Z_Rotation = -360.0" in ms
      and tt["render_range"] == (1001, 1096), (tt, ms[-500:]))
EXECUTED.clear()
tt = builder.set_turntable(enabled=False)
check("turntable live: off removes the keys", not tt["enabled"]
      and any("deleteKeys" in c and "with animate" not in c for c in EXECUTED))
tt = builder.set_turntable(enabled=True, object_frames=0, hdri_frames=0)
check("turntable: 0 + 0 frames keeps a 1-frame object turn", tt["object_frames"] == 1)
builder.remove_rig()

# 5e. From view: the active viewport becomes orbit / height / distance / zoom
def _view_at(eye, target, hfov_deg):
    z = builder._vnorm(builder._vsub(eye, target))
    x = builder._vnorm(builder._vcross((0, 0, 1), z))
    y = builder._vcross(z, x)
    m = Matrix3(Point3(*x), Point3(*y), Point3(*z), Point3(*eye))     # camera tm (view -> world)
    rt.viewport.getTM = lambda: ("INV", m)
    VIEW["cam"] = types.SimpleNamespace(fov=hfov_deg)


rt.inverse = lambda v: v[1] if isinstance(v, tuple) and v[0] == "INV" else ("INV", v)
rt.viewport.IsPerspView = lambda: True
rt.selection = [asset]
pre = core.load_preset("turntable_default")
auto = core.camera_frame(*builder._bounds([asset]), pre, builder._render_aspect(), up_axis="Z")
c = auto.target
d = auto.distance * 0.8
e, a = math.radians(20), math.radians(-45)
eye = (c[0] + d * math.cos(e) * math.sin(a), c[1] - d * math.cos(e) * math.cos(a), c[2] + d * math.sin(e))
_view_at(eye, c, math.degrees(2 * math.atan(18.0 / 85)))
o = builder.camera_options_from_view(pre)
check("from view: orbit, height, distance %, lens", abs(o["orbit"] + 45) < 1e-6 and abs(o["elevation"] - 20) < 1e-6
      and abs(o["distance"] - 80) < 1e-6 and abs(o["focal"] - 85) < 1e-6, o)
rig = builder.build("studio_a", camera=o)
check("from view: the rig camera lands on the view", all(abs(rig["frame"].position[i] - eye[i]) < 1e-6
                                                         for i in range(3)), (rig["frame"].position, eye))
rt.viewport.IsPerspView = lambda: False
try:
    builder.camera_options_from_view(pre)
    check("from view: refuses an ortho view", False)
except ValueError:
    check("from view: refuses an ortho view", True)
rt.viewport.IsPerspView = lambda: True
builder.remove_rig()

# 5f. render queue: HDRIs x beauty / clay, each to its own sequence, rig put back after
rt.rendOutputFilename = os.path.join(tmp, "publish", "SHOT_lighting_v003", "SHOT_lighting_v003_.exr")
rt.maxFilePath, rt.maxFileName = os.path.join(tmp, "scenes") + os.sep, "SHOT_lighting_v003.max"
check("render output: from Set Render", builder.render_output_default() == (
      os.path.join(tmp, "publish", "SHOT_lighting_v003"), "SHOT_lighting_v003", "_", ".exr"),
      builder.render_output_default())
rt.selection = [asset]
builder.build("studio_a", turntable={"start_frame": 1001, "object_frames": 120, "hdri_frames": 120})
builder.set_rotation(45 + 10)
builder.set_exposure(0.5)
RENDERS = []
_exec = rt.execute


def _exec_spy(code):
    if code.lstrip("(\n ").startswith("local c = false") or "render camera:" in code:
        RENDERS.append((code, builder.hdri_state()["hdri"], builder.hdri_state()["rotation"],
                        builder.hdri_state()["exposure"], builder.clay_is_on()))
        return False
    return _exec(code)


class _ElMgr:
    def __init__(self):
        self.els = [types.SimpleNamespace(enabled=True, elementName="VRayReflection"),
                    types.SimpleNamespace(enabled=False, elementName="VRayZDepth")]
        self.files = ["T:/old/refl_.exr", "T:/old/z_.exr"]
    def NumRenderElements(self): return len(self.els)
    def GetRenderElement(self, i): return self.els[i]
    def GetRenderElementFilename(self, i): return self.files[i]
    def SetRenderElementFilename(self, i, f): self.files[i] = f


ELMGR = _ElMgr()
rt.maxOps = types.SimpleNamespace(GetCurRenderElementMgr=lambda: ELMGR)
EL_AT_RENDER = []
_exec_spy0 = _exec_spy


def _exec_spy(code):  # noqa: F811
    if "render camera:" in code:
        EL_AT_RENDER.append(list(ELMGR.files))
    return _exec_spy0(code)


rt.execute = _exec_spy
steps = []
res = builder.render_queue(["studio_a", "exterior_b"], ("beauty", "clay"), range_mode="object",
                           progress=lambda i, n, t: steps.append((i, n, t)))
rt.execute = _exec
check("queue: 2 HDRIs x 2 passes = 4 sequences", len(RENDERS) == 4 and len(res["done"]) == 4, len(RENDERS))
check("queue: object turn frames", all("fromframe:1001 toframe:1120" in r[0] for r in RENDERS)
      and res["frames"] == (1001, 1120))
check("queue: clay only on the clay pass", [r[4] for r in RENDERS] == [False, True, False, True])
off_b = core.find_hdri("exterior_b", core.HDRI_DIR).rotation_offset
check("queue: same turn and EV on each HDRI", [r[1] for r in RENDERS] == ["studio_a"] * 2 + ["exterior_b"] * 2
      and abs(RENDERS[0][2] - 55) < 1e-6 and abs(RENDERS[2][2] - (off_b + 10)) < 1e-6
      and all(r[3] == 0.5 for r in RENDERS), [(r[1], r[2], r[3]) for r in RENDERS])
exp = os.path.join(tmp, "publish", "SHOT_lighting_v003", "SHOT_lighting_v003_exterior_b_clay",
                   "SHOT_lighting_v003_exterior_b_clay_.exr")
check("queue: one folder per HDRI and pass, Set Render naming", res["done"][3] == exp
      and os.path.isdir(os.path.dirname(exp)), res["done"][3])
st = builder.hdri_state()
check("queue: rig put back (HDRI, rotation, EV, clay)", st["hdri"] == "studio_a" and abs(st["rotation"] - 55) < 1e-6
      and st["exposure"] == 0.5 and not builder.clay_is_on(), st)
check("queue: render elements that are on go to each folder, then back",
      EL_AT_RENDER[1][0].endswith(os.path.join("SHOT_lighting_v003_studio_a_clay",
                                               "SHOT_lighting_v003_studio_a_clay_VRayReflection_.exr"))
      and EL_AT_RENDER[1][1] == "T:/old/z_.exr" and ELMGR.files == ["T:/old/refl_.exr", "T:/old/z_.exr"],
      (EL_AT_RENDER[1], ELMGR.files))
check("queue: progress reported", len(steps) == 5 and steps[-1][2] == "done", steps)
rt.execute = lambda code: True if "render camera:" in code else _exec(code)
res = builder.render_queue(["studio_a", "exterior_b"], ("beauty",), range_mode="still")
rt.execute = _exec
check("queue: a cancelled render stops the queue", res["cancelled"] and len(res["done"]) == 1
      and res["frames"] == (1001, 1001))
builder.remove_rig()

# 6. Arnold
rt.renderers.current = _renderer("Arnold")
rig = builder.build("studio_a")
dome = rt.getNodeByName("LKD_dome")
check("arnold: skydome with ai_image", dome.shapeType == 6 and dome.texmap.filename.endswith("studio_a.exr"))
check("arnold: shadow matte ground",
      type(rt.getNodeByName("LKD_shadow_catcher").material).__name__ == "ai_shadow_matte")
check("arnold: no missing props", not rig["log"], rig["log"][:3])
builder.set_background_visible(False)
check("arnold: background off -> camera visibility 0", dome.camera == 0.0)
builder.set_hdri("exterior_b")
check("arnold: swap HDRI on ai_image", dome.texmap.filename.endswith("exterior_b.hdr"))
builder.remove_rig()

# 7. stub engine
rt.renderers.current = _renderer("Redshift_Renderer")
try:
    builder.build("studio_a"); ok = False
except Exception as e:  # noqa: BLE001
    ok = "not implemented" in str(e)
check("redshift stub: clear error", ok)

# 8. library maintenance (generic part; Max image I/O needs Max)
from studio_lookdev import library  # noqa: E402
jobs = library.pending_jobs(hdri_dir)
check("library: both HDRIs need thumb + bg", len(jobs) == 2 and all(j.thumb and j.bg and not j.tx for j in jobs))
written = []


def _read(path, w, h):
    return [0.5, 0.6, 0.7] * (w * h)


def _jpg(path, data, w, h):
    assert len(data) == w * h * 3
    written.append(path); open(path, "wb").write(b"jpg")


def _exr(path, data, w, h):
    assert len(data) == w * h * 3
    written.append(path); open(path, "wb").write(b"exr")


rep_ = library.refresh(_read, _jpg, _exr, folder=hdri_dir)
check("library: 4 files into _cache", len(written) == 4 and all("_cache" in w for w in written)
      and not rep_.errors, rep_.errors)
check("library: up to date afterwards", not library.pending_jobs(hdri_dir))
hs = {h.name: h for h in core.list_hdris(hdri_dir)}
check("library: list_hdris picks cached thumb + bg",
      hs["studio_a"].thumb.endswith("studio_a.thumb.jpg") and hs["studio_a"].bg.endswith("studio_a.bg.exr"))
open(os.path.join(hdri_dir, "studio_a.jpg"), "wb").close()
check("library: hand-made thumbnail wins and is never regenerated",
      core.find_hdri("studio_a", hdri_dir).thumb.endswith(os.sep + "studio_a.jpg")
      and not any(j.thumb for j in library.pending_jobs(hdri_dir, force=True) if j.hdri.name == "studio_a"))
check("library: cache files are not listed as HDRIs", len(core.list_hdris(hdri_dir)) == 2)
tm = library.tonemap_srgb8([0.18, 0.18, 0.18] * 4)
check("library: tonemap grey stays neutral", tm[0] == tm[1] == tm[2] and 60 < tm[0] < 200, tm[:3])

# 8b. another folder as library (e.g. a collection on the NAS) — never written to
check("ext library: cache on the studio drive (shared/lookdev/_library_cache)",
      core.LIBRARY_CACHE_ROOT == os.path.join(os.environ["STUDIO_LOOKDEV_DIR"], "_library_cache"))
ext = os.path.join(tmp, "nas_hdri")
for sub in ("exterior/day", "exterior/night", "studio", "_skip"):
    os.makedirs(os.path.join(ext, *sub.split("/")), exist_ok=True)
for rel in ("exterior/day/field_4k.exr", "exterior/night/street_8k.hdr", "studio/box.exr",
            "_skip/hidden.exr", "top.exr"):
    open(os.path.join(ext, *rel.split("/")), "wb").close()
before = sorted(os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs)
items = {h.name: h for h in core.list_hdris(ext)}
check("ext library: sub-folders become groups, _folders skipped",
      sorted(items) == ["exterior/day/field_4k", "exterior/night/street_8k", "studio/box", "top"]
      and items["exterior/day/field_4k"].group == "exterior/day" and items["top"].group == "",
      sorted(items))
written = []
library.refresh(_read, _jpg, _exr, folder=ext)
after = sorted(os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs)
check("ext library: previews go to the shared library cache, folder untouched",
      after == before and len(written) == 8 and all(w.startswith(core.LIBRARY_CACHE_ROOT) for w in written))
h = core.list_hdris(ext)[0]
check("ext library: cached thumb + bg picked up", h.thumb and h.bg and h.root == ext)
core.save_sidecar(h.path, {"rotation_offset_deg": 33}, root=h.root)
after2 = sorted(os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs)
check("ext library: 'save default' goes to the cache too",
      after2 == before and core.hdri_from_path(h.path, ext).rotation_offset == 33)
check("ext library: separate caches per folder",
      core.library_cache_dir(ext) != core.library_cache_dir(os.path.join(tmp, "other")))
rt.renderers.current = _renderer("V_Ray_7")
rt.selection = [asset]
builder.build(h)
dome = rt.getNodeByName("LKD_dome")
check("ext library: rig uses the NAS file directly", dome.texmap.HDRIMapName == h.path)
builder.set_rotation(10)
builder.save_hdri_defaults()
check("ext library: save default from the rig resolves the NAS HDRI",
      core.hdri_from_path(h.path, ext).rotation_offset == 10 and sorted(
          os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs) == before)
builder.remove_rig()

# 9. core: same on-screen ref size regardless of asset scale
p = core.load_preset()
sizes = []
for s in (1.0, 100.0):
    fr = core.camera_frame((-s, -s, 0), (s, s, 2 * s), p, 16 / 9)
    it = core.reference_layout(fr, p)[0]
    sizes.append(it["radius"] / (-it["pos"][2] * math.tan(fr.vfov / 2)))
check("core: refs keep screen size at any scale", abs(sizes[0] - sizes[1]) < 1e-9)

# 10. project hdri folder: <folder of the .max>\hdri
shot = os.path.join(tmp, "VFX-MOR", "101", "010", "3D", "8_lighting", "1_projects")
os.makedirs(shot)
check("project: none when the scene is unsaved / folder missing",
      core.project_hdri_dir("") is None and core.project_hdri_dir(shot) is None)
os.makedirs(os.path.join(shot, "HDRI"))
proj = core.project_hdri_dir(shot)
check("project: found without case", proj and os.path.basename(proj) == "HDRI", proj)
shutil.rmtree(proj)
proj = core.project_hdri_dir(shot, create=True)
check("project: create makes <scene>/hdri", proj == os.path.join(shot, "hdri") and os.path.isdir(proj))
# from the studio library: sidecar + cached preview travel with it
src = core.find_hdri("exterior_b", hdri_dir)
c, done = core.copy_hdri(src, proj)
check("copy: file + sidecar next to it", done and os.path.isfile(os.path.join(proj, "exterior_b.hdr"))
      and c.rotation_offset == src.rotation_offset and c.intensity == src.intensity and c.root == proj and "sun" in c.meta.get("tags", []),
      (done, c.rotation_offset, c.root, c.meta))
check("copy: cached preview + blurred bg copied (no Refresh needed)",
      c.thumb and c.thumb.startswith(core.library_cache_dir(proj)) and c.bg, (c.thumb, c.bg))
c2, done2 = core.copy_hdri(src, proj)
check("copy: same file again is skipped", not done2 and c2.path == c.path)
c3, done3 = core.copy_hdri(c, proj)
check("copy: an HDRI of the project itself is not copied", not done3 and c3.path == c.path)
# from another folder (NAS): defaults saved in its cache follow; the source is untouched
nas = core.find_hdri("exterior/day/field_4k", ext)
core.save_sidecar(nas.path, {"rotation_offset_deg": 77}, root=ext)
before_nas = sorted(os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs)
c4, _ = core.copy_hdri(nas, proj)
check("copy: from a sub-folder goes to the top of hdri, with its saved defaults",
      c4.path == os.path.join(proj, "field_4k.exr") and c4.rotation_offset == 77 and c4.thumb and c4.bg)
check("copy: source folder untouched", sorted(
    os.path.relpath(os.path.join(d, f), ext) for d, _, fs in os.walk(ext) for f in fs) == before_nas)
open(os.path.join(ext, "studio", "field_4k.exr"), "wb").write(b"different")
try:
    core.copy_hdri(core.find_hdri("studio/field_4k", ext), proj)
    check("copy: different file of the same name asks first", False)
except FileExistsError:
    check("copy: different file of the same name asks first", True)
c5, done5 = core.copy_hdri(core.find_hdri("studio/field_4k", ext), proj, overwrite=True)
check("copy: overwrite replaces it", done5 and open(c5.path, "rb").read() == b"different")
check("project: listed as a library", sorted(h.name for h in core.list_hdris(proj)) == ["exterior_b", "field_4k"])

# 11. dialog: project library in the dropdown, default, Copy to project
try:
    from PySide6 import QtWidgets as _QtW  # noqa: E402
except ImportError:
    _QtW = None
    print("SKIP dialog checks (no PySide6)")
if _QtW is not None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["HOME"] = os.environ["USERPROFILE"] = tmp       # settings ini in the temp folder
    app = _QtW.QApplication.instance() or _QtW.QApplication([])
    rt.maxFilePath = ""
    from studio_lookdev_max import ui  # noqa: E402
    ui.SETTINGS_PATH = os.path.join(tmp, "lookdev_rig.ini")
    ui.save_settings(library=ext, recent_libraries=json.dumps([ext]))   # last library picked: the NAS
    proj2_scene = os.path.join(tmp, "VFX-MOR", "101", "020", "3D", "8_lighting", "1_projects")
    os.makedirs(os.path.join(proj2_scene, "hdri"))
    rt.maxFilePath = shot + os.sep
    dlg = ui.LookdevRigDialog()
    cb = dlg.cmb_library
    labels = [cb.itemText(i) for i in range(cb.count())]
    check("dialog: Project · hdri first in the dropdown and current",
          labels[0] == "Shot · hdri" and cb.currentIndex() == 0 and ui._same_path(dlg._root, proj), labels)
    check("dialog: studio library and the NAS still there",
          "Studio library" in labels and any(cb.itemData(i) == ext for i in range(cb.count())),
          (labels, dlg._recent))
    check("dialog: lists the project's HDRIs", sorted(h.name for h in dlg._hdris) == ["exterior_b", "field_4k"])
    dlg.set_library(ext)
    check("dialog: picking another folder works", ui._same_path(dlg._root, ext) and len(dlg._hdris) > 2)
    dlg.set_library(proj)
    check("dialog: the project folder is not remembered as a library / recent",
          ui.load_settings().get("library") == ext and not any(ui._same_path(p, proj) for p in dlg._recent))
    rt.maxFilePath = proj2_scene + os.sep                    # another shot opened
    dlg.refresh()
    check("dialog: follows the open scene's hdri",
          ui._same_path(dlg._root, os.path.join(proj2_scene, "hdri")) and not dlg._hdris)
    rt.maxFilePath = ""                                      # unsaved scene: back to the chosen one
    dlg.refresh()
    check("dialog: no project → last library picked",
          ui._same_path(dlg._root, ext) and cb.itemText(0) == "Studio library")
    # copy from the NAS library into a third shot without hdri folder yet
    shot3 = os.path.join(tmp, "VFX-MOR", "101", "030", "3D", "8_lighting", "1_projects")
    os.makedirs(shot3)
    rt.maxFilePath = shot3 + os.sep
    dlg.refresh()
    check("dialog: scene without hdri folder → no project entry", cb.itemText(0) == "Studio library")
    h = next(x for x in dlg._hdris if x.name == "top")
    dlg.on_copy_to_project(h)
    check("dialog: Copy to project creates hdri and copies the file",
          os.path.isfile(os.path.join(shot3, "hdri", "top.exr")) and cb.itemText(0) == "Shot · hdri"
          and ui._same_path(dlg._root, ext), dlg._history[-1:] if hasattr(dlg, "_history") else "")
    rt.selection = [asset]
    builder.build(h)
    h2 = next(x for x in dlg._hdris if x.name == "exterior/night/street_8k")
    builder.set_rotation(25)
    dlg.on_copy_to_project(h2, use=True)
    dome = rt.getNodeByName("LKD_dome")
    check("dialog: Copy and use points the rig's dome at the copy, rotation kept",
          dome.texmap.HDRIMapName == os.path.join(shot3, "hdri", "street_8k.hdr")
          and abs(builder.hdri_state()["rotation"] - 25) < 1e-6, (dome.texmap.HDRIMapName,
                                                                   builder.hdri_state()["rotation"]))
    builder.remove_rig()
    dlg.close()

# 12. light textures on area lights (Lights library)
if not hasattr(rt, "light"):
    rt.light = LIGHT
lights_dir = core.LIGHTS_DIR
os.makedirs(lights_dir, exist_ok=True)
for fn in ("softbox_square.exr", "strip_1x4.exr"):
    open(os.path.join(lights_dir, fn), "wb").close()
check("lights: studio lights folder is a default library (cache in lights\\_cache)",
      core.is_default_library(lights_dir)
      and core.library_cache_dir(lights_dir) == os.path.join(lights_dir, "_cache"))
ljobs = library.pending_jobs(lights_dir, kind="lights")
check("lights: thumbnails only, no blurred background",
      len(ljobs) == 2 and all(j.thumb and not j.bg for j in ljobs))
sizes = {"softbox_square.exr": (1024, 1024), "strip_1x4.exr": (500, 2000)}
reads, jpgs = {}, {}


def _read_l(path, w, h):
    reads[os.path.basename(path)] = (w, h)
    return [4.0, 4.0, 4.0] * (w * h)


def _jpg_l(path, data, w, h):
    assert len(data) == w * h * 3
    jpgs[os.path.basename(path)] = (data, w, h)
    open(path, "wb").write(b"jpg")


def _exr_l(path, data, w, h):
    raise AssertionError("no background for light textures")


lrep = library.refresh(_read_l, _jpg_l, _exr_l, folder=lights_dir, kind="lights",
                       read_size=lambda p: sizes[os.path.basename(p)])
check("lights: read at their own proportions", reads == {"softbox_square.exr": (256, 256),
                                                        "strip_1x4.exr": (64, 256)} and not lrep.errors,
      (reads, lrep.errors))
data, w, h = jpgs["strip_1x4.thumb.jpg"]


def _px(x, y):
    i = (y * w + x) * 3
    return data[i]


check("lights: thumbnail is 512x256, texture in the middle, dark around",
      (w, h) == (512, 256) and _px(256, 128) > 200 and _px(5, 128) < 60, (_px(256, 128), _px(5, 128)))
check("lights: up to date afterwards", not library.pending_jobs(lights_dir, kind="lights"))
check("lights: peak exposure ignores the black around",
      abs(library.peak_exposure([0.0] * 300 + [10.0] * 30) - 0.25) < 1e-6)

soft = os.path.join(lights_dir, "softbox_square.exr")
strip = os.path.join(lights_dir, "strip_1x4.exr")
rt.Bitmaptexture = _mtl_class("Bitmaptexture", ("filename",))
vplane = rt.VRayLight(name="key_softbox", type=0, texmap=UNDEF, texmap_on=False)
vdome = rt.VRayLight(name="env_dome", type=1, texmap=UNDEF, texmap_on=False)
aquad = rt.Arnold_Light(name="rim_strip", shapeType=3, texmap=UNDEF, texmapOn=False, useColor=True)
apoint = rt.Arnold_Light(name="fill_point", shapeType=0, texmap=UNDEF)
plainbox = rt.Box(name="not_a_light")
done, skipped = builder.apply_light_texture_to_nodes(soft, [vplane, vdome, aquad, apoint, plainbox])
check("lights: applied to V-Ray plane + Arnold quad, dome / point / geometry skipped",
      done == ["key_softbox", "rim_strip"] and skipped == ["env_dome", "fill_point", "not_a_light"],
      (done, skipped))
check("lights: V-Ray plane gets a VRayBitmap on its UVs, texture on",
      type(vplane.texmap).__name__ == "VRayBitmap" and vplane.texmap.mapType == 4
      and vplane.texmap.HDRIMapName == soft and vplane.texmap_on is True)
check("lights: Arnold quad gets ai_image, texture on, own colour off",
      type(aquad.texmap).__name__ == "ai_image" and aquad.texmap.filename == soft
      and aquad.texmapOn is True and aquad.useColor is False)
m = vplane.texmap
builder.apply_light_texture_to_nodes(strip, [vplane])
check("lights: second texture keeps the light's map, changes the file",
      vplane.texmap is m and m.HDRIMapName == strip)
dn, sk = builder.apply_hdri_to_nodes(os.path.join(hdri_dir, "studio_a.exr"), [vdome, vplane])
check("hdri apply still: dome yes, area light no", dn == ["env_dome"] and sk == ["key_softbox"], (dn, sk))

if _QtW is not None:
    rt.selection = [asset]
    builder.build("studio_a")
    rig_hdri = builder.hdri_state()["hdri"]
    dlg = ui.LookdevRigDialog()
    dlg.set_mode(ui.MODE_LIGHTS)
    cb = dlg.cmb_library
    check("dialog lights: Studio lights first and current, no project entry",
          cb.itemText(0) == "Studio lights" and ui._same_path(dlg._root, lights_dir)
          and "Shot · hdri" not in [cb.itemText(i) for i in range(cb.count())])
    check("dialog lights: lists the light textures",
          sorted(x.name for x in dlg._hdris) == ["softbox_square", "strip_1x4"]
          and dlg.sidebar.item(0).text().startswith("All lights")
          and dlg.b_mode_lights.isChecked() and not dlg.b_mode_hdri.isChecked())
    for i in range(dlg.grid.count()):
        if dlg.grid.item(i).data(ui.QtCore.Qt.UserRole) == "softbox_square":
            dlg.grid.setCurrentRow(i)
    check("dialog lights: browsing textures never touches the rig",
          builder.hdri_state()["hdri"] == rig_hdri)
    rt.selection = [vplane, aquad]
    dlg._on_double_click()
    check("dialog lights: double-click puts it on the selected area lights",
          vplane.texmap.HDRIMapName == soft and aquad.texmap.filename == soft)
    rt.selection = [asset]
    roots_before = rt.getNodeByName("LKD_root")
    dlg._on_double_click()
    check("dialog lights: with no light selected it warns, never builds",
          rt.getNodeByName("LKD_root") is roots_before and "Select area lights" in dlg._history[-1][1])
    dlg.set_library(ext)
    st = ui.load_settings()
    check("dialog lights: own library / recent, the HDRI ones untouched",
          st.get("lights_library") == ext and st.get("library") == ext
          and json.loads(st.get("lights_recent_libraries"))[0] == ext)
    dlg.set_library(lights_dir)
    dlg.close()
    dlg2 = ui.LookdevRigDialog()
    check("dialog lights: reopens in Lights mode", dlg2._lights() and ui._same_path(dlg2._root, lights_dir))
    dlg2.set_mode(ui.MODE_HDRI)
    check("dialog lights: back to HDRI → project hdri again",
          ui._same_path(dlg2._root, os.path.join(shot3, "hdri")) and dlg2.cmb_library.itemText(0) == "Shot · hdri")
    dlg2.close()
    builder.remove_rig()

# 13. dialog: camera sliders, settings kept through Delete + Build, Reset
if _QtW is not None:
    rt.maxFilePath = ""
    rt.renderers.current = _renderer("V_Ray_7")
    rt.selection = [asset]
    dlg = ui.LookdevRigDialog()
    dlg.set_mode(ui.MODE_HDRI)
    check("dialog cam: sliders on with no rig", dlg.row_orbit.isEnabled() and dlg.row_rot.isEnabled()
          and dlg.row_focal.value() == 50.0 and dlg.row_dist.value() == 100.0)
    dlg.row_orbit.spin.setValue(-60)
    dlg.row_focal.spin.setValue(85)
    h = dlg._current_hdri()
    dlg.row_rot.spin.setValue(h.rotation_offset + 30)
    dlg.row_ev.spin.setValue(-1.0)
    dlg.on_build()
    cs, st = builder.camera_state(), builder.hdri_state()
    check("dialog cam: build uses the sliders", cs["orbit"] == -60 and cs["focal"] == 85
          and abs(st["rotation"] - (h.rotation_offset + 30)) < 1e-6 and st["exposure"] == -1.0, (cs, st))
    dlg.row_dist.spin.setValue(70)                       # live on the rig
    check("dialog cam: live distance", builder.camera_state()["distance"] == 70)
    dlg._refs_after_camera()
    dlg.on_remove()
    check("dialog cam: after Delete the sliders keep their values",
          dlg.row_orbit.value() == -60 and dlg.row_dist.value() == 70 and dlg.row_ev.value() == -1.0
          and abs(dlg.row_rot.value() - (h.rotation_offset + 30)) < 1e-6)
    dlg.on_build()
    cs, st = builder.camera_state(), builder.hdri_state()
    check("dialog cam: Delete + Build gives the same rig", cs["orbit"] == -60 and cs["distance"] == 70
          and cs["focal"] == 85 and abs(st["rotation"] - (h.rotation_offset + 30)) < 1e-6
          and st["exposure"] == -1.0, (cs, st))
    dlg.close()
    dlg3 = ui.LookdevRigDialog()
    builder.remove_rig()
    dlg3._sync_live()
    check("dialog cam: remembered after closing the window",
          dlg3.row_orbit.value() == -60 and dlg3.row_focal.value() == 85 and dlg3.row_ev.value() == -1.0)
    # turntable / queue widgets
    builder.build(dlg3._current_hdri())
    dlg3._sync_live()
    dlg3.sp_obj.setValue(60)
    dlg3.on_turntable()
    check("dialog tt: live frames", builder.turntable_state()["object_frames"] == 60
          and "60 f" in dlg3.lbl_tt.text(), dlg3.lbl_tt.text())
    dlg3.cmb_spin.setCurrentIndex(dlg3.cmb_spin.findData("cw"))
    check("dialog tt: live direction", builder.turntable_state()["object_spin"] == "cw")
    dlg3.grid.clearSelection()
    for i in range(min(2, dlg3.grid.count())):
        dlg3.grid.item(i).setSelected(True)
    dlg3.chk_clay_pass.setChecked(True)
    check("dialog queue: selected HDRIs x passes", len(dlg3._queue_hdris()) == 2
          and "4 sequences" in dlg3.b_render.text() and dlg3.b_render.isEnabled(), dlg3.b_render.text())
    _q = ui.QtWidgets.QMessageBox.question
    ui.QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: ui.QtWidgets.QMessageBox.Yes)
    RENDERS.clear()
    rt.execute = _exec_spy
    dlg3.on_render_queue()
    rt.execute = _exec
    ui.QtWidgets.QMessageBox.question = _q
    check("dialog queue: renders and reports", len(RENDERS) == 4 and "done" in dlg3._history[-1][1],
          dlg3._history[-1][1])
    dlg3.close()
    dlg3 = ui.LookdevRigDialog()
    check("dialog tt/queue: remembered", dlg3.sp_obj.value() == 60 and dlg3.cmb_spin.currentData() == "cw"
          and dlg3.chk_clay_pass.isChecked())
    builder.remove_rig()
    dlg3._sync_live()
    dlg3.chk_grey.setChecked(False)
    dlg3.cmb_ref_size.setCurrentIndex(dlg3.cmb_ref_size.findData("large"))
    dlg3.on_build()
    check("dialog refs size: build uses it", builder.refs_state()["size"] == "large")
    dlg3.on_reset()
    cs, st = builder.camera_state(), builder.hdri_state()
    check("dialog reset: sliders back to the preset", dlg3.row_orbit.value() == 0
          and dlg3.row_focal.value() == 50 and dlg3.row_dist.value() == 100 and dlg3.row_ev.value() == 0
          and dlg3.chk_grey.isChecked() and dlg3.cmb_ref_size.currentData() == "small" and dlg3.sp_obj.value() == 120 and dlg3.cmb_spin.currentData() == "ccw")
    check("dialog reset: the rig follows", cs["orbit"] == 0 and cs["focal"] == 50 and cs["distance"] == 100
          and st["exposure"] == 0 and st["rotation"] == st["rotation_default"]
          and "grey18" in builder.refs_state()["items"] and builder.refs_state()["size"] == "small", (cs, st))
    builder.remove_rig()
    dlg3.on_reset()
    check("dialog reset: works with no rig", dlg3.row_orbit.value() == 0 and "next Build" in dlg3._history[-1][1])
    dlg3.close()
    # the sequence's library: kept with the sequence's rigs, first in the dropdown, files the rig uses marked
    from studio_lookdev_max import seqlib
    rig_root = os.path.join(tmp, "VFX-MOR", "101", "000", "3D", "8_lighting", "3_publish", "lightrig")
    seq_hdri = os.path.join(rig_root, "_library", "hdri")
    os.makedirs(seq_hdri, exist_ok=True)
    open(os.path.join(seq_hdri, "night_street.exr"), "wb").close()
    os.makedirs(os.path.join(rig_root, "SEQ101"), exist_ok=True)
    with open(os.path.join(rig_root, "SEQ101", "SEQ101_v001.json"), "w") as f:
        json.dump({"schema": "studio_lightrig/1", "name": "SEQ101", "version": 1, "lights": [
            {"id": "d1", "name": "LGT_env", "class": "VRayLight",
             "params": {"texmap": {"map": "VRayBitmap", "props": {"HDRIMapName": os.path.join(seq_hdri, "night_street.exr")}}}}]}, f)
    _ctx0 = seqlib.context
    seqlib.context = lambda: {"seq": "101", "shot": "030", "seq_shot": "000", "rig_root": rig_root}
    rt.maxFilePath = shot3 + os.sep
    dlg5 = ui.LookdevRigDialog()
    labels = [dlg5.cmb_library.itemText(i) for i in range(dlg5.cmb_library.count())]
    check("library: Sequence first and current, then Shot", labels[0] == "Sequence 101 · hdri" and labels[1] == "Shot · hdri"
          and ui._same_path(dlg5._root, seq_hdri), labels)
    check("library: the file the rig uses is marked", dlg5.grid.item(0).text() == "● night_street",
          dlg5.grid.item(0).text())
    if os.environ.get("LOOKDEV_SHOTS"):
        dlg5.resize(1180, 600); dlg5.show(); dlg5.tabs.setCurrentIndex(1); app.processEvents()
        dlg5.grab().save(os.environ["LOOKDEV_SHOTS"] + "seqlib.png")
    dlg5.set_library(hdri_dir)
    h = next(x for x in dlg5._hdris if x.name == "studio_a")
    dlg5.on_copy_to(h, "seq")
    check("library: Add to the sequence copies it there", os.path.isfile(os.path.join(seq_hdri, "studio_a.exr")))
    dlg5.set_mode(ui.MODE_LIGHTS)
    labels = [dlg5.cmb_library.itemText(i) for i in range(dlg5.cmb_library.count())]
    check("library lights: Sequence entry too", labels[0] == "Sequence 101 · lights", labels)
    lt = dlg5._hdris[0] if dlg5._hdris else None
    if lt is not None:
        dlg5.on_copy_to(lt, "shot")
        check("library lights: Copy into this shot makes <shot>/lights", os.path.isfile(os.path.join(shot3, "lights", os.path.basename(lt.path))))
    dlg5.close()
    seqlib.context = _ctx0
    # the three tabs: Shading · Library · Turntable
    dlg4 = ui.LookdevRigDialog()
    check("tabs: Shading, Library, Turntable", [dlg4.tabs.tabText(i) for i in range(dlg4.tabs.count())] ==
          ["Shading", "Library", "Turntable"], [dlg4.tabs.tabText(i) for i in range(dlg4.tabs.count())])
    check("Library tab keeps the grid and the dome; Turntable has the rig", dlg4.grid.isVisibleTo(dlg4.tabs.widget(1))
          and dlg4.row_rot.isVisibleTo(dlg4.tabs.widget(1)) and dlg4.b_build.isVisibleTo(dlg4.tabs.widget(2))
          and dlg4.b_render.isVisibleTo(dlg4.tabs.widget(2)))
    out = os.environ.get("LOOKDEV_SHOTS")
    if out:
        dlg4.resize(1180, 720); dlg4.show()
        for i, n in enumerate(("shading", "library", "turntable")):
            dlg4.tabs.setCurrentIndex(i); app.processEvents(); dlg4.grab().save(out + n + ".png")
    dlg4.close()

    # ── the separate windows ──
    B = ui.builder
    lib = ui.show("library"); lib.set_mode(ui.MODE_HDRI); app.processEvents()
    vis = lambda w: w.isVisible()
    check("library: folders, grid and preview; no turntable, no dome", vis(lib.sidebar) and vis(lib.grid) and vis(lib.preview)
          and not vis(lib.dome_box) and not vis(lib.b_build) and not vis(lib.b_render) and vis(lib.b_mode_lights))
    lib.set_library(ext); names = [h.name for h in lib._hdris]
    built, real_set, real_state = [], B.set_hdri, B.hdri_state
    B.set_hdri = lambda h: built.append(h.name)
    B.hdri_state = lambda: dict(hdri="other", rotation=0.0, rotation_default=0.0, exposure=0.0, bg_mode="hdri")
    lib.grid.setCurrentRow(1); lib.grid.setCurrentRow(0)
    check("library: browsing never touches a rig", not built, built)
    B.hdri_state = real_state
    calls = []; real_build = lib.on_build; lib.on_build = lambda: calls.append("build"); rt.selection = []
    lib._on_double_click()
    check("library: double click without a light asks for one, and builds nothing", not calls and "Select a dome light" in lib.lbl_status.text(), lib.lbl_status.text())
    ui.save_settings(turntable=0, tt_object_frames=77); lib._settings["tt_object_frames"] = "5"; lib._save_options(); lib.close()
    check("library: closing it leaves the turntable's options alone", ui.load_settings()["turntable"] == "0" and ui.load_settings()["tt_object_frames"] == "77")
    lib = ui.show("library"); lib.set_library(ext); lib.grid.setCurrentRow(1); app.processEvents()
    lib.sidebar.setCurrentRow(lib.sidebar.count() - 1)
    lib.on_use_in_turntable(); app.processEvents()
    tt = ui._WINDOWS["turntable"]
    check("Use in Turntable: opens it with that HDRI, from its folder", vis(tt) and tt._current_hdri().name == lib._current_hdri().name and ui._same_path(tt._root, ext))
    check("turntable: its own grid, dome and rig in one window", vis(tt.grid) and vis(tt.dome_box) and vis(tt.b_build) and not vis(tt.sidebar) and not vis(tt.preview) and not vis(tt.b_mode_lights))
    check("turntable: every HDRI shows, whatever the library filters", not any(tt.grid.item(i).isHidden() for i in range(tt.grid.count())))
    check("turntable: keeps its frames", tt.sp_obj.value() == 77, tt.sp_obj.value())
    B.set_hdri = lambda h: built.append(h.name)
    B.hdri_state = lambda: dict(hdri="other", rotation=0.0, rotation_default=0.0, exposure=0.0, bg_mode="hdri")
    tt.take(ext, names[0])
    check("turntable: with a rig built, the HDRI from the library goes on its dome", built[-1:] == [names[0]], built)
    B.set_hdri, B.hdri_state = real_set, real_state
    check("one window of each", ui.show("turntable") is tt and ui.is_open())
    geo = ui.load_settings().get("geometry"); tt.resize(1111, 777); tt.close(); lib.close(); app.processEvents()
    st = ui.load_settings()
    check("each window keeps its own size", st.get("geometry") == geo and st["geometry_turntable"] != st["geometry_library"] and not ui.is_open())
    ld = ui.show("shading"); app.processEvents()
    check("Lookdev Rig: only the materials", vis(ld.shading) and not ld.findChildren(ui._HdriGrid)); ld.close()

if not os.environ.get("LOOKDEV_TEST_KEEP"):
    shutil.rmtree(tmp, ignore_errors=True)
print("\n%d failures" % len(fails), fails)
sys.exit(1 if fails else 0)
