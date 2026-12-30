# -*- coding: utf-8 -*-
"""
Lookdev Rig · Shading tab — an asset's materials tracked like Light Rig tracks the lighting.

    Published versions are shared. Every scene keeps local changes until explicit publication.

Each asset is published in its scope, chosen when it's first published: Project (every sequence) or Sequence (one
sequence, kept in its master shot) — and it can move. Engine: shading.py · rules: shared studio_shading/rig.py.
"""

import json
import os
import sys
import re

from PySide6 import QtCore, QtGui, QtWidgets
from pymxs import runtime as rt

_tools = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.isfile(os.path.join(_tools,"stm_rig_ui.py")) and _tools not in sys.path:
    sys.path.insert(0,_tools)
import stm_rig_ui as presentation
from . import shading as S
from studio_shading import rig as R

C_OK, C_WARN, C_ERR, C_ACCENT, C_DIM, C_KEY = "#70aa70", "#d4b44a", "#e06060", "#4ec9c9", "#8c8c8c", "#d4b44a"
ST = {"ok": ("OK", C_OK), "changed": ("Changed", C_WARN), "override": ("Override", C_ACCENT),
      "missing": ("Missing", C_ERR), "new": ("New", C_DIM), "rebuild": ("Maps changed", C_WARN)}
SEQ_MARK = "_sequences.json"            # <project>/.lookrig/_sequences.json: {seq: master shot}


def _pipeline():
    """stm_pipeline (the same as the toolbars'): the max/pipeline folder above this one (max/tools/lookdev/…
    in 3.0, max/maintools/… before)."""
    try:
        import stm_pipeline as P
        return P
    except ImportError:
        pass
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        d = os.path.dirname(d)
        p = os.path.join(d, "pipeline")
        if os.path.isfile(os.path.join(p, "stm_pipeline.py")):
            if p not in sys.path:
                sys.path.insert(0, p)
            break
    try:
        import stm_pipeline as P
        return P
    except ImportError:
        return None


def _label(text="", name=None, wrap=False):
    l = QtWidgets.QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


class _MatTree(QtWidgets.QTreeWidget):
    """Materials: drag one out of the window and drop it over Max — it opens in the Material Editor."""
    dropped_outside = QtCore.Signal(list)

    def startDrag(self, actions):
        names = [it.text(0) for it in self.selectedItems()]
        if not names:
            return
        drag = QtGui.QDrag(self)
        md = QtCore.QMimeData(); md.setText("\n".join(names))
        drag.setMimeData(md)
        pm = QtGui.QPixmap(220, 24); pm.fill(QtGui.QColor("#2f5560"))
        p = QtGui.QPainter(pm); p.setPen(QtGui.QColor("#ffffff"))
        p.drawText(pm.rect().adjusted(8, 0, 0, 0), QtCore.Qt.AlignVCenter, names[0] + (f"  +{len(names) - 1}" if len(names) > 1 else ""))
        p.end()
        drag.setPixmap(pm)
        drag.exec(QtCore.Qt.CopyAction)
        win = self.window()
        if win is not None and not win.frameGeometry().contains(QtGui.QCursor.pos()):
            self.dropped_outside.emit(names)


class MatchDialog(QtWidgets.QDialog):
    """Objects and the material their name says. Ticked: the sure ones. Any row can get another material."""
    def __init__(self, parent, rig, plan):
        super().__init__(parent)
        self.setWindowTitle("Match by name")
        self.setObjectName("matchDialog")
        self.setStyleSheet(presentation.STYLE + """
            QDialog#matchDialog {background:#2b2b2b;}
            QTreeWidget {background:#1f2123; alternate-background-color:#1f2123; color:#dedede; border:1px solid #414141; outline:0;}
            QTreeWidget::item {height:24px;} QTreeWidget::item:selected {background:#2f5560; color:#fff;}
            QHeaderView::section {background:#292b2d; color:#bdbdbd; border:0; border-bottom:1px solid #414141; padding:5px 4px;}
            QTreeWidget::indicator {width:12px; height:12px; border:1px solid #8c8c8c; border-radius:2px; background:#2b2d2f;}
            QTreeWidget::indicator:checked {background:#4ec9c9; border-color:#4ec9c9;}
        """)
        self.plan = plan
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(10)
        v.addWidget(_label(f"{rig['name']} v{int(rig.get('version', 0)):03d} on {len(plan)} selected objects. The ticked ones get "
                           "their material. The amber ones are a guess: check them, or choose another material below.", None, True))
        self.find = QtWidgets.QLineEdit(); self.find.setPlaceholderText("Find objects or materials…"); self.find.setClearButtonEnabled(True)
        v.addWidget(self.find)
        self.view = QtWidgets.QTreeWidget(); self.view.setRootIsDecorated(False); self.view.setUniformRowHeights(True)
        self.view.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.view.setHeaderLabels(["Object", "Material", "Why"])
        self.view.setColumnWidth(0, 270); self.view.setColumnWidth(1, 230)
        for i, (node, material, why, sure) in sorted(enumerate(plan), key=lambda x: (x[1][3], x[1][1] is not None, str(x[1][0].name).lower())):
            it = QtWidgets.QTreeWidgetItem([str(node.name), material or "—", why])
            it.setData(0, QtCore.Qt.UserRole, i)
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
            it.setCheckState(0, QtCore.Qt.Checked if sure else QtCore.Qt.Unchecked)
            it.setForeground(2, QtGui.QColor("#82c693" if sure else C_WARN if material else C_DIM))
            self.view.addTopLevelItem(it)
        v.addWidget(self.view, 1)
        row = QtWidgets.QHBoxLayout()
        self.pick = QtWidgets.QComboBox(); self.pick.addItems(sorted(rig["materials"], key=str.lower))
        self.pick.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.b_set = QtWidgets.QPushButton("Set on the selected rows"); self.b_set.clicked.connect(self._set)
        self.b_tick = QtWidgets.QPushButton("Tick them"); self.b_tick.clicked.connect(self._tick)
        self.b_tick.setToolTip("Accept the material the selected rows have")
        row.addWidget(self.pick, 1); row.addWidget(self.b_set); row.addWidget(self.b_tick); v.addLayout(row)
        foot = QtWidgets.QWidget(); row = QtWidgets.QHBoxLayout(foot); row.setContentsMargins(0, 0, 0, 0); row.addStretch()
        b = QtWidgets.QPushButton("Cancel"); b.clicked.connect(self.reject); row.addWidget(b)
        self.ok = QtWidgets.QPushButton(); self.ok.setObjectName("ok_btn"); self.ok.setDefault(True); self.ok.clicked.connect(self.accept)
        row.addWidget(self.ok); presentation.foot_buttons(foot); v.addWidget(foot)
        self.find.textChanged.connect(self._filter)
        self.view.itemChanged.connect(lambda *_: self._count())
        self.view.itemSelectionChanged.connect(self._count)
        self._count()
        self.resize(780, 600)

    def _items(self):
        return [self.view.topLevelItem(i) for i in range(self.view.topLevelItemCount())]

    def _filter(self, text):
        words = text.lower().split()
        for it in self._items():
            line = (it.text(0) + " " + it.text(1)).lower()
            it.setHidden(not all(w in line for w in words))

    def _set(self):
        for it in self.view.selectedItems():
            if not it.isHidden():
                it.setText(1, self.pick.currentText()); it.setText(2, "chosen here")
                it.setForeground(2, QtGui.QColor("#82c693")); it.setCheckState(0, QtCore.Qt.Checked)

    def _tick(self):
        for it in self.view.selectedItems():
            if not it.isHidden() and it.text(1) != "—":
                it.setCheckState(0, QtCore.Qt.Checked)

    def _count(self):
        n = len(self.chosen())
        self.ok.setText(f"Apply to {n} object{'s' if n != 1 else ''}"); self.ok.setEnabled(bool(n))
        some = bool(self.view.selectedItems())
        self.b_set.setEnabled(some); self.b_tick.setEnabled(some)

    def chosen(self):
        return [(self.plan[it.data(0, QtCore.Qt.UserRole)][0], it.text(1)) for it in self._items()
                if it.checkState(0) == QtCore.Qt.Checked and it.text(1) != "—"]


