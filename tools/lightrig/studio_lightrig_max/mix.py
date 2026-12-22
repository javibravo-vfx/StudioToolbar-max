"""Light Rig 4. Scene membership is explicit, per instance and independent of publication names."""

import copy
import json
from contextlib import contextmanager, nullcontext

from studio_lighting import rig as R

KEY = "lightrig_mix_v1"
PREFIX = "@mix/"
LOCAL = "Local"


def handle(S, node):
    return str(int(node.handle))


def power_key(light):
    keys = {p.lower(): p for p in light["params"]}
    for key in ("on", "enabled", "lighton"):
        if key in keys:
            return keys[key]
    raise ValueError("Cannot safely mute " + light["name"])


def read(S):
    raw = S._file_prop(KEY, "")
    data = json.loads(raw) if raw else {"schema": 1, "groups": {}}
    if data.get("schema") != 1 or not isinstance(data.get("groups"), dict):
        raise ValueError("Unknown mix format. No changes made.")
    return data


def store(S, data):
    value = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    S._set_file_prop(KEY, value)
    if S._file_prop(KEY, "") != value:
        raise RuntimeError("Could not verify the mix in the scene.")


@contextmanager
def transaction(S, data, label):
    if read(S) != data:
        raise ValueError("The mix changed. Refresh first.")
    work = copy.deepcopy(data)
    hold = S.rt.theHold
    if hold.Holding():
        raise RuntimeError("Finish the current Max operation first.")
    hold.Begin()
    try:
        yield work
        store(S, work)
        hold.Accept("Light Rig - " + label)
    except Exception:
        if hold.Holding():
            hold.Cancel()
        if S._file_prop(KEY, "") != json.dumps(data, ensure_ascii=True, separators=(",", ":")):
            store(S, data)
        raise


