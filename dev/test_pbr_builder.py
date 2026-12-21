"""Run directly with Python. Real Qt, simulated V-Ray and Slate."""
import os
import sys
import types
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent / "tools/pbrbuilder"))
import PBRMaterialBuilder as sets
from PBRMaterialBuilder import Builder, W


def properties(names):
    return NS(**dict.fromkeys(names.split()))


class Runtime:
    sceneMaterials = []
    Name = staticmethod(str)
    VRayBitmap = staticmethod(lambda:properties("HDRIMapName color_space rgb_color_space map_channel"))
    VRayNormalMap = staticmethod(lambda:properties("normal_map bump_map normal_amount bump_amount flip_green"))
    VRayMtl = staticmethod(lambda:properties("reflection brdf_useRoughness texmap_diffuse texmap_reflectionGlossiness "
                            "texmap_metalness texmap_bump texmap_bump_multiplier"))
    getPropNames = staticmethod(lambda o:vars(o).keys())
    getProperty = staticmethod(getattr)
    setProperty = staticmethod(setattr)
    color = staticmethod(lambda *args:args)

    def __init__(self):
        self.nodes = []
        self.sme = NS(Open=lambda:None,GetNumViews=lambda:0,CreateView=lambda name:1,
                      GetView=lambda i:NS(ZoomExtents=lambda **kw:None),SetMtlInParamEditor=lambda m:None)

    def execute(self, code):
        return lambda view,obj,x,y:self.nodes.append(obj)


def test(folder):
    rt = Runtime()
    sys.modules["pymxs"] = NS(runtime=rt)
    b = Builder()
    b.engine.setCurrentText("V-Ray")
    b.folder.setText(str(folder))
    b.scan()
    assert b.go.isEnabled(), b.info.text()
    assert b.flip.isChecked()
    b.name.setText("My Test")
    b.settings = NS(setValue=lambda *a:None)
    b.build()
    assert b.created and len(rt.nodes)==7
    m = rt.nodes[-1]
    assert m.name=="My Test" and m.brdf_useRoughness
    assert m.texmap_diffuse.color_space==2 and m.texmap_diffuse.rgb_color_space==1
    assert m.texmap_reflectionGlossiness.color_space==0 and m.texmap_metalness.color_space==0
    assert m.texmap_bump.flip_green and m.texmap_bump.bump_amount==.1
    assert m.texmap_bump.normal_map.rgb_color_space==3 and m.texmap_bump.bump_map.color_space==0
    return m


class Tiles:
    def __init__(self):
        self.tiles = []
    def tileCount(self): return len(self.tiles)
    def addTile(self): self.tiles.append(NS())
    def setTileTexmap(self,i,t): self.tiles[i-1].tex = t
    def setTileUOffset(self,i,u): self.tiles[i-1].u = u
    def setTileVOffset(self,i,v): self.tiles[i-1].v = v
    def getTileUOffset(self,i): return self.tiles[i-1].u
    def getTileVOffset(self,i): return self.tiles[i-1].v


def native(folder):
    rt = Runtime()
    rt.VRayMtl = None
    rt.Physical_Material = lambda:properties("base_color_map roughness_map metalness_map")
    rt.MultiTile = Tiles
    rt.Bitmaptexture = rt.Normal_Bump = NS
    rt.openBitmap = lambda f,gamma: (f,gamma)
    sys.modules["pymxs"] = NS(runtime=rt)
    b = Builder()
    assert b.engine.count()==1 and b.engine.currentText()=="3ds Max Physical"
    b.settings = NS(setValue=lambda *a:None)
    b.folder.setText(str(folder))
    b.scan()
    b.build()
    mat = rt.nodes[-1]
    assert mat.bump_map.flipgreen and mat.bump_map.bump_spin == .1
    assert [(t.u,t.v) for t in mat.base_color_map.tiles]==[(0,0),(3,0)]
    assert mat.roughness_map.tiles[0].tex.bitmap[1]==1.0


def normal_tests():
    rt = Runtime()
    fields = ("normal_map normal_map_on normal_map_multiplier bump_map bump_map_on "
              "bump_map_multiplier map_channel flip_red flip_green swap_red_and_green "
              "map_rotation apply_gamma blue2Z_mapping_method")
    paths = {k:"AMB_Bumper_"+k+".1004.png" for k in ("BaseColor","Roughness","Normal","Height","Metallic")}
    for scale in (1.0,100.0):
        def normal():
            n = properties(fields)
            n.normal_map_multiplier = n.bump_map_multiplier = scale
            return n
        rt.VRayNormalMap = normal
        for amount in (0.0,.10,.37,1.0):
            m,maps,warnings = sets.build_vray(rt,"AMB_Bumper_MTL",paths,True,amount)
            n = m.texmap_bump
            assert not warnings and n.normal_map_on and n.bump_map_on and n.flip_green
            assert n.normal_map is maps["Normal"] and n.bump_map is maps["Height"]
            assert n.normal_map_multiplier == scale and n.bump_map_multiplier == scale*amount
            assert m.texmap_bump_multiplier == 100.0
    rt.VRayNormalMap = lambda:properties("normal_map normal_map_multiplier bump_map bump_map_on flip_green")
    m,maps,warnings = sets.build_vray(rt,"AMB_Bumper_MTL",paths,True,.1)
    assert warnings and m.texmap_bump.bump_map is maps["Height"]


