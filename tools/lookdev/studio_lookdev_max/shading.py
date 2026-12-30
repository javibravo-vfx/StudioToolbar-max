# -*- coding: utf-8 -*-
"""
Lookdev Rig · Shading — the Max side (pymxs). The rules are in shared/python/studio_shading/rig.py.

An asset is a set of objects tagged lookrig_asset=<name> + lookrig_id=<id> (user props). A material is read as flat
paths → values, maps and sub-materials included ("texmap_diffuse/fileName", "materialList[2]/reflection"…), so two
shots can be compared value by value. Publishing writes the values (.json) and the materials themselves (.mat): Sync
sets the values that differ and, when a material is missing or its maps changed, brings it from the .mat.

A shot's overrides (material values, the material an object has) are kept in the scene (file property
lookrig_overrides_<asset>) and in the shot setup file, with their values.
"""

import json
import uuid
import re
import traceback
import os
import tempfile
from .texture_publish import Collector, TOKEN, texture_param
from . import match

import pymxs
from pymxs import runtime as rt

from studio_shading import rig as R

UP_ASSET, UP_ID = "lookrig_asset", "lookrig_id"
UP_LOCAL = "lookrig_local"          # an object only this shot has: it wears the asset's materials, and isn't published with it
SKIP_PROPS = {"name", "bitmap", "showinviewport", "viewportmtl", "realworldscale", "mapchannelnames",
              "coords", "output", "renderelements", "nodes", "instancemgr"}
MAX_DEPTH = 8


def _undef(v):
    return v is None or str(v) == "undefined"


def _cls(v):
    try:
        return rt.classOf(v)
    except Exception:  # noqa: BLE001
        return None


def _prop_names(obj):
    try:
        return [str(n).lstrip("#") for n in rt.getPropNames(obj)]
    except Exception:  # noqa: BLE001
        return []


def pass_materials():
    """The render pass (tools/renderpasses) that is on and gives other materials, "" if there is none."""
    try:
        d = json.loads(_file_prop("stm_render_passes_v1", "") or "{}")
        on = d.get("active") or ""
        return on if any(p["name"] == on and p.get("materials") for p in d.get("passes", [])) else ""
    except (ValueError, TypeError, KeyError, AttributeError):
        return ""


def _base_material(node):
    """(True, material in Base) when the render pass that is on changed it."""
    m = re.search(r"^\s*stm_pass\s*=\s*(\{.*\})\s*$", str(rt.getUserPropBuffer(node)), re.M)
    slot = json.loads(m.group(1)).get("mt") if m else None
    if not slot:
        return False, None
    return True, rt.execute("(local c; for i = 1 to custAttributes.count rootNode do (local a = custAttributes.get rootNode i; "
                            "if isProperty a #applied and isProperty a #rules do c = a); "
                            "if c != undefined and c.had[%d] == true then c.base[%d] else undefined)" % (slot[0], slot[0]))


def _get(obj, p):
    if p == "material":
        try:
            changed, base = _base_material(obj)
            if changed:
                return base
        except Exception:  # noqa: BLE001
            pass
    try:
        return rt.getProperty(obj, p)
    except Exception:  # noqa: BLE001
        return None


def _is_mtl(v):
    try:
        return not _undef(v) and rt.superClassOf(v) == rt.material
    except Exception:  # noqa: BLE001
        return False


def _is_map(v):
    try:
        return not _undef(v) and rt.superClassOf(v) == rt.textureMap
    except Exception:  # noqa: BLE001
        return False


def new_id():
    return "lr_" + uuid.uuid4().hex[:12]


# ── tags ─────────────────────────────────────────────────────────────────────
def get_tag(node, key):
    try:
        # Some bridges return a typed number/time even with asString=True.
        # Read just this literal line. Never evaluate user property text.
        if key == UP_ID:
            try:
                buf = str(rt.getUserPropBuffer(node))
                for line in buf.splitlines():
                    lhs, sep, rhs = line.partition("=")
                    if sep and lhs.strip().casefold() == UP_ID:
                        value = rhs.strip()
                        if len(value) >= 2 and value[0] == value[-1] == '"':
                            value = value[1:-1]
                        return value
            except Exception:
                pass
        # IDs are opaque text. Legacy getUserProp can turn them into numbers or time values.
        try:
            v = rt.getUserPropVal(node, key, asString=True)
        except (AttributeError, TypeError):
            v = rt.getUserProp(node, key)
        return "" if _undef(v) else str(v)
    except Exception:  # noqa: BLE001
        return ""


def set_tag(node, key, value):
    try:
        rt.setUserPropVal(node, key, str(value), quoteStrings=(key == UP_ID and str(value)[:1].isdigit()))
    except (AttributeError, TypeError):
        rt.setUserProp(node, key, str(value))


def clear_tags(node):
    """Takes the asset's tags off an object (nothing else of its user props)."""
    try:
        buf = str(rt.getUserPropBuffer(node))
    except Exception:  # noqa: BLE001
        return
    keep = [l for l in buf.replace("\r\n", "\n").split("\n")
            if l.split("=")[0].strip().lower() not in (UP_ASSET, UP_ID, UP_LOCAL)]
    rt.setUserPropBuffer(node, "\r\n".join(keep))


def asset_nodes(asset):
    a = R.safe_name(asset).lower()
    return [o for o in rt.objects if get_tag(o, UP_ASSET).lower() == a]


def assets_in_scene():
    out = {}
    for o in rt.objects:
        a = get_tag(o, UP_ASSET)
        if a:
            out[a.lower()] = out.get(a.lower(), a)
    return sorted(out.values())


def tag_nodes(asset, nodes):
    """Makes the objects part of the asset (an id each). Objects of another asset move here. Returns how many."""
    name = R.safe_name(asset)
    n = 0
    for o in nodes:
        try:
            if rt.superClassOf(o) not in (rt.GeometryClass, rt.shape):
                continue
        except Exception:  # noqa: BLE001
            continue
        set_tag(o, UP_ASSET, name)
        if not get_tag(o, UP_ID):
            set_tag(o, UP_ID, new_id())
        n += 1
    return n


def untag_nodes(nodes):
    for o in nodes:
        clear_tags(o)
    return len(nodes)


def read_objects(asset):
    """The asset's objects in the shot: [{"id", "name", "material", "_node"}]. A copied object (same id twice) gets
    a new id."""
    out, seen = [], set()
    for o in asset_nodes(asset):
        i = get_tag(o, UP_ID)
        if not i or i in seen:
            i = new_id(); set_tag(o, UP_ID, i)
        seen.add(i)
        m = _get(o, "material")
        out.append({"id": i, "name": str(o.name), "material": "" if _undef(m) else str(m.name), "_node": o})
    return out


def select_ids(asset, ids=None):
    nodes = [o for o in asset_nodes(asset) if ids is None or get_tag(o, UP_ID) in ids]
    rt.select(nodes) if nodes else rt.clearSelection()


# ── XRef materials: read-only references to another file's material ──────────
def is_xref_mtl(m):
    return not _undef(m) and "xref" in str(_cls(m)).lower()


def xref_source(m):
    """The material an XRef Material stands for (its override when it has one)."""
    ov = _get(m, "overrideMaterial")
    if _is_mtl(ov) and not is_xref_mtl(ov):
        return ov
    for call in (lambda: m.GetSourceMaterial(True), lambda: m.GetSrcItem(), lambda: m.GetSourceMaterial()):
        try:
            src = call()
            if _is_mtl(src):
                return xref_source(src) if is_xref_mtl(src) else src
        except Exception:  # noqa: BLE001
            continue
    return None


