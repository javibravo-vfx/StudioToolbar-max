"""Standalone test. Optional arguments: baseline and shot JSON name-to-material dictionaries."""
import contextlib
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace as NS

root = Path(__file__).resolve().parents[1]
pkg = types.ModuleType("standin")
pkg.__path__ = [str(root / "tools/lookdev/studio_lookdev_max"), str(Path(__file__).parent)]
sys.modules["standin"] = pkg
rt = NS(getProperty=getattr, classOf=lambda n: getattr(n,"kind","Physical"),
        GeometryClass="mesh", shape="shape", superClassOf=lambda o:"mesh",
        getUserProp=lambda n,k:n.props.get(k), setUserProp=lambda n,k,v:n.props.update({k:v}),
        getUserPropBuffer=lambda n:json.dumps(n.props), setUserPropBuffer=lambda n,v:setattr(n,"props",json.loads(v)))
sys.modules["pymxs"] = NS(runtime=rt, undo=lambda *a:contextlib.nullcontext())
try:
    import rig as R
except ImportError:
    R=NS(safe_name=str, matlib_path=str, mat_changes=lambda a,b:([],a!=b),plan_values=lambda *a:{})
sys.modules["studio_shading"] = NS(rig=R)
from standin import shading as S
S.get_overrides=lambda a:dict(assign=[],mats={})
S.read_material=lambda m:{"class":m.kind,"params":{}}

def node(name, mat):
    return NS(name=name,props={},material=NS(name=mat,kind="FBX"),kind="Mesh")

def test(base, shot):
    lib={v:NS(name=v,kind="VRayMtl") for v in base.values()}
    rig=dict(name="ERSO_AMB",version=5,objects=[dict(id="id"+str(i),name=k,material=v)
             for i,(k,v) in enumerate(base.items())],materials={k:S.read_material(v) for k,v in lib.items()})
    rt.objects=[node(k,v) for k,v in shot.items()]
    unrelated=node("foreign",next(iter(lib)))
    rt.objects.append(unrelated)
    matches,blocked,linked=S.recovery_plan(rig)
    assert len(matches)==len(base.keys()&shot.keys()) and not linked
    S.load_matlib=lambda p:{}
    try:
        S.sync(rig,'rig.json',recover=set(matches))
    except ValueError:
        assert not any(o.props for o in rt.objects)
    else:
        raise AssertionError("missing library accepted")
    S.load_matlib=lambda p:lib
    print(S.sync(rig,'rig.json',recover=set(matches))[2][0])
    for o in rt.objects:
        if o.name in base:
            assert o.material is lib[base[o.name]] and o.props["lookrig_asset"]=="ERSO_AMB"
        else:
            assert not o.props and o.material.kind=="FBX"
    before=[dict(o.props) for o in rt.objects]
    assert not S.recovery_plan(rig)[0]
    assert S.sync(rig,'rig.json')[:2]==(0,0)
    assert before==[o.props for o in rt.objects]
    if hasattr(R,'diff'):
        objs,flat,_=S.read_asset(rig['name'])
        diff=R.diff(rig,objs,flat)
        assert sum(r['status']=='missing' for r in diff['objects'])==len(base.keys()-shot.keys())
        assert not [r for r in diff['materials'] if r['status']!='ok']
    for o in rt.objects:
        if o.name in base:
            o.material=NS(name=base[o.name],kind="old")
    S.sync(rig,'rig.json')
    assert unrelated.material.kind=="FBX"
    assert all(o.material is lib[base[o.name]] for o in rt.objects if o.name in base)
    n=next(iter(base))
    rt.objects=[node(n,'a'),node(n.upper(),'b')]
    assert not S.recovery_plan(rig)[0]
    rt.objects.pop()
    rt.objects[0].kind="XRefObject"
    assert not S.recovery_plan(rig)[0]
    rt.objects[0].kind="Mesh"
    rt.objects[0].props['lookrig_asset']='foreign'
    assert not S.recovery_plan(rig)[0]
    print('PASS',len(matches),len(base.keys()-shot.keys()),len(shot.keys()-base.keys()))
if __name__=="__main__":
    test({"A":"paint","B":"paint","C":"Glass"},{"A":"paint","B":"paint","C":"Glass","extra":"Glass"})
    for f in sys.argv[2:]:
        test(json.loads(Path(sys.argv[1]).read_text()),json.loads(Path(f).read_text()))
