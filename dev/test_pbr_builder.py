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


def openpbr_tests():
    rt = Runtime()
    rt.OpenPBR_Material = lambda:properties("base_color_map base_metalness_map specular_color_map specular_roughness_map geometry_opacity_map bump_map bump_map_amt")
    rt.Bitmaptexture = rt.Normal_Bump = NS
    rt.openBitmap = lambda f,gamma: (f,gamma)
    rt.Output = lambda: NS(output=NS(invert=False))
    rt.OSLMap = lambda: properties("Filename UDIM AutoGamma")
    rt.MultiTile = Tiles
    with tempfile.TemporaryDirectory() as temp:
        rt.execute = lambda code: temp
        paths = {k:temp+"/a_"+k+".<UDIM>.png" for k in ("BaseColor","Roughness","Metallic","Normal","Height")}
        for k in paths:
            (Path(temp)/("a_"+k+".1001.png")).touch()
        m,maps,w = sets.build_openpbr(rt,"A",paths,True,.2)
        assert len(w)==1 and m.base_color_map.tiles[0].u==0, "without the shader: Multi Tile, and it says so"
        (Path(temp)/"OSL").mkdir()
        (Path(temp)/"OSL/UberBitmap2.osl").touch()
        m,maps,w = sets.build_openpbr(rt,"A",paths,True,.2)
        assert not w and m.base_color_map.Filename==paths["BaseColor"] and m.base_color_map.UDIM==1
        assert m.base_color_map.AutoGamma==1 and m.specular_roughness_map.AutoGamma==0 and m.base_metalness_map is maps["Metallic"]
        assert m.bump_map.flipgreen and m.bump_map.bump_spin==.2 and m.bump_map.normal_map is maps["Normal"] and m.bump_map_amt==1.0
    m,maps,w = sets.build_openpbr(rt,"A",{"Glossiness":"a_gloss.png"},False,.1)
    assert m.specular_roughness_map.output.invert and m.specular_roughness_map.map1 is maps["Glossiness"] and not w


def materialx_tests():
    import xml.etree.ElementTree as ET
    def read(paths, opengl, name="AMB Body-MTL"):
        root = ET.fromstring(sets.materialx(name,{k:"/t/set/"+v for k,v in paths.items()},opengl,"/t/set"))
        graph, surface = root.find("nodegraph"), root.find("open_pbr_surface")
        nodes = {n.get("name"):n for n in graph}
        assert len(nodes)==len(graph)
        for n in graph.iter("input"):                 # every link goes to a node of the same type
            if n.get("nodename"):
                assert nodes[n.get("nodename")].get("type")==n.get("type")
        for i in surface:
            out = nodes[i.get("output")]
            assert i.get("nodegraph")==graph.get("name") and out.get("type")==i.get("type")==nodes[out.get("nodename")].get("type")
        assert root.find("surfacematerial")[0].get("nodename")==surface.get("name")
        return nodes, {i.get("name") for i in surface}, root.find("surfacematerial").get("name")
    full = dict(BaseColor="a.<UDIM>.png",Roughness="r.exr",Metallic="m.png",Normal="n.png",Height="h.png",Opacity="o.png")
    nodes,slots,name = read(full,True)
    assert name=="AMB_Body_MTL" and slots=={"base_color","specular_roughness","base_metalness","geometry_normal","geometry_opacity"}
    assert nodes["BaseColor"][0].get("value")=="a.<UDIM>.png" and nodes["BaseColor"][0].get("colorspace")=="srgb_texture"
    assert nodes["Roughness"][0].get("colorspace") is None and "Normal_flip" not in nodes
    root = ET.fromstring(sets.materialx("A",{"Roughness":sets.Part("/t/o.png",1),"Metallic":sets.Part("/t/o.png",2),"Emissive":"/t/e.png"},True,"/t",2.0))
    assert [i.get("value") for n in root.find("nodegraph").findall("extract") for i in n if i.get("name")=="index"]==["2","1"]
    assert len(root.find("nodegraph").findall("image"))==2 and {i.get("value") for i in root.find("open_pbr_surface")} >= {"2000"}
    nodes,slots,_ = read(dict(BaseColor="a.exr",Glossiness="g.png",Normal="n.png"),False)
    assert nodes["BaseColor"][0].get("colorspace")=="none" and "Normal_flip" in nodes and nodes["Glossiness_invert"].tag=="invert"
    assert read(dict(BaseColor="a.png"),True,"2door")[2]=="_2door"