def xref_materials(asset):
    """[(object name, material name)] of the asset's objects whose material (or a sub-material) is an XRef."""
    out = []
    for o in asset_nodes(asset):
        m = _get(o, "material")
        if is_xref_mtl(m):
            out.append((str(o.name), str(m.name)))
        elif _is_mtl(m):
            subs = _get(m, "materialList")
            try:
                if any(is_xref_mtl(x) for x in list(subs or [])):
                    out.append((str(o.name), str(m.name)))
            except Exception:  # noqa: BLE001
                pass
    return out


def make_local(asset):
    """XRef materials of the asset → local copies of their source (same name; one copy per XRef material, so
    instances stay instances). The geometry stays referenced. Returns (made local, log)."""
    log, made = [], {}
    def local_of(xm):
        k = id(xm) if not hasattr(xm, "name") else (str(xm.name), str(_get(xm, "srcFileName") or ""))
        if k in made:
            return made[k]
        src = xref_source(xm)
        if src is None:
            log.append("  ! %s: its source can't be read (is the XRef file reachable?)" % xm.name)
            made[k] = None
            return None
        want = str(xm.name) or str(_get(xm, "srcItemName") or "") or str(src.name)   # the name this scene shows
        loc = rt.copy(src)
        for setter in (lambda: setattr(loc, "name", want), lambda: rt.setProperty(loc, "name", want)):
            try:
                setter()
                if str(loc.name) == want:
                    break
            except Exception:  # noqa: BLE001
                continue
        if str(loc.name) != want:
            log.append("  ! %s: could not keep its name (now %s)" % (want, loc.name))
        made[k] = loc
        log.append("  %s: local now" % loc.name)
        return loc
    with pymxs.undo(True, "Lookdev Rig · Make materials local"):
        for o in asset_nodes(asset):
            m = _get(o, "material")
            if is_xref_mtl(m):
                loc = local_of(m)
                if loc is not None:
                    o.material = loc
            elif _is_mtl(m):
                subs = _get(m, "materialList")
                try:
                    items = list(subs or [])
                except Exception:  # noqa: BLE001
                    items = []
                for i, x in enumerate(items):
                    if is_xref_mtl(x):
                        loc = local_of(x)
                        if loc is not None:
                            subs[i] = loc
    n = len([v for v in made.values() if v is not None])
    log.insert(0, "%d XRef material(s) made local — the geometry stays referenced" % n)
    return n, log


def nodes_with_material(asset, names):
    """The asset's objects that have one of these materials."""
    names = set(names)
    out = []
    for o in asset_nodes(asset):
        m = _get(o, "material")
        if not _undef(m) and str(m.name) in names:
            out.append(o)
    return out


def select_material_objects(asset, names):
    nodes = nodes_with_material(asset, names)
    rt.select(nodes) if nodes else rt.clearSelection()
    return len(nodes)


def selected_ids(asset):
    """Ids of the asset's objects selected in the viewport."""
    a = R.safe_name(asset).lower()
    out = []
    try:
        sel = list(rt.selection)
    except Exception:  # noqa: BLE001
        return out
    for o in sel:
        if get_tag(o, UP_ASSET).lower() == a and get_tag(o, UP_ID):
            out.append(get_tag(o, UP_ID))
    return out


_BROUGHT = {}


def published_material(rig, json_path, name):
    """A material of the version, from its .mat. The same one every time, so what is open in the Material Editor and
    what is applied to an object are one material."""
    key = (str(rt.maxFilePath), str(rt.maxFileName), str(json_path), name)
    held = _BROUGHT.get(key)
    if held:
        try:
            if str(held[0].name) == name:
                return held[0]
        except Exception:  # noqa: BLE001  (the scene was reset)
            pass
    lib = material_library(rig, json_path, [name])
    m = lib.get(name)
    if m is not None:
        _BROUGHT[key] = (m, lib)
    return m


def local_nodes(asset, rig=None):
    """Objects only this shot has. rig: the ones that wear a material of it."""
    ids = {o["id"] for o in (rig or {}).get("objects", [])}
    out = []
    for o in asset_nodes(asset):
        if get_tag(o, UP_LOCAL) and get_tag(o, UP_ID) not in ids:
            m = _get(o, "material")
            if rig is None or (not _undef(m) and str(m.name) in rig["materials"]):
                out.append(o)
    return out


def match_plan(rig, nodes):
    """[(node, material or None, why, sure)] of the objects that don't have the asset's material yet."""
    asset = R.safe_name(rig["name"]).casefold()
    want = {o["id"]: o.get("material") for o in rig["objects"]}
    todo = []
    for n in nodes:
        try:
            if rt.superClassOf(n) not in (rt.GeometryClass, rt.shape):
                continue
        except Exception:  # noqa: BLE001
            continue
        if get_tag(n, UP_ASSET).casefold() == asset:
            m = _get(n, "material")
            have = "" if _undef(m) else str(m.name)
            uid = get_tag(n, UP_ID)
            if have in rig["materials"] and (have == want.get(uid) or uid not in want or uid in get_overrides(rig["name"])["assign"]):
                continue
        todo.append(n)
    found = match.plan([(o["name"], o.get("material")) for o in rig["objects"]], list(rig["materials"]), [str(n.name) for n in todo])
    return [(n,) + f for n, f in zip(todo, found)]


def apply_materials(rig, json_path, wanted):
    """wanted: [(node, material name)]. The published material goes on any object, whatever its name. An object the
    asset knows by name is linked to it; the others join the asset as this shot's own. Returns the log."""
    asset = R.safe_name(rig["name"])
    rows = {o["id"]: o for o in rig["objects"]}
    have = {k: m for k, m in scene_materials(read_objects(asset)).items() if not is_xref_mtl(m)}
    fresh = set()
    for name in dict.fromkeys(name for _, name in wanted):
        if name not in have:
            m = published_material(rig, json_path, name)
            if m is None:
                raise ValueError(name + " isn't in the published .mat")
            have[name] = m
            fresh.add(name)
    named = {}
    for o in rig["objects"]:
        named.setdefault(o["name"].casefold(), []).append(o["id"])
    linked = {get_tag(o, UP_ID) for o in asset_nodes(asset)}
    ovr = get_overrides(asset)
    mine = set(ovr["assign"])
    saved, failure, own, done = [], None, 0, 0
    with pymxs.undo(True, "Lookdev Rig · Apply materials"):
        try:
            for node, name in wanted:
                if rt.superClassOf(node) not in (rt.GeometryClass, rt.shape):
                    continue
                uid = get_tag(node, UP_ID)
                if get_tag(node, UP_ASSET).casefold() != asset.casefold() or not uid:
                    buf = rt.getUserPropBuffer(node)
                    saved.append((node, "" if _undef(buf) else str(buf)))
                    known = named.get(str(node.name).casefold(), [])
                    known = known[0] if len(known) == 1 and known[0] not in linked else None
                    uid = known or new_id()
                    set_tag(node, UP_ASSET, asset)
                    set_tag(node, UP_ID, uid)
                    if not known:
                        set_tag(node, UP_LOCAL, 1)
                    linked.add(uid)
                _assign(node, have[name], str(node.name), name)
                done += 1
                if uid not in rows:
                    own += 1
                elif rows[uid]["material"] == name:
                    mine.discard(uid)
                else:
                    mine.add(uid)
            # what was just brought is the published one, whatever another shot had done with it
            set_overrides(asset, {"assign": sorted(mine), "mats": {k: v for k, v in ovr["mats"].items() if k not in fresh}})
        except Exception as exc:  # noqa: BLE001  (Max swallows it at the end of the undo block)
            failure = str(exc)
            for node, buf in reversed(saved):
                try:
                    rt.setUserPropBuffer(node, buf)
                except Exception:  # noqa: BLE001
                    pass
            raise
    if failure is not None:
        raise RuntimeError(failure)
    if not done:
        raise ValueError("Select objects with geometry.")
    return ["%d material(s) on %d object(s)" % (len({n for _, n in wanted}), done)
            + (" · %d only in this shot" % own if own else "")]


