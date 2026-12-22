"""Regression for the 2500 to 2700 rebuild, without a Max installation."""
from test_vray_power import L, Plane, rt


def check():
    nodes=[]
    def light(n,uid=None):
        return dict(id=uid or str(n),name="LGT_light_%02d"%n,
                    params=dict(multiplier=2500.,normalizeColor=3),**{"class":"VRayLight"})
    rig=dict(name="AMB",version=5,lights=[light(i) for i in range(1,9)])
    saved=dict(overrides={"6":{"values":{"multiplier":2196193.}}},
               shot_lights=[light(6,"old06"),light(9),light(10)])
    rt.getNodeByName=lambda name: next((n for n in nodes if n.name==name),None)
    def create():
        n=Plane()
        nodes.append(n)
        return n
    rt.VRayLight=create
    L.node_by_id=lambda uid:next((n for n in nodes if n.props.get(L.UP_ID)==uid),None)
    L.read_lights=lambda:[dict(id=n.props[L.UP_ID],name=n.name,rig=n.props.get(L.UP_RIG)) for n in nodes]
    L.move_to_layer=lambda *a:None
    L.get_excluded=lambda name:[]
    assert L.recovery_counts(rig,saved)==(1,3)
    L.sync(rig,shot=saved)
    assert len(nodes)==8 and nodes[5].multiplier==2500.
    L.sync(rig,shot=saved)
    assert len(nodes)==8 and nodes[5].multiplier==2500.
    nodes.clear()
    L.sync(rig,shot=saved,recover=True)
    assert len(nodes)==10 and nodes[5].multiplier==2196193.
    assert len({n.name for n in nodes})==10
    try:
        L.sync(rig,clean=True)
    except ValueError as exc:
        assert "empty rig" in str(exc)
    else:
        raise AssertionError("Rebuilt on top of existing lights")
    nodes.clear()
    L.get_excluded=lambda name:["3"]
    L.sync(rig,clean=True,shot=saved)
    assert len(nodes)==8 and nodes[5].multiplier==2500.
    assert any("06.multiplier" in line for line in L.verify_power(rig))
    nodes[5].multiplier=2196193.
    try:
        L.verify_power(rig)
    except RuntimeError as exc:
        assert "06.multiplier" in str(exc)
    else:
        raise AssertionError("Late multiplier change missed")
    print("PASS clean vs recovery, duplicate names, stale overrides, exclusions and late changes")


if __name__=="__main__":
    check()
