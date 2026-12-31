"""Light Selects travel with the rig: which render elements there are, and which lights each one lists."""

import copy
import json

from studio_lighting import render as RR


def published(rig):
    """{name: pass} of the Light Selects a version of the rig has."""
    return {p["name"]: p for p in ((rig or {}).get("render") or {}).get("passes", []) if RR.is_light_pass(p)}


def ids(entry):
    return [i for v in (entry.get("props") or {}).values() if isinstance(v, dict) for i in v.get("light_ids", [])]


def scene(S):
    """{name: dict(entry, element, prop, nodes)} of the Light Selects in the scene. nodes = [(handle, node)]"""
    lists = {name: (el, prop, nodes) for el, name, prop, nodes in S.light_lists()}
    out = {}
    if lists:
        for p in S.read_render().get("passes", []):
            if RR.is_light_pass(p) and p["name"] in lists:
                el, prop, nodes = lists[p["name"]]
                out[p["name"]] = dict(entry=p, element=el, prop=prop, nodes=nodes)
    return out


def _rows(model):
    return {int(r["here"]["_node"].handle): r for r in model.rows.values() if r["here"]}


def publish_plan(model, name, rows, full, link):
    """[dict(kind new / changed / removed, name, old, new)]: old and new are the names of the lights."""
    lib = model.library(name, model.latest(name))
    pub = published(model.publications[name, model.latest(name)])
    here, by_handle = scene(model.S), _rows(model)
    chosen = {r["uid"] for r in rows}
    out = []
    for ls, d in here.items():
        members = [by_handle[h] for h, _n in d["nodes"] if h in by_handle]
        if not members or not (full or any(r["uid"] in chosen for r in members)):
            continue
        keys = {(lid if linked and lid in lib else "+" + r["uid"]) for r in members for linked, lid in [link(model, r, name)]}
        names = sorted(r["name"] for r in members)
        if ls not in pub:
            out.append(dict(kind="new", name=ls, old=[], new=names))
        elif keys != set(ids(pub[ls])):
            out.append(dict(kind="changed", name=ls, old=sorted(lib[i]["name"] for i in ids(pub[ls]) if i in lib), new=names))
    if full:
        out += [dict(kind="removed", name=ls, old=sorted(lib[i]["name"] for i in ids(p) if i in lib), new=[])
                for ls, p in pub.items() if ls not in here]
    return out


def build(model, base, mapped, valid, take, drop):
    """The render part of a new version: its Light Selects and nothing else. mapped: {uid: id in the rig}"""
    here, by_handle = scene(model.S), _rows(model)
    out = {}
    for ls, p in published(base).items():
        if ls in drop:
            continue
        p = copy.deepcopy(p)
        for v in p["props"].values():
            if isinstance(v, dict) and "light_ids" in v:
                v["light_ids"] = [i for i in v["light_ids"] if i in valid]
        out[ls] = p
    for ls in take:
        d = here[ls]
        got = [mapped[by_handle[h]["uid"]] for h, _n in d["nodes"] if h in by_handle and by_handle[h]["uid"] in mapped]
        got = [i for i in got if i in valid]
        if got:
            p = copy.deepcopy(d["entry"])
            p["enabled"] = True                     # Preview may have it off
            p["props"] = dict(p.get("props") or {}, **{d["prop"]: {"light_ids": got}})
            out[ls] = p
    return {"renderer_class": (base.get("render") or {}).get("renderer_class", ""), "renderer": {}, "passes": list(out.values())}


def missing(model):
    """What the scene lacks of the active rig's Light Selects: [dict(name, entry, prop, new, nodes, names)].
    new: the element isn't in the scene. nodes: the lights to add to it."""
    name = model.active_name()
    rows = {r["rec"]["source"]: r for r in model.primary()[1] if r["here"]} if name else {}
    pins = {int(r["version"]) for r in rows.values() if str(r["version"]).isdigit()}
    if not pins or name.startswith("@local"):
        return []
    version = max(pins)
    model.library(name, version)
    here = scene(model.S)
    out = []
    for ls, p in published(model.publications[name, version]).items():
        prop = next((k for k, v in p["props"].items() if isinstance(v, dict) and "light_ids" in v), None)
        want = [rows[i]["here"]["_node"] for i in ids(p) if i in rows]
        have = {h for h, _n in here[ls]["nodes"]} if ls in here else set()
        add = [n for n in want if int(n.handle) not in have]
        if prop and add:
            out.append(dict(name=ls, entry=p, prop=prop, new=ls not in here, nodes=add, names=sorted(str(n.name) for n in add)))
    return out


