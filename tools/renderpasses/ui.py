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


G_EYE = _g('<path d="M1.2,8 C3.4,4.4 5.6,3.4 8,3.4 C10.4,3.4 12.6,4.4 14.8,8 C12.6,11.6 10.4,12.6 8,12.6 C5.6,12.6 3.4,11.6 1.2,8 Z" fill="{b}"/>'
           '<circle cx="8" cy="8" r="2.9" fill="#2a2a2a"/><circle cx="8" cy="8" r="1.3" fill="{b}"/>')


# color of a layer by how its name starts; the longest one wins. Only in this window: the scene isn't touched
NAME_TINTS = (("FX_VDB", "#6fb1ee"), ("FX", "#f0a04b"), ("ENV", "#8fcc5c"), ("SET", "#8fcc5c"), ("AMB", "#ef7f86"), ("CAR", "#ef7f86"), ("VEH", "#ef7f86"),
              ("CHAR", "#c09bf2"), ("CHR", "#c09bf2"), ("PROPS", "#e3cf62"), ("PROP", "#e3cf62"))
OTHER_TINTS = ("#5fc9b0", "#e58fcb", "#b7b36a", "#8f9df0", "#d08a63", "#79c3d6")


def name_tint(name, names):
    """The known starts have a fixed color. Another one, if two or more layers share it (XYZ_a, XYZ_b), one of its own,
    always the same for the same letters. None: no color."""
    up = name.upper()
    for start, color in NAME_TINTS:
        if up == start or up.startswith(start + "_"): return color
    start = up.split("_")[0]
    if "_" not in up or not start or sum(n.upper().startswith(start + "_") for n in names) < 2: return None
    return OTHER_TINTS[sum(ord(c) * (i + 1) for i, c in enumerate(start)) % len(OTHER_TINTS)]


