# -*- coding: utf-8 -*-
"""
Shot Rig — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Shot Rig).

What the open shot uses (rig, assets, caches, render profile), the version of each and what is newer, plus those tools
as tabs. The tabs are Light Rig, Lookdev Rig's Shading and Cache Rig themselves: same code, same data in the scene, so
their own windows can be used in parallel.

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the toolbar's
widgets, colours and glyphs, SceneLightsDialog and CacheRigDialog without importing them. Not meant to be run on its own.
"""
import time
import stm_rig_ui

G_RENDER = _g('<rect x="1.6" y="4.4" width="12.8" height="8.8" rx="1.4" fill="none" stroke="{b}" stroke-width="1.2"/>'
              '<path d="M5.2,4.4 L6.2,2.6 H9.8 L10.8,4.4" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
              '<circle cx="8" cy="8.8" r="2.5" fill="none" stroke="{a}" stroke-width="1.4"/>')

G_DOT = _g('<circle cx="8" cy="8" r="2.6" fill="{b}"/>')


def shot_rows(lights=None, shading=None, caches=None, render=None):
    """The rows of the first page: [dict(part, name, version, state, text, detail, made, key, tip, inside)]. None: that part couldn't be read.
    state: ok / update / problem / none. lights and render: Light Rig's rig_status() and render_status(). shading: ShadingTab's
    status(). caches: cr_rows(). made: who published that version. inside: [(name, what)] this shot has its own way."""
    v3 = lambda v: "v%03d" % v
    join = lambda *t: "  ·  ".join(x for x in t if x)
    count = lambda n, one, many=None: "%d %s" % (n, one if n == 1 else many or one + "s") if n else ""
    out = []

    def add(part, name, version, state, text, key=None, tip="", detail="", made="", inside=()):
        out.append(dict(part=part, name=name, version=version, state=state, text=text, key=key, tip=tip, detail=detail, made=made, inside=list(inside)))

    def by(r):
        """Where and when that version was published."""
        s = r.get("source") or {}
        day = str(s.get("date") or "")[:16].replace("T", " ")
        return join(s.get("shot") or "", s.get("user") or "", day, r.get("note") or "")

    if lights is None:
        add("Lights", "—", "", "problem", "Could not be read")
    else:
        rigs, local = lights
        for r in rigs:
            used = sorted(r["versions"])
            newer = bool(used and r["latest"] and r["latest"] > used[0])
            notes = [count(r["changed"], "local change"), count(r["missing"], "light", "lights") + " missing" if r["missing"] else "",
                     count(r["errors"], "light", "lights") + " can't be read" if r["errors"] else ""]
            bad = r["missing"] or r["errors"]
            state = "update" if newer else "problem" if bad else "ok"
            add("Lights", r["name"], ", ".join(map(v3, used)) or "—", state,
                join(v3(r["latest"]) + " available" if newer else "" if any(notes) else "Latest version", *notes), r["name"],
                detail=count(r.get("lights", 0), "light"), made=by(r), inside=r.get("edits", ()))
        if local:
            add("Lights", count(len(local), "local light"), "", "none", "Only in this scene", "", "\n".join(local), inside=[(n, "") for n in local])
        if not rigs and not local:
            add("Lights", "No lights", "", "none", "")

    if shading is None:
        add("Shading", "—", "", "problem", "Could not be read")
    else:
        for a in shading:
            newer = bool(a["version"] and a["latest"] and a["latest"] > a["version"])
            text = (v3(a["latest"]) + " available" if newer else "Not published" if not a["latest"] else
                    "Not linked  ·  %s published" % v3(a["latest"]) if not a["version"] else "" if a["changes"] else "Latest version")
            add("Shading", a["name"], v3(a["version"]) if a["version"] else "—",
                "update" if newer else "none" if not a["version"] else "ok", join(text, count(a["changes"], "local change")), a["name"],
                "", join(count(a.get("objects", 0), "object"), count(a.get("materials", 0), "material")), by(a), a["kept"])
        if not shading:
            add("Shading", "No assets", "", "none", "Made in the Shading tab")

    if caches is None:
        add("Caches", "—", "", "problem", "Could not be read")
    else:
        fine = [r for r in caches if r["state"] == "ok"]
        group = len(fine) > 40
        for r in caches:
            if group and r["state"] == "ok":
                continue
            text = {"missing": "File missing", "ok": "Latest version" if r["version"] is not None else "No version in its path",
                    "update": "%s available" % v3(r["latest"] or 0), "absent": "Not in %s" % v3(r["published"]),
                    "mismatch": "XRef on %s" % v3(r["other"] or 0)}[r["state"]]
            xref = re.split(r"[\\/]", r["xref"])[-1]
            state = {"missing": "problem", "mismatch": "problem", "absent": "problem", "ok": "ok"}.get(r["state"], "none" if xref else "update")
            add("Caches", r["name"], v3(r["version"]) if r["version"] is not None else "—", state,
                join(text, "in " + xref if xref else ""), (r["path"], r["xref"]), r["path"],
                join(count(len(r["nodes"]), "object"), r["kinds"][0].replace("_Object", "").replace("Object", "") if r["kinds"] else ""))
        if group:
            add("Caches", count(len(fine), "cache") + (" more" if len(fine) < len(caches) else ""), "", "ok", "Latest version")
        if not caches:
            add("Caches", "No caches", "", "none", "")

    if render is None:
        add("Render", "—", "", "problem", "Could not be read")
    else:
        for r in render:
            newer = r["latest"] > r["version"]
            add("Render", "%s  ·  %s" % (r["name"], r["quality"].capitalize()), v3(r["version"]), "update" if newer else "ok",
                join(v3(r["latest"]) + " available" if newer else "" if r["changed"] else "Latest version",
                     count(r["changed"] or 0, "local change")), r["quality"], "",
                join("%d × %d" % tuple(r["size"]) if r.get("size") else "", "in use" if r.get("on") else ""), by(r), r.get("edits", ()))
        if not render:
            add("Render", "No profile", "—", "none", "Choose or publish one in the Render tab")
    return out


