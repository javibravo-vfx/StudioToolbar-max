"""Magic Tools window over tools/magictools/magictools.ms (Dummy ⇄ Point, Fit Box, Pivot).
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
rt.STM_MT_pickHelperFit = lambda *a: (calls.append(("pickhelper",) + a), "PT_car fits 12 objects")[1]
rt.STM_MT_fitSelection = lambda *a: (calls.append(("fitsel",) + a), "PT_wheel_FL fits 2 objects")[1]
rt.STM_MT_pivotSel = lambda *a: (calls.append(("pivot",) + a), "Pivot → center  ·  6 objects")[1]
rt.STM_MT_pivotOrigin = lambda: (calls.append(("origin",)), "Pivot → world 0,0,0")[1]
rt.STM_MT_pivotRot = lambda m: (calls.append(("rot", m)), "Pivot aligned to world")[1]
rt.STM_MT_pivotPick = lambda: (calls.append(("ppick",)), "Cancelled")[1]
rt.STM_MT_matchTransform = lambda *a: (calls.append(("mt",) + a), "2 objects → cam  ·  position")[1]
rt.STM_MT_matchSize = lambda *a: (calls.append(("ms",) + a), "2 objects → size of box")[1]
rt.STM_MT_bake = lambda *a: (calls.append(("bake",) + a), "2 objects baked  ·  101 keys")[1]
rt.STM_MT_helperAt = lambda *a: (calls.append(("helper",) + a), "PT_wheel_1 at 12 vertices of wheel")[1]
rt.STM_MT_freeze = lambda: (calls.append(("freeze",)), "2 objects frozen")[1]
rt.STM_MT_toZero = lambda: (calls.append(("zero",)), "2 objects back to the frozen pose")[1]

mgr = stm.StudioToolbar(parent=MAIN)
w = mgr._open_magictools()
check("window opens, loads the engine", isinstance(w, stm.MagicToolsDialog) and loaded and loaded[-1].replace("\\", "/").endswith("tools/magictools/magictools.ms"))
check("page description follows the tab", "Dummies into Points" in w.page_desc.text())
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
check("fit: Centered is the default, first", w.seg_fit.checkedId() == 1 and w.seg_fit.button(1).text() == "Centered on object")
w.sp_pad.setValue(10); w.chk_movepiv.setChecked(True)
w._main()
check("fit pick: (centered, pad, kids, box, move pivot)", calls[-1] == ("pick", True, 10.0, True, True, True), str(calls[-1]))
check("fit hint follows the mode", "offset" in w.fit_hint.text())
w.seg_fit.button(2).setChecked(True)
check("around pivot: move pivot off", not w.chk_movepiv.isEnabled() and "pivot" in w.fit_hint.text())
w._main()
check("around pivot call: not centered, no pivot move", calls[-1] == ("pick", False, 10.0, True, True, False), str(calls[-1]))
w.seg_fit.button(1).setChecked(True)
w._fit_selection()
check("fit selection", calls[-1][0] == "fitsel")
w.seg_pick.button(2).setChecked(True)
check("pick helper mode: button + label", w.btn_main.text() == "Pick helper…" and w.fit_lbl.text() == "3 objects to wrap"
      and w.btn_main.isEnabled() and not w.btn_fitsel.isEnabled(), w.fit_lbl.text())
grab("2b_pickhelper")
w._main()
check("pick helper call", calls[-1][0] == "pickhelper" and calls[-1][1:] == (True, 10.0, True, True, True), str(calls[-1]))
w.seg_pick.button(1).setChecked(True)
check("back to pick object", w.btn_main.text() == "Pick object…")
state["helper"] = ""; w._refresh()
check("no helper: buttons off", not w.btn_main.isEnabled() and not w.btn_fitsel.isEnabled() and "Select" in w.fit_lbl.text())

state["counts"] = [0, 0, 6]
w.tab_grp.button(2).setChecked(True)
check("page 3 description", "pivot" in w.page_desc.text())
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

w.tab_grp.button(3).setChecked(True)
check("page 4 Match: count, no footer button, card buttons on", w.match_lbl.text() == "6 objects" and w.btn_main.isHidden() and w.btn_mt.isEnabled())
grab("4_match")
w.chk_mt["scale"].setChecked(True); w.chk_mt_anim.setChecked(True)
w.btn_mt.click()
check("match transform: (P, R, S, every frame, scene, start, end, step)", calls[-1] == ("mt", True, True, True, True, True, 0, 100, 1), str(calls[-1]))
w.seg_ms_scale.button(2).setChecked(True); w.seg_ms_align.button(2).setChecked(True)
w.btn_ms.click()
check("match size: stretch, bottom", calls[-1] == ("ms", 2, 2), str(calls[-1]))

w.tab_grp.button(4).setChecked(True)
check("page 5 Bake: Bake button, range spins off on scene range", w.btn_main.text() == "Bake" and not w.sp_start.isEnabled())
w.seg_range.button(2).setChecked(True); w.sp_start.setValue(10); w.sp_end.setValue(50); w.sp_step.setValue(2); w.chk_unlink.setChecked(False)
grab("5_bake")
w._main()
check("bake: (scene, start, end, step, unlink)", calls[-1] == ("bake", False, 10, 50, 2, False), str(calls[-1]))

w.tab_grp.button(5).setChecked(True)
grab("6_rig")
w.seg_h_kind.button(2).setChecked(True); w.sp_hsize.setValue(25); w.seg_hlink.button(3).setChecked(True)
w.btn_helper.click()
check("helper: (dummy, normal, size, link)", calls[-1] == ("helper", 2, 3, 25.0, 3), str(calls[-1]))
w.btn_freeze.click(); w.btn_zero.click()
check("freeze / zero", [c[0] for c in calls[-2:]] == ["freeze", "zero"])
state["counts"] = [0, 0, 0]; w._refresh()
check("rig buttons off with nothing selected", not w.btn_helper.isEnabled() and not w.btn_freeze.isEnabled())
state["counts"] = [0, 0, 6]
names = {11: "CAM_track_v001", 22: "CAM_track_v002"}
sel = {"cam": 0}; ground = {"name": ""}
rt.STM_MT_selCamera = lambda: sel["cam"]
rt.STM_MT_nameOf = lambda h: names.get(h, "")
rt.STM_MT_groundName = lambda: ground["name"]
rt.STM_MT_setGround = lambda: ground.update(name="terrain_geo") or 1
rt.animationRange = types.SimpleNamespace(start=types.SimpleNamespace(frame=1001.0), end=types.SimpleNamespace(frame=1100.0))
rt.sliderTime = types.SimpleNamespace(frame=1040.0)
for fn, tag in (("realign", "realign"), ("drop", "drop"), ("cullFind", "cfind"), ("cullSelect", "csel"), ("cullHide", "chide"), ("cullShow", "cshow")):
    setattr(rt, "STM_MT_" + fn, lambda *a, t=tag: (calls.append((t,) + a), t + " done")[1])
w.tab_grp.button(6).setChecked(True)
check("track: needs both cameras", not w.btn_main.isEnabled() and w.btn_main.text() == "Realign")
w._use_camera("old"); check("track: nothing selected is a warning", "Select a camera" in w.info.text())
sel["cam"] = 11; w._use_camera("old"); sel["cam"] = 22; w._use_camera("new")
check("track: names + current frame", w.lbl_old.text() == "CAM_track_v001" and w.lbl_new.text() == "CAM_track_v002"
      and w.sp_tframe.value() == 1040 and w.btn_main.isEnabled())
grab("7_track"); w._main()
check("track: realign call", calls[-1] == ("realign", 11, 22, 1040, False, 1001, 1100), str(calls[-1]))
del names[11]; w._refresh(); check("track: a deleted camera turns the button off", not w.btn_main.isEnabled())
w.tab_grp.button(7).setChecked(True)
check("drop: needs a ground", not w.btn_main.isEnabled())
w._set_ground(); w.sp_drop["follow"].setValue(60); w.sp_drop["spin"].setValue(180); w.sp_drop["vary"].setValue(20)
grab("8_drop"); w._main()
check("drop call", calls[-1] == ("drop", True, True, 60.0, 180.0, 20.0, 0.0), str(calls[-1]))
w.tab_grp.button(8).setChecked(True); w._use_camera("cull"); grab("9_cull"); w._main()
check("cull: uses the Bake range", calls[-1] == ("cfind", 22, False, 10, 50, 5, 15.0), str(calls[-1]))
w._cull_select(); w._cull_hide(); w._cull_show()
check("cull: select / hide / show", [c[0] for c in calls[-3:]] == ["csel", "chide", "cshow"])
real = stm._passes_module; stm._passes_module = lambda fresh=False: types.SimpleNamespace(active=lambda: "FX")
n = len(calls); w._cull_hide(); w._cull_show()
check("cull: doesn't hide or show while a render pass is on", len(calls) == n and "FX" in w.info.text(), w.info.text())
stm._passes_module = real
w.tab_grp.button(2).setChecked(True)
w.close()
w2 = mgr._open_magictools()
check("settings remembered (new tabs)", w2.seg_range.checkedId() == 2 and w2.sp_step.value() == 2 and not w2.chk_unlink.isChecked()
      and w2.seg_h_kind.checkedId() == 2 and w2.chk_mt_anim.isChecked() and w2.seg_ms_scale.checkedId() == 2)
check("settings remembered", w2.tab_grp.checkedId() == 2 and w2.seg_space.checkedId() == 2 and w2.seg_z.checkedId() == 2
      and w2.sp_pad.value() == 10 and w2.chk_look["cross"].isChecked() and w2.seg_conv.checkedId() == 2)
w2.close()

opened = []
mgr._open_magictools = lambda: opened.append("mt")
m = stm.styled_menu(mgr); mgr._add_builtin_tools(m)
for a in m.actions():
    if a.text() == "Magic Tools": a.trigger()
check("TOOLS ▾ › Rigging › 'Magic Tools' opens its window", opened == ["mt"], str([a.text() for a in m.actions()]))
# MAXScript ignores case: a name like dO / To / On is a keyword and the script doesn't load
import re
KW = set(("about and animate as at by case catch collect continue coordsys do else exit fn for from function global "
          "if in local macroscript mapped max not of off on or parameters persistent plugin rcmenu return rollout set "
          "struct then throw to tool try undo utility when where while with").split())
REPO = os.path.dirname(HERE)
MS_FILES = sorted(os.path.relpath(os.path.join(dp, f), REPO).replace("\\", "/")
                  for dp, _, fs in os.walk(os.path.join(REPO, "tools")) for f in fs if f.lower().endswith(".ms"))
check("every tool's .ms is checked", len(MS_FILES) >= 7, str(MS_FILES))
for rel in MS_FILES:
    folder, f = os.path.split(rel)
    if True:
        code = open(os.path.join(REPO, rel), encoding="utf-8-sig", errors="replace").read()
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', code)
        code = re.sub(r'/\*.*?\*/', '', code, flags=re.S)
        code = re.sub(r'--[^\n]*', '', code)
        bad = sorted({w for w in re.findall(r'\b[A-Za-z_]\w*\b', code) if w.lower() in KW and w not in KW})
        check(f"{folder}/{f}: no names that are keywords in another case", not bad, ", ".join(bad))
        # a keyword used as a name: local off = …, off = …, fn x off = …, for off in …
        used = set()
        for m in re.finditer(r'\blocal\s+([^\n]+)', code):
            used |= {w.lower() for w in re.findall(r'(?:^|,)\s*([A-Za-z_]\w*)', m.group(1))}
        used |= {w.lower() for w in re.findall(r'(?m)^\s*([A-Za-z_]\w*)\s*(?:\+|-|\*|/)?=(?!=)', code)}
        for m in re.finditer(r'\b(?:fn|function)\s+\w+((?:\s+[A-Za-z_]\w*)*)\s*=', code):
            used |= {w.lower() for w in m.group(1).split()}
        used |= {w.lower() for w in re.findall(r'\bfor\s+([A-Za-z_]\w*)\s+(?:in|=)', code)}
        bad = sorted(used & KW)
        check(f"{folder}/{f}: no keywords used as names", not bad, ", ".join(bad))
print("\n%d failures" % len(fails), fails)