def edit_material(asset, name, rig=None, json_path=None):
    """Opens a material of the asset in the Material Editor the user works with: Slate (a node in the active view,
    shown in its parameter editor) or Compact (the active slot)."""
    nodes = nodes_with_material(asset, [name])
    m = _get(nodes[0], "material") if nodes else None
    if _undef(m):
        try:
            m = next((x for x in rt.sceneMaterials if str(x.name) == name), None)
        except Exception:  # noqa: BLE001
            m = None
    if _undef(m) and rig is not None:
        m = published_material(rig, json_path, name)
    if _undef(m):
        return False
    slate = True
    try:
        slate = str(rt.MatEditor.mode).lstrip("#").lower() == "advanced"
    except Exception:  # noqa: BLE001
        pass
    if slate:
        rt.sme.Open()
        view = rt.sme.GetView(rt.sme.activeView)
        try:
            node = view.GetNodeByRef(m)
        except Exception:  # noqa: BLE001
            node = None
        if _undef(node):
            view.CreateNode(m, rt.Point2(0, 0))
        try:
            rt.sme.SetMtlInParamEditor(m)
        except Exception:  # noqa: BLE001
            pass
    else:
        rt.setMeditMaterial(rt.activeMeditSlot, m)
        rt.MatEditor.Open()
    return True


# ── materials as paths → values ──────────────────────────────────────────────
def to_json(v):
    if isinstance(v, bool) or isinstance(v, (int, float)) or isinstance(v, str):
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
    if c == rt.Array:
        items = list(v)
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in items):
            return {"array": list(items)}
    return None


def from_json(j):
    if not isinstance(j, dict):
        return j
    if "color" in j:
        return rt.Color(*j["color"][:3])
    if "point3" in j:
        return rt.Point3(*j["point3"])
    if "name" in j:
        return rt.Name(j["name"])
    if "array" in j:
        arr = rt.Array()
        for x in j["array"]:
            rt.append(arr, x)
        return arr
    return None


def _walk(obj, prefix, out, depth):
    for p in _prop_names(obj):
        if p.lower() in SKIP_PROPS:
            continue
        v = _get(obj, p)
        path = prefix + p
        if _is_mtl(v) or _is_map(v):
            out[path] = {"ref": str(_cls(v))}
            if depth < MAX_DEPTH:
                _walk(v, path + "/", out, depth + 1)
            continue
        if _cls(v) == rt.Array:
            items = list(v)
            if items and any(_is_mtl(x) or _is_map(x) for x in items):
                for i, x in enumerate(items):
                    if _is_mtl(x) or _is_map(x):
                        out["%s[%d]" % (path, i)] = {"ref": str(_cls(x))}
                        if depth < MAX_DEPTH:
                            _walk(x, "%s[%d]/" % (path, i), out, depth + 1)
                continue
        j = to_json(v)
        if j is not None:
            out[path] = j


def read_material(m):
    out = {}
    _walk(m, "", out, 0)
    return {"class": str(_cls(m)), "params": out}


def scene_materials(objects):
    """{name: Max material} of the asset's objects (one per name)."""
    out = {}
    for o in objects:
        m = _get(o["_node"], "material")
        if not _undef(m) and str(m.name) not in out:
            out[str(m.name)] = m
    return out


def read_asset(asset):
    objs = read_objects(asset)
    mats = scene_materials(objs)
    return objs, {k: read_material(m) for k, m in mats.items()}, mats


def _resolve(m, path):
    """The object that holds the last part of a path, and that part's name / index."""
    parts = path.split("/")
    cur = m
    for part in parts[:-1]:
        cur = _step(cur, part)
        if _undef(cur):
            return None, None
    return cur, parts[-1]


def _step(obj, part):
    if part.endswith("]") and "[" in part:
        p, i = part[:-1].split("[")
        arr = _get(obj, p)
        try:
            return list(arr)[int(i)]
        except Exception:  # noqa: BLE001
            return None
    return _get(obj, part)


def write_values(m, values, log):
    """Writes paths → values into a material. Returns how many."""
    n = 0
    for path, v in values.items():
        holder, leaf = _resolve(m, path)
        if holder is None or (leaf.endswith("]") and "[" in leaf):
            continue
        val = from_json(v)
        if val is None and isinstance(v, dict):
            continue
        try:
            rt.setProperty(holder, leaf, val)
            n += 1
        except Exception as e:  # noqa: BLE001
            log.append("  ! %s · %s: %s" % (m.name, path, str(e).splitlines()[0][:80]))
    return n


# ── overrides of the shot (in the scene) ─────────────────────────────────────
def _prop_key(asset):
    return "lookrig_overrides_" + R.safe_name(asset)


def _file_prop(key, default=""):
    try:
        i = rt.fileProperties.findProperty(rt.Name("custom"), key)
        return str(rt.fileProperties.getPropertyValue(rt.Name("custom"), i)) if i else default
    except Exception:  # noqa: BLE001
        return default


def _set_file_prop(key, value):
    try:
        rt.fileProperties.addProperty(rt.Name("custom"), key, value)
    except Exception:  # noqa: BLE001
        pass


def get_overrides(asset):
    try:
        d = json.loads(_file_prop(_prop_key(asset), "{}") or "{}")
    except ValueError:
        d = {}
    return {"assign": list(d.get("assign") or []), "mats": {k: list(v) for k, v in (d.get("mats") or {}).items()}}


def set_overrides(asset, ovr):
    d = {"assign": sorted(set(ovr.get("assign") or [])),
         "mats": {k: sorted(set(v)) for k, v in (ovr.get("mats") or {}).items() if v}}
    _set_file_prop(_prop_key(asset), json.dumps(d))


def keep_overrides(asset, diff_rows):
    """Rows of rig.diff marked changed become this shot's: objects (their material) and material values."""
    ovr = get_overrides(asset)
    for r in diff_rows.get("objects", []):
        if r["status"] == R.CHANGED:
            ovr["assign"].append(r["id"])
    for r in diff_rows.get("materials", []):
        if r["status"] == R.CHANGED and r["changed"]:
            ovr["mats"].setdefault(r["name"], []).extend(r["changed"])
    set_overrides(asset, ovr)
    return ovr


def drop_overrides(asset, objects=None, materials=None, paths=None):
    """Revert: objects (ids) and materials (names) lose their overrides (paths: only those of the materials)."""
    ovr = get_overrides(asset)
    if objects is None and materials is None:
        set_overrides(asset, {"assign": [], "mats": {}}); return
    ovr["assign"] = [i for i in ovr["assign"] if i not in set(objects or [])]
    for m in materials or []:
        if paths:
            ovr["mats"][m] = [p for p in ovr["mats"].get(m, []) if p not in paths]
        else:
            ovr["mats"].pop(m, None)
    set_overrides(asset, ovr)


