# -*- coding: utf-8 -*-
"""
Magic Tools — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Magic Tools).

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses
the toolbar's widgets, colours and glyphs (StmToolDialog, IC_ACCENT, menu_icon, rt…) without importing
them, and its classes are reached from the toolbar as before. Not meant to be run on its own.
"""

class MagicToolsDialog(StmToolDialog):
    """Front end of tools/magictools/magictools.ms: Dummy ⇄ Point, Fit Box, Pivot (its STM_MT_* functions do the work)."""
    CFG = os.path.join(PIPE_DIR, "magictools.json")
    PAGES = (("Dummy ⇄ Point", "Convert"), ("Fit Box", "Pick object…"), ("Pivot", None),
             ("Match", None), ("Bake", "Bake"), ("Rig", None),
             ("Track", "Realign"), ("Drop", "Drop to surface"), ("Cull", "Find"))
    DESCS = ("Turns Dummies into Points (or back) in place — same box on screen, and the rig doesn't notice.",
             "Makes a Point or Dummy box wrap an object (a wheel, a door…) — without touching its transform, or with its pivot moved to the center.",
             "Puts the pivot of the selection on its bounding box, the world origin or another object's pivot.",
             "Copies another object's transform (Maya Match Transform) or size (Houdini Match Size) onto the selection.",
             "Turns any motion — links, constraints, wires — into plain keys, in world or in its parent.",
             "A Point / Dummy on the selected vertices, edges, faces or objects, and Freeze for controls that rest at 0,0,0.",
             "A new matchmove arrived: moves its null so the new camera lands on the old one, with the scene where it was.",
             "Sits rocks, plants or props on the ground — following the slope, with some variation if you want it.",
             "Finds what a camera never sees in the whole range, to select it or hide it and work lighter.")
    AXIS = ("min", "center", "max")
    EXTRA = f"""
        QPushButton#tab {{ padding: 5px 10px; border-radius: 0; background: #262626; border: 1px solid #3d3d3d;
                           color: #9a9a9a; font-size: 9pt; }}
        QPushButton#tab:hover {{ color: #e0e0e0; }}
        QPushButton#tab:checked {{ background: #313131; border-bottom: 2px solid {IC_ACCENT}; color: #ffffff; }}
        QPushButton#cell {{ min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; padding: 0;
                            border-radius: 3px; background: #262626; border: 1px solid #4a4a4a; color: #7a7a7a; font-size: 11pt; }}
        QPushButton#cell:hover {{ background: #2f5560; border-color: {IC_ACCENT}; color: #ffffff; }}
        QPushButton#cell:pressed {{ background: {IC_ACCENT}; }}
        QPushButton#quick {{ padding: 4px 10px; border-radius: 3px; background: #262626; border: 1px solid #4a4a4a;
                             color: #c8c8c8; font-size: 8.5pt; text-align: left; }}
        QPushButton#quick:hover {{ background: #2f5560; border-color: {IC_ACCENT}; color: #ffffff; }}
    """

    def __init__(self, parent=None):
        super().__init__(G_MAGIC, "Magic Tools",
                         "Rigging helpers — Dummies to Points without breaking anything, helper boxes that wrap "
                         "objects, pivots, match, bake, freeze, realign a track, drop to surface, camera cull.", parent)
        self.setStyleSheet(self.styleSheet() + self.EXTRA)
        path = PATH_MAGICTOOLS
        rt.execute("global STM_MT_NoDialog = true")
        try:
            rt.fileIn(path)
        finally:
            rt.execute("STM_MT_NoDialog = false")      # run on its own, the script opens its dialog again
        cfg = {}
        try:
            with open(self.CFG, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            pass

        # tabs
        tabs = QtWidgets.QHBoxLayout(); tabs.setSpacing(0)
        self.tab_grp = QtWidgets.QButtonGroup(self)
        for i, (t, _) in enumerate(self.PAGES):
            b = QtWidgets.QPushButton(t); b.setObjectName("tab"); b.setCheckable(True); b.setAutoDefault(False)
            self.tab_grp.addButton(b, i); tabs.addWidget(b)
        tabs.addStretch()
        self.body.addLayout(tabs)
        self.page_desc = self.label("", "tool_sub"); self.page_desc.setWordWrap(True)
        self.body.addWidget(self.page_desc)
        holder = QtWidgets.QWidget(); holder.setObjectName("page")
        self.stack = QtWidgets.QStackedLayout(holder); self.stack.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(holder, 1)

        # ── 1 · Dummy ⇄ Point ─────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Selection")
        self.conv_lbl = self.label("", "value_big"); c.addWidget(self.conv_lbl)
        c = self._card(v, "Convert")
        self.seg_conv = self._segment(c, ["Dummy → Point", "Point → Dummy"], int(cfg.get("conv", 1)))
        c.addWidget(self._hint("Only the object changes: name, layer, colour, links and children, keys, constraints, "
                               "wires, modifiers and custom attributes stay — and so does everything that points to it. "
                               "The box keeps its sides: a Point gets them through its object scale (like Affect Object Only), "
                               "the transform isn't scaled. Instances convert together."))
        self.c_look = self._card(v, "Point display")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(14)
        self.chk_look = {}
        for key, text, default in (("box", "Box", True), ("cross", "Cross", False),
                                   ("axis", "Axis tripod", False), ("center", "Center marker", False)):
            cb = QtWidgets.QCheckBox(text); cb.setChecked(bool(cfg.get("look_" + key, default)))
            self.chk_look[key] = cb; row.addWidget(cb)
        row.addStretch(); self.c_look.addLayout(row)
        v.addStretch()

        # ── 2 · Fit Box ──────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Helper")
        self.seg_pick = self._segment(c, ["Select the helper, pick the object", "Select the objects, pick the helper"],
                                      int(cfg.get("pickmode", 1)))
        row = QtWidgets.QHBoxLayout()
        self.fit_lbl = self.label("", "value_big"); row.addWidget(self.fit_lbl); row.addStretch()
        self.fit_sub = self.label("", "value"); row.addWidget(self.fit_sub)
        c.addLayout(row)
        c = self._card(v, "Fit")
        self.seg_fit = self._segment(c, ["Centered on object", "Around pivot"], int(cfg.get("fit2", 1)))
        self.fit_hint = self._hint(""); c.addWidget(self.fit_hint)
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.sp_pad = QtWidgets.QDoubleSpinBox(); self.sp_pad.setRange(0, 500); self.sp_pad.setDecimals(1)
        self.sp_pad.setSuffix(" %"); self.sp_pad.setSingleStep(1); self.sp_pad.setMinimumWidth(90)
        self.sp_pad.setValue(float(cfg.get("pad", 5.0)))
        self.sp_pad.setToolTip("Extra room around the object")
        grid.addWidget(self.label("Padding", "field_lbl"), 0, 0); grid.addWidget(self.sp_pad, 0, 1)
        grid.setColumnStretch(2, 1)
        c.addLayout(grid)
        self.chk_kids = QtWidgets.QCheckBox("Include the object's children")
        self.chk_kids.setToolTip("A wheel with its hub, bolts and tyre linked under it is wrapped whole")
        self.chk_kids.setChecked(bool(cfg.get("kids", True)))
        self.chk_movepiv = QtWidgets.QCheckBox("Move the pivot to the object's center too")
        self.chk_movepiv.setToolTip("Centered on object: the helper's pivot goes to the center of the box "
                                    "(Affect Pivot Only — its children and the box don't move)")
        self.chk_movepiv.setChecked(bool(cfg.get("movepiv", False)))
        c.addWidget(self.chk_movepiv)
        self.chk_box = QtWidgets.QCheckBox("Turn on Box display (Points)")
        self.chk_box.setChecked(bool(cfg.get("box", True)))
        c.addWidget(self.chk_kids); c.addWidget(self.chk_box)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.btn_fitsel = self.flat_button("Fit to selection", self._fit_selection,
                                           "No picking: the first Point / Dummy of the selection wraps the rest of the selection")
        row.addWidget(self.btn_fitsel); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("Select a Point or Dummy, click Pick object… and click the object in the viewport — or select "
                               "everything to wrap, click Pick helper… and click the Point / Dummy (right-click or Esc cancels). Dummies stretch their box; Points stretch theirs through the object scale."))
        v.addStretch()

        # ── 3 · Pivot ────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Objects")
        self.piv_lbl = self.label("", "value_big"); c.addWidget(self.piv_lbl)
        c = self._card(v, "Bounding box")
        self.seg_space = self._segment(c, ["World box", "Local box"], int(cfg.get("space", 1)))
        self.seg_whole = self._segment(c, ["Each object", "Whole selection"], int(cfg.get("whole", 1)))
        c = self._card(v, "Place pivot")
        place = QtWidgets.QHBoxLayout(); place.setSpacing(18)
        # Z (bottom / middle / top) + XY grid seen from the top: click a cell to set the pivot
        zcol = QtWidgets.QVBoxLayout(); zcol.setSpacing(0)
        zcol.addWidget(self.label("HEIGHT (Z)", "caption"))
        self.seg_z = QtWidgets.QButtonGroup(self)
        for i, t in ((2, "Top"), (1, "Middle"), (0, "Bottom")):
            b = QtWidgets.QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False)
            b.setMinimumWidth(78); self.seg_z.addButton(b, i); zcol.addWidget(b)
        (self.seg_z.button(int(cfg.get("z", 0))) or self.seg_z.button(0)).setChecked(True)
        zcol.addStretch()
        place.addLayout(zcol)
        gcol = QtWidgets.QVBoxLayout(); gcol.setSpacing(4)
        gcol.addWidget(self.label("X · Y  (TOP VIEW)", "caption"))
        g = QtWidgets.QGridLayout(); g.setSpacing(4)
        self.cells = {}
        for r, iy in enumerate((2, 1, 0)):              # top row = back (Y max)
            for col, ix in enumerate((0, 1, 2)):
                b = QtWidgets.QPushButton("●" if (ix, iy) == (1, 1) else "·"); b.setObjectName("cell"); b.setAutoDefault(False)
                b.setToolTip(f"X {self.AXIS[ix]} · Y {self.AXIS[iy]}")
                b.clicked.connect(lambda c_=False, x=ix, y=iy: self._pivot(x, y, self.seg_z.checkedId()))
                g.addWidget(b, r, col); self.cells[(ix, iy)] = b
        gcol.addLayout(g); gcol.addStretch()
        place.addLayout(gcol)
        qcol = QtWidgets.QVBoxLayout(); qcol.setSpacing(6)
        qcol.addWidget(self.label("QUICK", "caption"))
        for text, tip, args in (("Center", "Center of the box", (1, 1, 1)),
                                ("Bottom center", "Lowest point, centered — to sit it on the floor", (1, 1, 0)),
                                ("Top center", "Highest point, centered", (1, 1, 2))):
            b = QtWidgets.QPushButton(text); b.setObjectName("quick"); b.setAutoDefault(False); b.setToolTip(tip)
            b.clicked.connect(lambda c_=False, a=args: self._pivot(*a)); qcol.addWidget(b)
        b = QtWidgets.QPushButton("World 0,0,0"); b.setObjectName("quick"); b.setAutoDefault(False)
        b.setToolTip("Pivot at the world origin"); b.clicked.connect(self._pivot_origin); qcol.addWidget(b)
        qcol.addStretch()
        place.addLayout(qcol)
        place.addStretch()
        c.addLayout(place)
        c = self._card(v, "Orientation & more")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        row.addWidget(self.flat_button("Align to world", lambda: self._pivot_rot("world"),
                                       "Pivot axes to the world axes — the object doesn't move"))
        row.addWidget(self.flat_button("Reset pivot", lambda: self._pivot_rot("reset"),
                                       "Hierarchy › Reset Pivot: back to the object's own axes"))
        row.addWidget(self.flat_button("To picked object…", self._pivot_pick,
                                       "Pivot onto the pivot of an object you click in the viewport"))
        row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("Only the pivot moves (Affect Pivot Only): the object, its children and its keys stay where they are."))
        v.addStretch()

        # ── 4 · Match ────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Selection")
        self.match_lbl = self.label("", "value_big"); c.addWidget(self.match_lbl)
        c = self._card(v, "Match transform  ·  Maya")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(14)
        self.chk_mt = {}
        for key, text, default in (("pos", "Position", True), ("rot", "Rotation", True), ("scale", "Scale", False)):
            cb = QtWidgets.QCheckBox(text); cb.setChecked(bool(cfg.get("mt_" + key, default)))
            self.chk_mt[key] = cb; row.addWidget(cb)
        row.addStretch(); c.addLayout(row)
        self.chk_mt_anim = QtWidgets.QCheckBox("Every frame (keys over the Bake range)")
        self.chk_mt_anim.setToolTip("Follows the target's animation: a key on every step of the range set in the Bake tab")
        self.chk_mt_anim.setChecked(bool(cfg.get("mt_anim", False)))
        c.addWidget(self.chk_mt_anim)
        row = QtWidgets.QHBoxLayout()
        self.btn_mt = self.main_button("Match transform…", self._match_transform); row.addWidget(self.btn_mt); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("The selection takes the picked object's position / rotation / scale (world)."))
        c = self._card(v, "Match size  ·  Houdini")
        self.seg_ms_scale = self._segment(c, ["Uniform", "Stretch", "Move only"], int(cfg.get("ms_scale", 1)))
        self.seg_ms_align = self._segment(c, ["Centered", "Sit on the bottom"], int(cfg.get("ms_align", 1)))
        row = QtWidgets.QHBoxLayout()
        self.btn_ms = self.main_button("Match size…", self._match_size); row.addWidget(self.btn_ms); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("Scales and moves the selection (children included) into the picked object's world box. "
                               "Uniform fits inside; Stretch matches each world axis (best on unrotated objects)."))
        v.addStretch()

        # ── 5 · Bake ─────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Selection")
        self.bake_lbl = self.label("", "value_big"); c.addWidget(self.bake_lbl)
        c = self._card(v, "Range")
        self.seg_range = self._segment(c, ["Scene range", "Custom"], int(cfg.get("range", 1)))
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.sp_start = QtWidgets.QSpinBox(); self.sp_end = QtWidgets.QSpinBox(); self.sp_step = QtWidgets.QSpinBox()
        for sp, val in ((self.sp_start, cfg.get("start", 0)), (self.sp_end, cfg.get("end", 100)), (self.sp_step, cfg.get("step", 1))):
            sp.setRange(-100000, 100000); sp.setMinimumWidth(80); sp.setValue(int(val))
        self.sp_step.setRange(1, 1000); self.sp_step.setSuffix(" fr")
        grid.addWidget(self.label("Start", "field_lbl"), 0, 0); grid.addWidget(self.sp_start, 0, 1)
        grid.addWidget(self.label("End", "field_lbl"), 0, 2); grid.addWidget(self.sp_end, 0, 3)
        grid.addWidget(self.label("Every", "field_lbl"), 1, 0); grid.addWidget(self.sp_step, 1, 1)
        grid.setColumnStretch(4, 1)
        c.addLayout(grid)
        c = self._card(v, "Bake to world  ·  Maya Bake Simulation")
        self.chk_unlink = QtWidgets.QCheckBox("Unlink to world (off: keep the parent, bake in its space)")
        self.chk_unlink.setChecked(bool(cfg.get("unlink", True)))
        c.addWidget(self.chk_unlink)
        c.addWidget(self._hint("Keys the motion the object really has (links, constraints, wires, expressions) on every step, "
                               "then replaces its controller with a plain one with those keys. Euler flips are unwrapped. "
                               "Its children keep following it."))
        v.addStretch()

        # ── 6 · Rig ──────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Helper at selection  ·  Houdini Extract Centroid")
        self.seg_h_kind = self._segment(c, ["Point", "Dummy"], int(cfg.get("h_kind", 1)))
        self.seg_h_orient = self._segment(c, ["World", "Object", "Normal"], int(cfg.get("h_orient", 3)))
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.sp_hsize = QtWidgets.QDoubleSpinBox(); self.sp_hsize.setRange(0.01, 100000); self.sp_hsize.setDecimals(2)
        self.sp_hsize.setValue(float(cfg.get("h_size", 10.0))); self.sp_hsize.setMinimumWidth(90)
        row.addWidget(self.label("Size", "field_lbl")); row.addWidget(self.sp_hsize)
        row.addStretch()
        c.addLayout(row)
        link = cfg.get("h_link", 1)
        self.seg_hlink = self._segment(c, ["No link", "Link helper to object", "Link object to helper"],
                                       int(link) if not isinstance(link, bool) else (2 if link else 1))
        tips = ("The helper stays free", "The helper becomes a child of the object — it follows it",
                "The selected objects become children of the helper — it drives them")
        for b, t in zip(self.seg_hlink.buttons(), tips): b.setToolTip(t)
        row = QtWidgets.QHBoxLayout()
        self.btn_helper = self.main_button("Create helper", self._helper_at); row.addWidget(self.btn_helper); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("At the center of the selected vertices / edges / faces of an Editable Poly or Mesh "
                               "(Normal = their average normal), or of the selected objects' box."))
        c = self._card(v, "Freeze transform  ·  Maya")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.btn_freeze = self.flat_button("Freeze transform", self._freeze,
                                           "Position / rotation lists: the current pose becomes the zero (animated objects are skipped)")
        self.btn_zero = self.flat_button("Back to frozen pose", self._to_zero,
                                         "Puts the active (zero) entry back to 0 — with Auto Key on it keys it")
        row.addWidget(self.btn_freeze); row.addWidget(self.btn_zero); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("Like the quad menu's Freeze Transform / Transform To Zero: rig controls read 0,0,0 "
                               "in their rest pose and go back to it in one click."))
        v.addStretch()

        # ── 7 · Track ────────────────────────────────────────────────────────
        def camera_row(card, title, tip, slot):
            row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
            t = self.label(title, "field_lbl"); t.setMinimumWidth(80); row.addWidget(t)
            l = self.label("—", "value_big"); row.addWidget(l, 1)
            b = QtWidgets.QPushButton("Use selected"); b.setAutoDefault(False); b.setToolTip(tip); b.clicked.connect(slot)
            row.addWidget(b); card.addLayout(row)
            return l
        self._cam_old = self._cam_new = self._cam_cull = 0           # node handles
        v = self._page()
        c = self._card(v, "Cameras")
        self.lbl_old = camera_row(c, "Old track", "Select the camera that is already lined up", lambda: self._use_camera("old"))
        self.lbl_new = camera_row(c, "New track", "Select the camera of the new track", lambda: self._use_camera("new"))
        c = self._card(v, "Match")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.sp_tframe = QtWidgets.QSpinBox(); self.sp_tframe.setRange(-100000, 100000); self.sp_tframe.setMinimumWidth(80)
        row.addWidget(self.label("At frame", "field_lbl")); row.addWidget(self.sp_tframe)
        row.addWidget(self.flat_button("Current frame", lambda: self.sp_tframe.setValue(self._now())))
        row.addStretch(); c.addLayout(row)
        self.chk_tscale = QtWidgets.QCheckBox("Match the scale too (from how far each camera travels in the scene range)")
        self.chk_tscale.setToolTip("For tracks solved again with another scale. Needs a camera that really travels")
        c.addWidget(self.chk_tscale)
        c.addWidget(self._hint("Moves the null the new camera hangs from (its top parent; one is created at 0,0,0 if it has none). "
                               "The new camera keeps its keys and nothing else in the scene moves. Bake Alembic cameras first."))
        v.addStretch()

        # ── 8 · Drop ─────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Ground")
        row = QtWidgets.QHBoxLayout()
        self.lbl_ground = self.label("—", "value_big"); row.addWidget(self.lbl_ground, 1)
        b = QtWidgets.QPushButton("Set ground"); b.setAutoDefault(False)
        b.setToolTip("The selected meshes are the ground (one or several)"); b.clicked.connect(self._set_ground)
        row.addWidget(b); c.addLayout(row)
        self.seg_dfrom = self._segment(c, ["Highest surface", "Surface under each object"], int(cfg.get("d_from", 1)))
        c = self._card(v, "Objects")
        self.lbl_drop = self.label("", "value_big"); c.addWidget(self.lbl_drop)
        self.seg_drest = self._segment(c, ["Lowest point", "Pivot"], int(cfg.get("d_rest", 1)))
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.sp_drop = {}
        for i, (key, text, hi, suffix, val, tip) in enumerate((
                ("follow", "Follow slope", 100, " %", 0, "0 stays upright, 100 stands square to the surface"),
                ("spin", "Random spin", 180, " °", 0, "Turns each object up to ± this angle"),
                ("vary", "Random size", 90, " %", 0, "Scales each object up to ± this much. Every run varies it again"),
                ("sink", "Sink", 100000, "", 0, "Scene units into the ground; negative floats"))):
            sp = QtWidgets.QDoubleSpinBox(); sp.setDecimals(1); sp.setRange(-hi if key == "sink" else 0, hi)
            sp.setSuffix(suffix); sp.setValue(float(cfg.get("d_" + key, val))); sp.setMinimumWidth(90); sp.setToolTip(tip)
            grid.addWidget(self.label(text, "field_lbl"), i // 2, (i % 2) * 2); grid.addWidget(sp, i // 2, (i % 2) * 2 + 1)
            self.sp_drop[key] = sp
        grid.setColumnStretch(4, 1); c.addLayout(grid)
        c.addWidget(self._hint("Straight down in world Z; linked children go along. With thousands of polygons in the ground "
                               "it takes a while: a low version works the same."))
        v.addStretch()

        # ── 9 · Cull ─────────────────────────────────────────────────────────
        v = self._page()
        c = self._card(v, "Camera")
        self.lbl_cull = camera_row(c, "Camera", "Select the shot camera", lambda: self._use_camera("cull"))
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.sp_cmargin = QtWidgets.QDoubleSpinBox(); self.sp_cmargin.setRange(0, 500); self.sp_cmargin.setDecimals(0)
        self.sp_cmargin.setSuffix(" %"); self.sp_cmargin.setValue(float(cfg.get("c_margin", 15))); self.sp_cmargin.setMinimumWidth(80)
        self.sp_cmargin.setToolTip("Extra room around the frame: overscan, motion blur, near shadows")
        self.sp_cstep = QtWidgets.QSpinBox(); self.sp_cstep.setRange(1, 1000); self.sp_cstep.setSuffix(" fr")
        self.sp_cstep.setValue(int(cfg.get("c_step", 5))); self.sp_cstep.setMinimumWidth(80)
        row.addWidget(self.label("Margin", "field_lbl")); row.addWidget(self.sp_cmargin); row.addSpacing(10)
        row.addWidget(self.label("Check every", "field_lbl")); row.addWidget(self.sp_cstep); row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("Uses the range of the Bake tab. Checks each object's box, so nothing in frame is left out."))
        c = self._card(v, "Outside the frame")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        for t, slot in (("Select", self._cull_select), ("Hide", self._cull_hide), ("Show hidden", self._cull_show)):
            b = QtWidgets.QPushButton(t); b.setAutoDefault(False); b.clicked.connect(slot); row.addWidget(b)
        row.addStretch(); c.addLayout(row)
        c.addWidget(self._hint("What is out of frame can still cast shadows, show in reflections or bounce light: check a frame "
                               "before you render with it hidden. Caches that move inside their mesh (dust, simulations) are "
                               "judged by their shape at the current frame. Show hidden brings back everything hidden here, "
                               "also after reopening the scene."))
        v.addStretch()

        # footer
        self.info = self.label("", "result"); self.info.setWordWrap(True)
        self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.btn_main = self.main_button("", self._main); self.btn_main.setMinimumWidth(120)
        self.foot.addWidget(self.btn_main)

        for b in self.tab_grp.buttons(): b.toggled.connect(lambda on: on and self._tab_changed())
        for b in self.seg_conv.buttons(): b.toggled.connect(self._refresh)
        for b in self.seg_fit.buttons(): b.toggled.connect(self._fit_mode)
        for b in self.seg_pick.buttons(): b.toggled.connect(lambda on: on and self._tab_changed())
        for b in self.seg_range.buttons(): b.toggled.connect(self._range_mode)
        self._range_mode()
        page = int(cfg.get("page", 0))
        (self.tab_grp.button(page) or self.tab_grp.button(0)).setChecked(True)
        self._tab_changed()
        self._fit_mode()
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh); self._timer.start(500)
        self._refresh()
        self.resize(500, self.sizeHint().height())

    # ── layout helpers ──
    def _page(self):
        w = QtWidgets.QWidget(); w.setObjectName("page")
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(0, 4, 0, 0); v.setSpacing(10)
        self.stack.addWidget(w)
        return v

    def _card(self, layout, title):
        f = QtWidgets.QFrame(); f.setObjectName("card")
        v = QtWidgets.QVBoxLayout(f); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(8)
        cap = QtWidgets.QLabel(title.upper()); cap.setObjectName("caption"); v.addWidget(cap)
        layout.addWidget(f)
        return v

    def _hint(self, text):
        l = self.label(text, "hint"); l.setWordWrap(True)
        return l

    _segment = SuperAttachDialog._segment

    # ── state ──
    def _tab_changed(self, *a):
        i = max(0, self.tab_grp.checkedId())
        self.stack.setCurrentIndex(i)
        self.page_desc.setText(self.DESCS[i])
        main = self.PAGES[i][1]
        if i == 1 and self.seg_pick.checkedId() == 2:
            main = "Pick helper…"
        self.btn_main.setVisible(bool(main))
        if main: self.btn_main.setText(main)
        self.info.setText("")
        self._refresh()

    def _fit_mode(self, *a):
        self.fit_hint.setText(
            "The box sits on the object's center by moving only the object offset — the transform, its keys "
            "and the children don't move."
            if self.seg_fit.checkedId() == 1 else
            "The pivot and the transform don't move: the box stays centered on the pivot and grows until it covers "
            "the object (bigger than the object if the pivot isn't at its center).")
        self.chk_movepiv.setEnabled(self.seg_fit.checkedId() == 1)

    def _range_mode(self, *a):
        custom = self.seg_range.checkedId() == 2
        self.sp_start.setEnabled(custom); self.sp_end.setEnabled(custom)

    def _counts(self):
        try:
            d, p, x = (int(n) for n in rt.STM_MT_counts())
        except Exception:
            d = p = x = 0
        return d, p, x

    def _refresh(self, *a):
        d, p, x = self._counts()
        page = self.stack.currentIndex()
        if page == 0:
            to_point = self.seg_conv.checkedId() == 1
            n = d if to_point else p
            kind = "Dumm" + ("y" if n == 1 else "ies") if to_point else "Point" + ("" if n == 1 else "s")
            self.conv_lbl.setText(f"{n} {kind} to convert" if n else
                                  ("Select Dummies" if to_point else "Select Points"))
            self.c_look.parentWidget().setEnabled(to_point)
            self.btn_main.setEnabled(n > 0)
        elif page == 1:
            try:
                name = str(rt.STM_MT_helperName())
            except Exception:
                name = ""
            if self.seg_pick.checkedId() == 2:
                n = d + p + x
                self.fit_lbl.setText(f"{n} object{'s' if n != 1 else ''} to wrap" if n else "Select the objects to wrap")
                self.fit_sub.setText("then pick the helper" if n else "")
                self.btn_main.setEnabled(n > 0)
                self.btn_fitsel.setEnabled(False)
            else:
                self.fit_lbl.setText(name or "Select a Point or Dummy")
                others = d + p + x - (1 if name else 0)
                self.fit_sub.setText(f"+ {others} selected" if name and others else "")
                self.btn_main.setEnabled(bool(name))
                self.btn_fitsel.setEnabled(bool(name) and others > 0)
        else:
            n = d + p + x
            txt = f"{n} object{'s' if n != 1 else ''}" if n else "Select the objects"
            if page == 2:
                self.piv_lbl.setText(txt)
                for b in self.cells.values(): b.setEnabled(n > 0)
            elif page == 3:
                self.match_lbl.setText(txt)
                self.btn_mt.setEnabled(n > 0); self.btn_ms.setEnabled(n > 0)
            elif page == 4:
                self.bake_lbl.setText(txt)
                self.btn_main.setEnabled(n > 0)
            elif page == 6:
                for l, h in ((self.lbl_old, self._cam_old), (self.lbl_new, self._cam_new)):
                    l.setText(self._name_of(h) or "—")
                self.btn_main.setEnabled(bool(self._name_of(self._cam_old) and self._name_of(self._cam_new)))
            elif page == 7:
                ground = self._text(rt.STM_MT_groundName)
                self.lbl_ground.setText(ground or "Select the ground and press Set ground")
                self.lbl_drop.setText(txt)
                self.btn_main.setEnabled(bool(ground) and n > 0)
            elif page == 8:
                self.lbl_cull.setText(self._name_of(self._cam_cull) or "—")
                self.btn_main.setEnabled(bool(self._name_of(self._cam_cull)))
            else:
                self.btn_helper.setEnabled(n > 0)
                self.btn_freeze.setEnabled(n > 0); self.btn_zero.setEnabled(n > 0)

    def _save_cfg(self):
        try:
            os.makedirs(PIPE_DIR, exist_ok=True)
            cfg = {"page": self.tab_grp.checkedId(), "conv": self.seg_conv.checkedId(), "fit2": self.seg_fit.checkedId(),
                   "movepiv": self.chk_movepiv.isChecked(), "pickmode": self.seg_pick.checkedId(),
                   "pad": self.sp_pad.value(), "kids": self.chk_kids.isChecked(), "box": self.chk_box.isChecked(),
                   "space": self.seg_space.checkedId(), "whole": self.seg_whole.checkedId(), "z": self.seg_z.checkedId(),
                   "mt_anim": self.chk_mt_anim.isChecked(), "ms_scale": self.seg_ms_scale.checkedId(),
                   "ms_align": self.seg_ms_align.checkedId(), "range": self.seg_range.checkedId(),
                   "start": self.sp_start.value(), "end": self.sp_end.value(), "step": self.sp_step.value(),
                   "unlink": self.chk_unlink.isChecked(), "h_kind": self.seg_h_kind.checkedId(),
                   "h_orient": self.seg_h_orient.checkedId(), "h_size": self.sp_hsize.value(),
                   "h_link": self.seg_hlink.checkedId(), "d_from": self.seg_dfrom.checkedId(),
                   "d_rest": self.seg_drest.checkedId(), "c_margin": self.sp_cmargin.value(), "c_step": self.sp_cstep.value()}
            cfg.update({"d_" + k: sp.value() for k, sp in self.sp_drop.items()})
            cfg.update({"mt_" + k: cb.isChecked() for k, cb in self.chk_mt.items()})
            cfg.update({"look_" + k: cb.isChecked() for k, cb in self.chk_look.items()})
            with open(self.CFG, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
        except Exception:
            pass

    def closeEvent(self, e):
        self._save_cfg()
        super().closeEvent(e)

    def _done(self, msg, label):
        msg = str(msg)
        self.info.setText(msg)
        rt.redrawViews()
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            ok = not msg.startswith(("Error", "Cancelled", "Select", "Nothing", "Couldn't", "Turn on"))
            tb._set_status(label if ok else msg[:22], "#70aa70" if ok else "#d4a017", msg)
        self._refresh()

    def _call(self, label, fn, *args, undo=True):
        self._save_cfg()
        try:
            if undo:
                with pymxs.undo(True, f"Magic Tools · {label}"):
                    msg = fn(*args)
            else:
                msg = fn(*args)                           # picks open their own undo once something is clicked
        except Exception as e:
            msg = f"Error: {e}"
        self._done(msg, label)
        return str(msg)

    # ── actions ──
    def _main(self):
        page = self.stack.currentIndex()
        if page == 0:
            self._convert()
        elif page == 1:
            self._fit_pick()
        elif page == 4:
            self._bake()
        elif page == 6:
            self._realign()
        elif page == 7:
            self._drop()
        elif page == 8:
            self._cull_find()

    def _convert(self):
        lk = self.chk_look
        to_point = self.seg_conv.checkedId() == 1
        return self._call("Dummy → Point" if to_point else "Point → Dummy", rt.STM_MT_convert,
                          rt.Name("toPoint" if to_point else "toDummy"), lk["box"].isChecked(),
                          lk["cross"].isChecked(), lk["axis"].isChecked(), lk["center"].isChecked())

    def _fit_args(self):
        centered = self.seg_fit.checkedId() == 1
        return (centered, self.sp_pad.value(), self.chk_kids.isChecked(), self.chk_box.isChecked(),
                centered and self.chk_movepiv.isChecked())

    def _fit_pick(self):
        fn = rt.STM_MT_pickHelperFit if self.seg_pick.checkedId() == 2 else rt.STM_MT_pickFit
        return self._call("Fit Box", fn, *self._fit_args(), undo=False)

    def _fit_selection(self):
        return self._call("Fit Box", rt.STM_MT_fitSelection, *self._fit_args())

    def _pivot(self, ix, iy, iz):
        return self._call("Pivot", rt.STM_MT_pivotSel, ix, iy, iz,
                          self.seg_space.checkedId() == 2, self.seg_whole.checkedId() == 2)

    def _pivot_origin(self):
        return self._call("Pivot", rt.STM_MT_pivotOrigin)

    def _pivot_rot(self, mode):
        return self._call("Pivot", rt.STM_MT_pivotRot, rt.Name(mode))

    def _pivot_pick(self):
        return self._call("Pivot", rt.STM_MT_pivotPick, undo=False)

    def _range(self):
        return (self.seg_range.checkedId() == 1, self.sp_start.value(), self.sp_end.value(), self.sp_step.value())

    def _match_transform(self):
        m = self.chk_mt
        return self._call("Match Transform", rt.STM_MT_matchTransform, m["pos"].isChecked(), m["rot"].isChecked(),
                          m["scale"].isChecked(), self.chk_mt_anim.isChecked(), *self._range(), undo=False)

    def _match_size(self):
        return self._call("Match Size", rt.STM_MT_matchSize, self.seg_ms_scale.checkedId(),
                          self.seg_ms_align.checkedId(), undo=False)

    def _bake(self):
        return self._call("Bake to World", rt.STM_MT_bake, *self._range(), self.chk_unlink.isChecked(), undo=False)

    def _helper_at(self):
        return self._call("Helper", rt.STM_MT_helperAt, self.seg_h_kind.checkedId(), self.seg_h_orient.checkedId(),
                          self.sp_hsize.value(), self.seg_hlink.checkedId(), undo=False)

    def _freeze(self):
        return self._call("Freeze", rt.STM_MT_freeze)

    def _to_zero(self):
        return self._call("Frozen pose", rt.STM_MT_toZero)

    # ── Track · Drop · Cull ──
    @staticmethod
    def _text(fn, *args):
        try:
            return str(fn(*args) or "")
        except Exception:
            return ""

    def _name_of(self, handle):
        return self._text(rt.STM_MT_nameOf, handle) if handle else ""

    @staticmethod
    def _now():
        try:
            return int(round(float(rt.sliderTime.frame)))
        except Exception:
            return 0

    @staticmethod
    def _scene_range():
        return int(round(float(rt.animationRange.start.frame))), int(round(float(rt.animationRange.end.frame)))

    def _use_camera(self, which):
        try:
            h = int(rt.STM_MT_selCamera())
        except Exception:
            h = 0
        if not h:
            self._done("Select a camera first", "Camera"); return
        setattr(self, "_cam_" + which, h)
        if which == "new":
            self.sp_tframe.setValue(self._now())
        self.info.setText("")
        self._refresh()

    def _realign(self):
        return self._call("Realign track", rt.STM_MT_realign, self._cam_old, self._cam_new, self.sp_tframe.value(),
                          self.chk_tscale.isChecked(), *self._scene_range())

    def _set_ground(self):
        rt.STM_MT_setGround()
        self._refresh()

    def _drop(self):
        d = {k: sp.value() for k, sp in self.sp_drop.items()}
        return self._call("Drop to surface", rt.STM_MT_drop, self.seg_dfrom.checkedId() == 1, self.seg_drest.checkedId() == 1,
                          d["follow"], d["spin"], d["vary"], d["sink"])

    def _cull_find(self):
        scene, a, b, _ = self._range()
        return self._call("Camera cull", rt.STM_MT_cullFind, self._cam_cull, scene, a, b, self.sp_cstep.value(),
                          self.sp_cmargin.value(), undo=False)

    def _cull_select(self):
        return self._call("Camera cull", rt.STM_MT_cullSelect)

    def _in_pass(self):
        """The render pass that is on ('' in Base). It hides objects too: hiding or showing there would mix with its rules."""
        try:
            return str(_passes_module().active() or "")
        except Exception:
            return ""

    def _cull_hide(self):
        if self._in_pass():
            return self._done(f"Couldn't hide: the render pass {self._in_pass()} is on, go back to Base first", "Camera cull")
        return self._call("Camera cull", rt.STM_MT_cullHide)

    def _cull_show(self):
        if self._in_pass():
            return self._done(f"Couldn't show: the render pass {self._in_pass()} is on, go back to Base first", "Camera cull")
        return self._call("Camera cull", rt.STM_MT_cullShow)
