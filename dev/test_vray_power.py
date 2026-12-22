"""Simulate VRayLight setters that rescale the multiplier when units change."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent/"tools/lightrig/studio_lightrig_max"))
rt = NS(classOf=lambda n:n.kind, getProperty=getattr, setProperty=setattr,
        getUserProp=lambda n,k:n.props.get(k), setUserProp=lambda n,k,v:n.props.update({k:v}))
sys.modules["pymxs"]=NS(runtime=rt,undo=lambda *a:nullcontext())
import scene as L


class Plane:
    kind="VRayLight"
    name="LGT_light_06"
    parent=None
    target=None
    def __init__(self):
        self.props={}
        self.multiplier=30.
        self._units=0

    @property
    def normalizeColor(self):
        return self._units

    @normalizeColor.setter
    def normalizeColor(self,v):
        if v!=self._units:
            # Synthetic conversion using the observed ratio, never used in production.
            self.multiplier *= 2196193/2500
            self._units=v


def check():
    params=dict(multiplier=2500.,size0=.35,size1=1.,normalizeColor=3,temperature=20000.)
    light=dict(id="06",name=Plane.name,params=params)
    rig=dict(name="AMB",lights=[light],version=1)
    n=Plane()
    L.node_by_id=lambda uid:n
    L.get_excluded=lambda name:[]
    L.sync(rig)
    assert n.multiplier==2500.,n.multiplier
    n.normalizeColor=0
    n.multiplier=17.
    L.set_overrides(n,["multiplier"])
    L.sync(rig)
    assert n.multiplier==17. and n.normalizeColor==3
    L.set_overrides(n,["multiplier","transform","temperature"])
    n.temperature=8500
    n.multiplier=2196193.
    L.restore_group(rig,{"06"},"intensity")
    assert n.multiplier==2500 and n.temperature==8500
    assert set(L.get_overrides(n))=={"transform","temperature"}
    n=Plane()
    L.import_light(dict(light=light,values_only=True),"AMB",[])
    assert n.multiplier==2500.
    n=Plane()
    L.write_light(n,dict(reversed(list(params.items()))),[])
    assert n.multiplier==2500.
    rt.setProperty=lambda obj,k,v:setattr(obj,k,500. if k=="multiplier" else v)
    try:
        L.write_light(n,{"multiplier":100.},[])
    except RuntimeError as exc:
        assert n.name in str(exc) and "500" in str(exc)
    else:
        raise AssertionError("A clamped multiplier was accepted")
    print("PASS VRayLight ordering, local override, intensity restore, import and verification")


if __name__=="__main__":
    check()
