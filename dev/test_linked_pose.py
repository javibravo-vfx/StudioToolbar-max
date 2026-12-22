"""Linked practicals in a moving shot. Uses the row-vector Max stub."""
from test_rig_workflow import L, rt, NS, TM, shift
import shot_sources as F


def run():
    parent = NS(name="Chassis",transform=shift(0),parent=None)
    rt.getNodeByName=lambda name,**kw:[parent] if name==parent.name else []
    basis = [1,0,0, 0,0,1, 0,-1,0]
    rig = dict(name="AMB",lights=[])
    live = []
    for i in range(1,7):
        uid = str(i)
        src = dict(id=uid,name="LGT_practical_%02d"%i,parent="Chassis",
                   transform=basis+[0,i,0],target=[0,i+2,0],params={"multiplier":2})
        node = NS(parent=parent,transform=L._tm(src["transform"]),props={})
        L.record_links(dict(lights=[src]),[dict(id=uid,_node=node)])
        rig["lights"].append(src)
        L.set_overrides(node,["transform","multiplier"])
        live.append(dict(src,transform=basis+[10,20+i,30],target=[10,22+i,30],
                         _node=node,overrides=L.get_overrides(node)))
    parent.transform = TM([[0,0,-1,0],[0,1,0,0],[1,0,0,0],[10,20,30,1]])
    rows = L.placement_diff(rig,live)
    assert [r["status"] for r in rows] == ["ok"]*6
    assert L.clear_inherited_pose(rows)
    assert all(L.get_overrides(l["_node"])==["multiplier"] for l in live)
    assert not L.clear_inherited_pose(L.placement_diff(rig,live))
    src, here = rig["lights"][0], live[0]
    expected = L.placed(src)
    assert expected["transform"] != here["transform"]
    assert not L.placement_keys(src,here,expected)
    assert not L.placement_keys(src,expected,expected)
    for idx in (0,9):
        tm = here["transform"][:]
        tm[idx] += 0.1
        assert L.placement_keys(src,dict(here,transform=tm),expected)==["transform"]
    rolled = [0,0,1,-1,0,0,0,-1,0]+here["transform"][9:]
    assert L.placement_keys(src,dict(here,transform=rolled),expected)==["transform"]
    assert "target" in L.placement_keys(src,dict(here,target=[10,24,30]),expected)
    assert "parent" in L.placement_keys(src,dict(here,parent="Other"),expected)
    free = dict(src,target=None)
    assert "transform" in L.placement_keys(free,dict(here,target=None),dict(expected,target=None))
    L.read_lights=lambda:live
    L.get_excluded=lambda name:[]
    assert not F.differences(L,rig,rig)
    live[0]["transform"][9] += 1
    assert F.differences(L,rig,rig)==[("1",src["name"],"transform",False,True)]
    print("PASS linked lights, target roll, scale, local edits, stored flags and shot sources")


if __name__=="__main__":
    run()
