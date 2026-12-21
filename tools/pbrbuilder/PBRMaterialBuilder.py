"""PBR Material Builder for 3ds Max 2025+.
Run this file directly with Scripting > Run Script or through Studio Toolbar.
"""
from PySide6 import QtCore, QtWidgets as W
import traceback
from pathlib import Path
import hashlib
import re
import shutil
import tempfile

CHANNELS = {
    "BaseColor": "basecolor albedo diffuse basecolour color",
    "Reflection": "reflection reflect refl reflectioncolor reflectioncolour reflectcolor reflcolor",
    "Roughness": "roughness rough reflectionroughness",
    "Metallic": "metallic metalness metal",
    "Normal": "normalgl normalopengl normaldx normaldirectx normal nrm",
    "Height": "height bump displacement disp",
    "Opacity": "opacity alpha",
}
ALIASES = {key: ch for ch, names in CHANNELS.items() for key in names.split()}
TILE = re.compile(r"(?<=[._-])1\d{3}$")
EXT = set("png tif tiff tga exr jpg jpeg bmp hdr tx".split())


def _channel(stem):
    bits = re.split(r"[._ -]+", stem)
    for count in (2, 1):
        token = "".join(bits[-count:]).lower()
        if token in ALIASES:
            return ALIASES[token], token, "_".join(bits[:-count])
    return None


def _scan(folder):
    out = {}
    for path in folder.iterdir():
        if path.suffix[1:].lower() not in EXT or not path.is_file():
            continue
        tile = TILE.search(path.stem)
        parsed = _channel(path.stem[:tile.start()-1] if tile else path.stem)
        if not parsed:
            continue
        channel, token, prefix = parsed
        key = channel, tile.group() if tile else ""
        if key in out:
            raise ValueError("Multiple maps for %s. Choose a single set.\n%s\n%s" %
                             (channel, out[key][0].name, path.name))
        out[key] = path, token, prefix
    return out


def discover(folder):
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError("Choose a texture folder.")
    items = _scan(folder)
    if not items and (folder / "Set_Full").is_dir():
        return discover(folder / "Set_Full")
    if not items and (folder / "Paint").is_dir():
        return discover(folder / ("Full" if (folder / "Full").is_dir() else "Paint"))
    if not items:
        raise ValueError("No PBR textures found. Choose a folder containing the maps.")
    if folder.name.lower() in {"full", "crossonly", "tapeonly"} and (folder.parent / "Paint").is_dir():
        base = _scan(folder.parent / "Paint")
        if folder.name.lower() == "tapeonly" and (folder.parent / "Full").is_dir():
            base.update({k:v for k,v in _scan(folder.parent / "Full").items() if k[1]=="1001"})
        base.update(items)
        items = base
    prefixes = {v[2] for v in items.values()}
    if len({p.casefold() for p in prefixes}) > 1:
        raise ValueError("Different texture sets detected. Choose one set.\n" + ", ".join(sorted(prefixes)))
    maps = {}
    for channel in CHANNELS:
        files = {t: v[0] for (ch,t),v in sorted(items.items()) if ch == channel}
        if not files:
            continue
        patterns = {TILE.sub("<UDIM>", p.stem)+p.suffix for p in files.values()}
        if len(patterns) != 1 or ("" in files and len(files)>1):
            raise ValueError("Inconsistent file names in " + channel)
        maps[channel] = files
    coverage = {tuple(files) for files in maps.values() if "" not in files}
    if len(coverage)>1:
        raise ValueError("Incomplete UDIM coverage.\n" + "\n".join(
            ch+"  "+", ".join(files) for ch,files in maps.items()))
    return dict(folder=folder, maps=maps, prefix=prefixes.pop(),
                dx=any(v[1] in ("normaldx","normaldirectx") for v in items.values()))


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
    if "Roughness" in maps:
        put(rt,mat,"brdf_useRoughness useRoughness",True)
    for ch,prop in (("BaseColor","texmap_diffuse texmap_basecolor"),
                    ("Roughness","texmap_reflectionGlossiness texmap_reflectionRoughness"),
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
                    ("Reflection","refl_color_map"), ("Roughness","roughness_map"),("Opacity","cutout_map")):
        if ch in maps:
            put(rt,mat,slot,maps[ch])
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
    return mat,maps,[]


ENGINES = {"V-Ray":build_vray, "3ds Max Physical":build_physical}


