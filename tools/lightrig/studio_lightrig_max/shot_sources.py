"""Versioned shot lighting. Only lights travel, never render or project settings."""
import copy
import json
import os
import tempfile
from pathlib import Path

from studio_lighting import rig as R

KEY = ""
FREE = "@independent"
FIELD = "lighting_sources"


def state(data):
    result = copy.deepcopy((data or {}).get(FIELD) or {})
    for k,v in (("default",KEY),("by_id",{}),("pins",{}),("frozen",{})):
        result.setdefault(k,v)
    return result


def sources(config):
    return ({config["default"]} | set(config["by_id"].values())) - {KEY,FREE}


def check_cycle(ctx, name, config):
    visiting, done = set(), set()
    def visit(shot, current):
        if shot in visiting:
            raise ValueError("Circular lighting link through "+shot)
        if shot in done:
            return
        visiting.add(shot)
        for parent in sources(current):
            if parent not in ctx["shots"]:
                raise ValueError("Unknown shot "+parent)
            path = R.shot_file(ctx["projects_of"](parent),name)
            data = R.load_shot_setup(path)
            if os.path.exists(path) and data is None:
                raise IOError("Cannot verify lighting links in "+path)
            visit(parent,state(data))
        visiting.remove(shot)
        done.add(shot)
    visit(ctx["shot"],config)


def folder(ctx,name,shot):
    if shot not in ctx["shots"]:
        raise ValueError("Unknown shot "+shot)
    return Path(ctx["root"])/"_shot_sources"/R.safe_name(name)/R.safe_name(shot)


def latest(ctx,name,shot):
    dest = folder(ctx,name,shot)
    if not dest.is_dir():
        return 0
    return max((int(p.stem[1:]) for p in dest.glob("v*.json") if p.stem[1:].isdigit()),default=0)


def available(ctx,name,config):
    return {s:latest(ctx,name,s) for s in sources(config)}


def snapshot(S, rig):
    rows = [r for r in S.read_lights() if not r.get("shot_only") and
            (not r.get("rig") or r["rig"].casefold()==rig["name"].casefold())]
    if any(not r["id"] for r in rows):
        raise ValueError("Save the shot setup before sharing new lights.")
    if not rows:
        raise ValueError("No shareable lights.")
    data = R.new_rig(rig["name"],rows,units=S.units())
    S.record_links(data,rows)
    return data["lights"]


def publish(ctx,rig,lights):
    name,shot = rig["name"],ctx["shot"]
    config = state(rig)
    check_cycle(ctx,name,config)
    dest = folder(ctx,name,shot)
    dest.mkdir(parents=True,exist_ok=True)
    lock = dest/".publishing"
    with lock.open("x"):
        pass
    try:
        version = latest(ctx,name,shot)+1
        path = dest/("v%03d.json"%version)
        data = dict(schema="shot_lights/1",rig=name,shot=shot,version=version,
                    based_on=rig["version"],lights=lights,units=rig.get("units",{}))
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            stage = Path(tmp)/"lights.json"
            stage.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding="utf8")
            os.rename(stage,path)
        return version
    finally:
        lock.unlink()


def load(ctx,name,source,version):
    path = folder(ctx,name,source)/("v%03d.json"%version)
    data = json.loads(path.read_text(encoding="utf8"))
    if (data["schema"],data["rig"],data["shot"],data["version"])!=("shot_lights/1",name,source,version):
        raise ValueError("Wrong lighting snapshot: "+str(path))
    return data["lights"]


def configure(ctx,base,previous,source,ids=None,frozen=None):
    cfg = state(previous)
    if ids is None:
        cfg["default"] = source
        cfg["by_id"].clear()
        cfg["frozen"].clear()
    else:
        for uid in ids:
            if source==cfg["default"]:
                cfg["by_id"].pop(uid,None)
            else:
                cfg["by_id"][uid] = source
    if source==FREE:
        for light in frozen or []:
            if ids is None or light["id"] in ids:
                cfg["frozen"][light["id"]] = light
    if source not in (KEY,FREE):
        version = latest(ctx,base["name"],source)
        if not version:
            raise ValueError("Publish lights for other shots in "+source+" first.")
        # Per-light selection must not silently advance another light from that source.
        if ids is None or source not in cfg["pins"]:
            cfg["pins"][source] = version
    cfg["pins"] = {s:v for s,v in cfg["pins"].items() if s in sources(cfg)}
    check_cycle(ctx,base["name"],cfg)
    new = compose(ctx,base,cfg)
    if ids:
        missing = set(ids)-{l["id"] for l in new["lights"]}
        if missing:
            names = [l["name"] for l in previous["lights"] if l["id"] in missing]
            raise ValueError("No matching light IDs in that source: "+", ".join(names or sorted(missing)))
    return new


