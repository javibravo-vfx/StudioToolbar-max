"""Fake V-Ray + Max render elements, real profile files and switching engine."""

from test_rig_workflow import L as s, rt, NS, tempfile
import render_profiles as P
from unittest.mock import patch


def test(folder):
    files = {}
    passes = []
    ctx = dict(project_dir=folder, seq="105", shot="2500")
    project = {
        "plate": [3840, 2160, 1.0],
        "final": {"by": "width", "value": 2500},
        "preview": {"size": {"by": "width", "value": 1920}},
    }

    class AO:
        enabled = True
        kind = "AO"
        elementName = "AO"

    mgr = NS(
        active=True,
        GetElementsActive=lambda: mgr.active,
        SetElementsActive=lambda flag: setattr(mgr, "active", flag),
        NumRenderElements=lambda: len(passes),
        GetRenderElement=passes.__getitem__,
        AddRenderElement=passes.append,
    )
    renderer = NS(
        kind="VRay",
        moblur_on=True,
        moblur_duration=0.5,
        moblur_intervalCenter=0.1,
        samples=12,
        outputFile="skip",
    )
    rt.maxOps = NS(GetCurRenderElementMgr=lambda: mgr)
    rt.renderers = NS(current=renderer)
    rt.AO = AO
    rt.getPropNames = lambda o: list(vars(o))
    rt.renderWidth, rt.renderHeight, rt.renderPixelAspect = 2500, 1406, 1.0
    s._file_prop = lambda key, d="": files.get(key, d)
    s._set_file_prop = lambda key, v: files.update({key: v})
    s.overscan_camera = lambda: None
    assert P.mb_key("moblur_on") and not P.mb_key("moblur_duration")
    with patch.object(rt, "getPropNames", lambda o: ["motionBlur"]):
        assert P.motion(s) == ("moblur_on", True)
        assert P.capture(s)["render"]["renderer"]["moblur_on"] is True
    with patch.object(rt, "renderers", NS(current=NS(cam_mbOn=True))):
        assert P.motion(s) == ("cam_mbOn", True)
    with patch.object(rt, "renderers", NS(current=NS(moblur_duration=1))):
        assert P.motion(s) == (None, None)
    calls = []
    dialog = NS(isOpen=lambda: True, commit=lambda: calls.append("commit"), update=lambda: calls.append("update"))
    with patch.object(rt, "renderSceneDialog", dialog, create=True):
        P.toggle(s, False)
        assert not renderer.moblur_on
        P.toggle(s, True)
        assert renderer.moblur_on and calls == ["commit", "update"] * 2
    assert renderer.moblur_duration == 0.5 and renderer.moblur_intervalCenter == 0.1
    name = "ERSO 5027"
    assert P.publish_live(s, ctx, name, "base", 0) == [name, 1]
    P.switch(s, project, "preview", ctx)
    s.toggle_preview_passes(True)
    renderer.samples = 4
    passes.append(AO())
    assert P.publish_live(s, ctx, name, "draft", 0) == [name, 1]
    pair = P.shot_pins(ctx, "2500")
    assert len(pair) == 2
    data = P.load(ctx, "preview", pair["preview"])
    assert "outputFile" not in data["frame"]["render"]["renderer"]
    assert data["frame"]["render"]["renderer"]["moblur_duration"] == 0.5
    P.switch(s, project, "final", ctx)
    assert renderer.samples == 12 and not passes[0].enabled
    P.switch(s, project, "preview", ctx)
    assert renderer.samples == 4 and passes[0].enabled and renderer.moblur_on
    other = {}
    for shot in ("2700", "3100"):
        files = {}
        passes.clear()
        ctx["shot"] = shot
        renderer.moblur_on = False
        renderer.samples = 9
        P.sync(s, ctx, pair)
        assert renderer.moblur_on and renderer.samples == 12
        P.switch(s, project, "preview", ctx)
        assert renderer.moblur_on and renderer.samples == 4 and passes[0].enabled
        if shot == "2700":
            P.toggle(s, False)
            assert not renderer.moblur_on
            other = files
    renderer.samples = 6
    renderer.moblur_duration = 0.8
    assert P.publish_live(s, ctx, name, "upgrade", 1) == [name, 2]
    assert P.versions(ctx, name, "final") == [1]
    assert P.shot_pins(ctx, "2700") == pair
    try:
        P.publish_live(s, ctx, name, "stale", 1)
    except ValueError:
        pass
    else:
        raise AssertionError("stale publication")
    files = other
    ctx["shot"] = "2700"
    renderer.moblur_on = False
    renderer.samples = 4
    assert P.state(s)["pins"] == pair
    P.sync(s, ctx, {"preview": [name, 2]})
    assert not renderer.moblur_on and renderer.samples == 6
    P.switch(s, project, "final", ctx)
    assert renderer.moblur_on and renderer.samples == 12
    P.switch(s, project, "preview", ctx)
    assert not renderer.moblur_on and renderer.samples == 6
    P.sync(s, ctx, {"preview": [name, 2]}, ["r:moblur_on"], True)
    assert renderer.moblur_on and "preview" not in P.state(s)["mb"]
    P.sync(s, ctx, {"preview": [name, 1]})
    assert renderer.samples == 4 and renderer.moblur_duration == 0.5
    assert P.versions(ctx, name, "preview") == [2, 1]
    print(
        "PASS 2500 to 2700/3100, isolated Preview and Final versions, MB, passes, update, rollback and stale writer"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        test(folder)
