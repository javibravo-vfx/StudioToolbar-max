"""Offline regression for mixed rigs. Same shared/python dependency as the other Max tests."""

from test_rig_workflow import L, rt, NS, shift, Path, tempfile, W
from PySide6 import QtCore, QtGui
import copy, sys, types, os, json

folder = Path(__file__).resolve().parent
pkg = types.ModuleType("studio_lightrig_max")
pkg.__path__ = [
    str(folder if (folder / "mix.py").exists() else folder.parent / "tools/lightrig/studio_lightrig_max")
]
sys.modules[pkg.__name__] = pkg
from studio_lightrig_max import mix, panel


class Light:
    kind = "VRayLight"

    def __init__(self):
        self.handle = max([n.handle for n in nodes] + [0]) + 1
        self.name = "temp"
        self.layer = NS(name="Current")
        self.multiplier = 1.0
        self.temperature = 5000.0
        self.normalizeColor = 0
        self.on = True
        self.isNodeHidden = False
        self.transform = shift(0)
        self.target = self.parent = None
        self.children = []
        self.props = {}
        nodes.append(self)


class Hold:
    prior = None

    def Holding(self):
        return self.prior is not None

    def Begin(self):
        self.prior = copy.deepcopy(nodes)

    def Accept(self, label):
        self.prior = None

    def Cancel(self):
        nodes[:] = self.prior
        self.prior = None


nodes = []
props = {}
rt.theHold = Hold()
rt.VRayLight = Light
rt.getNodeByName = lambda name, **k: next((n for n in nodes if n.name == name), None)
rt.isValidNode = lambda n: n in nodes
rt.delete = nodes.remove
rt.maxFileName = "3100.max"
rt.maxFilePath = "scene/"
rt.select = lambda n: None


def duplicate(n):
    dup = copy.deepcopy(n)
    dup.handle = max(n.handle for n in nodes) + 1
    nodes.append(dup)
    return dup


rt.copy = duplicate
rt.getPropNames = lambda n: ["on", "multiplier", "temperature", "normalizeColor"]
L.all_light_nodes = lambda: nodes
L.is_light = lambda n: True
L._file_prop = lambda k, d="": props.get(k, d)
L._set_file_prop = lambda k, v: props.update({k: v})
L.move_to_layer = lambda n, layer: setattr(n.layer, "name", layer)


def publish(root, rig, values):
    data = []
    for i, value in enumerate(values):
        data.append(
            dict(
                id=str(i),
                name="Lamp" + str(i),
                layer="LGT_" + rig,
                transform=L._matrix(shift(i)),
                params=dict(on=i == 0, temperature=5000.0, multiplier=value, normalizeColor=3),
                **{"class": "VRayLight"},
            )
        )
    L.R.save_rig(root, L.R.new_rig(rig, data))


def check(root):
    def read():
        return mix.SceneMix(L, root)

    publish(root, "A", [1.0, 2.0])
    publish(root, "B", [10.0, 20.0])
    legacy = Light()
    legacy.name = "Lamp0"
    legacy.props = {L.UP_ID: "0", L.UP_RIG: "A", L.UP_VER: "1"}
    a = read().import_lights("A", 1, ["0", "1"])
    b = read().import_lights("B", 1, ["0"], True)
    c = read().import_lights("A", 1, ["0"])
    m = read()
    assert len(nodes) == 5 and len(set(n.name for n in nodes)) == 5
    assert c != a and len(m.groups) == 3 and len(L.read_lights()) == 1
    assert all(r["status"] == "OK" for r in m.rows.values() if r["gid"]), m.rows
    assert not nodes[3].on
    m.mute(a)
    assert [n.on for n in nodes] == [True, False, False, False, True]
    read().mute(a)
    assert [n.on for n in nodes] == [True, True, False, False, True]
    first, second = read().groups[a]["items"]
    nodes[1].multiplier = 234.0
    publish(root, "A", [6.0, 9.0])
    m = read()
    assert m.rows[first]["keys"] == ["multiplier"]
    m.apply([m.rows[first], m.rows[second]], "update")
    assert [n.multiplier for n in nodes] == [1.0, 234.0, 9.0, 10.0, 1.0]
    m = read()
    assert m.rows[first]["version"] == 2 and m.rows[first]["status"] == "Override"
    nodes[1].temperature = 3000.0
    m = read()
    m.apply([m.rows[first]], "color")
    assert nodes[1].multiplier == 234.0 and nodes[1].temperature == 5000.0
    m = read()
    m.apply([m.rows[first]], "intensity")
    assert nodes[1].multiplier == 6.0
    m = read()
    m.duplicate([m.rows[first]])
    assert not L.get_tag(nodes[-1], L.UP_RIG)
    m = read()
    m.detach([m.rows[second]], "remove")
    assert second not in read().rows and len(nodes) == 5
    nodes.pop(1)
    m = read()
    assert m.rows[first]["status"] == "Missing"
    m.repair([m.rows[first]])
    m = read()
    assert m.rows[first]["status"] == "OK"
    m.detach([m.rows[first]], "change", ("B", 1, "1"))
    assert a not in read().groups and nodes[-1].multiplier == 6.0
    m = read()
    m.detach([m.rows[next(iter(m.groups[b]["items"]))]], "local")
    assert b not in read().groups and nodes[1].on
    old = copy.deepcopy(props)
    total = len(nodes)
    m = read()
    m.library("A", 2)["1"]["class"] = "NoPlugin"
    try:
        m.import_lights("A", 2, ["0", "1"])
        assert False
    except RuntimeError:
        pass
    assert len(nodes) == total and old == props
    m = read()
    classic = [r for r in m.rows.values() if r["status"] == "Classic"]
    group = m.adopt(classic, "3100")
    assert "0" in L.get_excluded("A") and group in read().groups
    assert len(nodes) == total
    print("PASS classic adoption without duplication")
    print(
        "PASS multi-instance import, mute, update, restores, duplicate, removal, repair, detach, rollback"
    )


