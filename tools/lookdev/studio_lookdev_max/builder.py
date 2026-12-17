"""
Lookdev Rig for 3ds Max — rig construction.

From the Python Listener:
    from studio_lookdev_max import builder
    builder.build("studio_softbox_4k")            # on the current selection
    builder.set_clay(True)                        # grey override on the asset
    builder.set_hdri("exterior_overcast_8k")      # live: swap / rotate / expose the dome
    builder.set_rotation(90); builder.set_exposure(-0.5)
    builder.remove_rig()

Hierarchy it creates (layer LOOKDEV_RIG, every node prefixed LKD_):

    LKD_root  (Dummy at the asset centre; spins during the "object" pass)
     |- LKD_cam                (Free camera: framed automatically, or a copy of the
     |   |                      camera selected with the asset)
     |   |- LKD_chrome         (chrome ball, fixed size on screen)
     |   |- LKD_grey18         (18% grey ball)
     |   '- LKD_chart_board    (procedural 24-patch ColorChecker)
     |- LKD_hdri_spin          (Dummy; spins 360° during the "HDRI" pass)
     |   '- LKD_dome           (dome light with the HDRI; its own Z rotation = HDRI offset,
     |                          so the offset can be changed live without re-keying)
     '- LKD_shadow_catcher     (ground plane under the asset that only shows shadows)
    LKD_store (hidden Dummy: remembers the asset and its materials while clay is on)

The asset is never modified, except:
  - two user props with the HDRI / preset used;
  - clay mode: its materials are swapped for a grey one and stored on LKD_store,
    and put back when clay is turned off or the rig is deleted.
"""

import json
import math
import os
import sys

import pymxs

rt = pymxs.runtime

_SHARED = os.path.join(os.environ.get("STUDIO_TOOLBAR_ROOT", r"T:\.studio-toolbar"),
                       "shared", "python")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

from studio_lookdev import core          # noqa: E402
from . import adapters                    # noqa: E402
from .adapters.base import is_undefined, set_prop, set_first, max_class   # noqa: E402

P = core.RIG_PREFIX
UP_AXIS = "Z"
STORE_NAME = P + "store"
DOME_NAME = P + "dome"
SPIN_NAME = P + "hdri_spin"
CLAY_MTL_NAME = P + "mtl_clay"

# HDRI state kept as user props on LKD_store (survives save / reopen)
UP_ROT = "lookdev_rotation"            # absolute HDRI rotation, degrees
UP_EV = "lookdev_exposure"             # EV on top of the base intensity
UP_BASE = "lookdev_base_intensity"     # sidecar intensity * preset light intensity
UP_BG = "lookdev_bg_visible"
UP_BG_COLOR = "lookdev_bg_color"       # linear r,g,b used when the dome is hidden
UP_PREV_ENV = "lookdev_prev_env"       # scene background before the rig changed it
UP_REFS = "lookdev_refs"               # JSON: items / corner / chart currently built
UP_DIST = "lookdev_distance"           # lens -> asset distance (keeps ref size on rebuild)
UP_RADIUS = "lookdev_radius"
REF_NAMES = (P + "chrome", P + "grey18", P + "chart_board")
UP_BG_MODE = "lookdev_bg_mode"         # hdri / blur / color
UP_HDRI_PATH = "lookdev_hdri_path"
UP_HDRI_ROOT = "lookdev_hdri_root"
UP_ROT_DEF = "lookdev_rotation_default"   # the HDRI's own rotation offset (rotation - this = user turn)
UP_CAM = "lookdev_camera"              # JSON: orbit / elevation / distance / focal of LKD_cam
UP_CAM_SRC = "lookdev_camera_source"   # name of the user camera copied, "" = rig camera
UP_TT = "lookdev_turntable"            # JSON: enabled / start_frame / object_frames / hdri_frames / object_spin
TT_KEYS = ("enabled", "start_frame", "object_frames", "hdri_frames", "object_spin")
BG_DOME_NAME = P + "dome_bg"
BG_MODES = ("hdri", "blur", "color")

# Custom attribute on LKD_store. Lives in the .max file, so a scene saved with clay on
# can still restore the original materials in a later session.
_MS_DEFS = r"""
global LKD_ClayStoreCA = attributes LKD_ClayStore attribID:#(0x4c4b4431, 0x436c6179)
(
    parameters main
    (
        assets    type:#nodeTab     tabSizeVariable:true
        clayNodes type:#nodeTab     tabSizeVariable:true
        clayMtls  type:#materialTab tabSizeVariable:true
        clayHad   type:#boolTab     tabSizeVariable:true
    )
)
global LKD_setAssets
fn LKD_setAssets store arr = ( store.assets = arr; arr.count )
global LKD_clayApply
fn LKD_clayApply store clay =
(
    if store.clayNodes.count > 0 do return 0
    local n = 0
    for a in store.assets where isValidNode a do
    (
        local had = (a.material != undefined)
        append store.clayNodes a
        append store.clayHad had
        append store.clayMtls (if had then a.material else clay)
        a.material = clay
        n += 1
    )
    n
)
global LKD_clayRestore
fn LKD_clayRestore store =
(
    local n = 0
    for i = 1 to store.clayNodes.count do
    (
        local a = store.clayNodes[i]
        if isValidNode a do
        (
            a.material = if store.clayHad[i] then store.clayMtls[i] else undefined
            n += 1
        )
    )
    store.clayNodes = #()
    store.clayMtls = #()
    store.clayHad = #()
    n
)
"""


def _ensure_ms_defs():
    rt.execute(_MS_DEFS)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _p3(v):
    return rt.Point3(float(v[0]), float(v[1]), float(v[2]))


def _v3(p):
    return (float(p.x), float(p.y), float(p.z))


def _cam_matrix(frame, pos=None):
    """Matrix with the camera orientation at `pos` (rows = X, Y, Z axes, position)."""
    return rt.Matrix3(_p3(frame.x_axis), _p3(frame.y_axis), _p3(frame.z_axis),
                      _p3(pos if pos is not None else frame.position))


def _is_rig(node):
    return str(node.name).startswith(P)


def rig_nodes():
    return [n for n in rt.objects if _is_rig(n)]


def _store():
    n = rt.getNodeByName(STORE_NAME)
    return None if is_undefined(n) else n


def remove_rig():
    """Puts the asset materials back (if clay is on) and deletes every LKD_ node."""
    set_clay(False)
    _restore_environment()
    for n in rig_nodes():
        if rt.isValidNode(n):
            rt.delete(n)
    _delete_layer()


def _delete_layer():
    """Removes the LOOKDEV_RIG layer once it is empty (no trace left in the scene)."""
    lyr = rt.LayerManager.getLayerFromName(core.RIG_LAYER)
    if is_undefined(lyr):
        return
    try:
        if lyr.current:
            rt.LayerManager.getLayer(0).current = True     # layer "0" is always there
        rt.LayerManager.deleteLayerByName(core.RIG_LAYER)
    except Exception as exc:  # noqa: BLE001
        print("[Lookdev Rig] could not delete layer %s: %s" % (core.RIG_LAYER, exc))


def _freeze_layer():
    """Rig layer frozen so it can't be picked by accident — but shown in colour."""
    lyr = rt.LayerManager.getLayerFromName(core.RIG_LAYER)
    if is_undefined(lyr):
        return
    for n in rig_nodes():
        try:
            n.showFrozenInGray = False
        except Exception:  # noqa: BLE001
            pass
    set_prop(lyr, "showFrozenInGray", False)
    lyr.isFrozen = True


