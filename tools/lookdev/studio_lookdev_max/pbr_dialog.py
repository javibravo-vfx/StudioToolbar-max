"""Lookdev Rig / PBR material builder."""
from pathlib import Path
import traceback
from PySide6 import QtCore, QtWidgets as W
from . import pbr_sets, pbr_vray


class Builder(W.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lookdev Rig  ·  PBR to V-Ray")
        self.setMinimumWidth(560)
        self.settings = QtCore.QSettings("StudioToolbar","LookdevPBR")
        self.plan = None
        self.created = ""
        layout = W.QVBoxLayout(self)
        layout.setSpacing(10)
        form = W.QFormLayout()
        layout.addLayout(form)
        row = W.QHBoxLayout()
        self.folder = W.QLineEdit()
        self.folder.setPlaceholderText("Choose a PBR set or paste its path")
        self.folder.textChanged.connect(self.invalidate)
        self.folder.editingFinished.connect(self.scan)
        browse = W.QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        form.addRow("Folder",row)
        self.name = W.QLineEdit()
        self.name.setPlaceholderText("Material name")
        form.addRow("VRayMtl",self.name)
        self.info = W.QLabel("One set per folder. Single bitmaps and UDIMs are supported.")
        self.info.setWordWrap(True)
        self.info.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(self.info)
        self.flip = W.QCheckBox("Flip green for OpenGL normals")
        self.height = W.QDoubleSpinBox()
        self.height.setRange(0,1)
        self.height.setSingleStep(.01)
        self.height.setValue(.10)
        self.height.setToolTip("Secondary bump strength. Zero keeps the map connected with no effect.")
        form.addRow("Normal",self.flip)
        form.addRow("Height bump",self.height)
        self.flip.setEnabled(False)
        self.height.setEnabled(False)
        note = W.QLabel("Creates a new Slate view. Keeps existing materials and object assignments.")
        note.setWordWrap(True)
        layout.addWidget(note)
        actions = W.QHBoxLayout()
        actions.addStretch()
        cancel = W.QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.go = W.QPushButton("Create in Slate")
        self.go.setDefault(True)
        self.go.clicked.connect(self.build)
        actions.addWidget(self.go)
        layout.addLayout(actions)
        self.go.setEnabled(False)

    def invalidate(self):
        self.plan = None
        self.go.setEnabled(False)
        self.info.setText("Press Tab to scan this folder.")

    def browse(self):
        path = W.QFileDialog.getExistingDirectory(self,"Choose PBR textures",self.settings.value("last",""))
        if path:
            self.folder.setText(path)
            self.scan()

    def scan(self):
        if self.plan is not None:
            return
        try:
            text = self.folder.text().strip().strip('"')
            if not text:
                raise ValueError("Choose a folder.")
            plan = pbr_sets.discover(text)
        except (ValueError,OSError) as exc:
            self.info.setText(str(exc))
            return
        self.plan = plan
        maps = plan["maps"]
        if not self.name.isModified():
            self.name.setText((plan["prefix"] or plan["folder"].name)+"_MTL")
        self.flip.setChecked("Normal" in maps and not plan["dx"])
        self.flip.setEnabled("Normal" in maps)
        self.height.setEnabled("Height" in maps)
        lines = []
        for ch,files in maps.items():
            first = next(iter(files.values()))
            space = "sRGB" if ch=="BaseColor" and first.suffix.lower() not in (".exr",".hdr") else "Raw"
            lines.append("%s   ·   %s   ·   %s" % (ch,space,", ".join(files) or first.name))
        if any(len({p.parent for p in fs.values()})>1 for fs in maps.values()):
            lines.append("Partial set. Mixed tiles will be copied to _LookdevUDIM next to Paint.")
        self.info.setText("\n".join(lines))
        self.go.setEnabled(True)

    def build(self):
        from pymxs import runtime as rt
        name = self.name.text().strip()
        if not name or not self.plan:
            self.name.setFocus()
            return
        if any(str(m.name).casefold()==name.casefold() for m in rt.sceneMaterials if m is not None):
            W.QMessageBox.warning(self,"Material already in scene","Use a unique name to avoid ambiguous Lookdev links.")
            return
        self.go.setEnabled(False)
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            paths = pbr_sets.resolve(self.plan)
            mat,maps,warnings = pbr_vray.build(rt,name,paths,self.flip.isChecked(),self.height.value())
            title = pbr_vray.slate(rt,mat,maps)
            self.created = "Created %s in Slate · %d maps" % (title,len(paths))
            self.settings.setValue("last",str(Path(self.plan["folder"]).parent))
            print("[Lookdev Rig]",self.created,paths)
        except Exception as exc:
            print("[Lookdev Rig]",traceback.format_exc())
            W.QApplication.restoreOverrideCursor()
            self.go.setEnabled(True)
            W.QMessageBox.warning(self,"PBR to V-Ray",str(exc))
            return
        W.QApplication.restoreOverrideCursor()
        if warnings:
            W.QMessageBox.information(self,"Created in Slate","\n".join(warnings))
        self.accept()
