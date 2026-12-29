"""Common presentation for Light Rig and Lookdev Rig. All sizes are Qt logical pixels."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W

VERSION = "4.16.0"

STYLE = """
QWidget#rigPage, QWidget#page, QWidget#rigArea, QWidget#footer {background:#282828; color:#dedede;}
QWidget#footer {border-top:1px solid #3a3a3a;}
QWidget#tool_head {background:#262626; border-bottom:1px solid #3a3a3a;}
QLabel#tool_title {color:#ececec; font-size:12pt; font-weight:600;}
QLabel#tool_sub, QLabel#hint, QLabel#dim {color:#a3a3a3; font-size:8.5pt;}
QFrame#card {background:#313131; border:1px solid #3d3d3d; border-radius:5px;}
QLabel#caption {color:#aaa; font-size:7pt; font-weight:bold; letter-spacing:1px;}
QLabel#value_big {color:white; font-size:11pt; font-weight:600;}
QLabel#field_lbl, QLabel#formlabel {color:#b0b0b0; font-size:8.5pt;}
QLabel#result {color:#4ec9c9; font-size:9pt;}
QFrame#card QLineEdit, QFrame#card QComboBox {background:#212121; color:#ddd; border:1px solid #444; border-radius:3px; padding:3px 6px; font-size:9pt;}
QFrame#card QComboBox:disabled {color:#888;}
QFrame#card QPushButton, QFrame#card QToolButton, QWidget#footer QPushButton {color:#d0d0d0; background:#2a2a2a; border:1px solid #444; border-radius:3px; padding:4px 9px; font-size:9pt;}
QFrame#card QPushButton:hover, QFrame#card QToolButton:hover, QWidget#footer QPushButton:hover {background:#414141;}
QFrame#card QPushButton:disabled, QFrame#card QToolButton:disabled {color:#808080;}
QFrame#card QPushButton:checked, QFrame#card QToolButton:checked, QFrame#card QPushButton#seg:checked {background:#24464d; color:#fff; border:1px solid #4ec9c9;}
QWidget#footer QPushButton#ok_btn {background:#277d8a; color:white; font-weight:600; border:1px solid #4ec9c9; min-width:88px;}
QWidget#footer QPushButton#ok_btn:hover {background:#308b98;}
QFrame#card QTabWidget::pane {border:0;}
QFrame#card QTabBar::tab, QTabBar#rig_nav::tab {background:#313131; color:#aaa; padding:5px 16px; border:0; border-bottom:2px solid transparent;}
QFrame#card QTabBar::tab:selected, QTabBar#rig_nav::tab:selected {color:#fff; border-bottom:2px solid #4ec9c9;}
QFrame#card QTreeWidget {background:#1f1f1f; color:#ddd; border:1px solid #3c3c3c; border-radius:4px; font-size:9pt;}
QFrame#card QTreeWidget::item {padding:3px 2px;}
QFrame#card QTreeWidget::item:selected {background:#2f5560; color:#fff;}
QFrame#card QHeaderView::section {background:#262626; color:#aaa; border:none; border-bottom:1px solid #3a3a3a; padding:4px 6px; font-size:8pt;}
"""

# The lists of every rig window, as in Light Rig
LIST = """
    QTreeWidget {background-color:#1e2021; color:#dedede; border:1px solid #424547; border-radius:4px; outline:none;}
    QTreeWidget::item {padding:4px 3px;}
    QTreeWidget::item:selected {background-color:#265460; color:white;}
    QHeaderView::section {padding:5px; color:#bbbbbb; background-color:#282a2c; border:none; border-bottom:1px solid #414345;}
"""


def title(name):
    return "%s  —  Studio Toolbar  v%s"%(name, VERSION)


def fit(dialog, width, saved=None, positioned=False):
    """Keep restored positions on their monitor and allow for native title bars."""
    if dialog.isMaximized() or dialog.isFullScreen():
        return
    app = W.QApplication
    screen = app.screenAt(dialog.frameGeometry().center()) if positioned else None
    screen = screen or app.screenAt(QtGui.QCursor.pos()) or app.primaryScreen()
    if screen is None:
        return
    g = screen.availableGeometry()
    try:
        w,h = map(int,saved)
        if min(w,h)<1:
            raise ValueError
    except (ValueError,TypeError):
        w,h = width, round(g.height()*.92)
    w = min(w,max(1,g.width()-32))
    h = min(h,max(1,g.height()-64))
    dialog.resize(w,h)
    point = dialog.pos() if positioned else g.center()-QtCore.QPoint(dialog.width()//2,(dialog.height()+36)//2)
    dialog.move(max(g.left()+6,min(point.x(),g.right()-dialog.width()-20)),
                max(g.top()+6,min(point.y(),g.bottom()-dialog.height()-50)))


def scroll(body):
    area = W.QScrollArea()
    area.setObjectName("rigArea")
    area.setFrameShape(W.QFrame.NoFrame)
    area.setWidgetResizable(True)
    body.setStyleSheet(STYLE)
    area.setWidget(body)
    area.viewport().setObjectName("rigArea")
    return area


def card(layout, title=None):
    box = W.QFrame()
    box.setObjectName("card")
    col = W.QVBoxLayout(box)
    col.setContentsMargins(12,10,12,12)
    col.setSpacing(8)
    if title:
        cap = W.QLabel(title.upper())
        cap.setObjectName("caption")
        col.addWidget(cap)
    layout.addWidget(box,0 if title else 1)
    return col


def header(tabs, title="Lookdev Rig", sub="Asset materials, lighting library and turntable", icon=None):
    """Icon, name and one line. tabs: a tab widget whose tabs go on the right, or None."""
    bar = W.QWidget()
    bar.setObjectName("tool_head")
    line = W.QHBoxLayout(bar)
    line.setContentsMargins(18,12,18,12)
    line.setSpacing(12)
    given, icon = icon, W.QLabel()
    pm = QtGui.QPixmap(32,32)
    pm.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pm)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setPen(QtGui.QPen(QtGui.QColor("#4ec9c9"),1.8))
    painter.drawEllipse(2,2,23,23)
    painter.setBrush(QtGui.QColor("#dedede"))
    painter.setPen(QtCore.Qt.NoPen)
    painter.drawEllipse(7,6,7,5)
    for i,color in enumerate(("#4ec9c9","#888","#eee")):
        painter.fillRect(13+6*i,22,5,8,QtGui.QColor(color))
    painter.end()
    icon.setPixmap(given or pm)
    line.addWidget(icon)
    col = W.QVBoxLayout()
    col.setSpacing(2)
    for text,style in ((title,"tool_title"),(sub,"tool_sub")):
        label = W.QLabel(text)
        label.setObjectName(style)
        label.setWordWrap(True)
        col.addWidget(label)
    line.addLayout(col,1)
    if tabs is None:
        return bar
    nav = W.QTabBar()
    nav.setObjectName("rig_nav")
    nav.setExpanding(False)
    for i in range(tabs.count()):
        nav.addTab(tabs.tabText(i))
    nav.setCurrentIndex(tabs.currentIndex())
    nav.currentChanged.connect(tabs.setCurrentIndex)
    tabs.currentChanged.connect(nav.setCurrentIndex)
    tabs.tabBar().hide()
    line.addWidget(nav)
    return bar


# Shared by both panels, scoped to the open Max file.
import json
import os
import re

LOCATION = "studio_rig_location_v1"


def location(rt):
    if not hasattr(rt, "fileProperties"):
        return ""
    fp, group = rt.fileProperties, rt.Name("custom")
    i = fp.findProperty(group, LOCATION)
    return str(fp.getPropertyValue(group, i)) if i and int(i) > 0 else ""


def shot_name(value):
    if (not value or value.endswith((".", " ")) or re.search(r'[\\/:*?"<>|\x00-\x1f]', value)
            or re.match(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)', value, re.I)):
        raise ValueError("Choose a valid shot name.")
    return value


def custom_context(rt):
    raw = location(rt)
    if not raw:
        return None
    config = json.loads(raw)
    root = config["folder"]
    if not os.path.isabs(root) or not os.path.isdir(root):
        raise ValueError("Rig folder offline. Reconnect or choose a folder in Storage.")
    shot = shot_name(config["shot"] or os.path.splitext(str(rt.maxFileName))[0])
    join = os.path.join
    shots = join(root, "Shots")
    names = [d.name for d in os.scandir(shots) if d.is_dir()] if os.path.isdir(shots) else []
    rigs = join(root, "Rigs")
    return dict(custom=True, project=os.path.basename(root) or root, project_dir=root,
                seq="Custom", shot=shot, shots=sorted(set(names+[shot])), master=shot, seq_master="Custom",
                root=rigs, own_root=rigs, root_of=lambda _: rigs, seq_root=join(root,"Library","Sequence"),
                project_root=join(root,"Library","Project"), projects=join(shots,shot),
                projects_of=lambda sh: join(shots,shot_name(sh)))


def storage_dialog(parent, rt):
    raw = location(rt)
    try:
        config = json.loads(raw or "{}")
    except ValueError:
        config = {}
    dlg = W.QDialog(parent)
    dlg.setWindowTitle("Storage · Light Rig and Lookdev Rig")
    dlg.setMinimumWidth(480)
    form = W.QFormLayout(dlg)
    mode = W.QComboBox()
    mode.addItems(["Automatic · Studio pipeline", "Custom folder"])
    form.addRow("Location", mode)
    line = W.QHBoxLayout()
    folder = W.QLineEdit(config.get("folder",""))
    pick = W.QPushButton("Browse…")
    line.addWidget(folder)
    line.addWidget(pick)
    form.addRow("Project folder", line)
    shot = W.QLineEdit(config.get("shot",""))
    shot.setPlaceholderText(str(rt.maxFileName) or "Enter a shot name or save the scene first")
    form.addRow("Shot name", shot)
    form.addRow(W.QLabel("Blank uses the scene filename. Save the .max to keep this choice.\nChanging folders does not move existing publications."))
    btn = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
    form.addRow(btn)
    def browse():
        path = W.QFileDialog.getExistingDirectory(dlg, "Project folder", folder.text())
        if path:
            folder.setText(path)
    def toggle():
        for field in (pick,folder,shot):
            field.setEnabled(bool(mode.currentIndex()))
    def save():
        try:
            val = ""
            if mode.currentIndex():
                path = folder.text().strip()
                if not os.path.isabs(path) or not os.path.isdir(path):
                    raise ValueError("Choose an existing project folder.")
                name = shot.text().strip()
                shot_name(name or os.path.splitext(str(rt.maxFileName))[0])
                val = json.dumps(dict(folder=os.path.normpath(path),shot=name))
            if location(rt) != raw:
                raise ValueError("Scene settings changed. Reopen Storage.")
            rt.fileProperties.addProperty(rt.Name("custom"),LOCATION,val)
            if location(rt) != val:
                raise ValueError("Could not save the project folder.")
            dlg.accept()
        except Exception as exc:
            W.QMessageBox.warning(dlg,"Storage",str(exc))
    pick.clicked.connect(browse)
    mode.currentIndexChanged.connect(toggle)
    mode.setCurrentIndex(int(bool(raw)))
    toggle()
    btn.accepted.connect(save)
    btn.rejected.connect(dlg.reject)
    return (dlg.exec if hasattr(dlg,"exec") else dlg.exec_)()