def _layer():
    lyr = rt.LayerManager.getLayerFromName(core.RIG_LAYER)
    if is_undefined(lyr):
        lyr = rt.LayerManager.newLayerFromName(core.RIG_LAYER)
    return lyr


def _bounds(nodes):
    inf = float("inf")
    lo, hi = [inf, inf, inf], [-inf, -inf, -inf]
    for n in nodes:
        bb = rt.nodeGetBoundingBox(n, rt.Matrix3(1))
        a, b = bb[0], bb[1]
        for i, (va, vb) in enumerate(((a.x, b.x), (a.y, b.y), (a.z, b.z))):
            lo[i] = min(lo[i], va, vb)
            hi[i] = max(hi[i], va, vb)
    return tuple(lo), tuple(hi)


def _render_aspect():
    return (float(rt.renderWidth) / float(rt.renderHeight)) * float(rt.renderPixelAspect)


def _resolve_hdri(hdri, root=None):
    """core.HDRI from an HDRI, a file path (any library) or a studio-library name."""
    if isinstance(hdri, core.HDRI):
        return hdri
    if os.path.isfile(str(hdri)):
        return core.hdri_from_path(str(hdri), root)
    found = core.find_hdri(str(hdri), root or core.HDRI_DIR)
    if not found:
        raise ValueError("HDRI not found in the library: %s" % hdri)
    return found


def _state_hdri():
    """The rig's current HDRI (by stored path, so HDRIs from any folder work)."""
    st = _store()
    path = rt.getUserProp(st, UP_HDRI_PATH)
    root = rt.getUserProp(st, UP_HDRI_ROOT)
    root = None if is_undefined(root) or not str(root) else str(root)
    if not is_undefined(path) and os.path.isfile(str(path)):
        return core.hdri_from_path(str(path), root)
    return _resolve_hdri(hdri_state()["hdri"], root)


def _tag_hdri(st, hdri):
    rt.setUserProp(st, core.USER_PROP_HDRI, hdri.name)
    rt.setUserProp(st, UP_HDRI_PATH, hdri.path)
    rt.setUserProp(st, UP_HDRI_ROOT, hdri.root)


def _ms_str(s):
    return '"%s"' % str(s).replace("\\", "\\\\").replace('"', '\\"')


def _set_z_rotation(node_name, degrees):
    rt.execute('(getNodeByName %s).rotation.controller.Z_Rotation = %f'
               % (_ms_str(node_name), degrees))


def _split_selection(nodes):
    """(geometry, user camera or None) from the selection, ignoring rig nodes."""
    geo, cams = [], []
    for n in nodes:
        if _is_rig(n):
            continue
        sc = rt.superClassOf(n)
        if sc == rt.GeometryClass:
            geo.append(n)
        elif sc == rt.camera:
            cams.append(n)
    return geo, (cams[0] if cams else None)


def _frame_from_camera(cam, bmin, bmax, aspect):
    """Frame matching an existing camera (any type: Free, Physical, V-Ray...)."""
    rt.viewport.setCamera(cam)                     # viewport FOV = camera FOV for every type
    hfov = math.radians(float(rt.getViewFOV()))
    tm = cam.transform
    return core.camera_frame_from_existing(
        _v3(tm.row4), _v3(tm.row1), _v3(tm.row2), _v3(tm.row3), hfov, aspect, bmin, bmax)


# ---------------------------------------------------------------------------
# Rig camera: orbit / height / distance / zoom
# ---------------------------------------------------------------------------

CAM_KEYS = ("orbit", "elevation", "distance", "focal")


def camera_defaults(preset):
    """Camera options of a preset: orbit 0°, its elevation, 100 % of the auto distance, its lens."""
    c = preset["camera"]
    return {"orbit": 0.0, "elevation": float(c.get("elevation_deg", 0.0)),
            "distance": 100.0, "focal": float(c["focal_mm"])}


def _cam_options(preset, cam_opts):
    out = camera_defaults(preset)
    for k in CAM_KEYS:
        if cam_opts and cam_opts.get(k) is not None:
            out[k] = float(cam_opts[k])
    out["distance"] = max(5.0, out["distance"])
    out["focal"] = max(1.0, out["focal"])
    return out


def _vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _vcross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vnorm(a):
    m = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]) or 1.0
    return (a[0] / m, a[1] / m, a[2] / m)


def camera_frame_custom(bmin, bmax, preset, aspect, cam_opts=None):
    """
    Rig camera framing with the user's options on top of the automatic one:
      orbit      degrees around the asset (Z up), 0 = front, positive = counter-clockwise
                 seen from above — where the turntable starts
      elevation  degrees above the asset centre
      distance   % of the automatic framing distance (dolly in / out)
      focal      lens in mm with the preset film width (zoom: the camera does not move)
    Returns (core.CameraFrame, options used).
    """
    o = _cam_options(preset, cam_opts)
    base = core.camera_frame(bmin, bmax, core.merge(preset, {"camera": {"elevation_deg": o["elevation"]}}),
                             aspect, up_axis=UP_AXIS)
    dist = base.distance * o["distance"] / 100.0
    hfov, vfov = core.fovs(o["focal"], float(preset["camera"]["film_width_mm"]), aspect)
    e, a = math.radians(o["elevation"]), math.radians(o["orbit"])
    h = dist * math.cos(e)
    center = tuple(base.target)
    pos = _vadd(center, (h * math.sin(a), -h * math.cos(a), dist * math.sin(e)))
    z_axis = _vnorm(_vsub(pos, center))
    x_axis = _vnorm(_vcross((0.0, 0.0, 1.0), z_axis))
    y_axis = _vcross(z_axis, x_axis)
    return core.CameraFrame(pos, x_axis, y_axis, z_axis, center, dist, hfov, vfov,
                            base.radius), o


def camera_state():
    """Camera options of the built rig ({orbit, elevation, distance, focal, source}) or None."""
    st = _store()
    if st is None:
        return None
    raw = rt.getUserProp(st, UP_CAM)
    try:
        cur = json.loads(str(raw)) if not is_undefined(raw) and str(raw) else {}
    except ValueError:
        cur = {}
    src = rt.getUserProp(st, UP_CAM_SRC)
    out = _cam_options(_rig_preset(st), cur)
    out["source"] = None if is_undefined(src) or not str(src) else str(src)
    return out


def _assets_for_camera():
    """The rig's asset, else the geometry selected (for From view before a build)."""
    st = _store()
    if st is not None:
        a = [n for n in (st.assets if hasattr(st, "assets") else []) if rt.isValidNode(n)]
        if a:
            return a, _rig_preset(st)
    geo, _cam = _split_selection(list(rt.selection))
    return geo, None


def camera_options_from_view(preset=None):
    """
    Camera options (orbit, elevation, distance, focal) that put the rig camera where the
    active perspective / camera viewport is: its position around the asset centre and its
    horizontal FOV as a lens. The rig camera always aims at the asset centre, so a view
    looking off to one side keeps its position, not its aim.
    """
    nodes, rig_preset = _assets_for_camera()
    if not nodes:
        raise ValueError("Select the asset (or build the rig) first.")
    preset = rig_preset or preset or core.load_preset()
    if not bool(rt.viewport.IsPerspView()):
        raise ValueError("The active viewport is not a perspective or camera view.")
    tm = rt.inverse(rt.viewport.getTM())            # view -> world: row4 is the eye
    eye = _v3(tm.row4)
    bmin, bmax = _bounds(nodes)
    aspect = _render_aspect()
    auto = core.camera_frame(bmin, bmax, preset, aspect, up_axis=UP_AXIS)
    c = auto.target
    rel = _vsub(eye, c)
    horiz = math.hypot(rel[0], rel[1])
    dist = math.sqrt(horiz * horiz + rel[2] * rel[2])
    if dist < 1e-6:
        raise ValueError("The view is at the asset centre.")
    hfov = math.radians(float(rt.getViewFOV()))
    film = float(preset["camera"]["film_width_mm"])
    return {"orbit": math.degrees(math.atan2(rel[0], -rel[1])) if horiz > 1e-9 else 0.0,
            "elevation": math.degrees(math.atan2(rel[2], horiz)),
            "distance": 100.0 * dist / auto.distance,
            "focal": film * 0.5 / math.tan(max(hfov, 1e-4) * 0.5)}