class _RowHeader(QtWidgets.QHeaderView):
    """The names of the rows, drawn like the Scene Explorer: arrow, eye, icon, name and number of objects.
    rows: dicts with name, depth, kids, closed, eye (None: no eye), dim, count, glyph, current, tip"""
    toggled = QtCore.Signal(int)
    eye = QtCore.Signal(int)
    ARROW, EYE, ICON, STEP = 20, 22, 22, 18

    def __init__(self, parent):
        super().__init__(QtCore.Qt.Vertical, parent)
        self.rows, self.icons = [], {}
        self.setSectionsClickable(True)
        self.setHighlightSections(False)
        self.setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
        self.setDefaultSectionSize(26)
        self.setMouseTracking(True)

    def _parts(self, i):
        """Left edges of (arrow, eye, icon, name)."""
        d = self.rows[i]
        a = 4 + d["depth"] * self.STEP
        e = a + (self.ARROW if any(x["kids"] for x in self.rows) else 4)
        g = e + (self.EYE if d["eye"] is not None else 0)
        return a, e, g, g + (self.ICON if d["glyph"] else 0)

    def needed(self):
        fm = self.fontMetrics()
        return max([self._parts(i)[3] + fm.horizontalAdvance(d["name"]) + 58 for i, d in enumerate(self.rows)] or [200])

    def paintSection(self, p, rect, i):
        if i >= len(self.rows): return
        d = self.rows[i]; a, e, g, n = self._parts(i)
        sel = self.selectionModel() is not None and any(x.row() == i for x in self.selectionModel().selectedIndexes())
        p.save()
        p.fillRect(rect, QtGui.QColor("#2f4c50" if sel else "#2b2b2b" if i % 2 else "#323232"))
        x0, mid = rect.left(), rect.center().y() + 1
        if d["kids"]:
            p.setRenderHint(QtGui.QPainter.Antialiasing); p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor("#d8d8d8"))
            pts = ((4, -5), (4, 5), (11, 0)) if d["closed"] else ((3, -3), (13, -3), (8, 4))
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x0 + a + x, mid + y) for x, y in pts]))
        def icon(glyph, x, color, accent):
            key = (id(glyph), color, accent)
            if key not in self.icons: self.icons[key] = menu_icon(glyph, base=color, accent=accent)
            self.icons[key].paint(p, QtCore.QRect(x0 + x + 1, mid - 8, 16, 16))
        if d["eye"] is not None:
            icon(G_EYE, e, "#e2e2e2" if d["eye"] else "#565656", "#e2e2e2")
        if d["glyph"]:
            c = "#5a5a5a" if d["dim"] else "#a8a8a8"
            if d["tint"]:
                c = QtGui.QColor(d["tint"]).darker(210).name() if d["dim"] else d["tint"]
                p.fillRect(QtCore.QRect(x0, rect.top() + 1, 3, rect.height() - 2), QtGui.QColor(c))
            icon(d["glyph"], g, c, ("#ffffff" if d["tint"] else IC_ACCENT) if d["current"] else c)
        p.setFont(self.font())
        right = 44
        p.setPen(QtGui.QColor("#8a8a8a" if d["dim"] else "#f0f0f0"))
        name = self.fontMetrics().elidedText(d["name"], QtCore.Qt.ElideMiddle, rect.width() - n - right - 4)
        p.drawText(rect.adjusted(n + 2, 0, -right, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, name)
        if d["count"] is not None:
            p.setPen(QtGui.QColor("#6c6c6c" if d["dim"] else "#969696"))
            p.drawText(rect.adjusted(0, 0, -10, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, str(d["count"]))
        p.setPen(QtGui.QColor("#454545")); p.drawLine(rect.topRight(), rect.bottomRight())
        p.restore()

    def _hit(self, pos):
        i = self.logicalIndexAt(pos)
        if not 0 <= i < len(self.rows): return i, None
        d = self.rows[i]; a, e, _g_, _n = self._parts(i)
        if d["kids"] and a <= pos.x() < a + self.ARROW: return i, "arrow"
        if d["eye"] is not None and e <= pos.x() < e + self.EYE: return i, "eye"
        return i, None

    def mousePressEvent(self, ev):
        i, what = self._hit(ev.position().toPoint())
        if ev.button() == QtCore.Qt.LeftButton and what:
            (self.toggled if what == "arrow" else self.eye).emit(i); return
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        i, what = self._hit(ev.position().toPoint())
        if ev.button() == QtCore.Qt.LeftButton and 0 <= i < len(self.rows):
            if what: (self.toggled if what == "arrow" else self.eye).emit(i); return
            if self.rows[i]["kids"]: self.toggled.emit(i); return
        super().mouseDoubleClickEvent(ev)

    def event(self, ev):
        if ev.type() == QtCore.QEvent.ToolTip:
            i, _ = self._hit(ev.pos())
            tip = self.rows[i]["tip"] if 0 <= i < len(self.rows) else ""
            QtWidgets.QToolTip.showText(ev.globalPos(), tip, self); return True
        return super().event(ev)


class _ChipDelegate(QtWidgets.QStyledItemDelegate):
    """A cell as a rounded label over the row's own background."""
    def paint(self, p, opt, index):
        bg, fg = index.data(QtCore.Qt.BackgroundRole), index.data(QtCore.Qt.ForegroundRole)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save(); p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(opt.rect, QtGui.QColor("#2b2b2b" if index.row() % 2 else "#323232"))
        chip = QtCore.QRectF(opt.rect).adjusted(5.5, 3.5, -5.5, -3.5)
        fill = bg.color() if hasattr(bg, "color") else QtGui.QColor(bg)
        p.setBrush(fill if fill.alpha() else QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(IC_ACCENT), 1.6) if sel else QtCore.Qt.NoPen)
        p.drawRoundedRect(chip, 4, 4)
        p.setPen(QtGui.QColor("#ffffff") if sel else fg.color() if hasattr(fg, "color") else QtGui.QColor(fg))
        p.setFont(opt.font)
        p.drawText(chip.adjusted(6, 0, -6, 0), QtCore.Qt.AlignCenter,
                   opt.fontMetrics.elidedText(str(index.data()), QtCore.Qt.ElideRight, int(chip.width()) - 12))
        p.restore()


class _Grip(QtWidgets.QWidget):
    """The edge between the names and the passes: drag it to change the width, double click for the automatic one."""
    def __init__(self, table):
        super().__init__(table)
        self.setCursor(QtCore.Qt.SplitHCursor); self.setFixedWidth(7)
        self.setToolTip("Drag to change the width. Double click: automatic")

    def mousePressEvent(self, ev): ev.accept()

    def mouseMoveEvent(self, ev):
        if ev.buttons() & QtCore.Qt.LeftButton:
            self.parent().set_names_width(self.parent().mapFromGlobal(ev.globalPosition().toPoint()).x())

    def mouseReleaseEvent(self, ev): self.parent().names_resized.emit()

    def mouseDoubleClickEvent(self, ev):
        self.parent().set_names_width(0); self.parent().names_resized.emit()


class _PassTable(QtWidgets.QTableWidget):
    """Names on the left, passes on the right. names_w: the width given to the names by hand, 0 = automatic."""
    CELL_W, MIN_W = 132, 64
    names_resized = QtCore.Signal()

    def __init__(self, title):
        super().__init__()
        self.head = _RowHeader(self); self.setVerticalHeader(self.head)
        self.setItemDelegate(_ChipDelegate(self))
        self.corner = QtWidgets.QLabel(title, self); self.corner.setObjectName("corner")
        self.corner.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.names_w = 0
        self.grip = _Grip(self)

    def set_names_width(self, w):
        self.names_w = max(110, int(w)) if w else 0
        self.fit()

    def fit(self):
        n = self.columnCount()
        room = self.width() - 14 - self.horizontalHeader().length()
        if not n: w = self.width() - 14
        elif self.names_w: w = min(self.names_w, max(110, self.width() - 14 - self.MIN_W))
        else: w = max(220, min(self.head.needed(), 460), min(room, 460))
        self.head.setFixedWidth(w)
        self.grip.setVisible(bool(n)); self.grip.setGeometry(w - 3, 0, 7, self.height()); self.grip.raise_()
        self.corner.setGeometry(1, 1, self.head.width() - 1, max(self.horizontalHeader().height(), 26) - 1)
        self.updateGeometries()

    def resizeEvent(self, e):
        super().resizeEvent(e); self.fit()

    def selectionChanged(self, a, b):
        super().selectionChanged(a, b); self.head.viewport().update()


class _PickDialog(QtWidgets.QDialog):
    """A list with a filter. picked: the index chosen, or the indexes with many=True."""
    def __init__(self, parent, title, names, many=False):
        super().__init__(parent)
        self.setWindowTitle(title); self.resize(400, 460)
        self.setStyleSheet("""
            QDialog { background:#2b2b2b; } QLabel { color:#a0a0a0; }
            QLineEdit { background:#1f1f1f; color:#eee; border:1px solid #505050; border-radius:3px; padding:5px 8px; }
            QLineEdit:focus { border-color:#4ec9c9; }
            QListWidget { background:#282828; color:#ddd; border:1px solid #454545; outline:0; font-size:9pt; }
            QListWidget::item { padding:4px 6px; } QListWidget::item:selected { background:#2f4c50; color:#fff; }
            QPushButton { color:#d0d0d0; background:#2a2a2a; border:1px solid #474747; border-radius:3px; padding:5px 16px; }
            QPushButton:hover { background:#3b4648; border-color:#4ec9c9; color:#fff; }
            QPushButton:disabled { color:#6a6a6a; }""")
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(8)
        self.find = QtWidgets.QLineEdit(); self.find.setPlaceholderText("Filter…"); self.find.setClearButtonEnabled(True); v.addWidget(self.find)
        self.list = QtWidgets.QListWidget(); v.addWidget(self.list, 1)
        if many: self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        for i, n in enumerate(names):
            it = QtWidgets.QListWidgetItem(n); it.setData(QtCore.Qt.UserRole, i); self.list.addItem(it)
        row = QtWidgets.QHBoxLayout(); v.addLayout(row); row.addStretch()
        self.ok = QtWidgets.QPushButton("Choose"); self.ok.setDefault(True); self.ok.clicked.connect(self.accept)
        no = QtWidgets.QPushButton("Cancel"); no.setAutoDefault(False); no.clicked.connect(self.reject)
        row.addWidget(no); row.addWidget(self.ok)
        self.find.textChanged.connect(self._filter); self.list.itemSelectionChanged.connect(self._check)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())
        self._check()

    def _filter(self, text):
        words = text.lower().split()
        for i in range(self.list.count()):
            it = self.list.item(i); hide = not all(w in it.text().lower() for w in words)
            it.setHidden(hide)
            if hide: it.setSelected(False)

    def _check(self): self.ok.setEnabled(bool(self.list.selectedItems()))

    def picked(self): return [it.data(QtCore.Qt.UserRole) for it in self.list.selectedItems()]


