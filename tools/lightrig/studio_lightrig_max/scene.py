"""
Light Rig for 3ds Max — reads and writes the scene's lights.

    from studio_lightrig_max import scene
    lights = scene.read_lights()                       # every light of the scene
    scene.publish(root, "SEQ105_INT_noche", nodes)     # new version of the rig
    scene.sync(rig)                                    # shot ← rig, overrides kept

What a light remembers (user props, saved with the .max):
    lightrig_id         stable id — the same light in every shot of the sequence
    lightrig_rig        rig name it belongs to
    lightrig_version    rig version last synced / published
    lightrig_overrides  JSON list of the keys this shot keeps as its own (sync skips them)

Properties are read generically (getPropNames), so any V-Ray light (VRayLight plane /
dome / sphere / mesh / disc, VRaySun, VRayIES, VRayAmbientLight) and the standard lights
travel without a per-class list. What isn't a plain value, colour, point, enum name,
texture map or list of nodes is skipped.
"""

import json
import os
import re
import sys
import uuid

import pymxs

rt = pymxs.runtime

_SHARED = os.path.join(os.environ.get("STUDIO_TOOLBAR_ROOT", r"T:\.studio-toolbar"), "shared", "python")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

from studio_lighting import rig as R      # noqa: E402

UP_ID, UP_RIG, UP_VER, UP_OVR = "lightrig_id", "lightrig_rig", "lightrig_version", "lightrig_overrides"
UP_ONLY = "lightrig_shot_only"       # "1": a light only this shot has (the key shot doesn't publish it)
UP_FROM = "lightrig_from"            # the rig light's id a shot took out of the rig for itself

# never stored: follow from other values, or are the node's business
SKIP_PROPS = {"targetdistance", "target_distance", "nodes", "baseobject"}
# set first: they change which other properties exist / matter
FIRST_PROPS = ("type", "targeted", "light_type", "on", "enabled")
LAYER_PREFIX = "LGT_"


# ── helpers ──────────────────────────────────────────────────────────────────
def _undef(v):
    return v is None or str(v) == "undefined"


def _cls(v):
    try:
        return rt.classOf(v)
    except Exception:  # noqa: BLE001
        return None


def is_light(node):
    try:
        return rt.superClassOf(node) == rt.light and str(rt.classOf(node)) != "Targetobject"
    except Exception:  # noqa: BLE001
        return False


PARK = "lightrig_parked_v1"


def is_parked(node):
    return get_tag(node, PARK).startswith(str(int(node.handle)) + "/")


def scene_light_nodes():
    return [o for o in all_light_nodes() if not is_parked(o)]


def all_light_nodes():
    return [o for o in rt.objects if is_light(o)]


def _prop_names(obj):
    try:
        return [str(n).lstrip("#") for n in rt.getPropNames(obj)]
    except Exception:  # noqa: BLE001
        return []


def _get(obj, p):
    try:
        return rt.getProperty(obj, p)
    except Exception:  # noqa: BLE001
        return None


def units():
    try:
        return {"type": str(rt.units.SystemType), "scale": float(rt.units.SystemScale)}
    except Exception:  # noqa: BLE001
        return {}


# ── value conversion ─────────────────────────────────────────────────────────
def to_json(v, key="", depth=0):
    """Max value → JSON value, or None when it doesn't travel."""
    if isinstance(v, bool) or isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        return v
    if _undef(v):
        return None
    c = _cls(v)
    if c == rt.Color:
        return {"color": [float(v.r), float(v.g), float(v.b)]}
    if c == rt.Point3:
        return {"point3": [float(v.x), float(v.y), float(v.z)]}
    if c == rt.Name:
        return {"name": str(v).lstrip("#")}
    try:
        if depth == 0 and rt.superClassOf(v) == rt.textureMap:
            props = {}
            for p in _prop_names(v):
                j = to_json(_get(v, p), p, depth=1)
                if j is not None and not (isinstance(j, dict) and "map" in j):
                    props[p] = j
            return {"map": str(c), "mapname": str(getattr(v, "name", "")), "props": props}
    except Exception:  # noqa: BLE001
        pass
    if c == rt.Array:
        items = list(v)
        if items and all(rt.isValidNode(n) for n in items):
            return {"nodes": [str(n.name) for n in items]}
        if not items and ("list" in key.lower() or "exclu" in key.lower() or "inclu" in key.lower()):
            return {"nodes": []}
    return None


def from_json(j, current=None, log=None):
    """JSON value → Max value. current: the value it replaces (a map of the same class is reused)."""
    if not isinstance(j, dict):
        return j
    if "color" in j:
        return rt.Color(*j["color"][:3])
    if "point3" in j:
        return rt.Point3(*j["point3"])
    if "name" in j:
        return rt.Name(j["name"])
    if "nodes" in j:
        arr = rt.Array()
        for n in j["nodes"]:
            node = rt.getNodeByName(n)
            if _undef(node):
                if log is not None:
                    log.append("  ! include / exclude: '%s' is not in this shot" % n)
                continue
            rt.append(arr, node)
        return arr
    if "map" in j:
        m = current if (not _undef(current) and str(_cls(current)) == j["map"]) else None
        if m is None:
            cls = getattr(rt, j["map"], None)
            if cls is None:
                if log is not None:
                    log.append("  ! map class %s not found" % j["map"])
                return None
            m = cls()
            if j.get("mapname"):
                m.name = j["mapname"]
        for p, v in (j.get("props") or {}).items():
            _set(m, p, from_json(v), log)
        return m
    return None


def _set(obj, p, value, log=None):
    if value is None:
        return False
    try:
        rt.setProperty(obj, p, value)
        return True
    except Exception as e:  # noqa: BLE001
        if log is not None:
            log.append("  ! %s.%s: %s" % (getattr(obj, "name", "?"), p, str(e).splitlines()[0][:80]))
        return False


# ── tags (user props) ────────────────────────────────────────────────────────
def get_tag(node, key, default=""):
    try:
        v = rt.getUserPropVal(node,key,asString=True)
    except (AttributeError,TypeError):
        v = rt.getUserProp(node,key)
    return default if _undef(v) else str(v)


def set_tag(node, key, value):
    rt.setUserProp(node, key, str(value))


def get_overrides(node):
    try:
        v = json.loads(get_tag(node, UP_OVR, "[]") or "[]")
        return [str(k) for k in v] if isinstance(v, list) else []
    except ValueError:
        return []


def set_overrides(node, keys):
    set_tag(node, UP_OVR, json.dumps(sorted(set(keys))))


def new_id():
    return uuid.uuid4().hex[:12]


# ── read ─────────────────────────────────────────────────────────────────────
def _matrix(tm):
    rows = (tm.row1, tm.row2, tm.row3, tm.row4)
    return [float(c) for r in rows for c in (r.x, r.y, r.z)]


# ── Render Passes (tools/renderpasses): while a pass is on, what it changed reads as in Base ──
def active_pass():
    """(name, {element: enabled in Base}) of the render pass that is on; ("", {}) in Base."""
    try:
        d = json.loads(_file_prop("stm_render_passes_v1", "") or "{}")
        return str(d.get("active") or ""), {k: v[0] for k, v in (d.get("el") or {}).items()}
    except (ValueError, TypeError, AttributeError, IndexError):
        return "", {}


def _pass_base(node):
    """{property: Base value} of a light the active render pass changed."""
    raw = get_tag(node, "stm_pass")
    try:
        return {k: v[0] for k, v in json.loads(raw)["l"].items()} if raw else {}
    except (ValueError, TypeError, KeyError, IndexError):
        return {}


def read_light(node):
    params = {}
    for p in _prop_names(node):
        if p.lower() in SKIP_PROPS:
            continue
        j = to_json(_get(node, p), p)
        if j is not None:
            params[p] = j
    if str(_cls(node)).casefold()=="vraylight":
        # Some plugin versions expose these through getProperty only.
        known = {k.casefold().replace("_","") for k in params}
        for key in ("normalizeColor","multiplier"):
            if key.casefold() not in known:
                value = _get(node,key)
                if isinstance(value,(float,int)):
                    params[key] = value
    params.update((k, v) for k, v in _pass_base(node).items() if k in params)
    tgt = _get(node, "target")
    parent = node.parent
    try:
        layer = str(node.layer.name)
    except Exception:  # noqa: BLE001
        layer = ""
    return {
        "id": get_tag(node, UP_ID),
        "name": str(node.name),
        "layer": layer,
        "class": str(rt.classOf(node)),
        R.TRANSFORM: _matrix(node.transform),
        R.TARGET: None if _undef(tgt) else [float(tgt.pos.x), float(tgt.pos.y), float(tgt.pos.z)],
        R.PARENT: None if _undef(parent) else str(parent.name),
        "params": params,
        "rig": get_tag(node, UP_RIG),
        "version": get_tag(node, UP_VER),
        "overrides": get_overrides(node),
        "shot_only": get_tag(node, UP_ONLY) == "1",
        "from": get_tag(node, UP_FROM),
    }


