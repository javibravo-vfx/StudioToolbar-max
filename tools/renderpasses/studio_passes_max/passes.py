"""
Render Passes — several renders of the same scene, without duplicating anything.

A pass is a set of RULES, not a recording:
    layers    {layer: "visible" | "matte" | "invisible" | "shadow" | "off"}
    lights    {light or "*": {"on": bool, "mult": float, "cam": bool}}     relative to Base; cam: the camera sees it
    elements  {render element: bool}
    materials {"layer:X" or "object:X": material}             the object's own rule wins over its layer's
Base is the scene as the artist works on it. switch() always goes back to Base and then applies the rules
of the new pass, so nothing piles up from one pass to the next.

What a pass changed is written on each node (user property stm_pass) as [base, applied], and saved with the
.max. Going back compares the two with what is there now:
    untouched                  → the Base value returns
    edited by hand meanwhile   → object states stay for every pass; lights and elements become that pass's rule

A layer that is off in Base is switched on by any pass that gives it a rule (visible, matte, invisible, shadow), and off
again on the way back. Without a rule it stays off.

Nothing else is touched: transforms, modifiers, animation and render settings are common to all.
"""

import json
import os
import re
import uuid

import pymxs

rt = pymxs.runtime

KEY = "stm_render_passes_v1"         # file property: rules, active pass, Base of elements and outputs
RECORD = "stm_pass"                  # node user property: what the active pass changed on it
PARKED = "lightrig_parked_v1"        # lights Light Rig keeps switched off (another setup)

VISIBLE, MATTE, INVISIBLE, SHADOW, OFF = "visible", "matte", "invisible", "shadow", "off"
MODES = (VISIBLE, MATTE, INVISIBLE, SHADOW, OFF)
NO_VOLUME = (MATTE, INVISIBLE, SHADOW)       # what a volume can't be: it is switched off instead
ALL = "*"
SCHEMA = 1

# V-Ray keeps its object properties in the node's user properties
MATTE_PROPS = {
    MATTE:  (("VRay_Matte_Enable", "True"), ("VRay_Matte_Alpha", "-1.0"),
             ("VRay_Matte_Shadows", "False"), ("VRay_Matte_ShadowAlpha", "False")),
    SHADOW: (("VRay_Matte_Enable", "True"), ("VRay_Matte_Alpha", "-1.0"),
             ("VRay_Matte_Shadows", "True"), ("VRay_Matte_ShadowAlpha", "True")),
}
# Invisible = "Visible to Camera" off. It belongs to the object only while its Rendering Control is By Object
CAMERA = "primaryVisibility"
RENDER_PROPS = ("renderable", "inheritVisibility", CAMERA, "secondaryVisibility", "receiveShadows", "castShadows",
                "applyAtmospherics", "renderOccluded")
POWER = ("on", "enabled", "lighton")
INTENSITY = ("multiplier", "intensity_multiplier", "intensity", "power", "intensity_value")


# ── small helpers ────────────────────────────────────────────────────────────
def _undef(v):
    return v is None or str(v) == "undefined"


def _file_prop(key, default=""):
    i = rt.fileProperties.findProperty(rt.Name("custom"), key)
    if i and int(i) > 0:
        return str(rt.fileProperties.getPropertyValue(rt.Name("custom"), i))
    return default


def _set_file_prop(key, value):
    rt.fileProperties.addProperty(rt.Name("custom"), key, value)
    if _file_prop(key) != value:
        raise RuntimeError("Could not save the passes in the scene.")


def _class(node):
    return str(rt.classOf(node))


def _super(node):
    return str(rt.superClassOf(node)).lower()


def is_light(node):
    return _super(node) == "light" and _class(node) != "Targetobject"


def is_volume(node):
    c = _class(node).lower()
    return "volumegrid" in c or "phoenix" in c


def is_object(node):
    """What the grid lists: whatever can render. Cameras, lights, targets and helpers stay out."""
    if is_volume(node):
        return True
    return _super(node) in ("geometryclass", "shape") and _class(node) != "Targetobject"


def layer_name(node):
    return str(node.layer.name)


