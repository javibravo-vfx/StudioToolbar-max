"""Pipeline Setup in Max = the shared dialog (pipeline/stm_qt.py), same as Nuke / Maya / Houdini."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]; sys.argv = ['x', SRC, '/dev/null']
exec(open(os.path.join(HERE, 'render_toolbar.py')).read().replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))
from PySide6 import QtWidgets, QtCore
fails = []
def check(n, c, info=""):
    print(("PASS " if c else "FAIL ") + n + (f"  [{info}]" if info else "")); c or fails.append(n)
class Box(QtWidgets.QMessageBox):
    @staticmethod
    def question(*a, **k): return QtWidgets.QMessageBox.Ok
    @staticmethod
    def warning(*a, **k): return QtWidgets.QMessageBox.Ok
QtWidgets.QMessageBox = Box
class Inp(QtWidgets.QInputDialog):
    @staticmethod
    def getText(*a, **k): return ("Studio A", True)
QtWidgets.QInputDialog = Inp
items = lambda lw: [lw.item(i).text() for i in range(lw.count())]
P, Q = stm.P, stm.Q
mgr = dock.widget()

check("shared core loaded from pipeline/", P is not None and Q is not None and
      os.path.dirname(P.__file__).endswith("pipeline"))
check("Max USER CONFIG feeds the shared defaults", P.PIPELINE_DEFAULTS["snap_inc_maxfile"] is True
      and P.PIPELINE_DEFAULTS["seq_show"] == "" and P.PIPELINE_DEFAULTS["shot_hide"] == "")

# BG colour presets live in the same config file
stm._save_vp_color_presets([{"name": "Mine", "hex": "#123456"}])
dlgs = []
_exec = Q.PipelineSetupDialog.exec
Q.PipelineSetupDialog.exec = lambda self: (dlgs.append(self), 0)[1]
mgr._open_setup()
Q.PipelineSetupDialog.exec = _exec
dlg = dlgs[0]; dlg.show(); app.processEvents()
pages = [dlg.nav.item(i).text() for i in range(dlg.nav.count())]
check("pages: Project · Departments · Tasks · Output · About", pages == ["Project", "Departments", "Tasks", "Output", "About"], str(pages))
check("title says MAX", "MAX" in dlg.windowTitle() and stm.VERSION in dlg.windowTitle())
check("projects detected", "2 projects" in dlg._proj_found.text(), dlg._proj_found.text())
check("folder filters off by default, examples as placeholders", dlg.ed_seq_show.text() == "" and dlg.ed_shot_show.text() == ""
      and "[0-9]*" in dlg.ed_seq_show.placeholderText() and "{project}_*" in dlg.ed_shot_show.placeholderText())
check("no Example in the presets dropdown", dlg.preset_cb.findText("Example") < 0)
_ex = next(b for b in dlg.findChildren(QtWidgets.QPushButton) if b.text() == "Load example")
_before = (dlg.ed_drive.text(), dlg.ed_prefix.text()); _ex.click(); app.processEvents()
check("Load example fills every page", dlg.ed_prefix.text() == "VFX-" and dlg.ed_seq_show.text() == "[0-9]*"
      and dlg.ed_shot_hide.text() == "_*" and items(dlg.dept_list) == ["3D", "DMP", "Comp"] and dlg.ed_plates.text() == "_input",
      str((dlg.ed_prefix.text(), items(dlg.dept_list))))
dlg._apply_cfg_to_form(P.cfg_raw()); app.processEvents()
check("Departments lists 3D", "3D" in items(dlg.dept_list), str(items(dlg.dept_list)))

# per-task subfolders follow task selection
dlg.task_list.setCurrentRow(7); app.processEvents()
check("lighting psubs (defaults)", items(dlg.psub_list) == ["textures", "hdri", "lightrig", "import", "refs", "cache"], str(items(dlg.psub_list)))
dlg.ed_new_psub.setText("lut"); dlg._add_item(dlg.psub_list, dlg.ed_new_psub)
dlg.task_list.setCurrentRow(0); app.processEvents()
dlg.task_list.setCurrentRow(7); app.processEvents()
check("edit kept when switching back", "lut" in items(dlg.psub_list), str(items(dlg.psub_list)))
dlg.ed_new_task.setText("9_comp"); dlg._add_item(dlg.task_list, dlg.ed_new_task)

# snapshot preview with Max's parts
dlg.chk_snap_shot.setChecked(True); app.processEvents()
check("snap preview with maxfile / Camera001", "maxfile" in dlg._snap_preview_lbl.text() and "Camera001" in dlg._snap_preview_lbl.text(),
      dlg._snap_preview_lbl.text())

# preset
dlg._save_preset_as()
check("preset saved", dlg.preset_cb.findText("Studio A") >= 0)

# save → Max reads it
dlg.render_sep_cb.setCurrentIndex(1)
dlg.ed_shot_hide.setText("*_0010*")
dlg._save_and_accept(); app.processEvents()
cfg = stm.load_pipeline_cfg()
check("config saved, read by Max", cfg["render_sep"] == "." and "9_comp" in cfg["tasks"])
check("lut in the task mapping", "lut" in json.loads(cfg["task_projects_subs"])["8_lighting"])
check("BG colour presets survive Save", stm._get_vp_color_presets()[0]["name"] == "Mine")
mgr._populate_projects(); app.processEvents()
shots = [mgr.shot_cb.itemText(i) for i in range(mgr.shot_cb.count())]
check("toolbar applies the shot filter", shots == ["ERSO_5027_0000_WAN"], str(shots))
check("Max's task subfolders follow the setup", "lut" in stm.get_task_projects_subs("8_lighting"))

# reopen
dlgs.clear(); Q.PipelineSetupDialog.exec = lambda self: (dlgs.append(self), 0)[1]; mgr._open_setup()
check("reopen shows saved tasks", "9_comp" in items(dlgs[0].task_list))

# no pipeline/ folder → a clear message, no crash
msgs = []
Box.warning = staticmethod(lambda *a, **k: msgs.append(a[2]) or QtWidgets.QMessageBox.Ok)
_q = stm.Q; stm.Q = None; mgr._open_setup(); stm.Q = _q
check("missing pipeline/ folder → message", msgs and "pipeline" in msgs[0])
print("\n%d failures" % len(fails), fails)
