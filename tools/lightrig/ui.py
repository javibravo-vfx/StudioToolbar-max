# -*- coding: utf-8 -*-
"""
Light Rig — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Light Rig).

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


class LightRigDialog(StmToolDialog):
    """The lighting of a sequence as a versioned file: published from the master shot (…_0000),
    synced into every shot. What a shot changes on purpose stays as its override."""
    CFG = os.path.join(PIPE_DIR, "lightrig.json")
    ST = {"ok": ("OK", "#70aa70"), "changed": ("Changed", IC_ACCENT2), "override": ("Override", IC_ACCENT),
          "missing": ("Missing", "#e06060"), "removed": ("Not in rig", "#8c8c8c"), "untracked": ("Untracked", "#8c8c8c")}
    EXTRA = f"""
        QTreeWidget {{ background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; color: #d0d0d0;
                       font-size: 9pt; outline: none; }}
        QTreeWidget::item {{ padding: 3px 2px; }}
        QTreeWidget::item:selected {{ background: #2f5560; color: #ffffff; }}
        QHeaderView::section {{ background: #262626; color: #8c8c8c; border: none; border-bottom: 1px solid #3a3a3a;
                                padding: 4px 6px; font-size: 8pt; }}
    """

    def __init__(self, parent=None):
        super().__init__(G_LIGHTRIG, "Light Rig",
                         "The lighting of a sequence, published from its master shot and synced into every shot. "
                         "What a shot changes on purpose stays as its override.", parent)
        self.setStyleSheet(self.styleSheet() + self.EXTRA)
        self.S, self.R = _lightrig_modules()
        self.cfg = {}
        try:
            with open(self.CFG, encoding="utf-8") as f:
                self.cfg = json.load(f)
        except Exception:
            pass
        self.root = None          # …/master shot/3D/8_lighting/3_publish/lightrig
        self.rig = None           # loaded rig version
        self.rows = []
        self._busy = False

        # ── shot ──
        c = self.card("Shot")
        row = QtWidgets.QHBoxLayout()
        self.shot_lbl = self.label("", "value_big"); row.addWidget(self.shot_lbl); row.addStretch()
        self.badge = self.label("", "badge"); row.addWidget(self.badge)
        c.addLayout(row)
        self.master_lbl = self.label("", "value"); self.master_lbl.setWordWrap(True)
        c.addWidget(self.master_lbl)
        self.shot_file_lbl = self.label("", "hint"); self.shot_file_lbl.setWordWrap(True)
        self.shot_file_lbl.setToolTip("What this shot changes (override values and its own lights) is saved with the shot, "
                                      "so a lost or rebuilt .max gets it back with Sync")
        c.addWidget(self.shot_file_lbl)

        # ── rig ──
        c = self.card("Rig")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        self.cb_rig = QtWidgets.QComboBox(); self.cb_rig.setEditable(True); self.cb_rig.setMinimumWidth(200)
        self.cb_rig.setToolTip("Rig of the sequence. Type a new name to publish a new rig.")
        self.cb_ver = QtWidgets.QComboBox(); self.cb_ver.setMinimumWidth(130)
        self.cb_ver.setToolTip("Version to compare and sync with (latest by default)")
        row.addWidget(self.label("Name", "field_lbl")); row.addWidget(self.cb_rig, 1)
        row.addWidget(self.label("Version", "field_lbl")); row.addWidget(self.cb_ver)
        row.addWidget(self.flat_button("Folder", self._open_folder, "Opens the rig folder in the master shot"))
        c.addLayout(row)
        self.rig_info = self.label("", "hint"); self.rig_info.setWordWrap(True)
        c.addWidget(self.rig_info)

        # ── lights ──
        c = self.card("Lights")
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Light", "Status", "Differs from the rig"])
        self.tree.setRootIsDecorated(False); self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setMinimumHeight(220)
        hh = self.tree.header(); hh.setStretchLastSection(True)
        self.tree.setColumnWidth(0, 190); self.tree.setColumnWidth(1, 90)
        c.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        self.sum_lbl = self.label("", "result"); row.addWidget(self.sum_lbl); row.addStretch()
        self.chk_sel = QtWidgets.QCheckBox("Select in scene"); self.chk_sel.setChecked(bool(self.cfg.get("select", True)))
        self.chk_sel.setToolTip("Selecting rows selects those lights in the viewport")
        row.addWidget(self.chk_sel)
        c.addLayout(row)
        c.addWidget(self._hint("Sync works on the selected rows (none selected = every light of the rig): creates the "
                               "missing ones, puts back what changed and keeps the overrides. Keep as override: the "
                               "selected changes stay as this shot's own. Revert: drops the overrides and syncs. "
                               "Each of them saves the shot setup in the shot's lighting folder."))

        # ── footer ──
        self.foot.addWidget(self.flat_button("Publish…", self._publish,
                            "New version of the rig with the selected lights (none selected: every light of the rig and the untracked ones)"))
        self.foot.addWidget(self.flat_button("Keep as override", self._keep, "The selected changes stay as this shot's own"))
        self.foot.addWidget(self.flat_button("Revert", self._revert, "Drops the overrides of the selected lights and syncs them"))
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Refresh", self.refresh))
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.foot.addWidget(self.main_button("Sync", self._sync))

        self.cb_rig.currentTextChanged.connect(self._rig_changed)
        self.cb_ver.currentIndexChanged.connect(self._ver_changed)
        self.tree.itemSelectionChanged.connect(self._select_in_scene)
        self.chk_sel.toggled.connect(lambda v: self._save_cfg(select=v))
        self.refresh()
        self.resize(680, 700)

    def _hint(self, text):
        l = self.label(text, "hint"); l.setWordWrap(True)
        return l

    @staticmethod
    def _tail(path, n):
        parts = [x for x in str(path).replace("/", "\\").split("\\") if x]
        return "\\".join(parts[-n:])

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
            self._refresh_diff()

    # ── context: which shot is open, where its master's rigs are ──
    def _context(self):
        path = os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else ""
        info = P.parse_path(path) if path else None
        if not info:
            return None
        base = P.pipeline_base(path)
        shots = P.list_shots(info["project"], info["seq"], base)
        pattern = self.cfg.get("master_pattern") or self.R.DEFAULT_MASTER_PATTERN
        master = self.R.find_master_shot(shots, pattern)
        task = self.R.lighting_task(P.tasks_template())
        pub = P.publish_dir(info["project"], info["seq"], master, task, base) if master else None
        return dict(info, master=master, pattern=pattern,
                    projects=P.scenes_dir(info["project"], info["seq"], info["shot"], task, base),
                    root=self.R.rig_root(pub) if pub else None,
                    is_master=bool(master) and master.lower() == info["shot"].lower())

    def refresh(self):
        self.ctx = self._context()
        manual = self.cfg.get("manual_root") if not self.ctx else None
        if self.ctx:
            self.shot_lbl.setText(f"{self.ctx['project']}  ·  {self.ctx['seq']}  ·  {self.ctx['shot']}")
            if self.ctx["master"]:
                self.root = self.ctx["root"]
                self.badge.setText("MASTER" if self.ctx["is_master"] else "SHOT")
                self.badge.setObjectName("badge")
                self.master_lbl.setText(f"Master shot: {self.ctx['master']}   ·   rigs in  …\\{self._tail(self.root, 4)}")
                self.master_lbl.setToolTip(self.root)
            else:
                self.root = None
                self.badge.setText("NO MASTER"); self.badge.setObjectName("badge_warn")
                self.master_lbl.setText(f"No shot matches {self.ctx['pattern']} in sequence {self.ctx['seq']}. "
                                        "Create the master shot (…_0000) to publish.")
        else:
            self.root = manual
            self.shot_lbl.setText("Scene outside the pipeline")
            self.badge.setText("NO SHOT"); self.badge.setObjectName("badge_warn")
            self.master_lbl.setText("Save the scene in a shot of the pipeline to find its sequence's rigs.")
        warn = self.badge.objectName() == "badge_warn"
        self.badge.setStyleSheet(f"color: {IC_ACCENT2 if warn else IC_ACCENT}; border: 1px solid {'#806c2c' if warn else '#2f7f8f'};"
                                 " border-radius: 3px; padding: 1px 8px; font-size: 8pt; font-weight: 600;")
        names = self.R.list_rigs(self.root) if self.root else []
        keep = self.cb_rig.currentText() or self._tagged_rig() or self.cfg.get("rig", "")
        self.cb_rig.blockSignals(True)
        self.cb_rig.clear(); self.cb_rig.addItems(names)
        self.cb_rig.setCurrentText(keep if keep else (names[0] if names else ""))
        self.cb_rig.blockSignals(False)
        self._rig_changed(self.cb_rig.currentText())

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

    def _rig_changed(self, name):
        self.cb_ver.blockSignals(True); self.cb_ver.clear()
        vers = self.R.list_versions(self.root, self.R.safe_name(name)) if (self.root and name.strip()) else []
        for i, (v, p) in enumerate(reversed(vers)):
            self.cb_ver.addItem(f"v{v:03d}" + ("  (latest)" if i == 0 else ""), p)
        self.cb_ver.blockSignals(False)
        self._ver_changed()

    def _ver_changed(self, *a):
        p = self.cb_ver.currentData()
        self.rig = None
        if p:
            try:
                self.rig = self.R.load_rig(p)
            except Exception as e:
                self.rig_info.setText(f"Could not read {p}: {e}")
        if self.rig:
            src = self.rig.get("source", {})
            note = f"  ·  {self.rig['note']}" if self.rig.get("note") else ""
            self.rig_info.setText(f"{len(self.rig['lights'])} lights  ·  {src.get('user', '?')}  ·  "
                                  f"{str(src.get('date', '')).replace('T', ' ')}  ·  from {src.get('shot') or os.path.basename(src.get('file', '')) or '?'}{note}")
        elif self.cb_rig.currentText().strip():
            self.rig_info.setText("New rig — Publish… writes its v001 in the master shot.")
        else:
            self.rig_info.setText("No rig in this sequence yet. Type a name and Publish… from the master shot.")
        if self.cb_rig.currentText().strip():
            self._save_cfg(rig=self.cb_rig.currentText().strip())
        self._update_shot_file_label()
        self._refresh_diff()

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
        short = "…\\" + self._tail(p, 4)
        if d:
            self.shot_file_lbl.setText(f"Shot setup: {short}\n{len(d['overrides'])} light(s) with overrides  ·  "
                                       f"{len(d['shot_lights'])} own light(s)  ·  based on v{int(d.get('based_on', 0)):03d}  ·  "
                                       f"saved {str(d.get('saved', '')).replace('T', ' ')[:16]}")
        else:
            self.shot_file_lbl.setText(f"Shot setup: {short}\nnot saved yet — Sync, Keep as override or Publish saves it")
        self.shot_file_lbl.setToolTip(p)

    def _save_shot(self):
        """After every change: the shot's overrides and own lights go to its shot file."""
        p = self._shot_path()
        if not p or self.rig is None:
            return
        try:
            self.S.save_shot(p, self.rig, shot=self.ctx.get("shot", ""))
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
            self.rows = self.R.diff(self.rig, lights)
        sel = {it.data(0, QtCore.Qt.UserRole) for it in self.tree.selectedItems()}
        self.tree.blockSignals(True); self.tree.clear()
        order = {"changed": 0, "missing": 1, "override": 2, "ok": 3, "removed": 4, "untracked": 5}
        for i, r in sorted(enumerate(self.rows), key=lambda x: (order[x[1]["status"]], x[1]["name"].lower())):
            text, col = self.ST[r["status"]]
            diffs = ", ".join(self._key_label(k) for k in r["changed"])
            if r["overridden"]:
                diffs = (diffs + "   " if diffs else "") + "override: " + ", ".join(self._key_label(k) for k in r["overridden"])
            if r["status"] == "missing":
                diffs = "not in this shot — Sync creates it"
            elif r["status"] == "removed":
                diffs = "left the rig — delete it by hand if it isn't needed"
            elif r["status"] == "untracked":
                if (r["scene"] or {}).get("duplicate"):
                    diffs = "copy of a rig light — kept as this shot's own light, or Publish adds it to the rig"
                elif r["id"]:
                    text = "Shot light"
                    diffs = "only in this shot — saved in the shot file (Publish adds it to the rig)"
                else:
                    diffs = "in no rig — kept as this shot's own light, or Publish adds it to the rig"
            it = QtWidgets.QTreeWidgetItem([r["name"] or "(unnamed)", text, diffs])
            it.setData(0, QtCore.Qt.UserRole, i)
            it.setForeground(1, QtGui.QColor(col))
            if r["status"] in ("removed", "untracked"):
                it.setForeground(0, QtGui.QColor("#8c8c8c"))
            it.setToolTip(2, diffs)
            self.tree.addTopLevelItem(it)
            if i in sel:
                it.setSelected(True)
        self.tree.blockSignals(False)
        s = self.R.summary(self.rows)
        parts = [f"{s[k]} {self.ST[k][0].lower()}" for k in ("ok", "changed", "override", "missing", "removed", "untracked") if s[k]]
        self.sum_lbl.setText("  ·  ".join(parts) if parts else "No lights in the scene")

    @staticmethod
    def _key_label(k):
        return {"transform": "position", "target": "target", "parent": "parent", "class": "light type"}.get(k, k)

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

    def _sync(self, revert=False):
        if not self._need_rig("sync"):
            return
        rows = [r for r in self._selected_rows() if r.get("rig")]
        ids = [r["id"] for r in rows] if rows else None
        if revert:
            if not rows:
                QtWidgets.QMessageBox.warning(self, "Light Rig", "Select the lights to revert."); return
            n = sum(1 for r in rows if r["overridden"] or (r.get("scene") or {}).get("overrides"))
            if QtWidgets.QMessageBox.question(self, "Light Rig · Revert",
                    f"Drop the overrides of {len(rows)} light(s) ({n} with overrides) and put the rig's values back?",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        shot = self._load_shot()
        out = self._run("Sync", lambda: self.S.sync(self.rig, ids=ids, revert=revert, shot=shot))
        if out:
            self._save_shot()
            self._report(out[2])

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

    def _publish(self):
        if not self.root:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Publish", self.master_lbl.text()); return
        name = self.R.safe_name(self.cb_rig.currentText())
        if not self.cb_rig.currentText().strip():
            text, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · Publish", "Rig name (e.g. INT_casa_noche):")
            if not ok or not text.strip():
                return
            name = self.R.safe_name(text)
        rows = self._selected_rows()
        nodes = [r["scene"]["_node"] for r in rows if r.get("scene") and r["scene"].get("_node")] if rows else None
        count = len(nodes) if nodes is not None else sum(
            1 for r in self.rows if r.get("scene") and (not r["scene"].get("rig") or r["scene"]["rig"].lower() == name.lower()))
        if nodes is not None and not nodes:
            QtWidgets.QMessageBox.warning(self, "Light Rig · Publish", "The selected rows have no light in this shot."); return
        last = self.R.latest(self.root, name)
        ver = (last[0] if last else 0) + 1
        msg = (f"Publish  {name}  v{ver:03d}  with {count} light(s)?\n\n{os.path.join(self.root, name)}\n\n"
               "These lights become the rig as it is now (their overrides are cleared). "
               "Every shot sees it the next time it syncs.")
        if self.ctx and self.ctx.get("master") and not self.ctx.get("is_master"):
            msg = (f"This is not the master shot ({self.ctx['master']}).\n"
                   "Publishing from here replaces the sequence's lighting with this shot's.\n\n") + msg
        note, ok = QtWidgets.QInputDialog.getText(self, "Light Rig · Publish", msg + "\n\nNote (optional):")
        if not ok:
            return
        src = {"shot": self.ctx["shot"] if self.ctx else ""}
        out = self._run("Publish", lambda: self.S.publish(self.root, name, nodes=nodes, source=src, note=note.strip()))
        if out:
            self.cb_rig.blockSignals(True)
            if self.cb_rig.findText(name) < 0:
                self.cb_rig.addItem(name)
            self.cb_rig.setCurrentText(name)
            self.cb_rig.blockSignals(False)
            self._rig_changed(name)
            self._save_shot()
            self._report(out[2])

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