def interface(root):
    app = W.QApplication.instance() or W.QApplication([])

    class Base(W.QDialog):
        def __init__(self, *a):
            super().__init__()
            self.outer = W.QVBoxLayout(self)
            self.foot = W.QHBoxLayout()

        def card(self, *a):
            box = W.QVBoxLayout()
            self.outer.addLayout(box)
            return box

        def flat_button(self, name, fn, *a):
            btn = W.QPushButton(name)
            btn.clicked.connect(fn)
            return btn

        main_button = flat_button
        label = lambda self, s, *a: W.QLabel(s)

    scope = dict(
        os=os,
        sys=sys,
        json=json,
        QtCore=QtCore,
        QtWidgets=W,
        QtGui=QtGui,
        PIPE_DIR=root,
        StmToolDialog=Base,
        IC_ACCENT="#4ec9c9",
        IC_ACCENT2="#d4b44a",
        G_LIGHTRIG="",
        rt=rt,
    )
    ui = folder / "ui.py"
    if not ui.exists():
        ui = folder.parent / "tools/lightrig/ui.py"
    exec(ui.read_text(encoding="utf8"), scope)
    Classic = scope["LightRigDialog"]
    Classic.MIX_ICON = ""
    Classic._context = lambda self: dict(shot="3100", root=root)
    sys.path.insert(0, str(folder.parent / "tools"))
    import stm_rig_ui

    scene = dict(resolution=[1920, 1080, 1.0], renderer={}, passes=[])
    L.read_render = lambda: copy.deepcopy(scene)
    L.overscan_camera = lambda: None

    def write(values, log, *args, **kwargs):
        if L.RR.RES in values:
            scene["resolution"] = list(values[L.RR.RES])
        return 0, len(values)

    L.write_render = write
    p = panel.build(Base, Classic, L, stm_rig_ui)()
    assert p.model, p.sum_lbl.text()
    assert [p.tabs.tabText(i).split()[0] for i in range(3)] == ["Lights", "Render", "Project"]
    p.project = {
        "plate": [1920, 1080, 1.0],
        "final": {"by": "pct", "value": 100},
        "preview": {"size": {"by": "pct", "value": 50}},
    }
    old = copy.deepcopy(props[mix.KEY])
    # Real Qt controls against a fake Render Setup with two same-name passes.
    from unittest.mock import patch
    elements = [NS(elementName=name, enabled=flag) for name,flag in
                (("AO", True), ("AO", False), ("Shot Light Select", True))]
    events = []
    manager = NS(active=True, NumRenderElements=lambda: len(elements), GetRenderElement=elements.__getitem__,
                 SetElementsActive=lambda on: setattr(manager,"active",on), GetElementsActive=lambda:manager.active)
    dialog = NS(isOpen=lambda:True, commit=lambda:events.append("commit"), update=lambda:events.append("update"))
    with patch.object(rt,"maxOps",NS(GetCurRenderElementMgr=lambda:manager),create=True), \
            patch.object(rt,"renderSceneDialog",dialog,create=True):
        p.btn_prev.click()
        assert not manager.active and not any(el.enabled for el in elements)
        assert events==["commit","update"]
        p.chk_pv_passes.click()
        assert manager.active and [e.enabled for e in elements]==[True,False,True]
        p.chk_pv_passes.click()
        assert not manager.active and not any(el.enabled for el in elements)
        manager.active=True
        p._refresh_render()
        assert "●" in p.sync_render_button.text()
        p.btn_prev.click()
        assert not manager.active
        p.btn_final.click()
        assert manager.active and [e.enabled for e in elements]==[True,False,True]
        manager.active=False
        p.chk_pv_passes.click()
        assert not manager.active
        p.btn_prev.click()
        assert manager.active
        p.btn_final.click()
        assert not manager.active
        p.chk_pv_passes.click()
    print("PASS pass master, mixed duplicate flags, Preview reapply, Final and open Render Setup")
    p.btn_prev.click()
    assert p.btn_prev.isChecked() and scene["resolution"][:2] == [960, 540]
    p.chk_pv_passes.click()
    p.tabs.setCurrentIndex(1)
    groups = [p.rtree.topLevelItem(i).text(0) for i in range(p.rtree.topLevelItemCount())]
    want = {"Resolution": "Size", "Renderer": "Other settings", "Passes": "Render elements"}
    assert groups[:3] == ["Profiles", "Engine", "Size"], groups
    assert {want[r["section"]] for r in p.rrows} - {"Size"} == set(groups[3:]) - {"Quality"}, (groups, p.rrows)
    p.render_source.setCurrentIndex(1)
    assert p.rig
    p.tabs.setCurrentIndex(2)
    saved_ctx = p.ctx
    p.ctx = dict(p.ctx, master="0000", shots=["0000", "3100"], projects=root, projects_of=lambda sh: root)
    p._show_quality()
    assert "0000" in p.fields["Published rigs"].text() and "3100" in p.fields["Shot lighting"].text()
    assert p.fields["Shot lighting"].toolTip().endswith("snapshots") and not p.change_folder.isHidden()
    p.ctx.update(custom=True, project_dir=root)
    p._show_quality()
    assert p.change_folder.isHidden() and root in p.folder_hint.text()
    p.ctx = saved_ctx
    print("PASS shared rig location and shot lighting are distinct, custom folder mode hides switch")
    p.btn_final.click()
    assert p.btn_final.isChecked() and scene["resolution"][:2] == [1920, 1080]
    p.tabs.setCurrentIndex(1)
    scene["resolution"] = [1280, 720, 1.0]
    p._refresh_render()
    assert "●" in p.sync_render_button.text()
    p._test_confirm = "cancel"
    p._apply_render(False)
    assert scene["resolution"][:2] == [1280, 720]
    p._test_confirm = "apply"
    p._apply_render(False)
    assert scene["resolution"][:2] == [1920, 1080]
    assert props[mix.KEY] == old
    assert "●" not in p.sync_render_button.text()
    def edit_sizes():
        dialog = W.QApplication.activeModalWidget()
        sizes = dialog.findChildren(W.QDoubleSpinBox)
        units = [cb for cb in dialog.findChildren(W.QComboBox) if cb.itemText(0)=="% of the plate"]
        if len(sizes)!=2 or len(units)!=2:
            dialog.reject()
            return
        units[1].setCurrentIndex(1)
        sizes[1].setValue(720)
        units[1].setCurrentIndex(2)
        units[1].setCurrentIndex(0)
        sizes[1].setValue(37.5)
        dialog.accept()
    p.ctx.update(project="Demo",project_dir=root)
    p.project["preview"]["renderer"]={"samples":3}
    p.project["schema"]=L.RR.PROJECT_SCHEMA
    QtCore.QTimer.singleShot(0, edit_sizes)
    p._make_standard()
    assert L.RR.preview_res(p.project)[:2]==[720,404], p.project
    assert p.project["preview"]["renderer"]=={"samples":3}
    assert L.RR.final_res(p.project)[:2]==[1920,1080]
    from studio_lightrig_max import render_profiles as profiles
    prior_props = dict(props)
    with patch.object(rt,"renderers",NS(current=NS(cam_mbOn=True,moblur_on=True)),create=True), \
            patch.object(rt,"getPropNames",lambda obj:["cam_mbOn","moblur_on"]):
        p.motion_state()
        assert p.mb_button.isChecked()
        p.mb_button.click()
        assert not rt.renderers.current.moblur_on and rt.renderers.current.cam_mbOn
        p.mb_button.click()
        assert rt.renderers.current.moblur_on and p.mb_button.isChecked()
        QtCore.QTimer.singleShot(0,lambda:W.QApplication.activeModalWidget().accept())
        p.publish_buttons["final"].click()
        assert p.render_source.currentData()=="current", p.sum_lbl.text()
        assert p.profile_boxes["final"].currentData()==1
        p.btn_prev.click()
        assert p.publish_buttons["preview"].isEnabled() and not p.publish_buttons["final"].isEnabled()
        QtCore.QTimer.singleShot(0,lambda:W.QApplication.activeModalWidget().accept())
        p.publish_buttons["preview"].click()
        assert p.profile_boxes["preview"].currentData()==1
        assert p.profile_boxes["final"].currentData()==1
        other=dict(p.ctx,shot="2500")
        profiles.publish_live(L,other,"3100","",1)
        L._set_file_prop(profiles.KEY,json.dumps(dict(pins=profiles.shot_pins(p.ctx,"3100"))))
        p._load_sources("current")
        assert p.render_source.findData("shot:2500")>=0
        assert "v002 available" in p.profile_status["preview"].text()
        assert p.profile_boxes["preview"].currentData()==1
        p.btn_final.click()
    props.clear()
    props.update(prior_props)
    p._load_sources("")
    print("PASS Motion Blur button, independent publication buttons and pinned update indicator")
    p.tabs.setCurrentIndex(0)
    print("PASS integrated Render, Project and Preview/Final round trip")
    assert p.list.topLevelItemCount() == len(nodes)
    p.search.setText("not available")
    assert all(p.list.topLevelItem(i).isHidden() for i in range(p.list.topLevelItemCount()))
    p.search.clear()

    def accept():
        app.activeModalWidget().accept()

    QtCore.QTimer.singleShot(15, accept)
    assert panel.choose(p, p.model)[:2] == ("A", 2)
    QtCore.QTimer.singleShot(15, accept)
    assert panel.ask_updates(p, p.model, [r for r in p.model.rows.values() if r["update"]])
    assert p.rigs.currentText() == "Scene mix"
    assert not hasattr(p, "classic")
    prior = [(n.handle, n.on, n.multiplier, n.isNodeHidden) for n in nodes]
    p.rigs.setCurrentIndex(p.rigs.findData("B"))
    p.rigs.activated.emit(p.rigs.currentIndex())
    assert p.rigs.currentText() == "B" and len(p.model.rows) == 2
    assert all(n.isNodeHidden and not n.on for n in nodes[: len(prior)])
    active = L.scene_light_nodes()
    assert len(L.new_rig_plan()) == 2
    assert [n.multiplier for n in active] == [10.0, 20.0]
    active[0].multiplier = 2500.0
    p.activate(p.rigs.findData("A"))
    assert len(p.model.rows) == 2
    p.activate(p.rigs.findData(""))
    assert prior == [(n.handle, n.on, n.multiplier, n.isNodeHidden) for n in L.scene_light_nodes()]
    p.activate(p.rigs.findData("B"))
    assert [(n.multiplier, n.on) for n in L.scene_light_nodes()] == [(2500.0, True), (20.0, False)]
    assert len(nodes) == len(prior) + 4
    assert props.get(mix.KEY)
    assert scene["resolution"][:2] == [1920, 1080]
    m = p.model
    new, ids = m.publication("B", list(m.rows.values())[:1], "3100")
    assert m.commit_publication(new, ids)[0] == 2
    assert {
        l["id"]: l["params"]["multiplier"] for l in L.R.load_rig(L.R.latest(root, "B")[1])["lights"]
    } == {"0": 2500.0, "1": 20.0}
    assert L.R.latest(root, "A")[0] == 2
    publish(root, "C", [1.0, 2.0])
    m = mix.SceneMix(L, root)
    m.library("C", 1)["1"]["class"] = "Unavailable"
    before = props[mix.KEY]
    try:
        m.activate("C")
        assert False
    except RuntimeError:
        pass
    assert props[mix.KEY] == before
    assert [(n.multiplier, n.on) for n in L.scene_light_nodes()] == [(2500.0, True), (20.0, False)]
    print(
        "PASS lighting switch, parked lights, independent overrides, selected publish, failed import rollback"
    )
    p.refresh()
    m = p.model
    new, ids = m.publication("B", list(m.rows.values()), "3100", full=True)
    assert len(new["lights"]) == 2
    assert m.commit_publication(new, ids)[0] == 3
    p.refresh()
    p.ctx.update(shots=["3100", "3200"], projects_of=lambda sh: os.path.join(root, sh))
    p._test_shots = ["3200"]
    p._copy_to([dict(row, scene=row["here"]) for row in p.model.rows.values()])
    assert len(L.R.read_inbox(os.path.join(root, "3200"))) == 2
    priorB = Path(L.R.latest(root, "B")[1]).read_bytes()
    L.fork_rig(root, root, "D", "3100", L.new_rig_plan())
    p.refresh()
    assert p.track_saved("D")
    assert len(p.model.rows) == 2 and p.model.active_name() == "D" and len(p.model.groups) == 1
    assert priorB == Path(L.R.latest(root, "B")[1]).read_bytes()
    p.activate(p.rigs.findData(""))
    assert prior == [(n.handle, n.on, n.multiplier, n.isNodeHidden) for n in L.scene_light_nodes()]
    p.activate(p.rigs.findData("D"))
    assert len(L.scene_light_nodes()) == 2
    print("PASS full version, copy to shots and new rig with other lighting parked")
    p.activate(p.rigs.findData("B"))
    total = len(nodes)
    assert p.versions.currentData() == 3
    assert p.versions.currentText() == "v003  (latest, pinned)"
    assert p.versions.minimumWidth() >= max(200, p.versions.fontMetrics().horizontalAdvance(p.versions.currentText()) + 40)
    p.versions.activated.emit(p.versions.findData(1))
    assert (
        len(nodes) == total
        and p.versions.currentData() == 1
        and p.versions.currentText() == "v001  (pinned)"
        and p.versions.itemText(0) == "v003  (latest)"
        and L.scene_light_nodes()[0].multiplier == 10.0
    )
    L.scene_light_nodes()[0].multiplier = 555.0
    question = W.QMessageBox.question
    try:
        W.QMessageBox.question = lambda *a: W.QMessageBox.Cancel
        p.btn_restore.click()
    finally:
        W.QMessageBox.question = question
    assert p.versions.currentData() == 1 and L.scene_light_nodes()[0].multiplier == 10.0
    print("PASS Restore rig stays on v001 with v003 available, without prompting")
    p.versions.activated.emit(p.versions.findData(3))
    assert len(nodes) == total and p.versions.currentData() == 3
    print("PASS version picker replaces the active instance without accumulating lights")
    rt.getHandleByAnim = lambda n: n.handle + 5000
    rt.NodeEventCallback = lambda **kw: NS(enabled=True, **kw)
    p.show()
    app.processEvents()
    p.refresh()
    cb = p._callback
    assert cb and cb.mouseUp and cb.delay > 0
    live = L.scene_light_nodes()
    sent = []
    old_select = rt.select
    rt.select = sent.append
    try:

        def pick(*objects):
            rt.selection = objects
            cb.selectionChanged(None, [])

        pick(live[1])
        assert [r["here"]["_node"] for r in p.selected()] == [live[1]]
        pick(live[0], live[1], NS(handle=-1))
        assert len(p.selected()) == 2
        p.search.setText("not available")
        assert not p.selected()
        p.search.clear()
        assert len(p.selected()) == 2 and not sent
        pick()
        assert not p.selected() and not sent
        p.select.setChecked(False)
        pick(live[0])
        assert not p.selected()
        p.select.setChecked(True)
        assert len(p.selected()) == 1 and not sent
        p.list.clearSelection()
        p.list.topLevelItem(1).setSelected(True)
        assert len(sent) == 1
        pick()
    finally:
        rt.select = old_select
        del rt.selection
    print("PASS viewport selection, multi-select, filters, no feedback and opt-out")
    live[0].multiplier = 123.0
    read_light = L.read_light
    seen = []
    try:
        L.read_light = lambda n: seen.append(n.handle) or read_light(n)
        cb.controllerOtherEvent(None, [999999])
        assert not p._dirty
        for _ in range(3):
            cb.modelOtherEvent(None, [rt.getHandleByAnim(live[0])])
        p.flush_edits()
        assert seen == [live[0].handle], seen
        assert p.list.topLevelItem(0).text(3) == "Override"
    finally:
        L.read_light = read_light
    p.hide()
    assert not cb.enabled
    del rt.getHandleByAnim, rt.NodeEventCallback
    print("PASS event batching, one edited node only and callback disabled on hide")
    assert p.btn_restore.isEnabled() and p.btn_clear.isEnabled()
    live = L.scene_light_nodes()
    initial = 2500.0
    live[0].multiplier = 123.0
    p.refresh_lights()
    assert any(
        p.list.topLevelItem(i).text(3).startswith("Override") for i in range(p.list.topLevelItemCount())
    )
    question = W.QMessageBox.question
    try:
        W.QMessageBox.question = lambda *args: W.QMessageBox.Cancel
        p.btn_clear.click()
        assert len(L.scene_light_nodes()) == 2
        p.btn_restore.click()
        assert live[0].multiplier == initial
        W.QMessageBox.question = lambda *args: W.QMessageBox.Yes
        p.btn_clear.click()
    finally:
        W.QMessageBox.question = question
    assert p.rigs.currentData() == "D" and p.btn_clear.isEnabled()
    p.activate(p.rigs.findData("D"))
    assert len(L.scene_light_nodes()) == 2
    assert not p.rigs.itemIcon(p.rigs.findData("D")).isNull()
    assert p.rigs.itemIcon(p.rigs.findData("B")).isNull()
    assert not p.rigs.itemIcon(p.rigs.findData("A")).isNull()
    QtCore.QTimer.singleShot(15, accept)
    dest, plan = panel.choose_copy(p, p.model, p.model.managed())
    assert dest != "D" and len(plan[1]) == 2
    print("PASS Restore rig and Clear rig buttons, confirmation and parked setup recovery")
    from studio_lightrig_max import snapshots

    p.ctx.update(projects=root, shots=["3100"], projects_of=lambda sh: root)
    p.save_lighting()
    assert snapshots.versions(p.ctx, "3100")[0][0] == 1, p.sum_lbl.text()
    original = L.scene_light_nodes()[0].multiplier
    L.scene_light_nodes()[0].multiplier = original + 20
    try:
        W.QMessageBox.question = lambda *_: W.QMessageBox.Yes
        QtCore.QTimer.singleShot(15, accept)
        p.load_lighting()
        assert L.scene_light_nodes()[0].multiplier == original, p.sum_lbl.text()
        assert list(Path(root).glob("lightrig/snapshots/before_load_*.json"))
    finally:
        W.QMessageBox.question = question
    print("PASS save and load dialogs and automatic recovery backup")
    p.close()
    print("PASS scene panel, selection, import and review dialogs")


