"""PBR Material Builder for 3ds Max 2025+.
Run this file directly with Scripting > Run Script or through Studio Toolbar.
"""
from PySide6 import QtCore, QtGui, QtWidgets as W
import traceback
from pathlib import Path
import hashlib
import os
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

# the look of the rig windows. co_filename: Max's Run Script doesn't always give __file__
_TOOLS = str(Path(sys._getframe().f_code.co_filename).resolve().parent.parent)
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import stm_rig_ui as look

CHANNELS = {
    "BaseColor": "basecolor albedo diffuse basecolour color diffusecolor diffusecolour diff col",
    "Reflection": "reflection reflect refl reflectioncolor reflectioncolour reflectcolor reflcolor",
    "Roughness": "roughness rough reflectionroughness",
    "Glossiness": "glossiness gloss reflectionglossiness",
    "Metallic": "metallic metalness metal",
    "Normal": "normaldx normaldirectx nordx nrmdx normalgl normalopengl norgl nrmgl normal nrm nor",
    "Height": "bump height displacement disp",
    "Opacity": "opacity alpha",
    "Emissive": "emissive emission emissivecolor emissivecolour emissioncolor emissioncolour selfillumination selfillum",
}
COLOR = ("BaseColor", "Reflection", "Emissive")                    # the rest is data
# several maps in the channels of one file: which one is where (0 red, 1 green, 2 blue)
PACKED = {**dict.fromkeys("orm arm occlusionroughnessmetallic occlusionroughnessmetalness metallicroughness metalroughness".split(), dict(Roughness=1, Metallic=2)),
          "rma": dict(Roughness=0, Metallic=1), "mra": dict(Metallic=0, Roughness=1)}
ALIASES = {**{key: ch for ch, names in CHANNELS.items() for key in names.split()}, **dict.fromkeys(PACKED, "Packed")}
DX = {"normaldx", "normaldirectx", "nordx", "nrmdx"}
GL = {"normalgl", "normalopengl", "norgl", "nrmgl"}
TILE = re.compile(r"(?<=[._-])1\d{3}$")
EXT = "exr tif tiff png tga bmp hdr jpg jpeg tx".split()          # the first one wins when a map comes in several
SIZE = re.compile(r"(\d{1,2})k|(512|2048|4096|8192)", re.I)
VERSION = re.compile(r"v(\d+)", re.I)
# Specular_Color is not the base color, and Coat_Roughness is not the roughness
OTHER = set("specular spec emissive emission coat clearcoat sheen subsurface sss transmission scattering translucency".split())


def _parse(path):
    """dict(path, tile, channel, token, prefix, rank) from a file name. channel None: not a map this tool connects."""
    tile = TILE.search(path.stem)
    bits = re.split(r"[._ -]+", path.stem[:tile.start()-1] if tile else path.stem)
    version = size = 0
    while len(bits) > 1:                              # name_albedo_v002, name_diff_4k
        v, k = VERSION.fullmatch(bits[-1]), SIZE.fullmatch(bits[-1])
        if v:
            version = int(v.group(1))
        elif k:
            size = int(k.group(1))*1024 if k.group(1) else int(k.group(2))
        else:
            break
        bits.pop()
    out = dict(path=path, tile=tile.group() if tile else "", channel=None, token="", prefix="_".join(bits[:-1]))
    for count in (3, 2, 1):
        token = "".join(bits[-count:]).lower()
        if token in ALIASES:
            out.update(channel=ALIASES[token], token=token, prefix="_".join(bits[:-count]))
            break
    ext = path.suffix[1:].lower()
    names = CHANNELS[out["channel"]].split() if out["channel"] in ("Normal", "Height") else [out["token"]]
    out["rank"] = (version, size, -names.index(out["token"]), -EXT.index(ext))
    return out


def _scan(folder):
    return [_parse(p) for p in sorted(folder.iterdir()) if p.suffix[1:].lower() in EXT and p.is_file()]


def _choose(channel, files, unused):
    """{tile: path} of a channel. NormalGL next to NormalDX, 2K next to 4K or v001 next to v002: the best one stays."""
    groups = {}
    for f in files:
        groups.setdefault((f["token"], f["rank"]), []).append(f)
    best, *rest = sorted(groups.values(), key=lambda g: (len(g), g[0]["rank"]), reverse=True)
    out = {}
    for f in best:
        if f["tile"] in out:
            raise ValueError("Multiple maps for %s.\n%s\n%s" % (channel, out[f["tile"]].name, f["path"].name))
        out[f["tile"]] = f["path"]
    for f in (f for g in rest for f in g):
        if f["tile"] not in out:
            raise ValueError("Inconsistent file names in " + channel)
        if f["token"] != best[0]["token"] and channel not in ("Normal", "Height"):
            raise ValueError("Multiple maps for %s. Leave one in the folder.\n%s\n%s" % (channel, best[0]["path"].name, f["path"].name))
        used = best[0]["path"]
        unused.append((f["path"], "%s is used" % ((TILE.sub("<UDIM>",used.stem)+used.suffix) if len(out) > 1 else used.name)))
    return dict(sorted(out.items())), best[0]["token"]


def _sorted(maps):
    return {ch: maps[ch] for ch in CHANNELS if ch in maps}


def adjust(plan, picks):
    """The plan with what was changed by hand. picks: {channel: file, or None to leave the map out}."""
    maps, parts, unused = dict(plan["maps"]), dict(plan["parts"]), list(plan["unused"])
    out = dict(plan)
    for ch, path in picks.items():
        for old, why in [(ch, "Turned off" if path is None else "Changed by hand")] + (
                [(o, "%s is used" % ch) for o in ("Roughness", "Glossiness") if o != ch and ch in ("Roughness", "Glossiness") and path]):
            unused += [(p, why) for p in maps.pop(old, {}).values()]
            parts.pop(old, None)
        if path is None:
            continue
        f = _parse(Path(path))
        maps[ch] = {f["tile"]: f["path"]}
        if f["tile"]:                                 # the rest of its UDIM set
            pattern = TILE.sub("", f["path"].stem)
            maps[ch] = {g["tile"]: g["path"] for g in _scan(f["path"].parent)
                        if g["tile"] and g["path"].suffix == f["path"].suffix and TILE.sub("", g["path"].stem) == pattern}
        if ch == "Normal":
            out.update(dx=f["token"] in DX, normal="dx" if f["token"] in DX else "gl" if f["token"] in GL else "")
    used, seen = {p for files in maps.values() for p in files.values()}, set()
    out.update(maps=_sorted(maps), parts=parts, unused=[u for u in unused if u[0] not in used and not (u[0] in seen or seen.add(u[0]))])
    return out