def read_lights(nodes=None, include_mix=False):
    """Lights of the scene (or of nodes). A copied light (Shift+drag) has its original's id:
    only the first keeps it, the copy reads as untracked until it is published."""
    out, seen = [], set()
    for n in (nodes if nodes is not None else scene_light_nodes()):
        if not is_light(n):
            continue
        d = read_light(n)
        if not include_mix and d["rig"].startswith("@mix/"):
            continue
        if d["id"] in seen:
            d.update(id="", rig="", overrides=[], duplicate=True)
        elif d["id"]:
            seen.add(d["id"])
        d["_node"] = n
        out.append(d)
    return out


def node_by_id(light_id):
    for n in scene_light_nodes():
        if get_tag(n, UP_ID) == light_id:
            return n
    return None


# ── write ────────────────────────────────────────────────────────────────────
def _layer(rig_name):
    return _layer_named(LAYER_PREFIX + rig_name)


def _layer_named(name):
    lyr = rt.LayerManager.getLayerFromName(name)
    if _undef(lyr):
        lyr = rt.LayerManager.newLayerFromName(name)
    return lyr


def _tm(values):
    return rt.Matrix3(*(rt.Point3(*values[i:i+3]) for i in range(0,12,3)))


def record_links(rig, lights):
    """Keep world values for old readers. Store each ancestor as an independent fallback."""
    nodes = {d["id"]: d["_node"] for d in lights}
    for light in rig["lights"]:
        node = nodes.get(light["id"])
        if node is None:
            continue
        chain = []
        parent = node.parent
        while not _undef(parent):
            if len(chain) >= 128:
                raise ValueError("Invalid light hierarchy: "+str(node.name))
            inv = rt.inverse(parent.transform)
            item = {"name":str(parent.name), "local":_matrix(node.transform * inv)}
            if light.get(R.TARGET):
                pt = rt.Point3(*light[R.TARGET]) * inv
                item["aim"] = [float(pt.x),float(pt.y),float(pt.z)]
            chain.append(item)
            parent = parent.parent
        if chain:
            light["parent_chain"] = chain
    return rig


def _unique(name):
    try:
        hits = list(rt.getNodeByName(name, exact=True, all=True))
        return hits[0] if len(hits)==1 else None
    except (TypeError, AttributeError):
        hits = [n for n in rt.objects if str(n.name).casefold()==name.casefold()]
        return hits[0] if len(hits)==1 else None


def placed(light, log=None, root=False):
    chain = light.get("parent_chain") or []
    if not chain:
        if log is not None and light.get(R.PARENT):
            log.append("  ! %s: legacy world transform. Republish in the key shot for relative placement." % light["name"])
        return light
    for item in (reversed(chain) if root else chain):
        parent = _unique(item["name"])
        if _undef(parent):
            continue
        out = dict(light)
        out[R.PARENT] = str(parent.name)
        out[R.TRANSFORM] = _matrix(_tm(item["local"]) * parent.transform)
        if item.get("aim"):
            p = rt.Point3(*item["aim"]) * parent.transform
            out[R.TARGET] = [float(p.x),float(p.y),float(p.z)]
        if log is not None and item is not chain[0]:
            log.append("  %s linked to ancestor %s" % (light["name"],parent.name))
        return out
    if log is not None:
        log.append("  ! %s: no unique ancestor. Keeping current placement." % light["name"])
    return None


def _near(a, b):
    return len(a) == len(b) and all(abs(x-y) <= R.TOL_POS for x,y in zip(a,b))


def _aim_basis(light):
    """Express all three world rows in the target's world-up frame.
    Keeps roll, scale and handedness. At a pole there is no unique right axis.
    """
    def unit(v):
        length = sum(x*x for x in v)**0.5
        return [x/length for x in v] if length > 1e-6 else None

    tm, aim = light.get(R.TRANSFORM), light.get(R.TARGET)
    if not tm or not aim:
        return None
    forward = unit([a-b for a,b in zip(aim,tm[9:])])
    if not forward:
        return None
    x,y,z = forward
    right = unit([y,-x,0.0])
    if not right:
        return None
    a,b,_ = right
    up = [-b*z,a*z,b*x-a*y]
    return [sum(u*v for u,v in zip(tm[i:i+3],axis))
            for i in (0,3,6) for axis in (right,up,forward)]


def _comparison(light, here, expected):
    """Comparison only. Never feed a target controller's evaluated rows back to Sync."""
    chain = light.get("parent_chain")
    if not chain or not here or not expected or here.get(R.PARENT) != expected.get(R.PARENT):
        return expected
    item = next((p for p in chain if p["name"] == here.get(R.PARENT)), None)
    if not item or not here.get(R.TRANSFORM):
        return expected
    parent = _unique(item["name"])
    if _undef(parent):
        return expected
    try:
        inv = rt.inverse(parent.transform)
        local = _matrix(_tm(here[R.TRANSFORM]) * inv)
    except (RuntimeError, ValueError):
        return expected
    ref = dict(expected)
    if item.get("aim") and here.get(R.TARGET):
        pt = rt.Point3(*here[R.TARGET]) * inv
        if _near(item["aim"], [pt.x,pt.y,pt.z]):
            ref[R.TARGET] = here[R.TARGET]
    if _near(local[9:],item["local"][9:]):
        same = _near(local[:9],item["local"][:9])
        if not same and item.get("aim"):
            source, current = _aim_basis(light), _aim_basis(here)
            same = source and current and _near(source,current)
        if same:
            ref[R.TRANSFORM] = here[R.TRANSFORM]
    return ref


def placement_keys(light, here, expected):
    return R.changed_keys(_comparison(light, here, expected), here)


def placement_diff(rig, lights):
    if not rig:
        return R.diff(rig,lights)
    live = {l["id"]:l for l in lights if l.get("id")}
    expected, inherited = [], {}
    for light in rig["lights"]:
        uid = light["id"]
        here = live.get(uid)
        original = placed(light)
        ref = _comparison(light, here, original)
        if ref is not original and here.get("overrides"):
            inherited[uid] = (set(R.changed_keys(original,here)) - set(R.changed_keys(ref,here)))
        expected.append(ref or light)
    rows = R.diff(dict(rig,lights=expected),lights)
    for row in rows:
        if row["id"] in inherited:
            row["_inherited_pose"] = inherited[row["id"]]
    return rows


def clear_inherited_pose(rows):
    """Only retire flags proven to come from the old world comparison."""
    changed = False
    for row in rows:
        stale = row.get("_inherited_pose")
        if not stale or POSE.intersection(row["changed"] + row["overridden"]):
            continue
        here = row["scene"]
        keys = set(here.get("overrides") or ())
        if keys & stale and not POSE.issubset(keys):
            set_overrides(here["_node"],keys-stale)
            here["overrides"] = sorted(keys-stale)
            changed = True
    return changed


POSE = {R.TRANSFORM,R.PARENT,R.TARGET}


def _light_keys(light, group):
    params = set(light.get("params") or {})
    strength = {k for k in params if k.lower().replace("_","") in
                ("intensity","multiplier","power","luminousflux","intensitymultiplier",
                 "intensityvalue","lightintensity","exposure","intensitymult","strength")}
    if group in ("pose","root"):
        return POSE
    if group == "layer":
        return {R.LAYER}
    if group == "intensity":
        return strength
    return params - strength - {"targeted","target","target_distance","targetDistance"}


def restore_group(rig, ids, group):
    log, count, error = [], 0, None
    with pymxs.undo(True,"Light Rig - Restore "+group):
        try:
            for light in rig["lights"]:
                if light["id"] not in ids:
                    continue
                node = node_by_id(light["id"])
                if node is None:
                    continue
                source = light
                if group=="root" and not light.get("parent_chain"):
                    log.append("  ! No published hierarchy for "+light["name"])
                    continue
                if group in ("pose","root"):
                    source = placed(light,log,root=group=="root")
                    if source is None:
                        continue
                    if source.get(R.PARENT) and _undef(_unique(source[R.PARENT])):
                        log.append("  ! Missing parent for "+light["name"])
                        continue
                keys = _light_keys(source,group)
                values = {k:v for k,v in R.light_values(source).items() if k in keys}
                if not values:
                    log.append("  ! No matching settings on "+light["name"])
                    continue
                applied = write_light(node,values,log)
                overrides = set(get_overrides(node)) - applied
                if group=="root" and source.get(R.PARENT)!=light.get(R.PARENT):
                    overrides.update(POSE)
                set_overrides(node,list(overrides))
                count += bool(applied)
        except Exception as exc:
            error = str(exc)
            raise
    if error is not None:
        raise RuntimeError(error)
    return ["Restored %s on %d light(s)" % (group,count)] + log


