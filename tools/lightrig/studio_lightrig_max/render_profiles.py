"""Versioned scene-independent render publications. Only explicit actions write shared files."""

import copy
import getpass
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

KEY = "lightrig_render_profiles_v1"
MODES = ("preview", "final")
PREFIX = "profile:"
SHOT = "shot:"


def component(value):
    if (
        not re.fullmatch(r"[\w .-]+", value)
        or not value.strip()
        or value.endswith(".")
        or value != value.strip()
    ):
        raise ValueError("Use letters, numbers, spaces, underscores or hyphens.")
    return value


def directory(ctx):
    if not ctx or not ctx.get("project_dir"):
        raise ValueError("Choose a project or a custom storage folder first.")
    return (
        Path(ctx["project_dir"])
        / ".lightrig"
        / "render_profiles"
        / component(str(ctx.get("seq") or "Default"))
    )


def folder(ctx, name, mode):
    if mode not in MODES:
        raise ValueError("Invalid quality")
    return directory(ctx) / "profiles" / component(name) / mode


def versions(ctx, name, mode):
    path = folder(ctx, name, mode)
    return sorted((int(f.stem[1:]) for f in path.glob("v*.json") if f.stem[1:].isdigit()), reverse=True)


def names(ctx):
    if not (ctx or {}).get("project_dir"):
        return [], []
    root = directory(ctx)
    return (
        sorted(f.name for f in (root / "profiles").glob("*") if f.is_dir()),
        sorted(f.stem for f in (root / "shots").glob("*.json")),
    )


