"""
VDB Volumes — loads VDB sequences as VRayVolumeGrid and sets their look on one or many at once.

The look is what is on the node, nothing is kept apart, except the opacity it was loaded with (user property
fx_vdb_opacity): the window shows the opacity as a multiple of it, so a look can go from one volume to another
with a different voxel size.

What a file holds (density, velocity) is read from its header here, without asking V-Ray.
"""

import json
import math
import os
import re
import struct

import pymxs

rt = pymxs.runtime

BASE_OPACITY = "fx_vdb_opacity"          # the FX loader scripts write the same one
EXTINCTION = 2.1                         # per meter, for a density of 1
COLOR, BRIGHT, SCATTER = "simple_color", "difmul", "noscatter"
OPACITY, CACHE, MAP, INPUT = "smoketransp", "lightcache", "usrchmap", "rendinput"
SCATTER_VALUE = {"Off": 1, "Fast": 2, "Full": 0}
SCATTER_NAME = {0: "Full", 1: "Off", 2: "Fast", 3: "Fast"}
QUALITY = {"Draft": (True, 150, 300), "Medium": (False, 90, 200), "Sharp": (False, 50, 100)}      # light cache, step %, shadow step %
SMOKE = (96, 94, 92)
SCHEMA = 1


class VdbError(Exception):
    pass


# ── the files ────────────────────────────────────────────────────────────────
class _Reader:
    def __init__(self, f): self.f = f

    def get(self, fmt):
        n = struct.calcsize("<" + fmt); b = self.f.read(n)
        if len(b) < n: raise VdbError("The file is cut short")
        v = struct.unpack("<" + fmt, b)
        return v[0] if len(v) == 1 else v

    def text(self):
        n = self.get("I")
        if n > 65536: raise VdbError("Not a VDB this tool can read")
        return self.f.read(n).decode("utf-8", "replace")

    def meta(self):
        for _ in range(self.get("I")):
            self.text(); self.text()
            self.f.seek(self.get("I"), 1)


_headers = {}


def header(path):
    """{grid name: type}, voxel size (None if it can't be known). Only the header, whatever the size of the file."""
    st = os.stat(path); key = (path, st.st_mtime, st.st_size)
    if key in _headers: return _headers[key]
    grids, voxel = {}, None
    with open(path, "rb") as f:
        r = _Reader(f)
        if r.get("Q") != 0x56444220: raise VdbError(os.path.basename(path) + " is not a VDB")
        version = r.get("I"); r.get("II")
        if not r.get("B"): raise VdbError("VDB without offsets")
        f.seek(36, 1)
        r.meta()
        for _ in range(r.get("I")):
            name = r.text().split("\x1e")[0]; kind = r.text(); r.text()
            start, _blocks, end = r.get("qqq")
            grids[name] = kind
            if voxel is None:
                try:
                    f.seek(start)
                    if version >= 222: r.get("I")
                    r.meta(); m = r.text()
                    if m in ("UniformScaleMap", "ScaleMap"): voxel = abs(r.get("ddd")[0])
                    elif m in ("UniformScaleTranslateMap", "ScaleTranslateMap"): r.get("ddd"); voxel = abs(r.get("ddd")[0])
                    elif m == "AffineMap": voxel = math.sqrt(sum(x * x for x in r.get("16d")[:3]))
                except (VdbError, struct.error):
                    pass
            f.seek(end)
    _headers[key] = (grids, voxel or None)
    return _headers[key]


def velocity(grids):
    """The three channel names of the velocity, or None. A vector grid, or three float ones.
    V-Ray calls the parts of a vector vel(x), vel(y), vel(z): with vel.x, as in its documentation, it finds nothing."""
    low = {n.lower(): n for n in grids}
    for n in ("vel", "v", "velocity"):
        if n in low and "vec3" in grids[low[n]].lower(): return tuple(f"{low[n]}({a})" for a in "xyz")
    for n in ("vel", "v", "velocity"):
        for sep in (".", "_", ""):
            names = [low.get(n + sep + a) for a in "xyz"]
            if all(names): return tuple(names)
    return None


