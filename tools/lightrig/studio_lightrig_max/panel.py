"""Scene-wide Lights panel. One workspace for scene lights and publication."""

import json
import weakref

try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W
from . import mix, snapshots, render_profiles as P
from .profile_panel import ProfilePanel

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


def layer_icon(state):
    if state == "Published only":
        return QtGui.QIcon()
    pix = QtGui.QPixmap(40, 40)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.transparent)
    painter = QtGui.QPainter(pix)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        color = QtGui.QColor(
            {"Active": "#57d4cf", "Off in scene": "#a2a2a2", "Imported in mix": "#e8bb67"}[state]
        )
        painter.setPen(QtGui.QPen(color, 1.5))
        if state != "Off in scene":
            painter.setBrush(color)
        painter.drawPolygon(
            QtGui.QPolygon([QtCore.QPoint(x, y) for x, y in [(2, 6), (10, 2), (18, 6), (10, 10)]])
        )
        for y in (10, 14):
            painter.drawLine(2, y, 10, y + 4)
            painter.drawLine(10, y + 4, 18, y)
        if state == "Off in scene":
            painter.setPen(QtGui.QPen(QtGui.QColor("#252525"), 4))
            painter.drawLine(2, 18, 18, 2)
            painter.setPen(QtGui.QPen(color, 1.6))
            painter.drawLine(2, 18, 18, 2)
    finally:
        painter.end()
    return QtGui.QIcon(pix)


def setup_state(model, name):
    if name == model.active_name():
        return "Active"
    if name in model.data.get("parked", {}):
        return "Off in scene"
    if any(row["rig"] == name and row["here"] for row in model.managed()):
        return "Imported in mix"
    return "Published only"


def choose_copy(parent, model, rows):
    parked = model.data.get("parked", {})
    names = list(dict.fromkeys([*parked, *(model.S.R.list_rigs(model.root) if model.root else [])]))
    names = [n for n in names if n and not n.startswith("@local") and n != model.active_name()]
    if not names:
        W.QMessageBox.information(parent, "Copy to rig", "No other rigs in this sequence.")
        return
    dlg = W.QDialog(parent)
    dlg.setWindowTitle("Copy to rig")
    box = W.QVBoxLayout(dlg)
    dest = W.QComboBox()
    for name in names:
        dest.addItem(layer_icon(setup_state(model, name)), name, name)
    box.addWidget(W.QLabel("Destination rig"))
    box.addWidget(dest)
    preview = tree(["Selected light", "Copy name"], [260])
    box.addWidget(preview)
    hint = W.QLabel()
    hint.setWordWrap(True)
    box.addWidget(hint)
    ok = buttons(dlg, box, "Copy to rig")
    plan = None

    def update(*_):
        nonlocal plan
        preview.clear()
        ok.setEnabled(False)
        try:
            plan = model.copy_plan(rows, dest.currentData())
            for row, alias in zip(rows, plan[1]):
                item = W.QTreeWidgetItem([row["name"], alias])
                item.setToolTip(1, alias)
                preview.addTopLevelItem(item)
            action = (
                f"Load v{plan[0]:03d} switched off." if plan[0] else "Keep the destination switched off."
            )
            hint.setText(
                action
                + " Add independent local copies. Save the .max to keep them. Publish version to share them."
            )
            ok.setEnabled(True)
        except Exception as exc:
            plan = None
            hint.setText(str(exc))

    dest.currentIndexChanged.connect(update)
    update()
    dlg.resize(590, 370)
    if run_dialog(dlg) and plan:
        return dest.currentData(), plan