def create_light(rig_light, rig_name, log):
    cls = getattr(rt, rig_light.get("class", ""), None)
    if cls is None:
        log.append("  ! %s: class %s not available (renderer not loaded?)" % (rig_light.get("name"), rig_light.get("class")))
        return None
    node = cls()
    node.name = rig_light.get("name") or "LGT_light"
    move_to_layer(node,rig_light.get("layer") or LAYER_PREFIX + rig_name)
    set_tag(node, UP_ID, rig_light["id"])
    return node


def rename(node, name):
    """Renames a light and its target (<name>.Target)."""
    if not name or str(node.name) == name:
        return False
    node.name = name
    tgt = _get(node, "target")
    if not _undef(tgt):
        try:
            tgt.name = name + ".Target"
        except Exception:  # noqa: BLE001
            pass
    return True


def move_to_layer(node, layer_name):
    if not layer_name:
        return False
    lyr = _layer_named(layer_name)
    moved = False
    for member in (node,_get(node,"target")):
        if _undef(member):
            continue
        current = getattr(getattr(member,"layer",None),"name","")
        if str(current).casefold() != layer_name.casefold():
            lyr.addNode(member)
            if str(member.layer.name).casefold() != layer_name.casefold():
                raise RuntimeError("Cannot move %s to layer %s" % (member.name,layer_name))
            moved = True
    return moved


def _finish_vray_power(node, unit_values, multiplier, expected, log):
    """Read back after geometry and units. Never assume a conversion factor."""
    for key, wanted in unit_values.items():
        actual = _get(node,key)
        if not R.same(wanted,actual):
            raise RuntimeError("%s.%s expected %s, got %s. Check V-Ray units." %
                               (node.name,key,wanted,actual))
    if expected is None:
        return
    # A partial sync may have omitted an overridden multiplier. Avoid touching
    # the controller unless V-Ray actually changed the numeric value.
    actual = _get(node,multiplier)
    if actual != expected:
        _set(node,multiplier,expected,log)
        actual = _get(node,multiplier)
    if not R.same(expected,actual,tol=1e-6):
        raise RuntimeError("%s.%s expected %s, got %s (normalizeColor=%s)" %
                           (node.name,multiplier,expected,actual,_get(node,"normalizeColor")))


def write_light(node, values, log):
    """Writes the keys of a sync plan (see rig.plan) on a light."""
    params = {k: v for k, v in values.items() if k not in R.NODE_KEYS}
    if values.get(R.NAME):
        rename(node, values[R.NAME])
    applied = set(values)
    vray = str(_cls(node)).casefold()=="vraylight"
    if vray:
        # A VRayLight may convert multiplier when normalizeColor changes.
        # Finish with the requested value even if the input dict is unordered.
        multiplier = next((p for p in params if p.casefold()=="multiplier"),"multiplier")
        expected = params.pop(multiplier) if multiplier in params else _get(node,multiplier)
        unit_values = {p:v for p,v in params.items()
                       if p.casefold().replace("_","") in ("normalizecolor","units")}
    order = [p for p in FIRST_PROPS if p in params] + [p for p in params if p not in FIRST_PROPS]
    for p in order:
        if not _set(node, p, from_json(params[p], _get(node, p), log), log):
            applied.discard(p)
    previous_parent = node.parent
    if R.PARENT in values:
        pn = values[R.PARENT]
        if pn:
            par = _unique(pn)
            if _undef(par):
                applied.discard(R.PARENT)
                log.append("  ! %s: parent '%s' is not in this shot" % (node.name, pn))
            else:
                node.parent = par
        else:
            node.parent = None
    if values.get(R.TRANSFORM):
        m = values[R.TRANSFORM]
        node.transform = rt.Matrix3(rt.Point3(*m[0:3]), rt.Point3(*m[3:6]), rt.Point3(*m[6:9]), rt.Point3(*m[9:12]))
    if values.get(R.TARGET):
        tgt = _get(node, "target")
        if _undef(tgt):
            try:
                tgt = rt.Targetobject()
                tgt.name = str(node.name) + ".Target"
                node.target = tgt
            except Exception:  # noqa: BLE001
                tgt = None
                applied.discard(R.TARGET)
                log.append("  ! Unable to create target for "+str(node.name))
        if not _undef(tgt):
            if R.PARENT in values and (_undef(getattr(tgt,"parent",None)) or tgt.parent == previous_parent):
                tgt.parent = node.parent
            tgt.pos = rt.Point3(*values[R.TARGET])
    if values.get(R.LAYER):
        move_to_layer(node, values[R.LAYER])
    if vray:
        _finish_vray_power(node,unit_values,multiplier,expected,log)
    return applied


# ── publish / sync ───────────────────────────────────────────────────────────
def renderer_name():
    try:
        return str(rt.classOf(rt.renderers.current))
    except Exception:  # noqa: BLE001
        return ""


def publish(root, rig_name, nodes=None, source=None, note="", render=None):
    """
    Writes a new version of the rig with the given lights (default: every light of the scene
    tagged with this rig + every untracked light). Lights without an id get one. The lights
    published become the rig as it is now: their overrides are cleared.
    Returns (version, path, log).
    """
    name = R.safe_name(rig_name)
    if nodes is None:
        nodes = [d["_node"] for d in read_lights()
                 if (not d["rig"] or d["rig"].lower() == name.lower()) and not d.get("shot_only")]
    lights = read_lights(nodes)
    log = []
    shot_layer = R.LAYER_PREFIX + name + "_shot"
    for d in lights:                     # a light going into the rig lives on the rig's layer, not the shot's
        if (d.get("layer") or "").lower() == shot_layer.lower():
            move_to_layer(d["_node"], R.LAYER_PREFIX + name)
            d["layer"] = R.LAYER_PREFIX + name
    for d in lights:
        if not d["id"]:
            d["id"] = new_id()
            set_tag(d["_node"], UP_ID, d["id"])
    src = dict(source or {}, file=os.path.join(str(rt.maxFilePath), str(rt.maxFileName)),
               renderer=renderer_name())
    rig = R.new_rig(name, lights, source=src, units=units(), note=note, render=render)
    record_links(rig,lights)
    ver, path = R.save_rig(root, rig)
    for d in lights:
        n = d["_node"]
        set_tag(n, UP_RIG, name)
        set_tag(n, UP_VER, ver)
        set_overrides(n, [])
    if render is not None:
        set_render_overrides([k for k in get_render_overrides() if k == RR.RES])   # the rest is the rig now; its own size stays
    log.append("Published %s v%03d — %d lights" % (name, ver, len(lights)))
    return ver, path, log


def new_rig_plan():
    """All live lights, independent of the selected rows and current rig membership."""
    rows = read_lights(include_mix=True)
    if not rows:
        raise ValueError("No lights in the scene.")
    used = {l["name"].strip().casefold() for l in rows}
    seen = set()
    for l in rows:
        name = l["name"].strip() or "Light"
        base = name
        i = 0
        while name.casefold() in seen:
            i += 1
            name = "%s_local_%02d" % (base,i)
            if name.casefold() in used:
                name = base
        seen.add(name.casefold())
        l["_new_name"] = name
    return rows


