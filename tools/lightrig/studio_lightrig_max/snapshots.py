"""Versioned evaluated lighting snapshots, independent of published rig versions."""

import copy
import json
import os
import re
import tempfile
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from . import mix

FORMAT = "studio-shot-lighting/1"


def directory(ctx, shot):
    if shot not in ctx["shots"]:
        raise ValueError("Unknown shot")
    return Path(ctx["projects_of"](shot)) / "lightrig" / "snapshots"


def versions(ctx, shot):
    folder = directory(ctx, shot)
    if not folder.is_dir():
        return []
    pattern = re.compile(re.escape(shot) + r"_lighting_v(\d+)\.json$")
    return sorted(
        ((int(m[1]), p) for p in folder.iterdir() if (m := pattern.fullmatch(p.name))), reverse=True
    )


def save(ctx, data, backup=False):
    shot = ctx["shot"]
    folder = directory(ctx, shot)
    folder.mkdir(parents=True, exist_ok=True)
    number = 1 + next((v for v, _ in versions(ctx, shot)), 0)
    dest = folder / (
        f"before_load_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        if backup
        else f"{shot}_lighting_v{number:03d}.json"
    )
    tmp = tempfile.NamedTemporaryFile("w", encoding="utf8", dir=folder, delete=False)
    try:
        with tmp:
            json.dump(
                dict(data, shot=shot, saved=datetime.now().isoformat(timespec="seconds")),
                tmp,
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
            )
            tmp.flush()
            os.fsync(tmp.fileno())
        if os.name == "nt":
            os.rename(tmp.name, dest)  # Windows refuses to overwrite a concurrent publish.
        else:
            os.link(tmp.name, dest)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return dest


def settings(s):
    return [s.UP_QUALITY, s.UP_ROVR, s.UP_FINAL_SNAP, s.UP_PV_PASSES, "lightrig_render_source_v4", "lightrig_render_profiles_v1"]


def tags(s):
    return [s.UP_ID, s.UP_RIG, s.UP_VER, s.UP_OVR, s.UP_ONLY, s.UP_FROM]


def capture(s):
    lights = {}
    data = mix.read(s)
    for n in s.all_light_nodes():
        h = mix.handle(s, n)
        entry = s.read_light(n)
        entry.update(hidden=bool(n.isNodeHidden), tags={k: s.get_tag(n, k) for k in tags(s)})
        if not s._undef(n.parent) and s.is_light(n.parent):
            entry["parent_id"] = mix.handle(s, n.parent)
        target = s._get(n, "target")
        if not s._undef(target):
            entry["aim_node"] = dict(name=str(target.name), hidden=bool(target.isNodeHidden))
        s.record_links({"lights": [entry]}, [dict(entry, _node=n)])
        lights[h] = entry
    for entry in data.get("parked", {}).values():
        if set(entry["nodes"]) - lights.keys():
            raise ValueError("A parked light is missing. Repair that setup before saving.")
    return dict(
        format=FORMAT,
        units=s.units(),
        lights=lights,
        mix=data,
        render=dict(s.read_render(), elements_active=s.elements_active()),
        settings={key: s._file_prop(key, "") for key in settings(s)},
    )


def warnings(data, root, s):
    issues = []
    missing = set()
    for setup in [data["mix"], *data["mix"].get("parked", {}).values()]:
        for group in setup["groups"].values():
            for item in group["items"].values():
                key = (group["name"], item["version"])
                if key not in missing and (not root or not os.path.isfile(s.R.version_path(root, *key))):
                    missing.add(key)
    for name, v in sorted(missing):
        issues.append(
            f"! {name} v{v:03d} unavailable. Saved values can load, but updates require the publication."
        )
    paths = set()
    for light in data["lights"].values():
        for v in light["params"].values():
            if isinstance(v, dict) and "map" in v:
                for key, path in v.get("props", {}).items():
                    if (
                        isinstance(path, str)
                        and path
                        and key.lower() in ("filename", "file", "hdrimapname", "bitmapfile")
                    ):
                        paths.add(path)
    issues.extend(
        "! Missing map: " + p for p in sorted(paths) if os.path.isabs(p) and not os.path.isfile(p)
    )
    return issues


def constructor(s, name):
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        return False
    cls = getattr(s.rt, name, None)
    if cls is None:
        return False
    # Only plug-in classes may be invoked as constructors from saved data.
    reference = getattr(s.rt, "Box", None)
    return isinstance(cls, type) if reference is None else s.rt.classOf(cls) == s.rt.classOf(reference)


def check_maps(s, value):
    if isinstance(value, dict):
        if isinstance(value.get("map"), str) and "props" in value and not constructor(s, value["map"]):
            raise ValueError("Missing texture class: " + str(value["map"]))
        for v in value.values():
            check_maps(s, v)
    elif isinstance(value, list):
        for v in value:
            check_maps(s, v)


def check(s, data, render):
    if (
        data.get("format") != FORMAT
        or not isinstance(data.get("lights"), dict)
        or data["mix"]["schema"] != 1
    ):
        raise ValueError("Unsupported shot lighting file.")
    if data.get("units") != s.units():
        raise ValueError("System units differ. No lights changed.")
    if render and data["render"].get("renderer_class") not in (None, "", s.renderer_name()):
        raise ValueError("Renderer differs. Load lights only or switch renderer first.")
    for d in data["lights"].values():
        for value in d["params"].values():
            check_maps(s, value)
        if not constructor(s, d["class"]):
            raise ValueError("Missing light plug-in: " + d["class"])
    if render:
        for value in data["render"].get("renderer", {}).values():
            check_maps(s, value)
        for p in data["render"].get("passes", []):
            if not constructor(s, p["class"]):
                raise ValueError("Missing render element: " + p["class"])


