# -*- coding: utf-8 -*-
"""
Cache Rig — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Cache Rig).

The caches of the scene (Alembic, VDB, V-Ray proxy…) with the version each one uses and the ones published after it;
changes version by changing the path only. Its engine is cacherig.ms.

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the
toolbar's widgets, colours and glyphs without importing them. Not meant to be run on its own.
"""

import time


# ── versions on disk (no Max here, tested on its own) ────────────────────────
CR_VER = re.compile(r"(?<![A-Za-z0-9])([vV])(\d{1,4})(?![A-Za-z0-9])")
CR_FRAME = re.compile(r"#+|<frame\d*>|\$F\d*|%0?\d*d", re.I)       # name.####.vdb and the like


def cr_split(path):
    """('T:/a/b', ['v001', 'file_v001.abc']): the components from the first folder that carries the version.
    None when the path has no version. The version is the file's; without one there, its nearest folder's."""
    parts = re.split(r"[\\/]", path)
    num = None
    for c in reversed(parts):
        found = CR_VER.findall(c.replace("_", " "))
        if found:
            num = int(found[-1][1]); break
    if num is None: return None
    has = [i for i, c in enumerate(parts) if any(int(n) == num for _, n in CR_VER.findall(c.replace("_", " ")))]
    # folders above that only share the number (a project v001 far up) don't count: up to 3 above the file
    first = min(i for i in has if i >= len(parts) - 4) if any(i >= len(parts) - 4 for i in has) else has[-1]
    return parts[:first], parts[first:], num


def _cr_swap(component, old, new):
    """That component with the version changed, keeping its letter and digits (v001 → v012)."""
    def one(m):
        return m.group(1) + str(new).zfill(len(m.group(2))) if int(m.group(2)) == old else m.group(0)
    return re.sub(r"(?<![A-Za-z0-9])([vV])(\d{1,4})(?![A-Za-z0-9])", one, component.replace("_", "\0")).replace("\0", "_")


def _cr_listdir(folder, seen):
    if folder not in seen:
        try:
            seen[folder] = os.listdir(folder)
        except OSError:
            seen[folder] = None
    return seen[folder]


def cr_exists(path, seen=None):
    """The file is there; for a sequence (####), some frame of it."""
    seen = {} if seen is None else seen
    folder, name = os.path.split(path)
    names = _cr_listdir(folder, seen)
    if not names: return False
    if not CR_FRAME.search(name):
        return name.lower() in {n.lower() for n in names}
    rx = re.compile(r"-?\d+".join(re.escape(t) for t in CR_FRAME.split(name)) + r"\Z", re.I)
    return any(rx.match(n) for n in names)


def cr_versions(path, seen=None):
    """{number: path} of every version of that cache on disk, the current one included if it is there.
    Only versions that really have the same file: a version folder still being written, or without it, is left out."""
    seen = {} if seen is None else seen
    sp = cr_split(path)
    if sp is None: return {}
    base, rest, num = sp
    sep = "\\" if "\\" in path else "/"
    folder = sep.join(base) or "."
    if re.fullmatch(r"[A-Za-z]:", folder): folder += sep
    frame = CR_FRAME.search(rest[0]) if len(rest) == 1 else None
    out = {}
    for n in _cr_listdir(folder, seen) or []:
        tokens = [int(v) for _, v in CR_VER.findall(n.replace("_", " "))]
        for v in set(tokens):
            want = _cr_swap(rest[0], num, v)
            if frame:
                rx = r"-?\d+".join(re.escape(t) for t in CR_FRAME.split(want)) + r"\Z"
                if not re.match(rx, n, re.I): continue
            elif want.lower() != n.lower():
                continue
            full = sep.join(base + [want] + [_cr_swap(c, num, v) for c in rest[1:]])
            if v not in out and cr_exists(full, seen): out[v] = full
    return out