def reflection_tests():
    rt = Runtime()
    rt.VRayMtl = lambda:properties("brdf_useRoughness texmap_reflection texmap_reflection_on texmap_reflection_multiplier "
                                  "texmap_reflectionGlossiness texmap_metalness texmap_diffuse "
                                  "texmap_bump texmap_bump_multiplier option_openPBRMode reflection_fresnel")
    paths = {k:k+".1004.png" for k in ("BaseColor","Roughness","Normal","Height","Metallic")}
    m,maps,warnings = sets.build_vray(rt,"AMB_Bumper_MTL",paths,True,.1)
    assert m.texmap_reflection is None and m.texmap_reflection_on is False
    assert warnings and m.texmap_bump.bump_map == maps["Height"]
    assert m.texmap_metalness is maps["Metallic"] and m.brdf_useRoughness
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for suffix in ("Reflection", "Reflect", "Refl", "Reflection_Color"):
            f = folder/("AMB_Bumper_"+suffix+".1004.png")
            f.touch()
            inputs = sets.resolve(sets.discover(folder))
            assert inputs == {"Reflection":str(f)}
            m,maps,warnings = sets.build_vray(rt,"AMB_Bumper_MTL",dict(paths,**inputs),True,.1)
            assert m.texmap_reflection is maps["Reflection"] and m.texmap_reflection_on
            assert m.texmap_reflection_multiplier==100 and not warnings
            assert m.texmap_reflectionGlossiness is maps["Roughness"]
            assert m.texmap_metalness is maps["Metallic"]
            f.unlink()
        for tile in ("1001","1004"):
            (folder/("Test_Reflection."+tile+".exr")).touch()
        inputs = sets.resolve(sets.discover(folder))
        m,_,warnings = sets.build_vray(rt,"Test",inputs,True,.1)
        assert m.texmap_reflection.HDRIMapName.endswith("Test_Reflection.<UDIM>.exr")
        assert m.texmap_reflection.color_space==0 and not warnings
    ctor = rt.VRayMtl
    def hidden():
        mat = ctor()
        mat.reflection = (0,0,0)
        return mat
    rt.VRayMtl = hidden
    rt.getPropNames = lambda obj:[k for k in vars(obj) if k!="reflection"]
    m,maps,warnings = sets.build_vray(rt,"AMB_Bumper_MTL",paths,True,.1)
    assert m.reflection==(255,255,255) and m.reflection_fresnel and not warnings
    assert m.texmap_reflection is None and m.texmap_reflection_on is False


if __name__ == "__main__":
    normal_tests()
    reflection_tests()
    app = W.QApplication([])
    def fail(*a):
        raise AssertionError(a)
    W.QMessageBox.warning = fail
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for sub in ("Set_Full","Paint","Full"):
            folder = root/sub
            folder.mkdir()
            for ch in ("BaseColor","Roughness","NormalGL","Metallic","Height"):
                for tile in ("1001","1004"):
                    if sub=="Full" and (ch not in ("BaseColor","Roughness") or tile=="1004"):
                        continue
                    (folder/("Test_%s.%s.png"%(ch,tile))).write_text(sub)
        native(root/"Set_Full")
        m = test(root/"Set_Full")
        assert m.texmap_diffuse.HDRIMapName==str(root/"Set_Full"/"Test_BaseColor.<UDIM>.png")
        assert not (root/"_LookdevUDIM").exists()
        mixed = test(root/"Full").texmap_diffuse.HDRIMapName
        assert Path(mixed.replace("<UDIM>","1001")).read_text()=="Full"
        assert Path(mixed.replace("<UDIM>","1004")).read_text()=="Paint"
        (folder/"Test_Albedo.1001.png").touch()
        try:
            sets.discover(folder)
        except ValueError:
            pass
        else:
            raise AssertionError("Duplicate accepted")
        (root/"Set_Full"/"Test_Height.1004.png").unlink()
        try:
            sets.discover(root/"Set_Full")
        except ValueError:
            pass
        else:
            raise AssertionError("Incomplete set accepted")
    for f in sys.argv[1:]:
        m = test(Path(f).resolve())
        print("Checked",m.texmap_diffuse.HDRIMapName)
    print("PASS")