def choose(parent, model, change=False):
    rigs = model.S.R.list_rigs(model.root) if model.root else []
    if not rigs:
        raise ValueError("No published rigs. Check Sequence shot in Project.")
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
    class Panel(ProfilePanel, Base, Classic.RenderControls):
        CFG = Classic.CFG

        @staticmethod
        def _scene_path():
            return (Classic._scene_path(), presentation.location(S.rt))

        def _context(self):
            return presentation.custom_context(S.rt) or Classic._context(self)

        def storage(self):
            if presentation.storage_dialog(self, S.rt):
                self.refresh()

        def snapshot_context(self):
            if not self.valid():
                return
            if not self.ctx or not self.ctx.get("projects"):
                self.storage()
            if self.ctx and self.ctx.get("projects") and self.valid():
                return self.ctx

        def save_lighting(self):
            ctx = self.snapshot_context()
            if not ctx:
                return

            def save():
                data = snapshots.capture(S)
                data["settings"]["lightrig_render_source_v4"] = self.render_source.currentData() or ""
                path = snapshots.save(ctx, data)
                self._report([f"Saved {path.name} · {len(data['lights'])} lights", str(path)])
                self.sum_lbl.setToolTip(str(path))

            self._run("Save shot lighting", save)

        def load_lighting(self):
            ctx = self.snapshot_context()
            if not ctx:
                return
            dlg = W.QDialog(self)
            dlg.setWindowTitle("Load shot lighting")
            dlg.setMinimumWidth(460)
            form = W.QFormLayout(dlg)
            shots = W.QComboBox()
            shots.addItems(ctx["shots"])
            shots.setCurrentText(ctx["shot"])
            files = W.QComboBox()
            render = W.QCheckBox("Include render settings, resolution and passes")
            form.addRow("From shot", shots)
            form.addRow("Version", files)
            form.addRow(render)
            note = W.QLabel(
                "Replaces all scene lights, including local and hidden setups.\nA recovery file is saved first. Save the .max to preserve animation curves.\nLoad only trusted studio files."
            )
            form.addRow(note)
            controls = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
            form.addRow(controls)
            ok = controls.button(W.QDialogButtonBox.Ok)
            ok.setText("Review…")
            controls.accepted.connect(dlg.accept)
            controls.rejected.connect(dlg.reject)

            def populate(*_):
                files.clear()
                shot = shots.currentText()
                render.setChecked(shot == ctx["shot"])
                try:
                    for _, path in snapshots.versions(ctx, shot):
                        files.addItem(path.name, str(path))
                    folder = snapshots.directory(ctx, shot)
                    for path in sorted(folder.glob("before_load_*.json"), reverse=True):
                        files.addItem("Recovery · " + path.name, str(path))
                    if not files.count():
                        files.addItem("No saved lighting for this shot")
                    files.setToolTip(str(folder))
                except Exception as e:
                    files.addItem(str(e))
                ok.setEnabled(bool(files.currentData()))

            shots.currentIndexChanged.connect(populate)
            populate()
            if not (dlg.exec if hasattr(dlg, "exec") else dlg.exec_)() or not self.valid():
                return

            def apply():
                with open(files.currentData(), encoding="utf8") as f:
                    data = json.load(f)
                include = render.isChecked()
                snapshots.check(S, data, include)
                snapshots.replaceable(S)
                warnings = snapshots.warnings(data, self.root, S)
                count = len(S.all_light_nodes())
                message = (
                    f"{files.currentText()}\nReplace {count} scene lights with {len(data['lights'])} saved lights?\n"
                    + (
                        "Render settings and saved passes will be applied."
                        if include
                        else "Keep current render settings."
                    )
                )
                if warnings:
                    message += "\n\n" + "\n".join(warnings[:4])
                if (
                    W.QMessageBox.question(
                        self,
                        "Load shot lighting",
                        message,
                        W.QMessageBox.Yes | W.QMessageBox.Cancel,
                        W.QMessageBox.Cancel,
                    )
                    != W.QMessageBox.Yes
                    or not self.valid()
                ):
                    return
                recovery = snapshots.capture(S)
                recovery["settings"]["lightrig_render_source_v4"] = self.render_source.currentData() or ""
                backup = snapshots.save(ctx, recovery, backup=True)
                print("[Light Rig] Recovery", backup)
                log = warnings + snapshots.restore(S, data, include)
                if include:
                    self._ctx_path = None
                self.refresh()
                issues = [m for m in log if m.strip().startswith("!")]
                self._report(["Loaded " + files.currentText() + ". Save the .max to keep it."] + log)
                if issues:
                    W.QMessageBox.warning(
                        self,
                        "Lighting loaded with warnings",
                        "\n".join(issues[:8]) + "\nSee F11 for details.",
                    )

            self._run("Load shot lighting", apply)

        def _collect_data(self, rig):
            for light in rig.get("lights", []):
                light["layer"] = mix.rig_layer(rig["name"])
            return Classic._collect_data(self, rig)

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
            self._callback = None
            self._dirty = set()
            self._watched = {}
            self._timer = QtCore.QTimer(self)
            self._timer.setSingleShot(True)
            self._timer.setInterval(70)
            self._timer.timeout.connect(self.flush_edits)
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
            self.RR = S.RR
            self.mode, self.pinned, self.rig, self.rrows = "shot", None, None, []
            self.btn_prev = W.QPushButton("Preview")
            self.btn_final = W.QPushButton("Final")
            for button in (self.btn_prev, self.btn_final):
                button.setObjectName("seg")
                button.setCheckable(True)
            self.btn_prev.clicked.connect(lambda: self.valid() and self._set_quality("preview"))
            self.btn_final.clicked.connect(lambda: self.valid() and self._set_quality("final"))
            self.chk_pv_passes = W.QCheckBox("Passes in Preview")
            self.chk_pv_passes.toggled.connect(lambda on: self.valid() and self._pv_passes_toggled(on))
            self.mb_button = W.QPushButton("Motion Blur —")
            self.mb_button.setObjectName("seg")
            self.mb_button.setCheckable(True)
            self.mb_button.clicked.connect(self.toggle_mb)
            line(head, self.shot, None, self.btn_prev, self.btn_final, self.chk_pv_passes, self.mb_button)
            self.quality_lbl = self._hint("")
            head.addWidget(self.quality_lbl)
            self.tabs = W.QTabWidget()
            self.tabs.setStyleSheet("""
                QTabBar::tab { background: transparent; color: #aaaaaa; padding: 6px 15px;
                                border-bottom: 2px solid transparent; }
                QTabBar::tab:selected { color: #ffffff; border-bottom-color: #4ec9c9; }
                QTabBar::tab:hover { color: #eeeeee; background: #363636; }
            """)
            self.tabs.setDocumentMode(True)
            self.tabs.tabBar().setDrawBase(False)
            self.card().addWidget(self.tabs, 1)
            lights = W.QWidget()
            self.tabs.addTab(lights, "Lights")
            body = W.QVBoxLayout(lights)
            body.setContentsMargins(0, 8, 0, 0)

            class RigChoice(W.QComboBox):
                def wheelEvent(self, event):
                    event.ignore()

            self.rigs = RigChoice()
            self.rigs.setToolTip(
                "Teal: active  •  Gray: off in scene  •  Gold: imported in mix  •  No icon: published only. Right-click for rig actions."
            )
            self.rigs.activated.connect(self.activate)
            self.rigs.setContextMenuPolicy(Qt.CustomContextMenu)
            self.rigs.customContextMenuRequested.connect(self.rig_menu)
            top = W.QHBoxLayout()
            top.addWidget(self.label("Rig", "field_lbl"))
            self.rigs.setMinimumWidth(135)
            self.rigs.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Fixed)
            top.addWidget(self.rigs, 2)
            top.addWidget(self.label("Version", "field_lbl"))
            self.versions = RigChoice()
            self.versions.setSizeAdjustPolicy(W.QComboBox.AdjustToContents)
            self.versions.ensurePolished()
            self.versions.setMinimumWidth(
                max(200, self.versions.fontMetrics().horizontalAdvance("v0000  (latest, pinned)") + 48)
            )
            self.versions.setToolTip(
                "Replace the active rig with this version. Local edits on that instance will be reset."
            )
            self.versions.activated.connect(self.switch_version)
            top.addWidget(self.versions, 1)
            self.available = self.label("", "hint")
            self.available.setStyleSheet("color:#efb75a;font-weight:bold")
            self.available.setToolTip("Check updates to review the newer rig before applying changes.")
            top.addWidget(self.available)
            top.addWidget(self.flat_button("Publish version…", lambda: self.publish()))
            top.addWidget(self.flat_button("Save as new rig…", self.save_new))
            body.addLayout(top)
            self.inbox_box = W.QWidget()
            inbox = W.QHBoxLayout(self.inbox_box)
            self.inbox_lbl = self.label("", "hint")
            self.inbox_lbl.setWordWrap(True)
            inbox.addWidget(self.inbox_lbl, 1)
            inbox.addWidget(self.flat_button("Import", self.receive))
            inbox.addWidget(self.flat_button("Dismiss", self._inbox_dismiss))
            body.addWidget(self.inbox_box)
            self.fold = W.QPushButton("Instances")
            self.fold.setCheckable(True)
            self.fold.setObjectName("seg")
            self.btn_restore = self.flat_button("Restore rig", lambda: self.rig_action())
            self.btn_clear = self.flat_button("Clear rig from scene…", lambda: self.rig_action(True))
            line(
                body,
                self.main_button("+ Import rig…", lambda: self.act("import")),
                self.flat_button("Check updates…", self.updates),
                self.btn_restore,
                self.btn_clear,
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
                ["All status", "Overrides", "Updates", "Missing", "Local", "Unavailable", "Linked"]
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
            self.select = W.QCheckBox("Sync selection")
            self.select.setToolTip("Match selection between the viewport and visible lights in the list.")
            self.select.setChecked(self.cfg.get("select", True))
            self.select.toggled.connect(self.follow_selection)
            self.list.itemSelectionChanged.connect(self.selection)
            self.summary = self.label("", "hint")
            line(body, self.summary, None, self.select)
            self.sum_lbl = self.label("", "result")
            self.sum_lbl.setWordWrap(True)
            self.foot.addWidget(self.sum_lbl, 1)
            save = self.flat_button("Save shot lighting", self.save_lighting)
            save.setToolTip(
                "Save evaluated light values, rigs and render settings in a new version. Animation curves stay in the .max."
            )
            self.foot.addWidget(save)
            self.foot.addWidget(self.flat_button("Load shot lighting…", self.load_lighting))
            self.foot.addWidget(self.flat_button("Refresh", self.refresh))
            self.foot.addWidget(self.flat_button("Close", self.close))
            self._build_pages()
            self.setMinimumSize(670, 450)
            presentation.fit(self, 920, self.cfg.get("mix_size"))
            self.refresh()

        def showEvent(self, event):
            super().showEvent(event)
            if hasattr(self, "tabs"):
                self.watch()

        def hideEvent(self, event):
            self.stop_watch()
            super().hideEvent(event)

        def stop_watch(self):
            cb = getattr(self, "_callback", None)
            if cb is not None:
                try:
                    cb.enabled = False
                except Exception:
                    pass
            self._callback = None
            if hasattr(self, "_timer"):
                self._timer.stop()
                self._dirty.clear()

        def watch(self):
            if self._callback is not None or not self.isVisible() or self.tabs.currentIndex() != 0:
                return
            if not hasattr(S.rt, "NodeEventCallback"):
                return
            ref = weakref.ref(self)

            def selection_changed(event, handles):
                panel = ref()
                if panel is not None and panel._callback is not None:
                    panel.follow_selection()

            def changed(event, handles):
                panel = ref()
                if panel is None or panel._callback is None or panel._busy:
                    return
                try:
                    for h in handles:
                        panel._dirty.update(panel._watched.get(int(h), ()))
                    if panel._dirty:
                        panel._timer.start()
                except Exception as exc:
                    print("[Light Rig] Edit notification:", exc)

            try:
                self._callback = S.rt.NodeEventCallback(
                    mouseUp=True,
                    delay=180,
                    selectionChanged=selection_changed,
                    controllerOtherEvent=changed,
                    controllerStructured=changed,
                    modelOtherEvent=changed,
                    geometryChanged=changed,
                    linkChanged=changed,
                    layerChanged=changed,
                    propertiesOtherEvent=changed,
                )
                self.follow_selection()
            except Exception as exc:
                print("[Light Rig] Automatic override detection unavailable. Use Refresh.", exc)

        def index_edits(self):
            self._dirty.clear()
            self._watched = {}
            if not hasattr(S.rt, "getHandleByAnim"):
                return
            for row in self.model.managed():
                if not row["here"] or not row.get("source"):
                    continue
                node = row["here"]["_node"]
                for obj in (node, S._get(node, "target")):
                    if not S._undef(obj):
                        self._watched.setdefault(int(S.rt.getHandleByAnim(obj)), set()).add(row["uid"])

        def flush_edits(self):
            if self._busy or not self.model or not self.isVisible() or self.tabs.currentIndex() != 0:
                return
            if self._scene_path() != self._ctx_path:
                return
            if W.QApplication.activePopupWidget() or W.QApplication.mouseButtons() != Qt.NoButton:
                self._timer.start()
                return
            ids, self._dirty = self._dirty, set()
            changed = False
            for uid in ids:
                try:
                    row = self.model.rows[uid]
                    node = self.model.check_identity(row)
                    here = S.read_light(node)
                    here["_node"] = node
                    row.update(here=here, name=here["name"])
                    self.model.live[mix.handle(S, node)] = here
                    source = row["source"]
                    expected = self.model.expected(row, source)
                    keys = S.placement_keys(source, self.model.logical(row), expected)
                    row.update(keys=keys)
                    row.pop("error", None)
                    if row["gid"]:
                        row["status"] = "Override" if keys else "OK"
                    item = self._items[uid]
                    item.setText(0, row["name"])
                    self.paint_status(item, row)
                    changed = True
                except Exception as exc:
                    self.sum_lbl.setText(f"Use Refresh to check changed links. {exc}")
            if changed:
                self.filter()

        def version_choices(self):
            box = self.versions
            box.clear()
            m = self.model
            name = m.active_name()
            if name and self.cb_rig.findText(name) >= 0:
                versions = self.R.list_versions(self.root, name)
                pinned = {int(r["version"]) for r in m.primary()[1] if str(r["version"]).isdigit()}
                for v, _ in reversed(versions):
                    tags = ["latest"] if v == versions[-1][0] else []
                    if pinned == {v}:
                        tags.append("pinned")
                    suffix = f"  ({', '.join(tags)})" if tags else ""
                    box.addItem(f"v{v:03d}" + suffix, v)
                if pinned:
                    idx = box.findData(next(iter(pinned))) if len(pinned) == 1 else -1
                    if idx < 0:
                        box.insertItem(0, "Mixed" if len(pinned) > 1 else "Unavailable", None)
                        idx = 0
                    box.setCurrentIndex(idx)
            if not box.count():
                box.addItem("—", None)
            box.setEnabled(box.count() > 1)
            current = box.currentData()
            latest = box.itemData(0)
            self.available.setText(
                f"v{latest:03d} available" if current and latest and latest > current else ""
            )
            self.available.setVisible(bool(self.available.text()))

        def switch_version(self, index):
            if index < 0 or not self.valid():
                return
            version = self.versions.itemData(index)
            if not version or {r["version"] for r in self.model.primary()[1]} == {version}:
                return
            name = self.model.active_name()

            def go():
                fresh = mix.SceneMix(S, self.root)
                if fresh.data != self.model.data or fresh.active_name() != name:
                    raise ValueError("Lighting changed. Refresh before switching versions.")
                fresh.replace_version(version)
                return True

            ok = self._run("Switch version", go)
            msg = self.sum_lbl.text()
            self.refresh()
            self.sum_lbl.setText(f"Loaded {name} v{version:03d}. Save the scene to keep it." if ok else msg)

        def closeEvent(self, event):
            self.stop_watch()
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
                self.motion_state()
                if self._scene_path() != self._ctx_path:
                    self.refresh()
                elif (
                    self._callback is None
                    and self.tabs.currentIndex() == 0
                    and not W.QApplication.activePopupWidget()
                ):
                    self.refresh_lights()
                elif (
                    self.model and self.tabs.currentIndex() == 0 and not W.QApplication.activePopupWidget()
                ):
                    try:
                        self.version_choices()
                    except OSError as exc:
                        self.sum_lbl.setText(str(exc))

                elif (self.model and self.tabs.currentIndex() == 1 and not self.rtree.selectedItems()
                      and not W.QApplication.activePopupWidget() and not W.QApplication.activeModalWidget()):
                    # Compare on return from Render Setup without interrupting partial selections.
                    self._load_sources(self.render_source.currentData())

        def _build_project_page(self, layout):
            page = W.QWidget()
            stack = W.QVBoxLayout(page)
            stack.setContentsMargins(4, 6, 4, 6)
            stack.setSpacing(12)
            layout.addWidget(presentation.scroll(page))
            self.fields = {}

            def section(title):
                frame = W.QFrame()
                frame.setObjectName("projectSection")
                frame.setStyleSheet(
                    "QFrame#projectSection QLabel {background:transparent;} QFrame#projectSection {background:#282828;border:1px solid #414141;border-radius:5px;}"
                )
                grid = W.QGridLayout(frame)
                grid.setContentsMargins(14, 12, 14, 14)
                grid.setVerticalSpacing(10)
                grid.setHorizontalSpacing(18)
                grid.setColumnStretch(1, 1)
                cap = self.label(title, "value")
                cap.setStyleSheet("color:#eee;font-weight:bold;font-size:11pt;")
                grid.addWidget(cap, 0, 0, 1, 2)
                stack.addWidget(frame)
                return grid

            def field(grid, index, name, action=None):
                key = self.label(name, "field_lbl")
                key.setMinimumWidth(130)
                grid.addWidget(key, index, 0)
                value = self.label("", "value")
                value.setWordWrap(True)
                value.setTextFormat(Qt.PlainText)
                value.setMinimumWidth(1)
                value.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.fields[name] = value
                grid.addWidget(value, index, 1, 1, 1 if action else 2)
                if action:
                    grid.addWidget(action, index, 2)

            render = section("Render settings")
            self.project_name = self.label("", "hint")
            render.addWidget(self.project_name, 0, 2, Qt.AlignRight)
            field(
                render,
                1,
                "Plate",
                self.flat_button(
                    "Set standard…",
                    self._make_standard,
                    "Set the plate, Final and Preview sizes, and standard passes.",
                ),
            )
            field(render, 2, "Final", self.flat_button("Use scene as Final…", self._make_final))
            field(render, 3, "Preview", self.flat_button("Use scene as Preview…", self._make_preview))
            field(render, 4, "Standard passes")
            self.proj_file_lbl = self._hint("")
            render.addWidget(self.proj_file_lbl, 5, 0, 1, 3)
            locations = section("Storage")
            self.storage_btn = self.flat_button("Settings…", self.storage)
            self.storage_btn.setToolTip(
                "Choose automatic pipeline detection or a custom folder for Light Rig and Lookdev Rig."
            )
            locations.addWidget(self.storage_btn, 0, 2, Qt.AlignRight)
            self.change_folder = self.flat_button("Change…", self.choose_library)
            self.change_folder.setToolTip("Choose where all shots in this sequence find published rigs.")
            field(locations, 1, "Published rigs", self.change_folder)
            field(locations, 2, "Shot lighting")
            self.folder_hint = self._hint("")
            locations.addWidget(self.folder_hint, 3, 0, 1, 3)
            self.cb_seq = W.QComboBox(self)
            self.cb_seq.hide()
            stack.addStretch()

        def choose_library(self):
            if not self.valid() or not self.ctx or self.ctx.get("custom"):
                return
            names = [self.cb_seq.itemText(i) for i in range(self.cb_seq.count())]
            name, ok = W.QInputDialog.getItem(
                self,
                "Published rigs · Shared folder",
                "Which shot should store the published rigs for this sequence?",
                names,
                max(0, self.cb_seq.currentIndex()),
                False,
            )
            if ok and self.valid():
                self._seq_picked(names.index(name))

        def _project_summary(self, plate, fr, pr, osc):
            ctx = self.ctx or {}
            project = self.project or {}
            pv = project.get("preview") or {}
            self.project_name.setText(ctx.get("project", ""))

            def size(res):
                return f"{res[0]} × {res[1]}" if res else "Not configured"

            def profile(res, spec):
                return size(res) + ("   ·   " + self.RR.describe_size(spec) if res else "")

            self.fields["Plate"].setText(
                size(plate) + (f"   ·   Pixel aspect {plate[2]:g}" if plate and len(plate) > 2 else "")
            )
            self.fields["Final"].setText(profile(fr, project.get("final")))
            self.fields["Preview"].setText(profile(pr, pv.get("size")))
            self.fields["Preview"].setToolTip(
                "\n".join(f"{k} = {self._short(v)}" for k, v in (pv.get("renderer") or {}).items())
            )
            passes = [p["name"] for p in project.get("passes") or []]
            self.fields["Standard passes"].setText(", ".join(passes) or "None")
            saved = project.get("saved")
            self.proj_file_lbl.setText(
                (
                    f"Saved {str(saved).replace('T', ' ')[:16]} by {project.get('user', '?')}"
                    if saved
                    else "Set the project standard to share render settings across shots."
                )
                + (f"   ·   Overscan on {osc}" if osc else "")
            )
            self.proj_file_lbl.setToolTip(
                self.RR.project_file(ctx["project_dir"]) if ctx.get("project_dir") else ""
            )
            custom = ctx.get("custom")
            self.change_folder.setVisible(bool(ctx.get("shots")) and not custom)
            library = self.fields["Published rigs"]
            shot = self.fields["Shot lighting"]
            library.setText(
                (
                    "Rigs   ·   Custom folder"
                    if custom
                    else (ctx.get("master") or "Choose a storage location")
                    + "   ·   Shared across the sequence"
                )
                if ctx
                else "Choose a folder in Settings"
            )
            library.setToolTip(self.root or "")
            shot.setText(ctx["shot"] + "   ·   Saved lighting versions" if ctx else "No shot selected")
            shot.setToolTip(
                str(snapshots.directory(ctx, ctx["shot"]))
                if ctx.get("projects") and ctx["shot"] in ctx.get("shots", [])
                else ""
            )
            self.folder_hint.setText(
                ("Custom folder   ·   " + ctx["project_dir"])
                if custom
                else "Changing the shared folder copies published rigs. Shot lighting stays with each shot."
                if ctx
                else "Use Settings to select a custom folder outside the studio pipeline."
            )
            self.folder_hint.setMinimumWidth(1)

        def _build_pages(self):
            self._build_render_tabs()
            self.rtree.setStyleSheet(self.list.styleSheet())
            row = W.QHBoxLayout()
            row.addWidget(self.label("Render source", "field_lbl"))
            self.render_source = W.QComboBox()
            row.addWidget(self.render_source, 1)
            self.render_source.currentIndexChanged.connect(self._source_changed)
            row.addWidget(self.flat_button("Revert selected…", lambda: self._apply_render(True)))
            self.sync_render_button = self.main_button("Sync render…", lambda: self._apply_render(False))
            self._normal_sync_style = self.sync_render_button.styleSheet()
            row.addWidget(self.sync_render_button)
            self.tabs.widget(1).layout().insertLayout(0, row)
            self.build_profiles()
            self.tabs.currentChanged.connect(self._page_changed)

        def _mark_render_sync(self, pending):
            button = self.sync_render_button
            button.setText("●  Sync render…" if pending else "Sync render…")
            button.setToolTip("Render settings differ. Sync keeps shot overrides." if pending else
                              "Sync settings from the project and selected rig.")
            button.setStyleSheet("""
                QPushButton { background:#ffb454; color:#251808; border:1px solid #ffd291;
                              border-radius:3px; font-weight:700; padding:4px 12px; }
                QPushButton:hover { background:#ffcc85; }
                QPushButton:pressed { background:#dd9438; }
            """ if pending else self._normal_sync_style)

        def _refresh_render(self):
            if not self.source_error:
                try:
                    self.show_profiles()
                    Classic.RenderControls._refresh_render(self)
                except Exception as exc:
                    self.rsum_lbl.setText(str(exc))
                    self.rtree.clear()
                    self.rrows=[]
                    self._mark_render_sync(0)

        def _page_changed(self, index):
            if index == 0:
                self.refresh_lights()
                self.watch()
            else:
                self.stop_watch()
            if self.valid():
                self._show_quality()
                if index == 1:
                    self._load_sources(self.render_source.currentData())

        def _load_sources(self, previous):
            box = self.render_source
            box.blockSignals(True)
            box.clear()
            box.addItem("Project only", "")
            self.sources = {}
            for number, (gid, g) in enumerate(self.model.groups.items(), 1):
                for v in sorted({r["version"] for r in g["items"].values()}, reverse=True):
                    key = f"{gid}/{v}"
                    self.sources[key] = (g["name"], v, gid)
                    box.addItem(f"{g['name']}  ·  #{number}  ·  v{v:03d}", key)
            if self.root:
                for i in range(self.cb_rig.count()):
                    name = self.cb_rig.itemText(i)
                    for v, _ in reversed(self.R.list_versions(self.root, name)):
                        key = f"published/{name}/{v}"
                        self.sources[key] = (name, v, None)
                        box.addItem(f"{name}  ·  v{v:03d}  ·  Published", key)
            saved = previous if previous is not None else S._file_prop("lightrig_render_source_v4", "")
            try:
                self.add_profiles(box)
                if previous is None and P.state(S)["pins"] and not saved:
                    saved="current"
            except (ValueError,OSError) as exc:
                self.sum_lbl.setText("Cannot list render profiles: "+str(exc))
            box.setCurrentIndex(max(0, box.findData(saved)))
            box.blockSignals(False)
            self._source_changed()

        def _source_changed(self, *_):
            self.rig = None
            self.source_error = None
            self.rtree.clear()
            self.rrows = []
            self._show_quality()
            try:
                self.profile_choices()
            except Exception as exc:
                self.source_error = str(exc)
                self.rsum_lbl.setText(self.source_error)
                return
            source = self.sources.get(self.render_source.currentData())
            if source:
                name, v, gid = source
                try:
                    rig = self.R.load_rig(self.R.version_path(self.root, name, v))
                    if gid:
                        members = self.model.groups[gid]["items"]
                        mapping = {
                            rec["source"]: uid
                            for uid, rec in members.items()
                            if self.model.rows[uid]["here"]
                        }
                        for entry in (rig.get("render") or {}).get("passes", []):
                            for value in (entry.get("props") or {}).values():
                                if isinstance(value, dict) and "light_ids" in value:
                                    value["light_ids"] = [
                                        mapping[k] for k in value["light_ids"] if k in mapping
                                    ]
                    self.rig = rig
                except Exception as exc:
                    self._mark_render_sync(0)
                    self.source_error = str(exc)
                    self.rsum_lbl.setText(self.source_error)
                    return
            if self.tabs.currentIndex() == 1:
                self._refresh_render()

        def _save_shot(self):
            # The scene already stores quality and override flags. Do not rewrite
            # any classic rig's shot setup when working with a mix.
            if self.ctx and not self.source_error:
                S._set_file_prop("lightrig_render_source_v4", self.render_source.currentData() or "")

        def _apply_render(self, revert):
            if not self.valid() or self.source_error:
                return
            keys = self._render_keys_selected()
            if (revert or self.rtree.selectedItems()) and not keys:
                W.QMessageBox.information(self, "Render", "Select individual settings or passes first.")
                return
            if self.managed():
                if self._quality() not in self.profile_refs:
                    self.sum_lbl.setText("No published version for this quality.")
                    return
                return self.sync_profile(self._quality(), keys=keys or None, revert=revert)
            if revert:
                if (
                    W.QMessageBox.question(
                        self,
                        "Revert render",
                        "Reset the selected render overrides?",
                        W.QMessageBox.Ok | W.QMessageBox.Cancel,
                        W.QMessageBox.Cancel,
                    )
                    != W.QMessageBox.Ok
                ):
                    return
            elif not self._confirm_render(keys or None):
                return
            if not self.valid():
                return
            out = self._sync_render(keys=keys or None, revert=revert)
            if out:
                self._save_shot()
                self._report(out[2] or ["Render settings synced"])
            self._refresh_render()

        def _render_menu(self, pos):
            keys = self._render_keys_selected()
            if not keys:
                return
            menu = W.QMenu(self)
            publishable = [k for k in keys if k != self.RR.RES]
            if publishable and not self.managed():
                menu.addAction("Publish settings to rig…").triggered.connect(
                    lambda: self.publish(keys=publishable)
                )
            menu.addAction("Keep as this shot's").triggered.connect(self._keep_render)
            menu.addAction("Revert selected…").triggered.connect(lambda: self._apply_render(True))
            scene = self.RR.flat(S.read_render())
            passes = [
                key
                for key in keys
                if key.startswith(self.RR.PP) and key in scene and not self.RR.is_light_pass(scene[key])
            ]
            if passes:
                menu.addAction("Add to project standard…").triggered.connect(
                    lambda: self._add_to_standard(passes)
                )
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.rtree.viewport().mapToGlobal(pos))

        _save_cfg = Classic._save_cfg
        _versions = Classic._versions
        _key_label = staticmethod(Classic._key_label)
        _shot_path = Classic._shot_path
        _seq_picked = Classic._seq_picked
        _set_sequence_shot = Classic._set_sequence_shot
        _show_inbox = Classic._show_inbox
        _inbox_dismiss = Classic._inbox_dismiss
        _copy_to = Classic._copy_to

        def receive(self):
            if self.valid():
                Classic._inbox_import(self)
                self.refresh()

        def _refresh_diff(self):
            self.refresh()

        def load_choices(self):
            m = self.model
            active = m.active_name()
            self.rigs.clear()
            names = [self.cb_rig.itemText(i) for i in range(self.cb_rig.count())]
            for name in dict.fromkeys([active, *m.data.get("parked", {}), *names]):
                state = setup_state(m, name)
                self.rigs.addItem(
                    layer_icon(state),
                    "Local lights" + str(name.count("_") or "")
                    if name.startswith("@local")
                    else name or "Scene mix",
                    name,
                )
                self.rigs.setItemData(self.rigs.count() - 1, state, Qt.ToolTipRole)
            self.rigs.setCurrentIndex(0)
            self.version_choices()
            self.cb_rig.setCurrentIndex(self.cb_rig.findText(active) if active else -1)
            self.rigs.setEnabled(bool(names or m.data.get("parked")))
            self.cb_seq.clear()
            ctx = self.ctx or {}
            for shot in ctx.get("shots", []):
                self.cb_seq.addItem(shot, shot)
            if ctx.get("shots"):
                self.cb_seq.addItem("+ Create storage shot…", "new:")
            self.cb_seq.setCurrentIndex(self.cb_seq.findData(ctx.get("master") or ""))
            self._show_inbox()

        def activate(self, index):
            if not self.valid() or index < 0:
                return
            name = self.rigs.itemData(index)
            if name == self.model.active_name():
                return
            # Keep showing the real active rig until the transaction succeeds.
            self.rigs.setCurrentIndex(self.rigs.findData(self.model.active_name()))

            def go():
                fresh = mix.SceneMix(S, self.root)
                if fresh.data != self.model.data:
                    raise ValueError("Scene changed. Refresh before switching.")
                fresh.activate(name)
                return True

            render_choice = self.sources.get(self.render_source.currentData())
            ok = self._run("Switch rig", go)
            msg = self.sum_lbl.text()
            self.search.clear()
            self.scope.setCurrentIndex(0)
            self.status.setCurrentIndex(0)
            self.diff.setChecked(False)
            self.refresh()
            if ok and render_choice and self.model and not self.render_source.currentData():
                i = self.render_source.findData("published/%s/%s" % render_choice[:2])
                if i >= 0:
                    self.render_source.setCurrentIndex(i)
            if self.model:
                self.sum_lbl.setText(
                    "Switched lighting. Save the .max to keep the active rig." if ok else msg
                )

        def destination(self, title, preferred=""):
            names = [self.cb_rig.itemText(i) for i in range(self.cb_rig.count())]
            if not names:
                W.QMessageBox.information(
                    self, title, "No published rigs. Choose a sequence shot in Project or save a new rig."
                )
                return
            if preferred in names:
                return preferred
            result, ok = W.QInputDialog.getItem(self, title, "Destination rig", names, 0, False)
            if ok and self.valid():
                return result

        def rig_menu(self, pos):
            if not self.valid():
                return
            menu = W.QMenu(self)
            for title, key in [
                ("Open rig folder", "_open_folder"),
                ("Relink scene lights…", "_relink"),
                ("Clean sync…", "_clean_sync"),
                ("Clean up names and layers…", "_cleanup"),
                ("Delete published rig…", "_delete_rig"),
            ]:
                menu.addAction(title).triggered.connect(lambda _, k=key: self.manage(k))
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.rigs.mapToGlobal(pos))

        def manage(self, key):
            if not self.valid():
                return
            name = self.destination("Choose rig", self.model.active_name() if key != "_relink" else "")
            if not name:
                return
            self.cb_rig.setCurrentText(name)

            def go():
                if key == "_clean_sync" and (self.model.groups or self.model.data.get("parked")):
                    raise ValueError(
                        "Clean sync needs an empty scene. Use Restore missing for existing instances."
                    )
                version, path = self._versions()[-1]
                self.rig = self.R.load_rig(path)
                self.cb_ver = W.QComboBox()
                self.cb_ver.addItem(str(version), version)
                getattr(Classic, key)(self)
                return True

            self._run("Rig", go)
            msg = self.sum_lbl.text()
            self.refresh()
            self.sum_lbl.setText(msg)

        def publish(self, rows=None, keys=None):
            if not self.valid() or not self.ctx:
                return
            full = rows is None and keys is None
            if full:
                self.refresh()
                if not self.valid():
                    return
            model = self.model
            rows = list(model.rows.values()) if full else rows or []
            sources = {r["rig"] for r in rows if r["gid"] or r["status"] == "Classic"}
            preferred = model.active_name() if full else next(iter(sources)) if len(sources) == 1 else ""
            if keys and self.rig:
                preferred = self.rig["name"]
            name = self.destination("Publish version", preferred)
            if not name:
                return

            def go():
                render = None
                if keys:
                    base = self.R.load_rig(self.R.latest(self.root, name)[1])
                    sc = self._as_final(lambda: self.RR.flat(S.read_render()))
                    render = self.RR.look_with(base.get("render"), sc, keys)
                elif full and not P.state(S)["pins"]:
                    render = self._as_final(
                        lambda: self.RR.rig_render_from_scene(S.read_render(), self.project)
                    )
                new, mapping = model.publication(name, rows, self.ctx["shot"], render, full)
                summary = (
                    ("Replace the published light list" if render is None else "Replace the published light list and render settings with the active scene")
                    if full
                    else "Update selected entries only"
                )
                removed = (
                    [
                        d["name"]
                        for d in model.library(name, new["version"]).values()
                        if d["id"] not in mapping.values()
                    ]
                    if full
                    else []
                )
                if removed:
                    summary += "\nRemoved from this version: " + ", ".join(removed)
                if (
                    W.QMessageBox.question(
                        self,
                        "Publish version",
                        f"{name}   →   v{new['version'] + 1:03d}\n{summary}\n{len(rows)} lights · {len(keys or [])} selected settings\nEarlier versions stay available.",
                        W.QMessageBox.Yes | W.QMessageBox.Cancel,
                        W.QMessageBox.Cancel,
                    )
                    != W.QMessageBox.Yes
                    or not self.valid()
                ):
                    return
                new, log = self._collect_data(new)
                version, _ = model.commit_publication(new, mapping)
                self.refresh()
                self._report([f"Published {name} v{version:03d}. Save the scene to keep the links."] + log)

            self._run("Publish", go)

        def _rig_changed(self, name):
            self.refresh()

        def _report(self, log):
            self.sum_lbl.setText(log[0])
            for msg in log[1:]:
                print("[Light Rig]", msg)

        def track_saved(self, target):
            rows = [r for r in self.model.rows.values() if r["status"] == "Classic" and r["rig"] == target]
            if not rows:
                return True
            ok = self._run("Rig saved. Track lights", lambda: self.model.adopt(rows, self.ctx["shot"]))
            self.refresh()
            if not ok:
                self.sum_lbl.setText(
                    "Rig published. Select the linked lights and use Track in Lights to enable updates."
                )
            return bool(ok)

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
            previous = (
                self.render_source.currentData()
                if self._scene_path() == getattr(self, "_ctx_path", None)
                else None
            )
            self._ctx_path = self._scene_path()
            self.model = None
            self.ctx = self.root = None
            self.list.clear()
            self.instances.clear()
            self.sum_lbl.clear()
            try:
                self.ctx = self._context()
                self.root = (self.ctx or {}).get("root")
                self.project = S.RR.load_project((self.ctx or {}).get("project_dir"))
                self.shot.setText(
                    (self.ctx or {}).get("shot") or "Outside pipeline · Project → Storage → Settings"
                )

                self.cb_rig.clear()
                if self.root:
                    self.cb_rig.addItems(self.R.list_rigs(self.root))
                self.model = mix.SceneMix(S, self.root)
                self.load_choices()
                self.draw()
                self._load_sources(previous)
            except Exception as e:
                self.model = None
                self.sum_lbl.setText(str(e))

        def draw(self):
            m = self.model
            version = self.versions.currentData()
            self.btn_restore.setEnabled(
                bool(version and m.active_name() and self.cb_rig.findText(m.active_name()) >= 0)
            )
            self.btn_restore.setToolTip(
                f"Reset the active instance to published v{version:03d}."
                if version
                else "Choose one published version to restore."
            )
            self.btn_clear.setEnabled(bool(m.managed()))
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
            self._items = {}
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
                if r["update"]:
                    version += " ↑"
                item = W.QTreeWidgetItem([r["name"], label, version, "", ""])
                self._items[uid] = item
                item.setData(0, Qt.UserRole, uid)
                item.setToolTip(1, label)
                self.paint_status(item, r)
                self.list.addTopLevelItem(item)
            self.index_edits()
            self.scope.setCurrentIndex(max(0, self.scope.findData(prev)))
            self.scope.blockSignals(False)
            self.filter()
            self.sum_lbl.setText("Right-click Rig for maintenance or a light for actions.")
            if m.orphaned:
                self.sum_lbl.setText(
                    "Check %d lights with missing instance metadata. They are shown as Local."
                    % len(m.orphaned)
                )

        def paint_status(self, item, r):
            m = self.model
            status = r["status"]
            if status == "Classic":
                status = "Unavailable" if r.get("error") else "Override" if r["keys"] else "OK"
            if r["gid"] and m.groups[r["gid"]]["muted"]:
                status += " · Off"
            details = r.get("error") or ", ".join(r["keys"])
            item.setText(3, status)
            item.setText(4, details)
            item.setToolTip(4, details)
            col = {
                "OK": "#82c693",
                "Override": "#59d3d4",
                "Missing": "#f28378",
                "Unavailable": "#edb765",
            }.get(r["status"], "#b4b4b4")
            if r["status"] == "Classic":
                col = {"OK": "#82c693", "Override": "#59d3d4", "Unavailable": "#edb765"}.get(
                    status.rstrip(" ↑"), col
                )
            item.setForeground(3, QtGui.QColor(col))

        def filter(self, *_):
            blocked = self.list.blockSignals(True)
            try:
                self._filter_rows()
            finally:
                self.list.blockSignals(blocked)
            if not blocked:
                self.follow_selection()

        def _filter_rows(self):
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
                    r["status"] == "Unavailable" or bool(r.get("error")),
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
                        or r.get("error")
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

        def follow_selection(self, *_):
            if (
                not self.model
                or self._busy
                or not self.select.isChecked()
                or not self.isVisible()
                or self.tabs.currentIndex() != 0
            ):
                return
            # Compare live node handles, including locals with duplicate names.
            # Never send the filtered subset back to Max (mixed geometry/light picks).
            blocked = self.list.blockSignals(True)
            try:
                selected = {int(n.handle) for n in getattr(S.rt, "selection", ())}
                first = None
                for uid, item in self._items.items():
                    here = self.model.rows[uid]["here"]
                    match = bool(here and not item.isHidden() and int(here["_node"].handle) in selected)
                    if match and first is None:
                        first = item
                    if item.isSelected() != match:
                        item.setSelected(match)
                if first is not None:
                    self.list.scrollToItem(first)
            except Exception as exc:
                print("[Light Rig] Viewport selection:", exc)
            finally:
                self.list.blockSignals(blocked)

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
            self.refresh_lights()
            if not self.model or not self.selected():
                return
            rows = self.selected()
            menu = W.QMenu(self)

            def add(label, action, parent=menu):
                parent.addAction(label).triggered.connect(lambda _, a=action: self.act(a, rows))

            add("Select in scene", "select")
            if all(r["here"] for r in rows):
                add("Duplicate as local", "duplicate")
                menu.addAction("Publish selected to rig…").triggered.connect(lambda: self.publish(rows))
                menu.addAction("Copy to rig…").triggered.connect(lambda: self.copy_lights(rows))
                menu.addAction("Copy to shots…").triggered.connect(
                    lambda: self._run(
                        "Copy", lambda: self._copy_to([dict(r, scene=r["here"]) for r in rows])
                    )
                )
                if all(not r["gid"] for r in rows):
                    menu.addAction("Relink scene lights…").triggered.connect(lambda: self.manage("_relink"))
            if all(r.get("source") and r["here"] and not r.get("error") for r in rows):
                add("Update from rig…", "update")
                add("Restore all", "all")
                sub = menu.addMenu("Restore")
                for title, group in [
                    ("Position and links", "pose"),
                    ("Use published root", "root"),
                    ("Intensity", "intensity"),
                    ("Color", "color"),
                    ("Properties", "properties"),
                    ("Layer", "layer"),
                    ("All", "all"),
                ]:
                    add(title, group, sub)
                add("Make local", "local")
            if all(r["status"] == "Classic" for r in rows):
                add("Track in Lights…", "adopt")
            if all(not r["here"] for r in rows):
                add("Restore missing…", "repair")
            if len(rows) == 1 and rows[0]["here"]:
                add("Change source…", "change")
            add("Remove from shot…", "remove")
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.list.viewport().mapToGlobal(pos))

        def copy_lights(self, rows):
            if not self.valid():
                return
            model = self.model

            def go():
                result = choose_copy(self, model, rows)
                if not result or not self.valid():
                    return
                name, plan = result
                names = model.copy_to_rig(rows, name, plan)
                self.refresh()
                self.sum_lbl.setText(
                    f"Copied {len(names)} light(s) to {name}. Switch rigs to review. Save the .max to keep them."
                )

            self._run("Copy to rig", go)

        def rig_action(self, clear=False):
            if not self.valid():
                return
            version = self.versions.currentData()
            name = self.model.active_name()
            self.refresh()
            if not self.valid():
                return
            m = self.model

            def go():
                if clear:
                    rows = m.managed()
                    if not rows:
                        return False
                    title = "Clear rig from scene"
                    count = sum(bool(r["here"]) for r in rows)
                    text = (
                        f"Remove {count} managed lights from this active setup, including temporary imports?\n\n"
                        "Local lights and published versions stay intact."
                    )
                    if m.next_setup():
                        text += f"\n\nActivate {m.next_setup()} and keep any local lights in a separate scene mix."
                else:
                    if not version or version != self.versions.currentData() or name != m.active_name():
                        raise ValueError("The selected rig or version changed. Check the selector.")
                    m.restore_active(m.restore_plan(version))
                    return True
                if (
                    W.QMessageBox.question(
                        self, title, text, W.QMessageBox.Yes | W.QMessageBox.Cancel, W.QMessageBox.Cancel
                    )
                    != W.QMessageBox.Yes
                    or not self.valid()
                ):
                    return False
                warnings = m.clear_active()
                return warnings or True

            result = self._run("Clear rig" if clear else "Restore rig", go)
            if result:
                self.scope.setCurrentIndex(0)
                if clear:
                    self.status.setCurrentIndex(0)
                    self.diff.setChecked(False)
                    self.search.clear()
                self.refresh()
                self.sum_lbl.setText(
                    (
                        (
                            f"Activated {m.next_setup()}. "
                            if m.next_setup()
                            else "Cleared the active lighting setup. "
                        )
                        + (" ".join(result) if isinstance(result, list) else "")
                    )
                    if clear
                    else f"Restored {name} v{version:03d}."
                )

        def refresh_lights(self):
            # Preserve selection and scroll after viewport edits without changing Max selection.
            if not self.model or not self.valid():
                return
            selected = {r["uid"] for r in self.selected()}
            scroll = self.list.verticalScrollBar().value()
            self.list.blockSignals(True)
            try:
                self.model = mix.SceneMix(S, self.root)
                self.instances.clear()
                self.list.clear()
                self.draw()
                for i in range(self.list.topLevelItemCount()):
                    item = self.list.topLevelItem(i)
                    if not item.isHidden() and item.data(0, Qt.UserRole) in selected:
                        item.setSelected(True)
                self.list.verticalScrollBar().setValue(scroll)
            except Exception as e:
                self.sum_lbl.setText(str(e))
                self.model = None
            finally:
                self.list.blockSignals(False)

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
                            "Track in Lights",
                            "Track these lights as an instance? Current values stay. Published rigs are unchanged.",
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