def write(path, data, replace=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            if replace:
                os.replace(tmp, path)
            elif os.name == "nt":
                os.rename(tmp, path)
            else:
                os.link(tmp, path)
        finally:
            f.close()
            tmp.unlink(missing_ok=True)


def state(s):
    data = json.loads(s._file_prop(KEY, "") or "{}")
    for k in ("pins", "mb", "keep"):
        data.setdefault(k, {})
    return data


def save(s, data):
    raw = json.dumps(data, allow_nan=False, separators=(",", ":"))
    s._set_file_prop(KEY, raw)
    if s._file_prop(KEY, "") != raw:
        raise RuntimeError("Cannot verify the render profile in scene properties.")


def share(ctx, data):
    write(
        directory(ctx) / "shots" / (component(ctx["shot"]) + ".json"),
        dict(shot=ctx["shot"], pins=data["pins"]),
        replace=True,
    )


def shot_pins(ctx, shot):
    d = json.loads((directory(ctx) / "shots" / (component(shot) + ".json")).read_text(encoding="utf8"))
    if d["shot"] != shot:
        raise ValueError("Wrong source shot")
    return d["pins"]


def load(ctx, mode, ref):
    name, v = ref
    f = folder(ctx, name, mode) / f"v{v:03d}.json"
    d = json.loads(f.read_text(encoding="utf8"))
    if (d["name"], d["mode"], d["version"]) != (name, mode, v):
        raise ValueError("Mismatched render publication: " + str(f))
    d["frame"] = quality_only(d["frame"])
    return d


# ── a profile is quality only: Light Selects list lights, so they belong to the rig ──
def light_pass(p):
    return "lightselect" in str(p.get("class", "")).lower() or "lights" in (p.get("props") or {})


def quality_only(frame):
    out = copy.deepcopy(frame)
    out["render"]["passes"] = [p for p in out["render"].get("passes", []) if not light_pass(p)]
    for p in out["render"]["passes"]:
        # objects of one scene (a MultiMatte, what an AO leaves out): each shot has its own. Older profiles have them
        p["props"] = {k: v for k, v in (p.get("props") or {}).items() if not (isinstance(v, dict) and ("light_ids" in v or "nodes" in v))}
    out["refs"] = {}
    return out


def with_own_lights(frame, live, prior=None):
    """The frame plus the Light Selects the scene has now, on or off as they were in that quality."""
    out = quality_only(frame)
    was = {p["name"]: p["enabled"] for p in (prior or frame)["render"].get("passes", []) if light_pass(p)}
    own = [copy.deepcopy(p) for p in live["render"].get("passes", []) if light_pass(p)]
    out["render"]["passes"] += [dict(p, enabled=was.get(p["name"], p["enabled"])) for p in own]
    out["refs"] = copy.deepcopy(live.get("refs", {}))
    return out


def changes(s, frame, base, pinned=None):
    """[(key, value in base, value here, theirs)]. theirs: this shot has it as in the version it took, and a newer
    version changed it."""
    rr = s.RR
    a, b = rr.flat(base["render"]), rr.flat(frame["render"])
    c = rr.flat(pinned["render"]) if pinned else None
    if s.overscan_camera():
        a.pop(rr.RES, None), b.pop(rr.RES, None)
    out = []
    for k in sorted(set(a) | set(b)):
        if k in a and k in b and not rr.differs(k, a[k], b[k]):
            continue
        same = c is not None and (k in c) == (k in b) and (k not in b or not rr.differs(k, c[k], b[k]))
        out.append((k, a.get(k), b.get(k), same))
    return out


def merged(s, frame, base, keep):
    """The frame with the keys of keep as they are in base."""
    rr = s.RR
    out = copy.deepcopy(frame)
    a, r = rr.flat(base["render"]), out["render"]
    for k in keep:
        if k == rr.RES:
            r["resolution"] = copy.deepcopy(a.get(k, r.get("resolution")))
        elif k.startswith(rr.RP):
            name = k[len(rr.RP):]
            r["renderer"].pop(name, None)
            if k in a:
                r["renderer"][name] = copy.deepcopy(a[k])
        else:
            name = k[len(rr.PP):]
            r["passes"] = [p for p in r["passes"] if p["name"] != name]
            if k in a:
                r["passes"].append(dict(copy.deepcopy(a[k]), name=name))
    return out


def publish(ctx, name, mode, frame, note, expected):
    current = next(iter(versions(ctx, name, mode)), 0)
    if current != expected:
        raise ValueError("A new version appeared. Refresh before publishing.")
    v = current + 1
    data = dict(
        name=name,
        mode=mode,
        version=v,
        frame=frame,
        shot=ctx["shot"],
        note=note,
        author=getpass.getuser(),
        saved=datetime.now().isoformat(timespec="seconds"),
    )
    write(folder(ctx, name, mode) / f"v{v:03d}.json", data)
    return [name, v]


def mb_key(name):
    return re.sub("[^a-z0-9]", "", name.lower()) in (
        "mobluron",
        "mbluron",
        "motionbluron",
        "motionblurenabled",
        "motionblurenable",
        "cammbon",
        "camerambon",
        "mbon",
        "motionblur",
        "cammotionbluron",
        "cameramotionbluron",
    )


def motion(s):
    try:
        renderer = s.rt.renderers.current
        # Prefer V-Ray's render switch over any generic motion blur properties.
        # Some plug-in versions expose it via getProperty only.
        names = s._prop_names(renderer)
        vray = next((k for k in names if k.lower() == "moblur_on"), "moblur_on")
        for key in [vray] + names:
            if mb_key(key):
                value = s._get(renderer, key)
                if isinstance(value, (bool, int)) and value in (0, 1):
                    return key, bool(value)
    except (AttributeError, RuntimeError, TypeError):
        pass
    return None, None


def set_motion(s, on):
    key, old = motion(s)
    if key is None:
        raise ValueError("This renderer exposes no supported Motion Blur switch.")
    if old != on:
        if not s._set(s.rt.renderers.current, key, bool(on)) or motion(s)[1] != on:
            raise RuntimeError("Cannot set " + key)


def capture(s):
    r = s.read_render()
    # File targets and device paths never travel with a render profile.
    r["renderer"] = {k: v for k, v in r.get("renderer", {}).items() if s.profile_property(k)}
    items = r.get("passes", [])
    for p in items:
        p["props"] = {
            k: v
            for k, v in (p.get("props") or {}).items()
            if not any(x in k.lower() for x in ("filename", "filepath", "outputfile", "outputpath"))
        }
    if len({p["name"].casefold() for p in items}) != len(items):
        raise ValueError("Give duplicate render elements distinct names before saving a profile.")
    preview = s.get_quality() == "preview"
    off = preview and s.get_preview_passes_off()
    if off:
        snap = json.loads(s._file_prop(s.UP_FINAL_SNAP, "") or "{}")
        for p in items:
            p["enabled"] = snap.get("@profile_enabled", {}).get(
                p["name"], snap.get(s.RR.PP + p["name"], {}).get("enabled", p["enabled"])
            )
    refs = {}
    wanted = {
        uid
        for item in items
        for prop in item["props"].values()
        if isinstance(prop, dict)
        for uid in prop.get("light_ids", [])
    }
    if wanted:
        groups = json.loads(s._file_prop("lightrig_mix_v1", "") or "{}").get("groups", {})
        for group in groups.values():
            for uid, item in group["items"].items():
                if uid in wanted:
                    refs[uid] = [group["name"], item["source"]]
    return dict(render=r, active=s.elements_active(), off=off, refs=refs)


def remember_final(s, data):
    # A scene already in legacy Preview can import Preview before ever visiting Final.
    if s.get_quality() != "preview" or "final" in data.get("parked", {}) or "final" in data["pins"]:
        return
    prior = capture(s)
    snap = json.loads(s._file_prop(s.UP_FINAL_SNAP, "") or "{}")
    r = prior["render"]
    r["resolution"] = snap.get(s.RR.RES, r.get("resolution"))
    for k, v in snap.items():
        if k.startswith(s.RR.RP):
            r["renderer"][k[len(s.RR.RP) :]] = v
    for p in r["passes"]:
        p["enabled"] = snap.get(s.RR.PP + p["name"], {}).get("enabled", p["enabled"])
    prior.update(active=snap.get("@elements_active", prior["active"]), off=False)
    data.setdefault("parked", {})["final"] = prior


def remap(s, frame, flat):
    links = frame.get("refs", {})
    if not links:
        return
    groups = json.loads(s._file_prop("lightrig_mix_v1", "") or "{}").get("groups", {})
    candidates = {}
    for g in groups.values():
        for uid, item in g["items"].items():
            candidates.setdefault((g["name"], item["source"]), []).append(uid)
    for k, v in flat.items():
        if not k.startswith(s.RR.PP):
            continue
        for prop in v.get("props", {}).values():
            if not isinstance(prop, dict) or "light_ids" not in prop:
                continue
            for i, uid in enumerate(prop["light_ids"]):
                if uid in links:
                    matches = candidates.get(tuple(links[uid]), [])
                    if uid not in matches and len(matches) == 1:
                        prop["light_ids"][i] = matches[0]


def target(s, frame, mode):
    flat = copy.deepcopy(s.RR.flat(frame["render"]))
    remap(s, frame, flat)
    if s.overscan_camera():
        flat.pop(s.RR.RES, None)
    if mode == "preview" and frame["off"]:
        for k, v in flat.items():
            if k.startswith(s.RR.PP):
                flat[k] = dict(v, enabled=False)
    return flat


def apply(s, frame, mode, keep=(), local_mb=None, keys=None, disable=()):
    """Write only differences. Unrelated shot passes stay local."""
    r = frame["render"]
    if r.get("renderer_class") and r["renderer_class"] != s.renderer_name():
        raise ValueError("Switch to " + r["renderer_class"] + " before applying this profile.")
    want = target(s, frame, mode)
    scene = s.read_render()
    names = [p["name"].casefold() for p in scene.get("passes", [])]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate pass names in this scene. Rename before Sync.")
    live = s.RR.flat(scene)
    rr = s.RR
    for key in disable:
        if key.startswith(rr.PP) and key in live and key not in want:
            want[key] = dict(live[key], enabled=False)
    values = {
        k: v
        for k, v in want.items()
        if k not in keep and (keys is None or k in keys) and (k not in live or rr.differs(k, v, live[k]))
    }
    for k, v in list(values.items()):
        if k.startswith(rr.RP):
            if k not in live or not s.profile_property(k[len(rr.RP) :]):
                del values[k]
            elif local_mb is not None and mb_key(k[len(rr.RP) :]):
                del values[k]
        elif k.startswith(rr.PP) and k in live and v["class"] != live[k]["class"]:
            raise ValueError("Render element class conflict: " + k[len(rr.PP) :])
    log = []
    # A missing Light Select link should never empty an existing selection.
    for k, v in values.items():
        if not k.startswith(rr.PP):
            continue
        for prop in v.get("props", {}).values():
            if isinstance(prop, dict) and "light_ids" in prop:
                if any(s.node_by_id(uid) is None for uid in prop["light_ids"]) or any(
                    s._undef(s.rt.getNodeByName(n)) for n in prop.get("names", [])
                ):
                    raise ValueError("Unresolved lights in " + k + ". Load the matching lights first.")

    def run():
        s.write_render(values, log, r.get("renderer_class", ""))
        if any(x.strip().startswith("!") for x in log):
            raise RuntimeError("\n".join(log[:5]))
        if keys is None:
            if mode == "preview":
                snap = json.loads(s._file_prop(s.UP_FINAL_SNAP, "") or "{}")
                flags = {p["name"]: p["enabled"] for p in r["passes"]}
                for el, (name, _, _) in s._element_rows():
                    if name in flags and rr.PP + name not in keep:
                        s._set_enabled(el, flags[name] and not frame["off"])
                    elif frame["off"]:
                        s._set_enabled(el, False)
                snap["@profile_enabled"] = flags
                s._set_file_prop(s.UP_FINAL_SNAP, json.dumps(snap))
                s.set_preview_passes_off(frame["off"])
            s.set_elements_active(frame["active"])
            if local_mb is not None:
                set_motion(s, local_mb)

    s._quality_write("Render profile", run)
    return len(values)


def toggle(s, on):
    s._dialog("commit")
    data = state(s)
    mode = s.get_quality()
    if mode == "preview":
        key, old = motion(s)
        snap = json.loads(s._file_prop(s.UP_FINAL_SNAP, "") or "{}")
        if key:
            snap.setdefault(s.RR.RP + key, old)
            s._set_file_prop(s.UP_FINAL_SNAP, json.dumps(snap))
    s._quality_write("Motion Blur", lambda: set_motion(s, on))
    if motion(s)[1] != on:
        raise RuntimeError("Render Setup did not retain Motion Blur. Check the active renderer.")
    data["mb"][mode] = on
    save(s, data)
    return True


def linked(ctx, source, data):
    if source == "current":
        return data["pins"]
    if source.startswith(SHOT):
        return shot_pins(ctx, source[len(SHOT) :])
    if source.startswith(PREFIX):
        name = source[len(PREFIX) :]
        refs = {}
        for q in MODES:
            numbers = versions(ctx, name, q)
            if numbers:
                pin = data["pins"].get(q)
                refs[q] = pin if pin and pin[0] == name else [name, numbers[0]]
        return refs
    return {}


def commit(s, ctx, data):
    save(s, data)
    try:
        share(ctx, data)
    except OSError as exc:
        raise IOError("Scene updated. Cannot share the shot link: " + str(exc)) from exc


def switch(s, project, mode, ctx):
    data = state(s)
    old = s.get_quality()
    if mode == old:
        return
    s._dialog("commit")
    current = capture(s)
    parked = data.get("parked", {})
    incoming = parked.get(mode)
    data["keep"][old] = s.get_render_overrides()
    if not incoming and mode in data["pins"]:
        incoming = load(ctx, mode, data["pins"][mode])["frame"]
    if incoming:
        incoming = with_own_lights(incoming, current)
    if mode == "preview":
        s.to_preview(project)
    else:
        s.to_final()
    try:
        if incoming:
            disable = set(s.RR.flat(current["render"])) - set(s.RR.flat(incoming["render"]))
            apply(s, incoming, mode, disable=disable, local_mb=data["mb"].get(mode))
        elif mode in data["mb"]:
            s._quality_write("Motion Blur", lambda: set_motion(s, data["mb"][mode]))
        s.set_render_overrides(data["keep"].get(mode, []))
        data["parked"] = {old: current}
        save(s, data)
    except Exception:
        if old == "preview":
            s.to_preview(project)
        else:
            s.to_final()
        apply(s, current, old)
        s.set_render_overrides(data["keep"][old])
        raise


def sync(s, ctx, refs, keys=None, revert=False):
    data = state(s)
    mode = s.get_quality()
    frames = {q: load(ctx, q, ref)["frame"] for q, ref in refs.items()}
    remember_final(s, data)
    live = capture(s)
    frames = {q: with_own_lights(f, live, data.get("parked", {}).get(q) if q != mode else live) for q, f in frames.items()}
    own = {s.RR.PP + p["name"] for p in live["render"]["passes"] if light_pass(p)}
    if not frames:
        raise ValueError("No published settings for this source.")
    if keys and data["pins"].get(mode) != refs.get(mode):
        raise ValueError("Sync the complete version before editing individual settings.")
    s._dialog("commit")
    for frame in frames.values():
        if frame["render"].get("renderer_class") not in (None, "", s.renderer_name()):
            raise ValueError("Renderer mismatch. Switch renderer before syncing.")
    keep = set(s.get_render_overrides())
    if revert:
        keep.difference_update(keys)
    count = 0
    for q in sorted(frames, key=lambda item: item == mode):
        frame = frames[q]
        old = [k for k in data.get("owned", {}).get(q, []) if k not in own]
        local = None if revert else data["mb"].get(q)
        if q == mode:
            count = apply(s, frame, q, keep, local, keys, old)
            if revert:
                for k in keys:
                    if k.startswith(s.RR.RP) and mb_key(k[len(s.RR.RP) :]):
                        data["mb"].pop(q, None)
            s.set_render_overrides(list(keep))
        else:
            if local is not None:
                for k in frame["render"]["renderer"]:
                    if mb_key(k):
                        frame["render"]["renderer"][k] = local
            prior = data.get("parked", {}).get(q)
            if prior:
                rr = s.RR
                kept = set(data["keep"].get(q, []))
                before = prior["render"]
                after = frame["render"]
                if rr.RES in kept:
                    after["resolution"] = before["resolution"]
                for k, v in before["renderer"].items():
                    if rr.RP + k in kept:
                        after["renderer"][k] = v
                passes = {p["name"]: p for p in after["passes"]}
                for p in before["passes"]:
                    if rr.PP + p["name"] in kept:
                        passes[p["name"]] = p
                after["passes"] = list(passes.values())
            data.setdefault("parked", {})[q] = frame
        if not keys:
            data["pins"][q] = refs[q]
            data.setdefault("owned", {})[q] = [
                s.RR.PP + p["name"] for p in frame["render"]["passes"] if not light_pass(p)
            ]
    commit(s, ctx, data)
    return count


def publish_as(s, ctx, name, to, note, expected, keep=()):
    """The settings of the quality that is on, published as the other one. The scene doesn't change: it finds them
    when it goes to that quality. keep: keys that stay in the profile as they are in its latest version."""
    mode = s.get_quality()
    if to not in MODES or to == mode:
        raise ValueError("Invalid quality")
    s._dialog("commit")
    data = state(s)
    live = capture(s)
    frame = quality_only(live)
    frame["off"] = False                            # passes off is a matter of Preview
    if keep:
        frame = merged(s, frame, load(ctx, to, [name, expected])["frame"], keep)
    ref = publish(ctx, name, to, frame, note, expected)
    data["pins"][to] = ref
    data.setdefault("owned", {})[to] = [s.RR.PP + p["name"] for p in frame["render"]["passes"]]
    data["mb"].pop(to, None)
    data["keep"][to] = []
    data.setdefault("parked", {})[to] = with_own_lights(frame, live)
    commit(s, ctx, data)
    return ref


def publish_live(s, ctx, name, note, expected, keep=(), local=()):
    """keep: keys that stay in the profile as they are in its latest version. local: the ones of keep that this
    shot goes on having its own way."""
    s._dialog("commit")
    mode = s.get_quality()
    data = state(s)
    frame = quality_only(capture(s))
    if keep:
        frame = merged(s, frame, load(ctx, mode, [name, expected])["frame"], keep)
    remember_final(s, data)
    ref = publish(ctx, name, mode, frame, note, expected)
    data["pins"][mode] = ref
    data.setdefault("owned", {})[mode] = [s.RR.PP + p["name"] for p in frame["render"]["passes"]]
    data["mb"].pop(mode, None)
    data["keep"][mode] = list(local)
    commit(s, ctx, data)
    s.set_render_overrides(list(local))
    return ref
