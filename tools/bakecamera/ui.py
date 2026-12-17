# -*- coding: utf-8 -*-
"""
Bake Camera — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Bake Camera).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, menu_icon, rt…) without importing
them, and its classes are reached from the toolbar as before. Not meant to be run on its own.
"""

class BakeCameraDialog(StmToolDialog):
    """Front end of tools/bakecamera/bakecamera.ms (its functions do the bake)."""

    def __init__(self, parent=None):
        super().__init__(G_BAKECAM, "Bake Camera",
                         "Copies any camera — an Alembic from Nuke, constrained, linked, on a path, a target "
                         "camera — into a native camera with a key per frame.", parent)
        rt.execute("global STM_BakeCam_NoDialog = true")
        try:
            rt.fileIn(PATH_BAKE_CAM)
        finally:
            rt.execute("STM_BakeCam_NoDialog = false")   # run on its own, the script opens its dialog again
        self._ini = str(rt.STM_BakeCam_ini)

        c = self.card("Source")
        self.src_lbl = self.label("", "value_big"); c.addWidget(self.src_lbl)
        self.src_sub = self.label("", "hint"); c.addWidget(self.src_sub)

        c = self.card("Bake to")
        self.cb_type = QtWidgets.QComboBox()
        self._types = [(str(x[0]), str(x[1])) for x in rt.STM_BakeCam_types()]
        for label, _ in self._types:
            self.cb_type.addItem(label)
        last = str(rt.getINISetting(self._ini, "Bake", "Type"))
        ids = [t for _, t in self._types]
        self.cb_type.setCurrentIndex(ids.index(last) if last in ids else 0)
        self.sp_film = QtWidgets.QDoubleSpinBox(); self.sp_film.setRange(1, 200); self.sp_film.setDecimals(2)
        self.sp_film.setSuffix(" mm"); self.sp_film.setValue(float(rt.GetRendApertureWidth()))
        self.sp_film.setToolTip("Physical / V-Ray: film width of the new camera. The FOV is kept; the focal length comes from it")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        row.addWidget(self.cb_type, 1); row.addWidget(self.label("Film width", "field_lbl")); row.addWidget(self.sp_film)
        c.addLayout(row)

        c = self.card("Frames")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.sp_s = QtWidgets.QSpinBox(); self.sp_e = QtWidgets.QSpinBox()
        for sp in (self.sp_s, self.sp_e):
            sp.setRange(-100000, 100000); sp.setMinimumWidth(90)
        row.addWidget(self.label("Start", "field_lbl")); row.addWidget(self.sp_s)
        row.addWidget(self.label("End", "field_lbl")); row.addWidget(self.sp_e)
        row.addStretch()
        row.addWidget(self.flat_button("Animation range", self._anim_range))
        c.addLayout(row)

        c = self.card("Options")
        self.chk_scale = QtWidgets.QCheckBox("Remove scale from the transform"); self.chk_scale.setChecked(True)
        self.chk_scale.setToolTip("An Alembic from Nuke can bring a scale on the camera node; the baked camera keeps position and rotation only")
        self.chk_bkg = QtWidgets.QCheckBox("Viewport backgrounds off while reading")
        self.chk_bkg.setToolTip("An animated background loads one image per frame and makes it slow; they come back after")
        self.chk_bkg.setChecked(str(rt.getINISetting(self._ini, "Bake", "NoBkg")) != "false")
        self.chk_fast = QtWidgets.QCheckBox("Fast: no viewport redraw")
        self.chk_fast.setToolTip("Much faster. Check the FOV of a zooming camera after: if it comes out constant, bake again without Fast")
        self.chk_fast.setChecked(str(rt.getINISetting(self._ini, "Bake", "Fast")) == "true")
        for w in (self.chk_scale, self.chk_bkg, self.chk_fast):
            c.addWidget(w)

        self.info = self.label("", "result"); self.info.setWordWrap(True)
        self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.bake_btn = self.main_button("Bake", self._bake)
        self.foot.addWidget(self.bake_btn)

        self.cb_type.currentIndexChanged.connect(self._type_changed)
        self.chk_bkg.toggled.connect(lambda v: rt.setINISetting(self._ini, "Bake", "NoBkg", "true" if v else "false"))
        self.chk_fast.toggled.connect(lambda v: rt.setINISetting(self._ini, "Bake", "Fast", "true" if v else "false"))
        self._anim_range()
        self._type_changed()
        self._last_src = None
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh_source); self._timer.start(600)
        self._refresh_source()
        self.resize(480, self.sizeHint().height())

    def _type_changed(self, *a):
        tid = self._types[self.cb_type.currentIndex()][1]
        self.sp_film.setEnabled(tid != "free")
        rt.setINISetting(self._ini, "Bake", "Type", tid)

    def _anim_range(self):
        self.sp_s.setValue(int(round(float(rt.animationRange.start.frame))))
        self.sp_e.setValue(int(round(float(rt.animationRange.end.frame))))

    def _refresh_source(self):
        try:
            src = rt.STM_BakeCam_source()
        except Exception:
            src = None
        if src is None:
            self.src_lbl.setText("No camera selected")
            self.src_sub.setText("Select a camera, or the Alembic object / hierarchy that holds it")
            self.bake_btn.setEnabled(False)
        else:
            self.src_lbl.setText(str(src.name))
            self.src_sub.setText(str(rt.classOf(src)))
            self.bake_btn.setEnabled(True)
            name = str(src.name)
            if name != self._last_src:          # a physical source gives its film width
                for p in ("film_width_mm", "film_width"):
                    fw = getattr(src, p, None)
                    try:
                        if fw is not None and float(fw) > 0:
                            self.sp_film.setValue(float(fw)); break
                    except Exception:
                        pass
        self._last_src = None if src is None else str(src.name)

    def _bake(self):
        src = rt.STM_BakeCam_source()
        if src is None:
            return
        if self.sp_e.value() < self.sp_s.value():
            QtWidgets.QMessageBox.warning(self, "Bake Camera", "End is before Start."); return
        import time
        t0 = time.time()
        tid = self._types[self.cb_type.currentIndex()][1]
        r = rt.STM_BakeCam_bake(src, rt.Name(tid), self.sp_film.value(), self.sp_s.value(), self.sp_e.value(),
                                self.chk_scale.isChecked(), self.chk_bkg.isChecked(), self.chk_fast.isChecked())
        if r is None:
            self.info.setText("Cancelled: nothing was created"); return
        cam, fov_anim, n = r[0], bool(r[1]), int(r[2])
        self.info.setText(f"{cam.name}: {n} frames, transform{' + FOV keys' if fov_anim else ' (FOV constant)'} — {time.time() - t0:.1f} s")
        rt.select(cam)
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            tb._set_status("Camera baked", "#70aa70", f"{cam.name} from {src.name}, {n} frames")
