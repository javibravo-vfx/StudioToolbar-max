"""Offline interface and cross-shot regression checks, with test_rig_workflow's Max stub."""
from test_rig_workflow import S, L, rt, NS, W, ShadingTab, Path, tempfile, json
from PySide6 import QtCore, QtGui
import shot_sources as F
import os, sys

def materials(folder):
    rt.saveTempMaterialLibrary=lambda lib,p:Path(p).write_text(json.dumps([vars(m) for m in lib]))
    rt.loadTempMaterialLibrary=lambda p:[NS(**d) for d in json.loads(Path(p).read_text())] if Path(p).exists() else []
    custom={}
    S._file_prop=lambda k,v:custom.get(k,v)
    S._set_file_prop=lambda k,v:custom.update({k:v})
    S.read_material=lambda m:{"class":"VRayMtl","params":{"roughness":m.roughness}}
    names=["paint","trim"]
    rt.objects=[NS(name=k,material=NS(name=k,roughness=.2),props={S.UP_ASSET:"AMB",S.UP_ID:k}) for k in names]
    ctx=dict(project_root=str(folder),shot="2700",seq="105",shots=["2500","2700","3100"],projects=str(folder/"3100"))
    rows,flat,live=S.read_asset("AMB")
    base=S.R.new_rig("AMB",rows,flat,source={"shot":"2500"})
    _,jp,_=S._save_version(str(folder),base,live,None)
    base=S.R.load_rig(jp)
    paint,trim=rt.objects
    paint.material.roughness=.6
    S.share_materials(ctx,base,{"paint"})
    trim.material.roughness=.55
    S.share_materials(ctx,base,{"trim"})
    refs=S.latest_materials(ctx,"AMB","2700",names)
    assert [refs[n]["version"] for n in names]==[1,2]
    paint.material.roughness=.9
    trim.material.roughness=.2
    ctx["shot"]="3100"
    tab=ShadingTab(None)
    tab._scene_changed=lambda:False
    tab._test_yes=True
    tab.ctx=ctx
    tab._asset=lambda:"AMB"
    tab.rig=base
    tab.rig_path=jp
    tab.pinned=1
    tab._refresh_diff()
    tab._use_sources({"paint"},3,{"paint":refs["paint"]})
    assert paint.material.roughness==.6 and trim.material.roughness==.2,tab.sum_lbl.text()
    saved=S.R.load_shot_setup(tab._shot_path())
    tab.rig=S.compose_materials(ctx,base,saved[S.LINKS])
    S.sync(tab.rig,jp)
    assert paint.material.roughness==.6
    paint.material=NS(name="Imported",roughness=1.0)
    S.sync(tab.rig,jp,shot=saved)
    assert paint.material.roughness==.6
    tab._use_sources({"paint"},1,{})
    assert paint.material.roughness==.2
    tab._use_sources({"paint"},2,{})
    assert paint.material.roughness==.9
    tab._use_sources({"paint"},3,{"paint":refs["paint"]})
    paint.material.roughness=.4
    S.share_materials(dict(ctx,shot="2700"),base,{"paint"})
    paint.material.roughness=.75
    tab._test_update_skip={"paint"}
    tab._update_links()
    assert paint.material.roughness==.75 and "paint" in tab._conflicts
    tab._test_update_skip=set()
    tab._update_links()
    assert paint.material.roughness==.4 and not tab.pending
    tab._use_sources({"paint"},2,{})
    assert paint.material.roughness==.75
    tab.find_row.setText("trim")
    assert not tab.t_mat.selectedItems()
    tab.details.click()
    assert not tab.t_mat.isColumnHidden(2)
    assert S.R.load_rig(jp)==base
    print("PASS shot publish, pinned material, key/local, update skip/accept, filters and details")

def lights(folder):
    class Base(W.QDialog):
        def __init__(self,*args):
            super().__init__()
            self.foot=W.QHBoxLayout()
            self.layout_=W.QVBoxLayout(self)
        def card(self,*a):
            box=W.QVBoxLayout()
            self.layout_.addLayout(box)
            return box
        def label(self,s,*a):
            return W.QLabel(s)
        def flat_button(self,s,fn,*a):
            b=W.QPushButton(s)
            b.clicked.connect(fn)
            return b
        main_button=flat_button
    import types
    package=types.ModuleType("studio_lightrig_max")
    package.shot_sources=F
    sys.modules[package.__name__]=package
    scope=dict(os=os,sys=sys,json=json,QtCore=QtCore,QtWidgets=W,QtGui=QtGui,PIPE_DIR=str(folder),
               StmToolDialog=Base,IC_ACCENT="#4ec9c9",IC_ACCENT2="#d4b44a",G_LIGHTRIG="",rt=rt)
    path=Path(__file__).parent/"ui.py"
    if not path.exists():
        path=path.parent.parent/"tools/lightrig/ui.py"
    code=path.read_text(encoding="utf8")
    exec(code,scope)
    scope["_lightrig_modules"]=lambda:(L,L.R)
    Panel=scope["LightRigDialog"]
    Panel.refresh=lambda self:None
    p=Panel()
    p.ctx=dict(root=str(folder),shot="3100",shots=["2700","3100"])
    p.rig=dict(name="car",version=1)
    p._selected_rows=lambda:[{"id":"A","rig":True} for item in p.tree.selectedItems()]
    p._versions=lambda:[]
    p._source_controls()
    item=W.QTreeWidgetItem(["Lamp","Missing","","Key shot"])
    item.setData(0,QtCore.Qt.UserRole+2,[3])
    p.tree.addTopLevelItem(item)
    item.setSelected(True)
    p.scope_combo.setCurrentIndex(1)
    p._controls()
    assert p.source_combo.isEnabled()
    p.filter_row.setCurrentIndex(1)
    assert item.isHidden() and not item.isSelected() and not p.source_combo.isEnabled()
    p.filter_row.setCurrentIndex(3)
    assert not item.isHidden()
    assert p.tabs.count()==3
    assert "Studio Toolbar  v" in p.windowTitle()
    p.resize(694,546)
    p.close()
    reopened=Panel()
    assert reopened.size()==QtCore.QSize(694,546)
    print("PASS lighting source scope, filters and size restore")


def presentation():
    import stm_rig_ui as ui
    tabs=W.QTabWidget()
    for name in ("Shading","Library","Turntable"):
        tabs.addTab(W.QWidget(),name)
    header=ui.header(tabs)
    nav=header.findChild(W.QTabBar,"rig_nav")
    nav.setCurrentIndex(2)
    assert tabs.currentIndex()==2
    tabs.setCurrentIndex(1)
    assert nav.currentIndex()==1
    dlg=W.QDialog()
    g=W.QApplication.primaryScreen().availableGeometry()
    ui.fit(dlg,900)
    assert dlg.height()==min(round(.92*g.height()),g.height()-64)
    ui.fit(dlg,900,(9000,9000))
    assert dlg.height()<g.height() and dlg.width()<g.width()
    print("PASS screen limits and Lookdev navigation")

if __name__=="__main__":
    app=W.QApplication.instance() or W.QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        materials(Path(tmp))
        lights(Path(tmp))
        presentation()
