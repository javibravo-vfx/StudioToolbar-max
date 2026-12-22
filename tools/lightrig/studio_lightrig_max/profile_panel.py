"""Render tab actions and version selectors for the scene mix panel."""

try:
    from PySide6 import QtWidgets as W
except ImportError:
    from PySide2 import QtWidgets as W
from . import render_profiles as P


class ProfilePanel:
    def build_profiles(self):
        self.profile_boxes = {}
        self.profile_status = {}
        self.publish_buttons = {}
        self.update_buttons = {}
        self.profile_refs = {}
        self.profile_frame = None
        grid = W.QGridLayout()
        for i, q in enumerate(P.MODES):
            cb = W.QComboBox()
            cb.setMinimumWidth(140)
            cb.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Fixed)
            self.profile_boxes[q] = cb
            cb.activated.connect(lambda _, q=q: self.choose_version(q))
            status = self.label("", "hint")
            self.profile_status[q] = status
            update = self.flat_button("Update…", lambda *_, q=q: self.sync_profile(q, latest=True))
            self.update_buttons[q] = update
            publish = self.main_button(
                "Publish " + q.capitalize() + "…", lambda *_, q=q: self.publish_profile(q)
            )
            self.publish_buttons[q] = publish
            for col, w in enumerate((self.label(q.capitalize(), "field_lbl"), cb, status, update, publish)):
                grid.addWidget(w, i, col)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 1)
        self.tabs.widget(1).layout().insertLayout(1, grid)
        self.render_source.activated.connect(self.import_source)

    def add_profiles(self, box):
        profiles, shots = P.names(self.ctx)
        rows = []
        if P.state(self.S)["pins"]:
            rows.append(("This shot · pinned versions", "current"))
        for name in profiles:
            rows.append(("Profile · " + name, P.PREFIX + name))
        for shot in shots:
            if shot != self.ctx.get("shot"):
                rows.append(("Shot · " + shot, P.SHOT + shot))

        for index, (text, key) in enumerate(rows, 1):
            box.insertItem(index, text, key)

    def managed(self):
        key = self.render_source.currentData() or ""
        return key == "current" or key.startswith((P.PREFIX, P.SHOT))

    def profile_choices(self):
        data = P.state(self.S)
        self.profile_refs = {}
        self.profile_frame = None
        self.profile_refs = P.linked(self.ctx, self.render_source.currentData() or "", data)
        for mode, box in self.profile_boxes.items():
            box.clear()
            ref = self.profile_refs.get(mode)
            if ref:
                name, v = ref
                for n in P.versions(self.ctx, name, mode):
                    box.addItem(f"{name}   ·   v{n:03d}", n)
                if box.findData(v) < 0:
                    raise ValueError(f"{name} v{v:03d} unavailable")
                box.setCurrentIndex(box.findData(v))
            else:
                box.addItem("No version", None)
            box.setEnabled(bool(ref))
        self.show_profiles()

    def show_profiles(self):
        data = P.state(self.S)
        q = self._quality()
        self.profile_frame = None
        for mode, box in self.profile_boxes.items():
            ref = self.profile_refs.get(mode)
            latest = box.itemData(0)
            label = self.profile_status[mode]
            pin = data["pins"].get(mode)
            self.publish_buttons[mode].setEnabled(mode == q and bool((self.ctx or {}).get("project_dir")))
            self.publish_buttons[mode].setToolTip(
                "Publish the current scene settings"
                if mode == q
                else "Switch to " + mode.capitalize() + " first"
            )
            pending = bool(ref and pin != ref)
            outdated = bool(ref and latest and ref[1] < latest)
            self.update_buttons[mode].setVisible(outdated)
            text = (
                f"v{latest:03d} available"
                if outdated
                else (
                    "Ready to import"
                    if pending
                    else "Pinned" if ref else f"{pin[0]} v{pin[1]:03d} in scene" if pin else "Scene settings"
                )
            )
            label.setText(text)
            label.setStyleSheet("color:#ffb454" if outdated or pending else "")
            if mode == q and ref:
                d = P.load(self.ctx, q, ref)
                self.profile_frame = d["frame"]
                box.setToolTip(f"{d['shot']} · {d['author']} · {d['saved']}\n{d['note']}")
        self.motion_state()

    def motion_state(self):
        key, on = P.motion(self.S)
        self.mb_button.setEnabled(key is not None)
        self.mb_button.setChecked(bool(on))
        self.mb_button.setText("Motion Blur " + ("ON" if on else "OFF" if key else "—"))
        tip = key or "Motion Blur is unavailable on the current renderer"
        if key and hasattr(self, "profile_frame") and self.profile_frame:
            saved = self.profile_frame["render"]["renderer"].get(key)
            if saved is not None and bool(saved) != on:
                tip += " · differs from selected version"
        self.mb_button.setToolTip(tip)

    def toggle_mb(self, *_):
        if self.valid():
            on = self.mb_button.isChecked()

            def go():
                P.toggle(self.S, on)
                data = P.state(self.S)
                q = self._quality()
                ref = data["pins"].get(q)
                if ref:
                    key, _ = P.motion(self.S)
                    try:
                        published = P.load(self.ctx, q, ref)["frame"]["render"]["renderer"].get(key)
                    except OSError:
                        return
                    if published == on:
                        data["mb"].pop(q, None)
                        P.save(self.S, data)

            self._run("Motion Blur", go)
            self.motion_state()
            if self.tabs.currentIndex() == 1:
                self._refresh_render()

    def _show_quality(self):
        super()._show_quality()
        self.motion_state()

    def _as_final(self, fn):
        if self._quality() != "preview" or not P.state(self.S)["pins"]:
            return super()._as_final(fn)
        P.switch(self.S, self.project, "final", self.ctx)
        try:
            return fn()
        finally:
            P.switch(self.S, self.project, "preview", self.ctx)
            self._show_quality()
            self._refresh_render()

    def _set_quality(self, q):
        if q == self._quality() and q == "preview" and P.state(self.S)["pins"]:
            self._run(
                "Preview passes", lambda: self.S.toggle_preview_passes(not self.S.get_preview_passes_off())
            )
        elif q != self._quality() and P.state(self.S)["pins"]:
            self._run("Switch render quality", lambda: P.switch(self.S, self.project, q, self.ctx))
        else:
            super()._set_quality(q)
            mb = P.state(self.S)["mb"].get(self._quality())
            if mb is not None:
                self._run("Motion Blur", lambda: P.set_motion(self.S, mb))
        self._show_quality()
        self._refresh_render()

    def choose_version(self, q):
        ref = self.profile_refs[q]
        self.profile_refs[q] = [ref[0], self.profile_boxes[q].currentData()]
        self._refresh_render()

    def import_source(self, *_):
        if not self.source_error and self.managed() and self.profile_refs:
            self.sync_profile(None)

    def sync_profile(self, q, latest=False, keys=None, revert=False):
        if not self.valid() or self.source_error:
            return
        refs = dict(self.profile_refs) if q is None else {q: self.profile_refs[q]}
        if latest:
            refs[q] = [refs[q][0], self.profile_boxes[q].itemData(0)]
        lines = [f"{mode.capitalize()}    {n}   v{v:03d}" for mode, (n, v) in refs.items()]
        msg = (
            "\n".join(lines)
            + "\n\n"
            + (
                "Restore selected settings?"
                if revert
                else "Apply these settings? Local overrides stay in this shot. The other quality loads when selected."
            )
        )
        if (
            W.QMessageBox.question(
                self, "Render profiles", msg, W.QMessageBox.Yes | W.QMessageBox.Cancel, W.QMessageBox.Cancel
            )
            != W.QMessageBox.Yes
            or not self.valid()
        ):
            return

        def go():
            count = P.sync(self.S, self.ctx, refs, keys, revert)
            self._load_sources("current")
            self._save_shot()
            self.sum_lbl.setText(" · ".join(lines) + f" · {count} settings applied. Save the .max.")

        self._run("Sync render profile", go)

    def publish_profile(self, q):
        if not self.valid() or q != self._quality() or self.source_error:
            return
        ctx = self.ctx
        dlg = W.QDialog(self)
        dlg.setWindowTitle("Publish " + q.capitalize() + " settings")
        layout = W.QFormLayout(dlg)
        box = W.QComboBox()
        box.setEditable(True)
        box.addItems(P.names(ctx)[0])
        pins = P.state(self.S)["pins"]
        ref = self.profile_refs.get(q) or pins.get(q) or next(iter(pins.values()), None)
        key = self.render_source.currentData() or ""
        guess = key[len(P.PREFIX) :] if key.startswith(P.PREFIX) else ref[0] if ref else ctx["shot"]
        box.setEditText(guess)
        layout.addRow("Profile", box)
        version = W.QLabel()
        layout.addRow("Next version", version)
        expected = {}

        def changed(name):
            try:
                n = next(iter(P.versions(ctx, name, q)), 0)
                expected[name] = n
                version.setText(f"v{n+1:03d}   ·   {ctx['shot']}")
            except (OSError, ValueError):
                version.setText("Invalid name")

        box.currentTextChanged.connect(changed)
        changed(guess)
        note = W.QLineEdit()
        layout.addRow("Comment", note)
        layout.addRow(
            W.QLabel(
                "Publish current settings, including local edits and passes.\nPrevious versions remain available."
            )
        )
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addRow(buttons)
        dlg.resize(460, dlg.sizeHint().height())
        if not (dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()) or not self.valid():
            return

        def go():
            name = P.component(box.currentText())
            name, v = P.publish_live(self.S, ctx, name, note.text(), expected[name])
            self._load_sources("current")
            self._save_shot()
            self.sum_lbl.setText(f"Published {name} · {q.capitalize()} v{v:03d}. Save the .max.")

        self._run("Publish render profile", go)

    def profile_target(self, frame, q):
        data = P.state(self.S)
        want = P.target(self.S, frame, q)
        keep = set(self.S.get_render_overrides())
        if q in data["mb"]:
            keep.update(k for k in want if k.startswith(self.RR.RP) and P.mb_key(k[len(self.RR.RP) :]))
        return want, list(keep)

    def profile_pending(self, q):
        return (
            self.profile_refs.get(q) != P.state(self.S)["pins"].get(q)
            or self.profile_frame["active"] != self.S.elements_active()
            or (q == "preview" and self.profile_frame["off"] != self.S.get_preview_passes_off())
        )