def density(grids):
    low = {n.lower(): n for n in grids}
    for n in ("density", "smoke", "soot"):
        if n in low: return low[n]
    floats = [n for n, k in grids.items() if k.lower().startswith("tree_float")]
    return floats[0] if len(floats) == 1 else None


def channel_map(grids):
    d, v = density(grids), velocity(grids)
    return "".join("%d,%s;" % (i, n) for i, n in ([(2, d)] if d else []) + (list(zip((4, 5, 6), v)) if v else []))


FRAME = re.compile(r"^(.*?)([._])(\d+)$")


def find_sequences(folder, depth=3):
    """[{name, path (#### for the frame), files, first, last}] in the folder and what is under it."""
    out, top = [], os.path.abspath(folder)
    for d, subs, names in os.walk(top):
        subs.sort()
        if os.path.relpath(d, top).count(os.sep) >= depth - 1 and d != top: subs[:] = []
        seqs = {}
        for f in names:
            stem, ext = os.path.splitext(f)
            if ext.lower() != ".vdb": continue
            m = FRAME.match(stem)
            key = (m.group(1), m.group(2), len(m.group(3)), ext) if m else (stem, None, 0, ext)
            seqs.setdefault(key, []).append((int(m.group(3)) if m else None, f))
        for (stem, sep, pad, ext), files in sorted(seqs.items(), key=lambda x: str(x[0])):
            fr = sorted(n for n, _f in files if n is not None)
            out.append(dict(name=stem, path=os.path.join(d, stem + (sep + "#" * pad if sep else "") + ext),
                            files=len(files), first=fr[0] if fr else None, last=fr[-1] if fr else None))
    return out


def files_of(path):
    """[(frame or None, file)] of a path with ####."""
    path = absolute(path)
    m = re.search(r"#+", os.path.basename(path))
    if not m: return [(None, path)] if os.path.isfile(path) else []
    d, b = os.path.split(path)
    pat = re.compile(re.escape(b[:m.start()]) + r"(\d+)" + re.escape(b[m.end():]) + "$", re.I)
    if not os.path.isdir(d): return []
    return sorted((int(x.group(1)), os.path.join(d, f)) for f in os.listdir(d) for x in [pat.match(f)] if x)


def absolute(path):
    if path and not os.path.isabs(path) and not re.match(r"^([A-Za-z]:|\\\\)", path):
        try:
            p = str(rt.pathConfig.convertPathToAbsolute(path))
            if p and p != "undefined": return p
        except Exception:
            pass
    return path


def fullest(path):
    """(frame, file) with the most data: at the ends of a sequence a grid can be empty."""
    fs = files_of(path)
    return max(fs, key=lambda x: os.path.getsize(x[1])) if fs else (None, None)


# ── the nodes ────────────────────────────────────────────────────────────────
def _undef(v): return v is None or str(v) == "undefined"


def has(n, k):
    try: return bool(rt.isProperty(n, rt.Name(k)))
    except Exception: return False


def get(n, k, default=None):
    if not has(n, k): return default
    v = rt.getProperty(n, rt.Name(k))
    return default if _undef(v) else v


def put(n, k, v):
    """True if it took."""
    if not has(n, k): return False
    try:
        rt.setProperty(n, rt.Name(k), v); return True
    except Exception as e:
        print(f"[VDB Volumes] {n.name}.{k}: {e}"); return False


def rgb_of(c):
    """(r, g, b) 0-255. V-Ray gives its color wrapped in a way that has no .r from Python: then its text is read,
    (color 128 112 87) or [0.5,0.44,0.34]."""
    try: v = [float(c.r), float(c.g), float(c.b)]
    except AttributeError:
        text = str(c); v = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", text)][:3]
        if len(v) < 3: raise VdbError("Color not understood: " + text)
        if text.lstrip().startswith("[") and max(v) <= 1.0: v = [x * 255 for x in v]
    return tuple(max(0, min(255, int(round(x)))) for x in v)


def available():
    return bool(rt.execute("VRayVolumeGrid != undefined"))


