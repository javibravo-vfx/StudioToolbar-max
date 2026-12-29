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


def names_tests():
    """File names as the texture sites and Substance write them."""
    def read(files, which=None):
        with tempfile.TemporaryDirectory() as temp:
            for f in files.split():
                (Path(temp)/f).touch()
            p = sets.discover(temp, which)
        return p, {k:[x.name for x in v.values()] for k,v in p["maps"].items()}, {x.name for x,_ in p["unused"]}
    p,m,u = read("rock_diff_4k.jpg rock_nor_gl_4k.exr rock_rough_4k.exr rock_disp_4k.png rock_ao_4k.jpg")
    assert set(m)=={"BaseColor","Normal","Roughness","Height"} and p["normal"]=="gl" and p["prefix"]=="rock" and u=={"rock_ao_4k.jpg"}
    p,m,u = read("Bricks_2K-JPG_Color.jpg Bricks_2K-JPG_NormalGL.jpg Bricks_2K-JPG_NormalDX.jpg Bricks_2K-JPG_AmbientOcclusion.jpg")
    assert m["Normal"]==["Bricks_2K-JPG_NormalDX.jpg"] and p["dx"] and len(u)==2
    p,m,u = read("abc_4K_Albedo.jpg abc_4K_Normal.jpg abc_4K_Gloss.jpg abc_4K_Displacement.exr abc_4K_Bump.jpg abc_4K_Specular.jpg")
    assert m["Height"]==["abc_4K_Bump.jpg"] and m["Glossiness"] and p["normal"]=="" and u=={"abc_4K_Displacement.exr","abc_4K_Specular.jpg"}
    p,m,u = read("a_BaseColor.exr a_BaseColor.tx a_Roughness_v001.png a_Roughness_v002.png a_Gloss.png")
    assert m=={"BaseColor":["a_BaseColor.exr"],"Roughness":["a_Roughness_v002.png"]} and len(u)==3
    p,m,u = read("a_BaseColor.png a_Roughness.png a_Specular_Color.png a_Coat_Roughness.png a_Coat_Normal.png")
    assert set(m)=={"BaseColor","Roughness"} and len(p["sets"])==1 and len(u)==3
    p,m,u = read("coat_BaseColor.png coat_Roughness.png")
    assert len(m)==2 and not u, "an asset called coat"
    two = "door_BaseColor.png door_Roughness.png door_AO.png wall_BaseColor.png wall_Normal.png wall_Roughness.png"
    p,m,u = read(two)
    assert p["sets"]==["wall","door"] and p["prefix"]=="wall" and not u
    p,m,u = read(two,"door")
    assert m["BaseColor"]==["door_BaseColor.png"] and u=={"door_AO.png"}
    p,m,u = read("basecolor.png roughness.png")
    assert p["prefix"]=="" and len(m)==2


def gloss_tests():
    rt = Runtime()
    m,_,w = sets.build_vray(rt,"A",{"Glossiness":"a_gloss.png"},False,.1)
    assert m.brdf_useRoughness is False and m.texmap_reflectionGlossiness and m.texmap_reflectionGlossiness.color_space==0 and not w
    rt.Bitmaptexture = NS
    rt.openBitmap = lambda f,gamma: (f,gamma)
    rt.Physical_Material = lambda:properties("roughness_map roughness_inv")
    m,_,w = sets.build_physical(rt,"A",{"Glossiness":"a_gloss.png"},False,.1)
    assert m.roughness_inv is True and m.roughness_map.bitmap[1]==1.0 and not w


def window_tests(app):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    rt = Runtime()
    sys.modules["pymxs"] = NS(runtime=rt)
    with tempfile.TemporaryDirectory() as temp:
        for f in "door_BaseColor.png door_Roughness.png wall_BaseColor.png wall_Normal.png wall_Roughness.png".split():
            (Path(temp)/f).touch()
        b = sets.show()
        b.engine.setCurrentText("V-Ray")
        assert b.isVisible() and not b.isModal() and sets.show() is b
        QTest.keyClicks(b.folder,temp)
        QTest.keyClick(b.folder,QtCore.Qt.Key_Return)
        assert b.plan and not b.created and b.go.isEnabled(), "Enter in the folder reads it, and creates nothing"
        assert b.sets.isVisible() and b.sets.count()==2 and b.name.text()=="wall_MTL" and "check it" in b.flip_from.text()
        b.build()
        assert "wall_MTL" in b.note.text() and not b.go.isEnabled() and b.isVisible()
        b.sets.setCurrentIndex(1)
        b.sets.activated.emit(1)
        assert b.name.text()=="door_MTL" and b.go.isEnabled() and not b.flip.isEnabled() and not b.note.text()
        b.scan(True)
        assert b.plan["prefix"]=="door", "reading again stays in the set"
        Runtime.sceneMaterials = [NS(name="DOOR_mtl")]
        before = b.created
        b.build()
        assert b.created==before and "already" in b.note.text() and b.go.isEnabled()
        Runtime.sceneMaterials = []
        (Path(temp)/"door_Roughness.png").unlink()
        rt.VRayBitmap = None
        b.build()
        assert "V-Ray class" in b.note.text() and b.go.isEnabled() and app.overrideCursor() is None
        b.folder.setText(temp+"/nothing")
        assert not b.go.isEnabled() and b.plan is None
        closes = (lambda w: w.close(), lambda w: QTest.keyClick(w,QtCore.Qt.Key_Escape),
                  lambda w: next(x for x in w.findChildren(W.QPushButton) if x.text()=="Close").click())
        for close in closes:
            w = sets.show()
            assert w.isVisible()
            close(w)
            app.processEvents()
            assert not any(x.objectName()=="pbr_builder" and x.isVisible() for x in app.topLevelWidgets()), "the window closes"


if __name__ == "__main__":
    names_tests()
    gloss_tests()
    normal_tests()
    reflection_tests()
    app = W.QApplication([])
    def fail(*a):
        raise AssertionError(a)
    W.QMessageBox.warning = fail
    window_tests(app)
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