def linked_switch(root):
    nodes.clear()
    props.clear()
    publish(root, "Key2500", [1.0] * 15)
    publish(root, "Shot2700", [10.0, 20.0])
    for i in range(15):
        n = Light()
        n.name = "Lamp" + str(i)
        n.props = {L.UP_ID: str(i), L.UP_RIG: "Key2500", L.UP_VER: "1"}
    nodes[2].on = False
    nodes[3].isNodeHidden = True
    target = NS(handle=500, isNodeHidden=False, pos=NS(x=0, y=0, z=0))
    nodes[4].target = target
    original = rt.setProperty

    def instanced(n, k, v):
        original(n, k, v)
        if k == "on" and n in nodes[:2]:
            nodes[0].on = nodes[1].on = v

    rt.setProperty = instanced
    try:
        m = mix.SceneMix(L, root)
        assert len(m.rows) == 15 and not m.groups
        m.activate("Shot2700")
        assert target.isNodeHidden and all(not n.on for n in nodes[:15])
        mix.SceneMix(L, root).activate("Key2500")
        assert len(L.scene_light_nodes()) == 15 and not target.isNodeHidden
        assert [n.on for n in nodes[:15]] == [i != 2 for i in range(15)]
        assert [n.isNodeHidden for n in nodes[:15]] == [i == 3 for i in range(15)]
    finally:
        rt.setProperty = original
    m = mix.SceneMix(L, root)
    nodes[0].multiplier = 2500.0
    try:
        m.assert_live(next(iter(m.rows.values())))
        assert False
    except ValueError:
        pass
    m.activate("Shot2700")
    mix.SceneMix(L, root).activate("Key2500")
    assert nodes[0].multiplier == 2500.0
    m = mix.SceneMix(L, root)
    nodes[-3].props[L.UP_ID] = "replaced"
    try:
        m.activate("Shot2700")
        assert False
    except ValueError:
        pass
    assert nodes[0].on and len(L.scene_light_nodes()) == 15
    print("PASS 15 linked lights, shared power, target, current edits and stale identity")