def override_values(asset, objects=None, mats=None):
    """The values of the overrides now (for the shot file): ({mat: {path: value}}, {object id: material})."""
    ovr = get_overrides(asset)
    if objects is None:
        objects, flat, _ = read_asset(asset)
    else:
        flat = {k: read_material(m) for k, m in (mats if mats is not None else scene_materials(objects)).items()}
    vals = {}
    for m, paths in ovr["mats"].items():
        p = (flat.get(m) or {}).get("params") or {}
        vals[m] = {k: p[k] for k in paths if k in p}
    assign = {o["id"]: o["material"] for o in objects if o["id"] in set(ovr["assign"])}
    return vals, assign


# ── publish / sync ───────────────────────────────────────────────────────────
class _MaterialIndex(dict):
    """Keep source libraries alive for the lifetime of their material references."""
    def __init__(self, items=(), owners=()):
        super().__init__(items)
        self.owners = tuple(owners)


def load_matlib(path):
    """{name: material} of a published .mat."""
    out = {}
    try:
        print("[Lookdev Rig] Loading material library:", path)
        lib = rt.loadTempMaterialLibrary(path)
    except Exception:  # noqa: BLE001
        return out
    if _undef(lib):
        return out
    out = _MaterialIndex(owners=(lib,))
    for m in lib:
        if not _undef(m):
            out[str(m.name)] = m
    return out


def _texture_source(value):
    path = os.path.expandvars(value)
    if os.path.isabs(path):
        return path
    local = os.path.join(str(rt.maxFilePath), path)
    if os.path.isfile(local) or TOKEN.search(path) and os.path.isdir(os.path.dirname(local)):
        return local
    for resolve in (lambda: rt.mapPaths.getFullFilePath(path),
                    lambda: rt.pathConfig.convertPathToAbsolute(path)):
        try:
            full = str(resolve())
            if os.path.isabs(full) and os.path.isfile(full):
                return full
        except Exception:
            pass
    return local


def selection_conflicts(old, latest, materials, objects):
    """Compare the published bases, without mixing in the shot's linked materials."""
    before = {o["id"]:o for o in old["objects"]}
    after = {o["id"]:o for o in latest["objects"]}
    conflicts = []
    for key in objects or ():
        if before.get(key) != after.get(key):
            conflicts.append((after.get(key) or before[key])["name"])
    for key in materials or ():
        if old["materials"].get(key) != latest["materials"].get(key):
            conflicts.append(key)
    return sorted(set(conflicts))


def scene_version(asset, shot):
    try:
        saved = json.loads(_file_prop("lookrig_pin_"+R.safe_name(asset), "{}"))
        if saved.get("shot")==shot:
            return int(saved["version"])
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return None


def _save_version(root, data, mats, texture_root, expected=None, selected=None):
    """Publish the JSON last, after Max has written a complete material library."""
    name = R.safe_name(data["name"])
    folder = os.path.join(root, name)
    os.makedirs(folder, exist_ok=True)
    changes, report = [], []
    if texture_root:
        pool = Collector(os.path.join(texture_root, name))
        for key, flat in data["materials"].items():
            if selected is not None and key not in selected:
                continue
            for prop, value in flat["params"].items():
                if not texture_param(prop, value):
                    continue
                holder, leaf = _resolve(mats[key], prop)
                if holder is None:
                    raise ValueError("Cannot resolve %s / %s" % (key, prop))
                target = pool.collect(_texture_source(value))
                if target != value:
                    changes.append((holder, leaf, value, target))
        report.append("Textures: %d copied, %d reused in %s" % (pool.copied, pool.reused, pool.folder))
    undo = []
    with tempfile.TemporaryDirectory(dir=folder) as stage:
        temp_mat = os.path.join(stage, "materials.mat")
        temp_json = os.path.join(stage, "rig.json")
        try:
            for holder, leaf, old, target in changes:
                if str(_get(holder, leaf)) != target:
                    undo.append((holder, leaf, old))
                    rt.setProperty(holder, leaf, target)
                if os.path.normcase(str(_get(holder, leaf))) != os.path.normcase(target):
                    raise ValueError("Cannot relink %s to %s" % (leaf, target))
            lib = rt.materialLibrary()
            for key in data["materials"]:
                if changes and (selected is None or key in selected):
                    data["materials"][key] = read_material(mats[key])
                rt.append(lib, mats[key])
            if rt.saveTempMaterialLibrary(lib, temp_mat) is False or not os.path.getsize(temp_mat):
                raise IOError("Could not save the material library")
            lock = os.path.join(folder, ".lookrig-publish.lock")
            with open(lock, "x"):
                pass
            try:
                last = R.latest(root, name)
                ver = last[0] + 1 if last else 1
                if expected is not None and ver != expected+1:
                    raise ValueError("Another version was published. Refresh and review it before publishing.")
                path = R.version_path(root, name, ver)
                dest = R.matlib_path(path)
                if os.path.exists(path) or os.path.exists(dest):
                    raise FileExistsError(path)
                with open(temp_json, "w", encoding="utf-8") as f:
                    json.dump(dict(data, version=ver, name=name), f, ensure_ascii=False, indent=1)
                os.rename(temp_mat, dest)
                try:
                    os.rename(temp_json, path)
                except Exception:
                    os.remove(dest)
                    raise
            finally:
                os.remove(lock)
        except Exception:
            for holder, leaf, old in reversed(undo):
                try:
                    rt.setProperty(holder, leaf, old)
                except Exception as exc:
                    print("Lookdev Rig: restore %s manually: %s" % (old, exc))
            raise
    return ver, path, report


def absent_materials(rig, present):
    """Materials used exclusively by master objects absent from this scene."""
    rows = (rig or {}).get("objects", [])
    used = {o["material"] for o in rows if o.get("material")}
    return used - {o["material"] for o in rows if o["id"] in present}


def _retained_library(path, names):
    if not names:
        return {}
    lib = load_matlib(R.matlib_path(path))
    absent = sorted(names - lib.keys())
    if absent:
        raise ValueError("Cannot preserve materials from the master .mat: " + ", ".join(absent))
    return {name: lib[name] for name in names}


def publish(root, asset, scope=R.PROJECT, note="", shot="", texture_root=None, expected=None):
    """Merge by object ID. Carry absent assignments and their material graphs forward."""
    latest = R.latest(root, asset)
    current = latest[0] if latest else 0
    if expected is not None and current != expected:
        raise ValueError("Another version was published. Refresh before publishing.")
    base = R.load_rig(latest[1]) if latest else {}
    removed = set(base.get("removed_ids", []))
    known = {o["id"] for o in base.get("objects", [])}
    objs = [o for o in read_objects(asset) if o["id"] not in removed and (o["id"] in known or not get_tag(o["_node"], UP_LOCAL))]
    if not objs:
        raise ValueError("No publishable objects of %s in this scene" % asset)
    mats = scene_materials(objs)
    flat = {k:read_material(m) for k,m in mats.items()}
    rig = R.new_rig(asset, objs, flat, scope=scope, source={"shot": shot, "file": str(rt.maxFileName)}, note=note)
    here = {o["id"]:o for o in rig["objects"]}
    prior = base.get("objects", [])
    extra = [o for o in prior if o["id"] not in here]
    rig["objects"] = [here.pop(o["id"],o) for o in prior] + list(here.values())
    if removed:
        rig["removed_ids"] = sorted(removed)
    retained = {o["material"] for o in extra if o.get("material")} - flat.keys()
    if retained:
        mats.update(_retained_library(latest[1], retained))
        for key in sorted(retained):
            rig["materials"][key] = base["materials"][key]
    ver, path, report = _save_version(root, rig, mats, texture_root, current, selected=set(flat))
    drop_overrides(asset, objects=[o["id"] for o in objs], materials=list(flat))
    return ver, path, ["Published %s v%03d — %d scene objects, %d retained from master, %d materials (%s)" %
                       (rig["name"], ver, len(objs), len(extra), len(mats), scope)] + report


