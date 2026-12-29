"""Light Rig 4. Scene membership is explicit, per instance and independent of publication names."""

import copy
import json
from contextlib import contextmanager, nullcontext

from studio_lighting import rig as R

from . import changes, selects, versions

versions.install(R)        # retired versions are out of every list and every "latest"

KEY = "lightrig_mix_v1"
PREFIX = "@mix/"
LOCAL = "Local"


def handle(S, node):
    return str(int(node.handle))


def rig_layer(name):
    return "LGT_" + R.safe_name(name)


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
                    row["unlinked"] = self.unlinked(source)
                    if here:
                        expected = self.expected(row, source)
                        row["keys"] = S.placement_keys(source, self.logical(row), expected)
                    row["status"] = "Override" if row["keys"] else "OK"
                except Exception as exc:
                    row.update(status="Unavailable", error=str(exc))
                if not here:
                    row["status"] = "Missing"
        seen_links = set()
        for h, here in self.live.items():
            if h in assigned:
                continue
            rig = here["rig"]
            local = not rig or rig.startswith(PREFIX) or here.get("shot_only")
            if not local:
                link = (rig, here["id"])
                if not here["id"] or link in seen_links:
                    local = True
                seen_links.add(link)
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

            if not local:
                row = self.rows[uid]
                row["rec"] = dict(source=here["id"], alias=here["name"], handle=h, layer=rig_layer(rig))
                try:
                    row["version"] = int(row["version"])
                    row["update"] = self.latest(rig) > row["version"]
                    source = self.source(row)
                    if source["class"] != here["class"]:
                        raise ValueError("Incompatible class. Relink this light.")
                    row["source"] = source
                    row["rec"]["alias"] = source["name"]
                    row["keys"] = S.placement_keys(source, here, self.expected(row, source))
                except Exception as exc:
                    row.update(error=str(exc), update=False)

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
        return self.bound_source(row["rec"], light)

    def unlinked(self, source):
        """Name of the object a light of the rig is linked to when it isn't in this scene (or there are several with
        that name), nor any of the ones above it. Another shot can have the car done another way: the light comes in
        anyway, without a parent."""
        s = self.S
        name = source.get("parent") or next((a["name"] for a in source.get("parent_chain") or []), None)
        if not name:
            return None
        target = s.placed(source)
        lost = target is None or (target.get("parent") and s._undef(s._unique(target["parent"])))
        return name if lost else None

    def expected(self, row, source):
        if self.unlinked(source):
            # New: where it was published, loose. Already here: where this shot has it, since the published place
            # belongs to an object of another shot.
            target = dict(source, parent=None, parent_chain=[])
            here = row.get("here")
            if here:
                target.update({k: here.get(k) for k in changes.GEOMETRY})
        else:
            target = self.S.placed(source)
        layer = rig_layer(row["rig"]) if row.get("rig") else row["rec"]["layer"]
        return dict(target, name=row["rec"]["alias"], layer=layer)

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
        rec["layer"] = rig_layer(group["name"])
        target = self.expected({"rec": rec}, self.bound_source(rec, src))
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

    def park_info(self, n, key, state, targets=None):
        s = self.S
        targets = set() if targets is None else targets
        if s._undef(state):
            raise ValueError(f"{n.name}: cannot read {key}.")
        if hasattr(s.rt, "getPropertyController"):
            ctrl = s.rt.getPropertyController(n, s.rt.Name(key))
            if not s._undef(ctrl) and getattr(ctrl, "isAnimated", False):
                raise ValueError(
                    "Animated on/off switch on " + str(n.name) + ". Switch rigs in a separate scene."
                )
        info = dict(key=key, on=bool(state), hidden=bool(n.isNodeHidden), token=s.new_id())
        target = s._get(n, "target")
        if not s._undef(target) and handle(s, target) not in targets:
            info["target"] = [handle(s, target), bool(target.isNodeHidden)]
            targets.add(handle(s, target))
        return info

    def hide_node(self, n, h, info):
        s = self.S
        key = info["key"]
        if "target" in info:
            s._get(n, "target").isNodeHidden = True
        s.set_tag(n, s.PARK, h + "/" + info["token"])
        if not s.is_parked(n):
            raise ValueError("Cannot mark " + str(n.name))
        self.switch(n, key, False)
        n.isNodeHidden = True

    def next_setup(self):
        parked = self.data.get("parked", {})
        return next(
            (
                name
                for name in reversed(parked)
                if name and not name.startswith("@local") and parked[name].get("nodes")
            ),
            None,
        )

    def copy_plan(self, rows, name):
        s = self.S
        if not rows or name == self.active_name():
            raise ValueError("Select lights and a different destination.")
        parked = self.data.get("parked", {}).get(name)
        version = None
        occupied = {str(n.name).strip().casefold() for n in s.all_light_nodes()}
        if parked is None:
            version = self.latest(name)
            lights = self.library(name, version)
            self.validate_import(name, version, list(lights))
            for light in lights.values():
                occupied.add(light["name"].strip().casefold())
        else:
            for g in parked["groups"].values():
                for r in g["items"].values():
                    occupied.add(r["alias"].strip().casefold())

        def reserve(base):
            base = base.strip() or "Light"
            result = base
            index = 1
            while any(
                label.casefold() in occupied or not s._undef(s.rt.getNodeByName(label))
                for label in (result, result + ".Target")
            ):
                result = f"{base}_copy_{index:02d}"
                index += 1
            occupied.update([result.casefold(), (result + ".Target").casefold()])
            return result

        return version, [reserve(r["name"]) for r in rows]

    def copy_to_rig(self, rows, name, plan):
        s = self.S
        version, names = plan
        if self.copy_plan(rows, name) != plan or (version and R.latest(self.root, name)[0] != version):
            raise ValueError("Destination changed. Review the copy again.")
        originals = [self.check_identity(r) for r in rows]
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Copy lights to rig") as data,
        ):
            parked = data.setdefault("parked", {})
            dest = parked.setdefault(name, dict(nodes={}, groups={}))
            pending = []
            if version:
                # Preloading a copy destination is not a user activation. Prefer
                # already visited rigs when Clear chooses where to return.
                data["parked"] = {name: dest, **parked}
                self.occupied.update(n.casefold() for n in names)
                gid = self.insert(dest, name, version, list(self.library(name, version)), False)
                newly = {r["handle"] for r in dest["groups"][gid]["items"].values()}
                pending = [(n, None) for n in s.all_light_nodes() if handle(s, n) in newly]
                if len(pending) != len(newly):
                    raise ValueError("Could not load all destination lights.")
            copies = {}
            for row, node, alias in zip(rows, originals, names):
                dup = s.rt.copy(node)
                copies[handle(s, node)] = dup
                target = s._get(node, "target")
                if not s._undef(target) and (
                    s._undef(s._get(dup, "target")) or s._get(dup, "target") == target
                ):
                    dup.target = s.rt.copy(target)
                dup.name = alias
                if str(dup.name) != alias:
                    raise ValueError("Cannot assign name " + alias)
                if not s._undef(s._get(dup, "target")):
                    dup.target.name = alias + ".Target"
                self.tag(dup, None, s.new_id(), None)
                s.move_to_layer(dup, rig_layer(name))
                pending.append((dup, self.logical(row) if row["gid"] else row["here"]))
            for src in originals:
                dup = copies[handle(s, src)]
                for original, clone in [(src, dup), (s._get(src, "target"), s._get(dup, "target"))]:
                    if s._undef(original) or s._undef(clone):
                        continue
                    parent = original.parent
                    if not s._undef(parent) and handle(s, parent) in copies:
                        clone.parent = copies[handle(s, parent)]
                    elif not s._undef(parent) and s.is_light(parent):
                        while not s._undef(parent) and s.is_light(parent):
                            parent = parent.parent
                        clone.parent = parent
                    elif not s._undef(parent):
                        clone.parent = parent
            for node, source in pending:
                h = handle(s, node)
                key = power_key(s.read_light(node))
                state = source["params"][key] if source else s._get(node, key)
                info = self.park_info(node, key, state)
                dest["nodes"][h] = info
                self.hide_node(node, h, info)
            for row, node in zip(rows, originals):
                key = power_key(row["here"])
                if bool(s._get(node, key)) != bool(row["here"]["params"][key]):
                    raise ValueError("Copy shares its power control with " + row["name"])
        return names

    def activate(self, name, clearing=False):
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
        snapshot = dict(groups={} if clearing else self.groups, nodes={})
        targets = set()
        for row in self.rows.values():
            if not row["here"] or (clearing and row["status"] != LOCAL):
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
            snapshot["nodes"][h] = self.park_info(n, key, state, targets)
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Clear rig from scene" if clearing else "Switch lighting") as data,
        ):
            parked = data.setdefault("parked", {})
            if current in parked:
                raise ValueError("Ambiguous active rig.")
            if clearing:
                self.delete_rows(self.managed())
                current = ""
                while current in parked:
                    current = "@local" if not current else current + "_"
            else:
                for row in self.managed():
                    if row["here"]:
                        s.move_to_layer(row["here"]["_node"], rig_layer(row["rig"]))
            for h, info in snapshot["nodes"].items():
                n = nodes[h]
                self.hide_node(n, h, info)
            if snapshot["nodes"] or snapshot["groups"]:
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
                    tag = s.get_tag(n, s.UP_RIG)
                    origin = (
                        data["groups"].get(tag[len(PREFIX) :], {}).get("name")
                        if tag.startswith(PREFIX)
                        else tag
                    )
                    if origin and not s.get_tag(n, s.UP_ONLY):
                        s.move_to_layer(n, rig_layer(origin))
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
            if (
                (data.get("active", "").startswith("@local") or "active" not in data)
                and not self.groups
                and not self.managed()
                and name not in data.get("parked", {})
            ):
                data["active"] = name
            return self.insert(data, name, version, ids, muted)

    def insert(self, data, name, version, ids, muted, gid=None, old=None):
        lights = self.library(name, version)
        gid = gid or self.S.new_id()
        group = dict(name=name, items={}, muted=muted)
        data["groups"][gid] = group
        for lid in self.ordered(lights, ids):
            src = lights[lid]
            prior = (old or {}).get(lid)
            uid = (prior["uid"] if prior["gid"] else lid) if prior else self.S.new_id()
            rec = dict(
                source=lid,
                version=version,
                alias=self.alias(src["name"]),
                layer=rig_layer(name),
            )
            group["items"][uid] = rec
        self.bind_parents(group, lights)
        for uid, rec in group["items"].items():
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

    def check_identity(self, row):
        # A restore intentionally discards current values. Guard identity without
        # comparing evaluated transforms, shared controllers or live texture data.
        s = self.S
        here = row["here"]
        n = here["_node"]
        if (
            not s.rt.isValidNode(n)
            or s.is_parked(n)
            or s.get_tag(n, s.UP_ID) != here["id"]
            or s.get_tag(n, s.UP_RIG) != here["rig"]
            or s.get_tag(n, s.UP_VER) != here["version"]
            or str(s.rt.classOf(n)) != here["class"]
        ):
            raise ValueError("Light identity changed. Refresh before continuing: " + row["name"])
        return n

    def managed(self):
        return [r for r in self.rows.values() if r["gid"] or r["status"] == "Classic"]

    def delete_rows(self, rows):
        """Check the entire set before editing. Never cascade into a different setup."""
        s = self.S
        lights = {handle(s, r["here"]["_node"]): self.check_identity(r) for r in rows if r["here"]}
        if not lights:
            return
        doomed = dict(lights)
        shared = set()
        for n in s.all_light_nodes():
            target = s._get(n, "target")
            if handle(s, n) not in lights and not s._undef(target):
                shared.add(handle(s, target))
        for r in rows:
            if not r["here"]:
                continue
            target = s._get(r["here"]["_node"], "target")
            if s._undef(target):
                continue
            h = handle(s, target)
            if h in shared:
                raise ValueError("Shared target on " + r["name"] + ". Give it a separate target first.")
            if (
                r.get("rec", {}).get("target_handle") == h
                or str(getattr(target, "name", "")).casefold() == (r["name"] + ".Target").casefold()
            ):
                doomed[h] = target
        order = []
        visited = set()

        def visit(h):
            if h in visited:
                return
            visited.add(h)
            node = doomed[h]
            for child in list(node.children):
                ch = handle(s, child)
                if ch in doomed:
                    visit(ch)
                    continue
                # Keep unrelated geometry and parked lights under the nearest surviving ancestor.
                ancestor = node.parent
                while not s._undef(ancestor) and handle(s, ancestor) in doomed:
                    ancestor = ancestor.parent
                world = s._matrix(child.transform)
                child.parent = ancestor
                if not s._near(world, s._matrix(child.transform)):
                    raise ValueError("Could not preserve world transform of " + str(child.name))
            order.append(h)

        for h in doomed:
            visit(h)
        # Max may delete a light's target automatically.
        for h in order:
            n = doomed[h]
            if s.rt.isValidNode(n):
                s.rt.delete(n)

    def cleanup_layers(self, names):
        mgr = getattr(self.S.rt, "LayerManager", None)
        warnings = []
        if mgr is None:
            return warnings
        for name in names:
            try:
                layer = mgr.getLayerFromName(name)
                if self.S._undef(layer) or layer.getNumNodes() or layer.getNumChildren():
                    continue
                active = str(mgr.current.name).casefold() == name.casefold()
                if active:
                    mgr.getLayer(0).current = True
                if not mgr.deleteLayerByName(name):
                    if active:
                        layer.current = True
                    warnings.append("Could not remove empty layer " + name)
            except Exception as exc:
                warnings.append(f"{name}: {exc}")
        return warnings

    def clear_active(self):
        """Discard only the visible setup's managed lights. Parked setups are independent."""
        next_name = self.next_setup()
        if next_name:
            layers = {rig_layer(r["rig"]) for r in self.managed()}
            self.activate(next_name, clearing=True)
            return self.cleanup_layers(layers)
        with transaction(self.S, self.data, "Clear rig from scene") as data:
            rows = self.managed()
            layers = {rig_layer(r["rig"]) for r in rows}
            self.delete_rows(rows)
            data["groups"] = {}
            data.pop("active", None)
            if "" in data.get("parked", {}):
                key = "@local"
                while key in data["parked"]:
                    key += "_"
                data["active"] = key

        return self.cleanup_layers(layers)

    def primary(self):
        """(group or None, rows) of the active rig. The rig can be split between lights that were already in the
        scene (Classic) and instances: the parts that hold different lights are one rig. A part that repeats
        lights is a second copy, made on purpose, and stays out."""
        name = self.active_name()
        rows = [r for r in self.managed() if r["rig"] == name]
        gid = next((r["gid"] for r in rows if r["gid"]), None)
        if any(not r["gid"] for r in rows):
            gid = None
        main = [r for r in rows if r["gid"] == gid]
        have = {r["rec"]["source"] for r in main}
        for other in dict.fromkeys(r["gid"] for r in rows if r["gid"] != gid):
            part = [r for r in rows if r["gid"] == other]
            lights = {r["rec"]["source"] for r in part}
            if main and not lights & have and not self.groups[other]["muted"]:
                main += part
                have |= lights
        return gid, main

    @staticmethod
    def merge_groups(data, rows, gid):
        """The other instances of rows become part of the active one."""
        for other in {r["gid"] for r in rows if r["gid"]} - {gid}:
            del data["groups"][other]

    def replace_version(self, version, keep_lights=(), keep_edits=()):
        """Reload only the active instance. No second version or parked copy is created.
        keep_lights: ids of lights the new version doesn't have that stay in the scene as Local.
        keep_edits: ids of lights whose changes are put back on the new version, as overrides.
        Returns warnings about the Light Selects."""
        s = self.S
        name = self.active_name()
        lights = self.library(name, version)
        self.validate_import(name, version, list(lights))
        gid, rows = self.primary()
        old = {r["rec"]["source"]: r for r in rows}
        if len(old) != len(rows):
            raise ValueError("Resolve duplicate source IDs first.")
        edits = {}
        for lid in keep_edits:
            row = old.get(lid)
            if row and row["here"] and lid in lights and row["here"]["class"] == lights[lid]["class"]:
                values = R.light_values(self.logical(row))
                edits[lid] = {k: values[k] for k in row["keys"] if k in values and k not in (R.NAME, R.LAYER)}
        for lid, row in old.items():
            if (row["here"] and lid in lights and row["here"]["class"] == lights[lid]["class"]
                    and self.unlinked(self.bound_source(row["rec"], lights[lid]))):
                # its parent isn't in this scene: it stays where this shot has it
                values = R.light_values(row["here"])
                edits.setdefault(lid, {}).update({k: values[k] for k in changes.GEOMETRY if k in values})
        lists = s.light_lists()
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Switch rig version") as data,
        ):
            stay = [old[lid] for lid in keep_lights if lid in old and lid not in lights and old[lid]["here"]]
            self.make_local(stay)
            held = {r["uid"] for r in stay}
            self.delete_rows([r for r in rows if r["uid"] not in held])
            self.merge_groups(data, rows, gid)
            self.occupied = {str(n.name).casefold() for n in s.all_light_nodes()}
            data["active"] = name
            gid = self.insert(data, name, version, list(lights), False, gid, old)
            nodes = {handle(s, n): n for n in s.all_light_nodes()}
            fresh = {rec["source"]: nodes[rec["handle"]] for rec in data["groups"][gid]["items"].values()}
            for lid, values in edits.items():
                if values:
                    here = s.read_light(fresh[lid])
                    target = dict(here, params=dict(here["params"]))
                    for k, v in values.items():
                        if k in changes.GEOMETRY:
                            target[k] = v
                        else:
                            target["params"][k] = v
                    self.write(fresh[lid], target, values)
            swap = {int(r["rec"]["handle"]): fresh[lid] for lid, r in old.items() if lid in fresh}
            return s.relink_lists(lists, swap)

    def make_local(self, rows):
        s = self.S
        for row in rows:
            n = self.check_identity(row)
            if "power" in row["rec"]:
                self.switch(n, power_key(row["here"]), row["rec"]["power"])
            self.tag(n, None, s.new_id(), None)

    def take_updates(self, rows, take, new_ids=(), gone=()):
        """One step for a whole review: the chosen values, the lights the rig got, and the ones it lost."""
        s = self.S
        lists = s.light_lists()
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Update lights") as data,
        ):
            for row in rows:
                self.apply_row(data, row, "update", take)
            if gone:
                self.delete_rows(gone)
                for row in gone:
                    if row["gid"]:
                        data["groups"][row["gid"]]["items"].pop(row["uid"])
                        if not data["groups"][row["gid"]]["items"]:
                            del data["groups"][row["gid"]]
            if new_ids:
                self.add_lights(data, new_ids)
            return s.relink_lists(lists, {})

    def add_lights(self, data, ids):
        """New lights of the active rig, into the instance that is already in the scene."""
        name = self.active_name()
        version = self.latest(name)
        self.validate_import(name, version, list(ids))
        gid = self.primary()[0]
        if gid is None or gid not in data["groups"]:
            return self.insert(data, name, version, list(ids), False)
        lights = self.library(name, version)
        group = data["groups"][gid]
        fresh = []
        for lid in self.ordered(lights, ids):
            uid = self.S.new_id()
            group["items"][uid] = dict(source=lid, version=version, alias=self.alias(lights[lid]["name"]), layer=rig_layer(name))
            fresh.append(uid)
        self.bind_parents(group, lights)
        for uid in fresh:
            self.spawn(gid, group, uid, group["items"][uid])
        return gid

    def ordered(self, lights, ids):
        names = {lights[lid]["name"].casefold(): lid for lid in ids}
        ordered = []
        seen = set()
        visiting = set()

        def visit(lid):
            if lid in seen:
                return
            if lid in visiting:
                raise ValueError("Circular published light hierarchy.")
            visiting.add(lid)
            parent = names.get((lights[lid].get("parent") or "").casefold())
            if parent:
                visit(parent)
            ordered.append(lid)
            visiting.remove(lid)
            seen.add(lid)

        for lid in ids:
            visit(lid)
        return ordered

    def bind_parents(self, group, lights):
        # Published names can also exist in a hidden rig. Use this instance's aliases.
        aliases = {
            lights[r["source"]]["name"].casefold(): r["alias"]
            for r in group["items"].values()
            if r["source"] in lights
        }
        for rec in group["items"].values():
            source = lights.get(rec["source"], {})
            names = [source.get("parent")] + [a["name"] for a in source.get("parent_chain") or []]
            rec["parents"] = {n: aliases[n.casefold()] for n in names if n and n.casefold() in aliases}

    def bound_source(self, rec, source):
        parents = rec.get("parents")
        if not parents:
            return source
        source = dict(source)
        if source.get("parent") in parents:
            source["parent"] = parents[source["parent"]]
        if source.get("parent_chain"):
            source["parent_chain"] = [
                dict(a, name=parents.get(a["name"], a["name"])) for a in source["parent_chain"]
            ]
        return source

    def restore_plan(self, version=None):
        name = self.active_name()
        primary, rows = self.primary()
        if version is None:
            pinned = {int(r["version"]) for r in rows}
            if len(pinned) > 1:
                raise ValueError("Choose a version before restoring a mixed instance.")
            version = next(iter(pinned)) if pinned else self.latest(name)
        lights = self.library(name, version)
        self.validate_import(name, version, list(lights))
        existing = {}
        for r in rows:
            lid = r["rec"]["source"]
            if not lid or lid in existing:
                raise ValueError("Ambiguous ID on " + r["name"] + ". Relink the lights first.")
            existing[lid] = r
        return name, version, primary, existing, lights

    def restore_active(self, plan):
        name, version, gid, existing, lights = plan
        s = self.S
        gid = gid or s.new_id()
        animate = getattr(s.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(s, self.data, "Restore published rig") as data,
        ):
            data["active"] = name
            self.merge_groups(data, list(existing.values()), gid)
            group = data["groups"][gid] = dict(name=name, items={}, muted=False)
            for lid in self.ordered(lights, list(lights)):
                source = lights[lid]
                row = existing.get(lid)
                if row:
                    rec = copy.deepcopy(row["rec"])
                    uid = row["uid"] if row["gid"] else lid
                    if uid in self.rows and self.rows[uid] is not row:
                        raise ValueError("Conflicting light ID for " + row["name"])
                else:
                    uid = s.new_id()
                    rec = dict(source=lid, alias=self.alias(source["name"]))
                rec.update(version=version, layer=rig_layer(name))
                rec.pop("power", None)
                group["items"][uid] = rec
                self.bind_parents(group, lights)
                source = self.bound_source(rec, source)
                if not row or not row["here"]:
                    if any(d["id"] == uid for d in self.live.values()):
                        raise ValueError("Existing light has the missing ID for " + rec["alias"])
                    if row:
                        rec["alias"] = self.alias(rec["alias"])
                    self.spawn(gid, group, uid, rec)
                    continue
                node = self.check_identity(row)
                if row["here"]["class"] != source["class"]:
                    raise ValueError("Light class changed for " + row["name"] + ". Relink it first.")
                if not row["gid"] and row["name"] != source["name"]:
                    rec["alias"] = self.alias(source["name"])
                target = self.expected({"rec": rec, "here": row["here"]}, source)
                values = R.light_values(target)
                if self.unlinked(source):
                    values = {k: v for k, v in values.items() if k not in changes.GEOMETRY}
                self.write(node, target, values)
                failed = s.placement_keys(source, s.read_light(node), target)
                if failed:
                    raise ValueError(row["name"] + ": could not restore " + ", ".join(failed))
                self.tag(node, gid, uid, version)
            self.delete_rows([existing[lid] for lid in existing.keys() - lights.keys()])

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
        lost = self.unlinked(source) if action != "root" else None
        if lost:
            if action == "pose":
                raise ValueError(f"{row['name']} was linked to {lost}, which isn't in this scene. Its place here stays.")
            vals = {k: v for k, v in vals.items() if k not in changes.GEOMETRY}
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
        animate = getattr(self.S.pymxs, "animate", None)
        with (
            animate(False) if animate else nullcontext(),
            transaction(self.S, self.data, "Update lights") as data,
        ):
            for row in rows:
                self.apply_row(data, row, action, take)

    def apply_row(self, data, row, action, take=None):
        node = self.check_identity(row) if action != "update" else self.assert_live(row)
        version, target, values = self.review(row, action)
        uid = row["uid"]
        if action == "update" and take is None:
            values = {k: v for k, v in values.items() if k not in row["keys"]}
        if take is not None:
            values = {k: v for k, v in values.items() if (uid, k) in take}
        rec = data["groups"][row["gid"]]["items"][uid] if row["gid"] else {}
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
        if row["gid"]:
            rec["version"] = version
            self.tag(node, row["gid"], uid, version)
        else:
            self.S.tag_published(node, row["rig"], version)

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
            if action == "remove":
                self.delete_rows(rows)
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
                if action == "remove":
                    continue
                n = self.assert_live(row)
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
                        layer=rig_layer(name),
                        handle=handle(s, n),
                    )
                    if "target_handle" in rec:
                        groups[new_gid]["items"][new_uid]["target_handle"] = rec["target_handle"]
                    s.move_to_layer(n, rig_layer(name))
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
                        layer=rig_layer(name),
                    )
                    s.move_to_layer(n, rig_layer(name))
                    self.tag(n, gid, uid, ver)
                if picked:
                    s.set_excluded(name, list(old | picked))
                if set(s.get_excluded(name)) != old | picked:
                    raise RuntimeError("Could not retire the classic links.")
        except Exception:
            s.set_excluded(name, list(old))
            raise
        return gid

    def publication(self, name, rows, shot, render=None, full=False, picks=None):
        """picks, from the list of changes: skip = new lights left out, keep = {uid: keys that stay as they are in
        the rig}, retain = lights of the rig that stay although the scene doesn't have them."""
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
            if picks is not None and row["uid"] in picks["skip"]:
                continue
            if picks is None and linked and int(row["version"] or 0) != version:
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
            if picks is None and linked and lid not in old:
                raise ValueError("Missing source for " + value["name"])
            used.add(lid)
            mapped[row["uid"]] = lid
            if linked and lid in old and row["gid"] and value["name"] == row["rec"]["alias"]:
                value["name"] = old[lid]["name"]
            picked.append(dict(value, id=lid, layer=rig_layer(name)))
        new = R.rig_with_lights(base, picked)
        if full:
            if not picked:
                raise ValueError("Cannot publish an empty rig.")
            new["lights"] = [R.strip_light(d) for d in picked]
        self.S.record_links(new, picked)
        fresh = {d["id"]: d for d in new["lights"]}
        for row in rows:
            lid = mapped.get(row["uid"])
            if row["rig"] == name and lid in old and lid in fresh and self.unlinked(self.bound_source(row["rec"], old[lid])):
                # the shots that do have the object keep the light linked to it
                changes.keep_published(fresh[lid], old[lid], changes.GEOMETRY)
        if picks is not None:
            by_id = {d["id"]: d for d in new["lights"]}
            for uid, keys in picks["keep"].items():
                if uid in mapped and mapped[uid] in old:
                    changes.keep_published(by_id[mapped[uid]], old[mapped[uid]], set(keys))
            new["lights"] += [copy.deepcopy(old[lid]) for lid in picks["retain"] if lid not in by_id]
        if len({d["name"].casefold() for d in new["lights"]}) != len(new["lights"]):
            raise ValueError("Rename duplicate lights before publishing.")
        new["source"] = dict(new.get("source") or {}, piece_from=shot)
        new["note"] = "From " + shot
        valid = {d["id"] for d in new["lights"]}
        if picks is not None:
            new["render"] = selects.build(self, base, mapped, valid, picks.get("selects", ()), picks.get("drop", ()))
            return new, mapped
        if render is not None:
            new["render"] = copy.deepcopy(render)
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
                # a light taken out of the rig leaves its Light Selects too
                ids = [i for i in (lookup.get(i, i) for i in link["light_ids"]) if i in valid or i not in old]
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
            version = versions.next_version(R, self.root, name)
            names = {d["id"]: d["name"] for d in new["lights"]}
            for uid, lid in mapped.items():
                r = self.rows[uid]
                n = self.assert_live(r)
                if r["rig"] == name or r["status"] == LOCAL:
                    s.move_to_layer(n, rig_layer(name))
                if r["gid"]:
                    if r["rig"] == name:
                        item = data["groups"][r["gid"]]["items"][uid]
                        item["version"] = version
                        if names.get(lid) == r["here"]["name"]:
                            item["alias"] = names[lid]              # a new name that was published is the rig's
                        self.tag(n, r["gid"], uid, version)
                elif r["status"] == LOCAL or r["rig"] == name:
                    s.set_tag(n, s.UP_ID, lid)
                    s.set_tag(n, s.UP_ONLY, "")
                    s.set_tag(n, s.UP_FROM, "")
                    s.tag_published(n, name, version)
            store(s, data)
            return R.save_rig(self.root, new)