def restore_and_clear(root):
    nodes.clear()
    props.clear()
    publish(root, "Saved2500", [2500.0, 20.0])
    publish(root, "Saved2700", [50.0, 70.0])
    for name in ["Saved2500", "Saved2700"]:
        path = Path(L.R.latest(root, name)[1])
        data = json.loads(path.read_text())
        for light in data["lights"]:
            light["layer"] = "SameLayer"
        path.write_text(json.dumps(data))

    def read():
        return mix.SceneMix(L, root)

    n = Light()
    n.name = "Lamp0"
    n.props = {L.UP_ID: "0", L.UP_RIG: "Saved2500", L.UP_VER: "1"}
    n.transform = shift(8)
    n.multiplier = 17.0
    m = read()
    row = next(iter(m.rows.values()))
    assert row["status"] == "Classic" and {"transform", "multiplier"} <= set(row["keys"])
    m.apply([row], "all")
    assert n.multiplier == 2500.0 and n.layer.name == "LGT_Saved2500"
    assert not next(iter(read().rows.values()))["keys"]
    n.multiplier = 77.0
    publish(root, "Saved2500", [500.0, 40.0, 30.0])
    m = read()
    row = next(iter(m.rows.values()))
    assert row["update"]
    m.apply([row], "update")
    assert n.multiplier == 77.0 and n.props[L.UP_VER] == "2"
    m = read()
    m.restore_active(m.restore_plan())
    assert n in nodes and n.multiplier == 500.0 and len(nodes) == 3
    assert all(r["status"] == "OK" for r in read().rows.values())
    read().activate("Saved2700")
    assert {x.layer.name for x in L.scene_light_nodes()} == {"LGT_Saved2700"}
    assert n.layer.name == "LGT_Saved2500"
    read().activate("Saved2500")
    m = read()
    m.import_lights("Saved2700", 1, ["0"])
    local = Light()
    local.name = "Keep me"
    publish(root, "Saved2500", [333.0])
    m = read()
    m.restore_active(m.restore_plan(m.latest("Saved2500")))
    assert len(L.scene_light_nodes()) == 3 and n.multiplier == 333.0
    before = Path(L.R.latest(root, "Saved2500")[1]).read_bytes()
    m = read()
    m.clear_active()
    assert read().active_name() == "Saved2700" and local.isNodeHidden
    assert before == Path(L.R.latest(root, "Saved2500")[1]).read_bytes()
    read().activate("Saved2700")
    assert len(L.scene_light_nodes()) == 2
    read().activate("")
    assert L.scene_light_nodes() == [local]
    read().activate("Saved2500")
    assert len(L.scene_light_nodes()) == 1 and L.scene_light_nodes()[0].multiplier == 333.0
    print(
        "PASS legacy override/restore/update, isolated layers, latest rig reconciliation and temporary cleanup"
    )