def remove_from_master(root, base_path, asset, ids, shot):
    """Publish a smaller master without touching scene nodes or other local edits."""
    base = R.load_rig(base_path)
    ids = set(ids)
    by_id = {o["id"]:o for o in base["objects"]}
    if base["name"] != asset or not ids or not ids.issubset(by_id):
        raise ValueError("Selection changed. Refresh before removing objects.")
    if len(ids) == len(by_id):
        raise ValueError("Keep at least one master object. Use Delete asset to remove the entire asset.")
    keep = [o for o in base["objects"] if o["id"] not in ids]
    used = {o["material"] for o in keep if o.get("material")}
    mats = _retained_library(base_path, used)
    data = R.new_rig(asset,keep,base["materials"],scope=base["scope"],
                     source={"shot":shot,"file":str(rt.maxFileName)},
                     note="Removed from master: "+", ".join(by_id[i]["name"] for i in sorted(ids)))
    data["removed_ids"] = sorted(ids.union(base.get("removed_ids", [])))
    ver,path,log = _save_version(root,data,mats,None,base["version"])
    return ver,path,[f"Published {asset} v{ver:03d} · {len(ids)} removed from master. Scene objects unchanged."]+log


def publish_piece(root, base_path, asset, materials=None, objects=None, shot="", texture_root=None):
    """New version from the latest with only some materials (their values here) and / or objects (their material
    here; a new object joins the asset) of this shot — the rest of the asset as it was. Returns (version, path, log)."""
    import copy as _copy
    base = R.load_rig(base_path)
    objs, flat, mats = read_asset(asset)
    by_id = {o["id"]: o for o in objs}
    new = _copy.deepcopy(base)
    new["source"] = dict(new.get("source") or {}, user=R._user(), date=R._now(), shot=shot, piece_from=shot, file=str(rt.maxFileName))
    if new.get("removed_ids"):
        new["removed_ids"] = sorted(set(new["removed_ids"]) - set(objects or []))
    take = set(materials or [])
    for i in objects or []:
        o = by_id.get(i)
        if o is None:
            raise ValueError("Object missing from the scene. Refresh before publishing.")
        new["objects"] = [x for x in new["objects"] if x["id"] != i] + [{"id": i, "name": o["name"], "material": o["material"]}]
        if o["material"] and o["material"] not in new["materials"]:
            take.add(o["material"])
    for m in take:
        if m not in flat:
            raise ValueError("Missing scene material: "+m)
        new["materials"][m] = flat[m]
    used = {o["material"] for o in new["objects"] if o["material"]}
    if take-used:
        raise ValueError("No master object uses "+", ".join(sorted(take-used))+". Publish its object assignment first.")
    # Only prune materials orphaned by the selected assignments.
    old_used = {o["material"] for o in base["objects"]}
    new["materials"] = {k: v for k, v in new["materials"].items() if k in used or k not in old_used}
    what = sorted(take) + [by_id[i]["name"] for i in objects or [] if i in by_id]
    new["note"] = "from %s: %s" % (shot or "?", ", ".join(what[:8]) + (" …" if len(what) > 8 else ""))
    lib_old = load_matlib(R.matlib_path(base_path))
    merged = {k: (mats if k in take else lib_old).get(k) for k in new["materials"]}
    if any(m is None for m in merged.values()):
        raise ValueError("Missing material in the scene or base library. Sync before publishing.")
    ver, path, report = _save_version(root, new, merged, texture_root, base["version"], selected=take)
    ovr = get_overrides(asset)
    ovr["assign"] = [i for i in ovr["assign"] if i not in set(objects or [])]
    for m in take:
        ovr["mats"].pop(m, None)
    set_overrides(asset, ovr)
    return ver, path, ["Published %s v%03d from this shot — %s" % (new["name"], ver, ", ".join(what[:8]))] + report


def recovery_plan(rig):
    """Read-only. Existing IDs win. Never guess suffixes, namespaces or duplicate names."""
    from collections import Counter, defaultdict
    rows = rig.get("objects", [])
    asset = R.safe_name(rig["name"]).casefold()
    counts = Counter(r["name"].casefold() for r in rows)
    ids = Counter(r["id"] for r in rows)
    nodes, linked = defaultdict(list), set()
    for o in rt.objects:
        owner = get_tag(o, UP_ASSET).casefold()
        uid = get_tag(o, UP_ID)
        if owner == asset and uid:
            linked.add(uid)
        name = str(o.name).casefold()
        if name not in counts:
            continue
        try:
            if rt.superClassOf(o) not in (rt.GeometryClass, rt.shape):
                continue
        except Exception:
            continue
        nodes[name].append((o, owner, uid))
    matches, skipped = {}, []
    for row in rows:
        uid, name = row["id"], row["name"].casefold()
        if uid in linked:
            continue
        candidates = nodes[name]
        if not candidates:
            continue
        if not name or not uid or counts[name] != 1 or ids[uid] != 1 or len(candidates) != 1:
            skipped.append(row["name"])
            continue
        node, owner, old = candidates[0]
        # An XRef Object is fine: its material is assigned in this scene, the .max it comes from stays as it is.
        if (owner and owner != asset) or old:
            skipped.append(row["name"])
            continue
        matches[uid] = node
    return matches, skipped, len(linked.intersection(ids))


def _xref_node(node):
    try:
        return "xref" in str(rt.classOf(node)).lower() or "xref" in str(rt.classOf(node.baseObject)).lower()
    except Exception:
        return False


def converted_id_plan(rig, skipped, baseline=None):
    """Only legacy 12-hex IDs with a numeric/time-shaped orphan on the same named part."""
    from collections import Counter, defaultdict
    asset = R.safe_name(rig["name"])
    rows = rig["objects"]
    names = Counter(r["name"].casefold() for r in rows)
    ids = Counter(r["id"] for r in rows)
    blocked = set(rig.get("removed_ids", [])) | set(get_overrides(asset)["assign"])
    # Across versions, require the same unique identity in the scene publication too.
    if baseline is not None:
        if R.safe_name(baseline["name"]).casefold() != asset.casefold():
            raise ValueError("Scene version belongs to a different asset.")
        prior = baseline["objects"]
        prior_names = Counter(r["name"].casefold() for r in prior)
        prior_ids = Counter(r["id"] for r in prior)
        shared = {(r["id"], r["name"].casefold()) for r in prior
                  if prior_names[r["name"].casefold()] == 1 and prior_ids[r["id"]] == 1}
        blocked.update(baseline.get("removed_ids", []))
    candidates = defaultdict(list)
    used = Counter()
    for node in rt.objects:
        owner = get_tag(node, UP_ASSET).casefold()
        uid = get_tag(node, UP_ID)
        if owner == asset.casefold() and uid:
            used[uid] += 1
        if rt.superClassOf(node) in (rt.GeometryClass, rt.shape):
            candidates[str(node.name).casefold()].append((node, owner, uid))
    result = {}
    for row in rows:
        key, name, target = row["name"].casefold(), row["name"], row["id"]
        if (name not in skipped or names[key] != 1 or ids[target] != 1 or used[target]
                or target in blocked or len(candidates[key]) != 1
                or not re.fullmatch(r"[0-9][0-9a-f]{11}", target)):
            continue
        node, owner, old = candidates[key][0]
        mat = _get(node, "material")
        if baseline is not None:
            # Older publications may already contain Max's converted scene ID.
            # Only one side of the migration may exist in that publication.
            canonical = (target, key) in shared and old not in prior_ids
            legacy = (old, key) in shared and target not in prior_ids
            if not (canonical or legacy):
                continue
        if (owner != asset.casefold() or old in ids or old in blocked or used[old] != 1
                or _xref_node(node) or is_xref_mtl(mat) or not row.get("material")
                or str(_get(mat, "name")) != row["material"]):
            continue
        # Never reinterpret another healthy ID, even one ending in f.
        if re.fullmatch(r"[0-9a-f]{12}", old, re.I):
            continue
        if not re.fullmatch(r"[+-]?(?:inf|(?:[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?f|[0-9]+\.[0-9]+(?:e[+-]?[0-9]+)?))", old, re.I):
            continue
        result[target] = (int(node.handle), name, old)
    return result