class RenderPassesDialog(StmToolDialog):
    MODES = (("visible", "Visible", "Renders normally. If the layer is off in Base, this pass switches it on"),
             ("matte", "Matte", "Cuts out what is behind it (alpha -1). It still casts shadows, light and reflections on the rest"),
             ("invisible", "Invisible to cam", "The camera doesn't see it and what is behind renders whole. It still casts shadows, light and reflections"),
             ("shadow", "Shadow catcher", "A matte that keeps the shadows it receives, in the alpha. For the ground"),
             ("off", "Hide", "Not in the render at all, not even its shadow. Render Hidden Geometry has to be off in Render Setup"))
    CELL = {"visible": ("#24464d", "#9fe6e4"), "matte": ("#121212", "#b8b8b8"), "invisible": ("#1f3828", "#a9dcb4"), "shadow": ("#3a3350", "#c9bdf0"),
            "off": ("#262626", "#7c7c7c"), None: ("#4a2626", "#ff9d9d")}
    PLAIN = ("#00000000", "#808080")
    NO_CAM_TIP = "It lights, and the camera doesn't see the light itself (its Invisible option). For the passes where a lamp would come out twice"
    CLAY_TIP = "Grey, without reflections. Leaves and grass keep their cut-out"
    SIZES = (("100%", 100), ("50%", 50), ("25%", 25))

    def __init__(self, parent=None):
        super().__init__(G_PASSES, "Render Passes", "Several renders of the same scene, without duplicating objects", parent)
        self.P = _passes_module(fresh=True)
        self.toolbar = parent
        self._busy = False
        self.st, self.layers, self.light_names, self.element_names = {"passes": [], "active": ""}, {}, [], []
        self.tree, self.closed, self.mat_rows = [], set(), []
        self.widths, self._setting = {}, False           # width of each pass, by name, the same in every tab
        self.seen_lights = None             # the lights that were selected in Max the last time it was asked
        self.pick_timer = QtCore.QTimer(self); self.pick_timer.setInterval(300); self.pick_timer.timeout.connect(self._follow_selection)
        self.view_timer = QtCore.QTimer(self); self.view_timer.setSingleShot(True); self.view_timer.setInterval(500)
        self.view_timer.timeout.connect(self._save_view)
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
        self.btn_presets = self.flat_button("Presets ▾", self._show_presets, "Take the passes to another shot")
        row.addWidget(self.btn_presets)
        c.addLayout(row)

    def _table(self, title):
        t = _PassTable(title)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        t.setShowGrid(False)
        t.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        t.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        h = t.horizontalHeader()
        h.setSectionResizeMode(QtWidgets.QHeaderView.Interactive); h.setDefaultSectionSize(t.CELL_W); h.setMinimumSectionSize(t.MIN_W)
        h.setFixedHeight(28); h.setHighlightSections(False)
        h.setSectionsMovable(True); h.setFirstSectionMovable(True)
        h.setToolTip("Drag a pass to change the order, or its edge to change the width")
        h.sectionMoved.connect(lambda *_: self._column_moved(t))
        h.sectionResized.connect(lambda i, _old, new: self._column_resized(t, i, new))
        t.names_resized.connect(self._save_view)
        t.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(lambda pos: self._cell_menu(t, t.indexAt(pos), t.viewport().mapToGlobal(pos)))
        for h, row in ((t.verticalHeader(), True), (t.horizontalHeader(), False)):      # titles: the whole row / column
            h.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            h.customContextMenuRequested.connect(lambda pos, h=h, row=row: self._title_menu(t, h, pos, row))
        t.setStyleSheet("""
            QTableWidget { background:#282828; color:#ddd; border:1px solid #454545; font-size:9pt; outline:0; }
            QHeaderView { background:#282828; border:none; font-size:9pt; }
            QHeaderView::section:horizontal { background:#3a3a3a; color:#dcdcdc; border:none; border-bottom:1px solid #505050;
                                              border-right:1px solid #505050; padding:0 8px; font-size:9pt; }
            QTableCornerButton::section { background:#3a3a3a; border:none; }
            QLabel#corner { background:#3a3a3a; color:#dcdcdc; border-bottom:1px solid #505050; border-right:1px solid #505050;
                            padding-left:8px; font-size:9pt; }""")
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
                    if table is self.t_lights else [k.split(":", 1)[1] for k in self.mat_rows] if table is self.t_mats else self.element_names)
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
            menu.addSeparator()
            menu_item(menu, "Invisible to cam", tip=self.NO_CAM_TIP, slot=lambda _=False: self._set_lights({"cam": False}))
            menu_item(menu, "Visible to cam", tip="The camera sees the light, even if it is Invisible in Base or in All lights",
                      slot=lambda _=False: self._set_lights({"cam": True}))
            menu.addSeparator()
            menu_item(menu, "As Base", slot=lambda _=False: self._set_lights(None))
        elif table is self.t_mats:
            menu_item(menu, "Material…", tip="Choose one of the scene or the Material Editor", slot=lambda _=False: self._choose_material())
            menu_item(menu, "Clay", tip=self.CLAY_TIP, slot=lambda _=False: self._set_materials(self.P.CLAY))
            menu_item(menu, "As Base", tip="Its own material", slot=lambda _=False: self._set_materials(None))
            menu.addSeparator()
            menu_item(menu, "Remove from the list", tip="The row goes away, with its rules in every pass", slot=lambda _=False: self._remove_mat_rows())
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

        def page(title, hint, corner):
            w = QtWidgets.QWidget(); w.setObjectName("rules"); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(0, 8, 0, 0); v.setSpacing(6)
            t = self._table(corner); v.addWidget(t, 1)
            row = QtWidgets.QHBoxLayout(); row.setSpacing(4); v.addLayout(row)
            h = self.label(hint, "hint"); h.setWordWrap(True); v.addWidget(h)
            self.tabs.addTab(w, title)
            return t, row
        self.t_layers, row = page("Objects", "Right click on a cell, or on the title of a row / column. Or select several and use the buttons. "
                                  "Red: a layer with no rule yet, it renders as visible. "
                                  "A layer that is off in Base is switched on by the passes that give it a rule.", "Layer")
        self.others_lbl = self.label("", "hint"); self.others_lbl.setWordWrap(True)
        self.tabs.widget(0).layout().addWidget(self.others_lbl)
        self.t_layers.head.toggled.connect(self._fold)
        self.t_layers.head.eye.connect(self._eye)
        for mode, text, tip in self.MODES:
            row.addWidget(self.flat_button(text, lambda _=False, m=mode: self._set_layers(m), tip))
        row.addWidget(self.flat_button("Clear", lambda: self._set_layers(None), "No rule: follows its parent layer"))
        row.addStretch()
        row.addWidget(self.flat_button("Selection to new layer…", self._to_layer,
                                       "Moves the objects selected in the scene to a layer of their own, to give them their rule"))

        self.t_lights, row = page("Lights", "Click on the name of a light to select it in the scene; a light selected in the scene is selected here. Relative to Base: if the light changes in Base, every pass follows. "
                                  "A light you adjust in the viewport while a pass is on becomes that pass's own setting.", "Light")
        self.t_lights.head.sectionClicked.connect(self._select_lights)
        self.mult = QtWidgets.QDoubleSpinBox(); self.mult.setRange(0.0, 1000.0); self.mult.setDecimals(2)
        self.mult.setSingleStep(0.1); self.mult.setValue(1.5); self.mult.setPrefix("× ")
        row.addWidget(self.mult)
        row.addWidget(self.flat_button("Multiply", lambda: self._set_lights({"mult": self.mult.value()}), "Intensity × this, in the selected cells"))
        row.addWidget(self.flat_button("Off", lambda: self._set_lights({"on": False}), "Off in the selected cells"))
        row.addWidget(self.flat_button("On", lambda: self._set_lights({"on": True}), "On, even if it is off in Base"))
        row.addWidget(self.flat_button("Invisible to cam", lambda: self._set_lights({"cam": False}), self.NO_CAM_TIP))
        row.addWidget(self.flat_button("As Base", lambda: self._set_lights(None), "Without a rule"))
        row.addStretch()

        self.t_mats, row = page("Materials", "Add the layers or objects that wear another material in some pass; the rest keep theirs. "
                                "An object's own rule wins over its layer's.", "Layer / object")
        self.t_mats.cellDoubleClicked.connect(lambda *_: self._choose_material())
        row.addWidget(self.flat_button("+ Layer…", self._add_mat_layers, "Adds a row for a layer: the rule reaches all its objects"))
        row.addWidget(self.flat_button("+ Selected objects", self._add_mat_objects, "Adds a row for each object selected in the scene"))
        row.addSpacing(14)
        self.mat_btns = [self.flat_button("Material…", self._choose_material, "Choose the material of the selected cells (or double click)"),
                         self.flat_button("Clay", lambda: self._set_materials(self.P.CLAY), self.CLAY_TIP),
                         self.flat_button("As Base", lambda: self._set_materials(None), "Its own material")]
        for b in self.mat_btns: row.addWidget(b)
        row.addStretch()
        self.btn_mat_del = self.flat_button("Remove", self._remove_mat_rows, "Takes the selected rows off the list, with their rules in every pass")
        row.addWidget(self.btn_mat_del)

        self.t_elements, row = page("Render elements", "Which elements each pass saves. As Base: whatever Render Setup says.", "Render element")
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
            view = json.loads(str(st.value("columns", "") or "{}"))
            self.widths = {str(k): int(v) for k, v in view.get("passes", {}).items()}
            for t, w in zip(self._tables(), view.get("names", [])): t.names_w = int(w)
            self.tabs.setCurrentIndex(int(st.value("tab", 0)))
        except Exception as e:
            print(f"[Render Passes] window size: {e}")

    def _save_view(self):
        try:
            st = self._settings()
            st.setValue("geometry", self.saveGeometry())
            st.setValue("tab", self.tabs.currentIndex())
            st.setValue("columns", json.dumps({"passes": self.widths, "names": [t.names_w for t in self._tables()]}))
        except Exception as x:
            print(f"[Render Passes] window size: {x}")

    def hideEvent(self, e):
        self.pick_timer.stop(); self.view_timer.stop(); self._save_view()
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self.pick_timer.start()

    def resizeEvent(self, e):           # saved a moment later too: closing Max doesn't always hide the window first
        super().resizeEvent(e)
        if self.isVisible(): self.view_timer.start()

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible(): self.view_timer.start()

    # ── columns ──
    def _tables(self): return (self.t_layers, self.t_lights, self.t_mats, self.t_elements)

    def _column_resized(self, table, i, w):
        if self._setting or i >= len(self.st["passes"]) or w <= 0: return
        self.widths[self.st["passes"][i]["name"]] = w
        table.names_w = table.names_w or table.head.width()     # the names stay put: the edge doesn't run away from the mouse
        self._setting = True
        try:
            for t in self._tables():
                if t is table: continue
                if i < t.columnCount(): t.setColumnWidth(i, w)
                t.fit()
        finally:
            self._setting = False
        self.view_timer.start()

    def _column_moved(self, table):
        """The order dropped with the mouse becomes the order of the passes, in every tab and when rendering."""
        if self._setting: return
        h = table.horizontalHeader()
        order = [h.logicalIndex(v) for v in range(h.count())]
        self._setting = True
        try:
            for i in range(h.count()): h.moveSection(h.visualIndex(i), i)       # the columns are filled again in their new order
        finally:
            self._setting = False
        names = [self.st["passes"][i]["name"] for i in order]
        QtCore.QTimer.singleShot(0, lambda: self._reorder(names))               # once the mouse is released

    def _reorder(self, names):
        """Only the order: saved without switching anything in the scene."""
        try:
            st = self.P.load()
            st["passes"].sort(key=lambda p: names.index(p["name"]) if p["name"] in names else len(names))
            self.P.save(st)
        except Exception as e:
            self._say(f"! {e}"); return
        for t in self._tables(): t.clearSelection()
        self.refresh()
        self._say("Order: " + " · ".join(p["name"] for p in self.st["passes"]))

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
        self._fill_layers(); self._fill_lights(); self._fill_materials(); self._fill_elements(); self._fill_ticks(); self._fill_cameras()
        self._show_output()

    def _setup(self, table, rows, tips=None):
        keep = {(i.row(), i.column()) for i in table.selectedIndexes()} if table.rowCount() == len(rows) else set()
        table.clear()
        table.setRowCount(len(rows)); table.setColumnCount(len(self.st["passes"]))
        table.setVerticalHeaderLabels([d["name"] for d in rows])
        table.head.rows = rows
        table.setHorizontalHeaderLabels([("● " if p["name"] == self.st["active"] else "") + p["name"] for p in self.st["passes"]])
        was, self._setting = self._setting, True
        for i, p in enumerate(self.st["passes"]): table.setColumnWidth(i, self.widths.get(p["name"], table.CELL_W))
        self._setting = was
        table.fit()
        return keep

    def _cell(self, table, r, c, text, colors, keep, tip=""):
        it = QtWidgets.QTableWidgetItem(text); it.setTextAlignment(QtCore.Qt.AlignCenter)
        it.setBackground(QtGui.QColor(colors[0])); it.setForeground(QtGui.QColor(colors[1]))
        if tip: it.setToolTip(tip)
        table.setItem(r, c, it)
        if (r, c) in keep: it.setSelected(True)

    def _layer_rows(self):
        return [n for n, _d in self.tree]

    def _head(self, name, **kw):
        return dict(dict(name=name, depth=0, kids=False, closed=False, eye=None, dim=False, count=None, glyph=None, tint=None,
                         current=False, tip=""), **kw)

    def _layer_heads(self):
        try: current = str(rt.LayerManager.current.name)
        except Exception: current = ""
        out = []; names = [n for n, _d in self.tree]
        for k, (name, depth) in enumerate(self.tree):
            d = self.layers.get(name)
            kids = k + 1 < len(self.tree) and self.tree[k + 1][1] > depth
            off = d["off"] if d else not self.P.shows_in_base(name)
            tip = name + ("\nHolds only sublayers" if d is None else f"\n{d['objects']} object(s)")
            out.append(self._head(name + (" (default)" if name == "0" else ""), depth=depth, kids=kids, closed=name in self.closed,
                                  eye=not off, dim=off, count=d["objects"] if d else None, glyph=G_PASSES, tint=name_tint(name, names), current=name == current,
                                  tip=tip + ("\nOff in Base" if off else "") + "\nEye: shows or hides the layer in Base"))
        return out

    def _fold(self, row):
        self.closed ^= {self.tree[row][0]}
        self._fill_layers()

    def _hide_folded(self):
        under = None
        for r, (name, depth) in enumerate(self.tree):
            if under is not None and depth <= under: under = None
            self.t_layers.setRowHidden(r, under is not None)
            if under is None and name in self.closed: under = depth

    def _eye(self, row):
        """The layer's own on / off, like the Scene Explorer. Only in Base: in a pass the rules decide."""
        name = self.tree[row][0]
        if self.st["active"]:
            self._say(f"! {self.st['active']} is on: choose its rule in the grid, or go to Base to use the eye"); return
        lyr = rt.LayerManager.getLayerFromName(name)
        if lyr is None or str(lyr) == "undefined": return
        info = self.layers.get(name)
        if lyr.on and info and info["all_hidden"]:
            self._say(f"! The objects of {name} are hidden one by one, not the layer: unhide them in the scene"); return
        with pymxs.undo(True, "Render Passes · layer"):
            lyr.on = not lyr.on
        rt.redrawViews()
        self.refresh()

    def _fill_layers(self):
        rows = self._layer_rows()
        keep = self._setup(self.t_layers, self._layer_heads())
        text = {m: t for m, t, _ in self.MODES}
        for r, name in enumerate(rows):
            info = self.layers.get(name)            # None: a parent layer with nothing of its own
            vol = info and info["volumes"]
            for c, p in enumerate(self.st["passes"]):
                mode, frm = self.P.layer_mode(p, name)
                label, tip, colors = text.get(mode, "Set a rule"), "", self.CELL[mode]
                if mode is None and info is None:
                    label, tip, colors = "—", "Holds only sublayers. A rule here goes to the ones that have none", self.PLAIN
                elif mode is None and info["off"]:
                    label, tip, colors = "Hidden (Base)", "No rule: it stays hidden, as in Base", self.CELL["off"]
                if frm and frm != name:
                    label, tip = f"{label}  ↑", f"From its parent layer {frm}"
                if vol and mode in self.P.NO_VOLUME:
                    label, tip = label + "  (volumes hidden)", "A volume can't be a matte or invisible: it is hidden instead"
                self._cell(self.t_layers, r, c, label, colors, keep, tip)
        self._hide_folded()

    def _light_rows(self):
        return [self.P.ALL] + self.light_names

    def _fill_lights(self):
        rows = self._light_rows()
        keep = self._setup(self.t_lights, [self._head("All lights", glyph=G_LIGHT, current=True)]
                           + [self._head(n, glyph=G_LIGHT) for n in self.light_names])
        for r, key in enumerate(rows):
            for c, p in enumerate(self.st["passes"]):
                rule, tip = p["lights"].get(key), ""
                every = p["lights"].get(self.P.ALL, {}) if r else {}
                if every and "on" not in (rule or {}) and every.get("on") is False:
                    text, col, tip = "Off  ↑", self.CELL["off"], "From All lights"
                elif not rule:
                    on, mult = self.P.light_rule(p, key) if r else (None, 1.0)
                    if on or mult != 1.0:
                        text, col, tip = " ".join((["On"] if on else []) + ([f"×{mult:g}"] if mult != 1.0 else [])) + "  ↑", ("#3a3322", "#c9a765"), "From All lights"
                    else: text, col = "Base", self.PLAIN
                else:
                    bits = (["Off"] if rule.get("on") is False else ["On"] if rule.get("on") else [])
                    if rule.get("on") is not False and rule.get("mult", 1.0) != 1.0:
                        bits.append(f"×{rule['mult']:g}")
                    text = " ".join(bits) or ("" if "cam" in rule else "×1")
                    col = self.CELL["off"] if rule.get("on") is False else ("#4a3d1f", "#ffd27a")
                sees = self.P.light_camera(p, key)
                if sees is not None and not text.startswith("Off"):
                    own = "cam" in (rule or {})
                    cam = ("Visible to cam" if sees else "Invisible to cam") + ("" if own else "  ↑")
                    if text in ("Base", ""): text, col = cam, self.CELL["visible" if sees else "invisible"]
                    else: text = f"{text} · {cam}"
                    tip = text if own else f"{text}\nFrom All lights"
                self._cell(self.t_lights, r, c, text, col, keep, tip)

    def _select_lights(self, *_):
        """A click on the name of a light selects it in Max. Ctrl or Shift: several."""
        rows = {i.row() for i in self.t_lights.selectionModel().selectedRows()}
        if not rows: return
        want = set(self.light_names) if 0 in rows else {self.light_names[r - 1] for r in rows if 0 < r <= len(self.light_names)}
        nodes = [n for n in self.P.scan()[1] if str(n.name) in want]
        if not nodes:
            self._say("! It isn't in the scene any more"); return
        rt.select(nodes); rt.redrawViews()
        self.seen_lights = {str(n.name) for n in nodes}         # it comes from here: nothing to follow
        hidden = [str(n.name) for n in nodes if bool(n.isNodeHidden) or not bool(n.layer.on)]
        self._say(f"! {', '.join(hidden[:3])}{'…' if len(hidden) > 3 else ''}: selected, but hidden in the viewport" if hidden else
                  f"{nodes[0].name} selected in the scene" if len(nodes) == 1 else f"{len(nodes)} lights selected in the scene")

    def _follow_selection(self):
        """Lights selected in Max get selected in the grid, in the columns that were selected (all, if there were none).
        Without lights in the selection the grid stays as it is."""
        if self._busy or self.tabs.currentWidget() is not self.tabs.widget(1) or QtWidgets.QApplication.mouseButtons() != QtCore.Qt.NoButton: return
        try: names = self.P.selected_lights()
        except Exception: return
        if names == self.seen_lights: return
        self.seen_lights = names
        t = self.t_lights
        rows = [r for r, n in enumerate(self.light_names, 1) if n in names]
        if not rows or rows == sorted({i.row() for i in t.selectedIndexes()}): return
        cols = {i.column() for i in t.selectedIndexes()} or range(t.columnCount())
        t.clearSelection()
        for r in rows:
            for c in cols: t.item(r, c).setSelected(True)
        if t.columnCount(): t.scrollTo(t.model().index(rows[0], min(cols)))
        t.head.viewport().update()

    def _fill_materials(self):
        self.mat_rows = self.P.material_rows(self.st)
        here = {str(n.name) for n in list(rt.objects)} if any(k.startswith("object:") for k in self.mat_rows) else set()
        layers = {n for n, _d in self.tree}
        heads = []
        for k in self.mat_rows:
            kind, name = k.split(":", 1)
            there = name in (here if kind == "object" else layers)
            heads.append(self._head(name, glyph=G_CUBE if kind == "object" else G_PASSES, dim=not there,
                                    tint=name_tint(name, layers) if kind == "layer" else None,
                                    tip=f"{kind.capitalize()} {name}" + ("" if there else "\nIt isn't in this scene")))
        keep = self._setup(self.t_mats, heads)
        for r, key in enumerate(self.mat_rows):
            for c, p in enumerate(self.st["passes"]):
                v = p.get("materials", {}).get(key)
                if v is None: text, col, tip = "Base", self.PLAIN, ""
                else:
                    text, ok = self.P.material_label(self.st, v)
                    col = self.CELL[None] if not ok else ("#4a4a4a", "#e6e6e6") if v == self.P.CLAY else ("#4a3d1f", "#ffd27a")
                    tip = text if ok else f"{text} isn't in this scene: the object keeps its own"
                self._cell(self.t_mats, r, c, text, col, keep, tip)
        for b in self.mat_btns + [self.btn_mat_del]: b.setEnabled(bool(self.mat_rows and self.st["passes"]))

    def _fill_elements(self):
        keep = self._setup(self.t_elements, [self._head(n) for n in self.element_names])
        for r, key in enumerate(self.element_names):
            for c, p in enumerate(self.st["passes"]):
                v = p["elements"].get(key)
                text, col = {None: ("Base", self.PLAIN), True: ("On", self.CELL["visible"]),
                             False: ("Off", self.CELL["off"])}[v]
                self._cell(self.t_elements, r, c, text, col, keep)

    def _fill_ticks(self):
        while self.ticks.count():
            w = self.ticks.takeAt(0).widget()
            if w is not None: w.hide(); w.deleteLater()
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
            if ("mult" in values or "cam" in values) and rule.get("on") is False: rule.pop("on")
            if rule == {"mult": 1.0}: rule = {}
            if rule: d[key] = rule
            else: d.pop(key, None)
        self._rule(self.t_lights, self._light_rows(), "lights", change)

    def _set_elements(self, value):
        def change(d, key):
            d.pop(key, None)
            if value is not None: d[key] = value
        self._rule(self.t_elements, self.element_names, "elements", change)

    def _pick(self, title, names, many=False):
        d = _PickDialog(self, title, names, many); d.find.setFocus()
        return d.picked() if d.exec() == QtWidgets.QDialog.Accepted else []

    def _add_mat_rows(self, keys):
        new = [k for k in keys if k not in self.mat_rows]
        if not new:
            self._say("Already in the list"); return
        def fn():
            st = self.P.load(); st["mat_rows"] = list(st.get("mat_rows") or []) + new; self.P.save(st)      # a row alone changes nothing
        self._do(fn, f"{len(new)} row(s) added: choose their material in each pass")
        self.t_mats.clearSelection()

    def _add_mat_layers(self):
        names = [n for n, _d in self.tree if "layer:" + n not in self.mat_rows]
        self._add_mat_rows_if([f"layer:{names[i]}" for i in self._pick("Layers", names, many=True)])

    def _add_mat_rows_if(self, keys):
        if keys: self._add_mat_rows(keys)

    def _add_mat_objects(self):
        nodes = [n for n in list(rt.selection) if self.P.is_object(n) and not self.P.is_volume(n)]
        if not nodes:
            self._say("! Select the objects in the scene first"); return
        if len(nodes) > 30 and QtWidgets.QMessageBox.question(self, "Render Passes", f"Add {len(nodes)} rows, one per object?\n\n"
                "If they share a layer, + Layer… is a single row.") != QtWidgets.QMessageBox.Yes: return
        self._add_mat_rows(list(dict.fromkeys("object:" + str(n.name) for n in nodes)))

    def _remove_mat_rows(self):
        keys = {self.mat_rows[i.row()] for i in self.t_mats.selectedIndexes()}
        if not keys:
            self._say("! Select one or more cells first"); return
        def fn(st):
            st["mat_rows"] = [k for k in st.get("mat_rows") or [] if k not in keys]
            for p in st["passes"]:
                for k in keys: p.get("materials", {}).pop(k, None)
        self._do(lambda: self.P.edit(fn), f"{len(keys)} row(s) removed")

    def _choose_material(self):
        if not self.t_mats.selectedIndexes():
            self._say("! Select one or more cells first"); return
        found = self.P.list_materials()
        got = self._pick("Material", [n for n, _m in found])
        if got: self._set_materials(found[got[0]][1])

    def _set_materials(self, value):
        """value: a material, CLAY or None (its own)."""
        cells = [(self.st["passes"][i.column()]["name"], self.mat_rows[i.row()]) for i in self.t_mats.selectedIndexes()]
        if not cells:
            self._say("! Select one or more cells first"); return
        def fn(st):
            key = value if value is None or value == self.P.CLAY else self.P.remember(st, value)
            rows = st.setdefault("mat_rows", [])
            for name, row in cells:
                d = self.P.find(st, name).setdefault("materials", {})
                d.pop(row, None)
                if key: d[row] = key
                if row not in rows: rows.append(row)            # As Base everywhere: the row stays until it is removed
        self._do(lambda: self.P.edit(fn))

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
            order.insert(i + d, order.pop(i)); self._reorder(order)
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
            self._do(lambda: self.P.switch("", lambda st: st.update(passes=passes, mat_rows=[])), text)

    def _load_main(self):
        if not self._replace_ok(): return
        def fn():
            passes, notes = self.P.main_starter(self.layers)
            return self.P.switch("", lambda st: st.update(passes=passes, mat_rows=[])) + notes
        self._do(fn, "Check the rules: they come from the layer names")

    def _load_plate(self):
        if not self._replace_ok(): return
        def fn():
            passes, notes, rows = self.P.plate_starter(self.layers, self.P.scan()[1])
            return self.P.switch("", lambda st: st.update(passes=passes, mat_rows=rows)) + notes
        self._do(fn, "Check the rules: they come from the names")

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

    def _delete_preset(self, path):
        name = os.path.splitext(os.path.basename(path))[0]
        shared = os.path.basename(os.path.dirname(path)) == ".renderpasses"
        if QtWidgets.QMessageBox.question(self, "Render Passes", f"Delete the preset {name}?\n\n"
                + ("It is the project's: it goes away for everyone. " if shared else "")
                + "The scenes that already loaded it keep their passes.") == QtWidgets.QMessageBox.Yes:
            self._do(lambda: self.P.delete_preset(path), f"Preset {name} deleted")

    def _preset_menu(self):
        menu = styled_menu(self)
        saved = []
        menu_section(menu, "New: rules from the names of the layers", first=True)
        menu_item(menu, "MAIN · FX · FG  (all CG)", slot=self._load_main,
                  tip="One render of the whole scene, the dust and smoke, and what is close to the camera. In comp: MAIN, FX over, FG over")
        menu_item(menu, "HERO · ENV · FX  (all CG, main object apart)", tip="The main object, its surroundings and the effects, each cut out by the others. In comp: HERO plus ENV, FX over",
                  slot=lambda: self._load_passes(self.P.starter(self.layers), "Check the rules: they come from the layer names"))
        menu_item(menu, "HERO · SHADOW · LIGHT · FX  (over a plate)", slot=self._load_plate,
                  tip="For a real plate: the shadow on the ground and the light of its lamps on the ground come out on their own")
        for title, folder in self._preset_dirs():
            menu_section(menu, "Saved · " + title)
            for f in sorted(x for x in (os.listdir(folder) if os.path.isdir(folder) else []) if x.lower().endswith(".json")):
                menu_item(menu, f[:-5], slot=lambda _=False, p=os.path.join(folder, f): self._load_preset(p))
                saved.append((f"{f[:-5]}  ·  {title}", os.path.join(folder, f)))
            menu_item(menu, "Save here…", G_PLUS, tip=folder, enabled=bool(self.st["passes"]),
                      slot=lambda _=False, d=folder: self._save_preset(d))
        if saved:
            menu.addSeparator()
            bin_ = styled_menu(self); bin_.setTitle("Delete a preset")
            for text, path in saved:
                menu_item(bin_, text + "…", tip=path, slot=lambda _=False, p=path: self._delete_preset(p))
            menu.addMenu(bin_)
        return menu

    def _show_presets(self):
        self._preset_menu().exec(self.btn_presets.mapToGlobal(QtCore.QPoint(0, self.btn_presets.height())))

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
