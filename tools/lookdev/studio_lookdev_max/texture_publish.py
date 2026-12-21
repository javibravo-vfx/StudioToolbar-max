"""Immutable Lookdev texture families. No dependency on Max or Qt."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

EXT = set("bmp cin dds dpx exr gif hdr heic iff jpeg jpg jp2 pic png psd rgb rla rpf sgi tga tif tiff tx tex vrimg webp tga ies".split())
TOKEN = re.compile(r"<udim>|%\(udim\)d|<uvtile>|%04d|####", re.I)
TILE = re.compile(r"(?<=[._-])1[0-9]{3}(?=\.[^.]+$)")


def texture_param(key, value):
    if not isinstance(value, str) or not value.strip():
        return False
    leaf = key.split("/")[-1].lower().replace("_", "")
    return (leaf in {"filename", "file", "path", "hdrimapname", "bitmapname", "bitmapfile",
                     "texmapname", "mapname", "filepath", "texture", "texturefile", "texturepath",
                     "bitmapfilename", "mapfile", "texfilename", "texfile", "imagefile"}
            or leaf.endswith(("filename", "filepath"))) and value.rsplit(".", 1)[-1].lower() in EXT


def family(path):
    name = path.name
    token = TOKEN.search(name)
    match = token or TILE.search(name)
    if not token and not path.is_file():
        raise FileNotFoundError(str(path))
    if match:
        pattern = r"u\d+_v\d+" if match.group().lower() == "<uvtile>" else r"1\d{3}"
        rx = re.compile(re.escape(name[:match.start()]) + pattern + re.escape(name[match.end():]), re.I)
        files = sorted((p for p in path.parent.iterdir() if rx.fullmatch(p.name) and p.is_file()),
                       key=lambda p: p.name)
        if token and not files:
            raise FileNotFoundError("No tiles for " + str(path))
        if token or len(files) > 1:
            return files
    return [path]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class Collector:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.cache = {}
        self.copied = self.reused = 0

    def collect(self, source):
        path = Path(source)
        if path in self.cache:
            return self.cache[path]
        files = family(path)
        entries = [(p.name, digest(p)) for p in files]
        key = hashlib.sha256(json.dumps(entries).encode()).hexdigest()[:24]
        dst = self.folder / key
        self.folder.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=str(self.folder)))
            try:
                for p, (name, checksum) in zip(files, entries):
                    target = tmp / name
                    # Only link previously published data, never a writable source bitmap.
                    for prev in self.folder.iterdir():
                        if not re.fullmatch("[0-9a-f]{24}", prev.name):
                            continue
                        old = prev / name
                        if old.is_file() and old.stat().st_size == p.stat().st_size and digest(old) == checksum:
                            try:
                                os.link(str(old), str(target))
                                self.reused += 1
                                break
                            except OSError:  # SMB shares without hard links
                                pass
                    if not target.exists():
                        shutil.copyfile(str(p), str(target))
                        self.copied += 1
                    if digest(target) != checksum:
                        raise IOError("Texture changed during publish: " + str(p))
                try:
                    tmp.rename(dst)
                except OSError:
                    if not dst.is_dir():
                        raise
            finally:
                if tmp.exists():
                    shutil.rmtree(str(tmp))
        else:
            self.reused += len(files)
        if sorted(p.name for p in dst.iterdir()) != sorted(n for n, _ in entries):
            raise IOError("Unexpected tiles in " + str(dst))
        for name, checksum in entries:
            if digest(dst / name) != checksum:
                raise IOError("Published texture damaged: " + str(dst / name))
        self.cache[path] = str(dst / path.name)
        return self.cache[path]
