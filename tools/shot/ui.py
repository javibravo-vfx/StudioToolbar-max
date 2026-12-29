# -*- coding: utf-8 -*-
"""
Shot — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Shot).

What the open shot uses (rig, assets, caches, render profile), the version of each and what is newer, plus those tools
as tabs. The tabs are Light Rig, Lookdev Rig's Shading and Cache Rig themselves: same code, same data in the scene, so
their own windows can be used in parallel.

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the toolbar's
widgets, colours and glyphs, SceneLightsDialog and CacheRigDialog without importing them. Not meant to be run on its own.
"""


def shot_rows(lights=None, shading=None, caches=None, render=None):
    """The list of the Shot tab: [dict(part, name, version, state, text, key, tip)]. None: that part couldn't be read.
    state: ok / update / problem / none. lights and render: Light Rig's rig_status() and render_status(). shading: ShadingTab's
    status(). caches: cr_rows()."""
    v3 = lambda v: "v%03d" % v
    join = lambda *t: "  ·  ".join(x for x in t if x)
    count = lambda n, one, many=None: "%d %s" % (n, one if n == 1 else many or one + "s") if n else ""
    out = []

    def add(part, name, version, state, text, key=None, tip=""):
        out.append(dict(part=part, name=name, version=version, state=state, text=text, key=key, tip=tip))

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
                join(v3(r["latest"]) + " available" if newer else "" if any(notes) else "Latest version", *notes), r["name"])
        if local:
            add("Lights", count(local, "local light"), "—", "none", "Only in this scene", "")
        if not rigs and not local:
            add("Lights", "No lights", "", "none", "")

    if shading is None:
        add("Shading", "—", "", "problem", "Could not be read")
    else:
        for a in shading:
            newer = bool(a["version"] and a["latest"] and a["latest"] > a["version"])
            text = (v3(a["latest"]) + " available" if newer else "Not published" if not a["latest"] else
                    "Not linked  ·  %s published" % v3(a["latest"]) if not a["version"] else "" if a["kept"] else "Latest version")
            add("Shading", a["name"], v3(a["version"]) if a["version"] else "—",
                "update" if newer else "none" if not a["version"] else "ok", join(text, count(a["kept"], "local change")), a["name"])
        if not shading:
            add("Shading", "No assets", "", "none", "Made in the Shading tab")

    if caches is None:
        add("Caches", "—", "", "problem", "Could not be read")
    else:
        fine = [r for r in caches if r["state"] == "ok"]
        group = len(fine) > 6
        for r in caches:
            if group and r["state"] == "ok":
                continue
            text = {"missing": "File missing", "ok": "Latest version" if r["version"] is not None else "No version in its path",
                    "update": "%s available" % v3(r["latest"] or 0), "absent": "Not in %s" % v3(r["published"]),
                    "mismatch": "XRef on %s" % v3(r["other"] or 0)}[r["state"]]
            xref = re.split(r"[\\/]", r["xref"])[-1]
            state = {"missing": "problem", "mismatch": "problem", "absent": "problem", "ok": "ok"}.get(r["state"], "none" if xref else "update")
            add("Caches", r["name"], v3(r["version"]) if r["version"] is not None else "—", state,
                join(text, "in " + xref if xref else ""), (r["path"], r["xref"]), r["path"])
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
                     count(r["changed"] or 0, "local change")), r["quality"])
        if not render:
            add("Render", "No profile", "—", "none", "Choose or publish one in the Render tab")
    return out