def packed_tests():
    def read(files, which=None):
        with tempfile.TemporaryDirectory() as temp:
            for f in files.split():
                (Path(temp)/f).touch()
            p = sets.discover(temp, which)
            return p, sets.resolve(p), {x.name:w for x,w in p["unused"]}
    p,r,u = read("a_BaseColor.png a_ORM.png a_Emissive_Color.png a_NormalDX.png")
    assert p["parts"]=={"Roughness":1,"Metallic":2} and r["Roughness"].part==1 and r["Roughness"].endswith("a_ORM.png") and "Emissive" in r and not u
    assert list(r)==["BaseColor","Roughness","Metallic","Normal","Emissive"]
    p,r,u = read("rock_diff_2k.jpg rock_arm_2k.jpg rock_rough_2k.jpg")
    assert p["parts"]=={"Metallic":2} and not hasattr(r["Roughness"],"part"), "a map of its own wins"
    p,r,u = read("a_BaseColor.png a_RMA.png")
    assert p["parts"]=={"Roughness":0,"Metallic":1}
    p,r,u = read("a_ORM.png a_Roughness.png a_Metallic.png")
    assert not p["parts"] and "a_ORM.png" in u
    p,r,u = read("a_Occlusion_Roughness_Metallic.1001.png a_Occlusion_Roughness_Metallic.1002.png")
    assert p["prefix"]=="a" and "<UDIM>" in r["Metallic"] and r["Metallic"].part==2
    rt = Runtime()
    rt.ColorCorrection = lambda: properties("map rewireMode rewireR rewireG rewireB")
    rt.VRayMtl = lambda: NS(**vars(Runtime.VRayMtl()), texmap_self_illumination=None, selfIllumination_multiplier=1.0)
    paths = {"Roughness":sets.Part("o.png",1),"Metallic":sets.Part("o.png",2),"Emissive":"e.png"}
    m,maps,w = sets.build_vray(rt,"A",paths,False,.1,3.0)
    cc = m.texmap_reflectionGlossiness
    assert cc.map is m.texmap_metalness.map is maps["Packed"] and cc.rewireMode==3 and (cc.rewireR,cc.rewireG,cc.rewireB)==(1,1,1)
    assert m.texmap_metalness.rewireR==2 and maps["Packed"].color_space==0 and m.brdf_useRoughness
    assert m.texmap_self_illumination is maps["Emissive"] and maps["Emissive"].color_space==2 and m.selfIllumination_multiplier==3.0
    rt.Bitmaptexture = NS
    rt.openBitmap = lambda f,gamma: (f,gamma)
    rt.Physical_Material = lambda: properties("roughness_map metalness_map emission emit_color_map emit_luminance")
    m,maps,w = sets.build_physical(rt,"A",paths,False,.1,2.0)
    assert m.emission==1.0 and m.emit_luminance==3000 and m.emit_color_map.filename=="e.png" and m.roughness_map.map.bitmap==("o.png",1.0)
    rt.OpenPBR_Material = lambda: properties("specular_roughness_map base_metalness_map emission_weight emission_color_map emission_luminance")
    m,maps,w = sets.build_openpbr(rt,"A",paths,False,.1,2.0)
    assert m.emission_weight==1.0 and m.emission_luminance==2000 and m.base_metalness_map.rewireB==2


def adjust_tests():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for f in "a_BaseColor.png a_ORM.png a_shiny.png a_bumps.1001.png a_bumps.1002.png a_dirs_NormalGL.png".split():
            (root/f).touch()
        plan = sets.discover(root,"a")
        names = lambda p: {k:[x.name for x in v.values()] for k,v in p["maps"].items()}
        p = sets.adjust(plan,{"Roughness":str(root/"a_shiny.png")})
        assert names(p)["Roughness"]==["a_shiny.png"] and p["parts"]=={"Metallic":2} and "a_ORM.png" not in {x.name for x,_ in p["unused"]}
        p = sets.adjust(plan,{"Glossiness":str(root/"a_shiny.png")})
        assert "Roughness" not in p["maps"] and p["maps"]["Glossiness"]
        p = sets.adjust(plan,{"Roughness":None,"Metallic":None})
        assert list(p["maps"])==["BaseColor"] and ("a_ORM.png","Turned off") in {(x.name,w) for x,w in p["unused"]}
        p = sets.adjust(plan,{"Height":str(root/"a_bumps.1001.png"),"Normal":str(root/"a_dirs_NormalGL.png")})
        assert list(p["maps"]["Height"])==["1001","1002"] and p["normal"]=="gl" and "<UDIM>" in sets.resolve(p)["Height"]
        assert names(plan)["Roughness"]==["a_ORM.png"] and "Height" not in plan["maps"], "the read one stays as it was"


