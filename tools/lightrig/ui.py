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
    """The lighting of a sequence as a versioned file.
    · The sequence shot (…_0000, or the one chosen) keeps the rig: <shot>/3D/8_lighting/3_publish/lightrig.
    · The key shot is where the base is lit (any shot): in Key shot mode what you change is the rig — Publish
      sends it to the sequence shot.
    · Every other shot is in Shot mode: pinned to a rig version, what you change there stays as its override
      (automatically), Update brings a newer version without touching those overrides."""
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
    """

    def __init__(self, parent=None):
        super().__init__(G_LIGHTRIG, "Light Rig",
                         "The lighting of a sequence: lit in its key shot, kept in its sequence shot, synced into every "
                         "shot. What a shot changes stays as its override.", parent)
        self.setStyleSheet(self.styleSheet() + self.EXTRA)
        self.S, self.R = _lightrig_modules()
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
        self.badge = self.label("", "badge"); row.addWidget(self.badge)
        c.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        row.addWidget(self.label("Working as", "field_lbl")); row.addSpacing(8)
        self.btn_key = QtWidgets.QPushButton("Key shot"); self.btn_key.setObjectName("seg"); self.btn_key.setCheckable(True)
        self.btn_key.setToolTip("What you change here is the sequence's rig: Publish sends it to the sequence shot")
        self.btn_shotmode = QtWidgets.QPushButton("Shot"); self.btn_shotmode.setObjectName("seg"); self.btn_shotmode.setCheckable(True)
        self.btn_shotmode.setToolTip("This shot is pinned to a rig version; what you change here stays as its override")
        row.addWidget(self.btn_key); row.addWidget(self.btn_shotmode); row.addSpacing(10)
        self.mode_lbl = self.label("", "hint"); self.mode_lbl.setWordWrap(True); row.addWidget(self.mode_lbl, 1)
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
        self.rig_info = self.label("", "hint"); self.rig_info.setWordWrap(True)
        c.addWidget(self.rig_info)
        row = QtWidgets.QHBoxLayout()
        self.update_lbl = self.label("", "result"); row.addWidget(self.update_lbl, 1)
        self.btn_update = self.flat_button("Update…", self._update, "Brings the newer version into this shot — your overrides stay")
        row.addWidget(self.btn_update)
        c.addLayout(row)

        # ── lights ──
        c = self.card("Lights")
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Light", "Status", "Differs from the rig"])
        self.tree.setRootIsDecorated(False); self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setMinimumHeight(200)
        hh = self.tree.header(); hh.setStretchLastSection(True)
        self.tree.setColumnWidth(0, 190); self.tree.setColumnWidth(1, 95)
        c.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        self.sum_lbl = self.label("", "result"); row.addWidget(self.sum_lbl); row.addStretch()
        self.chk_sel = QtWidgets.QCheckBox("Select in scene"); self.chk_sel.setChecked(bool(self.cfg.get("select", True)))
        self.chk_sel.setToolTip("Selecting rows selects those lights in the viewport")
        row.addWidget(self.chk_sel)
        c.addLayout(row)
        self.lights_hint = self._hint("")
        c.addWidget(self.lights_hint)

        # ── footer ──
        self.foot.addWidget(self.flat_button("Clean up…", self._cleanup,
                            "One name and one layer for every light (LGT_key_window on LGT_<rig>…), the same in every shot"))
        self.btn_revert = self.flat_button("Revert", self._revert, "")
        self.foot.addWidget(self.btn_revert)
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Refresh", self.refresh))
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.btn_main = self.main_button("Sync", self._main)
        self.foot.addWidget(self.btn_main)

        self.cb_rig.currentTextChanged.connect(self._rig_changed)
        self.cb_ver.currentIndexChanged.connect(self._ver_changed)
        self.cb_seq.activated.connect(self._seq_picked)
        self.btn_key.clicked.connect(lambda: self._switch_mode("key"))
        self.btn_shotmode.clicked.connect(lambda: self._switch_mode("shot"))
        self.tree.itemSelectionChanged.connect(self._select_in_scene)
        self.chk_sel.toggled.connect(lambda v: self._save_cfg(select=v))
        self.refresh()
        self.resize(700, 760)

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
            mode = "key" if (not vers or (self.ctx and self.ctx.get("is_master"))) else "shot"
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
            self.rig_info.setText(f"{len(self.rig['lights'])} lights  ·  key shot {src.get('shot') or '?'}  ·  "
                                  f"{src.get('user', '?')}  ·  {str(src.get('date', '')).replace('T', ' ')[:16]}{note}")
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
        key = self.mode == "key"
        self.btn_key.setChecked(key); self.btn_shotmode.setChecked(not key)
        self.badge.setText("KEY SHOT" if key else "SHOT")
        warn = bool(self.ctx) and not self.ctx.get("master")
        self.badge.setStyleSheet(f"color: {IC_ACCENT2 if key else IC_ACCENT}; border: 1px solid {'#806c2c' if key else '#2f7f8f'};"
                                 " border-radius: 3px; padding: 1px 8px; font-size: 8pt; font-weight: 600;")
        seq = (self.ctx or {}).get("master") or "the sequence shot"
        self.mode_lbl.setText(f"What you change is the rig — Publish sends it to {seq}" if key else
                              "Pinned to the rig — what you change here stays as this shot's override")
        self.btn_main.setText("Publish…" if key else "Sync")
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
            self.rows = self.R.diff(self.rig, lights)
        # Shot mode, compared with the pinned version: what differs is this shot's — an override on its own
        if self.mode == "shot" and self.rig and self.pinned and int(self.rig.get("version", 0)) == self.pinned:
            auto = [r for r in self.rows if r["status"] == "changed"]
            if auto:
                try:
                    self.S.keep_overrides(auto)
                    self.rows = self.R.diff(self.rig, self.S.read_lights())
                    self._save_shot()
                except Exception as e:
                    print(f"[Light Rig] could not keep the overrides: {e}")
        key = self.mode == "key"
        sel = {it.data(0, QtCore.Qt.UserRole) for it in self.tree.selectedItems()}
        self.tree.blockSignals(True); self.tree.clear()
        order = {"changed": 0, "missing": 1, "override": 2, "untracked": 3, "ok": 4, "removed": 5}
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
            it = QtWidgets.QTreeWidgetItem([r["name"] or "(unnamed)", text, diffs])
            it.setData(0, QtCore.Qt.UserRole, i)
            it.setForeground(1, QtGui.QColor(col))
            if r["status"] in ("removed",) or (r["status"] == "untracked" and not key):
                it.setForeground(0, QtGui.QColor("#8c8c8c"))
            it.setToolTip(2, diffs)
            self.tree.addTopLevelItem(it)
            if i in sel:
                it.setSelected(True)
        self.tree.blockSignals(False)
        s = self.R.summary(self.rows)
        if key:
            unpub = s["changed"] + s["override"] + s["untracked"] + s["missing"]
            self.sum_lbl.setText((f"{unpub} unpublished change(s)" if unpub else "Everything published") +
                                 (f"  ·  {s['ok']} ok" if s["ok"] else ""))
        else:
            parts = [f"{s[k]} {self.ST[k][0].lower()}" for k in ("ok", "changed", "override", "missing", "removed", "untracked") if s[k]]
            self.sum_lbl.setText("  ·  ".join(parts) if parts else "No lights in the scene")

    @staticmethod
    def _key_label(k):
        return {"transform": "position", "target": "target", "parent": "parent", "class": "light type",
                "name": "name", "layer": "layer"}.get(k, k)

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
            unpub = s["changed"] + s["override"] + s["untracked"] + s["missing"]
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
            vers = self._versions()
            self.mode, self.pinned = "shot", vers[-1][0]
            self._save_shot(self.R.load_rig(vers[-1][1]))
            self._rig_changed(self.cb_rig.currentText())
            self.sum_lbl.setText(f"Shot mode — pinned to v{self.pinned:03d}. What you change now is this shot's own.")
        else:
            s = self.R.summary(self.rows)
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
            self.mode = "key"
            self._save_shot()
            self._rig_changed(self.cb_rig.currentText())
            self.sum_lbl.setText(f"Key shot — what you change is the rig. Publish… sends it to {self.ctx.get('master') or 'the sequence shot'}.")

    # ── newer version (Shot mode) ──
    def _update(self):
        vers = self._versions()
        if not vers or not self.pinned:
            return
        latest_v, latest_p = vers[-1]
        old_p = dict(vers).get(self.pinned)
        new = self.R.load_rig(latest_p)
        old = self.R.load_rig(old_p) if old_p else None
        changes = self.R.rig_changes(old, new)
        ovr = {r["id"]: set(r["overridden"]) for r in self.rows if r.get("overridden")}
        lines = []
        for c in changes[:18]:
            if c["status"] == "changed":
                kept = [k for k in c["keys"] if k in ovr.get(c["id"], set())]
                gets = [self._key_label(k) for k in c["keys"] if k not in kept]
                line = f"  {c['name']}: " + (", ".join(gets) if gets else "—")
                if kept:
                    line += f"   (kept here: {', '.join(self._key_label(k) for k in kept)})"
            else:
                line = f"  {c['name']}: {'new light' if c['status'] == 'added' else 'left the rig (stays here, Not in rig)'}"
            lines.append(line)
        if len(changes) > 18:
            lines.append(f"  … and {len(changes) - 18} more")
        src = (new.get("source") or {})
        msg = (f"Update {self.ctx['shot'] if self.ctx else 'this shot'} from v{self.pinned:03d} to v{latest_v:03d}?\n"
               f"(published from {src.get('shot') or '?'}{' — ' + new['note'] if new.get('note') else ''})\n\n" +
               ("\n".join(lines) if lines else "  nothing changes in the lights") +
               "\n\nThis shot's overrides stay as they are.")
        if QtWidgets.QMessageBox.question(self, "Light Rig · Update", msg,
                                          QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        shot = self._load_shot()
        out = self._run("Update", lambda: self.S.sync(new, shot=shot))
        if out:
            self.pinned = latest_v
            self._save_shot(new)
            self._rig_changed(self.cb_rig.currentText())
            self._report(out[2])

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
        msg = f"Make {shot} the sequence shot of {self.ctx['seq']}?\n\nThe rigs are kept in its lighting folder:\n{new_root}"
        if create:
            msg = (f"Create the shot {shot} in sequence {self.ctx['seq']} (with its {self.ctx['task']} task, like any new "
                   f"shot of the pipeline) and make it the sequence shot?\n\n{new_root}")
        if old:
            msg += (f"\n\nThe current sequence shot is {old}: its {n_old} rig version(s) are copied (nothing overwritten, "
                    "its files stay), so every shot keeps finding them.")
        msg += "\n\nNobody needs to open it: light the key shot and Publish."
        if QtWidgets.QMessageBox.question(self, "Light Rig · Sequence shot", msg,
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
        dlg = LightRigCleanupDialog(self, self.R.safe_name(name))
        dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()
        self._refresh_diff()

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

    def _main(self):
        return self._publish() if self.mode == "key" else self._sync()

    def _sync(self, revert=False):
        if not self._need_rig("sync"):
            return
        rows = [r for r in self._selected_rows() if r.get("rig")]
        ids = [r["id"] for r in rows] if rows else None
        if revert:
            if not rows:
                QtWidgets.QMessageBox.warning(self, "Light Rig", "Select the lights to revert."); return
            what = "what isn't published" if self.mode == "key" else "the overrides"
            if QtWidgets.QMessageBox.question(self, "Light Rig · Revert",
                    f"Drop {what} of {len(rows)} light(s) and put the rig's values (v{int(self.rig.get('version', 0)):03d}) back?",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        shot = self._load_shot()
        out = self._run("Sync", lambda: self.S.sync(self.rig, ids=ids, revert=revert, shot=shot))
        if out:
            if self.mode == "shot":
                self.pinned = int(self.rig.get("version", 0)) or self.pinned
            self._save_shot()
            self._rig_changed(self.cb_rig.currentText())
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

    def _publish(self):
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
        nodes = [r["scene"]["_node"] for r in rows if r.get("scene") and r["scene"].get("_node")] if rows else None
        count = len(nodes) if nodes is not None else sum(
            1 for r in self.rows if r.get("scene") and (not r["scene"].get("rig") or r["scene"]["rig"].lower() == name.lower()))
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
        out = self._run("Publish", lambda: self.S.publish(self.root, name, nodes=nodes, source=src, note=note.strip()))
        if not out:
            return False
        self.cb_rig.blockSignals(True)
        if self.cb_rig.findText(name) < 0:
            self.cb_rig.addItem(name)
        self.cb_rig.setCurrentText(name)
        self.cb_rig.blockSignals(False)
        self._rig_changed(name)
        self._save_shot()
        self._report(out[2])
        return True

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
        super().__init__(G_LIGHTRIG, "Light Rig · Clean up",
                         "One name and one layer for every light, from its role. Run it in the key shot, then "
                         "Publish: Sync gives every shot the same names and layers.", parent)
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
            self.rows = self.S.cleanup_plan(self.rig_name, self.lr.rig, self.roles)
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
        tail = "Publish so every shot gets them." if self.lr.mode == "key" else \
            "Shot mode: the new names stay as this shot's overrides (Key shot + Publish to give them to every shot)."
        self.lr.sum_lbl.setText(f"Clean up: {renamed} renamed, {moved} moved to their layer. {tail}")
        self.close()
