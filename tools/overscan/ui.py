# -*- coding: utf-8 -*-
"""
Overscan — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Overscan).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, menu_icon, rt…) without importing
them, and its classes are reached from the toolbar as before. Not meant to be run on its own.
"""

class OverscanDialog(StmToolDialog):
    """Overscan: more pixels around the frame, the camera sees more, the image keeps its size and place.
    Free / Target cameras widen their FOV; Physical / V-Ray keep the focal length and widen the film back."""

    def __init__(self, parent=None):
        super().__init__(G_OVERSCAN, "Overscan",
                         "Adds pixels around the frame. The camera sees more, so the original image keeps "
                         "its size and place — Free / Target widen the FOV, Physical / V-Ray the film back.", parent)
        c = self.card("Now")
        row = QtWidgets.QHBoxLayout()
        self.cur_lbl = self.label("", "value_big"); row.addWidget(self.cur_lbl); row.addStretch()
        self.cam_lbl = self.label("", "value"); row.addWidget(self.cam_lbl)
        c.addLayout(row)

        c = self.card("Overscan")
        chips = QtWidgets.QHBoxLayout(); chips.setSpacing(6)
        for pct in (2, 5, 10, 15, 20):
            b = QtWidgets.QPushButton(f"+{pct}%"); b.setObjectName("chip"); b.setAutoDefault(False)
            b.setToolTip(f"Adds {pct}% to width and height (even pixels)")
            b.clicked.connect(lambda c_=False, p=pct: self._add_percent(p))
            chips.addWidget(b)
        chips.addStretch()
        c.addLayout(chips)
        seg = QtWidgets.QHBoxLayout(); seg.setSpacing(0)
        self.mode_add = QtWidgets.QPushButton("Add pixels"); self.mode_abs = QtWidgets.QPushButton("Final size")
        grp = QtWidgets.QButtonGroup(self)
        for b in (self.mode_add, self.mode_abs):
            b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False); grp.addButton(b); seg.addWidget(b)
        self.mode_add.setChecked(True)
        seg.addStretch()
        c.addLayout(seg)
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.sp_w = QtWidgets.QSpinBox(); self.sp_h = QtWidgets.QSpinBox()
        for sp in (self.sp_w, self.sp_h):
            sp.setRange(-32000, 32000); sp.setMinimumWidth(110); sp.setAccelerated(True)
        self.chk_lock = QtWidgets.QCheckBox("Keep aspect")
        self.chk_lock.setToolTip("Height follows width with the current aspect")
        grid.addWidget(self.label("Width", "field_lbl"), 0, 0); grid.addWidget(self.sp_w, 0, 1)
        grid.addWidget(self.label("Height", "field_lbl"), 1, 0); grid.addWidget(self.sp_h, 1, 1)
        grid.addWidget(self.chk_lock, 0, 2)
        grid.setColumnStretch(3, 1)
        c.addLayout(grid)
        self.res_lbl = self.label("", "result")
        c.addWidget(self.res_lbl)

        c = self.card("Camera")
        self.chk_keep = QtWidgets.QCheckBox("Work on a copy  (CAM_overscan) — the original stays as it is")
        self.chk_keep.setChecked(True)
        self.chk_key = QtWidgets.QCheckBox("Key the change at the current frame")
        self.chk_key.setToolTip("Sets the new FOV / film back with Auto Key at the current frame")
        c.addWidget(self.chk_keep); c.addWidget(self.chk_key)

        self.foot.addWidget(self.flat_button("Reset", self._reset, "Back to the current render size, nothing added"))
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.foot.addWidget(self.main_button("Overscan", self._apply))

        self.mode_add.toggled.connect(self._mode_changed)
        self.sp_w.valueChanged.connect(self._w_changed)
        self.sp_h.valueChanged.connect(self._update)
        self.chk_lock.toggled.connect(self._update)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh_now); self._timer.start(700)
        self._reset()
        self.resize(460, self.sizeHint().height())

    # current render size and the camera that will change
    @staticmethod
    def _size():
        return int(rt.renderWidth), int(rt.renderHeight)

    @staticmethod
    def _target_cam():
        try:
            cam = rt.viewport.getCamera()
            if cam is not None:
                return cam, "viewport"
        except Exception:
            pass
        try:
            sel = list(rt.selection)
            if len(sel) == 1 and rt.superClassOf(sel[0]) == rt.camera:
                return sel[0], "selected"
        except Exception:
            pass
        return None, ""

    def _refresh_now(self):
        w, h = self._size()
        self.cur_lbl.setText(f"{w} × {h}   ·   {w / float(h):.3f}")
        cam, how = self._target_cam()
        self.cam_lbl.setText(f"{cam.name}  ({how})" if cam is not None else "No camera — look through one or select it")
        self._update()

    def _reset(self):
        self.mode_add.setChecked(True)
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        self.sp_w.setValue(0); self.sp_h.setValue(0)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._refresh_now()

    def _mode_changed(self, add):
        w, h = self._size()
        nw, nh = self._final(not add)          # the values still follow the previous mode
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        if add:
            self.sp_w.setValue(nw - w); self.sp_h.setValue(nh - h)
        else:
            self.sp_w.setValue(nw); self.sp_h.setValue(nh)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._update()

    def _w_changed(self, v):
        if self.chk_lock.isChecked():
            w, h = self._size()
            nw = (w + v) if self.mode_add.isChecked() else v
            nh = int(round(nw * h / float(w)))
            self.sp_h.blockSignals(True)
            self.sp_h.setValue(nh - h if self.mode_add.isChecked() else nh)
            self.sp_h.blockSignals(False)
        self._update()

    def _add_percent(self, pct):
        w, h = self._size()
        aw = int(round(w * pct / 100.0 / 2.0)) * 2
        ah = int(round(h * pct / 100.0 / 2.0)) * 2
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        if self.mode_add.isChecked():
            self.sp_w.setValue(aw); self.sp_h.setValue(ah)
        else:
            self.sp_w.setValue(w + aw); self.sp_h.setValue(h + ah)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._update()

    def _final(self, add=None):
        w, h = self._size()
        if self.mode_add.isChecked() if add is None else add:
            return w + self.sp_w.value(), h + self.sp_h.value()
        return self.sp_w.value(), self.sp_h.value()

    def _update(self, *a):
        w, h = self._size()
        nw, nh = self._final()
        if nw <= 0 or nh <= 0:
            self.res_lbl.setText("The size has to be greater than 0"); return
        self.res_lbl.setText(f"→  {nw} × {nh}    ·    +{nw - w} × +{nh - h} px    ·    the camera sees {nw / float(w):.3f}× wider")

    def _apply(self):
        cam, how = self._target_cam()
        if cam is None:
            QtWidgets.QMessageBox.warning(self, "Overscan", "Select a camera or look through one in the active viewport.")
            return
        w, h = self._size()
        nw, nh = self._final()
        if nw <= 0 or nh <= 0:
            QtWidgets.QMessageBox.warning(self, "Overscan", "The size has to be greater than 0.")
            return
        factor = nw / float(w)
        try:
            with pymxs.undo(True, "STM Overscan"):
                if self.chk_keep.isChecked():
                    new = rt.copy(cam)
                    new.name = str(cam.name) + "_overscan"
                    if how == "viewport":
                        rt.viewport.setCamera(new)
                    cam = new
                with pymxs.animate(self.chk_key.isChecked()):
                    overscan_camera(cam, factor)
                rt.renderWidth, rt.renderHeight = nw, nh
            rt.redrawViews()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Overscan", f"Could not apply the overscan:\n\n{e}")
            return
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            tb._set_status(f"Overscan {nw}×{nh}", "#70aa70", f"{cam.name}: {w}×{h} → {nw}×{nh} (×{factor:.3f})")
        self._reset()


