"""Scene-wide Lights panel. The original authoring window remains available on demand."""

import json

try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W
from . import mix

Qt = QtCore.Qt


def run_dialog(dialog):
    return dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()


def line(layout, *widgets):
    box = W.QHBoxLayout()
    for w in widgets:
        if w is None:
            box.addStretch()
        else:
            box.addWidget(w)
    layout.addLayout(box)


def tree(headers, widths):
    view = W.QTreeWidget()
    view.setRootIsDecorated(False)
    view.setUniformRowHeights(True)
    view.setStyleSheet("""
        QTreeWidget {background-color:#1e2021; color:#dedede; border:1px solid #424547; border-radius:4px;}
        QTreeWidget::item {padding:4px 3px;}
        QTreeWidget::item:selected {background-color:#265460; color:white;}
        QHeaderView::section {padding:5px; color:#bbbbbb; background-color:#282a2c;
                              border:none; border-bottom:1px solid #414345;}
    """)
    view.setHeaderLabels(headers)
    for col, width in enumerate(widths):
        view.setColumnWidth(col, width)
    view.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
    return view


def buttons(dialog, layout, text):
    bar = W.QDialogButtonBox(W.QDialogButtonBox.Cancel)
    ok = bar.addButton(text, W.QDialogButtonBox.AcceptRole)
    bar.accepted.connect(dialog.accept)
    bar.rejected.connect(dialog.reject)
    layout.addWidget(bar)
    return ok


def choose(parent, model, change=False):
    rigs = model.S.R.list_rigs(model.root) if model.root else []
    if not rigs:
        raise ValueError("No published rigs. Check Sequence shot in Advanced.")
    dlg = W.QDialog(parent)
    dlg.setWindowTitle("Change source" if change else "Import rig")
    box = W.QVBoxLayout(dlg)
    names, versions = W.QComboBox(), W.QComboBox()
    names.addItems(rigs)
    line(box, W.QLabel("Rig"), names, W.QLabel("Version"), versions, None)
    search = W.QLineEdit()
    search.setPlaceholderText("Find a published light…")
    search.setClearButtonEnabled(True)
    all_btn, none_btn = W.QPushButton("All visible"), W.QPushButton("None")
    line(box, search, all_btn, none_btn)
    view = tree(["Light", "Type", "Parent"], [245, 145])
    view.setSelectionMode(
        W.QAbstractItemView.SingleSelection if change else W.QAbstractItemView.ExtendedSelection
    )
    box.addWidget(view)
    muted = W.QCheckBox("Start muted")
    muted.setVisible(not change)
    count = W.QLabel()
    line(box, muted, None, count)
    info = W.QLabel(
        "Keep current light values as overrides."
        if change
        else "Creates a separate instance. Render settings stay unchanged."
    )
    box.addWidget(info)
    ok = buttons(dlg, box, "Change source" if change else "Import selected")

    def selected():
        return [i.data(0, Qt.UserRole) for i in view.selectedItems() if not i.isHidden()]

    def tally(*_):
        n = len(selected())
        count.setText("%s selected" % n)
        ok.setEnabled(n > 0)

    def filtered(*_):
        for i in range(view.topLevelItemCount()):
            item = view.topLevelItem(i)
            hidden = search.text().casefold() not in item.text(0).casefold()
            item.setHidden(hidden)
            if hidden:
                item.setSelected(False)
        tally()

    def populate(*_):
        view.clear()
        if versions.currentData() is None:
            tally()
            return
        try:
            lights = model.library(names.currentText(), versions.currentData())
        except Exception as e:
            W.QMessageBox.warning(dlg, "Publication", str(e))
            tally()
            return
        for uid, l in lights.items():
            item = W.QTreeWidgetItem([l["name"], l.get("class", ""), l.get("parent") or "—"])
            item.setData(0, Qt.UserRole, uid)
            view.addTopLevelItem(item)
        filtered()
        if not change:
            view.selectAll()
        tally()

    def load(*_):
        versions.blockSignals(True)
        versions.clear()
        for v, _ in reversed(model.S.R.list_versions(model.root, names.currentText())):
            versions.addItem("v%03d" % v, v)
        versions.blockSignals(False)
        populate()

    names.currentIndexChanged.connect(load)
    versions.currentIndexChanged.connect(populate)
    search.textChanged.connect(filtered)
    all_btn.setVisible(not change)
    all_btn.clicked.connect(view.selectAll)
    none_btn.clicked.connect(view.clearSelection)
    view.itemSelectionChanged.connect(tally)
    load()
    dlg.resize(620, 490)
    if run_dialog(dlg) and selected():
        return names.currentText(), versions.currentData(), selected(), muted.isChecked()