def replaceable(s):
    lights = list(s.all_light_nodes())
    owned = {mix.handle(s, n): n for n in lights}
    for n in lights:
        t = s._get(n, "target")
        if not s._undef(t):
            if (
                str(s.rt.classOf(t)).casefold() != "targetobject"
                or str(t.name).casefold() != (str(n.name) + ".target").casefold()
            ):
                raise ValueError("Custom target on " + str(n.name) + ". Load in a clean scene.")
            owned[mix.handle(s, t)] = t
    for n in owned.values():
        if any(mix.handle(s, c) not in owned for c in n.children):
            raise ValueError("External children on " + str(n.name) + ". Load in a clean scene.")
    return list(owned.values())


def remap(s, data, nodes):
    for setup in [data, *data.get("parked", {}).values()]:
        for gid, g in setup["groups"].items():
            for uid, r in g["items"].items():
                n = nodes.get(r["handle"])
                if n is None or s.get_tag(n, s.UP_ID) != uid or s.get_tag(n, s.UP_RIG) != mix.PREFIX + gid:
                    r["handle"] = "-1"
                    r.pop("target_handle", None)
                    continue
                r["handle"] = mix.handle(s, n)
                t = s._get(n, "target")
                if not s._undef(t):
                    r["target_handle"] = mix.handle(s, t)
        if "nodes" in setup:
            parked = {}
            for old, info in setup["nodes"].items():
                n = nodes[old]
                h = mix.handle(s, n)
                if "target" in info:
                    info["target"][0] = mix.handle(s, n.target)
                s.set_tag(n, s.PARK, h + "/" + info["token"])
                if not s.is_parked(n) or s._get(n, info["key"]):
                    raise ValueError("Could not park " + str(n.name))
                parked[h] = info
            setup["nodes"] = parked


def restore(s, data, render=True):
    check(s, data, render)
    old = replaceable(s)
    lights = data["lights"]
    nodes = {}
    log = []
    prior = {k: s._file_prop(k, "") for k in settings(s)}
    animate = getattr(s.pymxs, "animate", None)
    try:
        with (
            animate(False) if animate else nullcontext(),
            mix.transaction(s, mix.read(s), "Load shot lighting") as work,
        ):
            for n in old:
                if s.rt.isValidNode(n):
                    s.rt.delete(n)
            if s.all_light_nodes():
                raise ValueError("Could not remove existing lights.")
            for h, d in lights.items():
                n = s.create_light(d, "Shot", log)
                if n is None or not s.is_light(n):
                    raise ValueError("Cannot create " + d["name"])
                nodes[h] = n
                for key in tags(s):
                    s.set_tag(n, key, d["tags"].get(key, ""))
            pending = dict(lights)
            while pending:
                before = len(pending)
                for h, d in list(pending.items()):
                    parent = d.get("parent_id")
                    if parent in pending:
                        continue
                    n = nodes[h]
                    if parent:
                        n.parent = nodes[parent]
                        values = s.R.light_values(d)
                        values.pop(s.R.PARENT, None)
                        if d.get("parent_chain"):
                            item = d["parent_chain"][0]
                            values[s.R.TRANSFORM] = s._matrix(s._tm(item["local"]) * n.parent.transform)
                            if item.get("aim"):
                                p = s.rt.Point3(*item["aim"]) * n.parent.transform
                                values[s.R.TARGET] = [p.x, p.y, p.z]
                    else:
                        placed = s.placed(d, log)
                        values = s.R.light_values(placed or d)
                        if placed is None:
                            values[s.R.PARENT] = None
                            log.append("! " + d["name"] + " restored in world space")
                    s.write_light(n, values, log)
                    if parent and "aim_node" in d and not s._undef(n.target):
                        n.target.parent = n.parent
                    for key, expected in d["params"].items():
                        if key.lower() in (
                            "multiplier",
                            "on",
                            "lighton",
                            "enabled",
                            "normalizecolor",
                        ) and isinstance(expected, (float, int)):
                            current = s._get(n, key)
                            if s._undef(current) or abs(current - expected) > max(
                                1e-5, abs(expected) * 1e-5
                            ):
                                raise ValueError("Could not restore " + d["name"] + "." + key)
                    n.isNodeHidden = d["hidden"]
                    if "aim_node" in d:
                        n.target.name = d["aim_node"]["name"]
                        n.target.isNodeHidden = d["aim_node"]["hidden"]
                    del pending[h]
                if before == len(pending):
                    raise ValueError("Cyclic light links.")
            work.clear()
            work.update(copy.deepcopy(data["mix"]))
            remap(s, work, nodes)
            if render:
                r = data["render"]
                s._dialog("commit")
                s.write_render(s.RR.flat(r), log, r.get("renderer_class", ""))
                s.set_elements_active(r.get("elements_active"))
                s._dialog("update")
                for k in settings(s):
                    s._set_file_prop(k, data["settings"].get(k, ""))
    except Exception:
        for k, v in prior.items():
            if s._file_prop(k, "") != v:
                s._set_file_prop(k, v)
        raise
    return log
