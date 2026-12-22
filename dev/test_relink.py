"""Relink old 2700 lights to a new publication without calling Sync."""
from test_vray_power import L, Plane, rt, NS, Path
import tempfile


def test():
    n = Plane()
    n.props = {L.UP_ID:"old6", L.UP_RIG:"Old", L.UP_VER:"16"}
    n.multiplier = 1234.
    n.layer = NS(name="LGT_Old")
    row = NS(x=0,y=0,z=0)
    n.transform = NS(row1=row,row2=row,row3=row,row4=row)
    nodes = [n]
    rt.getPropNames=lambda n:["multiplier"]
    L.scene_light_nodes=lambda:nodes
    L.is_light=lambda n:True
    L.get_excluded=lambda name:[]
    src = dict(id="new6",name=n.name,params={"multiplier":2500.},layer="LGT_New",
               transform=[0]*12,**{"class":"VRayLight"})
    rig = dict(name="New",version=1,lights=[src])
    def plan():
        return L.relink_plan(rig,"Old")
    assert plan()[0][-1]==["layer","multiplier"]
    assert L.relink_plan(rig,"Other")[0][3]
    copy = Plane()
    copy.layer,copy.transform=n.layer,n.transform
    nodes.append(copy)
    assert "Ambiguous" in plan()[0][3]
    copy.name="Extra"
    copy.props[L.UP_ID]="new6"
    assert "Conflicting" in plan()[0][3]
    copy.props.clear()
    n.props[L.UP_ONLY]="1"
    assert plan()[0][3]=="Only in this shot"
    del n.props[L.UP_ONLY]
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp)/"New_shot.json")
        L.R.save_shot_setup(path,L.R.make_shot_setup(rig,[],"2700"))
        orig = Path(path).read_bytes()
        preview=plan()
        n.multiplier=2500.
        try:
            L.relink(rig,"Old",preview,path,"2700")
            assert False
        except ValueError:
            pass
        n.multiplier=1234.
        save = L.R.save_shot_setup
        def fail(*a):
            raise OSError("disk full")
        L.R.save_shot_setup=fail
        try:
            L.relink(rig,"Old",plan(),path,"2700")
            assert False
        except OSError:
            pass
        assert n.props[L.UP_ID]=="old6" and n.props[L.UP_RIG]=="Old"
        assert Path(path).read_bytes()==orig
        L.R.save_shot_setup=save
        total,bak=L.relink(rig,"Old",plan(),path,"2700")
        assert total==1 and Path(bak).read_bytes()==orig
        assert not copy.props and len(nodes)==2
        assert n.multiplier==1234 and n.layer.name=="LGT_Old"
        assert n.props[L.UP_ID]=="new6" and n.props[L.UP_RIG]=="New"
        assert L.R.load_shot_setup(path)["overrides"]["new6"]["values"]["multiplier"]==1234.
        assert L.relink_plan(rig,"New")[0][3]=="Already linked"
        assert "multiplier" not in L.R.plan(src,L.get_overrides(n))
    print("PASS relink, group isolation, duplicate/ID guard, stale preview, rollback and persistence")


if __name__=="__main__":
    test()
