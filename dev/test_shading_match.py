"""Shading: the materials of an asset on another build of it (XRef Objects, other names), offline.
    QT_QPA_PLATFORM=offscreen PYTHONPATH=<shared>/python python dev/test_shading_match.py [out prefix]"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else None
SHARED = os.environ.get("STUDIO_SHARED") or next(p for p in os.environ["PYTHONPATH"].split(os.pathsep) if "shared" in p).rsplit(os.sep, 1)[0]
sys.argv = [sys.argv[0], SHARED, "/tmp/shading_match_"]
src = open(os.path.join(HERE, "test_shading_ui.py")).read().split("# ── 1 · key shot 0200")[0]
exec(compile(src.replace("t._test_yes, t._test_note, t._test_update_skip = True, \"\", []", "t._test_yes, t._test_note = True, ''"),
             os.path.join(HERE, "test_shading_ui.py"), "exec"))
from PySide6 import QtWidgets  # noqa: E402

import copy  # noqa: E402
LIBS = []


def save(lib, path):                        # the .mat is renamed after it is written: its number travels inside
    LIBS.append(copy.deepcopy(list(lib))); open(path, "w").write(str(len(LIBS) - 1)); return True


rt.saveTempMaterialLibrary = save
rt.loadTempMaterialLibrary = lambda p: g["Array"](copy.deepcopy(LIBS[int(open(p).read())]))
plain = rt.classOf
rt.classOf = lambda v: g["Cls"]("XRefObject") if getattr(v, "xref", False) else plain(v)
seq = "105"

# the ambulance of every shot, published
key = car()
rt.objects = key
S.tag_nodes("AMB", key)
root = R.project_root(PROJ)
S.publish(root, "AMB", scope=R.PROJECT, shot="ERSO_5027_0200_WAN")

# another build, by XRef: two parts keep their name
fbx = VRayMtl("fbx_grey")
new = [Node(n, fbx) for n in ("amb_body", "amb_glass", "AMB_wheel_GEO", "amb_door_03_GEO", "amb_doorHandle_GEO", "FX_PISO")]
for n in new:
    n.xref = True
rt.objects = new
t = open_tab("ERSO_5027_0300_WAN")
t.cb_asset.setCurrentIndex(t.cb_asset.findData("AMB")); app.processEvents()
name = lambda n: n.material.name

# Material Editor: a material that isn't in the scene
g["EDITED"].clear(); t._edit_materials(["AMB_glass_MTL"])
check("opens a published material that isn't in the scene", ("slate", "AMB_glass_MTL") in g["EDITED"], (g["EDITED"], t.sum_lbl.text()))

# apply to the selection, with nothing linked yet
rt.selection = [new[5]]
it = t.t_mat.findItems("AMB_wheel_MTL", QtCore.Qt.MatchExactly)[0]; t.t_mat.clearSelection(); it.setSelected(True)
t._test_menu = []; t._menu(t.t_mat, QtCore.QPoint(3, 3))
check("menu: apply and Material Editor", {"Apply to the 1 selected object", "Open in the Material Editor"} <= set(t._test_menu), t._test_menu)
t._test_menu = None
t._apply_to_selection("AMB_wheel_MTL")
check("applied to an object of another name", name(new[5]) == "AMB_wheel_MTL" and t.pinned == 1, (name(new[5]), t.sum_lbl.text()))
row = next(r for r in t.d["objects"] if r["name"] == "FX_PISO")
item = next(t.t_obj.topLevelItem(i) for i in range(t.t_obj.topLevelItemCount()) if t.t_obj.topLevelItem(i).text(0) == "FX_PISO")
check("it is this shot's, not the asset's", row["status"] == "new" and item.text(1) == "This shot", (row, item.text(1)))
rt.selection = []; t._apply_to_selection("AMB_wheel_MTL")
check("nothing selected: says so", "Select the objects" in t._last_warning, t._last_warning)

# Sync: XRef Objects with the names of the asset
t.t_mat.clearSelection(); t._sync()
check("Sync reaches XRef Objects", (name(new[0]), name(new[1])) == ("AMB_body_MTL", "AMB_glass_MTL"), [name(n) for n in new])
check("and leaves the rest", [name(n) for n in new[2:]] == ["fbx_grey"] * 3 + ["AMB_wheel_MTL"], [name(n) for n in new])

# Match by name on everything
rt.selection = list(new); seen = []


def review(dlg):
    seen.extend((str(n.name), m, sure) for n, m, _w, sure in dlg.plan)
    dlg.show(); app.processEvents()
    if OUT:
        dlg.grab().save(OUT + "match.png")
    handle = next(i for i in dlg._items() if i.text(0) == "amb_doorHandle_GEO")
    handle.setSelected(True); dlg.pick.setCurrentText("AMB_glass_MTL"); dlg._set()


t._test_match = review; t._match()
check("match: only what is left, and sure of the alike", sorted(seen, key=str)[:3] == sorted(seen, key=str) and
      ("AMB_wheel_GEO", "AMB_wheel_MTL", True) in seen and ("amb_door_03_GEO", "AMB_body_MTL", True) in seen
      and any(n == "amb_doorHandle_GEO" and not sure for n, _, sure in seen), seen)
check("match: applied, with the one chosen by hand", [name(n) for n in new] == ["AMB_body_MTL", "AMB_glass_MTL", "AMB_wheel_MTL", "AMB_body_MTL", "AMB_glass_MTL", "AMB_wheel_MTL"], [name(n) for n in new])
check("one material, not copies", new[0].material is new[3].material and new[2].material is new[5].material)

# a scene saved from another shot brings that shot's overrides
again = [Node("amb_body", fbx), Node("amb_glass", fbx), Node("amb_door_L", fbx)]
for n in again:
    n.xref = True
rt.objects = again; rt.selection = []
ids = {o["name"]: o["id"] for o in R.load_rig(R.latest(root, "AMB")[1])["objects"]}
import shutil  # noqa: E402
shutil.rmtree(os.path.dirname(t._shot_path()), ignore_errors=True)
rt.fileProperties.d.clear()
S.set_overrides("AMB", {"assign": [ids["amb_door_L"]], "mats": {"AMB_body_MTL": [S.LOCAL_GRAPH], "AMB_glass_MTL": ["reflection_glossiness"], "AMB_wheel_MTL": [S.LOCAL_GRAPH]}})
t._last_warning = ""; t.refresh(); t.cb_asset.setCurrentIndex(t.cb_asset.findData("AMB")); t._sync()
check("overrides of the shot it was saved from: published materials", [name(n) for n in again] == ["AMB_body_MTL", "AMB_glass_MTL", "AMB_body_MTL"] and not t._last_warning, ([name(n) for n in again], t._last_warning))
check("and forgotten", S.get_overrides("AMB") == {"assign": [], "mats": {}}, S.get_overrides("AMB"))
# the overrides this shot saved do come back when its scene is rebuilt
again[0].material.reflection_glossiness = 0.77; t._refresh_diff()
for n in again:
    n.props.clear(); n.material = fbx
rt.fileProperties.d.clear(); t.refresh(); t._sync()
check("its own overrides come back", again[0].material.name == "AMB_body_MTL" and again[0].material.reflection_glossiness == 0.77, again[0].material.reflection_glossiness)
rt.objects = new; rt.fileProperties.d.clear()

# the asset's changes keep coming to those objects; a full publish from here doesn't add them
rig = R.load_rig(R.latest(root, "AMB")[1]); rig["materials"]["AMB_wheel_MTL"]["params"]
new[0].material.reflection_glossiness = 0.31
v, path, _ = S.publish(root, "AMB", shot="ERSO_5027_0300_WAN")
rig2 = R.load_rig(path)
check("publish: the asset's parts, not this build's", [o["name"] for o in rig2["objects"]] == [o["name"] for o in rig["objects"]]
      and rig2["materials"]["AMB_body_MTL"]["params"]["reflection_glossiness"] == 0.31 and "AMB_wheel_MTL" in rig2["materials"], [o["name"] for o in rig2["objects"]])
new[5].material.materialList[0]._p["reflection_glossiness"] = 0.9
S.set_overrides("AMB", {"assign": [], "mats": {}})
S.sync(rig2, path)
check("sync: a material only this build wears is updated too", new[5].material.materialList[0]._p["reflection_glossiness"] == 0.4)
S.untag_nodes([new[5]]); check("Remove selection takes every tag", not new[5].props, new[5].props)
print(len(fails), "failures", fails); sys.exit(1 if fails else 0)
