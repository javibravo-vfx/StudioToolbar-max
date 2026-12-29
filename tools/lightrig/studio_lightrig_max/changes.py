"""What an operation is about to change, light by light, so it can be shown and chosen before doing it."""

import copy
import os

from studio_lighting import rig as R

GEOMETRY = {R.TRANSFORM, R.TARGET, R.PARENT}
FIELDS = (R.TRANSFORM, R.TARGET, R.PARENT, "parent_chain")


# ── words for the values ─────────────────────────────────────────────────────
def label(key):
    return {R.TRANSFORM: "position", R.TARGET: "target", R.PARENT: "linked to", R.NAME: "name", R.LAYER: "layer"}.get(key, key)


def _file_in(value):
    """The first file name inside a texture map."""
    if isinstance(value, str) and ("/" in value or "\\" in value):
        return value.replace("\\", "/").rsplit("/", 1)[-1]
    for v in value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ():
        found = _file_in(v)
        if found:
            return found
    return ""


def brief(value):
    if value is None or value == "":
        return "none"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return "%g" % round(value, 3)
    if isinstance(value, dict):
        if "map" in value:
            return _file_in(value) or str(value["map"])
        if "color" in value:
            return "RGB " + " ".join("%g" % round(float(c)) for c in value["color"][:3])
        if len(value) == 1:
            return brief(next(iter(value.values())))
        return "…"
    if isinstance(value, (list, tuple)):
        if len(value) == 12:
            value = value[9:]
        return " ".join(brief(v) for v in value[:6]) + (" …" if len(value) > 6 else "")
    return str(value)


def pair(key, old, new):
    """(old, new) as text. A position says how far it moves instead of twelve numbers."""
    if key in (R.TRANSFORM, R.TARGET) and old and new and len(old) == len(new):
        a, b = list(old)[-3:], list(new)[-3:]
        far = sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
        turned = len(old) == 12 and any(abs(x - y) > 1e-4 for x, y in zip(old[:9], new[:9]))
        size = max(1.0, *(abs(x) for x in a + b))
        words = (["moved %g" % round(far, 3)] if far > 1e-5 * size else []) + (["rotated"] if turned else [])
        return brief(a), brief(b) + ("   (" + ", ".join(words) + ")" if words else "")
    return brief(old), brief(new)


# ── publish ──────────────────────────────────────────────────────────────────
def link(model, row, name):
    """(is it already a light of this rig, its id there)"""
    linked = bool(row["rig"] == name and (row["gid"] or row["status"] == "Classic"))
    return linked, row["rec"]["source"] if linked and row["gid"] else row["here"]["id"]


def owner(model, name):
    """The shot the rig was made in."""
    model.library(name, model.latest(name))
    return str((model.publications[name, model.latest(name)].get("source") or {}).get("shot") or "")


def publish_plan(model, name, rows, full):
    """Entries of what the next version changes against the latest one:
    new      a light of the scene that isn't in the rig
    changed  keys = {key: (in the rig, in the scene, theirs)}. theirs: this scene didn't touch it, a newer
             version of the rig did, and publishing would undo it
    removed  in the rig, not in the scene (only when publishing the whole scene)"""
    version = model.latest(name)
    old = model.library(name, version)
    out, used = [], set()
    for row in rows:
        if not row["here"]:
            raise ValueError("Restore or remove missing entries before publishing: " + row["name"])
        linked, lid = link(model, row, name)
        if not linked or lid not in old:
            out.append(dict(kind="new", uid=row["uid"], name=row["name"], cls=row["here"].get("class", "")))
            continue
        used.add(lid)
        source = model.bound_source(row["rec"], old[lid])
        here = model.logical(row)
        target = model.expected(row, source)
        keys = model.S.placement_keys(source, here, target)
        if not keys:
            continue
        mine = set(keys) if int(row["version"]) == version else set(row["keys"])
        a, b = R.light_values(target), R.light_values(here)
        out.append(dict(kind="changed", uid=row["uid"], name=row["name"],
                        keys={k: (a.get(k), b.get(k), k not in mine) for k in keys if k != "class"}))
    if full:
        out += [dict(kind="removed", lid=lid, name=d["name"]) for lid, d in old.items() if lid not in used]
    return version, out


def keep_published(light, published, keys):
    """Puts the rig's own values back in the light for the keys that are not published."""
    if keys & GEOMETRY:
        for f in FIELDS:
            light.pop(f, None)
            if f in published:
                light[f] = copy.deepcopy(published[f])
    for k in keys - GEOMETRY:
        if k in (R.NAME, R.LAYER):
            if published.get(k):
                light[k] = published[k]
        elif k in published.get("params", {}):
            light["params"] = dict(light["params"], **{k: copy.deepcopy(published["params"][k])})


# ── update ───────────────────────────────────────────────────────────────────
def update_plan(model, rows=None):
    """What the latest versions bring to this scene. rows: only these lights (no new ones then).
    changed  keys = {key: (now, in the rig, edited here)}
    new      lights the active rig got since the version in the scene. known: that version already had it, so
             somebody took it out of this shot
    gone     in the scene, no longer in the rig"""
    out = []
    for row in rows if rows is not None else model.managed():
        if not row["update"] or not row["here"] or row.get("error"):
            continue
        version = model.latest(row["rig"])
        if row["rec"]["source"] not in model.library(row["rig"], version):
            out.append(dict(kind="gone", row=row, name=row["name"], version=version))
            continue
        _v, _target, values = model.review(row, "update")
        now = R.light_values(model.logical(row))
        # an edit of this shot on something the rig didn't touch isn't news
        lid = row["rec"]["source"]
        moved = set(R.changed_keys(model.library(row["rig"], version)[lid], model.library(row["rig"], int(row["version"])).get(lid, {})))
        out.append(dict(kind="changed", row=row, name=row["name"], version=version,
                        keys={k: (now.get(k), v, k in row["keys"]) for k, v in values.items()
                              if k not in row["keys"] or k in moved}))
    if rows is not None:
        return out
    name = model.active_name()
    mine = [r for r in model.managed() if r["rig"] == name]
    if not name or not mine or name.startswith("@local"):
        return out
    pins = {int(r["version"]) for r in mine if str(r["version"]).isdigit()}
    version = model.latest(name)
    if not pins or min(pins) >= version:
        return out
    known = set()
    for v in pins - {version}:
        known |= set(model.library(name, v))
    have = {r["rec"]["source"] for r in mine}
    out += [dict(kind="new", lid=lid, name=d["name"], cls=d.get("class", ""), known=lid in known, version=version)
            for lid, d in model.library(name, version).items() if lid not in have]
    return out


# ── change version ───────────────────────────────────────────────────────────
def switch_plan(model, version):
    """What this scene loses when the active rig goes to another version."""
    lights = model.library(model.active_name(), version)
    out = []
    for row in model.primary()[1]:
        if not row["here"]:
            continue
        lid = row["rec"]["source"]
        if lid not in lights:
            out.append(dict(kind="gone", lid=lid, name=row["name"]))
        elif row["keys"] and not row.get("error"):
            now, was = R.light_values(model.logical(row)), R.light_values(model.expected(row, row["source"]))
            keys = {k: (now.get(k), was.get(k)) for k in row["keys"] if k not in (R.NAME, R.LAYER, "class")}
            if keys:
                out.append(dict(kind="edit", lid=lid, name=row["name"], keys=keys))
    return out