def stray(root):
    """ERSO 2700: an instance with all the rig but one light, which stayed Classic. They are one rig."""
    def read():
        return mix.SceneMix(L, root)

    def setup(split):
        nodes.clear()
        props.clear()
        read().import_lights("Stray", 1, split)
        if len(split) < 3:
            n = Light()
            n.name = "Lamp2"
            n.props = {L.UP_ID: "2", L.UP_RIG: "Stray", L.UP_VER: "1"}
            n.transform = shift(2)
            n.multiplier, n.normalizeColor, n.on = 3.0, 3, False
            n.layer.name = "LGT_Stray"

    publish(root, "Stray", [1.0, 2.0, 3.0])
    publish(root, "Stray", [1.0, 2.0, 3.0, 4.0, 5.0])
    setup(["0", "1"])
    m = read()
    assert len(m.primary()[1]) == 3
    m.replace_version(2)
    m = read()
    assert len(nodes) == 5 and len(m.groups) == 1, [n.name for n in nodes]
    assert {r["version"] for r in m.rows.values()} == {2} and len({n.name for n in nodes}) == 5
    assert sorted(n.name for n in nodes) == ["Lamp%d" % i for i in range(5)]
    # back to the first version, and restore over the same mixed state
    m.replace_version(1)
    assert len(nodes) == 3
    setup(["0", "1"])
    m = read()
    m.restore_active(m.restore_plan(2))
    m = read()
    assert len(nodes) == 5 and len(m.groups) == 1 and {r["status"] for r in m.rows.values()} == {"OK"}
    # new lights of v002 imported on their own, next to v001: taking v002 doesn't repeat them
    setup(["0", "1", "2"])
    read().import_lights("Stray", 2, ["3", "4"])
    read().replace_version(2)
    assert len(nodes) == 5 and len(read().groups) == 1
    # a second copy of the same lights is on purpose: it stays
    setup(["0", "1", "2"])
    read().import_lights("Stray", 1, ["0", "1", "2"])
    read().replace_version(2)
    assert len(nodes) == 8 and len(read().groups) == 2
    print("PASS a rig split between Classic and an instance is replaced whole, second copies stay")