def _rig_preset(st):
    pname = rt.getUserProp(st, core.USER_PROP_PRESET)
    return core.load_preset("turntable_default" if is_undefined(pname) else str(pname))


def set_camera(refs=True, **opts):
    """
    Live: moves / zooms LKD_cam with the camera options (any of orbit, elevation, distance,
    focal) — no rebuild. The camera is placed at the first turntable frame, so the spin
    starts from there. refs=False skips re-laying the balls / chart (call update_refs()
    once the slider is released: they keep their size on screen for the new lens / distance).
    A rig built from a copy of the user's camera switches to the orbit camera.
    """
    st, _dome = _require_rig()
    cam, root = _node(P + "cam"), _node(P + "root")
    if cam is None or root is None:
        raise RuntimeError("Rig camera missing — rebuild the rig.")
    cur = camera_state()
    cur.update({k: float(v) for k, v in opts.items() if k in CAM_KEYS and v is not None})
    assets = [a for a in (st.assets if hasattr(st, "assets") else []) if rt.isValidNode(a)]
    if not assets:
        raise RuntimeError("The rig lost its asset — rebuild the rig.")
    preset = _rig_preset(st)
    bmin, bmax = _bounds(assets)
    frame, used = camera_frame_custom(bmin, bmax, preset, _render_aspect(), cur)
    start = rt.animationRange.start
    with pymxs.undo(False), pymxs.animate(False), pymxs.attime(start):
        # the asset bounds are world space at the first frame: root has no turn there
        cam.transform = _cam_matrix(frame)
        set_prop(cam, "fovType", 1)
        cam.fov = math.degrees(frame.hfov)
    rt.setUserProp(st, UP_CAM, json.dumps({k: used[k] for k in CAM_KEYS}))
    rt.setUserProp(st, UP_CAM_SRC, "")
    rt.setUserProp(st, UP_DIST, frame.distance)
    if refs:
        update_refs()
    rt.redrawViews()
    return used


def turntable_defaults(preset):
    t = preset["turntable"]
    return {"enabled": bool(t.get("enabled", True)), "start_frame": int(t["start_frame"]),
            "object_frames": int(t["object_frames"]), "hdri_frames": int(t["hdri_frames"]),
            "object_spin": str(t.get("object_spin", "ccw")).lower()}


def _tt_options(preset, opts):
    out = turntable_defaults(preset)
    for k in TT_KEYS:
        if opts and opts.get(k) is not None:
            out[k] = opts[k]
    out["enabled"] = bool(out["enabled"])
    for k in ("start_frame", "object_frames", "hdri_frames"):
        out[k] = int(out[k])
    out["object_frames"] = max(0, out["object_frames"])
    out["hdri_frames"] = max(0, out["hdri_frames"])
    if out["object_frames"] + out["hdri_frames"] == 0:
        out["object_frames"] = 1
    out["object_spin"] = "cw" if str(out["object_spin"]).lower() == "cw" else "ccw"
    return out


def _animate_turntable(root_name, spin_name, timing):
    """
    Object pass: the root (camera + refs + dome + ground) orbits 360° -> the asset turns
    under fixed light. HDRI pass: the root holds still and only LKD_hdri_spin turns 360°,
    in the same direction, so the light keeps sweeping the same way around the asset.
    Old keys are removed first (re-keying a built rig). A pass of 0 frames is skipped.
    Linear keys; the user's default tangent type is restored afterwards.
    """
    s, oe, he = timing.start, timing.object_end, timing.hdri_end
    a = 360.0 * timing.object_sign
    keys = []
    if oe > s:
        keys += ["at time %d  root.rotation.controller.Z_Rotation = 0.0" % s,
                 "at time %d root.rotation.controller.Z_Rotation = %s" % (oe, a)]
    if he > oe:
        keys += ["at time %d spin.rotation.controller.Z_Rotation = 0.0" % oe,
                 "at time %d spin.rotation.controller.Z_Rotation = %s" % (he, a)]
    ms = """
(
    local root = getNodeByName {root}
    local spin = getNodeByName {spin}
    for n in #(root, spin) do
    (
        deleteKeys n.rotation.controller[3].controller #allKeys
        n.rotation.controller.Z_Rotation = 0.0
    )
    local tIn, tOut
    maxOps.getDefaultTangentType &tIn &tOut
    maxOps.setDefaultTangentType #linear #linear writeInCfgFile:false
    with animate on
    (
        {keys}
    )
    maxOps.setDefaultTangentType tIn tOut writeInCfgFile:false
    animationRange = interval {s} {he_last}
    rendTimeType = 2
)
""".format(root=_ms_str(root_name), spin=_ms_str(spin_name), s=s,
           he_last=max(he - 1, s + 1), keys="\n        ".join(keys))
    rt.execute(ms)


def _clear_turntable(root_name, spin_name):
    rt.execute("""
(
    for n in #(getNodeByName {root}, getNodeByName {spin}) where n != undefined do
    (
        deleteKeys n.rotation.controller[3].controller #allKeys
        n.rotation.controller.Z_Rotation = 0.0
    )
)
""".format(root=_ms_str(root_name), spin=_ms_str(spin_name)))


def _timing(tt):
    p = {"turntable": tt}
    return core.turntable_timing(p)


def turntable_state():
    """Turntable of the built rig ({enabled, start_frame, object_frames, hdri_frames,
    object_spin, render_range}) or None."""
    st = _store()
    if st is None:
        return None
    raw = rt.getUserProp(st, UP_TT)
    try:
        cur = json.loads(str(raw)) if not is_undefined(raw) and str(raw) else {}
    except ValueError:
        cur = {}
    out = _tt_options(_rig_preset(st), cur)
    t = _timing(out)
    out["render_range"] = (t.start, max(t.hdri_end - 1, t.start))
    return out


def set_turntable(**opts):
    """
    Live: re-keys the turntable of the built rig (start frame, frames of the object turn and
    of the HDRI turn, direction cw / ccw, or enabled=False to remove it) — no rebuild.
    The camera stays where it was put (its orbit is the start of the spin).
    """
    st, _dome = _require_rig()
    cur = turntable_state()
    cur.pop("render_range", None)
    cur.update({k: v for k, v in opts.items() if k in TT_KEYS and v is not None})
    tt = _tt_options(_rig_preset(st), cur)
    with pymxs.undo(True, "Lookdev turntable"):
        if tt["enabled"]:
            _animate_turntable(P + "root", SPIN_NAME, _timing(tt))
        else:
            _clear_turntable(P + "root", SPIN_NAME)
        rt.setUserProp(st, UP_TT, json.dumps(tt))
    rt.redrawViews()
    return turntable_state()


# ---------------------------------------------------------------------------
# Live HDRI controls (no rebuild)
# ---------------------------------------------------------------------------

def _node(name):
    n = rt.getNodeByName(name)
    return None if is_undefined(n) else n