def overscan_camera(cam, factor):
    """Makes the camera see `factor` times wider without moving the original frame:
    Physical / V-Ray → wider film back (focal unchanged), and with Specify FOV on, where the film doesn't change
    the view, also a wider FOV; Free / Target → wider FOV."""
    wider = lambda fov: math.degrees(2 * math.atan(math.tan(math.radians(float(fov)) / 2.0) * factor))
    physical = getattr(cam, "film_width_mm", None) is not None
    vray = not physical and getattr(cam, "film_width", None) is not None and getattr(cam, "focal_length", None) is not None
    if not (physical or vray):
        cam.fov = wider(cam.fov)
        return
    fov = wider(cam.fov) if getattr(cam, "specify_fov", False) else None      # read before the film changes
    if physical:
        cam.film_width_mm = float(cam.film_width_mm) * factor
    else:
        cam.film_width = float(cam.film_width) * factor
    # The lens shift is a fraction of the film: divided by the factor it stays the same offset in mm.
    # V-Ray: the Shift spinners answer to *_offset; *_shift is the same parameter or the Tilt, so never both.
    for axis in ("horizontal", "vertical"):
        p = axis + "_shift"
        if not physical and getattr(cam, axis + "_offset", None) is not None:
            p = axis + "_offset"
        v = float(getattr(cam, p, 0.0) or 0.0)
        if v:
            setattr(cam, p, v / factor)
    if fov is not None:
        cam.fov = fov
