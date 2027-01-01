"""Common presentation for Light Rig and Lookdev Rig. All sizes are Qt logical pixels."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W

VERSION = "4.27.0"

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


TAG = QtCore.Qt.UserRole + 2                 # of a cell in column 1: True draws it as a teal label, like the versions
KEY = QtCore.Qt.UserRole + 1                 # of a row: its name in the memory of what is folded


class RigTree(W.QTreeWidget):
    """The list of the rig windows with folders: an arrow, an icon and the name; the version as a teal label (column 1).
    Remembers what was folded and the width of its columns: state() and restore()."""
    ROW = 28
    changed = QtCore.Signal()

    def __init__(self, heads, widths, stretch=()):
        super().__init__()
        self.folds, self._filling = {}, False
        self.setHeaderLabels(heads)
        self.setUniformRowHeights(True)
        self.setIndentation(18)
        self.setIconSize(QtCore.QSize(16, 16))
        self.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        self.setExpandsOnDoubleClick(False)
        self.setItemDelegate(_VersionDelegate(self))
        self.setStyleSheet(LIST + "QTreeWidget::item {padding:0 3px;} QTreeWidget::branch:selected {background-color:#265460;}")
        h = self.header()
        h.setSectionsMovable(False)
        h.setStretchLastSection(False)
        h.setMinimumSectionSize(40)
        for i, w in enumerate(widths):
            if i in stretch:
                h.setSectionResizeMode(i, W.QHeaderView.Stretch)
            else:
                self.setColumnWidth(i, w)
        h.sectionResized.connect(lambda *_: self.changed.emit())
        self.itemCollapsed.connect(lambda it: self._folded(it, False))
        self.itemExpanded.connect(lambda it: self._folded(it, True))

    def _folded(self, it, on):
        if not self._filling and it.data(0, KEY):
            self.folds[it.data(0, KEY)] = on
            self.changed.emit()

    def begin(self):
        """Before filling it again."""
        self._filling, self._at = True, self.verticalScrollBar().value()
        self.clear()

    def end(self):
        self._filling = False
        self.verticalScrollBar().setValue(self._at)

    def row(self, parent, texts, key, icon=None, bold=False, open=None):
        """open: unfolded unless it was left folded, and the other way round. None: it holds nothing."""
        it = W.QTreeWidgetItem(self if parent is None else parent, [str(t) for t in texts])
        it.setData(0, KEY, key)
        if icon is not None:
            it.setIcon(0, icon)
        if bold:
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
            it.setForeground(0, QtGui.QColor("#ffffff"))
        for c in range(3, self.columnCount()):
            it.setForeground(c, QtGui.QColor("#a2a2a2"))
        for c in range(len(texts)):
            it.setToolTip(c, str(texts[c]))
        return it

    def fold(self, it, open=True):
        """After its rows are in: unfolded or not, as it was left."""
        it.setExpanded(self.folds.get(it.data(0, KEY), open))

    def button(self, it, col, *buttons):
        cell = W.QWidget()
        cell.setObjectName("row_cell")
        line = W.QHBoxLayout(cell)
        line.setContentsMargins(0, 2, 6, 2)
        line.setSpacing(6)
        line.addStretch()
        for text, slot, main in buttons:
            b = W.QPushButton(text)
            b.setObjectName("row_update" if main else "row_button")
            b.setAutoDefault(False)
            # the click can fill the list again, which deletes this button: once the click is over
            b.clicked.connect(lambda *_, f=slot: QtCore.QTimer.singleShot(0, f))
            line.addWidget(b)
        self.setItemWidget(it, col, cell)
        cell.ensurePolished()
        for b in cell.findChildren(W.QPushButton):
            b.ensurePolished()
        if self.columnWidth(col) < cell.sizeHint().width():        # a width kept from before can be short for it
            self.setColumnWidth(col, cell.sizeHint().width())
        return cell

    def drawBranches(self, p, rect, index):
        if not self.model().hasChildren(index):
            return
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor("#d8d8d8"))
        x, y = rect.right() - 8, rect.center().y() + 1
        pts = ((-4, -3), (6, -3), (1, 4)) if self.isExpanded(index) else ((-2, -5), (-2, 5), (5, 0))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x + a, y + b) for a, b in pts]))
        p.restore()

    def state(self):
        return dict(widths(self), folds={k: v for k, v in list(self.folds.items())[-200:]})

    def restore(self, saved):
        set_widths(self, saved)
        self.folds.update((saved or {}).get("folds") or {})
        self._filling = True                                    # rows already in the list
        for it in self.findItems("", QtCore.Qt.MatchContains | QtCore.Qt.MatchRecursive):
            if it.data(0, KEY) in self.folds:
                it.setExpanded(self.folds[it.data(0, KEY)])
        self._filling = False


class _VersionDelegate(W.QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return QtCore.QSize(super().sizeHint(opt, index).width(), RigTree.ROW)

    def initStyleOption(self, opt, index):
        super().initStyleOption(opt, index)
        if index.column() == 0:
            opt.textElideMode = QtCore.Qt.ElideMiddle        # the end of a file name has its version

    def paint(self, p, opt, index):
        text = str(index.data() or "")
        if index.column() != 1 or not (text.startswith("v") or index.data(TAG)):
            return super().paint(p, opt, index)
        w = opt.fontMetrics.horizontalAdvance(text) + 16
        r = QtCore.QRectF(opt.rect.left() + 2.5, opt.rect.top() + 4.5, min(w, opt.rect.width() - 6), opt.rect.height() - 9)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor("#2f7d86"), 1))
        p.setBrush(QtGui.QColor("#263639"))
        p.drawRoundedRect(r, 2, 2)
        p.setPen(QtGui.QColor("#4ec9c9"))
        p.setFont(opt.font)
        p.drawText(r, QtCore.Qt.AlignCenter, text)
        p.restore()


def engine_name(cls):
    """The renderer's class as it is read: V_Ray_GPU_7__update_3_1 is "V-Ray GPU 7 · update 3.1"; V-Ray that isn't GPU says CPU."""
    text = str(cls or "").replace("V_Ray", "V-Ray")
    text, _s, update = text.partition("__")
    text = re.sub(r"(?<=\d)_(?=\d)", ".", text).replace("_", " ").strip()
    update = re.sub(r"(?<=\d)_(?=\d)", ".", update).replace("_", " ").strip()
    if re.match(r"v-?ray", text, re.I) and "gpu" not in text.lower():
        text = re.sub(r"^(v-?ray)", r"\1 CPU", text, flags=re.I)
    return text + (f" · {update}" if update else "")


def widths(tree):
    """{"cols": {name: width}} of the columns of any list that can be dragged and are shown."""
    h = tree.header()
    n = tree.columnCount()
    skip = {n - 1} if h.stretchLastSection() else set()
    return {"cols": {tree.headerItem().text(i) or str(i): h.sectionSize(i) for i in range(n)
                     if i not in skip and not tree.isColumnHidden(i) and h.sectionResizeMode(i) == W.QHeaderView.Interactive}}


def set_widths(tree, saved):
    cols = (saved or {}).get("cols") or {}
    for i in range(tree.columnCount()):
        w = cols.get(tree.headerItem().text(i) or str(i))
        if w and tree.header().sectionResizeMode(i) == W.QHeaderView.Interactive:
            tree.setColumnWidth(i, max(40, min(2000, int(w))))


# buttons inside those lists
FOOT_BUTTON = """
    QPushButton {color:#d0d0d0; background:#2a2a2a; border:1px solid #444; border-radius:3px; padding:0 12px; font-size:9pt; font-weight:400; min-width:0; min-height:28px; max-height:28px;}
    QPushButton:hover {background:#414141;}
    QPushButton:disabled {color:#5c5c5c; background:#262626; border-color:#333;}
    QPushButton::menu-indicator {width:0;}
"""
FOOT_SECOND = FOOT_BUTTON + """
    QPushButton {color:#b4f4f1; background:#213c40; border-color:#459fa4; font-weight:600; min-width:76px;}
    QPushButton:hover {background:#2e5459;}
    QPushButton:disabled {color:#5c5c5c; background:#262626; border-color:#333;}
"""
FOOT_MAIN = FOOT_BUTTON + """
    QPushButton {color:#fff; background:#277d8a; border-color:#4ec9c9; font-weight:600; min-width:76px;}
    QPushButton:hover {background:#308b98;}
    QPushButton:disabled {color:#5c5c5c; background:#262626; border-color:#333;}
"""


def foot_buttons(footer):
    """The buttons at the bottom of a window or page: one height and one type size; the colour says which is the main one."""
    for b in footer.findChildren(W.QPushButton):
        b.setMinimumWidth(0)
        b.setFixedHeight(30)
        b.setStyleSheet({"ok_btn": FOOT_MAIN, "publishVersion": FOOT_SECOND}.get(b.objectName(), FOOT_BUTTON))


ROW_BUTTONS = """
    QWidget#row_cell {background:transparent;}
    QPushButton#row_update, QPushButton#row_button {background:#2a2a2a; padding:2px 11px; font-size:8.5pt; border-radius:3px;}
    QPushButton#row_update {color:#efb75a; border:1px solid #8a6a2c;}
    QPushButton#row_update:hover {background:#3c3524;}
    QPushButton#row_button {color:#d0d0d0; border:1px solid #4a4a4a;}
    QPushButton#row_button:hover {border-color:#4ec9c9;}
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
