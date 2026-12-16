"""Magic Tools window over tools/STM_MagicTools.ms (Dummy ⇄ Point, Fit Box, Pivot).
    QT_QPA_PLATFORM=offscreen python dev/test_magictools.py StudioToolbar-max.py [out_prefix]
"""
import sys, os, contextlib, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
PREFIX = sys.argv[2] if len(sys.argv) > 2 else None
sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
from PySide6 import QtWidgets, QtCore

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)

@contextlib.contextmanager
def nullctx(*a, **k): yield
pymxs.undo = nullctx
rt.redrawViews = lambda: None
stm.PIPE_DIR = tempfile.mkdtemp()
stm.MagicToolsDialog.CFG = os.path.join(stm.PIPE_DIR, "magictools.json")
loaded = []
rt.fileIn = lambda p: loaded.append(p)
calls = []
state = {"counts": [3, 1, 2], "helper": "PT_wheel_FL"}
rt.STM_MT_counts = lambda: state["counts"]
rt.STM_MT_helperName = lambda: state["helper"]
rt.STM_MT_convert = lambda *a: (calls.append(("convert",) + a), "3 Dummies → Point")[1]
rt.STM_MT_pickFit = lambda *a: (calls.append(("pick",) + a), "PT_wheel_FL fits wheel_FL  ·  around pivot")[1]
rt.STM_MT_fitSelection = lambda *a: (calls.append(("fitsel",) + a), "PT_wheel_FL fits 2 objects")[1]
rt.STM_MT_pivotSel = lambda *a: (calls.append(("pivot",) + a), "Pivot → center  ·  6 objects")[1]
rt.STM_MT_pivotOrigin = lambda: (calls.append(("origin",)), "Pivot → world 0,0,0")[1]
rt.STM_MT_pivotRot = lambda m: (calls.append(("rot", m)), "Pivot aligned to world")[1]
rt.STM_MT_pivotPick = lambda: (calls.append(("ppick",)), "Cancelled")[1]

mgr = stm.StudioToolbar(parent=MAIN)
w = mgr._open_magictools()
check("window opens, loads the engine", isinstance(w, stm.MagicToolsDialog) and loaded and loaded[-1].endswith("STM_MagicTools.ms"))
check("page 1: dummy count + Convert button", w.conv_lbl.text() == "3 Dummies to convert" and w.btn_main.text() == "Convert"
      and w.btn_main.isVisible() is not None and w.btn_main.isEnabled(), w.conv_lbl.text())
def grab(name):
    if PREFIX:
        app.processEvents(); w.adjustSize(); app.processEvents(); w.grab().save(f"{PREFIX}{name}.png")
grab("1_convert")
w.chk_look["cross"].setChecked(True)
w._main()
check("convert: toPoint + display flags", calls[-1] == ("convert", "toPoint", True, True, False, False), str(calls[-1]))
check("convert: result + status", "Point" in w.info.text() and "Dummy → Point" in mgr.status_lbl.text())
w.seg_conv.button(2).setChecked(True)
check("Point → Dummy: count points, display card off", w.conv_lbl.text() == "1 Point to convert" and not w.c_look.parentWidget().isEnabled())
w._main()
check("convert: toDummy", calls[-1][:2] == ("convert", "toDummy"))
state["counts"] = [0, 0, 2]; w._refresh()
check("nothing to convert: button off", not w.btn_main.isEnabled() and w.conv_lbl.text() == "Select Points")

state["counts"] = [0, 1, 2]
w.tab_grp.button(1).setChecked(True)
check("page 2: helper name, + others, Pick button", w.fit_lbl.text() == "PT_wheel_FL" and w.fit_sub.text() == "+ 2 selected"
      and w.btn_main.text() == "Pick object…" and w.btn_fitsel.isEnabled())
grab("2_fit")
w.sp_pad.setValue(10); w.seg_fit.button(2).setChecked(True)
w._main()
check("fit pick: (centered, pad, kids, box)", calls[-1] == ("pick", True, 10.0, True, True), str(calls[-1]))
check("fit hint follows the mode", "offset" in w.fit_hint.text())
w._fit_selection()
check("fit selection", calls[-1][0] == "fitsel")
state["helper"] = ""; w._refresh()
check("no helper: buttons off", not w.btn_main.isEnabled() and not w.btn_fitsel.isEnabled() and "Select" in w.fit_lbl.text())

state["counts"] = [0, 0, 6]
w.tab_grp.button(2).setChecked(True)
check("page 3: count, no main button", w.piv_lbl.text() == "6 objects" and w.btn_main.isHidden())
grab("3_pivot")
w.cells[(0, 2)].click()
check("grid cell: X min Y max, Z bottom, world, each", calls[-1] == ("pivot", 0, 2, 0, False, False), str(calls[-1]))
w.seg_space.button(2).setChecked(True); w.seg_whole.button(2).setChecked(True); w.seg_z.button(2).setChecked(True)
w.cells[(1, 1)].click()
check("grid center top, local, whole", calls[-1] == ("pivot", 1, 1, 2, True, True), str(calls[-1]))
w._pivot_origin(); w._pivot_rot("world"); w._pivot_pick()
check("origin / world / pick", [c[0] for c in calls[-3:]] == ["origin", "rot", "ppick"] and calls[-2][1] == "world")
check("cancel shows in status as a warning", w.info.text() == "Cancelled")
w.close()
w2 = mgr._open_magictools()
check("settings remembered", w2.tab_grp.checkedId() == 2 and w2.seg_space.checkedId() == 2 and w2.seg_z.checkedId() == 2
      and w2.sp_pad.value() == 10 and w2.chk_look["cross"].isChecked() and w2.seg_conv.checkedId() == 2)
w2.close()

td = tempfile.mkdtemp(); open(os.path.join(td, "STM_MagicTools.ms"), "w").close()
opened = []
mgr._open_magictools = lambda: opened.append("mt")
m = stm.styled_menu(mgr); mgr._fill_tools_menu(m, td)
for a in m.actions():
    if a.text() == "Magic Tools": a.trigger()
check("TOOLS ▾: 'Magic Tools' opens its window", opened == ["mt"], str([a.text() for a in m.actions()]))
print("\n%d failures" % len(fails), fails)
