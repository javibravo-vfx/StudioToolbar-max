"""Run with shared/python on PYTHONPATH, as for test_rig_workflow.py."""
from test_rig_workflow import L, rt, NS, shift, W, Path, tempfile
from PySide6 import QtCore, QtWidgets
import shot_sources as F
from studio_lighting import rig as R


def workflow(tmp):
    ctx = dict(root=tmp,shots=["2500","2700","3100"],shot="2700",
               projects_of=lambda s:str(Path(tmp)/s))
    parent = NS(name="Chassis",transform=shift(10),parent=None)
    rt.objects = [parent]
    rt.getPropNames = lambda n:["multiplier"]
    def lamp(uid,x):
        return NS(name=uid,kind="Lamp",layer=NS(name="Headlights"),parent=parent,
                  transform=shift(x),props={L.UP_ID:uid,L.UP_RIG:"car"},multiplier=1.0)
    a,b,c = lamp("A",12),lamp("B",13),lamp("C",14)
    c.props[L.UP_ONLY]="1"
    nodes = [a,b,c]
    L.scene_light_nodes=lambda:nodes
    L.is_light=lambda n:True
    L.get_excluded=lambda name:[]
    L.units=lambda:{}
    rig = dict(name="car",version=5,render={"quality":1})
    rig["lights"]=F.snapshot(L,rig)
    assert len(rig["lights"])==2
    a.multiplier=3.0
    assert F.publish(ctx,rig,F.snapshot(L,rig))==1
    ctx["shot"]="3100"
    parent.transform=shift(100)
    a.transform,b.transform=shift(102),shift(103)
    a.multiplier=1.0
    first=F.configure(ctx,rig,rig,"2700")
    rows=F.differences(L,rig,first)
    assert rows==[("A","A","multiplier",True,False)], rows
    F.apply(L,first,rows,{("A","multiplier")})
    assert a.multiplier==3 and first["render"]==rig["render"]
    p=R.shot_file(ctx["projects_of"]("3100"),"car")
    L.save_shot(p,first,"3100")
    origin=dict(ctx,shot="2700")
    try:
        F.check_cycle(origin,"car",F.state({F.FIELD:{"default":"3100"}}))
    except ValueError as e:
        assert "Circular" in str(e)
    else:
        raise AssertionError("Cycle accepted")
    a.transform=shift(104)
    a.multiplier=6.0
    assert F.publish(origin,rig,F.snapshot(L,rig))==2
    old=F.compose(ctx,rig,F.state(R.load_shot_setup(p)))
    assert old==first
    a.transform=shift(106)
    a.multiplier=3.0
    new=F.configure(ctx,rig,old,"2700")
    rows=F.differences(L,old,new)
    assert ("A","A","transform",True,True) in rows
    F.apply(L,new,rows,{(i,k) for i,_,k,x,y in rows if x and not y})
    assert a.multiplier==6 and a.transform.row4.x==106 and L.get_overrides(a)==["transform"]
    F.apply(L,new,F.differences(L,new,new),{("A","transform")})
    assert a.transform.row4.x==104 and not L.get_overrides(a)
    mixed=F.configure(ctx,rig,new,F.KEY,{"A"})
    assert F.state(mixed)["by_id"]=={"A":""}
    assert {x[0] for x in F.differences(L,new,mixed)}=={"A"}
    frozen=F.configure(ctx,rig,new,F.FREE,frozen=F.snapshot(L,rig))
    assert not F.sources(F.state(frozen)) and not F.differences(L,new,frozen)
    nodes.remove(b)
    def create():
        n=lamp("New",100)
        nodes.append(n)
        return n
    rt.Lamp=create
    L.move_to_layer=lambda n,name:setattr(n.layer,"name",name)
    rows2=F.differences(L,new,new)
    assert rows2==[("B","B","@new",True,False)]
    F.apply(L,new,rows2,set())
    assert len(nodes)==2
    F.apply(L,new,rows2,{("B","@new")})
    assert nodes[-1].transform.row4.x==103 and nodes[-1].layer.name=="Headlights"
    assert c in nodes
    print("PASS linked shots, hierarchy, selective overrides, version pins, cycle and detach")
    return rows


def review(rows):
    path=Path(__file__).parent/"ui.py"
    if not path.exists():
        path=path.parent.parent/"tools/lightrig/ui.py"
    code=path.read_text(encoding="utf8")
    scope=dict(QtWidgets=W,QtCore=QtCore)
    exec("class Review(QtWidgets.QDialog):\n"+code[code.index("    def _source_review"):code.index("    def _ver_changed")],scope)
    app=W.QApplication.instance() or W.QApplication([])
    panel=scope["Review"]()
    panel._key_label=str
    panel.label=lambda s,*args:W.QLabel(s)
    panel._hint=W.QLabel
    for mode,keys in [(0,{"multiplier"}),(2,{"multiplier","transform"}),(3,set())]:
        def check():
            d=app.activeModalWidget()
            d.findChild(W.QComboBox).activated.emit(mode)
            d.accept()
        QtCore.QTimer.singleShot(1,check)
        assert panel._source_review("2700",rows)=={("A",k) for k in keys}
    print("PASS Qt review defaults, replace, keep")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        review(workflow(tmp))
