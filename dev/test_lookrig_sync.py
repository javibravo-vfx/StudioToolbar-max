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
rt.maxFilePath=rt.maxFileName=""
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
    assert len(S.recovery_plan(rig)[0])==1          # assigned here, the source .max stays
    rt.objects[0].kind="Mesh"
    rt.objects[0].props['lookrig_asset']='foreign'
    assert not S.recovery_plan(rig)[0]
    print('PASS',len(matches),len(base.keys()-shot.keys()),len(shot.keys()-base.keys()))
if __name__=="__main__":
    test({"A":"paint","B":"paint","C":"Glass"},{"A":"paint","B":"paint","C":"Glass","extra":"Glass"})
    for f in sys.argv[2:]:
        test(json.loads(Path(sys.argv[1]).read_text()),json.loads(Path(f).read_text()))


def test_max_undo():
    import io
    from unittest.mock import patch

    @contextlib.contextmanager
    def max_undo(*args):
        with contextlib.suppress(Exception):
            yield

    def store(n, k, v, quoteStrings):
        assert quoteStrings == (k == S.UP_ID)
        if n.name == "B" and k == S.UP_ID:
            raise RuntimeError("read only")
        n.props[k] = v

    def literal(n, k, asString):
        assert asString is True
        return n.props.get(k)

    ids = ["000000000123", "12345678901f"]
    rig = dict(name="ERSO_AMB", objects=[dict(id=i, name=n, material="paint")
                                       for i, n in zip(ids, "AB")], materials={})
    rt.objects = [node(n, "fbx") for n in "AB"]
    rt.objects[0].props["keep"] = "original"
    before = [dict(o.props) for o in rt.objects]
    with patch.object(S.pymxs, "undo", max_undo), patch.object(rt, "getUserPropVal", literal, create=True), \
            patch.object(rt, "setUserPropVal", store, create=True), \
            patch.object(S, "load_matlib", lambda p: {"paint": NS(name="paint")}):
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                S.sync(rig, "test.json", recover=set(ids))
        except RuntimeError as error:
            assert "2/2 (B): read only" in str(error)
            assert "Traceback" in output.getvalue()
        else:
            raise AssertionError("Max suppressed the original failure")
        assert before == [o.props for o in rt.objects]
        rt.setUserPropVal = lambda n,k,v,quoteStrings: n.props.update({k:v})
        S.sync(rig, "test.json", recover=set(ids))
        assert [o["id"] for o in S.read_objects("ERSO_AMB")] == ids
        assert rt.objects[0].props["keep"] == "original"
    print("PASS literal IDs, undo suppression and rollback")


if __name__ == "__main__":
    test_max_undo()


