# -*- coding: utf-8 -*-
"""
Light Rig — window of the Studio Toolbar for 3ds Max (tab Lights of Shot Rig).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, menu_icon, rt…) without importing
them, and its classes are reached from the toolbar as before. Not meant to be run on its own.
"""

# ── Light Rig ─────────────────────────────────────────────────────────────────
# Engine: tools/lightrig/studio_lightrig_max/scene.py (pymxs) + shared/python/studio_lighting/rig.py
def _lightrig_modules():
    """Imports the Light Rig engine fresh (picks up updates on the studio drive without restarting Max)."""
    shared = os.path.join(os.environ.get("STUDIO_TOOLBAR_ROOT", STUDIO_ROOT), "shared", "python")
    for p in (PATH_LIGHTRIG, shared):
        if p not in sys.path:
            sys.path.insert(0, p)
    for m in [m for m in sys.modules if m.split(".")[0] in ("studio_lightrig_max", "studio_lighting")]:
        sys.modules.pop(m, None)
    from studio_lightrig_max import scene as lr_scene
    from studio_lighting import rig as lr_rig
    return lr_scene, lr_rig


class LightRigRenderControls:
    """Render and project operations shared by both light interfaces."""
    def _build_render_tabs(self):
        page = QtWidgets.QWidget(); c = QtWidgets.QVBoxLayout(page); c.setContentsMargins(0, 8, 0, 0); c.setSpacing(6)
        self.tabs.addTab(page, "Render")
        self.rtree = self._render_tree()
        self.rtree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.rtree.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.rtree.customContextMenuRequested.connect(self._render_menu)
        c.addWidget(self.rtree, 1)
        row = QtWidgets.QHBoxLayout()
        self.rsum_lbl = self.label("", "result"); row.addWidget(self.rsum_lbl, 1)
        row.addWidget(self.flat_button("Keep as this shot's", self._keep_render,
                      "The selected settings stay as they are in this shot (an undistort's resolution, a pass of its "
                      "own…): Sync and a new standard don't touch them. Revert gives them back"))
        c.addLayout(row)
        c.addWidget(self._hint("Choose a render profile or shot to import published settings. Select a version and Sync render "
                              "to apply it to the active quality. Publish saves the current settings in a new version."))

        page = QtWidgets.QWidget(); c = QtWidgets.QVBoxLayout(page); c.setContentsMargins(0, 8, 0, 0); c.setSpacing(6)
        self.tabs.addTab(page, "Project")
        if hasattr(self,"_build_project_page"):
            self._build_project_page(c)
            return
        self.proj_lbl = self.label("", "value"); self.proj_lbl.setWordWrap(True); c.addWidget(self.proj_lbl)
        self.proj_file_lbl = self.label("", "hint"); self.proj_file_lbl.setWordWrap(True); c.addWidget(self.proj_file_lbl)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        row.addWidget(self.flat_button("Make these the project standard…", self._make_standard,
                      "The plate (how the footage arrives), the Final render scale and this scene's passes (Light Selects aside) "
                      "become the standard of every shot of the project"))
        row.addWidget(self.flat_button("Make these settings Preview", self._make_preview,
                      "What this scene has now, compared with Final (resolution %, settings, passes off), becomes the Preview profile"))
        row.addWidget(self.flat_button("Make these settings Final", self._make_final,
                      "The scene as it is now counts as Final (and can give the project its Final scale)"))
        row.addStretch()
        c.addLayout(row)
        c.addStretch()
        c.addWidget(self._hint("The project standard is the same for every sequence and shot, so comp's templates work "
                               "everywhere. The Preview profile is kept as what changes from Final, so it follows the Final."))

    def _render_tree(self):
        t = QtWidgets.QTreeWidget()
        t.setHeaderLabels(["Setting", "Status", "This shot → should be"])
        t.setUniformRowHeights(True)
        t.setColumnWidth(0, 230); t.setColumnWidth(1, 95)
        t.header().setStretchLastSection(True)
        return t

    def _hint(self, text):
        l = self.label(text, "hint"); l.setWordWrap(True)
        return l

    @staticmethod
    def _tail(path, n):
        parts = [x for x in str(path).replace("/", "\\").split("\\") if x]
        return "\\".join(parts[-n:])

    def _rig_render(self):
        return (self.rig or {}).get("render") or {}

    def _project_keys(self):
        return set(self.RR.expected(self.project, None, self.RR.FINAL))

    def _overscan(self):
        try:
            return self.S.overscan_camera()
        except Exception:
            return None

    def _keep_render(self):
        keys = [self.rrows[it.data(0, QtCore.Qt.UserRole)]["key"] for it in self.rtree.selectedItems()
                if it.data(0, QtCore.Qt.UserRole) is not None]
        keys = [k for k in keys if any(r["key"] == k and r["status"] in ("changed", "extra") for r in self.rrows)]
        if not keys:
            QtWidgets.QMessageBox.information(self, "Light Rig",
                "Select settings marked Changed (the resolution of an undistort, a setting of this shot…) to keep "
                "them as this shot's own."); return
        self.S.keep_render_overrides(keys)
        self._save_shot()
        self._refresh_render()
        self.sum_lbl.setText(f"{len(keys)} render setting(s) kept as this shot's own — Revert gives them back")

    def _quality(self):
        try:
            return self.S.get_quality()
        except Exception:
            return "final"

    def _refresh_render(self):
        try:
            scene = self.RR.flat(self.S.read_render())
            ovr = self.S.get_render_overrides()
        except Exception as e:
            if hasattr(self, "sync_render_button"):
                self._mark_render_sync(0)
            self.rsum_lbl.setText(f"Could not read the render settings: {e}"); self.rrows = []; return
        q = self._quality()
        try:
            pv_off = self.S.get_preview_passes_off()
        except Exception:
            pv_off = True
        profile = getattr(self,"profile_frame",None)
        if profile:
            want,ovr = self.profile_target(profile,q)
        else:
            want = self.RR.expected(self.project, self._rig_render(), q, res_owner=self._overscan(), passes_off=pv_off)
        if q == "preview" and self.RR.RES in ovr and self.RR.RES in want:
            want.pop(self.RR.RES)            # its own size, scaled by Preview: nothing to compare
        self.rrows = self.RR.diff(want, scene, ovr)
        proj = self._project_keys()
        # Shot mode, on its pinned version: a change of the look's settings is this shot's (project keys aren't:
        # the standard can change for everyone, Sync brings it)
        if self.mode == "shot" and self.rig and self.pinned and int(self.rig.get("version", 0)) == self.pinned:
            auto = [r["key"] for r in self.rrows if r["status"] == "changed" and r["key"] not in proj]
            if auto:
                self.S.keep_render_overrides(auto)
                self.rrows = self.RR.diff(want, scene, self.S.get_render_overrides())
                self._save_shot()
        key = self.mode == "key"
        self.rtree.clear()
        groups = {}
        for name in ("Resolution", "Renderer", "Passes"):
            g = QtWidgets.QTreeWidgetItem([name, "", ""])
            g.setFirstColumnSpanned(True)
            f = g.font(0); f.setBold(True); g.setFont(0, f)
            groups[name] = g
        okc = {"Resolution": 0, "Renderer": 0, "Passes": 0}
        osc = self._overscan()
        if osc:
            cur = scene.get(self.RR.RES) or [0, 0]
            it = QtWidgets.QTreeWidgetItem(["Resolution", "Overscan", f"{cur[0]}×{cur[1]}  ·  the Overscan Modifier on {osc} "
                                            "drives it — Light Rig leaves it alone, Preview scales it"])
            it.setForeground(1, QtGui.QColor(IC_ACCENT)); it.setToolTip(2, it.text(2))
            groups["Resolution"].addChild(it)
        for i, r in enumerate(self.rrows):
            st = r["status"]
            if st == "ok" and r["section"] == "Renderer":
                okc["Renderer"] += 1
                continue
            text = {"ok": "OK", "changed": "Changed", "override": "Override", "missing": "Missing", "extra": "Shot pass"}[st]
            col = {"ok": "#70aa70", "changed": IC_ACCENT2, "override": IC_ACCENT, "missing": "#e06060", "extra": "#8c8c8c"}[st]
            if key and st in ("changed", "missing", "extra") and r["key"] not in proj:
                text, col = ("Unpublished" if st != "extra" else "New"), IC_ACCENT2
            have, want_v = r["have"], r["want"]
            if r["key"] == self.RR.RES:
                val = (f"{have[0]}×{have[1]}" if have else "—") + "  →  " + (f"{want_v[0]}×{want_v[1]}" if want_v else "—")
                if st == "override":
                    text, val = "Own", f"{have[0]}×{have[1]}  ·  this shot's own size (undistort…), kept"
            elif r["section"] == "Passes":
                val = ("not in this shot — Sync creates it" if st == "missing" else
                       "only in this shot" if st == "extra" else ", ".join(r["changed"]) or "")
            else:
                val = f"{self._short(have)}  →  {self._short(want_v)}"
            it = QtWidgets.QTreeWidgetItem([self.RR.label(r["key"]), text, val])
            it.setForeground(1, QtGui.QColor(col)); it.setData(0, QtCore.Qt.UserRole, i)
            it.setToolTip(2, val)
            groups[r["section"]].addChild(it)
            if st == "ok":
                okc[r["section"]] += 1
        for name, g in groups.items():
            n = g.childCount()
            g.setText(0, f"{name}" + (f"   ·   {okc[name]} ok" if okc[name] else "") + (f"   ·   {n - (okc[name] if name != 'Renderer' else 0)} to look at" if n and name == "Renderer" else ""))
            self.rtree.addTopLevelItem(g)
            g.setExpanded(True)
        s = self.RR.summary(self.rrows)
        parts = [f"{s[k]} {lbl}" for k, lbl in (("changed", "changed"), ("override", "override"), ("missing", "missing"),
                                               ("extra", "shot pass")) if s[k]]
        self.rsum_lbl.setText(f"{q.capitalize()}  ·  " + ("  ·  ".join(parts) if parts else "everything in step"))
        pending = s["changed"] + s["missing"]
        if q == "preview" and hasattr(self.S, "elements_active"):
            try:
                active = self.S.elements_active()
            except Exception as exc:
                self.rsum_lbl.setText(f"Cannot check Render Elements: {exc}")
                active = None
            if active is not None and (active == pv_off or (pv_off and any(
                    k.startswith(self.RR.PP) and v.get("enabled",True) for k,v in scene.items()))):
                pending = max(1, pending)
                self.rsum_lbl.setText("Preview passes out of sync · Sync render to reapply")
        if profile and self.profile_pending(q):
            pending=max(1,pending)
            self.rsum_lbl.setText(f"{q.capitalize()} · Sync render to apply the selected version")
        self.tabs.setTabText(1, "Render" + (" ●" if pending else ""))
        if hasattr(self, "sync_render_button"):
            self._mark_render_sync(pending)
        self._show_quality()

    @staticmethod
    def _short(v):
        if v is None:
            return "—"
        if isinstance(v, dict):
            if "color" in v:
                return "(" + ", ".join(f"{x:.0f}" for x in v["color"]) + ")"
            if "name" in v:
                return v["name"]
            return "…"
        if isinstance(v, float):
            return f"{v:.4g}"
        return str(v)

    def _show_quality(self):
        q = self._quality()
        self.btn_prev.setChecked(q == "preview"); self.btn_final.setChecked(q == "final")
        prj = self.project or {}
        pv = prj.get("preview") or {}
        plate, fr, pr = prj.get("plate"), self.RR.final_res(prj), self.RR.preview_res(prj)
        osc = self._overscan()
        try:
            pv_off = self.S.get_preview_passes_off()
        except Exception:
            pv_off = True
        self.chk_pv_passes.blockSignals(True); self.chk_pv_passes.setChecked(not pv_off); self.chk_pv_passes.blockSignals(False)
        self.chk_pv_passes.setToolTip("Ticked: Preview uses the enabled passes. Unticked: Preview "
                                      "renders without passes (the first renders). Remembered per shot")
        if hasattr(self, "proj_line"):
            fdesc = f"Final {self.RR.describe_size(prj.get('final'))} → {fr[0]}×{fr[1]}" if fr else ""
            pdesc = f"Preview {self.RR.describe_size(pv.get('size'))} → {pr[0]}×{pr[1]}" if pr else ""
            if self.ctx:
                self.proj_line.setText(
                    f"Project {self.ctx.get('project','')}   ·   " +
                    (f"Plate {plate[0]}×{plate[1]}   ·   {fdesc}" if plate else "no render standard yet (tab Project)") +
                    (f"   ·   {pdesc}" if pdesc else "") +
                    (f"   ·   Overscan Modifier on {osc}" if osc else ""))
            else:
                self.proj_line.setText("")
        self.quality_lbl.setStyleSheet("color: #ff9a3c; font-weight: 600;" if q == "preview" else "")
        if q == "preview":
            self.quality_lbl.setText("THIS SHOT IS IN PREVIEW — Final before sending it to render")
        elif pv:
            bits = [f"{pr[0]}×{pr[1]}" + (f" ({self.RR.describe_size(pv.get('size'))})" if pv.get("size", {}).get("by") == "pct" else "")] if pr else []
            bits += [f"{len(pv.get('renderer') or {})} setting(s)"] if pv.get("renderer") else []
            bits += ["with passes" if not pv_off else "without passes"]
            self.quality_lbl.setText("Preview: " + ", ".join(bits) if bits else "Preview profile empty")
        else:
            self.quality_lbl.setText("No Preview profile yet — set it in Project")
        if hasattr(self,"_project_summary"):
            self._project_summary(plate,fr,pr,osc)
            return
        std = prj.get("passes") or []
        pvs = []
        if pr: pvs.append(f"{self.RR.describe_size(pv.get('size'))} of the plate → {pr[0]}×{pr[1]}")
        if pv.get("renderer"): pvs.append(", ".join(f"{k} {self._short(v)}" for k, v in list(pv["renderer"].items())[:4]))
        pvs.append("passes: each shot chooses (Quality › Passes in Preview)")
        self.proj_lbl.setText(
            (f"Plate  {plate[0]} × {plate[1]}" + (f"   ·   pixel aspect {plate[2]:g}" if len(plate) > 2 else "") +
             f"\nFinal  {self.RR.describe_size(prj.get('final'))}  →  {fr[0]} × {fr[1]}" if plate else "Plate  — not set") +
            f"\nStandard passes  ({len(std)})  " + (", ".join(p["name"] for p in std[:12]) + (" …" if len(std) > 12 else "") if std else "— none") +
            "\nPreview  " + ("   ·   ".join(pvs) if pvs else "— not set"))
        pdir = (self.ctx or {}).get("project_dir")
        if pdir:
            pf = self.RR.project_file(pdir)
            saved = prj.get("saved")
            self.proj_file_lbl.setText(f"…\\{self._tail(pf, 3)}" + (f"   ·   saved {str(saved).replace('T', ' ')[:16]} by {prj.get('user', '?')}" if saved else "   ·   not saved yet"))
            self.proj_file_lbl.setToolTip(pf)

    def _pv_passes_toggled(self, on):
        """Passes on / off in Preview, for this shot. In Preview it applies right away."""
        applied = self._run("Preview passes", lambda: self.S.toggle_preview_passes(on))
        self._show_quality()
        self._refresh_render()
        if applied:
            self._save_shot()
            self.sum_lbl.setText("Preview uses enabled passes" if on else "Preview renders without passes")

    def _size_picker(self, plate_of, spec):
        """A row to choose a size against the plate. plate_of(): the plate now. Returns (layout, get_spec, update)."""
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        cb = QtWidgets.QComboBox(); cb.addItems(["% of the plate", "Width", "Height"])
        sp = QtWidgets.QDoubleSpinBox(); sp.setRange(1, 32768); sp.setDecimals(0); sp.setMinimumWidth(80)
        pre = QtWidgets.QComboBox(); pre.setToolTip("Sizes used often — the project's own come after the built-in ones")
        out = self.label("", "result")
        save = self.flat_button("Save as preset", lambda: None, "Keeps this size in the project's presets")
        row.addWidget(cb); row.addWidget(sp); row.addWidget(pre); row.addWidget(out, 1); row.addWidget(save)
        by_i = {"pct": 0, "width": 1, "height": 2}
        def get():
            return {"by": ("pct", "width", "height")[cb.currentIndex()],
                    "value": round(sp.value(), 2) if cb.currentIndex() == 0 else int(sp.value())}
        def fill_presets():
            pre.blockSignals(True); pre.clear(); pre.addItem("Presets…", None)
            for x in self.RR.presets(self.project):
                r = self.RR.size_from(plate_of(), x)
                pre.addItem(f"{self.RR.describe_size(x)}" + (f"  →  {r[0]}×{r[1]}" if r else ""), x)
            pre.blockSignals(False)
        def update(*_):
            sp.setDecimals(2 if cb.currentIndex() == 0 else 0)
            r = self.RR.size_from(plate_of(), get())
            out.setText(f"→  {r[0]} × {r[1]}" if r else "")
        def set_spec(x):
            cb.blockSignals(True); cb.setCurrentIndex(by_i.get(x.get("by"), 0)); cb.blockSignals(False)
            sp.setDecimals(2 if cb.currentIndex() == 0 else 0); sp.setValue(float(x.get("value") or 100)); update()
        def by_changed(i):
            r = self.RR.size_from(plate_of(), get_prev[0])
            if r:
                set_spec(self.RR.spec_for(plate_of(), r, ("pct", "width", "height")[i]))
                get_prev[0] = get()
        get_prev = [dict(spec)]
        def track(*_):
            get_prev[0] = get(); update()
        def preset_picked(i):
            x = pre.itemData(i)
            if x:
                set_spec(x); get_prev[0] = dict(x)
            pre.blockSignals(True); pre.setCurrentIndex(0); pre.blockSignals(False)
        def save_preset():
            d = (self.ctx or {}).get("project_dir")
            x = get()
            if not d or x in self.RR.presets(self.project):
                return
            self.project.setdefault("size_presets", []).append(x)
            self.RR.save_project(d, self.project)
            fill_presets()
        cb.currentIndexChanged.connect(by_changed); sp.valueChanged.connect(track)
        pre.activated.connect(preset_picked)
        save.clicked.connect(save_preset)
        fill_presets(); set_spec(spec)
        def refresh():
            fill_presets(); update()
        return row, get, refresh

    def _size_dialog(self, title, text, spec, hint=""):
        """Asks for a size (against the plate). Returns the spec or None."""
        if getattr(self, "_test_size", None) is not None:           # offline tests
            return self._test_size
        plate = (self.project or {}).get("plate")
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle(title); dlg.setStyleSheet(self.styleSheet())
        v = QtWidgets.QVBoxLayout(dlg); v.setSpacing(8)
        v.addWidget(self.label(text, "value"))
        row, get, _ = self._size_picker(lambda: plate, spec)
        v.addLayout(row)
        if hint:
            v.addWidget(self._hint(hint))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        dlg.resize(620, dlg.sizeHint().height())
        if (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) != QtWidgets.QDialog.Accepted:
            return None
        return get()

    def _set_quality(self, q):
        cur = self._quality()
        if q == cur and q != "preview":
            self._show_quality(); return
        if q == "preview" and cur != q and not (self.project or {}).get("preview"):
            QtWidgets.QMessageBox.information(self, "Light Rig · Preview",
                "The project has no Preview profile yet.\n\nSet the scene up as you want previews (lower resolution, "
                "sampling, passes off) and use Project › Make these settings Preview.")
            self._show_quality(); return
        out = self._run(q.capitalize(), lambda: self.S.to_preview(self.project) if q == "preview" else self.S.to_final())
        if out:
            print("[Light Rig]\n  " + "\n  ".join(out))
            self.sum_lbl.setText(out[0])
        self._save_shot()
        self._show_quality()
        self._refresh_render()

    def _project_dir(self):
        d = (self.ctx or {}).get("project_dir")
        if not d:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Project", "Save the scene in a shot of the pipeline first.")
        return d

    def _standard_dialog(self, sc_res, n_passes):
        """Plate, Final and Preview sizes. Preserve existing Preview renderer settings."""
        preview = ((self.project or {}).get("preview") or {}).get("size") or {"by":"pct","value":50}
        if getattr(self, "_test_standard", None):                  # offline tests
            pl, f, *pv = self._test_standard
            return pl, (f if isinstance(f, dict) else {"by": "pct", "value": f}), (pv[0] if pv else preview)
        prj = self.project or {}
        plate = list(prj.get("plate") or [3840, 2160, 1.0])
        final = prj.get("final") or (self.RR.spec_for(plate, sc_res, "width") if sc_res else {"by": "pct", "value": 50})
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Light Rig · Project standard")
        dlg.setStyleSheet(self.styleSheet())
        v = QtWidgets.QVBoxLayout(dlg); v.setSpacing(8)
        v.addWidget(self.label(f"Render standard of project {self.ctx['project']}", "value"))
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        sw, sh = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for sb, val in ((sw, plate[0]), (sh, plate[1])):
            sb.setRange(16, 32768); sb.setValue(int(val))
        row.addWidget(self.label("Plate", "field_lbl")); row.addWidget(sw); row.addWidget(QtWidgets.QLabel("×")); row.addWidget(sh)
        row.addWidget(self._hint("how the footage arrives (UHD…)"), 1)
        v.addLayout(row)
        v.addWidget(self.label("Final render", "field_lbl"))
        frow, get, refresh = self._size_picker(lambda: [sw.value(), sh.value(), 1.0], final)
        v.addLayout(frow)
        sw.valueChanged.connect(refresh); sh.valueChanged.connect(refresh)
        v.addWidget(self._hint("The size every shot renders at — 50%, 2500 wide… keeping the plate's aspect. A shot with an "
                               "undistort or an Overscan Modifier keeps its own size."))
        v.addWidget(self.label("Preview render", "field_lbl"))
        prow, get_preview, refresh_preview = self._size_picker(lambda: [sw.value(), sh.value(), 1.0], preview)
        v.addLayout(prow)
        sw.valueChanged.connect(refresh_preview); sh.valueChanged.connect(refresh_preview)
        v.addWidget(self._hint("Both sizes use the plate aspect ratio. Preview percentages refer to the original plate."))
        v.addWidget(self._hint(f"Standard passes from this scene: {n_passes} (Light Selects stay with each rig). "
                               "The current standard is kept as project.json.bak."))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        dlg.resize(640, dlg.sizeHint().height())
        if (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) != QtWidgets.QDialog.Accepted:
            return None
        return [sw.value(), sh.value(), float(plate[2] if len(plate) > 2 else 1.0)], get(), get_preview()

    def _make_standard(self):
        return self._as_final(self._make_standard_final)

    def _make_standard_final(self):
        d = self._project_dir()
        if not d:
            return
        sc = self.S.read_render()
        n = len([p for p in sc.get("passes", []) if not self.RR.is_light_pass(p)])
        got = self._standard_dialog(sc.get("resolution"), n)
        if not got:
            return
        plate, fspec, pspec = got
        new = self.RR.project_from_scene(sc, self.project, plate=plate, final=fspec)
        new["preview"] = dict(new.get("preview") or {}, size=pspec)
        self.RR.save_project(d, new)
        self.project = self.RR.load_project(d)
        fr = self.RR.final_res(self.project)
        self._show_quality(); self._refresh_render()
        self.sum_lbl.setText(f"Project standard saved — plate {plate[0]}×{plate[1]}, Final {self.RR.describe_size(fspec)} ({fr[0]}×{fr[1]}), "
                             f"Preview {self.RR.describe_size(pspec)}, {len(new['passes'])} pass(es)")

    def _make_preview(self):
        d = self._project_dir()
        if not d:
            return
        if self._quality() == "preview":
            QtWidgets.QMessageBox.information(self, "Light Rig · Preview", "Already in Preview: the profile is what you see. "
                                              "Switch to Final, set the scene up for previews, then use this again."); return
        prj = self.project or {}
        if not prj.get("plate"):
            QtWidgets.QMessageBox.information(self, "Light Rig · Preview", "Set the project standard first (plate + Final)."); return
        final = self.RR.expected(prj, self._rig_render() or self.RR.rig_render_from_scene(self.S.read_render(), prj),
                                 self.RR.FINAL)
        scene = self.RR.flat(self.S.read_render())
        own_size = bool(self._overscan()) or self.RR.RES in (self.S.get_render_overrides() or [])
        fr = self.RR.final_res(prj)
        cur = scene.get(self.RR.RES)
        if cur and not own_size and list(cur)[:2] != list(fr)[:2]:
            dspec = self.RR.spec_for(prj["plate"], cur, "width")    # the scene was lowered by hand: that size
        else:
            dspec = (prj.get("preview") or {}).get("size") or {"by": "width", "value": 1920}
        spec = self._size_dialog("Light Rig · Preview size", f"Preview size of project {self.ctx['project']}", dspec,
                                 "Against the plate — 1920 wide, 50%… A shot of its own size (undistort, Overscan "
                                 "Modifier) gets it at the same ratio.")
        if not spec:
            return
        final.pop(self.RR.RES, None)
        pv = self.RR.make_preview(final, scene)
        pv["size"] = spec
        pr = self.RR.size_from(prj["plate"], spec)
        bits = [f"{pr[0]}×{pr[1]} ({self.RR.describe_size(spec)})"] + \
               ([f"{len(pv['renderer'])} setting(s): " + ", ".join(list(pv["renderer"])[:5])] if pv.get("renderer") else []) + \
               ([f"off: {', '.join(pv['passes_off'][:6])}"] if pv.get("passes_off") else [])
        if not getattr(self, "_test_size", None) and QtWidgets.QMessageBox.question(self, "Light Rig · Preview profile",
                f"Make this the Preview profile of project {self.ctx['project']}?\n\n" + "\n".join(bits) +
                "\n\nEvery shot's Preview uses it. This scene counts as Preview now.",
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        self.project["preview"] = pv
        self.RR.save_project(d, self.project)
        self.project = self.RR.load_project(d)
        try:
            self.S.set_preview_passes_off(bool(pv.get("passes_off")))   # passes turned off here: this shot's Preview goes without
        except Exception:
            pass
        # the scene is the Preview now: keep what Final puts back, and set the Preview size
        fin = self.RR.expected(self.project, self._rig_render(), self.RR.FINAL)
        snap = {k: fin[k] for k in [self.RR.RP + k for k in pv.get("renderer", {})] +
                [self.RR.PP + n for n in pv.get("passes_off", [])] if k in fin}
        size_now = cur if own_size or list(cur or [])[:2] != list(fr)[:2] else fr
        final_size = cur if own_size else fr
        pres = self.RR.preview_for(self.project, final_size)
        try:
            if pres and cur and list(pres)[:2] != list(cur)[:2]:
                self.S.write_render({self.RR.RES: pres}, [])
            if final_size:
                snap[self.RR.RES] = list(final_size)
            self.S._quality_write("Preview passes", lambda: self.S.preview_elements(snap, self.S.get_preview_passes_off()))
            self.S._set_file_prop(self.S.UP_FINAL_SNAP, json.dumps(snap))
            self.S.set_quality("preview")
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Light Rig", f"Profile saved but Preview could not be applied: {e}")
            self._show_quality()
            return
        self._show_quality(); self._refresh_render()
        self.sum_lbl.setText(f"Preview profile saved for the project — {pr[0]}×{pr[1]}")

    def _make_final(self):
        sc = self.S.read_render()
        prj = self.project or {}
        plate, cur = prj.get("plate"), sc.get("resolution")
        d = (self.ctx or {}).get("project_dir")
        own = bool(self._overscan()) or self.RR.RES in (self.S.get_render_overrides() or [])
        if d and plate and cur and not own:
            dspec = prj.get("final") if list(self.RR.final_res(prj))[:2] == list(cur)[:2] else self.RR.spec_for(plate, cur, "width")
            spec = self._size_dialog("Light Rig · Final size", f"Final render of project {self.ctx['project']}", dspec,
                                     "Against the plate — 2500 wide, 50%… Every shot gets it with Sync; a shot with its own "
                                     "size (undistort, Overscan Modifier) keeps it.")
            if spec is None:
                return
            if spec != prj.get("final"):
                self.project["final"] = spec
                self.RR.save_project(d, self.project)
                self.project = self.RR.load_project(d)
            fr = self.RR.final_res(self.project)
            if list(fr)[:2] != list(cur)[:2]:
                try:
                    self.S.write_render({self.RR.RES: fr}, [])
                except Exception as e:
                    print(f"[Light Rig] {e}")
        try:
            self.S.mark_final()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Light Rig", f"Cannot restore Final passes: {exc}")
            return
        self._save_shot()
        self._show_quality(); self._refresh_render()
        self.sum_lbl.setText("These settings are Final" + (" — Publish to give them to every shot" if self.mode == "key" else
                                                          " — in Shot mode they stay as this shot's overrides"))

    def _render_keys_selected(self):
        return [self.rrows[it.data(0, QtCore.Qt.UserRole)]["key"] for it in self.rtree.selectedItems()
                if it.data(0, QtCore.Qt.UserRole) is not None]

    def _add_to_standard(self, keys):
        d = self._project_dir()
        if not d or not keys:
            return
        names = [k[len(self.RR.PP):] for k in keys]
        if not getattr(self, "_test_confirm", None) and QtWidgets.QMessageBox.question(self, "Light Rig · Project standard",
                f"Add to the standard passes of project {self.ctx['project']}?\n\n  " + "\n  ".join(names) +
                "\n\nEvery shot of every sequence gets them with Sync.",
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        self.project = self.RR.project_with_passes(self.project, self.RR.flat(self.S.read_render()), names)
        self.RR.save_project(d, self.project)
        self.project = self.RR.load_project(d)
        self.S.set_render_overrides([k for k in self.S.get_render_overrides() if k not in keys])
        self._save_shot(); self._show_quality(); self._refresh_render()
        self.sum_lbl.setText(f"{len(names)} pass(es) added to the project standard")

    def _sync_render(self, keys=None, revert=False, shot=None, rig_render=None):
        """Render sync in the shot's quality. In Preview: back to Final, sync, Preview again — so Final always
        restores the synced values, never the ones from before the Sync."""
        prev = self._quality() == "preview"
        def go():
            if prev:
                self.S.to_final()
            try:
                out = self.S.sync_render(self.project, self._rig_render() if rig_render is None else rig_render,
                                         quality="final", keys=keys, revert=revert, shot=shot)
            finally:
                if prev:
                    self.S.to_preview(self.project)
            return (out[0], out[1], out[2] + (["  (in Preview: synced as Final, Preview applied again)"] if prev else []))
        return self._run("Render", go)

    def _confirm_render(self, keys=None):
        """Before a render Sync changes what this shot already has: Apply / Keep this shot's / Cancel.
        Returns False to stop. Passes it creates and its overrides are never asked about."""
        try:
            ch = self.S.would_change(self.project, self._rig_render(), keys)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Light Rig", f"Cannot compare render settings: {exc}")
            return False
        if not ch:
            return True
        fmt = lambda k, v: (f"{v[0]}×{v[1]}" if k == self.RR.RES else
                            ("on" if v.get("enabled", True) else "off") if k.startswith(self.RR.PP) else self._short(v))
        lines = [f"{self.RR.label(k)}:  {fmt(k, have)}  →  {fmt(k, want)}" for k, have, want in ch[:14]]
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Light Rig · Sync render")
        box.setText(f"Sync changes {len(ch)} render setting(s) this shot already has:\n\n" + "\n".join(lines) +
                    (f"\n… and {len(ch) - 14} more" if len(ch) > 14 else "") +
                    "\n\nMissing passes are created anyway. Ctrl+Z undoes the Sync.")
        b_go = box.addButton("Apply", QtWidgets.QMessageBox.AcceptRole)
        b_keep = box.addButton("Keep this shot's", QtWidgets.QMessageBox.ActionRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        if getattr(self, "_test_confirm", None):                    # offline tests: "apply" / "keep" / "cancel"
            pick = {"apply": b_go, "keep": b_keep}.get(self._test_confirm)
            self._asked = lines
        else:
            box.exec() if hasattr(box, "exec") else box.exec_()
            pick = box.clickedButton()
        if pick is b_keep:
            self.S.keep_render_overrides([k for k, _, _ in ch])
            return True
        return pick is b_go

    def _as_final(self, fn):
        """Runs fn with the scene in Final (Preview put back after): what's published or taken as the standard is
        always the Final look, and you stay in Preview."""
        if self._quality() != "preview":
            return fn()
        try:
            self.S.to_final()
        except Exception as e:
            print(f"[Light Rig] {e}")
        try:
            return fn()
        finally:
            try:
                self.S.to_preview(self.project)
            except Exception as e:
                print(f"[Light Rig] {e}")
            self._save_shot(); self._show_quality(); self._refresh_render()


class LightRigDialog(StmToolDialog, LightRigRenderControls):
    """The lighting of a sequence as a versioned file.
    · The sequence shot (…_0000, or the one chosen) keeps the rig: <shot>/3D/8_lighting/3_publish/lightrig.
    · The key shot is where the base is lit (any shot): in Key shot mode what you change is the rig — Publish
      sends it to the sequence shot.
    · Every other shot is in Shot mode: pinned to a rig version, what you change there stays as its override
      (automatically), Update brings a newer version without touching those overrides."""
    RenderControls = LightRigRenderControls
    CFG = os.path.join(PIPE_DIR, "lightrig.json")
    ST = {"ok": ("OK", "#70aa70"), "changed": ("Changed", IC_ACCENT2), "override": ("Override", IC_ACCENT),
          "missing": ("Missing", "#e06060"), "removed": ("Not in rig", "#8c8c8c"), "untracked": ("Untracked", "#8c8c8c")}
    ST_KEY = {"changed": ("Unpublished", IC_ACCENT2), "override": ("Unpublished", IC_ACCENT2), "untracked": ("New", IC_ACCENT2),
              "missing": ("Not here", "#e06060")}
    EXTRA = f"""
        QTreeWidget {{ background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; color: #d0d0d0;
                       font-size: 9pt; outline: none; }}
        QTreeWidget::item {{ padding: 3px 2px; }}
        QTreeWidget::item:selected {{ background: #2f5560; color: #ffffff; }}
        QHeaderView::section {{ background: #262626; color: #8c8c8c; border: none; border-bottom: 1px solid #3a3a3a;
                                padding: 4px 6px; font-size: 8pt; }}
        QPushButton#seg {{ background: #2a2a2a; color: #a8a8a8; border: 1px solid #3c3c3c; padding: 4px 14px;
                           font-size: 9pt; border-radius: 0px; }}
        QPushButton#seg:checked {{ background: #24464d; color: #ffffff; border-color: #2f7f8f; }}
        QPushButton#seg:hover:!checked {{ color: #e0e0e0; }}
        QTabWidget::pane {{ border: none; }}
        QFrame#inbox {{ background: #2b2a20; border: 1px solid #6a5a24; border-radius: 4px; }}
        QMenu {{ background: #2a2a2a; color: #d8d8d8; border: 1px solid #444; }}
        QMenu::item {{ padding: 5px 18px; }}
        QMenu::item:selected {{ background: #2f5560; }}
        QMenu::item:disabled {{ color: #777; }}
        QTabBar::tab {{ background: transparent; color: #9a9a9a; padding: 5px 16px; border: none;
                        border-bottom: 2px solid transparent; font-size: 9pt; }}
        QTabBar::tab:selected {{ color: #ffffff; border-bottom: 2px solid {IC_ACCENT}; }}
        QTabBar::tab:hover:!selected {{ color: #e0e0e0; }}
    """

    def __init__(self, parent=None):
        super().__init__(G_LIGHTRIG, "Light Rig",
                         "The lighting of a sequence: lit in its key shot, kept in its sequence shot, synced into every "
                         "shot. What a shot changes stays as its override.", parent)
        if "TOOLS_DIR" in globals() and TOOLS_DIR not in sys.path:
            sys.path.insert(0,TOOLS_DIR)
        import stm_rig_ui as presentation
        self.setWindowTitle(presentation.title("Light Rig"))
        self.setStyleSheet(self.styleSheet() + self.EXTRA + presentation.STYLE)
        # The header and footer stay on screen, even on small laptop displays.
        body = self.findChild(QtWidgets.QWidget,"page")
        if body is not None:
            outer = self.layout()
            index = outer.indexOf(body)
            outer.removeWidget(body)
            outer.insertWidget(index,presentation.scroll(body),1)
        self.S, self.R = _lightrig_modules()
        from studio_lighting import render as _RR
        self.RR = _RR
        from studio_lightrig_max import shot_sources
        self.F = shot_sources
        self.project = {}          # the project's render standard (<project>/.lightrig/project.json)
        self.rrows = []            # render rows
        self.cfg = {}
        try:
            with open(self.CFG, encoding="utf-8") as f:
                self.cfg = json.load(f)
        except Exception:
            pass
        self.root = None          # …/sequence shot/3D/8_lighting/3_publish/lightrig
        self.rig = None           # rig version loaded (compared / synced)
        self.rows = []
        self.mode = "shot"        # "key" | "shot"
        self.pinned = None        # rig version this shot is pinned to (Shot mode)
        self._busy = False

        # ── shot ──
        c = self.card("Shot")
        row = QtWidgets.QHBoxLayout()
        self.shot_lbl = self.label("", "value_big"); row.addWidget(self.shot_lbl); row.addStretch()
        more = QtWidgets.QToolButton()
        more.setText("Details")
        more.setCheckable(True)
        row.addWidget(more)
        self.badge = self.label("", "badge"); row.addWidget(self.badge)
        c.addLayout(row)
        self.proj_line = self.label("", "hint"); self.proj_line.setWordWrap(True)
        self.proj_line.setToolTip("The project this shot belongs to (from its path) and its render standard — tab Project")
        c.addWidget(self.proj_line)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        row.addWidget(self.label("Working as", "field_lbl")); row.addSpacing(8)
        self.btn_key = QtWidgets.QPushButton("Key shot"); self.btn_key.setObjectName("seg"); self.btn_key.setCheckable(True)
        self.btn_key.setToolTip("What you change here is the sequence's rig: Publish sends it to the sequence shot")
        self.btn_shotmode = QtWidgets.QPushButton("Shot"); self.btn_shotmode.setObjectName("seg"); self.btn_shotmode.setCheckable(True)
        self.btn_shotmode.setToolTip("This shot is pinned to a rig version; what you change here stays as its override")
        row.addWidget(self.btn_key); row.addWidget(self.btn_shotmode); row.addSpacing(10)
        self.mode_lbl = self.label("", "hint"); self.mode_lbl.setWordWrap(True); row.addWidget(self.mode_lbl, 1)
        row.addStretch()
        c.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        row.addWidget(self.label("Quality", "field_lbl")); row.addSpacing(30)
        self.btn_prev = QtWidgets.QPushButton("Preview"); self.btn_prev.setObjectName("seg"); self.btn_prev.setCheckable(True)
        self.btn_prev.setToolTip("The project's Preview profile on top: lower resolution and sampling, some passes off")
        self.btn_final = QtWidgets.QPushButton("Final"); self.btn_final.setObjectName("seg"); self.btn_final.setCheckable(True)
        self.btn_final.setToolTip("The render as it goes to comp: plate × the Final scale (or this shot's own size), "
                                  "the look's settings, every pass")
        row.addWidget(self.btn_prev); row.addWidget(self.btn_final); row.addSpacing(10)
        self.quality_lbl = self.label("", "hint"); self.quality_lbl.setWordWrap(True); row.addWidget(self.quality_lbl, 1)
        self.chk_pv_passes = QtWidgets.QCheckBox("Passes in Preview")
        self.chk_pv_passes.toggled.connect(self._pv_passes_toggled)
        row.addWidget(self.chk_pv_passes)
        c.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        row.addWidget(self.label("Sequence shot", "field_lbl"))
        self.cb_seq = QtWidgets.QComboBox(); self.cb_seq.setMinimumWidth(230)
        self.cb_seq.setToolTip("The shot that keeps the sequence's rig (3D/8_lighting/3_publish/lightrig). Nobody needs to "
                               "work in it: light the key shot and Publish")
        row.addWidget(self.cb_seq); self.seq_how = self.label("", "hint"); row.addWidget(self.seq_how, 1)
        c.addLayout(row)
        self.master_lbl = self.label("", "hint"); self.master_lbl.setWordWrap(True)
        c.addWidget(self.master_lbl)
        self.master_lbl.hide()
        self.shot_file_lbl = self.label("", "hint"); self.shot_file_lbl.setWordWrap(True)
        self.shot_file_lbl.setToolTip("What this shot changes (override values and its own lights), its mode and its pinned "
                                      "version are saved with the shot, so a lost or rebuilt .max gets it back with Sync")
        c.addWidget(self.shot_file_lbl)
        for detail in (self.shot_file_lbl,self.proj_line,self.mode_lbl):
            detail.hide()
            more.toggled.connect(detail.setVisible)

        # ── rig ──
        c = self.card("Rig")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        self.cb_rig = QtWidgets.QComboBox(); self.cb_rig.setEditable(True); self.cb_rig.setMinimumWidth(200)
        self.cb_rig.setToolTip("Rig of the sequence. Type a new name to publish a new rig.")
        self.cb_ver = QtWidgets.QComboBox(); self.cb_ver.setMinimumWidth(150)
        self.cb_ver.setToolTip("Version compared with the scene and synced — the pinned one in Shot mode")
        row.addWidget(self.label("Name", "field_lbl")); row.addWidget(self.cb_rig, 1)
        row.addWidget(self.label("Version", "field_lbl")); row.addWidget(self.cb_ver)
        row.addWidget(self.flat_button("Folder", self._open_folder, "Opens the rig folder in the sequence shot"))
        row.addWidget(self.flat_button("Delete rig…", self._delete_rig,
                                       "Deletes the rig from the whole sequence: its versions and every shot's setup file"))
        c.addLayout(row)
        self.clean_btn = self.flat_button("Clean Sync…",self._clean_sync,
            "Load only the latest key shot lights into an empty rig. Back up the shot setup first.")
        row.addWidget(self.clean_btn)
        self.rig_info = self.label("", "hint"); self.rig_info.setWordWrap(True)
        c.addWidget(self.rig_info)
        row = QtWidgets.QHBoxLayout()
        self.update_lbl = self.label("", "result"); row.addWidget(self.update_lbl, 1)
        self.btn_update = self.flat_button("Update…", self._update, "Brings the newer version into this shot — your overrides stay")
        row.addWidget(self.flat_button("Save as new rig…", self._save_new_rig,
            "Publish all current scene lights as an independent rig in this sequence"))
        self.relink_btn = self.flat_button("Relink to rig…",self._relink,
            "Match lights already in the shot and keep local differences")
        row.addWidget(self.relink_btn)
        row.addWidget(self.btn_update)
        c.addLayout(row)

        # ── lights · render · project ──
        c = self.card(None)
        self.tabs = QtWidgets.QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.tabBar().setDrawBase(False)
        c.addWidget(self.tabs, 1)
        page = QtWidgets.QWidget(); c = QtWidgets.QVBoxLayout(page); c.setContentsMargins(0, 8, 0, 0); c.setSpacing(6)
        self.tabs.addTab(page, "Lights")
        self.source_bar = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(self.source_bar)
        line.setContentsMargins(0,0,0,0)
        line.addWidget(self.label("Lighting source","field_lbl"))
        self.source_combo = QtWidgets.QComboBox()
        self.scope_combo = QtWidgets.QComboBox()
        self.scope_combo.addItems(["All lights","Selected"])
        self.scope_combo.activated.connect(self._controls)
        line.addWidget(self.scope_combo)
        self.source_combo.setToolTip("All lights resets individual links. Selected changes only the selected light IDs.")
        self.source_combo.activated.connect(self._choose_light_source)
        line.addWidget(self.source_combo,1)
        self.source_update = self.flat_button("Check updates…",lambda:self._change_source(),"Review published shot lighting")
        line.addWidget(self.source_update)
        line.addWidget(self.flat_button("Publish shot lights…",self._share_lights,"Share lighting without changing the sequence rig"))
        c.addWidget(self.source_bar)
        self.inbox_box = QtWidgets.QFrame(); self.inbox_box.setObjectName("inbox")
        ib = QtWidgets.QHBoxLayout(self.inbox_box); ib.setContentsMargins(8, 5, 8, 5)
        self.inbox_lbl = self.label("", "result"); self.inbox_lbl.setWordWrap(True); ib.addWidget(self.inbox_lbl, 1)
        ib.addWidget(self.flat_button("Import", self._inbox_import, "Brings the lights into this shot (its own lights; "
                                      "a rig light it has gets the values)"))
        ib.addWidget(self.flat_button("Dismiss", self._inbox_dismiss, "Throws them away"))
        c.addWidget(self.inbox_box); self.inbox_box.hide()
        self.inbox = []
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Light", "Status", "Differences", "Source"])
        self.tree.setRootIsDecorated(False); self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setMinimumHeight(200)
        self.tree.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._lights_menu)
        hh = self.tree.header(); hh.setStretchLastSection(True)
        self.tree.setColumnWidth(0, 220); self.tree.setColumnWidth(1, 95)
        controls = QtWidgets.QHBoxLayout()
        self.find_row = QtWidgets.QLineEdit()
        self.find_row.setPlaceholderText("Find lights or source…")
        self.find_row.setClearButtonEnabled(True)
        self.filter_row = QtWidgets.QComboBox()
        self.filter_row.addItems(["All","Overrides","Updates","Missing"])
        self.details = QtWidgets.QPushButton("Differences")
        self.details.setCheckable(True)
        self.details.setToolTip("Show or hide the differences column")
        self.tree.header().moveSection(3,1)
        self.tree.setColumnWidth(3,205)
        self.tree.setColumnWidth(1,145)
        self.tree.setColumnHidden(2,True)
        self.details.toggled.connect(lambda on:self.tree.setColumnHidden(2,not on))
        self.find_row.textChanged.connect(self._filter_list)
        self.filter_row.currentIndexChanged.connect(self._filter_list)
        controls.addWidget(self.find_row,1)
        controls.addWidget(self.filter_row)
        controls.addWidget(self.details)
        c.addLayout(controls)
        c.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        self.sum_lbl = self.label("", "result"); row.addWidget(self.sum_lbl); row.addStretch()
        self.chk_sel = QtWidgets.QCheckBox("Select in scene"); self.chk_sel.setChecked(bool(self.cfg.get("select", True)))
        self.chk_sel.setToolTip("Selecting rows selects those lights in the viewport")
        row.addWidget(self.chk_sel)
        c.addLayout(row)
        self.lights_hint = self._hint("")
        c.addWidget(self.lights_hint)

        self._build_render_tabs()

        # ── footer ──
        self.foot.addWidget(self.flat_button("Clean up…", self._cleanup,
                            "One name and one layer for every light (LGT_key_window on LGT_<rig>…), the same in every shot"))
        self.btn_revert = self.flat_button("Revert", self._revert, "")
        self.foot.addWidget(self.btn_revert)
        self.foot.addWidget(self.flat_button("Check", self._check,
                            "What to fix before sending this shot to render: Preview, resolution, passes, rig version"))
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.chk_sync_l = QtWidgets.QCheckBox("Lights"); self.chk_sync_r = QtWidgets.QCheckBox("Render")
        self.chk_sync_l.setToolTip("Sync brings the rig's lights (remembered per shot)")
        self.chk_sync_r.setToolTip("Sync brings the render: resolution, settings, passes (remembered per shot)")
        for ck in (self.chk_sync_l, self.chk_sync_r):
            ck.setChecked(True); self.foot.addWidget(ck)
            ck.toggled.connect(self._sync_what_changed)
        self.foot.addWidget(self.flat_button("Refresh", self.refresh))
        self.btn_main = self.main_button("Sync", self._main)
        self.foot.addWidget(self.btn_main)

        self.cb_rig.currentTextChanged.connect(self._rig_changed)
        self.cb_ver.currentIndexChanged.connect(self._ver_changed)
        self.cb_seq.activated.connect(self._seq_picked)
        self.btn_key.clicked.connect(lambda: self._switch_mode("key"))
        self.btn_shotmode.clicked.connect(lambda: self._switch_mode("shot"))
        self.btn_prev.clicked.connect(lambda: self._set_quality("preview"))
        self.btn_final.clicked.connect(lambda: self._set_quality("final"))
        self.tree.itemSelectionChanged.connect(self._select_in_scene)
        self.tree.itemSelectionChanged.connect(self._controls)
        self.chk_sel.toggled.connect(lambda v: self._save_cfg(select=v))
        self.refresh()
        self.setMinimumSize(650,460)
        presentation.fit(self,900,self.cfg.get("window_size"))

    def closeEvent(self,event):
        if not (self.isMaximized() or self.isMinimized() or self.isFullScreen()):
            self._save_cfg(window_size=[self.width(),self.height()])
        super().closeEvent(event)

    # ── config ──
    def _save_cfg(self, **kw):
        self.cfg.update(kw)
        try:
            os.makedirs(os.path.dirname(self.CFG), exist_ok=True)
            with open(self.CFG, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=1)
        except Exception:
            pass

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and self.isActiveWindow() and not self._busy:
            if self._scene_path() != getattr(self, "_ctx_path", None):
                self.refresh()                       # another .max was opened: another shot, its mode, its version
            else:
                self._refresh_diff()

    @staticmethod
    def _scene_path():
        return os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else ""

    # ── context: which shot is open, where the sequence's rigs are ──
    def _context(self):
        path = os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else ""
        info = P.parse_path(path) if path else None
        if not info:
            return None
        base = P.pipeline_base(path)
        shots = P.list_shots(info["project"], info["seq"], base)
        pattern = self.cfg.get("master_pattern") or self.R.DEFAULT_MASTER_PATTERN
        task = self.R.lighting_task(P.tasks_template())
        root_of = lambda sh: self.R.rig_root(P.publish_dir(info["project"], info["seq"], sh, task, base))
        projects_of = lambda sh: P.scenes_dir(info["project"], info["seq"], sh, task, base)
        master = self.R.find_master_shot(shots, pattern, root_of=root_of)
        return dict(info, master=master, pattern=pattern, own_root=root_of(info["shot"]), base=base, task=task,
                    project_dir=P.project_dir(info["project"], base),
                    shots=shots, root_of=root_of, projects_of=projects_of,
                    marked=bool(master) and self.R.read_master_mark(root_of(master)) is not None,
                    projects=projects_of(info["shot"]),
                    root=root_of(master) if master else None,
                    is_master=bool(master) and master.lower() == info["shot"].lower())

    def refresh(self):
        self.ctx = self._context()
        self._ctx_path = self._scene_path()
        manual = self.cfg.get("manual_root") if not self.ctx else None
        self.cb_seq.blockSignals(True); self.cb_seq.clear()
        self.master_lbl.hide()
        if self.ctx:
            self.shot_lbl.setText(f"{self.ctx['project']}  ·  {self.ctx['seq']}  ·  {self.ctx['shot']}")
            self.root = self.ctx["root"]
            for sh in self.ctx["shots"]:
                self.cb_seq.addItem(sh, sh)
            guess = self.R.sequence_shot_name(self.ctx["shot"], self.ctx["shots"])
            if guess and guess.lower() not in [s.lower() for s in self.ctx["shots"]]:
                self.cb_seq.addItem(f"＋ New sequence shot: {guess}", "new:" + guess)
            self.cb_seq.addItem("＋ New sequence shot…", "new:")
            if self.ctx["master"]:
                self.cb_seq.setCurrentIndex(self.cb_seq.findData(self.ctx["master"]))
                self.seq_how.setText("chosen" if self.ctx["marked"] else f"matches {self.ctx['pattern']}")
                self.master_lbl.setText("")
                self.cb_seq.setToolTip(f"Keeps the sequence's rigs:\n{self.root}")
            else:
                self.cb_seq.setCurrentIndex(-1)
                self.seq_how.setText("none yet")
                self.master_lbl.setText(f"Sequence {self.ctx['seq']} has no sequence shot yet: pick one, or create "
                                        f"{guess or 'it'} — Publish asks too.")
                self.master_lbl.show()
        else:
            self.root = manual
            self.shot_lbl.setText("Scene outside the pipeline")
            self.seq_how.setText("")
            self.master_lbl.setText("Save the scene in a shot of the pipeline to find its sequence's rigs.")
            self.master_lbl.show()
        self.cb_seq.setEnabled(bool(self.ctx))
        self.cb_seq.blockSignals(False)
        self.project = self.RR.load_project((self.ctx or {}).get("project_dir"))
        try:
            what = self.S.get_sync_what()
        except Exception:
            what = {"lights": True, "render": True}
        for ck, on in ((self.chk_sync_l, what["lights"]), (self.chk_sync_r, what["render"])):
            ck.blockSignals(True); ck.setChecked(on); ck.blockSignals(False)
        self._show_inbox()
        names = self.R.list_rigs(self.root) if self.root else []
        keep = self.cb_rig.currentText() or self._tagged_rig() or self.cfg.get("rig", "")
        self.cb_rig.blockSignals(True)
        self.cb_rig.clear(); self.cb_rig.addItems(names)
        missing = bool(names and keep and self.R.safe_name(keep) not in names)
        self.cb_rig.lineEdit().setPlaceholderText("Choose a published rig" if missing else "")
        if missing:
            self.cb_rig.setCurrentIndex(-1)
        else:
            self.cb_rig.setCurrentText(keep or (names[0] if names else ""))
        self.cb_rig.blockSignals(False)
        self._rig_changed(self.cb_rig.currentText())
        if missing:
            self.rig_info.setText(f"{keep} was not found. Choose a rig in Name, then use Relink to rig to keep these lights.")

    def _tagged_rig(self):
        """Rig the scene's lights belong to (most lights)."""
        count = {}
        try:
            for d in self.S.read_lights():
                if d.get("rig"):
                    count[d["rig"]] = count.get(d["rig"], 0) + 1
        except Exception:
            return ""
        return max(count, key=count.get) if count else ""

    def _versions(self):
        name = self.cb_rig.currentText().strip()
        return self.R.list_versions(self.root, self.R.safe_name(name)) if (self.root and name) else []

    # ── mode and pinned version, from the shot setup file (or the lights' tags) ──
    def _read_mode(self, vers):
        d = self._load_shot()
        mode = (d or {}).get("mode")
        pinned = int(d["based_on"]) if d and d.get("based_on") else None
        rig_key = ((self.ctx or {}).get("shot", "") + "|" +
                   (self.R.safe_name(self.cb_rig.currentText()) if self.cb_rig.currentText().strip() else "")).lower()
        if mode is None and getattr(self, "_mode_for", None) == rig_key:
            mode = self.mode                             # not saved yet: what this session already decided
            pinned = pinned or self.pinned
        self._mode_for = rig_key
        if pinned is None:
            name = self.R.safe_name(self.cb_rig.currentText() or "x").lower()
            tags = [int(x["version"]) for x in self._lights() if (x.get("rig") or "").lower() == name
                    and str(x.get("version") or "").isdigit()]
            pinned = max(tags) if tags else None
        if mode not in ("key", "shot"):
            # no setup yet: the first shot lit (no version) or the sequence shot is the key shot
            choosing = not self.cb_rig.currentText().strip() and self.cb_rig.count()>0
            mode = "key" if (not choosing and (not vers or (self.ctx and self.ctx.get("is_master")))) else "shot"
        self.mode, self.pinned = mode, pinned

    def _lights(self):
        try:
            return self.S.read_lights()
        except Exception:
            return []

    def _rig_changed(self, name):
        vers = self._versions()
        self._read_mode(vers)
        self.cb_ver.blockSignals(True); self.cb_ver.clear()
        latest = vers[-1][0] if vers else None
        for v, p in reversed(vers):
            tags = [t for t, on in (("latest", v == latest), ("pinned", self.mode == "shot" and v == self.pinned)) if on]
            self.cb_ver.addItem(f"v{v:03d}" + (f"  ({', '.join(tags)})" if tags else ""), p)
        # Shot mode compares with its pinned version; Key shot with the latest
        want = self.pinned if (self.mode == "shot" and self.pinned) else latest
        for i in range(self.cb_ver.count()):
            if self.cb_ver.itemText(i).startswith(f"v{want:03d}" if want else "~"):
                self.cb_ver.setCurrentIndex(i)
        self.cb_ver.blockSignals(False)
        self._ver_changed()

    def _filter_list(self,*args):
        tree = self.tree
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

    def _controls(self,*args):
        if not self.rig or self.mode!="shot" or not self.ctx:
            return
        selected = bool(self.scope_combo.currentIndex())
        rows = self._selected_rows() if selected else []
        self.source_combo.setEnabled(not selected or bool(rows and all(r.get("rig") for r in rows)))
        cfg = self.rig.get("lighting_sources",{})
        default = cfg.get("default","")
        values = {cfg.get("by_id",{}).get(r["id"],default) for r in rows} if selected else {default}
        self.source_combo.setCurrentIndex(self.source_combo.findData(values.pop()) if len(values)==1 else -1)

    def _choose_light_source(self,i):
        ids = None
        if self.scope_combo.currentIndex():
            ids = {r["id"] for r in self._selected_rows() if r.get("rig")}
            if not ids:
                return
        self._change_source(self.source_combo.itemData(i),ids)

    def _restore_local(self,ids):
        if not self._source_ready():
            return
        saved = self.F.state(self.rig).get("local_backup",{})
        if not ids or not ids.issubset(saved):
            return
        def prepare():
            base = self.R.load_rig(self.cb_ver.currentData())
            new = self.F.configure(self.ctx,base,self.rig,self.F.FREE,ids,[saved[i] for i in ids])
            return new,self.F.differences(self.S,self.rig,new,ids)
        result = self._run("Read local lights",prepare)
        if not result:
            return
        new,rows = result
        if QtWidgets.QMessageBox.question(self,"Restore local lights",
                "Restore the previous local values for %d selected light(s) as independent lights?"%len(ids))!=QtWidgets.QMessageBox.Yes:
            return
        if self._source_ready():
            self._apply_source(new,rows,{(uid,k) for uid,_,k,_,_ in rows})

    def _source_controls(self):
        enabled = bool(self.ctx and self.ctx.get("root") and self.mode=="shot" and self.rig)
        self.source_bar.setVisible(enabled)
        if not enabled:
            return
        cfg = self.F.state(self.rig)
        self.source_combo.clear()
        self.source_combo.addItem("Key shot",self.F.KEY)
        self.source_combo.addItem("Independent",self.F.FREE)
        for sh in self.ctx["shots"]:
            if sh!=self.ctx["shot"]:
                self.source_combo.addItem(sh,sh)
        self.source_combo.setCurrentIndex(self.source_combo.findData(cfg["default"]))
        latest = self.F.available(self.ctx,self.rig["name"],cfg)
        pending = [s for s,v in latest.items() if v>cfg["pins"].get(s,0)]
        self.pending_sources = set(pending)
        self.key_updates = set()
        versions = self._versions()
        if versions and versions[-1][0]>self.rig["version"]:
            try:
                latest_rig = self.R.load_rig(versions[-1][1])
                self.key_updates = {c["id"] for c in self.R.rig_changes(self.rig,latest_rig)}
            except Exception as exc:
                self.update_lbl.setToolTip(str(exc))
        self.source_update.setText("Update available…" if pending else "Check updates…")
        self.source_update.setEnabled(bool(latest))
        self.source_update.setToolTip("\n".join("%s   v%03d → v%03d"%(s,cfg["pins"][s],v)
                                                 for s,v in latest.items()))
        self.source_bar.setEnabled(not self.pinned or self.rig["version"]==self.pinned)

    def _source_ready(self):
        if self._scene_path()!=self._ctx_path:
            self.refresh()
            return False
        return bool(self.ctx and self.mode=="shot" and self.rig and
                    (not self.pinned or self.rig["version"]==self.pinned))

    def _share_lights(self):
        if not self._source_ready():
            return
        if QtWidgets.QMessageBox.question(self,"Publish shot lights",
                "Publish the current lighting of %s for other shots? Render settings and lights marked Only in this shot stay local." %
                self.ctx["shot"])!=QtWidgets.QMessageBox.Yes:
            return
        self._refresh_diff()
        def share():
            self.S.save_shot(self._shot_path(),self.rig,shot=self.ctx["shot"],mode=self.mode)
            return self.F.publish(self.ctx,self.rig,self.F.snapshot(self.S,self.rig))
        version = self._run("Publish shot lights",share)
        if version:
            self.sum_lbl.setText("Published %s lighting v%03d for other shots"%(self.ctx["shot"],version))

    def _change_source(self,source=None,ids=None):
        if not self._source_ready():
            return
        def prepare():
            base = self.R.load_rig(self.cb_ver.currentData())
            if source is not None:
                frozen = self.F.snapshot(self.S,self.rig) if source==self.F.FREE else None
                new = self.F.configure(self.ctx,base,self.rig,source,ids,frozen)
            else:
                cfg = self.F.state(self.rig)
                self.F.check_cycle(self.ctx,base["name"],cfg)
                for shot,ver in self.F.available(self.ctx,base["name"],cfg).items():
                    if ver < cfg["pins"][shot]:
                        raise ValueError("Source unavailable: "+shot)
                    cfg["pins"][shot] = ver
                new = self.F.compose(self.ctx,base,cfg)
            rows = self.F.differences(self.S,self.rig,new,ids)
            return new,rows
        result = self._run("Compare shot lights",prepare)
        self._source_controls()
        if not result:
            return
        new,rows = result
        cfg = self.F.state(new)
        versions = ", ".join("%s v%03d"%(s,v) for s,v in cfg["pins"].items())
        take = self._source_review(("Selected lights · " if ids else "All lights · ")+
            ("Independent" if source==self.F.FREE else "Key shot" if source==self.F.KEY else versions),rows)
        if take is None or not self._source_ready():
            return
        self._apply_source(new,rows,take)

    def _apply_source(self,new,rows,take):
        def apply():
            self.F.remember_local(self.S,self.rig,new,rows,take)
            return self.F.apply(self.S,new,rows,take,save=lambda: self.S.save_shot(
                self._shot_path(),new,shot=self.ctx["shot"],mode=self.mode))
        out = self._run("Apply shot lights",apply)
        if out:
            self._rig_changed(self.cb_rig.currentText())
            self._report(out)

    def _source_review(self,title,rows):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Light Rig · Shot lights")
        dlg.setStyleSheet(self.styleSheet())
        layout = QtWidgets.QVBoxLayout(dlg)
        layout.addWidget(self.label(title,"value"))
        mode = QtWidgets.QComboBox()
        mode.addItems(["Update changes · keep local overrides","Update selected","Replace all linked values","Keep local values"])
        layout.addWidget(mode)
        tree = QtWidgets.QTreeWidget()
        tree.setHeaderLabels(["Light","Property","Status"])
        tree.setColumnWidth(0,255)
        tree.setColumnWidth(1,210)
        tree.setMinimumSize(670,300)
        tree.setRootIsDecorated(False)
        layout.addWidget(tree)
        for uid,name,k,incoming,local in rows:
            label = "New light" if k=="@new" else self._key_label(k)
            status = "Conflict" if local and incoming else "Override" if local else "Source change" if incoming else "Different"
            it = QtWidgets.QTreeWidgetItem([name,label,status])
            it.setFlags(it.flags()|QtCore.Qt.ItemIsUserCheckable)
            tree.addTopLevelItem(it)
        def preset(i):
            tree.blockSignals(True)
            for j,(_,_,_,incoming,local) in enumerate(rows):
                tree.topLevelItem(j).setCheckState(0,QtCore.Qt.Checked if i==2 or
                      (i==0 and incoming and not local) else QtCore.Qt.Unchecked)
            tree.blockSignals(False)
        preset(0)
        mode.activated.connect(preset)
        tree.itemChanged.connect(lambda *_:mode.setCurrentIndex(1))
        layout.addWidget(self._hint("Checked properties come from the source. Unchecked differences stay local. "
            "No lights are deleted. OK pins the version even when keeping local values." if rows else
            "No different values. OK saves this lighting source and version."))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok|QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        layout.addWidget(bb)
        if dlg.exec()!=QtWidgets.QDialog.Accepted:
            return None
        return {(uid,k) for i,(uid,_,k,_,_) in enumerate(rows)
                if tree.topLevelItem(i).checkState(0)==QtCore.Qt.Checked}

    def _ver_changed(self, *a):
        p = self.cb_ver.currentData()
        self.rig = None
        if p:
            try:
                base = self.R.load_rig(p)
                self.rig = self.F.compose(self.ctx,base,self.F.state(self._load_shot())) if self.mode=="shot" else base
            except Exception as e:
                self.rig_info.setText(f"Could not read {p}: {e}")
                self._show_mode()
                self.tree.clear()
                return
        if self.rig:
            src = self.rig.get("source", {})
            note = f"  ·  {self.rig['note']}" if self.rig.get("note") else ""
            self.rig_info.setText(f"{len(self.rig['lights'])} lights  ·  key shot {src.get('shot') or '?'}  ·  "
                                  f"{src.get('user', '?')}  ·  {str(src.get('date', '')).replace('T', ' ')[:16]}{note}")
        elif not self.cb_rig.currentText().strip() and self.cb_rig.count():
            self.rig_info.setText("Choose a published rig in Name.")
        elif self.cb_rig.currentText().strip():
            self.rig_info.setText("New rig — Publish… (Key shot) writes its v001 in the sequence shot.")
        else:
            self.rig_info.setText("No rig in this sequence yet. Light the key shot, type a name and Publish….")
        if self.cb_rig.currentText().strip():
            self._save_cfg(rig=self.cb_rig.currentText().strip())
        self._show_mode()
        self._update_shot_file_label()
        self._refresh_diff()

    def _show_mode(self):
        self._source_controls()
        key = self.mode == "key"
        self.relink_btn.setVisible(bool(not key and self.ctx and self.rig))
        self.clean_btn.setVisible(bool(not key and self.ctx and self._versions()))
        self.btn_key.setChecked(key); self.btn_shotmode.setChecked(not key)
        self.badge.setText("KEY SHOT" if key else "SHOT")
        warn = bool(self.ctx) and not self.ctx.get("master")
        self.badge.setStyleSheet(f"color: {IC_ACCENT2 if key else IC_ACCENT}; border: 1px solid {'#806c2c' if key else '#2f7f8f'};"
                                 " border-radius: 3px; padding: 1px 8px; font-size: 8pt; font-weight: 600;")
        seq = (self.ctx or {}).get("master") or "the sequence shot"
        self.mode_lbl.setText(f"What you change is the rig — Publish sends it to {seq}" if key else
                              "Pinned to the rig — what you change here stays as this shot's override")
        self.btn_main.setEnabled(bool(self.cb_rig.currentText().strip()))
        self.btn_main.setText("Publish…" if key else "Sync")
        self.chk_sync_l.setVisible(not key); self.chk_sync_r.setVisible(not key)
        self.btn_main.setToolTip(f"New version of the rig with this shot's lights, in {seq}" if key else
                                 "Creates the missing lights and puts back the rig's values — this shot's overrides stay")
        self.btn_revert.setToolTip("Puts the rig's values back on the selected lights (drops what isn't published)" if key else
                                   "Drops the overrides of the selected lights and puts the rig's values back")
        self.lights_hint.setText(
            "Key shot: light the base here. Unpublished = differs from the latest version; Publish… makes it the rig for "
            "every shot. When the base is good, switch to Shot: from then on what you change here is this shot's own."
            if key else
            "Shot: what you change here becomes an override on its own (Override) and is saved with the shot. Sync creates "
            "missing lights and keeps the overrides. Revert puts the rig's values back on the selected lights.")
        latest = (self._versions() or [(None, None)])[-1][0]
        newer = (not key) and self.pinned and latest and latest > self.pinned
        self.update_lbl.setText(f"v{latest:03d} available — this shot is pinned to v{self.pinned:03d}" if newer else "")
        self.btn_update.setVisible(bool(newer))
        self.update_lbl.setVisible(bool(newer))
        self._show_quality()

    # ── shot setup file: <shot>/3D/8_lighting/1_projects/lightrig/<rig>_shot.json ──
    def _shot_path(self):
        if not (self.ctx and self.ctx.get("projects") and self.cb_rig.currentText().strip()):
            return None
        return self.R.shot_file(self.ctx["projects"], self.cb_rig.currentText())

    def _load_shot(self):
        p = self._shot_path()
        return self.R.load_shot_setup(p) if p else None

    def _update_shot_file_label(self):
        p = self._shot_path()
        if not p:
            self.shot_file_lbl.setText("")
            return
        d = self.R.load_shot_setup(p)
        if d:
            self.shot_file_lbl.setText(f"Shot setup saved {str(d.get('saved', '')).replace('T', ' ')[5:16]}  ·  "
                                       f"{len(d['overrides'])} light(s) with overrides  ·  {len(d['shot_lights'])} own light(s)")
        else:
            self.shot_file_lbl.setText("Shot setup not saved yet")
        self.shot_file_lbl.setToolTip("Saved with the shot (mode, pinned version, overrides, own lights):\n" + p)

    def _save_shot(self, rig=None):
        """After every change: overrides, own lights, mode and pinned version go to the shot file."""
        p = self._shot_path()
        rig = rig or self.rig
        if not p or rig is None:
            return
        try:
            self.S.save_shot(p, rig, shot=self.ctx.get("shot", ""), mode=self.mode)
        except Exception as e:
            print(f"[Light Rig] could not save the shot setup {p}: {e}")
        self._update_shot_file_label()

    # ── diff table ──
    def _refresh_diff(self):
        try:
            lights = self.S.read_lights()
        except Exception as e:
            self.sum_lbl.setText(f"Could not read the lights: {e}"); return
        if self.rig is None and self.cb_rig.currentText().strip():
            name = self.R.safe_name(self.cb_rig.currentText())
            self.rows = self.R.diff({"name": name, "lights": []}, lights)
        else:
            self.rows = self.S.placement_diff(self.rig, lights)
        self._drop_excluded()
        # Shot mode, compared with the pinned version: what differs is this shot's — an override on its own
        if self.mode == "shot" and self.rig and self.pinned and int(self.rig.get("version", 0)) == self.pinned:
            auto = [r for r in self.rows if r["status"] == "changed"]
            try:
                cleared = self.S.clear_inherited_pose(self.rows)
            except Exception as e:
                print(f"[Light Rig] could not clear inherited pose flags: {e}")
                cleared = False
            if auto or cleared:
                try:
                    if auto:
                        self.S.keep_overrides(auto)
                    self.rows = self.S.placement_diff(self.rig, self.S.read_lights())
                    self._drop_excluded()
                    if auto or not any(r["status"] == "missing" for r in self.rows):
                        self._save_shot()
                except Exception as e:
                    print(f"[Light Rig] could not keep the overrides: {e}")
        key = self.mode == "key"
        sel = {it.data(0, QtCore.Qt.UserRole) for it in self.tree.selectedItems()}
        self.tree.blockSignals(True); self.tree.clear()
        order = {"changed": 0, "missing": 1, "override": 2, "untracked": 3, "ok": 4, "removed": 5}
        config = self.F.state(self.rig)
        for i, r in sorted(enumerate(self.rows), key=lambda x: (order[x[1]["status"]], x[1]["name"].lower())):
            text, col = (self.ST_KEY.get(r["status"]) if key else None) or self.ST[r["status"]]
            diffs = ", ".join(self._key_label(k) for k in r["changed"] + (r["overridden"] if key else []))
            if r["overridden"] and not key:
                diffs = (diffs + "   " if diffs else "") + ", ".join(self._key_label(k) for k in r["overridden"])
            if r["status"] == "missing":
                diffs = ("in the rig, not in this shot — Publish leaves it out of the rig, Revert brings it back" if key
                         else "not in this shot — Sync creates it")
            elif r["status"] == "removed":
                diffs = "left the rig — delete it by hand if it isn't needed"
            elif r["status"] == "untracked":
                if key:
                    diffs = "Publish adds it to the rig"
                elif (r["scene"] or {}).get("duplicate"):
                    diffs = "copy of a rig light — kept as this shot's own light"
                elif r["id"]:
                    text = "Shot light"
                    diffs = "only in this shot — saved in the shot file"
                else:
                    diffs = "only in this shot — kept as this shot's own light"
            sc_ = r.get("scene") or {}
            if sc_.get("shot_only"):
                text, col = "Only this shot", "#9a8cc8"
                diffs = ("from the rig — right-click › Back to the rig returns it" if sc_.get("from") else
                         "the key shot keeps it, Publish leaves it out — right-click › Move to the rig" if key else
                         "a light of this shot — right-click › Move to the rig")
            tag = "Key shot" if r.get("rig") or key else "Local"
            src = ""
            if not key and r.get("rig"):
                src = config["by_id"].get(r["id"],config["default"])
                if src or r["id"] in config["by_id"]:
                    tag = ("Independent" if src==self.F.FREE else "%s v%03d"%(src,config["pins"][src]) if src else "Key shot")

            pending = not key and (src in getattr(self,"pending_sources",set()) or
                                   (not src and r["id"] in getattr(self,"key_updates",set())))
            local = bool(r.get("overridden") or sc_.get("shot_only") or src==self.F.FREE)
            if pending and r["status"]!="missing":
                text,col = "Update available","#d4b44a"
            elif src and src!=self.F.FREE and r["status"]=="ok":
                text,col = "Linked","#7eb7ef"
            it = QtWidgets.QTreeWidgetItem([r["name"] or "(unnamed)", text, diffs, tag])
            it.setToolTip(0,diffs)
            it.setToolTip(3,tag)
            it.setData(0,QtCore.Qt.UserRole+2,([1] if local else [])+([2] if pending else [])+([3] if r["status"]=="missing" else []))
            it.setData(0, QtCore.Qt.UserRole, i)
            it.setForeground(1, QtGui.QColor(col))
            if r["status"] in ("removed",) or (r["status"] == "untracked" and not key):
                it.setForeground(0, QtGui.QColor("#8c8c8c"))
            it.setToolTip(2, diffs)
            self.tree.addTopLevelItem(it)
            if i in sel:
                it.setSelected(True)
        self.tree.blockSignals(False)
        self._filter_list()
        s = self.R.summary(self.rows)
        if key:
            unpub = s["changed"] + s["override"] + s["untracked"] + s["missing"]
            self.sum_lbl.setText((f"{unpub} unpublished change(s)" if unpub else "Everything published") +
                                 (f"  ·  {s['ok']} ok" if s["ok"] else ""))
        else:
            parts = [f"{s[k]} {self.ST[k][0].lower()}" for k in ("ok", "changed", "override", "missing", "removed", "untracked") if s[k]]
            self.sum_lbl.setText("  ·  ".join(parts) if parts else "No lights in the scene")
        self._refresh_render()

    @staticmethod
    def _key_label(k):
        return {"transform": "position / rotation / scale", "target": "target", "parent": "parent", "class": "light type",
                "name": "name", "layer": "layer"}.get(k, k)

    # ── render ──

    def _sync_what_changed(self, *_):
        try:
            self.S.set_sync_what(self.chk_sync_l.isChecked(), self.chk_sync_r.isChecked())
        except Exception:
            pass

    # ── sizes: % of the plate, a width or a height (the plate's aspect) ──

    def _check(self):
        try:
            scene = self.RR.flat(self.S.read_render())
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Check", f"Could not read the render settings: {e}"); return
        vers = self._versions()
        latest = vers[-1][0] if vers else None
        issues = self.RR.check(self.project, scene, self._quality(), self.rrows, self.pinned, latest, self.mode)
        s = self.R.summary(self.rows)
        if self.mode == "shot" and (s["missing"] or s["changed"]):
            issues.append(f"{s['missing'] + s['changed']} light(s) not in step with the rig — Sync.")
        if self.mode == "key" and (s["changed"] or s["override"] or s["untracked"] or s["missing"]):
            issues.append("Key shot with unpublished lights — Publish, or they render only here.")
        if not (self.project or {}).get("plate"):
            issues.append("The project has no render standard yet (tab Project).")
        if issues:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Check", "Before rendering:\n\n• " + "\n• ".join(issues))
            self.sum_lbl.setText(f"Check: {len(issues)} thing(s) to look at")
        else:
            QtWidgets.QMessageBox.information(self, "Light Rig · Check", "Ready to render.")
            self.sum_lbl.setText("Check: ready to render")
        return issues

    # ── Key shot ⇄ Shot ──
    def _switch_mode(self, mode):
        if mode == self.mode:
            self._show_mode(); return
        if not self.ctx:
            QtWidgets.QMessageBox.warning(self, "Light Rig", "Save the scene in a shot of the pipeline first.")
            self._show_mode(); return
        if mode == "shot":
            if not self._versions():
                QtWidgets.QMessageBox.information(self, "Light Rig · Shot mode",
                    "The rig has no version yet. Publish… the base first — then switch to Shot.")
                self._show_mode(); return
            s = self.R.summary(self.rows)
            proj = self._project_keys()
            runpub = [r["key"] for r in self.rrows if r["status"] in ("changed", "missing") and r["key"] not in proj]
            unpub = s["changed"] + s["override"] + s["untracked"] + s["missing"] + len(runpub)
            if unpub:
                box = QtWidgets.QMessageBox(self)
                box.setWindowTitle("Light Rig · This is the base")
                box.setText(f"{unpub} change(s) of this shot aren't published.")
                box.setInformativeText("Publish them first so they are the base of every shot, or switch as it is: "
                                       "then they stay as this shot's overrides.")
                b_pub = box.addButton("Publish first…", QtWidgets.QMessageBox.AcceptRole)
                b_keep = box.addButton("Switch — keep them as overrides", QtWidgets.QMessageBox.DestructiveRole)
                box.addButton(QtWidgets.QMessageBox.Cancel)
                box.exec() if hasattr(box, "exec") else box.exec_()
                if box.clickedButton() == b_pub:
                    if not self._publish():
                        self._show_mode(); return
                elif box.clickedButton() != b_keep:
                    self._show_mode(); return
                else:
                    self.S.keep_render_overrides([k for k in runpub if any(r["key"] == k and r["status"] == "changed" for r in self.rrows)])
            vers = self._versions()
            self.mode, self.pinned = "shot", vers[-1][0]
            self._save_shot(self.R.load_rig(vers[-1][1]))
            self._rig_changed(self.cb_rig.currentText())
            self.sum_lbl.setText(f"Shot mode — pinned to v{self.pinned:03d}. What you change now is this shot's own.")
        else:
            s = dict(self.R.summary(self.rows))
            s["override"] += self.RR.summary(self.rrows)["override"]
            src = ((self.rig or {}).get("source") or {}).get("shot")
            msg = f"Make {self.ctx['shot']} the key shot of the rig?\n\nWhat you change here becomes the rig: Publish sends it to every shot."
            if src and src.lower() != self.ctx["shot"].lower():
                msg += f"\n\nThe latest version was published from {src}."
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle("Light Rig · Key shot")
            box.setText(msg)
            b_go = b_drop = None
            if s["override"]:
                box.setInformativeText(f"{s['override']} light(s) have overrides. Keep them (they are published with the next "
                                       "Publish) or drop them (the rig's values come back)?")
                b_go = box.addButton("Keep them", QtWidgets.QMessageBox.AcceptRole)
                b_drop = box.addButton("Drop them", QtWidgets.QMessageBox.DestructiveRole)
            else:
                b_go = box.addButton("Key shot", QtWidgets.QMessageBox.AcceptRole)
            box.addButton(QtWidgets.QMessageBox.Cancel)
            box.exec() if hasattr(box, "exec") else box.exec_()
            if box.clickedButton() not in (b_go, b_drop):
                self._show_mode(); return
            if box.clickedButton() == b_drop and self.rig:
                out = self._run("Revert", lambda: self.S.sync(self.rig, revert=True))
                if out:
                    print("[Light Rig]\n  " + "\n  ".join(out[2]))
                self._sync_render(revert=True)
            self.mode = "key"
            self._save_shot()
            self._rig_changed(self.cb_rig.currentText())
            self.sum_lbl.setText(f"Key shot — what you change is the rig. Publish… sends it to {self.ctx.get('master') or 'the sequence shot'}.")

    # ── newer version (Shot mode) ──
    def _update(self):
        """Brings the newer version — you pick what comes: what you leave out stays as this shot has it (overrides)."""
        vers = self._versions()
        if not vers or not self.pinned or not self.rig:
            return
        latest_v, latest_p = vers[-1]
        old_p = dict(vers).get(self.pinned)
        new = self.R.load_rig(latest_p)
        old = self.R.load_rig(old_p) if old_p else None
        cfg = self.F.state(self.rig)
        new = self.F.compose(self.ctx,new,cfg)
        old = self.F.compose(self.ctx,old,cfg)
        changes = self.R.rig_changes(old, new)
        rchanges = self.RR.render_changes((old or {}).get("render"), new.get("render"))
        ovr = {r["id"]: set(r["overridden"]) for r in self.rows if r.get("overridden")}
        rovr = set(self.S.get_render_overrides() or [])
        items = []                       # (id, text, checkable)
        for c in changes:
            if c["status"] == "changed":
                kept = [k for k in c["keys"] if k in ovr.get(c["id"], set())]
                gets = [k for k in c["keys"] if k not in kept]
                if not gets:
                    continue
                items.append(("L:" + c["id"], f"{c['name']}: " + ", ".join(self._key_label(k) for k in gets) +
                              (f"   (kept here: {', '.join(self._key_label(k) for k in kept)})" if kept else ""), True))
            elif c["status"] == "added":
                items.append(("A:" + c["id"], f"{c['name']}: new light", True))
            else:
                items.append(("R:" + c["id"], f"{c['name']}: left the rig (stays here as Not in rig)", False))
        for k in rchanges:
            if k in rovr:
                continue
            items.append(("K:" + k, f"Render · {self.RR.label(k)}", True))
        src = new.get("source") or {}
        title = (f"Update {self.ctx['shot'] if self.ctx else 'this shot'} from v{self.pinned:03d} to v{latest_v:03d}"
                 f"  (from {src.get('shot') or '?'}{' — ' + new['note'] if new.get('note') else ''})")
        skip = self._pick_update(title, items)
        if skip is None:
            return
        # what's left out stays as this shot has it
        def prepare():
            lights = {d["id"]: d for d in self.S.read_lights() if d.get("id")}
            for c in changes:
                if c["status"] == "changed" and ("L:" + c["id"]) in skip and c["id"] in lights:
                    nd = lights[c["id"]]["_node"]
                    self.S.set_overrides(nd, sorted(set(self.S.get_overrides(nd)) | set(c["keys"])))
            ks = [i[2:] for i in skip if i.startswith("K:")]
            if ks:
                self.S.keep_render_overrides(ks)
            return True
        no_new = {i[2:] for i in skip if i.startswith("A:")}
        ids = [l["id"] for l in new["lights"] if l["id"] not in no_new] if no_new else None
        shot = self._load_shot()
        recover = self._recover_choice(shot,ids,new)
        if recover is None or self._scene_path()!=self._ctx_path or not self._run("Update",prepare):
            return
        out = self._run("Update", lambda: self.S.sync(new, ids=ids, shot=shot,recover=recover))
        if out:
            rout = self._sync_render(shot=shot, rig_render=new.get("render") or {})
            if rout:
                out = (out[0], out[1], out[2] + rout[2])
            self.pinned = latest_v
            self._save_shot(new)
            self._rig_changed(self.cb_rig.currentText())
            self._report(out[2] + ([f"  left out: {len(skip)} — they stay as this shot has them"] if skip else []))

    def _pick_update(self, title, items):
        """Checklist of what an Update brings. Returns the ids left out (set) or None (cancel)."""
        if getattr(self, "_test_update_skip", None) is not None:   # offline tests
            return set(self._test_update_skip)
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Light Rig · Update"); dlg.setStyleSheet(self.styleSheet())
        v = QtWidgets.QVBoxLayout(dlg)
        lb = self.label(title, "value"); lb.setWordWrap(True); v.addWidget(lb)
        lst = QtWidgets.QListWidget(); lst.setMinimumSize(560, 260)
        for iid, text, chk in items:
            it = QtWidgets.QListWidgetItem(text); it.setData(QtCore.Qt.UserRole, iid)
            if chk:
                it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable); it.setCheckState(QtCore.Qt.Checked)
            else:
                it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEnabled)
            lst.addItem(it)
        if not items:
            lst.addItem("Nothing changes — only the version number")
        v.addWidget(lst)
        v.addWidget(self._hint("Untick what this shot shouldn't take: it stays as this shot has it (an override), a new "
                               "light isn't created (Sync brings it later). This shot's overrides stay as they are."))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
        if (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) != QtWidgets.QDialog.Accepted:
            return None
        return {lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())
                if lst.item(i).data(QtCore.Qt.UserRole) and (lst.item(i).flags() & QtCore.Qt.ItemIsUserCheckable)
                and lst.item(i).checkState() != QtCore.Qt.Checked}


    # ── a shot's pieces to the rig / the project ──
    def _menu(self):
        m = QtWidgets.QMenu(self); m.setStyleSheet(self.styleSheet())
        return m

    def _exec_menu(self, m, tree, pos):
        if getattr(self, "_test_menu", None) is not None:          # offline tests: the actions' texts
            self._test_menu = [a.text() for a in m.actions() if a.isEnabled() and a.text()]
            return
        m.exec(tree.viewport().mapToGlobal(pos)) if hasattr(m, "exec") else m.exec_(tree.viewport().mapToGlobal(pos))


    def _render_menu(self, pos):
        keys = [k for k in self._render_keys_selected() if k != self.RR.RES]
        m = self._menu()
        name = self.cb_rig.currentText().strip()
        nxt = (self._versions() or [(0, None)])[-1][0] + 1
        a = m.addAction(f"Publish to the rig {name} (v{nxt:03d})…", lambda: self._publish_piece(rkeys=keys))
        a.setEnabled(bool(keys) and self.rig is not None and self.mode == "shot")
        a.setToolTip("These settings / passes of this shot become the rig's: every shot gets them with Update")
        passes = [k for k in keys if k.startswith(self.RR.PP)]
        sc = self.RR.flat(self.S.read_render())
        std_ok = [k for k in passes if k in sc and not self.RR.is_light_pass({"class": sc[k].get("class"), "props": sc[k].get("props")})]
        b = m.addAction("Add to the project standard…", lambda: self._add_to_standard(std_ok))
        b.setEnabled(bool(std_ok) and bool((self.ctx or {}).get("project_dir")))
        m.addSeparator()
        c = m.addAction("Keep as this shot's", self._keep_render); c.setEnabled(bool(self._render_keys_selected()))
        self._exec_menu(m, self.rtree, pos)

    def _drop_excluded(self):
        """Rig lights this shot took for itself aren't Missing."""
        try:
            excl = set(self.S.get_excluded(self.cb_rig.currentText().strip()))
        except Exception:
            excl = set()
        if excl:
            self.rows = [r for r in self.rows if not (r["status"] == "missing" and r["id"] in excl)]

    def _move_scope(self, rows, to_rig):
        """Global ↔ only this shot (see scene.make_shot_only / make_global)."""
        name = self.cb_rig.currentText().strip()
        if not name or not rows:
            return
        key = self.mode == "key"
        if not to_rig and not key and any(r.get("rig") for r in rows):
            if not getattr(self, "_test_confirm", None) and QtWidgets.QMessageBox.question(self, "Light Rig",
                    f"Take {', '.join(r['name'] for r in rows[:4])} out of the rig for this shot only?\n\n"
                    "It stays here as this shot's own light (on the _shot layer); Sync doesn't bring the rig's back. "
                    "Right-click › Back to the rig returns it.",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        with pymxs.undo(True, "Light Rig · " + ("to the rig" if to_rig else "only this shot")):
            for r in rows:
                nd = r["scene"]["_node"]
                if to_rig:
                    self.S.make_global(nd, name)
                else:
                    self.S.make_shot_only(nd, name, key=key)
        self._save_shot()
        self._refresh_diff()
        self.sum_lbl.setText(f"{len(rows)} light(s) " + (
            ("back to the rig" if not key else "go into the next Publish, on the rig's layer") if to_rig else
            ("only in the key shot — Publish leaves them out" if key else "only in this shot now")))

    def _restore_lights(self, ids, group):
        out = self._run("Restore lights",lambda:self.S.restore_group(self.rig, ids, group))
        if out:
            self._save_shot()
            self._report(out)

    def _lights_menu(self, pos):
        rows = [r for r in self._selected_rows() if r.get("scene")]
        m = self._menu()
        name = self.cb_rig.currentText().strip()
        nxt = (self._versions() or [(0, None)])[-1][0] + 1
        pub = [r for r in rows if r["status"] in ("untracked", "override", "changed")]
        a = m.addAction(f"Publish to the rig {name} (v{nxt:03d})…", lambda: self._publish_piece(lights=pub))
        a.setEnabled(bool(pub) and self.rig is not None and self.mode == "shot")
        ids = {r["id"] for r in rows if r.get("rig") and not r["scene"].get("shot_only")}
        if ids and self.rig:
            if self.ctx and self.mode=="shot" and self.source_bar.isEnabled() and self.ctx.get("root"):
                if ids.issubset(self.rig.get("lighting_sources",{}).get("local_backup",{})):
                    m.addAction("Restore previous local lights…",lambda:self._restore_local(ids))
                links = m.addMenu("Lighting source for selected lights")
                for i in range(self.source_combo.count()):
                    source = self.source_combo.itemData(i)
                    links.addAction(self.source_combo.itemText(i),lambda checked=False,s=source:self._change_source(s,ids))
            sub = m.addMenu("Restore from lighting source")
            for label, group in (("Position, rotation and link","pose"), ("Use published root","root"),
                                 ("Intensity","intensity"), ("Other light properties","properties"),
                                 ("Layer","layer")):
                sub.addAction(label,lambda checked=False,g=group:self._restore_lights(ids,g))
        b = m.addAction("Copy to shots…", lambda: self._copy_to(rows))
        b.setEnabled(bool(rows) and bool(self.ctx))
        m.addSeparator()
        only = [r for r in rows if r["scene"].get("shot_only")]
        glob = [r for r in rows if not r["scene"].get("shot_only")]
        key = self.mode == "key"
        back = [r for r in only if key or r["scene"].get("from")]
        c = m.addAction("Back to the rig" if any(r["scene"].get("from") for r in back) else "Move to the rig",
                        lambda: self._move_scope(back, True))
        c.setEnabled(bool(back))
        c.setToolTip("Key shot: it goes into the next Publish, on the rig's layer. Shot: the rig's light again")
        d = m.addAction("Only in this shot", lambda: self._move_scope(glob, False))
        d.setEnabled(bool(glob) and self.rig is not None or (key and bool(glob)))
        d.setToolTip("Key shot: Publish leaves it out (it leaves the rig). Shot: out of the rig here only — "
                     "this shot's own light, on the _shot layer")
        self._exec_menu(m, self.tree, pos)

    def _publish_piece(self, lights=None, rkeys=None):
        """Some lights / render settings of this shot become the rig's: a new version from the latest, nothing else
        of this shot goes. Other shots get them with Update."""
        lights, rkeys = lights or [], rkeys or []
        vers = self._versions()
        if not vers or not (lights or rkeys):
            return
        latest_v, latest_p = vers[-1]
        if self.mode == "shot" and self.pinned and self.pinned < latest_v:
            QtWidgets.QMessageBox.information(self, "Light Rig · Publish",
                f"This shot is on v{self.pinned:03d}; the rig has v{latest_v:03d}. Update first, then publish what this "
                "shot adds (so it doesn't take the old version's values back).")
            return
        base = self.R.load_rig(latest_p)
        for r in lights:
            if not r["scene"].get("id"):
                self.S.save_shot(self._shot_path(), self.rig, shot=self.ctx.get("shot", ""), mode=self.mode)
                break
        scene_lights = {d["id"]: d for d in self.S.read_lights() if d.get("id")}
        picked = [scene_lights[r["scene"]["id"]] for r in lights if r["scene"].get("id") in scene_lights]
        for source in picked:
            if source.get("layer","").casefold()==(self.R.LAYER_PREFIX+base["name"]+"_shot").casefold():
                source["layer"] = self.R.LAYER_PREFIX+base["name"]
        new = self.R.rig_with_lights(base, picked)
        self.S.record_links(new,picked)
        sc = self.RR.flat(self.S.read_render()) if not rkeys else self._as_final(lambda: self.RR.flat(self.S.read_render()))
        if rkeys:
            new["render"] = self.RR.look_with(base.get("render"), sc, rkeys)
            ids = {l["id"] for l in new["lights"]}
            lost = []
            for k in rkeys:
                for i in ((sc.get(k) or {}).get("props", {}).get("lights") or {}).get("light_ids", []) if k.startswith(self.RR.PP) else []:
                    if i not in ids:
                        lost.append(self.RR.label(k))
            if lost and not getattr(self, "_test_confirm", None) and QtWidgets.QMessageBox.question(self, "Light Rig · Publish",
                    "These Light Selects point at lights of this shot that aren't in the rig: " + ", ".join(sorted(set(lost))) +
                    "\nOther shots get them without those lights. Publish the lights too (Lights tab) — go on anyway?",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        what = [r["name"] for r in lights] + [self.RR.label(k) for k in rkeys]
        new["note"] = f"from {self.ctx.get('shot', '?')}: " + ", ".join(what[:8]) + (" …" if len(what) > 8 else "")
        new["source"] = dict(new.get("source") or {}, piece_from=self.ctx.get("shot", ""))   # the key shot stays
        if not getattr(self, "_test_confirm", None) and QtWidgets.QMessageBox.question(self, "Light Rig · Publish",
                f"Publish to {base['name']} as v{latest_v + 1:03d}?\n\n" + "\n".join("  " + w for w in what[:20]) +
                "\n\nOnly these go (from v{0:03d}); the rest of this shot stays as it is. Other shots get them with Update.".format(latest_v),
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        ver, path = self.R.save_rig(self.root, new)
        name = base["name"]
        try:
            for d in self.S.read_lights():
                if d.get("id") in {x["id"] for x in picked}:
                    self.S.tag_published(d["_node"], name, ver)
                    self.S.make_global(d["_node"], name)
                    published = next(x for x in picked if x["id"]==d["id"])
                    self.S.move_to_layer(d["_node"],published.get("layer"))
                elif (d.get("rig") or "").lower() == name.lower():
                    self.S.set_tag(d["_node"], self.S.UP_VER, ver)
            if rkeys:
                self.S.set_render_overrides([k for k in self.S.get_render_overrides() if k not in rkeys])
        except Exception as e:
            print(f"[Light Rig] {e}")
        self.pinned = ver
        self._save_shot(self.F.compose(self.ctx,self.R.load_rig(path),self.F.state(self.rig)))
        self._rig_changed(self.cb_rig.currentText())
        self.sum_lbl.setText(f"v{ver:03d} published from this shot — {len(what)} thing(s); other shots: Update")


    # ── Copy to… / inbox ──
    def _copy_to(self, rows):
        if not self.ctx or not rows:
            return
        others = [sh for sh in self.ctx["shots"] if sh.lower() != self.ctx["shot"].lower()]
        if getattr(self, "_test_shots", None) is not None:
            picked = list(self._test_shots)
        else:
            dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Light Rig · Copy to shots"); dlg.setStyleSheet(self.styleSheet())
            v = QtWidgets.QVBoxLayout(dlg)
            v.addWidget(self.label(f"Copy {', '.join(r['name'] for r in rows[:4])}{' …' if len(rows) > 4 else ''} to:", "value"))
            lst = QtWidgets.QListWidget(); lst.setMinimumHeight(260)
            for sh in others:
                it = QtWidgets.QListWidgetItem(sh); it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
                it.setCheckState(QtCore.Qt.Unchecked); lst.addItem(it)
            v.addWidget(lst)
            v.addWidget(self._hint("Each shot receives independent light copies in its inbox." if hasattr(self,"rigs") else "When that shot opens, Light Rig offers to import them. A rig light brings its values "
                                   "(they become that shot's overrides); a light of this shot comes as that shot's own."))
            bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); v.addWidget(bb)
            if (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) != QtWidgets.QDialog.Accepted:
                return
            picked = [lst.item(i).text() for i in range(lst.count()) if lst.item(i).checkState() == QtCore.Qt.Checked]
        if not picked:
            return
        if hasattr(self,"rigs"):
            for sh in picked:
                for row in rows:
                    light=dict(row["scene"],id=self.S.new_id())
                    self.R.send_light(self.ctx["projects_of"](sh),light,self.ctx["shot"],row["rig"])
            self.sum_lbl.setText(f"Sent {len(rows)} independent lights to {len(picked)} shots.")
            return
        if any(not r["scene"].get("id") for r in rows):
            self._save_shot()                                   # untracked lights get their id
        ids = {r["scene"].get("id") or "" for r in rows}
        lights = [d for d in self.S.read_lights() if d.get("id") in ids or (not d.get("id") and d.get("name") in {r["name"] for r in rows})]
        rig_ids = {l["id"] for l in (self.rig or {}).get("lights", [])}
        name = self.cb_rig.currentText().strip()
        n = 0
        for sh in picked:
            pdir = self.ctx["projects_of"](sh)
            for d in lights:
                self.R.send_light(pdir, d, self.ctx["shot"], name, values_only=d.get("id") in rig_ids)
                n += 1
        self.sum_lbl.setText(f"{len(lights)} light(s) sent to {len(picked)} shot(s) — they import them when they open")

    def _show_inbox(self):
        try:
            self.inbox = self.R.read_inbox((self.ctx or {}).get("projects"))
        except Exception:
            self.inbox = []
        if not self.inbox:
            self.inbox_box.hide(); return
        src = sorted({i.get("from", "?") for i in self.inbox})
        names = [i["light"].get("name", "?") for i in self.inbox]
        self.inbox_lbl.setText(f"{len(self.inbox)} light(s) sent from {', '.join(src)}:  " + ", ".join(names[:6]) +
                               (" …" if len(names) > 6 else ""))
        self.inbox_box.show()

    def _inbox_import(self):
        log = []
        name = self.cb_rig.currentText().strip() or "rig"
        def go():
            with pymxs.undo(True, "Light Rig · Import"):
                for it in self.inbox:
                    self.S.import_light(it, name, log)
            return True
        if self._run("Import", go):
            for it in self.inbox:
                self.R.drop_inbox(it["path"])
            self._save_shot()
            self._show_inbox()
            self._report([f"Imported {len(log)} light(s)"] + log)

    def _inbox_dismiss(self):
        for it in self.inbox:
            self.R.drop_inbox(it["path"])
        self._show_inbox()
        self.sum_lbl.setText("Lights sent to this shot dismissed")

    # ── sequence shot ──
    def _seq_picked(self, index):
        data = self.cb_seq.itemData(index)
        if not self.ctx or data is None:
            return
        if data == self.ctx.get("master"):
            return
        new = data
        create = False
        if str(data).startswith("new:"):
            new = data[4:]
            if not new:
                guess = self.R.sequence_shot_name(self.ctx["shot"], self.ctx["shots"])
                new, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · New sequence shot",
                                                         f"Name of the new shot of sequence {self.ctx['seq']}:", text=guess)
                new = new.strip()
                if not ok or not new:
                    self.refresh(); return
            create = new.lower() not in [s.lower() for s in self.ctx["shots"]]
        if not self._set_sequence_shot(new, create):
            self.refresh()

    def _set_sequence_shot(self, shot, create=False):
        """Makes shot the sequence shot (creates it as a shot of the pipeline first when asked)."""
        old = self.ctx.get("master")
        old_root = self.root if old else None
        n_old = sum(len(self.R.list_versions(old_root, r)) for r in self.R.list_rigs(old_root)) if old_root else 0
        new_root = self.ctx["root_of"](shot)
        msg = f"Store the published rigs for sequence {self.ctx['seq']} in {shot}?\n\nThe rigs are kept in its lighting folder:\n{new_root}"
        if create:
            msg = (f"Create the shot {shot} in sequence {self.ctx['seq']} (with its {self.ctx['task']} task, like any new "
                   f"shot of the pipeline) and store the shared rigs there?\n\n{new_root}")
        if old:
            msg += (f"\n\nThe current location is {old}. Its {n_old} rig version(s) are copied (nothing overwritten, "
                    "its files stay), so every shot keeps finding them.")
        msg += "\n\nThis changes the shared location for the whole sequence. Shot lighting files stay in their own shots."
        if QtWidgets.QMessageBox.question(self, "Light Rig · Published rig location", msg,
                                          QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return False
        try:
            if create:
                P.create_task(self.ctx["project"], self.ctx["seq"], shot, self.ctx["task"], self.ctx["base"])
            copied = self.R.set_master(new_root, shot, old_root, old or "")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Light Rig", f"Could not make {shot} the sequence shot:\n\n{e}")
            return False
        print(f"[Light Rig] {shot} is the sequence shot of {self.ctx['seq']}" + (" (created)" if create else "") +
              (f" — copied {', '.join(copied)}" if copied else ""))
        keep = self.cb_rig.currentText()
        self.refresh()
        self.cb_rig.setCurrentText(keep)
        self.sum_lbl.setText(f"{shot} keeps the sequence's rigs" + (" (new shot)" if create else "") +
                             (f" — {len(copied)} version(s) copied from {old}" if copied else ""))
        return True

    # ── delete a rig from the whole sequence ──
    def _delete_rig(self):
        name = self.cb_rig.currentText().strip()
        if not name:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Delete rig", "Pick the rig to delete."); return
        name = self.R.safe_name(name)
        if self.ctx:
            paths = self.R.rig_traces(name, self.ctx["shots"], self.ctx["root_of"], self.ctx["projects_of"])
        else:
            paths = [os.path.join(self.root, name)] if self.root and os.path.isdir(os.path.join(self.root, name)) else []
        tagged = sum(1 for d in self.S.read_lights() if (d.get("rig") or "").lower() == name.lower())
        if not paths and not tagged:
            QtWidgets.QMessageBox.information(self, "Light Rig · Delete rig", f"{name} left nothing in this sequence."); return
        listing = "\n".join("  " + self._tail(p, 6) for p in paths[:25]) + (f"\n  … and {len(paths) - 25} more" if len(paths) > 25 else "")
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Warning)
        box.setWindowTitle("Light Rig · Delete rig")
        box.setText(f"Delete the rig {name} from sequence {self.ctx['seq'] if self.ctx else ''}?\n\n"
                    f"{len(paths)} file(s) / folder(s) — every version and every shot's setup file. This can't be undone.")
        box.setDetailedText("\n".join(paths) if paths else "(no files)")
        box.setInformativeText((listing + "\n\n" if listing else "") +
                               "The lights stay in the scenes. Other shots' .max files keep the rig's tags until you open "
                               "them and use Delete rig there too (their lights then read as Untracked).")
        ck = QtWidgets.QCheckBox(f"Also take the rig's tags off the {tagged} light(s) of this scene")
        ck.setChecked(True); ck.setEnabled(tagged > 0)
        box.setCheckBox(ck)
        box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(QtWidgets.QMessageBox.Cancel)
        if (box.exec() if hasattr(box, "exec") else box.exec_()) != QtWidgets.QMessageBox.Yes:
            return
        errors = self.R.delete_traces(paths)
        cleared = self.S.forget_rig(name) if (ck.isChecked() and tagged) else 0
        print(f"[Light Rig] deleted {name}: " + ", ".join(paths) + (f"; tags off {cleared} light(s)" if cleared else ""))
        for e in errors:
            print(f"[Light Rig]   ! {e}")
        self.cb_rig.setCurrentText("")
        self._save_cfg(rig="")
        self.refresh()
        self.sum_lbl.setText(f"{name} deleted — {len(paths) - len(errors)} file(s)/folder(s)" +
                             (f", tags off {cleared} light(s)" if cleared else "") +
                             (f", {len(errors)} could not be deleted (see the Listener)" if errors else ""))

    # ── clean up ──
    def _cleanup(self):
        name = self.cb_rig.currentText().strip()
        if not name:
            text, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · Clean up", "Rig name (for the layer, e.g. INT_casa_noche):")
            if not ok or not text.strip():
                return
            name = text.strip()
            self.cb_rig.setCurrentText(name)
        LightRigDialog._cleanup_as(self, name)

    def _cleanup_as(self, name):
        dlg = LightRigCleanupDialog(self, self.R.safe_name(name))
        dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()
        said = self.sum_lbl.text()
        self._refresh_diff()
        self.sum_lbl.setText(said)

    def _selected_rows(self):
        return [self.rows[it.data(0, QtCore.Qt.UserRole)] for it in self.tree.selectedItems()]

    def _select_in_scene(self):
        if not self.chk_sel.isChecked():
            return
        nodes = [r["scene"]["_node"] for r in self._selected_rows() if r.get("scene") and r["scene"].get("_node")]
        try:
            rt.select(nodes) if nodes else rt.clearSelection()
            rt.redrawViews()
        except Exception:
            pass

    # ── actions ──
    def _need_rig(self, verb):
        if self.rig is None:
            QtWidgets.QMessageBox.warning(self, "Light Rig", f"Nothing to {verb}: pick a published rig version first.")
            return False
        return True

    def _run(self, label, fn):
        on = getattr(self.S, "active_pass", lambda: ("", {}))()[0]
        if on:                                  # Render Passes: its light multipliers would mix with the rig's
            self.sum_lbl.setText(f"Render pass {on} is on. Switch Render Passes to Base first")
            QtWidgets.QMessageBox.information(self, "Light Rig",
                f"The render pass {on} is on, with its own lights and elements.\n\nSwitch to Base in Render Passes, "
                f"then use {label} again.")
            return None
        self._busy = True
        try:
            out = fn()
        except Exception as e:
            self.sum_lbl.setText(f"{label} failed: {e}")
            QtWidgets.QMessageBox.critical(self, "Light Rig", f"{label} failed:\n\n{e}")
            out = None
        finally:
            self._busy = False
        try:
            rt.redrawViews()
        except Exception:
            pass
        return out

    def _report(self, log):
        warn = [l for l in log if l.strip().startswith("!")]
        print("[Light Rig]\n  " + "\n  ".join(log))
        self._refresh_diff()
        self.sum_lbl.setText(log[0] + (f"   ({len(warn)} warnings — see the Listener)" if warn else ""))

    def _main(self):
        return self._publish() if self.mode == "key" else self._sync()

    def _relink(self):
        if not self.ctx or self.mode!="shot" or not self.rig or self._scene_path()!=self._ctx_path:
            self.refresh()
            return
        rig, setup = self.rig, self._shot_path()
        if not setup or not self.cb_ver.currentData():
            return
        shot = self.ctx["shot"]
        def stamp():
            return os.stat(setup).st_mtime_ns if os.path.exists(setup) else None
        initial = stamp()
        lights = self._run("Read lights",self.S.read_lights)
        if lights is None:
            return
        groups = sorted({l["rig"] for l in lights if not l.get("shot_only")})
        if not groups:
            QtWidgets.QMessageBox.information(self,"Relink to rig","No eligible lights in this scene.")
            return
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Relink to rig")
        dialog.resize(680,440)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(QtWidgets.QLabel("Destination   %s   /   %s   v%03d" % (shot,rig["name"],rig["version"])))
        form = QtWidgets.QFormLayout()
        combo = QtWidgets.QComboBox()
        if len(groups)>1:
            combo.addItem("Choose a group…",None)
        for g in groups:
            combo.addItem(g or "Untagged lights",g)
        form.addRow("Current rig in this scene",combo)
        layout.addLayout(form)
        hint = QtWidgets.QLabel("Matches by unique name and light class. Keeps current values as overrides. "
            "Only the scene tags and destination shot setup change. No lights are created or deleted.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        tree = QtWidgets.QTreeWidget()
        tree.setHeaderLabels(["Destination light","Action","Overrides or reason"])
        tree.setRootIsDecorated(False)
        tree.setColumnWidth(0,205)
        tree.setColumnWidth(1,85)
        layout.addWidget(tree)
        count = QtWidgets.QLabel()
        layout.addWidget(count)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        apply = buttons.addButton("Relink to rig",QtWidgets.QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        preview = []
        def update(*args):
            tree.clear()
            preview.clear()
            apply.setEnabled(False)
            count.clear()
            origin = combo.currentData()
            if origin is None:
                return
            plan = self._run("Preview relink",lambda:self.S.relink_plan(rig,origin))
            if plan is None:
                return
            preview.extend(plan)
            n = 0
            for _,name,_,reason,keys in plan:
                details = reason or ", ".join(self._key_label(k) for k in keys) or "Matches rig"
                item = QtWidgets.QTreeWidgetItem([name,"Skip" if reason else "Relink",details])
                item.setToolTip(2,details)
                tree.addTopLevelItem(item)
                n += int(not reason)
            count.setText("%d to relink   ·   %d skipped   ·   Extra scene lights stay untouched" % (n,len(plan)-n))
            apply.setEnabled(n>0)
        combo.currentIndexChanged.connect(update)
        update()
        if not (dialog.exec() if hasattr(dialog,"exec") else dialog.exec_()):
            return
        def commit():
            if (self._scene_path()!=self._ctx_path or self.rig is not rig or
                    self._shot_path()!=setup or stamp()!=initial):
                raise ValueError("Scene or setup changed. Refresh and preview again.")
            return self.S.relink(rig,combo.currentData(),preview,setup,shot)
        result = self._run("Relink",commit)
        if result:
            n,backup = result
            if backup:
                print("[Light Rig] Previous setup saved to "+backup)
            self._rig_changed(self.cb_rig.currentText())
            self.sum_lbl.setText("Relinked %d lights. Save the .max scene to keep the links." % n)

    def _clean_sync(self):
        if not self.ctx or self.mode!="shot" or self._scene_path()!=self._ctx_path:
            self.refresh()
            return
        versions = self._versions()
        if not versions:
            return
        version,path = versions[-1]
        rig = self._run("Read key shot",lambda:self.R.load_rig(path))
        if not rig:
            return
        setup = self._shot_path()
        if not setup:
            return
        origin = (rig.get("source") or {}).get("shot") or "key shot"
        msg = ("Load only %d lights from %s v%03d into %s?\n\n"
               "Requires an empty rig. No scene lights are deleted. This resets lighting links, "
               "exclusions and saved light overrides, and pins the latest rig version. "
               "Render settings stay as they are. The previous shot file is backed up." %
               (len(rig["lights"]),origin,version,self.ctx["shot"]))
        if QtWidgets.QMessageBox.question(self,"Clean Sync",msg)!=QtWidgets.QMessageBox.Yes:
            return
        if self._scene_path()!=self._ctx_path:
            self.refresh()
            return
        def apply():
            import shutil, uuid
            backup = None
            self.S.check_clean_rig(rig)
            if os.path.isfile(setup):
                backup = setup+".before-clean-"+uuid.uuid4().hex+".bak"
                shutil.copy2(setup,backup)
            log = self.S.sync(rig,clean=True)[2]
            rt.redrawViews()
            log += self.S.verify_power(rig)
            previous = self.S.get_excluded(rig["name"])
            try:
                self.S.set_excluded(rig["name"],[])
                if self.S.get_excluded(rig["name"]):
                    raise RuntimeError("Could not reset the scene exclusions")
                self.S.save_shot(setup,rig,shot=self.ctx["shot"],mode="shot")
            except Exception:
                self.S.set_excluded(rig["name"],previous)
                raise
            if backup:
                log.append("  Backup: "+backup)
            return log
        log = self._run("Clean Sync",apply)
        if log:
            self.pinned = version
            self._rig_changed(self.cb_rig.currentText())
            self._report(log)

    def _recover_choice(self,shot,ids,rig=None):
        if not shot or not (shot.get("shot_lights") or shot.get("overrides")):
            return False
        counts = self._run("Check saved lights",lambda:self.S.recovery_counts(rig or self.rig,shot,ids))
        if counts is None:
            return None
        if not any(counts):
            return False
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Light Rig · Missing lights")
        box.setText("The shot file contains overrides for %d missing rig lights and %d missing local lights. "
                    "Restoring them can bring back old intensities. Sync only uses the selected source for missing lights."%counts)
        skip = box.addButton("Sync only",QtWidgets.QMessageBox.AcceptRole)
        restore = box.addButton("Restore saved lights",QtWidgets.QMessageBox.ActionRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(skip)
        box.exec()
        if box.clickedButton()==skip:
            return False
        if box.clickedButton()==restore:
            return True
        return None

    def _sync(self, revert=False):
        """Nothing selected → what the Lights / Render checks say. Something selected → only that, in the tab you're
        on. Before a render Sync changes what the shot already has, it asks."""
        if not self._need_rig("sync"):
            return
        on_render = self.tabs.currentIndex() == 1
        lrows = [] if on_render else [r for r in self._selected_rows() if r.get("rig")]
        rkeys = [self.rrows[it.data(0, QtCore.Qt.UserRole)]["key"] for it in self.rtree.selectedItems()
                 if it.data(0, QtCore.Qt.UserRole) is not None] if on_render else []
        if revert and not (lrows or rkeys):
            QtWidgets.QMessageBox.warning(self, "Light Rig",
                "Select the render settings or passes to revert." if on_render else "Select the lights to revert.")
            return
        if lrows or rkeys or revert:
            do_l, do_r = not rkeys, not lrows
        else:
            do_l, do_r = self.chk_sync_l.isChecked(), self.chk_sync_r.isChecked()
            if do_l and not on_render and (self.filter_row.currentIndex() or self.find_row.text().strip()):
                if QtWidgets.QMessageBox.question(self,"Sync all lights",
                        "No linked lights selected. Sync all lights, including hidden rows?")!=QtWidgets.QMessageBox.Yes:
                    return
            if not (do_l or do_r):
                QtWidgets.QMessageBox.information(self, "Light Rig", "Tick Lights and/or Render next to Sync."); return
        if revert:
            if rkeys:
                q = f"Put back what {len(rkeys)} render setting(s) / pass(es) should have?"
            else:
                what = "what isn't published" if self.mode == "key" else "the overrides"
                q = (f"Drop {what} of {len(lrows)} light(s) and put the rig's values "
                     f"(v{int(self.rig.get('version', 0)):03d}) back?")
            if QtWidgets.QMessageBox.question(self, "Light Rig · Revert", q,
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        elif do_r and not self._confirm_render(rkeys or None):
            return
        shot = self._load_shot()
        log, ok = [], False
        if do_l:
            ids = [r["id"] for r in lrows] or None
            pending = {r["id"] for r in self.rows if r["status"]=="missing" and (not ids or r["id"] in ids)}
            if pending:
                others = sorted({l["rig"] for l in self.S.read_lights() if l.get("rig")
                                 and l["rig"].casefold()!=self.rig["name"].casefold()})
                if others and QtWidgets.QMessageBox.question(self,"Other rigs in this scene",
                        "Lights from %s are still in the scene. Sync can add lights on top of them. "
                        "To compare looks separately, start from a copy without the previous rig. Continue?" %
                        ", ".join(others),QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel,
                        QtWidgets.QMessageBox.Cancel)!=QtWidgets.QMessageBox.Yes:
                    return
            recover = False if revert else self._recover_choice(shot,ids)
            if recover is None or self._scene_path()!=self._ctx_path:
                return
            out = self._run("Sync", lambda: self.S.sync(self.rig, ids=ids, revert=revert, shot=shot,recover=recover))
            if not out:
                return
            if out:
                ok, log = True, log + out[2]
        if do_r:
            rout = self._sync_render(keys=rkeys or None, revert=revert, shot=shot)
            if rout:
                ok, log = True, log + rout[2]
        if ok:
            if self.mode == "shot":
                self.pinned = int(self.rig.get("version", 0)) or self.pinned
            self._save_shot()
            self._rig_changed(self.cb_rig.currentText())
            self._report(log)

    def _revert(self):
        self._sync(revert=True)

    def _keep(self):
        rows = [r for r in self._selected_rows() if r["status"] == "changed"]
        if not rows:
            QtWidgets.QMessageBox.warning(self, "Light Rig", "Select lights marked Changed to keep their changes as overrides.")
            return
        n = self._run("Keep as override", lambda: self.S.keep_overrides(rows))
        self._save_shot()
        self._refresh_diff()
        if n:
            self.sum_lbl.setText(f"{n} light(s): changes kept as overrides of this shot")

    def _ensure_sequence_shot(self):
        """Publish with no sequence shot: create …_0000 (as a pipeline shot) or use this shot."""
        guess = self.R.sequence_shot_name(self.ctx["shot"], self.ctx["shots"])
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Light Rig · Sequence shot")
        box.setText(f"Sequence {self.ctx['seq']} has no sequence shot yet — the shot that keeps its rigs.")
        box.setInformativeText(f"Create {guess} for it (a shot of the pipeline nobody needs to open), or keep the rigs in "
                               f"{self.ctx['shot']}?" if guess else f"Keep the rigs in {self.ctx['shot']}?")
        b_new = box.addButton(f"Create {guess}", QtWidgets.QMessageBox.AcceptRole) if guess else None
        b_here = box.addButton(f"Use {self.ctx['shot']}", QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.exec() if hasattr(box, "exec") else box.exec_()
        target = guess if (b_new is not None and box.clickedButton() == b_new) else \
            (self.ctx["shot"] if box.clickedButton() == b_here else None)
        if not target:
            return False
        try:
            if target.lower() not in [s.lower() for s in self.ctx["shots"]]:
                P.create_task(self.ctx["project"], self.ctx["seq"], target, self.ctx["task"], self.ctx["base"])
            self.R.set_master(self.ctx["root_of"](target), target)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Light Rig", f"Could not set up {target}:\n\n{e}")
            return False
        keep = self.cb_rig.currentText()
        self.refresh()
        self.cb_rig.setCurrentText(keep)
        return True


    def _save_new_rig(self):
        if self._scene_path()!=self._ctx_path:
            self.refresh()
            return
        if not self.ctx or not self.root or not self.ctx.get("projects"):
            QtWidgets.QMessageBox.information(self,"Save as new rig","Save the scene in a pipeline shot and choose its sequence shot first.")
            return
        shot = self.ctx["shot"]
        plan = self._run("Read scene lights",self.S.new_rig_plan)
        if not plan:
            return
        base = self.cb_rig.currentText().strip().split("_")
        suggested = shot.rsplit("_",1)[0]+"_"+base[-1] if len(base)>1 else shot+"_lights"
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Save as new rig")
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(QtWidgets.QLabel("New key shot   ·   "+shot))
        name = QtWidgets.QLineEdit(suggested)
        layout.addWidget(name)
        info = QtWidgets.QLabel("All %d scene lights will belong to the new rig, including local copies "
            "and %d marked Only this shot. Current light overrides become base values. "
            "Missing rows are ignored. Previous publications stay intact. Save a separate .max copy to keep the old links." %
            (len(plan),sum(bool(l.get("shot_only")) for l in plan)))
        info.setWordWrap(True)
        layout.addWidget(info)
        tree = QtWidgets.QTreeWidget()
        tree.setRootIsDecorated(False)
        tree.setHeaderLabels(["Scene light","Current rig","New name"])
        tree.setColumnWidth(0,195)
        tree.setColumnWidth(1,190)
        for l in plan:
            tree.addTopLevelItem(QtWidgets.QTreeWidgetItem([l["name"],l["rig"] or "Local",l["_new_name"]]))
        layout.addWidget(tree)
        status = QtWidgets.QLabel()
        layout.addWidget(status)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        save = buttons.addButton("Publish new rig",QtWidgets.QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        known = {self.cb_rig.itemText(i).casefold() for i in range(self.cb_rig.count())}
        def check():
            value = name.text().strip()
            clean = self.R.safe_name(value)
            taken = clean.casefold() in known
            save.setEnabled(bool(value.strip("_ ") and not taken))
            status.setText(("Name already in use" if taken else clean+"   ·   v001") if value else "Enter a name")
        name.textChanged.connect(check)
        check()
        dialog.resize(660,470)
        if not (dialog.exec() if hasattr(dialog,"exec") else dialog.exec_()):
            return
        if self._scene_path()!=self._ctx_path:
            self.refresh()
            return
        target = self.R.safe_name(name.text())
        result = self._run("Save as new rig",lambda:self.S.fork_rig(self.root,self.ctx["projects"],
            target,shot,plan,self.project,self._collect_data))
        if result:
            self.cb_rig.blockSignals(True)
            self.cb_rig.addItem(target)
            self.cb_rig.setCurrentText(target)
            self.cb_rig.blockSignals(False)
            self._rig_changed(target)
            if hasattr(self,"track_saved") and not self.track_saved(target):
                return
            self._report(["Published %s v001 · %d lights. Save the .max scene to keep the new links." %
                          (target,len(plan))]+result[2])

    def _publish(self):
        """Key shot: a new version of the rig (in Preview: with the Final look — you stay in Preview)."""
        return self._as_final(self._publish_final)

    def _publish_final(self):
        """Key shot: a new version of the rig with this shot's lights, in the sequence shot. True when published."""
        if self.mode != "key":
            QtWidgets.QMessageBox.information(self, "Light Rig · Publish",
                "This shot is in Shot mode: what you change here is its own. Switch to Key shot to change the rig.")
            return False
        if not self.root and self.ctx and not self.ctx.get("master"):
            if not self._ensure_sequence_shot():
                return False
        if not self.root:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Publish", self.master_lbl.text()); return False
        name = self.R.safe_name(self.cb_rig.currentText())
        if not self.cb_rig.currentText().strip():
            text, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · Publish", "Rig name (e.g. INT_casa_noche):")
            if not ok or not text.strip():
                return False
            name = self.R.safe_name(text)
        rows = self._selected_rows()
        nodes = [r["scene"]["_node"] for r in rows if r.get("scene") and r["scene"].get("_node")
                 and not r["scene"].get("shot_only")] if rows else None
        count = len(nodes) if nodes is not None else sum(
            1 for r in self.rows if r.get("scene") and not r["scene"].get("shot_only")
            and (not r["scene"].get("rig") or r["scene"]["rig"].lower() == name.lower()))
        if nodes is not None and not nodes:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Publish", "The selected rows have no light in this shot."); return False
        last = self.R.latest(self.root, name)
        ver = (last[0] if last else 0) + 1
        seq_shot = (self.ctx or {}).get("master") or "?"
        here = (self.ctx or {}).get("shot") or "?"
        msg = (f"Publish  {name}  v{ver:03d}  —  {count} light(s)\n"
               f"from key shot {here}  →  sequence shot {seq_shot}\n\n{os.path.join(self.root, name)}\n\n"
               "Every shot pinned to an older version sees “v%03d available” and updates when it wants." % ver)
        note, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · Publish", msg + "\n\nNote (optional):")
        if not ok:
            return False
        src = {"shot": here if self.ctx else ""}
        try:
            render = self.RR.rig_render_from_scene(self.S.read_render(), self.project)
        except Exception as e:
            print(f"[Light Rig] render settings not published: {e}")
            render = None
        out = self._run("Publish", lambda: self.S.publish(self.root, name, nodes=nodes, source=src, note=note.strip(),
                                                          render=render))
        if not out:
            return False
        clog = self._collect_library(out[1])
        if clog:
            out = (out[0], out[1], out[2] + clog)
        self.cb_rig.blockSignals(True)
        if self.cb_rig.findText(name) < 0:
            self.cb_rig.addItem(name)
        self.cb_rig.setCurrentText(name)
        self.cb_rig.blockSignals(False)
        self._rig_changed(name)
        self._save_shot()
        self._report(out[2])
        return True

    def _collect_data(self, rig):
        """The HDRIs and light textures the new version uses go to the sequence's library
        (lightrig/_library/hdri · lights) and the version points there; the key shot's lights follow."""
        try:
            from studio_lighting import library as L
        except Exception:
            return rig, []
        try:
            from studio_lookdev import core as LDC
            def copy_file(src, dest):
                return LDC.copy_hdri(LDC.hdri_from_path(src, os.path.dirname(src)), dest, overwrite=False)[0].path
        except Exception:
            copy_file = None
        if not L.texture_refs(rig):
            return rig, []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            def safe_copy(src, dest):
                try:
                    return copy_file(src, dest) if copy_file else None
                except FileExistsError:                  # another file of that name is there: keep both
                    base, ext = os.path.splitext(os.path.basename(src))
                    alt = os.path.join(dest, f"{base}_{abs(hash(os.path.normcase(src))) % 10000:04d}{ext}")
                    import shutil
                    if not os.path.isfile(alt):
                        shutil.copy2(src, alt)
                    return alt
            new, log = L.collect(rig, self.root, copy_file=safe_copy if copy_file else None)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        return new, log

    def _collect_library(self, path):
        rig = self.R.load_rig(path)
        new, log = self._collect_data(rig)
        if new != rig:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(new, f, indent=1, ensure_ascii=False)
            try:
                self.S.sync(new)                          # the key shot's lights use the library's files
            except Exception as e:
                log.append(f"  ! the key shot's lights still point at the old files: {e}")
        return log

    def _open_folder(self):
        if not self.root:
            d = QtWidgets.QFileDialog.getExistingDirectory(self, "Light Rig · rigs folder")
            if not d:
                return
            self._save_cfg(manual_root=d)
            self.refresh()
            return
        name = self.R.safe_name(self.cb_rig.currentText()) if self.cb_rig.currentText().strip() else ""
        d = os.path.join(self.root, name) if name and os.path.isdir(os.path.join(self.root, name)) else self.root
        os.makedirs(d, exist_ok=True)
        os.startfile(d)


class LightRigCleanupDialog(StmToolDialog):
    """Light Rig › Clean up: one name and one layer for every light of the scene, from its role
    (LGT_<role>_<what>, on LGT_<rig>). Run it in the key shot and Publish: Sync gives every shot the same names."""
    ROLES = ("key", "fill", "rim", "kick", "bounce", "spec", "env", "sun", "sky", "practical", "light")

    def __init__(self, parent, rig_name):
        super().__init__(G_LIGHTRIG, "Rename lights",
                         "One name and one layer for every light, from its role. Publish version afterwards "
                         "to keep them in the rig.", parent)
        self.setStyleSheet(self.styleSheet() + LightRigDialog.EXTRA)
        self.lr, self.rig_name, self.roles = parent, rig_name, {}
        self.S, self.R = parent.S, parent.R
        c = self.card("Lights")
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Light now", "Role", "New name", "Layer"])
        self.tree.setRootIsDecorated(False); self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.tree.setMinimumHeight(260)
        for i, w in enumerate((170, 100, 190)):
            self.tree.setColumnWidth(i, w)
        c.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        self.chk_name = QtWidgets.QCheckBox("Rename"); self.chk_name.setChecked(True)
        self.chk_layer = QtWidgets.QCheckBox(f"Move to layer"); self.chk_layer.setChecked(True)
        row.addWidget(self.chk_name); row.addWidget(self.chk_layer); row.addStretch()
        self.sum = self.label("", "result"); row.addWidget(self.sum)
        c.addLayout(row)
        c.addWidget(self.lr._hint(
            "Names: LGT_<role>_<what was in the old name>, with _01, _02 when they repeat. The role comes from the "
            "name (key, fill, rim…) or the light (dome → env, sun → sun, IES → practical); change it in the list. "
            f"Rig lights go on LGT_{rig_name}, lights only this shot has on LGT_{rig_name}_shot. One undo."))
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.foot.addWidget(self.main_button("Apply", self._apply))
        self.chk_name.toggled.connect(self._fill)
        self.chk_layer.toggled.connect(self._fill)
        self._plan()
        self.resize(720, 560)

    def _plan(self):
        try:
            self.rows = self.S.cleanup_plan(self.rig_name, self.lr.rig, self.roles, key=self.lr.mode == "key")
        except Exception as e:
            self.rows = []
            self.sum.setText(f"Could not read the lights: {e}")
        self._fill()

    def _fill(self):
        self.tree.clear()
        changes = 0
        for r in self.rows:
            new_name = r["new_name"] if self.chk_name.isChecked() else r["old_name"]
            new_layer = r["new_layer"] if self.chk_layer.isChecked() else r["old_layer"]
            same_n, same_l = new_name == r["old_name"], new_layer == r["old_layer"]
            it = QtWidgets.QTreeWidgetItem([r["old_name"], "", new_name, new_layer])
            it.setForeground(2, QtGui.QColor("#8c8c8c" if same_n else IC_ACCENT))
            it.setForeground(3, QtGui.QColor("#8c8c8c" if same_l else IC_ACCENT))
            it.setToolTip(3, f"now: {r['old_layer'] or '0'}")
            self.tree.addTopLevelItem(it)
            cb = QtWidgets.QComboBox(); cb.addItems(self.ROLES); cb.setCurrentText(r["role"])
            cb.currentTextChanged.connect(lambda v, i=r["index"]: self._role(i, v))
            self.tree.setItemWidget(it, 1, cb)
            changes += (not same_n) + (not same_l)
        self.sum.setText(f"{len(self.rows)} lights · {changes} change(s)" if self.rows else "No lights in the scene")

    def _role(self, index, role):
        self.roles[index] = role
        self._plan()

    def _apply(self):
        if not self.rows:
            return
        try:
            renamed, moved, log = self.S.apply_cleanup(self.rows, self.chk_name.isChecked(), self.chk_layer.isChecked())
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Light Rig · Clean up", f"Clean up failed:\n\n{e}")
            return
        print("[Light Rig]\n  " + "\n  ".join(log))
        try:
            rt.redrawViews()
        except Exception:
            pass
        tail = "Publish version to keep the names in the rig." if self.lr.mode == "key" or hasattr(self.lr, "model") else \
            "Shot mode: the new names stay as this shot's overrides (Key shot + Publish to give them to every shot)."
        self.lr.sum_lbl.setText(f"{renamed} light{'s' if renamed != 1 else ''} renamed, {moved} moved to their layer. {tail}")
        self.close()


def SceneLightsDialog(parent=None):
    """Open the unified lighting workspace."""
    if TOOLS_DIR not in sys.path:
        sys.path.insert(0,TOOLS_DIR)
    import stm_rig_ui as presentation
    S,_ = _lightrig_modules()
    from studio_lightrig_max import panel
    LightRigDialog.MIX_ICON = G_LIGHTRIG
    LightRigDialog.ROW_ICONS = {k: menu_icon(g, base="#a8a8a8", accent=a) for k, g, a in (
        ("profile", G_RENDER, IC_ACCENT), ("size", G_OVERSCAN, IC_ACCENT), ("quality", G_QUALITY, IC_ACCENT),
        ("settings", G_GEAR, IC_ACCENT), ("engine", G_ENGINE, IC_ACCENT), ("passes", G_PASSES, IC_ACCENT), ("dot", G_DOT, IC_ACCENT))}
    return panel.build(StmToolDialog,LightRigDialog,S,presentation)(parent)
