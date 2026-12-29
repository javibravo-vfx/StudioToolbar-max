# -*- coding: utf-8 -*-
"""
Preflight — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Preflight).

Checks before a render: frames against the plate, size, camera, output, missing files, caches, motion blur, disk.
It only reads; a few checks have a Fix button for a setting with one right answer.
Uses Cache Rig's functions (tools/cacherig/ui.py, loaded before).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the
toolbar's widgets, colours and glyphs without importing them. Not meant to be run on its own.
"""
import shutil, struct

PF_IMAGES = (".exr", ".dpx", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".tga")


# ── files (no Max here, tested on their own) ─────────────────────────────────
def pf_sequences(folder, depth=3, limit=4000):
    """Image sequences under a folder: [{path, name, first, last, count}], the longest first."""
    out, visited = [], 0
    base = folder.rstrip("\\/").count(os.sep)
    for dp, dirs, files in os.walk(folder):
        visited += 1
        if visited > limit or dp.count(os.sep) - base >= depth: dirs[:] = []
        groups = {}
        for f in files:
            m = re.match(r"(.*?)(\d{3,8})(\.[A-Za-z0-9]+)\Z", f)
            if m and m.group(3).lower() in PF_IMAGES:
                groups.setdefault((m.group(1), m.group(3)), []).append((int(m.group(2)), f))
        for (stem, ext), fr in groups.items():
            fr.sort()
            if len(fr) > 1:
                out.append({"path": os.path.join(dp, fr[0][1]), "name": f"{stem}####{ext}", "first": fr[0][0],
                            "last": fr[-1][0], "count": len(fr)})
    return sorted(out, key=lambda s: -s["count"])


def pf_exr_size(path):
    """(w, h) of an EXR's display window, from its header."""
    with open(path, "rb") as f:
        data = f.read(65536)
    if data[:4] != b"\x76\x2f\x31\x01": return None
    i = 8
    while i < len(data) and data[i] != 0:
        n = data.index(b"\0", i); name = data[i:n]
        t = data.index(b"\0", n + 1)
        size = struct.unpack_from("<i", data, t + 1)[0]
        if name == b"displayWindow":
            a, b, c, d = struct.unpack_from("<4i", data, t + 5)
            return c - a + 1, d - b + 1
        i = t + 5 + size
    return None


def pf_image_size(path):
    try:
        if path.lower().endswith(".exr"): return pf_exr_size(path)
        s = QtGui.QImageReader(path).size()
        return (s.width(), s.height()) if s.isValid() else None
    except Exception:
        return None


def pf_really_missing(files):
    """Drops the ones that are there under a token Max doesn't resolve (UDIM, frame numbers)."""
    out, seen = [], {}
    for f in files:
        p = re.sub(r"<UDIM>|<UVTILE>|<u>_<v>|\$\(udim\)", "####", f, flags=re.I)
        if not (cr_exists(p, seen) if p != f or CR_FRAME.search(f) else os.path.exists(f)): out.append(f)
    return out


def pf_names(paths, n=4):
    names = [re.split(r"[\\/]", p)[-1] for p in paths]
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