def _prop_float(node, key, default):
    v = rt.getUserProp(node, key)
    if is_undefined(v):
        return default
    try:
        return float(str(v))
    except ValueError:
        return default


def _require_rig():
    st, dome = _store(), _node(DOME_NAME)
    if st is None or dome is None:
        raise RuntimeError("Build the rig first.")
    return st, dome


def hdri_state():
    """Current dome state, or None when there is no rig:
    {hdri, rotation, exposure, base_intensity, bg_visible}."""
    st, dome = _store(), _node(DOME_NAME)
    if st is None or dome is None:
        return None
    h = rt.getUserProp(st, core.USER_PROP_HDRI)
    return {
        "hdri": None if is_undefined(h) else str(h),
        "rotation": _prop_float(st, UP_ROT, 0.0),
        "rotation_default": _prop_float(st, UP_ROT_DEF, 0.0),
        "exposure": _prop_float(st, UP_EV, 0.0),
        "base_intensity": _prop_float(st, UP_BASE, 1.0),
        "bg_visible": _bg_mode(st) == "hdri",
        "bg_mode": _bg_mode(st),
    }


def _bg_mode(st):
    raw = rt.getUserProp(st, UP_BG_MODE)
    if not is_undefined(raw) and str(raw) in BG_MODES:
        return str(raw)
    return "hdri" if _prop_float(st, UP_BG, 1.0) > 0.5 else "color"   # rigs before 0.6


def set_rotation(degrees):
    """Absolute HDRI rotation (the turntable spin is added on top)."""
    st, dome = _require_rig()
    _set_z_rotation(dome.name, float(degrees))
    if _node(BG_DOME_NAME) is not None:
        _set_z_rotation(BG_DOME_NAME, float(degrees))
    rt.setUserProp(st, UP_ROT, float(degrees))


def set_exposure(ev):
    st, dome = _require_rig()
    base = _prop_float(st, UP_BASE, 1.0)
    adapter = adapters.detect()
    adapter.set_dome_intensity(dome, base * (2.0 ** float(ev)))
    bg = _node(BG_DOME_NAME)
    if bg is not None:
        adapter.set_dome_intensity(bg, base * (2.0 ** float(ev)))
    rt.setUserProp(st, UP_EV, float(ev))


def set_background_visible(visible, color=None):
    """Dome visible to camera, or hidden with a flat background colour (linear rgb)."""
    if color is not None:
        st, _dome = _require_rig()
        rt.setUserProp(st, UP_BG_COLOR, ",".join("%.6f" % v for v in color[:3]))
    return set_background_mode("hdri" if visible else "color")


def _delete_bg_dome():
    n = _node(BG_DOME_NAME)
    if n is not None and rt.isValidNode(n):
        rt.delete(n)


def set_background_mode(mode, color=None):
    """
    What the camera sees behind the asset (lighting always comes from the full HDRI):
      hdri   the HDRI itself
      blur   the blurred copy from the library (_cache/<name>.bg.exr) on a second dome that
             only the camera sees, so reflections and light stay sharp
      color  a flat colour (scene background colour; the environment map is turned off)
    """
    if mode not in BG_MODES:
        raise ValueError("Unknown background mode: %s" % mode)
    st, dome = _require_rig()
    if color is not None:
        rt.setUserProp(st, UP_BG_COLOR, ",".join("%.6f" % v for v in color[:3]))
    adapter = adapters.detect()
    bg_path = None
    if mode == "blur":
        h = _state_hdri()
        if not h.bg:
            raise RuntimeError("%s has no blurred background yet — Refresh library" % h.label)
        bg_path = h.bg
    _delete_bg_dome()
    if mode == "hdri":
        adapter.set_dome_background(dome, True)
        _restore_environment()
    elif mode == "blur":
        adapter.set_dome_background(dome, False)
        _restore_environment()
        state = hdri_state()
        intensity = state["base_intensity"] * (2.0 ** state["exposure"])
        bg = adapter.create_bg_dome(bg_path, intensity, BG_DOME_NAME)
        bg.position = dome.position
        bg.parent = dome.parent
        _set_z_rotation(BG_DOME_NAME, state["rotation"])
        lyr = _layer()
        lyr.addNode(bg)
        try:
            bg.showFrozenInGray = False
        except Exception:  # noqa: BLE001
            pass
    else:
        adapter.set_dome_background(dome, False)
        _apply_background_color(st, background_color())
    rt.setUserProp(st, UP_BG_MODE, mode)
    rt.setUserProp(st, UP_BG, 1 if mode == "hdri" else 0)
    return list(adapter.log)


def set_hdri(hdri, keep_adjustments=False):
    """
    Swaps the dome texture without rebuilding. By default the new HDRI starts from its own
    sidecar defaults (rotation offset, intensity) and EV 0.
    Returns the resolved core.HDRI.
    """
    st, dome = _require_rig()
    hdri = _resolve_hdri(hdri)
    adapter = adapters.detect()
    adapter.set_dome_hdri(dome, hdri.path)
    pname = rt.getUserProp(st, core.USER_PROP_PRESET)
    preset = core.load_preset("turntable_default" if is_undefined(pname) else str(pname))
    base = hdri.intensity * float(preset["light"].get("intensity", 1.0))
    rt.setUserProp(st, UP_BASE, base)
    _tag_hdri(st, hdri)
    rt.setUserProp(st, UP_ROT_DEF, hdri.rotation_offset)
    if keep_adjustments:
        set_exposure(_prop_float(st, UP_EV, 0.0))
    else:
        set_rotation(hdri.rotation_offset)
        set_exposure(0.0)
    if _bg_mode(st) == "blur":
        try:
            set_background_mode("blur")
        except RuntimeError:
            set_background_mode("hdri")             # new HDRI has no blurred copy yet
    for a in (st.assets if hasattr(st, "assets") else []):
        if rt.isValidNode(a):
            rt.setUserProp(a, core.USER_PROP_HDRI, hdri.name)
    return hdri


def save_hdri_defaults():
    """
    Writes the current rotation and intensity into the HDRI sidecar, so every toolbar
    (Max, Houdini, Blender, Maya) starts from them. EV is folded into the intensity.
    """
    st, _dome = _require_rig()
    state = hdri_state()
    hdri = _state_hdri()
    intensity = hdri.intensity * (2.0 ** state["exposure"])
    core.save_sidecar(hdri.path, {"rotation_offset_deg": round(state["rotation"], 3),
                                  "intensity": round(intensity, 5)}, root=hdri.root)
    pname = rt.getUserProp(st, core.USER_PROP_PRESET)
    preset = core.load_preset("turntable_default" if is_undefined(pname) else str(pname))
    rt.setUserProp(st, UP_BASE, intensity * float(preset["light"].get("intensity", 1.0)))
    rt.setUserProp(st, UP_EV, 0.0)
    rt.setUserProp(st, UP_ROT_DEF, state["rotation"])
    return {"rotation_offset_deg": state["rotation"], "intensity": intensity}


# ---------------------------------------------------------------------------
# Clay override
# ---------------------------------------------------------------------------

def clay_is_on():
    st = _store()
    if st is None:
        return False
    _ensure_ms_defs()
    try:
        return int(st.clayNodes.count) > 0
    except Exception:  # noqa: BLE001  (store without the attribute)
        return False


