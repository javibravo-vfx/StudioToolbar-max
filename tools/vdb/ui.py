# -*- coding: utf-8 -*-
"""
VDB Volumes — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › VDB Volumes).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the toolbar's
widgets, colours and glyphs (StmToolDialog, IC_ACCENT, styled_menu, rt…) without importing them. Not meant to be
run on its own. It uses G_EYE and _PickDialog of Render Passes. Engine: studio_vdb_max/vdb.py
"""


def _vdb_module(fresh=False):
    if PATH_VDB not in sys.path:
        sys.path.insert(0, PATH_VDB)
    if fresh:                       # picks up updates on the studio drive without restarting Max
        for m in [m for m in sys.modules if m.split(".")[0] == "studio_vdb_max"]:
            sys.modules.pop(m, None)
    from studio_vdb_max import vdb
    return vdb


class _VdbDelegate(QtWidgets.QStyledItemDelegate):
    """Colour column: a swatch. Motion blur column: a dot with its state."""
    def paint(self, p, opt, index):
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save(); p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(opt.rect, QtGui.QColor("#2f4c50" if sel else "#2b2b2b" if index.row() % 2 else "#303030"))
        r, col = QtCore.QRectF(opt.rect), index.column()
        off = index.data(QtCore.Qt.UserRole + 1)
        txt = QtGui.QColor("#7a7a7a" if off else "#f2f2f2" if sel or col == 1 else "#c8c8c8")
        p.setFont(opt.font); left = 10
        if col == 0:
            menu_icon(G_EYE, base="#565656" if off else "#e2e2e2", accent="#e2e2e2").paint(p, QtCore.QRect(int(r.left()) + 9, int(r.center().y()) - 7, 16, 16))
            p.restore(); return
        if col == 2:
            p.setPen(QtGui.QPen(QtGui.QColor("#6a6a6a"), 1)); p.setBrush(QtGui.QColor(*index.data(QtCore.Qt.UserRole)))
            p.drawRoundedRect(QtCore.QRectF(r.left() + 10, r.center().y() - 7.5, 44, 16), 3, 3); p.restore(); return
        if col == 7:
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(index.data(QtCore.Qt.UserRole)))
            p.drawEllipse(QtCore.QPointF(r.left() + 15, r.center().y() + 1), 4, 4); left = 26
        p.setPen(txt); p.drawText(r.adjusted(left, 0, -6, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, str(index.data()))
        p.restore()


class VdbDialog(StmToolDialog):
    DUST = (("Warm dust", (128, 108, 60)), ("Dry earth", (128, 112, 87)), ("Red earth", (134, 84, 56)), ("Ash", (96, 94, 92)), ("White smoke", (190, 190, 190)))
    QUALITY = (("Draft", "Fast, to place things: big steps, light cache on. It can show blotches"),
               ("Medium", "V-Ray's own steps (90, shadows 200), without light cache"),
               ("Sharp", "Sharper dust: no blotches, finer steps (step 50, shadows 100, no light cache). Slower"))
    SCATTER = (("Off", "Only direct light. The fastest and the easiest to control"),
               ("Fast", "Approximate: the light spreads inside. Much brighter: lower Brightness"),
               ("Full", "Ray traced: the slowest. Much brighter: lower Brightness"))
    MOTION = {"ok": ("Connected", "#5fc98a"), "none": ("No velocity", "#7a7a7a"), "off": ("Not connected", "#e58a5a"), "missing": ("Files missing", "#e06060")}
    COLS = ("", "Volume", "Color", "Brightness", "Opacity", "Quality", "Scattering", "Motion blur")

    def __init__(self, parent=None):
        super().__init__(G_VDB, "VDB Volumes", "Dust and smoke in V-Ray: load the sequences and give them their look", parent)
        self.E = _vdb_module(fresh=True)
        self.toolbar, self.vols, self._busy, self._dragging = parent, [], False, False
        self._list_card(); self._look_card(); self._render_card()
        self.note_lbl = self.label("", "result"); self.note_lbl.setWordWrap(True); self.foot.addWidget(self.note_lbl, 1)
        self.btn_presets = self.flat_button("Presets ▾", self._show_presets, "Save this look and take it to another shot")
        self.foot.addWidget(self.btn_presets)
        self.foot.addWidget(self.main_button("Load VDB folder…", self._load))
        self.setStyleSheet(self.styleSheet() + f"""
            QPushButton#flat_btn {{ color:#d0d0d0; background:#2a2a2a; border:1px solid #474747; border-radius:3px; padding:5px 11px; }}
            QPushButton#flat_btn:hover {{ background:#3b4648; border-color:{IC_ACCENT}; color:#fff; }}
            QPushButton#flat_btn:disabled, QPushButton#chip:disabled, QPushButton#seg:disabled {{ color:#6a6a6a; border-color:#383838; }}
            QLabel#hint {{ color:#a0a0a0; }} QLabel#target {{ color:#fff; font-size:10pt; font-weight:600; }}
            QSlider {{ background:transparent; }}
            QSlider::groove:horizontal {{ height:4px; background:#1c1c1c; border-radius:2px; }}
            QSlider::sub-page:horizontal {{ background:#3f8f94; border-radius:2px; }}
            QSlider::sub-page:horizontal:disabled {{ background:#3a3a3a; }}
            QSlider::handle:horizontal {{ width:14px; height:14px; margin:-5px 0; border-radius:7px; background:#e4e4e4; }}
            QSlider::handle:horizontal:hover {{ background:{IC_ACCENT}; }}
            QSlider::handle:horizontal:disabled {{ background:#5a5a5a; }}""")
        self.resize(880, 700)
        self.view_timer = QtCore.QTimer(self); self.view_timer.setSingleShot(True); self.view_timer.setInterval(500)
        self.view_timer.timeout.connect(self._save_view)
        self._restore()
        self.table.horizontalHeader().sectionResized.connect(lambda *_: self.view_timer.start())
        self.refresh(first=True)

    # ── build ────────────────────────────────────────────────────────────────
    def _list_card(self):
        c = self.card("Volumes in the scene")
        t = self.table = QtWidgets.QTableWidget(0, len(self.COLS)); t.setItemDelegate(_VdbDelegate(t))
        t.setHorizontalHeaderLabels(self.COLS)
        t.verticalHeader().hide(); t.verticalHeader().setDefaultSectionSize(30); t.setShowGrid(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows); t.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        h = t.horizontalHeader(); h.setHighlightSections(False); h.setDefaultAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter); h.setMinimumSectionSize(30)
        h.setSectionResizeMode(QtWidgets.QHeaderView.Interactive); h.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed); h.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        for i, w in ((0, 34), (2, 68), (3, 98), (4, 82), (5, 78), (6, 92), (7, 128)): t.setColumnWidth(i, w)
        t.setMinimumHeight(152)
        t.setStyleSheet("QTableWidget{background:#282828;border:1px solid #454545;font-size:9pt;outline:0;}"
                        "QHeaderView{background:#3a3a3a;border:none;} QHeaderView::section{background:#3a3a3a;color:#dcdcdc;border:none;border-bottom:1px solid #505050;padding:5px 8px;font-size:8.5pt;}")
        c.addWidget(t, 1)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6); c.addLayout(row)
        row.addWidget(self.flat_button("Select all", t.selectAll, "What you change below goes to the selected ones"))
        row.addWidget(self.flat_button("From the viewport", self._from_viewport, "Takes the volumes selected in Max"))
        row.addWidget(self.flat_button("Select in Max", self._to_viewport, "Selects these volumes in the scene"))
        row.addStretch()
        self.btn_vel = self.flat_button("Reconnect velocity", self._reconnect, "Reads the files again and connects their velocity, for the motion blur")
        row.addWidget(self.btn_vel)
        t.itemSelectionChanged.connect(self._sync)
        t.cellClicked.connect(self._clicked)
        t.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(self._row_menu)

    def _slider(self, grid, r, name, hi, key, tip):
        """The slider goes by the square root: fine at the low end. Dragging is one single undo."""
        l = self.label(name, "value"); l.setToolTip(tip); grid.addWidget(l, r, 0)
        s = QtWidgets.QSlider(QtCore.Qt.Horizontal); s.setRange(0, 1000); s.setToolTip(tip); grid.addWidget(s, r, 1)
        b = QtWidgets.QDoubleSpinBox(); b.setRange(0.0, 100.0); b.setDecimals(3 if hi <= 1 else 2); b.setSingleStep(0.01 if hi <= 1 else 0.1)
        b.setKeyboardTracking(False); b.setFixedWidth(84); grid.addWidget(b, r, 2)
        box = QtWidgets.QHBoxLayout(); box.setSpacing(4); grid.addLayout(box, r, 3)
        for text, f in (("÷ 2", 0.5), ("× 2", 2.0)):
            box.addWidget(self.flat_button(text, lambda _=False, f=f: self._scale(key, f), "Each volume from its own value"))
        def moved(v):
            if self._busy: return
            first = not (s.isSliderDown() and self._dragging)
            self._dragging = s.isSliderDown()
            self._put(key, hi * (v / 1000.0) ** 2, undo=first)
        s.valueChanged.connect(moved)
        s.sliderReleased.connect(lambda: setattr(self, "_dragging", False))
        b.valueChanged.connect(lambda v: None if self._busy else self._put(key, v))
        return b, lambda v: (b.setValue(v), s.setValue(int(round(1000 * min(1.0, max(v, 0) / hi) ** 0.5))) if not s.isSliderDown() else None)

    def _look_card(self):
        c = self.card("Look"); self.look_w = c.parentWidget()
        row = QtWidgets.QHBoxLayout(); c.addLayout(row)
        self.target = self.label("", "target"); row.addWidget(self.target)
        self.mixed = self.label("", "hint"); row.addWidget(self.mixed, 1)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6); c.addLayout(row)
        l = self.label("Color", "value"); l.setFixedWidth(82); row.addWidget(l)
        self.sw = QtWidgets.QPushButton(); self.sw.setFixedSize(58, 26); self.sw.setAutoDefault(False); self.sw.setToolTip("Choose another color. Right click: copy and paste")
        self.sw.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.sw.customContextMenuRequested.connect(lambda pos: self._color_menu(self.picked()[:1]).exec(self.sw.mapToGlobal(pos)))
        self.sw.clicked.connect(self._pick_color); row.addWidget(self.sw); row.addSpacing(8)
        for n, rgb in self.DUST:
            b = QtWidgets.QPushButton(n); b.setObjectName("chip"); b.setAutoDefault(False)
            px = QtGui.QPixmap(12, 12); px.fill(QtGui.QColor(*rgb)); b.setIcon(QtGui.QIcon(px))
            b.clicked.connect(lambda _=False, x=rgb: self._put("color", x)); row.addWidget(b)
        row.addStretch()
        g = QtWidgets.QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8); g.setColumnMinimumWidth(0, 78); c.addLayout(g)
        self.bright, self._show_bright = self._slider(g, 0, "Brightness", 1.0, "bright", "V-Ray's Master Multiplier: how much light the dust takes")
        self.opac, self._show_opac = self._slider(g, 1, "Opacity ×", 4.0, "opac", "× the opacity it was loaded with. An opacity over 1 per voxel isn't possible: it stops there")

    def _seg(self, row, name, opts, key):
        l = self.label(name, "value"); l.setFixedWidth(82); row.addWidget(l); out = []
        box = QtWidgets.QHBoxLayout(); box.setSpacing(0); row.addLayout(box)
        for n, tip in opts:
            b = QtWidgets.QPushButton(n); b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False); b.setToolTip(tip); b.setMinimumWidth(68)
            b.clicked.connect(lambda _=False, n=n: self._put(key, n)); box.addWidget(b); out.append(b)
        return out

    def _render_card(self):
        c = self.card("Render"); self.render_w = c.parentWidget()
        row = QtWidgets.QHBoxLayout(); c.addLayout(row)
        self.q = self._seg(row, "Quality", self.QUALITY, "qual"); row.addSpacing(26)
        self.s = self._seg(row, "Scattering", self.SCATTER, "scat"); row.addStretch()
        self.hint = self.label("", "hint"); self.hint.setWordWrap(True); c.addWidget(self.hint)

    # ── size, place and columns, as they were left ──
    def _settings(self): return QtCore.QSettings("StudioToolbar", "VdbVolumes")

    def _restore(self):
        try:
            st = self._settings(); geo = st.value("geometry")
            if geo is not None: self.restoreGeometry(geo)
            for k, w in json.loads(str(st.value("columns", "") or "{}")).items():
                if k in self.COLS[2:]: self.table.setColumnWidth(self.COLS.index(k), max(40, int(w)))
        except Exception as e:
            print(f"[VDB Volumes] window size: {e}")

    def _save_view(self):
        try:
            st = self._settings(); st.setValue("geometry", self.saveGeometry())
            st.setValue("columns", json.dumps({k: self.table.columnWidth(i) for i, k in enumerate(self.COLS) if i > 1}))
        except Exception as e:
            print(f"[VDB Volumes] window size: {e}")

    def hideEvent(self, e):
        self.view_timer.stop(); self._save_view()
        super().hideEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.isVisible(): self.view_timer.start()

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible(): self.view_timer.start()

    # ── state ────────────────────────────────────────────────────────────────
    def event(self, e):
        if e.type() == QtCore.QEvent.WindowActivate and not self._busy and hasattr(self, "btn_presets"):
            self.refresh()
        return super().event(e)

    def _say(self, text):
        self.note_lbl.setText(text)
        self.note_lbl.setStyleSheet(f"color: {IC_ACCENT2};" if text.startswith("!") else "")

    def picked(self): return [self.vols[r] for r in sorted({i.row() for i in self.table.selectedIndexes()}) if r < len(self.vols)]

    def refresh(self, pick=None, first=False, files=False):
        """pick: handles to leave selected. First time: the ones selected in Max, or all.
        files: looks at the files again."""
        keep = {d["handle"] for d in self.picked()} if pick is None else set(pick)
        try:
            known = {} if files else {d["handle"]: d for d in self.vols}
            self.vols, lost = [], []
            for n in self.E.volumes():
                try: self.vols.append(self.E.read(n, known.get(int(n.handle))))
                except Exception as e: lost.append(f"{n.name}: {type(e).__name__}: {e}")
            lost += [f"{d['name']}: {x}" for d in self.vols for x in d["errors"]]
            if lost:
                print("[VDB Volumes]\n  " + "\n  ".join(lost)); self._say("! " + lost[0])
            if first: keep = self.E.selected() & {d["handle"] for d in self.vols} or {d["handle"] for d in self.vols}
        except Exception as e:
            self.vols = []; self._say(f"! {e}")
        self._busy = True
        t = self.table; sm = t.selectionModel(); t.setRowCount(len(self.vols)); t.clearSelection()
        for r, d in enumerate(self.vols):
            text, dot = self.MOTION[d["vel"]]
            for col, (x, data) in enumerate((("", None), (d["name"], None), ("", d["color"]), (f"{d['bright']:.3f}", None),
                                             (f"× {d['opac']:.2f}", None), (d["qual"], None), (d["scat"], None), (text, dot))):
                it = QtWidgets.QTableWidgetItem(x); it.setData(QtCore.Qt.UserRole, data)
                it.setData(QtCore.Qt.UserRole + 1, d["off"] or d["layer_off"]); it.setToolTip(d["tip"] if col in (1, 7) else ""); t.setItem(r, col, it)
            if d["handle"] in keep:
                sm.select(t.model().index(r, 0), QtCore.QItemSelectionModel.Select | QtCore.QItemSelectionModel.Rows)
        self._busy = False
        self._sync()

    def _sync(self):
        """The controls show the selected volumes."""
        if self._busy: return
        self._busy = True
        rows = self.picked()
        for w in (self.look_w, self.render_w, self.btn_vel): w.setEnabled(bool(rows))
        self.target.setText("No VDB in the scene: Load VDB folder…" if not self.vols else "Select one or more volumes" if not rows else
                            rows[0]["name"] if len(rows) == 1 else "All volumes" if len(rows) == len(self.vols) else f"{len(rows)} volumes")
        mixed = [text for k, text in (("color", "color"), ("bright", "brightness"), ("opac", "opacity")) if len({str(round(d[k], 3) if k != "color" else d[k]) for d in rows}) > 1]
        self.mixed.setText("  different " + ", ".join(mixed) if mixed else "")
        cols = list(dict.fromkeys(QtGui.QColor(*d["color"]).name() for d in rows))[:4] or ["#333333"]
        bg = cols[0] if len(cols) == 1 else "qlineargradient(x1:0,y1:0,x2:1,y2:0," + ",".join(f"stop:{i / (len(cols) - 1):.2f} {x}" for i, x in enumerate(cols)) + ")"
        self.sw.setStyleSheet(f"QPushButton{{background:{bg};border:1px solid #777;border-radius:3px;}} QPushButton:hover{{border-color:{IC_ACCENT};}}")
        if rows:
            self._show_bright(rows[0]["bright"]); self._show_opac(rows[0]["opac"])
        hints = []
        for btns, key, opts in ((self.q, "qual", self.QUALITY), (self.s, "scat", self.SCATTER)):
            vals = {d[key] for d in rows}
            for b, (n, tip) in zip(btns, opts):
                b.setChecked(vals == {n})
                if vals == {n}: hints.append(tip)
        self.hint.setText("\n".join(hints))
        self._busy = False

    # ── changes ──────────────────────────────────────────────────────────────
    def _change(self, fn, label, undo=True):
        """fn(volume) → False when V-Ray has no such option."""
        rows = self.picked()
        if not rows: return
        self._busy = True; missed = []
        try:
            with pymxs.undo(undo, "VDB Volumes · " + label):
                missed = [d["name"] for d in rows if fn(d) is False]
        except Exception as e:
            self._say(f"! {e}"); return
        finally:
            self._busy = False
            self.refresh()
        self._say(f"! {label}: this V-Ray names part of it differently, check it in the volume ({', '.join(missed)})" if missed else "")

    LABELS = dict(color="Color", bright="Brightness", opac="Opacity", qual="Quality", scat="Scattering")

    def _put(self, key, v, undo=True):
        self._change(lambda d: self.E.SETTERS[key](d["node"], v), self.LABELS[key], undo)

    def _scale(self, key, f):
        self._change(lambda d: self.E.SETTERS[key](d["node"], d[key] * f), self.LABELS[key])

    def _pick_color(self):
        rows = self.picked()
        if not rows: return
        c = QtWidgets.QColorDialog.getColor(QtGui.QColor(*rows[0]["color"]), self, "Dust color")
        if c.isValid(): self._put("color", (c.red(), c.green(), c.blue()))

    def _clip_color(self):
        """The color in the clipboard, as #80703c or 128, 112, 60, or the one of a copied look. None if there is none."""
        text = QtWidgets.QApplication.clipboard().text().strip()
        if re.fullmatch(r"#?[0-9a-fA-F]{6}", text):
            c = QtGui.QColor("#" + text.lstrip("#")); return (c.red(), c.green(), c.blue())
        look = self.E.look_from_text(text)
        if look: return look.get("color")
        m = re.fullmatch(r"\(?\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})\s*\)?", text)
        rgb = tuple(int(x) for x in m.groups()) if m else ()
        return rgb if rgb and max(rgb) <= 255 else None

    def _copy_color(self, d):
        hexa = QtGui.QColor(*d["color"]).name()
        QtWidgets.QApplication.clipboard().setText(hexa)
        self._say(f"Color of {d['name']} copied: {hexa}")

    def _copy_look(self, d):
        QtWidgets.QApplication.clipboard().setText(self.E.look_to_text(d))
        self._say(f"Look of {d['name']} copied" + (". Its quality is Custom and stays out" if d["qual"] == "Custom" else ""))

    def _paste_look(self, look):
        self._change(lambda d: all([self.E.SETTERS[k](d["node"], v) for k, v in look.items()]), "Look")

    def _color_menu(self, source):
        """source: [the volume whose color or look is copied]. Pasting goes to the selected ones."""
        menu = styled_menu(self); rows = self.picked(); clip = self._clip_color()
        look = self.E.look_from_text(QtWidgets.QApplication.clipboard().text()); on = f" on {len(rows)} volumes" if len(rows) > 1 else ""
        def swatch(rgb):
            px = QtGui.QPixmap(14, 14); px.fill(QtGui.QColor(*rgb)); return QtGui.QIcon(px)
        a = menu.addAction("Copy color"); a.setEnabled(bool(source))
        if source:
            a.setIcon(swatch(source[0]["color"])); a.triggered.connect(lambda _=False, d=source[0]: self._copy_color(d))
        a = menu.addAction("Paste color" + on); a.setEnabled(bool(rows and clip))
        if clip:
            a.setIcon(swatch(clip)); a.triggered.connect(lambda _=False, c=clip: self._put("color", c))
        menu.addSeparator()
        a = menu.addAction("Copy look"); a.setEnabled(bool(source)); a.setToolTip("Color, brightness, opacity, quality and scattering")
        if source: a.triggered.connect(lambda _=False, d=source[0]: self._copy_look(d))
        a = menu.addAction("Paste look" + on); a.setEnabled(bool(rows and look))
        if look: a.triggered.connect(lambda _=False, x=look: self._paste_look(x))
        return menu

    def _row_menu(self, pos):
        """Right click on a volume that isn't selected selects it; on one that is, the selection stays."""
        r = self.table.rowAt(pos.y())
        if not 0 <= r < len(self.vols): return
        if self.vols[r] not in self.picked(): self.table.selectRow(r)
        self._color_menu([self.vols[r]]).exec(self.table.viewport().mapToGlobal(pos))

    def _clicked(self, r, col):
        """The eye: hides the object, not its layer."""
        if col != 0 or r >= len(self.vols): return
        d = self.vols[r]
        if d["layer_off"]:
            self._say(f"! The layer of {d['name']} is off: switch it on in the Scene Explorer"); return
        with pymxs.undo(True, "VDB Volumes · eye"):
            d["node"].isHidden = not d["off"]
        rt.redrawViews(); self.refresh()

    def _from_viewport(self):
        have = self.E.selected() & {int(n.handle) for n in self.E.volumes()}
        if not have:
            self._say("! There is no VDB volume selected in Max"); return
        self._say(""); self.refresh(pick=have)

    def _to_viewport(self):
        rows = self.picked()
        if rows: rt.select([d["node"] for d in rows])

    def _reconnect(self):
        rows = self.picked(); done, none, bad = [], [], []
        self._busy = True
        try:
            for d in rows:
                try: (done if self.E.reconnect(d["node"]) else none).append(d["name"])
                except Exception as e: bad.append(str(e))
        finally:
            self._busy = False
        self.refresh(files=True)
        self._say("! " + bad[0] if bad else " · ".join(([f"{len(done)} connected"] if done else []) + ([f"{', '.join(none)}: the files have no velocity"] if none else [])))

    # ── load ─────────────────────────────────────────────────────────────────
    def _load(self):
        st = QtCore.QSettings("StudioToolbar", "VdbVolumes")
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "The folder with the VDB files, or the one above", str(st.value("folder", "") or ""))
        if not d: return
        st.setValue("folder", d)
        self.load_folder(os.path.normpath(d))

    def load_folder(self, d):
        seqs = self.E.find_sequences(d)
        if not seqs:
            self._say("! No VDB files in " + d); return
        if len(seqs) > 1:
            names = [f"{s['name']}   {s['first']}–{s['last']}" if s["first"] is not None else s["name"] for s in seqs]
            dlg = _PickDialog(self, "Which sequences to load", names, many=True); dlg.resize(560, 420); dlg.list.selectAll()
            if dlg.exec() != QtWidgets.QDialog.Accepted: return
            seqs = [seqs[i] for i in dlg.picked()]
        self._busy = True
        try:
            with pymxs.undo(True, "VDB Volumes · Load"):
                nodes, notes = self.E.load(seqs)
        except Exception as e:
            self._say(f"! {e}"); return
        finally:
            self._busy = False
        self.refresh(pick={int(n.handle) for n in nodes}, files=True)
        if notes: print("[VDB Volumes]\n  " + "\n  ".join(notes))
        self._say(notes[0] + (f"   (+{len(notes) - 1}, see the Listener)" if len(notes) > 1 else "") if notes else f"{len(nodes)} volume(s) loaded")

    # ── presets ──────────────────────────────────────────────────────────────
    def _preset_dirs(self):
        """[(title, folder)]: the project's, shared with everyone, and this user's."""
        out = []
        try:
            project = self.toolbar.project_cb.currentText()
            d = os.path.join(get_pipeline_base(), f"{_cfg()['project_prefix']}{project}")
            if project and os.path.isdir(d): out.append((f"Project {project}", os.path.join(d, ".vdblooks")))
        except Exception:
            pass
        out.append(("Mine", os.path.join(os.path.expanduser("~"), ".studio-toolbar", "vdblooks")))
        return out

    def _preset_menu(self):
        menu = styled_menu(self); saved = []; rows = self.picked()
        for i, (title, folder) in enumerate(self._preset_dirs()):
            menu_section(menu, title, first=not i)
            for f in sorted(x for x in (os.listdir(folder) if os.path.isdir(folder) else []) if x.lower().endswith(".json")):
                path = os.path.join(folder, f); saved.append((f"{f[:-5]}  ·  {title}", path))
                menu_item(menu, f[:-5], tip="To the selected volumes. With several looks inside, each goes to the volume of the same name", enabled=bool(rows),
                          slot=lambda _=False, p=path: self._load_preset(p))
            menu_item(menu, "Save here…", G_PLUS, tip="The look of the selected volumes\n" + folder, enabled=bool(rows), slot=lambda _=False, d=folder: self._save_preset(d))
        menu.addSeparator()
        if saved:
            bin_ = styled_menu(self); bin_.setTitle("Delete a preset")
            for text, path in saved: menu_item(bin_, text + "…", tip=path, slot=lambda _=False, p=path: self._delete_preset(p))
            menu.addMenu(bin_)
        menu_item(menu, "Copy values", tip="The values of the selected volumes as text, to compare or report a problem. With an empty list, what it sees in the scene", slot=lambda _=False: self._copy())
        return menu

    def _show_presets(self):
        self._preset_menu().exec(self.btn_presets.mapToGlobal(QtCore.QPoint(0, self.btn_presets.height())))

    def _save_preset(self, folder):
        name, ok = QtWidgets.QInputDialog.getText(self, "Save preset", "Name of the preset:"); name = name.strip()
        if not ok or not name: return
        if re.search(r'[\\/:*?"<>|]', name) or name.endswith("."):
            self._say('! A preset name can\'t have \\ / : * ? " < > |'); return
        path = os.path.join(folder, name + ".json")
        if os.path.exists(path) and QtWidgets.QMessageBox.question(self, "VDB Volumes", f"Replace the preset {name}?") != QtWidgets.QMessageBox.Yes: return
        try: self.E.write_preset(path, self.picked()); self._say(f"Preset {name} saved")
        except Exception as e: self._say(f"! {e}")

    def _load_preset(self, path):
        left = []
        self._busy = True
        try:
            with pymxs.undo(True, "VDB Volumes · Preset"): left = self.E.apply_preset(self.E.read_preset(path), self.picked())
        except Exception as e:
            self._say(f"! {e}"); return
        finally:
            self._busy = False; self.refresh()
        self._say(f"! The preset has no look for {', '.join(left)}" if left else "Preset applied")

    def _delete_preset(self, path):
        name = os.path.splitext(os.path.basename(path))[0]
        shared = os.path.basename(os.path.dirname(path)) == ".vdblooks"
        if QtWidgets.QMessageBox.question(self, "VDB Volumes", f"Delete the preset {name}?" + ("\n\nIt is the project's: it goes away for everyone." if shared else "")) == QtWidgets.QMessageBox.Yes:
            try: os.remove(path); self._say(f"Preset {name} deleted")
            except OSError as e: self._say(f"! {e}")

    def _copy(self):
        QtWidgets.QApplication.clipboard().setText(self.E.report(self.picked() or self.vols)); self._say("Values copied")
