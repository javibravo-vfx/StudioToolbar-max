"""
Lookdev Rig · Shading tab (tools/lookdev/studio_lookdev_max/shading_tab.py) offline, on the fake runtime of
test_shading.py: new asset from the selection, publish (project / sequence), Shot mode with overrides, a piece
published from a shot, Update à la carte, move scope.

    QT_QPA_PLATFORM=offscreen python dev/test_shading_ui.py <shared folder> [out prefix]
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "test_shading.py")
PREFIX = sys.argv[2] if len(sys.argv) > 2 else os.path.join(tempfile.gettempdir(), "shading_")
g = {"__file__": SRC, "__name__": "fake"}
exec(open(SRC).read().split("# ── 1 · asset from the selection")[0], g)
rt, R, S, check, fails, car, Node, VRayMtl = (g[k] for k in ("rt", "R", "S", "check", "fails", "car", "Node", "VRayMtl"))
tmp = g["tmp"]
rt.selection = []
rt.redrawViews = lambda: None
rt.maxFilePath = ""

from PySide6 import QtCore, QtWidgets  # noqa: E402
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools", "lookdev"))
from studio_lookdev_max import shading_tab as T  # noqa: E402
from studio_lookdev_max import ui as U  # noqa: E402

PROJ = os.path.join(tmp, "VFX-ERSO")
SHOTS = ["ERSO_5027_0000_WAN", "ERSO_5027_0200_WAN", "ERSO_5027_0300_WAN"]


def ctx_for(shot, seq="107"):
    sh_dir = lambda s: os.path.join(PROJ, seq, s, "3D", "5_shaders")
    return dict(project="VFX-ERSO", seq=seq, shot=shot, task="5_shaders", shots=SHOTS, project_dir=PROJ,
                project_root=R.project_root(PROJ), seq_master="ERSO_5027_0000_WAN",
                seq_root=R.sequence_root(os.path.join(sh_dir("ERSO_5027_0000_WAN"), "3_publish")),
                seq_root_of=lambda s: R.sequence_root(os.path.join(sh_dir(s), "3_publish")),
                projects=os.path.join(sh_dir(shot), "1_projects"))


CTX = {"shot": "ERSO_5027_0200_WAN"}
T.ShadingTab._context = lambda self: ctx_for(CTX["shot"])


def open_tab(shot):
    CTX["shot"] = shot
    host = QtWidgets.QDialog(); host.setStyleSheet(U.STYLE); host.resize(900, 640)
    lay = QtWidgets.QVBoxLayout(host); lay.setContentsMargins(0, 0, 0, 0)
    t = T.ShadingTab(host); lay.addWidget(t)
    t._test_yes, t._test_note, t._test_update_skip = True, "", []
    t.refresh()
    host.show(); app.processEvents()
    t._host = host
    return t


def statuses(t, which="materials"):
    return {r["name"]: r["status"] for r in t.d[which]}


# ── 1 · key shot 0200: new asset from the selection, publish to the project ──
key = car()
rt.objects = key
rt.selection = list(key)
t = open_tab("ERSO_5027_0200_WAN")
check("no asset yet", t._asset() == "" and "New from selection" in t.info_lbl.text())
t._test_name = "Ambulancia 1940"
t._new_asset()
check("asset made: 5 objects, key shot, not published", t._asset() == "Ambulancia_1940" and t.mode == "key"
      and t.scope_lbl.text() == "NOT PUBLISHED" and len(t.d["objects"]) == 5, (t._asset(), t.mode))
check("key shot: everything New", all(r["status"] == "new" for r in t.d["objects"]))
t._test_scope = R.SEQUENCE
check("publish (sequence 107)", t._publish() is True)
check("kept in the sequence's master shot", t.scope == R.SEQUENCE and "SEQUENCE 107" in t.scope_lbl.text()
      and os.path.isfile(R.version_path(ctx_for("x")["seq_root"], "Ambulancia_1940", 1)))
check("key shot: in step after publish", all(r["status"] == "ok" for r in t.d["objects"] + t.d["materials"]), t.d)
t._host.grab().save(PREFIX + "key.png")
# materials: double-click selects its objects; menu: select / Material Editor; viewport → rows
it = t.t_mat.findItems("AMB_wheel_MTL", QtCore.Qt.MatchExactly)[0]
t.t_mat.clearSelection(); it.setSelected(True)
t._select_material_objects()
check("double-click a material: its objects selected", [o.name for o in rt.selection] == ["amb_wheel_FL", "amb_wheel_FR"])
t._test_menu = []; t._menu(t.t_mat, QtCore.QPoint(3, 3))
check("materials menu: select, Material Editor", "Select in the viewport" in t._test_menu and "Open in the Material Editor" in t._test_menu, t._test_menu)
t._test_menu = None
g["EDITED"].clear(); t._edit_materials(["AMB_wheel_MTL"])
check("dropped outside → in the Material Editor", ("slate", "AMB_wheel_MTL") in g["EDITED"], g["EDITED"])
check("materials tree drags", t.t_mat.dragEnabled())
rt.selection = [key[2]]                    # the glass picked in the viewport
t._last_sel = None; t._from_viewport()
sel_o = [i.text(0) for i in t.t_obj.selectedItems()]; sel_m = [i.text(0) for i in t.t_mat.selectedItems()]
check("viewport → rows: the object and its material", sel_o == ["amb_glass"] and sel_m == ["AMB_glass_MTL"], (sel_o, sel_m))
# move to the project (the car comes back in other sequences)
t._move_scope()
check("moved to the project", t.scope == R.PROJECT and t.scope_lbl.text() == "PROJECT")
key[0].material.reflection_glossiness = 0.9
t._refresh_diff()
check("key shot: a change reads Unpublished", t.t_mat.findItems("AMB_body_MTL", QtCore.Qt.MatchExactly)[0].text(1) == "Unpublished")
t._publish()
check("v002", R.latest(R.project_root(PROJ), "Ambulancia_1940")[0] == 2)
t._host.close()

# ── 2 · shot 0300: same car, older values → Shot mode, Sync, overrides ──
shot = car()
for a, b in zip(key, shot):
    b.props = dict(a.props)
shot[0].material.reflection_glossiness = 0.2
rt.objects = shot
t = open_tab("ERSO_5027_0300_WAN")
check("other shot opens in Shot mode, nothing pinned", t.mode == "shot" and t.pinned is None and t.badge.text() == "SHOT")
check("body changed", statuses(t)["AMB_body_MTL"] == "changed", statuses(t))
t._sync()
check("sync: body like the asset, pinned v002", shot[0].material.reflection_glossiness == 0.9 and t.pinned == 2)
shot[0].material.reflection_glossiness = 0.4               # this shot's own
dirt = VRayMtl("AMB_body_dirty_MTL", reflection_glossiness=0.3)
shot[1].material = dirt
t._refresh_diff()
check("shot mode: changes become overrides on their own", statuses(t)["AMB_body_MTL"] == "override" and
      statuses(t, "objects")["amb_door_L"] == "override", (statuses(t), statuses(t, "objects")))
sf = R.load_shot_setup(R.shot_file(ctx_for("ERSO_5027_0300_WAN")["projects"], "Ambulancia_1940"))
check("shot file: overrides with values", sf["values"].get("AMB_body_MTL") == {"reflection_glossiness": 0.4}
      and sf["mode"] == "shot" and sf["based_on"] == 2, sf)
t._sync()
check("sync keeps the overrides", shot[0].material.reflection_glossiness == 0.4 and shot[1].material is dirt)
# the dirty material published to the asset from this shot (piece)
for i in range(t.t_obj.topLevelItemCount()):
    it = t.t_obj.topLevelItem(i); it.setSelected(it.text(0) == "amb_door_L")
t.tabs.setCurrentIndex(1)
t._test_menu = []; t._menu(t.t_obj, QtCore.QPoint(3, 3))
check("objects menu: publish to the asset", any(x.startswith("Publish to the asset (v003)") for x in t._test_menu), t._test_menu)
t._test_menu = None
door_id = next(r["id"] for r in t.d["objects"] if r["name"] == "amb_door_L")
t._publish_piece(objects=[door_id])
r3 = R.load_rig(R.latest(R.project_root(PROJ), "Ambulancia_1940")[1])
check("piece: v003 has the door with the dirty material, body as the asset (0.9)", r3["version"] == 3 and
      next(o for o in r3["objects"] if o["id"] == door_id)["material"] == "AMB_body_dirty_MTL"
      and r3["materials"]["AMB_body_MTL"]["params"]["reflection_glossiness"] == 0.9 and t.pinned == 3)
check("…the body stays this shot's override", statuses(t)["AMB_body_MTL"] == "override", statuses(t))
t._host.grab().save(PREFIX + "shot.png")
t._host.close()

# ── 3 · 0200 back (key shot), new glass value → v004; 0300 updates leaving the glass out ──
rt.objects = key
t = open_tab("ERSO_5027_0200_WAN")
check("0200 is still the key shot", t.mode == "key")
key[2].material.reflection_glossiness = 0.7
t._publish()
t._host.close()
rt.objects = shot
t = open_tab("ERSO_5027_0300_WAN")
check("0300 sees v004 available", t.b_update.isVisibleTo(t) and "v004 available" in t.update_lbl.text(), t.update_lbl.text())
t._test_update_skip = ["m:AMB_glass_MTL"]
t._update()
check("update lists the glass", any(i == "m:AMB_glass_MTL" for i, _, _ in t._update_items), t._update_items)
check("update à la carte: pinned v004, glass left as this shot has it (override)", t.pinned == 4 and
      shot[2].material.reflection_glossiness == 1.0 and statuses(t)["AMB_glass_MTL"] == "override", statuses(t))
t._host.close()

# ── XRef materials: banner, publish blocked, Make materials local ──
xr_scene = car()
for a_, b_ in zip(key, xr_scene):
    b_.props = dict(a_.props)
xr_scene[2].material = g["XRef_Material"](xr_scene[2].material)
rt.objects = xr_scene
t = open_tab("ERSO_5027_0200_WAN")
check("XRef banner shown", t.xref_box.isVisibleTo(t) and "AMB_glass_MTL" in t.xref_lbl.text(), t.xref_lbl.text())
t._host.grab().save(PREFIX + "xref.png")
check("publish blocked with XRef materials", t._publish() is False and "XRef" in getattr(t, "_last_warning", ""))
t._make_local()
check("made local: banner gone, glass a V-Ray material", not t.xref_box.isVisibleTo(t) and xr_scene[2].material.CLASS == "VRayMtl")
t._host.close()
rt.objects = key

# ── 4 · delete the asset ──
rt.objects = key
t = open_tab("ERSO_5027_0200_WAN")
t._delete_asset()
check("deleted: no versions, no tags", R.find_asset("Ambulancia_1940", {"project": R.project_root(PROJ)})[0] is None
      and S.assets_in_scene() == [])
t._host.close()

print("\n%d failures %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
