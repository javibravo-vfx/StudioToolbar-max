"""Renderer-neutral PBR family discovery. Prepared sets always win."""
from pathlib import Path
import hashlib
import re
import shutil
import tempfile

CHANNELS = {
    "BaseColor": "basecolor albedo diffuse basecolour color",
    "Roughness": "roughness rough",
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
