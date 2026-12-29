"""
Lookdev Rig — window opened from the Studio Toolbar (Lookdev button).

    from studio_lookdev_max import ui
    ui.show()

Layout in the spirit of Studio Library:
    top bar      search · renderer · refresh library · open folder
    sidebar      All / Missing preview / tags from the sidecars
    grid         HDRI thumbnails — size from the slider or Ctrl + mouse wheel
    right panel  preview (scales with the panel), RIG options, CAMERA · LIVE (orbit, height,
                 distance, zoom, From view), TURNTABLE · LIVE (start, frames, direction),
                 REFERENCES, DOME · LIVE controls, RENDER QUEUE (HDRIs selected in the grid ×
                 beauty / clay passes)
    status bar   last message (click for history) · thumbnail size

Window position / size, panel sizes, thumbnail size, filter, preset, last HDRI and the rig
options — camera and dome sliders included, so Delete rig + Build gives the same rig — are
remembered per user in ~/.studio-toolbar/lookdev_rig.ini. Reset puts them back to the defaults.
"""

import configparser
import json
import os
import sys

import pymxs

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:  # Max 2024 and older
    from PySide2 import QtCore, QtGui, QtWidgets

_tools = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _tools not in sys.path:
    sys.path.insert(0,_tools)
import stm_rig_ui as presentation

from . import builder, adapters
from .builder import core

rt = pymxs.runtime


SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".studio-toolbar", "lookdev_rig.ini")

THUMB_MIN, THUMB_MAX, THUMB_DEFAULT = 96, 512, 176

# ── palette (shared with StudioLibrary MAX) ──────────────────────────────────
C_BG = "#1C1C1C"
C_PANEL = "#232323"
C_BORDER = "#2E2E2E"
C_BORDER_HI = "#484848"
C_TEXT = "#C8C8C8"
C_TEXT_DIM = "#666666"
C_SEL_BG = "#303030"
C_SEL_TEXT = "#E8E8E8"
C_BTN = "#2A2A2A"
C_BTN_HO = "#353535"
C_STATUS = "#1A1A1A"
C_ACCENT = "#4ec9c9"
C_ACCENT_BG = "#2f7f8f"
C_OK, C_WARN, C_ERR = "#70aa70", "#d4b44a", "#e06060"

STYLE = """
QTabWidget#maintabs::pane {{ border: none; }}
QTabWidget#maintabs > QTabBar::tab {{ background: transparent; color: #8c8c8c; padding: 7px 22px; border: none;
    border-bottom: 2px solid transparent; font-size: 9pt; font-weight: 600; }}
QTabWidget#maintabs > QTabBar::tab:selected {{ color: #e8e8e8; border-bottom: 2px solid #4ec9c9; }}
QTabWidget#maintabs > QTabBar::tab:hover:!selected {{ color: #d0d0d0; }}
QDialog {{ background-color: {bg}; color: {text};
          font-family: "Segoe UI","Tahoma",sans-serif; font-size: 9pt; }}
QLabel {{ color: {text}; background: transparent; }}
QLabel#dim {{ color: {dim}; }}
QLabel#title {{ color: {seltext}; font-size: 10pt; font-weight: bold; }}
QLabel#appname {{ color: {seltext}; font-size: 10pt; font-weight: bold; letter-spacing: 1px; }}
QLabel#badge {{ color: {accent}; border: 1px solid {accentbg}; border-radius: 2px; padding: 1px 6px; }}
QLabel#badge[error="true"] {{ color: {err}; border-color: #884444; }}
QLabel#formlabel {{ color: #8a8a8a; }}
QLabel#section {{ color: {dim}; font-size: 8pt; font-weight: bold; letter-spacing: 1px; }}
QFrame#topbar {{ background-color: {panel}; border-bottom: 1px solid {border}; }}
QFrame#statusbar {{ background-color: {status}; border-top: 1px solid {border}; }}
QFrame#sep {{ background-color: {border}; max-height: 1px; min-height: 1px; border: none; }}
QWidget#rightpanel, QScrollArea#rightscroll {{ background-color: {panel}; border: none; }}
QLineEdit {{ background-color: {bg}; color: {text}; border: 1px solid {border};
            border-radius: 2px; padding: 3px 6px; selection-background-color: {accentbg}; }}
QLineEdit:focus {{ border-color: {borderhi}; }}
QListWidget {{ background-color: {bg}; color: {text}; border: none; outline: none; }}
QListWidget#sidebar {{ background-color: {panel}; padding-top: 4px; }}
QListWidget#sidebar::item {{ padding: 4px 10px; }}
QListWidget#sidebar::item:selected {{ background-color: {selbg}; color: {seltext};
            border-left: 2px solid {accent}; }}
QListWidget#grid {{ padding: 8px; }}
QListWidget#grid::item {{ color: {text}; border-radius: 2px; }}
QListWidget#grid::item:hover {{ background-color: #262626; }}
QListWidget#grid::item:selected {{ background-color: {selbg}; color: {seltext};
            border: 1px solid {accentbg}; }}
QComboBox, QPushButton, QToolButton {{ background-color: {btn}; color: {text};
            border: 1px solid {border}; border-radius: 2px; padding: 4px 10px; min-height: 16px; }}
QComboBox:hover, QPushButton:hover, QToolButton:hover {{ background-color: {btnho};
            border-color: {borderhi}; }}
QPushButton:pressed, QToolButton:pressed {{ background-color: #202020; }}
QPushButton#primary {{ background-color: {accentbg}; border-color: {accent}; color: #ffffff;
            font-weight: bold; }}
QPushButton#primary:hover {{ background-color: #36909f; }}
QPushButton:disabled, QToolButton:disabled {{ color: #4a4a4a; border-color: #262626; }}
QToolButton::menu-button {{ border-left: 1px solid {border}; width: 14px; }}
QToolButton#mode {{ padding: 3px 12px; }}
QToolButton#mode:checked {{ background-color: {accentbg}; border-color: {accent}; color: {seltext}; }}
QComboBox QAbstractItemView {{ background-color: {panel}; color: {text};
            selection-background-color: {selbg}; border: 1px solid {border}; }}
QDoubleSpinBox, QSpinBox {{ padding-right: 4px; background-color: {bg}; color: {text};
            border: 1px solid {border}; border-radius: 2px; min-height: 18px; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button, QSpinBox::up-button, QSpinBox::down-button {{
            subcontrol-origin: border; width: 0px; height: 0px; border: none; }}
QDoubleSpinBox:disabled, QSpinBox:disabled {{ color: #4a4a4a; }}
QSlider::groove:horizontal {{ height: 3px; background: {border}; border-radius: 1px; }}
QSlider::sub-page:horizontal {{ background: #3d6d75; border-radius: 1px; }}
QSlider::handle:horizontal {{ background: #a0a0a0; width: 10px; margin: -5px 0; border-radius: 5px; }}
QSlider::handle:horizontal:hover {{ background: {seltext}; }}
QSlider::handle:horizontal:disabled {{ background: #444444; }}
QSlider::sub-page:horizontal:disabled {{ background: {border}; }}
QCheckBox {{ color: {text}; spacing: 6px; }}
QCheckBox:disabled {{ color: #4a4a4a; }}
QCheckBox::indicator {{ width: 12px; height: 12px; border: 1px solid {borderhi};
            border-radius: 2px; background: {bg}; }}
QCheckBox::indicator:checked {{ background: {accentbg}; border-color: {accent}; }}
QSplitter::handle {{ background-color: {border}; }}
QSplitter::handle:horizontal {{ width: 2px; }}
QScrollBar:vertical {{ background: {bg}; width: 12px; margin: 0; border-left: 1px solid {border}; }}
QScrollBar::handle:vertical {{ background: {accentbg}; min-height: 28px; border-radius: 4px; margin: 2px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{ background: {accent}; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: {bg}; height: 12px; margin: 0; border-top: 1px solid {border}; }}
QScrollBar::handle:horizontal {{ background: {accentbg}; min-width: 28px; border-radius: 4px; margin: 2px; }}
QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed {{ background: {accent}; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QMenu {{ background-color: {panel}; color: {text}; border: 1px solid {border}; }}
QMenu::item {{ padding: 5px 20px 5px 10px; }}
QMenu::item:selected {{ background-color: {selbg}; color: {seltext}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 3px 6px; }}
QToolTip {{ background-color: #2a2a2a; color: {text}; border: 1px solid {border}; padding: 3px 6px; }}
""".format(bg=C_BG, panel=C_PANEL, border=C_BORDER, borderhi=C_BORDER_HI, text=C_TEXT,
           dim=C_TEXT_DIM, selbg=C_SEL_BG, seltext=C_SEL_TEXT, btn=C_BTN, btnho=C_BTN_HO,
           status=C_STATUS, accent=C_ACCENT, accentbg=C_ACCENT_BG, err=C_ERR)

# the separate windows, with the backgrounds of the other rigs
VIEW_STYLE = """
QDialog, QFrame#topbar, QWidget#rightpanel, QScrollArea#rightscroll, QSplitter { background-color: #282828; }
QFrame#topbar { border-bottom: 1px solid #3a3a3a; }
QFrame#statusbar { background-color: #242424; border-top: 1px solid #3a3a3a; }
QListWidget#grid, QListWidget#sidebar { background-color: #1e2021; border: 1px solid #424547; border-radius: 4px; }
QSplitter::handle { background-color: #282828; }
QSplitter::handle:horizontal { width: 6px; }
QLabel#dim { color: #9b9b9b; }
QLabel#formlabel { color: #b0b0b0; }
QLabel#section { color: #a4a4a4; }
QFrame#topbar QPushButton, QFrame#topbar QToolButton, QFrame#topbar QComboBox, QWidget#rightpanel QPushButton, QWidget#rightpanel QComboBox { border: 1px solid #444444; border-radius: 3px; }
QWidget#rightpanel QPushButton#primary { border-color: #4ec9c9; }
QFrame#topbar QPushButton:hover, QFrame#topbar QToolButton:hover, QWidget#rightpanel QPushButton:hover { border-color: #4ec9c9; }
"""
ICONS = {}

FILTER_ALL, FILTER_MISSING, FILTER_TAG, FILTER_DIR = "all", "missing", "tag:", "dir:"
MODE_HDRI, MODE_LIGHTS = "hdri", "lights"     # library of dome HDRIs / of light textures
FORM_LABEL_W = 82
RIGHT_MIN_W = 340
SWATCH_W = 40
CORNER_LABELS = (("bottom_right", "Bottom right"), ("bottom_left", "Bottom left"),
                 ("top_right", "Top right"), ("top_left", "Top left"))


def _srgb_to_lin(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(v):
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * (v ** (1 / 2.4)) - 0.055


def _qcolor_from_linear(rgb):
    return QtGui.QColor(*[int(round(_lin_to_srgb(c) * 255)) for c in rgb[:3]])


def _linear_from_qcolor(qc):
    return tuple(_srgb_to_lin(c / 255.0) for c in (qc.red(), qc.green(), qc.blue()))


# ── settings ─────────────────────────────────────────────────────────────────
def load_settings():
    cfg = configparser.ConfigParser()
    cfg.read(SETTINGS_PATH, encoding="utf-8")
    return dict(cfg["window"]) if "window" in cfg else {}


def save_settings(**values):
    try:
        cfg = configparser.ConfigParser()
        cfg.read(SETTINGS_PATH, encoding="utf-8")
        if "window" not in cfg:
            cfg["window"] = {}
        for k, v in values.items():
            cfg["window"][k] = "" if v is None else str(v)
        os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
            cfg.write(fh)
    except Exception as exc:  # noqa: BLE001
        print("[Lookdev Rig] save settings: %s" % exc)


def _short_path(p, keep=2):
    parts = os.path.normpath(p).split(os.sep)
    return p if len(parts) <= keep + 1 else os.path.join(parts[0] + os.sep, "…", *parts[-keep:])


def _same_path(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _scene_dir():
    """Folder of the open .max ("" when the scene was never saved)."""
    try:
        return str(rt.maxFilePath or "")
    except Exception:  # noqa: BLE001
        return ""


def _project_hdri_dir(create=False):
    """<folder of the .max>\\hdri (made by the Studio Toolbar with the task folders), or None."""
    return core.project_hdri_dir(_scene_dir(), create=create)


def _max_main_window():
    try:
        import qtmax
        return qtmax.GetQMaxMainWindow()
    except ImportError:
        return None


def _placeholder(w, h, text):
    pm = QtGui.QPixmap(w, h)
    pm.fill(QtGui.QColor("#262626"))
    p = QtGui.QPainter(pm)
    p.setPen(QtGui.QColor("#555555"))
    p.drawText(pm.rect(), QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, text)
    p.end()
    return pm


def _sep():
    f = QtWidgets.QFrame()
    f.setObjectName("sep")
    return f


def _section(text):
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 10, 0, 2)
    lbl = QtWidgets.QLabel(text.upper())
    lbl.setObjectName("section")
    lay.addWidget(lbl)
    line = _sep()
    lay.addWidget(line, 1)
    lay.setAlignment(line, QtCore.Qt.AlignVCenter)
    return w


# ── widgets ──────────────────────────────────────────────────────────────────
class _Preview(QtWidgets.QLabel):
    """Lat-long preview that always fills the panel width at 2:1."""

    def __init__(self, parent=None):
        super(_Preview, self).__init__(parent)
        self._src = None
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setMinimumWidth(200)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.setStyleSheet("background-color: #262626; border: 1px solid %s;" % C_BORDER)

    def set_source(self, pixmap):
        self._src = pixmap
        self._update()

    def resizeEvent(self, e):
        super(_Preview, self).resizeEvent(e)
        self._update()

    def _update(self):
        w = max(1, self.width())
        h = max(1, w // 2)
        if self.height() != h:
            self.setFixedHeight(h)
        if self._src is None or self._src.isNull():
            self.setPixmap(_placeholder(w - 2, h - 2, "No preview"))
        else:
            self.setPixmap(self._src.scaled(w - 2, h - 2, QtCore.Qt.IgnoreAspectRatio,
                                            QtCore.Qt.SmoothTransformation))


class _ElidedLabel(QtWidgets.QLabel):
    """One-line label that elides with "…" instead of widening the panel; full text in tooltip."""

    def __init__(self, text="", parent=None):
        super(_ElidedLabel, self).__init__(parent)
        self._full = ""
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.setMinimumWidth(10)
        self.setText(text)

    def setText(self, text):
        self._full = text or ""
        self.setToolTip(self._full if self._full else "")
        self._elide()

    def text(self):
        return self._full

    def resizeEvent(self, e):
        super(_ElidedLabel, self).resizeEvent(e)
        self._elide()

    def _elide(self):
        fm = self.fontMetrics()
        QtWidgets.QLabel.setText(self, fm.elidedText(self._full, QtCore.Qt.ElideRight,
                                                     max(10, self.width())))

    def sizeHint(self):
        return QtCore.QSize(10, self.fontMetrics().height() + 2)


class _SliderRow(QtWidgets.QWidget):
    """Label + slider + value box, kept in sync. Emits valueChanged(float)."""
    valueChanged = QtCore.Signal(float)

    def __init__(self, lo, hi, step, decimals, suffix="", default=0.0, parent=None):
        super(_SliderRow, self).__init__(parent)
        self._scale = 10 ** decimals
        self._default = default
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(int(lo * self._scale), int(hi * self._scale))
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(lo, hi)
        self.spin.setDecimals(decimals)
        self.spin.setSingleStep(step)
        self.spin.setSuffix(suffix)
        widest = max(("%.*f%s" % (decimals, v, suffix) for v in (lo, hi)), key=len)
        self.spin.setFixedWidth(self.spin.fontMetrics().horizontalAdvance(widest + "  ") + 16)
        self.spin.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.NoButtons)
        self.spin.setToolTip("Double-click the slider to reset")
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        self.slider.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj is self.slider and ev.type() == QtCore.QEvent.MouseButtonDblClick:
            self.set_value(self._default)
            self.valueChanged.emit(self._default)
            return True
        return super(_SliderRow, self).eventFilter(obj, ev)

    def _from_slider(self, v):
        self.spin.blockSignals(True)
        self.spin.setValue(v / float(self._scale))
        self.spin.blockSignals(False)
        self.valueChanged.emit(v / float(self._scale))

    def _from_spin(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(v * self._scale)))
        self.slider.blockSignals(False)
        self.valueChanged.emit(v)

    def value(self):
        return self.spin.value()

    def set_value(self, v):
        for w in (self.slider, self.spin):
            w.blockSignals(True)
        self.spin.setValue(v)
        self.slider.setValue(int(round(v * self._scale)))
        for w in (self.slider, self.spin):
            w.blockSignals(False)