def volumes():
    """By their properties, not by their class: classOf doesn't always give the name V-Ray shows."""
    found = rt.execute("for o in objects where (isProperty o #rendinput) and (isProperty o #difmul) collect o")
    return sorted([] if _undef(found) else list(found), key=lambda n: str(n.name).lower())


def selected():
    return {int(n.handle) for n in list(rt.selection)}


_steps = None


def steps():
    """(property of Step %, of Shadow Step %, factor). V-Ray's documentation doesn't give their script names: they are
    told by their value in a new volume (90 and 200). None: not found."""
    global _steps
    if _steps is None:
        try: _steps = _find_steps(rt.createInstance(rt.VRayVolumeGrid))
        except Exception as e:
            print(f"[VDB Volumes] steps: {e}"); return (None, None, 1.0)
    return _steps


def _find_steps(o):
    step = shadow = None; factor = 1.0
    for k in list(rt.getPropNames(o)):
        k = str(k).lstrip("#")
        if "step" not in k.lower(): continue
        v = rt.getProperty(o, rt.Name(k))
        if isinstance(v, bool) or not isinstance(v, (int, float)): continue
        shad = bool(re.search("shad|light", k, re.I))
        for f in (1.0, 0.01):
            if not shad and step is None and abs(v - 90 * f) < 0.01 * f: step, factor = k, f
            if shadow is None and abs(v - 200 * f) < 0.01 * f and (shad or f == 1.0): shadow = k
    return step, shadow, factor


def base_opacity(n):
    b = rt.getUserProp(n, BASE_OPACITY)
    try: b = float(b)
    except (TypeError, ValueError): b = 0.0
    return b if b > 0 else float(get(n, OPACITY, 0) or 0)


def quality(n):
    k, s, f = steps()
    now = (bool(get(n, CACHE, False)), get(n, k) if k else None, get(n, s) if s else None)
    for name, (cache, a, b) in QUALITY.items():
        if now[0] == cache and None not in now and abs(now[1] - a * f) < 0.02 * f and abs(now[2] - b * f) < 0.02 * f: return name
    return "Custom"


def read(n, known=None):
    """What the window shows of a volume. known: its last reading, to not go to the files again if they are the same."""
    errors = []
    def safe(fn, default):
        """One value that can't be read doesn't take the volume off the list."""
        try: return fn()
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}"); return default
    def rgb():
        c = get(n, COLOR)
        return (128, 128, 128) if c is None else rgb_of(c)
    base = safe(lambda: base_opacity(n), 0.0)
    path = safe(lambda: str(get(n, INPUT, "") or ""), "")
    chan = safe(lambda: str(get(n, MAP, "")), ""); motion, tip = "none", ""
    if known and known["vel"] != "missing" and known["files"] == (path, chan): motion, tip = known["vel"], known["tip"]
    else:
        try:
            _fr, f = fullest(path)
            if f is None: motion, tip = "missing", "Files not found"
            else:
                grids = header(f)[0]; v = velocity(grids)
                tip = "In the file: " + ", ".join(grids)
                if v:
                    got = re.sub(r"\s", "", chan) + ";"
                    motion = "ok" if all(f"{i},{x};" in got for i, x in zip((4, 5, 6), v)) else "off"
                    tip += "\nConnected as " + ", ".join(v) if motion == "ok" else "\nV-Ray isn't using it: Reconnect velocity"
        except Exception as e:
            motion, tip = "missing", str(e)
        tip = path + "\n" + tip
    return dict(node=n, handle=int(n.handle), name=str(n.name), color=safe(rgb, (128, 128, 128)),
                bright=safe(lambda: float(get(n, BRIGHT, 0) or 0), 0.0),
                opac=safe(lambda: float(get(n, OPACITY, 0) or 0) / base if base else 1.0, 1.0),
                qual=safe(lambda: quality(n), "Custom"),
                scat=safe(lambda: SCATTER_NAME.get(int(get(n, SCATTER, 1)), "Off"), "Off"), vel=motion, tip=tip, files=(path, chan),
                off=safe(lambda: bool(n.isHidden), False), layer_off=safe(lambda: not bool(n.layer.on), False), errors=errors)


def set_color(n, rgb):
    put(n, "darg", 5)                    # constant color
    return put(n, COLOR, rt.Color(*rgb))