def create(S, items):
    """Adds what missing() found. Returns warnings."""
    log = []
    for it in items:
        if it["new"]:
            entry = dict(it["entry"], props={k: v for k, v in it["entry"]["props"].items() if k != it["prop"]})
            S.write_render({RR.PP + it["name"]: entry}, log)
        el = next((e for e in S._elements() if S._element_name(e) == it["name"]), None)
        if el is None:
            log.append(it["name"] + ": could not be created")
            continue
        nodes = list(S._node_list(S._get(el, it["prop"])) or [])
        have = {int(n.handle) for n in nodes}
        nodes += [n for n in it["nodes"] if int(n.handle) not in have]
        arr = S.rt.Array()
        for n in nodes:
            S.rt.append(arr, n)
        S._set(el, it["prop"], arr)
        if len(S._node_list(S._get(el, it["prop"])) or []) != len(nodes):
            log.append(it["name"] + ": check its lights by hand")
    return [x.strip(" !") for x in log]


# ── from one shot to another, by the names of the lights ─────────────────────
CLIP = "studio_light_selects"
FILES = ("filename", "filepath", "outputfile", "outputpath")


def to_text(S):
    """(text for the clipboard, how many) with the Light Selects of the scene and the names of their lights."""
    out = []
    shown = not (S.get_quality() == "preview" and S.get_preview_passes_off())
    for name, d in scene(S).items():
        entry = copy.deepcopy(d["entry"])
        entry["props"] = {k: v for k, v in (entry.get("props") or {}).items()
                          if k != d["prop"] and not any(x in k.lower() for x in FILES)}
        if not shown: entry["enabled"] = True       # Preview has them off, all of them
        out.append(dict(name=name, prop=d["prop"], entry=entry, lights=sorted({str(n.name) for _h, n in d["nodes"]})))
    return json.dumps({CLIP: out}), len(out)


def from_text(text):
    """The copied Light Selects, or [] if the text is something else."""
    try:
        found = json.loads(text)[CLIP]
        return [dict(name=str(x["name"]), prop=str(x["prop"]), entry=dict(x["entry"]), lights=[str(n) for n in x["lights"]]) for x in found]
    except (ValueError, KeyError, TypeError):
        return []


def paste_plan(S, copied):
    """[dict(name, entry, prop, new, nodes, names, missing, gone)] for this scene. nodes: the lights it will list: the
    copied ones that are here by name, and the ones it already had that no copied Light Select mentions."""
    here, named = scene(S), {}
    for n in list(S.rt.objects):
        named.setdefault(str(n.name), []).append(n)
    placed = {n for c in copied for n in c["lights"]}
    elements = {S._element_name(e).casefold() for e in S._elements()}
    out = []
    for c in copied:
        now = here.get(c["name"])
        if now is None and c["name"].casefold() in elements:
            out.append(dict(c, new=False, nodes=[], names=[], missing=c["lights"], gone=[], clash=True)); continue
        old = [n for _h, n in now["nodes"]] if now else []
        nodes = [n for name in c["lights"] for n in named.get(name, []) if S.is_light(n)] + [n for n in old if str(n.name) not in placed]
        names = sorted(str(n.name) for n in nodes)
        out.append(dict(name=c["name"], entry=c["entry"], prop=now["prop"] if now else c["prop"], new=now is None, nodes=nodes, names=names,
                        missing=[n for n in c["lights"] if n not in names], gone=sorted({str(n.name) for n in old} - set(names)), clash=False))
    return out


def paste(S, plan):
    """Leaves the Light Selects as in the plan. One without any of its lights here isn't created. Returns warnings."""
    log = []
    for it in plan:
        if it["clash"]:
            log.append(it["name"] + ": there is another render element with that name"); continue
        if not it["nodes"]:
            continue
        entry = dict(it["entry"], props=dict(it["entry"].get("props") or {}))
        if not it["new"]:                           # on or off stays as this shot has it
            entry["enabled"] = bool(next(S._get(e, "enabled") for e in S._elements() if S._element_name(e) == it["name"]))
        S.write_render({RR.PP + it["name"]: entry}, log)
        el = next((e for e in S._elements() if S._element_name(e) == it["name"]), None)
        if el is None:
            log.append(it["name"] + ": could not be created"); continue
        arr = S.rt.Array()
        for n in it["nodes"]:
            S.rt.append(arr, n)
        S._set(el, it["prop"], arr)
        if {int(n.handle) for n in S._node_list(S._get(el, it["prop"])) or []} != {int(n.handle) for n in it["nodes"]}:
            log.append(it["name"] + ": check its lights by hand")
    return [x.strip(" !") for x in log]
