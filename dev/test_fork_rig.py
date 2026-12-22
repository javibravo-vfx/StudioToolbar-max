"""Fork a 2700 shot without modifying the 2500 publication."""
from test_relink import L, Plane, rt, NS, Path
import tempfile


def check():
    nodes = []
    for i in range(18):
        n = Plane()
        n.name = "LGT_light_%02d" % (i if i!=17 else 6)
        n.props = {L.UP_ID:str(i),L.UP_RIG:"ERSO_5027_AMB",L.UP_OVR:'["multiplier"]'} if i<13 else {}
        n.layer = NS(name="Existing")
        n.multiplier = 1000.+i
        axis = NS(x=0,y=0,z=0)
        n.transform = NS(row1=axis,row2=axis,row3=axis,row4=axis)
        nodes.append(n)
    nodes[-1].props = dict(nodes[6].props)
    nodes[-2].props = {L.UP_ONLY:"1"}
    rt.maxFileName="2700.max"
    rt.maxFilePath="scene/"
    rt.getPropNames=lambda n:["multiplier"]
    L.scene_light_nodes=lambda:nodes
    L.is_light=lambda n:True
    L.read_render=lambda:dict(renderer={},passes=[])
    L.get_quality=lambda:"preview"
    L.get_excluded=lambda name:[]
    L._file_prop=lambda k,d:"{}"
    with tempfile.TemporaryDirectory() as tmp:
        name="ERSO_5027_2700_AMB"
        rig=L.R.new_rig("ERSO_5027_AMB",L.read_lights()[:13],source={"shot":"2500"})
        _,master=L.R.save_rig(tmp,rig)
        original=Path(master).read_bytes()
        plan=L.new_rig_plan()
        assert len(plan)==18 and plan[-1]["_new_name"]=="LGT_light_06_local_01"
        def fork(dest,collect=None):
            return L.fork_rig(tmp,tmp,dest,"2700",plan,collect=collect)
        try:
            fork("erso_5027_amb")
            assert False
        except ValueError:
            pass
        def fail(*args):
            raise OSError("network down")
        save=L.R.save_rig
        L.R.save_rig=fail
        try:
            fork(name)
            assert False
        except OSError:
            pass
        L.R.save_rig=save
        assert nodes[-1].name==nodes[6].name and nodes[-1].props[L.UP_ID]=="6"
        assert nodes[-2].props[L.UP_ONLY]=="1" and L.get_overrides(nodes[6])==["multiplier"]
        assert not Path(L.R.shot_file(tmp,name)).exists()
        v,path,_=fork(name)
        assert v==1 and Path(master).read_bytes()==original
        new=L.R.load_rig(path)
        assert new["source"]["shot"]=="2700" and len(new["lights"])==18
        assert len(L.R.list_rigs(tmp))==2
        assert len({r["name"] for r in new["lights"]})==18
        assert len({r["id"] for r in new["lights"]})==18
        assert not set(r["id"] for r in rig["lights"]).intersection(r["id"] for r in new["lights"])
        assert all(r["status"]=="ok" for r in L.placement_diff(new,L.read_lights()))
        assert all(l["params"]["multiplier"]==1000.+i for i,l in enumerate(new["lights"]))
        setup=L.R.load_shot_setup(L.R.shot_file(tmp,name))
        assert setup["mode"]=="key" and setup["quality"]=="preview" and not setup["overrides"]
        nodes.clear()
        L.check_clean_rig(new)
        print("PASS independent 2500/2700 rigs, 18 lights, names, IDs, rollback and clean import preflight")


if __name__=="__main__":
    check()