def discover(folder, which=None):
    """The maps of a set. which: the set, when the folder has several (plan["sets"])."""
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError("Choose a texture folder.")
    items = _scan(folder)
    if not any(f["channel"] for f in items):
        if (folder / "Set_Full").is_dir():
            return discover(folder / "Set_Full", which)
        if (folder / "Paint").is_dir():
            return discover(folder / ("Full" if (folder / "Full").is_dir() else "Paint"), which)
        if items:                                     # names it can't read: they can be chosen by hand
            return dict(folder=folder, maps={}, parts={}, prefix="", unused=[(f["path"], "Name not recognized") for f in items],
                        sets=[""], dx=False, normal="")
        raise ValueError("No PBR textures found. Choose a folder containing the maps.")
    if folder.name.lower() in {"full", "crossonly", "tapeonly"} and (folder.parent / "Paint").is_dir():
        def over(base, top):
            keys = {(f["channel"], f["tile"]) for f in top if f["channel"]}
            return [f for f in base if (f["channel"], f["tile"]) not in keys] + top
        base = _scan(folder.parent / "Paint")
        if folder.name.lower() == "tapeonly" and (folder.parent / "Full").is_dir():
            base = over(base, [f for f in _scan(folder.parent / "Full") if f["tile"] == "1001"])
        items = over(base, items)

    sets, loose = {}, [f for f in items if not f["channel"]]
    for f in items:
        if f["channel"]:
            sets.setdefault(f["prefix"].casefold(), []).append(f)
    for key in list(sets):
        parent, _, last = key.rpartition("_")
        if last in OTHER and parent in sets and not any(f["channel"] == "BaseColor" and f["token"] not in ("color", "col") for f in sets[key]):
            loose += sets.pop(key)
    order = sorted(sets, key=lambda k: (-len({f["channel"] for f in sets[k]}), k))
    key = (which or "").casefold() if which is not None and which.casefold() in sets else order[0]
    chosen = sets[key]
    # what isn't a map goes with the set its name starts with
    longest = lambda f: max((k for k in sets if f["path"].stem.casefold().startswith(tuple(k + c for c in "_.- ") if k else "")), key=len, default=None)
    unused = [(f["path"], "Not connected") for f in loose if longest(f) in (key, None)]

    maps, tokens, parts = {}, {}, {}
    for channel in [*CHANNELS, "Packed"]:
        files = [f for f in chosen if f["channel"] == channel]
        if not files:
            continue
        picked, tokens[channel] = _choose(channel, files, unused)
        patterns = {TILE.sub("<UDIM>", p.stem)+p.suffix for p in picked.values()}
        if len(patterns) != 1 or ("" in picked and len(picked) > 1):
            raise ValueError("Inconsistent file names in " + channel)
        maps[channel] = picked
    if "Roughness" in maps and "Glossiness" in maps:
        unused += [(p, "Roughness is used") for p in maps.pop("Glossiness").values()]
    if "Packed" in maps:                              # a map of its own wins over a channel
        packed = maps.pop("Packed")
        parts = {ch: part for ch, part in PACKED[tokens["Packed"]].items()
                 if ch not in maps and not (ch == "Roughness" and "Glossiness" in maps)}
        maps.update(dict.fromkeys(parts, packed))
        if not parts:
            unused += [(p, "Its maps have their own files") for p in packed.values()]
    coverage = {tuple(files) for files in maps.values() if "" not in files}
    if len(coverage) > 1:
        every = sorted({t for files in coverage for t in files})
        raise ValueError("Incomplete UDIM coverage.\n" + "\n".join(
            "%s has no %s" % (ch, ", ".join(t for t in every if t not in files))
            for ch, files in maps.items() if "" not in files and len(files) < len(every)))
    token = tokens.get("Normal", "")
    return dict(folder=folder, maps=_sorted(maps), parts=parts, prefix=chosen[0]["prefix"], unused=unused,
                sets=[sets[k][0]["prefix"] for k in order], dx=token in DX, normal="dx" if token in DX else "gl" if token in GL else "")


class Part(str):
    """A path of which only one channel is used. part: 0 red, 1 green, 2 blue."""
    def __new__(cls, path, part):
        self = super().__new__(cls, path)
        self.part = part
        return self


def resolve(plan):
    """{channel: path}, with <UDIM> in it when it has tiles, and a Part when it is in a channel of its file."""
    parts = plan["parts"]
    return {ch: Part(p, parts[ch]) if ch in parts else p for ch, p in _stage(plan).items()}