def repair_converted_ids(rig, approved, baseline=None):
    """Retag only. Keep assignments, materials, controllers and shot data intact."""
    _, skipped, _ = recovery_plan(rig)
    if not approved or converted_id_plan(rig, skipped, baseline) != approved:
        raise ValueError("The matches changed. Refresh before repairing.")
    nodes = {int(n.handle): n for n in rt.objects}
    saved, failure = [], None
    with pymxs.undo(True, "Lookdev Rig - Repair object IDs"):
        try:
            for uid, (handle, name, old) in approved.items():
                node = nodes[handle]
                saved.append((node, str(rt.getUserPropBuffer(node))))
                set_tag(node, UP_ID, uid)
                if get_tag(node, UP_ID) != uid:
                    raise ValueError("Could not verify " + name)
        except Exception as exc:
            failure = str(exc)
            for node, buf in reversed(saved):
                try:
                    rt.setUserPropBuffer(node, buf)
                except Exception as err:
                    failure += " | Check " + str(node.name) + ": " + str(err)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    return [f"Verified {len(approved)} repaired object IDs. Materials unchanged."] + [
        f"{name}: {old} -> {uid}" for uid, (_, name, old) in approved.items()]


def _relink(rig, approved, log, saved):
    matches, skipped, _ = recovery_plan(rig)
    if set(matches) != set(approved):
        raise ValueError("Scene changed. Refresh and review the matches again.")
    asset = R.safe_name(rig["name"])
    for index, (uid, node) in enumerate(matches.items(), 1):
        try:
            buf = rt.getUserPropBuffer(node)
            saved.append((node, "" if _undef(buf) else str(buf)))
            set_tag(node, UP_ASSET, asset)
            set_tag(node, UP_ID, uid)
            actual = (get_tag(node, UP_ASSET), get_tag(node, UP_ID))
            if actual != (asset, uid):
                raise ValueError("Expected %r, read %r" % ((asset, uid), actual))
        except Exception as exc:
            raise RuntimeError("Relink %d/%d (%s): %s" % (index, len(matches), node.name, exc)) from exc
    print("[Lookdev Rig] Verified %d object links" % len(matches))
    log.append("  Relinked %d objects by unique name" % len(matches))
    log.extend("  ! skipped ambiguous or protected object: " + name for name in skipped)


LOCAL_GRAPH = "@shot_material"


def _cache_path(path):
    return os.path.splitext(path)[0] + "_overrides.mat"


def _cache_materials(path, materials):
    """One shot-side library, saved atomically. Never touch the publish."""
    if not materials:
        return
    dest = _cache_path(path)
    old = load_matlib(dest) if os.path.isfile(dest) else {}
    if not old and os.path.isfile(dest):
        raise IOError("Cannot read " + dest)
    old.update(materials)
    folder = os.path.dirname(dest)
    os.makedirs(folder, exist_ok=True)
    lib = rt.materialLibrary()
    for m in old.values():
        rt.append(lib,m)
    tmp = os.path.join(folder,uuid.uuid4().hex+".mat")
    try:
        if rt.saveTempMaterialLibrary(lib,tmp) is False or not set(old).issubset(load_matlib(tmp)):
            raise IOError("Cannot verify local materials in " + folder)
        os.replace(tmp,dest)
        print("[Lookdev Rig] Verified shot material cache:", sorted(old))
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)


# Each shot publishes immutable .mat / JSON pairs. A link records the exact
# publication for each material. There is no recursive evaluation of shots.
LINKS = "material_sources"


def source_root(ctx, shot):
    if shot not in ctx["shots"]:
        raise ValueError("Unknown source shot "+shot)
    return os.path.join(ctx["project_root"], "_shot_materials", R.safe_name(ctx["seq"]), R.safe_name(shot))


def share_materials(ctx, rig, names, textures=None):
    asset = rig["name"]
    rows, flat, live = read_asset(asset)
    overrides = get_overrides(asset)["mats"]
    chosen = {}
    for name in names:
        if name not in live or name not in rig["materials"] or is_xref_mtl(live[name]):
            raise ValueError("Not an editable asset material: "+name)
        if not overrides.get(name) and not any(R.mat_changes(rig["materials"][name],flat[name])):
            raise ValueError("Choose a local override: "+name)
        chosen[name] = flat[name]
    if not chosen:
        raise ValueError("Select local materials first.")
    data = R.new_rig(asset,[],{},source={"shot":ctx["shot"],"base":rig["version"]})
    data["materials"] = chosen
    return _save_version(source_root(ctx,ctx["shot"]),data,live,textures)


def latest_materials(ctx, asset, shot, names):
    pending = set(names)
    found = {}
    for version,path in reversed(R.list_versions(source_root(ctx,shot),asset)):
        data = R.load_rig(path)
        if data["source"]["shot"]!=shot or data["name"]!=asset:
            raise ValueError("Mismatched source: "+path)
        for name in pending.intersection(data["materials"]):
            found[name] = {"shot":shot,"version":version}
            pending.remove(name)
        if not pending:
            break
    return found


def compose_materials(ctx, base, links):
    if not base:
        return base
    out = dict(base,materials=dict(base["materials"]),material_sources=dict(links),_libraries={})
    loaded = {}
    for name,ref in links.items():
        shot = ref["shot"]
        if shot==ctx["shot"]:
            raise ValueError("Cannot link this shot to itself.")
        path = R.version_path(source_root(ctx,shot),base["name"],int(ref["version"]))
        if path not in loaded:
            loaded[path] = R.load_rig(path)
        data = loaded[path]
        if data["source"]["shot"]!=shot or data["name"]!=base["name"] or data["version"]!=ref["version"]:
            raise ValueError("Wrong shot material version: "+path)
        out["materials"][name] = data["materials"][name]
        out["_libraries"][name] = R.matlib_path(path)
    return out


def material_library(rig,json_path,names=None):
    by_path = {}
    result = {}
    default = R.matlib_path(json_path)
    for name in (rig["materials"] if names is None else names):
        path = rig.get("_libraries",{}).get(name,default)
        if path not in by_path:
            by_path[path] = load_matlib(path)
        if name in by_path[path]:
            result[name] = by_path[path][name]
        elif path!=default:
            raise IOError("Missing "+name+" in "+path)
    if default not in by_path and names is None:
        by_path[default] = load_matlib(default)
    index = _MaterialIndex(by_path.get(default,{}), by_path.values())
    index.update(result)
    return index