def set_clay(on, albedo=None):
    """
    Clay ON: the asset's materials are stored on LKD_store and replaced by a grey
    diffuse (albedo from the preset, 0.18 by default). The rig refs are not touched.
    Clay OFF: original materials go back. Returns the number of objects changed.
    Material edits made on the asset while clay is on are discarded when it is restored.
    """
    st = _store()
    if st is None:
        if on:
            raise RuntimeError("Build the rig first.")
        return 0
    _ensure_ms_defs()
    if not on:
        with pymxs.undo(True, "Lookdev clay off"):
            return int(rt.LKD_clayRestore(st))
    if clay_is_on():
        return 0
    adapter = adapters.detect()
    pname = rt.getUserProp(st, core.USER_PROP_PRESET)
    preset = core.load_preset("turntable_default" if is_undefined(pname) else str(pname))
    value = float(albedo if albedo is not None else preset["clay"].get("albedo", 0.18))
    with pymxs.undo(True, "Lookdev clay on"):
        clay = adapter.mtl_flat(CLAY_MTL_NAME, core.grey(value, preset["working_space"]))
        return int(rt.LKD_clayApply(st, clay))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# References (balls + chart)
# ---------------------------------------------------------------------------

# Size of the balls and chart on screen: a factor on the preset's ball_size_screen
# (the chart is as tall as a ball times chart_height_factor, so it follows).
REF_SIZES = (("small", 1.0), ("medium", 1.5), ("large", 2.0))


def _ref_size(name):
    return name if name in dict(REF_SIZES) else "small"


def _refs_settings(preset):
    r = preset["refs"]
    return {"items": [i for i in r.get("items", []) if i in core.REF_ITEMS],
            "corner": r.get("corner", "bottom_right"),
            "chart": r.get("chart", core.DEFAULT_CHART),
            "size": _ref_size(r.get("size", "small"))}


def _build_refs(adapter, frame, preset, cam, keep):
    """Creates the enabled references in the chosen corner, packed from the corner inwards."""
    ws = preset["working_space"]
    r = preset["refs"]
    k = dict(REF_SIZES)[_ref_size(r.get("size", "small"))]
    if k != 1.0:
        preset = core.merge(preset, {"refs": {"ball_size_screen": float(r["ball_size_screen"]) * k}})
        r = preset["refs"]
    cast_shadows = bool(r.get("cast_shadows", False))
    chart = None
    if "colorchecker" in r.get("items", []):
        chart = core.load_chart(r.get("chart") or core.DEFAULT_CHART, ws)
    aspect = (chart["cols"] / float(chart["rows"])) if chart else 1.5
    layout = core.reference_layout(frame, preset, chart_aspect=aspect)
    nodes = []
    mtl_chrome = mtl_grey = None
    for item in layout:
        kind, cpos = item["kind"], item["pos"]
        if kind in core.BALL_KINDS:
            if kind == "chrome":
                mtl_chrome = mtl_chrome or adapter.mtl_chrome(P + "mtl_chrome")
            else:
                mtl_grey = mtl_grey or adapter.mtl_flat(P + "mtl_grey18", core.grey18(ws))
            ball = keep(rt.Sphere())
            ball.name = P + kind
            ball.radius = item["radius"]
            ball.segs = 64
            ball.transform = _cam_matrix(frame, frame.to_world(cpos))
            ball.material = mtl_chrome if kind == "chrome" else mtl_grey
            adapter.setup_ref_node(ball, cast_shadows)
            ball.parent = cam
            nodes.append(ball)
        elif kind == "colorchecker" and chart:
            w, h = item["size"]
            lay = core.colorchecker_layout(w, h, rows=chart["rows"], cols=chart["cols"])
            board = keep(rt.Plane())
            board.name = P + "chart_board"
            board.width, board.length = w, h
            board.widthsegs = board.lengthsegs = 1
            board.transform = _cam_matrix(frame, frame.to_world(cpos))
            board.material = adapter.mtl_flat(P + "mtl_chart_board", (0.03, 0.03, 0.03))
            adapter.setup_ref_node(board, cast_shadows)
            rt.setUserProp(board, "lookdev_chart", chart["id"])
            eps = h * 0.003                       # patches just in front of the board
            for p in chart["patches"]:
                cell = lay["cells"].get((p["row"], p["col"]))
                if cell is None:
                    continue
                ppos = frame.to_world((cpos[0] + cell[0], cpos[1] + cell[1], cpos[2] + eps))
                patch = keep(rt.Plane())
                patch.name = "%schart_%02d_%s" % (P, p["id"], p["name"])
                patch.width = patch.length = lay["patch"]
                patch.widthsegs = patch.lengthsegs = 1
                patch.transform = _cam_matrix(frame, ppos)
                patch.material = adapter.mtl_flat(P + "mtl_cc_" + p["name"], p["rgb"])
                adapter.setup_ref_node(patch, cast_shadows)
                patch.parent = board
            board.parent = cam
            nodes.append(board)
    return nodes


def refs_state():
    """{items, corner, chart} of the built rig, or None."""
    st = _store()
    if st is None:
        return None
    raw = rt.getUserProp(st, UP_REFS)
    try:
        return json.loads(str(raw)) if not is_undefined(raw) else None
    except ValueError:
        return None


def update_refs(items=None, corner=None, chart=None, size=None):
    """
    Rebuilds only the balls / chart on the existing rig (no full rebuild): toggle each
    reference, move them to another corner, swap the chart or change their size
    (small / medium / large). Missing items are packed
    towards the corner automatically.
    """
    st, _dome = _require_rig()
    cam = _node(P + "cam")
    if cam is None:
        raise RuntimeError("Rig camera missing — rebuild the rig.")
    pname = rt.getUserProp(st, core.USER_PROP_PRESET)
    preset = core.load_preset("turntable_default" if is_undefined(pname) else str(pname))
    cur = refs_state() or _refs_settings(preset)
    if items is not None:
        cur["items"] = [i for i in core.REF_ITEMS if i in items]   # canonical order
    if corner is not None:
        cur["corner"] = corner
    if chart is not None:
        cur["chart"] = chart
    if size is not None:
        cur["size"] = _ref_size(size)
    cur.setdefault("size", "small")                 # rigs built before 0.10
    preset = core.merge(preset, {"refs": cur})

    # frame from the camera as it is now (refs are placed in camera space, so the current
    # turntable frame does not matter)
    tm = cam.transform
    hfov = math.radians(float(cam.fov))
    frame = core.CameraFrame(_v3(tm.row4), core._norm(_v3(tm.row1)), core._norm(_v3(tm.row2)),
                             core._norm(_v3(tm.row3)), _v3(tm.row4),
                             _prop_float(st, UP_DIST, 100.0), hfov,
                             core.vfov_from_hfov(hfov, _render_aspect()),
                             _prop_float(st, UP_RADIUS, 10.0))
    adapter = adapters.detect()
    with pymxs.undo(True, "Lookdev references"):
        for n in rig_nodes():
            name = str(n.name)
            if rt.isValidNode(n) and (name in REF_NAMES or name.startswith(P + "chart_")):
                rt.delete(n)
        lyr = _layer()

        def keep(node):
            lyr.addNode(node)
            return node

        nodes = _build_refs(adapter, frame, preset, cam, keep)
        rt.setUserProp(st, UP_REFS, json.dumps(cur))
    _freeze_layer()
    rt.redrawViews()
    return {"refs": nodes, "settings": cur, "log": list(adapter.log)}


# ---------------------------------------------------------------------------
# Background colour when the dome is hidden
# ---------------------------------------------------------------------------

def _restore_environment():
    st = _store()
    if st is None:
        return
    raw = rt.getUserProp(st, UP_PREV_ENV)
    if is_undefined(raw) or not str(raw):
        return
    try:
        prev = json.loads(str(raw))
        rt.backgroundColor = rt.Color(*prev["color"])
        rt.useEnvironmentMap = bool(prev["use_map"])
    except Exception:  # noqa: BLE001
        pass
    rt.setUserProp(st, UP_PREV_ENV, "")