def review(parent, model, rows):
    dlg = W.QDialog(parent)
    dlg.setWindowTitle("Review rig updates")
    box = W.QVBoxLayout(dlg)
    box.addWidget(W.QLabel("Checked values come from the latest rig. Unchecked values remain local."))
    view = tree(["Light", "Property", "Current", "Published", "Local edit"], [190, 150, 145, 145])
    box.addWidget(view)
    entries = []
    for row in rows:
        ver, target, values = model.review(row, "update")
        current = model.S.R.light_values(model.logical(row))
        for key, value in values.items():
            override = key in row["keys"]
            item = W.QTreeWidgetItem(
                [row["name"], key, str(current.get(key)), str(value), "Yes" if override else ""]
            )
            for col in (2, 3):
                item.setToolTip(col, item.text(col))
            item.setCheckState(0, Qt.Unchecked if override else Qt.Checked)
            view.addTopLevelItem(item)
            entries.append((item, row["uid"], key, override))
    for title, mode in (
        ("Keep overrides", "keep"),
        ("Take all", "all"),
        ("Keep all current values", "none"),
    ):
        btn = W.QPushButton(title)

        def check(_, mode=mode):
            for item, uid, k, local in entries:
                item.setCheckState(
                    0, Qt.Checked if mode == "all" or (mode == "keep" and not local) else Qt.Unchecked
                )

        btn.clicked.connect(check)
        if mode == "keep":
            controls = W.QHBoxLayout()
            box.addLayout(controls)
        controls.addWidget(btn)
    buttons(dlg, box, "Advance %d lights" % len(rows))
    dlg.resize(825, 460)
    if run_dialog(dlg):
        return {(uid, k) for item, uid, k, _ in entries if item.checkState(0) == Qt.Checked}