def test_converted_ids():
    from unittest.mock import patch
    cases = [
        ("2312308e8728","inf"), ("5899133f21f8","5899154f"),
        ("8f4943717e9f","-1.07374e+07f"), ("47f021850702","47f"),
        ("6f40563e5045","6f"), ("2e7784459239","0.0"),
        ("144f5175f8f6","5327f"), ("999837568561","999837597696.0"),
        ("41f40487f501","40528f"), ("31016840f216","9.542e+06f"),
        ("9248032316f4","-7.62221e+06f"), ("03243901d002","324390100.0"),
        ("715065024104","715064999936.0"), ("608930f87728","608930f")]
    assert S.new_id().startswith("lr_")
    rows = [dict(id=uid,name="Geo"+str(i),material="metal") for i,(uid,_) in enumerate(cases)]
    rig = dict(name="Car",objects=rows)
    rt.objects = [node(r["name"],"metal") for r in rows]
    mats = [o.material for o in rt.objects]
    for i,o in enumerate(rt.objects):
        o.handle=i
        o.props={S.UP_ASSET:"Car",S.UP_ID:cases[i][1]}
    def plan():
        return S.converted_id_plan(rig,S.recovery_plan(rig)[1])
    first = rt.objects[0]
    def buf(n):
        return 'other = 23\r\nlookrig_id = ' + n.props[S.UP_ID]
    with patch.object(rt,"getUserPropBuffer",buf):
        first.props[S.UP_ID] = cases[0][0]
        with patch.object(rt,"getUserProp",lambda n,k:"inf" if k==S.UP_ID else "Car"):
            assert S.get_tag(first,S.UP_ID)==cases[0][0]
            first.props[S.UP_ID] = '"'+cases[0][0]+'"'
            assert S.get_tag(first,S.UP_ID)==cases[0][0]
    first.props[S.UP_ID]="inf"
    preview=plan()
    assert len(preview)==len(cases)
    rig["version"]=10
    baseline=dict(rig,version=9)
    def cross(prior):
        return S.converted_id_plan(rig,S.recovery_plan(rig)[1],dict(baseline,objects=prior))
    assert cross(rows)==preview
    legacy=[dict(r,id=old) for r,(_,old) in zip(rows,cases)]
    assert cross(legacy)==preview
    assert len(cross(legacy+[dict(legacy[0],name="Other")]))==len(cases)-1
    assert len(cross(legacy+[dict(rows[0],name="Other")]))==len(cases)-1
    assert len(cross([dict(legacy[0],id="1.0")]+legacy[1:]))==len(cases)-1
    with patch.object(S,"get_overrides",lambda a:dict(assign=["inf"],mats={})):
        assert len(cross(legacy))==len(cases)-1
    assert len(cross(rows[1:]))==len(cases)-1
    assert len(cross(rows+[rows[0]]))==len(cases)-1
    assert len(cross([dict(rows[0],id="other")]+rows[1:]))==len(cases)-1
    with patch.object(S,"get_overrides",lambda a:dict(assign=[rows[0]["id"]],mats={})):
        assert len(cross(rows))==len(cases)-1
    first.props[S.UP_ID]="abcdefgh1234"
    assert len(plan())==len(cases)-1
    first.props[S.UP_ID]="inf"
    first.kind="XRefObject"
    assert len(plan())==len(cases)-1
    first.kind="Mesh"
    first.material.name="custom"
    assert len(plan())==len(cases)-1
    first.material.name="metal"
    rt.objects.append(node(first.name,"metal"))
    assert len(plan())==len(cases)-1
    rt.objects.pop()
    first.handle=99
    try:
        S.repair_converted_ids(rig,preview)
        raise AssertionError("stale preview")
    except ValueError:
        pass
    first.handle=0
    def store(n,k,v):
        if n.handle==2:
            raise RuntimeError("locked")
        n.props[k]=v
    with patch.object(rt,"setUserProp",store):
        try:
            S.repair_converted_ids(rig,preview)
            raise AssertionError("locked")
        except RuntimeError:
            assert plan()==preview
    # Reproduce the full shot counts, including two genuinely absent parts.
    extra=[dict(name="Part"+str(i),id="lr_"+str(i),material="metal") for i in range(440)]
    for i,r in enumerate(extra[:438]):
        o=node(r["name"],"metal")
        o.handle=100+i
        if i<405:
            o.props={S.UP_ASSET:"Car",S.UP_ID:r["id"]}
        rt.objects.append(o)
    rig["objects"]=rows+extra
    prior=dict(baseline,version=5,objects=legacy+extra[:405])
    matches,skipped,linked=S.recovery_plan(rig)
    assert (linked,len(matches),len(skipped))==(405,33,14)
    S.repair_converted_ids(rig,preview,prior)
    assert not plan() and S.recovery_plan(rig)[2]==419
    log=[]
    S._relink(rig,set(matches),log,[])
    assert S.recovery_plan(rig)==({},[],452)
    assert not any(line.strip().startswith("!") for line in log)
    assert all(o.material is m for o,m in zip(rt.objects,mats))
    print("PASS raw/quoted ID, 14 legacy numeric/time IDs (v005 and v009 to v010), duplicate, XRef, rollback, stale preview, material identity")


if __name__=="__main__":
    test_converted_ids()