def _apply_background_color(st, rgb):
    raw = rt.getUserProp(st, UP_PREV_ENV)
    if is_undefined(raw) or not str(raw):          # remember the scene setting once
        c = rt.backgroundColor
        rt.setUserProp(st, UP_PREV_ENV, json.dumps(
            {"color": [float(c.r), float(c.g), float(c.b)],
             "use_map": bool(rt.useEnvironmentMap)}))
    rt.backgroundColor = rt.Color(rgb[0] * 255.0, rgb[1] * 255.0, rgb[2] * 255.0)
    rt.useEnvironmentMap = False                  # an environment map would cover the colour


def background_color():
    """Linear rgb used behind the asset when the dome is hidden."""
    st = _store()
    default = (0.18, 0.18, 0.18)
    if st is None:
        return default
    raw = rt.getUserProp(st, UP_BG_COLOR)
    try:
        return tuple(float(v) for v in str(raw).split(","))[:3] if not is_undefined(raw) else default
    except ValueError:
        return default


def set_background_color(rgb):
    """Colour (linear, working space) seen in the render when the dome is hidden."""
    st, _dome = _require_rig()
    rt.setUserProp(st, UP_BG_COLOR, ",".join("%.6f" % v for v in rgb[:3]))
    if hdri_state()["bg_mode"] == "color":
        _apply_background_color(st, rgb)


def build(hdri, preset_name="turntable_default", nodes=None, set_viewport=True,
          overrides=None, camera=None, live=None, turntable=None):
    """
    Builds (or rebuilds) the lookdev rig around `nodes` (default: selection).

    If a camera is selected together with the asset, the rig uses its framing: LKD_cam is
    a copy of it (same transform and FOV) so the turntable never touches the original.

    hdri: library name, path to an .exr/.hdr, or core.HDRI.
    overrides: dict merged over the preset for this build only,
               e.g. {"turntable": {"enabled": False}, "ground": {"shadow_catcher": False}}.
    camera: rig camera options {orbit, elevation, distance, focal} (see camera_frame_custom);
            missing keys = preset. Ignored when a camera is selected with the asset.
    turntable: {enabled, start_frame, object_frames, hdri_frames, object_spin} over the preset.
    live: dome settings to start from, so a rebuild keeps them:
          {"rotation_delta": degrees over the HDRI's default rotation, "exposure": EV}.
    Returns a dict with the created nodes and the log of properties that could not be set.
    """
    src = list(nodes) if nodes is not None else list(rt.selection)
    geo, user_cam = _split_selection(src)
    if not geo:
        raise ValueError("Select at least one geometry object (not part of the rig).")

    hdri = _resolve_hdri(hdri)
    preset = core.merge(core.load_preset(preset_name), overrides)
    adapter = adapters.detect()
    ws = preset["working_space"]
    aspect = _render_aspect()

    bmin, bmax = _bounds(geo)
    cam_used = None
    if user_cam is not None:
        frame = _frame_from_camera(user_cam, bmin, bmax, aspect)
    else:
        frame, cam_used = camera_frame_custom(bmin, bmax, preset, aspect, camera)
    cast_shadows = bool(preset["refs"].get("cast_shadows", False))

    rig = {"adapter": adapter.name, "hdri": hdri.name, "preset": preset["_name"],
           "camera_source": str(user_cam.name) if user_cam is not None else None,
           "nodes": [], "refs": [], "warnings": []}

    with pymxs.undo(True, "Lookdev Rig"):
        remove_rig()
        _ensure_ms_defs()
        lyr = _layer()

        def keep(node):
            lyr.addNode(node)
            rig["nodes"].append(node)
            return node

        # Store: remembers the asset (and its materials while clay is on)
        store = keep(rt.Dummy())
        store.name = STORE_NAME
        store.boxsize = _p3((frame.radius * 0.05,) * 3)
        rt.custAttributes.add(store, rt.LKD_ClayStoreCA)
        rt.LKD_setAssets(store, geo)
        rt.setUserProp(store, core.USER_PROP_PRESET, preset["_name"])
        store.isHidden = True

        # Root at the asset centre
        root = keep(rt.Dummy())
        root.name = P + "root"
        root.boxsize = _p3((frame.radius * 0.25,) * 3)
        root.position = _p3(frame.target)

        # Camera (automatic framing, or a copy of the selected camera)
        cam = keep(rt.Freecamera())
        cam.name = P + "cam"
        set_prop(cam, "fovType", 1)                 # horizontal FOV
        cam.fov = math.degrees(frame.hfov)
        cam.transform = _cam_matrix(frame)
        cam.parent = root

        # HDRI spin pivot + dome
        spin = keep(rt.Dummy())
        spin.name = SPIN_NAME
        spin.boxsize = _p3((frame.radius * 0.15,) * 3)
        spin.position = _p3(frame.target)
        spin.parent = root
        intensity = hdri.intensity * float(preset["light"].get("intensity", 1.0))
        dome = keep(adapter.create_dome(hdri.path, intensity, DOME_NAME))
        dome.position = _p3(frame.target)
        dome.parent = spin

        # Shadow catcher (orbits with the rig: ground and light stay fixed to the camera,
        # exactly like a real object turning on a turntable)
        if preset["ground"].get("shadow_catcher", True):
            try:
                mtl_ground = adapter.mtl_shadow_catcher(P + "mtl_shadow_catcher")
            except NotImplementedError as exc:
                rig["warnings"].append("No shadow catcher: %s" % exc)
            else:
                g = core.ground_plane(bmin, bmax, preset, up_axis=UP_AXIS)
                ground = keep(rt.Plane())
                ground.name = P + "shadow_catcher"
                ground.width = ground.length = g["size"]
                ground.widthsegs = ground.lengthsegs = 1
                ground.position = _p3(g["pos"])
                ground.material = mtl_ground
                ground.castShadows = False
                ground.receiveShadows = True
                ground.parent = root
                rig["ground"] = ground

        # References (balls + chart), parented to the camera
        rt.setUserProp(store, UP_DIST, frame.distance)
        rt.setUserProp(store, UP_RADIUS, frame.radius)
        rt.setUserProp(store, UP_CAM, json.dumps(cam_used) if cam_used else "")
        rt.setUserProp(store, UP_CAM_SRC, str(user_cam.name) if user_cam is not None else "")
        rig["refs"] = _build_refs(adapter, frame, preset, cam, keep)
        rt.setUserProp(store, UP_REFS, json.dumps(_refs_settings(preset)))

        # HDRI rotation + turntable
        live = live or {}
        rot = hdri.rotation_offset + float(live.get("rotation_delta") or 0.0)
        rot = (rot + 180.0) % 360.0 - 180.0
        ev = float(live.get("exposure") or 0.0)
        _set_z_rotation(dome.name, rot)
        _tag_hdri(store, hdri)
        rt.setUserProp(store, UP_ROT, rot)
        rt.setUserProp(store, UP_ROT_DEF, hdri.rotation_offset)
        rt.setUserProp(store, UP_EV, ev)
        rt.setUserProp(store, UP_BASE, intensity)
        if ev:
            adapter.set_dome_intensity(dome, intensity * (2.0 ** ev))
        rt.setUserProp(store, UP_BG, 1)
        tt = _tt_options(preset, turntable)
        rt.setUserProp(store, UP_TT, json.dumps(tt))
        if tt["enabled"]:
            timing = _timing(tt)
            _animate_turntable(root.name, spin.name, timing)
            rig["render_range"] = (timing.start, max(timing.hdri_end - 1, timing.start))

        # Tag the asset so the same setup can be rebuilt in another DCC
        for n in geo:
            rt.setUserProp(n, core.USER_PROP_HDRI, hdri.name)
            rt.setUserProp(n, core.USER_PROP_PRESET, preset["_name"])

        rig.update({"root": root, "camera": cam, "dome": dome, "store": store,
                    "frame": frame})
        adapter.after_build(rig)

    if preset["clay"].get("enabled", False):
        rig["clay"] = set_clay(True)

    bg = preset.get("background") or {}
    if bg.get("color") is not None:
        rt.setUserProp(_store(), UP_BG_COLOR, ",".join("%.6f" % v for v in bg["color"][:3]))
    if bg.get("mode", "hdri") != "hdri":
        try:
            set_background_mode(bg["mode"])
        except Exception as exc:  # noqa: BLE001
            rig["warnings"].append("Background: %s" % exc)
    _freeze_layer()

    if set_viewport:
        rt.viewport.setCamera(cam)
        rt.redrawViews()

    rig["log"] = list(adapter.log)
    if adapter.log or rig["warnings"]:
        print("[Lookdev Rig] %s:" % adapter.label)
        for line in rig["warnings"] + adapter.log:
            print(line)
    return rig


