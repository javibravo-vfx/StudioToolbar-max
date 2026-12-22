# -*- coding: utf-8 -*-
"""
Lookdev Rig · Shading tab — an asset's materials tracked like Light Rig tracks the lighting.

    Key shot   where the asset is shaded: what you change is the asset — Publish… writes a new version
    Shot       pinned to a version: what you change stays as this shot's override (a value of a material, the
               material an object has); Sync brings the asset, Update a newer version (pick what comes)

Each asset is published in its scope, chosen when it's first published: Project (every sequence) or Sequence (one
sequence, kept in its master shot) — and it can move. Engine: shading.py · rules: shared studio_shading/rig.py.
"""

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
ST_KEY = {"changed": ("Unpublished", C_KEY), "override": ("Unpublished", C_KEY), "new": ("New", C_KEY),
          "rebuild": ("Unpublished", C_KEY), "missing": ("Not here", C_ERR)}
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


class ShadingTab(QtWidgets.QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dlg = dialog
        self.P = _pipeline()
        self.ctx = None
        self.rig = None
        self.rig_path = None
        self.mode = "shot"
        self.pinned = None
        self.scope, self.root = None, None
        self.d = {"objects": [], "materials": []}
        self._busy = False
        self._build()
        QtCore.QTimer.singleShot(0, self.refresh)

    # ── ui ──
    def _build(self):
        self.setStyleSheet(presentation.STYLE)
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
        row = QtWidgets.QHBoxLayout()
        self.shot_lbl = _label("", "value_big"); row.addWidget(self.shot_lbl); row.addStretch()
        self.info_toggle = QtWidgets.QToolButton()
        self.info_toggle.setText("Details")
        self.info_toggle.setCheckable(True)
        storage = QtWidgets.QPushButton("Storage…")
        storage.clicked.connect(lambda: presentation.storage_dialog(self,rt) and self.refresh())
        row.addWidget(storage)
        row.addWidget(self.info_toggle)
        self.badge = _label("", "badge"); row.addWidget(self.badge)
        v.addLayout(row)
        # mode
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        row.addWidget(_label("Working as", "formlabel")); row.addSpacing(8)
        self.b_key = QtWidgets.QPushButton(); self.b_key.setText("Key shot"); self.b_key.setObjectName("seg"); self.b_key.setCheckable(True)
        self.b_key.setToolTip("Where the asset is shaded: what you change is the asset — Publish… writes a new version")
        self.b_shot = QtWidgets.QPushButton(); self.b_shot.setText("Shot"); self.b_shot.setObjectName("seg"); self.b_shot.setCheckable(True)
        self.b_shot.setToolTip("Pinned to a version: what you change here stays as this shot's override")
        self.b_key.clicked.connect(lambda: self._switch_mode("key")); self.b_shot.clicked.connect(lambda: self._switch_mode("shot"))
        row.addWidget(self.b_key); row.addWidget(self.b_shot); row.addSpacing(10)
        self.mode_lbl = _label("", "dim", True); row.addWidget(self.mode_lbl, 1)
        row.addStretch()
        v.addLayout(row)
        v = presentation.card(stack,"Asset")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        row.addWidget(_label("Asset", "formlabel"))
        self.cb_asset = QtWidgets.QComboBox(); self.cb_asset.setMinimumWidth(220)
        self.cb_asset.setToolTip("Assets of this scene and the ones published for this project / sequence")
        self.cb_asset.currentIndexChanged.connect(lambda *_: self._asset_changed())
        row.addWidget(self.cb_asset, 1)
        self.scope_lbl = _label("", "badge"); self.scope_lbl.setToolTip("Where the asset is published")
        row.addWidget(self.scope_lbl)
        row.addWidget(_label("Version", "formlabel"))
        self.cb_ver = QtWidgets.QComboBox(); self.cb_ver.setMinimumWidth(150)
        self.cb_ver.currentIndexChanged.connect(lambda *_: self._ver_changed())
        row.addWidget(self.cb_ver)
        v.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        for text, fn, tip in (("New from selection…", self._new_asset, "The selected objects become an asset (a car: all its parts)"),
                              ("Add selection", self._add_sel, "The selected objects join the asset"),
                              ("Remove selection", self._remove_sel, "The selected objects leave the asset"),
                              ("Select parts", self._select_parts, "Selects the asset's objects in the viewport")):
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
        v.addWidget(self.collect_maps)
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
        row = QtWidgets.QHBoxLayout()
        self.update_lbl = _label(""); self.update_lbl.setStyleSheet(f"color: {C_ACCENT};"); row.addWidget(self.update_lbl, 1)
        self.b_update = QtWidgets.QPushButton("Update…"); self.b_update.clicked.connect(self._update)
        self.b_update.setToolTip("Choose published changes. Local overrides start unchecked.")
        row.addWidget(self.b_update)
        v.addLayout(row)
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
        self._sel_timer.start()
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
        self.source.addItems(["Material source…","Key shot","Local · override","From shot…"])
        self.source.model().item(0).setEnabled(False)
        self.source.setToolTip("Select materials on the pinned version. Key shot and From shot save local edits. Local restores them.")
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
        foot.addStretch()
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(lambda: self.window().close())
        foot.addWidget(close)
        b = QtWidgets.QPushButton("Refresh"); b.clicked.connect(self.refresh); foot.addWidget(b)
        self.b_main = QtWidgets.QPushButton("Sync"); self.b_main.setObjectName("ok_btn"); self.b_main.clicked.connect(self._main)
        self.b_main.setMinimumWidth(110)
        foot.addWidget(self.b_main)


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
        self.source.setVisible(not obj and self.mode=="shot")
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
        return bool(not self._scene_changed() and self.ctx and self.mode=="shot" and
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
        self._read_mode(vers)
        latest = vers[-1][0] if vers else None
        self.cb_ver.blockSignals(True); self.cb_ver.clear()
        for ver, p in reversed(vers):
            tags = [t for t, on in (("latest", ver == latest), ("pinned", self.mode == "shot" and ver == self.pinned)) if on]
            self.cb_ver.addItem(f"v{ver:03d}" + (f"  ({', '.join(tags)})" if tags else ""), p)
        want = self.pinned if (self.mode == "shot" and self.pinned) else latest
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

    def _read_mode(self, vers):
        d = R.load_shot_setup(self._shot_path())
        mode = (d or {}).get("mode")
        pinned = int(d["based_on"]) if d and d.get("based_on") else None
        if mode not in ("key", "shot"):
            if not vers:
                mode = "key"
            else:
                src = (R.load_rig(vers[-1][1]).get("source") or {}).get("shot", "")
                mode = "key" if (self.ctx and src and src.lower() == self.ctx["shot"].lower()) else "shot"
        self.mode, self.pinned = mode, pinned

    def _ver_changed(self):
        self.rig_path = self.cb_ver.currentData()
        self.rig = None
        if self.rig_path:
            try:
                base = R.load_rig(self.rig_path)
                links = (R.load_shot_setup(self._shot_path()) or {}).get(S.LINKS,{}) if self.mode=="shot" else {}
                self.rig = S.compose_materials(self.ctx,base,links)
            except Exception as e:  # noqa: BLE001
                self.t_mat.clear()
                self.t_obj.clear()
                self._check_links()
                self._controls()
                self._warn(f"Could not read {self.rig_path}: {e}")
                return
        self._check_links()
        self.asset_updates = set()
        versions = self._versions()
        if self.mode=="shot" and self.rig and versions and versions[-1][0]>self.rig["version"]:
            try:
                latest = R.load_rig(versions[-1][1])
                self.asset_updates = {c["id"] for c in R.rig_changes(self.rig,latest)
                                      if c["kind"]=="material" and c["id"] not in self.rig.get(S.LINKS,{})}
            except Exception as exc:
                self.update_lbl.setToolTip(str(exc))
        if self.rig:
            src = self.rig.get("source") or {}
            self.info_lbl.setText(f"{len(self.rig['objects'])} objects  ·  {len(self.rig['materials'])} materials  ·  "
                                  f"key shot {src.get('shot') or '?'}  ·  {src.get('user', '?')}  ·  "
                                  f"{str(src.get('date', '')).replace('T', ' ')[:16]}" +
                                  (f"  ·  {self.rig['note']}" if self.rig.get("note") else ""))
        elif self._asset():
            self.info_lbl.setText("Not published yet — Publish… (Key shot) asks whether it's the project's or this sequence's.")
        else:
            self.info_lbl.setText("No asset yet: select the parts of an asset (a car: body, glass, wheels…) and "
                                  "New from selection…")
        self._show_mode()
        self._refresh_diff()

    def _show_mode(self):
        key = self.mode == "key"
        self.b_key.setChecked(key); self.b_shot.setChecked(not key)
        self.badge.setText("KEY SHOT" if key else "SHOT")
        color = "#d4b44a" if key else "#4ec9c9"
        edge = "#806c2c" if key else "#2f7f8f"
        self.badge.setStyleSheet(f"color:{color}; border:1px solid {edge}; border-radius:3px; padding:1px 8px; font-size:8pt; font-weight:600")
        self.mode_lbl.setText("What you change is the asset — Publish… writes a new version" if key else
                              "Pinned to a version — what you change here stays as this shot's override")
        self.b_main.setText("Publish…" if key else "Sync")
        self.b_main.setToolTip("New version of the asset with this shot's materials" if key else
                               "Puts the asset's materials and values back — this shot's overrides stay")
        self.b_revert.setToolTip("Puts the asset's values back on the selected materials / objects" + (
            " (drops what isn't published)" if key else " (drops their overrides)"))
        self.hint.setText(
            "Key shot: shade the asset here. Unpublished = differs from the latest version; Publish… makes it the "
            "asset for every shot. Right-click: select its objects." if key else
            "Select materials to use Key shot, Local or From shot. Local edits stay in this shot. "
            "Right-click to publish a selection.")
        vers = self._versions()
        latest = vers[-1][0] if vers else None
        newer = (not key) and self.pinned and latest and latest > self.pinned
        self.update_lbl.setText(f"v{latest:03d} available — this shot is pinned to v{self.pinned:03d}" if newer else "")
        self.b_update.setVisible(bool(newer)); self.update_lbl.setVisible(bool(newer))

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
        if self.mode == "shot" and self.rig and self.pinned and int(self.rig.get("version", 0)) == self.pinned:
            if any(r["status"] == R.CHANGED for r in self.d["objects"] + self.d["materials"]):
                S.keep_overrides(a, self.d)
                ovr = S.get_overrides(a)
                self.d = R.diff(self.rig, objs, flat, ovr)
                self._save_shot()
        key = self.mode == "key"
        order = {"changed": 0, "rebuild": 1, "missing": 2, "override": 3, "new": 4, "ok": 5}
        for tree, rows, kind in ((self.t_mat, self.d["materials"], "m"), (self.t_obj, self.d["objects"], "o")):
            tree.clear()
            for i, r in sorted(enumerate(rows), key=lambda x: (order[x[1]["status"]], x[1]["name"].lower())):
                text, col = (ST_KEY.get(r["status"]) if key else None) or ST[r["status"]]
                if kind == "m":
                    det = {"missing": "not in this shot — Sync brings it from the .mat",
                           "rebuild": "maps or sub-materials differ — Sync brings it from the .mat (overridden values stay)",
                           "new": "not in the asset" + (" — Publish adds it" if key else "")}.get(r["status"]) or \
                        ", ".join(r["changed"] + [f"{k} (this shot's)" for k in r["overridden"]])
                else:
                    det = {"missing": "not in this shot", "new": f"{r['have'] or '—'}  ·  not in the asset" + (
                        " — Publish adds it" if key else "")}.get(r["status"]) or (
                        r["have"] or "—") + ("" if r["status"] == "ok" else f"  →  {r['want'] or '—'}")
                if kind == "m" and r["name"] in {m for _, m in (getattr(self, "_xref", None) or [])}:
                    text, col, det = "XRef", C_WARN, "comes from an XRef (read-only) — Make materials local"
                it = QtWidgets.QTreeWidgetItem([r["name"], text, det])
                if kind == "m":
                    paths = ovr["mats"].get(r["name"],[])
                    name = r["name"]
                    ref = (self.rig or {}).get(S.LINKS,{}).get(name)
                    local = not key and bool(paths or r["status"] in ("changed","rebuild","new"))
                    source = "%s v%03d"%(ref["shot"],ref["version"]) if ref else "Key shot"
                    it.setText(3,("Local · "+source if ref else "Local") if local else source)
                    it.setToolTip(3,it.text(3))
                    it.setData(0,QtCore.Qt.UserRole+1,2 if local else 3 if ref else 1)
                    flags = ([1] if local else [])+([2] if name in self.pending or name in getattr(self,"asset_updates",set()) else [])+([3] if r["status"]=="missing" else [])
                    it.setData(0,QtCore.Qt.UserRole+2,flags)
                    if S.LOCAL_GRAPH in paths and r["status"]!="missing":
                        it.setText(1,"Override")
                        it.setText(2,"Local material · protected from Sync")
                        col = C_WARN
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
        bits = [f"{sm[k]} {l}" for k, l in (("changed", "changed"), ("rebuild", "maps changed"), ("override", "override"),
                                            ("missing", "missing"), ("new", "new")) if sm[k]]
        if so["missing"]:
            bits.append(f"{so['missing']} missing objects")
        self.tabs.setTabText(0, f"Materials ({len(self.d['materials'])})" + (" ●" if sm["changed"] + sm["rebuild"] + sm["missing"] else ""))
        self.tabs.setTabText(1, f"Objects ({len(self.d['objects'])})" + (" ●" if so["changed"] + so["missing"] else ""))
        self.sum_lbl.setText("  ·  ".join(bits) if bits else ("Everything published" if key else "In step with the asset"))

    def _save_shot(self, rig=None):
        p, rig = self._shot_path(), rig or self.rig
        if not p or rig is None:
            return
        try:
            S.save_shot(p, rig, self._asset(), shot=self.ctx.get("shot", ""), mode=self.mode)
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
            if running:
                self._sel_timer.start()
            try:
                rt.redrawViews()
            except Exception:  # noqa: BLE001
                pass

    def _report(self, log):
        print("[Lookdev Rig]\n  " + "\n  ".join(log))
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
        self.mode = "key"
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
        self.sum_lbl.setText(f"{n} object(s) joined {a}" + (" — Publish… adds them" if self.mode == "key" else
                                                         " — right-click › Publish to the asset adds them for every shot"))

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
        ok = self._run("Material Editor", lambda: S.edit_material(a, names[0]))
        if ok:
            self.sum_lbl.setText(f"{names[0]} in the Material Editor")
        elif ok is False:
            self.sum_lbl.setText(f"{names[0]} isn't in this shot — Sync brings it")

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
            self._last_sel = tuple(sorted(ids))

    # ── mode ──
    def _switch_mode(self, mode):
        if mode == self.mode:
            self._show_mode(); return
        if mode == "shot" and not self._versions():
            self._warn("Publish the asset first: Shot mode is pinned to a version."); self._show_mode(); return
        if mode == "shot":
            vers = self._versions()
            self.pinned = vers[-1][0]
            for i in range(self.cb_ver.count()):
                if self.cb_ver.itemText(i).startswith(f"v{self.pinned:03d}"):
                    self.cb_ver.setCurrentIndex(i)
        self.mode = mode
        self._save_shot()
        self._asset_changed()

    # ── publish ──
    def _main(self):
        return self._publish() if self.mode == "key" else self._sync()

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
            self._warn("Save the scene in a shot of the pipeline and pick an asset first."); return False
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
        vers = self._versions()
        nxt = (vers[-1][0] if vers else 0) + 1
        if getattr(self, "_test_note", None) is not None:
            note = self._test_note
        else:
            note, ok = QtWidgets.QInputDialog.getText(self, "Lookdev Rig · Publish",
                                                      f"{a} v{nxt:03d} ({'project' if scope == R.PROJECT else 'sequence ' + self.ctx['seq']})"
                                                      "\nNote (optional):")
            if not ok:
                return False
        out = self._run("Publish", lambda: S.publish(root, a, scope=scope, note=note, shot=self.ctx["shot"],
                                                     texture_root=self._texture_root()))
        if not out:
            return False
        ver, path, log = out
        self.scope, self.root = scope, root
        self.pinned = ver
        self._save_shot(R.load_rig(path))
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
            if matches:
                total = len(self.rig["objects"])
                examples = ", ".join(str(n.name) for n in list(matches.values())[:3])
                prompt = (f"{self.ctx['shot']}  /  {a}\n\n"
                          f"Relink {len(matches)} objects by unique name and sync their materials?\n"
                          f"{examples}\n\nAlready linked: {linked} of {total}. "
                          f"Unmatched or protected: {total-linked-len(matches)}.\n"
                          "Extra objects stay untouched. Published IDs will be restored on matching objects.")
                if not self._ask("Lookdev Rig · Relink & Sync", prompt) or self._scene_changed():
                    return
                recover = set(matches)
            elif not linked:
                self._warn(f"No unique matches for {a}. Check the scene and object names. "
                           f"Ambiguous or protected: {len(skipped)}. No materials changed.")
                return
        elif not S.asset_nodes(a):
            self._warn("Clear the row selection and use Sync to relink the imported asset first.")
            return
        shot = R.load_shot_setup(self._shot_path())
        if shot:
            shot["_local_library"] = S._cache_path(self._shot_path())
        out = self._run("Sync", lambda: S.sync(self.rig, self.rig_path, materials=mats or (None if not objs else []),
                                               objects=objs or (None if not mats else []), revert=revert, shot=shot, recover=recover))
        if out:
            partial = bool(mats or objs)
            if self.mode=="shot" and partial and self.pinned and self.pinned!=self.rig["version"]:
                self._save_shot(dict(self.rig,version=self.pinned))
            else:
                if self.mode == "shot":
                    self.pinned = int(self.rig.get("version", 0)) or self.pinned
                self._save_shot()
                self._show_mode()
            self._report(out[2])

    def _revert(self):
        self._sync(revert=True)

    # ── a shot's pieces to the asset ──
    def _menu(self, tree, pos):
        m = QtWidgets.QMenu(self)
        rows = self._sel_rows(tree, self.d["materials"] if tree is self.t_mat else self.d["objects"])
        nxt = (self._versions() or [(0, None)])[-1][0] + 1
        if tree is self.t_mat and self.mode=="shot":
            share = m.addAction("Publish overrides for other shots…",self._share_selected)
            share.setEnabled(bool(rows and self.rig and self.pinned==self.rig["version"]))
        pub = [r for r in rows if r["status"] in ("changed", "override", "new", "rebuild")]
        act = m.addAction(f"Publish to the asset (v{nxt:03d})…",
                          lambda: self._publish_piece(materials=[r["name"] for r in pub] if tree is self.t_mat else None,
                                                      objects=[r["id"] for r in pub] if tree is self.t_obj else None))
        act.setEnabled(bool(pub) and self.rig is not None and self.mode == "shot")
        m.addSeparator()
        if tree is self.t_obj:
            m.addAction("Select in the viewport", self._select_in_scene)
        else:
            a1 = m.addAction("Select in the viewport", self._select_material_objects); a1.setEnabled(bool(rows))
            a2 = m.addAction("Open in the Material Editor", lambda: self._edit_materials([r["name"] for r in rows][:1]))
            a2.setEnabled(bool(rows) and all(r["status"] != "missing" for r in rows[:1]))
        if getattr(self, "_test_menu", None) is not None:
            self._test_menu = [x.text() for x in m.actions() if x.isEnabled() and x.text()]
            return
        m.exec(tree.viewport().mapToGlobal(pos))

    def _publish_piece(self, materials=None, objects=None):
        if self._scene_changed():
            return
        vers = self._versions()
        if not vers:
            return
        latest_v, latest_p = vers[-1]
        if self.pinned and self.pinned < latest_v:
            self._warn(f"This shot is on v{self.pinned:03d}; the asset has v{latest_v:03d}. Update first, then publish "
                       "what this shot adds."); return
        what = list(materials or []) + [r["name"] for r in self.d["objects"] if r["id"] in set(objects or [])]
        if not self._ask("Lookdev Rig · Publish", f"Publish to {self._asset()} as v{latest_v + 1:03d}?\n\n  " +
                         "\n  ".join(what[:20]) + "\n\nOnly these go; the rest of this shot stays as it is. "
                         "Other shots get them with Update."):
            return
        out = self._run("Publish", lambda: S.publish_piece(self.root, latest_p, self._asset(), materials=materials,
                                                           objects=objects, shot=self.ctx["shot"] if self.ctx else "",
                                                           texture_root=self._texture_root()))
        if out:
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
            if (c["kind"]=="material" and ovr["mats"].get(c["id"])) or (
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