class ShadingTab(QtWidgets.QWidget):
    def __init__(self, dialog, lazy=False):
        """lazy: reads the scene the first time it is shown."""
        super().__init__(dialog)
        self.dlg = dialog
        self.P = _pipeline()
        self.ctx = None
        self.rig = None
        self.rig_path = None
        self.pinned = None
        self.scope, self.root = None, None
        self.d = {"objects": [], "materials": []}
        self._busy = False
        self._build()
        self._stamp, self._about, self._found = None, {}, None
        if not lazy:
            QtCore.QTimer.singleShot(0, self.refresh)

    # ── ui ──
    def _build(self):
        self.setStyleSheet(presentation.STYLE + """
            QFrame#card QPushButton#publishVersion, QWidget#footer QPushButton#publishVersion {
                color:#b4f4f1; background:#213c40; border:1px solid #459fa4;
                border-radius:3px; font-size:9pt; font-weight:600; padding:4px 12px;
            }
            QFrame#card QPushButton#publishVersion:hover, QWidget#footer QPushButton#publishVersion:hover { background:#2e5459; }
            QFrame#card QPushButton#publishVersion:pressed, QWidget#footer QPushButton#publishVersion:pressed { background:#183136; }
            QFrame#card QPushButton#publishVersion:disabled, QWidget#footer QPushButton#publishVersion:disabled, QWidget#footer QPushButton#ok_btn:disabled {
                color:#888; background:#303030; border-color:#444;
            }
            QFrame#card QTabBar, QFrame#card QStackedWidget, QFrame#card QStackedWidget > QWidget { background:#313131; }
            QLabel#badge { color:#4ec9c9; border:1px solid #2f6f78; border-radius:2px; padding:1px 6px; background:#263437; }
        """)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        body = QtWidgets.QWidget()
        body.setObjectName("rigPage")
        stack = QtWidgets.QVBoxLayout(body)
        stack.setContentsMargins(16,14,16,10)
        stack.setSpacing(10)
        outer.addWidget(presentation.scroll(body),1)
        v = presentation.card(stack,"Shot")
        self.shot_card = v.parentWidget()
        row = QtWidgets.QHBoxLayout()
        self.shot_lbl = _label("", "value_big"); row.addWidget(self.shot_lbl); row.addStretch()
        self.info_toggle = QtWidgets.QToolButton()
        self.info_toggle.setText("Details")
        self.info_toggle.setCheckable(True)
        self.b_storage = storage = QtWidgets.QPushButton("Storage…")
        storage.clicked.connect(lambda: presentation.storage_dialog(self,rt) and self.refresh())
        row.addWidget(storage)
        row.addWidget(self.info_toggle)
        self.badge = _label("", "badge"); row.addWidget(self.badge)
        v.addLayout(row)
        self.mode_lbl = _label("", "dim", True)
        v.addWidget(self.mode_lbl)
        v = presentation.card(stack,"Asset")
        self.asset_card = v.parentWidget()
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        row.addWidget(_label("Asset", "formlabel"))
        self.cb_asset = QtWidgets.QComboBox(); self.cb_asset.setMinimumWidth(135); self.cb_asset.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.cb_asset.setToolTip("Assets of this scene and the ones published for this project / sequence")
        self.cb_asset.currentIndexChanged.connect(lambda *_: self._asset_changed())
        row.addWidget(self.cb_asset, 2)
        self.scope_lbl = _label("", "badge"); self.scope_lbl.setToolTip("Where the asset is published")
        row.addWidget(self.scope_lbl)
        row.addWidget(_label("Version", "formlabel"))
        self.cb_ver = QtWidgets.QComboBox()
        self.cb_ver.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        self.cb_ver.ensurePolished()
        self.cb_ver.setMinimumWidth(max(200, self.cb_ver.fontMetrics().horizontalAdvance("v0000  (latest, pinned)") + 48))
        self.cb_ver.currentIndexChanged.connect(lambda *_: self._ver_changed())
        row.addWidget(self.cb_ver, 1)
        self.b_publish_top = self._publish_button()
        row.addWidget(self.b_publish_top)
        v.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        for text, fn, tip in (("New from selection…", self._new_asset, "The selected objects become an asset (a car: all its parts)"),
                              ("Add selection", self._add_sel, "The selected objects join the asset"),
                              ("Remove selection", self._remove_sel, "The selected objects leave the asset"),
                              ("Select parts", self._select_parts, "Selects the asset's objects in the viewport"),
                              ("Match by name…", self._match, "Another build of the asset, with other names: finds the material of each\n"
                                                              "selected object by its name, and you review the list before applying")):
            b = QtWidgets.QPushButton(text); b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        self.b_more = QtWidgets.QToolButton(); self.b_more.setText("Asset")
        self.b_more.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        m = QtWidgets.QMenu(self.b_more)
        self.a_move = m.addAction("Move to the project…", self._move_scope)
        m.addAction("Open its folder", self._open_folder)
        m.addSeparator()
        m.addAction("Delete the asset…", self._delete_asset)
        self.b_more.setMenu(m)
        row.addWidget(self.b_more)
        v.addLayout(row)
        self.collect_maps = QtWidgets.QCheckBox("Collect textures on Publish")
        self.collect_maps.setChecked(True)
        self.collect_maps.setToolTip("Copy bitmap and UDIM sets to the project's .lookrig/textures folder. "
                                     "Publish relinks the materials here and in the library. Sources stay on disk. "
                                     "Turn off to keep external paths.")
        self.options = options = QtWidgets.QHBoxLayout()
        options.addWidget(self.collect_maps)
        options.addStretch()
        v.addLayout(options)
        self.info_lbl = _label("", "dim", True); v.addWidget(self.info_lbl)
        for detail in (self.mode_lbl,self.info_lbl):
            detail.hide()
            self.info_toggle.toggled.connect(detail.setVisible)
        self.xref_box = QtWidgets.QFrame()
        self.xref_box.setStyleSheet("QFrame { background: #2b2a20; border: 1px solid #6a5a24; border-radius: 3px; }"
                                    " QLabel { border: none; background: transparent; }")
        xb = QtWidgets.QHBoxLayout(self.xref_box); xb.setContentsMargins(8, 5, 8, 5)
        self.xref_lbl = _label("", None, True); self.xref_lbl.setStyleSheet(f"color: {C_WARN};"); xb.addWidget(self.xref_lbl, 1)
        b = QtWidgets.QPushButton("Make materials local")
        b.setToolTip("Each XRef material becomes a local copy of its source (same name, instances kept). The geometry "
                     "stays an XRef, so modeling updates keep coming")
        b.clicked.connect(self._make_local); xb.addWidget(b)
        v.addWidget(self.xref_box); self.xref_box.hide()
        self.update_lbl = _label("")
        self.update_lbl.setStyleSheet("color:#efb75a;font-weight:bold")
        self.b_update = QtWidgets.QPushButton("Update…")
        self.b_update.clicked.connect(self._update)
        self.b_update.hide()
        self.update_lbl.hide()
        options.addWidget(self.update_lbl)
        options.addWidget(self.b_update)
        v = presentation.card(stack)
        # objects / materials
        self.tabs = QtWidgets.QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.tabBar().setDrawBase(False)
        self.t_obj = self._tree(["Object", "Status", "Material  (this shot → the asset)"])
        self.t_mat = self._tree(["Material", "Status", "Differences","Source"], _MatTree)
        self.t_mat.setDragEnabled(True)
        self.t_mat.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)
        self.t_mat.setToolTip("Double-click: selects its objects · drag it out onto Max: opens it in the Material Editor "
                              "· Ctrl / Shift + click: several")
        self.t_mat.dropped_outside.connect(lambda names: self._edit_materials(names[:1]))
        self.t_mat.itemDoubleClicked.connect(lambda *_: self._select_material_objects())
        self.t_obj.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.t_obj.customContextMenuRequested.connect(lambda pos: self._menu(self.t_obj, pos))
        self.t_mat.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.t_mat.customContextMenuRequested.connect(lambda pos: self._menu(self.t_mat, pos))
        self.t_obj.itemSelectionChanged.connect(self._select_in_scene)
        self._last_sel = None
        self._sel_timer = QtCore.QTimer(self); self._sel_timer.setInterval(400)
        self._sel_timer.timeout.connect(self._from_viewport)
        def page(name):
            widget = QtWidgets.QWidget()
            layout = QtWidgets.QVBoxLayout(widget)
            layout.setContentsMargins(0,8,0,0)
            layout.setSpacing(6)
            self.tabs.addTab(widget,name)
            return layout
        materials = page("Materials")
        objects = page("Objects")
        source_line = QtWidgets.QHBoxLayout()
        object_line = QtWidgets.QHBoxLayout()
        controls = QtWidgets.QHBoxLayout()
        self.source = QtWidgets.QComboBox()
        self.source.addItems(["Material source…","Master","Local · override","From shot…"])
        self.source.model().item(0).setEnabled(False)
        self.source.setToolTip("Select materials on the pinned version. Master and From shot save local edits. Local restores them.")
        self.source.activated.connect(self._change_source)
        self.search = QtWidgets.QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find objects or paste names from Objects.txt…")
        self.search.textChanged.connect(self._filter_objects)
        self.matches = QtWidgets.QPushButton("Select matches")
        self.matches.clicked.connect(self._select_matches)
        source_line.addWidget(self.source,1)
        self.find_row = QtWidgets.QLineEdit()
        self.find_row.setPlaceholderText("Find materials or source…")
        self.find_row.setClearButtonEnabled(True)
        self.filter_row = QtWidgets.QComboBox()
        self.filter_row.addItems(["All","Overrides","Updates","Missing"])
        self.details = QtWidgets.QPushButton("Differences")
        self.details.setCheckable(True)
        self.details.setToolTip("Show or hide the differences column")
        self.t_mat.header().moveSection(3,1)
        self.t_mat.setColumnWidth(3,205)
        self.t_mat.setColumnWidth(1,145)
        self.t_mat.setColumnHidden(2,True)
        self.details.toggled.connect(lambda on:self.t_mat.setColumnHidden(2,not on))
        self.find_row.textChanged.connect(self._filter_list)
        self.filter_row.currentIndexChanged.connect(self._filter_list)
        controls.addWidget(self.find_row,1)
        controls.addWidget(self.filter_row)
        controls.addWidget(self.details)
        self.link_update = QtWidgets.QPushButton()
        self.link_update.clicked.connect(self._update_links)
        self.link_update.hide()
        self.asset_updates = set()
        self.pending = {}
        source_line.addWidget(self.link_update)
        object_line.addWidget(self.search,1)
        object_line.addWidget(self.matches)
        self.t_mat.itemSelectionChanged.connect(self._controls)
        self.tabs.currentChanged.connect(self._controls)
        materials.addLayout(source_line)
        materials.addLayout(controls)
        materials.addWidget(self.t_mat,1)
        objects.addLayout(object_line)
        objects.addWidget(self.t_obj,1)
        v.addWidget(self.tabs, 1)
        # setVisible(True) on unparented controls creates top-level windows.
        self._filter_objects()
        self._controls()
        self.sum_lbl = _label(""); self.sum_lbl.setStyleSheet(f"color: {C_ACCENT};"); v.addWidget(self.sum_lbl)
        self.hint = _label("", "dim", True); v.addWidget(self.hint)
        footer = QtWidgets.QWidget()
        footer.setObjectName("footer")
        outer.addWidget(footer)
        foot = QtWidgets.QHBoxLayout(footer)
        foot.setContentsMargins(16,10,16,12)
        foot.setSpacing(8)
        self.b_revert = QtWidgets.QPushButton("Revert"); self.b_revert.clicked.connect(self._revert)
        foot.addWidget(self.b_revert)
        self.b_restore=QtWidgets.QPushButton("Restore asset…")
        self.b_restore.clicked.connect(self._restore_asset)
        foot.addWidget(self.b_restore)
        foot.addStretch()
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(lambda: self.window().close())
        foot.addWidget(close)
        b = QtWidgets.QPushButton("Refresh"); b.clicked.connect(self.refresh); foot.addWidget(b)
        self.b_main = QtWidgets.QPushButton("Sync"); self.b_main.setObjectName("ok_btn"); self.b_main.clicked.connect(lambda:self._sync())
        self.b_publish = self._publish_button()
        foot.addWidget(self.b_publish)
        foot.addWidget(self.b_main)
        presentation.foot_buttons(footer)


    def compact(self):
        """Inside the Shot window, which already says the shot: its box goes, and what else it had joins the asset's."""
        self.shot_card.hide()
        self.b_publish_top.hide()                                 # the one below does the same
        self.asset_card.findChild(QtWidgets.QLabel, "caption").hide()
        self.options.insertWidget(2, self.badge)                  # after the space: the version, then what is newer
        for w in (self.b_storage, self.info_toggle):
            self.options.addWidget(w)
        self.asset_card.layout().insertWidget(self.asset_card.layout().indexOf(self.info_lbl), self.mode_lbl)

    def _publish_button(self):
        button = QtWidgets.QPushButton("Publish version…")
        button.setObjectName("publishVersion")
        button.setAutoDefault(False)
        button.setEnabled(False)
        button.setToolTip("Publish all materials and assignments. To publish a selection, right-click the selected rows.")
        button.clicked.connect(self._publish)
        return button

    def _filter_objects(self,*args):
        terms = [x for x in re.split(r"[,;|\s]+",self.search.text().casefold()) if x and not x.isdigit()]
        tree = self.t_obj
        tree.blockSignals(True)
        count = 0
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            name = item.text(0).casefold()
            visible = not terms or any(t in name for t in terms)
            if not visible:
                item.setSelected(False)
            item.setHidden(not visible)
            count += visible
        tree.blockSignals(False)
        self.matches.setText("Select matches (%d)" % count)
        self.matches.setEnabled(bool(count and terms))

    def _select_matches(self):
        self.t_obj.blockSignals(True)
        for i in range(self.t_obj.topLevelItemCount()):
            item = self.t_obj.topLevelItem(i)
            item.setSelected(not item.isHidden())
        self.t_obj.blockSignals(False)
        self._select_in_scene()

    def _controls(self,*args):
        obj = self.tabs.currentIndex()==1
        for w in (self.filter_row,self.find_row,self.details):
            w.setVisible(not obj)
        self.link_update.setVisible(not obj and bool(self.pending))
        self.search.setVisible(obj)
        self.matches.setVisible(obj)
        self.source.setVisible(not obj)
        rows = self.t_mat.selectedItems()
        self.source.setEnabled(bool(rows and self.rig and self.pinned==self.rig.get("version")))
        states = {it.data(0,QtCore.Qt.UserRole+1) for it in rows}
        self.source.setCurrentIndex((states.pop() or 0) if len(states)==1 else 0)

    def _filter_list(self,*args):
        tree = self.t_mat
        query = self.find_row.text().casefold().strip()
        mode = self.filter_row.currentIndex()
        blocked = tree.blockSignals(True)
        try:
            for i in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(i)
                flags = item.data(0,QtCore.Qt.UserRole+2) or []
                visible = (not mode or mode in flags) and query in " ".join(item.text(j) for j in (0,3,1)).casefold()
                if not visible:
                    item.setSelected(False)
                item.setHidden(not visible)
        finally:
            tree.blockSignals(blocked)
        self._controls()

    def _source_ready(self):
        return bool(not self._scene_changed() and self.ctx and
                    self.rig and self.pinned==self.rig["version"])

    def _share_selected(self):
        names = {it.text(0) for it in self.t_mat.selectedItems()}
        if not names or not self._source_ready():
            return
        if not self._ask("Publish shot materials", "Share %d local material(s) from %s? The asset stays unchanged." %
                         (len(names),self.ctx["shot"])):
            return
        out = self._run("Share overrides",lambda:S.share_materials(self.ctx,self.rig,names,self._texture_root()))
        if out:
            self._report(["Published %s · v%03d for other shots"%(self.ctx["shot"],out[0])]+out[2])

    def _change_source(self,index):
        try:
            if not index or not self._source_ready():
                return
            names = {it.text(0) for it in self.t_mat.selectedItems()}
            if not names:
                return
            refs = {}
            if index==3:
                shots = [s for s in self.ctx["shots"] if s!=self.ctx["shot"] and
                         os.path.isdir(os.path.join(S.source_root(self.ctx,s),R.safe_name(self._asset())))]
                if not shots:
                    self._warn("No shared overrides for this asset yet. Right-click local materials in another shot to publish them.")
                    return
                shot,ok = QtWidgets.QInputDialog.getItem(self,"Material source","From shot",shots,0,False)
                if not ok:
                    return
                refs = self._run("Read shot",lambda:S.latest_materials(self.ctx,self._asset(),shot,names))
                if refs is None:
                    return
                if names-set(refs):
                    self._warn("No published override in %s for %s. Selection unchanged."%(shot,", ".join(sorted(names-set(refs)))))
                    return
            self._use_sources(names,index,refs)
        finally:
            self._controls()

    def _use_sources(self,names,index,refs):
        if not names or not self._source_ready():
            return
        def apply():
            links = dict(self.rig.get(S.LINKS,{}))
            if index==1:
                for n in names:
                    links.pop(n,None)
            links.update(refs)
            base = R.load_rig(self.rig_path) if self.rig.get(S.LINKS) else self.rig
            target = S.compose_materials(self.ctx,base,links)
            out = S.switch_source(self.rig,self.rig_path,self._shot_path(),names,index==2,
                                  target=target,shot_name=self.ctx["shot"])
            self.rig = target
            return out
        result = self._run("Material source",apply)
        if result:
            self._check_links()
            self._report(result)
            for i in range(self.t_mat.topLevelItemCount()):
                it = self.t_mat.topLevelItem(i)
                if not it.isHidden():
                    it.setSelected(it.text(0) in names)
            self._controls()

    def _check_links(self):
        self.pending = {}
        links = (self.rig or {}).get(S.LINKS,{})
        for shot in {r["shot"] for r in links.values()}:
            names = {n for n,r in links.items() if r["shot"]==shot}
            try:
                latest = S.latest_materials(self.ctx,self._asset(),shot,names)
                self.pending.update({n:r for n,r in latest.items() if r["version"]>links[n]["version"]})
            except Exception as exc:
                self._warn("Cannot check updates for %s. Pinned version kept. %s"%(shot,exc))
        self.link_update.setVisible(bool(self.pending) and self.tabs.currentIndex()==0)
        self.link_update.setEnabled(bool(self.rig and self.pinned==self.rig["version"]))
        self.link_update.setText("Shot updates (%d)…"%len(self.pending))

    def _update_links(self):
        if not self._source_ready():
            return
        self._check_links()
        if not self.pending:
            self._refresh_diff()
            return
        current = self._run("Read overrides",lambda:S.read_asset(self._asset()))
        if not current:
            return
        flat = current[1]
        ovr = S.get_overrides(self._asset())["mats"]
        self._conflicts = {n for n in self.pending if ovr.get(n) or
                           (n in flat and any(R.mat_changes(self.rig["materials"][n],flat[n])))}
        items = [(n,"%s · %s  v%03d → v%03d%s"%(n,r["shot"],self.rig[S.LINKS][n]["version"],r["version"],
                  "  ·  local override" if n in self._conflicts else ""),True) for n,r in sorted(self.pending.items())]
        skip = self._pick_update("Update linked materials · unchecked versions stay pinned",items)
        if skip is not None:
            names = set(self.pending)-skip
            self._use_sources(names,3,{n:self.pending[n] for n in names})

    def _tree(self, headers, cls=None):
        t = (cls or QtWidgets.QTreeWidget)()
        t.setHeaderLabels(headers); t.setRootIsDecorated(False); t.setUniformRowHeights(True)
        t.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        t.setColumnWidth(0, 220); t.setColumnWidth(1, 100)
        t.header().setStretchLastSection(True)
        t.setMinimumHeight(200)
        t.setStyleSheet(presentation.LIST)
        return t

    # ── context: shot, scopes ──
    def _context(self):
        custom = presentation.custom_context(rt)
        if custom:
            return custom
        P = self.P
        path = os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else ""
        info = P.parse_path(path) if (P and path) else None
        if not info:
            return None
        base = P.pipeline_base(path)
        task = R.shading_task(P.tasks_template())
        shots = P.list_shots(info["project"], info["seq"], base)
        pdir = P.project_dir(info["project"], base)
        proot = R.project_root(pdir)
        seq_root_of = lambda sh: R.sequence_root(P.publish_dir(info["project"], info["seq"], sh, task, base))
        master = self._seq_master(proot, info["seq"], shots)
        return dict(info, base=base, task=task, shots=shots, project_dir=pdir, project_root=proot,
                    seq_master=master, seq_root=seq_root_of(master) if master else None, seq_root_of=seq_root_of,
                    projects=P.scenes_dir(info["project"], info["seq"], info["shot"], task, base))

    @staticmethod
    def _seq_master(proot, seq, shots):
        """The shot that keeps the sequence's assets: the one chosen (project/.lookrig/_sequences.json), else …_0000."""
        import fnmatch
        import json
        try:
            with open(os.path.join(proot, SEQ_MARK), encoding="utf-8") as f:
                m = json.load(f).get(seq)
            if m and m in shots:
                return m
        except (OSError, ValueError):
            pass
        for sh in shots:
            if fnmatch.fnmatch(sh.lower(), "*_0000*"):
                return sh
        return shots[0] if shots else None

    def _roots(self):
        c = self.ctx or {}
        return {R.PROJECT: c.get("project_root"), R.SEQUENCE: c.get("seq_root")}

    # ── refresh ──
    def _scene_file(self):
        return os.path.normcase(os.path.join(str(rt.maxFilePath), str(rt.maxFileName))), presentation.location(rt)

    def _scene_changed(self):
        if self._scene_file() == getattr(self, "_loaded_file", None):
            return False
        self.refresh()
        self.sum_lbl.setText("Scene changed. Check the current shot and asset before continuing.")
        return True

    def refresh(self):
        self._loaded_file = self._scene_file()
        self._last_sel = None
        try:
            self.ctx = self._context()
        except (ValueError, OSError) as e:
            self.ctx = None
            self.cb_asset.clear()
            self.shot_lbl.setText(str(e))
            return
        if self.ctx:
            self.shot_lbl.setText(f"{self.ctx['project']}  ·  {self.ctx['seq']}  ·  {self.ctx['shot']}")
        else:
            self.shot_lbl.setText("Outside pipeline — choose Storage to publish assets")
        keep = self.cb_asset.currentData()
        names = {}
        for a, scope in R.all_assets(self._roots()):
            names[a.lower()] = (a, scope)
        try:
            for a in S.assets_in_scene():
                names.setdefault(a.lower(), (a, None))
        except Exception:  # noqa: BLE001
            pass
        self.cb_asset.blockSignals(True); self.cb_asset.clear()
        for k in sorted(names):
            a, scope = names[k]
            self.cb_asset.addItem(a + ("" if scope else "   (not published)"), a)
        i = self.cb_asset.findData(keep) if keep else -1
        self.cb_asset.setCurrentIndex(i if i >= 0 else 0)
        self.cb_asset.blockSignals(False)
        self._asset_changed()

    def _asset(self):
        return self.cb_asset.currentData() or ""

    def _asset_changed(self):
        a = self._asset()
        self.scope, self.root = R.find_asset(a, self._roots()) if a else (None, None)
        if self.scope == R.PROJECT:
            self.scope_lbl.setText("PROJECT"); self.scope_lbl.setToolTip(f"Every sequence — {self.root}")
            self.a_move.setText("Move to this sequence…")
        elif self.scope == R.SEQUENCE:
            self.scope_lbl.setText(f"SEQUENCE {self.ctx['seq']}")
            self.scope_lbl.setToolTip(f"Only sequence {self.ctx['seq']}, kept in {self.ctx['seq_master']} — {self.root}")
            self.a_move.setText("Move to the project…")
        else:
            self.scope_lbl.setText("NOT PUBLISHED"); self.scope_lbl.setToolTip("Publish… asks where it goes")
        self.a_move.setEnabled(bool(self.scope) and bool(self.ctx))
        vers = R.list_versions(self.root, a) if (self.root and a) else []
        self._read_pin(vers)
        latest = vers[-1][0] if vers else None
        self.cb_ver.blockSignals(True); self.cb_ver.clear()
        for ver, p in reversed(vers):
            tags = [t for t, on in (("latest", ver == latest), ("pinned", ver == self.pinned)) if on]
            self.cb_ver.addItem(f"v{ver:03d}" + (f"  ({', '.join(tags)})" if tags else ""), p)
        want = self.pinned or latest
        for i in range(self.cb_ver.count()):
            if want and self.cb_ver.itemText(i).startswith(f"v{want:03d}"):
                self.cb_ver.setCurrentIndex(i)
        self.cb_ver.blockSignals(False)
        self._ver_changed()

    def _versions(self):
        a = self._asset()
        return R.list_versions(self.root, a) if (self.root and a) else []

    def _shot_path(self):
        a = self._asset()
        return R.shot_file(self.ctx["projects"], a) if (self.ctx and a) else None

    def _pin(self, a, ctx):
        """The version of an asset this shot uses, None when it isn't linked."""
        d = R.load_shot_setup(R.shot_file(ctx["projects"], a) if (ctx and a) else None)
        return S.scene_version(a,(ctx or {}).get("shot","")) or (
            int(d["based_on"]) if d and d.get("based_on") else None)

    def _read_pin(self, vers):
        self.pinned = self._pin(self._asset(), self.ctx) if vers else None

    def stamp(self):
        """What the scene keeps of the asset. Another window (Shot, Lookdev Rig) can change it."""
        a = self._asset()
        return (a, self._pin(a, self.ctx), json.dumps(S.get_overrides(a), sort_keys=True)) if a else None

    def status(self, scan=True):
        """[dict(name, scope, version, latest, kept, objects, materials, source, note)] of the assets in the scene, without
        reading their materials. kept: [(material, what)] this shot has its own way.
        scan False: the assets found the last time (looking for them goes through every object of the scene)."""
        ctx = self._context()
        roots = {R.PROJECT: (ctx or {}).get("project_root"), R.SEQUENCE: (ctx or {}).get("seq_root")}
        out = []
        if scan or self._found is None:
            self._found = S.assets_in_scene()
        for a in self._found:
            scope, root = R.find_asset(a, roots)
            published = R.list_versions(root, a) if root else []
            ovr = S.get_overrides(a)
            version = self._pin(a, ctx) if published else None
            path = dict(published).get(version)
            if path and path not in self._about:                 # a published version doesn't change
                try:
                    rig = R.load_rig(path)
                    self._about[path] = dict(objects=len(rig["objects"]), materials=len(rig["materials"]),
                                             source=rig.get("source") or {}, note=rig.get("note") or "")
                except (OSError, ValueError, KeyError):
                    pass
            out.append(dict(self._about.get(path, {}), name=a, version=version, latest=published[-1][0] if published else None,
                            scope="PROJECT" if scope == R.PROJECT else "SEQUENCE" if scope == R.SEQUENCE else "",
                            kept=[(m, "Whole material" if S.LOCAL_GRAPH in ovr["mats"][m] else ", ".join(ovr["mats"][m]))
                                  for m in sorted(ovr["mats"], key=str.lower)]
                            + [("Material on %d object%s" % (len(ovr["assign"]), "s" if len(ovr["assign"]) > 1 else ""), "Another material here")] * bool(ovr["assign"]),
                            changes=len(ovr["mats"]) + len(ovr["assign"])))
        return sorted(out, key=lambda e: e["name"].lower())

    def show_asset(self, name):
        """Reads the scene again and goes to that asset."""
        self.refresh()
        i = self.cb_asset.findData(name)
        if i >= 0 and i != self.cb_asset.currentIndex():
            self.cb_asset.setCurrentIndex(i)
        return i >= 0

    def _ver_changed(self):
        self.rig_path = self.cb_ver.currentData()
        self.rig = None
        if self.rig_path:
            try:
                base = R.load_rig(self.rig_path)
                links = (R.load_shot_setup(self._shot_path()) or {}).get(S.LINKS,{})
                self.rig = S.compose_materials(self.ctx,base,links)
            except Exception as e:  # noqa: BLE001
                self.t_mat.clear()
                self.t_obj.clear()
                self._check_links()
                self._controls()
                self._show_version()
                self._warn(f"Could not read {self.rig_path}: {e}")
                return
        self._check_links()
        self.asset_updates = set()
        versions = self._versions()
        if self.rig and versions and versions[-1][0]>self.rig["version"]:
            try:
                latest = R.load_rig(versions[-1][1])
                self.asset_updates = {c["id"] for c in R.rig_changes(self.rig,latest)
                                      if c["kind"]=="material" and c["id"] not in self.rig.get(S.LINKS,{})}
            except Exception as exc:
                self.update_lbl.setToolTip(str(exc))
        if self.rig:
            src = self.rig.get("source") or {}
            self.info_lbl.setText(f"{len(self.rig['objects'])} objects  ·  {len(self.rig['materials'])} materials  ·  "
                                  f"published from {src.get('shot') or '?'}  ·  {src.get('user', '?')}  ·  "
                                  f"{str(src.get('date', '')).replace('T', ' ')[:16]}" +
                                  (f"  ·  {self.rig['note']}" if self.rig.get("note") else ""))
        elif self._asset():
            self.info_lbl.setText("Not published yet — Publish version… asks whether it's the project's or this sequence's.")
        else:
            self.info_lbl.setText("No asset yet: select the parts of an asset (a car: body, glass, wheels…) and "
                                  "New from selection…")
        self._show_version()
        self._refresh_diff()

    def showEvent(self,event):
        super().showEvent(event)
        if not self._busy:
            self._sel_timer.start()
        if not hasattr(self,"_loaded_file"):
            QtCore.QTimer.singleShot(0, lambda: hasattr(self,"_loaded_file") or self.refresh())
        if hasattr(self,"_loaded_file"):
            self.check_updates()

    def hideEvent(self, event):
        self._sel_timer.stop()
        super().hideEvent(event)

    def check_updates(self, *_):
        if self._busy or not hasattr(self,"_loaded_file") or not self.isVisible() or self._scene_changed() or not self._asset():
            return
        try:
            if self._stamp is not None and self.stamp() != self._stamp:
                self._asset_changed()
                return
            versions = self._versions()
            latest = versions[-1][0] if versions else None
            if latest != getattr(self,"_last_latest",None):
                # Keep the loaded version and the current selection when focus returns.
                if self.rig and latest and self.rig["version"] != latest:
                    self.cb_ver.blockSignals(True)
                    try:
                        self.cb_ver.clear()
                        for v,path in reversed(versions):
                            tag=" (latest)" if v==latest else " (pinned)" if v==self.pinned else ""
                            self.cb_ver.addItem(f"v{v:03d}"+tag,path)
                        self.cb_ver.setCurrentIndex(self.cb_ver.findData(self.rig_path))
                    finally:
                        self.cb_ver.blockSignals(False)
                    self._show_version()
                    self._mark_updates(versions)
                    return
                self._asset_changed()
        except Exception as exc:
            self.sum_lbl.setText("Cannot check published versions. "+str(exc))

    def _mark_updates(self, versions):
        self.asset_updates=set()
        if not self.rig or not versions or versions[-1][0]<=self.rig["version"]:
            return
        latest=R.load_rig(versions[-1][1])
        self.asset_updates={c["id"] for c in R.rig_changes(self.rig,latest)
                            if c["kind"]=="material" and c["id"] not in self.rig.get(S.LINKS,{})}
        for i in range(self.t_mat.topLevelItemCount()):
            it=self.t_mat.topLevelItem(i)
            if it.text(0) in self.asset_updates:
                it.setData(0,QtCore.Qt.UserRole+2,list(set(it.data(0,QtCore.Qt.UserRole+2) or [])|{2}))
                if it.text(1)=="OK":
                    it.setText(1,"Update available")
                    it.setForeground(1,QtGui.QColor(C_WARN))
        self._filter_list()

    def _show_version(self):
        versions=self._versions()
        latest=versions[-1][0] if versions else None
        self._last_latest=latest
        self.badge.setText("v%03d in scene"%self.pinned if self.pinned else "Unlinked" if latest else "Local")
        self.mode_lbl.setText("Edits stay local until you publish a new master version.")
        self.b_main.setEnabled(bool(self.rig))
        self.b_restore.setEnabled(bool(self.rig))
        for button in (self.b_publish_top, self.b_publish):
            button.setEnabled(bool(self._asset() and self.ctx))
        self.b_main.setToolTip("Sync the selected version and keep local overrides.")
        self.b_revert.setToolTip("Restore selected materials or objects from their assigned source.")
        self.hint.setText("Right-click to publish selected materials or assignments. Sync keeps local overrides.")
        newer=bool(latest and self.pinned and latest>self.pinned)
        self.update_lbl.setText(f"v{latest:03d} available" if newer else "")
        self.b_update.setText("Update…")
        self.b_update.setVisible(newer)
        self.update_lbl.setVisible(newer)

    def _restore_asset(self):
        if self._scene_changed() or not self.rig:
            return
        if not self._ask("Restore asset",f"Restore {self._asset()} v{self.rig['version']:03d} on linked objects? This clears local overrides and material sources from other shots.") or self._scene_changed():
            return
        def restore():
            base=R.load_rig(self.rig_path)
            base[S.LINKS]={}
            names=set(base["materials"])
            ids={o["id"] for o in base["objects"]}
            before=S.get_overrides(self._asset())
            try:
                S.set_overrides(self._asset(),{"assign":[],"mats":{}})
                out=S.sync(base,self.rig_path,materials=names,objects=ids,revert=True,force=names,strict=True)
                S.save_shot(self._shot_path(),base,self._asset(),shot=self.ctx["shot"])
                return out
            except Exception:
                S.set_overrides(self._asset(),before)
                raise
        out=self._run("Restore asset",restore)
        if out:
            self._asset_changed()
            self._report(out[2])

    def _show_xref(self, a):
        try:
            xr = S.xref_materials(a) if a else []
        except Exception:  # noqa: BLE001
            xr = []
        self._xref = xr
        if xr:
            mats = sorted({m for _, m in xr})
            self.xref_lbl.setText(f"{len(mats)} material(s) of {len(xr)} object(s) come from an XRef — read-only, so they "
                                  "can't be compared, published or synced: " + ", ".join(mats[:4]) + (" …" if len(mats) > 4 else ""))
        self.xref_box.setVisible(bool(xr))

    def _make_local(self):
        a = self._asset()
        if not a:
            return
        if not self._ask("Lookdev Rig · XRef materials", "Make the XRef materials of " + a + " local?\n\nEach becomes a "
                         "copy of its source material (same name). The geometry stays an XRef. Ctrl+Z undoes it."):
            return
        out = self._run("Make local", lambda: S.make_local(a))
        if out:
            self._report(out[1])

    def _refresh_diff(self):
        a = self._asset()
        self._show_xref(a)
        if not a:
            self.t_obj.clear(); self.t_mat.clear(); self._controls(); self._filter_objects(); self.sum_lbl.setText(""); return
        try:
            objs, flat, _ = S.read_asset(a)
            ovr = S.get_overrides(a)
        except Exception as e:  # noqa: BLE001
            self.sum_lbl.setText(f"Could not read the asset: {e}"); return
        self.d = R.diff(self.rig, objs, flat, ovr)
        if self.rig and self.pinned and int(self.rig.get("version", 0)) == self.pinned:
            if any(r["status"] == R.CHANGED for r in self.d["objects"] + self.d["materials"]):
                S.keep_overrides(a, self.d)
                ovr = S.get_overrides(a)
                self.d = R.diff(self.rig, objs, flat, ovr)
                self._save_shot()
        absent = S.absent_materials(self.rig, {o["id"] for o in objs})
        own = {o["id"] for o in objs if S.get_tag(o["_node"], S.UP_LOCAL)}
        absent_count = 0
        order = {"changed": 0, "rebuild": 1, "missing": 2, "override": 3, "new": 4, "ok": 5}
        for tree, rows, kind in ((self.t_mat, self.d["materials"], "m"), (self.t_obj, self.d["objects"], "o")):
            tree.clear()
            for i, r in sorted(enumerate(rows), key=lambda x: (order[x[1]["status"]], x[1]["name"].lower())):
                text, col = ST[r["status"]]
                if kind == "m":
                    det = {"missing": "not in this shot — Sync brings it from the .mat",
                           "rebuild": "maps or sub-materials differ — Sync brings it from the .mat (overridden values stay)",
                           "new": "not in the asset"}.get(r["status"]) or \
                        ", ".join(r["changed"] + [f"{k} (this shot's)" for k in r["overridden"]])
                else:
                    det = {"missing": "not in this shot", "new": f"{r['have'] or '—'}  ·  not in the asset"}.get(r["status"]) or (
                        r["have"] or "—") + ("" if r["status"] == "ok" else f"  →  {r['want'] or '—'}")
                if kind == "m" and r["name"] in {m for _, m in (getattr(self, "_xref", None) or [])}:
                    text, col, det = "XRef", C_WARN, "comes from an XRef (read-only) — Make materials local"
                inactive = r["status"]==R.MISSING and (kind=="o" or r["name"] in absent)
                if inactive:
                    text,col="Not in scene",C_DIM
                    det="Kept in the master for other shots."
                    if kind=="m":
                        absent_count += 1
                elif kind=="o" and r["status"]==R.NEW and r["id"] in own:
                    text,col,det="This shot",C_DIM,f"{r['have'] or '—'}  ·  only here, not published with the asset"
                elif kind=="o" and r["id"] in (self.rig or {}).get("removed_ids",[]):
                    text,col,det="Local",C_DIM,"Excluded from full publication. Publish this assignment to add it back."
                it = QtWidgets.QTreeWidgetItem([r["name"], text, det])
                if kind == "m":
                    paths = ovr["mats"].get(r["name"],[])
                    name = r["name"]
                    ref = (self.rig or {}).get(S.LINKS,{}).get(name)
                    local = bool(paths or r["status"] in ("changed","rebuild","new"))
                    source = "%s v%03d"%(ref["shot"],ref["version"]) if ref else "Master"
                    it.setText(3,("Local · "+source if ref else "Local") if local else source)
                    it.setToolTip(3,it.text(3))
                    it.setData(0,QtCore.Qt.UserRole+1,2 if local else 3 if ref else 1)
                    flags = ([1] if local else [])+([2] if name in self.pending or name in getattr(self,"asset_updates",set()) else [])+([3] if r["status"]=="missing" and not inactive else [])
                    it.setData(0,QtCore.Qt.UserRole+2,flags)
                    if S.LOCAL_GRAPH in paths and r["status"]!="missing":
                        it.setText(1,"Override")
                        it.setText(2,"Local material · protected from Sync")
                        col = C_WARN
                    if name in self.asset_updates and text=="OK" and not local:
                        it.setText(1,"Update available")
                        col=C_WARN
                    if ref and text!="XRef" and r["status"]!="missing":
                        if name in self.pending:
                            it.setText(1,"Update available")
                            col = C_WARN
                        elif not local:
                            it.setText(1,"Linked")
                            col = "#7eb7ef"
                    it.setToolTip(0,it.text(2))
                it.setForeground(1, QtGui.QColor(col)); it.setToolTip(2, it.text(2))
                it.setData(0, QtCore.Qt.UserRole, i)
                tree.addTopLevelItem(it)
        self._filter_list()
        self._filter_objects()
        sm, so = R.summary(self.d["materials"]), R.summary(self.d["objects"])
        sm["missing"] -= absent_count
        bits = [f"{sm[k]} {l}" for k, l in (("changed", "changed"), ("rebuild", "maps changed"), ("override", "override"),
                                            ("missing", "missing"), ("new", "new")) if sm[k]]
        if so["missing"]:
            bits.append(f"{so['missing']} objects not in scene")
        self.tabs.setTabText(0, f"Materials ({len(self.d['materials'])})" + (" ●" if sm["changed"] + sm["rebuild"] + sm["missing"] else ""))
        self.tabs.setTabText(1, f"Objects ({len(self.d['objects'])})" + (" ●" if so["changed"] else ""))
        self.sum_lbl.setText("  ·  ".join(bits) if bits else "In step with the asset")
        self._stamp = self.stamp()

    def _save_shot(self, rig=None):
        p, rig = self._shot_path(), rig or self.rig
        if not p or rig is None:
            return
        try:
            S.save_shot(p, rig, self._asset(), shot=self.ctx.get("shot", ""), mode=R.SHOT)
        except Exception as e:  # noqa: BLE001
            print(f"[Lookdev Rig] could not save the shot setup {p}: {e}")

    # ── helpers ──
    def _ask(self, title, text):
        if getattr(self, "_test_yes", None) is not None:
            return self._test_yes
        return QtWidgets.QMessageBox.question(self, title, text, QtWidgets.QMessageBox.Ok |
                                              QtWidgets.QMessageBox.Cancel) == QtWidgets.QMessageBox.Ok

    def _warn(self, text):
        if getattr(self, "_test_yes", None) is not None:
            self._last_warning = text; return
        QtWidgets.QMessageBox.warning(self, "Lookdev Rig · Shading", text)

    def _run(self, label, fn):
        if self._busy:
            return
        on = getattr(S, "pass_materials", lambda: "")()
        if on and not label.startswith(("Read", "Check", "Recheck", "Match", "Material Editor")):
            self.sum_lbl.setText(f"Render pass {on} is on, with other materials. Switch Render Passes to Base first")
            self._warn(f"The render pass {on} is on, and gives other materials to some objects.\n\n"
                       f"Switch to Base in Render Passes, then use {label} again.")
            return
        self._busy = True
        running = self._sel_timer.isActive()
        self._sel_timer.stop()
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            self.sum_lbl.setText(f"{label} failed: {e}")
            self._warn(f"{label} failed:\n\n{e}")
            return None
        finally:
            self._busy = False
            if running and self.isVisible():
                self._sel_timer.start()
            try:
                rt.redrawViews()
            except Exception:  # noqa: BLE001
                pass

    def _report(self, log, refresh=True):
        print("[Lookdev Rig]\n  " + "\n  ".join(log))
        if refresh:
            self._refresh_diff()
        warn = [l for l in log if l.strip().startswith("!")]
        self.sum_lbl.setText(log[0] + (f"   ({len(warn)} warnings — see the Listener)" if warn else ""))

    def _selection(self):
        try:
            return list(rt.selection)
        except Exception:  # noqa: BLE001
            return []

    def _sel_rows(self, tree, rows):
        return [rows[it.data(0, QtCore.Qt.UserRole)] for it in tree.selectedItems()]

    # ── asset: objects ──
    def _new_asset(self):
        sel = self._selection()
        if not sel:
            self._warn("Select the asset's objects first (a car: body, glass, wheels…)."); return
        if getattr(self, "_test_name", None):
            name = self._test_name
        else:
            name, ok = QtWidgets.QInputDialog.getText(self, "Lookdev Rig · New asset",
                                                      f"Name of the asset ({len(sel)} objects):")
            if not ok or not name.strip():
                return
        name = R.safe_name(name)
        n = S.tag_nodes(name, sel)
        self.refresh()
        self.cb_asset.setCurrentIndex(max(0, self.cb_asset.findData(name)))
        self.sum_lbl.setText(f"{name}: {n} objects — shade them and Publish…")

    def _add_sel(self):
        a = self._asset()
        sel = self._selection()
        if not a or not sel:
            return
        n = S.tag_nodes(a, sel)
        self._refresh_diff()
        self.sum_lbl.setText(f"{n} object(s) joined {a}. Publish to include them in the master.")

    def _remove_sel(self):
        a = self._asset()
        nodes = [o for o in self._selection() if S.get_tag(o, S.UP_ASSET).lower() == a.lower()]
        if not nodes:
            return
        S.untag_nodes(nodes)
        self._refresh_diff()
        self.sum_lbl.setText(f"{len(nodes)} object(s) left {a}")

    def _select_parts(self):
        a = self._asset()
        if a:
            S.select_ids(a)
            try:
                rt.redrawViews()
            except Exception:  # noqa: BLE001
                pass

    def _select_material_objects(self):
        a = self._asset()
        names = [r["name"] for r in self._sel_rows(self.t_mat, self.d["materials"])]
        if not (a and names):
            return
        n = S.select_material_objects(a, names)
        self._last_sel = None
        try:
            rt.redrawViews()
        except Exception:  # noqa: BLE001
            pass
        self.sum_lbl.setText(f"{n} object(s) with {', '.join(names[:3])}{' …' if len(names) > 3 else ''}"
                             if n else f"No object of the asset has {names[0]} in this shot")

    def _edit_materials(self, names):
        a = self._asset()
        if not (a and names):
            return
        ok = self._run("Material Editor", lambda: S.edit_material(a, names[0], self.rig, self.rig_path))
        if ok:
            self.sum_lbl.setText(f"{names[0]} in the Material Editor")
        elif ok is False:
            self.sum_lbl.setText(f"{names[0]} isn't in this shot nor in the published .mat")

    # ── the asset's materials on other objects ──
    def _apply_to_selection(self, name):
        self._apply([(n, name) for n in self._selection()])

    def _apply(self, wanted):
        if self._scene_changed() or self.rig is None:
            return
        if not wanted:
            self._warn("Select the objects in the viewport first."); return
        log = self._run("Apply material", lambda: S.apply_materials(self.rig, self.rig_path, wanted))
        if not log:
            return
        if self.pinned is None:
            self.pinned = int(self.rig.get("version", 0)) or None
        if self.pinned == int(self.rig.get("version", 0)):
            self._save_shot()
        self._last_sel = None
        self._asset_changed()
        self._report(log, refresh=False)

    def _match(self):
        if self._scene_changed():
            return
        if self.rig is None:
            self._warn("Pick a published asset first."); return
        nodes = self._selection()
        if not nodes:
            self._warn("Select in the viewport the objects to match (all the parts of the ambulance, for instance)."); return
        plan = self._run("Match by name", lambda: S.match_plan(self.rig, nodes))
        if plan is None:
            return
        if not plan:
            self.sum_lbl.setText("The selected objects already have the asset's materials"); return
        dlg = MatchDialog(self, self.rig, plan)
        if getattr(self, "_test_match", None) is not None:
            self._test_match(dlg)
        elif not (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()):
            return
        self._apply(dlg.chosen())

    def _from_viewport(self):
        """Selecting the asset's objects in the viewport selects their rows (and their materials)."""
        if self._busy or not self.isVisible() or self._scene_changed():
            return
        a = self._asset()
        if not a:
            return
        try:
            ids = S.selected_ids(a)
        except Exception:  # noqa: BLE001
            return
        key = tuple(sorted(ids))
        if key == self._last_sel:
            return
        self._last_sel = key
        want = set(ids)
        mats = {r["have"] for r in self.d["objects"] if r.get("id") in want and r.get("have")}
        for tree, rows, pick in ((self.t_obj, self.d["objects"], lambda r: r.get("id") in want),
                                 (self.t_mat, self.d["materials"], lambda r: r["name"] in mats)):
            tree.blockSignals(True)
            first = None
            for i in range(tree.topLevelItemCount()):
                it = tree.topLevelItem(i)
                on = not it.isHidden() and pick(rows[it.data(0, QtCore.Qt.UserRole)])
                it.setSelected(on)
                if on and first is None:
                    first = it
            if first is not None:
                tree.scrollToItem(first)
            tree.blockSignals(False)
        self._controls()

    def _select_in_scene(self):
        a = self._asset()
        ids = [r["id"] for r in self._sel_rows(self.t_obj, self.d["objects"]) if r.get("id")]
        if a and ids:
            S.select_ids(a, ids)
            self._last_sel = tuple(sorted(S.selected_ids(a)))

    # ── mode ──
    def _pick_scope(self):
        """First publish: the project's (every sequence) or this sequence's."""
        if getattr(self, "_test_scope", None):
            return self._test_scope
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Lookdev Rig · Publish")
        box.setText(f"Where does {self._asset()} go?\n\n"
                    f"Project {self.ctx['project']}: the same asset in every sequence (a car that comes back).\n"
                    f"Sequence {self.ctx['seq']}: only this sequence — kept in {self.ctx['seq_master']}.\n\n"
                    "It can move later (Asset ▾).")
        b_p = box.addButton("Project", QtWidgets.QMessageBox.AcceptRole)
        b_s = box.addButton(f"Sequence {self.ctx['seq']}", QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.exec() if hasattr(box, "exec") else box.exec_()
        return R.PROJECT if box.clickedButton() is b_p else R.SEQUENCE if box.clickedButton() is b_s else None

    def _texture_root(self):
        if self.collect_maps.isChecked() and self.ctx:
            return os.path.join(self.ctx["project_root"], "textures")
        return None

    def _publish(self):
        if self._scene_changed():
            return
        a = self._asset()
        if not a or not self.ctx:
            self._warn("Choose Storage or a pipeline shot, then select an asset."); return False
        if getattr(self, "_xref", None):
            self._warn("Some materials come from an XRef (read-only). Make materials local first — the geometry can "
                       "stay an XRef."); return False
        scope, root = self.scope, self.root
        if not scope:
            scope = self._pick_scope()
            if not scope:
                return False
            root = self.ctx["project_root"] if scope == R.PROJECT else self.ctx["seq_root"]
            if not root:
                self._warn("This sequence has no master shot to keep the asset."); return False
        latest = R.latest(root,a)
        nxt = (latest[0] if latest else 0) + 1
        summary = "Publish all assignments and materials, including local edits."
        if latest:
            if not self.pinned or not self.rig or self.rig["version"]!=self.pinned:
                self._warn("Sync the intended version before publishing the whole asset.")
                return False
            if latest[0]!=self.pinned:
                self._warn(f"Scene v{self.pinned:03d} · Master v{latest[0]:03d}. Review Update before publishing the whole asset. You can publish an unchanged selection separately.")
                return False
            linked = {S.get_tag(n,S.UP_ID) for n in S.asset_nodes(a)}
            retained = [o for o in self.rig["objects"] if o["id"] not in linked]
            if retained:
                summary += f"\n{len(retained)} objects outside this scene will stay in the master."

        if getattr(self, "_test_note", None) is not None:
            note = self._test_note
        else:
            note, ok = QtWidgets.QInputDialog.getText(self, "Lookdev Rig · Publish",
                                                      f"{a} v{nxt:03d} ({'project' if scope == R.PROJECT else 'sequence ' + self.ctx['seq']})"
                                                      f"\n{summary}\nNote (optional):")
            if not ok:
                return False
        if self._scene_changed():
            return False
        out = self._run("Publish", lambda: S.publish(root, a, scope=scope, note=note, shot=self.ctx["shot"],
                                                     texture_root=self._texture_root(),expected=nxt-1))
        if not out:
            return False
        ver, path, log = out
        self.scope, self.root = scope, root
        self.pinned = ver
        published=R.load_rig(path)
        published[S.LINKS]={}
        self._save_shot(published)
        self._asset_changed()
        self._report(log)
        return True

    # ── sync / revert ──
    def _sync(self, revert=False):
        if self._scene_changed():
            return
        if self.rig is None:
            self._warn("Nothing to sync: pick a published version first."); return
        a = self._asset()
        if getattr(self, "_xref", None) and not revert and not self._ask(
                "Lookdev Rig · Sync", "Some objects have XRef materials (read-only): Sync gives them the asset's "
                "materials instead. Go on? (Or Make materials local first.)"):
            return
        on_obj = self.tabs.currentIndex() == 1
        mats = [r["name"] for r in self._sel_rows(self.t_mat, self.d["materials"])] if not on_obj else []
        objs = [r["id"] for r in self._sel_rows(self.t_obj, self.d["objects"])] if on_obj else []
        if revert and not (mats or objs):
            self._warn("Select the materials or objects to revert."); return
        if revert and not self._ask("Lookdev Rig · Revert", "Restore the assigned source values on "
                                    f"{len(mats) + len(objs)} {'object(s)' if on_obj else 'material(s)'}?"):
            return
        recover = None
        if not revert and not mats and not objs:
            filtered = self.search.text().strip() if on_obj else self.find_row.text().strip() or self.filter_row.currentIndex()
            if filtered and not self._ask("Sync entire asset", "Nothing selected. Sync the whole asset, including hidden rows?"):
                return
            plan = self._run("Check links", lambda: S.recovery_plan(self.rig))
            if plan is None:
                return
            matches, skipped, linked = plan
            if skipped and self.pinned:
                baseline = None
                if self.pinned != self.rig["version"]:
                    def read_baseline():
                        path = dict(self._versions()).get(self.pinned)
                        if not path:
                            raise ValueError("The scene version is unavailable. Restore it before syncing.")
                        return R.load_rig(path)
                    baseline = self._run("Read scene version", read_baseline)
                    if baseline is None:
                        return
                repairs = self._run("Check legacy IDs", lambda: S.converted_id_plan(self.rig, skipped, baseline))
                if repairs is None:
                    return
                if repairs:
                    examples = "\n".join(f"{name}   {old} -> {uid}" for uid, (_, name, old) in list(repairs.items())[:15])
                    prompt = (f"Repair {len(repairs)} converted object IDs in {a} and continue Sync to v{self.rig['version']:03d}?\n"
                              "Names and assigned material names match the master.\n\n"
                              f"{examples}\n\nID repair is a separate undo step. Sync keeps local overrides.")
                    if not self._ask("Lookdev Rig · Repair object IDs", prompt) or self._scene_changed():
                        return
                    log = self._run("Repair IDs", lambda: S.repair_converted_ids(self.rig, repairs, baseline))
                    if not log:
                        return
                    self._report(log)
                    plan = self._run("Recheck links", lambda: S.recovery_plan(self.rig))
                    if plan is None:
                        return
                    matches, skipped, linked = plan
            if matches:
                total = len(self.rig["objects"])
                examples = ", ".join(str(n.name) for n in list(matches.values())[:3])
                prompt = (f"{self.ctx['shot']}  /  {a}\n\n"
                          f"Relink {len(matches)} objects by unique name and sync their materials?\n"
                          f"{examples}\n\nAlready linked: {linked} of {total}. "
                          f"Unmatched or protected: {total-linked-len(matches)}.\n"
                          "Extra objects stay untouched. Published IDs will be restored on matching objects.")
                refs = sum(S._xref_node(n) for n in matches.values())
                if refs:
                    prompt += (f"\n\n{refs} of them come from an XRef: the material is assigned in this scene. "
                               "The .max they come from doesn't change.")
                if not self._ask("Lookdev Rig · Relink & Sync", prompt) or self._scene_changed():
                    return
                recover = set(matches)
            elif not linked and not S.local_nodes(a, self.rig):
                self._warn(f"No object of this scene has the name of a part of {a}"
                           + (f" ({len(skipped)} names are repeated or belong to another asset)" if skipped else "") + ".\n\n"
                           "Select the objects in the viewport and use Match by name…, or right-click a material › "
                           "Apply to the selection. No materials changed.")
                return
        elif not S.asset_nodes(a):
            self._warn("Clear the row selection and use Sync to relink the imported asset first.")
            return
        preload = False
        # Read edits made in Slate since the last refresh against the actual scene version.
        if not revert and self.pinned:
            def remember():
                nonlocal preload
                path = dict(self._versions()).get(self.pinned)
                if not path:
                    raise ValueError("The scene version is unavailable. Restore it before syncing.")
                current=S.compose_materials(self.ctx,R.load_rig(path),self.rig.get(S.LINKS,{}))
                linked,flat,_=S.read_asset(a)
                edits=R.diff(current,linked,flat,S.get_overrides(a))
                S.keep_overrides(a,edits)
                # A changed graph must be cached as a whole, not reduced to scalar values.
                local=S.get_overrides(a)
                for row in edits["materials"]:
                    if row["status"]==R.REBUILD:
                        local["mats"][row["name"]]=[S.LOCAL_GRAPH]
                S.set_overrides(a,local)
                if not objs:
                    preload = any(name in flat and (not mats or name in mats)
                                  and S.LOCAL_GRAPH not in local["mats"].get(name, [])
                                  and R.mat_changes(want, flat[name])[1]
                                  for name, want in self.rig["materials"].items())
                return True
            if not self._run("Read local edits",remember):
                return
        shot = R.load_shot_setup(self._shot_path())
        if shot:
            shot["_local_library"] = S._cache_path(self._shot_path())
        out = self._run("Sync", lambda: S.sync(self.rig, self.rig_path, materials=mats or (None if not objs else []),
                                               objects=objs or (None if not mats else []), revert=revert, shot=shot, recover=recover, preload=preload))
        if out:
            if any(line.strip().startswith("!") for line in out[2]):
                self._report(out[2])
                self._warn("Sync reported warnings. The version stayed unchanged. Check F11.")
                return
            partial = bool(mats or objs)
            keep_pin = partial and self.pinned != self.rig["version"]
            if keep_pin:
                if self.pinned:
                    self._save_shot(dict(self.rig,version=self.pinned))
            else:
                self.pinned = int(self.rig.get("version", 0)) or self.pinned
                self._save_shot()
                self._asset_changed()
            # _asset_changed already rebuilt both trees and read every material.
            self._report(out[2], refresh=keep_pin)
            print("[Lookdev Rig] Sync finished, panel refreshed")

    def _revert(self):
        self._sync(revert=True)

    # ── a shot's pieces to the asset ──
    def _menu(self, tree, pos):
        m = QtWidgets.QMenu(self)
        rows = self._sel_rows(tree, self.d["materials"] if tree is self.t_mat else self.d["objects"])
        nxt = (self._versions() or [(0, None)])[-1][0] + 1
        if tree is self.t_mat:
            share = m.addAction("Publish overrides for other shots…",self._share_selected)
            share.setEnabled(bool(rows and self.rig and self.pinned==self.rig["version"]))
        pub = [r for r in rows if r["status"] != "missing"]
        act = m.addAction(f"Publish selected to master (v{nxt:03d})…",
                          lambda: self._publish_piece(materials=[r["name"] for r in pub] if tree is self.t_mat else None,
                                                      objects=[r["id"] for r in pub] if tree is self.t_obj else None))
        act.setEnabled(bool(pub) and self.rig is not None)
        m.addSeparator()
        if tree is self.t_obj:
            m.addAction("Select in the viewport", self._select_in_scene)
            master_ids = {o["id"] for o in (self.rig or {}).get("objects",[])}
            remove = m.addAction("Remove from master…", lambda:self._remove_master(rows))
            remove.setEnabled(bool(rows and all(r["id"] in master_ids for r in rows)))
        else:
            a1 = m.addAction("Select in the viewport", self._select_material_objects); a1.setEnabled(bool(rows))
            a2 = m.addAction("Open in the Material Editor", lambda: self._edit_materials([r["name"] for r in rows][:1]))
            a2.setEnabled(bool(rows))
            m.addSeparator()
            n = len(self._selection())
            a3 = m.addAction(f"Apply to the {n} selected object{'s' if n != 1 else ''}" if n else "Apply to the selection",
                             lambda: self._apply_to_selection(rows[0]["name"]))
            a3.setEnabled(bool(n and len(rows) == 1 and self.rig and rows[0]["name"] in self.rig["materials"]))
        if getattr(self, "_test_menu", None) is not None:
            self._test_menu = [x.text() for x in m.actions() if x.isEnabled() and x.text()]
            return
        m.exec(tree.viewport().mapToGlobal(pos))

    def _remove_master(self, rows):
        if not rows or not self._source_ready():
            self._warn("Select the scene version before removing master entries.")
            return
        latest = R.latest(self.root,self._asset())
        if not latest or latest[0]!=self.pinned:
            self._warn("Update to the latest version before removing entries from the master.")
            return
        ids = {r["id"] for r in rows}
        names = [o["name"] for o in self.rig["objects"] if o["id"] in ids]
        msg = (f"Remove {len(names)} object(s) from {self._asset()} in v{latest[0]+1:03d}?\n\n"
               + "\n".join(names[:15]) +
               "\n\nThis changes the shared master for every shot. Scene geometry and previous versions stay intact. "
               "To add an object back, publish its assignment explicitly.")
        if not self._ask("Remove from master",msg) or self._scene_changed():
            return
        out = self._run("Remove from master",lambda:S.remove_from_master(
            self.root,latest[1],self._asset(),ids,self.ctx["shot"]))
        if out:
            published = R.load_rig(out[1])
            published[S.LINKS] = {k:v for k,v in self.rig.get(S.LINKS,{}).items() if k in published["materials"]}
            self._save_shot(published)
            self._asset_changed()
            self._report(out[2])

    def _publish_piece(self, materials=None, objects=None):
        if self._scene_changed():
            return
        vers = self._versions()
        if not vers:
            return
        latest_v, latest_p = vers[-1]
        if not self._source_ready() or self.pinned not in dict(vers) or getattr(self,"_xref",None):
            self._warn("Select the version currently in the scene. Sync unlinked assets or make XRef materials local first.")
            return
        stale = self.pinned != latest_v
        if stale:
            def compare():
                latest=R.load_rig(latest_p)
                incoming=set(materials or ())
                if objects:
                    # Publishing a new assignment can implicitly add its material.
                    incoming.update(o["material"] for o in S.read_objects(self._asset())
                                    if o["id"] in objects and o["material"] not in latest["materials"])
                return S.selection_conflicts(R.load_rig(dict(vers)[self.pinned]),latest,incoming,objects)
            conflicts=self._run("Check publication",compare)
            if conflicts is None:
                return
            if conflicts:
                self._warn(f"Changed in the master since v{self.pinned:03d}: "+", ".join(conflicts[:12])+
                           "\nReview Update first or publish only the other entries.")
                return
        what = list(materials or []) + [r["name"] for r in self.d["objects"] if r["id"] in set(objects or [])]
        if not self._ask("Lookdev Rig · Publish", f"Publish to {self._asset()} as v{latest_v + 1:03d}?\n\n  " +
                         "\n  ".join(what[:20]) + "\n\nOnly these go; the rest of this shot stays as it is. "
                         "Other shots get them with Update." +
                         (f"\nThis scene stays on v{self.pinned:03d} until you update." if stale else "")) or self._scene_changed():
            return
        out = self._run("Publish", lambda: S.publish_piece(self.root, latest_p, self._asset(), materials=materials,
                                                           objects=objects, shot=self.ctx["shot"] if self.ctx else "",
                                                           texture_root=self._texture_root()))
        if out:
            if stale:
                # Publishing a piece did not apply the other changes to this scene.
                self._asset_changed()
                self._report(out[2])
                return
            self.pinned = out[0]
            published = R.load_rig(out[1])
            published[S.LINKS] = {n:r for n,r in self.rig.get(S.LINKS,{}).items() if n not in (materials or ())}
            self._save_shot(published)
            self._asset_changed()
            self._report(out[2])

    # ── update: pick what comes ──
    def _update(self):
        if self._scene_changed():
            return
        if not S.asset_nodes(self._asset()):
            self._warn("Use Sync first to restore object links in this scene, then Update.")
            return
        vers = self._versions()
        if not vers or not self.pinned:
            return
        if self.pinned not in dict(vers):
            self._warn("The original version is unavailable. Recover it before updating.")
            return
        latest_v, latest_p = vers[-1]
        old_p = dict(vers).get(self.pinned)
        new = R.load_rig(latest_p)
        old = R.load_rig(old_p) if old_p else None
        if self.rig is None:
            self._warn("Refresh to load the current sources before updating.")
            return
        links = self.rig.get(S.LINKS,{})
        if links:
            pair = self._run("Read linked materials",lambda:(S.compose_materials(self.ctx,new,links),S.compose_materials(self.ctx,old,links)))
            if not pair:
                return
            new,old = pair
        pending = S.get_overrides(self._asset())
        if old:
            current = self._run("Read shot",lambda:S.read_asset(self._asset()))
            if current is None:
                return
            objects,flat,_ = current
            edits = R.diff(old,objects,flat,S.get_overrides(self._asset()))
            for row in edits["objects"]:
                if row["status"]==R.CHANGED:
                    pending["assign"].append(row["id"])
            for row in edits["materials"]:
                if row["status"]==R.REBUILD:
                    pending["mats"][row["name"]] = [S.LOCAL_GRAPH]
                elif row["status"]==R.CHANGED:
                    pending["mats"].setdefault(row["name"],[]).extend(row["changed"])
        changes = R.rig_changes(old, new)
        ovr = pending
        self._conflicts = set()
        items = []
        for c in changes:
            if c["kind"] == "material":
                text = f"Material {c['name']}: " + ("new" if c["status"] == "added" else ", ".join(c["keys"][:6]) +
                                                   (" …" if len(c["keys"]) > 6 else ""))
            else:
                text = f"Object {c['name']}: " + {"added": f"joins the asset ({c['keys'][0] or '—'})",
                                                  "changed": f"gets {c['keys'][0] or '—'}",
                                                  "removed": "left the asset"}[c["status"]]
            sid = c["kind"][0] + ":" + c["id"]
            mine=set(ovr["mats"].get(c["id"],[]))
            if (c["kind"]=="material" and (S.LOCAL_GRAPH in mine or mine.intersection(c["keys"]))) or (
                    c["kind"]=="object" and c["id"] in ovr["assign"]):
                self._conflicts.add(sid)
                text += "  ·  local override"
            items.append((sid, text, c["status"] != "removed"))
        skip = self._pick_update(f"Update {self._asset()} from v{self.pinned:03d} to v{latest_v:03d}"
                                 f"  (from {(new.get('source') or {}).get('shot') or '?'})", items)
        if skip is None:
            return
        if self._scene_changed():
            return
        out = self._run("Update",lambda:S.update_version(new,latest_p,self._shot_path(),changes,skip,self.ctx["shot"],pending))
        if out:
            self.pinned = latest_v
            self._asset_changed()
            out[2][0] += f"  ·  {len(skip)} kept in this shot"
            self._report(out[2])

    def _pick_update(self, title, items):
        if getattr(self, "_test_update_skip", None) is not None:
            self._update_items = items
            return set(self._test_update_skip)
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Lookdev Rig · Update")
        v = QtWidgets.QVBoxLayout(dlg)
        lb = QtWidgets.QLabel(title); lb.setWordWrap(True); v.addWidget(lb)
        lst = QtWidgets.QListWidget(); lst.setMinimumSize(560, 260)
        for iid, text, chk in items:
            it = QtWidgets.QListWidgetItem(text); it.setData(QtCore.Qt.UserRole, iid)
            if chk:
                it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable); it.setCheckState(QtCore.Qt.Unchecked if iid in self._conflicts else QtCore.Qt.Checked)
            else:
                it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEnabled)
            lst.addItem(it)
        v.addWidget(lst)
        v.addWidget(_label("Checked changes use the published source. Unchecked items keep this shot’s version. Check a local override to replace it.", "dim", True))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) != QtWidgets.QDialog.Accepted:
            return None
        return {lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())
                if (lst.item(i).flags() & QtCore.Qt.ItemIsUserCheckable) and lst.item(i).checkState() != QtCore.Qt.Checked}

    # ── scope / folder / delete ──
    def _move_scope(self):
        a = self._asset()
        if not (a and self.scope and self.ctx):
            return
        to = R.SEQUENCE if self.scope == R.PROJECT else R.PROJECT
        dest = self.ctx["project_root"] if to == R.PROJECT else self.ctx["seq_root"]
        if not dest:
            return
        if not self._ask("Lookdev Rig · Move", f"Move {a} (every version) to " +
                         (f"the project {self.ctx['project']} — every sequence sees it?" if to == R.PROJECT else
                          f"sequence {self.ctx['seq']} — only this sequence sees it (kept in {self.ctx['seq_master']})?")):
            return
        if self._run("Move", lambda: R.move_asset(a, self.root, dest)) is not None:
            self.refresh()
            self.sum_lbl.setText(f"{a} is now the {'project' if to == R.PROJECT else 'sequence'}'s")

    def _open_folder(self):
        if self.root and self._asset():
            p = os.path.join(self.root, R.safe_name(self._asset()))
            if os.path.isdir(p):
                os.startfile(p)  # noqa: S606 — Windows

    def _delete_asset(self):
        a = self._asset()
        if not a:
            return
        if not self._ask("Lookdev Rig · Delete", f"Delete {a}: every version and this shot's setup file, and take its tags "
                         "off this scene's objects? (Other shots keep their materials; their setup files stay.)"):
            return
        if self.root:
            R.delete_asset(self.root, a, [p for p in [self._shot_path()] if p])
        S.untag_nodes(S.asset_nodes(a))
        self.refresh()
        self.sum_lbl.setText(f"{a} deleted")