def compose(ctx,base,cfg):
    if not base or not ctx:
        return base
    groups = {KEY:base["lights"],FREE:list(cfg["frozen"].values())}
    for source in sorted(sources(cfg)):
        groups[source] = load(ctx,base["name"],source,cfg["pins"][source])
    result = {}
    for source,lights in groups.items():
        for light in lights:
            uid = light["id"]
            if cfg["by_id"].get(uid,cfg["default"])==source:
                result[uid] = light
    return dict(base,lights=list(result.values()),lighting_sources=cfg)


def differences(S,old,new,ids=None):
    """Compare at this frame in the target shot, including a moved parent."""
    prior = {l["id"]:l for l in old["lights"]}
    live = {l["id"]:l for l in S.read_lights() if l.get("id")}
    rows = []
    excluded = set(S.get_excluded(new["name"]))
    for light in new["lights"]:
        uid = light["id"]
        if uid in excluded or (ids is not None and uid not in ids):
            continue
        here = live.get(uid)
        before = S.placed(prior[uid]) if uid in prior else None
        after = S.placed(light)
        if after is None:
            raise ValueError("Missing or ambiguous parent hierarchy for "+light["name"])
        if here is None:
            rows.append((uid,light["name"],"@new",True,False))
            continue
        if here.get("class")!=after.get("class"):
            raise ValueError("Different light types for "+light["name"])
        mine = set(S.placement_keys(prior[uid],here,before)) if before else set(here.get("overrides",[]))
        incoming = set(R.changed_keys(after,before)) if before else set(R.light_values(after))
        for key in S.placement_keys(light,here,after):
            rows.append((uid,light["name"],key,key in incoming,key in mine))
    return rows


def apply(S,rig,rows,take,save=None):
    """Only checked properties are written. Unchecked differences remain local."""
    plan = {}
    for uid,_,key,_,_ in rows:
        plan.setdefault(uid,set()).add(key)
    log = []
    failure = None
    with S.pymxs.undo(True,"Light Rig - Shot lighting"):
        try:
            for light in rig["lights"]:
                uid = light["id"]
                if uid not in plan:
                    continue
                keys = plan[uid]
                source = S.placed(light,log)
                if source is None:
                    raise ValueError("Unable to place "+light["name"])
                if "@new" in keys:
                    if (uid,"@new") not in take:
                        continue
                    if S.node_by_id(uid) is not None:
                        raise ValueError("Scene changed. Refresh first.")
                    node = S.create_light(light,rig["name"],log)
                    if node is None:
                        raise ValueError("Cannot create "+light["name"])
                    values = R.light_values(source)
                    keep = set()
                else:
                    node = S.node_by_id(uid)
                    if node is None:
                        raise ValueError("Scene changed. Refresh first.")
                    values = {k:v for k,v in R.light_values(source).items() if (uid,k) in take}
                    keep = keys-set(values)
                if values:
                    S.write_light(node,values,log)
                    failed = set(S.placement_keys(light,S.read_light(node),source)) & set(values)
                    if failed:
                        raise ValueError(light["name"]+" could not apply "+", ".join(sorted(failed)))
                S.set_overrides(node,list(keep))
                S.set_tag(node,S.UP_RIG,rig["name"])
                S.set_tag(node,S.UP_VER,rig["version"])
            if save is not None:
                save()
        except Exception as exc:
            failure = str(exc)
            raise
    if failure is not None:
        raise RuntimeError(failure)
    return ["Shot lighting · %d applied, %d kept or skipped" % (len(take),len(rows)-len(take))]+log


def remember_local(S,old,new,rows,take):
    """Keep complete local lights before a source switch replaces their values."""
    ids = {uid for uid,_,k,_,local in rows if (uid,k) in take and k!="@new" and
           (local or old.get(FIELD,{}).get("by_id",{}).get(uid,old.get(FIELD,{}).get("default"))==FREE)}
    if not ids:
        return
    live = [l for l in S.read_lights() if l["id"] in ids]
    data = R.new_rig(old["name"],live)
    S.record_links(data,live)
    new[FIELD].setdefault("local_backup",{}).update({l["id"]:l for l in data["lights"]})