def switch_source(rig, json_path, path, names, local, target=None, shot_name=None):
    asset = rig["name"]
    objects,flat,live = read_asset(asset)
    ovr = get_overrides(asset)
    saved = _cache_path(path)
    library = load_matlib(saved) if local and os.path.isfile(saved) else (
        {} if local else material_library(target or rig,json_path,names))
    if local and os.path.isfile(saved) and not library:
        raise IOError("Cannot read "+saved)
    changes, backup = {}, {}
    for name in names:
        if name not in live or name not in rig["materials"] or is_xref_mtl(live[name]):
            raise ValueError("Select linked, editable materials. Check " + name)
        keys = ovr["mats"].get(name,[])
        changed, rebuild = R.mat_changes(rig["materials"][name],flat[name])
        if local:
            if LOCAL_GRAPH not in keys and not (changed or rebuild) and name in library:
                changes[name] = library[name]
            ovr["mats"][name] = [LOCAL_GRAPH]
        else:
            if name not in library:
                raise ValueError("Missing in the published .mat: "+name)
            if keys or changed or rebuild:
                backup[name] = live[name]
            changes[name] = library[name]
            ovr["mats"].pop(name,None)
    _cache_materials(path,backup)
    failure = None
    with pymxs.undo(True,"Lookdev Rig - Material source"):
        try:
            for row in objects:
                name = row["material"]
                if name in changes:
                    _assign(row["_node"],changes[name],row["name"],name)
            set_overrides(asset,ovr)
            if shot_name is not None:
                save_shot(path,target or rig,asset,shot=shot_name)
        except Exception as exc:
            failure = str(exc)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    return ["Updated source for %d material(s)" % len(names)]


def update_version(new, latest_p, path, changes, skip, shot_name, pending=None):
    asset = new["name"]
    original = get_overrides(asset)
    ovr = {"mats":{n:list(v) for n,v in original["mats"].items()},"assign":list(original["assign"])}
    if pending is not None:
        ovr = pending
    objs,flat,live = read_asset(asset)
    backup,force,skip_m = {},set(),set()
    ids = {o["id"] for o in objs}
    for c in changes:
        key = c["id"]
        take = c["kind"][0]+":"+key not in skip
        if c["kind"]=="object":
            if take:
                ovr["assign"] = [i for i in ovr["assign"] if i!=key]
            elif key in ids:
                ovr["assign"].append(key)
            continue
        if not take:
            skip_m.add(key)
            if key in live:
                ovr["mats"][key] = [LOCAL_GRAPH]
            continue
        before = ovr["mats"].get(key,[])
        if before and key in live:
            backup[key] = live[key]
        keep = [k for k in before if k not in c["keys"] and k!=LOCAL_GRAPH]
        if keep:
            ovr["mats"][key] = keep
        else:
            ovr["mats"].pop(key,None)
            force.add(key)
    _cache_materials(path,backup)
    mats = set(new["materials"]) - skip_m
    selected = {o["id"] for o in new["objects"] if o["material"] not in skip_m}
    try:
        set_overrides(asset,ovr)
        out = sync(new,latest_p,materials=mats,objects=selected,force=force,strict=True,shot={"_local_library":_cache_path(path)})
        save_shot(path,new,asset,shot=shot_name)
        if (R.load_shot_setup(path) or {}).get("based_on") != new["version"]:
            raise IOError("Shot version could not be verified: "+path)
        return out
    except Exception:
        set_overrides(asset,original)
        raise


def _trace_bindings(name, rows):
    """Report only material instances actually assigned within this asset."""
    groups = {}
    for row in rows:
        if row["material"] != name:
            continue
        try:
            handle = int(rt.getHandleByAnim(row["_node"].material))
        except Exception:
            return
        groups.setdefault(handle, []).append(row["name"])
    if len(groups) > 1:
        print("[Lookdev Rig] Multiple assigned instances of %s: %s" %
              (name, " | ".join("%s: %s" % (h, ", ".join(parts)) for h,parts in groups.items())))


def _rebuild_reason(want, live):
    if want.get("class") != live.get("class"):
        return "class %s -> %s" % (live.get("class"), want.get("class"))
    def refs(data):
        return {k:v["ref"] for k,v in data.get("params",{}).items() if isinstance(v,dict) and "ref" in v}
    old, new = refs(live), refs(want)
    changes = ["%s: %s -> %s" % (key, old.get(key,"-"), new.get(key,"-"))
               for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key)]
    return ", ".join(changes[:4]) or "material structure"


def sync(rig, json_path, materials=None, objects=None, revert=False, shot=None, recover=None, force=(), strict=False,
         preload=False):
    # Keep relinking and material assignments in a single Max Undo operation.
    asset = rig["name"]
    log = []
    lib = None
    if not recover:
        ids = {row["id"] for row in rig["objects"]}
        if not any(get_tag(o, UP_ID) in ids for o in asset_nodes(asset)) and not local_nodes(asset, rig):
            raise ValueError("No matching Lookdev IDs. Clear row selection and use Sync to check the object names.")
    # Deserialize known replacements before opening the scene undo record.
    if preload or recover or rig.get("_libraries"):
        lib = material_library(rig,json_path)
    if recover:
        required = {o["material"] for o in rig["objects"] if o["id"] in recover and o.get("material")}
        absent = required.difference(lib)
        if absent:
            raise ValueError("Cannot relink. Check the published .mat. Missing: " + ", ".join(sorted(absent)))
    print("[Lookdev Rig] Sync %s v%03d, relink candidates: %d" %
          (asset, rig.get("version", 0), len(recover or ())))
    result, failure, saved = None, None, []
    stage = "Relink" if recover else "Sync"
    with pymxs.undo(True, "Lookdev Rig · Sync %s v%03d" % (asset, rig.get("version", 0))):
        try:
            if recover:
                _relink(rig, recover, log, saved)
            stage = "Sync materials"
            result = _sync_asset(rig, json_path, materials, objects, revert, shot, recover, log, lib, force, strict)
        except Exception as exc:
            # Max rolls back and suppresses the exception at __exit__. Capture it first.
            failure = "%s / %s: %s" % (stage, type(exc).__name__, exc)
            print("[Lookdev Rig] %s\n%s" % (failure, traceback.format_exc()))
            for node, buf in reversed(saved):
                try:
                    rt.setUserPropBuffer(node, buf)
                except Exception as restore_error:
                    print("[Lookdev Rig] Could not restore user properties:", restore_error)
            raise
    if result is None:
        raise RuntimeError(failure or ("Interrupted during " + stage))
    print("[Lookdev Rig]", result[2][0])
    return result


def _assign(node, material, name, target):
    try:
        node.material = material
    except Exception as exc:
        raise RuntimeError("Assign %s to %s: %s" % (target, name, exc)) from exc