def cr_published(path, seen=None):
    """The highest version published where that cache lives, with or without this cache in it (0: none).
    Only for caches inside a version folder, and only folders that already have files."""
    seen = {} if seen is None else seen
    sp = cr_split(path)
    if sp is None or len(sp[1]) < 2: return 0
    base, rest, num = sp
    sep = "\\" if "\\" in path else "/"
    folder = sep.join(base) or "."
    if re.fullmatch(r"[A-Za-z]:", folder): folder += sep
    best = 0
    for n in _cr_listdir(folder, seen) or []:
        for _, v in CR_VER.findall(n.replace("_", " ")):
            v = int(v)
            if v > best and _cr_swap(rest[0], num, v).lower() == n.lower():
                inside = sep.join(base + [n] + [_cr_swap(c, num, v) for c in rest[1:-1]])
                ext = os.path.splitext(path)[1].lower()
                if any(f.lower().endswith(ext) for f in _cr_listdir(inside, seen) or []): best = v
    return best


def cr_rows(scan, seen=None):
    """One row per file and place: [{path, xref, name, version, versions, exists, refs, handles, nodes, kinds}], what needs
    attention first. xref: the .max it comes from, "" for the open scene."""
    seen, rows = {} if seen is None else seen, {}
    for ref, handle, node, kind, path, *more in scan:
        xref = more[0] if more else ""
        r = rows.setdefault((path.replace("/", "\\").lower(), xref.lower()), {"path": path, "xref": xref, "refs": [], "handles": [], "nodes": [], "kinds": []})
        r["refs"].append(ref)
        for k, v in (("handles", handle), ("nodes", node), ("kinds", kind)):
            if v not in r[k]: r[k].append(v)
    for r in rows.values():
        sp = cr_split(r["path"])
        r["name"] = re.split(r"[\\/]", r["path"])[-1]
        r["version"] = sp[2] if sp else None
        r["versions"] = cr_versions(r["path"], seen)
        r["exists"] = cr_exists(r["path"], seen)
        r["latest"] = max(r["versions"], default=None)
        r["published"] = cr_published(r["path"], seen)
        r["state"] = ("missing" if not r["exists"] else
                      "update" if r["latest"] is not None and r["version"] is not None and r["latest"] > r["version"] else
                      "absent" if r["version"] is not None and r["published"] > r["version"] else "ok")
    # An XRef Object keeps its movement (AlembicXform) in this scene and its geometry in the other file: both have to be on
    # the same version, or the objects move with one and deform with the other.
    def same(r):
        sp = cr_split(r["path"])
        return sp and tuple(c.lower() for c in sp[0] + [_cr_swap(c, sp[2], 0) for c in sp[1]])
    there = {}
    for r in rows.values():
        if r["xref"] and r["version"] is not None: there.setdefault(same(r), set()).add(r["version"])
    for r in rows.values():
        other = there.get(same(r), set()) if not r["xref"] and r["version"] is not None else set()
        r["other"] = max(other - {r["version"]}, default=None) if r["version"] not in other else None
        if r["other"] is not None and r["state"] != "missing": r["state"] = "mismatch"
    return sorted(rows.values(), key=lambda r: ({"missing": 0, "mismatch": 1, "update": 2, "absent": 3, "ok": 4}[r["state"]], bool(r["xref"]), r["name"].lower()))


def cr_scan():
    """The caches of the open scene, read by cacherig.ms: [(reference, handle, node, class, path, .max of the XRef or "")]."""
    rt.fileIn(PATH_CACHERIG)
    return [(int(i[0]), int(i[1]), str(i[2]), str(i[3]), str(i[4]), str(i[5]) if len(i) > 5 else "") for i in (rt.STM_CR_scan() or [])]


