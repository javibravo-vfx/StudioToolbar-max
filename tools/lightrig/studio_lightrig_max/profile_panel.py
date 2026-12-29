"""Render tab actions and version selectors for the scene mix panel."""

try:
    from PySide6 import QtWidgets as W
except ImportError:
    from PySide2 import QtWidgets as W
from . import changes, render_profiles as P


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
        self.show_news()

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

    def brings(self, q, ref):
        """What a version would change here, in words."""
        if q != self._quality():
            return []
        try:
            kept = set(self.S.get_render_overrides() or [])
            diff = P.changes(self.S, P.load(self.ctx, q, ref)["frame"], P.quality_only(P.capture(self.S)))
        except (OSError, ValueError, TypeError):
            return []
        out = [
            f"{self.RR.label(k)}:  {self.setting_text(k, a)}  →  {self.setting_text(k, b)}"
            for k, a, b, _t in diff
            if k not in kept and b is not None
        ]
        return out[:12] + ([f"… and {len(out) - 12} more"] if len(out) > 12 else [])

    def sync_profile(self, q, latest=False, keys=None, revert=False, ref=None):
        if not self.valid() or self.source_error:
            return
        refs = dict(self.profile_refs) if q is None else {q: ref or self.profile_refs[q]}
        if latest:
            refs[q] = [refs[q][0], self.profile_boxes[q].itemData(0)]
        lines = [f"{mode.capitalize()}    {n}   v{v:03d}" for mode, (n, v) in refs.items()]
        brings = [] if q is None or keys or revert else self.brings(q, refs[q])
        msg = (
            "\n".join(lines)
            + ("\n\n" + "\n".join(brings) if brings else "")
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

    def news(self):
        """[(quality, name, latest)] this shot can take: newer versions, and the quality its profile didn't have."""
        out = []
        try:
            pins = P.state(self.S)["pins"]
            for q in P.MODES if pins else ():
                name, v = pins.get(q) or (next(iter(pins.values()))[0], 0)
                numbers = P.versions(self.ctx, name, q)
                if numbers and numbers[0] > v:
                    out.append((q, name, numbers[0]))
        except (OSError, ValueError, TypeError):
            pass
        return sorted(out)

    def show_news(self):
        found = self.news() if self.ctx else []
        self.profile_news.setVisible(bool(found))
        self.profile_news.setText("  ·  ".join(f"{q.capitalize()} v{v:03d} available" for q, _n, v in found))
        self.profile_news.setToolTip(
            "\n".join(f"{name} · {q.capitalize()} v{v:03d}" for q, name, v in found) + "\nClick to take it"
        )

    def take_news(self, *_):
        if not self.valid():
            return
        for q, name, v in self.news():
            self._load_sources("current")
            self.sync_profile(q, ref=[name, v])
        self.show_news()

    @staticmethod
    def setting_text(key, value):
        if value is None:
            return "—"
        if key == "res":
            return "%d × %d" % tuple(value[:2])
        if isinstance(value, dict) and "enabled" in value:
            return "on" if value["enabled"] else "off"
        return changes.brief(value)

    def setting_lines(self, diff):
        """(new, changed, removed) entries for the list."""
        kept = set(self.S.get_render_overrides() or [])
        new, changed, removed = [], [], []
        for key, old, now, theirs in diff:
            mine = key in kept
            e = dict(
                name=self.RR.label(key),
                old=self.setting_text(key, old),
                new=self.setting_text(key, now),
                data=(key, theirs),
                checked=not theirs and not mine and now is not None,
                note="Newer in the profile" if theirs else "Kept as this shot's" if mine else "",
            )
            if old is not None and now is not None and e["old"] == e["new"]:
                e["new"] += "  ·  other settings"
            if now is None:
                e["note"] = e["note"] or "Not in this scene"
            (new if old is None else removed if now is None else changed).append(e)
        return new, changed, removed

    def publish_profile(self, q):
        if not self.valid() or q != self._quality() or self.source_error:
            return
        from . import panel

        ctx, S = self.ctx, self.S
        pins = P.state(S)["pins"]
        ref = self.profile_refs.get(q) or pins.get(q) or next(iter(pins.values()), None)
        key = self.render_source.currentData() or ""
        known = P.names(ctx)[0]
        guess = (
            key[len(P.PREFIX) :] if key.startswith(P.PREFIX) else ref[0] if ref
            else known[0] if known else str(ctx.get("seq") or ctx["shot"])
        )
        frame = self._run("Read settings", lambda: P.quality_only(P.capture(S)))
        if not frame:
            return
        now = {}

        def button(n):
            text = f"Publish v{now.get('v', 0) + 1:03d}"
            return text + (f"  ·  {n} change{'' if n == 1 else 's'}" if now.get("v") else "")

        dlg = panel.ChangesDialog(
            self,
            f"Publish {q.capitalize()} settings",
            "Ticked: goes into the profile, for every shot that uses it. Unticked: the profile stays as it is, and "
            "this shot keeps its own value. Light Selects aren't here: they go with the rig.",
            ["Setting", "In the profile", "In this scene", ""],
            [],
            "Publish",
            [("Tick all", lambda e: True), ("Untick all", lambda e: False)],
            count=button,
        )
        form = W.QHBoxLayout()
        box = W.QComboBox()
        box.setEditable(True)
        box.setMinimumWidth(200)
        box.addItems(known)
        note = W.QLineEdit()
        note.setPlaceholderText("Comment: what you changed and why")
        version = W.QLabel()
        for w in (W.QLabel("Profile"), box, version):
            form.addWidget(w)
        form.addWidget(note, 1)
        dlg.layout().insertLayout(0, form)
        dlg.profile, dlg.note = box, note

        def changed(name):
            now.clear()
            sections = []
            try:
                n = next(iter(P.versions(ctx, P.component(name), q)), 0)
                if n:
                    pin = pins.get(q)
                    took = P.load(ctx, q, pin)["frame"] if pin and pin[0] == name and pin[1] < n else None
                    diff = P.changes(S, frame, P.load(ctx, q, [name, n])["frame"], took)
                    new, other, gone = self.setting_lines(diff)
                    sections = [("Changed", "changed", other), ("New", "new", new), ("Not in this scene", "removed", gone)]
                now["v"] = n
                version.setText(f"v{n:03d}  →  v{n + 1:03d}" if n else "New profile  ·  v001")
            except (OSError, ValueError):
                version.setText("Not available")
            dlg.need = bool(now.get("v"))
            dlg.fill(sections)
            dlg.tally()
            if "v" not in now:
                dlg.ok.setEnabled(False)

        box.setEditText(guess)
        box.currentTextChanged.connect(changed)
        changed(guess)
        self.changes = dlg
        if not panel.run_dialog(dlg) or not self.valid():
            return
        off = dlg.ticked(False)

        def go():
            name = P.component(box.currentText())
            here = self.RR.flat(frame["render"])
            local = [k for k, theirs in off if not theirs and k in here]
            name, v = P.publish_live(S, ctx, name, note.text(), now["v"], [k for k, _t in off], local)
            self._load_sources("current")
            self._save_shot()
            self.show_news()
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