class _ShotTree(QtWidgets.QTreeWidget):
    """The list of Light Rig with an arrow and an icon on each row, like the layers of Render Passes."""
    ROW = 28

    def __init__(self, heads, widths):
        super().__init__()
        self.setHeaderLabels(heads); self.setUniformRowHeights(True); self.setIndentation(18)
        self.setIconSize(QtCore.QSize(16, 16)); self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.setExpandsOnDoubleClick(False); self.setAllColumnsShowFocus(True)
        self.setItemDelegate(_VersionDelegate(self))
        h = self.header(); h.setSectionsMovable(False); h.setStretchLastSection(False); h.setMinimumSectionSize(40)
        for i, w in enumerate(widths):
            if w > 0: self.setColumnWidth(i, w)
            else: h.setSectionResizeMode(i, QtWidgets.QHeaderView.Stretch)

    def drawBranches(self, p, rect, index):
        if not self.model().hasChildren(index): return
        p.save(); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor("#d8d8d8"))
        x, y = rect.right() - 8, rect.center().y() + 1
        pts = ((-4, -3), (6, -3), (1, 4)) if self.isExpanded(index) else ((-2, -5), (-2, 5), (5, 0))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x + a, y + b) for a, b in pts])); p.restore()


class _VersionDelegate(QtWidgets.QStyledItemDelegate):
    """The version as a teal label. The rest, plain text."""
    def sizeHint(self, opt, index): return QtCore.QSize(super().sizeHint(opt, index).width(), _ShotTree.ROW)

    def initStyleOption(self, opt, index):
        super().initStyleOption(opt, index)
        if index.column() == 0: opt.textElideMode = QtCore.Qt.ElideMiddle     # the end of a file name has its version

    def paint(self, p, opt, index):
        opt = QtWidgets.QStyleOptionViewItem(opt); opt.state &= ~QtWidgets.QStyle.State_Selected & ~QtWidgets.QStyle.State_MouseOver
        text = str(index.data() or "")
        if index.column() != 1 or not text.startswith("v"): return super().paint(p, opt, index)
        w = opt.fontMetrics.horizontalAdvance(text) + 16
        r = QtCore.QRectF(opt.rect.left() + 2.5, opt.rect.top() + 4.5, min(w, opt.rect.width() - 6), opt.rect.height() - 9)
        p.save(); p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor("#2f7d86"), 1)); p.setBrush(QtGui.QColor("#263639")); p.drawRoundedRect(r, 2, 2)
        p.setPen(QtGui.QColor(IC_ACCENT)); p.setFont(opt.font); p.drawText(r, QtCore.Qt.AlignCenter, text); p.restore()


