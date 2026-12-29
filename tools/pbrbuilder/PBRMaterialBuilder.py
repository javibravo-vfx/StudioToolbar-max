"""PBR Material Builder for 3ds Max 2025+.
Run this file directly with Scripting > Run Script or through Studio Toolbar.
"""
from PySide6 import QtCore, QtGui, QtWidgets as W
import traceback
from pathlib import Path
import hashlib
import re
import shutil
import sys
import tempfile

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
}
ALIASES = {key: ch for ch, names in CHANNELS.items() for key in names.split()}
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
    for count in (2, 1):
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

    maps, tokens = {}, {}
    for channel in CHANNELS:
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
    coverage = {tuple(files) for files in maps.values() if "" not in files}
    if len(coverage) > 1:
        every = sorted({t for files in coverage for t in files})
        raise ValueError("Incomplete UDIM coverage.\n" + "\n".join(
            "%s has no %s" % (ch, ", ".join(t for t in every if t not in files))
            for ch, files in maps.items() if "" not in files and len(files) < len(every)))
    token = tokens.get("Normal", "")
    return dict(folder=folder, maps=maps, prefix=chosen[0]["prefix"], unused=unused,
                sets=[sets[k][0]["prefix"] for k in order], dx=token in DX, normal="dx" if token in DX else "gl" if token in GL else "")


def resolve(plan):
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


def build_vray(rt, name, paths, flip, height):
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
    maps = {}
    for channel,path in paths.items():
        tex = make(rt, "VRayBitmap","VRayHDRI")
        tex.name = name+"_"+channel
        put(rt,tex,"HDRIMapName filename",path)
        color = channel in ("BaseColor","Reflection")
        srgb = color and not path.lower().endswith((".exr",".hdr"))
        put(rt,tex,"color_space transfer_function",2 if srgb else 0)
        if not put(rt,tex,"rgb_color_space rgb_primaries color_space_primaries",1 if srgb else 3,False):
            warnings.add("Check bitmap RGB primaries in this V-Ray version (sRGB for color PNGs, Raw for data).")
        put(rt,tex,"map_channel",1,False)
        maps[channel] = tex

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


def slate(rt, mat, maps):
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
    title = mat.name
    i = 2
    while title.casefold() in names:
        title = "%s (%d)" % (mat.name,i)
        i += 1
    index = sme.CreateView(title)
    if not index or index < 1:
        raise RuntimeError("Cannot create Slate view.")
    try:
        sme.activeView = index
        view = sme.GetView(index)
        for i,(ch,tex) in enumerate(maps.items()):
            x,y = (360,620) if ch=="NormalBump" else (0,i*220)
            create(view,tex,x,y)
        create(view,mat,720,0)
    except Exception:
        sme.DeleteView(index,False)
        raise
    try:
        view.ZoomExtents(type=rt.Name("all"))
        sme.SetMtlInParamEditor(mat)
    except Exception as exc:
        print("[PBR Builder] Slate framing:",exc)
    return title

def physical_bitmap(rt, channel, path, label):
    def bitmap(filename):
        tex = rt.Bitmaptexture()
        tex.name = label
        if channel in ("BaseColor","Reflection") and not filename.lower().endswith((".exr", ".hdr")):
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


def build_physical(rt,name,paths,flip,height):
    mat = make(rt,"Physical_Material","PhysicalMaterial")
    mat.name = name
    maps = {ch:physical_bitmap(rt,ch,path,name+"_"+ch) for ch,path in paths.items()}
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


ENGINES = {"V-Ray":build_vray, "3ds Max Physical":build_physical}


# Where each map goes, as the material's interface names it
SLOTS = {"V-Ray": dict(BaseColor="Diffuse", Reflection="Reflect", Roughness="Roughness", Glossiness="Glossiness", Metallic="Metalness",
                       Normal="Bump · VRayNormalMap", Height="Bump", Opacity="Opacity"),
         "3ds Max Physical": dict(BaseColor="Base Color", Reflection="Reflection Color", Roughness="Roughness", Glossiness="Roughness, inverted",
                                  Metallic="Metalness", Normal="Bump · Normal Bump", Height="Bump", Opacity="Cutout")}
SWATCH = dict(BaseColor="#cf8d5c", Reflection="#e6e6e6", Roughness="#8f8f8f", Glossiness="#b4b4b4", Metallic="#9db3bd", Normal="#8583f0",
              Height="#777777", Opacity="#5a5a5a")