# ── window ───────────────────────────────────────────────────────────────────
class CacheRigDialog(StmToolDialog):
    STATE = {"missing": ("File missing", "#e06060"), "mismatch": ("XRef on v%03d", "#e06060"), "update": ("New version", "#d4b44a"), "absent": ("Not in v%03d", "#d98a4a"), "ok": ("Up to date", "#70aa70")}
    EXTRA = """
        QTreeWidget { background: #1f1f1f; color: #d8d8d8; border: 1px solid #3d3d3d; border-radius: 4px; font-size: 9pt; outline: none; }
        QTreeWidget::item { padding: 5px 4px; border-bottom: 1px solid #2a2a2a; }
        QTreeWidget::item:selected { background: #2f4a54; color: #ffffff; }
        QHeaderView::section { background: #2a2a2a; color: #9a9a9a; border: none; border-bottom: 1px solid #3d3d3d; padding: 5px 6px; font-size: 8pt; }
        QTreeWidget QComboBox { padding: 1px 6px; }
        QTreeWidget QComboBox:disabled { background: transparent; border-color: #333333; color: #8c8c8c; }
    """

    OFF = "QPushButton:disabled { background-color: #262626; border: 1px solid #333333; color: #5c5c5c; }"
    WIDTHS = (330, 118, 118, 300, 230, 110)

    def __init__(self, parent=None):
        super().__init__(G_CACHE, "Cache Rig",
                         "The caches this scene reads and the versions published after them. Changing version only changes "
                         "the file: materials, layers, IDs and modifiers stay.", parent)
        self.host = parent                                   # the toolbar, also when it is inside the Shot window
        self.rows, self.combos, self._seen, self._slow = [], [], None, False
        top = QtWidgets.QHBoxLayout()
        self.sum_lbl = self.label("", "value_big"); top.addWidget(self.sum_lbl, 1)
        for t, slot, tip in (("Refresh", self.refresh, "Reads the scene and the folders again"),
                             ("Set all to latest", self._all_latest, "Chooses the newest version in every row; Apply changes them")):
            b = QtWidgets.QPushButton(t); b.setAutoDefault(False); b.setToolTip(tip); b.clicked.connect(lambda c=False, s=slot: s()); top.addWidget(b)
        self.body.addLayout(top)
        self.view = QtWidgets.QTreeWidget(); self.view.setStyleSheet(self.EXTRA); self.view.setRootIsDecorated(False)
        self.view.setHeaderLabels(["Cache", "Version", "State", "In", "Objects", "Type"])
        self.view.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.view.setMinimumHeight(200)
        self.view.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.view.setIconSize(QtCore.QSize(38, 15))
        h = self.view.header(); h.setSectionResizeMode(QtWidgets.QHeaderView.Interactive); h.setMinimumSectionSize(60)
        h.setStretchLastSection(True); h.setSectionsMovable(False)     # each column is as wide as it was left; the last takes the rest
        for i, wd in enumerate(self.WIDTHS): self.view.setColumnWidth(i, wd)
        self.view.itemDoubleClicked.connect(lambda it, col: self._select())
        self.view.itemSelectionChanged.connect(self._selection)
        self.body.addWidget(self.view, 1)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.btn_sel = QtWidgets.QPushButton("Select objects"); self.btn_dir = QtWidgets.QPushButton("Open folder")
        self.btn_sel.setToolTip("Selects in the scene the objects of those caches. Double click on a row does the same")
        self.btn_link = QtWidgets.QPushButton("Choose file…")
        self.btn_link.setToolTip("Points the selected row to another file (a cache that moved)")
        for b, slot in ((self.btn_sel, self._select), (self.btn_dir, self._folder), (self.btn_link, self._relink)):
            b.setAutoDefault(False); b.clicked.connect(lambda c=False, s=slot: s()); row.addWidget(b)
        row.addStretch(); self.body.addLayout(row)
        hint = self.label("XREF: the cache is inside that .max, and its version is changed there. Double click selects its objects. If a new version brings objects that weren't in the old one, import those by hand: here only the "
                          "objects already in the scene are updated.", "hint"); hint.setWordWrap(True)
        self.body.addWidget(hint)
        self.info = self.label("", "result"); self.info.setWordWrap(True); self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.btn_apply = self.main_button("Apply", self._apply); self.foot.addWidget(self.btn_apply)
        for b in (self.btn_sel, self.btn_dir, self.btn_link, self.btn_apply): b.setStyleSheet(self.OFF)
        self.setMinimumSize(760, 540)
        self._restore()
        self.refresh()

    # size, place and columns as they were left
    def _settings(self): return QtCore.QSettings("StudioToolbar", "CacheRig")

    def _restore(self):
        self.resize(1240, 600)
        try:
            st = self._settings()
            geo, cols = st.value("geometry"), st.value("columns")
            if geo is not None: self.restoreGeometry(geo)
            cols = [int(c) for c in str(cols or "").split(",") if c]
            if len(cols) == len(self.WIDTHS):
                for i, wd in enumerate(cols[:-1]): self.view.setColumnWidth(i, max(60, wd))
        except Exception:
            pass

    def hideEvent(self, e):
        try:
            st = self._settings()
            if self.isWindow(): st.setValue("geometry", self.saveGeometry())
            st.setValue("columns", ",".join(str(self.view.columnWidth(i)) for i in range(len(self.WIDTHS))))
        except Exception:
            pass
        super().hideEvent(e)

    @staticmethod
    def _tag():
        """The XREF label of a row."""
        k = 3
        pm = QtGui.QPixmap(38 * k, 15 * k); pm.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.scale(k, k)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor("#2f5560")); p.drawRoundedRect(QtCore.QRectF(0, 0, 38, 15), 3, 3)
        f = QtGui.QFont("Segoe UI"); f.setPixelSize(10); f.setBold(True); p.setFont(f)
        p.setPen(QtGui.QColor("#9fe0ea")); p.drawText(QtCore.QRectF(0, 0, 38, 15), QtCore.Qt.AlignCenter, "XREF"); p.end()
        icon = QtGui.QIcon()
        for m in (QtGui.QIcon.Normal, QtGui.QIcon.Selected): icon.addPixmap(pm, m)
        return icon

    def refresh(self, keep_info=False):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        start = time.time()
        try:
            scan = cr_scan()
            self.rows = cr_rows(scan)
            self._seen = self._sign(scan)
            if not keep_info: self.info.setText("")
        except Exception as e:
            self.rows = []; self.info.setText(f"Error: {e}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._slow = time.time() - start > 0.6
        self._fill()

    @staticmethod
    def _sign(scan): return sorted((i[0], i[4].lower()) for i in scan)

    def check(self):
        """Another window can change the caches: reads them again if they aren't the ones listed. Skipped in scenes where
        reading takes long (Refresh does it)."""
        if self._slow or QtWidgets.QApplication.activeModalWidget(): return
        try:
            if self._sign(cr_scan()) != self._seen: self.refresh()
        except Exception as e:
            self.info.setText(f"Error: {e}")

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and self.isWindow() and self.isActiveWindow() and getattr(self, "_seen", None) is not None:
            self.check()

    def _fill(self):
        self.view.clear(); self.combos = []
        tag = self._tag()
        for r in self.rows:
            text, color = self.STATE[r["state"]]
            nodes = r["nodes"][0] + (f"  + {len(r['nodes']) - 1}" if len(r["nodes"]) > 1 else "")
            if r["state"] == "absent":
                text %= r["published"]
            if r["state"] == "mismatch":
                text %= r["other"]
            it = QtWidgets.QTreeWidgetItem([r["name"], "", text, re.split(r"[\\/]", r["xref"])[-1] or "This scene", nodes, r["kinds"][0]])
            it.setToolTip(0, r["path"]); it.setToolTip(4, "\n".join(r["nodes"][:40]))
            if r["state"] == "absent":
                it.setToolTip(2, f"v{r['published']:03d} is published, but without this cache")
            if r["state"] == "mismatch":
                it.setToolTip(2, f"The movement is here on v{r['version']:03d} and the geometry in the XRef on v{r['other']:03d}: put both on the same version")
            if not r["xref"] and all("xform" in k.lower() for k in r["kinds"]):
                it.setText(5, "Movement"); it.setToolTip(5, r["kinds"][0] + ": the movement of the objects. Their geometry can be in an XRef")
            if r["xref"]:
                it.setIcon(3, tag)
                it.setToolTip(3, r["xref"] + "\nXRef: open that file to change the version")
                for c in (0, 4, 5): it.setForeground(c, QtGui.QBrush(QtGui.QColor("#a0a0a0")))
                it.setForeground(3, QtGui.QBrush(QtGui.QColor("#7cc4d0")))
            it.setForeground(2, QtGui.QBrush(QtGui.QColor(color)))
            self.view.addTopLevelItem(it)
            cb = QtWidgets.QComboBox()
            nums = sorted(set(r["versions"]) | ({r["version"]} if r["version"] is not None else set()), reverse=True)
            for n in nums: cb.addItem(f"v{n:03d}" + ("  latest" if n == r["latest"] and len(nums) > 1 else ""), n)
            if nums: cb.setCurrentIndex(nums.index(r["version"]))
            else: cb.addItem("–", None)
            cb.setEnabled(len(nums) > 1 and not r["xref"])
            cb.currentIndexChanged.connect(self._pending)
            self.view.setItemWidget(it, 1, cb); self.combos.append(cb)
        n = {k: sum(r["state"] == k for r in self.rows) for k in self.STATE}
        self.sum_lbl.setText("No caches in this scene" if not self.rows else
                             f"{len(self.rows)} cache{'s' if len(self.rows) != 1 else ''}" +
                             (f"  ·  {n['update']} with a new version" if n["update"] else "") +
                             (f"  ·  {n['missing']} missing" if n["missing"] else "") +
                             (f"  ·  {n['mismatch']} not matching its XRef" if n["mismatch"] else "") +
                             (f"  ·  {n['absent']} not in the last version" if n["absent"] else "") +
                             ("  ·  all up to date" if not n["update"] and not n["missing"] and not n["absent"] and not n["mismatch"] else ""))
        self._pending(); self._selection()

    def _changes(self):
        return [(r, cb.currentData()) for r, cb in zip(self.rows, self.combos)
                if not r["xref"] and cb.currentData() is not None and cb.currentData() != r["version"] and cb.currentData() in r["versions"]]

    def _pending(self, *a):
        n = len(self._changes())
        self.btn_apply.setEnabled(n > 0)
        self.btn_apply.setText(f"Apply {n} change{'s' if n != 1 else ''}" if n else "Apply")

    def _selection(self):
        rows = self._selected()
        own = [r for r in rows if not r["xref"]]
        self.btn_sel.setEnabled(any(h for r in rows for h in r["handles"])); self.btn_dir.setEnabled(len(rows) == 1); self.btn_link.setEnabled(len(rows) == len(own) == 1)

    def _selected(self):
        return [self.rows[i.row()] for i in self.view.selectionModel().selectedRows()] if self.rows else []

    def _all_latest(self):
        for r, cb in zip(self.rows, self.combos):
            if r["latest"] is not None and not r["xref"]: cb.setCurrentIndex(max(0, cb.findData(r["latest"])))

    def _set_path(self, jobs):
        """[(row, new path)] → how many references didn't take it. One undo step."""
        bad = 0
        with pymxs.undo(True, "Cache Rig · version"):
            for r, path in jobs:
                bad += len(rt.STM_CR_set(rt.Array(*r["refs"]), path) or [])
        rt.redrawViews()
        return bad

    def _apply(self):
        ch = self._changes()
        if not ch: return
        try:
            bad = self._set_path([(r, r["versions"][v]) for r, v in ch])
            msg = f"{len(ch)} cache{'s' if len(ch) != 1 else ''} changed" + (f"  ·  {bad} objects didn't take it" if bad else "")
        except Exception as e:
            bad, msg = 1, f"Error: {e}"
        self.info.setText(msg)
        if hasattr(self.host, "_set_status"):
            self.host._set_status("Caches changed" if not bad else "Cache Rig", "#70aa70" if not bad else "#d4a017", msg)
        self.refresh(keep_info=True)

    def _select(self):
        want = sorted({h for r in self._selected() for h in r["handles"] if h})
        if not want:
            if self._selected(): self.info.setText("Those objects are inside an XRef Scene: they can't be selected from here")
            return
        n = int(rt.STM_CR_select(rt.Array(*want)) or 0)
        left = len(want) - n
        self.info.setText(f"{n} object{'s' if n != 1 else ''} selected" + (f"  ·  {left} hidden or frozen" if left > 0 else ""))

    def _folder(self):
        d = os.path.dirname(self._selected()[0]["path"])
        while d and not os.path.isdir(d) and os.path.dirname(d) != d: d = os.path.dirname(d)
        self.host._open_in_explorer(d)

    def _relink(self):
        r = self._selected()[0]
        ext = os.path.splitext(r["name"])[1]
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose the cache", os.path.dirname(r["path"]), f"Cache (*{ext});;All files (*)")
        if not f: return
        f = os.path.normpath(f)
        m = CR_FRAME.search(r["name"])
        if m:                                                # a sequence: back to its frame token
            d, n = os.path.split(f)
            f = os.path.join(d, re.sub(r"-?\d+(?=\.[^.]+\Z)", lambda _: m.group(0), n))
        bad = self._set_path([(r, f)])
        self.info.setText("File changed" if not bad else f"{bad} objects didn't take it")
        self.refresh(keep_info=True)