# ---------------------------------------------------------------------------
# Render queue: several HDRIs, beauty and / or clay, one call
# ---------------------------------------------------------------------------

RANGES = ("full", "object", "still")
PASSES = ("beauty", "clay")


def _safe(name):
    import re
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "hdri"


def render_output_default():
    """(folder, stem, separator, extension) from the scene's render output (Set Render of
    the toolbar), else <folder of the .max>\\lookdev_renders and the scene name."""
    import re
    out = str(rt.rendOutputFilename or "")
    if out:
        folder, fn = os.path.split(out)
        stem, ext = os.path.splitext(fn)
        m = re.match(r"^(.*?)([._]?)$", stem)
        return folder, m.group(1) or "lookdev", m.group(2) or "_", ext or ".exr"
    scene = str(rt.maxFilePath or "")
    name = os.path.splitext(str(rt.maxFileName or ""))[0] or "lookdev"
    return (os.path.join(scene, "lookdev_renders") if scene else ""), name, "_", ".exr"


def render_frames(range_mode="full"):
    """(first, last) frame of the rig for a range: full turntable, object turn only, or a still."""
    tt = turntable_state()
    if tt is None:
        raise RuntimeError("Build the rig first.")
    t = _timing(tt)
    if not tt["enabled"]:
        try:                                         # no turntable: the frame on the time slider
            f = int(rt.execute("((currentTime as integer) / TicksPerFrame)"))
        except (TypeError, ValueError):
            f = t.start
        return f, f
    if range_mode == "still":
        return t.start, t.start
    if range_mode == "object" and t.object_end > t.start:
        return t.start, t.object_end - 1
    return t.start, max(t.hdri_end - 1, t.start)


def render_plan(hdris, passes=("beauty",), out_dir=None, stem=None, sep=None, ext=None):
    """[(hdri, pass, file)] — one sequence per HDRI and pass:
    <out>\\<stem>_<hdri>_<pass>\\<stem>_<hdri>_<pass><sep><ext>."""
    d_dir, d_stem, d_sep, d_ext = render_output_default()
    out_dir, stem = out_dir or d_dir, stem or d_stem
    sep, ext = d_sep if sep is None else sep, ext or d_ext
    if not out_dir:
        raise ValueError("No output folder: save the scene, use Set Render, or pick a folder.")
    plan = []
    for h in hdris:
        h = _resolve_hdri(h)
        for ps in [x for x in PASSES if x in passes]:
            base = "%s_%s_%s" % (stem, _safe(h.name.split("/")[-1]), ps)
            plan.append((h, ps, os.path.join(out_dir, base, base + sep + ext)))
    return plan


def _redirect_outputs(folder, base, sep):
    """Points the render elements / V-Ray raw / split outputs that are ON to this item's folder.
    Returns a function that puts the scene's paths back."""
    undo = []
    try:
        mgr = rt.maxOps.GetCurRenderElementMgr()
        for i in range(mgr.NumRenderElements()):
            el = mgr.GetRenderElement(i)
            if not el.enabled:
                continue
            old = mgr.GetRenderElementFilename(i)
            name = _safe(el.elementName)
            mgr.SetRenderElementFilename(i, os.path.join(folder, "%s_%s%s.exr" % (base, name, sep)))
            undo.append(lambda i=i, old=old: mgr.SetRenderElementFilename(i, old))
    except Exception as exc:  # noqa: BLE001
        print("[Lookdev Rig] render elements: %s" % exc)
    r = rt.renderers.current
    for flag, prop in (("output_saveRawFile", "output_rawFileName"),
                       ("output_splitgbuffer", "output_splitfilename")):
        try:
            if getattr(r, flag, False):
                old = getattr(r, prop)
                setattr(r, prop, os.path.join(folder, "%s%s.exr" % (base, sep)))
                undo.append(lambda prop=prop, old=old: setattr(r, prop, old))
        except Exception as exc:  # noqa: BLE001
            print("[Lookdev Rig] V-Ray output: %s" % exc)

    def restore():
        for f in reversed(undo):
            try:
                f()
            except Exception:  # noqa: BLE001
                pass
    return restore


def _render_sequence(path, first, last):
    """Renders LKD_cam over first..last to path (numbered). True if the user cancelled."""
    res = rt.execute("""
(
    local c = false
    render camera:(getNodeByName {cam}) fromframe:{a} toframe:{b} outputfile:{f} \
        vfb:true quiet:true renderElements:true cancelled:&c
    c
)
""".format(cam=_ms_str(P + "cam"), a=int(first), b=int(last), f=_ms_str(path)))
    return bool(res) and str(res).lower() == "true"


def render_queue(hdris, passes=("beauty",), range_mode="full", rotation_delta=None,
                 exposure=None, out_dir=None, stem=None, progress=None):
    """
    Renders the rig once per HDRI and pass (beauty / clay), each to its own sequence, with
    the same turn over each HDRI's default rotation and the same EV (default: the rig's now).
    The render elements / V-Ray outputs that are on go to each item's folder too.
    The rig's HDRI, rotation, EV, clay and the scene's output paths are put back after.
    progress(i, n, text) -> False stops the queue. Returns {"done": [paths], "cancelled": bool}.
    """
    st, _dome = _require_rig()
    state = hdri_state()
    rot_delta = state["rotation"] - state["rotation_default"] if rotation_delta is None else rotation_delta
    ev = state["exposure"] if exposure is None else exposure
    plan = render_plan(hdris, passes, out_dir=out_dir, stem=stem)
    if not plan:
        raise ValueError("Nothing to render: pick at least one HDRI and one pass.")
    first, last = render_frames(range_mode)
    back_hdri, back_rot, back_ev, back_clay = _state_hdri(), state["rotation"], state["exposure"], clay_is_on()
    done, cancelled = [], False
    try:
        for i, (h, ps, path) in enumerate(plan):
            if progress is not None and progress(i, len(plan), "%s · %s" % (h.label, ps)) is False:
                cancelled = True
                break
            if _state_hdri().path != h.path:
                set_hdri(h)
            set_rotation(((h.rotation_offset + rot_delta) + 180.0) % 360.0 - 180.0)
            set_exposure(ev)
            set_clay(ps == "clay")
            folder = os.path.dirname(path)
            os.makedirs(folder, exist_ok=True)
            base = os.path.basename(folder)
            restore = _redirect_outputs(folder, base, os.path.splitext(os.path.basename(path))[0][len(base):])
            try:
                cancelled = _render_sequence(path, first, last)
            finally:
                restore()
            done.append(path)
            if cancelled:
                break
    finally:
        set_clay(back_clay)
        if _state_hdri().path != back_hdri.path:
            set_hdri(back_hdri)
        set_rotation(back_rot)
        set_exposure(back_ev)
        rt.redrawViews()
    if progress is not None:
        progress(len(plan), len(plan), "cancelled" if cancelled else "done")
    return {"done": done, "cancelled": cancelled, "frames": (first, last), "plan": plan}