def fork_rig(root, projects, name, shot, preview, project=None, collect=None):
    """Create a separate v001 and key-shot setup. Never Sync back onto the live lights."""
    if not name.strip() or R.safe_name(name)!=name:
        raise ValueError("Choose a valid rig name.")
    mix_raw = _file_prop("lightrig_mix_v1","")
    if mix_raw and any(g["muted"] for g in json.loads(mix_raw).get("groups",{}).values()):
        raise ValueError("Unmute rig instances before saving a new rig.")
    rows = new_rig_plan()
    def signature(items):
        return [(r["_node"],r["name"],r["_new_name"],r["id"],r["rig"]) for r in items]
    if signature(rows)!=signature(preview):
        raise ValueError("Scene lights changed. Preview the rig again.")
    dest = os.path.join(root,name)
    setup = R.shot_file(projects,name)
    os.makedirs(root,exist_ok=True)
    if (any(n.casefold()==name.casefold() for n in os.listdir(root)) or
            os.path.exists(setup) or get_excluded(name)):
        raise ValueError("Rig or setup already exists. Choose a new name.")
    quality = get_quality()
    tags = (UP_ID,UP_RIG,UP_VER,UP_OVR,UP_ONLY,UP_FROM)
    prior = [(r["_node"],r["name"],[get_tag(r["_node"],k) for k in tags]) for r in rows]
    reserved = {r["id"] for r in rows}
    for r in rows:
        uid = new_id()
        while uid in reserved:
            uid = new_id()
        reserved.add(uid)
        r.update(id=uid,rig=name,name=r["_new_name"],overrides=[],shot_only=False)
    src = dict(shot=shot,file=os.path.join(str(rt.maxFilePath),str(rt.maxFileName)),renderer=renderer_name())
    wrote_setup = False
    failure = None
    os.makedirs(os.path.dirname(setup),exist_ok=True)
    os.mkdir(dest)
    with pymxs.undo(True,"Light Rig - Save as new rig"):
        try:
            for r in rows:
                node = r["_node"]
                if str(node.name)!=r["name"]:
                    node.name = r["name"]
                values = [r["id"],name,"1","[]","",""]
                for k,v in zip(tags,values):
                    set_tag(node,k,v)
                if str(node.name)!=r["name"] or [get_tag(node,k) for k in tags]!=values:
                    raise RuntimeError("Could not tag "+r["name"])
            scene_render = read_render()
            if quality==RR.PREVIEW:
                snap = json.loads(_file_prop(UP_FINAL_SNAP,"{}") or "{}")
                # Keep fresh Light Select IDs from the live scene. Preview only changed pass enablement.
                for entry in scene_render.get("passes",[]):
                    saved = snap.get(RR.PP+entry["name"])
                    if isinstance(saved,dict):
                        entry["enabled"] = saved.get("enabled",entry["enabled"])
                scene_render = RR.look_with(scene_render,snap,[k for k in snap if k.startswith(RR.RP)])
            render = RR.rig_render_from_scene(scene_render,project)
            # lights and their Light Selects: samples, GI and the other passes are the render profile's
            render = dict(render, renderer={}, passes=[dict(p,enabled=True) for p in render["passes"] if RR.is_light_pass(p)])
            rig = R.new_rig(name,rows,source=src,units=units(),render=render)
            record_links(rig,rows)
            rig["version"] = 1
            log = []
            if collect:
                rig,log = collect(rig)
            data = R.make_shot_setup(rig,rows,shot,R.KEY,quality=quality)
            data["excluded"] = []
            with open(setup,"x",encoding="utf-8") as f:
                wrote_setup = True
                json.dump(data,f,indent=1,ensure_ascii=False)
            if mix_raw and json.loads(mix_raw).get("schema")==1:
                state = json.loads(mix_raw)
                if name in state.get("parked", {}):
                    raise ValueError("This rig name is in use in this scene.")
                state.update(groups={}, active=name)
                empty = json.dumps(state, separators=(",",":")) if state.get("parked") else '{"schema":1,"groups":{}}'
                _set_file_prop("lightrig_mix_v1",empty)
                if _file_prop("lightrig_mix_v1","") != empty:
                    raise RuntimeError("Could not reset mix.")
            version,path = R.save_rig(root,rig)
        except Exception as exc:
            failure = str(exc)
            if mix_raw and json.loads(mix_raw).get("schema")==1:
                _set_file_prop("lightrig_mix_v1",mix_raw)
            for node,old_name,values in prior:
                try:
                    if str(node.name)!=old_name:
                        node.name = old_name
                    for k,v in zip(tags,values):
                        set_tag(node,k,v)
                except Exception:
                    failure += " Check tags on "+old_name
            if wrote_setup:
                os.remove(setup)
            try:
                os.rmdir(dest)
            except OSError:
                failure += " Check incomplete folder "+dest
            raise
    if failure is not None:
        raise RuntimeError(failure)
    return version,path,log


def _excl_key(rig_name):
    return "lightrig_excluded_" + R.safe_name(rig_name)


def get_excluded(rig_name):
    """Ids of the rig's lights this shot took out of the rig for itself (Only in this shot)."""
    try:
        return list(json.loads(_file_prop(_excl_key(rig_name), "[]") or "[]"))
    except ValueError:
        return []


def set_excluded(rig_name, ids):
    _set_file_prop(_excl_key(rig_name), json.dumps(sorted(set(ids))))


def make_shot_only(node, rig_name, key=False):
    """A light only this shot has. Key shot: it won't be published (it leaves the rig on the next Publish).
    Shot: a rig light is taken out of the rig for this shot — a light of its own (Sync doesn't bring the rig's
    back); Back to the rig returns it."""
    name = R.safe_name(rig_name)
    if not key and get_tag(node, UP_RIG).lower() == name.lower() and get_tag(node, UP_ID):
        rid = get_tag(node, UP_ID)
        set_excluded(name, get_excluded(name) + [rid])
        set_tag(node, UP_FROM, rid)
        set_tag(node, UP_ID, new_id())
    set_tag(node, UP_RIG, "")
    set_overrides(node, [])
    set_tag(node, UP_ONLY, "1")
    move_to_layer(node, R.LAYER_PREFIX + name + "_shot")


def make_global(node, rig_name):
    """Back to the rig. A light a shot took out of the rig gets its id back (what it changed becomes overrides in
    Shot mode); in the key shot, a light only it had goes into the next Publish."""
    name = R.safe_name(rig_name)
    rid = get_tag(node, UP_FROM)
    if rid:
        set_excluded(name, [i for i in get_excluded(name) if i != rid])
        set_tag(node, UP_ID, rid)
        set_tag(node, UP_RIG, name)
        set_tag(node, UP_FROM, "")
    set_tag(node, UP_ONLY, "")
    move_to_layer(node, R.LAYER_PREFIX + name)


def relink_plan(rig, origin):
    """One source group only. Validate identity against the entire scene, including copies."""
    from collections import Counter
    lights = read_lights()
    def key(light):
        return light["name"].strip().casefold()
    names = Counter(map(key, rig["lights"]))
    ids = Counter(l["id"] for l in rig["lights"])
    excluded = set(get_excluded(rig["name"]))
    by_name, by_id = {}, {}
    for l in lights:
        by_name.setdefault(key(l), []).append(l)
        uid = get_tag(l["_node"], UP_ID)
        if uid:
            by_id.setdefault(uid, []).append(l)
    rows = []
    for src in rig["lights"]:
        uid, name = src["id"], key(src)
        matches = by_name.get(name, [])
        here = matches[0] if len(matches)==1 else None
        reason, keys = "", []
        if not name or not uid or names[name]!=1 or ids[uid]!=1 or len(matches)>1:
            reason = "Ambiguous name or ID"
        elif uid in excluded:
            reason = "Excluded"
        elif not here:
            reason = "No name match"
        elif here.get("shot_only") or here.get("from"):
            reason = "Only in this shot"
        elif here["rig"] != origin:
            reason = "Different source"
        elif here["class"] != src.get("class"):
            reason = "Different light class"
        elif here.get("duplicate") or len(by_id.get(here["id"],[]))>1:
            reason = "Duplicate scene ID"
        elif (uid in by_id and here["id"] != uid) or (here["id"] in ids and here["id"] != uid):
            reason = "Conflicting ID"
        elif here["id"] == uid and here["rig"] == rig["name"]:
            reason = "Already linked"
        else:
            expected = placed(src)
            if expected is None:
                reason = "Missing or ambiguous parent"
            else:
                keys = sorted(placement_keys(src,here,expected))
                if R.PARENT in keys:
                    keys = sorted(set(keys) | POSE)
        rows.append((uid,src["name"],here,reason,keys))
    return rows


def relink(rig, origin, preview, path, shot):
    """Update only the matched light metadata and the destination shot setup."""
    import shutil
    rows = relink_plan(rig,origin)
    def signature(items):
        return [(uid,name,here["_node"] if here else None,reason,keys,
                 here.get("id") if here else None,here.get("overrides") if here else None)
                for uid,name,here,reason,keys in items]
    if signature(rows)!=signature(preview):
        raise ValueError("Scene changed. Preview the matches again.")
    matches = [(uid,here,keys) for uid,_,here,reason,keys in rows if not reason]
    if not matches:
        raise ValueError("No unique matches.")
    old = R.load_shot_setup(path)
    backup = None
    if os.path.exists(path):
        if not old:
            raise ValueError("Unreadable shot setup. Check the file before relinking.")
        backup = path+".before-relink-"+uuid.uuid4().hex+".bak"
        shutil.copy2(path,backup)
    tags = (UP_ID,UP_RIG,UP_VER,UP_OVR)
    prior = [(h["_node"],[get_tag(h["_node"],k) for k in tags]) for _,h,_ in matches]
    temp = path+"."+uuid.uuid4().hex+".relink"
    failure = None
    with pymxs.undo(True,"Light Rig - Relink to rig"):
        try:
            for uid,h,keys in matches:
                node = h["_node"]
                values = [uid,rig["name"],str(rig["version"]),json.dumps(keys)]
                for k,v in zip(tags,values):
                    set_tag(node,k,v)
                if [get_tag(node,k) for k in tags]!=values:
                    raise RuntimeError("Could not verify tags on "+h["name"])
            lights = read_lights()
            data = R.make_shot_setup(rig,lights,shot,R.SHOT)
            if old:
                data["render_overrides"] = old.get("render_overrides",{})
                data["quality"] = old.get("quality","final")
                current = {l["id"] for l in lights}
                for uid,entry in old.get("overrides",{}).items():
                    if uid not in current:
                        data["overrides"][uid] = entry
                data["shot_lights"].extend(l for l in old.get("shot_lights",[])
                                           if l["id"] not in current and l["id"] not in {p[1][0] for p in prior})
            try:
                data["render_overrides"],data["quality"] = render_override_values(),get_quality()
            except Exception:
                pass
            data["excluded"] = get_excluded(rig["name"])
            if rig.get("lighting_sources"):
                data["lighting_sources"] = rig["lighting_sources"]
            R.save_shot_setup(temp,data)
            os.replace(temp,path)
        except Exception as exc:
            failure = str(exc)
            for node,values in prior:
                for k,v in zip(tags,values):
                    try:
                        set_tag(node,k,v)
                    except Exception:
                        failure += " Check tags on "+str(node.name)
            if os.path.isfile(temp):
                os.remove(temp)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    return len(matches),backup