def set_brightness(n, v): return put(n, BRIGHT, float(v))


def set_opacity(n, mult):
    b = base_opacity(n)
    if _undef(rt.getUserProp(n, BASE_OPACITY)): rt.setUserProp(n, BASE_OPACITY, b)
    return put(n, OPACITY, min(1.0, b * float(mult)))


def set_quality(n, name):
    cache, a, b = QUALITY[name]; k, s, f = steps()
    done = [put(n, CACHE, cache), bool(k) and put(n, k, a * f), bool(s) and put(n, s, b * f)]
    return all(done)


def set_scatter(n, name): return put(n, SCATTER, SCATTER_VALUE[name])


SETTERS = dict(color=set_color, bright=set_brightness, opac=set_opacity, qual=set_quality, scat=set_scatter)


def reconnect(n):
    """Reads the files again and connects their channels, on a frame with data. (True, text) if the file has velocity."""
    path = str(get(n, INPUT, "") or "")
    fr, f = fullest(path)
    if f is None: raise VdbError(f"{n.name}: files not found")
    chan = channel_map(header(f)[0])
    was = rt.sliderTime
    try:
        if fr is not None: rt.sliderTime = fr
        put(n, INPUT, ""); put(n, INPUT, path); put(n, MAP, chan)
        rt.completeRedraw()
    finally:
        rt.sliderTime = was
    return velocity(header(f)[0]) is not None


def node_name(seq):
    """ERSO_5027_2700_FX_polvo_v005 → FX_VDB_2700_polvo; anything else → FX_VDB_<name without version>."""
    m = re.match(r"^[A-Za-z]+_[^_]+_([^_]+)_FX_(.+)$", re.sub(r"[_.]v\d+$", "", seq))
    return "FX_VDB_" + ("_".join(m.groups()) if m else re.sub(r"[_.]v\d+$", "", seq))


def look_name(name):
    """The part a look is saved under: without FX_VDB_ and the shot."""
    return re.sub(r"^FX_VDB_(\d+[A-Za-z]*_)?", "", name)


def load(seqs, color=(128, 108, 60)):
    """Makes a volume for each sequence, in its own layer. One that already exists only changes its files."""
    if not available(): raise VdbError("VRayVolumeGrid not found. Is V-Ray installed?")
    notes, nodes, was = [], [], rt.sliderTime
    have = {str(n.name).lower(): n for n in volumes()}
    names = {}
    for s in seqs: names.setdefault(node_name(s["name"]).lower(), []).append(s)
    twice = [v for v in names.values() if len(v) > 1]
    if twice:
        raise VdbError("Two sequences would be the same volume. Choose one:\n" + "\n".join(s["path"] for s in twice[0]))
    try:
        for s in seqs:
            fr, f = fullest(s["path"]); grids, voxel = header(f)
            if not density(grids): notes.append(f"! {s['name']}: no density in the file ({', '.join(grids)})")
            name = node_name(s["name"]); n = have.get(name.lower()); new = n is None
            if fr is not None: rt.sliderTime = fr
            if new:
                n = rt.VRayVolumeGrid(); n.name = name; n.transform = rt.Matrix3(1)
                lname = "FX_VDB_" + look_name(name).upper()
                lyr = rt.LayerManager.getLayerFromName(lname)
                if _undef(lyr): lyr = rt.LayerManager.newLayerFromName(lname)
                lyr.addNode(n)
            bad = []
            def p(k, v):
                if not put(n, k, v): bad.append(k)
            p("inDontOfferPresets", 1)
            for k in ("inpathraw", INPUT): p(k, s["path"])
            p(MAP, channel_map(grids))
            if new:
                # the file's frame on the same frame, Z up, no fire, simple smoke, opacity per voxel
                h = voxel or 0.05
                if h >= 1: h /= 100.0              # written in centimeters
                for k, v in (("ifyz", False), ("inpoffset", 0), ("playat", 0), ("play_speed", 1.0), ("loadnearest", False),
                             ("earg", 0), ("targ", 0), ("alphaunitscale", False), ("skiptransp", 0.0001),
                             (OPACITY, 1 - math.exp(-EXTINCTION * h))): p(k, v)
                rt.setUserProp(n, BASE_OPACITY, 1 - math.exp(-EXTINCTION * h))
                set_color(n, SMOKE if re.search("escape|exhaust|humo|smoke", name, re.I) else color); set_brightness(n, 0.07); set_scatter(n, "Off")
                if not set_quality(n, "Sharp"): notes.append(f"! {name}: this V-Ray names Step % differently, set it by hand (50, shadows 100)")
            if bad: notes.append(f"! {name}: not set in this V-Ray: {', '.join(bad)}")
            nodes.append(n)
        rt.completeRedraw()
    finally:
        rt.sliderTime = was
    return nodes, notes