# ---------------------------------------------------------------------------
# The library as a collection for any dome in the scene (not only the rig's)
# ---------------------------------------------------------------------------

def _dome_kind(node):
    """'vray' / 'arnold' / 'generic' for a dome light, None for anything else."""
    cls = str(rt.classOf(node))
    if cls == "VRayLight":
        t = rt.getProperty(node, "type") if rt.isProperty(node, "type") else None
        return "vray" if t == 1 else None                       # 1 = dome
    if cls == "Arnold_Light":
        from .adapters.arnold import ARNOLD_SKYDOME
        for p in ("shapeType", "shape_type", "type"):
            if rt.isProperty(node, p):
                return "arnold" if int(rt.getProperty(node, p)) == ARNOLD_SKYDOME else None
        return None
    # other engines (Corona, Redshift, …): a light with a texture slot
    if rt.superClassOf(node) == rt.light and any(rt.isProperty(node, p) for p in adapters.base.RenderAdapter.TEXMAP_PROPS):
        return "generic"
    return None


def _new_hdri_map(kind, path, name):
    log = []
    if kind == "arnold":
        return adapters.arnold.ArnoldAdapter()._hdri_map(path, name)
    cls = max_class("VRayBitmap", "VRayHDRI") if kind == "vray" else None
    if cls is not None:
        tex = cls()
        set_first(tex, ("HDRIMapName", "filename"), path, log)
        set_prop(tex, "mapType", 2, log)                         # 2 = spherical
    else:
        tex = rt.Bitmaptexture()
        tex.filename = path
        tex.coords.mappingType = 1                               # Environ
        tex.coords.mapping = 0                                   # Spherical Environment
    tex.name = name + "_map"
    return tex


def apply_hdri_to_nodes(path, nodes=None):
    """
    Puts the HDRI `path` on the dome lights among `nodes` (default: the selection), rig or not:
    the file of the texture the dome already has changes (its mapping, rotation and other
    settings stay); a dome without a texture gets a spherical map with it.
    Returns (names of the domes changed, names of the nodes skipped).
    """
    def colour_off(n, kind):
        if kind == "arnold":
            set_first(n, ("useColor", "use_color"), False, [])
    return _apply_map(path, nodes, _dome_kind, _new_hdri_map, "Apply HDRI", colour_off)


# ---------------------------------------------------------------------------
# Light textures on area lights (softboxes, strips…)
# ---------------------------------------------------------------------------

# Arnold_Light shapes that take a light texture: quad, disk, cylinder, mesh
ARNOLD_AREA_SHAPES = (3, 4, 5, 8)
VRAY_DOME = 1                      # VRayLight type: 0 plane, 1 dome, 2 sphere, 3 mesh, 4 disc


def _area_light_kind(node):
    """'vray' / 'arnold' / 'generic' for a light that takes a light texture, None otherwise."""
    cls = str(rt.classOf(node))
    if cls == "VRayLight":
        t = rt.getProperty(node, "type") if rt.isProperty(node, "type") else 0
        return None if t == VRAY_DOME else "vray"
    if cls == "Arnold_Light":
        for p in ("shapeType", "shape_type", "type"):
            if rt.isProperty(node, p):
                return "arnold" if int(rt.getProperty(node, p)) in ARNOLD_AREA_SHAPES else None
        return None
    if _dome_kind(node):            # any other engine's dome: that is the HDRI library's job
        return None
    if rt.superClassOf(node) == rt.light and any(rt.isProperty(node, p) for p in adapters.base.RenderAdapter.TEXMAP_PROPS):
        return "generic"            # Corona, Redshift… area lights with a texture slot
    return None


def _new_light_map(kind, path, name):
    """A map that follows the light's own UVs (not an environment projection)."""
    log = []
    if kind == "arnold":
        ai_image = max_class("ai_image")
        if ai_image is not None:
            tex = ai_image()
            set_first(tex, ("filename", "fileName"), path, log)
            tex.name = name + "_tex"
            return tex
    cls = max_class("VRayBitmap", "VRayHDRI") if kind == "vray" else None
    if cls is not None:
        tex = cls()
        set_first(tex, ("HDRIMapName", "filename"), path, log)
        set_prop(tex, "mapType", 4, log)                         # 4 = 3ds Max standard (UVW)
    else:
        tex = rt.Bitmaptexture()
        tex.filename = path                                      # default: explicit UVW
    tex.name = name + "_tex"
    return tex


def _apply_map(path, nodes, kind_of, new_map, label, on_new=None):
    """
    Shared by HDRIs on domes and light textures on area lights: the file of the texture the
    light already has changes (mapping and other settings stay); a light without a texture
    gets `new_map(kind, path, name)` and its texture switched on.
    """
    path = os.path.normpath(str(path))
    done, skipped = [], []
    targets = list(nodes) if nodes is not None else list(rt.selection)
    with pymxs.undo(True, label):
        for n in targets:
            kind = kind_of(n)
            if kind is None:
                skipped.append(str(n.name))
                continue
            tex = None
            for p in adapters.base.RenderAdapter.TEXMAP_PROPS:
                if rt.isProperty(n, p):
                    v = rt.getProperty(n, p)
                    if not is_undefined(v):
                        tex = v
                        break
            ok = False
            if tex is not None:
                ok = set_first(tex, adapters.base.RenderAdapter.FILENAME_PROPS, path, []) is not None
                if ok:
                    set_first(n, ("texmap_on", "texmapOn", "use_texmap", "useTexmap"), True, [])
            if not ok:
                tex = new_map(kind, path, str(n.name))
                ok = set_first(n, adapters.base.RenderAdapter.TEXMAP_PROPS, tex, []) is not None
                set_first(n, ("texmap_on", "texmapOn", "use_texmap", "useTexmap"), True, [])
                if on_new:
                    on_new(n, kind)
            (done if ok else skipped).append(str(n.name))
    rt.redrawViews()
    return done, skipped


def apply_light_texture_to_nodes(path, nodes=None):
    """
    Puts the light texture `path` on the area lights among `nodes` (default: the selection):
    V-Ray Plane / Disc / Sphere / Mesh, Arnold Quad / Disk / Cylinder / Mesh, or any other
    engine's light with a texture slot. Domes are skipped (HDRIs go there).
    Intensity stays. In V-Ray the texture replaces the light colour by itself; in Arnold
    the light's own colour is switched off so the texture gives it.
    Returns (names of the lights changed, names of the nodes skipped).
    """
    def colour_off(n, kind):
        if kind == "arnold":
            set_first(n, ("useColor", "use_color"), False, [])
    return _apply_map(path, nodes, _area_light_kind, _new_light_map, "Apply light texture", colour_off)


def stored_settings(node):
    """(hdri, preset) stored on an asset by a previous build, or (None, None)."""
    h = rt.getUserProp(node, core.USER_PROP_HDRI)
    p = rt.getUserProp(node, core.USER_PROP_PRESET)
    return (None if is_undefined(h) else str(h), None if is_undefined(p) else str(p))