def recovery_counts(rig, shot, ids=None):
    """Only missing nodes are candidates for recovery from a saved shot."""
    live = {r["id"] for r in read_lights() if r.get("id")}
    missing = {r["id"] for r in rig["lights"] if ids is None or r["id"] in ids} - live
    saved = (shot or {}).get("overrides") or {}
    extra = [l for l in (shot or {}).get("shot_lights",[]) if ids is None and l["id"] not in live]
    return len(missing.intersection(saved)), len(extra)


def check_clean_rig(rig):
    names = set()
    ids = set()
    for light in rig["lights"]:
        key = light["name"].strip().casefold()
        if not key or not light.get("id") or key in names or light["id"] in ids:
            raise ValueError("Missing or duplicate name/ID in publication: "+light["name"])
        names.add(key)
        ids.add(light["id"])
        if light["class"].casefold()=="vraylight" and not any(
                k.casefold()=="multiplier" for k in light.get("params",{})):
            raise ValueError("Republish with this version. Missing multiplier for "+light["name"])
    if not names:
        raise ValueError("No lights in this publication.")
    conflicts = [d["name"] for d in read_lights() if d["id"] in ids or
                 d["name"].strip().casefold() in names or
                 (d.get("rig") or "").casefold()==rig["name"].casefold() or
                 (d.get("layer") or "").casefold()==(R.LAYER_PREFIX+rig["name"]).casefold()]
    if conflicts:
        raise ValueError("Clean Sync requires an empty rig. No lights deleted. Check: "+", ".join(conflicts[:10]))


def verify_power(rig):
    log = []
    for light in rig["lights"]:
        if light["class"].casefold()!="vraylight":
            continue
        node = node_by_id(light["id"])
        for k,v in light["params"].items():
            if k.casefold().replace("_","") not in ("multiplier","normalizecolor","units"):
                continue
            actual = _get(node,k)
            msg = "%s.%s published=%s scene=%s"%(light["name"],k,v,actual)
            if not R.same(v,actual,tol=1e-6):
                raise RuntimeError(msg)
            log.append("  "+msg)
    return log


def sync(rig, ids=None, revert=False, shot=None, recover=False, clean=False):
    """
    Shot ← rig. ids: only these lights (default all). Missing lights are created; a light of
    the shot with the same name and no id is adopted. revert=True clears the overrides first.
    Lights of the shot that left the rig are not deleted (they show as 'removed').
    recover=True explicitly restores missing shot lights and overrides on newly created lights.
    clean=True requires an empty rig and ignores saved shot data and exclusions.
    Returns (created, updated, log).
    """
    log, created, updated = [], 0, 0
    if clean:
        check_clean_rig(rig)
        ids, shot, recover = None, None, False
    shot_ovr = (shot or {}).get("overrides", {}) if recover and not revert else {}
    u = units()
    if rig.get("units") and u and (rig["units"].get("type") != u.get("type")
                                   or abs(float(rig["units"].get("scale", 1)) - u.get("scale", 1)) > 1e-6):
        log.append("  ! system units differ from the rig's (%s ×%s) — positions may be off"
                   % (rig["units"].get("type"), rig["units"].get("scale")))
    name, ver = rig["name"], rig.get("version", 0)
    excl = set() if clean else set(get_excluded(name))
    if not excl and shot and (shot.get("excluded") or []):
        excl = set(shot["excluded"]); set_excluded(name, excl)
    failure = None
    with pymxs.undo(True, "Light Rig · Sync %s v%03d" % (name, ver)):
        try:
            for rl in rig.get("lights", []):
                if ids is not None and rl["id"] not in ids:
                    continue
                if rl["id"] in excl:
                    continue                     # this shot has it as its own (Only in this shot)
                if rl.get("parent_chain") and placed(rl) is None and node_by_id(rl["id"]) is None:
                    log.append("  ! %s skipped: no unique ancestor in scene" % rl["name"])
                    continue
                node = node_by_id(rl["id"])
                if node is None:
                    cand = rt.getNodeByName(rl.get("name", ""))
                    if not _undef(cand) and is_light(cand) and not get_tag(cand, UP_ID):
                        node = cand
                        set_tag(node, UP_ID, rl["id"])
                        log.append("  adopted %s" % node.name)
                was_missing = node is None
                if node is None:
                    node = create_light(rl, name, log)
                    if node is None:
                        continue
                    created += 1
                    ovr = []
                else:
                    if revert:
                        set_overrides(node, [])
                    ovr = get_overrides(node)
                    updated += 1
                source = placed(rl, log)
                values = R.plan(source or rl, ovr)
                if source is None:
                    for key in POSE:
                        values.pop(key,None)
                write_light(node, values, log)
                so = shot_ovr.get(rl["id"])
                if was_missing and so and not ovr and so.get("values"):
                    write_light(node, so["values"], log)
                    set_overrides(node, list(so["values"]))
                    log.append("  restored %d override(s) of %s from the shot file" % (len(so["values"]), node.name))
                set_tag(node, UP_RIG, name)
                set_tag(node, UP_VER, ver)
            restored = 0
            if clean:
                if created!=len(rig["lights"]):
                    raise RuntimeError("Not all lights could be created. "+", ".join(log[-4:]))
                verify_power(rig)
            if recover and shot and not revert and ids is None:
                occupied = {l["name"].strip().casefold() for l in rig["lights"]}
                occupied.update(l["name"].strip().casefold() for l in read_lights())
                for sl in shot.get("shot_lights", []):
                    if node_by_id(sl["id"]) is not None:
                        continue
                    key = sl["name"].strip().casefold()
                    if key in occupied:
                        log.append("  ! Skipped duplicate saved light: "+sl["name"])
                        continue
                    occupied.add(key)
                    node = create_light(sl, name, log)
                    if node is None:
                        continue
                    write_light(node, R.light_values(sl), log)
                    restored += 1
                if restored:
                    log.append("  restored %d light(s) of this shot from the shot file" % restored)
        except Exception as exc:
            failure = str(exc)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    log.insert(0, "Synced %s v%03d — %d created, %d updated" % (name, ver, created + restored, updated))
    return created, updated, log


def save_shot(path, rig, shot="", mode=R.SHOT):
    """Writes the shot setup file (overrides with their values + this shot's own lights + its mode:
    key shot or shot, and the rig version it is pinned to).
    The shot's own lights get an id so they can be found again. Returns (path, data)."""
    lights = read_lights()
    for d in lights:
        if not d["id"] and not d["rig"]:              # untracked or a copy: becomes a light of this shot
            d["id"] = new_id()
            set_tag(d["_node"], UP_ID, d["id"])
            if d.pop("duplicate", None):                # a copy still carries its original's rig tags
                set_tag(d["_node"], UP_RIG, "")
                set_overrides(d["_node"], [])
    try:
        rovr, quality = render_override_values(), get_quality()
    except Exception:  # noqa: BLE001
        rovr, quality = {}, "final"
    data = R.make_shot_setup(rig, lights, shot, mode, render_overrides=rovr, quality=quality)
    data["excluded"] = get_excluded(rig.get("name", ""))
    if mode==R.SHOT and rig.get("lighting_sources"):
        data["lighting_sources"] = rig["lighting_sources"]
    return R.save_shot_setup(path, data), data


def keep_render_overrides(keys):
    """Render keys whose value in this shot differs from what it should have become overrides."""
    set_render_overrides(get_render_overrides() + list(keys))