HINTS = dict(BaseColor="…_BaseColor, …_Albedo, …_Diffuse", Reflection="…_Reflection, …_Refl", Roughness="…_Roughness, …_Glossiness",
             Metallic="…_Metallic, …_Metalness", Normal="…_NormalDX, …_NormalGL, …_Normal", Height="…_Height, …_Bump, …_Displacement",
             Opacity="…_Opacity, …_Alpha")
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
    return "sRGB" if channel in ("BaseColor", "Reflection") and path.suffix.lower() not in (".exr", ".hdr") else "Raw"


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
        self.setMinimumSize(620, 560)
        self.setAcceptDrops(True)
        self.settings = QtCore.QSettings("StudioToolbar","PBRMaterialBuilder")
        self.plan = None
        self.created = ""
        self._typed = QtCore.QTimer(self, singleShot=True, interval=400)
        self._typed.timeout.connect(self._scan_typed)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        outer.addWidget(look.header(None, "PBR Material Builder", "A V-Ray or Physical material in Slate from a folder of textures", icon))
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
            if key != "V-Ray" or getattr(rt,"VRayMtl",None) is not None:
                self.engine.addItem(key)
        self.engine.setCurrentText(self.settings.value("engine","V-Ray"))
        self.engine.setMinimumWidth(150)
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

        foot = W.QWidget()
        foot.setObjectName("footer")
        line = W.QHBoxLayout(foot)
        line.setContentsMargins(16,10,16,12)
        line.setSpacing(8)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(QtCore.Qt.PlainText)
        line.addWidget(self.note,1)
        line.addWidget(self._button("Close", self.close))
        self.go = self._button("Create in Slate", self.build)
        self.go.setObjectName("ok_btn")
        self.go.setToolTip("In a Slate view of its own. The scene's materials and objects stay as they are")
        line.addWidget(self.go)
        outer.addWidget(foot)

        self.engine.currentTextChanged.connect(self.fill)
        for signal in (self.engine.currentTextChanged, self.name.textChanged, self.flip.toggled, self.bump.valueChanged):
            signal.connect(self.ready)
        self.fill()
        geometry = self.settings.value("geometry")
        restored = bool(geometry is not None and self.restoreGeometry(geometry))
        look.fit(self, 780, (self.width(),self.height()) if restored else (780,740), positioned=restored)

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
        self.plan = None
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
            self.plan = plan = discover(self._path(), which)
        except (ValueError,OSError) as exc:
            self.plan = None
            self.fill(str(exc))
            return
        maps = plan["maps"]
        if not self.name.isModified() or not self.name.text().strip():
            self.name.setText((plan["prefix"] or plan["folder"].name)+"_MTL")
        self.flip.setChecked("Normal" in maps and not plan["dx"])
        self.fill()

    def fill(self, error=""):
        """The list and what can be changed, from the set that was read."""
        plan = self.plan
        maps = plan["maps"] if plan else {}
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
            else:
                texts = [ch, "", "Not in this set" if plan else HINTS[ch], ""]
                if plan and ch == "Reflection" and self.engine.currentText() == "V-Ray":
                    texts[2:] = ["Not in this set: white", slots[ch]]
            it = self.view.row(None, texts, ch, swatch(ch,bool(files)))
            it.setData(1, look.TAG, bool(files))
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
        text, color = error, BAD
        if plan:
            mixed = any(len({p.parent for p in fs.values()})>1 for fs in maps.values())
            text = "Partial set. Mixed tiles will be copied to _LookdevUDIM next to Paint." if mixed else ""
            color = WARN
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
        self.ready()

    def ready(self, *_):
        """Something changed since the last material: Create is on again."""
        self.go.setEnabled(bool(self.plan and self.name.text().strip()))
        self.say()

    # ── material ──
    def build(self):
        from pymxs import runtime as rt
        name = self.name.text().strip()
        if not name or not self.plan:
            self.name.setFocus()
            return
        if any(str(m.name).casefold()==name.casefold() for m in rt.sceneMaterials if m is not None):
            self.say("The scene already has a material called %s. Choose another name." % name, WARN)
            self.name.setFocus()
            self.name.selectAll()
            return
        self.go.setEnabled(False)
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            paths = resolve(self.plan)
            mat,maps,warnings = ENGINES[self.engine.currentText()](rt,name,paths,self.flip.isChecked(),self.bump.value())
            title = slate(rt,mat,maps)
            self.created = "Created %s in Slate · %d map%s" % (title,len(paths),"" if len(paths) == 1 else "s")
            self.settings.setValue("engine",self.engine.currentText())
            self.settings.setValue("last",str(Path(self.plan["folder"]).parent))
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