def hierarchy(root):
    nodes.clear()
    props.clear()

    def read():
        return mix.SceneMix(L, root)

    for name in ("Tree1", "Tree2"):
        publish(root, name, [1.0, 2.0])
        path = Path(L.R.latest(root, name)[1])
        data = json.loads(path.read_text())
        data["lights"][1]["parent"] = "Lamp0"
        data["lights"].reverse()
        path.write_text(json.dumps(data))
    deleted = []
    manager = NS(current=NS(name="0"))
    manager.getLayerFromName = lambda key: NS(
        getNumNodes=lambda: sum(n.layer.name == key for n in nodes), getNumChildren=lambda: 0
    )
    manager.deleteLayerByName = lambda key: deleted.append(key) or True
    rt.LayerManager = manager
    rt.objects = nodes
    try:
        for first, second in (("Tree1", "Tree2"), ("Tree2", "Tree1")):
            nodes.clear()
            props.clear()
            read().activate(first)
            parked = L.scene_light_nodes()
            read().activate(second)
            parent, child = L.scene_light_nodes()
            assert child.parent is parent and child.parent is not parked[0]
            parent.children = [child, parked[1]]
            parked[1].parent = parent
            before = L._matrix(parked[1].transform)
            assert not read().clear_active()
            assert deleted[-1] == "LGT_" + second
            assert nodes == parked and parked[1].parent is None and L._matrix(parked[1].transform) == before
            read().activate(first)
            local = Light()
            local.layer.name = "LGT_" + first
            assert not read().clear_active()
            assert nodes == [local] and deleted[-1] == "LGT_" + second
        assert len(deleted) == 2
    finally:
        del rt.LayerManager
    print("PASS both clear orders, internal parents, protected external child and nonempty layer")


