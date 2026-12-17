# -*- coding: utf-8 -*-
"""
Super Attach — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Super Attach).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, menu_icon, rt…) without importing
them, and its classes are reached from the toolbar as before. Not meant to be run on its own.
"""

class SuperAttachDialog(StmToolDialog):
    """Front end of tools/superattach/superattach.ms (its STM_SA_run / STM_SA_normals do the work)."""
    CFG = os.path.join(PIPE_DIR, "superattach.json")

    def __init__(self, parent=None):
        super().__init__(G_ATTACH, "SuperAttach",
                         "Attaches the selected objects into one mesh — or one per material — "
                         "split into parts of up to 1000 materials so none is lost.", parent)
        path = PATH_SUPERATTACH
        rt.execute("global STM_SA_NoDialog = true")
        try:
            rt.fileIn(path)
        finally:
            rt.execute("STM_SA_NoDialog = false")      # run on its own, the script opens its dialog again
        cfg = {}
        try:
            with open(self.CFG, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            pass

        c = self.card("Selection")
        row = QtWidgets.QHBoxLayout()
        self.sel_lbl = self.label("", "value_big"); row.addWidget(self.sel_lbl)
        row.addStretch()
        self.sel_sub = self.label("", "value"); row.addWidget(self.sel_sub)
        c.addLayout(row)

        c = self.card("Create")
        self.seg_type = self._segment(c, ["Editable Poly", "Editable Mesh", "Splines / Shapes"], int(cfg.get("type", 1)))
        c = self.card("Attach")
        self.seg_method = self._segment(c, ["All in one mesh", "One per material"], int(cfg.get("method", 1)))
        self.chk_shapes = QtWidgets.QCheckBox("Include renderable shapes")
        self.chk_shapes.setToolTip("Splines with 'Enable in renderer' are attached as their render mesh")
        self.chk_shapes.setChecked(bool(cfg.get("shapes", False)))
        self.chk_layer = QtWidgets.QCheckBox("Put the result in a new layer (named after it)")
        self.chk_layer.setChecked(bool(cfg.get("layer", False)))
        c.addWidget(self.chk_shapes); c.addWidget(self.chk_layer)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.sp_seq = QtWidgets.QSpinBox(); self.sp_seq.setRange(1, 10000); self.sp_seq.setValue(int(cfg.get("seq", 300)))
        self.sp_seq.setMinimumWidth(90)
        row.addWidget(self.label("Objects per part", "field_lbl")); row.addWidget(self.sp_seq); row.addStretch()
        c.addLayout(row)
        c.addWidget(self.label("Lower it if memory runs out. Memory is freed after each part, so a selection "
                               "bigger than one part can't be undone. Cancel in the progress bar (or Escape) stops it.", "hint"))
        for w in c.parentWidget().findChildren(QtWidgets.QLabel):
            if w.objectName() == "hint": w.setWordWrap(True)

        c = self.card("Normals — one object")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.btn_spec = self.flat_button("Specify", lambda: self._normals("specify"),
                                         "Edit Normals › Specify on every normal, then collapses (Editable Poly)")
        self.btn_reset = self.flat_button("Reset", lambda: self._normals("reset"),
                                          "Edit Normals › Reset on every normal, then collapses (Editable Poly)")
        row.addWidget(self.btn_spec); row.addWidget(self.btn_reset); row.addStretch()
        c.addLayout(row)

        self.info = self.label("", "result"); self.info.setWordWrap(True)
        self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.btn_attach = self.main_button("Attach", self._attach)
        self.foot.addWidget(self.btn_attach)

        for b in self.seg_type.buttons(): b.toggled.connect(self._type_changed)
        self._type_changed()
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh); self._timer.start(500)
        self._refresh()
        self.resize(470, self.sizeHint().height())

    def _segment(self, layout, labels, current):
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        grp = QtWidgets.QButtonGroup(self)
        for i, t in enumerate(labels, 1):
            b = QtWidgets.QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False)
            grp.addButton(b, i); row.addWidget(b)
            if i == current: b.setChecked(True)
        if grp.checkedId() < 1: grp.button(1).setChecked(True)
        row.addStretch()
        layout.addLayout(row)
        return grp

    def _type_changed(self, *a):
        shapes = self.seg_type.checkedId() == 3
        for b in self.seg_method.buttons(): b.setEnabled(not shapes)
        self.chk_shapes.setEnabled(not shapes)

    def _refresh(self):
        try:
            sel = list(rt.selection)
        except Exception:
            sel = []
        geo = sum(1 for o in sel if rt.superClassOf(o) == rt.GeometryClass)
        shp = sum(1 for o in sel if rt.superClassOf(o) == rt.Shape)
        self.sel_lbl.setText(f"{len(sel)} object{'s' if len(sel) != 1 else ''}")
        parts = []
        if geo: parts.append(f"{geo} geometry")
        if shp: parts.append(f"{shp} shape{'s' if shp != 1 else ''}")
        other = len(sel) - geo - shp
        if other: parts.append(f"{other} other")
        self.sel_sub.setText("  ·  ".join(parts) if parts else "Select the objects to attach")
        self.btn_attach.setEnabled(len(sel) > 0)
        one_geo = len(sel) == 1 and geo == 1
        self.btn_spec.setEnabled(one_geo); self.btn_reset.setEnabled(one_geo)

    def _save_cfg(self):
        try:
            os.makedirs(PIPE_DIR, exist_ok=True)
            with open(self.CFG, "w", encoding="utf-8") as f:
                json.dump({"type": self.seg_type.checkedId(), "method": self.seg_method.checkedId(),
                           "shapes": self.chk_shapes.isChecked(), "layer": self.chk_layer.isChecked(),
                           "seq": self.sp_seq.value()}, f, indent=2)
        except Exception:
            pass

    def _attach(self):
        self._save_cfg()
        method = 1 if self.seg_type.checkedId() == 3 else self.seg_method.checkedId()
        try:
            with pymxs.undo(True, "STM_SuperAttach"):
                msg = str(rt.STM_SA_run(self.seg_type.checkedId(), method, self.chk_shapes.isChecked(),
                                        self.chk_layer.isChecked(), self.sp_seq.value()))
        except Exception as e:
            msg = f"Error: {e}"
        self.info.setText(msg)
        rt.redrawViews()
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            ok = not msg.startswith(("Error", "Cancelled", "Select"))
            tb._set_status("Attached" if ok else msg[:22], "#70aa70" if ok else "#d4a017", msg)
        self._refresh()

    def _normals(self, mode):
        try:
            msg = str(rt.STM_SA_normals(rt.Name(mode)))
        except Exception as e:
            msg = f"Error: {e}"
        self.info.setText(msg)
        rt.redrawViews()