def hand_and_all_tests(app):
    """The window: maps by hand, every set at once, and the selection."""
    import contextlib
    rt = Runtime()
    rt.GeometryClass = "geo"
    rt.superClassOf = lambda o: o.kind
    steps = []
    @contextlib.contextmanager
    def undo(on, name):
        steps.append(name)
        yield
    sys.modules["pymxs"] = NS(runtime=rt,undo=undo)
    class XRef:
        kind, name = "geo", "xref"
        __slots__ = ()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for f in "door_BaseColor.png door_Roughness.png door_NormalGL.png wall_BaseColor.png wall_dirt.png glass_Opacity.png".split():
            (root/f).touch()
        b = sets.show()
        b.engine.setCurrentText("V-Ray")
        b.settings = NS(setValue=lambda *a:None)
        b.take(root)
        app.processEvents()
        assert b.all.isVisible() and b.all.text()=="Create all (3)" and b.plan["prefix"]=="door" and not b.glow.isVisible()
        rows = lambda: {b.view.topLevelItem(i).data(0,sets.CHANNEL):b.view.topLevelItem(i) for i in range(b.view.topLevelItemCount())}
        texts = lambda ch: [a.text() for a in b.row_menu(rows()[ch]).actions() if a.text()]
        assert texts("Metallic")==["Choose file…"] and texts("Roughness")==["Choose file…","Leave it out"]
        next(a for a in b.row_menu(rows()["Roughness"]).actions() if a.text()=="Leave it out").trigger()
        assert "Roughness" not in b.plan["maps"] and "Back to automatic" in texts("Roughness") and "Use door_Roughness.png" in texts("Metallic")
        b.scan(True)
        assert "Roughness" not in b.plan["maps"], "reading again keeps the changes"
        b.pick("Roughness","")
        assert "Roughness" in b.plan["maps"] and b.flip.isChecked()
        b.scan(True,"wall")
        head = next(b.view.topLevelItem(i) for i in range(b.view.topLevelItemCount()) if b.view.topLevelItem(i).childCount())
        menu = b.row_menu(head.child(0))
        next(a for a in menu.actions() if a.text()=="Roughness").trigger()
        assert b.plan["maps"]["Roughness"][""].name=="wall_dirt.png" and b.row_menu(rows()["Normal"]) is not None
        b.scan(True,"door")
        b.build_all()
        mats = {n.name:n for n in rt.nodes if hasattr(n,"texmap_diffuse")}
        assert set(mats)=={"door_MTL","wall_MTL"}, "glass needs a slot this V-Ray doesn't have"
        assert mats["wall_MTL"].texmap_reflectionGlossiness.HDRIMapName.endswith("wall_dirt.png") and mats["door_MTL"].texmap_bump.flip_green
        assert "2 of 3" in b.note.text() and "glass_MTL" in b.note.text() and not b.all.isEnabled() and app.overrideCursor() is None
        assert not steps, "Create all doesn't touch the objects"
        box, lamp = NS(kind="geo",name="box",material=None), NS(kind="light",name="l",material=None)
        rt.selection = [box,lamp,XRef()]
        b.assign.setChecked(True)
        b.build()
        assert box.material.name=="door_MTL" and lamp.material is None and steps and "on 1 object" in b.note.text() and "didn't take it" in b.note.text()
        rt.selection = []
        b.name.setText("other")
        b.build()
        assert "Nothing selected" in b.note.text()
        b.assign.setChecked(False)
        b.close()
    with tempfile.TemporaryDirectory() as temp:
        for f in ("IMG_01.png","IMG_02.png"):
            (Path(temp)/f).touch()
        b = sets.show()
        b.settings = NS(setValue=lambda *a:None)
        b.take(temp)
        assert b.plan and not b.go.isEnabled() and not b.all.isEnabled() and "by hand" in b.info.text()
        b.pick("BaseColor",str(Path(temp)/"IMG_02.png"))
        assert b.go.isEnabled() and not b.picks.get("x")
        b.build()
        assert "1 map" in b.note.text()
        b.close()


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
        W.QFileDialog.getSaveFileName = staticmethod(lambda *a: (temp+"/wall",""))
        assert b.mtlx.isEnabled()
        b.mtlx.click()
        assert (Path(temp)/"wall.mtlx").read_text().count("wall_") and "wall.mtlx" in b.note.text()
        assert b.engine.findText("OpenPBR")<0, "only in a Max that has it"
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
    openpbr_tests()
    materialx_tests()
    packed_tests()
    adjust_tests()
    normal_tests()
    reflection_tests()
    app = W.QApplication([])
    def fail(*a):
        raise AssertionError(a)
    W.QMessageBox.warning = fail
    window_tests(app)
    hand_and_all_tests(app)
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