def keep_overrides(rows):
    """Diff rows (status 'changed'): their changed keys become overrides of the shot."""
    n = 0
    for r in rows:
        sl = r.get("scene")
        if not sl or not r.get("changed"):
            continue
        node = sl.get("_node") or node_by_id(r["id"])
        if node is None:
            continue
        set_overrides(node, get_overrides(node) + list(r["changed"]))
        n += 1
    return n


def select_ids(ids):
    nodes = [n for n in scene_light_nodes() if get_tag(n, UP_ID) in ids]
    rt.select(nodes) if nodes else rt.clearSelection()
    return len(nodes)


# ── clean-up ─────────────────────────────────────────────────────────────────
def cleanup_plan(rig_name, rig=None, roles=None, key=False):
    """Lights of the scene + the name and layer rig.plan_cleanup gives each (see rig.py). Shift-copies
    and lights of other rigs are included: the clean-up is for the whole scene. What came with Import rig, or
    is of another rig, keeps its layer. A rig light with lights linked to it keeps its name: the links go by name."""
    lights = read_lights(include_mix=True)
    in_rig = {l["id"] for l in (rig or {}).get("lights", [])} if rig else None
    if in_rig is not None:
        # on the master, every light of the scene is (or will be) the rig's
        in_rig |= {d["id"] for d in lights if d["id"] and (not d["rig"] or d["rig"].lower() == R.safe_name(rig_name).lower())}
    # a name this tool gave says its role: running it again changes nothing
    given = {i: m.group(1).lower() for i, m in ((i, re.match(r"LGT_(key|fill|rim|kick|bounce|spec|env|sun|sky|practical|light)(?=_|$)", d["name"], re.I))
                                                for i, d in enumerate(lights)) if m}
    rows = R.plan_cleanup(lights, rig_name, roles={**given, **(roles or {})}, in_rig=in_rig)
    ours = R.safe_name(rig_name).lower() if rig_name else ""
    planned = [d["_node"] for d in lights]
    parents = {str(n.parent.name) for n in planned if not _undef(n.parent) and is_light(n.parent)}
    for r in rows:
        if lights[r["index"]]["rig"] and r["old_name"] in parents:
            r["new_name"] = r["old_name"]
    # names of the lights of a rig that is switched off, and of the ones that keep theirs
    taken = {str(n.name).casefold() for n in all_light_nodes() if not any(n == p for p in planned)}
    taken |= {r["new_name"].casefold() for r in rows if r["new_name"] == r["old_name"]}
    for r in rows:
        if r["new_name"] != r["old_name"]:
            name, i = r["new_name"], 1
            while name.casefold() in taken:
                i += 1
                name = "%s_%02d" % (r["base"], i)
            r["new_name"] = name
            taken.add(name.casefold())
    base = R.LAYER_PREFIX + (R.safe_name(rig_name) if rig_name else "rig")
    for r in rows:
        d = lights[r["index"]]
        r["_node"] = d["_node"]
        if d["rig"] and d["rig"].lower() != ours:
            r["new_layer"] = r["old_layer"]
        elif d.get("shot_only"):
            r["new_layer"] = base + "_shot"
        elif key or in_rig is None:
            r["new_layer"] = base            # the key shot: everything it publishes is the rig's
    return rows


def apply_cleanup(rows, rename_on=True, layer_on=True):
    """Renames the lights and moves them to their layer (one undo). Returns (renamed, moved, log)."""
    renamed = moved = 0
    log = []
    with pymxs.undo(True, "Light Rig · Clean up"):
        # two passes, so two lights can swap names
        tmp = {}
        if rename_on:
            for r in rows:
                n = r["_node"]
                if str(n.name) != r["new_name"]:
                    tmp[id(n)] = str(n.name)
                    n.name = "__lightrig_tmp_%d" % len(tmp)
            for r in rows:
                n = r["_node"]
                if id(n) in tmp:
                    rename(n, r["new_name"])
                    renamed += 1
                    log.append("  %s → %s" % (tmp[id(n)], r["new_name"]))
        if layer_on:
            for r in rows:
                if move_to_layer(r["_node"], r["new_layer"]):
                    moved += 1
    log.insert(0, "Clean up — %d renamed, %d moved to their layer" % (renamed, moved))
    return renamed, moved, log


def clear_tags(node):
    """Takes the Light Rig user props off a light (the light and its values stay)."""
    try:
        buf = str(rt.getUserPropBuffer(node))
    except Exception:  # noqa: BLE001
        return False
    keys = (UP_ID, UP_RIG, UP_VER, UP_OVR)
    lines = buf.replace("\r\n", "\n").split("\n")
    keep = [l for l in lines if l.split("=", 1)[0].strip().lower() not in keys]
    if len(keep) == len(lines):
        return False
    rt.setUserPropBuffer(node, "\r\n".join(keep))
    return True


def forget_rig(rig_name):
    """The lights of this scene tagged with the rig stop belonging to it (user props removed). Returns how many."""
    name = R.safe_name(rig_name).lower()
    n = 0
    with pymxs.undo(True, "Light Rig · Forget %s" % rig_name):
        for node in scene_light_nodes():
            if get_tag(node, UP_RIG).lower() == name and clear_tags(node):
                n += 1
    return n


# ── render: resolution, renderer settings, passes (render elements) ──────────
from studio_lighting import render as RR     # noqa: E402

UP_QUALITY = "lightrig_quality"               # file property: "final" / "preview"
UP_ROVR = "lightrig_render_overrides"         # file property: JSON list of render keys this shot keeps


def _elements_mgr():
    return rt.maxOps.GetCurRenderElementMgr()


def _elements():
    mgr = _elements_mgr()
    out = []
    try:
        n = int(mgr.NumRenderElements())
    except Exception:  # noqa: BLE001
        return out
    for i in range(n):
        el = mgr.GetRenderElement(i)
        if not _undef(el):
            out.append(el)
    return out


def _element_name(el):
    try:
        return str(el.elementName)
    except Exception:  # noqa: BLE001
        return str(rt.classOf(el))


def _ids_of(nodes_json):
    """{"nodes": [names]} of a Light Select → {"light_ids": [...]} (lights without an id keep their name)."""
    ids, names = [], []
    for n in nodes_json.get("nodes", []):
        node = rt.getNodeByName(n)
        lid = get_tag(node, UP_ID) if not _undef(node) else ""
        (ids if lid else names).append(lid or n)
    out = {"light_ids": ids}
    if names:
        out["names"] = names
    return out


def profile_property(name):
    # Include V-Ray camera rollout motion controls, never camera transforms/paths.
    token = "".join(c for c in name.lower() if c.isalnum())
    return RR.renderer_prop_travels(name) or token in (
        "camerambon", "camerambduration", "camerambintervalcenter",
        "cameramotionbluron", "cameramotionblurduration", "cameramotionblurintervalcenter")


def read_render():
    """The scene's render (see studio_lighting/render.py)."""
    r = rt.renderers.current
    props = {}
    names = _prop_names(r)
    if not any(k.lower() == "moblur_on" for k in names):
        if isinstance(_get(r, "moblur_on"), (bool, int)):
            names.append("moblur_on")
    for p in ("moblur_geomSamples", "moblur_duration"):         # the same: not always in V-Ray's own list
        if not any(k.lower() == p.lower() for k in names) and isinstance(_get(r, p), (int, float)):
            names.append(p)
    for p in names:
        if not profile_property(p):
            continue
        j = to_json(_get(r, p), p)
        if j is not None and not (isinstance(j, dict) and ("map" in j or "nodes" in j)):
            props[p] = j
    passes = []
    base, count = active_pass()[1], {}
    for el in _elements():
        name = _element_name(el)
        count[name] = count.get(name, 0) + 1
        pp = {}
        for p in _prop_names(el):
            if p.lower() in ("elementname", "enabled", "filtersOn".lower(), "bitmap"):
                continue
            j = to_json(_get(el, p), p)
            if j is None:
                continue
            if isinstance(j, dict) and "nodes" in j:
                # the lights of a Light Select. Other lists are objects of this scene (a MultiMatte): they don't travel
                if "lightselect" not in str(rt.classOf(el)).lower() and p.lower() not in ("lights", "light_list", "lightlist"):
                    continue
                j = _ids_of(j)
            if isinstance(j, dict) and "map" in j:
                continue
            pp[p] = j
        enabled = base.get(name if count[name] == 1 else "%s#%d" % (name, count[name]), _get(el, "enabled"))
        passes.append({"name": _element_name(el), "class": str(rt.classOf(el)),
                       "enabled": True if _undef(enabled) else bool(enabled), "props": pp})
    return {"resolution": [int(rt.renderWidth), int(rt.renderHeight), float(rt.renderPixelAspect)],
            "renderer_class": str(rt.classOf(r)), "renderer": props, "passes": passes}


