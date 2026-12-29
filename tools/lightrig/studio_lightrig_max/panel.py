"""Scene-wide Lights panel. One workspace for scene lights and publication."""

import json
import weakref

try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W
from . import changes, mix, selects, snapshots, versions, render_profiles as P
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


class ChangesDialog(W.QDialog):
    """The list of what is about to change, with a tick on each line.
    sections: [(title, colour, [entries])]. entry: dict(name, checked, data, note, lines), lines (optional) =
    [dict(text, old, new, checked, data, note)] when each value has its own tick."""

    COLORS = dict(new="#82c693", changed="#59d3d4", removed="#f28378", idle="#a9a9a9")

    def __init__(self, parent, title, intro, columns, sections, ok_text, presets=(), banner="", extra=None, count=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.count_text = count or (lambda n: ok_text)
        box = W.QVBoxLayout(self)
        self.banner = W.QWidget()
        self.banner.setObjectName("banner")
        self.banner.setAttribute(Qt.WA_StyledBackground)
        self.banner.setStyleSheet("#banner {background:#46381f; border:1px solid #8a6a2c; border-radius:4px;} "
                                  "#banner QLabel {color:#ffd58a; background:transparent;}")
        self.banner_row = W.QHBoxLayout(self.banner)
        words = W.QLabel(banner)
        words.setWordWrap(True)
        self.banner_row.addWidget(words, 1)
        self.banner.setVisible(bool(banner))
        box.addWidget(self.banner)
        if intro:
            text = W.QLabel(intro)
            text.setWordWrap(True)
            box.addWidget(text)
        self.view = tree(columns, [285, 190, 215])
        self.view.setRootIsDecorated(True)
        self.view.setStyleSheet(self.view.styleSheet() + """
            QTreeWidget::indicator {width:12px; height:12px; border:1px solid #8c8c8c; border-radius:2px; background:#2b2d2f;}
            QTreeWidget::indicator:checked {background:#4ec9c9; border-color:#4ec9c9;}
            QTreeWidget::indicator:indeterminate {background:#2f6f73; border-color:#4ec9c9;}
        """)
        self.view.setSelectionMode(W.QAbstractItemView.NoSelection)
        self.view.setFocusPolicy(Qt.NoFocus)
        box.addWidget(self.view, 1)
        self.fill(sections)
        self.presets = W.QHBoxLayout()
        self.presets.addStretch()
        box.addLayout(self.presets)
        for text, rule in presets:
            self.add_preset(text, rule)
        self.extra = None
        if extra:
            self.extra = W.QCheckBox(extra[0])
            self.extra.setChecked(extra[1])
            self.extra.toggled.connect(self.tally)
            box.addWidget(self.extra)
        self.need = True
        self.ok = buttons(self, box, ok_text)
        self.view.itemChanged.connect(self.tally)
        self.tally()
        self.resize(880, 560)

    def fill(self, sections):
        self.view.blockSignals(True)
        self.view.clear()
        self.leaves = []
        bold = QtGui.QFont(self.font())
        bold.setBold(True)
        for name, color, entries in sections:
            if not entries:
                continue
            head = W.QTreeWidgetItem([f"{name}  ({len(entries)})", "", "", ""])
            head.setFont(0, bold)
            head.setForeground(0, QtGui.QColor(self.COLORS[color]))
            head.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            self.view.addTopLevelItem(head)
            for e in entries:
                item = self.leaf(head, e["name"], e.get("old", ""), e.get("new", ""), e.get("note", ""))
                lines = e.get("lines")
                if lines:
                    item.setFlags(item.flags() | Qt.ItemIsAutoTristate)
                    for ln in lines:
                        sub = self.leaf(item, ln["text"], ln["old"], ln["new"], ln.get("note", ""))
                        self.tick(sub, ln)
                else:
                    self.tick(item, e)
                item.setExpanded(True)
            head.setExpanded(True)
        self.view.blockSignals(False)

    def leaf(self, parent, *text):
        item = W.QTreeWidgetItem(list(text))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        for col in range(4):
            item.setToolTip(col, item.text(col))
        item.setForeground(3, QtGui.QColor("#e9b46a"))
        parent.addChild(item)
        return item

    def add_preset(self, text, rule):
        btn = W.QPushButton(text)
        btn.clicked.connect(lambda _=False: self.preset(rule))
        self.presets.insertWidget(self.presets.count() - 1, btn)

    def tick(self, item, entry):
        item.setCheckState(0, Qt.Checked if entry["checked"] else Qt.Unchecked)
        self.leaves.append((item, entry))

    def preset(self, rule):
        self.view.blockSignals(True)
        for item, entry in self.leaves:
            item.setCheckState(0, Qt.Checked if rule(entry) else Qt.Unchecked)
        self.view.blockSignals(False)
        self.view.viewport().update()
        self.tally()

    def ticked(self, on=True):
        return [e["data"] for i, e in self.leaves if (i.checkState(0) == Qt.Checked) == on]

    def tally(self, *_):
        n = len(self.ticked())
        self.ok.setText(self.count_text(n))
        self.ok.setEnabled(not self.need or bool(n) or bool(self.extra and self.extra.isChecked()))


def value_line(key, old, new, checked, data, note=""):
    old, new = changes.pair(key, old, new)
    return dict(text=changes.label(key), old=old, new=new, checked=checked, data=data, note=note)


def ask_publish(parent, model, name, rows, full, shot, new_rig=None):
    """What goes into the next version. None: cancelled. "new": make a rig for this shot instead.
    Else the picks for mix.publication."""
    version, plan = changes.publish_plan(model, name, rows, full)
    lists = selects.publish_plan(model, name, rows, full, changes.link)
    number = versions.next_version(model.S.R, model.root, name)
    owner = changes.owner(model, name)
    foreign = bool(owner and shot and owner.casefold() != shot.casefold())
    new, changed, removed = [], [], []
    for e in plan:
        if e["kind"] == "new":
            new.append(dict(name=e["name"], note="", checked=True, data=("new", e["uid"], None)))
        elif e["kind"] == "removed":
            removed.append(dict(name=e["name"], checked=not foreign, data=("removed", e["lid"], None),
                                note="Not in this scene"))
        else:
            lines = [value_line(k, a, b, not foreign and not theirs, ("changed", e["uid"], k),
                                f"Changed in v{version:03d}, not here" if theirs else "")
                     for k, (a, b, theirs) in e["keys"].items()]
            changed.append(dict(name=e["name"], lines=lines))
    banner = (f"This rig was made in {owner}, and you are in {shot}. What you tick also changes it for the other shot, "
              "so the values that differ start unticked.") if foreign else ""
    dlg = ChangesDialog(
        parent, f"Publish  {name}  →  v{number:03d}",
        f"Compared with v{version:03d}. Ticked: goes into the new version. Unticked: the rig stays as it is, and this "
        "scene keeps its own value." if plan or lists else f"The lights are the same as in v{version:03d}.",
        ["Light", f"In the rig (v{version:03d})", "In this scene", ""],
        [("New lights", "new", new), ("Changed", "changed", changed), ("Taken out of the rig", "removed", removed),
         ("Light Selects", "idle", [
             dict(name=e["name"], old=", ".join(e["old"]) or "—", new=", ".join(e["new"]) or "—",
                  checked=e["kind"] == "new" or not foreign, data=("select", e["name"], e["kind"]),
                  note={"new": "New", "removed": "Not in this scene"}.get(e["kind"], "Other lights"))
             for e in lists])],
        "Publish", [("Tick all", lambda e: True), ("Untick all", lambda e: False),
                    ("Only new lights", lambda e: "new" in (e["data"][0], e["data"][2]))] if plan or lists else (),
        banner, None, lambda n: f"Publish v{number:03d}  ·  {n} change{'' if n == 1 else 's'}")
    result = {}
    if any(theirs for e in plan if e["kind"] == "changed" for _a, _b, theirs in e["keys"].values()):
        dlg.add_preset("Keep mine", lambda e: "removed" not in (e["data"][0], e["data"][2]))
    if foreign and new_rig:
        btn = W.QPushButton("Save as new rig…")
        btn.setToolTip("A rig of its own for " + shot)
        btn.clicked.connect(lambda: (result.update(new=True), dlg.reject()))
        dlg.banner_row.addWidget(btn)
    parent.changes = dlg
    if not run_dialog(dlg):
        return "new" if result else None
    off = dlg.ticked(False)
    keep = {}
    for kind, uid, key in off:
        if kind == "changed":
            keep.setdefault(uid, set()).add(key)
    on = [d for d in dlg.ticked() if d[0] == "select"]
    return dict(skip={u for k, u, _ in off if k == "new"}, keep=keep, retain=[u for k, u, _ in off if k == "removed"],
                selects=[n for _s, n, k in on if k != "removed"], drop={n for _s, n, k in on if k == "removed"})


def ask_selects(parent, items):
    """Which of the rig's Light Selects to bring to the scene. Returns the ones chosen."""
    def section(new):
        return [dict(name=i["name"], old=", ".join(i["names"]), checked=True, data=i) for i in items if i["new"] == new]

    dlg = ChangesDialog(
        parent, "Light Selects of the rig",
        "The rig has these Light Selects, and this scene lacks them or some of their lights.",
        ["Light Select", "Lights to add", "", ""],
        [("New render elements", "new", section(True)), ("Lights missing in the scene's", "changed", section(False))],
        "Add", count=lambda n: f"Add  ·  {n}")
    dlg.view.setColumnHidden(2, True)
    dlg.view.setColumnWidth(1, 380)
    dlg.resize(820, 400)
    parent.changes = dlg
    return dlg.ticked() if run_dialog(dlg) else []


def ask_updates(parent, model, rows=None):
    """What to take from the latest versions. None: cancelled. "": nothing to take.
    Else (rows, {(uid, key)}, ids of new lights, rows to remove)."""
    plan = changes.update_plan(model, rows)
    if not plan:
        return ""
    new, changed, gone, known, advance = [], [], [], [], []
    for e in plan:
        if e["kind"] == "new":
            (known if e["known"] else new).append(
                dict(name=e["name"], checked=not e["known"], data=("new", e["lid"], None),
                     note="Taken out of this shot before" if e["known"] else ""))
        elif e["kind"] == "gone":
            gone.append(dict(name=e["name"], checked=False, data=("gone", e["row"]["uid"], None),
                             note="Tick to remove it here too"))
        else:
            advance.append(e["row"])
            if e["keys"]:
                changed.append(dict(name=e["name"], lines=[
                    value_line(k, now, v, not mine, ("take", e["row"]["uid"], k, mine), "Edited in this shot" if mine else "")
                    for k, (now, v, mine) in e["keys"].items()]))
    tops = sorted({e["version"] for e in plan})
    same = len(advance) - len(changed)
    dlg = ChangesDialog(
        parent, "Updates from the rig",
        "Ticked: this scene takes it. Unticked: this scene stays as it is."
        + (f"  {same} more light(s) have the same values and only move to the new version." if same else ""),
        ["Light", "Now", "In the rig (" + ", ".join("v%03d" % v for v in tops) + ")", ""],
        [("New lights", "new", new), ("Changed in the rig", "changed", changed), ("No longer in the rig", "removed", gone),
         ("In the rig, not in this shot", "idle", known)],
        "Update",
        [("Keep overrides", lambda e: e["data"][0] == "take" and not e["data"][3] or e in new),
         ("Take all", lambda e: e["data"][0] != "gone" and e not in known),
         ("Keep all current values", lambda e: e in new)],
        count=lambda n: f"Update  ·  {n} change{'' if n == 1 else 's'}" if n else "Update without changes")
    dlg.need = False
    dlg.tally()
    parent.changes = dlg
    if not run_dialog(dlg):
        return None
    got = dlg.ticked()
    ids = {d[1] for d in got if d[0] == "gone"}
    return (advance, {(d[1], d[2]) for d in got if d[0] == "take"}, [d[1] for d in got if d[0] == "new"],
            [e["row"] for e in plan if e["kind"] == "gone" and e["row"]["uid"] in ids])


def ask_switch(parent, model, version):
    """What to keep when the active rig goes to another version. None: cancelled. Else (lights, edits) to keep."""
    plan = changes.switch_plan(model, version)
    if not plan:
        return (), ()
    name = f"v{version:03d}"
    gone = [dict(name=e["name"], checked=False, data=("light", e["lid"]), note="Tick to keep it as Local")
            for e in plan if e["kind"] == "gone"]
    edits = [dict(name=e["name"], checked=False, data=("edit", e["lid"]),
                  note=", ".join(changes.label(k) for k in e["keys"]) + "  ·  tick to keep")
             for e in plan if e["kind"] == "edit"]
    dlg = ChangesDialog(
        parent, f"{model.active_name()}  →  {name}",
        f"With {name} this scene loses what is listed here. Tick what you want to keep.",
        ["Light", "", "", ""],
        [(f"Lights that {name} doesn't have", "removed", gone), ("Changes made in this shot", "changed", edits)],
        f"Load {name}", [("Keep everything", lambda e: True), ("Keep nothing", lambda e: False)],
        count=lambda n: f"Load {name}" + (f"  ·  keep {n}" if n else ""))
    dlg.need = False
    dlg.view.setColumnWidth(1, 0)
    dlg.view.setColumnWidth(2, 0)
    dlg.view.setColumnHidden(1, True)
    dlg.view.setColumnHidden(2, True)
    dlg.tally()
    dlg.resize(680, 440)
    parent.changes = dlg
    if not run_dialog(dlg):
        return None
    got = dlg.ticked()
    return [i for k, i in got if k == "light"], [i for k, i in got if k == "edit"]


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

        def _run(self, label, fn):
            out = Classic._run(self, label, fn)
            self._stamp = self.stamp()
            return out

        def stamp(self):
            """What the scene keeps of the rig and the render profiles. Another window (Shot, a second Light Rig) can
            change it."""
            try:
                return (S._file_prop("lightrig_mix_v1", ""), S._file_prop(P.KEY, ""), S.get_quality(),
                        tuple(sorted(S.get_render_overrides() or [])))
            except Exception:  # noqa: BLE001
                return None

        def rig_status(self):
            """What this scene uses of each rig: ([dict(name, versions, latest, changed, missing, errors, main, lights,
            edits [(light, what)], source, note)], [names of the local lights])."""
            m = self.model
            if not m:
                return [], []
            main, found = m.active_name(), {}
            for r in m.managed():
                e = found.setdefault(r["rig"], dict(name=r["rig"], versions=set(), latest=None, changed=0, missing=0,
                                                    errors=0, main=r["rig"] == main, lights=0, edits=[], source={}, note=""))
                e["lights"] += bool(r["here"])
                if r["keys"]:
                    e["edits"].append((r["name"], ", ".join(changes.label(k) for k in r["keys"])))
                if str(r["version"]).isdigit():
                    e["versions"].add(int(r["version"]))
                e["changed"] += bool(r["keys"])
                e["missing"] += r["status"] == "Missing"
                e["errors"] += bool(r.get("error")) or r["status"] == "Unavailable"
            for e in found.values():
                e["edits"].sort(key=lambda x: x[0].lower())
                try:
                    published = self.R.list_versions(self.root, e["name"]) if self.root else []
                    e["latest"] = published[-1][0] if published else None
                    rig = m.publications.get((e["name"], max(e["versions"]))) if e["versions"] else None
                    e["source"], e["note"] = (rig or {}).get("source") or {}, (rig or {}).get("note") or ""
                except OSError:
                    e["errors"] += 1
            return (sorted(found.values(), key=lambda e: (not e["main"], e["name"].lower())),
                    sorted(r["name"] for r in m.rows.values() if r["status"] == "Local" and r["here"]))

        def render_status(self):
            """[dict(quality, name, version, latest, changed, edits, on, source, note, size)] of the render profiles this scene uses. changed: settings
            that aren't as in the profile, None for the quality that isn't on."""
            out = []
            if not self.ctx:
                return out
            newer = {q: v for q, _n, v in self.news()}
            for q, (name, v) in sorted(P.state(S)["pins"].items()):
                changed, d, edits = None, {}, []
                try:
                    d = P.load(self.ctx, q, [name, v])
                    if q == self._quality():
                        diff = P.changes(S, P.quality_only(P.capture(S)), d["frame"])
                        changed = len(diff)
                        edits = [(self.RR.label(k), f"{self.setting_text(k, a)}  →  {self.setting_text(k, b)}")
                                 for k, a, b, _t in diff]
                except (OSError, ValueError, TypeError):
                    pass
                size = ((d.get("frame") or {}).get("render") or {}).get("resolution") or []
                out.append(dict(quality=q, name=name, version=v, latest=newer.get(q, v), changed=changed, edits=edits, on=q == self._quality(),
                                source=dict(shot=d.get("shot"), user=d.get("author"), date=d.get("saved")), note=d.get("note") or "",
                                size=size[:2]))
            return out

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
            self.head = head.parentWidget()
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
            self.profile_news = W.QPushButton()
            self.profile_news.setStyleSheet(
                "QPushButton {color:#efb75a; border:1px solid #8a6a2c; border-radius:3px; padding:4px 10px;}")
            self.profile_news.clicked.connect(self.take_news)
            self.profile_news.hide()
            line(head, self.shot, None, self.profile_news, self.btn_prev, self.btn_final, self.chk_pv_passes, self.mb_button)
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
            names = self.flat_button("Rename lights…", self.clean_names)
            names.setToolTip("One name and one layer for every light, from its role: LGT_key_window, LGT_fill_room…\n"
                             "It shows the new names first, and nothing changes until Apply.")
            self.foot.addWidget(names)
            backup = self.flat_button("Backup ▾", self.backup_menu)
            backup.setToolTip("A copy of all the lights of this shot, apart from the rig versions: save one, or go back to it")
            self.foot.addWidget(backup)
            revert = self.flat_button("Revert selected…", lambda: self._apply_render(True))
            self.foot.addWidget(revert)
            self.foot.addWidget(self.flat_button("Close", self.close))
            self.foot.addWidget(self.flat_button("Refresh", self.refresh))
            publish = self.flat_button("Publish version…", lambda: self.publish())
            publish.setObjectName("publishVersion")
            publish.setToolTip("A new version of the rig with the lights of this shot. It lists the changes first")
            self.foot.addWidget(publish)
            updates = self.main_button("Check updates…", lambda: self.updates())
            updates.setToolTip("What newer versions of the rigs in this scene bring. It lists the changes first")
            self.foot.addWidget(updates)
            self.sync_render_button = self.main_button("Sync render…", lambda: self._apply_render(False))
            self.foot.addWidget(self.sync_render_button)
            self.backup_button = backup
            self._page_buttons = {0: (names, backup, publish, updates), 1: (revert, self.sync_render_button)}
            self._show_buttons(0)
            if self.foot.parentWidget() is not None:
                presentation.foot_buttons(self.foot.parentWidget())
            self._normal_sync_style = self.sync_render_button.styleSheet()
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
            top = None
            if name and self.cb_rig.findText(name) >= 0:
                found = self.R.list_versions(self.root, name)
                top = found[-1][0] if found else None
                pinned = {int(r["version"]) for r in m.primary()[1] if str(r["version"]).isdigit()}
                for v, _ in reversed(found):
                    tags = ["latest"] if v == top else []
                    if pinned == {v}:
                        tags.append("pinned")
                    suffix = f"  ({', '.join(tags)})" if tags else ""
                    box.addItem(f"v{v:03d}" + suffix, v)
                if pinned:
                    one = next(iter(pinned)) if len(pinned) == 1 else None
                    idx = box.findData(one) if one else -1
                    if idx < 0 and one and one in versions.retired(self.root, name):
                        box.insertItem(0, f"v{one:03d}  (retired, pinned)", one)
                        idx = 0
                    if idx < 0:
                        box.insertItem(0, "Mixed" if len(pinned) > 1 else "Unavailable", None)
                        idx = 0
                    box.setCurrentIndex(idx)
            if not box.count():
                box.addItem("—", None)
            box.setEnabled(box.count() > 1)
            current = box.currentData()
            if current and top and top > current:
                self.available.setText(f"v{top:03d} available")
            elif current and top and current > top:
                self.available.setText(f"v{current:03d} was retired")
            else:
                self.available.setText("")
            self.available.setVisible(bool(self.available.text()))

        def switch_version(self, index):
            if index < 0 or not self.valid():
                return
            version = self.versions.itemData(index)
            if not version or {r["version"] for r in self.model.primary()[1]} == {version}:
                return
            self.load_version(version)

        def load_version(self, version):
            """Puts the active rig in another version, after showing what this scene would lose."""
            name = self.model.active_name()

            def go():
                fresh = mix.SceneMix(S, self.root)
                if fresh.data != self.model.data or fresh.active_name() != name:
                    raise ValueError("Lighting changed. Refresh before switching versions.")
                keep = ask_switch(self, fresh, version)
                if keep is None or not self.valid():
                    return "cancelled"
                return fresh.replace_version(version, *keep)

            log = self._run("Switch version", go)
            msg = self.sum_lbl.text()
            self.refresh()
            if log is None:
                self.sum_lbl.setText(msg)
            elif log == "cancelled":
                self.sum_lbl.setText("Version not changed.")
            else:
                self.sum_lbl.setText(f"Loaded {name} v{version:03d}. Save the scene to keep it.")
                self.check_lists(log)

        def check_lists(self, log):
            """After lights were recreated, removed or added: tells what the Light Selects need."""
            log = list(log or [])
            items = selects.missing(self.model) if self.model else []
            items = ask_selects(self, items) if items else []
            if items:
                note = self.sum_lbl.text()
                more = self._run("Light Selects", lambda: self._as_final(lambda: selects.create(S, items)))
                error = self.sum_lbl.text() if more is None else ""
                done = {i["name"] for i in items} if more is not None else set()
                log = [x for x in log if x.split(" has ")[0] not in done] + list(more or [])
                self.refresh()
                self.sum_lbl.setText(error or note)
            missing = S.unlisted_lights()
            if missing:
                self.sum_lbl.setText(self.sum_lbl.text() + "   In no Light Select: " + ", ".join(missing[:4])
                                     + (f" +{len(missing) - 4}" if len(missing) > 4 else ""))
                print("[Light Rig] In no Light Select: " + ", ".join(missing))
            if log:
                print("[Light Rig] Light Selects\n  " + "\n  ".join(log))
                W.QMessageBox.information(self, "Light Selects", "Check these render elements:\n\n" + "\n".join(log[:12]))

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
                quiet = not W.QApplication.activePopupWidget() and not W.QApplication.activeModalWidget()
                if self._scene_path() != self._ctx_path or (quiet and self.stamp() != self._stamp):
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
            row = W.QHBoxLayout()
            row.addWidget(self.label("Render source", "field_lbl"))
            self.render_source = W.QComboBox()
            row.addWidget(self.render_source, 1)
            self.render_source.currentIndexChanged.connect(self._source_changed)
            self.tabs.widget(1).layout().insertLayout(0, row)
            self.build_profiles()
            self.tabs.currentChanged.connect(self._page_changed)

        def _mark_render_sync(self, pending):
            button = self.sync_render_button
            button.setText("●  Sync render…" if pending else "Sync render…")
            button.setToolTip("Render settings differ. Sync keeps shot overrides." if pending else
                              "Sync settings from the project and selected rig.")
            button.setStyleSheet(presentation.FOOT_BUTTON + """
                QPushButton { color:#ffb454; background:#46381f; border-color:#b98a3a; font-weight:600; min-width:76px; }
                QPushButton:hover { background:#5a4828; }
            """ if pending else self._normal_sync_style)

        ROW_ICONS = getattr(Classic, "ROW_ICONS", {})
        rig_ui = presentation

        def _render_tree(self):
            t = presentation.RigTree(["Setting", "Version", "Status", "In this shot", "In the profile", ""],
                                     (270, 104, 150, 160, 0, 176), stretch=(4,))
            t.setStyleSheet(t.styleSheet() + presentation.ROW_BUTTONS)
            return t

        def _refresh_render(self):
            if not self.source_error:
                try:
                    self.show_profiles()
                    Classic.RenderControls._refresh_render(self)
                    self.fill_render()
                except Exception as exc:
                    self.rsum_lbl.setText(str(exc))
                    self.rtree.clear()
                    self.rrows=[]
                    self._mark_render_sync(0)

        def backup_menu(self):
            if not self.valid():
                return
            menu = W.QMenu(self)
            menu.setToolTipsVisible(True)
            save = menu.addAction("Save shot lighting")
            save.setToolTip("Light values, rigs and render settings in a new version, next to the shot. Animation curves stay in the .max.")
            save.triggered.connect(lambda *_: self.save_lighting())
            menu.addAction("Load shot lighting…").triggered.connect(lambda *_: self.load_lighting())
            b = self.backup_button
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(b.mapToGlobal(QtCore.QPoint(0, b.height())))

        def _show_buttons(self, index):
            """At the bottom, the buttons of the page in view: lights, render, or none for Project."""
            for page, buttons in self._page_buttons.items():
                for b in buttons:
                    b.setVisible(index == page)

        def _page_changed(self, index):
            self._show_buttons(index)
            if index == 0:
                self.refresh_lights()
                self.watch()
            else:
                self.stop_watch()
                if self.sum_lbl.text().startswith("Right-click Rig"):    # it is about the lights
                    self.sum_lbl.clear()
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
            name, v = self.model.active_name(), self.versions.currentData()
            if name and v and self.cb_rig.findText(name) >= 0:
                shown = [n for n, _ in self.R.list_versions(self.root, name)]
                hidden = sorted(versions.retired(self.root, name), reverse=True)
                if v in shown:
                    item = menu.addAction(f"Make v{v:03d} the latest…")
                    item.setEnabled(v != shown[-1])
                    item.triggered.connect(lambda: self.make_latest(name, v))
                    item = menu.addAction(f"Retire v{v:03d}…")
                    item.setEnabled(len(shown) > 1)
                    item.triggered.connect(lambda: self.retire(name, v))
                    if v != shown[-1]:
                        menu.addAction(f"Retire v{shown[-1]:03d}  (latest)…").triggered.connect(
                            lambda: self.retire(name, shown[-1]))
                if hidden:
                    sub = menu.addMenu("Bring back")
                    for h in hidden:
                        sub.addAction(f"v{h:03d}").triggered.connect(lambda _=False, h=h: self.bring_back(name, h))
                menu.addSeparator()
            for title, key in [
                ("Open rig folder", "_open_folder"),
                ("Relink scene lights…", "_relink"),
                ("Clean sync…", "_clean_sync"),
                ("Rename lights…", "_cleanup"),
                ("Delete published rig…", "_delete_rig"),
            ]:
                menu.addAction(title).triggered.connect(lambda _, k=key: self.manage(k))
            (menu.exec if hasattr(menu, "exec") else menu.exec_)(self.rigs.mapToGlobal(pos))

        def confirm(self, title, text, yes):
            box = W.QMessageBox(W.QMessageBox.Question, title, text, W.QMessageBox.Cancel, self)
            ok = box.addButton(yes, W.QMessageBox.AcceptRole)
            run_dialog(box)
            return box.clickedButton() is ok

        def make_latest(self, name, v):
            if not self.valid():
                return
            number = versions.next_version(self.R, self.root, name)
            if not self.confirm("Make latest", f"{name}: publish a copy of v{v:03d} as v{number:03d}?\n\nIt becomes the "
                                "latest version for every shot. The others stay in the list, and no scene changes by itself.",
                                f"Publish v{number:03d}"):
                return
            done = self._run("Make latest", lambda: versions.make_latest(self.R, self.root, name, v, (self.ctx or {}).get("shot", "")))
            msg = self.sum_lbl.text()
            self.refresh()
            self.sum_lbl.setText(f"{name} v{done:03d} is a copy of v{v:03d}, and the latest." if done else msg)
            if done and self.model and self.model.active_name() == name:
                self.offer(name, done)

        def retire(self, name, v):
            if not self.valid():
                return
            if not self.confirm("Retire version", f"Take {name} v{v:03d} out of the list?\n\nNobody is offered it any more. "
                                "Shots that already use it keep working. Bring back undoes it.", f"Retire v{v:03d}"):
                return
            top = self._run("Retire", lambda: versions.retire(self.R, self.root, name, v))
            msg = self.sum_lbl.text()
            self.refresh()
            self.sum_lbl.setText(f"{name} v{v:03d} retired. The latest is v{top:03d}." if top else msg)
            if top and self.model and any(r["version"] == v for r in self.model.primary()[1]):
                self.offer(name, top)

        def offer(self, name, v):
            if self.confirm("Light Rig", f"Load {name} v{v:03d} in this scene now?", f"Load v{v:03d}"):
                self.load_version(v)

        def bring_back(self, name, v):
            if not self.valid():
                return
            self._run("Bring back", lambda: versions.bring_back(self.R, self.root, name, v))
            self.refresh()
            self.sum_lbl.setText(f"{name} v{v:03d} is in the list again.")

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

        def clean_names(self):
            """Rename lights, with or without a published rig."""
            if not self.valid():
                return
            if self.cb_rig.count():
                return self.manage("_cleanup")
            text, ok = W.QInputDialog.getText(self, "Rename lights", "Rig name, for the layer (e.g. INT_casa_noche):")
            if not ok or not text.strip() or not self.valid():
                return
            self.rig = None
            self._run("Rename lights", lambda: Classic._cleanup_as(self, text.strip()))
            msg = self.sum_lbl.text()
            self.refresh()
            self.sum_lbl.setText(msg)

        def publish(self, rows=None):
            if not self.valid() or not self.ctx:
                return
            full = rows is None
            if full:
                self.refresh()
                if not self.valid():
                    return
            model = self.model
            rows = list(model.rows.values()) if full else rows or []
            sources = {r["rig"] for r in rows if r["gid"] or r["status"] == "Classic"}
            preferred = model.active_name() if full else next(iter(sources)) if len(sources) == 1 else ""
            name = self.destination("Publish version", preferred)
            if not name:
                return

            def go():
                answer = ask_publish(self, model, name, rows, full, self.ctx["shot"], True)
                if answer == "new":
                    return "new"
                if not answer or not self.valid():
                    return
                new, mapping = model.publication(name, rows, self.ctx["shot"], None, full, answer)
                new, log = self._collect_data(new)
                version, _ = model.commit_publication(new, mapping)
                self.refresh()
                self._report([f"Published {name} v{version:03d}. Save the scene to keep the links."] + log)

            if self._run("Publish", go) == "new":
                self.save_new()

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
            self._stamp = self.stamp()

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
            self.sum_lbl.setText("Right-click Rig for maintenance or a light for actions." if self.tabs.currentIndex() == 0 else "")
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
                self.act("update")

        def act(self, action, rows=None):
            if not self.valid():
                return
            model = self.model
            rows = rows or []

            imported = False

            def execute():
                nonlocal imported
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
                        imported = True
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
                    answer = ask_updates(self, model, rows or None)
                    if answer == "":
                        self.sum_lbl.setText("No updates for available linked lights.")
                        return False
                    if answer is None or not self.valid():
                        return False
                    return dict(lists=model.take_updates(*answer))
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
                if isinstance(result, dict) or imported:
                    self.check_lists(result["lists"] if isinstance(result, dict) else [])

    return Panel
