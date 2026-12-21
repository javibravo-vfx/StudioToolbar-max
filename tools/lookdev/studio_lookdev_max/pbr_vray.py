"""V-Ray adapter. Build disconnected, then expose the finished graph in its own Slate view."""
import re


def _key(s):
    return re.sub("[^a-z0-9]", "", str(s).lower())


def put(rt, obj, names, value, required=True):
    props = {_key(p): str(p).lstrip("#") for p in rt.getPropNames(obj)}
    for alias in names.split():
        prop = props.get(_key(alias))
        if prop:
            try:
                rt.setProperty(obj, prop, value)
                actual = rt.getProperty(obj, prop)
                if isinstance(value, (int, bool)) and actual != value:
                    raise ValueError("expected %s, got %s" % (value, actual))
                if actual is None:
                    raise ValueError("empty value")
            except Exception as exc:
                raise RuntimeError("%s / %s: %s" % (obj.name, prop, exc)) from exc
            return True
    if required:
        print("[Lookdev Rig] %s properties:" % obj.name, list(props.values()))
        raise RuntimeError("%s has no %s property. See F11 for available properties." % (obj.name,names))
    return False


def make(rt, *names):
    for name in names:
        ctor = getattr(rt,name,None)
        if ctor is not None:
            return ctor()
    raise RuntimeError("V-Ray class unavailable: "+names[0]+". Check the V-Ray installation.")


def build(rt, name, paths, flip, height):
    mat = make(rt, "VRayMtl")
    mat.name = name
    warnings = set()
    put(rt,mat,"reflection reflect",rt.color(255,255,255))
    put(rt,mat,"reflection_fresnel fresnel",True,False)
    put(rt,mat,"refraction_ior",1.5,False)
    put(rt,mat,"reflection_ior fresnel_ior",1.5,False)
    maps = {}
    for channel,path in paths.items():
        tex = make(rt, "VRayBitmap","VRayHDRI")
        tex.name = name+"_"+channel
        put(rt,tex,"HDRIMapName filename",path)
        color = channel == "BaseColor"
        srgb = color and not path.lower().endswith((".exr",".hdr"))
        put(rt,tex,"color_space transfer_function",2 if srgb else 0)
        if not put(rt,tex,"rgb_color_space rgb_primaries color_space_primaries",1 if srgb else 3,False):
            warnings.add("Check bitmap RGB primaries in this V-Ray version (sRGB for color PNGs, Raw for data).")
        put(rt,tex,"map_channel",1,False)
        maps[channel] = tex

    if "Roughness" in maps:
        put(rt,mat,"brdf_useRoughness useRoughness",True)
    for ch,prop in (("BaseColor","texmap_diffuse texmap_basecolor"),
                    ("Roughness","texmap_reflectionGlossiness texmap_reflectionRoughness"),
                    ("Metallic","texmap_metalness texmap_metallic"),("Opacity","texmap_opacity")):
        if ch in maps:
            put(rt,mat,prop,maps[ch])
            put(rt,mat,prop.split()[0]+"_on",True,False)
    if "Normal" in maps:
        normal = make(rt,"VRayNormalMap")
        normal.name = name+"_NormalBump"
        put(rt,normal,"normal_map normal_texmap",maps["Normal"])
        put(rt,normal,"flip_green flip_y",flip)
        put(rt,normal,"normal_amount normal_map_amount",1.0,False)
        if "Height" in maps:
            put(rt,normal,"bump_map bump_texmap",maps["Height"])
            put(rt,normal,"bump_amount bump_map_amount bump_mult",height)
        maps["NormalBump"] = normal
        put(rt,mat,"texmap_bump",normal)
        put(rt,mat,"texmap_bump_multiplier",100.0)
    elif "Height" in maps:
        put(rt,mat,"texmap_bump",maps["Height"])
        put(rt,mat,"texmap_bump_multiplier",height*100)
    if "Normal" in maps or "Height" in maps:
        put(rt,mat,"texmap_bump_on",True,False)
    return mat, maps, sorted(warnings)


def slate(rt, mat, maps):
    # Pass references as arguments. No user text is evaluated as MAXScript.
    create = rt.execute("""(fn lookrigPbrNode v m x y = (
        local pos = point2 x y
        local n = v.GetNodeByRef m
        if n == undefined do n = v.CreateNode m &pos
        if n == undefined do throw "Slate could not create a node"
        n.position = pos
        true
    ))""")
    sme = rt.sme
    sme.Open()
    names = {str(sme.GetView(i).name).casefold() for i in range(1,sme.GetNumViews()+1)}
    title = mat.name
    i = 2
    while title.casefold() in names:
        title = "%s (%d)" % (mat.name,i)
        i += 1
    index = sme.CreateView(title)
    if not index or index < 1:
        raise RuntimeError("Cannot create Slate view.")
    try:
        sme.activeView = index
        view = sme.GetView(index)
        for i,(ch,tex) in enumerate(maps.items()):
            x,y = (360,620) if ch=="NormalBump" else (0,i*220)
            create(view,tex,x,y)
        create(view,mat,720,0)
    except Exception:
        sme.DeleteView(index,False)
        raise
    try:
        view.ZoomExtents(type=rt.Name("all"))
        sme.SetMtlInParamEditor(mat)
    except Exception as exc:
        print("[Lookdev Rig] Slate framing:",exc)
    return title
