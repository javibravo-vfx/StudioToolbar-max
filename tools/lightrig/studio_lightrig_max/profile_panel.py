"""Render tab actions and version selectors for the scene mix panel."""

try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W
import re
from . import changes, selects, render_profiles as P


W_COLOR = QtGui.QColor


class ProfilePanel:
    def build_profiles(self):
        self.profile_boxes = {}
        self.profile_status = {}
        self.publish_buttons = {}
        self.update_buttons = {}
        self.profile_refs = {}
        self.profile_frame = None
        self.profile_holder = W.QWidget()           # the choices themselves: the list shows them and acts on them
        self.profile_holder.hide()
        grid = W.QGridLayout(self.profile_holder)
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
        self.tabs.widget(1).layout().insertWidget(1, self.profile_holder)
        self.render_source.activated.connect(self.import_source)

    # the settings that decide how clean and how slow a V-Ray render is, shown first when the renderer has them
    MAIN = (
        ("twolevel_basesubdivs", "Min subdivs"),
        ("twolevel_finesubdivs", "Max subdivs"),
        ("twolevel_threshold", "Noise threshold"),
        ("progressive_minsamples", "Min subdivs · progressive"),
        ("progressive_maxsamples", "Max subdivs · progressive"),
        ("progressive_noise_threshold", "Noise threshold · progressive"),
        ("progressive_max_render_time", "Render time · progressive"),
        ("gi_on", "Global illumination"),
        ("lightcache_subdivs", "Light cache subdivs"),
        ("moblur_on", "Motion blur"),
        ("moblur_geomsamples", "Motion blur samples"),
        ("moblur_duration", "Motion blur duration"),
        ("dof_on", "Depth of field"),
    )
    STATUS = dict(
        ok=("As in the profile", "#82c693"),
        changed=("Changed here", "#efb75a"),
        override=("Kept as this shot's", "#59d3d4"),
        missing=("Missing here", "#f28378"),
        extra=("Only in this shot", "#a2a2a2"),
    )

    def main_setting(self, key):
        """(order, name) of a setting that goes in Quality, or None."""
        prop = self.RR.label(key)
        for i, (k, name) in enumerate(self.MAIN):
            if prop.lower() == k:
                return i, name
        at = prop.lower().find("firefly")           # V-Ray 7's, by its word: how it is called changed between versions
        if at < 0:
            return None
        rest = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", prop[at + 7 :]).lower().split()
        rest = [w for w in rest if w not in ("removal", "remover", "on", "enabled", "enable")]
        return len(self.MAIN), "Firefly removal" + (" " + " ".join(rest) if rest else "")

    def fill_render(self):
        """The list of the Render tab: the profiles, then the settings of the quality that is on."""
        t, icons = self.rtree, getattr(self, "ROW_ICONS", {})
        rows = list(enumerate(self.rrows))
        t.headerItem().setText(4, "In the profile" if self.profile_frame else "Should be")
        t.begin()
        try:
            self._fill_profiles(t, icons)
            self._engine_row(t, icons)

            def group(name, key):
                return t.row(None, (name,), "render/" + key, icons.get(key), bold=True)

            def add(parent, i, r, name=None):
                text, color = self.STATUS[r["status"]]
                if r["status"] == "ok" and not self.profile_frame:
                    text = "As it should be"
                it = t.row(parent, (name or self.RR.label(r["key"]), "", text, self.value_text(r["key"], r["have"]),
                                    self.value_text(r["key"], r["want"])), "render/" + r["key"], icons.get("dot"))
                it.setForeground(2, W_COLOR(color))
                it.setForeground(3, W_COLOR("#dedede"))
                it.setToolTip(0, self.RR.label(r["key"]))
                if r["section"] == "Passes" and r["changed"]:
                    it.setToolTip(3, "Differs in: " + ", ".join(r["changed"]))
                it.setData(0, QtCore.Qt.UserRole, i)
                return it

            size = [(i, r) for i, r in rows if r["section"] == "Resolution"]
            head = group("Size", "size")
            osc = self._overscan()
            if osc:
                have = self.RR.flat(self.S.read_render()).get(self.RR.RES)
                it = t.row(head, ("Resolution", "", "Overscan", self.value_text(self.RR.RES, have), f"Set by the Overscan Modifier on {osc}"),
                           "render/overscan", icons.get("dot"))
                it.setForeground(2, W_COLOR("#59d3d4"))
            for i, r in size:
                add(head, i, r)
            t.fold(head)

            render = [(i, r) for i, r in rows if r["section"] == "Renderer"]
            main = sorted((self.main_setting(r["key"]), i, r) for i, r in render if self.main_setting(r["key"]))
            kept = {r["key"] for r in self.rrows}
            scene = self.RR.flat(self.S.read_render())
            apart = sorted((self.main_setting(k), k) for k in scene if k.startswith(self.RR.RP) and k not in kept and self.main_setting(k))
            if main or apart:
                head = group("Quality", "quality")
                for (_at, name), i, r in main:
                    add(head, i, r, name)
                for (_at, name), k in apart:            # the profile was published without it
                    it = t.row(head, (name, "", "Not in the profile" if self.profile_frame else "Only in this shot", self.value_text(k, scene[k]), "—"),
                               "render/" + k, icons.get("dot"))
                    it.setForeground(2, W_COLOR("#a2a2a2"))
                    it.setForeground(3, W_COLOR("#dedede"))
                t.fold(head)
            rest = [x for x in render if not self.main_setting(x[1]["key"])]
            differ = [x for x in rest if x[1]["status"] != "ok"]
            same = [x for x in rest if x[1]["status"] == "ok"]
            if rest:
                head = group("Other settings", "settings")
                for i, r in differ:
                    add(head, i, r)
                if same:
                    more = t.row(head, (f"{len(same)} settings", "", self.STATUS["ok"][0] if self.profile_frame else "As it should be"), "render/same", icons.get("dot"))
                    more.setForeground(2, W_COLOR(self.STATUS["ok"][1]))
                    for i, r in same:
                        add(more, i, r)
                    t.fold(more, False)
                t.fold(head)
            passes = [(i, r) for i, r in rows if r["section"] == "Passes"]
            head = group("Render elements", "passes")
            for i, r in passes:
                add(head, i, r)
            t.button(head, 5, ("Light Selects ▾", self.show_selects_menu, False))
            t.fold(head)
        finally:
            t.end()

    def selects_menu(self):
        copied = selects.from_text(W.QApplication.clipboard().text())
        menu = W.QMenu(self)
        a = menu.addAction("Copy Light Selects", self.copy_selects)
        a.setEnabled(bool(self.S.light_lists()))
        a = menu.addAction("Paste Light Selects" + (f"  ({len(copied)})" if copied else ""), self.paste_selects)
        a.setEnabled(bool(copied))
        return menu

    def show_selects_menu(self):
        menu = self.selects_menu()
        (menu.exec if hasattr(menu, "exec") else menu.exec_)(QtGui.QCursor.pos())

    def copy_selects(self):
        """To the clipboard, with the names of their lights: they can be pasted in another shot."""
        got = self._run("Copy Light Selects", lambda: selects.to_text(self.S))
        if not got:
            return
        W.QApplication.clipboard().setText(got[0])
        self._refresh_render()
        self.sum_lbl.setText(f"{got[1]} Light Select(s) copied. Open the other shot and use Light Selects ▾ › Paste there.")

    def paste_selects(self):
        copied = selects.from_text(W.QApplication.clipboard().text())
        plan = self._run("Read Light Selects", lambda: selects.paste_plan(self.S, copied))
        if not plan:
            return
        lines = []
        for it in plan:
            if it["clash"]: what = "another render element has this name, skipped"
            elif not it["nodes"]: what = "none of its lights is here, skipped"
            else: what = ("new" if it["new"] else "updated") + ", " + ", ".join(it["names"])
            lines.append(f"{it['name']}:  {what}")
            if it["missing"] and it["nodes"]: lines.append("      not in this scene: " + ", ".join(it["missing"]))
            if it["gone"]: lines.append("      leave it: " + ", ".join(it["gone"]))
        if not any(it["nodes"] for it in plan):
            W.QMessageBox.information(self, "Paste Light Selects", "None of the lights of the copied Light Selects is in this scene, by name.\n\n" + "\n".join(lines))
            return
        if W.QMessageBox.question(self, "Paste Light Selects", "The lights are matched by name.\n\n" + "\n".join(lines)) != W.QMessageBox.Yes:
            return
        done = []

        def go():
            done.append(selects.paste(self.S, plan))

        self._run("Paste Light Selects", go)
        self._refresh_render()
        if done:
            n = sum(bool(it["nodes"]) for it in plan)
            self.sum_lbl.setText("! " + done[0][0] if done[0] else f"{n} Light Select(s) pasted. Save the .max.")

    def _engine_row(self, t, icons):
        """Which renderer it is, V-Ray or V-Ray GPU and its version, and whether the profile was made with it."""
        name = self.rig_ui.engine_name
        have = self.S.renderer_name()
        want = ((self.profile_frame or {}).get("render") or {}).get("renderer_class") or ""
        same_kind = ("gpu" in have.lower()) == ("gpu" in want.lower()) and have[:4].lower() == want[:4].lower()
        text, color = (("", "#a2a2a2") if not want else ("As in the profile", "#82c693") if have == want
                       else ("Another version", "#efb75a") if same_kind else ("Another engine", "#f28378"))
        head = t.row(None, ("Engine", "", text, name(have) or "—", name(want) if want else ""), "render/engine", icons.get("engine"), bold=True)
        head.setForeground(2, W_COLOR(color))
        head.setForeground(3, W_COLOR("#dedede"))

    def value_text(self, key, value):
        if value is None:
            return "—"
        if key == self.RR.RES:
            return "%d × %d" % tuple(value[:2])
        if isinstance(value, bool):
            return "on" if value else "off"
        if isinstance(value, dict) and "enabled" in value:
            return "on" if value["enabled"] else "off"
        return self._short(value)

    def _fill_profiles(self, t, icons):
        """Preview and Final: the version each one uses, what is newer, and its buttons."""
        head = t.row(None, ("Profiles",), "render/profile", icons.get("profile"), bold=True)
        now = self._quality()
        pins = P.state(self.S)["pins"]
        for q in reversed(P.MODES):
            ref, box = self.profile_refs.get(q), self.profile_boxes[q]
            made = size = ""
            latest = box.itemData(0) if ref else None
            pending = bool(ref and pins.get(q) != ref)
            newer = bool(ref and latest and ref[1] < latest)
            if ref:
                try:
                    d = P.load(self.ctx, q, ref)
                    made = "  ·  ".join(x for x in (d["shot"], d["author"], str(d["saved"])[:16].replace("T", " "), d["note"]) if x)
                    size = self.value_text(self.RR.RES, d["frame"]["render"].get("resolution"))
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            text, color = (
                (f"v{latest:03d} available", "#efb75a") if newer
                else ("Sync to use it here", "#efb75a") if pending
                else ("Latest version", "#82c693") if ref
                else ("Not published yet", "#a2a2a2")
            )
            it = t.row(head, (f"{ref[0]}  ·  {q.capitalize()}" if ref else q.capitalize(), "", text,
                              "  ·  ".join(x for x in ("in use" if q == now else "", size) if x), made), "render/" + q, icons.get("profile"))
            it.setForeground(2, W_COLOR(color))
            if ref:
                pick = W.QComboBox()
                pick.setToolTip("Another version of the profile. Sync render applies it")
                for i in range(box.count()):
                    pick.addItem(f"v{box.itemData(i):03d}" + ("  latest" if i == 0 and box.count() > 1 else ""), box.itemData(i))
                pick.setCurrentIndex(box.currentIndex())
                pick.activated.connect(lambda i, q=q: QtCore.QTimer.singleShot(0, lambda: self._pick_version(q, i)))
                t.setItemWidget(it, 1, pick)
            buttons = [("Update…", lambda q=q: self.sync_profile(q, latest=True), True)] if newer else []
            if q == now and self.publish_buttons[q].isEnabled():
                buttons.append(("Publish…", lambda q=q: self.publish_profile(q), False))
            elif q != now and self.publish_buttons[now].isEnabled():
                buttons.append((f"Publish {now.capitalize()} as {q.capitalize()}…", lambda q=q: self.publish_profile(q), False))
            if buttons:
                t.button(it, 5, *buttons)
        t.fold(head)

    def _pick_version(self, q, i):
        self.profile_boxes[q].setCurrentIndex(i)
        self.choose_version(q)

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
        """q: the quality that is on, or the other one: then it gets the settings the scene has now."""
        if not self.valid() or self.source_error:
            return
        now_q = self._quality()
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
            f"Publish {q.capitalize()} settings" if q == now_q else f"Publish the {now_q.capitalize()} settings as {q.capitalize()}",
            "Ticked: goes into the profile, for every shot that uses it. Unticked: the profile stays as it is, and "
            "this shot keeps its own value. Light Selects aren't here: they go with the rig." if q == now_q else
            f"What {q.capitalize()} will have from the scene as it is now, in {now_q.capitalize()}. Untick what {q.capitalize()} should keep, "
            f"like its resolution. The shot stays in {now_q.capitalize()}; earlier versions of {q.capitalize()} stay too.",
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
            if q == now_q:
                name, v = P.publish_live(S, ctx, name, note.text(), now["v"], [k for k, _t in off], local)
            else:
                name, v = P.publish_as(S, ctx, name, q, note.text(), now["v"], [k for k, _t in off])
            self._load_sources("current")
            self._save_shot()
            self.show_news()
            self.sum_lbl.setText(f"Published {name} · {q.capitalize()} v{v:03d}" + ("" if q == now_q else f", with the {now_q.capitalize()} settings. The shot is still in {now_q.capitalize()}") + ". Save the .max.")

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