class Builder(W.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PBR Material Builder")
        self.setMinimumWidth(560)
        self.settings = QtCore.QSettings("StudioToolbar","PBRMaterialBuilder")
        self.plan = None
        self.created = ""
        layout = W.QVBoxLayout(self)
        layout.setSpacing(10)
        form = W.QFormLayout()
        layout.addLayout(form)
        from pymxs import runtime as rt
        self.engine = W.QComboBox()
        for key in ENGINES:
            if key != "V-Ray" or getattr(rt,"VRayMtl",None) is not None:
                self.engine.addItem(key)
        self.engine.setCurrentText(self.settings.value("engine","V-Ray"))
        form.addRow("Material type",self.engine)
        row = W.QHBoxLayout()
        self.folder = W.QLineEdit()
        self.folder.setPlaceholderText("Choose a PBR set or paste its path")
        self.folder.textChanged.connect(self.invalidate)
        self.folder.editingFinished.connect(self.scan)
        browse = W.QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        form.addRow("Folder",row)
        self.name = W.QLineEdit()
        self.name.setPlaceholderText("Material name")
        form.addRow("Material name",self.name)
        self.info = W.QLabel("One set per folder. Single bitmaps and UDIMs are supported.")
        self.info.setWordWrap(True)
        self.info.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(self.info)
        self.flip = W.QCheckBox("Flip green for OpenGL normals")
        self.height = W.QDoubleSpinBox()
        self.height.setRange(0,1)
        self.height.setSingleStep(.01)
        self.height.setValue(.10)
        self.height.setToolTip("Secondary bump strength. Zero keeps the map connected with no effect.")
        form.addRow("Normal",self.flip)
        form.addRow("Height bump",self.height)
        self.flip.setEnabled(False)
        self.height.setEnabled(False)
        note = W.QLabel("Creates a new Slate view. Keeps existing materials and object assignments.")
        note.setWordWrap(True)
        layout.addWidget(note)
        actions = W.QHBoxLayout()
        actions.addStretch()
        cancel = W.QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.go = W.QPushButton("Create in Slate")
        self.go.setDefault(True)
        self.go.clicked.connect(self.build)
        actions.addWidget(self.go)
        layout.addLayout(actions)
        self.go.setEnabled(False)

    def invalidate(self):
        self.plan = None
        self.go.setEnabled(False)
        self.info.setText("Press Tab to scan this folder.")

    def browse(self):
        path = W.QFileDialog.getExistingDirectory(self,"Choose PBR textures",self.settings.value("last",""))
        if path:
            self.folder.setText(path)
            self.scan()

    def scan(self):
        if self.plan is not None:
            return
        try:
            text = self.folder.text().strip().strip('"')
            if not text:
                raise ValueError("Choose a folder.")
            plan = discover(text)
        except (ValueError,OSError) as exc:
            self.info.setText(str(exc))
            return
        self.plan = plan
        maps = plan["maps"]
        if not self.name.isModified():
            self.name.setText((plan["prefix"] or plan["folder"].name)+"_MTL")
        self.flip.setChecked("Normal" in maps and not plan["dx"])
        self.flip.setEnabled("Normal" in maps)
        self.height.setEnabled("Height" in maps)
        lines = []
        for ch,files in maps.items():
            first = next(iter(files.values()))
            space = "sRGB" if ch in ("BaseColor","Reflection") and first.suffix.lower() not in (".exr",".hdr") else "Raw"
            lines.append("%s   ·   %s   ·   %s" % (ch,space,", ".join(files) or first.name))
        if any(len({p.parent for p in fs.values()})>1 for fs in maps.values()):
            lines.append("Partial set. Mixed tiles will be copied to _LookdevUDIM next to Paint.")
        self.info.setText("\n".join(lines))
        self.go.setEnabled(True)

    def build(self):
        from pymxs import runtime as rt
        name = self.name.text().strip()
        if not name or not self.plan:
            self.name.setFocus()
            return
        if any(str(m.name).casefold()==name.casefold() for m in rt.sceneMaterials if m is not None):
            W.QMessageBox.warning(self,"Material already in scene","Choose a different name to keep scene materials distinct.")
            return
        self.go.setEnabled(False)
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            paths = resolve(self.plan)
            mat,maps,warnings = ENGINES[self.engine.currentText()](rt,name,paths,self.flip.isChecked(),self.height.value())
            title = slate(rt,mat,maps)
            self.created = "Created %s in Slate · %d maps" % (title,len(paths))
            self.settings.setValue("engine",self.engine.currentText())
            self.settings.setValue("last",str(Path(self.plan["folder"]).parent))
            print("[PBR Builder]",self.created,paths)
        except Exception as exc:
            print("[PBR Builder]",traceback.format_exc())
            W.QApplication.restoreOverrideCursor()
            self.go.setEnabled(True)
            W.QMessageBox.warning(self,"PBR Material Builder",str(exc))
            return
        W.QApplication.restoreOverrideCursor()
        if warnings:
            W.QMessageBox.information(self,"Created in Slate","\n".join(warnings))
        self.accept()

def show():
    try:
        import qtmax
        parent = qtmax.GetQMaxMainWindow()
    except (ImportError, AttributeError):
        parent = W.QApplication.activeWindow()
    dialog = Builder(parent)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()


if __name__ == "__main__":
    show()