# ── Light Selects: a light that is recreated drops out of their lists ────────
def _node_list(value):
    """[nodes] of a list property, None if it is something else."""
    if _undef(value) or str(rt.classOf(value)) not in ("Array", "ArrayParameter"):
        return None
    items = [n for n in list(value) if not _undef(n)]
    return items if all(rt.isValidNode(n) for n in items) else None


def light_lists():
    """[(element, its name, property, [(handle, node)])] of the render elements that list lights."""
    out = []
    try:
        found = _elements()
    except Exception:  # noqa: BLE001
        return out
    for el in found:
        for p in _prop_names(el):
            if p.lower() not in ("lights", "light_list", "lightlist"):
                continue
            items = _node_list(_get(el, p))
            if items is not None:
                out.append((el, _element_name(el), p, [(int(n.handle), n) for n in items]))
    return out


def relink_lists(before, swap):
    """Puts the recreated lights (swap: old handle → new node) back in the lists they were in. Returns warnings."""
    log = []
    for el, name, prop, items in before:
        if not items:
            continue
        want = [swap[h] if h in swap else n for h, n in items if h in swap or rt.isValidNode(n)]
        now = _node_list(_get(el, prop)) or []
        if [int(n.handle) for n in now] != [int(n.handle) for n in want]:
            arr = rt.Array()
            for n in want:
                rt.append(arr, n)
            _set(el, prop, arr)
            now = _node_list(_get(el, prop)) or []
        if {int(n.handle) for n in now} != {int(n.handle) for n in want}:
            log.append("%s: check its lights by hand, the new ones could not be added" % name)
        elif not want:
            log.append("%s has no lights now" % name)
        elif len(want) < len(items):
            log.append("%s has %d light(s) less" % (name, len(items) - len(want)))
    return log


def unlisted_lights():
    """Lights of the scene that no Light Select has. Empty when the scene doesn't use them."""
    lists = [items for _el, _n, _p, items in light_lists() if items]
    if not lists:
        return []
    have = {h for items in lists for h, _n in items}
    return [str(n.name) for n in scene_light_nodes() if int(n.handle) not in have]


def _light_nodes(j, log):
    arr = rt.Array()
    for lid in j.get("light_ids", []):
        n = node_by_id(lid)
        if n is None:
            log.append("  ! Light Select: a light of the rig is not in this shot (%s)" % lid)
            continue
        rt.append(arr, n)
    for name in j.get("names", []):
        n = rt.getNodeByName(name)
        if not _undef(n):
            rt.append(arr, n)
    return arr


def write_render(values, log, renderer_class=""):
    """Writes the keys of a render plan (render.plan). Missing passes are created. Returns (created, set)."""
    created = changed = 0
    if renderer_class and str(rt.classOf(rt.renderers.current)) != renderer_class:
        log.append("  ! the renderer is %s, the rig's is %s — settings of the rig's renderer skipped"
                   % (rt.classOf(rt.renderers.current), renderer_class))
        values = {k: v for k, v in values.items() if not k.startswith(RR.RP)}
    if RR.RES in values:
        w, h, a = (list(values[RR.RES]) + [1.0])[:3]
        rt.renderWidth, rt.renderHeight = int(w), int(h)
        try:
            rt.renderPixelAspect = float(a)
        except Exception:  # noqa: BLE001
            pass
        changed += 1
    r = rt.renderers.current
    for k, v in values.items():
        if k.startswith(RR.RP):
            if _set(r, k[len(RR.RP):], from_json(v, _get(r, k[len(RR.RP):]), log), log):
                changed += 1
    by_name = {_element_name(el).lower(): el for el in _elements()}
    mgr = _elements_mgr()
    for k, v in values.items():
        if not k.startswith(RR.PP):
            continue
        name = k[len(RR.PP):]
        el = by_name.get(name.lower())
        if el is None:
            cls = getattr(rt, v.get("class") or "", None)
            if cls is None:
                log.append("  ! pass %s: class %s not available" % (name, v.get("class")))
                continue
            el = cls()
            try:
                el.elementName = name
            except Exception:  # noqa: BLE001
                pass
            mgr.AddRenderElement(el)
            created += 1
        _set(el, "enabled", bool(v.get("enabled", True)), log)
        for p, pv in (v.get("props") or {}).items():
            if isinstance(pv, dict) and "light_ids" in pv:
                _set(el, p, _light_nodes(pv, log), log)
            else:
                _set(el, p, from_json(pv, _get(el, p), log), log)
        changed += 1
    return created, changed


def _file_prop(key, default=""):
    try:
        i = rt.fileProperties.findProperty(rt.Name("custom"), key)
        if i and int(i) > 0:
            return str(rt.fileProperties.getPropertyValue(rt.Name("custom"), i))
    except Exception:  # noqa: BLE001
        pass
    return default


def _set_file_prop(key, value):
    try:
        rt.fileProperties.addProperty(rt.Name("custom"), key, str(value))
    except Exception:  # noqa: BLE001
        pass


def get_quality():
    q = _file_prop(UP_QUALITY, RR.FINAL)
    return q if q in (RR.FINAL, RR.PREVIEW) else RR.FINAL


def set_quality(q):
    _set_file_prop(UP_QUALITY, q)


def get_render_overrides():
    try:
        v = json.loads(_file_prop(UP_ROVR, "[]") or "[]")
        return [str(x) for x in v] if isinstance(v, list) else []
    except ValueError:
        return []


def set_render_overrides(keys):
    _set_file_prop(UP_ROVR, json.dumps(sorted(set(keys))))


OVERSCAN_CLASSES = ("overscan modifier", "overscan modifier (legacy)", "overscan")


def overscan_camera():
    """Name of a camera with an active Overscan Modifier (it drives Render Setup's size), or None.
    Light Rig then never writes the resolution; Preview still scales what the modifier set."""
    try:
        cams = list(rt.cameras)
    except Exception:  # noqa: BLE001
        return None
    for c in cams:
        try:
            for m in c.modifiers:
                cls = str(rt.classOf(m)).lower().replace("_", " ")
                if any(cls == x or cls.startswith("overscan") for x in OVERSCAN_CLASSES) and bool(getattr(m, "enabled", True)):
                    return str(c.name)
        except Exception:  # noqa: BLE001
            continue
    return None


UP_SYNC_WHAT = "lightrig_sync_what"           # file property: what Sync takes in this shot ("lights,render")


def get_sync_what():
    v = _file_prop(UP_SYNC_WHAT, "lights,render") or "lights,render"
    return {"lights": "lights" in v, "render": "render" in v}


def set_sync_what(lights=True, render=True):
    _set_file_prop(UP_SYNC_WHAT, ",".join(x for x, on in (("lights", lights), ("render", render)) if on) or "none")


def would_change(project, rig_render, keys=None):
    """What a render Sync (Final) would overwrite that this shot already has: [(key, have, want)] — not the passes it
    creates, not its overrides, not the resolution an Overscan Modifier owns."""
    want = RR.plan(RR.expected(project, rig_render, RR.FINAL, res_owner=overscan_camera()), get_render_overrides())
    sc = RR.flat(read_render()) if get_quality() == RR.FINAL else _final_view()
    out = []
    for k, v in want.items():
        if keys is not None and k not in keys:
            continue
        if k in sc and RR.differs(k, v, sc[k]):
            out.append((k, sc[k], v))
    return out


def _final_view():
    """The scene as it will be in Final (Preview's snapshot put back, on paper)."""
    sc = RR.flat(read_render())
    try:
        snap = json.loads(_file_prop(UP_FINAL_SNAP, "{}") or "{}")
    except ValueError:
        snap = {}
    for k,v in snap.items():
        if k.startswith(RR.PP) and k in sc:
            sc[k] = dict(sc[k], enabled=v.get("enabled", True))
        elif k == RR.RES or k.startswith(RR.RP):
            sc[k] = v
    return sc


def sync_render(project, rig_render, quality=None, keys=None, revert=False, shot=None):
    """Shot ← project standard + rig look, in Final or Preview. keys: only these (default all).
    shot: the shot setup — its render override values come back when the scene has none (new scene).
    Returns (created, changed, log)."""
    log = []
    q = quality or get_quality()
    owner = overscan_camera()
    _dialog("commit")
    want = RR.expected(project, rig_render, q, res_owner=owner, passes_off=get_preview_passes_off())
    if owner:
        log.append("  resolution: Overscan Modifier on %s drives it — not touched" % owner)
    if revert:
        set_render_overrides([] if keys is None else [k for k in get_render_overrides() if k not in keys])
    ovr = get_render_overrides()
    saved = (shot or {}).get("render_overrides") or {}
    restore = {}
    if not ovr and saved and not revert:          # new / rebuilt scene: the shot's render overrides come back
        ovr = list(saved)
        set_render_overrides(ovr)
        restore = dict(saved)
        log.append("  restored %d render override(s) from the shot file" % len(restore))
    values = RR.plan(want, ovr)
    if keys is not None:
        values = {k: v for k, v in values.items() if k in keys}
    with pymxs.undo(True, "Light Rig · Render %s" % q):
        created, changed = write_render(values, log, (rig_render or {}).get("renderer_class", ""))
        if restore:
            write_render(restore, log)
    set_quality(q)
    _dialog("update")
    log.insert(0, "Render %s — %d pass(es) created, %d setting(s) set" % (q.capitalize(), created, changed))
    return created, changed, log