def build(Base, Classic, S, presentation):
    class Panel(Base):
        CFG = Classic.CFG
        _scene_path = staticmethod(Classic._scene_path)
        _context = Classic._context
        _collect_data = Classic._collect_data
        _save_new_rig = Classic._save_new_rig
        _run = Classic._run

        def __init__(self, parent=None):
            super().__init__(
                Classic.MIX_ICON,
                "Light Rig",
                "Mix published lights in this scene. Save the .max file to keep the mix.",
                parent,
            )
            self.setWindowTitle(presentation.title("Light Rig"))
            self.setStyleSheet(self.styleSheet() + Classic.EXTRA + presentation.STYLE)
            self.S, self.R = S, S.R
            self._busy = False
            self.model = None
            self.cfg = {}
            try:
                with open(Classic.CFG, encoding="utf-8") as f:
                    self.cfg = json.load(f)
            except (ValueError, OSError):
                pass
            self.cb_rig = W.QComboBox(self)
            self.cb_rig.hide()
            head = self.card()
            self.shot = self.label("", "value_big")
            self.quality = self.label("", "result")
            line(
                head,
                self.shot,
                None,
                self.quality,
                self.flat_button("Render", lambda: self.advanced(1)),
                self.flat_button("Project", lambda: self.advanced(2)),
                self.flat_button(
                    "Advanced…",
                    lambda: self.advanced(0),
                    "Key shot, publish, Preview / Final, classic sync, relink and recovery",
                ),
            )
            body = self.card("Lights")
            self.fold = W.QPushButton("Instances")
            self.fold.setCheckable(True)
            self.fold.setObjectName("seg")
            line(
                body,
                self.main_button("+ Import rig…", lambda: self.act("import")),
                self.flat_button("Save as new rig…", self.save_new),
                self.flat_button("Check updates…", self.updates),
                None,
                self.fold,
            )
            self.instances = tree(["Rig instance", "Lights", "Version", "Power"], [315, 80, 150])
            self.instances.setMaximumHeight(144)
            self.instances.setSelectionMode(W.QAbstractItemView.SingleSelection)
            self.instances.setContextMenuPolicy(Qt.CustomContextMenu)
            self.instances.customContextMenuRequested.connect(self.group_menu)
            self.instances.itemClicked.connect(self.toggle_power)
            self.instances.setToolTip("Click Power to mute or restore. Right click for instance actions.")
            self.instances.hide()
            self.fold.toggled.connect(self.instances.setVisible)
            body.addWidget(self.instances)
            self.search = W.QLineEdit()
            self.search.setPlaceholderText("Find lights or rig…")
            self.search.setClearButtonEnabled(True)
            self.scope, self.status = W.QComboBox(), W.QComboBox()
            self.scope.setMaximumWidth(255)
            self.status.addItems(
                ["All status", "Overrides", "Updates", "Missing", "Local", "Unavailable", "Classic"]
            )
            self.diff = W.QCheckBox("Differences")
            line(body, self.search, self.scope, self.status, self.diff)
            self.list = tree(
                ["Light", "Rig / instance", "Version", "Status", "Differences"], [200, 230, 87, 111]
            )
            body.addWidget(self.list, 1)
            self.list.setMinimumHeight(172)
            self.list.setContextMenuPolicy(Qt.CustomContextMenu)
            self.list.customContextMenuRequested.connect(self.menu)
            self.search.textChanged.connect(self.filter)
            self.scope.currentIndexChanged.connect(self.filter)
            self.status.currentIndexChanged.connect(self.filter)
            self.diff.toggled.connect(self.filter)
            self.select = W.QCheckBox("Select in scene")
            self.select.setChecked(self.cfg.get("select", True))
            self.list.itemSelectionChanged.connect(self.selection)
            self.summary = self.label("", "hint")
            line(body, self.summary, None, self.select)
            self.sum_lbl = self.label("", "result")
            self.sum_lbl.setWordWrap(True)
            self.foot.addWidget(self.sum_lbl, 1)
            self.foot.addWidget(self.flat_button("Refresh", self.refresh))
            self.foot.addWidget(self.flat_button("Close", self.close))
            self.setMinimumSize(670, 450)
            presentation.fit(self, 920, self.cfg.get("mix_size"))
            self.refresh()

        def closeEvent(self, event):
            if not self.isMaximized():
                try:
                    with open(self.CFG, encoding="utf-8") as f:
                        self.cfg = json.load(f)
                except (ValueError, OSError):
                    pass
                Classic._save_cfg(self, mix_size=[self.width(), self.height()])
            super().closeEvent(event)

        def changeEvent(self, event):
            super().changeEvent(event)
            if (
                event.type() == QtCore.QEvent.ActivationChange
                and self.isActiveWindow()
                and hasattr(self, "_ctx_path")
                and not self._busy
            ):
                if self._scene_path() != self._ctx_path:
                    self.refresh()

        def advanced(self, index):
            window = Classic(self)
            window.tabs.setCurrentIndex(index)
            window.setWindowModality(Qt.WindowModal)
            window.finished.connect(lambda *_: self.refresh())
            window.show()
            self._advanced = window

        def _rig_changed(self, name):
            self.refresh()

        def _report(self, log):
            self.sum_lbl.setText(log[0])
            for msg in log[1:]:
                print("[Light Rig]", msg)

        def save_new(self):
            if self.valid():
                if any(g["muted"] for g in self.model.groups.values()):
                    W.QMessageBox.information(
                        self,
                        "Save as new rig",
                        "Unmute the instances you want to publish, or remove them from this shot first.",
                    )
                    return
                self._save_new_rig()

        def valid(self):
            if self._scene_path() != self._ctx_path:
                self.refresh()
                return False
            return self.model is not None

        def refresh(self, *_):
            self._ctx_path = self._scene_path()
            self.model = None
            self.list.clear()
            self.instances.clear()
            self.sum_lbl.clear()
            try:
                self.ctx = self._context()
                self.root = (self.ctx or {}).get("root")
                self.project = S.RR.load_project((self.ctx or {}).get("project_dir"))
                self.shot.setText((self.ctx or {}).get("shot") or "Outside pipeline")
                self.quality.setText(S.get_quality().upper())
                self.cb_rig.clear()
                if self.root:
                    self.cb_rig.addItems(self.R.list_rigs(self.root))
                    tagged = Classic._tagged_rig(self)
                    if tagged and not tagged.startswith(mix.PREFIX):
                        self.cb_rig.setCurrentText(tagged)
                self.model = mix.SceneMix(S, self.root)
                self.draw()
            except Exception as e:
                self.model = None
                self.sum_lbl.setText(str(e))

        def draw(self):
            m = self.model
            prev = self.scope.currentData()
            self.scope.blockSignals(True)
            self.scope.clear()
            self.scope.addItem("All rigs", "")
            self.scope.addItem("Local", "local")
            labels = {}
            for number, (gid, g) in enumerate(m.groups.items(), 1):
                members = [m.rows[uid] for uid in g["items"]]
                label = g["name"] + "  ·  #" + str(number)
                labels[gid] = label
                self.scope.addItem(label, gid)
                versions = sorted({r["version"] for r in members})
                item = W.QTreeWidgetItem(
                    [
                        label,
                        str(len(members)),
                        ", ".join("v%03d" % v for v in versions),
                        "Muted" if g["muted"] else "On",
                    ]
                )
                item.setForeground(3, QtGui.QColor("#e9b46a" if g["muted"] else "#83ce99"))
                item.setToolTip(
                    3, "Click to restore original states" if g["muted"] else "Click to mute this instance"
                )
                item.setData(0, Qt.UserRole, gid)
                self.instances.addTopLevelItem(item)
            self.fold.setText("Instances (%d)" % len(m.groups))
            known = set()
            for uid, r in m.rows.items():
                label = r["rig"]
                if r["gid"]:
                    label = labels[r["gid"]]
                elif r["status"] == "Classic" and label not in known:
                    self.scope.addItem(label, "classic/" + label)
                    known.add(label)
                version = r["version"]
                version = ("v%03d" % int(version)) if str(version).isdigit() else "—"
                status = r["status"]
                if r["update"]:
                    version += " ↑"
                if r["gid"] and m.groups[r["gid"]]["muted"]:
                    status += " · Off"
                details = r.get("error") or ", ".join(r["keys"])
                item = W.QTreeWidgetItem([r["name"], label, version, status, details])
                item.setData(0, Qt.UserRole, uid)
                item.setToolTip(4, details)
                item.setToolTip(1, label)
                col = {
                    "OK": "#82c693",
                    "Override": "#59d3d4",
                    "Missing": "#f28378",
                    "Unavailable": "#edb765",
                }.get(r["status"], "#b4b4b4")
                item.setForeground(3, QtGui.QColor(col))
                self.list.addTopLevelItem(item)
            self.scope.setCurrentIndex(max(0, self.scope.findData(prev)))
            self.scope.blockSignals(False)
            self.filter()
            self.sum_lbl.setText(
                "Right-click lights for actions. Classic lights keep their original links in Advanced."
            )
            if m.orphaned:
                self.sum_lbl.setText(
                    "Check %d lights with missing instance metadata. They are shown as Local."
                    % len(m.orphaned)
                )

        def filter(self, *_):
            if not self.model:
                return
            query = self.search.text().strip().casefold()
            scope = self.scope.currentData()
            allowed = []
            for i in range(self.list.topLevelItemCount()):
                item = self.list.topLevelItem(i)
                r = self.model.rows[item.data(0, Qt.UserRole)]
                bucket = r["gid"] or ("local" if r["status"] == "Local" else "classic/" + r["rig"])
                flags = [
                    True,
                    bool(r["keys"]),
                    r["update"],
                    r["status"] == "Missing",
                    r["status"] == "Local",
                    r["status"] == "Unavailable",
                    r["status"] == "Classic",
                ]
                show = (
                    (not scope or bucket == scope)
                    and flags[self.status.currentIndex()]
                    and query in (r["name"] + " " + r["rig"]).casefold()
                    and (
                        not self.diff.isChecked()
                        or r["keys"]
                        or r["update"]
                        or r["status"] in ("Missing", "Unavailable")
                    )
                )
                if not show:
                    item.setSelected(False)
                item.setHidden(not show)
                if show:
                    allowed.append(item)
            self.summary.setText(
                "%d of %d lights  ·  %d updates"
                % (len(allowed), len(self.model.rows), sum(r["update"] for r in self.model.rows.values()))
            )

        def selected(self):
            return [
                self.model.rows[i.data(0, Qt.UserRole)]
                for i in self.list.selectedItems()
                if not i.isHidden()
            ]

        def selection(self):
            if self.model and self.select.isChecked():
                self.select_nodes(self.selected())

        def select_nodes(self, rows):
            nodes = [r["here"]["_node"] for r in rows if r["here"]]
            if nodes:
                S.rt.select(nodes)

        def toggle_power(self, item, col):
            if col == 3:
                gid = item.data(0, Qt.UserRole)
                QtCore.QTimer.singleShot(0, lambda: self.group_action(gid, "mute"))

        def group_menu(self, pos):
            item = self.instances.itemAt(pos)
            if not item:
                return
            gid = item.data(0, Qt.UserRole)
            menu = W.QMenu(self)
            for title, action in [
                ("Unmute" if self.model.groups[gid]["muted"] else "Mute", "mute"),
                ("Select lights", "select"),
                ("Update from rig…", "update"),
                ("Remove instance…", "remove"),
            ]:
                menu.addAction(title).triggered.connect(lambda _, a=action: self.group_action(gid, a))
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.instances.viewport().mapToGlobal(pos))

        def group_action(self, gid, action):
            if self.valid() and gid in self.model.groups:
                self.act(action, [self.model.rows[k] for k in self.model.groups[gid]["items"]])

        def menu(self, pos):
            item = self.list.itemAt(pos)
            if item is None:
                return
            if not item.isSelected():
                self.list.clearSelection()
                item.setSelected(True)
            if not self.valid() or not self.selected():
                return
            rows = self.selected()
            menu = W.QMenu(self)

            def add(label, action, parent=menu):
                parent.addAction(label).triggered.connect(lambda _, a=action: self.act(a, rows))

            add("Select in scene", "select")
            if all(r["here"] for r in rows):
                add("Duplicate as local", "duplicate")
            if any(r["status"] == "Classic" for r in rows):
                if all(r["status"] == "Classic" for r in rows):
                    add("Use in mixer…", "adopt")
                menu.addAction("Manage classic lights…").triggered.connect(lambda: self.advanced(0))
            else:
                if all(r["gid"] and r["here"] for r in rows):
                    add("Update from rig…", "update")
                    sub = menu.addMenu("Restore")
                    for title, group in [
                        ("Position and links", "pose"),
                        ("Intensity", "intensity"),
                        ("Color", "color"),
                        ("Properties", "properties"),
                        ("Layer", "layer"),
                        ("All", "all"),
                    ]:
                        add(title, group, sub)
                    add("Make local", "local")
                if all(not r["here"] for r in rows):
                    add("Restore missing…", "repair")
                if len(rows) == 1 and rows[0]["here"]:
                    add("Change source…", "change")
                add("Remove from shot…", "remove")
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.list.viewport().mapToGlobal(pos))

        def updates(self):
            self.refresh()
            if self.valid():
                self.act("update", list(self.model.rows.values()))

        def act(self, action, rows=None):
            if not self.valid():
                return
            model = self.model
            rows = rows or []

            def execute():
                if action == "select":
                    self.select_nodes(rows)
                    return False
                if action in ("import", "change"):
                    result = choose(self, model, action == "change")
                    if not result or not self.valid():
                        return False
                    name, v, ids, muted = result
                    if action == "import":
                        model.import_lights(name, v, ids, muted)
                        self.scope.setCurrentIndex(0)
                        self.status.setCurrentIndex(0)
                        self.search.clear()
                        self.diff.setChecked(False)
                        self.fold.setChecked(True)
                    else:
                        model.detach(rows, "change", (name, v, ids[0]))
                elif action == "adopt":
                    if (
                        not self.ctx
                        or W.QMessageBox.question(
                            self,
                            "Use in mixer",
                            "Move these lights from Classic to a separate instance? Their current values stay. "
                            "Classic Sync will skip them in this shot. The key shot is unchanged.",
                            W.QMessageBox.Yes | W.QMessageBox.Cancel,
                            W.QMessageBox.Cancel,
                        )
                        != W.QMessageBox.Yes
                        or not self.valid()
                    ):
                        return False
                    model.adopt(rows, self.ctx["shot"])
                elif action == "mute":
                    model.mute(rows[0]["gid"])
                elif action == "duplicate":
                    model.duplicate(rows)
                elif action in ("remove", "local", "repair"):
                    msg = {
                        "remove": "Delete %d lights or missing entries from this shot? Published rigs stay intact.",
                        "local": "Detach %d lights and keep their values?",
                        "repair": "Recreate %d missing lights from the pinned publication?",
                    }
                    if (
                        W.QMessageBox.question(
                            self,
                            "Light Rig",
                            msg[action] % len(rows),
                            W.QMessageBox.Yes | W.QMessageBox.Cancel,
                            W.QMessageBox.Cancel,
                        )
                        != W.QMessageBox.Yes
                        or not self.valid()
                    ):
                        return False
                    if action == "repair":
                        model.repair(rows)
                    else:
                        model.detach(rows, "remove" if action == "remove" else "local")
                elif action == "update":
                    pending = [r for r in rows if r["update"] and r["here"] and not r.get("error")]
                    if not pending:
                        self.sum_lbl.setText("No updates for available linked lights.")
                        return False
                    take = review(self, model, pending)
                    if take is None or not self.valid():
                        return False
                    model.apply(pending, "update", take)
                else:
                    model.apply(rows, action)
                return True

            result = self._run("Light Rig", execute)
            if result is None:
                error = self.sum_lbl.text()
                self.refresh()
                self.sum_lbl.setText(error)
            elif result:
                self.refresh()
                self.sum_lbl.setText("Applied to this scene. Save the .max file to keep changes.")

    return Panel