def loose(root):
    """A rig of a shot with a car, in a shot without it."""
    nodes.clear()
    props.clear()
    rt.objects = nodes

    def read():
        return mix.SceneMix(L, root)

    def linked(name, values):
        publish(root, name, values)
        path = Path(L.R.latest(root, name)[1])
        data = json.loads(path.read_text())
        for l in data["lights"][:2]:
            l["parent"] = "chassis"
            l["parent_chain"] = [{"name": "chassis", "local": l["transform"]}, {"name": "ambulance", "local": l["transform"]}]
        path.write_text(json.dumps(data))

    linked("Car", [1.0, 2.0, 3.0])
    linked("Car2", [4.0, 5.0])
    read().activate("Car")
    m = read()
    assert len(nodes) == 3 and all(n.parent is None for n in nodes)
    assert [r["unlinked"] for r in m.managed()] == ["chassis", "chassis", None], [r["unlinked"] for r in m.managed()]
    assert all(r["status"] == "OK" and not r.get("error") for r in m.managed()), [(r["status"], r.get("error"), r["keys"]) for r in m.managed()]
    # placed by hand in this shot: it is not a difference, and Restore leaves it there but fixes the rest
    car = nodes[0]
    car.transform = L._tm([1, 0, 0, 0, 1, 0, 0, 0, 1, 50, 60, 70])
    car.multiplier = 9.0
    m = read()
    row = next(r for r in m.managed() if r["here"]["_node"] is car)
    assert row["keys"] and not set(row["keys"]) & mix.changes.GEOMETRY, row["keys"]
    # publishing the new power keeps the link of the shots that have the car
    new, _ = m.publication("Car", list(m.managed()), "2900")
    pub = next(l for l in new["lights"] if l["id"] == row["rec"]["source"])
    was = m.library("Car", 1)[row["rec"]["source"]]
    assert pub["parent"] == "chassis" and pub["parent_chain"] == was["parent_chain"] and pub["transform"] == was["transform"]
    assert 9.0 in pub["params"].values()
    m.restore_active(m.restore_plan(1))
    assert car.multiplier == 1.0 and L._matrix(car.transform)[9:] == [50, 60, 70]
    # another version of the rig: same place
    path = Path(L.R.latest(root, "Car")[1])
    data = json.loads(path.read_text())
    data["version"] = 2
    next(iter(data["lights"]))["params"]["multiplier"] = 7.0
    path.with_name(path.name.replace("v001", "v002")).write_text(json.dumps(data))
    read().replace_version(2)
    m = read()
    row = next(r for r in m.managed() if r["rec"]["source"] == data["lights"][0]["id"])
    assert row["version"] == 2 and row["here"]["_node"].multiplier == 7.0 and row["status"] == "OK"
    assert row["here"]["transform"][9:] == [50, 60, 70], row["here"]["transform"]
    # deleted by hand: Restore brings them back, and another rig can be chosen
    del nodes[:]
    assert all(r["status"] == "Missing" for r in read().managed())
    m = read()
    m.restore_active(m.restore_plan(1))
    assert len(nodes) == 3
    del nodes[:]
    read().activate("Car2")
    assert len(nodes) == 2 and all(n.parent is None for n in nodes)
    print("PASS a rig whose parents aren't in the shot: import, switch, restore, publish")