def render_override_values(keys=None):
    """The values of this shot's render overrides, from the scene (saved in the shot setup)."""
    sc = RR.flat(read_render())
    return {k: sc[k] for k in (keys if keys is not None else get_render_overrides()) if k in sc}


UP_FINAL_SNAP = "lightrig_final_snapshot"     # file property: what Preview replaced (Final restores it)


UP_PV_PASSES = "lightrig_preview_passes"      # file property: "off" (Preview turns the profile's passes off) / "on"


def get_preview_passes_off():
    return (_file_prop(UP_PV_PASSES, "off") or "off") != "on"


def set_preview_passes_off(off=True):
    _set_file_prop(UP_PV_PASSES, "off" if off else "on")


def import_light(item, rig_name, log):
    """A light from the inbox (Copy to… from another shot). A rig light this shot has gets its values as overrides;
    anything else becomes a light of this shot (its own id when the shot doesn't have it). Returns the node."""
    sl = item["light"]
    node = node_by_id(sl.get("id")) if sl.get("id") else None
    vals = R.light_values(sl)
    if node is not None and (item.get("values_only") or get_tag(node, UP_RIG)):
        vals.pop("name", None); vals.pop("layer", None)
        write_light(node, vals, log)                    # Shot mode turns what differs into overrides
        log.append("  %s: values from %s" % (node.name, item.get("from", "?")))
        return node
    own = dict(sl, id=sl.get("id") if node is None and not item.get("values_only") else new_id())
    node = create_light(own, rig_name, log)
    if node is None:
        return None
    write_light(node, vals, log)
    set_tag(node, UP_RIG, ""); set_overrides(node, [])
    log.append("  %s: imported from %s (a light of this shot)" % (node.name, item.get("from", "?")))
    return node


def tag_published(node, rig_name, ver):
    """A shot's light published to the rig on its own: it's the rig's now."""
    set_tag(node, UP_RIG, rig_name); set_tag(node, UP_VER, ver); set_overrides(node, [])


# Kept inside the per-scene Final snapshot, never in project/rig settings.
_MASTER = "@elements_active"
_FLAGS = "@element_flags"


def _dialog(action):
    dialog = getattr(rt, "renderSceneDialog", None)
    if dialog is not None and dialog.isOpen():
        getattr(dialog, action)()


def elements_active():
    if not hasattr(rt, "maxOps"):
        return None
    return bool(_elements_mgr().GetElementsActive())


def set_elements_active(active):
    if active is None:
        return
    mgr = _elements_mgr()
    mgr.SetElementsActive(bool(active))
    if bool(mgr.GetElementsActive()) != bool(active):
        raise RuntimeError("Render Elements Active did not change in Render Setup.")


def _element_rows():
    counts = {}
    for el in _elements() if hasattr(rt, "maxOps") else []:
        key = (_element_name(el), str(rt.classOf(el)))
        counts[key] = counts.get(key, 0) + 1
        yield el, (*key, counts[key])


def _set_enabled(el, enabled):
    if _get(el, "enabled") == enabled:
        return
    if not _set(el, "enabled", enabled) or _get(el, "enabled") != enabled:
        raise RuntimeError("Cannot change render element: " + _element_name(el))


def preview_elements(snap, off):
    """Save the master switch and each element independently, including duplicate names."""
    if _MASTER not in snap:
        snap[_MASTER] = elements_active()
    flags = {tuple(row[:3]):row[3] for row in snap.get(_FLAGS, [])}
    rows = list(_element_rows())
    seen = set()
    duplicates = set()
    for _, (name, _, _) in rows:
        if name in seen:
            duplicates.add(name)
        seen.add(name)
    for el, key in rows:
        entry = {} if key[0] in duplicates else (snap.get(RR.PP + key[0]) or {})
        enabled = _get(el, "enabled")
        flags.setdefault(key, entry.get("enabled", True if _undef(enabled) else bool(enabled)))
        if off:
            _set_enabled(el, False)
        elif _FLAGS in snap or entry or "@profile_enabled" in snap:
            _set_enabled(el, snap.get("@profile_enabled",{}).get(key[0],flags[key]))
    snap[_FLAGS] = [list(key)+[value] for key,value in flags.items()]
    if snap[_MASTER] is not None:
        set_elements_active(not off)


def _restore_elements(snap):
    flags = {tuple(row[:3]):row[3] for row in snap.get(_FLAGS, [])}
    for el, key in _element_rows():
        entry = snap.get(RR.PP + key[0]) or {}
        value = flags.get(key, entry.get("enabled"))
        if value is not None:
            _set_enabled(el, value)
    set_elements_active(snap.get(_MASTER))


def _quality_write(label, fn):
    # pymxs.undo may suppress an exception after rolling back.
    failure = None
    with pymxs.undo(True, "Light Rig · " + label):
        try:
            fn()
        except Exception as exc:
            failure = str(exc)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    _dialog("update")


def toggle_preview_passes(on):
    if get_quality() == RR.PREVIEW:
        _dialog("commit")
        snap = json.loads(_file_prop(UP_FINAL_SNAP, "{}") or "{}")
        if not on:
            for k, v in RR.flat(read_render()).items():
                if k.startswith(RR.PP):
                    snap.setdefault(k, v)
        _quality_write("Preview passes", lambda: preview_elements(snap, not on))
        _set_file_prop(UP_FINAL_SNAP, json.dumps(snap))
    set_preview_passes_off(not on)
    return True


def to_preview(project):
    """Final → Preview: the Preview profile on top of what the scene has now — the project's Preview size (a shot of
    its own size or with an Overscan Modifier: at the same ratio), settings, passes off unless this shot keeps them.
    What it replaces is kept in the scene, so Final puts back exactly what was there. Returns log."""
    log = []
    if get_quality() == RR.PREVIEW:
        toggle_preview_passes(not get_preview_passes_off())
        return ["Preview passes reapplied"]
    _dialog("commit")
    pv = (project or {}).get("preview") or {}
    sc = RR.flat(read_render())
    snap, values = {}, {}
    pres = RR.preview_for(project, sc.get(RR.RES))
    if pres and sc.get(RR.RES) and list(pres)[:2] != list(sc[RR.RES])[:2]:
        snap[RR.RES] = sc[RR.RES]
        values[RR.RES] = pres
    for k, v in (pv.get("renderer") or {}).items():
        if RR.RP + k in sc:
            snap[RR.RP + k] = sc[RR.RP + k]
            values[RR.RP + k] = v
    off = get_preview_passes_off()
    if off:
        snap.update({k:v for k,v in sc.items() if k.startswith(RR.PP)})
    def apply():
        write_render(values, log)
        preview_elements(snap, off)
    _quality_write("Preview", apply)
    _set_file_prop(UP_FINAL_SNAP, json.dumps(snap))
    set_quality(RR.PREVIEW)
    log.insert(0, "Preview — %d setting(s) changed (Final puts them back)" % len(values))
    return log


def to_final():
    """Preview → Final: puts back what Preview replaced. Returns log."""
    log = []
    try:
        snap = json.loads(_file_prop(UP_FINAL_SNAP, "{}") or "{}")
    except ValueError:
        snap = {}
    _dialog("commit")
    def apply():
        write_render({k:v for k,v in snap.items() if k == RR.RES or k.startswith(RR.RP)}, log)
        _restore_elements(snap)
    _quality_write("Final", apply)
    _set_file_prop(UP_FINAL_SNAP, "{}")
    set_quality(RR.FINAL)
    log.insert(0, "Final — %d setting(s) put back" % len(set(snap) - {_MASTER, _FLAGS}))
    return log


def mark_final():
    """Keep current render settings but remove the temporary Preview pass mask."""
    if get_quality() == RR.PREVIEW:
        snap = json.loads(_file_prop(UP_FINAL_SNAP, "{}") or "{}")
        _quality_write("Final passes", lambda: _restore_elements(snap))
    _set_file_prop(UP_FINAL_SNAP, "{}")
    set_quality(RR.FINAL)