def _sync_asset(rig, json_path, materials, objects, revert, shot, recover, log, lib, force, strict):
    """
    Shot ← asset version. materials / objects: only these (names / ids; default all). A material the shot lacks, or
    whose maps / class changed, comes from the .mat (its overridden values are put back on it); otherwise only the
    values that differ are written — never the overridden ones. An object gets the rig's material unless its
    assignment is overridden. Objects the shot doesn't have are reported (geometry isn't created).
    shot: the shot setup file — a rebuilt scene (no overrides in it) gets them back. revert: drops the overrides of
    what's synced first. Returns (rebuilt, written, log).
    """
    asset = rig["name"]
    if revert:
        drop_overrides(asset, objects=objects if objects is not None else ([] if materials is not None else None),
                       materials=materials if materials is not None else ([] if objects is not None else None))
    ovr = get_overrides(asset)
    restore_vals, restore_assign = {}, {}
    if shot and not revert and not ovr["assign"] and not ovr["mats"]:
        so = shot.get("overrides") or {}
        if so.get("assign") or so.get("mats"):
            ovr = {"assign": list(so.get("assign") or []), "mats": dict(so.get("mats") or {})}
            set_overrides(asset, ovr)
            restore_vals, restore_assign = shot.get("values") or {}, shot.get("assign") or {}
            log.append("  restored this shot's overrides from the shot file")
    objs = read_objects(asset)
    by_id = {o["id"]: o for o in objs}
    if not any(row["id"] in by_id for row in rig["objects"]) and not local_nodes(asset, rig):
        raise ValueError("No linked objects found. Check the shot, object names and asset before syncing.")
    # Ignore unrelated scene materials, including identically named materials on other assets.
    have = scene_materials([o for o in objs if not recover or o["id"] not in recover])
    kept = (shot or {}).get("overrides") or {}
    if recover and not revert and not kept.get("assign") and not kept.get("mats"):
        # Saved from another shot, the scene brings that shot's overrides. This one never had any for these objects.
        own = {"assign": [i for i in ovr["assign"] if i not in recover],
               "mats": {k: v for k, v in ovr["mats"].items() if k in have}}
        gone = len(ovr["assign"]) - len(own["assign"]) + len(ovr["mats"]) - len(own["mats"])
        if gone:
            ovr = own
            set_overrides(asset, ovr)
            log.append("  %d override(s) of the shot this scene was saved from left out: the published ones are used" % gone)
    # Only import a missing material if this pass can actually assign it.
    # A local assignment can displace the last user of a master material.
    a_ovr = set(ovr["assign"])
    targets = {row["id"]: restore_assign.get(row["id"], None if row["id"] in a_ovr else row["material"])
               for row in rig["objects"] if row["id"] in by_id and (objects is None or row["id"] in objects)}
    needed = set(targets.values())
    recovered_names = {o["material"] for o in objs if recover and o["id"] in recover}
    cached = None
    rebuilt = written = 0
    for name, want in (rig.get("materials") or {}).items():
        if materials is not None and name not in materials:
            continue
        cur = have.get(name)
        mine = list(ovr["mats"].get(name, []))
        if cur is None and name not in needed and not (LOCAL_GRAPH in mine and name in recovered_names):
            continue
        if LOCAL_GRAPH in mine:
            if cur is None or (recover and any(o["id"] in recover and o.get("material")==name for o in rig["objects"])):
                if cached is None:
                    cache_path = (shot or {}).get("_local_library")
                    cached = load_matlib(cache_path) if cache_path else {}
                if name not in cached:
                    raise ValueError("Local material unavailable. Check the shot override library for "+name)
                have[name] = cached[name]
                for row in objs:
                    if row["material"]==name:
                        _assign(row["_node"],cached[name],row["name"],name)
                        written += 1
            continue
        if cur is not None:
            snapshot = read_material(cur)
            ch, rebuild = R.mat_changes(want, snapshot)
        else:
            ch, rebuild = [], True
        if rebuild or name in force:
            reason = "missing" if cur is None else (_rebuild_reason(want, snapshot) if rebuild else "explicit update")
            print("[Lookdev Rig] Preparing %s (%s)" % (name, reason))
            if lib is None:
                lib = material_library(rig,json_path)
            new = lib.get(name)
            if new is None:
                log.append("  ! %s: not in the published .mat" % name); continue
            keep = {k: v for k, v in (snapshot["params"] if cur is not None else {}).items() if k in mine}
            replaced = 0
            if cur is not None:
                _trace_bindings(name, objs)
                for o in objs:
                    if o["material"] == name:
                        _assign(o["_node"], new, o["name"], name)
                        replaced += 1
                        written += 1
            have[name] = new
            if keep:
                write_values(new, keep, log)
            rebuilt += 1
            log.append("  %s: %s from the .mat (%s, %d existing bindings replaced)" %
                       (name, "rebuilt" if cur is not None else "brought", reason, replaced))
            cur = new
        vals = {k: v for k, v in R.plan_values(want, mine).items() if k in ch or rebuild}
        if vals and not rebuild:
            written += write_values(cur, vals, log)
        if restore_vals.get(name):
            write_values(cur, restore_vals[name], log)
    for ro in rig.get("objects", []):
        target = targets.get(ro["id"])
        so = by_id.get(ro["id"])
        if so is None or target is None or (so["material"] == target and not (recover and ro["id"] in recover)):
            continue
        m = have.get(target) if target else None
        if target and m is None:
            if lib is None:
                lib = material_library(rig,json_path)
            m = lib.get(target)
            if m is not None:
                have[target] = m
        if target and m is None:
            log.append("  ! %s: material %s not found" % (so["name"], target)); continue
        _assign(so["_node"], m if target else rt.undefined, so["name"], target)
        written += 1
    if strict:
        check, flat, _ = read_asset(asset)
        diff = R.diff(rig,check,flat,ovr)
        errors = [l for l in log if l.strip().startswith("!")]
        errors.extend(r["name"] for r in diff["materials"] if r["name"] in materials
                      and LOCAL_GRAPH not in ovr["mats"].get(r["name"],[])
                      and r["status"] in (R.CHANGED,R.REBUILD))
        errors.extend(r["name"] for r in diff["objects"] if r["id"] in objects and r["status"]==R.CHANGED)
        if errors:
            raise RuntimeError("Update not verified. Version unchanged. " + ", ".join(errors[:6]))
    log.insert(0, "Synced %s v%03d — %d material(s) from the .mat, %d value(s) / assignment(s) set"
               % (asset, rig.get("version", 0), rebuilt, written))
    return rebuilt, written, log


def save_shot(path, rig, asset, shot="", mode=R.SHOT):
    objs = read_objects(asset)
    needed = get_overrides(asset)["mats"]
    mats = {k: m for k, m in scene_materials(objs).items() if k in needed}
    _cache_materials(path,{k:m for k,m in mats.items() if LOCAL_GRAPH in needed[k]})
    # Graph overrides are stored in the verified .mat. Only scalar paths need a readback.
    scalar = {k:m for k,m in mats.items() if any(key != LOCAL_GRAPH for key in needed[k])}
    vals, assign = override_values(asset, objs, scalar)
    data = R.make_shot_setup(rig, get_overrides(asset), vals, assign, shot=shot, mode=mode)
    if mode==R.SHOT:
        links = rig.get(LINKS)
        if links is None:
            links = (R.load_shot_setup(path) or {}).get(LINKS)
        if links:
            data[LINKS] = links
    # The shared writer rotates to .bak before saving. Keep the last pin on I/O failure.
    try:
        result = R.save_shot_setup(path, data)
        _set_file_prop("lookrig_pin_"+R.safe_name(asset),json.dumps(dict(shot=shot,version=rig["version"])))
        return result, data
    except OSError:
        if not os.path.exists(path) and os.path.exists(path+".bak"):
            os.replace(path+".bak",path)
        raise
