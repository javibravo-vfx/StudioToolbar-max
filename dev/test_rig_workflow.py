"""Run with StudioToolbar-shared/python on PYTHONPATH, PySide6 and numpy."""
import contextlib, json, os, sys, tempfile, types
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
here = Path(__file__).resolve().parent
sys.path.extend([str(here.parent/"tools/lookdev"),str(here.parent/"tools/lightrig/studio_lightrig_max")])
rt = NS(getProperty=getattr,setProperty=setattr,classOf=lambda o:getattr(o,"kind","VRayMtl"),
        getUserProp=lambda n,k:n.props.get(k),setUserProp=lambda n,k,v:n.props.update({k:v}),
        materialLibrary=list,append=list.append)
sys.modules["pymxs"]=NS(runtime=rt,undo=lambda *a:contextlib.nullcontext())
if (here/"shading.py").exists():
    pkg=types.ModuleType("studio_lookdev_max")
    pkg.__path__=[str(here)]
    sys.modules[pkg.__name__]=pkg
from studio_lookdev_max import shading as S
from studio_lookdev_max.shading_tab import ShadingTab, QtWidgets as W
import scene as L

class Point:
    def __init__(self,x,y,z): self.x,self.y,self.z=x,y,z
    def __mul__(self,m): return Point(*((np.array([self.x,self.y,self.z,1])@m.a)[:3]))

class TM:
    def __init__(self,a):
        self.a=np.array(a,dtype=float)
        self.row1,self.row2,self.row3,self.row4=[Point(*r[:3]) for r in self.a]
    def __mul__(self,m): return TM(self.a@m.a)

rt.Point3=Point
rt.inverse=lambda m:TM(np.linalg.inv(m.a))
rt.Matrix3=lambda *rows:TM([[p.x,p.y,p.z,int(i==3)] for i,p in enumerate(rows)])
def shift(x):
    a=np.eye(4)
    a[3,0]=x
    return TM(a)

def lights():
    root=NS(name="auto",transform=shift(10),parent=None)
    car=NS(name="chassis",transform=shift(13),parent=root)
    n=NS(parent=car,name="Lamp",transform=shift(15),props={},target=NS(parent=None,name="aim"))
    light=dict(id="1",name=n.name,parent=car.name,transform=L._matrix(n.transform),target=[16,0,0],
               layer="LGT_Car",params=dict(multiplier=2,size=4))
    rig={"lights":[light]}
    L.record_links(rig,[dict(id="1",_node=n)])
    car.transform=TM([[0,1,0,0],[-1,0,0,0],[0,0,1,0],[50,40,0,1]])
    root.transform=shift(100)
    nodes=[root,car]
    rt.getNodeByName=lambda name,**kw:[p for p in nodes if p.name==name]
    out=L.placed(light)
    assert out["transform"][-3:]==[50,42,0] and out["target"]==[50,43,0]
    assert out["transform"][:3]==[0,1,0]
    assert L.placed(light,root=True)["transform"][-3:]==[105,0,0]
    nodes.pop()
    assert L.placed(light)["parent"]=="auto"
    L.node_by_id=lambda uid:n
    L.set_overrides(n,["transform","size","multiplier"])
    n.size,n.multiplier=50,65
    L.restore_group(rig,{"1"},"intensity")
    assert n.size==50 and n.multiplier==2 and "transform" in L.get_overrides(n)
    L.restore_group(rig,{"1"},"pose")
    assert n.parent is root and n.transform.row4.x==105 and n.target.pos.x==106
    assert L.get_overrides(n)==["size"]
    n.layer=NS(name="ACTIVE")
    n.target.layer=NS(name="ACTIVE")
    dest=NS(name="LGT_Car",addNode=lambda n:setattr(n,"layer",dest))
    rt.LayerManager=NS(getLayerFromName=lambda name:dest)
    L.restore_group(rig,{"1"},"layer")
    assert n.layer is n.target.layer is dest
    # Sync creates both the light and its target on the published layer.
    created=[]
    def factory():
        obj=NS(name="new",props={},layer=NS(name="active"),target=None,parent=None)
        created.append(obj)
        return obj
    rt.VRayLight=factory
    rt.Targetobject=lambda:NS(name="target",layer=NS(name="active"),parent=None)
    L.node_by_id=lambda uid:None
    L.get_excluded=lambda name:[]
    rt.getNodeByName=lambda name,**kw:[p for p in nodes if p.name==name] if kw else None
    light["class"]="VRayLight"
    result=L.sync(dict(rig,name="Car",version=1))
    assert result[0]==1 and created[0].parent is root
    assert created[0].layer is created[0].target.layer is dest
    assert created[0].target.parent is root
    nodes.clear()
    assert L.placed(light) is None
    print("PASS rotated parent, fallback, target, independent overrides and layer")