class SceneMix:
    def __init__(self, S, root):
        self.S, self.root = S, root
        self.data = read(S)
        self.groups = self.data["groups"]
        self.cache, self.versions, self.publications = {}, {}, {}
        self.rows = {}
        self.live = {}
        for n in S.scene_light_nodes():
            d = S.read_light(n)
            d["_node"] = n
            self.live[handle(S, n)] = d
        self.occupied = {d["name"].casefold() for d in self.live.values()}
        assigned = set()
        self.orphaned = set()
        for gid, g in self.groups.items():
            for uid, rec in g["items"].items():
                h = rec["handle"]
                here = self.live.get(h)
                if here and (here["id"] != uid or here["rig"] != PREFIX + gid):
                    here = None
                if here:
                    assigned.add(h)
                row = dict(
                    uid=uid,
                    gid=gid,
                    rec=rec,
                    rig=g["name"],
                    version=rec["version"],
                    name=here["name"] if here else rec["alias"],
                    here=here,
                    keys=[],
                    update=False,
                )
                self.rows[uid] = row
                try:
                    row["update"] = self.latest(g["name"]) > rec["version"]
                    source = self.source(row)
                    row["source"] = source
                    if here:
                        expected = self.expected(row, source)
                        row["keys"] = S.placement_keys(source, self.logical(row), expected)
                    row["status"] = "Override" if row["keys"] else "OK"
                except Exception as exc:
                    row.update(status="Unavailable", error=str(exc))
                if not here:
                    row["status"] = "Missing"
        for h, here in self.live.items():
            if h in assigned:
                continue
            rig = here["rig"]
            local = not rig or rig.startswith(PREFIX) or here.get("shot_only")
            if rig.startswith(PREFIX) and here["id"] not in self.rows:
                self.orphaned.add(h)
            uid = "#" + h
            self.rows[uid] = dict(
                uid=uid,
                here=here,
                name=here["name"],
                gid=None,
                rig=LOCAL if local else rig,
                version=None if local else here.get("version"),
                keys=here.get("overrides", []),
                update=False,
                status=LOCAL if local else "Classic",
            )

    def latest(self, name):
        if not self.root or R.safe_name(name) != name:
            raise ValueError("Choose the sequence shot in Project.")
        if name not in self.versions:
            last = R.latest(self.root, name)
            if not last:
                raise ValueError("Rig unavailable: " + name)
            self.versions[name] = last[0]
        return self.versions[name]

    def library(self, name, ver):
        if not self.root or R.safe_name(name) != name or not isinstance(ver, int) or ver < 1:
            raise ValueError("Invalid rig reference.")
        if (name, ver) not in self.cache:
            rig = R.load_rig(R.version_path(self.root, name, ver))
            lights = {l["id"]: l for l in rig["lights"]}
            if (
                not lights
                or len(lights) != len(rig["lights"])
                or not all(lights)
                or rig["name"] != name
                or rig["version"] != ver
            ):
                raise ValueError("Invalid publication or duplicate IDs in " + name)
            self.cache[name, ver] = lights
            self.publications[name, ver] = rig
        return self.cache[name, ver]

    def source(self, row, version=None):
        light = self.library(row["rig"], version or row["version"]).get(row["rec"]["source"])
        if not light:
            raise ValueError("Light removed upstream. Keep it or make it local.")
        return light

    def expected(self, row, source):
        target = self.S.placed(source)
        if target is None or (target.get("parent") and self.S._undef(self.S._unique(target["parent"]))):
            raise ValueError("Missing or ambiguous parent for " + source["name"])
        return dict(target, name=row["rec"]["alias"], layer=row["rec"]["layer"])

    def logical(self, row):
        here = row["here"]
        rec = row["rec"]
        if "power" in rec:
            here = dict(here, params=dict(here["params"]))
            here["params"][power_key(here)] = rec["power"]
        return here

    def alias(self, name):
        base = name.strip() or "Light"
        result = base
        i = 1
        while result.casefold() in self.occupied or not self.S._undef(self.S.rt.getNodeByName(result)):
            i += 1
            result = "%s_mix_%02d" % (base, i)
        self.occupied.add(result.casefold())
        return result

    def tag(self, node, gid, uid, ver):
        s = self.S
        for k, v in (
            (s.UP_ID, uid),
            (s.UP_RIG, PREFIX + gid if gid else ""),
            (s.UP_VER, str(ver) if ver else ""),
            (s.UP_OVR, "[]"),
            (s.UP_FROM, ""),
            (s.UP_ONLY, ""),
        ):
            s.set_tag(node, k, v)
            if s.get_tag(node, k) != v:
                raise RuntimeError("Cannot set metadata on " + str(node.name))

    def switch(self, node, key, value):
        s = self.S
        if not s._set(node, key, value) or bool(s._get(node, key)) != bool(value):
            raise RuntimeError("Cannot set power on " + str(node.name))

    def write(self, node, expected, values):
        s = self.S
        log = []
        applied = s.write_light(node, values, log)
        missing = values.keys() - applied
        # Some V-Ray builds expose read-only properties. Only reject a setter
        # failure when the property is actually different after application.
        if missing or log:
            actual = s.read_light(node)
            failed = (set(R.changed_keys(expected, actual)) & set(values)) | (
                missing - R.light_values(actual).keys()
            )
            if failed:
                raise RuntimeError(expected["name"] + " " + ", ".join(sorted(failed) + log[:3]))
        if expected.get("class", "").casefold() == "vraylight":
            for k, v in values.items():
                if k.lower().replace("_", "") in ("multiplier", "normalizecolor", "units"):
                    if not R.same(s._get(node, k), v, tol=1e-6):
                        raise RuntimeError("Power mismatch on " + str(node.name))

    def spawn(self, gid, group, uid, rec):
        s = self.S
        src = self.library(group["name"], rec["version"])[rec["source"]]
        target = self.expected({"rec": rec}, src)
        target["id"] = uid
        log = []
        n = s.create_light(target, PREFIX + gid, log)
        if n is None:
            raise RuntimeError(" ".join(log))
        self.write(n, target, R.light_values(target))
        if (s.read_light(n).get("parent") or None) != (target.get("parent") or None):
            raise ValueError("Could not link " + str(n.name))
        tgt = s._get(n, "target")
        if not s._undef(tgt):
            rec["target_handle"] = handle(s, tgt)
        self.tag(n, gid, uid, rec["version"])
        rec["handle"] = handle(s, n)
        if group["muted"]:
            key = power_key(s.read_light(n))
            rec["power"] = s._get(n, key)
            self.switch(n, key, False)
        return n

    def validate_import(self, name, version, ids):
        lights = self.library(name, version)
        units = self.publications[name, version].get("units")
        current = self.S.units()
        if (
            units
            and current
            and (units["type"] != current["type"] or abs(units["scale"] - current["scale"]) > 1e-6)
        ):
            raise ValueError("Different system units. Check the publication and scene before importing.")
        if not ids or len(set(ids)) != len(ids) or set(ids) - lights.keys():
            raise ValueError("Select unique published lights.")

    def active_name(self):
        if "active" in self.data:
            return self.data["active"]
        names = {r["rig"] for r in self.rows.values() if r["gid"] or r["status"] == "Classic"}
        return next(iter(names)) if len(names) == 1 and len(self.groups) <= 1 else ""

    def activate(self, name):
        """Swap whole light sets without rebuilding live overrides, targets or controllers."""
        current = self.active_name()
        if current == name:
            return
        s = self.S
        nodes = {handle(s, n): n for n in s.all_light_nodes()}
        previous = self.data.get("parked", {}).get(name)
        if previous is None:
            version = self.latest(name)
            ids = list(self.library(name, version))
            self.validate_import(name, version, ids)
        if set(self.live) != {h for h, n in nodes.items() if not s.is_parked(n)}:
            raise ValueError("Lights changed. Refresh before switching.")
        self.occupied.update(str(n.name).casefold() for n in nodes.values())
        # Instanced lights can share a controller. Snapshot every switch and target
        # before the first write. Only node identity must be stable here. Current
        # shading, transforms and intensity stay on the actual scene nodes.
        snapshot = dict(groups=self.groups, nodes={})
        targets = set()
        for row in self.rows.values():
            if not row["here"]:
                continue
            here = row["here"]
            h = handle(s, here["_node"])
            n = nodes.get(h)
            if (
                n is None
                or not s.rt.isValidNode(n)
                or s.get_tag(n, s.UP_ID) != here["id"]
                or s.get_tag(n, s.UP_RIG) != here["rig"]
                or str(s.rt.classOf(n)) != here["class"]
            ):
                raise ValueError(f"{row['name']}: light identity changed. Refresh before switching.")
            key = power_key(here)
            state = s._get(n, key)
            if s._undef(state):
                raise ValueError(f"{n.name}: cannot read {key}.")
            if hasattr(s.rt, "getPropertyController"):
                ctrl = s.rt.getPropertyController(n, s.rt.Name(key))
                if not s._undef(ctrl) and getattr(ctrl, "isAnimated", False):
                    raise ValueError(
                        "Animated on/off switch on " + str(n.name) + ". Switch rigs in a separate scene."
                    )
            info = dict(key=key, on=bool(state), hidden=bool(n.isNodeHidden), token=s.new_id())
            snapshot["nodes"][h] = info
            target = s._get(n, "target")
            if not s._undef(target) and handle(s, target) not in targets:
                info["target"] = [handle(s, target), bool(target.isNodeHidden)]
                targets.add(handle(s, target))
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Switch lighting") as data,
        ):
            parked = data.setdefault("parked", {})
            if current in parked:
                raise ValueError("Ambiguous active rig.")
            for h, info in snapshot["nodes"].items():
                n = nodes[h]
                key = info["key"]
                if "target" in info:
                    s._get(n, "target").isNodeHidden = True
                s.set_tag(n, s.PARK, h + "/" + info["token"])
                if not s.is_parked(n):
                    raise ValueError("Cannot mark " + str(n.name))
                self.switch(n, key, False)
                n.isNodeHidden = True
            if self.live or self.groups:
                parked[current] = snapshot
            data["active"] = name
            data["groups"] = {}
            if previous is not None:
                restored = parked.pop(name)
                data["groups"] = restored["groups"]
                for h, info in restored["nodes"].items():
                    n = nodes.get(h)
                    if n is None or s.get_tag(n, s.PARK) != h + "/" + info["token"]:
                        raise ValueError(
                            "A hidden light was deleted or replaced. Undo that edit before switching."
                        )
                    self.switch(n, info["key"], info["on"])
                    n.isNodeHidden = info["hidden"]
                    if "target" in info:
                        t = s._get(n, "target")
                        if s._undef(t) or handle(s, t) != info["target"][0]:
                            raise ValueError("A parked target changed.")
                        t.isNodeHidden = info["target"][1]
                    s.set_tag(n, s.PARK, "")
                    if s.is_parked(n):
                        raise ValueError("Cannot restore " + str(n.name))
                for h, info in restored["nodes"].items():
                    if bool(s._get(nodes[h], info["key"])) != info["on"]:
                        raise ValueError(f"{nodes[h].name}: could not restore the saved power state.")
            else:
                self.insert(data, name, version, ids, False)
            for entry in parked.values():
                for h, info in entry["nodes"].items():
                    if h in nodes and s._get(nodes[h], info["key"]):
                        raise ValueError("Linked power controls prevent an isolated switch.")

    def import_lights(self, name, version, ids, muted=False):
        self.validate_import(name, version, ids)
        with transaction(self.S, self.data, "Import rig") as data:
            if "active" not in data and not self.groups and not self.rows:
                data["active"] = self.active_name() or name
            return self.insert(data, name, version, ids, muted)

    def insert(self, data, name, version, ids, muted):
        lights = self.library(name, version)
        gid = self.S.new_id()
        group = dict(name=name, items={}, muted=muted)
        data["groups"][gid] = group
        for lid in ids:
            src = lights[lid]
            uid = self.S.new_id()
            rec = dict(
                source=lid,
                version=version,
                alias=self.alias(src["name"]),
                layer=src.get("layer") or "LGT_" + name,
            )
            group["items"][uid] = rec
            self.spawn(gid, group, uid, rec)
        return gid

    def assert_live(self, row):
        s = self.S
        n = row["here"]["_node"]
        if not s.rt.isValidNode(n) or s.read_light(n) != {
            k: v for k, v in row["here"].items() if k != "_node"
        }:
            raise ValueError("Light changed. Refresh before continuing.")
        return n

    def mute(self, gid):
        with transaction(self.S, self.data, "Toggle rig") as data:
            group = data["groups"][gid]
            group["muted"] = not group["muted"]
            for uid, rec in group["items"].items():
                row = self.rows[uid]
                if not row["here"]:
                    rec.pop("power", None)
                    continue
                node = self.assert_live(row)
                key = power_key(row["here"])
                if group["muted"]:
                    rec["power"] = row["here"]["params"][key]
                    self.switch(node, key, False)
                else:
                    self.switch(node, key, rec.pop("power"))

    def review(self, row, action):
        if not row.get("source") or not row["here"] or row.get("error"):
            raise ValueError(row.get("error", "Select available linked lights."))
        version = self.latest(row["rig"]) if action == "update" else row["version"]
        source = self.source(row, version)
        if row["here"]["class"] != source["class"]:
            raise ValueError("Incompatible light class.")
        if action == "root":
            if not source.get("parent_chain"):
                raise ValueError("No published parent hierarchy for " + source["name"])
            source = self.S.placed(source, root=True)
            if source is None:
                raise ValueError("No matching parent for " + row["name"])
            source = dict(source, parent_chain=[])
        target = self.expected(row, source)
        vals = R.light_values(target)
        colors = {
            k
            for k in source["params"]
            if any(w in k.lower() for w in ("color", "colour", "temperature", "kelvin"))
            and k.lower().replace("_", "") != "normalizecolor"
        }
        if action == "update":
            keys = set(self.S.placement_keys(source, self.logical(row), target))
            if row["version"] == version:
                keys = set()
        elif action == "all":
            keys = set(vals)
        elif action == "color":
            keys = colors
        else:
            keys = self.S._light_keys(source, action)
            if action == "properties":
                keys = keys - colors
            if action == "intensity":
                keys = keys | {k for k in vals if k.lower().replace("_", "") in ("normalizecolor", "units")}
        return version, target, {k: v for k, v in vals.items() if k in keys}

    def apply(self, rows, action, take=None):
        with transaction(self.S, self.data, "Update lights") as data:
            for row in rows:
                node = self.assert_live(row)
                version, target, values = self.review(row, action)
                uid = row["uid"]
                if action == "update" and take is None:
                    values = {k: v for k, v in values.items() if k not in row["keys"]}
                if take is not None:
                    values = {k: v for k, v in values.items() if (uid, k) in take}
                rec = data["groups"][row["gid"]]["items"][uid]
                if "power" in rec:
                    key = power_key(row["here"])
                    if key in values:
                        rec["power"] = values.pop(key)
                if values:
                    self.write(node, target, values)
                    failed = set(
                        self.S.placement_keys(
                            target if action == "root" else self.source(row, version),
                            self.S.read_light(node),
                            target,
                        )
                    ) & set(values)
                    if failed:
                        raise ValueError(row["name"] + ": could not verify " + ", ".join(sorted(failed)))
                rec["version"] = version
                self.tag(node, row["gid"], uid, version)

    def repair(self, rows):
        with transaction(self.S, self.data, "Restore missing lights") as data:
            if read(self.S) != self.data:
                raise ValueError("Refresh first.")
            existing = {self.S.get_tag(n, self.S.UP_ID) for n in self.S.scene_light_nodes()}
            for row in rows:
                if row["here"] or row["uid"] in existing:
                    raise ValueError("ID in use. Inspect copies before restoring.")
                group = data["groups"][row["gid"]]
                rec = group["items"][row["uid"]]
                rec["alias"] = self.alias(rec["alias"])
                self.spawn(row["gid"], group, row["uid"], rec)

    def detach(self, rows, action, link=None):
        s = self.S
        with transaction(s, self.data, action) as data:
            groups = data["groups"]
            if link:
                name, version, lid = link
                src = self.library(name, version)[lid]
                new_gid = s.new_id()
                groups[new_gid] = dict(name=name, muted=False, items={})
            for row in rows:
                gid, uid = row["gid"], row["uid"]
                rec = groups[gid]["items"].pop(uid) if gid else {}
                if gid and not groups[gid]["items"]:
                    del groups[gid]
                if not row["here"]:
                    if action != "remove":
                        raise ValueError("Restore missing light first.")
                    continue
                n = self.assert_live(row)
                if action == "remove":
                    if list(n.children):
                        raise ValueError("Unlink children before removing " + row["name"])
                    target = s._get(n, "target")
                    owned = (
                        not s._undef(target)
                        and rec.get("target_handle") == handle(s, target)
                        and not list(target.children)
                        and not any(
                            s._get(other, "target") == target
                            for other in s.scene_light_nodes()
                            if other != n
                        )
                    )
                    s.rt.delete(n)
                    if owned and s.rt.isValidNode(target):
                        s.rt.delete(target)
                    continue
                if "power" in rec:
                    self.switch(n, power_key(row["here"]), rec["power"])
                if link:
                    if row["here"]["class"] != src["class"]:
                        raise ValueError("Different light class.")
                    new_uid = s.new_id()
                    groups[new_gid]["items"][new_uid] = dict(
                        source=lid,
                        version=version,
                        alias=row["name"],
                        layer=row["here"]["layer"],
                        handle=handle(s, n),
                    )
                    if "target_handle" in rec:
                        groups[new_gid]["items"][new_uid]["target_handle"] = rec["target_handle"]
                    self.tag(n, new_gid, new_uid, version)
                else:
                    self.tag(n, None, s.new_id(), None)

    def duplicate(self, rows):
        s = self.S
        with transaction(s, self.data, "Duplicate as local"):
            for row in rows:
                n = self.assert_live(row)
                dup = s.rt.copy(n)
                tgt = s._get(n, "target")
                if not s._undef(tgt) and s._get(dup, "target") == tgt:
                    dup.target = s.rt.copy(tgt)
                dup.name = self.alias(str(n.name))
                self.tag(dup, None, s.new_id(), None)
                if not s._undef(s._get(dup, "target")):
                    dup.target.name = dup.name + ".Target"
                if row["gid"] and "power" in row["rec"]:
                    self.switch(dup, power_key(row["here"]), row["rec"]["power"])

    def adopt(self, rows, shot):
        """Opt in to the mixer. Never steal the key shot's publication identities."""
        s = self.S
        if not rows or any(r["status"] != "Classic" for r in rows) or len({r["rig"] for r in rows}) != 1:
            raise ValueError("Select lights from one classic rig.")
        name = rows[0]["rig"]
        self.latest(name)
        old = set(s.get_excluded(name))
        picked = set()
        gid = s.new_id()
        for row in rows:
            here = row["here"]
            uid = here["id"]
            if not uid or sum(d["id"] == uid for d in self.live.values()) != 1:
                raise ValueError("Duplicate or missing light ID. Use Relink first.")
            ver = int(row["version"])
            src = self.library(name, ver).get(uid)
            if not src or src["class"] != here["class"]:
                raise ValueError("Cannot identify " + row["name"] + " in the pinned publication.")
            pub = self.publications[name, ver]
            if (pub.get("source") or {}).get("shot") != shot:
                picked.add(uid)
        try:
            with transaction(s, self.data, "Use in mixer") as data:
                group = dict(name=name, muted=False, items={})
                data["groups"][gid] = group
                for row in rows:
                    n = self.assert_live(row)
                    here = row["here"]
                    uid = s.new_id() if here["id"] in picked else here["id"]
                    ver = int(row["version"])
                    group["items"][uid] = dict(
                        source=here["id"],
                        version=ver,
                        handle=handle(s, n),
                        alias=here["name"],
                        layer=here["layer"],
                    )
                    self.tag(n, gid, uid, ver)
                if picked:
                    s.set_excluded(name, list(old | picked))
                if set(s.get_excluded(name)) != old | picked:
                    raise RuntimeError("Could not retire the classic links.")
        except Exception:
            s.set_excluded(name, list(old))
            raise
        return gid

    def publication(self, name, rows, shot, render=None, full=False):
        version = self.latest(name)
        old = self.library(name, version)
        base = self.publications[name, version]
        units = base.get("units")
        if units and units != self.S.units():
            raise ValueError("Check system units before publishing.")
        mapped = {}
        picked = []
        used = set()
        for row in rows:
            if not row["here"]:
                raise ValueError("Restore or remove missing entries before publishing.")
            self.assert_live(row)
            if row["gid"] and self.groups[row["gid"]]["muted"]:
                raise ValueError("Unmute the instance before publishing.")
            value = dict(row["here"])
            linked = row["rig"] == name and (row["gid"] or row["status"] == "Classic")
            lid = (row["rec"]["source"] if row["gid"] else value["id"]) if linked else value["id"]
            if linked and int(row["version"] or 0) != version:
                prior = self.library(name, int(row["version"] or 0)).get(lid)
                if not prior or prior != old.get(lid):
                    raise ValueError("Update " + row["name"] + " before publishing to " + name)
            if not linked and lid in old and row["gid"]:
                raise ValueError(
                    "This light already has a counterpart in the destination. Save a new rig or relink it."
                )
            if not linked and (not lid or lid in old):
                lid = self.S.new_id()
            if not lid or lid in used:
                raise ValueError(
                    "Multiple lights refer to the same source. Publish one instance or save a new rig."
                )
            if linked and lid not in old:
                raise ValueError("Missing source for " + value["name"])
            used.add(lid)
            mapped[row["uid"]] = lid
            if linked and row["gid"] and value["name"] == row["rec"]["alias"]:
                value["name"] = old[lid]["name"]
            picked.append(dict(value, id=lid))
        new = R.rig_with_lights(base, picked)
        if full:
            if not picked:
                raise ValueError("Cannot publish an empty rig.")
            new["lights"] = [R.strip_light(d) for d in picked]
        if len({d["name"].casefold() for d in new["lights"]}) != len(new["lights"]):
            raise ValueError("Rename duplicate lights before publishing.")
        self.S.record_links(new, picked)
        new["source"] = dict(new.get("source") or {}, piece_from=shot)
        new["note"] = "From " + shot
        if render is not None:
            new["render"] = copy.deepcopy(render)
        valid = {d["id"] for d in new["lights"]}
        lookup = {}
        for r in self.rows.values():
            if r["here"] and r["here"]["id"]:
                dest = mapped.get(r["uid"])
                if not dest and r["gid"] and r["rig"] == name:
                    dest = r["rec"]["source"]
                if dest:
                    lookup[r["here"]["id"]] = dest
        for entry in (new.get("render") or {}).get("passes", []):
            link = (entry.get("props") or {}).get("lights") or {}
            if isinstance(link, dict) and link.get("light_ids"):
                ids = [lookup.get(i, i) for i in link["light_ids"]]
                if not set(ids) <= valid:
                    raise ValueError("Check Light Select membership: " + entry["name"])
                link["light_ids"] = ids
        return new, mapped

    def commit_publication(self, new, mapped):
        name = new["name"]
        if R.latest(self.root, name)[0] != new["version"]:
            raise ValueError("A new version appeared. Refresh before publishing.")
        s = self.S
        with transaction(s, self.data, "Publish lights") as data:
            if {handle(s, n) for n in s.scene_light_nodes()} != set(self.live):
                raise ValueError("Lights changed. Refresh before publishing.")
            version = new["version"] + 1
            for uid, lid in mapped.items():
                r = self.rows[uid]
                n = self.assert_live(r)
                if r["gid"]:
                    if r["rig"] == name:
                        data["groups"][r["gid"]]["items"][uid]["version"] = version
                        self.tag(n, r["gid"], uid, version)
                elif r["status"] == LOCAL or r["rig"] == name:
                    s.set_tag(n, s.UP_ID, lid)
                    s.set_tag(n, s.UP_ONLY, "")
                    s.set_tag(n, s.UP_FROM, "")
                    s.tag_published(n, name, version)
            store(s, data)
            return R.save_rig(self.root, new)
