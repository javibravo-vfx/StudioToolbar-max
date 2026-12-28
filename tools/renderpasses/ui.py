# -*- coding: utf-8 -*-
"""
Render Passes — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Render Passes).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, styled_menu, rt…) without importing
them. Not meant to be run on its own. Engine: studio_passes_max/passes.py
"""


def _passes_module(fresh=False):
    if PATH_PASSES not in sys.path:
        sys.path.insert(0, PATH_PASSES)
    if fresh:                       # picks up updates on the studio drive without restarting Max
        for m in [m for m in sys.modules if m.split(".")[0] == "studio_passes_max"]:
            sys.modules.pop(m, None)
    from studio_passes_max import passes
    return passes


def retarget_render_passes():
    """Set Render calls it. Only does something while a render pass is on."""
    try:
        _passes_module().retarget()
    except Exception as e:
        print(f"[Render Passes] output of the active pass: {e}")


class RenderPassesDialog(StmToolDialog):
    MODES = (("visible", "Visible", "Renders normally. If the layer is off in Base, this pass switches it on"),
             ("matte", "Matte", "Cuts out what is behind it (alpha -1). It still casts shadows, light and reflections on the rest"),
             ("shadow", "Shadow", "Shadow catcher: a matte that keeps the shadows it receives, in the alpha"),
             ("off", "Off", "Hidden: not in the render at all, not even its shadow"))
    CELL = {"visible": ("#24464d", "#9fe6e4"), "matte": ("#121212", "#b8b8b8"), "shadow": ("#3a3350", "#c9bdf0"),
            "off": ("#2a2a2a", "#6f6f6f"), None: ("#4a2626", "#ff9d9d")}
    SIZES = (("100%", 100), ("50%", 50), ("25%", 25))

    def __init__(self, parent=None):
        super().__init__(G_PASSES, "Render Passes", "Several renders of the same scene, without duplicating objects", parent)
        self.P = _passes_module(fresh=True)
        self.toolbar = parent
        self._busy = False
        self.st, self.layers, self.light_names, self.element_names = {"passes": [], "active": ""}, {}, [], []
        self.tree = []
        self._build_pass_card()
        self._build_rules_card()
        self._build_render_card()
        self.note_lbl = self.label("", "result"); self.note_lbl.setWordWrap(True)
        self.foot.addWidget(self.note_lbl, 1)
        self.btn_render = self.main_button("Render passes", self._render)
        self.foot.addWidget(self.btn_render)
        self.setStyleSheet(self.styleSheet() + """
            QFrame#card QWidget#rules { background: transparent; }
            QFrame#card QPushButton#flat_btn { color:#d0d0d0; background:#2a2a2a; border:1px solid #474747; border-radius:3px; padding:4px 10px; }
            QFrame#card QPushButton#flat_btn:hover { background:#3b4648; border-color:#4ec9c9; color:#fff; }
            QFrame#card QPushButton#flat_btn:disabled { color:#6a6a6a; border-color:#383838; }
            QLabel#hint { color:#a0a0a0; }
            QScrollBar:vertical { background:#1f1f1f; width:10px; margin:0; border:none; }
            QScrollBar:horizontal { background:#1f1f1f; height:10px; margin:0; border:none; }
            QScrollBar::handle { background:#3f7f86; border-radius:4px; min-height:24px; min-width:24px; margin:1px; }
            QScrollBar::handle:hover { background:#4ec9c9; }
            QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; border:none; }
            QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }""")
        room = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.resize(min(1100, room.width() - 80), min(980, room.height() - 80))
        self._restore()
        self.refresh()

    # ── build ────────────────────────────────────────────────────────────────
    def _build_pass_card(self):
        c = self.card("Scene shows")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        self.pass_cb = QtWidgets.QComboBox(); self.pass_cb.setMinimumWidth(190)
        self.pass_cb.setToolTip("Base: the scene as you work on it. A pass: its mattes, lights, elements and output folder")
        self.pass_cb.activated.connect(lambda i: self.go(self.pass_cb.itemData(i) or ""))
        row.addWidget(self.pass_cb)
        self.btn_apply = self.flat_button("Reapply", lambda: self.go(self.st["active"]),
                                          "Objects imported or moved to another layer after switching get this pass's rules")
        row.addWidget(self.btn_apply)
        self.state_lbl = self.label("", "result"); row.addWidget(self.state_lbl, 1)
        row.addWidget(self.flat_button("+ Pass", self._add_pass, "A new pass, with the rules of the one that is on"))
        self.btn_more = self.flat_button("Pass ▾", self._pass_menu, "Rename, duplicate, delete, order")
        row.addWidget(self.btn_more)
        self.btn_presets = self.flat_button("Presets ▾", self._preset_menu, "Take the passes to another shot")
        row.addWidget(self.btn_presets)
        c.addLayout(row)

    def _table(self):
        t = QtWidgets.QTableWidget()
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        t.verticalHeader().setDefaultSectionSize(26)
        t.verticalHeader().setDefaultAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        t.verticalHeader().setMinimumWidth(230)
        t.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        t.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(lambda pos: self._cell_menu(t, t.indexAt(pos), t.viewport().mapToGlobal(pos)))
        for h, row in ((t.verticalHeader(), True), (t.horizontalHeader(), False)):      # titles: the whole row / column
            h.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            h.customContextMenuRequested.connect(lambda pos, h=h, row=row: self._title_menu(t, h, pos, row))
        t.setStyleSheet("""
            QTableWidget { background:#1f1f1f; color:#ddd; border:1px solid #3c3c3c; gridline-color:#383838; font-size:9pt; }
            QTableWidget::item:selected { border:2px solid #4ec9c9; }
            QHeaderView { background:#262626; }
            QHeaderView::section { background:#262626; color:#c8c8c8; border:none; border-bottom:1px solid #383838;
                                   border-right:1px solid #383838; padding:4px 8px; font-size:9pt; }
            QTableCornerButton::section { background:#262626; border:none; border-bottom:1px solid #383838; }""")
        return t

    def _title_menu(self, table, header, pos, is_row):
        i = header.logicalIndexAt(pos)
        if i < 0: return
        cells = [(i, c) for c in range(table.columnCount())] if is_row else [(x, i) for x in range(table.rowCount())]
        if not all(table.item(*c).isSelected() for c in cells):
            table.clearSelection()
            for c in cells: table.item(*c).setSelected(True)
        self._popup(self._menu_for(table), header.viewport().mapToGlobal(pos))

    def _cell_menu(self, table, index, where):
        """Right click: on a selected cell, for the whole selection; on another one, only for it."""
        if not index.isValid(): return
        if not table.item(index.row(), index.column()).isSelected():
            table.clearSelection(); table.item(index.row(), index.column()).setSelected(True)
        self._popup(self._menu_for(table), where)

    def _popup(self, menu, where):
        menu.exec(where)
        menu.deleteLater()

    def _menu_for(self, table):
        """The same choices as the buttons under the grid."""
        menu = styled_menu(self)
        n = len(table.selectedIndexes())
        if n == 1:
            i = table.selectedIndexes()[0]
            rows = (self._layer_rows() if table is self.t_layers else ["All lights"] + self.light_names
                    if table is self.t_lights else self.element_names)
            title = f"{rows[i.row()]} · {self.st['passes'][i.column()]['name']}"
        else:
            title = f"{n} cells"
        menu_section(menu, title, first=True)
        if table is self.t_layers:
            for mode, text, tip in self.MODES:
                menu_item(menu, text, tip=tip, slot=lambda _=False, m=mode: self._set_layers(m))
            menu.addSeparator()
            menu_item(menu, "Clear", tip="No rule: follows its parent layer", slot=lambda _=False: self._set_layers(None))
        elif table is self.t_lights:
            for m in (0.5, 1.5, 2.0, 3.0):
                menu_item(menu, f"× {m:g}", slot=lambda _=False, m=m: self._set_lights({"mult": m}))
            menu_item(menu, "Multiply…", slot=lambda _=False: self._ask_mult())
            menu.addSeparator()
            menu_item(menu, "Off", slot=lambda _=False: self._set_lights({"on": False}))
            menu_item(menu, "On", tip="On, even if it is off in Base", slot=lambda _=False: self._set_lights({"on": True}))
            menu_item(menu, "As Base", slot=lambda _=False: self._set_lights(None))
        else:
            for text, v in (("On", True), ("Off", False), ("As Base", None)):
                menu_item(menu, text, slot=lambda _=False, x=v: self._set_elements(x))
        return menu

    def _ask_mult(self):
        v, ok = QtWidgets.QInputDialog.getDouble(self, "Multiply", "Intensity ×", self.mult.value(), 0.0, 1000.0, 2)
        if ok:
            self.mult.setValue(v); self._set_lights({"mult": v})

    def _build_rules_card(self):
        c = self.card()
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setStyleSheet("QTabWidget::pane { border:0; } QTabBar::tab { background:transparent; color:#aaa; padding:5px 16px;"
                                "border:0; border-bottom:2px solid transparent; } "
                                "QTabBar::tab:selected { color:#fff; border-bottom:2px solid #4ec9c9; }")
        c.addWidget(self.tabs, 1)

        def page(title, hint):
            w = QtWidgets.QWidget(); w.setObjectName("rules"); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(0, 8, 0, 0); v.setSpacing(6)
            t = self._table(); v.addWidget(t, 1)
            row = QtWidgets.QHBoxLayout(); row.setSpacing(4); v.addLayout(row)
            h = self.label(hint, "hint"); h.setWordWrap(True); v.addWidget(h)
            self.tabs.addTab(w, title)
            return t, row
        self.t_layers, row = page("Objects", "Right click on a cell, or on the title of a row / column. Or select several and use the buttons. "
                                  "Red: a layer with no rule yet, it renders as visible. "
                                  "A layer that is off in Base is switched on by the passes that give it a rule.")
        self.others_lbl = self.label("", "hint"); self.others_lbl.setWordWrap(True)
        self.tabs.widget(0).layout().addWidget(self.others_lbl)
        for mode, text, tip in self.MODES:
            row.addWidget(self.flat_button(text, lambda _=False, m=mode: self._set_layers(m), tip))
        row.addWidget(self.flat_button("Clear", lambda: self._set_layers(None), "No rule: follows its parent layer"))
        row.addStretch()
        row.addWidget(self.flat_button("Selection to new layer…", self._to_layer,
                                       "Moves the objects selected in the scene to a layer of their own, to give them their rule"))

        self.t_lights, row = page("Lights", "Relative to Base: if the light changes in Base, every pass follows. "
                                  "A light you adjust in the viewport while a pass is on becomes that pass's own setting.")
        self.mult = QtWidgets.QDoubleSpinBox(); self.mult.setRange(0.0, 1000.0); self.mult.setDecimals(2)
        self.mult.setSingleStep(0.1); self.mult.setValue(1.5); self.mult.setPrefix("× ")
        row.addWidget(self.mult)
        row.addWidget(self.flat_button("Multiply", lambda: self._set_lights({"mult": self.mult.value()}), "Intensity × this, in the selected cells"))
        row.addWidget(self.flat_button("Off", lambda: self._set_lights({"on": False}), "Off in the selected cells"))
        row.addWidget(self.flat_button("On", lambda: self._set_lights({"on": True}), "On, even if it is off in Base"))
        row.addWidget(self.flat_button("As Base", lambda: self._set_lights(None), "Without a rule"))
        row.addStretch()

        self.t_elements, row = page("Render elements", "Which elements each pass saves. As Base: whatever Render Setup says.")
        for text, v in (("On", True), ("Off", False), ("As Base", None)):
            row.addWidget(self.flat_button(text, lambda _=False, x=v: self._set_elements(x)))
        row.addStretch()

    def _build_render_card(self):
        c = self.card("Render")
        self.ticks = QtWidgets.QHBoxLayout(); self.ticks.setSpacing(14); c.addLayout(self.ticks)
        self.tick = {}
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        self.cam_cb = QtWidgets.QComboBox(); self.cam_cb.setMinimumWidth(180)
        self.range_cb = QtWidgets.QComboBox(); self.range_cb.addItems(["Render Setup frames", "Current frame"])
        self.size_cb = QtWidgets.QComboBox()
        for text, v in self.SIZES:
            self.size_cb.addItem(text, v)
        for lab, w in (("Camera", self.cam_cb), ("Frames", self.range_cb), ("Size", self.size_cb)):
            row.addWidget(self.label(lab, "field_lbl")); row.addWidget(w); row.addSpacing(6)
        row.addStretch()
        c.addLayout(row)
        self.out_lbl = self.label("", "hint"); self.out_lbl.setWordWrap(True); c.addWidget(self.out_lbl)
        self.range_cb.currentIndexChanged.connect(self._show_output)
        self.size_cb.currentIndexChanged.connect(self._show_output)

    # ── size, place and tab, as they were left ──
    def _settings(self): return QtCore.QSettings("StudioToolbar", "RenderPasses")

    def _restore(self):
        try:
            st = self._settings()
            geo = st.value("geometry")
            if geo is not None: self.restoreGeometry(geo)
            self.tabs.setCurrentIndex(int(st.value("tab", 0)))
        except Exception as e:
            print(f"[Render Passes] window size: {e}")

    def hideEvent(self, e):
        try:
            st = self._settings()
            st.setValue("geometry", self.saveGeometry())
            st.setValue("tab", self.tabs.currentIndex())
        except Exception as x:
            print(f"[Render Passes] window size: {x}")
        super().hideEvent(e)

    # ── refresh ──────────────────────────────────────────────────────────────
    def event(self, e):
        if e.type() == QtCore.QEvent.WindowActivate and not self._busy and hasattr(self, "btn_render"):
            self.refresh()
        return super().event(e)

    def refresh(self):
        try:
            self.st = self.P.load()
            _objects, lights, self.layers = self.P.scan()
            self.tree = self.P.layer_tree(self.layers)
            others = self.P.other_layers(self.layers)
            self.others_lbl.setText("Not listed, no objects to render (lights are in the Lights tab): " + ", ".join(others))
            self.others_lbl.setVisible(bool(others))
            self.light_names = sorted({str(n.name) for n in lights}, key=str.lower)
            self.element_names = [k for k, _e, _i in self.P.elements()]
            stale = self.P.pending()
        except Exception as e:
            self._say(f"! {e}"); return
        names = [p["name"] for p in self.st["passes"]]
        on = self.st["active"]
        self.pass_cb.blockSignals(True); self.pass_cb.clear(); self.pass_cb.addItem("Base", "")
        for n in names:
            self.pass_cb.addItem(n, n)
        self.pass_cb.setCurrentIndex(max(0, self.pass_cb.findData(on))); self.pass_cb.blockSignals(False)
        self.btn_more.setEnabled(bool(on))
        self.btn_apply.setVisible(bool(stale))
        self.state_lbl.setText(f"{stale} object(s) don't follow it" if stale else
                               ("" if on else "The scene as you work on it") if names else "No passes yet: Presets ▾ › Start")
        self.state_lbl.setStyleSheet(f"color: {IC_ACCENT2};" if stale else "color: #8c8c8c;")
        self._fill_layers(); self._fill_lights(); self._fill_elements(); self._fill_ticks(); self._fill_cameras()
        self._show_output()

    def _setup(self, table, rows, tips=None):
        keep = {(i.row(), i.column()) for i in table.selectedIndexes()} if table.rowCount() == len(rows) else set()
        table.clear()
        table.setRowCount(len(rows)); table.setColumnCount(len(self.st["passes"]))
        table.setVerticalHeaderLabels(rows)
        table.setHorizontalHeaderLabels([("● " if p["name"] == self.st["active"] else "") + p["name"] for p in self.st["passes"]])
        return keep

    def _cell(self, table, r, c, text, colors, keep, tip=""):
        it = QtWidgets.QTableWidgetItem(text); it.setTextAlignment(QtCore.Qt.AlignCenter)
        it.setBackground(QtGui.QColor(colors[0])); it.setForeground(QtGui.QColor(colors[1]))
        if tip: it.setToolTip(tip)
        table.setItem(r, c, it)
        if (r, c) in keep: it.setSelected(True)

    def _layer_rows(self):
        return [n for n, _d in self.tree]

    def _layer_title(self, name, depth):
        d = self.layers.get(name)
        text = "      " * depth + name
        if d is None: return text + "   (sublayers)"
        return text + f"   ({d['objects']})" + ("  · off in Base" if d["off"] else "")

    def _fill_layers(self):
        rows = self._layer_rows()
        keep = self._setup(self.t_layers, [self._layer_title(n, d) for n, d in self.tree])
        text = {m: t for m, t, _ in self.MODES}
        for r, name in enumerate(rows):
            info = self.layers.get(name)            # None: a parent layer with nothing of its own
            vol = info and info["volumes"]
            for c, p in enumerate(self.st["passes"]):
                mode, frm = self.P.layer_mode(p, name)
                label, tip, colors = text.get(mode, "Set a rule"), "", self.CELL[mode]
                if mode is None and info is None:
                    label, tip, colors = "—", "Holds only sublayers. A rule here goes to the ones that have none", ("#1f1f1f", "#777777")
                elif mode is None and info["off"]:
                    label, tip, colors = "Off (Base)", "No rule: it stays off, as in Base", self.CELL["off"]
                if frm and frm != name:
                    label, tip = f"{label}  ↑", f"From its parent layer {frm}"
                if vol and mode in ("matte", "shadow"):
                    label, tip = label + "  (volumes off)", "A volume can't be a matte: it is switched off instead"
                self._cell(self.t_layers, r, c, label, colors, keep, tip)

    def _light_rows(self):
        return [self.P.ALL] + self.light_names

    def _fill_lights(self):
        rows = self._light_rows()
        keep = self._setup(self.t_lights, ["All lights"] + self.light_names)
        for r, key in enumerate(rows):
            for c, p in enumerate(self.st["passes"]):
                rule = p["lights"].get(key)
                if not rule:
                    text, col = "Base", ("#1f1f1f", "#777777")
                else:
                    bits = (["Off"] if rule.get("on") is False else ["On"] if rule.get("on") else [])
                    if rule.get("on") is not False and rule.get("mult", 1.0) != 1.0:
                        bits.append(f"×{rule['mult']:g}")
                    text = " ".join(bits) or "×1"
                    col = self.CELL["off"] if rule.get("on") is False else ("#4a3d1f", "#ffd27a")
                self._cell(self.t_lights, r, c, text, col, keep)

    def _fill_elements(self):
        keep = self._setup(self.t_elements, self.element_names)
        for r, key in enumerate(self.element_names):
            for c, p in enumerate(self.st["passes"]):
                v = p["elements"].get(key)
                text, col = {None: ("Base", ("#1f1f1f", "#777777")), True: ("On", self.CELL["visible"]),
                             False: ("Off", self.CELL["off"])}[v]
                self._cell(self.t_elements, r, c, text, col, keep)

    def _fill_ticks(self):
        while self.ticks.count():
            w = self.ticks.takeAt(0).widget()
            if w is not None: w.deleteLater()
        self.tick = {}
        for p in self.st["passes"]:
            b = QtWidgets.QCheckBox(p["name"]); b.setChecked(p.get("render", True))
            b.toggled.connect(lambda on, n=p["name"]: self._tick(n, on))
            self.ticks.addWidget(b); self.tick[p["name"]] = b
        self.ticks.addStretch()
        self.btn_render.setEnabled(bool(self.st["passes"]))

    def _tick(self, name, on):
        """Only a preference: saved without switching anything."""
        st = self.P.load(); p = self.P.find(st, name)
        if p is not None:
            p["render"] = bool(on); self.P.save(st); self.st = st

    def _fill_cameras(self):
        cur = self.cam_cb.currentText()
        try:
            self.cams = self.P.cameras()
            d = self.P.default_camera()
        except Exception:
            self.cams, d = [], None
        names = [str(c.name) for c in self.cams]
        self.cam_cb.clear(); self.cam_cb.addItems(names)
        self.cam_cb.setCurrentIndex(names.index(cur) if cur in names else names.index(str(d.name)) if d is not None and str(d.name) in names else -1)

    def _preview(self):
        return self.range_cb.currentIndex() == 1 or self.size_cb.currentData() != 100

    def _show_output(self, *_):
        ref = self.P.base_reference()
        first = self.st["passes"][0]["name"] if self.st["passes"] else "PASS"
        text = ("Saves to  …" + os.sep + os.sep.join(self.P.pass_output(ref, first, self._preview()).replace("\\", os.sep).split(os.sep)[-4:])
                if ref else "No render output yet: use Set Render in the toolbar")
        if self.P.xref_scenes():
            text += "\nThis file has XRef Scenes. Their objects can't be changed from here: bring them as XRef Objects, or merge them."
        self.out_lbl.setText(text)
        self.out_lbl.setToolTip(ref)

    # ── actions ──────────────────────────────────────────────────────────────
    def _say(self, text):
        self.note_lbl.setText(text)
        self.note_lbl.setStyleSheet(f"color: {IC_ACCENT2};" if text.startswith("!") else "")

    def _do(self, fn, done=""):
        self._busy = True
        try:
            notes = fn() or []
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Render Passes", str(e)); notes = None
        finally:
            self._busy = False
        self.refresh()
        if notes is None:
            self._say("! Not done"); return False
        if notes:
            print("[Render Passes]\n  " + "\n  ".join(notes))
        warn = [n for n in notes if n.startswith("!")] or notes
        self._say(done if not notes else warn[0] + (f"   (+{len(notes) - 1}, see the Listener)" if len(notes) > 1 else ""))
        return True

    def go(self, name):
        return self._do(lambda: self.P.switch(name), f"{name} is on" if name else "Back in Base")

    def _cells(self, table):
        """[(pass name, row)] of the selected cells."""
        return [(self.st["passes"][i.column()]["name"], i.row()) for i in table.selectedIndexes()]

    def _rule(self, table, rows, kind, change):
        cells = self._cells(table)
        if not cells:
            self._say("! Select one or more cells first"); return
        def fn(st):
            for name, r in cells:
                change(self.P.find(st, name)[kind], rows[r])
        self._do(lambda: self.P.edit(fn))

    def _set_layers(self, mode):
        def change(d, key):
            d.pop(key, None)
            if mode: d[key] = mode
        self._rule(self.t_layers, self._layer_rows(), "layers", change)

    def _set_lights(self, values):
        def change(d, key):
            if values is None:
                d.pop(key, None); return
            rule = dict(d.get(key, {})); rule.update(values)
            if "mult" in values and rule.get("on") is False: rule.pop("on")
            if rule == {"mult": 1.0}: rule = {}
            if rule: d[key] = rule
            else: d.pop(key, None)
        self._rule(self.t_lights, self._light_rows(), "lights", change)

    def _set_elements(self, value):
        def change(d, key):
            d.pop(key, None)
            if value is not None: d[key] = value
        self._rule(self.t_elements, self.element_names, "elements", change)

    def _ask(self, title, text, value=""):
        name, ok = QtWidgets.QInputDialog.getText(self, title, text, QtWidgets.QLineEdit.Normal, value)
        return name.strip() if ok and name.strip() else None

    def _to_layer(self):
        nodes = [n for n in list(rt.selection) if self.P.is_object(n)]
        if not nodes:
            self._say("! Select the objects in the scene first"); return
        name = self._ask("Selection to new layer", f"Layer for the {len(nodes)} selected object(s):")
        if not name: return
        def fn():
            lyr = rt.LayerManager.getLayerFromName(name)
            if lyr is None or str(lyr) == "undefined":
                lyr = rt.LayerManager.newLayerFromName(name)
            with pymxs.undo(True, "Render Passes · layer"):
                for n in nodes:
                    lyr.addNode(n)
            return self.P.switch(self.st["active"]) if self.st["active"] else []
        self._do(fn, f"{len(nodes)} object(s) in {name}")

    # ── passes ───────────────────────────────────────────────────────────────
    def _new_name(self, title, value="", own=None):
        name = self._ask(title, "Name of the pass (it goes into the folder and file names):", value)
        if not name: return None
        try:
            return self.P.check_name(self.st, name, own)
        except ValueError as e:
            QtWidgets.QMessageBox.information(self, "Render Passes", str(e)); return None

    def _add_pass(self):
        name = self._new_name("New pass")
        if not name: return
        src = self.st["active"]
        def fn(st):
            p = json.loads(json.dumps(self.P.find(st, src))) if src else self.P.new_pass(name)
            p["name"] = name; st["passes"].append(p)
        self._do(lambda: self.P.switch(name, fn), f"{name} is on")

    def _pass_menu(self):
        name = self.st["active"]
        menu = styled_menu(self)
        order = [p["name"] for p in self.st["passes"]]; i = order.index(name)
        def rename():
            new = self._new_name("Rename pass", name, own=name)
            if new and new != name:
                self._do(lambda: self.P.switch(new, lambda st: self.P.find(st, name).update(name=new)))
        def delete():
            if QtWidgets.QMessageBox.question(self, "Render Passes", f"Delete the pass {name}?\n\nThe scene goes back to Base. "
                                              "Rendered files stay.") == QtWidgets.QMessageBox.Yes:
                self._do(lambda: self.P.switch("", lambda st: st["passes"].remove(self.P.find(st, name))), f"{name} deleted")
        def move(d):
            self._do(lambda: self.P.edit(lambda st: st["passes"].insert(i + d, st["passes"].pop(i))))
        menu_section(menu, name, first=True)
        menu_item(menu, "Rename…", slot=rename)
        menu_item(menu, "Duplicate…", slot=self._add_pass)
        menu_item(menu, "Move left", slot=lambda: move(-1), enabled=i > 0)
        menu_item(menu, "Move right", slot=lambda: move(1), enabled=i < len(order) - 1)
        menu.addSeparator()
        menu_item(menu, "Delete…", slot=delete)
        menu.exec(self.btn_more.mapToGlobal(QtCore.QPoint(0, self.btn_more.height())))

    # ── presets ──────────────────────────────────────────────────────────────
    def _preset_dirs(self):
        """[(title, folder)]: the project's, shared with everyone, and this user's."""
        out = []
        try:
            project = self.toolbar.project_cb.currentText()
            d = os.path.join(get_pipeline_base(), f"{_cfg()['project_prefix']}{project}")
            if project and os.path.isdir(d):
                out.append((f"Project {project}", os.path.join(d, ".renderpasses")))
        except Exception:
            pass
        out.append(("Mine", os.path.join(os.path.expanduser("~"), ".studio-toolbar", "renderpasses")))
        return out

    def _replace_ok(self):
        return not self.st["passes"] or QtWidgets.QMessageBox.question(self, "Render Passes",
            "Replace the passes of this scene?\n\nThe scene itself doesn't change.") == QtWidgets.QMessageBox.Yes

    def _load_passes(self, passes, text):
        if self._replace_ok():
            self._do(lambda: self.P.switch("", lambda st: st.update(passes=passes)), text)

    def _load_preset(self, path):
        try:
            passes = self.P.read_preset(path)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Render Passes", f"Could not read the preset:\n\n{e}"); return
        self._load_passes(passes, os.path.splitext(os.path.basename(path))[0] + " loaded. Red cells need a rule")

    def _save_preset(self, folder):
        name = self._ask("Save preset", "Name of the preset:")
        if not name: return
        if re.search(r'[\\/:*?"<>|]', name) or name.endswith("."):
            self._say('! A preset name can\'t have \\ / : * ? " < > |'); return
        path = os.path.join(folder, name + ".json")
        if os.path.exists(path) and QtWidgets.QMessageBox.question(self, "Render Passes", f"Replace the preset {name}?") != QtWidgets.QMessageBox.Yes:
            return
        self._do(lambda: self.P.write_preset(path, self.P.load()), f"Preset {name} saved")

    def _preset_menu(self):
        menu = styled_menu(self)
        menu_section(menu, "Start", first=True)
        menu_item(menu, "AMB · VEG · FX", tip="Three passes, with the rules guessed from the names of the layers. Check them after",
                  slot=lambda: self._load_passes(self.P.starter(self.layers), "Check the rules: they come from the layer names"))
        for title, folder in self._preset_dirs():
            menu_section(menu, title)
            for f in sorted(x for x in (os.listdir(folder) if os.path.isdir(folder) else []) if x.lower().endswith(".json")):
                menu_item(menu, f[:-5], slot=lambda _=False, p=os.path.join(folder, f): self._load_preset(p))
            menu_item(menu, "Save here…", G_PLUS, tip=folder, enabled=bool(self.st["passes"]),
                      slot=lambda _=False, d=folder: self._save_preset(d))
        menu.exec(self.btn_presets.mapToGlobal(QtCore.QPoint(0, self.btn_presets.height())))

    # ── render ───────────────────────────────────────────────────────────────
    def _render(self):
        names = [n for n, b in self.tick.items() if b.isChecked()]
        i = self.cam_cb.currentIndex()
        cam = self.cams[i] if i >= 0 else None
        still, scale = self.range_cb.currentIndex() == 1, self.size_cb.currentData()
        try:
            old = [] if self._preview() else self.P.existing(names)
        except Exception as e:
            self._say(f"! {e}"); return
        if old and QtWidgets.QMessageBox.question(self, "Render Passes",
                f"{', '.join(old)}: there are already renders in this version.\n\nOverwrite them? "
                "(Set Render can give you a new version)") != QtWidgets.QMessageBox.Yes:
            return
        res = {}
        def progress(k, n, name):
            self._say(f"Rendering {name}  ({k + 1} of {n})…"); QtWidgets.QApplication.processEvents()
        def fn():
            res.update(self.P.render_passes(names, cam, still=still, scale=scale, progress=progress))
            return [n for n in res["notes"] if n.startswith("!")]
        self.btn_render.setEnabled(False)
        if self._do(fn) and res:
            text = f"{len(res['done'])} pass(es) rendered, back in Base"
            if res["cancelled"]: text = "! Cancelled. " + text
            self._say(text + ("   (notes in the Listener)" if res["notes"] else ""))