def materials(folder):
    rt.saveTempMaterialLibrary=lambda lib,p:Path(p).write_text(json.dumps([vars(m) for m in lib]))
    rt.loadTempMaterialLibrary=lambda p:[NS(**d) for d in json.loads(Path(p).read_text())] if Path(p).exists() else []
    custom={}
    S._file_prop=lambda k,v:custom.get(k,v)
    S._set_file_prop=lambda k,v:custom.update({k:v})
    S.read_material=lambda m:{"class":"VRayMtl","params":{"roughness":m.roughness}}
    names=["paint","trim"]
    rt.objects=[NS(name=k,material=NS(name=k,roughness=.7),props={S.UP_ASSET:"AMB",S.UP_ID:k}) for k in names]
    path=str(folder/"shot.json")
    def publish(v,r):
        jp=str(folder/("v%d.json"%v))
        mats=[NS(name=k,roughness=r) for k in names]
        rig=dict(name="AMB",version=v,materials={m.name:S.read_material(m) for m in mats},
                 objects=[dict(id=k,name=k,material=k) for k in names])
        rt.saveTempMaterialLibrary(mats,S.R.matlib_path(jp))
        return rig,jp
    first,p1=publish(1,.2)
    second,p2=publish(2,.4)
    S.switch_source(first,p1,path,names,False)
    assert all(n.material.roughness==.2 for n in rt.objects)
    S.switch_source(first,p1,path,names,True)
    assert all(n.material.roughness==.7 for n in rt.objects)
    S.sync(first,p1)
    assert all(n.material.roughness==.7 for n in rt.objects)
    changes=S.R.rig_changes(first,second)
    S.update_version(second,p2,path,changes,{"m:trim"},"2700")
    assert [n.material.roughness for n in rt.objects]==[.4,.7]
    assert S.R.load_shot_setup(path)["based_on"]==2
    # Rebuild after reimport: local trim comes from the shot library, paint from v2.
    setup = S.R.load_shot_setup(path)
    setup["_local_library"]=S._cache_path(path)
    custom.clear()
    for n in rt.objects:
        n.props.clear()
        n.material=NS(name="FBX",roughness=1)
    rt.GeometryClass,rt.shape="mesh","shape"
    rt.superClassOf=lambda n:"mesh"
    rt.getUserPropBuffer=lambda n:json.dumps(n.props)
    rt.setUserPropBuffer=lambda n,b:setattr(n,"props",json.loads(b))
    S.sync(second,p2,shot=setup,recover=set(names))
    assert [n.material.roughness for n in rt.objects]==[.4,.7]
    third,p3=publish(3,.5)
    Path(S.R.matlib_path(p3)).unlink()
    try: S.update_version(third,p3,path,S.R.rig_changes(second,third),set(),"2700")
    except RuntimeError: pass
    else: raise AssertionError("Missing .mat accepted")
    assert S.R.load_shot_setup(path)["based_on"]==2
    print("PASS graph switching, overrides, Update and missing library")