def _stage(plan):
    """Only mixed-folder UDIM families need staging. Never edit artist files."""
    result = {}
    for ch, tiles in plan["maps"].items():
        paths = list(tiles.values())
        first = paths[0]
        if len(paths) == 1:
            result[ch] = str(first)
            continue
        parent = first.parent
        if len({p.parent for p in paths}) > 1:
            signature = [(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in paths]
            key = hashlib.sha256(repr(signature).encode()).hexdigest()[:20]
            root = plan["folder"].parent / "_LookdevUDIM"
            root.mkdir(exist_ok=True)
            parent = root / (ch+"_"+key)
            if not parent.exists():
                tmp = Path(tempfile.mkdtemp(dir=root))
                try:
                    for p in paths:
                        shutil.copy2(p,tmp/p.name)
                    tmp.rename(parent)
                finally:
                    if tmp.exists():
                        shutil.rmtree(tmp)
            if not all((parent/p.name).is_file() and (parent/p.name).stat().st_size == size
                       for p,(_,size,_) in zip(paths,signature)):
                raise ValueError("Incomplete texture cache: "+str(parent))
        result[ch] = str(parent / (TILE.sub("<UDIM>",first.stem)+first.suffix))
    return result




def _key(s):
    return re.sub("[^a-z0-9]", "", str(s).lower())


def put(rt, obj, names, value, required=True):
    props = {_key(p): str(p).lstrip("#") for p in rt.getPropNames(obj)}
    for alias in names.split():
        prop = props.get(_key(alias))
        if prop is None:
            # Some plugin parameter blocks are scriptable but absent from getPropNames.
            try:
                prop = rt.Name(alias)
                rt.getProperty(obj, prop)
            except Exception:
                prop = None
            if prop is None:
                try:
                    getattr(obj, alias)
                except Exception:
                    continue
                try:
                    setattr(obj, alias, value)
                    actual = getattr(obj, alias)
                    if actual is None or (isinstance(value, (int,bool)) and actual != value):
                        raise ValueError("value did not stick")
                    return True
                except Exception as exc:
                    raise RuntimeError("%s / %s: %s" % (obj.name, alias, exc)) from exc
        if prop is not None:
            try:
                rt.setProperty(obj, prop, value)
                actual = rt.getProperty(obj, prop)
                if isinstance(value, (int, bool)) and actual != value:
                    raise ValueError("expected %s, got %s" % (value, actual))
                if actual is None:
                    raise ValueError("empty value")
            except Exception as exc:
                raise RuntimeError("%s / %s: %s" % (obj.name, prop, exc)) from exc
            return True
    if required:
        print("[PBR Builder] %s properties:" % obj.name, list(props.values()))
        raise RuntimeError("%s has no %s property. See F11 for available properties." % (obj.name,names))
    return False


def make(rt, *names):
    for name in names:
        ctor = getattr(rt,name,None)
        if ctor is not None:
            return ctor()
    raise RuntimeError("V-Ray class unavailable: "+names[0]+". Check the V-Ray installation.")


def textures(rt, name, paths, load):
    """{channel: map}. load(channel, path, label) makes a bitmap. A file with several maps is loaded once, as "Packed",
    and a Color Correction takes each channel out of it."""
    maps = {}
    for ch, path in paths.items():
        part = getattr(path, "part", None)
        if part is None:
            maps[ch] = load(ch, path, name+"_"+ch)
            continue
        if "Packed" not in maps:
            maps["Packed"] = load("Packed", str(path), name+"_ORM")
        tex = rt.ColorCorrection()
        tex.name = name+"_"+ch
        put(rt, tex, "map", maps["Packed"])
        put(rt, tex, "rewireMode", 3)                 # Custom
        for prop in ("rewireR", "rewireG", "rewireB"):
            put(rt, tex, prop, part)
        maps[ch] = tex
    return maps


def _white_reflection(rt, mat):
    white = rt.color(255,255,255)
    for alias in ("reflection","reflect","reflection_color","reflect_color","reflectionColor","reflectColor"):
        try:
            if put(rt,mat,alias,white,False):
                return True
        except Exception as exc:
            print("[PBR Builder] Reflection access:", exc)
    # Some V-Ray versions only resolve this parameter via MAXScript dot access.
    try:
        set_white = rt.execute("""(fn pbrWhite m = (
            m.reflection = color 255 255 255
            local c = m.reflection
            (c.r >= 254.99 and c.g >= 254.99 and c.b >= 254.99)
        ))""")
        return set_white(mat) == True
    except Exception:
        return False


def _normal_strength(rt, normal, channel, amount, warnings):
    # Read the fresh node's unity scale before connecting a map. Keep the
    # secondary height intensity separate from VRayMtl's overall bump percent.
    key = channel + "_map_multiplier"
    aliases = {"normal":"normal_amount normal_map_amount",
               "bump":"bump_amount bump_map_amount bump_mult"}[channel]
    try:
        initial = float(rt.getProperty(normal,key))
    except Exception:
        initial = None
    for prop in [key] + aliases.split():
        target = amount * (100.0 if prop == key and initial == 100.0 else 1.0)
        try:
            if put(rt,normal,prop,target,False):
                return True
        except Exception as exc:
            print("[PBR Builder] Strength:",exc)
    warnings.add("Check %s strength in VRayNormalMap. Requested %.2f." %
                 ("Height" if channel == "bump" else "Normal",amount))
    return False


def build_vray(rt, name, paths, flip, height, glow=1.0):
    mat = make(rt, "VRayMtl")
    mat.name = name
    warnings = set()
    if "Reflection" not in paths and not _white_reflection(rt,mat):
        warnings.add("Reflection color unavailable. Set Reflect to white (255, 255, 255) in Slate.")
    if "Reflection" not in paths:
        put(rt,mat,"texmap_reflection_on",False,False)
    put(rt,mat,"reflection_fresnel fresnel fresnel_reflections",True,False)
    put(rt,mat,"refraction_ior",1.5,False)
    put(rt,mat,"reflection_ior fresnel_ior",1.5,False)
    def load(channel,path,label):
        tex = make(rt, "VRayBitmap","VRayHDRI")
        tex.name = label
        put(rt,tex,"HDRIMapName filename",path)
        srgb = space(channel,Path(path)) == "sRGB"
        put(rt,tex,"color_space transfer_function",2 if srgb else 0)
        if not put(rt,tex,"rgb_color_space rgb_primaries color_space_primaries",1 if srgb else 3,False):
            warnings.add("Check bitmap RGB primaries in this V-Ray version (sRGB for color PNGs, Raw for data).")
        put(rt,tex,"map_channel",1,False)
        return tex
    maps = textures(rt,name,paths,load)

    if "Emissive" in maps:
        if put(rt,mat,"texmap_self_illumination texmap_selfIllumination",maps["Emissive"],False):
            put(rt,mat,"texmap_self_illumination_on texmap_selfIllumination_on",True,False)
            put(rt,mat,"selfIllumination_multiplier",glow,False)
        else:
            warnings.add("Connect %s to Self-illumination in Slate." % maps["Emissive"].name)
    if "Reflection" in maps:
        put(rt,mat,"texmap_reflection",maps["Reflection"])
        put(rt,mat,"texmap_reflection_on",True,False)
        put(rt,mat,"texmap_reflection_multiplier",100.0,False)
    if "Roughness" in maps or "Glossiness" in maps:
        put(rt,mat,"brdf_useRoughness useRoughness","Roughness" in maps)
    for ch,prop in (("BaseColor","texmap_diffuse texmap_basecolor"),
                    ("Roughness","texmap_reflectionGlossiness texmap_reflectionRoughness"),
                    ("Glossiness","texmap_reflectionGlossiness"),
                    ("Metallic","texmap_metalness texmap_metallic"),("Opacity","texmap_opacity")):
        if ch in maps:
            put(rt,mat,prop,maps[ch])
            put(rt,mat,prop.split()[0]+"_on",True,False)
    if "Normal" in maps:
        normal = make(rt,"VRayNormalMap")
        normal.name = name+"_NormalBump"
        _normal_strength(rt,normal,"normal",1.0,warnings)
        put(rt,normal,"normal_map normal_texmap",maps["Normal"])
        put(rt,normal,"normal_map_on",True,False)
        put(rt,normal,"flip_green flip_y",flip)
        if "Height" in maps:
            adjusted = _normal_strength(rt,normal,"bump",height,warnings)
            put(rt,normal,"bump_map bump_texmap",maps["Height"])
            put(rt,normal,"bump_map_on",adjusted or height > 0,False)
        maps["NormalBump"] = normal
        put(rt,mat,"texmap_bump",normal)
        put(rt,mat,"texmap_bump_multiplier",100.0)
    elif "Height" in maps:
        put(rt,mat,"texmap_bump",maps["Height"])
        put(rt,mat,"texmap_bump_multiplier",height*100)
    if "Normal" in maps or "Height" in maps:
        put(rt,mat,"texmap_bump_on",True,False)
    return mat, maps, sorted(warnings)


def slate(rt, made, name=None):
    """made: [(material, maps)], one under the other in a new view."""
    # Pass references as arguments. No user text is evaluated as MAXScript.
    create = rt.execute("""(fn lookrigPbrNode v m x y = (
        local pos = point2 x y
        local n = v.GetNodeByRef m
        if n == undefined do n = v.CreateNode m &pos
        if n == undefined do throw "Slate could not create a node"
        n.position = pos
        true
    ))""")
    sme = rt.sme
    sme.Open()
    names = {str(sme.GetView(i).name).casefold() for i in range(1,sme.GetNumViews()+1)}
    name = title = name or made[0][0].name
    i = 2
    while title.casefold() in names:
        title = "%s (%d)" % (name,i)
        i += 1
    index = sme.CreateView(title)
    if not index or index < 1:
        raise RuntimeError("Cannot create Slate view.")
    try:
        sme.activeView = index
        view = sme.GetView(index)
        top = 0
        for mat,maps in made:
            for i,(ch,tex) in enumerate(maps.items()):
                x = {"NormalBump":360,"Inverted":360,"Packed":-360}.get(ch,0)
                create(view,tex,x,top+(620 if ch=="NormalBump" else i*220))
            create(view,mat,720,top)
            top += max(900,len(maps)*220+120)
    except Exception:
        sme.DeleteView(index,False)
        raise
    try:
        view.ZoomExtents(type=rt.Name("all"))
        sme.SetMtlInParamEditor(made[0][0])
    except Exception as exc:
        print("[PBR Builder] Slate framing:",exc)
    return title


def assign(rt, mat):
    """Puts the material on the selected objects. Returns (how many, how many refused it)."""
    import pymxs
    objects = [o for o in list(rt.selection) if rt.superClassOf(o) == rt.GeometryClass]
    done = 0
    with pymxs.undo(True, "PBR Material Builder"):
        for o in objects:
            try:
                o.material = mat
                done += 1
            except Exception as exc:                  # an XRef, for example
                print("[PBR Builder]", o.name, exc)
    return done, len(objects)-done


def physical_bitmap(rt, channel, path, label):
    def bitmap(filename):
        tex = rt.Bitmaptexture()
        tex.name = label
        if space(channel,Path(filename)) == "sRGB":
            tex.filename = filename
        else:
            tex.bitmap = rt.openBitmap(filename, gamma=1.0)
        return tex

    if "<UDIM>" not in path:
        return bitmap(path)
    pattern = Path(path)
    rx = re.compile(re.escape(pattern.name).replace("<UDIM>",r"(1\d{3})"))
    files = sorted((int(m.group(1)),p) for p in pattern.parent.iterdir()
                   if (m := rx.fullmatch(p.name)) and p.is_file())
    if not files:
        raise ValueError("No tiles found for " + path)
    tex = rt.MultiTile()
    tex.name = label
    tex.PatternFormat = rt.Name("Custom")
    api = getattr(tex,"MultiTiles",None) or tex
    for i,(tile,p) in enumerate(files,1):
        if api.tileCount() < i:
            api.addTile()
        image = bitmap(str(p))
        image.name = label+"_"+str(tile)
        api.setTileTexmap(i,image)
        v,u = divmod(tile-1001,10)
        api.setTileUOffset(i,u)
        api.setTileVOffset(i,v)
        if (api.getTileUOffset(i),api.getTileVOffset(i)) != (u,v):
            raise RuntimeError("Could not position tile "+str(tile))
    return tex


def build_physical(rt,name,paths,flip,height,glow=1.0):
    mat = make(rt,"Physical_Material","PhysicalMaterial")
    mat.name = name
    maps = textures(rt,name,paths,lambda ch,path,label: physical_bitmap(rt,ch,path,label))
    if "Emissive" in maps:
        put(rt,mat,"emission",1.0)
        put(rt,mat,"emit_color_map",maps["Emissive"])
        put(rt,mat,"emit_luminance",1500.0*glow)
    for ch,slot in (("BaseColor","base_color_map"),("Metallic","metalness_map"),
                    ("Reflection","refl_color_map"), ("Roughness","roughness_map"),("Glossiness","roughness_map"),("Opacity","cutout_map")):
        if ch in maps:
            put(rt,mat,slot,maps[ch])
    warnings = []
    if "Glossiness" in maps and not put(rt,mat,"roughness_inv",True,False):
        warnings.append("Set the material's Roughness to Inv: this set has glossiness.")
    if "Normal" in maps:
        normal = rt.Normal_Bump()
        normal.name = name+"_NormalBump"
        normal.normal_map = maps["Normal"]
        normal.flipgreen = flip
        if "Height" in maps:
            normal.bump_map = maps["Height"]
            normal.bump_spin = height
        maps["NormalBump"] = normal
        mat.bump_map = normal
        mat.bump_map_amt = 1.0
    elif "Height" in maps:
        mat.bump_map = maps["Height"]
        mat.bump_map_amt = height
    return mat,maps,warnings


def uber_bitmap(rt, channel, path, label):
    """The OSL Uber Bitmap, which reads a UDIM set in one node. None if this Max doesn't have it."""
    folder = Path(str(rt.execute("getDir #maxroot"))) / "OSL"
    shader = next((folder/f for f in ("UberBitmap2b.osl","UberBitmap2.osl","UberBitmap.osl") if (folder/f).is_file()), None)
    if shader is None or getattr(rt,"OSLMap",None) is None:
        return None
    tex = rt.OSLMap()
    tex.name = label
    tex.OSLPath = str(shader)
    tex.OSLAutoUpdate = True
    put(rt,tex,"Filename",path)
    put(rt,tex,"UDIM",1)
    put(rt,tex,"AutoGamma",1 if space(channel,Path(path)) == "sRGB" else 0)
    return tex


def build_openpbr(rt,name,paths,flip,height,glow=1.0):
    """Max's own OpenPBR: V-Ray and Arnold render it, and the USD exporter takes it. Its UDIMs have to be OSL for that."""
    mat = make(rt,"OpenPBR_Material")
    mat.name = name
    warnings = []
    def load(ch,path,label):
        tex = uber_bitmap(rt,ch,path,label) if "<UDIM>" in path else None
        if "<UDIM>" in path and tex is None and not warnings:
            warnings.append("Uber Bitmap not found: the UDIMs use Multi Tile, which USD may not export.")
        return tex if tex is not None else physical_bitmap(rt,ch,path,label)
    maps = textures(rt,name,paths,load)
    if "Emissive" in maps:
        put(rt,mat,"emission_weight",1.0)
        put(rt,mat,"emission_color_map",maps["Emissive"])
        put(rt,mat,"emission_luminance",1000.0*glow)
    for ch,slot in (("BaseColor","base_color_map"),("Metallic","base_metalness_map"),("Reflection","specular_color_map"),
                    ("Roughness","specular_roughness_map"),("Opacity","geometry_opacity_map")):
        if ch in maps:
            put(rt,mat,slot,maps[ch])
    if "Glossiness" in maps:                          # OpenPBR has no inverted roughness
        invert = rt.Output()
        invert.name = name+"_Roughness"
        invert.map1 = maps["Glossiness"]
        invert.output.invert = True
        maps["Inverted"] = invert
        put(rt,mat,"specular_roughness_map",invert)
    if "Normal" in maps:
        normal = rt.Normal_Bump()
        normal.name = name+"_NormalBump"
        normal.normal_map = maps["Normal"]
        normal.flipgreen = flip
        if "Height" in maps:
            normal.bump_map = maps["Height"]
            normal.bump_spin = height
        maps["NormalBump"] = normal
        put(rt,mat,"bump_map",normal)
        put(rt,mat,"bump_map_amt",1.0)
    elif "Height" in maps:
        put(rt,mat,"bump_map",maps["Height"])
        put(rt,mat,"bump_map_amt",height)
    return mat,maps,warnings


def materialx(name, paths, opengl, folder, glow=1.0):
    """The text of a .mtlx with an OpenPBR surface. folder: where it is saved; the textures are written relative to it.
    Height is left out: its amount in Max doesn't mean the same elsewhere."""
    ident = lambda s: re.sub(r"^(?=\d)", "_", re.sub(r"\W", "_", s, flags=re.A)) or "material"
    name = ident(name)
    root = ET.Element("materialx", version="1.39", colorspace="lin_rec709")
    graph = ET.SubElement(root, "nodegraph", name="NG_"+name)
    links = []

    def node(kind, label, type, **inputs):
        """inputs: name=(type, value) or name=(type, node)."""
        n = ET.SubElement(graph, kind, name=label, type=type)
        for key,(t,value) in inputs.items():
            ET.SubElement(n, "input", {"name":key, "type":t, **({"nodename":value.get("name")} if isinstance(value,ET.Element) else {"value":value})})
        return n

    def image(ch, type):
        part = getattr(paths[ch], "part", None)
        if part is not None:                          # one file, and a channel of it for each map
            packed = graph.find("image[@name='Packed']")
            if packed is None:
                packed = node("image", "Packed", "vector3", file=("filename", relative(ch)))
            return node("extract", ch, "float", **{"in":("vector3",packed), "index":("integer",str(part))})
        n = node("image", ch, type, file=("filename", relative(ch)))
        if type == "color3":                          # an EXR goes in as it is, as in Max
            n[0].set("colorspace", "srgb_texture" if space(ch,Path(paths[ch])) == "sRGB" else "none")
        return n

    def relative(ch):
        try:
            path = os.path.relpath(paths[ch], folder)
        except ValueError:                            # another drive
            path = str(paths[ch])
        return path.replace("\\","/")

    for ch,slot,type in (("BaseColor","base_color","color3"),("Metallic","base_metalness","float"),("Reflection","specular_color","color3"),
                         ("Roughness","specular_roughness","float"),("Opacity","geometry_opacity","float"),("Emissive","emission_color","color3")):
        if ch in paths:
            links.append((slot,type,image(ch,type)))
    if "Glossiness" in paths:
        links.append(("specular_roughness","float",node("invert","Glossiness_invert","float",**{"in":("float",image("Glossiness","float"))})))
    if "Normal" in paths:
        n = image("Normal","vector3")
        if not opengl:                                # MaterialX reads OpenGL normals: the opposite of Max
            n = node("multiply","Normal_flip","vector3",in1=("vector3",n),in2=("vector3","1, -1, 1"))
            n = node("add","Normal_flip_offset","vector3",in1=("vector3",n),in2=("vector3","0, 1, 0"))
        links.append(("geometry_normal","vector3",node("normalmap","Normal_map","vector3",**{"in":("vector3",n)})))
    surface = ET.SubElement(root, "open_pbr_surface", name="SR_"+name, type="surfaceshader")
    for slot,type,n in links:
        ET.SubElement(graph, "output", name=slot+"_out", type=type, nodename=n.get("name"))
        ET.SubElement(surface, "input", name=slot, type=type, nodegraph="NG_"+name, output=slot+"_out")
    if "Emissive" in paths:
        ET.SubElement(surface, "input", name="emission_luminance", type="float", value="%g" % (1000*glow))
    material = ET.SubElement(root, "surfacematerial", name=name, type="material")
    ET.SubElement(material, "input", name="surfaceshader", type="surfaceshader", nodename="SR_"+name)
    if not links:
        root.remove(graph)
    ET.indent(root)
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


ENGINES = {"V-Ray":build_vray, "3ds Max Physical":build_physical, "OpenPBR":build_openpbr}
CLASSES = {"V-Ray":"VRayMtl", "OpenPBR":"OpenPBR_Material"}          # listed only if this Max has them


# Where each map goes, as the material's interface names it
SLOTS = {"V-Ray": dict(BaseColor="Diffuse", Reflection="Reflect", Roughness="Roughness", Glossiness="Glossiness", Metallic="Metalness",
                       Normal="Bump · VRayNormalMap", Height="Bump", Opacity="Opacity", Emissive="Self-illumination"),
         "3ds Max Physical": dict(BaseColor="Base Color", Reflection="Reflection Color", Roughness="Roughness", Glossiness="Roughness, inverted",
                                  Metallic="Metalness", Normal="Bump · Normal Bump", Height="Bump", Opacity="Cutout", Emissive="Emission Color"),
         "OpenPBR": dict(BaseColor="Base Color", Reflection="Specular Color", Roughness="Specular Roughness", Glossiness="Roughness, inverted",
                         Metallic="Base Metalness", Normal="Bump · Normal Bump", Height="Bump", Opacity="Opacity", Emissive="Emission Color")}
SWATCH = dict(BaseColor="#cf8d5c", Reflection="#e6e6e6", Roughness="#8f8f8f", Glossiness="#b4b4b4", Metallic="#9db3bd", Normal="#8583f0",
              Height="#777777", Opacity="#5a5a5a", Emissive="#f2c14e")
HINTS = dict(BaseColor="…_BaseColor, …_Albedo, …_Diffuse", Reflection="…_Reflection, …_Refl", Roughness="…_Roughness, …_Glossiness",
             Metallic="…_Metallic, …_Metalness", Normal="…_NormalDX, …_NormalGL, …_Normal", Height="…_Height, …_Bump, …_Displacement",
             Opacity="…_Opacity, …_Alpha", Emissive="…_Emissive, …_Emission")
CHANNEL, FILE = QtCore.Qt.UserRole + 11, QtCore.Qt.UserRole + 12     # of a row of the list, for its menu
OK, WARN, BAD = "#82c693", "#efb75a", "#f28378"
STYLE = look.STYLE + """
QDialog {background:#282828; color:#dedede; font-family:"Segoe UI","Tahoma",sans-serif; font-size:9pt;}
QFrame#card QLineEdit, QFrame#card QComboBox, QDoubleSpinBox {min-height:18px;}
QFrame#card QLineEdit:focus, QDoubleSpinBox:focus {border-color:#4ec9c9;}
QComboBox QAbstractItemView {background:#262626; color:#ddd; selection-background-color:#265460; border:1px solid #444;}
QDoubleSpinBox {background:#212121; color:#ddd; border:1px solid #444; border-radius:3px; padding:3px 6px; font-size:9pt;}
QDoubleSpinBox:disabled {color:#707070;}
QCheckBox {color:#dedede; spacing:7px; font-size:9pt;}
QCheckBox:disabled {color:#707070;}
QCheckBox::indicator {width:12px; height:12px; border:1px solid #5a5a5a; border-radius:2px; background:#212121;}
QCheckBox::indicator:checked {background:#277d8a; border-color:#4ec9c9;}
QCheckBox::indicator:disabled {border-color:#444; background:#2a2a2a;}
QMenu {background:#2b2b2b; color:#dedede; border:1px solid #4a4a4a; padding:4px;}
QMenu::item {padding:5px 22px 5px 12px; border-radius:3px;}
QMenu::item:selected {background:#265460;}
QMenu::item:disabled {color:#8a8a8a;}
QMenu::separator {height:1px; background:#444; margin:4px 6px;}
QSlider::groove:horizontal {height:3px; background:#444; border-radius:1px;}
QSlider::sub-page:horizontal {background:#3d6d75; border-radius:1px;}
QSlider::handle:horizontal {background:#a0a0a0; width:10px; margin:-5px 0; border-radius:5px;}
QSlider::handle:horizontal:hover {background:#fff;}
QSlider::handle:horizontal:disabled {background:#505050;}
QSlider::sub-page:horizontal:disabled {background:#444;}
QScrollBar:vertical {background:#1e2021; width:12px; margin:0;}
QScrollBar::handle:vertical {background:#277d8a; min-height:28px; border-radius:4px; margin:2px;}
QScrollBar::handle:vertical:hover {background:#4ec9c9;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:transparent;}
QScrollBar::add-line, QScrollBar::sub-line {height:0; width:0;}
QWidget#footer QPushButton#ok_btn:disabled {background:#2a2a2a; border-color:#3a3a3a; color:#707070;}
"""


def space(channel, path):
    return "sRGB" if channel in COLOR and path.suffix.lower() not in (".exr", ".hdr") else "Raw"


def swatch(channel, on):
    """A small ball of the map's colour; an empty ring when the set doesn't have it."""
    pm = QtGui.QPixmap(32, 32)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    if on:
        c = QtGui.QColor(SWATCH[channel])
        g = QtGui.QRadialGradient(6, 5, 9)
        for at, color in ((0, c.lighter(145)), (.55, c), (1, c.darker(210))):
            g.setColorAt(at, color)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(g)
    else:
        p.setPen(QtGui.QPen(QtGui.QColor("#5c5c5c"), 1))
    p.drawEllipse(QtCore.QRectF(2.5, 2.5, 11, 11))
    p.end()
    return QtGui.QIcon(pm)


class Builder(W.QDialog):
    def __init__(self, parent=None, icon=None):
        super().__init__(parent)
        self.setObjectName("pbr_builder")
        self.setWindowTitle(look.title("PBR Material Builder"))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowMinMaxButtonsHint)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(620, 700)
        self.setAcceptDrops(True)
        self.settings = QtCore.QSettings("StudioToolbar","PBRMaterialBuilder")
        self.plan = self.auto = None                  # auto: as it was read, before the changes by hand
        self.picks = {}                               # {set: {channel: file or None}}
        self.created = ""
        self._typed = QtCore.QTimer(self, singleShot=True, interval=400)
        self._typed.timeout.connect(self._scan_typed)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        outer.addWidget(look.header(None, "PBR Material Builder", "A V-Ray, Physical or OpenPBR material in Slate, or a MaterialX file, from a folder of textures", icon))
        body = W.QVBoxLayout()
        body.setContentsMargins(16,14,16,14)
        body.setSpacing(10)
        outer.addLayout(body,1)

        # textures
        col = look.card(body, "Textures")
        form = self._form(col)
        row = W.QHBoxLayout()
        row.setSpacing(6)
        self.folder = W.QLineEdit()
        self.folder.setPlaceholderText("Paste a path, or drop a folder on this window")
        self.folder.textChanged.connect(self.invalidate)
        self.folder.editingFinished.connect(self.scan)
        self.folder.returnPressed.connect(lambda: self.scan(True))
        self.folder.setToolTip("Enter reads the folder again")
        row.addWidget(self.folder,1)
        row.addWidget(self._button("Browse…", self.browse))
        form.addRow(self._label("Folder"),row)
        self.sets = W.QComboBox()
        self.sets.setToolTip("This folder has the textures of several materials")
        self.sets.activated.connect(lambda *_: self.scan(True, self.sets.currentData()))
        self.sets_lbl = self._label("Set")
        form.addRow(self.sets_lbl,self.sets)

        # maps: always every channel, so what is missing shows too
        self.view = look.RigTree(["Map","Color","File","Goes to"],(150,74,250,170),stretch=(2,))
        self.view.setFocusPolicy(QtCore.Qt.NoFocus)
        self.view.setSelectionMode(W.QAbstractItemView.NoSelection)
        self.view.itemClicked.connect(self._row_clicked)
        box = look.card(body, "Maps")
        body.setStretchFactor(box.parentWidget(),1)
        box.addWidget(self.view,1)
        self.info = W.QLabel()
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        self.info.setTextFormat(QtCore.Qt.PlainText)
        box.addWidget(self.info)

        # material
        col = look.card(body, "Material")
        form = self._form(col)
        from pymxs import runtime as rt
        row = W.QHBoxLayout()
        row.setSpacing(6)
        self.name = W.QLineEdit()
        self.name.setPlaceholderText("Material name")
        self.engine = W.QComboBox()
        for key in ENGINES:
            if key not in CLASSES or getattr(rt,CLASSES[key],None) is not None:
                self.engine.addItem(key)
        self.engine.setCurrentText(self.settings.value("engine","V-Ray"))
        self.engine.setMinimumWidth(150)
        self.engine.setToolTip("OpenPBR is the one to choose for USD. V-Ray and Arnold render it too")
        row.addWidget(self.name,1)
        row.addWidget(self.engine)
        form.addRow(self._label("Name"),row)
        row = W.QHBoxLayout()
        self.flip = W.QCheckBox("OpenGL, flip green")
        self.flip.setToolTip("Max reads DirectX normals. OpenGL ones need their green channel flipped")
        self.flip_from = W.QLabel()
        self.flip_from.setObjectName("dim")
        row.addWidget(self.flip)
        row.addSpacing(8)
        row.addWidget(self.flip_from,1)
        form.addRow(self._label("Normal"),row)
        row = W.QHBoxLayout()
        row.setSpacing(10)
        self.bump = W.QDoubleSpinBox()
        self.bump.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.bump.setFixedWidth(64)
        self.bump.setRange(0,1)
        self.bump.setSingleStep(.01)
        self.bump.setValue(.10)
        self.bump.setToolTip("Secondary bump strength. Zero keeps the map connected with no effect.")
        self.slider = W.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0,100)
        self.slider.setValue(10)
        self.slider.valueChanged.connect(lambda v: self.bump.setValue(v/100))
        self.bump.valueChanged.connect(lambda v: self.slider.setValue(round(v*100)))
        row.addWidget(self.bump)
        row.addWidget(self.slider,1)
        form.addRow(self._label("Height bump"),row)

        self.glow = W.QDoubleSpinBox()
        self.glow.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.glow.setFixedWidth(64)
        self.glow.setRange(0,10000)
        self.glow.setValue(1)
        self.glow.setToolTip("Multiplies the light of the emissive map")
        self.glow_lbl = self._label("Emission ×")
        form.addRow(self.glow_lbl,self.glow)
        self.assign = W.QCheckBox("Put it on the selected objects")
        self.assign.setToolTip("With Create in Slate. It can be undone. Create all doesn't touch the objects")
        self.assign.setChecked(str(self.settings.value("assign","false")).lower() == "true")
        form.addRow(self._label("Objects"),self.assign)

        foot = W.QWidget()
        foot.setObjectName("footer")
        rows = W.QVBoxLayout(foot)
        rows.setContentsMargins(16,10,16,12)
        rows.setSpacing(8)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(QtCore.Qt.PlainText)
        rows.addWidget(self.note)
        line = W.QHBoxLayout()
        line.setSpacing(8)
        rows.addLayout(line)
        line.addStretch()
        line.addWidget(self._button("Close", self.close))
        self.mtlx = self._button("Save .mtlx…", self.save_mtlx)
        self.mtlx.setToolTip("The same textures as a MaterialX file with an OpenPBR surface, for Houdini, Maya and others.\nNothing is created in the scene")
        line.addWidget(self.mtlx)
        self.all = self._button("Create all", self.build_all)
        self.all.setToolTip("A material for each set of the folder, in one Slate view.\nThe ones the scene already has are left as they are")
        line.addWidget(self.all)
        self.go = self._button("Create in Slate", self.build)
        self.go.setObjectName("ok_btn")
        self.go.setToolTip("In a Slate view of its own. The materials of the scene stay as they are")
        line.addWidget(self.go)
        outer.addWidget(foot)

        self.engine.currentTextChanged.connect(self.fill)
        for signal in (self.engine.currentTextChanged, self.name.textChanged, self.flip.toggled, self.bump.valueChanged, self.glow.valueChanged, self.assign.toggled):
            signal.connect(self.ready)
        self.fill()
        geometry = self.settings.value("geometry")
        restored = bool(geometry is not None and self.restoreGeometry(geometry))
        look.fit(self, 780, (self.width(),self.height()) if restored else (780,820), positioned=restored)

    # ── pieces ──
    @staticmethod
    def _button(text, slot):
        b = W.QPushButton(text)
        b.setAutoDefault(False)                       # Enter in a field never creates the material
        b.clicked.connect(lambda *_: slot())
        return b

    @staticmethod
    def _label(text):
        w = W.QLabel(text)
        w.setObjectName("formlabel")
        w.setMinimumSize(74,24)
        return w

    @staticmethod
    def _form(col):
        form = W.QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        col.addLayout(form)
        return form

    def say(self, text="", color=OK):
        self.note.setStyleSheet("color:%s; font-size:9pt;" % color)
        self.note.setText(text)
        self.note.setToolTip("")
        self.note.setVisible(bool(text))

    # ── folder ──
    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        path = next((Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()), None)
        if path is not None:
            e.acceptProposedAction()
            self.take(path if path.is_dir() else path.parent)

    def take(self, path):
        self.folder.setText(str(path))
        self.scan()

    def invalidate(self):
        self.plan = self.auto = None
        self.picks = {}
        self.fill()
        self._typed.start()

    def _scan_typed(self):
        """Pasted or typed, without Enter: only once it is a folder."""
        try:
            if self.plan is None and Path(self._path()).is_dir() and self._path():
                self.scan()
        except (ValueError,OSError):
            pass

    def _path(self):
        return self.folder.text().strip().strip('"')

    def browse(self):
        path = W.QFileDialog.getExistingDirectory(self,"Choose PBR textures",self.settings.value("last",""))
        if path:
            self.take(path)

    def scan(self, again=False, which=None):
        """again: even if this folder was already read."""
        if self.plan is not None and not again:
            return
        self._typed.stop()
        if not self._path():
            return
        if again and which is None and self.sets.isEnabled() and self.plan is not None:
            which = self.plan["prefix"]
        try:
            self.auto = discover(self._path(), which)
            self.plan = plan = self._adjusted(self.auto)
        except (ValueError,OSError) as exc:
            self.plan = self.auto = None
            self.fill(str(exc))
            return
        maps = plan["maps"]
        if not self.name.isModified() or not self.name.text().strip():
            self.name.setText((plan["prefix"] or plan["folder"].name)+"_MTL")
        self.flip.setChecked("Normal" in maps and not plan["dx"])
        self.fill()

    def _adjusted(self, plan):
        picks = self.picks.get(plan["prefix"].casefold(), {})
        return adjust(plan, {ch: p for ch, p in picks.items() if p is None or Path(p).is_file()})

    def pick(self, channel, path):
        """A map changed by hand. path: a file, None to leave it out, or "" to go back to the one that was read."""
        picks = self.picks.setdefault(self.auto["prefix"].casefold(), {})
        picks.pop(channel, None)
        if path != "":
            picks[channel] = path
        before = self.plan["maps"].get("Normal")
        try:
            self.plan = self._adjusted(self.auto)
        except (ValueError,OSError) as exc:
            picks.pop(channel, None)
            self.say(str(exc),BAD)
            return
        if self.plan["maps"].get("Normal") != before:
            self.flip.setChecked("Normal" in self.plan["maps"] and not self.plan["dx"])
        self.fill()

    def _row_clicked(self, it, *_):
        menu = self.row_menu(it)
        if menu is not None:
            menu.exec(QtGui.QCursor.pos())

    def row_menu(self, it):
        """What can be done with a row: choose the file of a map, or the map of a file that isn't used."""
        ch, file = it.data(0,CHANNEL), it.data(0,FILE)
        if not self.plan or not (ch or file):
            return None
        menu = W.QMenu(self)
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        add = lambda text, path, c=ch: menu.addAction(text).triggered.connect(lambda *_: self.pick(c,path))
        if file:
            menu.addAction("Use it as").setEnabled(False)
            for c in CHANNELS:
                add(c, file, c)
            return menu
        menu.addAction("Choose file…").triggered.connect(lambda *_: self._choose_file(ch))
        names = {}
        for path,_ in self.plan["unused"]:
            names.setdefault(TILE.sub("<UDIM>",path.stem)+path.suffix, path)
        for name,path in list(names.items())[:15]:
            add("Use "+name.replace("&","&&"), str(path))
        picked = self.picks.get(self.auto["prefix"].casefold(), {})
        if ch in self.plan["maps"] or ch in picked:
            menu.addSeparator()
        if ch in self.plan["maps"]:
            add("Leave it out", None)
        if ch in picked:
            add("Back to automatic", "")
        return menu

    def _choose_file(self, channel):
        path,_ = W.QFileDialog.getOpenFileName(self,"Choose the %s map" % channel,str(self.plan["folder"]),"Images (%s)" % " ".join("*."+e for e in EXT))
        if path:
            self.pick(channel,path)

    def fill(self, error=""):
        """The list and what can be changed, from the set that was read."""
        plan = self.plan
        maps = plan["maps"] if plan else {}
        picks = self.picks.get(self.auto["prefix"].casefold(), {}) if plan else {}
        slots = SLOTS[self.engine.currentText()]
        self.view.begin()
        for ch in CHANNELS:
            files = maps.get(ch)
            if files is None and ch == "Glossiness" or files is None and ch == "Roughness" and "Glossiness" in maps:
                continue
            if files:
                first = next(iter(files.values()))
                name = first.name if len(files) == 1 else TILE.sub("<UDIM>",first.stem)+first.suffix
                texts = [ch, space(ch,first), name + ("  ·  %d tiles" % len(files) if len(files) > 1 else ""), slots[ch]]
                if ch == "Height" and "Normal" in maps:
                    texts[3] = slots["Normal"]
                if ch in plan["parts"]:
                    texts[3] += " · %s" % ("red","green","blue")[plan["parts"][ch]]
                if ch in picks:
                    texts[2] += "  ·  by hand"
            elif ch in picks:
                texts = [ch, "", "Left out by hand", ""]
            else:
                texts = [ch, "", "Not in this set" if plan else HINTS[ch], ""]
                if plan and ch == "Reflection" and self.engine.currentText() == "V-Ray":
                    texts[2:] = ["Not in this set: white", slots[ch]]
            it = self.view.row(None, texts, ch, swatch(ch,bool(files)))
            it.setData(1, look.TAG, bool(files))
            it.setData(0, CHANNEL, ch)
            if files:
                it.setToolTip(2, "\n".join(str(p) for p in files.values()))
            else:
                for c in (0,2,3):
                    it.setForeground(c, QtGui.QColor("#7d7d7d"))
        unused = {}                                   # the tiles of a UDIM are one row
        for path,why in plan["unused"] if plan else []:
            unused.setdefault((TILE.sub("<UDIM>",path.stem)+path.suffix,why),[]).append(path)
        if unused:
            head = self.view.row(None, ["Not used","","%d map%s" % (len(unused),"" if len(unused) == 1 else "s"),""], "Not used")
            for (name,why),files in unused.items():
                text = files[0].name if len(files) == 1 else "%s  ·  %d tiles" % (name,len(files))
                it = self.view.row(head, ["","",text,why], name)
                it.setForeground(2, QtGui.QColor("#a2a2a2"))
                it.setToolTip(2, "\n".join(map(str,files)))
                it.setData(0, FILE, str(files[0]))
            self.view.fold(head, True)
        self.view.end()

        sets = plan["sets"] if plan else []
        if plan:
            self.sets.clear()
            for name in sets:
                self.sets.addItem(name or plan["folder"].name, name)
            self.sets.setCurrentIndex([n.casefold() for n in sets].index(plan["prefix"].casefold()))
        # an error in one set keeps the others at hand
        many = len(sets) > 1 or bool(error) and self.sets.count() > 1
        self.sets.setVisible(many)
        self.sets_lbl.setVisible(many)
        self.all.setVisible(len(sets) > 1)
        self.all.setText("Create all (%d)" % len(sets))
        text, color = error, BAD
        if plan and not maps and not picks:
            text, color = "No map was recognized by its name. Click on a map, or on a file, to choose by hand.", WARN
        elif plan:
            mixed = any(len({p.parent for p in fs.values()})>1 for fs in maps.values())
            text = "Partial set. Mixed tiles will be copied to _LookdevUDIM next to Paint." if mixed else "Click on a map to change its file or leave it out"
            color = WARN if mixed else "#8f8f8f"
        self.info.setText(text)
        self.info.setStyleSheet("color:%s;" % color)
        self.info.setVisible(bool(text))
        self.flip.setEnabled("Normal" in maps)
        known = plan["normal"] if plan and "Normal" in maps else None
        self.flip_from.setText({"dx":"DirectX, from the file name","gl":"OpenGL, from the file name",
                                "":"The file name doesn't say which: check it"}.get(known,""))
        self.flip_from.setStyleSheet("color:%s;" % (WARN if known == "" else "#9b9b9b"))
        self.bump.setEnabled("Height" in maps)
        self.slider.setEnabled("Height" in maps)
        for w in (self.glow,self.glow_lbl):
            w.setVisible("Emissive" in maps)
        self.ready()

    def ready(self, *_):
        """Something changed since the last material: Create is on again."""
        for b in (self.go,self.mtlx,self.all):
            b.setEnabled(bool(self.plan and self.plan["maps"] and self.name.text().strip()))
        self.say()

    # ── material ──
    def build(self):
        from pymxs import runtime as rt
        name = self.name.text().strip()
        if not name or not self.plan or not self.plan["maps"]:
            self.name.setFocus()
            return
        if name.casefold() in self._scene_names(rt):
            self.say("The scene already has a material called %s. Choose another name." % name, WARN)
            self.name.setFocus()
            self.name.selectAll()
            return
        self.go.setEnabled(False)
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            paths = resolve(self.plan)
            mat,maps,warnings = self._make(rt,name,paths,self.flip.isChecked())
            title = slate(rt,[(mat,maps)])
            self.created = "Created %s in Slate · %d map%s" % (title,len(paths),"" if len(paths) == 1 else "s")
            if self.assign.isChecked():
                done,refused = assign(rt,mat)
                if done:
                    self.created += " · on %d object%s" % (done,"" if done == 1 else "s")
                else:
                    warnings = warnings + ["Nothing selected to put it on."] if not refused else warnings
                if refused:
                    warnings = warnings + ["%d object%s didn't take it." % (refused,"" if refused == 1 else "s")]
            self._remember()
            print("[PBR Builder]",self.created,paths)
        except Exception as exc:
            print("[PBR Builder]",traceback.format_exc())
            self.go.setEnabled(True)
            self.say(str(exc),BAD)
            return
        finally:
            W.QApplication.restoreOverrideCursor()
        self.name.setModified(False)                  # the next set brings its own name
        self.say("\n".join([self.created]+warnings), WARN if warnings else OK)

    @staticmethod
    def _scene_names(rt):
        return {str(m.name).casefold() for m in rt.sceneMaterials if m is not None}

    def _make(self, rt, name, paths, flip):
        return ENGINES[self.engine.currentText()](rt,name,paths,flip,self.bump.value(),self.glow.value())

    def _remember(self):
        for key,value in (("engine",self.engine.currentText()),("last",str(Path(self.plan["folder"]).parent)),
                          ("assign","true" if self.assign.isChecked() else "false")):
            self.settings.setValue(key,value)

    def build_all(self):
        """A material for each set. One that fails doesn't stop the others."""
        from pymxs import runtime as rt
        if not self.plan:
            return
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        made, problems = [], []
        try:
            names = self._scene_names(rt)
            for which in self.plan["sets"]:
                current = which.casefold() == self.plan["prefix"].casefold()
                name = self.name.text().strip() if current else (which or self.plan["folder"].name)+"_MTL"
                if name.casefold() in names:
                    problems.append("%s: already in the scene" % name)
                    continue
                try:
                    plan = self.plan if current else self._adjusted(discover(self._path(),which))
                    if not plan["maps"]:
                        continue
                    flip = self.flip.isChecked() if current else "Normal" in plan["maps"] and not plan["dx"]
                    mat,maps,warnings = self._make(rt,name,resolve(plan),flip)
                except Exception as exc:
                    print("[PBR Builder]",traceback.format_exc())
                    problems.append("%s: %s" % (name,str(exc).splitlines()[0] if str(exc) else "failed"))
                    continue
                names.add(name.casefold())
                made.append((mat,maps))
                problems += ["%s: %s" % (name,w) for w in warnings]
                if "Normal" in plan["maps"] and not plan["normal"] and not current:
                    problems.append("%s: check if its normal is OpenGL" % name)
            if made:
                slate(rt,made,self.plan["folder"].name)
                self._remember()
        except Exception as exc:
            print("[PBR Builder]",traceback.format_exc())
            self.say(str(exc),BAD)
            return
        finally:
            W.QApplication.restoreOverrideCursor()
        if made:
            self.go.setEnabled(False)
            self.all.setEnabled(False)
        for p in problems:
            print("[PBR Builder]",p)
        more = ["and %d more, in the Listener" % (len(problems)-2)] if len(problems) > 2 else []
        self.say("\n".join(["Created %d of %d materials in Slate" % (len(made),len(self.plan["sets"]))]+problems[:2]+more), WARN if problems else OK)
        self.note.setToolTip("\n".join(problems))

    def save_mtlx(self):
        name = re.sub(r'[\\/:*?"<>|]', "_", self.name.text().strip())
        path,_ = W.QFileDialog.getSaveFileName(self,"Save MaterialX",str(Path(self.plan["folder"])/(name+".mtlx")),"MaterialX (*.mtlx)")
        if not path:
            return
        path = Path(path if path.lower().endswith(".mtlx") else path+".mtlx")
        try:
            paths = resolve(self.plan)
            path.write_text(materialx(self.name.text().strip(),paths,self.flip.isChecked(),str(path.parent),self.glow.value()),encoding="utf-8")
        except (ValueError,OSError) as exc:
            self.say(str(exc),BAD)
            return
        print("[PBR Builder] Saved",path)
        self.say("Saved %s" % path.name + ("\nWithout the height map" if "Height" in paths else ""))

    def done(self, result):
        """The X, Close and Escape all end here. Never close() from reject(): Qt calls reject() to close, and it would stay open."""
        self.settings.setValue("geometry",self.saveGeometry())
        super().done(result)


def show(icon=None):
    """One window, that leaves Max free. If it is already open, brings it to the front."""
    app = W.QApplication.instance()
    for w in app.topLevelWidgets():
        if w.objectName() == "pbr_builder" and w.isVisible():
            w.showNormal() if w.isMinimized() else None
            w.raise_()
            w.activateWindow()
            return w
    try:
        import qtmax
        parent = qtmax.GetQMaxMainWindow()
    except (ImportError, AttributeError):
        parent = W.QApplication.activeWindow()
    dialog = Builder(parent, icon)
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    app._pbr_builder = dialog                         # run as a script, nothing else would keep it alive
    dialog.show()
    return dialog


if __name__ == "__main__":
    show(globals().get("PBR_ICON"))
