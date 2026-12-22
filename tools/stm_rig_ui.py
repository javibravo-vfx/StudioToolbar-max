"""Common presentation for Light Rig and Lookdev Rig. All sizes are Qt logical pixels."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets as W
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets as W

VERSION = "3.10.2"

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


def header(tabs):
    bar = W.QWidget()
    bar.setObjectName("tool_head")
    line = W.QHBoxLayout(bar)
    line.setContentsMargins(18,12,18,12)
    line.setSpacing(12)
    icon = W.QLabel()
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
    icon.setPixmap(pm)
    line.addWidget(icon)
    col = W.QVBoxLayout()
    col.setSpacing(2)
    for text,style in (("Lookdev Rig","tool_title"),("Asset materials, lighting library and turntable","tool_sub")):
        label = W.QLabel(text)
        label.setObjectName(style)
        label.setWordWrap(True)
        col.addWidget(label)
    line.addLayout(col,1)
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