# ── checks ───────────────────────────────────────────────────────────────────
class Preflight:
    """Runs the checks: self.results = [(state, title, detail, fix)], state: fail · warn · ok · info."""
    def __init__(self, toolbar, plate=""):
        self.tb, self.plate, self.results = toolbar, plate, []

    def add(self, state, title, detail="", fix=None):
        self.results.append((state, title, detail, fix))

    def run(self):
        rt.fileIn(PATH_PREFLIGHT)
        self.r = rt.renderers.current
        for c in (self.scene, self.frames, self.size, self.camera, self.output, self.passes, self.files, self.caches, self.blur):
            try:
                c()
            except Exception as e:
                self.add("warn", c.__name__.capitalize(), f"Couldn't be checked: {e}")
        order = {"fail": 0, "warn": 1, "info": 2, "ok": 3}
        self.results.sort(key=lambda r: order[r[0]])
        return self.results

    def scene(self):
        name = str(rt.maxFileName or "")
        self.scene_name = os.path.splitext(name)[0]
        if not name:
            self.add("fail", "Scene", "It has never been saved")
        elif bool(rt.getSaveRequired()):
            self.add("warn", "Scene", f"{name} has unsaved changes")
        else:
            self.add("ok", "Scene", f"{name}, saved")

    def shot_dir(self):
        """The shot's folder from where the scene is (…\\shot\\3D\\task\\1_projects)."""
        parts = os.path.normpath(str(rt.maxFilePath or "")).split(os.sep)
        up = [p.lower() for p in parts]
        return os.sep.join(parts[:len(up) - 1 - up[::-1].index("3d")]) if "3d" in up else ""

    def find_plate(self):
        if self.plate and os.path.isfile(self.plate): 
            seqs = pf_sequences(os.path.dirname(self.plate), 1)
            stem = re.match(r"(.*?)\d{3,8}\.[A-Za-z0-9]+\Z", os.path.basename(self.plate))
            for s in seqs:
                if stem and s["name"].startswith(stem.group(1) + "#"): return s
        shot = self.shot_dir()
        for sub in ("_input", os.path.join("3D", "1_matchmove", "1_projects", "footage")):
            d = os.path.join(shot, sub) if shot else ""
            if d and os.path.isdir(d):
                seqs = pf_sequences(d)
                if seqs: return seqs[0]
        return None

    def frames(self):
        kind, a, b, nth, pick = (rt.STM_PF_time()[i] for i in range(5))
        a, b, nth = int(a), int(b), int(nth)
        self.first, self.last, self.kind = a, b, int(kind)
        self.seq = self.find_plate()
        if self.kind == 1:
            self.add("warn", "Frames", f"Set to a single frame ({a})", ("Use active range", lambda: setattr(rt, "rendTimeType", 2)))
        elif self.kind == 4:
            self.add("info", "Frames", f"Only these frames: {pick}")
        elif self.seq is None:
            self.add("info", "Frames", f"{a}–{b} ({b - a + 1}). No plate found to compare: choose it below")
        else:
            s, n = self.seq, b - a + 1
            text = f"{a}–{b} ({n}), plate {s['first']}–{s['last']} ({s['count']})"
            if (a, b) == (s["first"], s["last"]): self.add("ok", "Frames", text)
            elif n == s["last"] - s["first"] + 1: self.add("info", "Frames", text + ": same length, different numbers")
            else: self.add("warn", "Frames", text + ": they don't match")
        if self.seq and self.seq["count"] != self.seq["last"] - self.seq["first"] + 1:
            self.add("warn", "Plate", f"{self.seq['name']} has {self.seq['last'] - self.seq['first'] + 1 - self.seq['count']} missing frames")
        if nth > 1 and self.kind in (2, 3):
            self.add("warn", "Every Nth frame", f"Renders one in {nth}", ("Set to 1", lambda: setattr(rt, "rendNThFrame", 1)))

    def size(self):
        w, h, par = int(rt.renderWidth), int(rt.renderHeight), float(rt.renderPixelAspect or 1)
        text = f"{w} × {h}"
        area = str(rt.STM_PF_area()).lower().lstrip("#")
        if area not in ("view", "undefined", "none", ""):
            self.add("fail" if area != "blowup" else "warn", "Area to render", f"Set to {area}, not the whole view",
                     ("Set to View", lambda: rt.setRenderType(rt.Name("view"))))
        plate = pf_image_size(self.seq["path"]) if getattr(self, "seq", None) else None
        if abs(par - 1) > 1e-3:
            self.add("warn", "Pixel aspect", f"{par:g} instead of 1", ("Set to 1", lambda: setattr(rt, "renderPixelAspect", 1.0)))
        if not plate:
            self.add("info", "Size", text); return
        pw, ph = plate
        text += f", plate {pw} × {ph}"
        if abs(w * par / h - pw / ph) / (pw / ph) < 0.004: self.add("ok", "Size", text + ": same proportion")
        else: self.add("warn", "Size", text + ": different proportion (fine if it carries overscan)")

    def camera(self):
        cam = rt.viewport.getCamera()
        if cam is None:
            self.add("fail", "Camera", "The active viewport isn't looking through a camera"); return
        others = [str(c.name) for c in rt.cameras if c != cam and "target" not in str(rt.classOf(c)).lower()]
        self.add("ok" if not others else "info", "Camera", str(cam.name) + (f" (the scene also has {pf_names(others, 3)})" if others else ""))

    def output(self):
        outs = []
        if bool(rt.rendSaveFile) and str(rt.rendOutputFilename or ""): outs.append(str(rt.rendOutputFilename))
        for on, path in (("output_saveRawFile", "output_rawFileName"), ("output_splitgbuffer", "output_splitfilename")):
            if self.tb._g(self.r, on) and str(self.tb._g(self.r, path) or ""): outs.append(str(self.tb._g(self.r, path)))
        if not outs:
            self.add("fail", "Output", "Nothing will be saved: set a file with Set Render Output"); return
        shot = os.path.basename(self.shot_dir())
        for o in dict.fromkeys(outs):
            folder, name = os.path.split(o)
            if not os.path.isdir(folder):
                self.add("fail", "Output", f"The folder doesn't exist: {folder}",
                         ("Create it", lambda f=folder: os.makedirs(f, exist_ok=True)))
                continue
            if shot and shot.lower() not in o.lower():
                self.add("fail", "Output", f"{name} goes to a folder that isn't of {shot}: {folder}"); continue
            stem, ext = os.path.splitext(name)
            stem = re.sub(r"[#\d]*\Z", "", stem).lower()
            have = []
            for f in os.listdir(folder):
                m = re.match(re.escape(stem) + r"(\d{3,8})" + re.escape(ext) + r"\Z", f, re.I)
                if m and self.first <= int(m.group(1)) <= self.last: have.append(f)
            if have: self.add("warn", "Output", f"{len(have)} frames of this range are already in {folder} and will be overwritten")
            else: self.add("ok", "Output", o)
        try:
            free = shutil.disk_usage(os.path.dirname(outs[0])).free / 1024 ** 3
            self.add("warn" if free < 50 else "ok", "Disk", f"{free:,.0f} GB free where it renders")
        except OSError:
            pass

    def passes(self):
        """Render Passes: which one is on, and what doesn't follow it."""
        P = _passes_module(); st = P.load()
        if not st["passes"]: return
        n = P.pending() if st["active"] else 0
        if n: self.add("warn", "Render passes", f"{st['active']} is on, but {n} objects don't follow it: choose it again")
        elif st["active"]: self.add("info", "Render passes", f"{st['active']} is on: only that pass will be rendered")
        else: self.add("info", "Render passes", f"In Base. The scene has {len(st['passes'])}: they are rendered from Render Passes")

    def files(self):
        rows = rt.STM_PF_files()
        every, missing = [str(f) for f in rows[0]], pf_really_missing([str(f) for f in rows[1]])
        if missing: self.add("fail", "Textures and files", f"{len(missing)} missing: {pf_names(missing)}")
        else: self.add("ok", "Textures and files", f"{len(every)} found")
        local = [f for f in every if re.match(r"[CD]:[\\/]", f, re.I) and f not in missing]
        if local: self.add("info", "Files on this PC", f"{len(local)} on a local disk, a render farm won't see them: {pf_names(local)}")

    def caches(self):
        rows = cr_rows(cr_scan())
        miss = [r["name"] for r in rows if r["state"] == "missing"]
        old = [f"{r['name']} (there is v{r['latest']:03d})" for r in rows if r["state"] == "update"]
        go = ("Open in Shot Rig", lambda: self.tb._open_shot("Caches"))
        if miss: self.add("fail", "Caches", f"{len(miss)} missing: {pf_names(miss)}", go)
        if old: self.add("warn", "Caches", f"{len(old)} with a newer version: {', '.join(old[:3])}" + (f" and {len(old) - 3} more" if len(old) > 3 else ""), go)
        odd = [f"{r['name']} (XRef on v{r['other']:03d})" for r in rows if r["state"] == "mismatch"]
        if odd: self.add("fail", "Caches", f"{len(odd)} not on the version of their XRef: {pf_names(odd)}", go)
        gone = [f"{r['name']} (not in v{r['published']:03d})" for r in rows if r["state"] == "absent"]
        if gone: self.add("warn", "Caches", f"{len(gone)} left out of the last version: {', '.join(gone[:3])}" + (f" and {len(gone) - 3} more" if len(gone) > 3 else ""), go)
        if rows and not miss and not old and not gone and not odd: self.add("ok", "Caches", f"{len(rows)} on their latest version")

    def blur(self):
        for p in ("moblur_on", "cam_moblur_on", "motionBlur"):
            v = self.tb._g(self.r, p)
            if isinstance(v, bool):
                self.add("ok" if v else "warn", "Motion blur", "On" if v else "Off"); return
        self.add("info", "Motion blur", "This renderer doesn't say if it is on")