def _same(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-6 * max(1.0, abs(float(a)))
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


# ── user property buffer: one read and one write per node ────────────────────
def _props(buf):
    out = {}
    for line in buf.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def edit_buffer(buf, values):
    """buf with {key: text or None (remove)}. Every other line stays as it is."""
    left = {k.lower(): (k, v) for k, v in values.items()}
    lines = []
    for line in buf.splitlines():
        key = line.split("=", 1)[0].strip().lower() if "=" in line else None
        if key in left:
            k, v = left.pop(key)
            if v is None:
                continue
            line = "%s = %s" % (k, v)
        lines.append(line)
    lines += ["%s = %s" % (k, v) for k, v in left.values() if v is not None]
    return "\r\n".join(lines)


def _buffer(node):
    v = rt.getUserPropBuffer(node)
    return "" if _undef(v) else str(v)


def _record(buf):
    if RECORD not in buf:
        return None
    raw = _props(buf).get(RECORD)
    try:
        d = json.loads(raw) if raw else None
        return d if isinstance(d, dict) else None
    except ValueError:
        raise ValueError("Unreadable pass data on an object. Nothing was changed.")


# ── invisible to the camera ──────────────────────────────────────────────────
def _hide_from_camera(node):
    """{property: [base, applied]} to stop the camera from seeing a node, and nothing else.
    A node whose Rendering Control is By Layer goes By Object, with the values its layer was giving it."""
    if not getattr(node, "renderByLayer", False):
        return {CAMERA: [bool(getattr(node, CAMERA)), False]}
    out = {}
    for k in RENDER_PROPS:
        own = getattr(node, k, None)
        if own is None or _undef(own):
            continue
        now = getattr(node.layer, k, own)
        out[k] = [bool(own), bool(own if _undef(now) else now)]
    out[CAMERA] = [bool(getattr(node, CAMERA)), False]
    out["renderByLayer"] = [True, False]
    return out


def _write_render(node, values):
    """renderByLayer goes first when it lets go of the layer, and last when it goes back to it."""
    order = sorted(values, key=lambda k: (k == "renderByLayer") == bool(values.get("renderByLayer")))
    for k in order:
        if bool(getattr(node, k)) != values[k]:
            setattr(node, k, values[k])


# ── materials ────────────────────────────────────────────────────────────────
# The Base materials wait in a custom attribute of the scene's root while a pass is on: they are saved with the
# .max even if nothing wears them. "rules" keeps the ones the passes use, for the same reason.
CLAY = "*clay"
CLAY_NAME = "STM_clay"
_MS_MATERIALS = r"""
global STM_PassMatsCA = attributes STM_PassMats attribID:#(0x53544d50, 0x4d617473)
(
    parameters main
    (
        base    type:#materialTab tabSizeVariable:true
        had     type:#boolTab     tabSizeVariable:true
        applied type:#materialTab tabSizeVariable:true
        rules   type:#materialTab tabSizeVariable:true
    )
)
global stmPM_get, stmPM_put, stmPM_base, stmPM_applied, stmPM_clear, stmPM_keep, stmPM_rule
fn stmPM_get make =
(
    local r = undefined
    for i = 1 to (custAttributes.count rootNode) while r == undefined do
    (
        local c = custAttributes.get rootNode i
        if (isProperty c #applied) and (isProperty c #rules) and (isProperty c #had) do r = c
    )
    if r == undefined and make do
    (
        custAttributes.add rootNode STM_PassMatsCA
        r = stmPM_get false
    )
    r
)
fn stmPM_put b a =
(
    local c = stmPM_get true
    append c.had (b != undefined)
    append c.base (if b == undefined then a else b)
    append c.applied a
    c.had.count
)
fn stmPM_base i =
(
    local c = stmPM_get false
    if c != undefined and i <= c.had.count and c.had[i] then c.base[i] else undefined
)
fn stmPM_applied i =
(
    local c = stmPM_get false
    if c != undefined and i <= c.had.count then c.applied[i] else undefined
)
fn stmPM_clear =
(
    local c = stmPM_get false
    if c != undefined do
    (
        c.had = #()
        c.base = #()
        c.applied = #()
    )
    true
)
fn stmPM_keep m =
(
    local c = stmPM_get true
    local k = 0
    for i = 1 to c.rules.count while k == 0 do if c.rules[i] == m do k = i
    if k == 0 do
    (
        append c.rules m
        k = c.rules.count
    )
    k
)
fn stmPM_rule i =
(
    local c = stmPM_get false
    if c != undefined and i <= c.rules.count then c.rules[i] else undefined
)
"""
_ready = []


def _store():
    """rt, with the functions of the material store."""
    if not _ready:
        rt.execute(_MS_MATERIALS)
        _ready.append(True)
    return rt


def _handle(m):
    return None if _undef(m) else int(rt.getHandleByAnim(m))


def _is_material(m):
    return not _undef(m) and _super(m) == "material"


def list_materials():
    """[(name, material)] to choose from: the scene's, the Material Editor's and the ones the passes use."""
    found = {}
    st = load()
    kept = [_store().stmPM_rule(i) for i in (st.get("mats") or {}).values()]
    for source in (list(rt.sceneMaterials), kept, [m for m in list(rt.meditMaterials) if _is_material(m)
                                                    and not re.fullmatch(r"\d+ - Default", str(m.name))]):
        for m in source:
            if _is_material(m) and not str(m.name).startswith(CLAY_NAME):
                found.setdefault(_handle(m), m)
    return sorted(((str(m.name), m) for m in found.values()), key=lambda x: x[0].lower())


def remember(st, m):
    """The key of a material in the rules. Two materials with one name get name, name#2…"""
    slot = int(_store().stmPM_keep(m))
    keys = st.setdefault("mats", {})
    for k, i in keys.items():
        if i == slot:
            return k
    key, n = str(m.name), 1
    while key in keys or key == CLAY:
        n += 1
        key = "%s#%d" % (m.name, n)
    keys[key] = slot
    return key


def find_material(st, key):
    """The material of a rule, None if this scene doesn't have it."""
    slot = (st.get("mats") or {}).get(key)
    if slot:
        m = _store().stmPM_rule(slot)
        if _is_material(m):
            return m
    m = next((m for name, m in list_materials() if name == key), None)      # from a preset: by name
    if m is not None:
        st.setdefault("mats", {})[key] = int(_store().stmPM_keep(m))
    return m


def material_label(st, key):
    """(text, found) to show a rule."""
    if key == CLAY:
        return "Clay", True
    m = find_material(st, key)
    return (key, False) if m is None else (str(m.name), True)


def material_rows(st):
    """The layers and objects the user gave a row in Materials, plus the ones a preset has rules for."""
    out = list(st.get("mat_rows") or [])
    for p in st["passes"]:
        out += [k for k in p.get("materials", {}) if k not in out]
    return sorted(out, key=lambda k: (k.startswith("object:"), k.lower()))


def material_rule(p, node):
    rules_ = p.get("materials") or {}
    if not rules_:
        return None
    own = rules_.get("object:" + str(node.name))
    return own or next((rules_["layer:" + x] for x in _chain(layer_name(node)) if "layer:" + x in rules_), None)


def _clay_plain(clays):
    if None not in clays:
        m = rt.VRayMtl()
        m.name = CLAY_NAME
        m.diffuse = rt.Color(128, 128, 128)
        clays[None] = m
    return clays[None]


def _clay(m, clays, depth=0):
    """A grey material that keeps the cut-out (opacity map) of m: leaves and grass stay leaves and grass."""
    h = _handle(m)
    if h is None or depth > 4:
        return _clay_plain(clays)
    if h in clays:
        return clays[h]
    kind, out = _class(m).lower(), None
    if kind == "vray2sidedmtl":
        out = _clay(m.frontMtl, clays, depth + 1)
    elif kind == "multimaterial":
        subs = [_clay(x, clays, depth + 1) for x in list(m.materialList)]
        if any(s is not clays.get(None) for s in subs):
            out = rt.Multimaterial(numsubs=len(subs))
            out.materialIDList = m.materialIDList
            for i, s in enumerate(subs):
                out.materialList[i] = s
            out.name = CLAY_NAME + "_multi"
    else:
        cut = getattr(m, "texmap_opacity", None)
        if not _undef(cut) and getattr(m, "texmap_opacity_on", True):
            out = rt.VRayMtl()
            out.name = CLAY_NAME + "_cutout"
            out.diffuse = rt.Color(128, 128, 128)
            out.texmap_opacity = cut
    clays[h] = out if out is not None else _clay_plain(clays)
    return clays[h]


def _plan_materials(st, p, nodes, notes):
    """[(node, Base material, the pass's)]. Reads everything before anything changes."""
    out, clays, found, lost = [], {}, {}, set()
    for n in nodes:
        key = material_rule(p, n)
        if key is None:
            continue
        base = n.material
        if key == CLAY:
            new = _clay(base, clays)
        else:
            if key not in found:
                found[key] = find_material(st, key)
            new = found[key]
        if new is None:
            lost.add(key)
        elif _handle(base) != _handle(new):
            out.append((n, base, new))
    for key in sorted(lost):
        notes.append("! The material %s isn't in the scene: %s keeps the Base one" % (key, p["name"]))
    return out


def _restore_material(st, n, rec, notes):
    slot, token = rec
    if token != st.get("mat_token"):
        notes.append("! %s came from another scene with a pass on: check its material" % n.name)
        return
    if _handle(n.material) == _handle(_store().stmPM_applied(slot)):
        base = _store().stmPM_base(slot)
        n.material = rt.undefined if _undef(base) else base
    else:
        notes.append("! %s: the material it was given while a pass was on stays, for every pass" % n.name)


# ── rules ────────────────────────────────────────────────────────────────────
def load():
    raw = _file_prop(KEY)
    st = json.loads(raw) if raw else {}
    if st and st.get("schema") != SCHEMA:
        raise ValueError("These passes were made with a newer Studio Toolbar. Nothing was changed.")
    st.setdefault("schema", SCHEMA)
    st.setdefault("active", "")
    st.setdefault("passes", [])
    return st


def save(st):
    _set_file_prop(KEY, json.dumps(st, ensure_ascii=True, separators=(",", ":")))


def active():
    return load()["active"]


def new_pass(name):
    return {"name": name, "layers": {}, "lights": {}, "elements": {}, "materials": {}, "render": True}


def find(st, name):
    return next((p for p in st["passes"] if p["name"] == name), None)


def check_name(st, name, own=None):
    name = name.strip()
    if not re.fullmatch(r"[\w-]+", name):
        raise ValueError("Use letters, numbers, - or _ (the name goes into the file names).")
    if name.lower() == "base":
        raise ValueError("Base is the scene itself. Choose another name.")
    if any(p["name"].lower() == name.lower() and p["name"] != own for p in st["passes"]):
        raise ValueError("There is already a pass called " + name + ".")
    return name


def _parent_layer(name):
    lyr = rt.LayerManager.getLayerFromName(name)
    if _undef(lyr):
        return None
    try:
        up = lyr.getParent()
        return None if _undef(up) else str(up.name)
    except (AttributeError, RuntimeError, TypeError):
        return None


def layer_mode(p, layer):
    """(mode, layer it comes from). A layer without a rule follows its parent layer; (None, None): no rule."""
    seen, at = set(), layer
    while at and at not in seen:
        if at in p["layers"]:
            return p["layers"][at], at
        seen.add(at)
        at = _parent_layer(at)
    return None, None


def light_rule(p, name):
    """(on or None, multiplier) of a light: its own rule on top of All lights."""
    every, own = p["lights"].get(ALL, {}), p["lights"].get(name, {})
    return own.get("on", every.get("on")), float(every.get("mult", 1.0)) * float(own.get("mult", 1.0))


def light_camera(p, name):
    """Whether the camera sees the shape of a light: True, False or None (as Base)."""
    return p["lights"].get(name, {}).get("cam", p["lights"].get(ALL, {}).get("cam"))


# ── what is in the scene ─────────────────────────────────────────────────────
def _layer(name):
    lyr = rt.LayerManager.getLayerFromName(name)
    return None if _undef(lyr) else lyr


def _chain(name):
    """The layer and the ones above it."""
    out = []
    while name and name not in out:
        out.append(name)
        name = _parent_layer(name)
    return out


def _off_layers(name, changed):
    """The layers of the chain that are off in Base. changed = st["lay"], what the active pass switched on."""
    out = []
    for x in _chain(name):
        lyr = _layer(x)
        if lyr is not None and not (changed[x][0] if x in changed else bool(lyr.on)):
            out.append(x)
    return out


def _base_hidden(node):
    """If the object itself (not its layer) is hidden in Base."""
    rec = _record(_buffer(node)) or {}
    now = bool(node.isNodeHidden)
    return rec["h"][0] if "h" in rec and now == rec["h"][1] else now


def scan(st=None):
    """(objects, lights, layers): layers = {name: {"objects": n, "volumes": n, "off": it doesn't show in Base}}"""
    changed = (load() if st is None else st).get("lay") or {}
    objects, lights, layers = [], [], {}
    for n in list(rt.objects):
        if is_light(n):
            if not _props(_buffer(n)).get(PARKED):
                lights.append(n)
        elif is_object(n):
            objects.append(n)
            d = layers.setdefault(layer_name(n), {"objects": 0, "volumes": 0, "hidden": 0})
            d["objects"] += 1
            d["volumes"] += is_volume(n)
            d["hidden"] += _base_hidden(n)
    for name, d in layers.items():
        # every object hidden one by one is the same as the layer off
        d["all_hidden"] = d["hidden"] == d["objects"]
        d["off"] = d["all_hidden"] or bool(_off_layers(name, changed))
    return objects, lights, layers


def layer_tree(layers):
    """[(name, depth)] as the Scene Explorer nests them, with the parent layers that hold no objects of their own."""
    kids, tops = {}, set()
    for name in layers:
        chain = _chain(name)
        tops.add(chain[-1])
        for child, parent in zip(chain, chain[1:]):
            kids.setdefault(parent, set()).add(child)
    out = []

    def walk(name, depth):
        out.append((name, depth))
        for k in sorted(kids.get(name, ()), key=str.lower):
            walk(k, depth + 1)
    for t in sorted(tops, key=str.lower):
        walk(t, 0)
    return out


def shows_in_base(name):
    """If the layer and the ones above it are on in Base, whatever pass is on."""
    return not _off_layers(name, load().get("lay") or {})


def other_layers(layers):
    """Layers left out of the grid: they only hold lights, cameras or helpers."""
    shown = {n for n, _d in layer_tree(layers)}
    return sorted({layer_name(n) for n in list(rt.objects)} - shown, key=str.lower)


def xref_scenes():
    try:
        return int(rt.xrefs.getXRefFileCount())
    except Exception:  # noqa: BLE001
        return 0


def unset_layers(p, layers):
    """Layers that show in Base and have no rule in the pass (one that is off in Base just stays off)."""
    return [x for x, d in layers.items() if layer_mode(p, x)[0] is None and not d["off"]]


def _wanted(p, node, layers, dark):
    """(mode, hidden or None) for an object: hidden None = leave it as it is in Base.
    dark: the layers that stay off in this pass. Their objects don't render, so they aren't touched."""
    layer = layer_name(node)
    if layer in dark:
        return OFF, None
    mode, info = layer_mode(p, layer)[0], layers[layer]
    if mode in NO_VOLUME and is_volume(node):
        mode = OFF
    if mode == OFF or (mode is None and info["off"]):
        return OFF, True
    return mode or VISIBLE, (False if info["all_hidden"] else None)


# ── lights ───────────────────────────────────────────────────────────────────
def _prop_names(obj):
    return [str(n).lstrip("#") for n in rt.getPropNames(obj)]


def selected_lights():
    """Names of the lights selected in the scene. In MAXScript: it is asked often, and the selection can be thousands of objects."""
    return {str(n) for n in rt.execute("(for o in selection where superClassOf o == light collect o.name)")}


def light_keys(node):
    """(power property, intensity property) of a light, None for the one it doesn't have."""
    names = {n.lower(): n for n in _prop_names(node)}
    order = INTENSITY
    if _class(node).lower() in ("free_light", "target_light"):       # photometric: its multiplier is a dimmer
        order = ("intensity",)
    on = next((names[k] for k in POWER if k in names), None)
    amount = next((names[k] for k in order if k in names), None)
    if amount is not None and not isinstance(rt.getProperty(node, amount), (int, float)):
        amount = None
    return on, amount


def light_shape_key(node):
    """The property that hides the light itself from the camera (Invisible, in V-Ray). None: it has no shape to hide."""
    key = next((n for n in _prop_names(node) if n.lower() == "invisible"), None)
    if key is None and _class(node).lower().startswith("vray"):      # some versions only answer to getProperty
        try:
            key = "invisible" if isinstance(rt.getProperty(node, "invisible"), (bool, int)) else None
        except Exception:  # noqa: BLE001
            key = None
    return key


def _animated(node, prop):
    try:
        c = rt.getPropertyController(node, rt.Name(prop))
        return not _undef(c) and bool(getattr(c, "isAnimated", False))
    except Exception:  # noqa: BLE001
        return False


def _shared_id(node):
    """Instanced lights share their settings: the same id for all of them."""
    try:
        return str(rt.getHandleByAnim(node.baseObject))
    except Exception:  # noqa: BLE001
        return "node %d" % int(node.handle)


# ── render elements and outputs ──────────────────────────────────────────────
def _elements_mgr():
    try:
        m = rt.maxOps.GetCurRenderElementMgr()
        return None if _undef(m) else m
    except Exception:  # noqa: BLE001
        return None


def elements():
    """[(key, element, index)] — two elements with the same name get name, name#2…"""
    m = _elements_mgr()
    out, seen = [], {}
    for i in range(int(m.NumRenderElements()) if m is not None else 0):
        el = m.GetRenderElement(i)
        name = str(el.elementName)
        seen[name] = seen.get(name, 0) + 1
        out.append((name if seen[name] == 1 else "%s#%d" % (name, seen[name]), el, i))
    return out


def split_output(path):
    """(folder, name without version, _v012, separator, .exr)"""
    folder, fn = os.path.split(path)
    stem, ext = os.path.splitext(fn)
    m = re.match(r"^(.*?)(_v\d+)?([._]*)#*$", stem, re.I)
    return folder, m.group(1), m.group(2) or "", m.group(3), ext or ".exr"


def pass_output(base, name, preview=False):
    """…\\SHOT_lighting_v012\\SHOT_lighting_v012_.exr → …\\SHOT_lighting_v012\\ENV\\SHOT_lighting_ENV_v012_.exr"""
    folder, stem, ver, sep, ext = split_output(base)
    sub = os.path.join(folder, "_preview", name) if preview else os.path.join(folder, name)
    return os.path.join(sub, "%s_%s%s%s%s" % (stem, name, ver, sep, ext))


def _safe(name):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_")


RAW = (("output_saveRawFile", "output_rawFileName"), ("output_splitgbuffer", "output_splitfilename"))


def _absolute(path):
    """Max can make V-Ray's paths relative to the project, and then V-Ray writes the file names in capitals."""
    if not path or re.match(r"[A-Za-z]:|[\\/]{2}|/", path):
        return path
    project = str(rt.pathConfig.getCurrentProjectFolder() or "")
    return os.path.normpath(os.path.join(project, path.replace("\\", os.sep))) if project else path


def _outputs():
    """Every output path of the scene, by key."""
    out = {"file": str(rt.rendOutputFilename or "")}
    r = rt.renderers.current
    for _flag, prop in RAW:
        try:
            v = getattr(r, prop)
            if isinstance(v, str):
                out[prop] = _absolute(v)
        except Exception:  # noqa: BLE001
            pass
    m = _elements_mgr()
    for key, _el, i in elements():
        v = m.GetRenderElementFilename(i)
        out["el:" + key] = "" if _undef(v) else str(v)
    return out


def _write_output(key, value):
    if key == "file":
        rt.rendOutputFilename = value
    elif key.startswith("el:"):
        i = next((i for k, _el, i in elements() if k == key[3:]), None)
        if i is not None:
            _elements_mgr().SetRenderElementFilename(i, value)
    else:
        setattr(rt.renderers.current, key, value)


def _same_path(a, b):
    return a is not None and a.replace("\\", "/").lower() == b.replace("\\", "/").lower()


def output_reference(outs):
    """The path the passes are named after: the render output, else V-Ray's raw / split file."""
    return outs.get("file") or next((outs[p] for _f, p in RAW if outs.get(p)), "")


def _set_outputs(st, p, preview=False, make=False):
    """Sends every output that is on to the pass's folder. st["out"] keeps {key: [base, applied]}."""
    _base_outputs(st)
    now = _outputs()
    ref = output_reference(now)
    if not ref:
        return ""
    path = pass_output(ref, p["name"], preview)
    folder, stem = os.path.split(path)
    stem, ext = os.path.splitext(stem)
    sep = re.search(r"[._]*$", stem).group(0)
    base = stem[:len(stem) - len(sep)]
    want = {}
    if now["file"]:
        want["file"] = path
    r = rt.renderers.current
    for flag, prop in RAW:
        if prop in now and getattr(r, flag, False):
            want[prop] = os.path.join(folder, base + sep + (os.path.splitext(now[prop])[1] or ".exr"))
    for key, el, _i in elements():
        if el.enabled:
            e = os.path.splitext(now["el:" + key])[1] or ext
            want["el:" + key] = os.path.join(folder, "%s_%s%s%s" % (base, _safe(key), sep, e))
    if make or os.path.isdir(os.path.dirname(ref)):
        os.makedirs(folder, exist_ok=True)
    for key, value in want.items():
        st["out"][key] = [now[key], value]
    save(st)
    for key, value in want.items():
        _write_output(key, value)
    return path


def _base_outputs(st):
    """Puts the outputs back. A path changed meanwhile (Set Render) is the new Base."""
    now = _outputs()
    for key, (base, applied) in (st.get("out") or {}).items():
        if key in now and _same_path(now[key], applied):
            _write_output(key, base)
    st["out"] = {}


# ── the Render Setup window ──────────────────────────────────────────────────
def _dialog(action):
    """Render Setup, if open, holds its own copy of the settings: commit it first, refresh it after."""
    d = getattr(rt, "renderSceneDialog", None)
    if d is not None and d.isOpen():
        getattr(d, action)()


# ── Base ⇄ pass ──────────────────────────────────────────────────────────────
def _to_base(st, notes, keep_edits=True):
    """Undoes the active pass, node by node, from what each node remembers."""
    p = find(st, st["active"])
    todo = []
    for n in list(rt.objects):
        buf = _buffer(n)
        rec = _record(buf)
        if rec is None:
            continue
        light = None
        if "l" in rec:
            # read every light before writing any: instances share their values
            light = {k: (b, a, rt.getProperty(n, k)) for k, (b, a) in rec["l"].items()}
        todo.append((n, buf, rec, light))

    if p is not None and keep_edits:
        for n, _buf, rec, light in todo:
            if light:
                _absorb(p, str(n.name), rec, light, notes)
        for key, el, _i in elements():
            pair = (st.get("el") or {}).get(key)
            if pair and bool(el.enabled) != pair[1]:
                p["elements"][key] = bool(el.enabled)
                notes.append("%s: %s in %s" % (key, "on" if el.enabled else "off", p["name"]))

    for n, buf, rec, light in todo:
        values = {RECORD: None}
        have = _props(buf)
        for k, (base, applied) in (rec.get("m") or {}).items():
            cur = have.get(k.lower())
            if cur is not None and _same(cur, applied):
                values[k] = base
        if light:
            for k, (base, _a, _c) in light.items():
                if not _same(rt.getProperty(n, k), base):
                    rt.setProperty(n, k, base)
        if "h" in rec and bool(n.isNodeHidden) == rec["h"][1]:
            n.isNodeHidden = rec["h"][0]
        if "r" in rec:
            # a value changed by hand while the pass was on stays, as with the other object states
            _write_render(n, {k: b for k, (b, a) in rec["r"].items() if bool(getattr(n, k)) == a})
        if "mt" in rec:
            _restore_material(st, n, rec["mt"], notes)
        rt.setUserPropBuffer(n, edit_buffer(buf, values))       # last: until here the node can still be undone

    if any("mt" in rec for _n, _b, rec, _l in todo):
        _store().stmPM_clear()
    for name, (base, applied) in (st.get("lay") or {}).items():
        lyr = _layer(name)
        if lyr is None:
            notes.append("! The layer %s was renamed or deleted while a pass was on: it was off in Base" % name)
        elif bool(lyr.on) == applied:
            lyr.on = base
    for key, el, _i in elements():
        pair = (st.get("el") or {}).get(key)
        if pair:
            el.enabled = pair[0]
    st["el"] = {}
    st["lay"] = {}
    _base_outputs(st)
    st["active"] = ""


def _absorb(p, name, rec, light, notes):
    """A light changed by hand while the pass was on: that is the pass's own setting, not the scene's."""
    on, amount, shape = (list(rec.get("k") or []) + [None] * 3)[:3]      # scenes saved before 4.28 have two
    rule = dict(p["lights"].get(name, {}))
    if on in light:
        _b, applied, cur = light[on]
        if bool(cur) != bool(applied):
            rule["on"] = bool(cur)
    if shape in light:
        _b, applied, cur = light[shape]
        if bool(cur) != bool(applied):
            rule["cam"] = not cur
    if amount in light:
        base, applied, cur = light[amount]
        if not _same(cur, applied):
            every = float(p["lights"].get(ALL, {}).get("mult", 1.0))
            if base and every:
                rule["mult"] = round(float(cur) / float(base) / every, 4)
            else:
                notes.append("! %s is 0 in Base: the change made in %s was not kept" % (name, p["name"]))
    if rule != p["lights"].get(name, {}):
        p["lights"][name] = rule
        notes.append("%s: kept as %s's own" % (name, p["name"]))


def _apply(st, p, notes):
    objects, lights, layers = scan(st)
    on = []                                     # layers off in Base that this pass needs
    for name in layers:
        if layer_mode(p, name)[0] not in (None, OFF):
            on += [x for x in _off_layers(name, {}) if x not in on]
    dark = {x for x in layers if any(y not in on for y in _off_layers(x, {}))}
    st["active"] = p["name"]
    st["lay"] = {x: [False, True] for x in on}
    st["mat_token"] = uuid.uuid4().hex[:8]
    save(st)                                    # first: if something stops half way, Base knows what to undo
    for x in on:                                # before the objects: in a layer that is off, hiding doesn't take
        _layer(x).on = True

    volumes, seen, slots = set(), set(), {}
    shown = [n for n in objects if not is_volume(n) and _wanted(p, n, layers, dark)[0] != OFF]
    swap = {int(n.handle): (b, a) for n, b, a in _plan_materials(st, p, shown, notes)}
    for n in objects:
        if is_volume(n) and layer_mode(p, layer_name(n))[0] in NO_VOLUME:
            volumes.add(layer_name(n))
        mode, hide = _wanted(p, n, layers, dark)
        now = bool(n.isNodeHidden)
        buf = _buffer(n)
        rec, values = {}, {}
        if hide is not None and hide != now:
            rec["h"] = [now, hide]
        if mode in MATTE_PROPS:
            have = _props(buf)
            rec["m"] = {k: [have.get(k.lower()), v] for k, v in MATTE_PROPS[mode]}
            values = dict(MATTE_PROPS[mode])
        if mode == INVISIBLE:
            rec["r"] = _hide_from_camera(n)
        if int(n.handle) in swap:
            pair = swap[int(n.handle)]
            both = tuple(_handle(m) for m in pair)
            if both not in slots:
                slots[both] = int(_store().stmPM_put(*pair))
            rec["mt"] = [slots[both], st["mat_token"]]
        if not rec:
            continue
        values[RECORD] = json.dumps(rec, separators=(",", ":"))
        rt.setUserPropBuffer(n, edit_buffer(buf, values))
        if "h" in rec:
            n.isNodeHidden = hide
        if "mt" in rec:
            n.material = swap[int(n.handle)][1]
        if "r" in rec:
            _write_render(n, {k: a for k, (_b, a) in rec["r"].items()})
            if getattr(n, CAMERA):
                seen.add(str(n.name))
    if seen:
        notes.append("! The camera still sees, in %s: %s" % (p["name"], ", ".join(sorted(seen)[:5])))
    if volumes:
        notes.append("Volumes can't be a matte or invisible, hidden in %s: %s" % (p["name"], ", ".join(sorted(volumes))))

    plan, shared = [], {}
    for n in lights:
        name = str(n.name)
        on_key, amount_key = light_keys(n)
        shape_key = light_shape_key(n)
        on, mult = light_rule(p, name)
        sees = light_camera(p, name)
        vals = {}
        if on_key:
            if _animated(n, on_key):
                if on is not None:
                    notes.append("! %s: its on/off is animated, left as it is" % name)
            else:
                b = bool(rt.getProperty(n, on_key))
                # a light that is off in Base stays off unless its own rule turns it on
                own = p["lights"].get(name, {}).get("on")
                vals[on_key] = [b, b if on is None or (on and own is None) else on]
        elif on is False:
            notes.append("! %s has no on/off switch" % name)
        if amount_key:
            if _animated(n, amount_key):
                if not _same(mult, 1.0) and on is not False:
                    notes.append("! %s: its intensity is animated, not multiplied (use a Light Select in comp)" % name)
            else:
                b = float(rt.getProperty(n, amount_key))
                vals[amount_key] = [b, b * mult]
        elif not _same(mult, 1.0):
            notes.append("! %s has no intensity to multiply" % name)
        if shape_key:
            if _animated(n, shape_key):
                if sees is not None:
                    notes.append("! %s: its Invisible is animated, left as it is" % name)
            else:
                b = bool(rt.getProperty(n, shape_key))
                vals[shape_key] = [b, b if sees is None else not sees]
        elif p["lights"].get(name, {}).get("cam") is False:
            notes.append("%s has no Invisible option: this kind of light has no shape for the camera to see" % name)
        sid = _shared_id(n)
        if vals:
            if sid in shared and shared[sid][1] != vals:
                notes.append("! %s is an instance of %s: both follow %s's rule" % (name, shared[sid][0], shared[sid][0]))
                vals = shared[sid][1]
            shared.setdefault(sid, (name, vals))
        plan.append((n, vals, [on_key, amount_key, shape_key]))
    for n, vals, keys in plan:
        rt.setUserPropBuffer(n, edit_buffer(_buffer(n), {
            RECORD: json.dumps({"l": vals, "k": keys}, separators=(",", ":"))}))
    for n, vals, _keys in plan:
        for k, (b, a) in vals.items():
            if a != b:
                rt.setProperty(n, k, a)

    st["el"] = {}
    for key, el, _i in elements():
        b = bool(el.enabled)
        st["el"][key] = [b, p["elements"].get(key, b)]
    save(st)
    for key, el, _i in elements():
        b, a = st["el"][key]
        if a != b:
            el.enabled = a
    _set_outputs(st, p)
    missing = unset_layers(p, layers)
    if missing:
        notes.append("! No rule in %s, rendered as visible: %s" % (p["name"], ", ".join(sorted(missing))))


class _Quiet:
    """No redraws, no Auto Key and no undo record while a pass is switched."""
    def __enter__(self):
        self.ctx = [pymxs.undo(False), pymxs.animate(False)]
        for c in self.ctx:
            c.__enter__()
        rt.disableSceneRedraw()

    def __exit__(self, *exc):
        rt.enableSceneRedraw()
        for c in reversed(self.ctx):
            c.__exit__(*exc)
        rt.redrawViews()
        return False


def switch(name, edit=None):
    """Goes to a pass ("" = Base). edit(st) changes the rules on the way, with the scene in Base.
    Returns notes; the ones that start with ! deserve a look."""
    st = load()
    if name and find(st, name) is None and edit is None:
        raise ValueError("There is no pass called " + name + ".")
    notes = []
    _dialog("commit")
    with _Quiet():
        _to_base(st, notes)
        if edit is not None:
            edit(st)
        save(st)
        p = find(st, name) if name else None
        if p is not None:
            try:
                _apply(st, p, notes)
                save(st)
            except Exception:
                back = load()
                back["el"] = st.get("el") or back.get("el")
                _to_base(back, [], keep_edits=False)
                save(back)
                _dialog("update")
                raise
    _dialog("update")
    return notes


def edit(fn):
    """Changes the rules (fn(st)) and re-applies the pass that is on."""
    return switch(load()["active"], fn)


def retarget():
    """After Set Render: the path it wrote is the new Base, the active pass gets its own folder in it."""
    st = load()
    p = find(st, st["active"])
    if p is None:
        return ""
    _dialog("commit")
    path = _set_outputs(st, p)
    save(st)
    _dialog("update")
    return path


def pending():
    """How many objects don't follow the active pass (imported, or moved to another layer, after switching)."""
    st = load()
    p = find(st, st["active"])
    if p is None:
        return sum(1 for n in list(rt.objects) if RECORD in _buffer(n))
    count = 0
    objects, lights, layers = scan(st)
    dark = {x for x in layers if _off_layers(x, {}) and layer_mode(p, x)[0] in (None, OFF)}     # off right now
    for n in objects:
        if layer_name(n) in dark:
            continue
        mode, hide = _wanted(p, n, layers, dark)
        rec = _record(_buffer(n)) or {}
        have = VISIBLE
        if "m" in rec:
            have = SHADOW if _same(rec["m"]["VRay_Matte_Shadows"][1], "True") else MATTE
        elif "r" in rec:
            have = INVISIBLE
        if hide is True:
            ok = bool(n.isNodeHidden)
        else:
            ok = have == mode and (hide is None and rec.get("h", [0, 0])[1] is not True or hide is False and not n.isNodeHidden)
            ok = ok and all(_layer(x).on for x in _chain(layer_name(n)) if _layer(x) is not None) if layer_mode(p, layer_name(n))[0] else ok
        key = material_rule(p, n) if mode != OFF and not is_volume(n) else None
        if ok and "mt" not in rec and key and key != CLAY:
            m = find_material(st, key)
            ok = m is None or _handle(m) == _handle(n.material)
        elif ok and key == CLAY:
            ok = "mt" in rec
        count += not ok
    return count + sum(1 for n in lights if _record(_buffer(n)) is None)


# ── render ───────────────────────────────────────────────────────────────────
def cameras():
    return sorted((n for n in list(rt.objects) if _super(n) == "camera"), key=lambda n: str(n.name).lower())


def default_camera():
    """The one of the active view; else the scene's only camera."""
    c = rt.getActiveCamera()
    if not _undef(c):
        return c
    cams = cameras()
    return cams[0] if len(cams) == 1 else None


def current_frame():
    return int(rt.execute("(currentTime.frame as integer)"))


def _frame(t):
    """A Max time (or number) as a frame."""
    f = getattr(t, "frame", t)
    return int(round(float(f)))


def parse_frames(text):
    """'1001, 1005-1010' → [(1001, 1001), (1005, 1010)]"""
    out = []
    for part in text.split(","):
        m = re.fullmatch(r"\s*(-?\d+)\s*(?:-\s*(-?\d+)\s*)?", part)
        if not m:
            raise ValueError("Can't read the Frames of Render Setup: " + text)
        a = int(m.group(1))
        out.append((a, int(m.group(2)) if m.group(2) else a))
    return out


def frames():
    """([(first, last)], every nth) as Render Setup has them."""
    kind, nth = int(rt.rendTimeType), max(1, int(rt.rendNThFrame))
    if kind == 2:
        return [(_frame(rt.animationRange.start), _frame(rt.animationRange.end))], nth
    if kind == 3:
        return [(_frame(rt.rendStart), _frame(rt.rendEnd))], nth
    if kind == 4:
        return parse_frames(str(rt.rendPickupFrames)), 1
    f = current_frame()
    return [(f, f)], 1


def _ms_path(s):
    return '@"%s"' % s.replace('"', "")


def _render(camera, path, first, last, nth):
    """One render() call. True if it was cancelled."""
    span = "frame:%d" % first if first == last else "fromframe:%d toframe:%d nthframe:%d" % (first, last, nth)
    out = "outputfile:(%s)" % _ms_path(path) if path else ""
    res = rt.execute("( local c = false; render camera:(maxOps.getNodeByHandle %d) %s %s vfb:true quiet:true "
                     "renderElements:true cancelled:&c; c )" % (int(camera.handle), span, out))
    return str(res).lower() == "true"


def existing(names, preview=False):
    """The passes, among names, whose output folder already has files."""
    ref = base_reference()
    out = []
    for n in names:
        d = os.path.dirname(pass_output(ref, n, preview)) if ref else ""
        if d and os.path.isdir(d) and any(files for _r, _d, files in os.walk(d)):
            out.append(n)
    return out


def base_reference():
    """The Base output path, whatever pass is on."""
    st, outs = load(), _outputs()
    for key, (base, applied) in (st.get("out") or {}).items():
        if _same_path(outs.get(key), applied):
            outs[key] = base
    return output_reference(outs)


def render_passes(names, camera, still=False, scale=100, progress=None):
    """Renders the passes one after the other, each into its own folder, and leaves the scene in Base.
    still: only the current frame. A still or a reduced size goes to _preview, never over the final frames.
    progress(i, n, name) -> False stops before that pass. Returns {"done": [paths], "cancelled": bool, "notes": []}"""
    if not names:
        raise ValueError("Tick at least one pass to render.")
    if camera is None:
        raise ValueError("Choose the camera to render.")
    if not base_reference():
        raise ValueError("The scene has no render output yet. Use Set Render first.")
    if still:
        f = current_frame()
        spans, nth = [(f, f)], 1
    else:
        spans, nth = frames()
    preview = still or scale != 100
    d = getattr(rt, "renderSceneDialog", None)
    if d is not None and d.isOpen():
        d.commit()
        d.close()
    size = (int(rt.renderWidth), int(rt.renderHeight))
    done, notes, cancelled = [], [], False
    try:
        for i, name in enumerate(names):
            if progress is not None and progress(i, len(names), name) is False:
                cancelled = True
                break
            notes += switch(name)
            st = load()
            path = _set_outputs(st, find(st, name), preview=preview, make=True)
            save(st)
            if scale != 100:
                rt.renderWidth = max(1, int(round(size[0] * scale / 100.0)))
                rt.renderHeight = max(1, int(round(size[1] * scale / 100.0)))
            # the V-Ray Frame Buffer (raw / split outputs) saves on its own: Max would write the same frames again
            r = rt.renderers.current
            own = getattr(r, "output_on", True) and any(getattr(r, flag, False) for flag, _p in RAW)
            target = "" if own else path
            for a, b in spans:
                cancelled = _render(camera, target, a, b, nth)
                if cancelled:
                    break
            if cancelled:
                break
            done.append(path)
    finally:
        rt.renderWidth, rt.renderHeight = size
        notes += switch("")
    return {"done": done, "cancelled": cancelled, "notes": list(dict.fromkeys(notes))}


# ── presets ──────────────────────────────────────────────────────────────────
def rules(st):
    return {"schema": SCHEMA, "passes": st["passes"]}


def read_preset(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("schema") != SCHEMA or not isinstance(d.get("passes"), list):
        raise ValueError("Not a Render Passes preset: " + path)
    out = []
    for p in d["passes"]:
        q = new_pass(check_name({"passes": out}, str(p["name"])))
        q["layers"] = {str(k): v for k, v in p.get("layers", {}).items() if v in MODES}
        q["lights"] = {str(k): dict(v) for k, v in p.get("lights", {}).items()}
        q["elements"] = {str(k): bool(v) for k, v in p.get("elements", {}).items()}
        q["materials"] = {str(k): str(v) for k, v in p.get("materials", {}).items()}
        q["render"] = bool(p.get("render", True))
        out.append(q)
    return out


def delete_preset(path):
    """Only the file: the scenes that loaded it keep their passes."""
    if not path.lower().endswith(".json"):
        raise ValueError("Not a Render Passes preset: " + path)
    os.remove(path)


def write_preset(path, st):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rules(st), f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# first match wins
GUESS = (
    ("relight", r"(piso|suelo|ruta|floor|ground|road)[_ ]?(luz|light)|(luz|light)[_ ]?(piso|suelo|ruta|floor|ground|road)"),
    ("fx", r"polvo|bruma|humo|dust|smoke|fog|mist|vdb|volum"),
    ("fg", r"cerca|foreground|(^|_)(fg|near)(_|$)"),
    ("ground", r"piso|terreno|suelo|ground|terrain|floor|road|ruta"),
    ("veg", r"veg|pasto|plant|arbust|arbol|cardo|cortadera|rama|umbela|mata|vuelo|hoja|champa|tierra|grass|tree|bush|leaf|leaves|foliage|weed|shrub|thistle|branch|twig|dirt|soil|forest"),
    ("veh", r"persona|people|character|ambul|(^|_)amb(_|$)|vehic|(^|_)(car|auto|van)(_|$)|escombro|debris|tabla|piedra|terron|rock|stone|plank"),
    # by the start of the name, when no word in it says more
    ("veg", r"^(env|set)(_|$)|environment"),
)
# everything is CG: one render of all of it, the effects, and what is close to the camera
MAIN = ("MAIN", "FX", "FG")
MAIN_STARTER = {
    #          MAIN     FX       FG
    "veh":     (VISIBLE, MATTE, INVISIBLE),
    "veg":     (VISIBLE, MATTE, INVISIBLE),
    "ground":  (VISIBLE, MATTE, INVISIBLE),
    "fx":      (OFF, VISIBLE, OFF),
    "fg":      (OFF, OFF, VISIBLE),
    "relight": (OFF, OFF, OFF),
}
# the same with the main object apart from its surroundings
STARTER = {
    #        HERO     ENV      FX
    "veh":    (VISIBLE, MATTE, MATTE),
    "veg":    (MATTE, VISIBLE, MATTE),
    "fx":     (OFF, OFF, VISIBLE),
    "fg":     (MATTE, VISIBLE, MATTE),
    "ground": (MATTE, VISIBLE, MATTE),
    "relight": (OFF, OFF, OFF),
}
# over a real plate: what the scene does to the ground (its shadow, its light) comes out on its own
PLATE = ("HERO", "SHADOW", "LIGHT", "FX")
PLATE_STARTER = {
    #          HERO     SHADOW     LIGHT      FX
    "veh":     (VISIBLE, INVISIBLE, INVISIBLE, MATTE),
    "veg":     (VISIBLE, INVISIBLE, INVISIBLE, MATTE),
    "fg":      (VISIBLE, INVISIBLE, INVISIBLE, MATTE),
    "fx":      (OFF, OFF, OFF, VISIBLE),
    "ground":  (MATTE, SHADOW, OFF, MATTE),
    "relight": (OFF, OFF, VISIBLE, OFF),     # a copy of the ground that wears the plate
}
LAMP = r"faro|headl|tail|brake|traser|siren|baliza|roj[ao]|ambul|vehic"


def _kinds(layers):
    """{layer: what it seems to hold, from its name}. A name it doesn't know isn't there."""
    out = {}
    for name, _depth in layer_tree(layers):
        info = layers.get(name) or {"objects": 0, "volumes": 0}
        kind = next((k for k, rx in GUESS if re.search(rx, name, re.I)), None)
        if info["volumes"] and info["volumes"] == info["objects"]:
            kind = "fx"
        if kind:
            out[name] = kind
    return out


def _guessed(names, table, kinds):
    out = [new_pass(n) for n in names]
    for layer, kind in kinds.items():
        for p, mode in zip(out, table[kind]):
            p["layers"][layer] = mode
    return out


def main_starter(layers):
    """MAIN / FX / FG, for a scene that is all CG. Returns (passes, notes)."""
    kinds = _kinds(layers)
    out = _guessed(MAIN, MAIN_STARTER, kinds)
    near = [n for n, k in kinds.items() if k == "fg"]
    if near:
        return out, ["Close to the camera, in FG: " + ", ".join(near)]
    out[2]["render"] = False
    return out, ["! No layer looks close to the camera: give one Visible in FG, or delete FG. It is unticked"]


def starter(layers):
    """HERO / ENV / FX, with the rules guessed from the layer names. A name it doesn't know gets no rule."""
    return _guessed(("HERO", "ENV", "FX"), STARTER, _kinds(layers))


def lamps(lights):
    """The lights the vehicle carries: by their name, or because they hang from it."""
    veh = dict(GUESS)["veh"]
    out = []
    for n in lights:
        found = re.search(LAMP, str(n.name), re.I)
        up = getattr(n, "parent", None)
        while not found and up is not None and not _undef(up):
            found = re.search(veh, str(up.name), re.I)
            up = getattr(up, "parent", None)
        if found:
            out.append(str(n.name))
    return out


def plate_starter(layers, lights):
    """HERO / SHADOW / LIGHT / FX, to put the scene over a real plate. Returns (passes, notes, rows of Materials).
    SHADOW has every light but the vehicle's, LIGHT only the vehicle's."""
    kinds, notes, rows = _kinds(layers), [], []
    out = _guessed(PLATE, PLATE_STARTER, kinds)
    shadow, light = out[1], out[2]
    if "relight" not in kinds.values():
        for name, kind in kinds.items():
            if kind == "ground":
                light["layers"][name] = VISIBLE
                rows.append("layer:" + name)
        notes.append("! In Materials, give the ground the material with the plate, in LIGHT"
                     + ("" if rows else ". No layer looks like the ground"))
    found = lamps(lights)
    light["lights"][ALL] = {"on": False}
    for name in found:
        shadow["lights"][name] = {"on": False}
        light["lights"][name] = {"on": True}
    if found:
        notes.append("Lights of the vehicle: " + ", ".join(found))
    else:
        notes.append("! No light looks like the vehicle's. In Lights, switch them Off in SHADOW and On in LIGHT")
    return out, notes, rows