def master(folder):
    app=W.QApplication.instance() or W.QApplication([])
    rt.maxFilePath=str(folder)
    rt.maxFileName="2700.max"
    root=str(folder/"library")
    setup=str(folder/"shots")
    rt.objects=[NS(name=k,material=NS(name=k,roughness=.25),props={S.UP_ASSET:"AMB",S.UP_ID:k}) for k in ("paint","trim")]
    S.set_overrides("AMB",{"mats":{},"assign":[]})
    v1,path,_=S.publish(root,"AMB",shot="2500",expected=0)
    base=S.R.load_rig(path)
    pin=S.R.shot_file(setup,"AMB")
    S.R.save_shot_setup(pin,S.R.make_shot_setup(base,{}, {}, {},shot="2700",mode="key"))
    tab=ShadingTab(W.QWidget())
    tab._context=lambda:dict(project="ERSO",shot="2700",seq="105",project_root=root,seq_root=None,projects=setup)
    tab._test_yes=True
    tab._test_note="test"
    tab.collect_maps.setChecked(False)
    tab.refresh()
    assert tab.pinned==1 and tab.b_main.text()=="Sync" and not hasattr(tab,"b_key")
    tab.dlg.show()
    tab.show()
    app.processEvents()
    rt.objects[0].material.roughness=.6
    _,path2,_=S.publish(root,"AMB",shot="3100",expected=1)
    rt.objects[0].material.roughness=.25
    rt.objects[1].material.roughness=.8
    tab.check_updates()
    assert tab.pinned==1 and tab.cb_ver.count()==2 and tab.b_update.isVisible(),tab.sum_lbl.text()
    assert tab.asset_updates=={"paint"}
    assert not tab._publish()
    tab._publish_piece(materials=["paint"])
    assert S.R.latest(root,"AMB")[0]==2 and "paint" in tab._last_warning
    tab._publish_piece(materials=["trim"])
    v,path3=S.R.latest(root,"AMB")
    assert v==3 and tab.pinned==1, getattr(tab,"_last_warning","")
    data=S.R.load_rig(path3)
    assert data["source"]["shot"]=="2700"
    assert data["materials"]["paint"]["params"]["roughness"]==.6
    assert data["materials"]["trim"]["params"]["roughness"]==.8
    assert rt.objects[0].material.roughness==.25
    try:
        S.publish_piece(root,path2,"AMB",materials=["trim"],shot="3100")
        assert False
    except ValueError as exc:
        assert "Another version" in str(exc)
    tab._test_update_skip=set()
    tab._update()
    assert tab.pinned==3,tab.sum_lbl.text()
    rt.objects[0].material.roughness=.1
    tab.b_main.click()
    assert rt.objects[0].material.roughness==.1
    tab._restore_asset()
    assert rt.objects[0].material.roughness==.6,tab.sum_lbl.text()
    rt.objects[0].material.roughness=.9
    assert tab._publish(),getattr(tab,"_last_warning","")
    assert tab.pinned==4 and S.scene_version("AMB","2700")==4
    tab.close()
    print("PASS master, legacy pin, focus, safe partial publish, conflict, lock, update, restore, full publish")

def search():
    app=W.QApplication.instance() or W.QApplication([])
    from PySide6 import QtCore
    stray=[]
    class Watch(QtCore.QObject):
        def eventFilter(self, obj, ev):
            if ev.type()==QtCore.QEvent.Show and isinstance(obj,W.QWidget) and obj.isWindow():
                stray.append(type(obj).__name__)
            return False
    watch=Watch()
    app.installEventFilter(watch)
    try:
        tab=ShadingTab(W.QWidget())
    finally:
        app.removeEventFilter(watch)
    assert not stray, stray
    print("PASS Shading builds without temporary windows")
    tab._asset=lambda:"AMB"
    tab.tabs.setCurrentIndex(1)
    rows=[dict(id=k,name=k) for k in ["front","rear","wheel"]]
    tab.d["objects"]=rows
    for i,r in enumerate(rows):
        it=W.QTreeWidgetItem([r["name"]])
        it.setData(0,256,i)
        tab.t_obj.addTopLevelItem(it)
    selected=[]
    S.select_ids=lambda a,ids:selected.extend(ids)
    tab.search.setText("front 1004\nrear 1004")
    tab.matches.click()
    assert set(selected)=={"front","rear"}
    print("PASS Qt search and selection")
if __name__=="__main__":
    lights()
    with tempfile.TemporaryDirectory() as d: materials(Path(d))
    search()
    with tempfile.TemporaryDirectory() as d: master(Path(d))