# ── looks ────────────────────────────────────────────────────────────────────
KEYS = ("color", "bright", "opac", "qual", "scat")


def look_of(d):
    """The look of a volume. Steps set by hand (Custom) aren't part of it."""
    return {k: d[k] for k in KEYS if not (k == "qual" and d[k] == "Custom")}


def clean_look(q):
    """Only what this tool knows, with valid values."""
    look = {}
    if "color" in q:
        look["color"] = tuple(max(0, min(255, int(x))) for x in q["color"])[:3]
        if len(look["color"]) != 3: raise VdbError("A color needs three values")
    for k in ("bright", "opac"):
        if k in q: look[k] = max(0.0, float(q[k]))
    if q.get("qual") in QUALITY: look["qual"] = q["qual"]
    if q.get("scat") in SCATTER_VALUE: look["scat"] = q["scat"]
    return look


def look_to_text(d): return json.dumps({"vdb_look": look_of(d)})


def look_from_text(text):
    """The look in a text of look_to_text, or None."""
    try: return clean_look(json.loads(text)["vdb_look"]) or None
    except Exception: return None


def write_preset(path, vols):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    looks = {look_name(d["name"]): look_of(d) for d in vols}
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dict(schema=SCHEMA, looks=looks), f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def read_preset(path):
    with open(path, encoding="utf-8") as f: d = json.load(f)
    if d.get("schema") != SCHEMA or not isinstance(d.get("looks"), dict) or not d["looks"]:
        raise VdbError("Not a VDB Volumes preset: " + path)
    return {str(name): clean_look(q) for name, q in d["looks"].items()}


def apply_preset(looks, vols):
    """One look: to all of them. Several: each to the volume with its name. Returns the names left as they were."""
    left = []
    for d in vols:
        look = next(iter(looks.values())) if len(looks) == 1 else looks.get(look_name(d["name"]))
        if look is None: left.append(d["name"]); continue
        for k, v in look.items(): SETTERS[k](d["node"], v)
    return left


def report(vols):
    """The values as text, to send when something looks wrong. Without volumes, what the search sees."""
    out = []
    def line(text, fn):
        try: out.append(f"{text}: {fn()}")
        except Exception as e: out.append(f"{text}: ! {type(e).__name__}: {e}")
    line("steps", steps)
    line("V-Ray volumes", available)
    line("found", lambda: [str(n.name) for n in volumes()])
    line("by class", lambda: rt.execute("(for o in objects where (classOf o.baseObject) == VRayVolumeGrid collect o.name) as string"))
    line("selected", lambda: [f"{n.name} ({rt.classOf(n)}, {rt.classOf(n.baseObject)}, input {has(n, INPUT)}, difmul {has(n, BRIGHT)})" for n in list(rt.selection)[:6]])
    for d in vols:
        n = d["node"]; out += ["", d["name"], "  " + d["tip"].replace("\n", "\n  ")] + ["  ! " + e for e in d["errors"]]
        def values():
            for k in [str(k).lstrip("#") for k in list(rt.getPropNames(n.baseObject))]:
                if "step" in k.lower() or k in (COLOR, BRIGHT, SCATTER, OPACITY, CACHE, MAP, INPUT, "earg", "darg", "targ", "mbmult", "alphaunitscale"):
                    out.append(f"  {k} = {get(n, k)}")
            return "ok"
        line("  values", values)
    return "\n".join(out)