def copy_rigs(root):
    nodes.clear()
    props.clear()

    def read():
        return mix.SceneMix(L, root)

    for name in ("From", "To", "Again"):
        publish(root, name, [101.0, 202.0])
    read().activate("From")
    src, child = L.scene_light_nodes()
    src.multiplier = 345.0
    child.parent = src
    child.name = "lamp0"
    taken = Light()
    taken.name = "LAMP0_copy_01"
    m = read()
    rows = m.managed()
    plan = m.copy_plan(rows, "To")
    assert plan[1] == ["Lamp0_copy_02", "lamp0_copy_03"]
    m.copy_to_rig(rows, "To", plan)
    assert L.scene_light_nodes() == [src, child, taken] and src.on
    assert panel.setup_state(read(), "To") == "Off in scene"
    assert panel.setup_state(read(), "Again") == "Published only"
    before = len(nodes)
    m = read()
    rows = m.managed()[:1]
    plan = m.copy_plan(rows, "To")
    assert plan == (None, ["Lamp0_copy_04"])
    m.copy_to_rig(rows, "To", plan)
    assert len(nodes) == before + 1
    read().activate("To")
    active = {n.name: n for n in L.scene_light_nodes()}
    assert len(active) == 5
    clone = active["Lamp0_copy_02"]
    assert clone.on and clone.multiplier == 345.0 and clone.layer.name == "LGT_To"
    assert active["lamp0_copy_03"].parent is clone and not active["lamp0_copy_03"].on
    clone.multiplier = 8.0
    read().activate("From")
    assert src.multiplier == 345.0
    m = read()
    m.copy_to_rig(m.managed(), "Again", m.copy_plan(m.managed(), "Again"))
    assert read().next_setup() == "To"
    read().clear_active()
    assert read().active_name() == "To" and clone.multiplier == 8.0 and clone.on
    assert L.R.latest(root, "To")[0] == 1
    print("PASS copy to loaded and unloaded rigs, unique names, links and most recent active rig")


def roundtrip(root):
    import stm_rig_ui as ui
    from studio_lightrig_max import snapshots as ss

    nodes.clear()
    props.clear()
    fp = NS(value="", findProperty=lambda *_: 1, getPropertyValue=lambda *_: fp.value)
    host = NS(fileProperties=fp, Name=str, maxFileName="2700.max")
    assert ui.custom_context(host) is None
    fp.value = json.dumps(dict(folder=root, shot=""))
    ctx = ui.custom_context(host)
    assert ctx["shot"] == "2700" and ctx["root"] == os.path.join(root, "Rigs")
    fp.value = json.dumps(dict(folder=root, shot="../bad"))
    try:
        ui.custom_context(host)
        assert False
    except ValueError:
        pass
    for name in ("Main", "Night"):
        publish(ctx["root"], name, [2500.0, 24.0])

    def model():
        return mix.SceneMix(L, ctx["root"])

    model().activate("Main")
    nodes[0].multiplier = 2700.0
    model().activate("Night")
    local = Light()
    local.name = "Local"
    local.parent = L.scene_light_nodes()[0]
    local.multiplier = 18.0
    L.set_quality("preview")
    snap = ss.capture(L)
    assert not ss.warnings(snap, ctx["root"], L)
    assert ss.warnings(snap, None, L)
    missing = copy.deepcopy(snap)
    missing["lights"]["1"]["params"]["texture"] = {
        "map": "Bitmap",
        "props": {"filename": os.path.join(root, "no.hdr")},
    }
    assert "no.hdr" in ss.warnings(missing, ctx["root"], L)[0]
    path = ss.save(ctx, snap)
    ss.save(ctx, snap)
    assert [i for i, _ in ss.versions(ctx, "2700")] == [2, 1]
    snap = json.loads(path.read_text(encoding="utf8"))
    nodes.clear()
    props.clear()
    start = Light.__init__

    def offset(n):
        start(n)
        n.handle += 100

    Light.__init__ = offset
    try:
        ss.restore(L, snap)
        assert L.get_quality() == "preview" and model().active_name() == "Night"
        assert nodes[-1].parent is nodes[2] and nodes[-1].multiplier == 18.0
        assert len(nodes) == 5 and len(L.scene_light_nodes()) == 3
        model().activate("Main")
        assert L.scene_light_nodes()[0].multiplier == 2700.0
        assert model().managed()[0]["status"] == "Override"
        L.set_quality("final")
        ss.restore(L, snap, False)
        assert len(nodes) == 5 and L.get_quality() == "final"
        prior = copy.deepcopy(props)
        bad = copy.deepcopy(snap)
        bad["lights"]["5"]["parent_id"] = "5"
        try:
            ss.restore(L, bad)
            assert False
        except ValueError:
            assert props == prior and len(nodes) == 5
        bad["units"] = {"scale": 999}
        try:
            ss.restore(L, bad)
            assert False
        except ValueError as exc:
            assert "units" in str(exc)
    finally:
        Light.__init__ = start
    print(
        "PASS custom storage, snapshots, empty scene, remapped handles, hidden rigs, overrides, render opt-out, rollback"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        check(root)
        interface(root)
        linked_switch(root)
        restore_and_clear(root)
        stray(root)
        hierarchy(root)
        loose(root)
        copy_rigs(root)
        roundtrip(root)