# ── window ───────────────────────────────────────────────────────────────────
def _shell_drag(path, hwnd=None):
    """
    Drags `path` exactly as Explorer does (Windows): the data object of the shell for that file and
    SHDoDragDrop. A Qt drag always carries the path as text as well, and a path field of 3ds Max
    pastes that text where it is dropped, after the path it had; with the shell's object, Max takes
    the file and replaces the path. Returns False if it could not be done (then the Qt drag is used).
    """
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes, byref, c_void_p, c_wchar_p, POINTER

    class GUID(ctypes.Structure):
        _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort),
                    ("d4", ctypes.c_ubyte * 8)]

    ole32 = ctypes.OleDLL("ole32")
    shell32 = ctypes.OleDLL("shell32")

    def guid(text):
        g = GUID()
        ole32.CLSIDFromString(c_wchar_p(text), byref(g))
        return g

    def method(ptr, index, restype, *argtypes):
        vtbl = ctypes.cast(ptr, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(vtbl[index])

    item, data = c_void_p(), c_void_p()
    try:
        shell32.SHCreateItemFromParsingName.argtypes = [c_wchar_p, c_void_p, POINTER(GUID), POINTER(c_void_p)]
        shell32.SHCreateItemFromParsingName(os.path.normpath(path), None,
                                            byref(guid("{43826d1e-e718-42ee-bc55-a1e261c37bfe}")), byref(item))
        # IShellItem::BindToHandler(pbc, BHID_DataObject, IID_IDataObject, &data)
        bind = method(item, 3, ctypes.HRESULT, c_void_p, POINTER(GUID), POINTER(GUID), POINTER(c_void_p))
        bind(item, None, byref(guid("{B8C0BD9F-ED24-455c-83E6-D5390C4FE8C4}")),
             byref(guid("{0000010e-0000-0000-C000-000000000046}")), byref(data))
        effect = wintypes.DWORD(0)
        shell32.SHDoDragDrop.argtypes = [wintypes.HWND, c_void_p, c_void_p, wintypes.DWORD, POINTER(wintypes.DWORD)]
        shell32.SHDoDragDrop(hwnd, data, None, 1, byref(effect))  # 1 = DROPEFFECT_COPY
        return True
    except Exception as exc:  # noqa: BLE001
        print("Lookdev Rig: shell drag failed, using the Qt drag: %s" % exc)
        return False
    finally:
        for ptr in (data, item):
            if ptr.value:
                try:
                    method(ptr, 2, ctypes.c_ulong)(ptr)  # Release
                except Exception:  # noqa: BLE001
                    pass


class _HdriGrid(QtWidgets.QListWidget):
    """The library grid: a thumbnail can be dragged out as its file (onto a Bitmap / VRayBitmap map slot or a
    path field of 3ds Max, onto Explorer…), like dragging the .exr / .hdr from a folder."""

    PATH_ROLE = QtCore.Qt.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)
        self.setDefaultDropAction(QtCore.Qt.CopyAction)

    # setMovement(Static) and setViewMode() turn dragging off in a QListView: it comes back on after them
    def setMovement(self, movement):
        super().setMovement(movement)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)

    def setViewMode(self, mode):
        super().setViewMode(mode)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)

    def mimeTypes(self):
        return ["text/uri-list"]

    def mimeData(self, items):
        paths = [os.path.normpath(p) for p in (it.data(self.PATH_ROLE) for it in items) if p]
        md = QtCore.QMimeData()
        md.setUrls([QtCore.QUrl.fromLocalFile(p) for p in paths])
        return md

    def startDrag(self, actions):
        it = self.currentItem()
        md = self.mimeData(self.selectedItems() or ([it] if it else []))
        if not md.urls():
            return
        try:
            hwnd = int(self.window().winId())
        except Exception:  # noqa: BLE001
            hwnd = None
        if _shell_drag(md.urls()[0].toLocalFile(), hwnd):
            return
        drag = QtGui.QDrag(self)
        drag.setMimeData(md)
        if it is not None and not it.icon().isNull():
            pm = it.icon().pixmap(160, 80)
            drag.setPixmap(pm)
            drag.setHotSpot(QtCore.QPoint(pm.width() // 2, pm.height() // 2))
        drag.exec(QtCore.Qt.CopyAction)


class LookdevRigDialog(QtWidgets.QDialog):
    """The HDRI / light library and the turntable. HdriLibraryDialog and TurntableDialog (below) show one side each.
    VIEW: "library", "turntable", or "all" (both and Shading in tabs, as until 4.15)."""
    VIEW, TITLE, SUB = "all", "Lookdev Rig", "Asset materials, lighting library and turntable"

    def __init__(self, parent=None):
        super(LookdevRigDialog, self).__init__(parent or _max_main_window())
        self.setWindowTitle(presentation.title(self.TITLE))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowMinMaxButtonsHint)
        self.setMinimumSize(780, 520)
        self.resize(1020, 850)
        self.setStyleSheet(STYLE + (VIEW_STYLE if self.VIEW != "all" else ""))
        self._hdris = []
        self._loading = False
        self._history = []
        self._thumb = THUMB_DEFAULT
        self._settings = load_settings()
        self._rot_delta = self._float_setting("rot_delta", 0.0)   # dome turn over the HDRI default
        self._refs_timer = None
        self._mode = self._settings.get("mode", MODE_HDRI)
        if self._mode not in (MODE_HDRI, MODE_LIGHTS) or self.VIEW == "turntable":
            self._mode = MODE_HDRI
        self._project = _project_hdri_dir()
        self._seq_ctx = self._seq_context()
        if self._lights():
            self._ensure_lights_dir()
        self._root = self._default_root()
        self._recent = self._load_recent()
        self._build_ui()
        self._apply_mode_ui()
        self._geom_timer = QtCore.QTimer(self)
        self._geom_timer.setSingleShot(True)
        self._geom_timer.setInterval(600)
        self._geom_timer.timeout.connect(self._save_layout)
        self._restore_settings()
        self.refresh()

    # -- project hdri folder -------------------------------------------------

    def _chosen_library(self):
        """Last library picked by hand in this mode (never a project folder), else the studio one."""
        studio = self._studio_dir()
        lib = self._settings.get(self._key("library")) or studio
        return lib if os.path.isdir(lib) else studio

    # -- mode: HDRIs (domes) / light textures (area lights) -----------------

    def _lights(self):
        return self._mode == MODE_LIGHTS

    def _key(self, name):
        """Settings key of the current mode: each mode keeps its own library and recent folders."""
        return name if self._mode == MODE_HDRI else "lights_" + name

    def _studio_dir(self):
        return core.LIGHTS_DIR if self._lights() else core.HDRI_DIR

    def _studio_label(self):
        return "Studio lights" if self._lights() else "Studio library"

    def _noun(self):
        return "light textures" if self._lights() else "HDRIs"

    def _default_root(self):
        """The sequence's library when it has files, else the shot's folder, else the last library picked."""
        seq = self._seq_dir()
        if seq and os.path.isdir(seq) and any(not f.startswith("_") for f in os.listdir(seq)):
            return seq
        if not self._lights() and self._project:
            return self._project
        if self._lights() and self._shot_dir():
            return self._shot_dir()
        return self._chosen_library()

    # -- the sequence's library (with its rigs) and the shot's folders ------

    def _seq_context(self):
        try:
            from . import seqlib
            return seqlib.context()
        except Exception:  # noqa: BLE001
            return None

    def _seq_dir(self):
        if not self._seq_ctx:
            return None
        from . import seqlib
        return seqlib.sequence_dir("lights" if self._lights() else "hdri", self._seq_ctx)

    def _is_seq(self, folder):
        d = self._seq_dir()
        return bool(d) and _same_path(folder, d)

    def _shot_dir(self, create=False):
        """This shot's folder of the mode: <folder of the .max>\\hdri or \\lights."""
        if not self._lights():
            return self._project or (_project_hdri_dir(create=True) if create else None)
        from . import seqlib
        return seqlib.shot_lights_dir(_scene_dir(), create=create)

    def _is_shot(self, folder):
        d = self._shot_dir()
        return bool(d) and _same_path(folder, d)

    def _used_files(self):
        try:
            from . import seqlib
            return seqlib.used_files(self._seq_ctx) if self._seq_ctx else set()
        except Exception:  # noqa: BLE001
            return set()

    def _load_recent(self):
        try:
            return [p for p in json.loads(self._settings.get(self._key("recent_libraries"), "[]"))
                    if isinstance(p, str)]
        except ValueError:
            return []

    def _ensure_lights_dir(self):
        """shared/lookdev/lights is made the first time Lights is used (the drive is there)."""
        if not os.path.isdir(core.LIGHTS_DIR) and os.path.isdir(core.LOOKDEV_DIR):
            try:
                os.makedirs(core.LIGHTS_DIR, exist_ok=True)
            except OSError:
                pass

    def set_mode(self, mode):
        if mode == self._mode:
            self._apply_mode_ui()
            return
        self._save_selection()
        self._mode = mode
        self._settings["mode"] = mode
        if self._lights():
            self._ensure_lights_dir()
        self._root = self._default_root()
        self._recent = self._load_recent()
        save_settings(mode=mode, filter=FILTER_ALL)
        self._apply_mode_ui()
        self.sidebar.setCurrentRow(0)
        self.search.clear()
        self.refresh()
        if self._lights():
            self._status("Light textures  ·  select area lights, double-click a texture  ·  %s"
                         % self._root, C_OK)
        else:
            self._status("HDRIs  ·  %s" % self._root, C_OK)

    def _apply_mode_ui(self):
        lights = self._lights()
        for b, m in ((self.b_mode_hdri, MODE_HDRI), (self.b_mode_lights, MODE_LIGHTS)):
            b.blockSignals(True)
            b.setChecked(self._mode == m)
            b.blockSignals(False)
        self.search.setPlaceholderText("Search light textures, tags…" if lights else "Search HDRIs, tags…")
        self.cmb_library.setToolTip(
            ("Light textures for area lights: the shared studio folder (shared\\lookdev\\lights)\n"
             "or any folder. Select V-Ray / Arnold area lights and double-click a texture.")
            if lights else
            ("HDRI library: the shared studio one, or any folder (e.g. a\n"
             "collection on the NAS) to try HDRIs without copying them.\n"
             "Previews of other folders go to shared\\lookdev\\_library_cache — the folder is\n"
             "never written to."))
        self.b_library.setToolTip("Generates missing thumbnails (shared by every DCC toolbar)" if lights else
                                  "Generates missing thumbnails and blurred backgrounds\n"
                                  "in hdri\\_cache (shared by every DCC toolbar)")

    def _is_project(self, folder):
        return bool(self._project) and _same_path(folder, self._project)

    def _sync_project(self):
        """
        Another scene was opened (or saved / its hdri folder created): the project library
        follows it, and becomes the current one when it exists.
        Returns True when the current library changed.
        """
        ctx = self._seq_context()
        if (ctx or {}).get("rig_root") != (self._seq_ctx or {}).get("rig_root"):
            was_seq = self._is_seq(self._root) or self._is_shot(self._root)
            self._seq_ctx = ctx
            self._project = _project_hdri_dir()
            before = self._root
            if was_seq or self._seq_dir():
                self._root = self._default_root()
            if not os.path.isdir(self._root):
                self._root = self._studio_dir()
            return not _same_path(before, self._root)
        proj = _project_hdri_dir()
        if _same_path(proj or "", self._project or ""):
            return False
        if self._lights():                       # light textures don't use the project folder
            self._project = proj
            return False
        old, self._project = self._project, proj
        before = self._root
        if proj:
            self._root = proj
        elif old and _same_path(self._root, old):
            self._root = self._chosen_library()
        if not os.path.isdir(self._root):
            self._root = self._studio_dir()
        return not _same_path(before, self._root)

    def changeEvent(self, e):
        super(LookdevRigDialog, self).changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and self.isActiveWindow() and not getattr(self,"_loading",True):
            tab = getattr(self,"shading",None)
            if hasattr(tab,"check_updates") and not QtWidgets.QApplication.activeModalWidget():
                tab.check_updates()
        if e.type() == QtCore.QEvent.ActivationChange and self.isActiveWindow() \
                and not self._loading and self._sync_project():
            self.refresh()
            self._status("Library: %s  ·  %s" % (self._library_name(self._root), self._root), C_OK)

    # -- UI -----------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        if self.VIEW != "all":
            return self._build_view(root)
        # three tabs: Shading (the asset's materials, tracked like Light Rig) · Library (HDRIs and light
        # textures: browse, drag, double-click onto lights) · Turntable (the lookdev rig, used now and then)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("maintabs")
        self.tabs.setDocumentMode(True)
        root.addWidget(self.tabs, 1)

        try:
            from . import shading_tab
            self.shading = shading_tab.ShadingTab(self)
        except Exception as e:  # noqa: BLE001 — the library must open even if shading can't
            self.shading = QtWidgets.QLabel("Shading could not start:\n%s" % e)
            self.shading.setAlignment(QtCore.Qt.AlignCenter)
        self.tabs.addTab(self.shading, "Shading")

        lib = QtWidgets.QWidget()
        lv = QtWidgets.QVBoxLayout(lib); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(0)
        lv.addWidget(self._build_topbar())
        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._build_sidebar())
        self.splitter.addWidget(self._build_grid())
        self.splitter.addWidget(self._build_right())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([170, 640, 340])
        self.splitter.splitterMoved.connect(lambda *_: self._geom_timer.start())
        lv.addWidget(self.splitter, 1)
        self.tabs.addTab(lib, "Library")
        self.tabs.addTab(self._tt_scroll, "Turntable")
        self.tabs.setCurrentIndex(int(self._settings.get("tab", 0) or 0) if str(self._settings.get("tab", 0)).isdigit() else 0)
        self.tabs.currentChanged.connect(lambda i: save_settings(tab=i))
        head = presentation.header(self.tabs)
        head.setStyleSheet(presentation.STYLE)
        root.insertWidget(0,head)
        root.addWidget(self._build_statusbar())

    def _build_view(self, root):
        """One side only. Every control exists in both, so the logic is the same: the other side's stay hidden."""
        head = presentation.header(None, self.TITLE, self.SUB, ICONS.get(self.VIEW))
        head.setStyleSheet(presentation.STYLE)
        root.addWidget(head)
        root.addWidget(self._build_topbar())
        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        side, grid, right = self._build_sidebar(), self._build_grid(), self._build_right()
        if self.VIEW == "library":
            parts, sizes = (side, grid, right), [170, 640, 320]
            self.dome_box.hide()
            hidden = [self._tt_scroll]
        else:
            parts, sizes = (grid, self._tt_scroll), [470, 500]
            self._tt_col.layout().insertWidget(1, self.dome_box)
            self.lbl_live.hide()
            for w in (self.b_mode_hdri, self.b_mode_lights):
                w.hide()
            hidden = [side, right]
        for w in parts:
            self.splitter.addWidget(w)
        self.splitter.setStretchFactor(0 if self.VIEW == "turntable" else 1, 1)
        self.splitter.setSizes(sizes)
        self.splitter.splitterMoved.connect(lambda *_: self._geom_timer.start())
        for w in hidden:
            w.setParent(self)
            w.hide()
        box = QtWidgets.QVBoxLayout()
        box.setContentsMargins(10, 10, 10, 10)
        box.addWidget(self.splitter)
        root.addLayout(box, 1)
        root.addWidget(self._build_statusbar())

    def _build_topbar(self):
        bar = QtWidgets.QFrame()
        bar.setObjectName("topbar")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)
        name = QtWidgets.QLabel("LOOKDEV RIG")
        name.setObjectName("appname")
        lay.addWidget(name)
        name.setVisible(self.VIEW == "all")
        lay.addSpacing(14 if self.VIEW == "all" else 0)
        self.b_mode_hdri = QtWidgets.QToolButton()
        self.b_mode_lights = QtWidgets.QToolButton()
        grp = QtWidgets.QButtonGroup(bar)
        grp.setExclusive(True)
        for b, text, tip, m in ((self.b_mode_hdri, "HDRI", "HDRIs for the rig and any dome light", MODE_HDRI),
                                (self.b_mode_lights, "Lights",
                                 "Light textures (softboxes, strips…) for area lights:\n"
                                 "select V-Ray / Arnold area lights and double-click a texture", MODE_LIGHTS)):
            b.setObjectName("mode")
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(True)
            grp.addButton(b)
            b.clicked.connect(lambda _=False, m=m: self.set_mode(m))
            lay.addWidget(b)
        lay.addSpacing(6)
        self.cmb_library = QtWidgets.QComboBox()
        self.cmb_library.setMinimumWidth(190)
        self.cmb_library.setMaximumWidth(320)
        self.cmb_library.setToolTip("HDRI library: the shared studio one, or any folder (e.g. a\n"
                                    "collection on the NAS) to try HDRIs without copying them.\n"
                                    "Previews of other folders go to shared\\lookdev\\_library_cache — the folder is\n"
                                    "never written to.")
        self.cmb_library.activated.connect(self._on_library_activated)
        lay.addWidget(self.cmb_library)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search HDRIs, tags…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.textChanged.connect(self._apply_filter)
        lay.addWidget(self.search, 1)
        lay.addSpacing(10)
        self.lbl_renderer = QtWidgets.QLabel()
        self.lbl_renderer.setObjectName("badge")
        lay.addWidget(self.lbl_renderer)

        self.b_library = QtWidgets.QToolButton()
        self.b_library.setText("Refresh library")
        self.b_library.setToolTip("Generates missing thumbnails and blurred backgrounds\n"
                                  "in hdri\\_cache (shared by every DCC toolbar)")
        self.b_library.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
        self.b_library.clicked.connect(lambda: self.on_refresh_library())
        m = QtWidgets.QMenu(self.b_library)
        m.addAction("Missing only", lambda: self.on_refresh_library())
        m.addAction("Missing + Arnold .tx", lambda: self.on_refresh_library(make_tx=True))
        m.addSeparator()
        m.addAction("Rebuild all previews", lambda: self.on_refresh_library(force=True))
        m.addSeparator()
        m.addAction("Reload list", self.refresh)
        m.addAction("Open cache folder", self.on_open_cache)
        self.b_library.setMenu(m)
        lay.addWidget(self.b_library)
        b_folder = QtWidgets.QPushButton("Open folder")
        b_folder.setToolTip("Opens the current library folder")
        b_folder.clicked.connect(self.on_open_folder)
        lay.addWidget(b_folder)
        if self.VIEW == "turntable":
            b_folder.hide()
            b = QtWidgets.QPushButton("HDRI Library…")
            b.setToolTip("The whole library, with folders, tags and previews.\n"
                         "Use in Turntable, there, brings an HDRI here")
            b.clicked.connect(lambda *_: show("library"))
            lay.addWidget(b)
        return bar

    def _build_sidebar(self):
        self.sidebar = QtWidgets.QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setMinimumWidth(130)
        self.sidebar.currentItemChanged.connect(lambda *_: self._on_filter_changed())
        return self.sidebar

    def _build_grid(self):
        self.grid = _HdriGrid()
        self.grid.setObjectName("grid")
        self.grid.setViewMode(QtWidgets.QListView.IconMode)
        self.grid.setResizeMode(QtWidgets.QListView.Adjust)
        self.grid.setMovement(QtWidgets.QListView.Static)
        # Static turns dragging off in a QListView: on again, only to drag the files out (DragOnly)
        self.grid.setDragEnabled(True)
        self.grid.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)
        self.grid.setUniformItemSizes(True)
        self.grid.setSpacing(6)
        self.grid.setWordWrap(True)
        self.grid.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.grid.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.grid.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)   # Ctrl / Shift: render queue
        self.grid.currentItemChanged.connect(self.on_hdri_changed)
        self.grid.itemSelectionChanged.connect(self._update_queue_label)
        self.grid.itemDoubleClicked.connect(self._on_double_click)
        self.grid.viewport().installEventFilter(self)
        self.grid.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_menu)
        return self.grid

    def _form_label(self, text):
        lbl = QtWidgets.QLabel(text)
        lbl.setObjectName("formlabel")
        lbl.setFixedWidth(FORM_LABEL_W)
        return lbl

    def _build_right(self):
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("rightscroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(RIGHT_MIN_W)
        panel = QtWidgets.QWidget()
        panel.setObjectName("rightpanel")
        v = QtWidgets.QVBoxLayout(panel)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(4)

        # ── HDRI preview + details (fixed height: nothing below jumps) ──
        self.preview = _Preview()
        v.addWidget(self.preview)
        v.addSpacing(6)
        details = QtWidgets.QWidget()
        d = QtWidgets.QVBoxLayout(details)
        d.setContentsMargins(0, 0, 0, 0)
        d.setSpacing(2)
        self.lbl_name = _ElidedLabel()
        self.lbl_name.setObjectName("title")
        d.addWidget(self.lbl_name)
        self.lbl_info = [_ElidedLabel() for _ in range(3)]
        for lbl in self.lbl_info:
            lbl.setObjectName("dim")
            d.addWidget(lbl)
        details.setFixedHeight(details.sizeHint().height())
        v.addWidget(details)
        if self.VIEW == "library":
            v.addSpacing(8)
            self.b_apply = QtWidgets.QPushButton("Put on the selected light")
            self.b_apply.setObjectName("primary")
            self.b_apply.setToolTip("Dome lights take HDRIs, area lights take light textures. Double-click does the same")
            self.b_apply.clicked.connect(self._on_double_click)
            v.addWidget(self.b_apply)
            self.b_use = QtWidgets.QPushButton("Use in Turntable")
            self.b_use.setToolTip("Opens Turntable with this HDRI. With a rig built, its dome changes to it")
            self.b_use.clicked.connect(self.on_use_in_turntable)
            v.addWidget(self.b_use)
        v_lib = v

        # ── the Turntable tab: rig, camera, turntable, references, render queue ──
        self._tt_scroll = QtWidgets.QScrollArea()
        self._tt_scroll.setObjectName("rightscroll")
        self._tt_scroll.setWidgetResizable(True)
        self._tt_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        tt_panel = QtWidgets.QWidget()
        tt_panel.setObjectName("rightpanel")
        tt_outer = QtWidgets.QHBoxLayout(tt_panel); tt_outer.setContentsMargins(0, 0, 0, 0)
        tt_col = self._tt_col = QtWidgets.QWidget(); tt_col.setMaximumWidth(560)
        tt_outer.addWidget(tt_col, 1); tt_outer.addStretch(0)
        v = QtWidgets.QVBoxLayout(tt_col)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(4)
        self.lbl_tt_hdri = _ElidedLabel()
        self.lbl_tt_hdri.setObjectName("dim")
        self.lbl_tt_hdri.setToolTip("The rig uses the HDRI picked in the Library tab")
        v.addWidget(self.lbl_tt_hdri)
        v_tt = v

        # ── RIG ──
        v.addWidget(_section("Rig"))
        g = self._grid()
        self.cmb_preset = QtWidgets.QComboBox()
        self.cmb_preset.setToolTip("Rig presets (shared\\lookdev\\presets): camera framing, reference sizes,\n"
                                   "turntable length / start frame / direction, ground and clay defaults.\n"
                                   "Applied when the rig is built.")
        self.cmb_preset.currentIndexChanged.connect(lambda *_: self._on_preset_changed(self._preset_id()))
        g.addWidget(self._form_label("Preset"), 0, 0)
        g.addWidget(self.cmb_preset, 0, 1)
        self.chk_turntable = QtWidgets.QCheckBox("Turntable")
        self.chk_turntable.setToolTip("Object turn, then HDRI turn — start, frames and direction in Turntable · live.\n"
                                      "The asset itself never moves")
        self.chk_ground = QtWidgets.QCheckBox("Shadow catcher")
        self.chk_ground.setToolTip("Ground plane under the asset that only shows shadows")
        self.chk_clay = QtWidgets.QCheckBox("Clay  (grey override, live)")
        self.chk_clay.setToolTip("Swaps the asset materials for a grey diffuse; refs untouched.\n"
                                 "Turning it off puts the originals back — material edits made\n"
                                 "while clay is on are discarded.")
        self.chk_clay.toggled.connect(self.on_clay)
        g.addWidget(self._form_label("Options"), 1, 0, QtCore.Qt.AlignTop)
        opts = QtWidgets.QVBoxLayout()
        opts.setSpacing(4)
        for w in (self.chk_turntable, self.chk_ground, self.chk_clay):
            opts.addWidget(w)
            w.toggled.connect(lambda *_: self._save_options())
        g.addLayout(opts, 1, 1)
        self.lbl_camera = _ElidedLabel()
        self.lbl_camera.setObjectName("dim")
        g.addWidget(self._form_label("Camera"), 2, 0)
        g.addWidget(self.lbl_camera, 2, 1)
        v.addLayout(g)
        v.addSpacing(6)
        brow = QtWidgets.QHBoxLayout()
        brow.setSpacing(6)
        self.b_build = QtWidgets.QPushButton("Build / update rig")
        self.b_build.setObjectName("primary")
        self.b_build.setToolTip("Builds the rig around the selection (double-click an HDRI does the same when no dome light is selected)")
        self.b_build.clicked.connect(self.on_build)
        b_remove = QtWidgets.QPushButton("Delete rig")
        b_remove.setToolTip("Deletes the rig and its layer; restores materials and scene background")
        b_remove.clicked.connect(self.on_remove)
        b_reset = QtWidgets.QPushButton("Reset")
        b_reset.setToolTip("Camera, references, dome and options back to the defaults\n"
                           "(preset values; on the rig too, if it is built). Clay is left as it is")
        b_reset.clicked.connect(self.on_reset)
        brow.addWidget(self.b_build, 1)
        brow.addWidget(b_remove)
        brow.addWidget(b_reset)
        v.addLayout(brow)

        # ── CAMERA · LIVE ──
        v.addWidget(_section("Camera · live"))
        g = self._grid()
        self.row_orbit = _SliderRow(-180.0, 180.0, 1.0, 1, "°")
        self.row_orbit.setToolTip("Angle around the asset where the turntable starts (0 = front)")
        self.row_elev = _SliderRow(-30.0, 80.0, 1.0, 1, "°")
        self.row_elev.setToolTip("Camera height: degrees above the asset centre")
        self.row_dist = _SliderRow(20.0, 300.0, 1.0, 0, " %")
        self.row_dist.setToolTip("Dolly: % of the automatic framing distance (less = closer)")
        self.row_focal = _SliderRow(12.0, 300.0, 1.0, 0, " mm")
        self.row_focal.setToolTip("Zoom: lens in mm — the camera stays where it is")
        self._cam_rows = (("orbit", self.row_orbit, "Orbit"), ("elevation", self.row_elev, "Height"),
                          ("distance", self.row_dist, "Distance"), ("focal", self.row_focal, "Zoom"))
        w = max(r.spin.maximumWidth() for _k, r, _t in self._cam_rows)
        for i, (key, row, text) in enumerate(self._cam_rows):
            row.spin.setFixedWidth(w)
            row.valueChanged.connect(lambda val, k=key: self.on_camera(k, val))
            g.addWidget(self._form_label(text), i, 0)
            g.addWidget(row, i, 1)
        v.addLayout(g)
        crow = QtWidgets.QHBoxLayout()
        crow.setSpacing(8)
        self.b_from_view = QtWidgets.QPushButton("From view")
        self.b_from_view.setToolTip("Frame it by hand in a Perspective / camera viewport, then click: orbit,\n"
                                    "height, distance and zoom are taken from that view (the rig camera\n"
                                    "always aims at the asset centre). Needs the asset selected or the rig built")
        self.b_from_view.clicked.connect(self.on_from_view)
        self.lbl_cam_live = _ElidedLabel()
        self.lbl_cam_live.setObjectName("dim")
        crow.addWidget(self.b_from_view)
        crow.addWidget(self.lbl_cam_live, 1)
        v.addLayout(crow)

        # ── TURNTABLE · LIVE ──
        v.addWidget(_section("Turntable · live"))
        g = self._grid()
        self.sp_start = self._int_spin(-100000, 100000, "Start frame of the turntable")
        self.sp_obj = self._int_spin(0, 100000, "Frames of the object turn (0 = no object turn)", " f")
        self.sp_hdri = self._int_spin(0, 100000, "Frames of the HDRI turn after it (0 = no HDRI turn)", " f")
        self.cmb_spin = QtWidgets.QComboBox()
        self.cmb_spin.addItem("Counter-clockwise", "ccw")
        self.cmb_spin.addItem("Clockwise", "cw")
        self.cmb_spin.setToolTip("Direction the asset turns, seen from above (the HDRI turn follows it)")
        trow = QtWidgets.QHBoxLayout()
        trow.setSpacing(6)
        for lbl, w in (("Object", self.sp_obj), ("HDRI", self.sp_hdri)):
            t = QtWidgets.QLabel(lbl)
            t.setObjectName("formlabel")
            trow.addWidget(t)
            trow.addWidget(w, 1)
        g.addWidget(self._form_label("Start"), 0, 0)
        g.addWidget(self.sp_start, 0, 1)
        g.addWidget(self._form_label("Frames"), 1, 0)
        g.addLayout(trow, 1, 1)
        g.addWidget(self._form_label("Direction"), 2, 0)
        g.addWidget(self.cmb_spin, 2, 1)
        v.addLayout(g)
        self.lbl_tt = _ElidedLabel()
        self.lbl_tt.setObjectName("dim")
        v.addWidget(self.lbl_tt)
        for w in (self.sp_start, self.sp_obj, self.sp_hdri):
            w.editingFinished.connect(self.on_turntable)
        self.cmb_spin.currentIndexChanged.connect(lambda *_: self.on_turntable())
        self.chk_turntable.toggled.connect(lambda *_: self.on_turntable())

        # ── REFERENCES ──
        v.addWidget(_section("References"))
        g = self._grid()
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.chk_chrome = QtWidgets.QCheckBox("Chrome")
        self.chk_grey = QtWidgets.QCheckBox("Grey")
        self.chk_chart = QtWidgets.QCheckBox("Chart")
        for c in (self.chk_chrome, self.chk_grey, self.chk_chart):
            c.setChecked(True)
            c.setToolTip("Toggle this reference — the others pack towards the corner")
            c.toggled.connect(lambda *_: self.on_refs_changed())
            row.addWidget(c)
        row.addStretch(1)
        g.addWidget(self._form_label("Show"), 0, 0)
        g.addLayout(row, 0, 1)
        self.cmb_corner = QtWidgets.QComboBox()
        for key, text in CORNER_LABELS:
            self.cmb_corner.addItem(text, key)
        self.cmb_corner.currentIndexChanged.connect(lambda *_: self.on_refs_changed())
        self.cmb_ref_size = QtWidgets.QComboBox()
        for key, text in (("small", "Small"), ("medium", "Medium"), ("large", "Large")):
            self.cmb_ref_size.addItem(text, key)
        self.cmb_ref_size.setToolTip("Size of the balls and chart on screen — Small is the classic one,\n"
                                     "Medium ×1.5, Large ×2. Live on the rig")
        self.cmb_ref_size.currentIndexChanged.connect(lambda *_: self.on_refs_changed())
        g.addWidget(self._form_label("Corner"), 1, 0)
        g.addWidget(self.cmb_corner, 1, 1)
        g.addWidget(self._form_label("Size"), 2, 0)
        g.addWidget(self.cmb_ref_size, 2, 1)
        self.cmb_chart = QtWidgets.QComboBox()
        self.cmb_chart.setToolTip("Chart definitions in shared\\lookdev\\reference\\ "
                                  "(see _TEMPLATE_chart.json to add one)")
        self.cmb_chart.currentIndexChanged.connect(lambda *_: self.on_refs_changed())
        g.addWidget(self._form_label("Chart"), 3, 0)
        g.addWidget(self.cmb_chart, 3, 1)
        v.addLayout(g)

        # ── DOME · LIVE (Library tab, under the HDRI) ──
        self.dome_box = QtWidgets.QWidget()
        v_lib.addWidget(self.dome_box)
        v = QtWidgets.QVBoxLayout(self.dome_box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        v.addWidget(_section("Dome · live"))
        g = self._grid()
        self.row_rot = _SliderRow(-180.0, 180.0, 1.0, 1, "°")
        self.row_rot.setToolTip("HDRI rotation; the turntable spin is added on top")
        self.row_rot.valueChanged.connect(self.on_rotation)
        self.row_ev = _SliderRow(-5.0, 5.0, 0.1, 2, " EV")
        self.row_ev.setToolTip("Dome intensity in stops over the HDRI default")
        self.row_ev.valueChanged.connect(self.on_exposure)
        g.addWidget(self._form_label("Rotation"), 0, 0)
        g.addWidget(self.row_rot, 0, 1)
        w = max([self.row_rot.spin.maximumWidth(), self.row_ev.spin.maximumWidth()]
                + [r.spin.maximumWidth() for _k, r, _t in self._cam_rows])
        for r in (self.row_rot, self.row_ev) + tuple(r for _k, r, _t in self._cam_rows):
            r.spin.setFixedWidth(w)                 # value boxes line up
        g.addWidget(self._form_label("Exposure"), 1, 0)
        g.addWidget(self.row_ev, 1, 1)
        self.cmb_bg = QtWidgets.QComboBox()
        for key, text in (("hdri", "HDRI"), ("blur", "Blurred HDRI"), ("color", "Colour")):
            self.cmb_bg.addItem(text, key)
        self.cmb_bg.setToolTip("What the camera sees behind the asset — the light always comes\n"
                               "from the full HDRI.\n"
                               "Blurred HDRI: soft copy from the library (Refresh library makes it)\n"
                               "Colour: flat colour; alpha stays clean for comp")
        self.cmb_bg.currentIndexChanged.connect(lambda *_: self.on_background_mode())
        self.b_bg_color = QtWidgets.QToolButton()
        self.b_bg_color.setToolTip("Background colour (Colour mode)")
        self.b_bg_color.clicked.connect(self.on_pick_bg_color)
        self.b_bg_color.setFixedSize(SWATCH_W, self.cmb_bg.sizeHint().height())
        self._bg_color = (0.18, 0.18, 0.18)
        bg_row = QtWidgets.QHBoxLayout()
        bg_row.setSpacing(6)
        bg_row.addWidget(self.cmb_bg, 1)
        bg_row.addWidget(self.b_bg_color, 0, QtCore.Qt.AlignVCenter)
        g.addWidget(self._form_label("Background"), 2, 0)
        g.addLayout(bg_row, 2, 1)
        v.addLayout(g)
        v.addSpacing(6)
        self.b_save_default = QtWidgets.QPushButton("Save as HDRI default")
        self.b_save_default.setToolTip("Writes rotation and intensity as this HDRI's default\n"
                                       "(studio library: shared .json sidecar, read by every toolbar;\n"
                                       " other folders: shared _library_cache, the collection is never touched)")
        self.b_save_default.clicked.connect(self.on_save_default)
        v.addWidget(self.b_save_default)
        self.lbl_live = _ElidedLabel()
        self.lbl_live.setObjectName("dim")
        v.addWidget(self.lbl_live)
        self._paint_bg_button()

        v_lib.addStretch(1)
        # ── RENDER QUEUE (Turntable tab) ──
        v = v_tt
        v.addWidget(_section("Render queue"))
        g = self._grid()
        self.lbl_queue = _ElidedLabel()
        g.addWidget(self._form_label("HDRIs"), 0, 0)
        g.addWidget(self.lbl_queue, 0, 1)
        prow = QtWidgets.QHBoxLayout()
        prow.setSpacing(12)
        self.chk_beauty = QtWidgets.QCheckBox("Beauty")
        self.chk_clay_pass = QtWidgets.QCheckBox("Clay")
        self.chk_beauty.setToolTip("The asset with its materials")
        self.chk_clay_pass.setToolTip("Same frames with the grey clay override (references untouched)")
        for c in (self.chk_beauty, self.chk_clay_pass):
            prow.addWidget(c)
            c.toggled.connect(lambda *_: (self._save_render_options(), self._update_queue_label()))
        prow.addStretch(1)
        g.addWidget(self._form_label("Passes"), 1, 0)
        g.addLayout(prow, 1, 1)
        self.cmb_range = QtWidgets.QComboBox()
        for key, text in (("full", "Full turntable"), ("object", "Object turn only"), ("still", "Still (first frame)")):
            self.cmb_range.addItem(text, key)
        self.cmb_range.currentIndexChanged.connect(lambda *_: (self._save_render_options(), self._update_queue_label()))
        g.addWidget(self._form_label("Frames"), 2, 0)
        g.addWidget(self.cmb_range, 2, 1)
        orow = QtWidgets.QHBoxLayout()
        orow.setSpacing(6)
        self.lbl_out = _ElidedLabel()
        self.lbl_out.setObjectName("dim")
        b_out = QtWidgets.QToolButton()
        b_out.setText("…")
        b_out.setToolTip("Pick the output folder (right-click: back to the scene's render output)")
        b_out.clicked.connect(self.on_pick_output)
        b_out.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        b_out.customContextMenuRequested.connect(lambda *_: self._set_output(""))
        orow.addWidget(self.lbl_out, 1)
        orow.addWidget(b_out)
        g.addWidget(self._form_label("Output"), 3, 0)
        g.addLayout(orow, 3, 1)
        v.addLayout(g)
        v.addSpacing(6)
        self.b_render = QtWidgets.QPushButton("Render queue")
        self.b_render.setObjectName("primary")
        self.b_render.setToolTip("Renders the rig camera once per HDRI selected in the grid (Ctrl / Shift + click)\n"
                                 "and per pass, each to its own sequence, with the same turn over each\n"
                                 "HDRI's default rotation and the same EV. Render elements go with each one.\n"
                                 "The rig is put back as it was afterwards")
        self.b_render.clicked.connect(self.on_render_queue)
        v.addWidget(self.b_render)
        v.addStretch(1)
        self._tt_scroll.setWidget(tt_panel)
        scroll.setWidget(panel)
        return scroll

    def _int_spin(self, lo, hi, tip, suffix=""):
        sp = QtWidgets.QSpinBox()
        sp.setRange(lo, hi)
        sp.setSuffix(suffix)
        sp.setToolTip(tip)
        sp.setButtonSymbols(QtWidgets.QAbstractSpinBox.NoButtons)
        sp.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        sp.setKeyboardTracking(False)
        return sp

    def _grid(self):
        g = QtWidgets.QGridLayout()
        g.setContentsMargins(0, 2, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(6)
        g.setColumnMinimumWidth(0, FORM_LABEL_W)
        g.setColumnStretch(1, 1)
        return g

    def _build_statusbar(self):
        bar = QtWidgets.QFrame()
        bar.setObjectName("statusbar")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(10, 3, 10, 3)
        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self.lbl_status.setToolTip("Click for the message history")
        self.lbl_status.installEventFilter(self)
        lay.addWidget(self.lbl_status, 1)
        self.lbl_count = QtWidgets.QLabel()
        self.lbl_count.setObjectName("dim")
        lay.addWidget(self.lbl_count)
        lay.addSpacing(14)
        small = QtWidgets.QLabel("▫")
        small.setObjectName("dim")
        lay.addWidget(small)
        self.size_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.size_slider.setRange(THUMB_MIN, THUMB_MAX)
        self.size_slider.setFixedWidth(120)
        self.size_slider.setToolTip("Thumbnail size (Ctrl + mouse wheel on the grid)")
        self.size_slider.valueChanged.connect(self._set_thumb_size)
        lay.addWidget(self.size_slider)
        big = QtWidgets.QLabel("◻")
        big.setObjectName("dim")
        lay.addWidget(big)
        return bar

    # -- settings -----------------------------------------------------------

    def _restore_settings(self):
        s = self._settings
        restored = False
        geometry, splitter = s.get(self._view_key("geometry")), s.get(self._view_key("splitter"))
        if geometry:
            try:
                restored = self.restoreGeometry(QtCore.QByteArray.fromBase64(geometry.encode("ascii")))
            except Exception:  # noqa: BLE001
                pass
        if splitter:
            try:
                self.splitter.restoreState(QtCore.QByteArray.fromBase64(splitter.encode("ascii")))
            except Exception:  # noqa: BLE001
                pass
        presentation.fit(self,1020,(self.width(),self.height()) if restored else None,positioned=bool(restored))
        try:
            self._thumb = max(THUMB_MIN, min(THUMB_MAX, int(s.get(self._view_key("thumb"), THUMB_DEFAULT))))
        except ValueError:
            self._thumb = THUMB_DEFAULT
        self.size_slider.blockSignals(True)
        self.size_slider.setValue(self._thumb)
        self.size_slider.blockSignals(False)
        self._apply_thumb_size()
        corner = s.get("corner", "bottom_right")
        idx = self.cmb_corner.findData(corner)
        self.cmb_corner.blockSignals(True)
        self.cmb_corner.setCurrentIndex(max(0, idx))
        self.cmb_corner.blockSignals(False)
        self.cmb_ref_size.blockSignals(True)
        self.cmb_ref_size.setCurrentIndex(max(0, self.cmb_ref_size.findData(s.get("ref_size", "small"))))
        self.cmb_ref_size.blockSignals(False)
        try:
            self._bg_color = tuple(float(x) for x in s["bg_color"].split(","))[:3]
        except (KeyError, ValueError):
            pass
        self._paint_bg_button()
        self._restore_live_values()
        for chk, key, default in ((self.chk_turntable, "turntable", "1"),
                                  (self.chk_ground, "ground", "1"),
                                  (self.chk_chrome, "chrome", "1"),
                                  (self.chk_grey, "grey", "1"),
                                  (self.chk_chart, "chart_on", "1")):
            chk.blockSignals(True)
            chk.setChecked(s.get(key, default) == "1")
            chk.blockSignals(False)

    def _view_key(self, name):
        return name if self.VIEW == "all" else name + "_" + self.VIEW

    def _float_setting(self, key, default):
        try:
            return float(self._settings.get(key, default))
        except (TypeError, ValueError):
            return default

    def _cam_defaults(self):
        return builder.camera_defaults(core.load_preset(self._settings.get("preset") or "turntable_default")
                                       if not self.cmb_preset.count() else core.load_preset(self._preset_id()))

    def _restore_live_values(self):
        """Camera and dome sliders as they were last time (Delete rig + Build keeps them)."""
        d = self._cam_defaults()
        for key, row, _t in self._cam_rows:
            row._default = d[key]
            row.set_value(self._float_setting("cam_" + key, d[key]))
        self.row_ev.set_value(self._float_setting("ev", 0.0))
        self._set_tt_widgets(self._tt_from_settings())
        for chk, key, default in ((self.chk_beauty, "rq_beauty", "1"), (self.chk_clay_pass, "rq_clay", "0")):
            chk.blockSignals(True)
            chk.setChecked(self._settings.get(key, default) == "1")
            chk.blockSignals(False)
        self.cmb_range.blockSignals(True)
        self.cmb_range.setCurrentIndex(max(0, self.cmb_range.findData(self._settings.get("rq_range", "full"))))
        self.cmb_range.blockSignals(False)
        self._out_dir = self._settings.get("rq_out", "")
        mode = self._settings.get("bg_mode", "hdri")
        self.cmb_bg.blockSignals(True)
        self.cmb_bg.setCurrentIndex(max(0, self.cmb_bg.findData(mode)))
        self.cmb_bg.blockSignals(False)

    def _preset_now(self):
        return core.load_preset(self._preset_id() if self.cmb_preset.count()
                                else self._settings.get("preset") or "turntable_default")

    def _tt_from_settings(self):
        d = builder.turntable_defaults(self._preset_now())
        out = dict(d)
        for key, cast in (("start_frame", int), ("object_frames", int), ("hdri_frames", int), ("object_spin", str)):
            raw = self._settings.get("tt_" + key)
            if raw not in (None, ""):
                try:
                    out[key] = cast(float(raw)) if cast is int else cast(raw)
                except ValueError:
                    pass
        return out

    def _set_tt_widgets(self, tt):
        for w, key in ((self.sp_start, "start_frame"), (self.sp_obj, "object_frames"), (self.sp_hdri, "hdri_frames")):
            w.blockSignals(True)
            w.setValue(int(tt[key]))
            w.blockSignals(False)
        self.cmb_spin.blockSignals(True)
        self.cmb_spin.setCurrentIndex(max(0, self.cmb_spin.findData(tt["object_spin"])))
        self.cmb_spin.blockSignals(False)
        self._tt_label()

    def _tt_values(self):
        return {"enabled": self.chk_turntable.isChecked(), "start_frame": self.sp_start.value(),
                "object_frames": self.sp_obj.value(), "hdri_frames": self.sp_hdri.value(),
                "object_spin": self.cmb_spin.currentData() or "ccw"}

    def _tt_label(self):
        v = self._tt_values()
        last = v["start_frame"] + max(v["object_frames"] + v["hdri_frames"], 1) - 1
        on = builder.hdri_state() is not None
        if not v["enabled"]:
            text = "Off  ·  no keys"
        else:
            text = "Frames %d-%d  ·  object %d f + HDRI %d f" % (v["start_frame"], last,
                                                                 v["object_frames"], v["hdri_frames"])
        self.lbl_tt.setText(text + ("" if on else "  ·  for the next Build"))
        for w in (self.sp_start, self.sp_obj, self.sp_hdri, self.cmb_spin):
            w.setEnabled(v["enabled"])

    def _camera_values(self):
        return {key: row.value() for key, row, _t in self._cam_rows}

    def _ensure_on_screen(self):
        """Saved position off every screen (monitor unplugged…) → centre the window."""
        frame = self.frameGeometry()
        for scr in QtGui.QGuiApplication.screens():
            g = scr.availableGeometry()
            if g.intersects(frame) and g.contains(frame.topLeft() + QtCore.QPoint(40, 15)):
                return
        scr = QtGui.QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            w, h = min(self.width(), g.width() - 40), min(self.height(), g.height() - 40)
            self.resize(w, h)
            self.move(g.center() - QtCore.QPoint(w // 2, h // 2))

    def _save_layout(self):
        save_settings(**{
            self._view_key("geometry"): bytes(self.saveGeometry().toBase64()).decode("ascii"),
            self._view_key("splitter"): bytes(self.splitter.saveState().toBase64()).decode("ascii"),
            self._view_key("thumb"): self._thumb})

    def _save_options(self):
        if self._loading or self.VIEW == "library":
            return
        save_settings(turntable=int(self.chk_turntable.isChecked()),
                      ground=int(self.chk_ground.isChecked()),
                      preset=self._preset_id(),
                      chrome=int(self.chk_chrome.isChecked()),
                      grey=int(self.chk_grey.isChecked()),
                      chart_on=int(self.chk_chart.isChecked()),
                      corner=self.cmb_corner.currentData(),
                      ref_size=self.cmb_ref_size.currentData() or "small",
                      chart=self.cmb_chart.currentData() or "",
                      bg_color=",".join("%.6f" % c for c in self._bg_color))
        self._save_live_values()

    def _save_live_values(self):
        if self._loading or self.VIEW == "library":
            return
        vals = {"cam_" + k: "%.4f" % v for k, v in self._camera_values().items()}
        vals.update(rot_delta="%.4f" % self._rot_delta, ev="%.4f" % self.row_ev.value(),
                    bg_mode=self.cmb_bg.currentData() or "hdri")
        vals.update({"tt_" + k: str(v) for k, v in self._tt_values().items() if k != "enabled"})
        self._settings.update(vals)
        save_settings(**vals)

    def _save_selection(self):
        if self._loading:
            return
        h = self._current_hdri()
        it = self.sidebar.currentItem()
        key = "light" if self._lights() else "hdri"
        self._settings[key] = h.name if h else ""
        values = {key: h.name if h else ""}
        if self.VIEW != "turntable":               # it has no folders or tags to filter by
            values["filter"] = it.data(QtCore.Qt.UserRole) if it else FILTER_ALL
        save_settings(**values)

    def moveEvent(self, e):
        super(LookdevRigDialog, self).moveEvent(e)
        self._geom_timer.start()

    def resizeEvent(self, e):
        super(LookdevRigDialog, self).resizeEvent(e)
        if hasattr(self, "_geom_timer"):
            self._geom_timer.start()

    def closeEvent(self, e):
        self._geom_timer.stop()
        self._save_layout()
        self._save_selection()
        self._save_options()
        super(LookdevRigDialog, self).closeEvent(e)

    # -- thumbnails size ----------------------------------------------------

    def _set_thumb_size(self, v):
        self._thumb = int(v)
        self._apply_thumb_size()
        self._geom_timer.start()

    def _apply_thumb_size(self):
        # never wider than the grid, so a narrow panel never crops the thumbnails
        avail = self.grid.viewport().width() - 34
        w = max(THUMB_MIN // 2, min(self._thumb, avail)) if avail > 0 else self._thumb
        self.grid.setIconSize(QtCore.QSize(w, w // 2))
        self.grid.setGridSize(QtCore.QSize(w + 14, w // 2 + 30))

    def eventFilter(self, obj, ev):
        grid = getattr(self, "grid", None)
        if grid is not None and obj is grid.viewport() and ev.type() == QtCore.QEvent.Resize:
            QtCore.QTimer.singleShot(0, self._apply_thumb_size)
        if grid is not None and obj is grid.viewport() and ev.type() == QtCore.QEvent.Wheel \
                and ev.modifiers() & QtCore.Qt.ControlModifier:
            step = 16 if ev.angleDelta().y() > 0 else -16
            self.size_slider.setValue(self._thumb + step)
            return True
        if obj is getattr(self, "lbl_status", None) and ev.type() == QtCore.QEvent.MouseButtonPress:
            self._show_history()
            return True
        return super(LookdevRigDialog, self).eventFilter(obj, ev)

    # -- data ---------------------------------------------------------------

    def refresh(self):
        self._sync_project()
        self._loading = True
        try:
            try:
                a = adapters.detect()
                self.lbl_renderer.setText(a.label)
                self.lbl_renderer.setProperty("error", False)
                self.lbl_renderer.setToolTip("Active renderer")
                self.b_build.setEnabled(True)
            except Exception as exc:  # noqa: BLE001
                self.lbl_renderer.setText("Renderer not supported")
                self.lbl_renderer.setProperty("error", True)
                self.lbl_renderer.setToolTip(str(exc))
                self.b_build.setEnabled(False)
            self.lbl_renderer.style().unpolish(self.lbl_renderer)
            self.lbl_renderer.style().polish(self.lbl_renderer)

            current = self._preset_id() if self.cmb_preset.count() else \
                self._settings.get("preset", "turntable_default")
            self.cmb_preset.clear()
            labels = core.preset_labels() or {"turntable_default": "turntable_default"}
            for name in sorted(labels, key=lambda n: (n != "turntable_default", labels[n].lower())):
                self.cmb_preset.addItem(labels[name], name)
            self._select_preset(current)

            cur_chart = self.cmb_chart.currentData() or self._settings.get("chart") \
                or core.DEFAULT_CHART
            self.cmb_chart.clear()
            for cid, label in core.list_charts().items():
                self.cmb_chart.addItem(label, cid)
            i = self.cmb_chart.findData(cur_chart)
            self.cmb_chart.setCurrentIndex(max(0, i))

            self._fill_library_combo()
            self._hdris = core.list_hdris(self._root)
            if self._lights():
                tip = ("%s\n%s\n\nDouble-click: on the selected area lights (V-Ray, Arnold…)\n"
                       "Drag it onto a map slot · right-click › Apply on selected lights")
            else:
                tip = ("%s\n%s\n\nDouble-click: " + {
                    "all": "on the selected dome light, or builds the rig if none is selected",
                    "library": "on the selected dome light",
                    "turntable": "builds the rig around the selection"}[self.VIEW] + "\n"
                       "Drag it onto a Bitmap / VRayBitmap map slot · right-click › Apply on selected light")
            self._fill_sidebar()
            self.grid.clear()
            used = self._used_files()
            for h in self._hdris:
                pm = QtGui.QPixmap(h.thumb) if h.thumb else QtGui.QPixmap()
                if pm.isNull():
                    pm = _placeholder(256, 128, "no preview")
                it = QtWidgets.QListWidgetItem(QtGui.QIcon(pm), h.label)
                it.setData(QtCore.Qt.UserRole, h.name)
                it.setData(_HdriGrid.PATH_ROLE, h.path)
                it.setToolTip(tip % (h.label, h.path))
                if os.path.normcase(os.path.normpath(h.path)) in used:
                    it.setText("● " + h.label)
                    it.setToolTip("Used by the sequence's rig\n" + it.toolTip())
                it.setTextAlignment(QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop)
                self.grid.addItem(it)
            if not self._hdris:
                self._status("No %s in %s" % (self._noun(), self._root), C_WARN)
            else:
                missing = sum(1 for h in self._hdris if not h.thumb)
                if missing:
                    self._status("%d %s without preview — Refresh library" % (missing, self._noun()), C_WARN)

            self._select_stored()
            self._apply_filter()
            self._sync_clay()
            self._update_camera_label()
            self._sync_live()
        finally:
            self._loading = False
        self._show_preview(self._current_hdri())

    def _fill_sidebar(self):
        wanted = (self.sidebar.currentItem().data(QtCore.Qt.UserRole)
                  if self.sidebar.currentItem() else self._settings.get("filter", FILTER_ALL))
        if self.VIEW == "turntable":
            wanted = FILTER_ALL
        self.sidebar.blockSignals(True)
        self.sidebar.clear()

        def add(text, key, count=None, selectable=True):
            it = QtWidgets.QListWidgetItem(text if count is None else "%s   %d" % (text, count))
            it.setData(QtCore.Qt.UserRole, key)
            if not selectable:
                it.setFlags(QtCore.Qt.NoItemFlags)
                it.setForeground(QtGui.QColor(C_TEXT_DIM))
                f = it.font(); f.setBold(True); f.setPointSize(7); it.setFont(f)
            self.sidebar.addItem(it)
            return it

        add("All lights" if self._lights() else "All HDRIs", FILTER_ALL, len(self._hdris))
        missing = sum(1 for h in self._hdris if not h.thumb)
        if missing:
            add("Missing preview", FILTER_MISSING, missing)
        groups = {}
        for h in self._hdris:
            parts = h.group.split("/") if h.group else []
            for i in range(1, len(parts) + 1):
                g = "/".join(parts[:i])
                groups[g] = groups.get(g, 0) + 1
        if groups:
            add("", None, selectable=False)
            add("FOLDERS", None, selectable=False)
            for g in sorted(groups, key=str.lower):
                depth = g.count("/")
                it = add("    " * depth + g.split("/")[-1], FILTER_DIR + g, groups[g])
                it.setToolTip(g)
        tags = {}
        for h in self._hdris:
            for t in h.meta.get("tags") or []:
                tags[str(t)] = tags.get(str(t), 0) + 1
        if tags:
            add("", None, selectable=False)
            add("TAGS", None, selectable=False)
            for t in sorted(tags, key=str.lower):
                add(t, FILTER_TAG + t, tags[t])
        row = 0
        for i in range(self.sidebar.count()):
            if self.sidebar.item(i).data(QtCore.Qt.UserRole) == wanted:
                row = i
                break
        self.sidebar.setCurrentRow(row)
        self.sidebar.blockSignals(False)

    def _on_filter_changed(self):
        self._apply_filter()
        self._save_selection()

    def _apply_filter(self, *_):
        it = self.sidebar.currentItem()
        key = it.data(QtCore.Qt.UserRole) if it else FILTER_ALL
        text = self.search.text().strip().lower()
        by_name = {h.name: h for h in self._hdris}
        shown = 0
        for i in range(self.grid.count()):
            item = self.grid.item(i)
            h = by_name.get(item.data(QtCore.Qt.UserRole))
            ok = h is not None
            if ok and key == FILTER_MISSING:
                ok = not h.thumb
            elif ok and key and key.startswith(FILTER_TAG):
                ok = key[len(FILTER_TAG):] in [str(t) for t in h.meta.get("tags") or []]
            elif ok and key and key.startswith(FILTER_DIR):
                g = key[len(FILTER_DIR):]
                ok = h.group == g or h.group.startswith(g + "/")
            if ok and text:
                hay = " ".join([h.name, h.label, h.group]
                               + [str(t) for t in h.meta.get("tags") or []]).lower()
                ok = all(word in hay for word in text.split())
            item.setHidden(not ok)
            shown += ok
        self.lbl_count.setText("%d / %d %s" % (shown, len(self._hdris), self._noun()))

    def _current_hdri(self):
        item = self.grid.currentItem()
        if not item:
            return None
        name = item.data(QtCore.Qt.UserRole)
        return next((h for h in self._hdris if h.name == name), None)

    def _show_preview(self, h):
        if hasattr(self, "lbl_tt_hdri"):
            where = "on the left" if self.VIEW == "turntable" else "in the Library tab"
            self.lbl_tt_hdri.setText(("HDRI  %s   ·   pick another %s" % (h.label, where)) if h is not None
                                     else "HDRI  —   pick one %s" % where)
        if self.VIEW == "library":
            self.b_apply.setText("Put on the selected light" + ("s" if self._lights() else ""))
            self.b_apply.setEnabled(h is not None)
            self.b_use.setVisible(not self._lights())
            self.b_use.setEnabled(h is not None)
        if h is None:
            self.preview.set_source(None)
            self.lbl_name.setText("")
            for lbl in self.lbl_info:
                lbl.setText("")
            return
        self.preview.set_source(QtGui.QPixmap(h.thumb) if h.thumb else None)
        self.lbl_name.setText(h.label)
        where = h.group or "(top level)"
        tags = ", ".join(str(t) for t in h.meta.get("tags") or [])
        if self._lights():
            lines = ["Double-click: on the selected area lights",
                     "Folder: %s" % where + ("   ·   Tags: %s" % tags if tags else ""),
                     os.path.basename(h.path)]
            for lbl, text in zip(self.lbl_info, lines):
                lbl.setText(text)
            return
        lines = ["Rotation %.1f°   ·   intensity %.2f" % (h.rotation_offset, h.intensity),
                 "Folder: %s" % where + ("   ·   Tags: %s" % tags if tags else ""),
                 os.path.basename(h.path) + ("   ·   blurred bg ready" if h.bg else "   ·   no blurred bg")]
        for lbl, text in zip(self.lbl_info, lines):
            lbl.setText(text)

    def _sync_live(self):
        """Live controls follow the built rig; disabled when there is none."""
        state = builder.hdri_state()
        on = state is not None
        self.b_save_default.setEnabled(on)     # sliders stay on: without a rig they set the next build
        if on:
            self.row_rot._default = state["rotation_default"]
            self.row_rot.set_value(state["rotation"])
            self._rot_delta = state["rotation"] - state["rotation_default"]
            self.row_ev.set_value(state["exposure"])
            tt = builder.turntable_state()
            if tt is not None:
                self.chk_turntable.blockSignals(True)
                self.chk_turntable.setChecked(tt["enabled"])
                self.chk_turntable.blockSignals(False)
                self._set_tt_widgets(tt)
            cam = builder.camera_state()
            if cam is not None and not cam["source"]:
                for key, row, _t in self._cam_rows:
                    row.set_value(cam[key])
                self.lbl_cam_live.setText("Acting on the rig camera  ·  turntable starts here")
            elif cam is not None:
                self.lbl_cam_live.setText("Copy of %s  ·  a slider switches to the orbit camera"
                                          % cam["source"])
            self.cmb_bg.blockSignals(True)
            self.cmb_bg.setCurrentIndex(max(0, self.cmb_bg.findData(state["bg_mode"])))
            self.cmb_bg.blockSignals(False)
            self.lbl_live.setText("Acting on the rig  ·  %s" % state["hdri"])
            self._bg_color = builder.background_color()
            self._paint_bg_button()
            refs = builder.refs_state()
            if refs:
                for chk, key in ((self.chk_chrome, "chrome"), (self.chk_grey, "grey18"),
                                 (self.chk_chart, "colorchecker")):
                    chk.blockSignals(True)
                    chk.setChecked(key in refs["items"])
                    chk.blockSignals(False)
                for cmb, val in ((self.cmb_corner, refs.get("corner")),
                                 (self.cmb_chart, refs.get("chart")),
                                 (self.cmb_ref_size, refs.get("size", "small"))):
                    i = cmb.findData(val)
                    if i >= 0:
                        cmb.blockSignals(True)
                        cmb.setCurrentIndex(i)
                        cmb.blockSignals(False)
        else:
            h = self._current_hdri()
            off = h.rotation_offset if (h and not self._lights()) else 0.0
            self.row_rot._default = off
            self.row_rot.set_value((off + self._rot_delta + 180.0) % 360.0 - 180.0)
            self.lbl_live.setText("No rig  ·  these values are used by the next Build")
            self.lbl_cam_live.setText("No rig  ·  used by the next Build (not with a selected camera)")
        self._tt_label()
        self._update_queue_label()
        self.b_bg_color.setEnabled(self.cmb_bg.currentData() == "color" or not on)
        h = self._current_hdri()
        blur_item = self.cmb_bg.model().item(1)
        if blur_item is not None:
            blur_item.setEnabled(bool(h and h.bg))
        self.cmb_chart.setEnabled(self.chk_chart.isChecked())

    def _update_camera_label(self):
        _geo, cam = builder._split_selection(list(rt.selection))
        if cam is not None:
            self.lbl_camera.setText("Copy of %s" % cam.name)
            self.lbl_camera.setToolTip("A camera is selected with the asset: the rig copies its "
                                       "framing (the original is never moved)")
        else:
            self.lbl_camera.setText("Automatic framing")
            self.lbl_camera.setToolTip("Select a camera together with the asset to use its framing")

    def _sync_clay(self):
        self.chk_clay.blockSignals(True)
        try:
            self.chk_clay.setChecked(builder.clay_is_on())
        except Exception:  # noqa: BLE001
            self.chk_clay.setChecked(False)
        self.chk_clay.blockSignals(False)

    def _select_stored(self):
        """Rig HDRI first, then the one stored on the selected asset, then the last one used."""
        if self._lights():
            name = self._settings.get("light")
            for i in range(self.grid.count()):
                if self.grid.item(i).data(QtCore.Qt.UserRole) == name:
                    self.grid.setCurrentRow(i)
                    self.grid.scrollToItem(self.grid.item(i))
                    return
            if self.grid.count():
                self.grid.setCurrentRow(0)
            return
        state = builder.hdri_state()
        hdri = state["hdri"] if state else None
        sel = list(rt.selection)
        if sel and hdri is None:
            hdri, preset = builder.stored_settings(sel[0])
            if preset:
                self._select_preset(preset)
        hdri = hdri or self._settings.get("hdri")
        for i in range(self.grid.count()):
            if self.grid.item(i).data(QtCore.Qt.UserRole) == hdri:
                self.grid.setCurrentRow(i)
                self.grid.scrollToItem(self.grid.item(i))
                return
        if self.grid.count():
            self.grid.setCurrentRow(0)

    def _preset_id(self):
        return self.cmb_preset.currentData() or "turntable_default"

    def _select_preset(self, name):
        i = self.cmb_preset.findData(name)
        if i >= 0:
            self.cmb_preset.setCurrentIndex(i)

    def _on_preset_changed(self, name):
        if not name or self._loading:
            return
        p = core.load_preset(name)
        self.chk_ground.setChecked(bool(p["ground"].get("shadow_catcher", True)))
        self._set_tt_widgets(builder.turntable_defaults(p))       # start, frames, direction of the preset
        self._save_options()
        self.on_turntable()

    # -- status -------------------------------------------------------------

    def _status(self, msg, color=C_TEXT):
        from datetime import datetime
        self._history.append((datetime.now().strftime("%H:%M:%S"), msg, color))
        self._history = self._history[-60:]
        self.lbl_status.setText("<span style='color:%s'>●</span>&nbsp; %s" % (color, msg))

    def _log(self, msg):
        self._status(msg, C_TEXT)

    def _show_history(self):
        if not self._history:
            return
        m = QtWidgets.QMenu(self)
        for t, msg, _c in reversed(self._history[-25:]):
            a = m.addAction("%s   %s" % (t, msg))
            a.setEnabled(False)
        m.exec(self.lbl_status.mapToGlobal(QtCore.QPoint(0, -m.sizeHint().height())))

    # -- actions ------------------------------------------------------------

    def _grid_menu(self, pos):
        h = self._current_hdri()
        if h is None:
            return
        m = QtWidgets.QMenu(self)
        m.setToolTipsVisible(True)
        if self._lights():
            a = m.addAction("Apply on selected lights", lambda: self.on_apply_light(h))
            a.setEnabled(any(builder._area_light_kind(n) for n in rt.selection))
            a.setToolTip("Puts this texture on the selected area lights\n"
                         "(V-Ray Plane / Disc / Sphere / Mesh, Arnold Quad / Disk / Cylinder / Mesh…)")
            m.addAction("Copy path", lambda: (QtWidgets.QApplication.clipboard().setText(os.path.normpath(h.path)),
                                              self._status("Path copied: %s" % h.path)))
        else:
            if self.VIEW == "library":
                m.addAction("Use in Turntable", self.on_use_in_turntable)
            else:
                m.addAction("Build rig with this HDRI", self.on_build)
                a = m.addAction("Use on the rig", lambda: self.on_hdri_changed(force=True))
                a.setEnabled(builder.hdri_state() is not None)
            m.addSeparator()
            # the library as a collection for any dome in the scene, rig or not
            a = m.addAction("Apply on selected light", lambda: self.on_apply_to_selection(h))
            a.setEnabled(any(builder._dome_kind(n) for n in rt.selection))
            a.setToolTip("Puts this HDRI on the selected dome lights (V-Ray, Arnold, or any light with a texture)")
            m.addAction("Copy path", lambda: (QtWidgets.QApplication.clipboard().setText(os.path.normpath(h.path)),
                                              self._status("Path copied: %s" % h.path)))
        m.addSeparator()
        # the sequence keeps what matters for it; a shot gets a copy only when it wants its own
        seq = self._seq_dir()
        a = m.addAction("Add to the sequence", lambda: self.on_copy_to(h, "seq"))
        a.setEnabled(bool(seq) and not self._is_seq(self._root))
        a.setToolTip(("Copies it to the sequence's library (with its rigs), for every shot:\n%s" % seq) if seq else
                     "Save the scene in a shot of the pipeline with a sequence shot (Light Rig)")
        saved = bool(_scene_dir())
        a = m.addAction("Copy into this shot", lambda: self.on_copy_to(h, "shot"))
        a.setEnabled(saved and not self._is_shot(self._root))
        a.setToolTip("Only when this shot wants its own variant: copies it next to the .max (%s)" %
                     ("hdri" if not self._lights() else "lights") if saved else "Save the scene first")
        if not self._lights() and self.VIEW != "library":
            a = m.addAction("Copy into this shot and use on the rig", lambda: self.on_copy_to(h, "shot", use=True))
            a.setEnabled(saved and not self._is_shot(self._root) and builder.hdri_state() is not None)
        m.addSeparator()
        m.addAction("Show in folder", lambda: self._reveal(h.path))
        m.exec(self.grid.viewport().mapToGlobal(pos))

    def on_copy_to(self, h, where, use=False):
        """Copies an HDRI / light texture (+ preview, sidecar, .tx) to the sequence's library or into the shot."""
        try:
            dest = self._seq_dir() if where == "seq" else self._shot_dir(create=True)
            if dest and where == "seq":
                os.makedirs(dest, exist_ok=True)
        except OSError as exc:
            self._status("Copy: %s" % exc, C_ERR)
            return
        if not dest:
            self._status("Save the scene in a shot of the pipeline first", C_WARN)
            return
        name = "the sequence" if where == "seq" else "this shot"
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            try:
                copy, done = core.copy_hdri(h, dest)
            except FileExistsError as exc:
                QtWidgets.QApplication.restoreOverrideCursor()
                r = QtWidgets.QMessageBox.question(
                    self, "Copy to %s" % name,
                    "There is already a different %s in\n%s\n\nReplace it?" % (os.path.basename(str(exc)), dest))
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                if r != QtWidgets.QMessageBox.Yes:
                    self._status("Copy: cancelled", C_WARN)
                    return
                copy, done = core.copy_hdri(h, dest, overwrite=True)
        except Exception as exc:  # noqa: BLE001
            self._status("Copy: %s" % exc, C_ERR)
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if where == "shot" and not self._lights():
            self._project = dest
        self._fill_library_combo()
        msg = ("%s copied to %s" if done else "%s is already in %s") % (h.label, name)
        if use:
            try:
                builder.set_hdri(copy, keep_adjustments=True)
                rt.redrawViews()
                self._sync_live()
                msg += "  ·  rig uses the copy"
            except Exception as exc:  # noqa: BLE001
                self._status("%s  ·  rig: %s" % (msg, exc), C_ERR)
                return
        self._status("%s  ·  %s" % (msg, copy.path), C_OK)

    def on_copy_to_project(self, h, use=False):
        """Copies the HDRI (+ preview, sidecar, .tx) into the shot's hdri folder (kept for older callers)."""
        return self.on_copy_to(h, "shot", use=use)

    def _selected_domes(self):
        """Dome lights of the scene in the selection (not the rig's: that one follows the rig's HDRI)."""
        return [n for n in rt.selection if builder._dome_kind(n) and not builder._is_rig(n)]

    def _on_double_click(self, *_):
        h = self._current_hdri()
        if self._lights():                     # light textures never build the rig
            if h is not None:
                self.on_apply_light(h)
            return
        # with a dome light of the scene selected, double-click puts the HDRI on it; otherwise it builds the rig
        if h is not None and self.VIEW != "turntable" and (self.VIEW == "library" or self._selected_domes()):
            self.on_apply_to_selection(h)
        else:
            self.on_build()

    def on_apply_to_selection(self, h):
        try:
            done, skipped = builder.apply_hdri_to_nodes(h.path)
        except Exception as exc:  # noqa: BLE001
            self._status("Apply on selected light: %s" % exc, C_ERR)
            return
        if done:
            msg = "%s on %s" % (h.label, ", ".join(done))
            if skipped:
                msg += "   ·   not a dome light: %s" % ", ".join(skipped)
            self._status(msg, C_OK)
        else:
            self._status("Select a dome light (V-Ray Dome, Arnold Skydome…)", C_WARN)

    def on_use_in_turntable(self, *_):
        h = self._current_hdri()
        if h is not None and not self._lights():
            show("turntable").take(self._root, h.name)

    def take(self, folder, name):
        """An HDRI chosen in HDRI Library: goes to its folder and picks it. With a rig built, its dome follows."""
        if not _same_path(self._root, folder):
            self.set_library(folder)
        self.search.clear()
        for i in range(self.grid.count()):
            if self.grid.item(i).data(QtCore.Qt.UserRole) == name:
                self.grid.clearSelection()
                self.grid.setCurrentRow(i)
                self.grid.scrollToItem(self.grid.item(i))
                self.on_hdri_changed()
                return True
        self._status("%s isn't in %s" % (name, folder), C_WARN)
        return False

    def on_apply_light(self, h):
        try:
            done, skipped = builder.apply_light_texture_to_nodes(h.path)
        except Exception as exc:  # noqa: BLE001
            self._status("Apply light texture: %s" % exc, C_ERR)
            return
        if done:
            msg = "%s on %s" % (h.label, ", ".join(done))
            if skipped:
                msg += "   ·   not an area light: %s" % ", ".join(skipped)
            self._status(msg, C_OK)
        else:
            self._status("Select area lights (V-Ray Plane / Disc / Sphere / Mesh, "
                         "Arnold Quad / Disk / Cylinder / Mesh…)", C_WARN)

    def _reveal(self, path):
        try:
            import subprocess
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        except Exception as exc:  # noqa: BLE001
            self._status("Show in folder: %s" % exc, C_ERR)

    def on_hdri_changed(self, *_, force=False):
        h = self._current_hdri()
        self._show_preview(h)
        if self._loading or h is None:
            return
        self._save_selection()
        if self._lights() or self.VIEW == "library":     # browsing never touches the rig
            return
        state = builder.hdri_state()
        if state is None:
            self._sync_live()                   # rotation shown = this HDRI's default + your turn
            return
        if state["hdri"] == h.name and not force:
            return
        try:
            builder.set_hdri(h)
        except Exception as exc:  # noqa: BLE001
            self._status("HDRI: %s" % exc, C_ERR)
            return
        rt.redrawViews()
        self._sync_live()
        self._status("Dome → %s" % h.label, C_OK)

    def _refs_values(self):
        items = [k for chk, k in ((self.chk_chrome, "chrome"), (self.chk_grey, "grey18"),
                                  (self.chk_chart, "colorchecker")) if chk.isChecked()]
        return {"items": items, "corner": self.cmb_corner.currentData() or "bottom_right",
                "chart": self.cmb_chart.currentData() or core.DEFAULT_CHART,
                "size": self.cmb_ref_size.currentData() or "small"}

    def on_refs_changed(self):
        if self._loading:
            return
        self.cmb_chart.setEnabled(self.chk_chart.isChecked())
        self._save_options()
        if builder.hdri_state() is None:
            return
        v = self._refs_values()
        try:
            res = builder.update_refs(items=v["items"], corner=v["corner"], chart=v["chart"],
                                      size=v["size"])
        except Exception as exc:  # noqa: BLE001
            self._status("References: %s" % exc, C_ERR)
            return
        for line in res["log"]:
            self._status(line.strip(), C_WARN)
        names = {"chrome": "chrome", "grey18": "grey", "colorchecker": "chart"}
        self._status("References: %s  ·  %s  ·  %s" % (
            ", ".join(names[i] for i in v["items"]) or "none",
            self.cmb_corner.currentText().lower(), self.cmb_ref_size.currentText().lower()), C_OK)

    def _paint_bg_button(self):
        qc = _qcolor_from_linear(self._bg_color)
        self.b_bg_color.setStyleSheet(
            "QToolButton { background-color: %s; border: 1px solid %s; border-radius: 2px; }"
            "QToolButton:disabled { background-color: #2a2a2a; border-color: #262626; }"
            % (qc.name(), C_BORDER_HI))

    def on_pick_bg_color(self):
        qc = QtWidgets.QColorDialog.getColor(_qcolor_from_linear(self._bg_color), self,
                                             "Background colour")
        if not qc.isValid():
            return
        self._bg_color = _linear_from_qcolor(qc)
        self._paint_bg_button()
        self._save_options()
        if builder.hdri_state() is not None:
            try:
                builder.set_background_color(self._bg_color)
                self._status("Background colour %s" % qc.name(), C_OK)
            except Exception as exc:  # noqa: BLE001
                self._status("Background colour: %s" % exc, C_ERR)

    def on_rotation(self, value):
        state = builder.hdri_state()
        if state is None:
            h = self._current_hdri()
            self._rot_delta = value - (h.rotation_offset if (h and not self._lights()) else 0.0)
            self._save_live_values()
            return
        self._rot_delta = value - state["rotation_default"]
        self._save_live_values()
        try:
            builder.set_rotation(value)
            rt.redrawViews()
        except Exception as exc:  # noqa: BLE001
            self._status("Rotation: %s" % exc, C_ERR)

    def on_exposure(self, value):
        self._save_live_values()
        if builder.hdri_state() is None:
            return
        try:
            builder.set_exposure(value)
        except Exception as exc:  # noqa: BLE001
            self._status("Exposure: %s" % exc, C_ERR)

    def on_camera(self, key, value):
        self._save_live_values()
        if self._loading or builder.hdri_state() is None:
            return
        try:
            builder.set_camera(refs=False, **{key: value})
        except Exception as exc:  # noqa: BLE001
            self._status("Camera: %s" % exc, C_ERR)
            return
        self.lbl_cam_live.setText("Acting on the rig camera  ·  turntable starts here")
        if self._refs_timer is None:               # balls / chart re-laid once the slider rests
            self._refs_timer = QtCore.QTimer(self)
            self._refs_timer.setSingleShot(True)
            self._refs_timer.setInterval(350)
            self._refs_timer.timeout.connect(self._refs_after_camera)
        self._refs_timer.start()

    def on_from_view(self):
        try:
            opts = builder.camera_options_from_view(self._preset_now())
        except Exception as exc:  # noqa: BLE001
            self._status("From view: %s" % exc, C_WARN)
            return
        clipped = []
        self._loading = True
        try:
            for key, row, text in self._cam_rows:
                lo, hi = row.spin.minimum(), row.spin.maximum()
                val = min(hi, max(lo, opts[key]))
                if abs(val - opts[key]) > 1e-6:
                    clipped.append(text.lower())
                row.set_value(val)
        finally:
            self._loading = False
        self._save_live_values()
        v = self._camera_values()
        msg = "From view  ·  orbit %.0f°  ·  height %.0f°  ·  distance %.0f %%  ·  %.0f mm" % (
            v["orbit"], v["elevation"], v["distance"], v["focal"])
        if builder.hdri_state() is not None:
            try:
                builder.set_camera(**v)
            except Exception as exc:  # noqa: BLE001
                self._status("Camera: %s" % exc, C_ERR)
                return
            self._sync_live()
        else:
            msg += "  ·  for the next Build"
        if clipped:
            msg += "  ·  limited: %s" % ", ".join(clipped)
        self._status(msg, C_WARN if clipped else C_OK)

    def on_turntable(self):
        if self._loading:
            return
        self._save_live_values()
        self._tt_label()
        if builder.hdri_state() is None:
            return
        try:
            tt = builder.set_turntable(**self._tt_values())
        except Exception as exc:  # noqa: BLE001
            self._status("Turntable: %s" % exc, C_ERR)
            return
        self._tt_label()
        self._update_queue_label()
        if tt["enabled"]:
            self._status("Turntable  ·  frames %d-%d  ·  %s" % (tt["render_range"] + (
                "clockwise" if tt["object_spin"] == "cw" else "counter-clockwise",)), C_OK)
        else:
            self._status("Turntable off  ·  keys removed", C_OK)

    # -- render queue -------------------------------------------------------

    def _queue_hdris(self):
        """HDRIs selected in the grid (grid order), else the current one."""
        if self._lights():
            return []
        names = {it.data(QtCore.Qt.UserRole) for it in self.grid.selectedItems()}
        out = [h for h in self._hdris if h.name in names]
        if not out:
            h = self._current_hdri()
            out = [h] if h else []
        return out

    def _passes(self):
        return [k for c, k in ((self.chk_beauty, "beauty"), (self.chk_clay_pass, "clay")) if c.isChecked()]

    def _output(self):
        """(folder, stem, from_scene)."""
        d_dir, stem, _sep, _ext = builder.render_output_default()
        if self._out_dir:
            return self._out_dir, stem, False
        return d_dir, stem, True

    def _update_queue_label(self):
        if not hasattr(self, "lbl_queue"):
            return
        hs = self._queue_hdris()
        if self._lights():
            self.lbl_queue.setText("Switch to HDRI to queue renders")
        elif len(hs) == 1:
            self.lbl_queue.setText("%s  ·  Ctrl / Shift + click for more" % hs[0].label)
        else:
            self.lbl_queue.setText("%d selected" % len(hs))
        try:
            folder, stem, auto = self._output()
        except Exception:  # noqa: BLE001
            folder, stem, auto = "", "", True
        self.lbl_out.setText((_short_path(folder, 3) if folder else "— save the scene or pick a folder")
                             + ("  (render output)" if auto and folder else ""))
        self.lbl_out.setToolTip(folder or "")
        n = len(hs) * len(self._passes())
        on = builder.hdri_state() is not None
        self.b_render.setText("Render queue  ·  %d sequence%s" % (n, "" if n == 1 else "s") if n else "Render queue")
        self.b_render.setEnabled(on and n > 0 and bool(folder))
        if not on:
            self.b_render.setToolTip("Build the rig first")

    def _save_render_options(self):
        if self._loading:
            return
        vals = {"rq_beauty": int(self.chk_beauty.isChecked()), "rq_clay": int(self.chk_clay_pass.isChecked()),
                "rq_range": self.cmb_range.currentData() or "full", "rq_out": self._out_dir or ""}
        self._settings.update({k: str(v) for k, v in vals.items()})
        save_settings(**vals)

    def _set_output(self, folder):
        self._out_dir = folder or ""
        self._save_render_options()
        self._update_queue_label()
        self._status("Render output: %s" % (folder or "the scene's render output (Set Render)"), C_OK)

    def on_pick_output(self):
        start = self._output()[0] or _scene_dir()
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Render queue output", start)
        if folder:
            self._set_output(os.path.normpath(folder))

    def on_render_queue(self):
        hs, passes = self._queue_hdris(), self._passes()
        if builder.hdri_state() is None:
            self._status("Build the rig first", C_WARN)
            return
        if not hs or not passes:
            self._status("Pick HDRIs in the grid and at least one pass", C_WARN)
            return
        folder, stem, _auto = self._output()
        try:
            plan = builder.render_plan(hs, passes, out_dir=folder, stem=stem)
            first, last = builder.render_frames(self.cmb_range.currentData())
        except Exception as exc:  # noqa: BLE001
            self._status("Render queue: %s" % exc, C_ERR)
            return
        existing = [p for _h, _p, p in plan if os.path.isdir(os.path.dirname(p))
                    and any(os.scandir(os.path.dirname(p)))]
        text = "%d sequence%s  ·  frames %d-%d  ·  %d frame%s in all\n\n%s\n\n%s" % (
            len(plan), "" if len(plan) == 1 else "s", first, last, len(plan) * (last - first + 1),
            "" if len(plan) * (last - first + 1) == 1 else "s",
            "\n".join("%s · %s" % (h.label, ps) for h, ps, _p in plan[:12]) + ("\n…" if len(plan) > 12 else ""),
            folder)
        if existing:
            text += "\n\n%d of these folders already have files: they are overwritten." % len(existing)
        r = QtWidgets.QMessageBox.question(self, "Render queue", text + "\n\nStart?",
                                           QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
        if r != QtWidgets.QMessageBox.Yes:
            return

        def progress(i, n, what):
            self._status("Render queue  ·  %d / %d  ·  %s" % (min(i + 1, n), n, what), C_TEXT)
            QtWidgets.QApplication.processEvents()
            return True

        try:
            res = builder.render_queue(hs, passes, range_mode=self.cmb_range.currentData(),
                                       rotation_delta=self._rot_delta, exposure=self.row_ev.value(),
                                       out_dir=folder, stem=stem, progress=progress)
        except Exception as exc:  # noqa: BLE001
            self._status("Render queue: %s" % exc, C_ERR)
            self._sync_live()
            self._sync_clay()
            return
        self._sync_live()
        self._sync_clay()
        if res["cancelled"]:
            self._status("Render queue cancelled  ·  %d of %d done" % (len(res["done"]) - 1, len(plan)), C_WARN)
        else:
            self._status("Render queue done  ·  %d sequence%s in %s" % (
                len(res["done"]), "" if len(res["done"]) == 1 else "s", folder), C_OK)

    def _refs_after_camera(self):
        if builder.hdri_state() is None:
            return
        try:
            builder.update_refs()
        except Exception as exc:  # noqa: BLE001
            self._status("References: %s" % exc, C_ERR)
            return
        v = self._camera_values()
        self._status("Camera  ·  orbit %.0f°  ·  height %.0f°  ·  distance %.0f %%  ·  %.0f mm"
                     % (v["orbit"], v["elevation"], v["distance"], v["focal"]), C_OK)

    def on_background_mode(self):
        mode = self.cmb_bg.currentData()
        self.b_bg_color.setEnabled(mode == "color")
        self._save_live_values()
        if self._loading or builder.hdri_state() is None:
            return
        try:
            log = builder.set_background_mode(mode, color=self._bg_color)
        except Exception as exc:  # noqa: BLE001
            self._status("Background: %s" % exc, C_ERR)
            self._sync_live()
            return
        for line in log:
            self._status(line.strip(), C_WARN)
        text = {"hdri": "HDRI", "blur": "blurred HDRI",
                "color": "colour %s" % _qcolor_from_linear(self._bg_color).name()}[mode]
        self._status("Background: %s" % text, C_OK)

    def on_save_default(self):
        state = builder.hdri_state()
        if not state:
            return
        name = state["hdri"]
        r = QtWidgets.QMessageBox.question(
            self, "Save as HDRI default",
            "Save rotation %.1f° and intensity for '%s' in the shared library?\n\n"
            "Every toolbar will start from these values." % (state["rotation"], name))
        if r != QtWidgets.QMessageBox.Yes:
            return
        try:
            saved = builder.save_hdri_defaults()
        except Exception as exc:  # noqa: BLE001
            self._status("Save default: %s" % exc, C_ERR)
            return
        self.refresh()
        self._status("Saved %s  ·  rot %.1f°  ·  intensity %.3f"
                     % (name, saved["rotation_offset_deg"], saved["intensity"]), C_OK)

    def on_refresh_library(self, make_tx=False, force=False):
        try:
            from . import library_max
        except Exception as exc:  # noqa: BLE001
            self._status("Library: %s" % exc, C_ERR)
            return
        if make_tx and not library_max.find_maketx():
            self._status("maketx not found (Arnold) — previews only", C_WARN)
            make_tx = False
        kind = MODE_LIGHTS if self._lights() else MODE_HDRI
        jobs = library_max.pending(want_tx=make_tx, force=force, folder=self._root, kind=kind)
        if not jobs:
            self._status("Library up to date", C_OK)
            return
        if not core.is_default_library(self._root) and len(jobs) > 20:
            r = QtWidgets.QMessageBox.question(
                self, "Refresh library",
                "Generate previews for %d %s in\n%s ?\n\nIt can take a while (each file is read "
                "once). Previews go to T:\\…\\lookdev\\_library_cache; the folder itself is not modified.\n"
                "You can cancel at any time and continue later." % (len(jobs), self._noun(), self._root))
            if r != QtWidgets.QMessageBox.Yes:
                return
        dlg = QtWidgets.QProgressDialog("Preparing…", "Cancel", 0, len(jobs), self)
        dlg.setWindowTitle("Refresh library")
        dlg.setWindowModality(QtCore.Qt.WindowModal)
        dlg.setMinimumDuration(0)

        def progress(i, total, label):
            dlg.setValue(i)
            if label:
                dlg.setLabelText("%d / %d  ·  %s" % (i + 1, total, label))
            QtWidgets.QApplication.processEvents()
            return not dlg.wasCanceled()

        report = library_max.refresh(make_tx=make_tx, force=force, progress=progress,
                                     folder=self._root, kind=kind)
        dlg.close()
        self.refresh()
        if report.errors:
            for e in report.errors:
                self._status(e, C_ERR)
            self._status("Library: %d updated, %d errors (click for details)"
                         % (len(report.done), len(report.errors)), C_ERR)
        else:
            self._status("Library: %d updated" % len(report.done), C_OK)

    def on_open_folder(self):
        if os.path.isdir(self._root):
            os.startfile(self._root)
        else:
            self._status("Folder not found: %s" % self._root, C_ERR)

    def on_open_cache(self):
        """Cache of the current library (thumbnails, blurred backgrounds, defaults)."""
        folder = core.library_cache_dir(self._root)
        if not os.path.isdir(folder):
            folder = core.LIBRARY_CACHE_ROOT if not core.is_default_library(self._root) else self._root
        if os.path.isdir(folder):
            os.startfile(folder)
        else:
            self._status("No cache yet — Refresh library creates it", C_WARN)

    # -- libraries ----------------------------------------------------------

    def _library_name(self, folder):
        if self._is_seq(folder):
            return "Sequence %s" % self._seq_ctx["seq"]
        if self._is_shot(folder):
            return "Shot · %s" % ("lights" if self._lights() else "hdri")
        if core.is_default_library(folder):
            return self._studio_label()
        return folder

    def _fill_library_combo(self):
        """Sequence (its rigs' library) · Shot (next to the .max) · Studio · recent folders · Browse…"""
        cb = self.cmb_library
        cb.blockSignals(True)
        cb.clear()
        kind = "lights" if self._lights() else "hdri"
        seq = self._seq_dir()
        if seq:
            cb.addItem("Sequence %s · %s" % (self._seq_ctx["seq"], kind), seq)
            cb.setItemData(cb.count() - 1, "What matters for the sequence — kept with its rigs in %s\n%s\n"
                           "Light Rig's Publish collects the files its lights use here"
                           % (self._seq_ctx["seq_shot"], seq), QtCore.Qt.ToolTipRole)
        shot = self._shot_dir()
        if shot:
            cb.addItem("Shot · %s" % kind, shot)
            cb.setItemData(cb.count() - 1, "This shot's own (next to the .max):\n%s" % shot, QtCore.Qt.ToolTipRole)
        cb.addItem(self._studio_label(), self._studio_dir())
        cb.setItemData(cb.count() - 1, self._studio_dir(), QtCore.Qt.ToolTipRole)
        for p in self._recent:
            if not core.is_default_library(p) and not self._is_project(p) and not self._is_seq(p) and not self._is_shot(p):
                cb.addItem(_short_path(p), p)
                cb.setItemData(cb.count() - 1, p, QtCore.Qt.ToolTipRole)
        cb.insertSeparator(cb.count())
        cb.addItem("Browse folder…", "__browse__")
        if self._recent:
            cb.addItem("Clear recent folders", "__clear__")
        i = cb.findData(self._root)
        if i < 0:
            i = int(bool(seq)) + int(bool(shot)) + 1
            cb.insertItem(i, _short_path(self._root), self._root)
        cb.setCurrentIndex(i)
        cb.blockSignals(False)

    def _on_library_activated(self, index):
        data = self.cmb_library.itemData(index)
        if data == "__browse__":
            start = self._root if not core.is_default_library(self._root) else \
                (self._recent[0] if self._recent else "")
            folder = QtWidgets.QFileDialog.getExistingDirectory(
                self, "Light textures folder" if self._lights() else "HDRI folder", start)
            if folder:
                self.set_library(folder)
            else:
                self._fill_library_combo()
            return
        if data == "__clear__":
            self._recent = []
            save_settings(**{self._key("recent_libraries"): "[]"})
            self._fill_library_combo()
            return
        if data and data != self._root:
            self.set_library(data)

    def set_library(self, folder):
        folder = os.path.normpath(folder)
        if not os.path.isdir(folder):
            self._status("Folder not found: %s" % folder, C_ERR)
            return
        self._root = folder
        if (self._is_project(folder) and not self._lights()) or self._is_seq(folder) or self._is_shot(folder):
            save_settings(filter=FILTER_ALL)         # the sequence's / shot's folders are never remembered
        else:
            if not core.is_default_library(folder):
                self._recent = [folder] + [p for p in self._recent
                                           if os.path.normcase(p) != os.path.normcase(folder)]
                self._recent = self._recent[:8]
            self._settings[self._key("library")] = folder
            self._settings[self._key("recent_libraries")] = json.dumps(self._recent)
            save_settings(**{self._key("library"): folder,
                             self._key("recent_libraries"): json.dumps(self._recent),
                             "filter": FILTER_ALL})
        self.sidebar.setCurrentRow(0)
        self.search.clear()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self.refresh()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        name = self._library_name(folder)
        self._status("Library: %s  ·  %d %s" % (name, len(self._hdris), self._noun()), C_OK)

    def on_build(self):
        hdri = self._current_hdri()
        if hdri is None:
            self._status("Pick an HDRI", C_WARN)
            return
        preset_name = self._preset_id()
        overrides = {
            "turntable": self._tt_values(),
            "ground": {"shadow_catcher": self.chk_ground.isChecked()},
            "clay": {"enabled": self.chk_clay.isChecked()},
            "refs": self._refs_values(),
            "background": {"mode": self.cmb_bg.currentData() or "hdri",
                           "color": list(self._bg_color)},
        }
        self._update_camera_label()
        try:
            rig = builder.build(hdri, preset_name, overrides=overrides,
                                camera=self._camera_values(), turntable=self._tt_values(),
                                live={"rotation_delta": self._rot_delta,
                                      "exposure": self.row_ev.value()})
        except Exception as exc:  # noqa: BLE001
            self._status(str(exc), C_ERR)
            return
        for line in rig["warnings"] + rig["log"]:
            self._status(line.strip(), C_WARN)
        msg = "Rig built  ·  %s  ·  %d nodes" % (hdri.label, len(rig["nodes"]))
        if "render_range" in rig:
            msg += "  ·  frames %d-%d" % rig["render_range"]
        if rig.get("camera_source"):
            msg += "  ·  camera from %s" % rig["camera_source"]
        warn = rig["warnings"] or rig["log"]
        self._status(msg + ("  ·  check messages" if warn else ""), C_WARN if warn else C_OK)
        self._sync_clay()
        self._sync_live()

    def on_clay(self, on):
        try:
            n = builder.set_clay(on)
        except Exception as exc:  # noqa: BLE001
            self._status("Clay: %s" % exc, C_ERR)
            self._sync_clay()
            return
        rt.redrawViews()
        self._status("Clay %s  ·  %d objects" % ("on" if on else "off", n), C_OK)

    def on_remove(self):
        with pymxs.undo(True, "Delete Lookdev Rig"):
            builder.remove_rig()
        rt.redrawViews()
        self._sync_clay()
        self._sync_live()
        self._status("Rig deleted  ·  asset materials restored  ·  settings kept for the next Build", C_OK)

    def on_reset(self):
        """Sliders and options back to the defaults (the preset's), on the rig too if it is built."""
        preset = core.load_preset(self._preset_id())
        cam = builder.camera_defaults(preset)
        rig = builder.hdri_state() is not None
        self._loading = True
        try:
            for key, row, _t in self._cam_rows:
                row._default = cam[key]
                row.set_value(cam[key])
            self._rot_delta = 0.0
            self.row_ev.set_value(0.0)
            self.cmb_bg.setCurrentIndex(max(0, self.cmb_bg.findData(
                (preset.get("background") or {}).get("mode", "hdri"))))
            self.chk_turntable.setChecked(bool(preset["turntable"].get("enabled", True)))
            self._set_tt_widgets(builder.turntable_defaults(preset))
            self.chk_ground.setChecked(bool(preset["ground"].get("shadow_catcher", True)))
            items = preset["refs"].get("items", list(core.REF_ITEMS))
            for chk, key in ((self.chk_chrome, "chrome"), (self.chk_grey, "grey18"),
                             (self.chk_chart, "colorchecker")):
                chk.setChecked(key in items)
            self.cmb_corner.setCurrentIndex(max(0, self.cmb_corner.findData(
                preset["refs"].get("corner", "bottom_right"))))
            self.cmb_chart.setCurrentIndex(max(0, self.cmb_chart.findData(
                preset["refs"].get("chart") or core.DEFAULT_CHART)))
            self.cmb_ref_size.setCurrentIndex(max(0, self.cmb_ref_size.findData(
                preset["refs"].get("size", "small"))))
        finally:
            self._loading = False
        self._save_options()
        if not rig:
            self._sync_live()
            self._status("Reset  ·  defaults of %s for the next Build" % self.cmb_preset.currentText(), C_OK)
            return
        try:
            builder.set_camera(refs=False, **cam)
            builder.set_turntable(**self._tt_values())
            st = builder.hdri_state()
            builder.set_rotation(st["rotation_default"])
            builder.set_exposure(0.0)
            if st["bg_mode"] != self.cmb_bg.currentData():
                builder.set_background_mode(self.cmb_bg.currentData(), color=self._bg_color)
            v = self._refs_values()
            builder.update_refs(items=v["items"], corner=v["corner"], chart=v["chart"], size=v["size"])
        except Exception as exc:  # noqa: BLE001
            self._status("Reset: %s" % exc, C_ERR)
            self._sync_live()
            return
        rt.redrawViews()
        self._sync_live()
        self._status("Reset  ·  rig back to the defaults of %s (shadow catcher applies on the next Build)"
                     % self.cmb_preset.currentText(), C_OK)


class HdriLibraryDialog(LookdevRigDialog):
    VIEW, TITLE = "library", "HDRI Library"
    SUB = "HDRIs and light textures: browse them, drag them, put them on your lights"


class TurntableDialog(LookdevRigDialog):
    VIEW, TITLE = "turntable", "Turntable"
    SUB = "Camera, reference balls, chart and a dome around the selected asset"


class ShadingDialog(QtWidgets.QDialog):
    """Lookdev Rig: the asset's materials. The same panel as the Shading tab of Shot Rig."""
    VIEW, TITLE, SUB = "shading", "Lookdev Rig", "The materials of an asset, published for every shot"

    def __init__(self, parent=None):
        super(ShadingDialog, self).__init__(parent or _max_main_window())
        from . import shading_tab
        self.setWindowTitle(presentation.title(self.TITLE))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowMinMaxButtonsHint)
        self.setMinimumSize(700, 520)
        self.resize(1020, 850)
        self.setStyleSheet(STYLE + VIEW_STYLE)
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = presentation.header(None, self.TITLE, self.SUB, ICONS.get(self.VIEW))
        head.setStyleSheet(presentation.STYLE)
        root.addWidget(head)
        self.shading = shading_tab.ShadingTab(self)
        root.addWidget(self.shading, 1)
        saved, ok = load_settings(), False
        geometry = saved.get("geometry_shading") or saved.get("geometry")
        if geometry:
            try:
                ok = self.restoreGeometry(QtCore.QByteArray.fromBase64(geometry.encode("ascii")))
            except Exception:  # noqa: BLE001
                pass
        presentation.fit(self, 1020, (self.width(), self.height()) if ok else None, positioned=bool(ok))

    def refresh(self):
        self.shading.check_updates()

    def changeEvent(self, e):
        super(ShadingDialog, self).changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, "shading") \
                and not QtWidgets.QApplication.activeModalWidget():
            self.shading.check_updates()

    def closeEvent(self, e):
        save_settings(geometry_shading=bytes(self.saveGeometry().toBase64()).decode("ascii"))
        super(ShadingDialog, self).closeEvent(e)


_WINDOWS = {}
VIEWS = {"library": HdriLibraryDialog, "turntable": TurntableDialog, "shading": ShadingDialog}


def is_open():
    """Any of the windows is on screen."""
    for w in list(_WINDOWS.values()):
        try:
            if w.isVisible():
                return True
        except RuntimeError:
            pass
    return False


def show(view="shading", icons=None):
    """Opens a window; if it is already open, brings it to the front. icons: {view: pixmap} of the toolbar."""
    ICONS.update(icons or {})
    w = _WINDOWS.get(view)
    if w is not None:
        try:
            if w.isVisible():
                w.refresh()
                w.raise_()
                w.activateWindow()
                return w
            w.deleteLater()
        except RuntimeError:
            pass
    w = _WINDOWS[view] = VIEWS[view]()
    w.show()
    return w