# ── window ───────────────────────────────────────────────────────────────────
class PreflightDialog(StmToolDialog):
    MARK = {"fail": ("Fix", "#e06060"), "warn": ("Check", "#d4b44a"), "info": ("Note", "#8fa3ad"), "ok": ("OK", "#70aa70")}

    def __init__(self, parent=None):
        super().__init__(G_PREFLIGHT, "Preflight",
                         "A look over the scene before you render. It changes nothing on its own.", parent)
        self.plate = ""
        self.sum_lbl = self.label("", "value_big"); self.body.addWidget(self.sum_lbl)
        self.area = QtWidgets.QScrollArea(); self.area.setWidgetResizable(True); self.area.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.area.setStyleSheet("QScrollArea, QWidget#pf_list { background: transparent; }")
        self.area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.area.setMinimumSize(560, 360)
        self.body.addWidget(self.area, 1)
        row = QtWidgets.QHBoxLayout()
        self.plate_lbl = self.label("", "hint"); row.addWidget(self.plate_lbl, 1)
        b = QtWidgets.QPushButton("Choose plate…"); b.setAutoDefault(False)
        b.setToolTip("Any frame of the plate; without it, the longest sequence in the shot's _input is used")
        b.clicked.connect(lambda: self._choose()); row.addWidget(b)
        self.body.addLayout(row)
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.foot.addWidget(self.main_button("Check again", lambda: self.check()))
        self.resize(620, 600)
        self.check()

    def check(self):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self.pf = Preflight(self.parent(), self.plate); res = self.pf.run()
        except Exception as e:
            self.pf, res = None, [("fail", "Preflight", f"Couldn't run: {e}", None)]
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._fill(res)

    def _fill(self, res):
        w = QtWidgets.QWidget(); w.setObjectName("pf_list")
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(0, 0, 6, 0); v.setSpacing(6)
        for state, title, detail, fix in res:
            f = QtWidgets.QFrame(); f.setObjectName("card")
            h = QtWidgets.QHBoxLayout(f); h.setContentsMargins(12, 8, 10, 8); h.setSpacing(12)
            text, color = self.MARK[state]
            m = self.label(text); m.setStyleSheet(f"color: {color}; font-weight: 600; font-size: 9pt;"); m.setFixedWidth(46)
            h.addWidget(m, 0, QtCore.Qt.AlignTop)
            t = QtWidgets.QVBoxLayout(); t.setSpacing(1)
            t.addWidget(self.label(title, "value"))
            d = self.label(detail); d.setWordWrap(True); d.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); t.addWidget(d)
            h.addLayout(t, 1)
            if fix:
                b = QtWidgets.QPushButton(fix[0]); b.setAutoDefault(False)
                b.clicked.connect(lambda c=False, fn=fix[1]: self._fix(fn)); h.addWidget(b, 0, QtCore.Qt.AlignVCenter)
            v.addWidget(f)
        v.addStretch()
        self.area.setWidget(w)
        n = {k: sum(r[0] == k for r in res) for k in self.MARK}
        self.sum_lbl.setText(f"{n['fail']} to fix  ·  {n['warn']} to check" if n["fail"] or n["warn"] else "Ready to render")
        seq = getattr(self.pf, "seq", None)
        self.plate_lbl.setText(f"Plate: {seq['name']}" if seq else "Plate: none")
        if hasattr(self.parent(), "_set_status"):
            self.parent()._set_status("Ready to render" if not n["fail"] and not n["warn"] else "Preflight",
                                      "#e06060" if n["fail"] else "#d4a017" if n["warn"] else "#70aa70", self.sum_lbl.text())

    def _fix(self, fn):
        try:
            fn()
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Preflight", str(e))
        QtCore.QTimer.singleShot(0, self.check)               # the button that was pressed goes away with the list

    def _choose(self):
        start = os.path.dirname(self.plate) or (self.pf.shot_dir() if self.pf else "")
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Any frame of the plate", start,
                                                     "Images (" + " ".join("*" + e for e in PF_IMAGES) + ")")
        if f:
            self.plate = os.path.normpath(f); self.check()