class ShotDialog(StmToolDialog):
    PAGES = ("Shot", "Lights", "Shading", "Caches", "Render")
    COLORS = {"ok": "#82c693", "update": "#efb75a", "problem": "#f28378", "none": "#9a9a9a"}
    EXTRA = """
        QTreeWidget { background: #1f1f1f; color: #d8d8d8; border: 1px solid #3d3d3d; border-radius: 4px; font-size: 9pt; outline: none; }
        QTreeWidget::item { padding: 0 6px; border-bottom: 1px solid #2c2c2c; }
        QTreeWidget::item:selected { background: #2f4a54; color: #ffffff; }
        QHeaderView::section { background: #262626; color: #a4a4a4; border: none; border-bottom: 1px solid #3d3d3d; padding: 6px; font-size: 8pt; }
        QStackedWidget, QStackedWidget > QWidget#shot_page { background: #2b2b2b; }
        QWidget#row_cell { background: transparent; }
        QPushButton#row_update { color: #efb75a; background: #2a2a2a; border: 1px solid #8a6a2c; padding: 0 12px; font-size: 8.5pt; }
        QPushButton#row_update:hover { background: #3c3524; }
        QTabBar { background: #2b2b2b; }
        QTabBar::tab { background: transparent; color: #a8a8a8; padding: 8px 16px; border: none; border-bottom: 2px solid transparent; font-size: 9.5pt; }
        QTabBar::tab:selected { color: #ffffff; border-bottom-color: #4ec9c9; }
        QTabBar::tab:hover { color: #eeeeee; background: #333333; }
        QFrame#pass_bar { background: #46381f; border: 1px solid #8a6a2c; border-radius: 4px; }
        QFrame#pass_bar QLabel { color: #ffd58a; font-size: 9pt; }
        QPushButton:disabled { background: #262626; border-color: #333333; color: #6a6a6a; }
    """

    def __init__(self, parent=None):
        super().__init__(G_SHOT, "Shot", "", parent)
        self.host = parent
        self.light = self.shading = self.caches = None
        self.errors, self.rows, self._scene, self._ready = {}, [], None, False
        self.setStyleSheet(self.styleSheet() + self.EXTRA)
        self.setWindowFlag(QtCore.Qt.WindowMaximizeButtonHint, True)
        outer = self.layout()
        for i in range(outer.count()):                       # the tool header and the footer: each page has its own
            outer.itemAt(i).widget().setVisible(i == 1)
        self.body.setContentsMargins(0, 0, 0, 0); self.body.setSpacing(0)
        self.top = QtWidgets.QVBoxLayout(); self.top.setContentsMargins(16, 12, 16, 4); self.body.addLayout(self.top)
        self.bar = QtWidgets.QTabBar(); self.bar.setDrawBase(False); self.bar.setExpanding(False)
        for name in self.PAGES: self.bar.addTab(name)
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
        self._build("light")
        self._build("caches")
        self._build("shading")
        self._ready = True
        self._scene = self._file()
        self.draw()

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
            else:
                w = self._shading_tab()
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
        self.view = QtWidgets.QTreeWidget(); self.view.setRootIsDecorated(False); self.view.setUniformRowHeights(True)
        self.view.setHeaderLabels(["Part", "In this shot", "Version", "Status", ""])
        self.view.setFocusPolicy(QtCore.Qt.NoFocus)
        hd = self.view.header(); hd.setStretchLastSection(False); hd.setSectionsMovable(False)
        for i, w in enumerate((90, 300, 90, 0, 110)): self.view.setColumnWidth(i, w)
        hd.setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        hd.setSectionResizeMode(4, QtWidgets.QHeaderView.Fixed)
        self.view.itemDoubleClicked.connect(lambda it, _c: self.open_row(self.rows[self.view.indexOfTopLevelItem(it)]))
        v.addWidget(self.view, 1)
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

    def draw(self):
        """Fills the first page with what the tools have already read."""
        self.rows = shot_rows(self._read("Lights", self.light.rig_status) if self.light and self.light.model else None,
                              self._read("Shading", self.shading.status) if self.shading else None,
                              self.caches.rows if self.caches else None,
                              self._read("Render", self.light.render_status) if self.light and self.light.model else None)
        self.view.clear()
        last = None
        for r in self.rows:
            it = QtWidgets.QTreeWidgetItem([r["part"] if r["part"] != last else "", r["name"], r["version"], r["text"], ""])
            last = r["part"]
            f = it.font(0); f.setBold(True); it.setFont(0, f); it.setForeground(0, QtGui.QColor("#ffffff"))
            it.setForeground(3, QtGui.QColor(self.COLORS[r["state"]] if "local change" not in r["text"] or r["state"] != "ok" else "#59d3d4"))
            it.setToolTip(1, r["tip"] or r["name"]); it.setToolTip(3, r["text"])
            it.setSizeHint(0, QtCore.QSize(0, 36))
            self.view.addTopLevelItem(it)
            if r["state"] == "update":
                b = QtWidgets.QPushButton("Update…"); b.setObjectName("row_update"); b.setAutoDefault(False); b.setFixedHeight(24)
                b.clicked.connect(lambda _=False, row=r: self.update_rows([row]))
                cell = QtWidgets.QWidget(); cell.setObjectName("row_cell"); l = QtWidgets.QHBoxLayout(cell); l.setContentsMargins(0, 0, 8, 0); l.addStretch(); l.addWidget(b)
                self.view.setItemWidget(it, 4, cell)
        newer = [r for r in self.rows if r["state"] == "update"]
        self.btn_all.setEnabled(bool(newer))
        self.btn_all.setText(f"Update all  ·  {len(newer)}" if newer else "Update all")
        for i, name in enumerate(self.PAGES[1:], 1):
            states = {r["state"] for r in self.rows if r["part"] == name}
            self.bar.setTabIcon(i, self._dot("problem") if "problem" in states else self._dot("update") if "update" in states else QtGui.QIcon())
        on = self._pass_on()
        self.pass_bar.setVisible(bool(on))
        self.pass_lbl.setText(f"The render pass {on} is on: some layers can be off or matte, and the lights can have other values." if on else "")

    def _dot(self, state):
        pm = QtGui.QPixmap(32, 32); pm.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(self.COLORS[state])); p.drawEllipse(9, 9, 14, 14); p.end()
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
            if self.isVisible() and not QtWidgets.QApplication.activeModalWidget(): self.draw()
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
        """The window is in front again. Light Rig and Shading look at the scene on their own."""
        try:
            if not self.isVisible(): return
            if self.caches:
                if self._file() != self._scene: self.caches.refresh()
                else: self.caches.check()
            self._scene = self._file()
            if self.shading and self.shading.isVisible(): self.shading.check_updates()
            self.draw()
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