class ShotDialog(StmToolDialog):
    PAGES = ("Shot", "Lights", "Shading", "Caches", "Render")
    TITLE = "Shot Rig"
    GLYPHS = {"Shot": G_SHOT, "Lights": G_LIGHTRIG, "Shading": _svg_lookdev, "Caches": G_CACHE, "Render": G_RENDER}
    COLORS = {"ok": "#82c693", "update": "#efb75a", "problem": "#f28378", "none": "#9a9a9a"}
    EXTRA = """
        QTreeWidget#shot_list { font-size: 9pt; }
        QTreeWidget#shot_list::item { padding: 0 3px; }
        QTreeWidget#shot_list::item:selected, QTreeWidget#shot_list::branch:selected { background-color: #265460; }
        QWidget#row_cell { background: transparent; }
        QDialog, QWidget#page, QStackedWidget, QStackedWidget > QWidget#shot_page { background: #282828; }
        QPushButton#row_update { color: #efb75a; background: #2a2a2a; border: 1px solid #8a6a2c; padding: 4px 11px; font-size: 8.5pt; }
        QPushButton#row_update:hover { background: #3c3524; }
        QTabBar { background: #282828; }
        QTabBar::tab { background: transparent; color: #a8a8a8; padding: 8px 16px; border: none; border-bottom: 2px solid transparent; font-size: 9.5pt; }
        QTabBar::tab:selected { color: #ffffff; border-bottom-color: #4ec9c9; }
        QTabBar::tab:hover { color: #eeeeee; background: #333333; }
        QFrame#pass_bar { background: #46381f; border: 1px solid #8a6a2c; border-radius: 4px; }
        QFrame#pass_bar QLabel { color: #ffd58a; font-size: 9pt; }
        QPushButton:disabled, QPushButton#ok_btn:disabled { background: #2a2a2a; border-color: #3a3a3a; color: #707070; }
    """

    def __init__(self, parent=None):
        super().__init__(G_SHOT, self.TITLE, "Everything this shot uses, and what is newer", parent)
        self.host = parent
        self.light = self.shading = self.caches = None
        self.errors, self.rows, self._scene, self._ready, self.closed, self.opened, self._slow = {}, [], None, False, set(), set(), False
        self.setStyleSheet(self.styleSheet() + self.EXTRA)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowMinMaxButtonsHint)
        outer = self.layout()
        outer.itemAt(outer.count() - 1).widget().hide()       # the footer: each page has its own
        self.body.setContentsMargins(0, 0, 0, 0); self.body.setSpacing(0)
        self.top = QtWidgets.QVBoxLayout(); self.top.setContentsMargins(16, 12, 16, 4); self.body.addLayout(self.top)
        self.bar = QtWidgets.QTabBar(); self.bar.setDrawBase(False); self.bar.setExpanding(False)
        for name in self.PAGES: self.bar.addTab(name)
        self.bar.setIconSize(QtCore.QSize(28, 20))
        line = QtWidgets.QHBoxLayout(); line.setContentsMargins(16, 0, 16, 0); line.addWidget(self.bar); line.addStretch()
        self.body.addLayout(line)
        rule = QtWidgets.QFrame(); rule.setFixedHeight(1); rule.setStyleSheet("background: #3d3d3d;"); self.body.addWidget(rule)
        self.stack = QtWidgets.QStackedWidget(); self.body.addWidget(self.stack, 1)
        self.stack.addWidget(self._overview())
        self.wait = self.label("", "hint"); self.wait.setAlignment(QtCore.Qt.AlignCenter); self.stack.addWidget(self.wait)
        self.bar.currentChanged.connect(self._page)
        self.setMinimumSize(780, 560)
        self.resize(980, 860)
        try:
            geo = self._settings().value("geometry")
            if geo is not None: self.restoreGeometry(geo)
        except Exception:
            pass
        took = []
        for which in ("light", "caches", "shading"):
            start = time.time(); self._build(which); took.append(f"{which} {time.time() - start:.1f} s")
        self._ready = True
        self._scene = self._file()
        start = time.time(); self.draw(); took.append(f"list {time.time() - start:.1f} s")
        print("[Shot Rig] opened: " + ", ".join(took))

    # ── the tools, as pages ──
    def _build(self, which):
        """Creates one of the tools inside this window. An error stays in its page: the others keep working."""
        try:
            if which == "light":
                w = self._embed(SceneLightsDialog(self))
                w.tabs.setTabVisible(0, False)               # Lights is a tab of this window. Render keeps Render / Project
                w.tabs.setStyleSheet(w.tabs.styleSheet() + "QTabBar { background: #313131; } QStackedWidget, QStackedWidget > QWidget { background: #313131; }")
                self.top.addWidget(w.head)                   # shot, Preview / Final and Motion Blur: always at hand
                w.head.setStyleSheet(w.styleSheet())
                for b in (w.btn_prev, w.btn_final, w.mb_button, w.profile_news): b.clicked.connect(lambda *_: self.later())
            elif which == "caches":
                w = self._embed(CacheRigDialog(self)); w.host = self.host
                for i, wd in enumerate((290, 110, 125, 175, 150)): w.view.setColumnWidth(i, wd)
            else:
                w = self._shading_tab(); w.compact()
                for b in w.findChildren(QtWidgets.QPushButton):
                    if b.text() == "Close": b.hide()
            self.stack.addWidget(w)
            setattr(self, which, w)
        except Exception as e:
            self.errors[which] = str(e)
            print(f"[Shot] {which}: {e}")

    def _embed(self, dlg):
        dlg.setWindowFlags(QtCore.Qt.Widget)
        dlg.setWindowState(QtCore.Qt.WindowNoState)
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        dlg.setAttribute(QtCore.Qt.WA_Moved, True)            # a dialog centres itself on the screen when shown, unless moved
        dlg.setMinimumSize(0, 0)
        dlg.installEventFilter(self)
        lay = dlg.layout()
        if lay.count() and lay.itemAt(0).widget() is not None: lay.itemAt(0).widget().hide()
        for b in dlg.findChildren(QtWidgets.QPushButton):
            if b.text() == "Close": b.hide()
        return dlg

    def _shading_tab(self):
        shared = os.path.join(os.environ.get("STUDIO_TOOLBAR_ROOT", STUDIO_ROOT), "shared", "python")
        for p in (TOOLS_DIR, os.path.join(TOOLS_DIR, "lookdev"), shared):
            if p not in sys.path: sys.path.insert(0, p)
        from studio_lookdev_max import shading_tab
        return shading_tab.ShadingTab(self, lazy=True)

    def eventFilter(self, obj, e):
        # Escape closes a dialog: inside this window it would leave an empty page
        if e.type() == QtCore.QEvent.KeyPress and e.key() == QtCore.Qt.Key_Escape and obj is not self:
            self.close(); return True
        return super().eventFilter(obj, e)

    def _page(self, i):
        name = self.PAGES[i]
        w = {"Shot": self.stack.widget(0), "Lights": self.light, "Render": self.light, "Shading": self.shading, "Caches": self.caches}[name]
        if w is None:
            why = self.errors.get({"Lights": "light", "Render": "light"}.get(name, name.lower()), "")
            self.wait.setText(f"{name} could not start\n{why}"); self.stack.setCurrentWidget(self.wait); return
        if w is self.light:
            self.light.tabs.tabBar().setVisible(name == "Render")
            self.light.tabs.setCurrentIndex(0 if name == "Lights" else max(1, self.light.tabs.currentIndex()))
        self.stack.setCurrentWidget(w)
        if name == "Shot": self.later()

    def go(self, name): self.bar.setCurrentIndex(self.PAGES.index(name))

    # ── first page ──
    def _overview(self):
        page = QtWidgets.QWidget(); page.setObjectName("shot_page"); v = QtWidgets.QVBoxLayout(page); v.setContentsMargins(16, 14, 16, 12); v.setSpacing(10)
        self.pass_bar = QtWidgets.QFrame(); self.pass_bar.setObjectName("pass_bar")
        h = QtWidgets.QHBoxLayout(self.pass_bar); h.setContentsMargins(12, 7, 8, 7)
        self.pass_lbl = QtWidgets.QLabel(""); h.addWidget(self.pass_lbl, 1)
        b = QtWidgets.QPushButton("Back to Base"); b.setAutoDefault(False); b.clicked.connect(lambda *_: self.to_base()); h.addWidget(b)
        self.pass_bar.hide(); v.addWidget(self.pass_bar)
        box = QtWidgets.QFrame(); box.setObjectName("card"); c = QtWidgets.QVBoxLayout(box); c.setContentsMargins(12, 12, 12, 12); v.addWidget(box, 1)
        self.view = _ShotTree(["In this shot", "Version", "Status", "Contents", "Published", ""], (0, 78, 170, 190, 0, 96))
        self.view.setObjectName("shot_list"); self.view.setStyleSheet(stm_rig_ui.LIST + self.EXTRA); c.addWidget(self.view, 1)
        self.view.itemDoubleClicked.connect(lambda it, _c: self.open_row(it.data(0, QtCore.Qt.UserRole)))
        self.view.itemCollapsed.connect(lambda it: self._folded(it, False))
        self.view.itemExpanded.connect(lambda it: self._folded(it, True))
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.info = self.label("", "result"); self.info.setWordWrap(True); row.addWidget(self.info, 1)
        row.addWidget(self.flat_button("Refresh", lambda: self.refresh(), "Reads the scene and the published versions again"))
        self.btn_all = self.main_button("Update all", lambda: self.update_all()); row.addWidget(self.btn_all)
        v.addLayout(row)
        return page

    def _read(self, name, fn):
        try:
            return fn()
        except Exception as e:
            print(f"[Shot] {name}: {e}"); return None

    def draw(self, scan=True):
        """Fills the first page with what the tools have already read. scan: looks for the scene's assets again."""
        start = time.time()
        self.rows = shot_rows(self._read("Lights", self.light.rig_status) if self.light and self.light.model else None,
                              self._read("Shading", lambda: self.shading.status(scan)) if self.shading else None,
                              self.caches.rows if self.caches else None,
                              self._read("Render", self.light.render_status) if self.light and self.light.model else None)
        newer = [r for r in self.rows if r["state"] == "update"]
        at = self.view.verticalScrollBar().value()
        self.view.blockSignals(True); self.view.clear()
        for i, name in enumerate(self.PAGES[1:], 1):
            mine = [r for r in self.rows if r["part"] == name]
            n = sum(r["state"] == "update" for r in mine); bad = sum(r["state"] == "problem" for r in mine)
            self.bar.setTabIcon(i, self._icon(name, "problem" if bad else "update" if n else ""))
            head = self._line(self.view, dict(part=name, key=None), (name,), name, self.GLYPHS[name], IC_ACCENT)
            f = head.font(0); f.setBold(True); head.setFont(0, f); head.setForeground(0, QtGui.QColor("#ffffff"))
            for r in mine:
                key = f"{name}/{r['name']}"
                it = self._line(head, r, (r["name"], r["version"] if r["version"] != "—" else "", r["text"], r["detail"], r["made"]), key, self.GLYPHS[name])
                local = "local change" in r["text"] and r["state"] == "ok"
                it.setForeground(2, QtGui.QColor("#59d3d4" if local else self.COLORS[r["state"]]))
                it.setToolTip(0, r["tip"] or r["name"])
                if r["state"] == "update":
                    b = QtWidgets.QPushButton("Update…"); b.setObjectName("row_update"); b.setAutoDefault(False)
                    b.clicked.connect(lambda _=False, row=r: self.update_rows([row]))
                    cell = QtWidgets.QWidget(); cell.setObjectName("row_cell"); l = QtWidgets.QHBoxLayout(cell); l.setContentsMargins(0, 3, 6, 3); l.addStretch(); l.addWidget(b)
                    self.view.setItemWidget(it, 5, cell)
                for what, how in r["inside"]:
                    sub = self._line(it, r, (what, "", how), key + "/" + what, G_LIGHT if name == "Lights" else G_DOT)
                    sub.setForeground(0, QtGui.QColor("#a6a6a6")); sub.setForeground(2, QtGui.QColor("#a6a6a6")); sub.setToolTip(2, how)
                it.setExpanded(key in self.opened)                        # what this shot changed: folded until asked for
            head.setExpanded(name not in self.closed)
        self.view.blockSignals(False); self.view.verticalScrollBar().setValue(at)
        self.bar.setTabIcon(0, self._icon("Shot", ""))
        self.btn_all.setEnabled(bool(newer))
        self.btn_all.setText(f"Update all  ·  {len(newer)}" if newer else "Update all")
        on = self._pass_on()
        self.pass_bar.setVisible(bool(on))
        self.pass_lbl.setText(f"The render pass {on} is on: some layers can be off or matte, and the lights can have other values." if on else "")
        self._slow = time.time() - start > 0.5

    def _folded(self, it, on):
        key = it.data(0, QtCore.Qt.UserRole + 1)
        if it.parent() is None: (self.closed.discard if on else self.closed.add)(key)
        else: (self.opened.add if on else self.opened.discard)(key)

    def _line(self, parent, r, texts, key, glyph, accent="#a8a8a8"):
        it = QtWidgets.QTreeWidgetItem(parent, list(texts))
        it.setIcon(0, menu_icon(glyph, base="#d0d0d0" if accent == IC_ACCENT else "#a8a8a8", accent=accent))
        it.setData(0, QtCore.Qt.UserRole, r); it.setData(0, QtCore.Qt.UserRole + 1, key)
        for c in (3, 4): it.setForeground(c, QtGui.QColor("#969696")); it.setToolTip(c, it.text(c))
        return it

    def _icon(self, name, state):
        """The tool's icon, with a dot when it has something newer (amber) or to check (red)."""
        pm = QtGui.QPixmap(56 if state else 40, 40); pm.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.drawPixmap(16 if state else 0, 0, _svg_to_pixmap(self.GLYPHS[name](IC_BASE, IC_ACCENT), 40))
        if state:
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(self.COLORS[state])); p.drawEllipse(0, 14, 11, 11)
        p.end()
        return QtGui.QIcon(pm)

    def open_row(self, r):
        self.go(r["part"])
        if r["part"] == "Shading" and r["key"] and self.shading: self.shading.show_asset(r["key"])

    # ── keeping up with the scene and with the tools' own windows ──
    @staticmethod
    def _file(): return str(rt.maxFilePath) + str(rt.maxFileName)

    def later(self): QtCore.QTimer.singleShot(0, self._later)

    def _later(self):
        try:
            if self.isVisible() and not QtWidgets.QApplication.activeModalWidget(): self.draw(scan=False)
        except RuntimeError:                                 # closed meanwhile
            pass

    def refresh(self):
        self.info.setText("")
        if self.light: self.light.refresh()
        if self.caches: self.caches.refresh()
        self._scene = self._file()
        self.draw()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and getattr(self, "_ready", False) and self.isActiveWindow() \
                and not QtWidgets.QApplication.activeModalWidget():
            QtCore.QTimer.singleShot(0, self._back)

    def _back(self):
        """The window is in front again. Light Rig and Shading look at the scene on their own. In a scene where filling the
        list takes long, Refresh does it."""
        try:
            if not self.isVisible(): return
            other = self._file() != self._scene
            if self._slow and not other: return
            if self.caches:
                if other: self.caches.refresh()
                else: self.caches.check()
            self._scene = self._file()
            if self.shading and self.shading.isVisible(): self.shading.check_updates()
            self.draw(scan=other or self.bar.currentIndex() == 2)
        except RuntimeError:
            pass

    # ── updating: each tool with its own list of changes ──
    def update_all(self): self.update_rows([r for r in self.rows if r["state"] == "update"])

    def update_rows(self, rows):
        by = {}
        for r in rows: by.setdefault(r["part"], []).append(r["key"])
        said = []
        self.setEnabled(True)
        try:
            if "Lights" in by:
                self.light.updates(); said.append(self.light.sum_lbl.text())
            for a in by.get("Shading", []):
                if self.shading.show_asset(a):
                    self.shading._update(); said.append(self.shading.sum_lbl.text())
            if "Caches" in by: said.append(self._update_caches(by["Caches"]))
            if "Render" in by:
                self.light.take_news(); said.append(self.light.sum_lbl.text())
        except Exception as e:
            said.append(f"Error: {e}")
        self.draw()
        self.info.setText("\n".join(dict.fromkeys(t for t in said if t)))

    def _update_caches(self, keys):
        c = self.caches
        c.refresh()
        jobs = [(r, r["versions"][r["latest"]]) for r in c.rows if (r["path"], r["xref"]) in keys and r["state"] == "update" and not r["xref"]]
        if not jobs: return ""
        text = "\n".join(f"{r['name']}    v{r['version']:03d}  →  v{r['latest']:03d}" for r, _p in jobs[:15])
        if len(jobs) > 15: text += f"\n… and {len(jobs) - 15} more"
        if QtWidgets.QMessageBox.question(self, "Update caches", text + "\n\nOnly the file changes. Materials, layers and modifiers stay.",
                                          QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel,
                                          QtWidgets.QMessageBox.Yes) != QtWidgets.QMessageBox.Yes: return "Caches not changed."
        bad = c._set_path(jobs)
        c.refresh()
        return f"{len(jobs)} cache{'s' if len(jobs) != 1 else ''} updated" + (f", {bad} objects didn't take it" if bad else "") + "."

    # ── render passes ──
    def _pass_on(self):
        try:
            return self.light.S.active_pass()[0] if self.light else ""
        except Exception:
            return ""

    def to_base(self):
        try:
            notes = _passes_module().switch("") or []
            if notes: print("[Render Passes]\n  " + "\n  ".join(notes))
            text = "Back in Base." + (f" {len(notes)} notes in the Listener." if notes else "")
        except Exception as e:
            text = f"Render pass not changed: {e}"
        self.refresh(); self.info.setText(text)

    # ── size and place as they were left ──
    def _settings(self): return QtCore.QSettings("StudioToolbar", "Shot")

    def hideEvent(self, e):
        try:
            self._settings().setValue("geometry", self.saveGeometry())
        except Exception:
            pass
        super().hideEvent(e)
