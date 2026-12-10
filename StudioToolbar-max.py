# -*- coding: utf-8 -*-
"""
VFX-STUDIO-TOOLBAR for 3dsMax
Author: Javi Bravo (VFX)
Visual design: 3ds Max native ribbon/toolbar look

════════════════════════════════════════════════════════════════════
  QUICK SETUP — edit the USER CONFIG section below to adapt this
  script to your studio without opening the Setup dialog.
  All values here are the fallback defaults used when no
  pipeline_config.ini exists on the machine.
════════════════════════════════════════════════════════════════════

FILES WRITTEN TO  ~/.studio-toolbar/
  pipeline_state.ini      — resolution/film presets + last pipeline state
  pipeline_config.ini   — active pipeline config (written by Setup dialog
                          or auto-generated from USER CONFIG on first run)
  pipeline_presets.json — named pipeline presets saved from Setup dialog
"""

import os, json, re, math
from PySide6 import QtWidgets, QtCore, QtGui
from PySide6 import QtSvg
import pymxs
from pymxs import runtime as rt
from qtmax import GetQMaxMainWindow
from datetime import datetime

VERSION = "2.18.0"

# ╔══════════════════════════════════════════════════════════════════╗
# ║                        USER CONFIG                              ║
# ║  Edit these values to match your studio pipeline.               ║
# ║  These are used as defaults when no pipeline_config.ini exists. ║
# ╚══════════════════════════════════════════════════════════════════╝

# ── Tool script paths ─────────────────────────────────────────────────────────
PATH_OVERSCAN    = r"T:\.studio-toolbar\max\maintools\STM_Overscan.ms"
PATH_IMAGE_PLANE = r"T:\.studio-toolbar\max\maintools\STM_ImagePlane.ms"
PATH_REMOVE_BACK = r"T:\.studio-toolbar\max\maintools\STM_RemoveBack.ms"
PATH_TEXTURES    = r"T:\.studio-toolbar\max\maintools\STM_ShowTextures.ms"
PATH_BAKE_CAM    = r"T:\.studio-toolbar\max\maintools\STM_BakeAlembic.ms"
PATH_LIBRARY     = r"T:\.studio-toolbar\max\maintools\STM_StudioLibraryMAX.py"
PATH_LOOKDEV     = r"T:\.studio-toolbar\max\maintools\STM_LookdevRig.py"
PATH_TOOLS_DIR   = r"T:\.studio-toolbar\max\tools"

# rootNode AppData slot where Set Paths stores the paths inside the .max
STM_APPDATA_PATHS = 731101

# ── Pipeline structure ────────────────────────────────────────────────────────
# Root drive or UNC path where all project folders live
#   e.g.  "T:"  or  r"\\server\projects"
CFG_ROOT_DRIVE      = "T:"

# Prefix that identifies project folders
#   e.g.  "VFX-"  →  folders named  VFX-MOR, VFX-SHR, VFX-COM …
CFG_PROJECT_PREFIX  = "VFX-"

# Folder names inside a project that are NOT sequences (case-insensitive)
CFG_SEQ_EXCLUDE     = "3D,SOURCE,FOOTAGE,AUDIO,RENDER"

# Ordered list of task (department) folders created with the + button
CFG_TASKS = [
    "1_matchmove",
    "2_model",
    "3_retopo",
    "4_rigging",
    "5_shaders",
    "6_animation",
    "7_fx",
    "8_lighting",
]

# Ordered list of subfolders created inside each task folder
#   First  = scenes/working files folder  (also gets a  textures/  subfolder by default)
#   Second = review / playblast folder
#   Third  = publish / render output folder
#   Add more lines for additional folders
CFG_TASK_SUBFOLDERS = [
    "1_projects",
    "2_review",
    "3_publish",
]

# Subfolders created inside each task's SCENES folder (first subfolder above)
# Key   = task name (must match one of CFG_TASKS)
# Value = list of subfolder names to create inside  task/1_projects/
# Tasks not listed here get  ["textures"]  by default
CFG_TASK_PROJECTS_SUBS = {
    "1_matchmove":       ["footage", "textures"],
    "2_model":      ["textures"],
    "3_retopo":     ["textures"],
    "4_rigging":     ["textures"],
    "5_shaders":   ["textures"],
    "6_animation":   ["textures"],
    "7_fx":          ["textures", "cache"],
    "8_lighting":    ["textures", "cache", "import"],
}

# Subfolder where viewport snapshots are saved (must match one of CFG_TASK_SUBFOLDERS)
# Default: second subfolder (review folder)
CFG_THUMB_SUBFOLDER = "2_review"

# Separator between render filename and frame number
#   "_"  →  shot_task_v001_0001.exr  (default)
#   "."  →  shot_task_v001.0001.exr
CFG_RENDER_SEP = "_"

# ╔══════════════════════════════════════════════════════════════════╗
# ║               END OF USER CONFIG                                ║
# ╚══════════════════════════════════════════════════════════════════╝

# ── Internal paths ────────────────────────────────────────────────────────────
PIPE_DIR     = os.path.expanduser(os.path.join("~", ".studio-toolbar"))
INI_PATH     = os.path.join(PIPE_DIR, "pipeline_state.ini")
PIPELINE_CFG = os.path.join(PIPE_DIR, "pipeline_config.ini")

# ── Build PIPELINE_DEFAULTS from USER CONFIG ──────────────────────────────────
# This is what gets used when pipeline_config.ini doesn't exist yet.
# The Setup dialog reads/writes pipeline_config.ini, which overrides these.
PIPELINE_DEFAULTS = {
    "root_drive":         CFG_ROOT_DRIVE,
    "project_prefix":     CFG_PROJECT_PREFIX,
    "seq_exclude":        CFG_SEQ_EXCLUDE,
    "tasks":              ",".join(CFG_TASKS),
    "sub_projects":       CFG_TASK_SUBFOLDERS[0] if len(CFG_TASK_SUBFOLDERS) > 0 else "1_projects",
    "sub_review":         CFG_TASK_SUBFOLDERS[1] if len(CFG_TASK_SUBFOLDERS) > 1 else "2_review",
    "sub_publish":        CFG_TASK_SUBFOLDERS[2] if len(CFG_TASK_SUBFOLDERS) > 2 else "3_publish",
    "extra_subs":         ",".join(CFG_TASK_SUBFOLDERS[3:]) if len(CFG_TASK_SUBFOLDERS) > 3 else "",
    "task_projects_subs": json.dumps(CFG_TASK_PROJECTS_SUBS),
    "thumb_subfolder":    CFG_THUMB_SUBFOLDER,
    "thumb_subdir":       "",
    "snap_inc_maxfile":   True,
    "snap_inc_shot":      False,
    "snap_inc_task":      False,
    "snap_inc_camera":    True,
    "render_sep":         CFG_RENDER_SEP,
}

_CFG_CACHE = {"mtime": None, "data": None}

def load_pipeline_cfg():
    """Load pipeline_config.ini (merged with defaults). Cached: only re-reads
    the file if it changed on disk — _master_sync polls it every 500 ms."""
    try:    mtime = os.path.getmtime(PIPELINE_CFG)
    except OSError: mtime = None
    if _CFG_CACHE["data"] is not None and _CFG_CACHE["mtime"] == mtime:
        return dict(_CFG_CACHE["data"])
    data = dict(PIPELINE_DEFAULTS)
    if mtime is not None:
        try:
            with open(PIPELINE_CFG, "r") as f:
                data.update(json.load(f))
        except Exception as e:
            print(f"[STM] pipeline_config read error: {e}")
    _CFG_CACHE.update(mtime=mtime, data=data)
    return dict(data)

def save_pipeline_cfg(data):
    try:
        os.makedirs(PIPE_DIR, exist_ok=True)
        with open(PIPELINE_CFG, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[STM] pipeline_config write error: {e}")
    _CFG_CACHE["data"] = None   # force re-read

def _cfg():
    """Shortcut to get the active config."""
    return load_pipeline_cfg()

# Derived from config — recomputed at runtime from _cfg()
def get_tasks_template():
    return [t.strip() for t in _cfg()["tasks"].split(",") if t.strip()]

def get_subfolders():
    """Return the ordered list of all task subfolders."""
    c = _cfg()
    subs = []
    for key in ["sub_projects", "sub_review", "sub_publish"]:
        v = c.get(key, "").strip()
        if v: subs.append(v)
    for v in [v.strip() for v in c.get("extra_subs", "").split(",") if v.strip()]:
        subs.append(v)
    return subs

def get_seq_exclude():
    return [s.strip().upper() for s in _cfg()["seq_exclude"].split(",") if s.strip()]

def get_task_projects_subs(task_name):
    """
    Return the list of subfolders to create inside projects/ for a task.
    If the task has no specific config, returns ["textures"] by default.
    """
    raw = _cfg().get("task_projects_subs", "")
    if raw:
        try:
            mapping = json.loads(raw)
            if task_name in mapping:
                return mapping[task_name]
        except: pass
    return ["textures"]

# Keep compatibility with code that uses the constants directly
TASKS_TEMPLATE      = ["1_matchmove","2_model","3_retopo","4_rigging","5_shaders","6_animation","7_fx","8_lighting"]
SUBFOLDERS_TEMPLATE = {"projects":"1_projects","review":"2_review","publish":"3_publish"}

# ── Built-in presets (listed below the user's saved presets) ────────────────────
BUILTIN_RES = [
    ("HD",              1920, 1080), ("HD 720",          1280,  720),
    ("UHD 4K",          3840, 2160), ("DCI 2K",          2048, 1080),
    ("DCI 4K",          4096, 2160), ("2K Scope 2.39",   2048,  858),
    ("Square 1:1",      1080, 1080), ("Vertical 9:16",   1080, 1920),
    ("Social 4:5",      1080, 1350),
]
# Sensor width (mm) of each camera's most common recording mode
BUILTIN_FILM = [
    ("3ds Max default / Full Frame",       36.00),
    ("ARRI Alexa 35 — Open Gate",          27.99),
    ("ARRI Alexa Mini LF — Open Gate",     36.70),
    ("ARRI Alexa Mini — Open Gate 3.4K",   28.25),
    ("RED V-Raptor 8K VV",                 40.96),
    ("RED Komodo 6K",                      27.03),
    ("Sony Venice 2 — 8.6K FF",            35.90),
    ("Blackmagic Pocket 6K",               23.10),
    ("Super 35 — 4-perf full aperture",    24.89),
    ("35mm Academy",                       21.95),
    ("APS-C (Canon)",                      22.30),
]

# ── Palette ───────────────────────────────────────────────────────────────────
MX_BG        = "#3c3c3c"
MX_BG_BTN    = "#3c3c3c"
MX_BG_BTN_HO = "#505050"
MX_BG_BTN_PR = "#282828"
MX_BG_INPUT  = "#2e2e2e"
MX_BORDER    = "#555555"
MX_BORDER_HI = "#7a7a7a"
MX_TEXT      = "#d8d8d8"
MX_TEXT_DIM  = "#909090"
MX_SEP       = "#4a4a4a"
MX_SEL_BG    = "#4a6a8a"
BAR_BG       = "#2e2e2e"   # the bar behind the section panels
PANEL_BORDER = "#474747"
FOCUS        = "#3f9aa0"   # focused field (dim cyan)
CAPTION      = "#8c8c8c"   # section captions

IC_BASE    = "#b8b8b8"
IC_ACCENT  = "#4ec9c9"   # cyan
IC_ACCENT2 = "#d4b44a"   # yellow
IC_HOVER   = "#ffffff"

LIB_BG     = "#1e1e1e"
LIB_BG_HO  = "#2a2a2a"
LIB_BORDER = "#484848"
LIB_TEXT   = "#aaaaaa"
LIB_TEXT_HO= "#d8d8d8"

FONT_MAIN  = "9pt"
FONT_LABEL = "8.5pt"
FONT_SMALL = "8pt"

# Tool button dimensions — square, large icons
TOOL_SZ = 32     # button width and height (the panel's inner height)
ICON_SZ = 28     # SVG size — as big as before the panels
PANEL_H = 34     # every section panel of the bar has this height
H       = 22     # standard height of inputs/combos/regular buttons

# ── Combo/spinner arrows as SVG files on disk ─────────────────────────────────
# Triangles made from CSS borders render as an "=" bar in Qt;
# stylesheets need a file for image: url(...), so they are written once.
STYLE_ICON_DIR = os.path.join(PIPE_DIR, "icons")

def _ensure_style_icons():
    arrows = {
        "arrow_down":    '<path d="M3 5.5l4 4 4-4"/>',
        "arrow_up":      '<path d="M3 8.5l4-4 4 4"/>',
        "arrow_down_hi": '<path d="M3 5.5l4 4 4-4"/>',
        "check_hi":      '<path d="M3 7.4l2.6 2.6 5.4-5.6"/>',
    }
    try:
        os.makedirs(STYLE_ICON_DIR, exist_ok=True)
        for name, body in arrows.items():
            col = "#1d2e30" if name == "check_hi" else ("#ececec" if name.endswith("_hi") else "#b4b4b4")
            svg = (f'<svg viewBox="0 0 14 14" width="14" height="14" xmlns="http://www.w3.org/2000/svg" fill="none" '
                   f'stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
            path = os.path.join(STYLE_ICON_DIR, name + ".svg")
            if not os.path.exists(path) or open(path).read() != svg:
                with open(path, "w") as f: f.write(svg)
    except Exception as e:
        print(f"[STM] style icons: {e}")

_ensure_style_icons()

def _icon_url(name):
    return os.path.join(STYLE_ICON_DIR, name + ".svg").replace("\\", "/")

# ── Stylesheet ────────────────────────────────────────────────────────────────
STYLE = f"""
QWidget {{
    background-color: {MX_BG};
    color: {MX_TEXT};
    font-family: "Tahoma", "Segoe UI", sans-serif;
    font-size: {FONT_MAIN};
}}

/* ── inputs — never stretch, always fixed ───────────── */
QComboBox, QLineEdit, QDoubleSpinBox, QSpinBox {{
    background-color: #2a2a2a;
    color: {MX_TEXT};
    border: 1px solid #4e4e4e;
    border-radius: 3px;
    padding: 0px 5px;
    height: {H}px;
    font-family: "Tahoma", "Segoe UI", sans-serif;
    font-size: {FONT_MAIN};
    selection-background-color: {MX_SEL_BG};
}}
QComboBox:hover, QLineEdit:hover, QDoubleSpinBox:hover, QSpinBox:hover {{ border-color: {MX_BORDER_HI}; }}
QComboBox:focus, QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {FOCUS}; outline: none; }}
QComboBox:on {{ border-color: {FOCUS}; }}
QComboBox::drop-down {{ border: none; width: 16px; background: transparent; }}
QComboBox::down-arrow {{ image: url({_icon_url("arrow_down")}); width: 10px; height: 10px; margin-right: 3px; }}
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{ image: url({_icon_url("arrow_down_hi")}); }}
QComboBox QAbstractItemView {{
    background-color: #2b2b2b; color: {MX_TEXT};
    border: 1px solid #575757; padding: 3px 0;
    selection-background-color: {MX_SEL_BG};
    outline: none; font-size: {FONT_MAIN};
}}
QComboBox QAbstractItemView::item {{ min-height: 21px; padding: 0 8px; }}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background-color: transparent; border: none; width: 14px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{ background-color: #444444; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_icon_url("arrow_up")}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_icon_url("arrow_down")}); width: 10px; height: 10px; }}

/* ── base button — fixed, no stretch ──────────────── */
QPushButton {{
    background-color: {MX_BG_BTN};
    color: {MX_TEXT};
    border: 1px solid transparent;
    padding: 0px 8px;
    border-radius: 1px;
    font-family: "Tahoma", "Segoe UI", sans-serif;
    font-size: {FONT_MAIN};
    height: {H}px;
}}
QPushButton:hover {{ background-color: {MX_BG_BTN_HO}; border: 1px solid {MX_BORDER}; }}
QPushButton:pressed {{ background-color: {MX_BG_BTN_PR}; border: 1px solid {MX_BORDER}; }}

/* ── library ──────────────────────────────────────────── */
QPushButton#lib_btn {{
    background-color: {LIB_BG};
    color: {LIB_TEXT};
    border: 1px solid {LIB_BORDER};
    border-radius: 2px;
    font-size: 7pt;
    padding: 0px 6px;
}}
QPushButton#lib_btn:hover {{ background-color: {LIB_BG_HO}; border-color: {MX_BORDER_HI}; color: {LIB_TEXT_HO}; }}
QPushButton#lib_btn:pressed {{ background-color: #111111; }}

/* ── action buttons ───────────────────────────────────── */
QPushButton#action_btn {{
    background-color: #474747;
    color: {MX_TEXT};
    border: 1px solid #575757;
    border-radius: 3px;
    padding: 0px 10px;
    font-size: {FONT_MAIN};
}}
QPushButton#action_btn:hover {{ background-color: {MX_BG_BTN_HO}; border-color: {MX_BORDER_HI}; }}
QPushButton#action_btn:pressed {{ background-color: {MX_BG_BTN_PR}; }}

/* ── reset — subtle red tint ──────────────────────────── */
QPushButton#reset_btn {{
    background-color: transparent;
    color: #c07a7a;
    border: 1px solid #5a4242;
    border-radius: 3px;
    padding: 0px 10px;
    font-size: {FONT_MAIN};
}}
QPushButton#reset_btn:hover {{ background-color: #583030; color: #e06060; border-color: #884444; }}
QPushButton#reset_btn:pressed {{ background-color: #1e1010; }}

/* ── preset S/L/D ─────────────────────────────────────── */
QPushButton#save_btn, QPushButton#load_btn, QPushButton#del_btn {{
    background-color: #484848; color: {MX_TEXT_DIM};
    border: 1px solid {MX_BORDER}; border-radius: 1px;
    min-width: 20px; max-width: 20px; padding: 0; font-size: {FONT_SMALL};
}}
QPushButton#save_btn:hover, QPushButton#load_btn:hover {{
    background-color: {MX_BG_BTN_HO}; color: {MX_TEXT}; border-color: {MX_BORDER_HI};
}}
QPushButton#del_btn:hover {{ background-color: #583030; color: #e06060; border-color: #884444; }}

/* ── add task ─────────────────────────────────────────── */
QPushButton#add_btn {{
    background-color: #484848; color: {MX_TEXT_DIM};
    border: 1px solid {MX_BORDER}; border-radius: 3px;
    min-width: 20px; max-width: 20px; padding: 0;
    font-size: 12pt; font-weight: bold;
}}
QPushButton#add_btn:hover {{ background-color: {MX_BG_BTN_HO}; color: {MX_TEXT}; border-color: {MX_BORDER_HI}; }}

/* ── note fields ──────────────────────────────────────── */
QLineEdit#note_field {{
    background-color: #2a2a2a; border: 1px solid #4e4e4e;
    color: {MX_TEXT_DIM}; font-style: italic;
    font-size: {FONT_LABEL}; border-radius: 3px;
}}
QLineEdit#note_field:focus {{ border-color: {FOCUS}; color: {MX_TEXT}; }}

/* ── labels ───────────────────────────────────────────── */
QLabel {{
    background: transparent; color: {MX_TEXT_DIM};
    font-family: "Tahoma", "Segoe UI", sans-serif;
    font-size: {FONT_LABEL};
}}
QLabel#film_lbl   {{ font-size: {FONT_LABEL}; font-weight: bold; }}
QLabel#mm_lbl     {{ font-size: {FONT_LABEL}; }}
QLabel#status_lbl {{ font-size: {FONT_LABEL}; min-width: 100px; }}
QLabel#version_lbl {{ color: #606060; font-size: {FONT_SMALL}; }}

/* ── section stretch labels ───────────────────────────── */
QLabel#stretch_lbl {{
    color: transparent;       /* invisible but takes up space */
    background: transparent;
    font-size: 1pt;
}}

/* ── checkbox ─────────────────────────────────────────── */
QCheckBox {{ color: {MX_TEXT}; font-size: {FONT_MAIN}; spacing: 6px; background: transparent; }}
QCheckBox::indicator {{
    width: 13px; height: 13px;
    background-color: #2a2a2a; border: 1px solid #5a5a5a; border-radius: 3px;
}}
QCheckBox::indicator:hover {{ border-color: {MX_BORDER_HI}; }}
QCheckBox::indicator:checked {{ background-color: {IC_ACCENT}; border-color: {IC_ACCENT}; image: url({_icon_url("check_hi")}); }}
QCheckBox:hover {{ color: {MX_TEXT}; }}

/* ── menus ────────────────────────────────────────────── */
QMenu {{
    background-color: #323232; color: {MX_TEXT};
    border: 1px solid {MX_BORDER};
    font-family: "Tahoma","Segoe UI",sans-serif; font-size: {FONT_MAIN}; padding: 2px 0;
}}
QMenu::item {{ padding: 5px 22px 5px 10px; }}
QMenu::item:selected {{ background-color: {MX_SEL_BG}; color: #ffffff; }}
QMenu::item:disabled {{ color: #606060; }}
QMenu::separator {{ height: 1px; background: {MX_SEP}; margin: 2px 6px; }}

/* ── mini icon buttons (presets, lock, ×2, ½, setup…) ─── */
QToolButton#mini_btn, QToolButton#mini_del {{
    background-color: #454545; border: 1px solid #535353; border-radius: 3px; padding: 0;
}}
QToolButton#mini_btn:hover {{ background-color: {MX_BG_BTN_HO}; border-color: {MX_BORDER_HI}; }}
QToolButton#mini_btn:pressed {{ background-color: {MX_BG_BTN_PR}; }}
QToolButton#mini_btn:checked {{ background-color: #24404a; border-color: #3f8a9a; }}
QToolButton#mini_del:hover {{ background-color: #583030; border-color: #884444; }}
QToolButton#mini_btn::menu-indicator {{ image: none; width: 0; }}

/* ── split action buttons (OPEN ▾ / SAVE ▾) ───────────── */
QToolButton#action_btn {{
    background-color: #474747; color: {MX_TEXT};
    border: 1px solid #575757; border-radius: 3px;
    padding: 0px 18px 0px 10px; height: {H}px;
    font-size: {FONT_MAIN};
}}
QToolButton#action_btn:hover {{ background-color: {MX_BG_BTN_HO}; border-color: {MX_BORDER_HI}; }}
QToolButton#action_btn:pressed {{ background-color: {MX_BG_BTN_PR}; }}
QToolButton#action_btn::menu-button {{
    width: 14px; border-left: 1px solid #575757; background: transparent;
    border-top-right-radius: 3px; border-bottom-right-radius: 3px;
}}
QToolButton#action_btn::menu-button:hover {{ background-color: #5c5c5c; }}
QToolButton#action_btn::menu-arrow {{ image: url({_icon_url("arrow_down")}); width: 9px; height: 9px; }}

/* ── GET highlighted: open file belongs to another shot/task ── */
QPushButton#action_btn[attention="true"] {{
    color: #f0c060; border-color: #a07a2a; background-color: #4a4232;
}}

/* ── FPS clickeable ───────────────────────────────────── */
QToolButton#fps_btn {{
    background: #333333; border: 1px solid #4a4a4a; border-radius: 3px;
    color: {MX_TEXT}; font-size: {FONT_MAIN}; padding: 0px;
}}
QToolButton#fps_btn:hover {{ border-color: {MX_BORDER_HI}; color: #ffffff; background-color: #444444; }}
QToolButton#fps_btn::menu-indicator {{ image: none; width: 0; }}

/* ── aspect ratio readout ─────────────────────────────── */
QLabel#aspect_lbl {{ color: #7d8f96; font-size: {FONT_SMALL}; }}

/* ── bar + section panels ─────────────────────────────── */
QWidget#stm_root, QWidget#stm_bar {{ background-color: {BAR_BG}; }}
QFrame#stm_panel {{
    background-color: {MX_BG}; border: 1px solid {PANEL_BORDER}; border-radius: 5px;
}}
QLabel#caption {{
    color: {CAPTION}; font-size: 8pt; font-weight: bold; letter-spacing: 1px;
}}

/* ── tooltip ──────────────────────────────────────────── */
QToolTip {{
    background-color: #2a2a2a; color: {MX_TEXT};
    border: 1px solid {MX_BORDER};
    font-family: "Tahoma","Segoe UI",sans-serif; font-size: {FONT_LABEL}; padding: 3px 7px;
}}
"""


# ── SVG icons ─────────────────────────────────────────────────────────────────
def _svg_overscan(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="4" y="4" width="16" height="16" fill="none" stroke="{base}" stroke-width="1.4" rx="0.5"/>
  <line x1="0.5" y1="0.5" x2="4"  y2="4"   stroke="{accent}" stroke-width="1.5"/>
  <line x1="23.5" y1="0.5" x2="20" y2="4"  stroke="{accent}" stroke-width="1.5"/>
  <line x1="0.5" y1="23.5" x2="4"  y2="20" stroke="{accent}" stroke-width="1.5"/>
  <line x1="23.5" y1="23.5" x2="20" y2="20" stroke="{accent}" stroke-width="1.5"/>
  <polyline points="0.5,0.5 4,0.5"   stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="0.5,0.5 0.5,4"   stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="23.5,0.5 20,0.5"  stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="23.5,0.5 23.5,4"  stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="0.5,23.5 4,23.5"  stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="0.5,23.5 0.5,20"  stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="23.5,23.5 20,23.5" stroke="{accent}" stroke-width="1.5" fill="none"/>
  <polyline points="23.5,23.5 23.5,20" stroke="{accent}" stroke-width="1.5" fill="none"/>
</svg>"""

def _svg_imgplane(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="1" y="2.5" width="22" height="16" fill="none" stroke="{base}" stroke-width="1.4" rx="0.5"/>
  <line x1="1"  y1="18.5" x2="7"   y2="18.5" stroke="{base}" stroke-width="1.3"/>
  <line x1="17" y1="18.5" x2="23"  y2="18.5" stroke="{base}" stroke-width="1.3"/>
  <line x1="9"  y1="18.5" x2="9"   y2="22"   stroke="{base}" stroke-width="1.3"/>
  <line x1="15" y1="18.5" x2="15"  y2="22"   stroke="{base}" stroke-width="1.3"/>
  <line x1="7"  y1="22"   x2="17"  y2="22"   stroke="{base}" stroke-width="1.3"/>
  <circle cx="7" cy="8" r="2.2" fill="{accent}"/>
  <polyline points="2,16.5 7,12 10,14 14,9 22,16.5" fill="none" stroke="{base}" stroke-width="1.3"/>
</svg>"""

def _svg_remback(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <polygon points="4,19 9,5 20,5 15,19" fill="none" stroke="{base}" stroke-width="1.4"/>
  <polygon points="4,19 9,5 12,5 7,19"  fill="{accent}" opacity="0.65"/>
  <line x1="2" y1="21.5" x2="22" y2="21.5" stroke="{base}" stroke-width="1.6"/>
</svg>"""

def _svg_textures(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="1" y="1" width="22" height="22" fill="none" stroke="{base}" stroke-width="1.3" rx="0.5"/>
  <rect x="1"  y="1"  width="11" height="11" fill="{base}"   opacity="0.70"/>
  <rect x="12" y="12" width="11" height="11" fill="{base}"   opacity="0.70"/>
  <rect x="12" y="1"  width="11" height="11" fill="{accent}" opacity="0.35"/>
  <rect x="1"  y="12" width="11" height="11" fill="{accent}" opacity="0.35"/>
</svg>"""

def _svg_pastecam(base, accent):
    """Paste From — a cube with an arrow coming in (cameras / objects from Camera Pin, BackplateLab, another Max)."""
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <path d="M14,8 L21,11.8 V19.4 L14,23.2 L7,19.4 V11.8 Z" fill="none" stroke="{base}" stroke-width="1.4" stroke-linejoin="round"/>
  <path d="M7,11.8 L14,15.6 L21,11.8 M14,15.6 V23.2" fill="none" stroke="{base}" stroke-width="1.2" stroke-linejoin="round"/>
  <path d="M14,8 L21,11.8 L14,15.6 L7,11.8 Z" fill="{base}" opacity="0.18"/>
  <line x1="2" y1="1.5" x2="8.6" y2="8.1" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>
  <polyline points="3.6,8.4 8.9,8.4 8.9,3.1" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

# ══════════════════════════════════════════════════════════════════════════════
#  Copy / Export — selection → Nuke / After Effects / Houdini / 3ds Max
# ══════════════════════════════════════════════════════════════════════════════
# An "item" is one selected object, read in Max frame by frame:
#   {"kind": "camera" | "light" | "card" | "null", "name": str, "samples": [...],
#    "film": mm (camera), "ltype": "point" | "spot" | "directional" (light),
#    "size": (w, h) local bounding box in system units, no scale (card)}
# A sample is one frame:
#   {"frame": int, "x"/"y"/"z": unit world axes, "pos": pivot in system units,
#    "scale": (sx, sy, sz), "hfov": deg (camera),
#    "color": (r, g, b) 0-1, "intensity": multiplier, "falloff"/"hotspot": deg (light)}
# The transform is the object's pivot. Cameras and spot / direct lights look down
# their local -Z with +Y up, as in Nuke, AE and Houdini, so all kinds share the math.

UNIT_TO_M = {"inches": 0.0254, "feet": 0.3048, "miles": 1609.344, "millimeters": 0.001,
             "centimeters": 0.01, "meters": 1.0, "kilometers": 1000.0}
AE_PX_PER_M = 100.0        # After Effects: 1 cm = 1 px; Max's world origin = comp centre

def _v_norm(v):
    l = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / l for c in v)

def _v_len(v):
    return math.sqrt(sum(c * c for c in v))

def _v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

def _v_dot(a, b):
    return sum(x * y for x, y in zip(a, b))

def _unwrap(a, prev):
    """Angle a (degrees) moved by ±360 to the closest of the previous frame (no flips)."""
    if prev is None:
        return a
    while a - prev > 180.0: a -= 360.0
    while a - prev < -180.0: a += 360.0
    return a

def _num(v, nd=6):
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s

def _focal_from_hfov(hfov, film):
    return film / (2.0 * math.tan(math.radians(hfov) / 2.0))

def _safe_name(name):
    n = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "Object")).strip("_") or "Object"
    return n if not n[0].isdigit() else "N_" + n

def _is_static(rows):
    return all(all(abs(a - b) < 1e-7 for a, b in zip(r, rows[0])) for r in rows[1:])

def _items_range(items):
    fr = [s["frame"] for it in items for s in it["samples"]]
    a, b = min(fr), max(fr)
    return f"{a}" if a == b else f"{a}-{b}"

def _cone(s):
    """(cone angle, inner angle) in degrees of a spot sample."""
    fo = float(s.get("falloff") or 45.0)
    ho = min(float(s.get("hotspot") or fo), fo)
    return fo, ho

# ── Nuke ──────────────────────────────────────────────────────────────────────
def _nuke_from_max(v):
    """Max (Z up) → Nuke / Houdini (Y up): same right, Max up = Y, Max forward (+Y) = -Z."""
    return (v[0], v[2], -v[1])

def _euler_zxy(R):
    """Euler angles (rx, ry, rz) in degrees for Nuke's ZXY order: R = Ry · Rx · Rz."""
    sa = max(-1.0, min(1.0, -R[1][2]))
    a = math.asin(sa)
    if abs(sa) < 0.9999999:
        b = math.atan2(R[0][2], R[2][2])
        c = math.atan2(R[1][0], R[1][1])
    else:                                         # gimbal: looking straight up / down
        c = 0.0
        b = math.atan2(-R[2][0], R[0][0])
    return [math.degrees(a), math.degrees(b), math.degrees(c)]

def _nuke_trs(samples, m_per_unit):
    """Per sample: translate (meters), rotate ZXY (deg, unwrapped)."""
    trs, rots, prev = [], [], [None, None, None]
    for s in samples:
        cx, cy, cz = (_nuke_from_max(s[k]) for k in ("x", "y", "z"))
        R = [[cx[i], cy[i], cz[i]] for i in range(3)]
        rot = [_unwrap(r, p) for r, p in zip(_euler_zxy(R), prev)]
        prev = rot
        trs.append([c * m_per_unit for c in _nuke_from_max(s["pos"])])
        rots.append(rot)
    return trs, rots

def _nk_knob(vals, frame0):
    if _is_static([[v] for v in vals]):
        return _num(vals[0])
    return "{curve x%d %s}" % (frame0, " ".join(_num(v) for v in vals))

def _nk_vec(rows, frame0):
    return "{" + " ".join(_nk_knob([r[i] for r in rows], frame0) for i in range(len(rows[0]))) + "}"

def _nuke_node(item, aspect, m_per_unit, xpos=0, label=""):
    smp = item["samples"]
    f0 = smp[0]["frame"]
    trs, rots = _nuke_trs(smp, m_per_unit)
    kind = item["kind"]
    cls = {"camera": "Camera2", "light": "Light2", "card": "Card2", "null": "Axis2"}[kind]
    lines = [f"{cls} {{", " inputs 0"]
    if kind == "light":
        lines.append(f" light_type {item.get('ltype', 'point')}")
    lines += [" rot_order ZXY", f" translate {_nk_vec(trs, f0)}", f" rotate {_nk_vec(rots, f0)}"]
    if kind == "camera":
        film = item["film"]
        lines += [f" focal {_nk_knob([_focal_from_hfov(s['hfov'], film) for s in smp], f0)}",
                  f" haperture {_num(film)}", f" vaperture {_num(film / aspect if aspect else film)}"]
    elif kind == "light":
        lines += [f" color {_nk_vec([list(s['color']) for s in smp], f0)}",
                  f" intensity {_nk_knob([s['intensity'] for s in smp], f0)}"]
        if item.get("ltype") == "spot":
            cones = [_cone(s) for s in smp]
            lines += [f" cone_angle {_nk_knob([c[0] for c in cones], f0)}",
                      f" cone_penumbra_angle {_nk_knob([c[1] - c[0] for c in cones], f0)}"]
    elif kind == "card":
        w, h = item["size"]
        lines += [" image_aspect false",
                  f" scaling {_nk_vec([[w * s['scale'][0] * m_per_unit, h * s['scale'][1] * m_per_unit, 1.0] for s in smp], f0)}"]
    else:
        lines.append(f" scaling {_nk_vec([list(s['scale']) for s in smp], f0)}")
    lines.append(f" name {_safe_name(item['name'])}")
    if label:
        lines.append(' label "%s"' % label.replace('"', "'"))
    lines += [" selected true", f" xpos {int(xpos)}", " ypos 0", "}"]
    return lines

def export_nuke(items, aspect, m_per_unit):
    """Nuke nodes (nk text, paste with Ctrl+V): Camera2 / Light2 / Card2 / Axis2, one per item."""
    lines = ["set cut_paste_input [stack 0]", "version 15.0 v1"]
    rng = _items_range(items)
    for i, it in enumerate(items):
        lines += _nuke_node(it, aspect, m_per_unit, xpos=i * 110, label=f"from 3ds Max · {rng}")
    return "\n".join(lines) + "\n"

def cam_to_nuke(samples, name, film, aspect, m_per_unit, label=""):
    """One camera as a Nuke Camera2 node (kept for the tests / single camera)."""
    item = {"kind": "camera", "name": name, "film": film, "samples": samples}
    lines = ["set cut_paste_input [stack 0]", "version 15.0 v1"] + _nuke_node(item, aspect, m_per_unit, 0, label)
    return "\n".join(lines) + "\n"

# ── Nuke → 3ds Max (Paste From reads Camera nodes copied with Ctrl+C in Nuke) ─
_NK_CAMERA = re.compile(r"(?m)^[ \t]*(Camera\d*)[ \t]*\{")

def _max_from_nuke(v):
    """Nuke (Y up) → Max (Z up): the inverse of _nuke_from_max."""
    return (v[0], -v[2], v[1])

def _tcl_words(s):
    """Top-level Tcl words of s as (word, starts_a_line): {braced} (braces kept), "quoted" or bare."""
    words, i, n, nl = [], 0, len(s), True
    while i < n:
        c = s[i]
        if c.isspace():
            nl = nl or c == "\n"
            i += 1
            continue
        j = i
        if c == "{":
            depth = 0
            while j < n:
                if s[j] == "\\":
                    j += 2
                    continue
                depth += {"{": 1, "}": -1}.get(s[j], 0)
                if depth == 0:
                    break
                j += 1
            j += 1
        elif c == '"':
            j += 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            j += 1
        else:
            while j < n and not s[j].isspace():
                j += 1
        words.append((s[i:j], nl))
        nl, i = False, j
    return words

def _nk_unbrace(w):
    w = w.strip()
    return w[1:-1].strip() if len(w) > 1 and w[0] == "{" and w[-1] == "}" else w

def _nk_curve(text):
    """'curve K x1 2.5 2.6 x10 3' → [(frame, value), ...]. Flags (K L C R Z…) and slopes (s t u v…) are skipped."""
    keys, f = [], 1.0
    for t in text.split()[1:]:
        if t[0] == "x":
            try:
                f = float(t[1:])
                continue
            except ValueError:
                pass
        try:
            keys.append((f, float(t)))
            f += 1.0
        except ValueError:
            pass
    return keys

def _nk_channel(w):
    """One channel of a knob: a float, ("curve", keys) or ("expr", text)."""
    u = _nk_unbrace(w)
    while u.startswith("{") and u.endswith("}") and len(_tcl_words(u)) == 1:
        u = _nk_unbrace(u)
    if u.startswith("curve"):
        keys = _nk_curve(u)
        return ("curve", keys) if keys else 0.0
    try:
        return float(u)
    except ValueError:
        return ("expr", u)

def _nk_channels(vals):
    """Value words of a knob line → list of channels."""
    if len(vals) == 1 and vals[0].startswith("{"):
        inner = _nk_unbrace(vals[0])
        if inner.startswith("curve") or len(_tcl_words(inner)) == 1:
            return [_nk_channel(vals[0])]
        return [_nk_channel(w) for w, _ in _tcl_words(inner)]
    return [_nk_channel(w) for w in vals]

def _nk_eval(ch, f):
    if isinstance(ch, float):
        return ch
    if ch[0] != "curve":
        return 0.0
    k = ch[1]
    if f <= k[0][0]:
        return k[0][1]
    for (f0, v0), (f1, v1) in zip(k, k[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * (f - f0) / (f1 - f0) if f1 > f0 else v1
    return k[-1][1]

def _nk_rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {"X": [[1, 0, 0], [0, c, -s], [0, s, c]],
            "Y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
            "Z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]

def _m3(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

def _m3v(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]

def nuke_cameras(text, unit_m=1.0):
    """Camera nodes of a Nuke clipboard (nk text) → (items for export_max, warnings).
    Samples are in Max axes (Z up), positions in meters (1 Nuke unit = unit_m meters)."""
    items, warns = [], []
    for m in _NK_CAMERA.finditer(text or ""):
        start = m.end() - 1
        body = next((w for w, _ in _tcl_words(text[start:])), "")[1:-1]
        knobs, cur = {}, None
        for w, nl in _tcl_words(body):
            if nl:
                cur = knobs.setdefault(w, [])
                cur.clear()
            elif cur is not None:
                cur.append(w)
        name = _nk_unbrace(" ".join(knobs.get("name", [m.group(1)]))).strip('"') or m.group(1)

        def chans(k, n, default):
            c = _nk_channels(knobs[k]) if knobs.get(k) else []
            return (c + [default] * n)[:n]

        if "matrix" in knobs and " ".join(knobs.get("useMatrix", [])) == "true":
            warns.append(f"{name}: uses a matrix (useMatrix) — not read, skipped")
            continue
        tr, ro = chans("translate", 3, 0.0), chans("rotate", 3, 0.0)
        focal, hap = chans("focal", 1, 50.0)[0], chans("haperture", 1, 24.576)[0]
        rot_order = (knobs.get("rot_order") or ["ZXY"])[0].upper()
        xform = (knobs.get("xform_order") or ["SRT"])[0].upper()
        if sorted(rot_order) != ["X", "Y", "Z"]:
            rot_order = "ZXY"
        if sorted(xform) != ["R", "S", "T"]:
            xform = "SRT"
        allc = tr + ro + [focal, hap]
        if any(isinstance(c, tuple) and c[0] == "expr" for c in allc):
            warns.append(f"{name}: has expressions — read as 0 (bake it in Nuke first: CameraTracker › Export › Camera with Link output off)")
        wt = chans("win_translate", 2, 0.0)
        if any(isinstance(c, tuple) or abs(c) > 1e-6 for c in wt):
            warns.append(f"{name}: win_translate (film offset) is not 0 — a Free Camera can't shift the lens")
        if any(abs(c - 1.0) > 1e-6 for c in chans("scaling", 3, 1.0) + chans("uniform_scale", 1, 1.0)
               if isinstance(c, float)):
            warns.append(f"{name}: scale on the camera is ignored")
        frames = sorted({k[0] for c in allc if isinstance(c, tuple) and c[0] == "curve" for k in c[1]})
        if frames:
            frames = list(range(int(math.floor(frames[0])), int(math.ceil(frames[-1])) + 1))
        else:
            frames = [0]
        samples = []
        for f in frames:
            t = [_nk_eval(c, f) for c in tr]
            r = [_nk_eval(c, f) for c in ro]
            R, pos = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0.0, 0.0, 0.0]
            for op in xform:                       # SRT: scale, then rotate, then translate
                if op == "T":
                    pos = [p + d for p, d in zip(pos, t)]
                elif op == "R":
                    Rr = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
                    for ax in rot_order:           # ZXY: Z first, then X, then Y  →  Ry · Rx · Rz
                        Rr = _m3(_nk_rot(ax, r["XYZ".index(ax)]), Rr)
                    R, pos = _m3(Rr, R), _m3v(Rr, pos)
            fl, ha = _nk_eval(focal, f), _nk_eval(hap, f)
            samples.append({"frame": f,
                            "x": _max_from_nuke([R[i][0] for i in range(3)]),
                            "y": _max_from_nuke([R[i][1] for i in range(3)]),
                            "z": _max_from_nuke([R[i][2] for i in range(3)]),
                            "pos": tuple(c * unit_m for c in _max_from_nuke(pos)),
                            "hfov": math.degrees(2.0 * math.atan(ha / (2.0 * fl))) if fl > 0 else 45.0,
                            "focal": fl})
        items.append({"kind": "camera", "name": name, "film": _nk_eval(hap, frames[0]), "samples": samples})
    return items, warns

def nuke_summary(items):
    """'Camera1 · 1-240 · 35 mm' for the Paste From menu."""
    if not items:
        return ""
    fl = sorted({round(s["focal"], 1) for it in items for s in it["samples"]})
    lens = f"{_num(fl[0], 1)} mm" if len(fl) == 1 else f"{_num(fl[0], 1)}-{_num(fl[-1], 1)} mm"
    names = ", ".join(it["name"] for it in items)
    return f"{names} · frames {_items_range(items)} · {lens} · film {_num(items[0]['film'], 2)} mm"

# ── After Effects ─────────────────────────────────────────────────────────────
def _ae_from_max(v):
    """Max (Z up) → After Effects (Y down, Z away from the viewer)."""
    return (v[0], -v[2], v[1])

def _euler_ae(R):
    """After Effects X / Y / Z Rotation (degrees) for R = Rx · Ry · Rz in AE axes
    (the order AE builds a layer's rotation in; same as Blender's ZYX euler)."""
    sb = max(-1.0, min(1.0, R[0][2]))
    b = math.asin(sb)
    if abs(sb) < 0.9999999:
        a = math.atan2(-R[1][2], R[2][2])
        c = math.atan2(-R[0][1], R[0][0])
    else:                                         # gimbal
        c = 0.0
        a = math.atan2(R[2][1], R[1][1])
    return [math.degrees(a), math.degrees(b), math.degrees(c)]

def _ae_keys(item, m_per_unit, px_per_m=AE_PX_PER_M):
    """Per frame: [frame, x, y, z (px from the comp centre), rx, ry, rz (deg), *extras]
    for an AE 3D layer with Auto-Orient Off and Orientation 0. Extras:
    camera [zoom / (comp width / 2)] · light [r, g, b, intensity %, cone, feather %] ·
    card / null [scale x %, y %, z %]."""
    k = m_per_unit * px_per_m
    keys, prev = [], [None, None, None]
    for s in item["samples"]:
        p = _ae_from_max(s["pos"])
        # AE layer axes: X right, Y down, Z away (Max: +X right, +Y up, +Z toward a camera / light's back)
        right = _ae_from_max(s["x"])
        down = _ae_from_max(tuple(-c for c in s["y"]))
        fwd = _ae_from_max(tuple(-c for c in s["z"]))
        R = [[right[i], down[i], fwd[i]] for i in range(3)]
        rot = [_unwrap(r, q) for r, q in zip(_euler_ae(R), prev)]
        prev = rot
        row = [s["frame"]] + [round(c * k, 5) for c in p] + [round(r, 6) for r in rot]
        if item["kind"] == "camera":
            row.append(round(1.0 / math.tan(math.radians(s["hfov"]) / 2.0), 8))
        elif item["kind"] == "light":
            fo, ho = _cone(s)
            row += [round(c, 5) for c in s["color"]] + [round(s["intensity"] * 100.0, 4),
                    round(fo, 4), round((fo - ho) / fo * 100.0 if fo else 0.0, 4)]
        else:
            row += [round(c * 100.0, 5) for c in s["scale"]]
        keys.append(row)
    if _is_static([kk[1:] for kk in keys]):
        keys = keys[:1]
    return keys

_AE_JSX = r'''// Studio Toolbar · Copy → After Effects
(function () {
    var ITEMS = %s;
    var fps = %s, W = %d, H = %d, PAR = %s, first = %d, last = %d;
    // Project Settings › Frame Count: "Start at 0" or "Start at 1" shifts every frame number shown
    var base = 0;
    try { base = app.project.displayStartFrame || 0; } catch (e) {}
    function startFrame(c) {   // first frame of the comp as AE counts it (truncated, like AE)
        var f;
        try { f = c.displayStartFrame; } catch (e) {}
        return (typeof f == "number") ? f : Math.floor(c.displayStartTime * fps + 0.001);
    }
    var comp = app.project.activeItem;
    if (!(comp && comp instanceof CompItem)) {
        comp = app.project.items.addComp(ITEMS[0].name, W, H, PAR, Math.max((last - first + 1) / fps, 1), fps);
        // AE truncates the start time to a frame: 1001 / 24 came back as 1000. Integer frame when the
        // version has it, otherwise a hair past the frame so it can't fall to the one before
        var hasFrame = false;
        try { hasFrame = (typeof comp.displayStartFrame == "number"); } catch (e) {}
        comp.displayStartTime = (first - base + 0.01) / fps;
        if (hasFrame) { try { comp.displayStartFrame = first - base; } catch (e) {} }
        comp.openInViewer();
    }
    app.beginUndoGroup("Copy from 3ds Max");
    // Always the Max frame numbers (900 → 900, 1001 → 1001). If the animation runs past the end of
    // the comp, the comp gets longer; frames before its start stay outside it (growing it backwards
    // would move every layer already in the comp)
    var cs = startFrame(comp) + base, off = cs;
    var need = (last - cs + 1) / fps;
    if (need > comp.duration) { try { comp.duration = need; } catch (e) {} }
    var cx = comp.width / 2, cy = comp.height / 2, zw = comp.width / 2;
    var LT = {point: LightType.POINT, spot: LightType.SPOT, directional: LightType.PARALLEL};

    function put(prop, t, vals) {
        if (!prop) return;
        if (t.length == 1) prop.setValue(vals[0]);
        else prop.setValuesAtTimes(t, vals);
    }
    function col(keys, i) { var a = []; for (var n = 0; n < keys.length; n++) a.push(keys[n][i]); return a; }

    for (var l = 1; l <= comp.numLayers; l++) comp.layer(l).selected = false;
    var made = [];
    for (var it = ITEMS.length - 1; it >= 0; it--) {
        var D = ITEMS[it], K = D.keys, lay;
        if (D.kind == "camera") lay = comp.layers.addCamera(D.name, [cx, cy]);
        else if (D.kind == "light") { lay = comp.layers.addLight(D.name, [cx, cy]); lay.lightType = LT[D.ltype] || LightType.POINT; }
        else if (D.kind == "card") { lay = comp.layers.addSolid([0.5, 0.5, 0.5], D.name, D.w, D.h, comp.pixelAspect); lay.threeDLayer = true; }
        else { lay = comp.layers.addNull(); lay.name = D.name; lay.threeDLayer = true; }
        try { lay.autoOrient = AutoOrientType.NO_AUTO_ORIENT; } catch (e) {}
        var tr = lay.property("ADBE Transform Group");
        var t = [], pos = [];
        for (var i = 0; i < K.length; i++) {
            t.push((K[i][0] - off) / fps);
            pos.push([cx + K[i][1], cy + K[i][2], K[i][3]]);
        }
        put(tr.property("ADBE Position"), t, pos);
        if (!(D.kind == "light" && D.ltype == "point")) {
            put(tr.property("ADBE Rotate X"), t, col(K, 4));
            put(tr.property("ADBE Rotate Y"), t, col(K, 5));
            put(tr.property("ADBE Rotate Z"), t, col(K, 6));
        }
        if (D.kind == "camera") {
            var z = []; for (var a = 0; a < K.length; a++) z.push(zw * K[a][7]);
            put(lay.property("ADBE Camera Options Group").property("ADBE Camera Zoom"), t, z);
        } else if (D.kind == "light") {
            var lo = lay.property("ADBE Light Options Group"), c = [];
            for (var b = 0; b < K.length; b++) c.push([K[b][7], K[b][8], K[b][9]]);
            put(lo.property("ADBE Light Color"), t, c);
            put(lo.property("ADBE Light Intensity"), t, col(K, 10));
            if (D.ltype == "spot") {
                put(lo.property("ADBE Light Cone Angle"), t, col(K, 11));
                put(lo.property("ADBE Light Cone Feather 2"), t, col(K, 12));
            }
        } else {
            var sc = []; for (var d = 0; d < K.length; d++) sc.push([K[d][7], K[d][8], K[d][9]]);
            put(tr.property("ADBE Scale"), t, sc);
        }
        if (t.length > 1) {   // straight path between the per-frame position keys
            var P = tr.property("ADBE Position");
            for (var n = 1; n <= P.numKeys; n++) P.setSpatialTangentsAtKey(n, [0, 0, 0], [0, 0, 0]);
        }
        made.push(lay);
    }
    for (var m = 0; m < made.length; m++) made[m].selected = true;
    app.endUndoGroup();
})();
'''

def export_ae_jsx(items, fps, width, height, m_per_unit, par=1.0, px_per_m=AE_PX_PER_M):
    """ExtendScript that adds the items to the active comp of After Effects (or a new comp):
    camera → One-Node Camera, light → Point / Spot / Parallel light, geometry → 3D solid of
    its size, helper → 3D null. Auto-Orient Off, keys per frame."""
    data = []
    for it in items:
        d = {"kind": it["kind"], "name": _safe_name(it["name"]), "keys": _ae_keys(it, m_per_unit, px_per_m)}
        if it["kind"] == "light":
            d["ltype"] = it.get("ltype", "point")
        if it["kind"] == "card":
            k = m_per_unit * px_per_m
            d["w"] = int(max(1, min(30000, round(it["size"][0] * k))))
            d["h"] = int(max(1, min(30000, round(it["size"][1] * k))))
        data.append(d)
    fr = [s["frame"] for it in items for s in it["samples"]]
    return _AE_JSX % (json.dumps(data, separators=(",", ":")), _num(fps, 4), int(width), int(height),
                      _num(par), min(fr), max(fr))

def cam_to_ae_jsx(samples, name, fps, width, height, m_per_unit, par=1.0):
    return export_ae_jsx([{"kind": "camera", "name": name, "samples": samples}], fps, width, height, m_per_unit, par)

def find_after_effects():
    """Newest AfterFX.exe installed (C:\\Program Files\\Adobe\\Adobe After Effects <version>)."""
    import glob
    roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"]
    found = []
    for r in dict.fromkeys(roots):
        found += glob.glob(os.path.join(r, "Adobe", "Adobe After Effects*", "Support Files", "AfterFX.exe"))
    def ver(p):
        m = re.search(r"After Effects[^\\/]*?(\d{4}|\d+(?:\.\d+)?)", p)
        return float(m.group(1)) if m else 0.0
    return sorted(found, key=ver)[-1] if found else ""

# ── Houdini ──────────────────────────────────────────────────────────────────
_HOU_CODE = '''import hou
ITEMS = %s
made = []
for D in ITEMS:
    kind = D["kind"]
    n = hou.node("/obj").createNode({"camera": "cam", "light": "hlight"}.get(kind, "null"), D["name"])
    for p, v in D.get("set", {}).items():
        try:
            n.parm(p).set(v)
        except Exception:
            pass
    names = ["tx", "ty", "tz", "rx", "ry", "rz"] + D["extra"]
    anim = len(D["keys"]) > 1
    prev = None
    for k in D["keys"]:
        f, rows, ex = k[0], k[1], k[2:]
        m = hou.Matrix4([rows[0] + [0.0], rows[1] + [0.0], rows[2] + [0.0], rows[3] + [1.0]])
        r = list(m.extractRotates("srt", "xyz"))
        if prev:
            r = [a + 360.0 * round((b - a) / 360.0) for a, b in zip(r, prev)]
        prev = r
        for p, v in zip(names, list(m.extractTranslates("srt")) + r + ex):
            parm = n.parm(p)
            if parm is None:
                continue
            if anim:
                kf = hou.Keyframe()
                kf.setFrame(f)
                kf.setValue(v)
                parm.setKeyframe(kf)
            else:
                parm.set(v)
    n.moveToGoodPosition()
    made.append(n)
for i, n in enumerate(made):
    n.setSelected(True, clear_all_selected=(i == 0))
print("Copy: created " + ", ".join(n.path() for n in made))
'''

def export_houdini(items, width, height, m_per_unit, par=1.0):
    """One line of Python for Houdini's Python Shell (Windows › Python Shell, paste, Enter):
    camera → cam, light → hlight, anything else → null (with its scale). Meters, Y up."""
    data = []
    for it in items:
        kind, smp = it["kind"], it["samples"]
        d = {"kind": kind, "name": _safe_name(it["name"]), "set": {}, "extra": []}
        if kind == "camera":
            d["set"] = {"resx": int(width), "resy": int(height), "aspect": par, "aperture": round(it["film"], 6)}
            d["extra"] = ["focal"]
        elif kind == "light":
            lt = it.get("ltype", "point")
            d["set"] = {"light_type": {"directional": "distant"}.get(lt, "point"), "coneenable": 1 if lt == "spot" else 0}
            d["extra"] = ["light_colorr", "light_colorg", "light_colorb", "light_intensity"]
            if lt == "spot":
                d["extra"] += ["coneangle", "conedelta"]
        else:
            d["extra"] = ["sx", "sy", "sz"]
        keys = []
        for s in smp:
            rows = [list(_nuke_from_max(s[a])) for a in ("x", "y", "z")]      # Houdini axes = Nuke axes
            rows.append([c * m_per_unit for c in _nuke_from_max(s["pos"])])
            rows = [[round(c, 7) for c in r] for r in rows]
            if kind == "camera":
                ex = [round(_focal_from_hfov(s["hfov"], it["film"]), 6)]
            elif kind == "light":
                ex = [round(c, 5) for c in s["color"]] + [round(s["intensity"], 5)]
                if it.get("ltype") == "spot":
                    fo, ho = _cone(s)
                    ex += [round(fo, 4), round(fo - ho, 4)]
            elif kind == "card":
                w, h = it["size"]
                ex = [round(w * s["scale"][0] * m_per_unit, 6), round(h * s["scale"][1] * m_per_unit, 6), 1.0]
            else:
                ex = [round(c, 6) for c in s["scale"]]
            keys.append([s["frame"], rows] + ex)
        if _is_static([[v for r in k[1] for v in r] + k[2:] for k in keys]):
            keys = keys[:1]
        d["keys"] = keys
        data.append(d)
    code = _HOU_CODE % json.dumps(data, separators=(",", ":"))
    return "exec(%r)  # Studio Toolbar · Copy → Houdini" % code

def cam_to_houdini(samples, name, film, width, height, m_per_unit, par=1.0):
    return export_houdini([{"kind": "camera", "name": name, "film": film, "samples": samples}],
                          width, height, m_per_unit, par)

# ── 3ds Max (read back by Paste Cam) ─────────────────────────────────────────
def export_max(items, m_per_unit, header, root=None):
    """MAXScript that rebuilds the items in another Max (any units: written in meters):
    cameras as Free Cameras (FOV keys), everything else as Point helpers with its transform.
    root: name of a Point helper at 0,0,0 the items are parented to (Paste From › Nuke) — move / rotate /
    scale it to place the whole track without touching the camera keys."""
    def row(v):
        return "[" + ",".join(_num(c, 7) for c in v) + "]"

    def tm(s, scaled):
        sc = s.get("scale", (1.0, 1.0, 1.0)) if scaled else (1.0, 1.0, 1.0)
        ax = [tuple(c * sc[i] for c in s[a]) for i, a in enumerate(("x", "y", "z"))]
        p = tuple(c * m_per_unit for c in s["pos"])
        return f"matrix3 {row(ax[0])} {row(ax[1])} {row(ax[2])} ({row(p)} * k)"

    lines = [f"-- {header}", "-- positions in meters, Z up", "(", '  local k = units.decodeValue "1m"', "  local c"]
    if root:
        lines += [f'  local r = Point name:(uniqueName "{_safe_name(root)}_") size:(50 * k / 100.0) '
                  "box:false cross:false axistripod:true centermarker:true",
                  "  r.wirecolor = color 240 120 40", "  r.transform = matrix3 1"]
    for it in items:
        smp, cam = it["samples"], it["kind"] == "camera"
        nm = _safe_name(it["name"])
        if cam:
            lines += [f'  c = Freecamera name:(uniqueName "{nm}_") fovType:1', "  c.wirecolor = color 90 200 210"]
        else:
            lines += [f'  c = Point name:(uniqueName "{nm}_") size:(10 * k / 100.0) box:true cross:true',
                      "  c.wirecolor = color 230 180 60"]
        if root:
            lines.append("  c.parent = r")
        vals = [list(s["x"]) + list(s["y"]) + list(s["pos"]) + list(s.get("scale", (1, 1, 1))) + [s.get("hfov", 0)] for s in smp]
        if _is_static(vals):
            s = smp[0]
            lines.append(f"  c.transform = {tm(s, not cam)}")
            if cam:
                lines.append(f"  c.fov = {_num(s['hfov'])}")
        else:
            lines.append("  with animate on (")
            for s in smp:
                extra = f"; c.fov = {_num(s['hfov'])}" if cam else ""
                lines.append(f"    at time {s['frame']} (c.transform = {tm(s, not cam)}{extra})")
            lines.append("  )")
    lines += ["  c", ")", ""]
    return "\n".join(lines)

def cam_to_max(samples, name, film, m_per_unit, header):
    return export_max([{"kind": "camera", "name": name, "film": film, "samples": samples}], m_per_unit, header)


def _svg_copycam(base, accent):
    """Send To — a cube with an arrow going out (selection → Nuke / After Effects / Houdini / Max)."""
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <path d="M10,8 L17,11.8 V19.4 L10,23.2 L3,19.4 V11.8 Z" fill="none" stroke="{base}" stroke-width="1.4" stroke-linejoin="round"/>
  <path d="M3,11.8 L10,15.6 L17,11.8 M10,15.6 V23.2" fill="none" stroke="{base}" stroke-width="1.2" stroke-linejoin="round"/>
  <path d="M10,8 L17,11.8 L10,15.6 L3,11.8 Z" fill="{base}" opacity="0.18"/>
  <line x1="14.6" y1="8.4" x2="21.8" y2="1.2" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>
  <polyline points="16.2,1.2 21.8,1.2 21.8,6.8" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

def _svg_bakecam(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="1" y="4" width="14" height="11" rx="1.2" fill="none" stroke="{base}" stroke-width="1.4"/>
  <polyline points="15,7 23,4 23,15 15,12" fill="none" stroke="{base}" stroke-width="1.3"/>
  <circle cx="6" cy="9.5" r="2.5" fill="none" stroke="{base}" stroke-width="1.2"/>
  <circle cx="3"  cy="21" r="1.5" fill="{accent}"/>
  <circle cx="12" cy="21" r="1.5" fill="{accent}"/>
  <circle cx="21" cy="21" r="1.5" fill="{accent}"/>
  <path d="M3,21 C6,16.5 9,25 12,21 C15,16.5 18,25 21,21"
        fill="none" stroke="{base}" stroke-width="1.1" opacity="0.85"/>
</svg>"""

def _svg_lookdev(base, accent):
    """Lookdev Rig — chrome ball with a highlight + a small colour chart."""
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <circle cx="9" cy="9.5" r="8" fill="none" stroke="{base}" stroke-width="1.5"/>
  <path d="M4.3,7.2 A5.4,5.4 0 0 1 8.4,4.1" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>
  <circle cx="5.3" cy="10" r="1.1" fill="{accent}"/>
  <rect x="13.2" y="13.2" width="10.3" height="10.3" rx="0.8" fill="#3a3a3a" stroke="{base}" stroke-width="1.2"/>
  <rect x="14.9" y="14.9" width="3" height="3" fill="{accent}"/>
  <rect x="18.8" y="14.9" width="3" height="3" fill="#d4b44a"/>
  <rect x="14.9" y="18.8" width="3" height="3" fill="{base}" opacity="0.85"/>
  <rect x="18.8" y="18.8" width="3" height="3" fill="{base}" opacity="0.4"/>
</svg>"""

def _svg_library(base, accent):
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="1"  y="1"  width="10" height="10" rx="1" fill="none" stroke="{base}" stroke-width="1.2"/>
  <rect x="13" y="1"  width="10" height="10" rx="1" fill="none" stroke="{base}" stroke-width="1.2"/>
  <rect x="1"  y="13" width="10" height="10" rx="1" fill="none" stroke="{base}" stroke-width="1.2"/>
  <rect x="13" y="13" width="10" height="10" rx="1" fill="none" stroke="{base}" stroke-width="1.2"/>
  <rect x="2.5" y="2.5" width="7" height="7" rx="0.5" fill="{accent}" opacity="0.55"/>
  <rect x="14.5" y="2.5"  width="7" height="7" rx="0.5" fill="{base}" opacity="0.30"/>
  <rect x="2.5"  y="14.5" width="7" height="7" rx="0.5" fill="{base}" opacity="0.30"/>
  <rect x="14.5" y="14.5" width="7" height="7" rx="0.5" fill="{base}" opacity="0.30"/>
</svg>"""

def _svg_snap(base, accent):
    """Snapshot camera — body + lens + little flash."""
    return f"""<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
  <rect x="2" y="6" width="20" height="14" rx="2" fill="none" stroke="{base}" stroke-width="1.4"/>
  <path d="M8,6 L9.5,3 L14.5,3 L16,6" fill="none" stroke="{base}" stroke-width="1.3"/>
  <circle cx="12" cy="13" r="4" fill="none" stroke="{base}" stroke-width="1.3"/>
  <circle cx="12" cy="13" r="2" fill="{accent}" opacity="0.7"/>
  <circle cx="18.5" cy="9" r="1.2" fill="{accent}" opacity="0.9"/>
</svg>"""


# ── Mini icons (16×16 viewBox) for small buttons — replace the S/L/D/H letters ──
def _mi(body, c):
    return (f'<svg viewBox="0 0 16 16" xmlns="http://www.w3.org/2000/svg" fill="none" '
            f'stroke="{c}" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')

MINI_ICONS = {
    "save":   '<path d="M3 2.5h8l2.5 2.5v8.5h-10.5z"/><path d="M5.5 2.5v3.5h5v-3.5"/><rect x="5" y="9" width="6" height="4.5"/>',
    "list":   '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><circle cx="2.6" cy="4" r=".6"/><circle cx="2.6" cy="8" r=".6"/><circle cx="2.6" cy="12" r=".6"/>',
    "trash":  '<path d="M2.5 4.5h11M6 4.5v-2h4v2M4 4.5l.7 9h6.6l.7-9M6.7 7v4.5M9.3 7v4.5"/>',
    "lock":   '<rect x="3.5" y="7" width="9" height="6.5" rx="1"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/>',
    "unlock": '<rect x="3.5" y="7" width="9" height="6.5" rx="1"/><path d="M5.5 7V5a2.5 2.5 0 0 1 4.8-1"/>',
    "x2":     '<path d="M2.5 5l4 6M6.5 5l-4 6"/><path d="M9 6.2c.3-1 1.1-1.5 2-1.5 1.2 0 2 .8 2 1.8 0 1.6-2.5 2.6-4 4.5h4.2"/>',
    "half":   '<path d="M3 4.5v4M2 5.5l1-1"/><path d="M12 3L4 13"/><path d="M9.2 9.6c.2-.7.8-1.1 1.6-1.1.9 0 1.5.6 1.5 1.3 0 1.2-1.9 1.9-3.1 3.2h3.3"/>',
    "gear":   '<circle cx="8" cy="8" r="2"/><path d="M6.9 1.8h2.2l.4 1.8 1.2.7 1.8-.6 1.1 1.9-1.4 1.2v1.4l1.4 1.2-1.1 1.9-1.8-.6-1.2.7-.4 1.8H6.9l-.4-1.8-1.2-.7-1.8.6-1.1-1.9 1.4-1.2V7.3L1.4 6.1l1.1-1.9 1.8.6 1.2-.7z"/>',
    "folder": '<path d="M1.8 4.2v8.3h12.4V5.5H7.6L6.2 3.5H2.5z"/>',
    "plus":   '<path d="M8 3v10M3 8h10"/>',
    "chevron":'<path d="M4.5 6.5L8 10l3.5-3.5"/>',
}

def _mini_icon(name, color=None, color_hover=None, size=16):
    """Crisp (2x) QIcon for small buttons; Normal / Active(hover) / On(checked) states."""
    icon = QtGui.QIcon()
    for mode, col in ((QtGui.QIcon.Normal, color or IC_BASE),
                      (QtGui.QIcon.Active, color_hover or IC_HOVER),
                      (QtGui.QIcon.Disabled, "#5a5a5a")):
        pm = _svg_to_pixmap(_mi(MINI_ICONS[name], col), size * 2)
        pm.setDevicePixelRatio(2.0)
        icon.addPixmap(pm, mode, QtGui.QIcon.Off)
    return icon

def _mini_btn(icon, tooltip, obj="mini_btn", checkable=False):
    b = QtWidgets.QToolButton()
    b.setObjectName(obj)
    b.setIcon(icon if isinstance(icon, QtGui.QIcon) else _mini_icon(icon))
    b.setIconSize(QtCore.QSize(16, 16))
    b.setFixedSize(24, H)
    b.setToolTip(tooltip)
    b.setCheckable(checkable)
    b.setAutoRaise(False)
    b.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
    return b

def _svg_to_pixmap(svg_str, size=ICON_SZ):
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(svg_str.encode()))
    pix = QtGui.QPixmap(size, size)
    pix.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pix)
    renderer.render(painter)
    painter.end()
    return pix


def _svg_pixmap_hidpi(svg_str, size=ICON_SZ, ratio=2.0):
    """Icon rendered at 2× and drawn at `size` — sharp on 4K / scaled screens."""
    pix = _svg_to_pixmap(svg_str, int(size * ratio))
    pix.setDevicePixelRatio(ratio)
    return pix

def _svg_to_pixmap_rect(svg_str, w, h):
    """Render an SVG to a QPixmap of arbitrary size."""
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(svg_str.encode()))
    pix = QtGui.QPixmap(w, h)
    pix.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pix)
    renderer.render(painter)
    painter.end()
    return pix


def _svg_x2(color):
    """×2 icon — multiplication sign + a large, clear number 2."""
    return f"""<svg viewBox="0 0 34 22" xmlns="http://www.w3.org/2000/svg">
  <line x1="3" y1="5"  x2="10" y2="14" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>
  <line x1="10" y1="5" x2="3"  y2="14" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>
  <path d="M17,6 L24,6 Q27,6 27,9 Q27,12 22,14 L17,17 L27,17"
        fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def _svg_div2(color):
    """/2 icon — slash + number 2."""
    return f"""<svg viewBox="0 0 34 22" xmlns="http://www.w3.org/2000/svg">
  <line x1="10" y1="17" x2="17" y2="5" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>
  <path d="M21,6 L28,6 Q31,6 31,9 Q31,12 26,14 L21,17 L31,17"
        fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


class SvgLabelButton(QtWidgets.QPushButton):
    """Small button with a rectangular (non-square) SVG icon, for X2 / /2."""
    def __init__(self, svg_fn, w, h, tooltip="", parent=None):
        super().__init__(parent)
        self._svg_fn  = svg_fn
        self._hovered = False
        self.setFixedSize(w, h)
        self.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self.setToolTip(tooltip)
        self.setFlat(True)
        self._pix_normal = _svg_to_pixmap_rect(svg_fn(IC_BASE),  w, h)
        self._pix_hover  = _svg_to_pixmap_rect(svg_fn(IC_HOVER), w, h)

    def enterEvent(self, e): self._hovered = True;  self.update(); super().enterEvent(e)
    def leaveEvent(self, e): self._hovered = False; self.update(); super().leaveEvent(e)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        bg = MX_BG_BTN_HO if self._hovered else "#484848"
        p.fillRect(self.rect(), QtGui.QColor(bg))
        if self._hovered:
            pen = QtGui.QPen(QtGui.QColor(MX_BORDER)); pen.setWidth(1)
            p.setPen(pen)
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        pix = self._pix_hover if self._hovered else self._pix_normal
        p.drawPixmap(0, 0, pix)
        p.end()


# ── IconToolButton — square, icon only, no text overlay ───────────────────────
# ══════════════════════════════════════════════════════════════════════════════
#  Menus with icons — TOOLS ▾, Send To, Paste From, right-click
# ══════════════════════════════════════════════════════════════════════════════
MENU_QSS = f"""
QMenu {{
    background-color: #2b2b2b; color: {MX_TEXT};
    border: 1px solid #575757; padding: 4px 0;
    font-family: "Tahoma","Segoe UI",sans-serif; font-size: 9pt;
}}
QMenu::item {{ padding: 5px 28px 5px 8px; margin: 0 4px; border-radius: 2px; }}
QMenu::item:selected {{ background-color: {MX_SEL_BG}; color: #ffffff; }}
QMenu::item:disabled {{ color: #6c6c6c; }}
QMenu::icon {{ padding-left: 6px; }}
QMenu::separator {{ height: 1px; background: #444444; margin: 4px 10px; }}
QMenu::indicator {{ width: 12px; height: 12px; padding-left: 6px; }}
QMenu QLabel {{ background: transparent; }}
"""

# 16 px glyphs for menu items: fn(base, accent) → svg (viewBox 16)
def _g(body):
    return lambda b, a: f'<svg viewBox="0 0 16 16" xmlns="http://www.w3.org/2000/svg">{body.format(b=b, a=a)}</svg>'

G_OVERSCAN = _g('<rect x="1" y="1" width="14" height="14" fill="none" stroke="{a}" stroke-width="1" stroke-dasharray="2 1.5"/>'
                '<rect x="4" y="4.5" width="8" height="7" fill="none" stroke="{b}" stroke-width="1.4"/>')
G_TEXTURES = _g('<rect x="2" y="2" width="12" height="12" fill="none" stroke="{b}" stroke-width="1.2"/>'
                '<rect x="2" y="2" width="6" height="6" fill="{a}" opacity="0.8"/><rect x="8" y="8" width="6" height="6" fill="{a}" opacity="0.8"/>')
G_BAKECAM = _g('<rect x="1" y="3" width="9" height="7" rx="1" fill="none" stroke="{b}" stroke-width="1.3"/>'
               '<polyline points="10,5 15,3 15,10 10,8" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
               '<circle cx="2.5" cy="14" r="1.2" fill="{a}"/><circle cx="8" cy="14" r="1.2" fill="{a}"/><circle cx="13.5" cy="14" r="1.2" fill="{a}"/>')
G_SCRIPT = _g('<path d="M3,1.5 H10 L13,4.5 V14.5 H3 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
              '<path d="M10,1.5 V4.5 H13" fill="none" stroke="{b}" stroke-width="1.1"/>'
              '<line x1="5" y1="7.5" x2="11" y2="7.5" stroke="{a}" stroke-width="1.2"/><line x1="5" y1="10" x2="11" y2="10" stroke="{a}" stroke-width="1.2"/>'
              '<line x1="5" y1="12.5" x2="9" y2="12.5" stroke="{a}" stroke-width="1.2"/>')
G_FOLDER = _g('<path d="M1.5,3.5 H6 L7.5,5 H14.5 V13.5 H1.5 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
              '<line x1="1.5" y1="7" x2="14.5" y2="7" stroke="{a}" stroke-width="1.1"/>')
G_GEAR = _g('<circle cx="8" cy="8" r="2.3" fill="none" stroke="{a}" stroke-width="1.3"/>'
            '<path d="M8,1.5 V3.5 M8,12.5 V14.5 M1.5,8 H3.5 M12.5,8 H14.5 M3.4,3.4 L4.8,4.8 M11.2,11.2 L12.6,12.6 M3.4,12.6 L4.8,11.2 M11.2,4.8 L12.6,3.4" '
            'stroke="{b}" stroke-width="1.4" stroke-linecap="round"/><circle cx="8" cy="8" r="4.6" fill="none" stroke="{b}" stroke-width="1.2"/>')
# apps (generic glyphs, not their logos)
G_NODES = _g('<line x1="4" y1="4" x2="8" y2="12" stroke="{b}" stroke-width="1.2"/><line x1="12" y1="4" x2="8" y2="12" stroke="{b}" stroke-width="1.2"/>'
             '<rect x="1.5" y="1.5" width="5" height="4" rx="1" fill="#2b2b2b" stroke="{b}" stroke-width="1.2"/>'
             '<rect x="9.5" y="1.5" width="5" height="4" rx="1" fill="#2b2b2b" stroke="{b}" stroke-width="1.2"/>'
             '<rect x="5.5" y="10.5" width="5" height="4" rx="1" fill="{a}"/>')
G_LAYERS = _g('<path d="M8,1.5 L14.5,4.8 L8,8.1 L1.5,4.8 Z" fill="{a}" opacity="0.85"/>'
              '<path d="M1.5,8 L8,11.3 L14.5,8" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
              '<path d="M1.5,11 L8,14.3 L14.5,11" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>')
G_PROC = _g('<path d="M8,1.5 L13.6,4.75 V11.25 L8,14.5 L2.4,11.25 V4.75 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
            '<circle cx="8" cy="5" r="1.4" fill="{a}"/><circle cx="5.2" cy="10" r="1.4" fill="{a}"/><circle cx="10.8" cy="10" r="1.4" fill="{a}"/>'
            '<path d="M8,5 L5.2,10 L10.8,10 Z" fill="none" stroke="{a}" stroke-width="0.9"/>')
G_CUBE = _g('<path d="M8,1.5 L14,4.8 V11.2 L8,14.5 L2,11.2 V4.8 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
            '<path d="M2,4.8 L8,8.1 L14,4.8 M8,8.1 V14.5" fill="none" stroke="{b}" stroke-width="1.1"/>'
            '<path d="M8,1.5 L14,4.8 L8,8.1 L2,4.8 Z" fill="{a}" opacity="0.7"/>')
# what is copied
G_CAMERA = _g('<rect x="1" y="4" width="10" height="8" rx="1.2" fill="none" stroke="{b}" stroke-width="1.3"/>'
              '<polyline points="11,6.5 15,4.5 15,11.5 11,9.5" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
              '<circle cx="6" cy="8" r="1.7" fill="{a}"/>')
G_LIGHT = _g('<path d="M8,1.5 A4.3,4.3 0 0 1 10.6,9.3 V11 H5.4 V9.3 A4.3,4.3 0 0 1 8,1.5 Z" fill="{a}" opacity="0.9"/>'
             '<line x1="5.6" y1="12.7" x2="10.4" y2="12.7" stroke="{b}" stroke-width="1.2"/><line x1="6.5" y1="14.5" x2="9.5" y2="14.5" stroke="{b}" stroke-width="1.2"/>')
G_CARD = _g('<path d="M3,3.5 L13.5,2 L13,12.5 L2.5,14 Z" fill="{a}" opacity="0.35" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>')
G_NULL = _g('<line x1="8" y1="8" x2="8" y2="1.8" stroke="{b}" stroke-width="1.3"/><line x1="8" y1="8" x2="14" y2="11" stroke="{b}" stroke-width="1.3"/>'
            '<line x1="8" y1="8" x2="2" y2="11" stroke="{b}" stroke-width="1.3"/><circle cx="8" cy="8" r="1.8" fill="{a}"/>')
G_RANGE = _g('<line x1="1.5" y1="8" x2="14.5" y2="8" stroke="{b}" stroke-width="1.2"/>'
             '<rect x="3.5" y="5" width="9" height="6" rx="1" fill="{a}" opacity="0.8"/>'
             '<line x1="1.5" y1="4" x2="1.5" y2="12" stroke="{b}" stroke-width="1.2"/><line x1="14.5" y1="4" x2="14.5" y2="12" stroke="{b}" stroke-width="1.2"/>')
G_FRAME = _g('<line x1="1.5" y1="8" x2="14.5" y2="8" stroke="{b}" stroke-width="1.2"/>'
             '<path d="M8,3 L11,6 L8,13 L5,6 Z" fill="{a}"/>')
G_PASTE = _g('<rect x="2.5" y="3" width="11" height="12" rx="1.2" fill="none" stroke="{b}" stroke-width="1.2"/>'
             '<rect x="5.5" y="1.5" width="5" height="3" rx="0.8" fill="#2b2b2b" stroke="{b}" stroke-width="1.1"/>'
             '<line x1="8" y1="6.5" x2="8" y2="12" stroke="{a}" stroke-width="1.5" stroke-linecap="round"/>'
             '<polyline points="5.6,9.8 8,12.2 10.4,9.8" fill="none" stroke="{a}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
G_PIN = _g('<circle cx="8" cy="6" r="3.8" fill="none" stroke="{b}" stroke-width="1.3"/><circle cx="8" cy="6" r="1.4" fill="{a}"/>'
           '<line x1="8" y1="9.8" x2="8" y2="15" stroke="{b}" stroke-width="1.3" stroke-linecap="round"/>')
G_PLATE = _g('<rect x="1.5" y="3" width="13" height="10" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
             '<path d="M2,12.5 L6,7.5 L9,10.5 L11,8.5 L14,12.5 Z" fill="{a}" opacity="0.8"/><circle cx="11" cy="5.8" r="1.2" fill="{b}"/>')

G_RES = _g('<rect x="1.5" y="3.5" width="13" height="9" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
           '<path d="M1.5,6 V3.5 H4.5 M11.5,3.5 H14.5 V6 M14.5,10 V12.5 H11.5 M4.5,12.5 H1.5 V10" fill="none" stroke="{a}" stroke-width="1.4"/>')
G_SENSOR = _g('<rect x="2" y="3.5" width="12" height="9" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
              '<rect x="4.5" y="5.5" width="7" height="5" fill="{a}" opacity="0.75"/>')
G_FPS = _g('<rect x="2.5" y="1.5" width="11" height="13" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
           '<line x1="5" y1="1.5" x2="5" y2="14.5" stroke="{b}" stroke-width="0.9"/><line x1="11" y1="1.5" x2="11" y2="14.5" stroke="{b}" stroke-width="0.9"/>'
           '<rect x="6.2" y="5" width="3.6" height="6" fill="{a}"/>')
G_SAVE = _g('<path d="M2,2 H11.5 L14,4.5 V14 H2 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
            '<rect x="4.5" y="2" width="6" height="3.6" fill="none" stroke="{b}" stroke-width="1"/>'
            '<rect x="4.5" y="8.5" width="7" height="5.5" fill="{a}" opacity="0.8"/>')
G_HISTORY = _g('<circle cx="8.5" cy="8.5" r="6" fill="none" stroke="{b}" stroke-width="1.2"/>'
               '<polyline points="8.5,5 8.5,8.5 11,10" fill="none" stroke="{a}" stroke-width="1.4" stroke-linecap="round"/>')
G_PALETTE = _g('<path d="M8,1.8 A6.2,6.2 0 1 0 8,14.2 C9.4,14.2 9.4,12.4 8.6,11.6 C7.8,10.6 8.6,9.4 10,9.4 H11.8 A2.4,2.4 0 0 0 14.2,7 A6.2,5.4 0 0 0 8,1.8 Z" '
               'fill="none" stroke="{b}" stroke-width="1.2"/><circle cx="5" cy="7" r="1.1" fill="{a}"/><circle cx="7.6" cy="4.6" r="1.1" fill="{a}"/><circle cx="10.8" cy="5.4" r="1.1" fill="{a}"/>')
G_PLUS = _g('<line x1="8" y1="3" x2="8" y2="13" stroke="{a}" stroke-width="1.6" stroke-linecap="round"/>'
            '<line x1="3" y1="8" x2="13" y2="8" stroke="{a}" stroke-width="1.6" stroke-linecap="round"/>')
G_TRASH = _g('<path d="M3.5,4.5 H12.5 L11.6,14 H4.4 Z" fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
             '<line x1="2" y1="4.5" x2="14" y2="4.5" stroke="{b}" stroke-width="1.2"/><path d="M6,4.5 V2.5 H10 V4.5" fill="none" stroke="{b}" stroke-width="1.1"/>'
             '<line x1="6.6" y1="7" x2="6.8" y2="12" stroke="{a}" stroke-width="1.1"/><line x1="9.4" y1="7" x2="9.2" y2="12" stroke="{a}" stroke-width="1.1"/>')
G_UNDO = _g('<path d="M4.5,6.5 H10 A3.5,3.5 0 0 1 10,13.5 H6" fill="none" stroke="{b}" stroke-width="1.3" stroke-linecap="round"/>'
            '<polyline points="7,3.5 4,6.5 7,9.5" fill="none" stroke="{a}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')
G_IMAGEPLANE = _g('<rect x="4.5" y="3" width="10" height="8" rx="0.8" fill="none" stroke="{b}" stroke-width="1.2"/>'
                  '<path d="M5,10.6 L8,7 L10.2,9.2 L11.6,8 L14,10.6 Z" fill="{a}" opacity="0.85"/>'
                  '<rect x="1" y="9" width="4.5" height="3.6" rx="0.6" fill="none" stroke="{b}" stroke-width="1.1"/><line x1="5.5" y1="10.8" x2="4.5" y2="9.8" stroke="{b}" stroke-width="0.9"/>')
G_SLIDERS = _g('<line x1="2" y1="4.5" x2="14" y2="4.5" stroke="{b}" stroke-width="1.2"/><line x1="2" y1="11.5" x2="14" y2="11.5" stroke="{b}" stroke-width="1.2"/>'
               '<circle cx="5.5" cy="4.5" r="1.9" fill="{a}"/><circle cx="10.5" cy="11.5" r="1.9" fill="{a}"/>')

G_TASKS = _g('<rect x="2" y="2.5" width="3" height="3" rx="0.6" fill="{a}"/><rect x="2" y="7" width="3" height="3" rx="0.6" fill="{a}"/>'
             '<rect x="2" y="11.5" width="3" height="3" rx="0.6" fill="{a}"/><line x1="7" y1="4" x2="14" y2="4" stroke="{b}" stroke-width="1.3"/>'
             '<line x1="7" y1="8.5" x2="14" y2="8.5" stroke="{b}" stroke-width="1.3"/><line x1="7" y1="13" x2="12" y2="13" stroke="{b}" stroke-width="1.3"/>')
G_TREE = _g('<rect x="1.5" y="1.5" width="5" height="4" rx="0.8" fill="{a}"/><rect x="9.5" y="6" width="5" height="4" rx="0.8" fill="none" stroke="{b}" stroke-width="1.1"/>'
            '<rect x="9.5" y="11" width="5" height="4" rx="0.8" fill="none" stroke="{b}" stroke-width="1.1"/>'
            '<path d="M4,5.5 V13 H9.5 M4,8 H9.5" fill="none" stroke="{b}" stroke-width="1.1"/>')
G_OUTPUT = _g('<rect x="1.5" y="2.5" width="13" height="9" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
              '<circle cx="8" cy="7" r="2.3" fill="{a}"/><line x1="5" y1="14" x2="11" y2="14" stroke="{b}" stroke-width="1.3"/>')
G_INFO = _g('<circle cx="8" cy="8" r="6.3" fill="none" stroke="{b}" stroke-width="1.2"/>'
            '<line x1="8" y1="7" x2="8" y2="11.5" stroke="{a}" stroke-width="1.6" stroke-linecap="round"/><circle cx="8" cy="4.6" r="1" fill="{a}"/>')

G_GROW = _g('<rect x="1.5" y="1.5" width="13" height="13" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
            '<rect x="3.5" y="8.5" width="4" height="4" fill="{a}" opacity="0.6"/>'
            '<polyline points="8.5,4 12,4 12,7.5" fill="none" stroke="{a}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
            '<line x1="12" y1="4" x2="8" y2="8" stroke="{a}" stroke-width="1.4" stroke-linecap="round"/>')
G_SHRINK = _g('<rect x="1.5" y="1.5" width="13" height="13" rx="1" fill="none" stroke="{b}" stroke-width="1.2" stroke-dasharray="2 1.6"/>'
              '<rect x="3.5" y="8.5" width="4" height="4" fill="{a}"/>'
              '<polyline points="7,9 7,9 " fill="none"/><polyline points="12,4 8.6,7.4" fill="none" stroke="{a}" stroke-width="1.4" stroke-linecap="round"/>'
              '<polyline points="8.5,4.6 8.5,7.5 11.4,7.5" fill="none" stroke="{a}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')

G_ATTACH = _g('<rect x="1.5" y="5" width="6" height="6" rx="1" fill="none" stroke="{b}" stroke-width="1.2"/>'
              '<circle cx="12" cy="8" r="3" fill="none" stroke="{b}" stroke-width="1.2"/>'
              '<path d="M7.5,8 H9" stroke="{a}" stroke-width="1.4"/>'
              '<rect x="4" y="12.5" width="8" height="2" rx="1" fill="{a}"/>')

G_DRIVING = _g('<path d="M2,10 L3.6,6.4 C3.9,5.7 4.5,5.3 5.3,5.3 H10.7 C11.5,5.3 12.1,5.7 12.4,6.4 L14,10 V12.3 H2 Z" '
               'fill="none" stroke="{b}" stroke-width="1.2" stroke-linejoin="round"/>'
               '<circle cx="5" cy="12.3" r="1.7" fill="#2b2b2b" stroke="{a}" stroke-width="1.3"/>'
               '<circle cx="11" cy="12.3" r="1.7" fill="#2b2b2b" stroke="{a}" stroke-width="1.3"/>')

KIND_GLYPH = {"camera": G_CAMERA, "light": G_LIGHT, "card": G_CARD, "null": G_NULL}

def menu_icon(glyph, base=IC_BASE, accent=IC_ACCENT, size=16):
    """QIcon from a glyph, crisp on high-DPI, white when the item is highlighted."""
    def pix(b):
        p = _svg_to_pixmap(glyph(b, accent), size * 2)
        p.setDevicePixelRatio(2.0)
        return p
    icon = QtGui.QIcon()
    icon.addPixmap(pix(base), QtGui.QIcon.Normal)
    icon.addPixmap(pix("#ffffff"), QtGui.QIcon.Active)
    icon.addPixmap(pix("#666666"), QtGui.QIcon.Disabled)
    return icon

def styled_menu(parent):
    m = QtWidgets.QMenu(parent)
    m.setStyleSheet(MENU_QSS)
    m.setToolTipsVisible(True)
    m.setSeparatorsCollapsible(False)
    return m

def menu_section(menu, title, accent=IC_ACCENT, first=False):
    """Small coloured caption that groups the items below it."""
    lab = QtWidgets.QLabel(title.upper())
    lab.setStyleSheet(f"color: {accent}; font-size: 7pt; font-weight: bold; letter-spacing: 1px;"
                      f"padding: {2 if first else 6}px 14px 2px 14px;")
    act = QtWidgets.QWidgetAction(menu)
    act.setDefaultWidget(lab)
    act.setEnabled(False)
    menu.addAction(act)
    return act

def menu_item(menu, text, glyph=None, accent=IC_ACCENT, tip="", slot=None, hint="", enabled=True, bold=False):
    """Item with a glyph, an optional right-aligned hint (after a tab) and a tooltip."""
    act = menu.addAction(f"{text}\t{hint}" if hint else text)
    if glyph:
        act.setIcon(menu_icon(glyph, accent=accent))
    if tip:
        act.setToolTip(tip)
    if slot:
        act.triggered.connect(lambda checked=False: slot())
    act.setEnabled(enabled)
    if bold:
        f = act.font(); f.setBold(True); act.setFont(f)
    return act

class _PixmapDot(QtWidgets.QWidget):
    """A pixmap painted as is (a QLabel inside a disabled menu row would grey it out)."""
    def __init__(self, pix):
        super().__init__()
        self._pix = pix
        self.setFixedSize(14, 14)

    def paintEvent(self, e):
        QtGui.QPainter(self).drawPixmap(0, 0, self._pix)

def menu_choice(menu, text, glyph, hint="", current=False, slot=None, tip="", accent=IC_ACCENT):
    """An option of a list (preset, fps…): the current one is bold, lit and ✓-marked."""
    return menu_item(menu, text, glyph, accent=accent if current else "#6a6a6a",
                     hint=(f"{hint}   ✓" if hint else "✓") if current else hint,
                     bold=current, slot=slot, tip=tip)

def swatch_icon(hex_c, size=16):
    p = QtGui.QPixmap(size * 2, size * 2); p.setDevicePixelRatio(2.0); p.fill(QtCore.Qt.transparent)
    qp = QtGui.QPainter(p); qp.setRenderHint(QtGui.QPainter.Antialiasing)
    qp.setPen(QtGui.QPen(QtGui.QColor("#777777"), 1)); qp.setBrush(QtGui.QColor(hex_c))
    qp.drawRoundedRect(QtCore.QRectF(2.5, 2.5, size - 5, size - 5), 3, 3); qp.end()
    return QtGui.QIcon(p)

def dot_icon(hex_c, size=16):
    p = QtGui.QPixmap(size * 2, size * 2); p.setDevicePixelRatio(2.0); p.fill(QtCore.Qt.transparent)
    qp = QtGui.QPainter(p); qp.setRenderHint(QtGui.QPainter.Antialiasing)
    qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(hex_c))
    qp.drawEllipse(QtCore.QRectF(size / 2 - 3.5, size / 2 - 3.5, 7, 7)); qp.end()
    return QtGui.QIcon(p)

def _decorate_combo(cb, glyph, accent=IC_ACCENT):
    """Pipeline combo with the menus' look: icon on every entry, list styled like the menus."""
    icon = menu_icon(glyph, accent=accent)
    cb.setIconSize(QtCore.QSize(14, 14))
    view = QtWidgets.QListView()
    def tag(parent, a, b):
        for i in range(a, b + 1):
            cb.setItemIcon(i, icon)
        # the open list is never narrower than its longest entry (nothing cropped)
        view.setMinimumWidth(view.sizeHintForColumn(0) + 48)
    cb.model().rowsInserted.connect(tag)
    view.setStyleSheet(f"""
        QListView {{ background-color: #2b2b2b; color: {MX_TEXT}; border: 1px solid #575757;
                     padding: 4px 0; outline: none; font-size: {FONT_MAIN}; }}
        QListView::item {{ min-height: 22px; padding: 0 10px 0 6px; margin: 0 4px; border-radius: 2px; }}
        QListView::item:selected, QListView::item:hover {{ background-color: {MX_SEL_BG}; color: #ffffff; }}
    """)
    cb.setView(view)

def menu_banner(menu, title, chips=(), note="", accent=IC_ACCENT):
    """Header: a title and a row of [icon count] chips or a dim note."""
    w = QtWidgets.QWidget()
    v = QtWidgets.QVBoxLayout(w)
    v.setContentsMargins(14, 4, 14, 6)
    v.setSpacing(4)
    t = QtWidgets.QLabel(title)
    t.setStyleSheet(f"color: #f0f0f0; font-size: 9pt; font-weight: bold;")
    v.addWidget(t)
    if chips:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(10)
        for glyph, text in chips:
            row.addWidget(_PixmapDot(menu_icon(glyph, accent=accent).pixmap(14, 14)))
            lab = QtWidgets.QLabel(text)
            lab.setStyleSheet(f"color: {MX_TEXT}; font-size: 8pt;")
            row.addWidget(lab)
            row.addSpacing(4)
        row.addStretch(1)
        v.addLayout(row)
    if note:
        n = QtWidgets.QLabel(note)
        n.setWordWrap(True)
        n.setMaximumWidth(330)
        n.setStyleSheet(f"color: {MX_TEXT_DIM}; font-size: 8pt;")
        v.addWidget(n)
    act = QtWidgets.QWidgetAction(menu)
    act.setDefaultWidget(w)
    act.setEnabled(False)
    menu.addAction(act)
    return act


class IconToolButton(QtWidgets.QPushButton):
    def __init__(self, svg_fn, bg=MX_BG, bg_hover=MX_BG_BTN_HO,
                 base_color=IC_BASE, accent_color=IC_ACCENT, parent=None):
        super().__init__(parent)
        self._svg_fn       = svg_fn
        self._bg           = bg
        self._bg_hover     = bg_hover
        self._hovered      = False

        self.setFixedSize(TOOL_SZ, TOOL_SZ)
        self.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        # No setFlat — we use our own paintEvent
        self.setFlat(True)

        self._pix_normal = _svg_pixmap_hidpi(svg_fn(base_color, accent_color))
        self._pix_hover  = _svg_pixmap_hidpi(svg_fn(IC_HOVER,   accent_color))

    def enterEvent(self, e): self._hovered = True;  self.update(); super().enterEvent(e)
    def leaveEvent(self, e): self._hovered = False; self.update(); super().leaveEvent(e)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(self._bg))
        if self._hovered:
            p.setPen(QtGui.QPen(QtGui.QColor(MX_BORDER), 1))
            p.setBrush(QtGui.QColor(self._bg_hover))
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        pix = self._pix_hover if self._hovered else self._pix_normal
        ix  = (TOOL_SZ - ICON_SZ) // 2
        iy  = (TOOL_SZ - ICON_SZ) // 2
        p.drawPixmap(ix, iy, pix)
        p.end()



# ── Viewport BG Color presets ─────────────────────────────────────────────────
VP_COLOR_PRESETS_DEFAULT = [
    {"name": "Original",      "hex": "#383838"},
    {"name": "Default Gray",  "hex": "#484848"},
    {"name": "Dark Studio",   "hex": "#1e1e20"},
    {"name": "Deep Black",    "hex": "#0a0a0a"},
    {"name": "Soft Charcoal", "hex": "#32343a"},
    {"name": "Pure White",    "hex": "#f5f5f5"},
    {"name": "Blue Slate",    "hex": "#192840"},
    {"name": "Cinema Black",  "hex": "#050505"},
]
VP_COLOR_CFG_KEY = "vp_color_presets"

def _get_vp_color_presets():
    """Read presets from pipeline_config.ini, or return the defaults."""
    cfg = load_pipeline_cfg()
    raw = cfg.get(VP_COLOR_CFG_KEY)
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    return list(VP_COLOR_PRESETS_DEFAULT)

def _save_vp_color_presets(presets):
    """Save presets to pipeline_config.ini."""
    cfg = load_pipeline_cfg()
    cfg[VP_COLOR_CFG_KEY] = json.dumps(presets)
    save_pipeline_cfg(cfg)

def _hex_to_maxpoint3(hex_color):
    """Convert #rrggbb to a normalized (0-1) Point3 for SetUIColor."""
    h = hex_color.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return r, g, b

def _get_current_vp_hex():
    """Read the current viewport color from Max and return #rrggbb.
    Solid: index 41. Gradient: bottom (the most visually representative color)."""
    try:
        is_solid = rt.viewport.IsSolidBackgroundColorMode()
        if is_solid:
            p3 = rt.GetUIColor(41)
        else:
            p3 = rt.colorMan.getColor(rt.Name("ViewportGradientBackgroundBottom"))
        r = int(p3.x * 255)
        g = int(p3.y * 255)
        b = int(p3.z * 255)
        return "#{:02x}{:02x}{:02x}".format(r, g, b)
    except Exception:
        return "#383838"

def _is_solid_mode():
    """True if the active viewport is in solid mode."""
    try:
        return bool(rt.viewport.IsSolidBackgroundColorMode())
    except Exception:
        return True

def _restore_vp_originals(orig_hex, orig_grad_top, orig_grad_bot):
    """Restore exactly the colors that were set before the manager was opened."""
    try:
        r, g, b = _hex_to_maxpoint3(orig_hex)
        rt.execute(f"SetUIColor 41 (point3 {r:.6f} {g:.6f} {b:.6f})")
        ht = orig_grad_top.lstrip("#")
        hb = orig_grad_bot.lstrip("#")
        r1,g1,b1 = int(ht[0:2],16)/255, int(ht[2:4],16)/255, int(ht[4:6],16)/255
        r2,g2,b2 = int(hb[0:2],16)/255, int(hb[2:4],16)/255, int(hb[4:6],16)/255
        rt.execute(f"colorMan.setColor #ViewportGradientBackgroundTop (point3 {r1:.6f} {g1:.6f} {b1:.6f})")
        rt.execute(f"colorMan.setColor #ViewportGradientBackgroundBottom (point3 {r2:.6f} {g2:.6f} {b2:.6f})")
        rt.execute("colorMan.repaintUI #repaintAll")
        rt.execute("max views redraw")
    except Exception as e:
        print(f"[STM Restore] {e}")

def _apply_vp_color(hex_color):
    """Apply a color to the viewport background via MAXScript.
    Keeps the original 3ds Max proportions:
      solid = chosen color
      bottom = color + 21/255  (lighter, like 77 vs 56)
      top    = color - 30/255  (darker, like 26 vs 56)
    """
    try:
        r, g, b = _hex_to_maxpoint3(hex_color)
        OFFSET_BOT =  21 / 255.0   # +21 levels like the Max default
        OFFSET_TOP = -30 / 255.0   # -30 levels like the Max default
        rb = min(1.0, max(0.0, r + OFFSET_BOT))
        gb = min(1.0, max(0.0, g + OFFSET_BOT))
        bb = min(1.0, max(0.0, b + OFFSET_BOT))
        rt_ = min(1.0, max(0.0, r + OFFSET_TOP))
        gt_ = min(1.0, max(0.0, g + OFFSET_TOP))
        bt_ = min(1.0, max(0.0, b + OFFSET_TOP))
        rt.execute(f"SetUIColor 41 (point3 {r:.6f} {g:.6f} {b:.6f})")
        rt.execute(f"colorMan.setColor #ViewportGradientBackgroundTop (point3 {rt_:.6f} {gt_:.6f} {bt_:.6f})")
        rt.execute(f"colorMan.setColor #ViewportGradientBackgroundBottom (point3 {rb:.6f} {gb:.6f} {bb:.6f})")
        rt.execute("colorMan.repaintUI #repaintAll")
        rt.execute("max views redraw")
    except Exception as e:
        print(f"[STM VP Color] {e}")


class ViewportColorButton(QtWidgets.QPushButton):
    """
    Square TOOL_SZ x TOOL_SZ button showing the current viewport color.
    Clicking opens a menu with presets + custom option + add/delete.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        # "Original" is always the known 3ds Max default
        # solid=56,56,56 | gradient top=26,26,26 | gradient bottom=77,77,77
        self._orig_hex      = "#383838"   # 56,56,56
        self._orig_grad_top = "#1a1a1a"   # 26,26,26
        self._orig_grad_bot = "#4d4d4d"   # 77,77,77
        # Start with the original color — updated to the real color after 300ms
        self._cur_hex       = self._orig_hex
        self._hovered   = False

        self.setFixedSize(TOOL_SZ, TOOL_SZ)
        self.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self.setToolTip("Viewport Background Color\nClick to change — resets on 3ds Max restart")
        self.setFlat(True)
        self.clicked.connect(self._show_menu)

    def set_color(self, hex_color):
        self._cur_hex = hex_color
        self.update()

    def enterEvent(self, e): self._hovered = True;  self.update(); super().enterEvent(e)
    def leaveEvent(self, e): self._hovered = False; self.update(); super().leaveEvent(e)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)

        # button background: current viewport color
        col = QtGui.QColor(self._cur_hex)
        p.fillRect(self.rect(), QtGui.QColor(MX_BG))
        # rounded swatch, border brighter on hover
        p.setPen(QtGui.QPen(QtGui.QColor(MX_BORDER_HI if self._hovered else MX_BORDER), 1))
        p.setBrush(col)
        p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)

        # dropdown triangle in the bottom-right corner
        arrow_col = QtGui.QColor(255, 255, 255, 160) if col.lightness() < 128 else QtGui.QColor(0, 0, 0, 120)
        p.setBrush(arrow_col)
        p.setPen(QtCore.Qt.NoPen)
        sz = self.width()
        tri = QtGui.QPolygon([
            QtCore.QPoint(sz - 2,  sz - 8),
            QtCore.QPoint(sz - 8,  sz - 2),
            QtCore.QPoint(sz - 2,  sz - 2),
        ])
        p.drawPolygon(tri)

        # small centered "BG" label
        lbl_col = QtGui.QColor(255, 255, 255, 200) if col.lightness() < 128 else QtGui.QColor(0, 0, 0, 160)
        p.setPen(lbl_col)
        f = p.font(); f.setPointSize(7); f.setFamily("Tahoma"); p.setFont(f)
        p.drawText(self.rect(), QtCore.Qt.AlignCenter, "BG")
        p.end()

    def _restore_on_close(self):
        """Called when the dock closes — restores the original colors."""
        _restore_vp_originals(self._orig_hex, self._orig_grad_top, self._orig_grad_bot)

    def _show_menu(self):
        presets = _get_vp_color_presets()
        menu = styled_menu(self)
        menu_section(menu, "Viewport background", first=True)
        for i, preset in enumerate(presets):
            act = menu.addAction(swatch_icon(preset["hex"]), f"{preset['name']}\t{preset['hex'].upper()}")
            act.setData(("apply", i))
            if preset["hex"].lower() == self._cur_hex.lower():
                f = act.font(); f.setBold(True); act.setFont(f)
                act.setText(f"{preset['name']}\t{preset['hex'].upper()}   ✓")
        menu.addSeparator()
        menu_item(menu, "Custom color…", G_PALETTE).setData(("custom", -1))
        menu_item(menu, "Restore original", G_UNDO).setData(("restore", -1))
        menu_section(menu, "Presets", accent="#9a9a9a")
        menu_item(menu, "Add current as preset…", G_PLUS, accent="#9a9a9a").setData(("add", -1))
        menu_item(menu, "Delete a preset…", G_TRASH, accent="#c07a7a").setData(("delete", -1))

        action = menu.exec(self.mapToGlobal(QtCore.QPoint(0, self.height())))
        if action is None:
            return

        kind, idx = action.data()

        if kind == "apply":
            hex_c = presets[idx]["hex"]
            _apply_vp_color(hex_c)
            self.set_color(hex_c)

        elif kind == "custom":
            initial  = QtGui.QColor(self._cur_hex)
            prev_hex = self._cur_hex          # keep it for cancel
            dlg = QtWidgets.QColorDialog(initial, self)
            dlg.setWindowTitle("Viewport Background Color")
            dlg.setOption(QtWidgets.QColorDialog.NoButtons, False)
            # Real-time preview
            def _on_color_changing(col):
                if col.isValid():
                    _apply_vp_color(col.name())
                    self.set_color(col.name())
            dlg.currentColorChanged.connect(_on_color_changing)
            if dlg.exec() == QtWidgets.QDialog.Accepted:
                col = dlg.currentColor()
                if col.isValid():
                    hex_c = col.name()
                    _apply_vp_color(hex_c)
                    self.set_color(hex_c)
            else:
                # Cancel — restore the previous color
                _apply_vp_color(prev_hex)
                self.set_color(prev_hex)

        elif kind == "add":
            name, ok = QtWidgets.QInputDialog.getText(
                self, "Save preset", "Preset name:", text=f"Custom {self._cur_hex}")
            if ok and name.strip():
                presets.append({"name": name.strip(), "hex": self._cur_hex})
                _save_vp_color_presets(presets)

        elif kind == "delete":
            names = [p["name"] for p in presets]
            chosen, ok = QtWidgets.QInputDialog.getItem(
                self, "Delete preset", "Select preset to delete:", names, 0, False)
            if ok and chosen:
                presets = [p for p in presets if p["name"] != chosen]
                _save_vp_color_presets(presets)

        elif kind == "restore":
            _restore_vp_originals(self._orig_hex, self._orig_grad_top, self._orig_grad_bot)
            self.set_color(self._orig_hex)


class LibraryIconButton(IconToolButton):
    def __init__(self, parent=None):
        super().__init__(
            svg_fn       = _svg_library,
            bg           = LIB_BG,
            bg_hover     = LIB_BG_HO,
            base_color   = LIB_TEXT,
            accent_color = IC_ACCENT,
            parent       = parent,
        )

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(MX_BG))
        p.setPen(QtGui.QPen(QtGui.QColor(MX_BORDER_HI if self._hovered else LIB_BORDER), 1))
        p.setBrush(QtGui.QColor(LIB_BG_HO if self._hovered else LIB_BG))
        p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        pix = self._pix_hover if self._hovered else self._pix_normal
        if self._hovered:
            pix = _svg_pixmap_hidpi(_svg_library(LIB_TEXT_HO, IC_ACCENT))
        ix = (TOOL_SZ - ICON_SZ) // 2
        iy = (TOOL_SZ - ICON_SZ) // 2
        p.drawPixmap(ix, iy, pix)
        p.end()


# ── Section panel: a rounded box on the darker bar ───────────────────────────
def _panel(row, first=False):
    """New section: a panel added to the bar row; returns its layout."""
    if not first:
        row.addSpacing(4)
    f = QtWidgets.QFrame()
    f.setObjectName("stm_panel")
    f.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
    f.setFixedHeight(PANEL_H)
    lay = QtWidgets.QHBoxLayout(f)
    lay.setContentsMargins(12, 0, 12, 0)
    lay.setSpacing(4)
    row.addWidget(f, 0, QtCore.Qt.AlignVCenter)
    return lay

def _caption(text):
    l = QtWidgets.QLabel(text.upper())
    l.setObjectName("caption")
    return l

# ── Full-height section separator ────────────────────────────────────────────
def _section_sep(layout):
    layout.addSpacing(10)
    line = QtWidgets.QFrame()
    line.setFrameShape(QtWidgets.QFrame.VLine)
    line.setFixedWidth(1)
    line.setStyleSheet(f"background: {MX_SEP}; border: none;")
    layout.addWidget(line)
    layout.addSpacing(10)

def _lbl(text):
    return QtWidgets.QLabel(text)

def _lbl_mm():
    l = QtWidgets.QLabel("mm"); l.setObjectName("mm_lbl"); return l

def _stretch(layout):
    """Add an invisible widget that absorbs the leftover space."""
    spacer = QtWidgets.QWidget()
    spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
    spacer.setStyleSheet("background: transparent;")
    layout.addWidget(spacer)


# ── State helpers ─────────────────────────────────────────────────────────────
def load_state():
    if os.path.exists(INI_PATH):
        try:
            with open(INI_PATH, "r") as f: return json.load(f)
        except: return {}
    return {}

def save_state(data):
    try:
        os.makedirs(PIPE_DIR, exist_ok=True)
        cur = load_state(); cur.update(data)
        with open(INI_PATH, "w") as f: json.dump(cur, f, indent=2)
    except: pass

def get_project_root():
    try:
        path  = os.path.normpath(str(rt.pathConfig.getCurrentProjectFolder()))
        parts = path.split(os.sep)
        prefix = _cfg().get("project_prefix", "VFX-")
        for i in range(len(parts)-1, -1, -1):
            if parts[i].startswith(prefix): return os.sep.join(parts[:i+1])
        return path
    except: return ""

def get_pipeline_base():
    """Return the directory that contains the VFX-xxx projects.
    Tries the Max project folder first;
    if no prefix is found, falls back to the config's root_drive."""
    cfg    = _cfg()
    prefix = cfg.get("project_prefix", "VFX-")
    try:
        path  = os.path.normpath(str(rt.pathConfig.getCurrentProjectFolder()))
        parts = path.split(os.sep)
        for i, p in enumerate(parts):
            if p.startswith(prefix):
                base = os.sep.join(parts[:i])
                # On Windows "T:" without a slash lists the drive's cwd, not the root
                if base.endswith(":"):
                    base = base + os.sep
                return base
    except: pass
    # Direct fallback to the configured root_drive
    drive = cfg.get("root_drive", "T:").rstrip(os.sep)
    return drive + os.sep

def safe_listdir(path):
    try: return [d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))]
    except: return []

def next_version_folder(base_dir, prefix):
    existing = [d for d in os.listdir(base_dir) if d.startswith(prefix)] if os.path.isdir(base_dir) else []
    versions = []
    for d in existing:
        m = re.search(r'_v(\d+)$', d)
        if m: versions.append(int(m.group(1)))
    next_v = (max(versions) + 1) if versions else 1
    return f"{prefix}_v{next_v:03d}"


def capture_viewport_to_file(out_path):
    """
    Capture the active 3ds Max viewport to a PNG file.
    Same approach as StudioLibraryMAX — three fallback methods.
    Confirmed working in MAX 2025.
    """
    out_fwd = out_path.replace("\\", "/")
    captured = False

    # Method A: gw.getViewportDib() + .filename + save — confirmed MAX 2025
    if not captured:
        try:
            mxs = (f'( local img = gw.getViewportDib() ; '
                   f'img.filename = "{out_fwd}" ; save img )')
            rt.execute(mxs)
            if os.path.exists(out_path): captured = True
        except Exception as e:
            print(f"[snap A] {e}")

    # Method B: pymxs direct
    if not captured:
        try:
            img = rt.gw.getViewportDib()
            if img is not None:
                img.filename = out_path
                rt.save(img)
                if os.path.exists(out_path): captured = True
        except Exception as e:
            print(f"[snap B] {e}")

    # Method C: grabView()
    if not captured:
        try:
            mxs = f'( local b = grabView() ; b.filename = "{out_fwd}" ; save b )'
            rt.execute(mxs)
            if os.path.exists(out_path): captured = True
        except Exception as e:
            print(f"[snap C] {e}")

    return captured


# ── Main UI ───────────────────────────────────────────────────────────────────
class StudioToolbar(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = load_state()
        if "res_presets"  not in self.state: self.state["res_presets"]  = []
        if "film_presets" not in self.state: self.state["film_presets"] = []
        self._current_source = "Global"
        self._current_obj    = None
        self._build_ui()
        self._connect_signals()

        self.sync_timer = QtCore.QTimer(self)
        self.sync_timer.timeout.connect(self._master_sync)
        self.sync_timer.start(500)

        rt.STM_GlobalRefresh = self._on_file_opened
        rt.callbacks.removeScripts(id=rt.Name("Pipe3DSync"))   # legacy id (pre-2.5.36)
        rt.callbacks.removeScripts(id=rt.Name("STM_Sync"))
        rt.callbacks.addScript(rt.Name("filePostOpen"),
            "if STM_GlobalRefresh != undefined do STM_GlobalRefresh()",
            id=rt.Name("STM_Sync"))
        # Sync res/film immediately, populate pipeline after short delay
        QtCore.QTimer.singleShot(100, self._master_sync)
        QtCore.QTimer.singleShot(300, self._populate_projects)

    def _build_ui(self):
        self.setObjectName("stm_root")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(STYLE)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Row widget with horizontal layout — takes all available width
        row_w = QtWidgets.QWidget()
        row_w.setObjectName("stm_bar")
        row_w.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        ROW = QtWidgets.QHBoxLayout(row_w)
        ROW.setContentsMargins(6, 0, 6, 0)
        ROW.setSpacing(0)

        outer.addStretch(1)
        outer.addWidget(row_w)
        outer.addStretch(1)

        # ── SECTION: TOOLS ───────────────────────────────────────────────────
        L = _panel(ROW, first=True)
        # "TOOLS" button that opens a QMenu with the scripts in PATH_TOOLS_DIR
        self.btn_tools_menu = QtWidgets.QPushButton("TOOLS ▾")
        self.btn_tools_menu.setObjectName("tools_menu_btn")
        self.btn_tools_menu.setFixedHeight(16)
        self.btn_tools_menu.setStyleSheet(f"""
            QPushButton#tools_menu_btn {{
                color: {CAPTION}; font-size: 8pt; font-weight: bold; letter-spacing: 1px;
                background: transparent; border: none; padding: 0px 2px;
                text-align: left;
            }}
            QPushButton#tools_menu_btn:hover {{
                color: {IC_ACCENT};
            }}
            QPushButton#tools_menu_btn:pressed {{
                color: #c8a84a;
            }}
        """)
        self.btn_tools_menu.clicked.connect(self._open_tools_menu)
        L.addWidget(self.btn_tools_menu)
        L.addSpacing(4)

        self.btn_img_plane = IconToolButton(_svg_imgplane,  accent_color=IC_ACCENT2)
        self.btn_rem_back  = IconToolButton(_svg_remback,   accent_color=IC_ACCENT)
        # Overscan, Show Textures and Bake Camera live in the TOOLS ▾ menu and the right-click menu (not on the bar)
        self.btn_paste_cam = IconToolButton(_svg_pastecam, base_color=MX_TEXT, accent_color=IC_ACCENT)
        self.btn_copy_cam  = IconToolButton(_svg_copycam,  base_color=MX_TEXT, accent_color=IC_ACCENT2)
        self.btn_lookdev   = IconToolButton(_svg_lookdev,   accent_color=IC_ACCENT)
        self.btn_library   = LibraryIconButton()

        self.btn_img_plane.setToolTip("Image Plane\nA reference image in front of the selected camera, sized to its frustum\n"
                                      "(a modifier on the camera: image, distance, scale, offset, opacity)")
        self.btn_rem_back.setToolTip("Remove Background\nRemoves/hides the environment background from the scene")
        self.btn_paste_cam.setToolTip("Paste From\nCreates what was copied in 3D Camera Pin, BackplateLab, Send To (another Max)\n"
                                      "or Nuke (Ctrl+C on a Camera node): cameras and helpers, with their animation")
        self.btn_copy_cam.setToolTip("Send To\nSends the selection — cameras, lights, objects (as cards / solids, from their pivot) —\n"
                                     "with its animation to Nuke, After Effects, Houdini or another 3ds Max. No files")
        self.btn_lookdev.setToolTip("Lookdev Rig\nSelect an asset — builds camera, chrome/grey balls, colour chart and HDRI dome (turntable)")
        self.btn_library.setToolTip("Studio Library MAX\nOpens the pose/animation library manager")

        for b in [self.btn_img_plane, self.btn_rem_back,
                  self.btn_paste_cam, self.btn_copy_cam, self.btn_lookdev]:
            L.addWidget(b)
            L.addSpacing(1)
        L.addSpacing(4)
        L.addWidget(self.btn_library)

        # Stretch after tools — absorbs leftover space in the TOOLS section
        _stretch(ROW)

        # ── SECTION: RESOLUTION ───────────────────────────────────────────────
        L = _panel(ROW)

        L.addWidget(_caption("Resolution")); L.addSpacing(7)

        self.res_w = QtWidgets.QSpinBox()
        self.res_w.setRange(1,32000); self.res_w.setFixedWidth(82); self.res_w.setFixedHeight(H)
        self.res_w.setToolTip("Render Width (pixels)")
        self.res_w.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)

        _x = QtWidgets.QLabel("×"); _x.setAlignment(QtCore.Qt.AlignCenter); _x.setFixedWidth(10)

        self.res_h = QtWidgets.QSpinBox()
        self.res_h.setRange(1,32000); self.res_h.setFixedWidth(82); self.res_h.setFixedHeight(H)
        self.res_h.setToolTip("Render Height (pixels)")
        self.res_h.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)

        self.res_lock_btn = _mini_btn("unlock", "Lock aspect ratio — keeps W:H proportion when either value changes",
                                      checkable=True)
        self._ic_lock, self._ic_unlock = _mini_icon("lock", "#4ec9c9", "#7fe0e0"), _mini_icon("unlock")


        self.res_aspect = QtWidgets.QLabel("1.78")
        self.res_aspect.setObjectName("aspect_lbl")
        self.res_aspect.setFixedWidth(38); self.res_aspect.setAlignment(QtCore.Qt.AlignCenter)
        self.res_aspect.setToolTip("Aspect ratio (W ÷ H)")

        self.res_note = QtWidgets.QLineEdit()
        self.res_note.setObjectName("note_field"); self.res_note.setPlaceholderText("preset label…")
        self.res_note.setFixedWidth(198); self.res_note.setFixedHeight(H)
        self.res_note.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.res_note.setToolTip("Resolution preset label — click the arrow to pick a preset")
        # Preset list as an arrow INSIDE the field (was a separate L button)
        self.res_list_act = self.res_note.addAction(_mini_icon("chevron"), QtWidgets.QLineEdit.TrailingPosition)
        self.res_list_act.setToolTip("Presets · ×2 / ½ · save / delete")
        # save sits inside the field and only shows when the label isn't saved for this size yet
        self.res_save_act = self.res_note.addAction(menu_icon(G_SAVE, accent=IC_ACCENT2), QtWidgets.QLineEdit.TrailingPosition)
        self.res_save_act.setToolTip("Save this size with this label as a preset")

        for w in [self.res_w, _x, self.res_h]: L.addWidget(w)
        L.addSpacing(2)
        L.addWidget(self.res_aspect)
        L.addSpacing(2)
        L.addWidget(self.res_lock_btn)
        L.addSpacing(6)
        L.addWidget(self.res_note)
        L.addSpacing(0)

        # Stretch after RESOLUTION — FILM size is its own section
        _stretch(ROW)

        # ── SECTION: FILM ────────────────────────────────────────────────
        L = _panel(ROW)

        self.film_lbl = QtWidgets.QLabel("FILM · STANDARD"); self.film_lbl.setObjectName("film_lbl")
        self.film_lbl.setStyleSheet(f"color:{CAPTION}; font-size:8pt; font-weight:bold; letter-spacing:1px; background:transparent;")
        self.film_lbl.setFixedWidth(132)
        L.addWidget(self.film_lbl); L.addSpacing(4)

        self.film_spin = QtWidgets.QDoubleSpinBox()
        self.film_spin.setRange(0.01,1000.0); self.film_spin.setDecimals(2)
        self.film_spin.setFixedWidth(80); self.film_spin.setFixedHeight(H)
        self.film_spin.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.film_spin.setToolTip("Film/aperture width value")

        _mm = _lbl_mm(); _mm.setFixedWidth(34); _mm.setAlignment(QtCore.Qt.AlignCenter)

        self.film_note = QtWidgets.QLineEdit()
        self.film_note.setObjectName("note_field"); self.film_note.setPlaceholderText("camera / lens label…")
        self.film_note.setFixedWidth(270); self.film_note.setFixedHeight(H)
        self.film_note.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.film_note.setToolTip("Film size preset label — click the arrow for saved presets and camera sensors")
        self.film_list_act = self.film_note.addAction(_mini_icon("chevron"), QtWidgets.QLineEdit.TrailingPosition)
        self.film_list_act.setToolTip("Saved presets + camera sensor widths · save / delete")
        self.film_save_act = self.film_note.addAction(menu_icon(G_SAVE, accent=IC_ACCENT2), QtWidgets.QLineEdit.TrailingPosition)
        self.film_save_act.setToolTip("Save this film width with this label as a preset")

        L.addWidget(self.film_spin); L.addWidget(_mm)
        L.addWidget(self.film_note)

        # Stretch after FILM
        _stretch(ROW)

        # ── SECTION: FPS ──────────────────────────────────────────────────────
        L = _panel(ROW)

        self.fps_lbl = QtWidgets.QToolButton()
        self.fps_lbl.setObjectName("fps_btn")
        self.fps_lbl.setText("— FPS")
        self.fps_lbl.setFixedSize(72, H)
        self.fps_lbl.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self.fps_lbl.setToolTip("Scene frame rate — click to change")
        self.fps_lbl.clicked.connect(self._show_fps_menu)
        L.addWidget(self.fps_lbl)

        # small inner separator
        L.addSpacing(8)
        _inner = QtWidgets.QFrame()
        _inner.setFrameShape(QtWidgets.QFrame.VLine)
        _inner.setFixedWidth(1)
        _inner.setStyleSheet(f"background: {MX_SEP}; border: none;")
        L.addWidget(_inner)
        L.addSpacing(8)

        L.addWidget(_caption("Unit")); L.addSpacing(6)

        self.unit_lbl = QtWidgets.QLabel("—")
        self.unit_lbl.setObjectName("unit_val_lbl")
        self.unit_lbl.setStyleSheet(f"color:{MX_TEXT}; font-size:{FONT_SMALL}; background:transparent;")
        self.unit_lbl.setFixedWidth(110)   # fixed width — "Kilometers" is the longest
        self.unit_lbl.setToolTip("Current scene system unit (read-only)")
        L.addWidget(self.unit_lbl)

        # Stretch after FPS/UNIT
        _stretch(ROW)

        # ── SECTION: PIPELINE ─────────────────────────────────────────────────
        L = _panel(ROW)

        L.addWidget(_caption("Pipeline")); L.addSpacing(7)

        self.project_cb = QtWidgets.QComboBox()
        self.project_cb.setFixedWidth(140); self.project_cb.setFixedHeight(H)
        self.project_cb.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.project_cb.setToolTip("Active project")

        self.sequence_cb = QtWidgets.QComboBox()
        self.sequence_cb.setFixedWidth(120); self.sequence_cb.setFixedHeight(H)
        self.sequence_cb.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.sequence_cb.setToolTip("Sequence folder")

        self.shot_cb = QtWidgets.QComboBox()
        self.shot_cb.setFixedWidth(300); self.shot_cb.setFixedHeight(H)
        self.shot_cb.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.shot_cb.setToolTip("Shot")

        self.task_cb = QtWidgets.QComboBox()
        self.task_cb.setFixedWidth(190); self.task_cb.setFixedHeight(H)
        self.task_cb.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.task_cb.setToolTip("Task / department folder (e.g. 5_matchmove)")

        self.add_btn = _mini_btn("plus", "Create a new task folder for the selected shot")
        self.folder_btn = _mini_btn("folder", "Open shot / task folders in Explorer")

        # the pipeline lists get the menus' look: an icon per entry, roomy rows
        for cb, glyph, accent in ((self.project_cb, G_FOLDER, IC_ACCENT2), (self.sequence_cb, G_TREE, IC_ACCENT),
                                  (self.shot_cb, G_CAMERA, IC_ACCENT), (self.task_cb, G_TASKS, IC_ACCENT)):
            _decorate_combo(cb, glyph, accent)
        for w in [self.project_cb, self.sequence_cb, self.shot_cb, self.task_cb]:
            L.addWidget(w); L.addSpacing(2)
        L.addWidget(self.add_btn)
        L.addSpacing(2)
        L.addWidget(self.folder_btn)

        # Stretch after PIPELINE
        _stretch(ROW)

        # ── SECTION: ACTIONS ─────────────────────────────────────────────────
        L = _panel(ROW)

        # Snap button — between the two boxes, original icon size
        self.btn_snap = IconToolButton(_svg_snap, accent_color=IC_ACCENT2)
        self.btn_snap.setFixedSize(TOOL_SZ, TOOL_SZ)
        self.btn_snap.setToolTip("Viewport Snapshot\nCaptures the active viewport and saves a JPG to the current task's review folder\nRight-click: open snapshots folder")
        self.btn_snap.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.btn_snap.customContextMenuRequested.connect(self._snap_context_menu)
        L.addWidget(self.btn_snap)
        L.addSpacing(4)

        self.btn_vp_color = ViewportColorButton()
        self.btn_vp_color.setToolTip("Viewport Background Color\nClick to change — resets on 3ds Max restart")
        L.addWidget(self.btn_vp_color)
        # The BG button starts at the Max default (56,56,56)
        # and only updates when the user picks a color
        L.addSpacing(8)

        def _split_btn(text, tip):
            b = QtWidgets.QToolButton()
            b.setObjectName("action_btn"); b.setText(text); b.setFixedHeight(H)
            b.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            b.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
            b.setToolTip(tip)
            m = QtWidgets.QMenu(b); m.setStyleSheet(MENU_QSS); m.setToolTipsVisible(True); b.setMenu(m)
            return b, m

        self.open_btn, self._open_menu = _split_btn(
            "OPEN", "OPEN — browse .max scenes in the task folder\n▾ recent versions of this task")
        self._open_menu.aboutToShow.connect(self._fill_open_menu)
        self.save_scene_btn, self._save_menu = _split_btn(
            "SAVE", "SAVE — Save dialog in the task folder, next version pre-filled\n▾ save next version directly")
        self._save_menu.aboutToShow.connect(self._fill_save_menu)

        self.get_btn = QtWidgets.QPushButton("GET")
        self.get_btn.setObjectName("action_btn"); self.get_btn.setFixedHeight(H)
        self.get_btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.get_btn.setToolTip("GET — fills Project / Sequence / Shot / Task from the open file's folder")

        self.set_path_btn = QtWidgets.QPushButton("PATHS")
        self.set_path_btn.setObjectName("action_btn"); self.set_path_btn.setFixedHeight(H)
        self.set_path_btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.set_path_btn.setToolTip("Set project paths (scenes, images, preview, renderoutput) from selected shot/task")

        self.set_save_btn = QtWidgets.QPushButton("SET RENDER")
        self.set_save_btn.setObjectName("action_btn"); self.set_save_btn.setFixedHeight(H)
        self.set_save_btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.set_save_btn.setToolTip("Set Render Output — sets the render filename to the selected shot's publish folder")

        self.shotname_chk = QtWidgets.QCheckBox("SHOT NAME")
        self.shotname_chk.setFixedHeight(H)
        self.shotname_chk.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.shotname_chk.setToolTip(
            "SET RENDER naming\n"
            "  ON  → render named after the dropdowns:  shot_task_v###\n"
            "  OFF → render named after the open .max file\n"
            "The version always comes from the .max file.\n"
            "Use ON to render several shots from the same .max.")
        self.shotname_chk.setChecked(bool(load_state().get("render_shot_name", False)))
        self.shotname_chk.toggled.connect(lambda on: save_state({"render_shot_name": bool(on)}))

        self.reset_btn = QtWidgets.QPushButton("RESET")
        self.reset_btn.setObjectName("reset_btn"); self.reset_btn.setFixedHeight(H)
        self.reset_btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.reset_btn.setToolTip("Reset all project paths back to 3ds Max defaults")

        for b in [self.open_btn, self.save_scene_btn, self.get_btn, self.set_path_btn, self.set_save_btn]:
            L.addWidget(b); L.addSpacing(6)
        L.addSpacing(6)
        L.addWidget(self.shotname_chk)
        L.addSpacing(10)
        L.addWidget(self.reset_btn)

        # ── STATUS ────────────────────────────────────────────────────────────
        L = _panel(ROW)

        self.status_lbl  = QtWidgets.QLabel("Ready")
        self.status_lbl.setTextFormat(QtCore.Qt.RichText)
        self.status_lbl.setObjectName("status_lbl")
        self.status_lbl.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.status_lbl.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self.status_lbl.setToolTip("Last action — click for history")
        self.status_lbl.installEventFilter(self)
        self._status_log = []

        L.addWidget(self.status_lbl)
        L.addSpacing(8)

        self.setup_btn = _mini_btn("gear", "Pipeline Setup — configure drive, prefix, tasks and folder names")
        L.addWidget(self.setup_btn)

    # ── signals ───────────────────────────────────────────────────────────────
    def _connect_signals(self):
        self.btn_img_plane.clicked.connect(self._open_image_plane_menu)
        self.btn_rem_back.clicked.connect(lambda: self._run_smart_script(PATH_REMOVE_BACK))
        self.btn_paste_cam.clicked.connect(self._open_paste_menu)
        self.btn_copy_cam.clicked.connect(self._open_copy_cam_menu)
        # Right-click on the toolbar background: extra tools (Show Textures…)
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._toolbar_context_menu)
        self.btn_lookdev.clicked.connect(lambda: self._run_smart_script(PATH_LOOKDEV))
        self.btn_library.clicked.connect(lambda: self._run_smart_script(PATH_LIBRARY))
        self.btn_snap.clicked.connect(self._capture_viewport)
        self.res_w.valueChanged.connect(self._on_res_w_change)
        self.res_h.valueChanged.connect(self._on_res_h_change)
        self.res_lock_btn.toggled.connect(self._on_lock_toggled)
        self.res_save_act.triggered.connect(self._manual_save_res)
        self.res_list_act.triggered.connect(self._show_res_menu)
        self.res_note.textChanged.connect(self._refresh_save_acts)
        self.film_spin.valueChanged.connect(self._on_film_ui_change)
        self.film_spin.editingFinished.connect(self._write_film_to_max)
        self.film_save_act.triggered.connect(self._manual_save_film)
        self.film_list_act.triggered.connect(self._show_film_menu)
        self.film_note.textChanged.connect(self._refresh_save_acts)
        self.res_w.valueChanged.connect(self._refresh_save_acts)
        self.res_h.valueChanged.connect(self._refresh_save_acts)
        self.film_spin.valueChanged.connect(self._refresh_save_acts)
        QtCore.QTimer.singleShot(0, self._refresh_save_acts)
        self.get_btn.clicked.connect(self._get_pipeline_from_path)
        self.project_cb.currentTextChanged.connect(self._on_project_changed)
        self.sequence_cb.currentTextChanged.connect(self._populate_shots)
        self.shot_cb.currentTextChanged.connect(self._refresh_tasks)
        self.add_btn.clicked.connect(self.show_task_menu)
        self.folder_btn.clicked.connect(self._show_folder_menu)
        self.open_btn.clicked.connect(self.open_scene_dialog)
        self.save_scene_btn.clicked.connect(self.save_scene_dialog)
        self.set_path_btn.clicked.connect(self.set_paths_only)
        self.set_save_btn.clicked.connect(self.set_save_only)
        self.reset_btn.clicked.connect(self.confirm_and_reset_paths)
        self.setup_btn.clicked.connect(self._open_setup)
        self.film_spin.installEventFilter(self)

    # ── status flash ─────────────────────────────────────────────────────────
    def _set_status(self, text, color=None, detail=None):
        """Show the result of the last action. `detail` (e.g. the full path)
        goes into the tooltip and the history (click the status)."""
        color = color or MX_TEXT_DIM
        self._status_log.append((datetime.now().strftime("%H:%M:%S"), text, color, detail or ""))
        del self._status_log[:-25]
        self._status_seq = getattr(self, "_status_seq", 0) + 1
        seq = self._status_seq

        def paint(dot, txt_col):
            self.status_lbl.setText(f'<span style="color:{dot}">●</span>&nbsp;'
                                    f'<span style="color:{txt_col}">{text}</span>')
        paint(color, color)
        self.status_lbl.setToolTip((detail + "\n\n" if detail else "") + "Click for history")
        self.status_lbl.setStyleSheet(f"font-size:{FONT_LABEL}; min-width:110px; background:transparent;")
        # After 2.2 s the text turns gray again; the dot keeps the result color
        QtCore.QTimer.singleShot(2200, lambda: seq == self._status_seq and paint(color, MX_TEXT_DIM))

    # ── tools dropdown menu ───────────────────────────────────────────────────
    @staticmethod
    def _tool_label(fname):
        """STM_CarRig.ms → 'Car Rig'"""
        label = os.path.splitext(fname)[0]
        label = re.sub(r'^STM_', '', label)
        label = re.sub(r'([a-z])([A-Z])', r'\1 \2', label)
        return label.replace('_', ' ').strip()

    @staticmethod
    def _tool_description(path, max_lines=4):
        """Read the script header and return its description for the tooltip.
        Looks for a DESCRIPTION/Description: block, else the first line with text."""
        try:
            raw = open(path, "rb").read(4000)
            try:    head = raw.decode("utf-8")
            except UnicodeDecodeError: head = raw.decode("cp1252", "replace")
        except Exception:
            return ""
        lines = []
        for l in head.splitlines()[:60]:
            l = re.sub(r'^\s*(--|#|/\*|\*/|\*|"""|\'\'\')\s?', '', l).rstrip()
            l = l.replace('*/', '').replace('"""', '').strip()
            if re.fullmatch(r'[=\-─━_*#~ ]*', l): l = ""      # separators
            if re.search(r'-\*-\s*coding', l): l = ""          # .py encoding header
            lines.append(l)
        desc = []
        for i, l in enumerate(lines):
            m = re.match(r'(?i)^description\s*:?\s*(.*)$', l)
            if m:
                if m.group(1): desc.append(m.group(1))
                for nxt in lines[i+1:]:
                    if not nxt or re.match(r'^[A-Z][A-Z /&]{3,}$', nxt): break   # end of block
                    desc.append(nxt)
                    if nxt.endswith(".") or len(desc) >= max_lines: break   # first sentence
                break
        if not desc:
            desc = [next((l for l in lines if l), "")]
        elif not desc[-1].endswith("."):
            desc[-1] += " …"
        return "\n".join(desc)

    def _fill_tools_menu(self, menu, folder):
        """Add the folder's scripts to the menu; each subfolder is a submenu. Returns the count."""
        try:
            entries = sorted(os.listdir(folder), key=str.lower)
        except Exception:
            return 0
        count = 0
        for d in entries:
            sub = os.path.join(folder, d)
            if os.path.isdir(sub) and not d.startswith(("_", ".")):
                sm = menu.addMenu(menu_icon(G_FOLDER), self._tool_label(d))
                sm.setToolTipsVisible(True)
                n = self._fill_tools_menu(sm, sub)
                if n == 0: menu.removeAction(sm.menuAction())
                count += n
        for f in entries:
            full = os.path.join(folder, f)
            if (os.path.isfile(full) and f.lower().endswith((".ms", ".mse", ".py"))
                    and not f.startswith(("_", ".")) and not f.lower().endswith("_ui.py")):   # *_ui.py: a tool's window, opened by its script
                act = menu.addAction(self._tool_label(f))
                window = self.TOOL_WINDOWS.get(f.lower())
                act.setIcon(menu_icon(window[1] if window else G_SCRIPT))
                tip = self._tool_description(full)
                act.setToolTip(f"{tip}\n\n{f}" if tip else f)
                if window:
                    act.triggered.connect(lambda checked=False, m=window[0]: getattr(self, m)())
                else:
                    act.triggered.connect(lambda checked=False, p=full: self._run_smart_script(p))
                count += 1
        return count

    def _add_builtin_tools(self, menu):
        menu_section(menu, "Camera", first=True)
        menu_item(menu, "Overscan", G_OVERSCAN, tip="Adjusts camera overscan — adds bleed area outside the render frame",
                  slot=self._open_overscan)
        menu_item(menu, "Bake Camera", G_BAKECAM,
                  tip="Select any camera (Alembic too) — bakes its transform and FOV into a native Standard, Physical or V-Ray camera",
                  slot=self._open_bake_camera)
        menu_section(menu, "Viewport")
        menu_item(menu, "Show Textures (toggle)", G_TEXTURES,
                  tip="Toggles texture display for every material in the viewport",
                  slot=lambda: self._run_smart_script(PATH_TEXTURES))

    def _open_tool_window(self, attr, cls):
        """One window per tool: brings it back to the front if it is already open."""
        w = getattr(self, attr, None)
        try:
            if w is not None and w.isVisible():
                w.raise_(); w.activateWindow(); return w
        except RuntimeError:
            pass
        try:
            w = cls(self)
        except Exception as e:
            self._set_status("Error", "#e06060", str(e)); return None
        setattr(self, attr, w)
        w.show()
        return w

    # scripts of the tools folder that open a toolbar window instead of their own dialog
    TOOL_WINDOWS = {"stm_superattach.ms": ("_open_superattach", G_ATTACH),
                    "stm_drivinglab.ms": ("_open_drivinglab", G_DRIVING)}

    def _open_drivinglab(self):
        """DrivingLab: loads its engine (STM_DrivingLab.ms, no window) and opens drivinglab_ui.py."""
        ms = os.path.join(PATH_TOOLS_DIR, "STM_DrivingLab.ms")
        ui = os.path.join(PATH_TOOLS_DIR, "drivinglab_ui.py")
        try:
            rt.execute("global DL_NoDialog = true")
            try:
                rt.fileIn(ms)
            finally:
                rt.execute("DL_NoDialog = false")
            if not os.path.isfile(ui):                 # no window file: the classic floater
                rt.CR_openFloater(); return
            import importlib.util
            spec = importlib.util.spec_from_file_location("drivinglab_ui", ui)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.show()
            self._set_status("DrivingLab", "#70aa70")
        except Exception as e:
            self._set_status("DrivingLab error", "#e06060", str(e))

    def _open_superattach(self):
        return self._open_tool_window("_superattach_win", SuperAttachDialog)

    def _open_overscan(self):
        return self._open_tool_window("_overscan_win", OverscanDialog)

    def _open_bake_camera(self):
        return self._open_tool_window("_bake_win", BakeCameraDialog)

    def _open_tools_menu(self):
        tools_dir = PATH_TOOLS_DIR
        menu = styled_menu(self)
        self._add_builtin_tools(menu)
        menu_section(menu, "Scripts")
        if not os.path.isdir(tools_dir):
            menu_item(menu, f"Folder not found: {tools_dir}", enabled=False)
        else:
            if self._fill_tools_menu(menu, tools_dir) == 0:
                menu_item(menu, "No scripts found", enabled=False)
            menu.addSeparator()
            menu_item(menu, "Open tools folder…", G_FOLDER, tip=tools_dir,
                      slot=lambda: os.startfile(tools_dir))
        # Open the menu right below the button
        menu.exec(self.btn_tools_menu.mapToGlobal(
            QtCore.QPoint(0, self.btn_tools_menu.height())))

    # ── right-click menu on the toolbar ─────────────────────────────────────
    def _toolbar_context_menu(self, pos):
        m = styled_menu(self)
        self._add_builtin_tools(m)
        m.addSeparator()
        menu_item(m, "Pipeline Setup…", G_GEAR, accent="#9a9a9a", slot=self._open_setup)
        m.exec(self.mapToGlobal(pos))

    # ── Image Plane (menu over STM_ImagePlane.ms) ─────────────────────────────
    def _image_plane_call(self, fn_name):
        """Loads STM_ImagePlane.ms without its dialog and runs one of its actions."""
        try:
            if getattr(rt, fn_name, None) is None:
                rt.execute("global STM_IP_NoDialog = true")
                try:
                    rt.fileIn(PATH_IMAGE_PLANE)
                finally:
                    rt.execute("STM_IP_NoDialog = false")
            msg = str(getattr(rt, fn_name)())
            ok = any(w in msg for w in ("added", "deleted"))
            self._set_status(msg if len(msg) <= 22 else msg[:21] + "…", "#70aa70" if ok else "#d4a017", msg)
            rt.redrawViews()
        except Exception as e:
            self._set_status("Image Plane error", "#e06060", str(e))

    def _image_plane_state(self):
        """(camera or None, has an Image Plane modifier)."""
        try:
            sel = list(rt.selection)
            cam = sel[0] if len(sel) == 1 and self._is_camera(sel[0]) else None
        except Exception:
            cam = None
        has = False
        if cam is not None:
            try:
                has = any(str(m.name) == "Image Plane" for m in cam.modifiers)
            except Exception:
                has = False
        return cam, has

    def _open_image_plane_menu(self):
        cam, has = self._image_plane_state()
        m = styled_menu(self)
        if cam is None:
            menu_banner(m, "IMAGE PLANE", note="Select one camera: the image goes in front of it, sized to what it sees.")
        else:
            menu_banner(m, "IMAGE PLANE", chips=[(G_CAMERA, f"{cam.name}  ·  {'has an image plane' if has else 'no image plane'}")],
                        accent=IC_ACCENT2)
        m.addSeparator()
        menu_item(m, "Create image plane", G_IMAGEPLANE, accent=IC_ACCENT2, bold=cam is not None and not has,
                  hint="on the camera", enabled=cam is not None and not has,
                  slot=lambda: self._image_plane_call("STM_IP_create"))
        menu_item(m, "Image plane controls", G_SLIDERS, accent=IC_ACCENT2, hint="Modify panel",
                  tip="Image, distance, lock optical size, scale, offset, opacity, export to scene",
                  enabled=has, slot=lambda: self._image_plane_controls(cam))
        menu_item(m, "Delete image plane", G_TRASH, accent="#c07a7a", enabled=has,
                  slot=lambda: self._image_plane_call("STM_IP_delete"))
        m.exec(self.btn_img_plane.mapToGlobal(QtCore.QPoint(0, self.btn_img_plane.height())))

    def _image_plane_controls(self, cam):
        try:
            rt.select(cam)
            rt.execute("max modify mode")
            mod = next((x for x in cam.modifiers if str(x.name) == "Image Plane"), None)
            if mod is not None:
                rt.modPanel.setCurrentObject(mod)
        except Exception as e:
            self._set_status("Image Plane error", "#e06060", str(e))

    # ── Paste Cam (3D Camera Pin / BackplateLab) ─────────────────────────────
    # Both apps copy the same MAXScript; its first line is a comment naming the app:
    #   -- Camera Pin · plate.exr 1920x1080 · ...      (3D Camera Pin)
    #   -- BackplateLab · plate.exr 1920x1080 · ...    (BackplateLab)
    #   -- Studio Toolbar · Send To · ...              (Send To › 3ds Max of this toolbar, Max → Max)
    # Nuke: Camera nodes copied with Ctrl+C (nk text) are converted here (nuke_cameras → export_max).
    CAMERA_SOURCES = ("Camera Pin", "BackplateLab", "Studio Toolbar")

    @classmethod
    def _camera_source(cls, text):
        """The app that copied the camera, read from the first line, or "" if it isn't a camera script."""
        first = next((l.strip() for l in (text or "").splitlines() if l.strip()), "")
        if (first.startswith("set cut_paste_input") or _NK_CAMERA.match(first)) and _NK_CAMERA.search(text):
            return "Nuke"
        if not first.startswith("--"):
            return ""
        return next((src for src in cls.CAMERA_SOURCES if src in first), "")

    PASTE_SOURCES = (
        ("Camera Pin", "3D Camera Pin", G_PIN, "Copy button, target 3ds Max"),
        ("BackplateLab", "BackplateLab", G_PLATE, "Copy button, target 3ds Max"),
        ("Studio Toolbar", "Studio Toolbar", G_CUBE, "Send To › 3ds Max, in another Max"),
        ("Nuke", "Nuke", G_NODES, "Ctrl+C on a Camera node (e.g. from CameraTracker)"),
    )

    def _open_paste_menu(self):
        text = QtWidgets.QApplication.clipboard().text() or ""
        source = self._camera_source(text)
        m = styled_menu(self)
        if source:
            first = next((l.strip() for l in text.splitlines() if l.strip()), "").lstrip("-").strip()
            parts = [p.strip() for p in first.split("·")]
            if source == "Nuke":
                items, warns = nuke_cameras(text)
                parts = [nuke_summary(items) or "no readable camera"] + (["⚠ " + warns[0]] if warns else [])
            elif source == "Studio Toolbar":                 # Studio Toolbar · Send To · names · range
                parts = parts[2:]
            else:
                parts = parts[1:]
            note = "  ·  ".join(parts)
            note = note if len(note) <= 90 else note[:89] + "…"
            glyph = next(g for k, _, g, _ in self.PASTE_SOURCES if k == source)
            label = next(n for k, n, _, _ in self.PASTE_SOURCES if k == source)
            menu_banner(m, "PASTE FROM", chips=[(glyph, label)], note=note)
            m.addSeparator()
            menu_item(m, "Paste into the scene", G_PASTE,
                      hint="asks the scale · one Undo" if source == "Nuke" else "one Undo",
                      bold=True, slot=self._paste_camera_pin)
        else:
            menu_banner(m, "PASTE FROM", note="Nothing to paste in the clipboard yet.")
        m.addSeparator()
        menu_section(m, "Copy it from", accent="#9a9a9a")
        for _, name, glyph, how in self.PASTE_SOURCES:
            menu_item(m, name, glyph, accent=IC_ACCENT2, hint=how, enabled=False)
        m.exec(self.btn_paste_cam.mapToGlobal(QtCore.QPoint(0, self.btn_paste_cam.height())))

    def _paste_camera_pin(self):
        """Creates the camera copied with the Copy button of 3D Camera Pin or BackplateLab (a MAXScript in the clipboard),
        Send To › 3ds Max of another Max, or Camera nodes copied in Nuke (converted to MAXScript here)."""
        text = QtWidgets.QApplication.clipboard().text() or ""
        source = self._camera_source(text)
        if not source:
            QtWidgets.QMessageBox.warning(self, "Paste From",
                                          "There is nothing from 3D Camera Pin, BackplateLab, Send To or Nuke in the clipboard.\n\n"
                                          "Copy it with their Copy button (target 3ds Max), Send To › 3ds Max in another Max,\n"
                                          "or select a Camera node in Nuke and press Ctrl+C.")
            return
        warns = []
        if source == "Nuke":
            items, warns = nuke_cameras(text)
            if not items:
                QtWidgets.QMessageBox.warning(self, "Paste From · Nuke",
                                              "No camera could be read from the Nuke nodes.\n\n" + "\n".join(warns))
                return
            unit, ok = QtWidgets.QInputDialog.getDouble(
                self, "Paste From · Nuke",
                f"{nuke_summary(items)}\n\n1 Nuke unit = how many meters?\n"
                "(1 if the solve was scaled to meters in Nuke)",
                getattr(self, "_nuke_unit_m", 1.0), 0.000001, 1000000.0, 6)
            if not ok:
                return
            self._nuke_unit_m = unit
            items, warns = nuke_cameras(text, unit)
            text = export_max(items, 1.0, f"Studio Toolbar · Nuke · {', '.join(it['name'] for it in items)} · "
                                          f"{_items_range(items)}", root=f"{items[0]['name']}_trackRoot")
        try:
            with pymxs.undo(True, f"Paste {source} camera"):
                result = rt.execute(text)
        except Exception as e:
            self._set_status("Paste Cam error", "#e06060", str(e))
            QtWidgets.QMessageBox.critical(self, "Paste Cam",
                                           f"The {source} script failed:\n\n{e}")
            return
        name = ""
        try:
            if result is not None:
                name = str(result.name)
        except Exception:
            name = ""
        rt.redrawViews()
        if name:
            short = name if len(name) <= 16 else name[:15] + "…"   # full name in tooltip/history
            self._set_status(f"Camera pasted: {short}", "#70aa70", f"Camera pasted: {name}")
        else:
            self._set_status("Camera pasted", "#70aa70")
        if warns:
            QtWidgets.QMessageBox.information(self, f"Paste From · {source}",
                                              "Camera pasted, with notes:\n\n" + "\n".join("• " + w for w in warns))

    # ── Copy (selection → Nuke / After Effects / Houdini / 3ds Max) ──────────
    COPY_CAM_TARGETS = (
        ("nuke", "Nuke", "Ctrl+V in the Node Graph — Camera / Light / Card / Axis nodes"),
        ("ae",   "After Effects",
                 "Creates camera / lights / 3D solids / nulls (Auto-Orient Off) in the active comp of "
                 "After Effects — or in a new comp the size of the render. Opens AE if it isn't running"),
        ("houdini", "Houdini", "In Houdini: Windows › Python Shell, paste, Enter (creates cam / hlight / null in /obj)"),
        ("max",  "3ds Max", "Paste From in the other 3ds Max (cameras + Point helpers)"),
    )
    TARGET_LOOK = {"nuke": (G_NODES, "Ctrl+V in Nuke"), "ae": (G_LAYERS, "into the open comp"),
                   "houdini": (G_PROC, "Python Shell"), "max": (G_CUBE, "Paste From")}
    KIND_LABEL = {"camera": ("camera", "cameras"), "light": ("light", "lights"),
                  "card": ("card", "cards"), "null": ("null", "nulls")}

    @staticmethod
    def _super_is(o, cls_name):
        try:
            return rt.superClassOf(o) == getattr(rt, cls_name)
        except Exception:
            return False

    def _is_camera(self, o):
        return self._super_is(o, "camera")

    def _copy_kind(self, o):
        """camera / light / card (geometry or shape with a size) / null (helpers, empty) / None (skip)."""
        try:
            if "targetobject" in str(rt.classOf(o)).lower():
                return None                      # the target of a target camera / light
        except Exception:
            pass
        if self._super_is(o, "camera"):
            return "camera"
        if self._super_is(o, "light"):
            return "light"
        w, h = self._local_size(o)
        return "card" if (w > 1e-6 and h > 1e-6) else "null"

    @staticmethod
    def _local_size(o):
        """(width, height) of the object's local bounding box (pivot space, no scale)."""
        try:
            bb = rt.nodeLocalBoundingBox(o)
            mn, mx = bb[0], bb[1]
            return abs(mx.x - mn.x), abs(mx.y - mn.y)
        except Exception:
            return 0.0, 0.0

    def _copy_selection(self):
        """[(node, kind)] of the selection, or the viewport camera when nothing usable is selected."""
        out = []
        try:
            for o in rt.selection:
                k = self._copy_kind(o)
                if k:
                    out.append((o, k))
        except Exception:
            pass
        if not out:
            try:
                cam = rt.viewport.getCamera()
                if cam is not None and self._is_camera(cam):
                    out.append((cam, "camera"))
            except Exception:
                pass
        return out

    def _copy_cam_source(self):
        """The first camera that Copy would use (kept for the single-camera callers)."""
        return next((o for o, k in self._copy_selection() if k == "camera"), None)

    @staticmethod
    def _meters_per_unit():
        try:
            t = str(rt.units.SystemType).lstrip("#").lower()
            scale = float(getattr(rt.units, "SystemScale", 1.0) or 1.0)
        except Exception:
            t, scale = "centimeters", 1.0
        return UNIT_TO_M.get(t, 0.01) * scale

    @staticmethod
    def _image_aspect():
        try:
            par = float(getattr(rt, "renderPixelAspect", 1.0) or 1.0)
        except Exception:
            par = 1.0
        return rt.renderWidth * par / float(rt.renderHeight), par

    @staticmethod
    def _g(o, p, d=None):
        try:
            v = getattr(o, p)
            return d if v is None else v
        except Exception:
            return d

    def _cam_lens(self, cam):
        """(horizontal FOV in degrees, film width in mm) at the current pymxs time."""
        g = lambda p, d=None: self._g(cam, p, d)
        aspect, _ = self._image_aspect()
        if g("film_width_mm") is not None:                          # Physical
            film = float(cam.film_width_mm)
            if g("specify_fov", False):
                return float(cam.fov), film
            return math.degrees(2 * math.atan(film / (2.0 * float(cam.focal_length_mm)))), film
        if g("film_width") is not None and g("focal_length") is not None:   # V-Ray Physical
            film = float(cam.film_width)
            if g("specify_fov", False):
                return float(cam.fov), film
            focal = float(cam.focal_length) * float(g("zoom_factor", 1.0) or 1.0)
            return math.degrees(2 * math.atan(film / (2.0 * focal))), film
        film = float(rt.GetRendApertureWidth())                    # Free / Target camera
        fov = math.radians(float(cam.fov))
        ftype = int(g("fovType", 1) or 1)
        if ftype == 2:      # vertical
            fov = 2 * math.atan(math.tan(fov / 2) * aspect)
        elif ftype == 3:    # diagonal
            fov = 2 * math.atan(math.tan(fov / 2) * aspect / math.sqrt(1 + aspect * aspect))
        return math.degrees(fov), film

    @staticmethod
    def _light_type(o):
        c = str(rt.classOf(o)).lower()
        if "spot" in c:
            return "spot"
        if "direct" in c or "sun" in c:
            return "directional"
        return "point"

    def _light_values(self, o):
        """(color 0-1, multiplier, falloff, hotspot) at the current pymxs time."""
        g = lambda p, d=None: self._g(o, p, d)
        col = None
        for p in ("rgb", "color", "light_color"):
            c = g(p)
            if c is not None:
                try:
                    col = (float(c.r) / 255.0, float(c.g) / 255.0, float(c.b) / 255.0)
                    break
                except Exception:
                    pass
        mult = g("multiplier", None)
        try:
            mult = float(mult) if mult is not None else 1.0
        except Exception:
            mult = 1.0
        fo, ho = g("falloff"), g("hotspot")
        return (col or (1.0, 1.0, 1.0), mult,
                float(fo) if fo is not None else 45.0, float(ho) if ho is not None else None)

    def _sample_node(self, o, kind, frames):
        """One item (see the Copy / Export notes above) read frame by frame."""
        item = {"kind": kind, "name": str(o.name), "samples": []}
        if kind == "light":
            item["ltype"] = self._light_type(o)
        if kind == "card":
            item["size"] = self._local_size(o)
        for f in frames:
            with pymxs.attime(f):
                tm = o.transform
                rows = [(r.x, r.y, r.z) for r in (tm.row1, tm.row2, tm.row3)]
                s = {"frame": int(f), "x": _v_norm(rows[0]), "y": _v_norm(rows[1]), "z": _v_norm(rows[2]),
                     "pos": (tm.row4.x, tm.row4.y, tm.row4.z), "scale": tuple(_v_len(r) for r in rows)}
                if kind == "camera":
                    s["hfov"], item["film"] = self._cam_lens(o)
                elif kind == "light":
                    s["color"], s["intensity"], s["falloff"], s["hotspot"] = self._light_values(o)
            item["samples"].append(s)
        return item

    def _sample_camera(self, cam, frames):
        it = self._sample_node(cam, "camera", frames)
        return it["samples"], it.get("film")

    def _copy_cam_frames(self):
        if getattr(self, "_copy_cam_current_only", False):
            return [int(round(float(rt.sliderTime.frame)))]
        a, b = rt.animationRange.start.frame, rt.animationRange.end.frame
        return list(range(int(round(float(a))), int(round(float(b))) + 1))

    def _copy_summary(self, sel):
        counts = {}
        for _, k in sel:
            counts[k] = counts.get(k, 0) + 1
        if len(sel) == 1:
            return f"{sel[0][0].name}  ({sel[0][1]})"
        return ", ".join(f"{n} {self.KIND_LABEL[k][n != 1]}" for k, n in counts.items())

    def _open_copy_cam_menu(self):
        sel = self._copy_selection()
        m = styled_menu(self)
        if sel:
            counts = {}
            for _, k in sel:
                counts[k] = counts.get(k, 0) + 1
            if len(sel) == 1:
                chips = [(KIND_GLYPH[sel[0][1]], f"{sel[0][0].name}  ({sel[0][1]})")]
            else:
                chips = [(KIND_GLYPH[k], f"{n} {self.KIND_LABEL[k][n != 1]}") for k, n in counts.items()]
            menu_banner(m, "SEND TO", chips=chips, accent=IC_ACCENT2)
        else:
            menu_banner(m, "SEND TO", note="Select cameras, lights or objects — or look through a camera.")
        m.addSeparator()
        for key, text, how in self.COPY_CAM_TARGETS:
            glyph, hint = self.TARGET_LOOK[key]
            menu_item(m, text, glyph, accent=IC_ACCENT2, tip=how, hint=hint, enabled=bool(sel),
                      slot=lambda k=key: self._copy_camera(k))
        m.addSeparator()
        menu_section(m, "Frames", accent="#9a9a9a")
        try:
            a_, b_ = int(round(float(rt.animationRange.start.frame))), int(round(float(rt.animationRange.end.frame)))
            cur = int(round(float(rt.sliderTime.frame)))
            rng_hint, cur_hint = f"{a_} – {b_}", str(cur)
        except Exception:
            rng_hint = cur_hint = ""
        # the chosen option: bold with a lit icon (and ✓); picking one keeps the menu open
        only = getattr(self, "_copy_cam_current_only", False)
        for text, glyph, hint, value in (("Animation range", G_RANGE, rng_hint, False),
                                         ("Current frame only", G_FRAME, cur_hint, True)):
            on = only == value
            a = menu_item(m, text, glyph, accent=IC_ACCENT if on else "#6a6a6a",
                          hint=(hint + "   ✓") if on else hint, bold=on)
            a.setProperty("frames_value", value)
            a.triggered.connect(lambda checked=False, v=value: self._set_copy_frames(v))
        m.exec(self.btn_copy_cam.mapToGlobal(QtCore.QPoint(0, self.btn_copy_cam.height())))

    def _set_copy_frames(self, current_only):
        """Frames option of the Send To menu; reopens the menu so the choice is seen."""
        self._copy_cam_current_only = bool(current_only)
        QtCore.QTimer.singleShot(0, self._open_copy_cam_menu)

    def _copy_camera(self, target):
        """Copies the selection (cameras, lights, objects by their pivot) in the format of
        `target` (nuke / houdini / max → clipboard, ae → sent to After Effects)."""
        sel = self._copy_selection()
        if not sel:
            QtWidgets.QMessageBox.warning(self, "Copy",
                                          "Select cameras, lights or objects (or look through a camera in the active viewport).")
            return
        skipped = [o for o, k in sel if k == "camera" and "alembic" in str(rt.classOf(o)).lower()]
        sel = [(o, k) for o, k in sel if o not in skipped]
        if not sel:
            QtWidgets.QMessageBox.warning(self, "Copy",
                                          f"{skipped[0].name} is an Alembic camera — its animation can't be read "
                                          "frame by frame.\n\nBake it first (TOOLS ▾ › Bake Camera) and copy the baked camera.")
            return
        try:
            frames = self._copy_cam_frames()
            items = [self._sample_node(o, k, frames) for o, k in sel]
            mpu = self._meters_per_unit()
            aspect, par = self._image_aspect()
            rng = _items_range(items)
            if target == "nuke":
                text, app = export_nuke(items, aspect, mpu), "Nuke"
            elif target == "ae":
                text, app = export_ae_jsx(items, float(rt.frameRate), rt.renderWidth, rt.renderHeight, mpu, par), "After Effects"
            elif target == "houdini":
                text, app = export_houdini(items, rt.renderWidth, rt.renderHeight, mpu, par), "Houdini"
            else:
                names = ", ".join(it["name"] for it in items)
                text, app = export_max(items, mpu, f"Studio Toolbar · Send To · {names} · {rng}"), "3ds Max"
        except Exception as e:
            self._set_status("Copy error", "#e06060", str(e))
            QtWidgets.QMessageBox.critical(self, "Copy", f"Could not read the selection:\n\n{e}")
            return
        what = items[0]["name"] if len(items) == 1 else f"{len(items)} items"
        short = what if len(what) <= 12 else what[:11] + "…"
        detail = f"{self._copy_summary(sel)} ({rng}, {len(frames)} fr)"
        if skipped:
            detail += f" — skipped Alembic camera {', '.join(str(o.name) for o in skipped)} (bake it first)"
        if target == "ae":
            if self._send_to_after_effects(text):
                self._set_status(f"{short} → AE", "#d4a017" if skipped else "#70aa70", f"{detail} sent to After Effects")
            return
        QtWidgets.QApplication.clipboard().setText(text)
        how = next(h for k, _, h in self.COPY_CAM_TARGETS if k == target)
        self._set_status(f"{short} → {app}", "#d4a017" if skipped else "#70aa70",
                         f"{detail} copied for {app}. {how}")


    COPY_CAM_CFG = os.path.join(PIPE_DIR, "copycam.json")

    def _after_effects_exe(self, ask=True):
        """AfterFX.exe: the one picked before, else the newest installed, else ask for it."""
        try:
            with open(self.COPY_CAM_CFG, encoding="utf-8") as f:
                exe = json.load(f).get("afterfx", "")
        except Exception:
            exe = ""
        if exe and os.path.isfile(exe):
            return exe
        exe = find_after_effects()
        if exe or not ask:
            return exe
        exe, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Copy Cam — where is AfterFX.exe?", r"C:\Program Files\Adobe", "AfterFX.exe (AfterFX.exe)")
        if exe:
            try:
                os.makedirs(PIPE_DIR, exist_ok=True)
                with open(self.COPY_CAM_CFG, "w", encoding="utf-8") as f:
                    json.dump({"afterfx": exe}, f, indent=2)
            except Exception:
                pass
        return exe

    def _send_to_after_effects(self, jsx):
        """Runs the camera script in After Effects (AfterFX.exe -r: the open AE runs it, or AE starts).
        The script goes through a temp file that is overwritten every time."""
        import tempfile, subprocess
        exe = self._after_effects_exe()
        if not exe:
            QtWidgets.QMessageBox.warning(self, "Copy Cam", "After Effects was not found.")
            return False
        path = os.path.join(tempfile.gettempdir(), "StudioToolbar_CopyCam.jsx")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(jsx)
            subprocess.Popen([exe, "-r", path])
        except Exception as e:
            self._set_status("Copy Cam error", "#e06060", str(e))
            QtWidgets.QMessageBox.critical(self, "Copy Cam", f"Could not send the camera to After Effects:\n\n{e}")
            return False
        return True

    # ── current selection / pipeline paths ───────────────────────────────────
    def _sel(self):
        """(project, seq, shot, task) from the dropdowns; shot is the full folder name."""
        idx = self.shot_cb.currentIndex()
        return (self.project_cb.currentText(), self.sequence_cb.currentText(),
                self.shot_cb.itemData(idx) if idx >= 0 else None, self.task_cb.currentText())

    def _shot_dir(self):
        project, seq, shot, _ = self._sel()
        if not all([project, seq, shot]): return None
        return os.path.join(get_pipeline_base(), f"{_cfg()['project_prefix']}{project}", seq, shot)

    def _task_dir(self, sub=None):
        shot_dir, task = self._shot_dir(), self._sel()[3]
        if not shot_dir or not task: return None
        d = os.path.join(shot_dir, "3D", task)
        return os.path.join(d, sub) if sub else d

    def _snapshot_dir(self):
        cfg = _cfg()
        d = self._task_dir(cfg.get("thumb_subfolder", cfg.get("sub_review", "2_review")))
        sub = cfg.get("thumb_subdir", "").strip()
        return os.path.join(d, sub) if d and sub else d

    @staticmethod
    def _open_in_explorer(path):
        try:
            os.startfile(path)
        except Exception as e:
            print(f"[STM] open folder: {e}")

    def _show_folder_menu(self):
        cfg = _cfg()
        m = styled_menu(self)
        _, _, shot, task = self._sel()
        menu_section(m, "Open in Explorer", first=True)
        entries = [("Shot", self._shot_dir(), G_CAMERA, shot), ("Task", self._task_dir(), G_TASKS, task)]
        entries += [(f"   {sub}", self._task_dir(sub), G_FOLDER, "") for sub in get_subfolders()]
        snap = self._snapshot_dir()
        if snap and snap not in [e[1] for e in entries]:
            entries.append(("   Snapshots", snap, G_OUTPUT, ""))
        for label, path, glyph, hint in entries:
            ok = bool(path) and os.path.isdir(path)
            menu_item(m, label, glyph, hint=hint or "", tip=path or "", enabled=ok,
                      slot=lambda p=path: self._open_in_explorer(p))
        m.exec(self._menu_below(self.folder_btn))

    def _snap_context_menu(self, pos):
        d = self._snapshot_dir()
        m = styled_menu(self)
        menu_section(m, "Viewport snapshot", accent=IC_ACCENT2, first=True)
        menu_item(m, "Capture now", G_CAMERA, accent=IC_ACCENT2, slot=self._capture_viewport)
        menu_item(m, "Open snapshots folder", G_FOLDER, accent=IC_ACCENT2, tip=d or "",
                  enabled=bool(d) and os.path.isdir(d), slot=lambda: self._open_in_explorer(d))
        m.exec(self.btn_snap.mapToGlobal(pos))

    # ── FPS ──────────────────────────────────────────────────────────────────
    def _show_fps_menu(self):
        m = styled_menu(self)
        try: cur = int(rt.frameRate)
        except Exception: cur = None
        menu_section(m, "Frame rate", first=True)
        for fps, hint in ((24, "film"), (25, "PAL"), (30, "NTSC"), (48, "HFR film"), (50, "PAL HFR"), (60, "NTSC HFR")):
            menu_choice(m, f"{fps} fps", G_FPS, hint, fps == cur, slot=lambda f=fps: self._set_fps(f))
        m.exec(self._menu_below(self.fps_lbl))

    def _set_fps(self, fps):
        try:
            rt.frameRate = fps
            self._set_status(f"{fps} fps", "#70aa70")
        except Exception as e:
            self._set_status("FPS Error", "#e06060"); print(f"[STM] fps: {e}")

    # ── OPEN ▾ / SAVE ▾ ──────────────────────────────────────────────────────
    def _fill_open_menu(self):
        m = self._open_menu; m.clear()
        scene_dir = self._task_dir(_cfg()["sub_projects"])
        files = []
        if scene_dir and os.path.isdir(scene_dir):
            files = sorted((f for f in os.listdir(scene_dir) if f.lower().endswith(".max")),
                           key=lambda f: os.path.getmtime(os.path.join(scene_dir, f)), reverse=True)
        if not files:
            menu_item(m, "No scenes in this task yet", enabled=False); return
        self._menu_header(m, "Recent in this task")
        current = str(rt.maxFileName)
        for f in files[:12]:
            full = os.path.join(scene_dir, f)
            when = datetime.fromtimestamp(os.path.getmtime(full)).strftime("%d %b %H:%M")
            menu_choice(m, f, G_CUBE, when, f == current, tip=full, slot=lambda p=full: self._load_scene(p))

    def _load_scene(self, path):
        try:
            if hasattr(rt, "checkForSave") and rt.checkForSave() is False:
                return                               # the user cancelled "save changes?"
            rt.loadMaxFile(path, useFileUnits=True, quiet=False)
            self._set_status("File loaded", "#70aa70")
        except Exception as e:
            self._set_status("Open Error", "#e06060"); print(f"[STM] open: {e}")

    def _next_scene_path(self):
        """Path of the next version: <task>/<projects>/<shot>_<task>_v###.max"""
        _, _, shot, task = self._sel()
        scene_dir = self._task_dir(_cfg()["sub_projects"])
        if not scene_dir: return None
        task_clean = task.split("_", 1)[-1] if "_" in task else task
        base_name  = f"{shot}_{task_clean}"
        rx = re.compile(r'^' + re.escape(base_name) + r'_v(\d+)\.max$', re.IGNORECASE)
        max_ver = 0
        if os.path.isdir(scene_dir):
            for f in os.listdir(scene_dir):
                mm = rx.match(f)
                if mm: max_ver = max(max_ver, int(mm.group(1)))
        return os.path.join(scene_dir, f"{base_name}_v{max_ver + 1:03d}.max")

    def _fill_save_menu(self):
        m = self._save_menu; m.clear()
        nxt = self._next_scene_path()
        if not nxt:
            menu_item(m, "Select a task first", enabled=False); return
        menu_section(m, "Quick save", first=True)
        menu_item(m, "Save next version now", G_SAVE, hint=os.path.basename(nxt), tip=nxt, bold=True,
                  slot=self._quick_save_next)

    def _quick_save_next(self):
        nxt = self._next_scene_path()
        if not nxt: return
        try:
            os.makedirs(os.path.dirname(nxt), exist_ok=True)
            rt.saveMaxFile(nxt)
            ver = re.search(r'_v(\d+)\.max$', nxt).group(1)
            self._set_status(f"Saved v{ver}", "#70aa70", nxt)
        except Exception as e:
            self._set_status("Save Error", "#e06060"); print(f"[STM] save: {e}")

    # ── status history ───────────────────────────────────────────────────────
    def _show_status_log(self):
        m = styled_menu(self)
        menu_section(m, "Last actions", accent="#9a9a9a", first=True)
        if not self._status_log:
            menu_item(m, "No actions yet", enabled=False)
        for t, text, col, detail in reversed(self._status_log):
            a = m.addAction(dot_icon(col), f"{text}\t{t}")
            if detail:
                a.setToolTip(f"{detail}\nClick to copy")
                a.triggered.connect(lambda c=False, d=detail: QtWidgets.QApplication.clipboard().setText(d))
        m.exec(self._menu_below(self.status_lbl))

    # ── GET highlighted when the file is in another shot/task ────────────────
    def _update_get_attention(self):
        try:
            info = self._parse_pipeline_path(rt.maxFilePath) if str(rt.maxFilePath) else None
        except Exception:
            info = None
        want = False
        if info:
            project, seq, shot, task = self._sel()
            here = (info["project"], info["seq"], info["shot"], info["task"] or task)
            want = tuple(str(x or "").lower() for x in here) != \
                   tuple(str(x or "").lower() for x in (project, seq, shot, task))
        if bool(self.get_btn.property("attention")) != want:
            self.get_btn.setProperty("attention", want)
            self.get_btn.style().unpolish(self.get_btn); self.get_btn.style().polish(self.get_btn)
            base = "GET — fills Project / Sequence / Shot / Task from the open file's folder"
            self.get_btn.setToolTip(base + ("\n\n⚠ The open file is in a different shot/task than the dropdowns"
                                            if want else ""))

    # ── script runner ─────────────────────────────────────────────────────────
    def _run_smart_script(self, path):
        if not os.path.exists(path):
            self._set_status("Not found", "#e06060"); return
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".ms", ".mse"):
                rt.fileIn(path); self._set_status("Loaded", "#70aa70")
            elif ext == ".py":
                raw = open(path, "rb").read()
                try:    src = raw.decode("utf-8")
                except UnicodeDecodeError: src = raw.decode("cp1252")
                ctx = {"__name__": "__main__", "__file__": path, "rt": rt, "os": os}
                exec(compile(src, path, "exec"), ctx)
                # Keep the namespace alive: parentless top-level windows
                # (e.g. StudioLibrary: window = ...) would be destroyed by GC
                if not hasattr(self, "_script_ctx"): self._script_ctx = {}
                self._script_ctx[path] = ctx
                self._set_status("Loaded", "#70aa70")
        except Exception as e:
            import traceback
            self._set_status("Error", "#e06060"); print(f"STM Error in {os.path.basename(path)}:")
            traceback.print_exc()

    def eventFilter(self, obj, event):
        if obj is getattr(self, "status_lbl", None) and event.type() == QtCore.QEvent.MouseButtonPress:
            self._show_status_log(); return True
        if obj is self.film_spin:
            if event.type() == QtCore.QEvent.FocusIn:  self.sync_timer.stop()
            elif event.type() == QtCore.QEvent.FocusOut: self.sync_timer.start(500)
        return super().eventFilter(obj, event)

    # ── res ───────────────────────────────────────────────────────────────────
    def _res_set(self, w, h):
        """Apply W and H atomically, always even numbers, no loops."""
        w = w if w % 2 == 0 else w - 1
        h = h if h % 2 == 0 else h - 1
        w = max(2, w); h = max(2, h)
        self._syncing_from_max = True
        self.res_w.blockSignals(True); self.res_h.blockSignals(True)
        self.res_w.setValue(w); self.res_h.setValue(h)
        self.res_w.blockSignals(False); self.res_h.blockSignals(False)
        self._syncing_from_max = False
        if self.res_lock_btn.isChecked():
            self._lock_ratio = w / h if h else 1.0
        self._write_res_to_max()
        self.res_note.setText(self._res_label(w, h))

    def _res_label(self, w, h):
        """Name of the matching saved preset; else the standard one; else empty."""
        m = next((p for p in self.state.get("res_presets", []) if p['w'] == w and p['h'] == h), None)
        if m: return m.get('n', "")
        return next((n for n, bw, bh in BUILTIN_RES if (bw, bh) == (w, h)), "")

    def _film_label(self, v):
        m = next((p for p in self.state.get("film_presets", []) if abs(p['v'] - v) < 0.001), None)
        if m: return m.get('n', "")
        return next((n for n, bv in BUILTIN_FILM if abs(bv - v) < 0.001), "")

    def _update_aspect(self):
        w, h = self.res_w.value(), self.res_h.value()
        txt = f"{w / h:.2f}" if h else "—"
        if self.res_aspect.text() != txt: self.res_aspect.setText(txt)

    def _preset_actions(self, m, kind):
        """'This size' section of the res / film menus: save the label, delete the saved preset."""
        if kind == "res":
            n, saved = self.res_note.text().strip(), self._res_saved()
            value = f"{self.res_w.value()} × {self.res_h.value()}"
            save, delete = self._manual_save_res, self._delete_res_preset
            act = self.res_save_act
        else:
            n, saved = self.film_note.text().strip(), self._film_saved()
            value = f"{self.film_spin.value():.2f} mm"
            save, delete = self._manual_save_film, self._delete_film_preset
            act = self.film_save_act
        self._refresh_save_acts()
        if not act.isVisible() and not saved:
            return                          # a standard preset with its own name: nothing to save or delete
        self._menu_header(m, "This " + ("size" if kind == "res" else "film width"))
        if act.isVisible():
            menu_item(m, f"Save as “{n}”", G_SAVE, accent=IC_ACCENT2, hint=value, slot=save)
        elif not n:
            menu_item(m, "Type a label in the field to save it", G_SAVE, enabled=False)
        if saved:
            menu_item(m, f"Delete preset “{saved.get('n', '') or value}”", G_TRASH, accent="#c07a7a", hint=value, slot=delete)

    def _res_multiply_2(self):
        self._res_set(self.res_w.value() * 2, self.res_h.value() * 2)

    def _res_divide_2(self):
        self._res_set(self.res_w.value() // 2, self.res_h.value() // 2)

    def _on_lock_toggled(self, locked):
        self.res_lock_btn.setIcon(self._ic_lock if locked else self._ic_unlock)
        if locked:
            h = self.res_h.value()
            self._lock_ratio = self.res_w.value() / h if h else 1.0

    def _on_res_w_change(self):
        if self.res_w.signalsBlocked() or getattr(self, '_res_updating', False) or getattr(self, '_syncing_from_max', False): return
        if self.res_lock_btn.isChecked() and getattr(self, '_lock_ratio', None):
            self._res_updating = True
            new_h = max(1, round(self.res_w.value() / self._lock_ratio))
            self.res_h.blockSignals(True)
            self.res_h.setValue(new_h)
            self.res_h.blockSignals(False)
            self._res_updating = False
        self._on_res_ui_change()

    def _on_res_h_change(self):
        if self.res_h.signalsBlocked() or getattr(self, '_res_updating', False) or getattr(self, '_syncing_from_max', False): return
        if self.res_lock_btn.isChecked() and getattr(self, '_lock_ratio', None):
            self._res_updating = True
            new_w = max(1, round(self.res_h.value() * self._lock_ratio))
            self.res_w.blockSignals(True)
            self.res_w.setValue(new_w)
            self.res_w.blockSignals(False)
            self._res_updating = False
        self._on_res_ui_change()

    def _on_res_ui_change(self):
        self._update_aspect()
        if self.res_w.signalsBlocked(): return
        self._write_res_to_max()
        self.res_note.setText(self._res_label(self.res_w.value(), self.res_h.value()))

    def _res_saved(self):
        """The saved preset for the current W × H, or None."""
        w, h = self.res_w.value(), self.res_h.value()
        return next((p for p in self.state.get("res_presets", []) if p['w'] == w and p['h'] == h), None)

    def _film_saved(self):
        v = self.film_spin.value()
        return next((p for p in self.state.get("film_presets", []) if abs(p['v'] - v) < 0.001), None)

    def _refresh_save_acts(self, *a):
        """The 💾 inside the fields shows only when there is something new to save."""
        if not hasattr(self, "film_save_act"): return
        n = self.res_note.text().strip(); p = self._res_saved()
        self.res_save_act.setVisible(bool(n) and not (p and p.get('n', "") == n)
                                     and not any(b[0] == n and (b[1], b[2]) == (self.res_w.value(), self.res_h.value()) for b in BUILTIN_RES))
        n = self.film_note.text().strip(); p = self._film_saved()
        self.film_save_act.setVisible(bool(n) and not (p and p.get('n', "") == n)
                                      and not any(b[0] == n and abs(b[1] - self.film_spin.value()) < 0.001 for b in BUILTIN_FILM))

    def _manual_save_res(self):
        w,h,n = self.res_w.value(), self.res_h.value(), self.res_note.text()
        pl = self.state.get("res_presets",[]); ex = next((p for p in pl if p['w']==w and p['h']==h), None)
        if ex: ex['n']=n
        else: pl.insert(0,{"w":w,"h":h,"n":n})
        self.state["res_presets"] = pl[:30]; save_state({"res_presets": self.state["res_presets"]}); self._set_status("Saved")
        self._refresh_save_acts()

    def _delete_res_preset(self):
        w,h = self.res_w.value(), self.res_h.value()
        pl  = self.state.get("res_presets",[])
        match = next((p for p in pl if p['w']==w and p['h']==h), None)
        if not match: return
        label = f"{w} × {h}   {match.get('n','')}"
        if QtWidgets.QMessageBox.question(self, "Delete Preset",
                f"Delete resolution preset:\n{label}?",
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        nl = [p for p in pl if not(p['w']==w and p['h']==h)]
        self.state["res_presets"]=nl; save_state({"res_presets":nl})
        self.res_note.clear(); self._set_status("Deleted")

    @staticmethod
    def _menu_header(m, text):
        """Section header in a menu. addSection() depends on the Windows style
        and sometimes skips the text; a disabled action looks the same everywhere."""
        if m.actions(): m.addSeparator()
        return menu_section(m, text, first=not m.actions())

    def _menu_below(self, widget):
        return widget.mapToGlobal(QtCore.QPoint(0, widget.height()))

    def _show_res_menu(self):
        m = styled_menu(self); presets = self.state.get("res_presets",[])
        cur = (self.res_w.value(), self.res_h.value())
        w, h = cur
        self._menu_header(m, "Scale")
        menu_item(m, "Double  ×2", G_GROW, hint=f"{w * 2} × {h * 2}", slot=self._res_multiply_2)
        menu_item(m, "Half  ½", G_SHRINK, hint=f"{w // 2} × {h // 2}", slot=self._res_divide_2)
        self._preset_actions(m, "res")
        self._menu_header(m, "Saved")
        if presets:
            for p in presets:
                menu_choice(m, p['n'] or "(no label)", G_RES, f"{p['w']} × {p['h']}", (p['w'], p['h']) == cur,
                            slot=lambda x=p: self._apply_res(x), accent=IC_ACCENT2)
        else: menu_item(m, "None yet — type a label and press Save", enabled=False)
        self._menu_header(m, "Standard")
        for name, w, h in BUILTIN_RES:
            menu_choice(m, name, G_RES, f"{w} × {h}", (w, h) == cur,
                        slot=lambda x={"w": w, "h": h, "n": name}: self._apply_res(x))
        m.exec(self._menu_below(self.res_note))

    def _apply_res(self, p):
        # Block both signals to apply W and H in one go without cascading
        self.res_w.blockSignals(True)
        self.res_h.blockSignals(True)
        self.res_w.setValue(p['w'])
        self.res_h.setValue(p['h'])
        self.res_w.blockSignals(False)
        self.res_h.blockSignals(False)
        self.res_note.setText(p.get('n', ""))
        self._update_aspect()
        # If the lock is on, update the ratio to the new preset
        if self.res_lock_btn.isChecked():
            self._lock_ratio = p['w'] / p['h'] if p['h'] else 1.0
        self._write_res_to_max()

    # ── film ──────────────────────────────────────────────────────────────────
    def _on_film_ui_change(self):
        if self.film_spin.signalsBlocked(): return
        self.film_note.setText(self._film_label(self.film_spin.value()))

    def _manual_save_film(self):
        v,n = self.film_spin.value(), self.film_note.text()
        pl = self.state.get("film_presets",[]); ex = next((p for p in pl if abs(p['v']-v)<0.001), None)
        if ex: ex['n']=n
        else: pl.insert(0,{"v":v,"n":n})
        self.state["film_presets"] = pl[:30]; save_state({"film_presets": self.state["film_presets"]}); self._set_status("Saved")
        self._refresh_save_acts()

    def _delete_film_preset(self):
        v  = self.film_spin.value()
        pl = self.state.get("film_presets",[])
        match = next((p for p in pl if abs(p['v']-v)<0.001), None)
        if not match: return
        label = f"{v} mm   {match.get('n','')}"
        if QtWidgets.QMessageBox.question(self, "Delete Preset",
                f"Delete film size preset:\n{label}?",
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
            return
        nl = [p for p in pl if abs(p['v']-v)>0.001]
        self.state["film_presets"]=nl; save_state({"film_presets":nl})
        self.film_note.clear(); self._set_status("Deleted")

    def _show_film_menu(self):
        m = styled_menu(self); presets = self.state.get("film_presets",[])
        cur = self.film_spin.value()
        self._preset_actions(m, "film")
        self._menu_header(m, "Saved")
        if presets:
            for p in presets:
                menu_choice(m, p['n'] or "(no label)", G_SENSOR, f"{p['v']:.2f} mm", abs(p['v'] - cur) < 0.001,
                            slot=lambda x=p: self._apply_film(x), accent=IC_ACCENT2)
        else: menu_item(m, "None yet — type a label and press Save", enabled=False)
        self._menu_header(m, "Camera sensors (width)")
        for name, v in BUILTIN_FILM:
            menu_choice(m, name, G_SENSOR, f"{v:.2f} mm", abs(v - cur) < 0.001,
                        slot=lambda x={"v": v, "n": name}: self._apply_film(x))
        m.exec(self._menu_below(self.film_note))

    def _apply_film(self, p):
        self.film_spin.setValue(p['v']); self.film_note.setText(p.get('n',"")); self._write_film_to_max()

    # ── pipeline — original logic transplanted 100% ──────────────────────────
    def _on_project_changed(self, project_name):
        """On project change, update the Max root and handle the 3D folder."""
        if not project_name: return
        cfg          = _cfg()
        base         = get_pipeline_base()
        base_project = os.path.join(base, f"{cfg['project_prefix']}{project_name}")
        path_3d      = os.path.join(base_project, "3D")
        if not os.path.exists(path_3d):
            res = QtWidgets.QMessageBox.question(self, "Create Structure",
                f"Folder '3D' not found in {project_name}.\nDo you want to create it?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
            if res == QtWidgets.QMessageBox.Yes:
                os.makedirs(path_3d, exist_ok=True)
        if os.path.exists(path_3d):
            rt.pathConfig.setCurrentProjectFolder(path_3d)
        self._populate_sequences()

    def _populate_projects(self):
        self.project_cb.blockSignals(True)
        self.project_cb.clear()
        cfg          = _cfg()
        prefix       = cfg.get("project_prefix", "VFX-")
        base         = get_pipeline_base()

        # Current project name if one is loaded
        current_project_name = ""
        current_root = get_project_root()
        if current_root:
            parts = current_root.split(os.sep)
            for part in reversed(parts):
                if part.startswith(prefix):
                    current_project_name = part.replace(prefix, "")
                    break

        for d in safe_listdir(base):
            if d.startswith(prefix) and os.path.isdir(os.path.join(base, d)):
                self.project_cb.addItem(d.replace(prefix, ""))

        initial = self.state.get("project", current_project_name)
        if initial: self.project_cb.setCurrentText(initial)
        self.project_cb.blockSignals(False)
        # Fire the chain only once with the final project
        self._on_project_changed(self.project_cb.currentText())

    def _populate_sequences(self):
        self.sequence_cb.blockSignals(True)
        self.sequence_cb.clear()
        project = self.project_cb.currentText()
        cfg     = _cfg()
        if not project:
            self.sequence_cb.blockSignals(False); self._populate_shots(); return
        proj_path = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}")
        exclude   = get_seq_exclude()
        for d in safe_listdir(proj_path):
            if d.upper() in exclude: continue
            if d and d[0].isdigit() and os.path.isdir(os.path.join(proj_path, d)):
                self.sequence_cb.addItem(d)
        if "sequence" in self.state: self.sequence_cb.setCurrentText(self.state["sequence"])
        self.sequence_cb.blockSignals(False)
        self._populate_shots()

    def _populate_shots(self):
        self.shot_cb.blockSignals(True)
        self.shot_cb.clear()
        project = self.project_cb.currentText()
        seq     = self.sequence_cb.currentText()
        cfg     = _cfg()
        if not all([project, seq]):
            self.shot_cb.blockSignals(False); self._refresh_tasks(); return
        seq_path = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}", seq)
        for d in safe_listdir(seq_path):
            if os.path.isdir(os.path.join(seq_path, d)) and d.startswith(f"{project}_"):
                self.shot_cb.addItem(d, d)
        if "shot" in self.state:
            for i in range(self.shot_cb.count()):
                if self.state["shot"] == self.shot_cb.itemData(i):
                    self.shot_cb.setCurrentIndex(i); break
        self.shot_cb.blockSignals(False)
        self._refresh_tasks()

    def _refresh_tasks(self):
        self.task_cb.clear()
        project   = self.project_cb.currentText()
        seq       = self.sequence_cb.currentText()
        idx       = self.shot_cb.currentIndex()
        shot_full = self.shot_cb.itemData(idx) if idx >= 0 else None
        cfg       = _cfg()
        if project and seq and shot_full:
            base3d = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}", seq, shot_full, "3D")
            if os.path.isdir(base3d):
                self.task_cb.addItems([d for d in safe_listdir(base3d) if os.path.isdir(os.path.join(base3d, d))])
        if "task" in self.state and self.task_cb.count() > 0:
            self.task_cb.setCurrentText(self.state["task"])

    @staticmethod
    def _parse_pipeline_path(folder):
        """...\\VFX-XXX\\seq\\shot\\3D\\task\\... → dict(project, seq, shot, task) or None."""
        prefix = _cfg()["project_prefix"]
        parts  = [p for p in str(folder).replace("/", "\\").split("\\") if p]
        idx = next((i for i, p in enumerate(parts) if p.startswith(prefix)), None)
        if idx is None or len(parts) <= idx + 2: return None
        return {
            "project": parts[idx][len(prefix):],
            "seq":     parts[idx + 1],
            "shot":    parts[idx + 2],
            # Windows is case-insensitive: "3D" == "3d"
            "task":    parts[idx + 4] if len(parts) > idx + 4 and parts[idx + 3].lower() == "3d" else "",
        }

    def _get_pipeline_from_path(self):
        """GET: read rt.maxFilePath and set the 4 dropdowns."""
        try:
            info = self._parse_pipeline_path(rt.maxFilePath)
            if info is None: return
            project, seq, shot, task = info["project"], info["seq"], info["shot"], info["task"]
            if self.project_cb.findText(project) < 0:
                self._set_status("Project not listed", "#e06060"); return
            self.project_cb.setCurrentText(project)
            self.sequence_cb.setCurrentText(seq)
            for i in range(self.shot_cb.count()):
                if shot == self.shot_cb.itemData(i):
                    self.shot_cb.setCurrentIndex(i); break
            if task: self.task_cb.setCurrentText(task)
            self._set_status("GET OK", "#70aa70")
        except Exception as e:
            self._set_status("GET Error", "#e06060")
            print(f"STM GET error: {e}")

    # ── project paths ─────────────────────────────────────────────────────────
    # Max does NOT store Project Paths inside the .max (they belong to the session / .mxp).
    # Set Paths also stores them in the rootNode AppData, and on file open
    # (_on_file_opened) they are re-applied. Only affects files where Set Paths was used.
    _PATH_KEYS = ("scene", "image", "preview", "renderoutput", "import", "export")

    @staticmethod
    def _apply_path_dirs(dirs):
        for key in StudioToolbar._PATH_KEYS:
            if key in dirs:
                try: rt.pathConfig.setDir(rt.name(key), dirs[key])
                except Exception as e: print(f"[STM Paths] {key}: {e}")

    def set_paths_only(self):
        try:
            project = self.project_cb.currentText()
            seq     = self.sequence_cb.currentText()
            idx     = self.shot_cb.currentIndex()
            shot    = self.shot_cb.itemData(idx) if idx >= 0 else None
            task    = self.task_cb.currentText()
            if not all([project, seq, shot, task]): return
            cfg     = _cfg()
            sub_p   = cfg["sub_projects"]
            sub_r   = cfg["sub_review"]
            sub_pub = cfg["sub_publish"]
            task_rel = f"..\\{seq}\\{shot}\\3D\\{task}"
            dirs = {
                "scene":        f"{task_rel}\\{sub_p}",
                "image":        f"{task_rel}\\{sub_p}\\textures",
                "preview":      f"{task_rel}\\{sub_r}",
                "renderoutput": f"{task_rel}\\{sub_pub}",
                "export":       f"{task_rel}\\{sub_pub}",   # export → publish (same as render)
            }
            # import path — only if the task has an "import" folder
            if "import" in get_task_projects_subs(task):
                dirs["import"] = f"{task_rel}\\{sub_p}\\import"
            self._apply_path_dirs(dirs)

            # Store inside the .max to restore them when the file is reopened
            project_folder = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}", "3D")
            try:
                rt.setAppData(rt.rootNode, STM_APPDATA_PATHS, json.dumps({
                    "project": project, "seq": seq, "shot": shot, "task": task,
                    "project_folder": project_folder, "dirs": dirs}))
            except Exception as e:
                print(f"[STM Paths] store in file: {e}")

            save_state({"project": project, "sequence": seq, "shot": shot, "task": task})
            self._set_status("Paths set", "#70aa70", self._task_dir())
        except Exception as e:
            self._set_status("PATH Error", "#e06060"); print(e)

    def _restore_paths_from_file(self):
        """If the open .max has paths stored by Set Paths, re-apply them.
        Only if the file is still in the same project/seq/shot/task they were saved for:
        if it was copied or Saved As to another shot, they are ignored.
        Returns "restored", "skipped" or None (no stored paths)."""
        try:
            raw = rt.getAppData(rt.rootNode, STM_APPDATA_PATHS)
            if not raw: return None
            data = json.loads(str(raw))

            stored = {k: data.get(k) for k in ("project", "seq", "shot", "task")}
            if not all(stored.values()):
                # v2.5.39 marker (no shot/task): infer them from the stored scene path
                rel = data.get("dirs", {}).get("scene", "")
                bits = [b for b in rel.split("\\") if b and b != ".."]
                pf_bits = [b for b in data.get("project_folder", "").replace("/", "\\").split("\\") if b]
                proj = pf_bits[-2] if len(pf_bits) >= 2 else ""      # T:\VFX-MOR\3D → VFX-MOR
                prefix = _cfg()["project_prefix"]
                if len(bits) >= 4 and bits[2].lower() == "3d" and proj.startswith(prefix):
                    stored = {"project": proj[len(prefix):], "seq": bits[0],
                              "shot": bits[1], "task": bits[3]}
            here = self._parse_pipeline_path(rt.maxFilePath) or {}
            # project/seq/shot must always match; task only if the file
            # is inside a task folder. Case-insensitive comparison (Windows).
            keys = ["project", "seq", "shot"] + (["task"] if here.get("task") else [])
            same = lambda k: str(stored.get(k) or "").lower() == str(here.get(k) or "").lower()
            if not here or not all(same(k) for k in keys):
                print(f"[STM Paths] skipped — saved for {stored}, file is in {here or 'a non-pipeline folder'}")
                return "skipped"

            proj = data.get("project_folder", "")
            if proj and os.path.isdir(proj):
                rt.pathConfig.setCurrentProjectFolder(proj)
            self._apply_path_dirs(data.get("dirs", {}))
            return "restored"
        except Exception as e:
            print(f"[STM Paths] restore: {e}")
            return None

    def _on_file_opened(self):
        """filePostOpen callback: GET the dropdowns + restore paths stored in the file."""
        self._get_pipeline_from_path()
        result = self._restore_paths_from_file()
        if result == "restored":
            self._set_status("Paths restored", "#70aa70")
        elif result == "skipped":
            self._set_status("Paths skipped", "#d4a017")

    def set_save_only(self):
        try:
            project = self.project_cb.currentText()
            seq     = self.sequence_cb.currentText()
            idx     = self.shot_cb.currentIndex()
            shot    = self.shot_cb.itemData(idx) if idx >= 0 else None
            task    = self.task_cb.currentText()
            if not all([project, seq, shot, task]): return
            cfg          = _cfg()
            publish_base = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}",
                                        seq, shot, "3D", task, cfg["sub_publish"])
            task_clean  = task.split("_", 1)[-1] if "_" in task else task
            current_max = str(rt.maxFileName)
            raw_name    = os.path.splitext(current_max)[0] if current_max else ""

            # Base name without _vXXX: dropdowns (SHOT NAME) or the open Max file
            if self.shotname_chk.isChecked() or not raw_name:
                prefix = f"{shot}_{task_clean}"
            else:
                m = re.match(r'^(.+?)(_v\d+)?$', raw_name)
                prefix = m.group(1) if m else raw_name

            # Version: always the one from the open Max file
            mv_file = re.search(r'_v(\d+)$', raw_name)
            file_ver, pad = (int(mv_file.group(1)), len(mv_file.group(1))) if mv_file else (1, 3)
            folder_name = f"{prefix}_v{file_ver:0{pad}d}"

            # If that version already has renders, ask instead of silently overwriting
            target = os.path.join(publish_base, folder_name)
            if os.path.isdir(target) and any(os.scandir(target)):
                box = QtWidgets.QMessageBox(self)
                box.setWindowTitle("Set Render")
                box.setText(f"{folder_name} already has renders.")
                box.setInformativeText("Overwrite them, or render to the next free version?")
                b_over = box.addButton("Overwrite", QtWidgets.QMessageBox.DestructiveRole)
                b_new  = box.addButton("New version", QtWidgets.QMessageBox.AcceptRole)
                box.addButton(QtWidgets.QMessageBox.Cancel)
                box.setDefaultButton(b_new)
                box.exec()
                if box.clickedButton() is b_new:
                    rx = re.compile(r'^' + re.escape(prefix) + r'_v(\d+)$', re.IGNORECASE)
                    used = [int(m.group(1)) for d in os.listdir(publish_base) if (m := rx.match(d))]
                    folder_name = f"{prefix}_v{max(used + [file_ver]) + 1:0{pad}d}"
                elif box.clickedButton() is not b_over:
                    self._set_status("Cancelled"); return

            pub_dir  = os.path.join(publish_base, folder_name)
            exr_name = f"{folder_name}{cfg.get('render_sep', '_')}.exr"
            os.makedirs(pub_dir, exist_ok=True)
            rt.rendSaveFile       = True
            rt.rendOutputFilename = os.path.join(pub_dir, exr_name)
            extra = self._set_renderer_outputs(pub_dir, folder_name, cfg.get('render_sep', '_'))
            self._set_status("Render set" + (f" +{extra}" if extra else ""), "#70aa70",
                             os.path.join(pub_dir, exr_name))
        except Exception as e:
            self._set_status("SET RENDER Error", "#e06060"); print(e)

    def _set_renderer_outputs(self, pub_dir, base, sep):
        """Point the outputs the renderer writes on its own to publish.
        Only updates paths of outputs ALREADY enabled — never turns anything on.
        Returns how many extra outputs were updated (for the status)."""
        done = []
        r = rt.renderers.current
        rclass = str(rt.classOf(r)).lower()

        # Max Render Elements (V-Ray, Corona, Scanline, Arnold legacy…)
        try:
            mgr = rt.maxOps.GetCurRenderElementMgr()
            for i in range(mgr.NumRenderElements()):
                el = mgr.GetRenderElement(i)
                if not el.enabled: continue
                el_name = re.sub(r'[\\/:*?"<>|\s]+', '_', str(el.elementName)).strip("_")
                mgr.SetRenderElementFilename(i, os.path.join(pub_dir, f"{base}_{el_name}{sep}.exr"))
                done.append(f"elem:{el_name}")
        except Exception as e:
            print(f"[STM Render] elements: {e}")

        # V-Ray VFB: Raw image file and Separate render channels
        if "v_ray" in rclass or "vray" in rclass:
            try:
                if getattr(r, "output_saveRawFile", False):
                    r.output_rawFileName = os.path.join(pub_dir, f"{base}{sep}.exr")
                    done.append("vray:raw")
                if getattr(r, "output_splitgbuffer", False):
                    r.output_splitfilename = os.path.join(pub_dir, f"{base}{sep}.exr")
                    done.append("vray:split")
            except Exception as e:
                print(f"[STM Render] V-Ray: {e}")

        # Arnold: AOV Manager output folder
        if "arnold" in rclass:
            try:
                aov = r.AOVManager
                if aov is not None and hasattr(aov, "outputPath"):
                    aov.outputPath = pub_dir
                    done.append("arnold:aov")
            except Exception as e:
                print(f"[STM Render] Arnold: {e}")

        if done: print(f"[STM Render] {rclass} → {pub_dir}  ({', '.join(done)})")
        return len(done)

    def open_scene_dialog(self):
        project  = self.project_cb.currentText()
        seq      = self.sequence_cb.currentText()
        idx      = self.shot_cb.currentIndex()
        shot     = self.shot_cb.itemData(idx) if idx >= 0 else None
        task     = self.task_cb.currentText()
        if not all([project, seq, shot, task]):
            self._set_status("Select Task first", "#e06060"); return
        cfg       = _cfg()
        root      = get_project_root()
        scene_dir = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}",
                                 seq, shot, "3D", task, cfg["sub_projects"]).replace("\\", "/")
        if not os.path.exists(scene_dir):
            QtWidgets.QMessageBox.warning(self, "Path Error", f"Folder not found:\n{scene_dir}"); return
        f = rt.getOpenFileName(caption="Open Max Scene", filename=scene_dir + "/", types="3ds Max(*.max)|*.max")
        if f:
            self._load_scene(f)

    def save_scene_dialog(self):
        """Open the Max Save dialog in the task folder with the versioned name ready."""
        project = self.project_cb.currentText()
        seq     = self.sequence_cb.currentText()
        idx     = self.shot_cb.currentIndex()
        shot    = self.shot_cb.itemData(idx) if idx >= 0 else None
        task    = self.task_cb.currentText()
        if not all([project, seq, shot, task]):
            self._set_status("Select Task first", "#e06060"); return
        cfg       = _cfg()
        scene_dir = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}",
                                 seq, shot, "3D", task, cfg["sub_projects"])
        os.makedirs(scene_dir, exist_ok=True)
        # Compute versioned name: find the latest existing _vXXX
        task_clean = task.split("_", 1)[-1] if "_" in task else task
        base_name  = f"{shot}_{task_clean}"
        rx         = re.compile(r'^' + re.escape(base_name) + r'_v(\d+)\.max$', re.IGNORECASE)
        max_ver    = 0
        for f in os.listdir(scene_dir):
            m = rx.match(f)
            if m: max_ver = max(max_ver, int(m.group(1)))
        next_ver   = max_ver + 1
        filename   = f"{base_name}_v{next_ver:03d}.max"
        full_path  = os.path.join(scene_dir, filename).replace(os.sep, "/")
        # Open the Max Save dialog with the name ready — the user clicks Save
        f = rt.getSaveFileName(
            caption="Save Max Scene",
            filename=full_path,
            types="3ds Max(*.max)|*.max"
        )
        if f:
            rt.saveMaxFile(f)
            self._set_status("Saved", "#70aa70", f)

    def show_task_menu(self):
        project  = self.project_cb.currentText()
        seq      = self.sequence_cb.currentText()
        idx      = self.shot_cb.currentIndex()
        shot     = self.shot_cb.itemData(idx) if idx >= 0 else None
        if not all([project, seq, shot]): return
        cfg       = _cfg()
        root      = get_project_root()
        base_path = os.path.join(get_pipeline_base(), f"{cfg['project_prefix']}{project}", seq, shot, "3D")
        os.makedirs(base_path, exist_ok=True)
        existing  = safe_listdir(base_path)
        menu      = styled_menu(self)
        menu_section(menu, f"New task in {shot}", first=True)
        n = 0
        for t in get_tasks_template():
            if t not in existing:
                menu_item(menu, t, G_PLUS, slot=lambda tt=t, bp=base_path: self._create_task_folder(bp, tt)); n += 1
        if not n:
            menu_item(menu, "Every task of the template is already there", enabled=False)
        menu.exec(self._menu_below(self.add_btn))

    def _create_task_folder(self, base_path, task):
        task_path    = os.path.join(base_path, task)
        subs         = get_subfolders()
        proj_sub     = subs[0] if subs else "1_projects"
        proj_subs    = get_task_projects_subs(task)

        # Create subfolders inside projects/ for this specific task
        for ps in proj_subs:
            os.makedirs(os.path.join(task_path, proj_sub, ps), exist_ok=True)
        # If there were none, still create the projects/ folder
        if not proj_subs:
            os.makedirs(os.path.join(task_path, proj_sub), exist_ok=True)

        # Create the other subfolders (review, publish, extras)
        for sub in subs[1:]:
            os.makedirs(os.path.join(task_path, sub), exist_ok=True)

        self._refresh_tasks()
        self.task_cb.setCurrentText(task)

    def confirm_and_reset_paths(self):
        if QtWidgets.QMessageBox.warning(self, "Reset Paths",
                "Reset all project paths back to 3ds Max defaults?",
                QtWidgets.QMessageBox.Ok|QtWidgets.QMessageBox.Cancel) == QtWidgets.QMessageBox.Ok:
            rt.pathConfig.setDir(rt.name('scene'),        ".\\scenes")
            rt.pathConfig.setDir(rt.name('image'),        ".\\sceneassets\\images")
            rt.pathConfig.setDir(rt.name('preview'),      ".\\previews")
            rt.pathConfig.setDir(rt.name('renderoutput'), ".\\renderoutput")
            try: rt.pathConfig.setDir(rt.name('import'), ".\\import")
            except: pass
            try: rt.pathConfig.setDir(rt.name('export'), ".\\export")
            except: pass
            rt.rendOutputFilename = ""; rt.rendSaveFile = False
            try: rt.deleteAppData(rt.rootNode, STM_APPDATA_PATHS)   # the file stops restoring paths
            except: pass
            self._set_status("Reset")

    def _write_res_to_max(self):
        rt.renderWidth, rt.renderHeight = self.res_w.value(), self.res_h.value()

    def _write_film_to_max(self):
        val = self.film_spin.value()
        try:
            if   self._current_source == "Standard": rt.SetRendApertureWidth(val)
            elif self._current_source == "VRayCam" and self._current_obj: self._current_obj.film_width    = val
            elif self._current_source == "PhysCam" and self._current_obj: self._current_obj.film_width_mm = val
        except: pass

    def _master_sync(self):
        try:
            if not self.res_w.hasFocus() and not self.res_h.hasFocus():
                mw, mh = int(rt.renderWidth), int(rt.renderHeight)
                if self.res_w.value() != mw or self.res_h.value() != mh:
                    self._syncing_from_max = True
                    self.res_w.blockSignals(True); self.res_h.blockSignals(True)
                    self.res_w.setValue(mw); self.res_h.setValue(mh)
                    self.res_w.blockSignals(False); self.res_h.blockSignals(False)
                    self._syncing_from_max = False
                    # Update only the note, without writing back to Max
                    self.res_note.setText(self._res_label(mw, mh))
            self._update_aspect()
            self._update_get_attention()
            val,source,color = None,"Standard", MX_TEXT_DIM
            sel = rt.selection
            if len(sel)==1:
                obj = sel[0]
                if   hasattr(obj,'film_width') and not hasattr(obj,'film_width_mm'):
                    val,source,color = obj.film_width,    "VRayCam", "#d4a017"
                elif hasattr(obj,'film_width_mm'):
                    val,source,color = obj.film_width_mm, "PhysCam", "#4ec9c9"
            if val is None: val = rt.GetRendApertureWidth()
            if val is not None and not self.film_spin.hasFocus():
                if abs(self.film_spin.value()-float(val))>0.001:
                    self.film_spin.blockSignals(True); self.film_spin.setValue(float(val)); self.film_spin.blockSignals(False)
                    self._on_film_ui_change()
            self.film_lbl.setText(f"FILM · {source.upper()}")
            self.film_lbl.setStyleSheet(f"color:{color}; font-size:8pt; font-weight:bold; letter-spacing:1px; background:transparent;")
            self._current_source = source
            self._current_obj    = sel[0] if len(sel)==1 else None
            # FPS — read-only from rt.frameRate
            try:
                fps = rt.frameRate
                fps_str = str(int(fps)) if fps == int(fps) else f"{fps:.2f}"
                self.fps_lbl.setText(f"{fps_str} FPS")
            except: self.fps_lbl.setText("— FPS")
            try:
                # rt.units.SystemType returns a Name such as #centimeters, #meters, etc.
                unit_name = str(rt.units.SystemType)   # e.g. "#centimeters"
                unit_clean = unit_name.lstrip("#").capitalize()
                self.unit_lbl.setText(f"({unit_clean})")
            except: self.unit_lbl.setText("—")
            # Two-way project folder sync — if Max changes the folder, update the dropdown
            try:
                cur_root = get_project_root()
                if cur_root:
                    cfg    = _cfg()
                    prefix = cfg.get("project_prefix", "VFX-")
                    parts  = cur_root.split(os.sep)
                    for part in reversed(parts):
                        if part.startswith(prefix):
                            proj_name = part.replace(prefix, "")
                            if proj_name and self.project_cb.currentText() != proj_name:
                                idx = self.project_cb.findText(proj_name)
                                if idx >= 0:
                                    self.project_cb.blockSignals(True)
                                    self.project_cb.setCurrentIndex(idx)
                                    self.project_cb.blockSignals(False)
                                    self._populate_sequences()
                            break
            except: pass
        except: pass

    def _sync_vp_color_btn(self):
        """Read the real viewport color and update the BG button."""
        try:
            hex_c = _get_current_vp_hex()
            if hex_c not in ("#ffffff", "#000000"):
                self.btn_vp_color.set_color(hex_c)
        except: pass

    def _open_setup(self):
        dlg = PipelineSetupDialog(parent=self)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self._populate_projects()
            self._set_status("Config saved", "#70aa70")

    def _capture_viewport(self):
        """Capture the active viewport and save it to the active task's configured folder."""
        try:
            project = self.project_cb.currentText()
            seq     = self.sequence_cb.currentText()
            idx     = self.shot_cb.currentIndex()
            shot    = self.shot_cb.itemData(idx) if idx >= 0 else None
            task    = self.task_cb.currentText()

            if not all([project, seq, shot, task]):
                self._set_status("Select Task first", "#e06060")
                return

            cfg         = _cfg()
            root        = get_project_root()
            thumb_sub   = cfg.get("thumb_subfolder", cfg.get("sub_review", "2_review"))
            thumb_subdir = cfg.get("thumb_subdir", "").strip()
            thumb_dir   = os.path.join(get_pipeline_base(),
                                       f"{cfg['project_prefix']}{project}",
                                       seq, shot, "3D", task, thumb_sub)
            if thumb_subdir:
                thumb_dir = os.path.join(thumb_dir, thumb_subdir)
            os.makedirs(thumb_dir, exist_ok=True)

            # ── Name: configurable parts + incremental vNNN ──────────────────
            max_name   = os.path.splitext(str(rt.maxFileName))[0] if str(rt.maxFileName) else shot
            task_clean = task.split("_", 1)[-1] if "_" in task else task

            # Config flags
            def _bool(v, default):
                if isinstance(v, bool): return v
                return str(v).lower() != "false" if default else str(v).lower() == "true"

            inc_maxfile = _bool(cfg.get("snap_inc_maxfile", True),  True)
            inc_shot    = _bool(cfg.get("snap_inc_shot",    False), False)
            inc_task    = _bool(cfg.get("snap_inc_task",    False), False)
            inc_camera  = _bool(cfg.get("snap_inc_camera",  True),  True)

            # Get camera/view name
            view_name = "viewport"
            if inc_camera:
                try:
                    cam_obj = rt.viewport.getCamera()
                    if cam_obj is not None and str(cam_obj) != "undefined":
                        view_name = str(cam_obj.name)
                    else:
                        vtype = str(rt.viewport.getType())
                        _vmap = {
                            "view_persp_user": "persp", "view_persp": "persp",
                            "view_top": "top", "view_bottom": "bottom",
                            "view_front": "front", "view_back": "back",
                            "view_left": "left", "view_right": "right",
                            "view_ortho": "ortho", "view_iso_user": "iso",
                        }
                        vkey = vtype.lstrip("#").lower()
                        view_name = _vmap.get(vkey, vkey.replace("view_", ""))
                except: pass
                view_name = re.sub(r'[\\/:*?"<>|\[\]\(\)@\s]+', '_', view_name).strip("_")

            # Assemble the name parts
            parts = []
            if inc_maxfile: parts.append(max_name)
            if inc_shot:    parts.append(shot)
            if inc_task:    parts.append(task_clean)
            if inc_camera:  parts.append(view_name)
            if not parts:   parts.append("snapshot")

            base = "_".join(parts)

            # Find the highest existing vNNN for this base in the target folder
            rx    = re.compile(r'^' + re.escape(base) + r'_v(\d+)\.jpg$', re.IGNORECASE)
            max_v = 0
            for f in (os.listdir(thumb_dir) if os.path.isdir(thumb_dir) else []):
                m = rx.match(f)
                if m: max_v = max(max_v, int(m.group(1)))
            version  = max_v + 1
            filename = f"{base}_v{version:03d}.jpg"
            out_path = os.path.join(thumb_dir, filename)

            ok = capture_viewport_to_file(out_path)

            if ok and os.path.exists(out_path):
                self._set_status("Snap OK", "#70aa70", out_path)
                print(f"[Snap] {out_path}")
            else:
                self._set_status("Snap failed", "#e06060")

        except Exception as e:
            self._set_status("Snap error", "#e06060")
            print(f"STM Snap error: {e}")

    def cleanup(self):
        """Stop polling and remove the Max callback. Called when the dock closes;
        without this the timer kept running with the toolbar closed and the
        filePostOpen callback pointed at a dead widget."""
        try: self.sync_timer.stop()
        except: pass
        try: rt.callbacks.removeScripts(id=rt.Name("STM_Sync"))
        except: pass
        try: rt.STM_GlobalRefresh = None
        except: pass

    def _load_current_max_settings(self):
        """Only syncs res/film/fps/unit — does NOT touch the pipeline."""
        try: self._master_sync()
        except: pass


# ── Pipeline Setup Dialog ─────────────────────────────────────────────────────
class PipelineSetupDialog(QtWidgets.QDialog):
    """
    Pipeline setup dialog.
    - Saves active config to  ~/.studio-toolbar/pipeline_config.ini
    - Saves presets to        ~/.studio-toolbar/pipeline_presets.json
    """

    PRESETS_PATH = os.path.join(PIPE_DIR, "pipeline_presets.json")

    DIALOG_STYLE = f"""
        QDialog {{ background-color: #2b2b2b; color: {MX_TEXT}; font-family: "Segoe UI", "Tahoma", sans-serif; font-size: 9pt; }}
        QWidget#page, QWidget#footer {{ background: transparent; }}
        QLabel {{ color: #9a9a9a; font-size: 8.5pt; background: transparent; }}
        QLabel#page_title {{ color: #e6e6e6; font-size: 13pt; font-weight: 600; }}
        QLabel#page_sub   {{ color: #8a8a8a; font-size: 8.5pt; }}
        QLabel#field_lbl  {{ color: #b0b0b0; font-size: 8.5pt; }}
        QLabel#hint       {{ color: #6f6f6f; font-size: 8pt; }}
        QLabel#card_title {{ color: #c8c8c8; font-size: 9pt; font-weight: 600; }}
        QLabel#tree {{
            background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px;
            color: #b8b8b8; font-family: "Consolas", "Cascadia Mono", monospace; font-size: 8.5pt; padding: 10px 12px;
        }}
        QLabel#preview {{ color: #7fb6c9; font-family: "Consolas", monospace; font-size: 8.5pt; }}
        QFrame#card {{ background: #313131; border: 1px solid #3d3d3d; border-radius: 5px; }}

        QListWidget#nav {{
            background: #242424; border: none; border-right: 1px solid #3a3a3a; outline: none;
            font-size: 9.5pt; padding-top: 10px;
        }}
        QListWidget#nav::item {{ color: #a8a8a8; padding: 9px 16px; border-left: 3px solid transparent; }}
        QListWidget#nav::item:hover {{ background: #2e2e2e; color: #dddddd; }}
        QListWidget#nav::item:selected {{ background: #333a3e; color: #ffffff; border-left: 3px solid #4ec9c9; }}

        QLineEdit, QListWidget, QComboBox {{
            background-color: #1f1f1f; color: {MX_TEXT}; border: 1px solid #4a4a4a; border-radius: 3px;
            padding: 4px 7px; font-size: 9pt; selection-background-color: #3f6f80;
        }}
        QListWidget {{ padding: 3px; }}
        QListWidget::item {{ padding: 4px 6px; border-radius: 2px; }}
        QListWidget::item:selected {{ background: #3a5560; color: #ffffff; }}
        QListWidget::item:hover {{ background: #2a2a2a; }}
        QLineEdit:focus, QListWidget:focus, QComboBox:focus {{ border-color: #4ec9c9; }}
        QComboBox::drop-down {{ border: none; width: 20px; }}
        QComboBox::down-arrow {{ image: url({_icon_url("arrow_down")}); width: 11px; height: 11px; margin-right: 4px; }}
        QComboBox QAbstractItemView {{ background-color: #1f1f1f; color: {MX_TEXT}; border: 1px solid #4a4a4a;
                                       selection-background-color: #3a5560; outline: none; }}
        QCheckBox {{ color: #c8c8c8; spacing: 6px; }}
        QCheckBox::indicator {{ width: 14px; height: 14px; background: #1f1f1f; border: 1px solid #555; border-radius: 3px; }}
        QCheckBox::indicator:checked {{ background: #3f8a9a; border-color: #4ec9c9; }}

        QPushButton {{
            background-color: #3a3a3a; color: {MX_TEXT}; border: 1px solid #505050; border-radius: 3px;
            padding: 5px 14px; font-size: 9pt;
        }}
        QPushButton:hover {{ background-color: #474747; border-color: #6a6a6a; }}
        QPushButton:pressed {{ background-color: #252525; }}
        QPushButton#ok_btn {{ background-color: #2f5560; color: #ffffff; border-color: #4ec9c9; font-weight: 600; padding: 6px 20px; }}
        QPushButton#ok_btn:hover {{ background-color: #386673; }}
        QPushButton#flat_btn {{ background: transparent; border-color: transparent; color: #a8a8a8; }}
        QPushButton#flat_btn:hover {{ background: #3a3a3a; border-color: #505050; color: #e0e0e0; }}
        QToolButton#mini_btn, QToolButton#mini_del {{
            background-color: #3a3a3a; border: 1px solid #505050; border-radius: 3px; padding: 0;
        }}
        QToolButton#mini_btn:hover {{ background-color: #484848; border-color: #6a6a6a; }}
        QToolButton#mini_del:hover {{ background-color: #583030; border-color: #884444; }}
        QWidget#footer {{ border-top: 1px solid #3a3a3a; }}
        QWidget#side {{ background: #242424; border-right: 1px solid #3a3a3a; }}
        QListWidget#nav {{ border-right: none; }}
        QLabel#brand_title {{ color: #ececec; font-size: 10.5pt; font-weight: 600; }}
        QLabel#brand_sub   {{ color: #7d7d7d; font-size: 8pt; }}
        QLabel#credit      {{ color: #6f6f6f; font-size: 7.5pt; }}
        QLabel#about_title {{ color: #f0f0f0; font-size: 16pt; font-weight: 600; }}
        QLabel#about_line  {{ color: #b8b8b8; font-size: 9.5pt; }}
        QLabel#link        {{ color: #9a9a9a; font-size: 9pt; }}
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Pipeline Setup  —  Studio Toolbar for MAX  v{VERSION}")
        self.setMinimumWidth(560)
        self.setStyleSheet(self.DIALOG_STYLE)
        self.cfg = load_pipeline_cfg()
        self._build()
        # Install an event filter on every QLineEdit in the dialog
        # so Enter doesn't close or reset the dialog
        for child in self.findChildren(QtWidgets.QLineEdit):
            child.installEventFilter(self)

    def eventFilter(self, obj, event):
        """Swallow Enter/Return in QLineEdit — don't propagate to the dialog."""
        if isinstance(obj, QtWidgets.QLineEdit):
            if event.type() == QtCore.QEvent.KeyPress:
                if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                    obj.clearFocus()
                    return True
        return super().eventFilter(obj, event)

    # ── helpers ───────────────────────────────────────────────────────────────
    def _load_presets(self):
        if os.path.exists(self.PRESETS_PATH):
            try:
                with open(self.PRESETS_PATH, "r") as f:
                    return json.load(f)
            except: pass
        return {}

    def _save_presets(self, presets):
        try:
            os.makedirs(PIPE_DIR, exist_ok=True)
            with open(self.PRESETS_PATH, "w") as f:
                json.dump(presets, f, indent=2)
        except: pass

    # Sentinel to tell "never configured" from "configured as empty"
    _PSUB_UNCONFIGURED = object()

    def _on_psub_task_changed(self, task_name):
        """Store the current list in the mapping, load the selected task's list."""
        # Save the previous task's state before switching
        if hasattr(self, '_psub_last_task') and self._psub_last_task:
            items = [self.psub_list.item(i).text().strip()
                     for i in range(self.psub_list.count()) if self.psub_list.item(i).text().strip()]
            # Always save, even an empty list — so we remember everything was deleted
            self._psub_mapping[self._psub_last_task] = items

        self._psub_last_task = task_name
        self.psub_list.clear()

        if task_name in self._psub_mapping:
            # Task already configured — load what it has (may be an empty list)
            for s in self._psub_mapping[task_name]:
                self.psub_list.addItem(s)
        else:
            # Task never touched — load the default and store it in the mapping now
            default = ["textures"]
            self._psub_mapping[task_name] = default
            for s in default:
                self.psub_list.addItem(s)

    def _sync_psub_task_combo(self):
        """Update the tasks combo in the psub section when the task list changes."""
        current = self.psub_task_cb.currentText()
        tasks = [self.task_list.item(i).text().strip()
                 for i in range(self.task_list.count()) if self.task_list.item(i).text().strip()]
        self.psub_task_cb.blockSignals(True)
        self.psub_task_cb.clear()
        for t in tasks: self.psub_task_cb.addItem(t)
        if current in tasks: self.psub_task_cb.setCurrentText(current)
        self.psub_task_cb.blockSignals(False)

    def _current_form_data(self):
        """Collect the current form values as a dict."""
        # Flush current psub task before collecting
        if hasattr(self, '_psub_last_task') and self._psub_last_task:
            items = [self.psub_list.item(i).text().strip()
                     for i in range(self.psub_list.count()) if self.psub_list.item(i).text().strip()]
            # Always save, including an empty list
            self._psub_mapping[self._psub_last_task] = items

        tasks = [self.task_list.item(i).text().strip()
                 for i in range(self.task_list.count()) if self.task_list.item(i).text().strip()]
        subs  = [self.sub_list.item(i).text().strip()
                 for i in range(self.sub_list.count()) if self.sub_list.item(i).text().strip()]
        return {
            "root_drive":          self.ed_drive.text().strip().rstrip("\\"),
            "project_prefix":      self.ed_prefix.text().strip(),
            "seq_exclude":         self.ed_exclude.text().strip(),
            "tasks":               ",".join(tasks),
            "sub_projects":        subs[0] if len(subs) > 0 else "1_projects",
            "sub_review":          subs[1] if len(subs) > 1 else "2_review",
            "sub_publish":         subs[2] if len(subs) > 2 else "3_publish",
            "extra_subs":          ",".join(subs[3:]) if len(subs) > 3 else "",
            "task_projects_subs":  json.dumps(self._psub_mapping) if self._psub_mapping else "",
            "thumb_subfolder":     self.thumb_sub_cb.currentText(),
            "thumb_subdir":        self.ed_thumb_subdir.text().strip(),
            "snap_inc_maxfile":    self.chk_snap_maxfile.isChecked(),
            "snap_inc_shot":       self.chk_snap_shot.isChecked(),
            "snap_inc_task":       self.chk_snap_task.isChecked(),
            "snap_inc_camera":     self.chk_snap_camera.isChecked(),
            "render_sep":          "_" if self.render_sep_cb.currentIndex() == 0 else ".",
        }

    def _apply_cfg_to_form(self, cfg):
        """Load a config dict into all the form widgets."""
        self.ed_drive.setText(cfg.get("root_drive", "T:"))
        self.ed_prefix.setText(cfg.get("project_prefix", "VFX-"))
        self.ed_exclude.setText(cfg.get("seq_exclude", "3D,SOURCE,FOOTAGE"))

        self.task_list.clear()
        tasks = [t.strip() for t in cfg.get("tasks", "").split(",") if t.strip()]
        for t in tasks: self.task_list.addItem(t)
        self._sync_psub_task_combo()

        self.sub_list.clear()
        subs = []
        for key in ["sub_projects", "sub_review", "sub_publish"]:
            v = cfg.get(key, "").strip()
            if v: subs.append(v)
        for v in [v.strip() for v in cfg.get("extra_subs", "").split(",") if v.strip()]:
            subs.append(v)
        for s in subs: self.sub_list.addItem(s)

        # Reload psub mapping
        self._psub_mapping = {}
        raw = cfg.get("task_projects_subs", "")
        if raw:
            try: self._psub_mapping = json.loads(raw)
            except: pass
        self._psub_last_task = None
        if self.psub_task_cb.count() > 0:
            self._on_psub_task_changed(self.psub_task_cb.currentText())

        # Restore thumb subfolder selection
        self._refresh_thumb_sub_combo()
        thumb = cfg.get("thumb_subfolder", "")
        if thumb:
            idx = self.thumb_sub_cb.findText(thumb)
            if idx >= 0: self.thumb_sub_cb.setCurrentIndex(idx)
        self.ed_thumb_subdir.setText(cfg.get("thumb_subdir", ""))
        self.chk_snap_maxfile.setChecked( cfg.get("snap_inc_maxfile", True)  if isinstance(cfg.get("snap_inc_maxfile", True),  bool) else str(cfg.get("snap_inc_maxfile", "true")).lower()  != "false")
        self.chk_snap_shot.setChecked(    cfg.get("snap_inc_shot",    False) if isinstance(cfg.get("snap_inc_shot",    False), bool) else str(cfg.get("snap_inc_shot",    "false")).lower() == "true")
        self.chk_snap_task.setChecked(    cfg.get("snap_inc_task",    False) if isinstance(cfg.get("snap_inc_task",    False), bool) else str(cfg.get("snap_inc_task",    "false")).lower() == "true")
        self.chk_snap_camera.setChecked(  cfg.get("snap_inc_camera",  True)  if isinstance(cfg.get("snap_inc_camera",  True),  bool) else str(cfg.get("snap_inc_camera",  "true")).lower()  != "false")
        self._update_snap_preview()

    # ── build ─────────────────────────────────────────────────────────────────
    # Layout: section sidebar + stacked pages + footer with presets and buttons.
    # Widget names (ed_drive, task_list, sub_list, psub_*, thumb_*, chk_snap_*,
    # render_sep_cb, preset_cb, ed_preset_name) are kept: the save logic is unchanged.

    def _page(self, title, subtitle):
        w = QtWidgets.QWidget(); w.setObjectName("page")
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(26, 22, 26, 18); v.setSpacing(12)
        t = QtWidgets.QLabel(title); t.setObjectName("page_title")
        st = QtWidgets.QLabel(subtitle); st.setObjectName("page_sub"); st.setWordWrap(True)
        v.addWidget(t); v.addWidget(st); v.addSpacing(6)
        return w, v

    @staticmethod
    def _card(title=None):
        f = QtWidgets.QFrame(); f.setObjectName("card")
        v = QtWidgets.QVBoxLayout(f); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
        if title:
            t = QtWidgets.QLabel(title); t.setObjectName("card_title"); v.addWidget(t)
        return f, v

    @staticmethod
    def _field(text):
        l = QtWidgets.QLabel(text); l.setObjectName("field_lbl"); return l

    @staticmethod
    def _hint(text):
        l = QtWidgets.QLabel(text); l.setObjectName("hint"); l.setWordWrap(True); return l

    def _list_editor(self, listw, line_edit, placeholder, label):
        """List + [new name][+][delete] row with icons."""
        box = QtWidgets.QVBoxLayout(); box.setSpacing(6)
        listw.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        listw.itemDoubleClicked.connect(self._rename_item)
        box.addWidget(listw, 1)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(4)
        line_edit.setPlaceholderText(placeholder)
        line_edit.setMinimumWidth(130)
        add = _mini_btn("plus", f"Add {label}"); add.setFixedSize(30, 28)
        dele = _mini_btn("trash", f"Delete selected {label}", obj="mini_del"); dele.setFixedSize(30, 28)
        add.clicked.connect(lambda: self._add_item(listw, line_edit))
        line_edit.returnPressed.connect(lambda: self._add_item(listw, line_edit))
        dele.clicked.connect(lambda: self._del_item(listw, label))
        row.addWidget(line_edit, 1); row.addWidget(add); row.addWidget(dele)
        box.addLayout(row)
        return box

    def _build(self):
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        body = QtWidgets.QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0)
        outer.addLayout(body, 1)

        # left column: brand · sections · credit
        side = QtWidgets.QWidget(); side.setObjectName("side")
        side.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        sv = QtWidgets.QVBoxLayout(side); sv.setContentsMargins(0, 0, 0, 0); sv.setSpacing(0)
        brand = QtWidgets.QWidget(); bl = QtWidgets.QHBoxLayout(brand); bl.setContentsMargins(16, 16, 12, 10); bl.setSpacing(10)
        logo = QtWidgets.QLabel(); logo.setPixmap(_svg_pixmap_hidpi(_svg_copycam("#d8d8d8", IC_ACCENT), 28))
        bl.addWidget(logo, 0, QtCore.Qt.AlignTop)
        btv = QtWidgets.QVBoxLayout(); btv.setSpacing(0)
        bt = QtWidgets.QLabel("Studio Toolbar"); bt.setObjectName("brand_title")
        bs = QtWidgets.QLabel(f"for 3ds Max  ·  v{VERSION}"); bs.setObjectName("brand_sub")
        btv.addWidget(bt); btv.addWidget(bs); bl.addLayout(btv, 1)
        sv.addWidget(brand)
        self.nav = QtWidgets.QListWidget(); self.nav.setObjectName("nav")
        self.nav.setIconSize(QtCore.QSize(16, 16))
        sv.addWidget(self.nav, 1)
        credit = QtWidgets.QLabel("Created by Javi Bravo<br>"
                                  "<a href='https://github.com/javibravo-vfx' style='color:#4ec9c9; text-decoration:none'>"
                                  "github.com/javibravo-vfx</a>")
        credit.setObjectName("credit"); credit.setOpenExternalLinks(True)
        credit.setContentsMargins(16, 8, 12, 14)
        sv.addWidget(credit)
        # as wide as the brand needs with Max's real font (never cropped), at least 190
        for w in (bt, bs, credit): w.ensurePolished()
        brand.ensurePolished()
        side.setFixedWidth(max(190, brand.sizeHint().width() + 6, credit.sizeHint().width() + 6))
        self.pages = QtWidgets.QStackedWidget()
        body.addWidget(side); body.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)

        subs = []
        for key in ["sub_projects", "sub_review", "sub_publish"]:
            v = self.cfg.get(key, "").strip()
            if v: subs.append(v)
        subs += [v.strip() for v in self.cfg.get("extra_subs", "").split(",") if v.strip()]
        tasks = [t.strip() for t in self.cfg.get("tasks", "").split(",") if t.strip()]

        # ── PAGE 1: PROJECT ──────────────────────────────────────────────────
        pg, v = self._page("Project", "Where your projects live and how the toolbar recognises them.")
        card, c = self._card()
        form = QtWidgets.QGridLayout(); form.setHorizontalSpacing(12); form.setVerticalSpacing(10)
        self.ed_drive  = QtWidgets.QLineEdit(self.cfg.get("root_drive", "T:"))
        self.ed_drive.setToolTip("Root drive or path where projects live  (e.g.  T:  or  //server/projects)")
        browse = QtWidgets.QPushButton("Browse…"); browse.setObjectName("flat_btn")
        browse.clicked.connect(self._browse_root)
        self.ed_prefix = QtWidgets.QLineEdit(self.cfg.get("project_prefix", "VFX-"))
        self.ed_prefix.setToolTip("Prefix that identifies project folders  (e.g.  VFX-  → folders named  VFX-MOR…)")
        self.ed_prefix.setMaximumWidth(160)
        self.ed_exclude = QtWidgets.QLineEdit(self.cfg.get("seq_exclude", "3D,SOURCE,FOOTAGE"))
        self.ed_exclude.setToolTip("e.g.  3D,SOURCE,FOOTAGE,AUDIO,RENDER")
        form.addWidget(self._field("Root path"), 0, 0); form.addWidget(self.ed_drive, 0, 1); form.addWidget(browse, 0, 2)
        form.addWidget(self._field("Project prefix"), 1, 0); form.addWidget(self.ed_prefix, 1, 1, 1, 2, QtCore.Qt.AlignLeft)
        form.addWidget(self._field("Not sequences"), 2, 0); form.addWidget(self.ed_exclude, 2, 1, 1, 2)
        form.addWidget(self._hint("Folders inside a project that should not be listed as sequences — comma-separated, case-insensitive."),
                       3, 1, 1, 2)
        form.setColumnStretch(1, 1)
        c.addLayout(form)
        v.addWidget(card)
        self._proj_preview = QtWidgets.QLabel(); self._proj_preview.setObjectName("preview")
        self._proj_found = QtWidgets.QLabel(); self._proj_found.setWordWrap(True)
        v.addWidget(self._hint("Project folders look like:")); v.addWidget(self._proj_preview)
        v.addSpacing(4); v.addWidget(self._proj_found)
        v.addStretch()
        self._add_page("Project", pg)

        # ── PAGE 2: TASKS ────────────────────────────────────────────────────
        pg, v = self._page("Tasks",
            "Department folders created with the  +  button. Select a task to choose the subfolders "
            "created inside its scenes folder.")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(14)
        card, c = self._card("Task folders")
        self.task_list = QtWidgets.QListWidget()
        for t in tasks: self.task_list.addItem(t)
        self.ed_new_task = QtWidgets.QLineEdit()
        c.addLayout(self._list_editor(self.task_list, self.ed_new_task, "new task…", "task"), 1)
        c.addWidget(self._hint("Drag to reorder · double-click to rename"))
        row.addWidget(card, 1)

        card, c = self._card()
        self._psub_title = QtWidgets.QLabel(); self._psub_title.setObjectName("card_title")
        c.addWidget(self._psub_title)
        # hidden combo: driven by the task list selection (used by the psub logic)
        self.psub_task_cb = QtWidgets.QComboBox(); self.psub_task_cb.setVisible(False)
        for t in tasks: self.psub_task_cb.addItem(t)
        self.psub_list = QtWidgets.QListWidget()
        self.psub_list.setToolTip("Subfolders to create inside this task's scenes folder")
        self.ed_new_psub = QtWidgets.QLineEdit()
        c.addLayout(self._list_editor(self.psub_list, self.ed_new_psub, "new subfolder…", "subfolder"), 1)
        c.addWidget(self._hint("Tasks you never touch get  textures/  by default."))
        row.addWidget(card, 1)
        v.addLayout(row, 1)
        self._add_page("Tasks", pg)

        self.task_list.model().rowsInserted.connect(self._sync_psub_task_combo)
        self.task_list.model().rowsRemoved.connect(self._sync_psub_task_combo)
        self.task_list.currentTextChanged.connect(self._on_task_selected)

        self._psub_mapping = {}
        raw = self.cfg.get("task_projects_subs", "")
        if raw:
            try: self._psub_mapping = json.loads(raw)
            except: pass
        self.psub_task_cb.currentTextChanged.connect(self._on_psub_task_changed)
        if self.psub_task_cb.count() > 0:
            self._on_psub_task_changed(self.psub_task_cb.currentText())

        # ── PAGE 3: FOLDERS ──────────────────────────────────────────────────
        pg, v = self._page("Folders",
            "Subfolders created inside every task. The first three have fixed roles; extras are optional.")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(14)
        card, c = self._card("Task subfolders")
        self.sub_list = QtWidgets.QListWidget()
        for s_ in subs: self.sub_list.addItem(s_)
        self.ed_new_sub = QtWidgets.QLineEdit()
        c.addLayout(self._list_editor(self.sub_list, self.ed_new_sub, "new subfolder…", "subfolder"), 1)
        c.addWidget(self._hint("1st = scenes · 2nd = review · 3rd = publish (renders)"))
        card.setMinimumWidth(240)
        row.addWidget(card, 1)
        card, c = self._card("Resulting structure")
        self._tree_lbl = QtWidgets.QLabel(); self._tree_lbl.setObjectName("tree")
        self._tree_lbl.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        self._tree_lbl.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        c.addWidget(self._tree_lbl, 1)
        row.addWidget(card, 1)
        v.addLayout(row, 1)
        self._add_page("Folders", pg)
        self.sub_list.model().rowsInserted.connect(self._refresh_thumb_sub_combo)
        self.sub_list.model().rowsRemoved.connect(self._refresh_thumb_sub_combo)

        # ── PAGE 4: OUTPUT (snapshots + render) ──────────────────────────────
        pg, v = self._page("Output", "Where viewport snapshots go, how they are named, and how render frames are numbered.")
        card, c = self._card("Viewport snapshots")
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(10)
        self.thumb_sub_cb = QtWidgets.QComboBox(); self.thumb_sub_cb.setMinimumWidth(180)
        self.thumb_sub_cb.setToolTip("Which task subfolder receives the snapshots")
        for s_ in subs: self.thumb_sub_cb.addItem(s_)
        saved_thumb = self.cfg.get("thumb_subfolder", subs[1] if len(subs) > 1 else "")
        if saved_thumb:
            i = self.thumb_sub_cb.findText(saved_thumb)
            if i >= 0: self.thumb_sub_cb.setCurrentIndex(i)
        self.ed_thumb_subdir = QtWidgets.QLineEdit(self.cfg.get("thumb_subdir", ""))
        self.ed_thumb_subdir.setPlaceholderText("optional — e.g.  captures")
        self.ed_thumb_subdir.setToolTip("If set, snapshots go into  task / subfolder / <this>  —  created automatically")
        grid.addWidget(self._field("Save into"), 0, 0); grid.addWidget(self.thumb_sub_cb, 0, 1, QtCore.Qt.AlignLeft)
        grid.addWidget(self._field("Inside folder"), 1, 0); grid.addWidget(self.ed_thumb_subdir, 1, 1)
        chk_row = QtWidgets.QHBoxLayout(); chk_row.setSpacing(16)
        self.chk_snap_maxfile = QtWidgets.QCheckBox("Max filename")
        self.chk_snap_shot    = QtWidgets.QCheckBox("Shot")
        self.chk_snap_task    = QtWidgets.QCheckBox("Task")
        self.chk_snap_camera  = QtWidgets.QCheckBox("Camera / view")
        def _b(key, default):
            val = self.cfg.get(key, default)
            return val if isinstance(val, bool) else (str(val).lower() != "false" if default else str(val).lower() == "true")
        self.chk_snap_maxfile.setChecked(_b("snap_inc_maxfile", True))
        self.chk_snap_shot.setChecked(_b("snap_inc_shot", False))
        self.chk_snap_task.setChecked(_b("snap_inc_task", False))
        self.chk_snap_camera.setChecked(_b("snap_inc_camera", True))
        for chk in [self.chk_snap_maxfile, self.chk_snap_shot, self.chk_snap_task, self.chk_snap_camera]:
            chk_row.addWidget(chk); chk.toggled.connect(self._update_snap_preview)
        chk_row.addStretch()
        grid.addWidget(self._field("Name parts"), 2, 0); grid.addLayout(chk_row, 2, 1)
        self._snap_preview_lbl = QtWidgets.QLabel(); self._snap_preview_lbl.setObjectName("preview")
        grid.addWidget(self._field("Example"), 3, 0); grid.addWidget(self._snap_preview_lbl, 3, 1)
        grid.setColumnStretch(1, 1)
        c.addLayout(grid)
        v.addWidget(card)

        card, c = self._card("Render frames")
        rr = QtWidgets.QHBoxLayout(); rr.setSpacing(12)
        self.render_sep_cb = QtWidgets.QComboBox()
        self.render_sep_cb.addItems(["Underscore   shot_v001_0001.exr", "Dot   shot_v001.0001.exr"])
        self.render_sep_cb.setCurrentIndex(0 if self.cfg.get("render_sep", "_") == "_" else 1)
        rr.addWidget(self._field("Frame separator")); rr.addWidget(self.render_sep_cb); rr.addStretch()
        c.addLayout(rr)
        v.addWidget(card)
        v.addStretch()
        self._add_page("Output", pg)
        self._update_snap_preview()
        self._add_page("About", self._about_page())

        # ── FOOTER: presets + buttons ────────────────────────────────────────
        footer = QtWidgets.QWidget(); footer.setObjectName("footer")
        fl = QtWidgets.QHBoxLayout(footer); fl.setContentsMargins(16, 12, 16, 12); fl.setSpacing(6)
        fl.addWidget(self._field("Preset"))
        self.preset_cb = QtWidgets.QComboBox(); self.preset_cb.setMinimumWidth(180)
        self.preset_cb.setToolTip("Saved pipeline configurations")
        self._refresh_preset_combo()
        self.ed_preset_name = QtWidgets.QLineEdit(); self.ed_preset_name.setVisible(False)
        btn_load = QtWidgets.QPushButton("Load"); btn_load.setObjectName("flat_btn")
        btn_load.setToolTip("Load the selected preset into this dialog (applied when you press Save & Apply)")
        btn_save = QtWidgets.QPushButton("Save as…"); btn_save.setObjectName("flat_btn")
        btn_save.setToolTip("Save the current settings as a named preset")
        btn_del = _mini_btn("trash", "Delete the selected preset", obj="mini_del"); btn_del.setFixedSize(28, 26)
        btn_load.clicked.connect(self._load_preset)
        btn_save.clicked.connect(self._save_preset_as)
        btn_del.clicked.connect(self._delete_preset)
        for w in (self.preset_cb, btn_load, btn_save, btn_del): fl.addWidget(w)
        fl.addStretch()
        cfg_link = QtWidgets.QPushButton("Config folder"); cfg_link.setObjectName("flat_btn")
        cfg_link.setToolTip(f"{PIPELINE_CFG}\n{self.PRESETS_PATH}")
        cfg_link.clicked.connect(lambda: StudioToolbar._open_in_explorer(PIPE_DIR))
        fl.addWidget(cfg_link); fl.addSpacing(10)
        btn_cancel = QtWidgets.QPushButton("Cancel")
        btn_ok     = QtWidgets.QPushButton("Save && Apply"); btn_ok.setObjectName("ok_btn")
        for btn in (btn_cancel, btn_ok, btn_load, btn_save, cfg_link):
            btn.setAutoDefault(False); btn.setDefault(False)
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self._save_and_accept)
        fl.addWidget(btn_cancel); fl.addWidget(btn_ok)
        outer.addWidget(footer)

        # live previews
        for ed in (self.ed_drive, self.ed_prefix):
            ed.textChanged.connect(self._update_previews)
        for lw in (self.sub_list, self.psub_list, self.task_list):
            m = lw.model()
            for sig in (m.rowsInserted, m.rowsRemoved, m.rowsMoved, m.dataChanged):
                sig.connect(self._update_previews)
        self.ed_thumb_subdir.textChanged.connect(self._update_previews)
        self.thumb_sub_cb.currentTextChanged.connect(self._update_previews)
        self.render_sep_cb.currentIndexChanged.connect(self._update_previews)

        if self.task_list.count(): self.task_list.setCurrentRow(len(tasks) - 1)
        self.nav.setCurrentRow(0)
        self._update_previews()

        # Never squash text: each button/label keeps at least the width of its text
        # (with Max's real font), and the dialog never shrinks below its content.
        for w in [x for cls in (QtWidgets.QPushButton, QtWidgets.QLabel, QtWidgets.QCheckBox)
                  for x in self.findChildren(cls)]:
            if isinstance(w, QtWidgets.QLabel) and (w.wordWrap() or w.objectName() in ("tree", "preview")):
                continue
            w.ensurePolished()
            w.setMinimumWidth(w.sizeHint().width())
        self.preset_cb.setMinimumWidth(max(150, self.preset_cb.minimumWidth()))
        self.preset_cb.setMaximumWidth(260)
        outer.setSizeConstraint(QtWidgets.QLayout.SetMinimumSize)
        self.setMinimumSize(0, 0)
        self.resize(max(860, self.minimumSizeHint().width()), max(600, self.minimumSizeHint().height()))

    NAV_GLYPH = {"Project": G_FOLDER, "Tasks": G_TASKS, "Folders": G_TREE, "Output": G_OUTPUT, "About": G_INFO}

    def _add_page(self, name, widget):
        it = QtWidgets.QListWidgetItem(name)
        g = self.NAV_GLYPH.get(name)
        if g: it.setIcon(menu_icon(g))
        self.nav.addItem(it); self.pages.addWidget(widget)

    def _about_page(self):
        pg, v = self._page("About", "")
        head = QtWidgets.QHBoxLayout(); head.setSpacing(16)
        logo = QtWidgets.QLabel(); logo.setPixmap(_svg_pixmap_hidpi(_svg_copycam("#e0e0e0", IC_ACCENT), 56))
        head.addWidget(logo, 0, QtCore.Qt.AlignTop)
        tv = QtWidgets.QVBoxLayout(); tv.setSpacing(4)
        t = QtWidgets.QLabel("Studio Toolbar for 3ds Max"); t.setObjectName("about_title")
        ver = QtWidgets.QLabel(f"Version {VERSION}"); ver.setObjectName("about_line")
        by = QtWidgets.QLabel("Created by <b>Javi Bravo</b>"); by.setObjectName("about_line")
        tv.addWidget(t); tv.addWidget(ver); tv.addWidget(by)
        head.addLayout(tv, 1)
        v.addLayout(head)
        v.addSpacing(6)
        card, c = self._card("Links")
        def link(url, text, sub=""):
            l = QtWidgets.QLabel(f"<a href='{url}' style='color:#4ec9c9; text-decoration:none'>{text}</a>"
                                 + (f"&nbsp;&nbsp;<span style='color:#6f6f6f'>{sub}</span>" if sub else ""))
            l.setObjectName("link"); l.setOpenExternalLinks(True)
            return l
        c.addWidget(link("https://github.com/javibravo-vfx", "github.com/javibravo-vfx", "all the tools"))
        c.addWidget(link("https://github.com/javibravo-vfx/StudioToolbar-max", "StudioToolbar-max", "this toolbar"))
        c.addWidget(link("https://github.com/javibravo-vfx/StudioToolbar-max/blob/main/CHANGELOG.md", "Changelog", "what changed in each version"))
        v.addWidget(card)
        card, c = self._card("Also for")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(18)
        for app, repo in (("Houdini", "StudioToolbar-houdini"), ("Blender", "StudioToolbar-blender"), ("Maya", "StudioToolbar-maya")):
            row.addWidget(link(f"https://github.com/javibravo-vfx/{repo}", app))
        row.addStretch()
        c.addLayout(row)
        c.addWidget(self._hint("The DCC toolbars share the same pipeline, Lookdev library and HDRIs (shared folder)."))
        v.addWidget(card)
        card, c = self._card("This machine")
        c.addWidget(self._hint(f"Settings and presets:  {PIPE_DIR}"))
        c.addWidget(self._hint(f"Toolbar script:  {os.path.abspath(__file__) if '__file__' in globals() else 'StudioToolbar-max.py'}"))
        v.addWidget(card)
        v.addStretch()
        return pg

    def _browse_root(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Projects root", self.ed_drive.text() or "")
        if d: self.ed_drive.setText(os.path.normpath(d))

    def _on_task_selected(self, task):
        """The task list selection controls which subfolders are edited on the right."""
        if task and self.psub_task_cb.findText(task) >= 0:
            self.psub_task_cb.setCurrentText(task)
        self._psub_title.setText(f"Inside  {task or '—'} / {self._list_items(self.sub_list)[0] if self.sub_list.count() else 'scenes'}" if hasattr(self, "sub_list")
                                 else f"Inside  {task or '—'}")
        self._update_previews()

    @staticmethod
    def _list_items(listw):
        return [listw.item(i).text().strip() for i in range(listw.count()) if listw.item(i).text().strip()]

    def _update_previews(self, *a):
        if not hasattr(self, "_tree_lbl"): return
        prefix = self.ed_prefix.text().strip() or "VFX-"
        root   = (self.ed_drive.text().strip().rstrip("\\/") or "T:")
        self._proj_preview.setText(f"{root}\\{prefix}MYPROJECT\\")
        scan_root = root + os.sep if root.endswith(":") else root
        if not os.path.isdir(scan_root):
            self._proj_found.setText("⚠  Root path not found on this machine")
            self._proj_found.setStyleSheet("color: #e07a6a;")
        else:
            found = sorted(d[len(prefix):] for d in safe_listdir(scan_root) if d.startswith(prefix))
            if found:
                more = f"  +{len(found) - 10} more" if len(found) > 10 else ""
                self._proj_found.setText(f"✓  {len(found)} project{'s' if len(found) != 1 else ''} found:  "
                                         + ",  ".join(found[:10]) + more)
                self._proj_found.setStyleSheet("color: #78b878;")
            else:
                self._proj_found.setText(f"No folders starting with  “{prefix}”  in this root")
                self._proj_found.setStyleSheet("color: #d4a017;")
        subs  = self._list_items(self.sub_list) or ["1_projects"]
        task  = self.task_list.currentItem().text() if self.task_list.currentItem() else (self._list_items(self.task_list) or ["task"])[0]
        psubs = self._list_items(self.psub_list) if self.psub_task_cb.currentText() == task else \
                self._psub_mapping.get(task, ["textures"])
        roles = {0: "scenes", 1: "review", 2: "renders"}
        snap_sub = self.thumb_sub_cb.currentText()
        lines = [f"{root}\\{prefix}PROJ\\", "  101\\  PROJ_101_010\\  3D\\", f"    {task}\\"]
        for i, sb in enumerate(subs):
            tag = roles.get(i, "")
            if sb == snap_sub: tag = (tag + " · snapshots").strip(" ·")
            lines.append(f"      {sb}\\".ljust(30) + (f"← {tag}" if tag else ""))
            if i == 0:
                for ps in psubs: lines.append(f"        {ps}\\")
            if sb == snap_sub and self.ed_thumb_subdir.text().strip():
                lines.append(f"        {self.ed_thumb_subdir.text().strip()}\\")
        self._tree_lbl.setText("\n".join(lines))
        if hasattr(self, "_psub_title") and task:
            self._psub_title.setText(f"Inside  {task} \u203a {subs[0]}")

    def _save_preset_as(self):
        cur = self.preset_cb.currentText()
        name, ok = QtWidgets.QInputDialog.getText(self, "Save preset", "Preset name:",
                                                  text="" if cur == "(no presets saved)" else cur)
        if ok and name.strip():
            self.ed_preset_name.setText(name.strip())
            self._save_preset()

    # ── list helpers ──────────────────────────────────────────────────────────
    def _add_item(self, listw, line_edit):
        txt = line_edit.text().strip()
        if txt:
            listw.addItem(txt)
            line_edit.clear()

    def _del_item(self, listw, label):
        row = listw.currentRow()
        if row >= 0:
            item = listw.item(row)
            if QtWidgets.QMessageBox.question(self, f"Delete {label}",
                    f"Remove  '{item.text()}'?",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) == QtWidgets.QMessageBox.Ok:
                listw.takeItem(row)

    def _rename_item(self, item):
        new_name, ok = QtWidgets.QInputDialog.getText(
            self, "Rename", "New name:", text=item.text())
        if ok and new_name.strip():
            item.setText(new_name.strip())

    # ── preset helpers ────────────────────────────────────────────────────────
    def _refresh_thumb_sub_combo(self):
        """Repopulate the snapshot destination combo with the current subfolders."""
        if not hasattr(self, 'thumb_sub_cb'): return
        current = self.thumb_sub_cb.currentText()
        self.thumb_sub_cb.clear()
        subs = [self.sub_list.item(i).text().strip()
                for i in range(self.sub_list.count()) if self.sub_list.item(i).text().strip()]
        for s in subs:
            self.thumb_sub_cb.addItem(s)
        saved = self.cfg.get("thumb_subfolder", "")
        target = current or saved
        if target:
            idx = self.thumb_sub_cb.findText(target)
            if idx >= 0: self.thumb_sub_cb.setCurrentIndex(idx)

    def _refresh_preset_combo(self):
        self.preset_cb.clear()
        presets = self._load_presets()
        if presets:
            for name in sorted(presets.keys()):
                self.preset_cb.addItem(name)
        else:
            self.preset_cb.addItem("(no presets saved)")

    def _update_snap_preview(self):
        """Update the snapshot name preview label."""
        parts = []
        if self.chk_snap_maxfile.isChecked():  parts.append("maxfile")
        if self.chk_snap_shot.isChecked():     parts.append("shot")
        if self.chk_snap_task.isChecked():     parts.append("task")
        if self.chk_snap_camera.isChecked():   parts.append("Camera001")
        if not parts: parts.append("snapshot")
        self._snap_preview_lbl.setText(f"{'_'.join(parts)}_v001.jpg")

    def _load_preset(self):
        name = self.preset_cb.currentText()
        if not name or name == "(no presets saved)": return
        presets = self._load_presets()
        if name in presets:
            self._apply_cfg_to_form(presets[name])

    def _save_preset(self):
        name = self.ed_preset_name.text().strip()
        if not name:
            QtWidgets.QMessageBox.warning(self, "Preset Name", "Enter a name for the preset.")
            return
        presets = self._load_presets()
        if name in presets:
            if QtWidgets.QMessageBox.question(self, "Overwrite Preset",
                    f"Preset  '{name}'  already exists. Overwrite?",
                    QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Ok:
                return
        presets[name] = self._current_form_data()
        self._save_presets(presets)
        self.ed_preset_name.clear()
        self._refresh_preset_combo()
        # Select the newly saved preset
        idx = self.preset_cb.findText(name)
        if idx >= 0: self.preset_cb.setCurrentIndex(idx)

    def _delete_preset(self):
        name = self.preset_cb.currentText()
        if not name or name == "(no presets saved)": return
        if QtWidgets.QMessageBox.question(self, "Delete Preset",
                f"Delete preset  '{name}'?",
                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel) == QtWidgets.QMessageBox.Ok:
            presets = self._load_presets()
            presets.pop(name, None)
            self._save_presets(presets)
            self._refresh_preset_combo()

    # ── save ──────────────────────────────────────────────────────────────────
    def _save_and_accept(self):
        tasks = [self.task_list.item(i).text().strip()
                 for i in range(self.task_list.count()) if self.task_list.item(i).text().strip()]
        if not tasks:
            QtWidgets.QMessageBox.warning(self, "Validation", "At least one task is required.")
            return
        subs = [self.sub_list.item(i).text().strip()
                for i in range(self.sub_list.count()) if self.sub_list.item(i).text().strip()]
        if not subs:
            QtWidgets.QMessageBox.warning(self, "Validation", "At least one subfolder is required.")
            return
        # Merge with the existing config: the dialog doesn't know every key
        # (e.g. the BG button's vp_color_presets) and used to wipe them on save.
        data = load_pipeline_cfg()
        data.update(self._current_form_data())
        save_pipeline_cfg(data)
        self.accept()


# ── Dock ─────────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════
#  Tool windows with the toolbar look — Overscan, Bake Camera
# ══════════════════════════════════════════════════════════════════════════════
class StmToolDialog(QtWidgets.QDialog):
    """Floating tool window: header (glyph, title, line), cards, footer with the main button."""
    EXTRA_QSS = f"""
        QWidget#tool_head {{ background: #262626; border-bottom: 1px solid #3a3a3a; }}
        QLabel#tool_title {{ color: #ececec; font-size: 12pt; font-weight: 600; }}
        QLabel#tool_sub   {{ color: #8c8c8c; font-size: 8.5pt; }}
        QLabel#value      {{ color: #e0e0e0; font-size: 9pt; }}
        QLabel#value_big  {{ color: #ffffff; font-size: 11pt; font-weight: 600; }}
        QLabel#result     {{ color: {IC_ACCENT}; font-size: 9pt; }}
        QLabel#caption    {{ color: {CAPTION}; font-size: 7pt; font-weight: bold; letter-spacing: 1px; }}
        QSpinBox, QDoubleSpinBox {{
            background-color: #1f1f1f; color: {MX_TEXT}; border: 1px solid #4a4a4a; border-radius: 3px;
            padding: 3px 6px; font-size: 9pt; selection-background-color: #3f6f80;
        }}
        QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {IC_ACCENT}; }}
        QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
            background: transparent; border: none; width: 14px; }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_icon_url("arrow_up")}); width: 9px; height: 9px; }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_icon_url("arrow_down")}); width: 9px; height: 9px; }}
        QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: #666666; border-color: #3a3a3a; }}
        QPushButton#chip {{ padding: 3px 10px; border-radius: 10px; background: #333333; border-color: #4a4a4a; font-size: 8.5pt; }}
        QPushButton#chip:hover {{ background: #3f4a4c; border-color: {IC_ACCENT}; color: #ffffff; }}
        QPushButton#seg {{ padding: 4px 12px; border-radius: 0; background: #2a2a2a; border-color: #4a4a4a; color: #a8a8a8; }}
        QPushButton#seg:checked {{ background: #2f5560; border-color: {IC_ACCENT}; color: #ffffff; }}
    """

    def __init__(self, glyph, title, subtitle, parent=None, accent=IC_ACCENT):
        super().__init__(parent)
        self.setWindowTitle(f"{title}  —  Studio Toolbar")
        self.setStyleSheet(PipelineSetupDialog.DIALOG_STYLE + self.EXTRA_QSS)
        self.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        head = QtWidgets.QWidget(); head.setObjectName("tool_head")
        hl = QtWidgets.QHBoxLayout(head); hl.setContentsMargins(18, 14, 18, 14); hl.setSpacing(12)
        ic = QtWidgets.QLabel(); ic.setPixmap(menu_icon(glyph, accent=accent).pixmap(30, 30))
        hl.addWidget(ic, 0, QtCore.Qt.AlignTop)
        tv = QtWidgets.QVBoxLayout(); tv.setSpacing(2)
        t = QtWidgets.QLabel(title); t.setObjectName("tool_title")
        st = QtWidgets.QLabel(subtitle); st.setObjectName("tool_sub"); st.setWordWrap(True)
        tv.addWidget(t); tv.addWidget(st)
        hl.addLayout(tv, 1)
        outer.addWidget(head)
        body = QtWidgets.QWidget(); body.setObjectName("page")
        self.body = QtWidgets.QVBoxLayout(body); self.body.setContentsMargins(16, 14, 16, 10); self.body.setSpacing(10)
        outer.addWidget(body, 1)
        foot = QtWidgets.QWidget(); foot.setObjectName("footer")
        self.foot = QtWidgets.QHBoxLayout(foot); self.foot.setContentsMargins(16, 10, 16, 12); self.foot.setSpacing(8)
        outer.addWidget(foot)

    def card(self, title=None):
        f = QtWidgets.QFrame(); f.setObjectName("card")
        v = QtWidgets.QVBoxLayout(f); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(8)
        if title:
            c = QtWidgets.QLabel(title.upper()); c.setObjectName("caption"); v.addWidget(c)
        self.body.addWidget(f)
        return v

    @staticmethod
    def label(text, obj=""):
        l = QtWidgets.QLabel(text)
        if obj: l.setObjectName(obj)
        return l

    def main_button(self, text, slot):
        b = QtWidgets.QPushButton(text); b.setObjectName("ok_btn"); b.setAutoDefault(False)
        b.clicked.connect(slot)
        return b

    def flat_button(self, text, slot, tip=""):
        b = QtWidgets.QPushButton(text); b.setObjectName("flat_btn"); b.setAutoDefault(False)
        if tip: b.setToolTip(tip)
        b.clicked.connect(slot)
        return b


class OverscanDialog(StmToolDialog):
    """Overscan: more pixels around the frame, the camera sees more, the image keeps its size and place.
    Free / Target cameras widen their FOV; Physical / V-Ray keep the focal length and widen the film back."""

    def __init__(self, parent=None):
        super().__init__(G_OVERSCAN, "Overscan",
                         "Adds pixels around the frame. The camera sees more, so the original image keeps "
                         "its size and place — Free / Target widen the FOV, Physical / V-Ray the film back.", parent)
        c = self.card("Now")
        row = QtWidgets.QHBoxLayout()
        self.cur_lbl = self.label("", "value_big"); row.addWidget(self.cur_lbl); row.addStretch()
        self.cam_lbl = self.label("", "value"); row.addWidget(self.cam_lbl)
        c.addLayout(row)

        c = self.card("Overscan")
        chips = QtWidgets.QHBoxLayout(); chips.setSpacing(6)
        for pct in (2, 5, 10, 15, 20):
            b = QtWidgets.QPushButton(f"+{pct}%"); b.setObjectName("chip"); b.setAutoDefault(False)
            b.setToolTip(f"Adds {pct}% to width and height (even pixels)")
            b.clicked.connect(lambda c_=False, p=pct: self._add_percent(p))
            chips.addWidget(b)
        chips.addStretch()
        c.addLayout(chips)
        seg = QtWidgets.QHBoxLayout(); seg.setSpacing(0)
        self.mode_add = QtWidgets.QPushButton("Add pixels"); self.mode_abs = QtWidgets.QPushButton("Final size")
        grp = QtWidgets.QButtonGroup(self)
        for b in (self.mode_add, self.mode_abs):
            b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False); grp.addButton(b); seg.addWidget(b)
        self.mode_add.setChecked(True)
        seg.addStretch()
        c.addLayout(seg)
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.sp_w = QtWidgets.QSpinBox(); self.sp_h = QtWidgets.QSpinBox()
        for sp in (self.sp_w, self.sp_h):
            sp.setRange(-32000, 32000); sp.setMinimumWidth(110); sp.setAccelerated(True)
        self.chk_lock = QtWidgets.QCheckBox("Keep aspect")
        self.chk_lock.setToolTip("Height follows width with the current aspect")
        grid.addWidget(self.label("Width", "field_lbl"), 0, 0); grid.addWidget(self.sp_w, 0, 1)
        grid.addWidget(self.label("Height", "field_lbl"), 1, 0); grid.addWidget(self.sp_h, 1, 1)
        grid.addWidget(self.chk_lock, 0, 2)
        grid.setColumnStretch(3, 1)
        c.addLayout(grid)
        self.res_lbl = self.label("", "result")
        c.addWidget(self.res_lbl)

        c = self.card("Camera")
        self.chk_keep = QtWidgets.QCheckBox("Work on a copy  (CAM_overscan) — the original stays as it is")
        self.chk_keep.setChecked(True)
        self.chk_key = QtWidgets.QCheckBox("Key the change at the current frame")
        self.chk_key.setToolTip("Sets the new FOV / film back with Auto Key at the current frame")
        c.addWidget(self.chk_keep); c.addWidget(self.chk_key)

        self.foot.addWidget(self.flat_button("Reset", self._reset, "Back to the current render size, nothing added"))
        self.foot.addStretch()
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.foot.addWidget(self.main_button("Overscan", self._apply))

        self.mode_add.toggled.connect(self._mode_changed)
        self.sp_w.valueChanged.connect(self._w_changed)
        self.sp_h.valueChanged.connect(self._update)
        self.chk_lock.toggled.connect(self._update)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh_now); self._timer.start(700)
        self._reset()
        self.resize(460, self.sizeHint().height())

    # current render size and the camera that will change
    @staticmethod
    def _size():
        return int(rt.renderWidth), int(rt.renderHeight)

    @staticmethod
    def _target_cam():
        try:
            cam = rt.viewport.getCamera()
            if cam is not None:
                return cam, "viewport"
        except Exception:
            pass
        try:
            sel = list(rt.selection)
            if len(sel) == 1 and rt.superClassOf(sel[0]) == rt.camera:
                return sel[0], "selected"
        except Exception:
            pass
        return None, ""

    def _refresh_now(self):
        w, h = self._size()
        self.cur_lbl.setText(f"{w} × {h}   ·   {w / float(h):.3f}")
        cam, how = self._target_cam()
        self.cam_lbl.setText(f"{cam.name}  ({how})" if cam is not None else "No camera — look through one or select it")
        self._update()

    def _reset(self):
        self.mode_add.setChecked(True)
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        self.sp_w.setValue(0); self.sp_h.setValue(0)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._refresh_now()

    def _mode_changed(self, add):
        w, h = self._size()
        nw, nh = self._final(not add)          # the values still follow the previous mode
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        if add:
            self.sp_w.setValue(nw - w); self.sp_h.setValue(nh - h)
        else:
            self.sp_w.setValue(nw); self.sp_h.setValue(nh)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._update()

    def _w_changed(self, v):
        if self.chk_lock.isChecked():
            w, h = self._size()
            nw = (w + v) if self.mode_add.isChecked() else v
            nh = int(round(nw * h / float(w)))
            self.sp_h.blockSignals(True)
            self.sp_h.setValue(nh - h if self.mode_add.isChecked() else nh)
            self.sp_h.blockSignals(False)
        self._update()

    def _add_percent(self, pct):
        w, h = self._size()
        aw = int(round(w * pct / 100.0 / 2.0)) * 2
        ah = int(round(h * pct / 100.0 / 2.0)) * 2
        self.sp_w.blockSignals(True); self.sp_h.blockSignals(True)
        if self.mode_add.isChecked():
            self.sp_w.setValue(aw); self.sp_h.setValue(ah)
        else:
            self.sp_w.setValue(w + aw); self.sp_h.setValue(h + ah)
        self.sp_w.blockSignals(False); self.sp_h.blockSignals(False)
        self._update()

    def _final(self, add=None):
        w, h = self._size()
        if self.mode_add.isChecked() if add is None else add:
            return w + self.sp_w.value(), h + self.sp_h.value()
        return self.sp_w.value(), self.sp_h.value()

    def _update(self, *a):
        w, h = self._size()
        nw, nh = self._final()
        if nw <= 0 or nh <= 0:
            self.res_lbl.setText("The size has to be greater than 0"); return
        self.res_lbl.setText(f"→  {nw} × {nh}    ·    +{nw - w} × +{nh - h} px    ·    the camera sees {nw / float(w):.3f}× wider")

    def _apply(self):
        cam, how = self._target_cam()
        if cam is None:
            QtWidgets.QMessageBox.warning(self, "Overscan", "Select a camera or look through one in the active viewport.")
            return
        w, h = self._size()
        nw, nh = self._final()
        if nw <= 0 or nh <= 0:
            QtWidgets.QMessageBox.warning(self, "Overscan", "The size has to be greater than 0.")
            return
        factor = nw / float(w)
        try:
            with pymxs.undo(True, "STM Overscan"):
                if self.chk_keep.isChecked():
                    new = rt.copy(cam)
                    new.name = str(cam.name) + "_overscan"
                    if how == "viewport":
                        rt.viewport.setCamera(new)
                    cam = new
                with pymxs.animate(self.chk_key.isChecked()):
                    overscan_camera(cam, factor)
                rt.renderWidth, rt.renderHeight = nw, nh
            rt.redrawViews()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Overscan", f"Could not apply the overscan:\n\n{e}")
            return
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            tb._set_status(f"Overscan {nw}×{nh}", "#70aa70", f"{cam.name}: {w}×{h} → {nw}×{nh} (×{factor:.3f})")
        self._reset()


def overscan_camera(cam, factor):
    """Makes the camera see `factor` times wider without moving the original frame:
    Physical / V-Ray → wider film back (focal unchanged); Free / Target → wider FOV."""
    if hasattr(cam, "film_width_mm") and getattr(cam, "film_width_mm", None) is not None:
        cam.film_width_mm = float(cam.film_width_mm) * factor
    elif getattr(cam, "film_width", None) is not None and getattr(cam, "focal_length", None) is not None:
        cam.film_width = float(cam.film_width) * factor
    else:
        cam.fov = math.degrees(2 * math.atan(math.tan(math.radians(float(cam.fov)) / 2.0) * factor))


class BakeCameraDialog(StmToolDialog):
    """Front end of STM_BakeAlembic.ms (its functions do the bake)."""

    def __init__(self, parent=None):
        super().__init__(G_BAKECAM, "Bake Camera",
                         "Copies any camera — an Alembic from Nuke, constrained, linked, on a path, a target "
                         "camera — into a native camera with a key per frame.", parent)
        rt.execute("global STM_BakeCam_NoDialog = true")
        try:
            rt.fileIn(PATH_BAKE_CAM)
        finally:
            rt.execute("STM_BakeCam_NoDialog = false")   # run on its own, the script opens its dialog again
        self._ini = str(rt.STM_BakeCam_ini)

        c = self.card("Source")
        self.src_lbl = self.label("", "value_big"); c.addWidget(self.src_lbl)
        self.src_sub = self.label("", "hint"); c.addWidget(self.src_sub)

        c = self.card("Bake to")
        self.cb_type = QtWidgets.QComboBox()
        self._types = [(str(x[0]), str(x[1])) for x in rt.STM_BakeCam_types()]
        for label, _ in self._types:
            self.cb_type.addItem(label)
        last = str(rt.getINISetting(self._ini, "Bake", "Type"))
        ids = [t for _, t in self._types]
        self.cb_type.setCurrentIndex(ids.index(last) if last in ids else 0)
        self.sp_film = QtWidgets.QDoubleSpinBox(); self.sp_film.setRange(1, 200); self.sp_film.setDecimals(2)
        self.sp_film.setSuffix(" mm"); self.sp_film.setValue(float(rt.GetRendApertureWidth()))
        self.sp_film.setToolTip("Physical / V-Ray: film width of the new camera. The FOV is kept; the focal length comes from it")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        row.addWidget(self.cb_type, 1); row.addWidget(self.label("Film width", "field_lbl")); row.addWidget(self.sp_film)
        c.addLayout(row)

        c = self.card("Frames")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.sp_s = QtWidgets.QSpinBox(); self.sp_e = QtWidgets.QSpinBox()
        for sp in (self.sp_s, self.sp_e):
            sp.setRange(-100000, 100000); sp.setMinimumWidth(90)
        row.addWidget(self.label("Start", "field_lbl")); row.addWidget(self.sp_s)
        row.addWidget(self.label("End", "field_lbl")); row.addWidget(self.sp_e)
        row.addStretch()
        row.addWidget(self.flat_button("Animation range", self._anim_range))
        c.addLayout(row)

        c = self.card("Options")
        self.chk_scale = QtWidgets.QCheckBox("Remove scale from the transform"); self.chk_scale.setChecked(True)
        self.chk_scale.setToolTip("An Alembic from Nuke can bring a scale on the camera node; the baked camera keeps position and rotation only")
        self.chk_bkg = QtWidgets.QCheckBox("Viewport backgrounds off while reading")
        self.chk_bkg.setToolTip("An animated background loads one image per frame and makes it slow; they come back after")
        self.chk_bkg.setChecked(str(rt.getINISetting(self._ini, "Bake", "NoBkg")) != "false")
        self.chk_fast = QtWidgets.QCheckBox("Fast: no viewport redraw")
        self.chk_fast.setToolTip("Much faster. Check the FOV of a zooming camera after: if it comes out constant, bake again without Fast")
        self.chk_fast.setChecked(str(rt.getINISetting(self._ini, "Bake", "Fast")) == "true")
        for w in (self.chk_scale, self.chk_bkg, self.chk_fast):
            c.addWidget(w)

        self.info = self.label("", "result"); self.info.setWordWrap(True)
        self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.bake_btn = self.main_button("Bake", self._bake)
        self.foot.addWidget(self.bake_btn)

        self.cb_type.currentIndexChanged.connect(self._type_changed)
        self.chk_bkg.toggled.connect(lambda v: rt.setINISetting(self._ini, "Bake", "NoBkg", "true" if v else "false"))
        self.chk_fast.toggled.connect(lambda v: rt.setINISetting(self._ini, "Bake", "Fast", "true" if v else "false"))
        self._anim_range()
        self._type_changed()
        self._last_src = None
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh_source); self._timer.start(600)
        self._refresh_source()
        self.resize(480, self.sizeHint().height())

    def _type_changed(self, *a):
        tid = self._types[self.cb_type.currentIndex()][1]
        self.sp_film.setEnabled(tid != "free")
        rt.setINISetting(self._ini, "Bake", "Type", tid)

    def _anim_range(self):
        self.sp_s.setValue(int(round(float(rt.animationRange.start.frame))))
        self.sp_e.setValue(int(round(float(rt.animationRange.end.frame))))

    def _refresh_source(self):
        try:
            src = rt.STM_BakeCam_source()
        except Exception:
            src = None
        if src is None:
            self.src_lbl.setText("No camera selected")
            self.src_sub.setText("Select a camera, or the Alembic object / hierarchy that holds it")
            self.bake_btn.setEnabled(False)
        else:
            self.src_lbl.setText(str(src.name))
            self.src_sub.setText(str(rt.classOf(src)))
            self.bake_btn.setEnabled(True)
            name = str(src.name)
            if name != self._last_src:          # a physical source gives its film width
                for p in ("film_width_mm", "film_width"):
                    fw = getattr(src, p, None)
                    try:
                        if fw is not None and float(fw) > 0:
                            self.sp_film.setValue(float(fw)); break
                    except Exception:
                        pass
        self._last_src = None if src is None else str(src.name)

    def _bake(self):
        src = rt.STM_BakeCam_source()
        if src is None:
            return
        if self.sp_e.value() < self.sp_s.value():
            QtWidgets.QMessageBox.warning(self, "Bake Camera", "End is before Start."); return
        import time
        t0 = time.time()
        tid = self._types[self.cb_type.currentIndex()][1]
        r = rt.STM_BakeCam_bake(src, rt.Name(tid), self.sp_film.value(), self.sp_s.value(), self.sp_e.value(),
                                self.chk_scale.isChecked(), self.chk_bkg.isChecked(), self.chk_fast.isChecked())
        if r is None:
            self.info.setText("Cancelled: nothing was created"); return
        cam, fov_anim, n = r[0], bool(r[1]), int(r[2])
        self.info.setText(f"{cam.name}: {n} frames, transform{' + FOV keys' if fov_anim else ' (FOV constant)'} — {time.time() - t0:.1f} s")
        rt.select(cam)
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            tb._set_status("Camera baked", "#70aa70", f"{cam.name} from {src.name}, {n} frames")




class SuperAttachDialog(StmToolDialog):
    """Front end of tools/STM_SuperAttach.ms (its STM_SA_run / STM_SA_normals do the work)."""
    CFG = os.path.join(PIPE_DIR, "superattach.json")

    def __init__(self, parent=None):
        super().__init__(G_ATTACH, "SuperAttach",
                         "Attaches the selected objects into one mesh — or one per material — "
                         "split into parts of up to 1000 materials so none is lost.", parent)
        path = os.path.join(PATH_TOOLS_DIR, "STM_SuperAttach.ms")
        rt.execute("global STM_SA_NoDialog = true")
        try:
            rt.fileIn(path)
        finally:
            rt.execute("STM_SA_NoDialog = false")      # run on its own, the script opens its dialog again
        cfg = {}
        try:
            with open(self.CFG, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            pass

        c = self.card("Selection")
        row = QtWidgets.QHBoxLayout()
        self.sel_lbl = self.label("", "value_big"); row.addWidget(self.sel_lbl)
        row.addStretch()
        self.sel_sub = self.label("", "value"); row.addWidget(self.sel_sub)
        c.addLayout(row)

        c = self.card("Create")
        self.seg_type = self._segment(c, ["Editable Poly", "Editable Mesh", "Splines / Shapes"], int(cfg.get("type", 1)))
        c = self.card("Attach")
        self.seg_method = self._segment(c, ["All in one mesh", "One per material"], int(cfg.get("method", 1)))
        self.chk_shapes = QtWidgets.QCheckBox("Include renderable shapes")
        self.chk_shapes.setToolTip("Splines with 'Enable in renderer' are attached as their render mesh")
        self.chk_shapes.setChecked(bool(cfg.get("shapes", False)))
        self.chk_layer = QtWidgets.QCheckBox("Put the result in a new layer (named after it)")
        self.chk_layer.setChecked(bool(cfg.get("layer", False)))
        c.addWidget(self.chk_shapes); c.addWidget(self.chk_layer)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.sp_seq = QtWidgets.QSpinBox(); self.sp_seq.setRange(1, 10000); self.sp_seq.setValue(int(cfg.get("seq", 300)))
        self.sp_seq.setMinimumWidth(90)
        row.addWidget(self.label("Objects per part", "field_lbl")); row.addWidget(self.sp_seq); row.addStretch()
        c.addLayout(row)
        c.addWidget(self.label("Lower it if memory runs out. Memory is freed after each part, so a selection "
                               "bigger than one part can't be undone. Cancel in the progress bar (or Escape) stops it.", "hint"))
        for w in c.parentWidget().findChildren(QtWidgets.QLabel):
            if w.objectName() == "hint": w.setWordWrap(True)

        c = self.card("Normals — one object")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.btn_spec = self.flat_button("Specify", lambda: self._normals("specify"),
                                         "Edit Normals › Specify on every normal, then collapses (Editable Poly)")
        self.btn_reset = self.flat_button("Reset", lambda: self._normals("reset"),
                                          "Edit Normals › Reset on every normal, then collapses (Editable Poly)")
        row.addWidget(self.btn_spec); row.addWidget(self.btn_reset); row.addStretch()
        c.addLayout(row)

        self.info = self.label("", "result"); self.info.setWordWrap(True)
        self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Close", self.close))
        self.btn_attach = self.main_button("Attach", self._attach)
        self.foot.addWidget(self.btn_attach)

        for b in self.seg_type.buttons(): b.toggled.connect(self._type_changed)
        self._type_changed()
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh); self._timer.start(500)
        self._refresh()
        self.resize(470, self.sizeHint().height())

    def _segment(self, layout, labels, current):
        row = QtWidgets.QHBoxLayout(); row.setSpacing(0)
        grp = QtWidgets.QButtonGroup(self)
        for i, t in enumerate(labels, 1):
            b = QtWidgets.QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False)
            grp.addButton(b, i); row.addWidget(b)
            if i == current: b.setChecked(True)
        if grp.checkedId() < 1: grp.button(1).setChecked(True)
        row.addStretch()
        layout.addLayout(row)
        return grp

    def _type_changed(self, *a):
        shapes = self.seg_type.checkedId() == 3
        for b in self.seg_method.buttons(): b.setEnabled(not shapes)
        self.chk_shapes.setEnabled(not shapes)

    def _refresh(self):
        try:
            sel = list(rt.selection)
        except Exception:
            sel = []
        geo = sum(1 for o in sel if rt.superClassOf(o) == rt.GeometryClass)
        shp = sum(1 for o in sel if rt.superClassOf(o) == rt.Shape)
        self.sel_lbl.setText(f"{len(sel)} object{'s' if len(sel) != 1 else ''}")
        parts = []
        if geo: parts.append(f"{geo} geometry")
        if shp: parts.append(f"{shp} shape{'s' if shp != 1 else ''}")
        other = len(sel) - geo - shp
        if other: parts.append(f"{other} other")
        self.sel_sub.setText("  ·  ".join(parts) if parts else "Select the objects to attach")
        self.btn_attach.setEnabled(len(sel) > 0)
        one_geo = len(sel) == 1 and geo == 1
        self.btn_spec.setEnabled(one_geo); self.btn_reset.setEnabled(one_geo)

    def _save_cfg(self):
        try:
            os.makedirs(PIPE_DIR, exist_ok=True)
            with open(self.CFG, "w", encoding="utf-8") as f:
                json.dump({"type": self.seg_type.checkedId(), "method": self.seg_method.checkedId(),
                           "shapes": self.chk_shapes.isChecked(), "layer": self.chk_layer.isChecked(),
                           "seq": self.sp_seq.value()}, f, indent=2)
        except Exception:
            pass

    def _attach(self):
        self._save_cfg()
        method = 1 if self.seg_type.checkedId() == 3 else self.seg_method.checkedId()
        try:
            with pymxs.undo(True, "STM_SuperAttach"):
                msg = str(rt.STM_SA_run(self.seg_type.checkedId(), method, self.chk_shapes.isChecked(),
                                        self.chk_layer.isChecked(), self.sp_seq.value()))
        except Exception as e:
            msg = f"Error: {e}"
        self.info.setText(msg)
        rt.redrawViews()
        tb = self.parent()
        if hasattr(tb, "_set_status"):
            ok = not msg.startswith(("Error", "Cancelled", "Select"))
            tb._set_status("Attached" if ok else msg[:22], "#70aa70" if ok else "#d4a017", msg)
        self._refresh()

    def _normals(self, mode):
        try:
            msg = str(rt.STM_SA_normals(rt.Name(mode)))
        except Exception as e:
            msg = f"Error: {e}"
        self.info.setText(msg)
        rt.redrawViews()


class STMDock(QtWidgets.QDockWidget):
    """Dock that is destroyed when closed (X) and cleans up the toolbar timer/callbacks."""
    def closeEvent(self, event):
        w = self.widget()
        if w is not None and hasattr(w, "cleanup"):
            w.cleanup()
        super().closeEvent(event)

def show_studio_toolbar():
    main  = GetQMaxMainWindow()
    title = f"Studio Toolbar for MAX  v{VERSION}"
    # Close any previous instance (current or legacy) so the toolbar isn't duplicated
    for child in main.findChildren(QtWidgets.QDockWidget):
        if (child.objectName() in ("STM_ToolbarDock", "Pipe3DShotManagerDock")
                or child.windowTitle().startswith(("Studio Toolbar for MAX", "Pipe3D Shot Manager"))):
            w = child.widget()
            if w is not None and hasattr(w, "cleanup"):
                try: w.cleanup()
                except: pass
            child.close()
            child.deleteLater()
    dock = STMDock(title, main)
    dock.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    dock.setObjectName("STM_ToolbarDock")
    dock.setFeatures(
        QtWidgets.QDockWidget.DockWidgetMovable   |
        QtWidgets.QDockWidget.DockWidgetFloatable |
        QtWidgets.QDockWidget.DockWidgetClosable  |
        # Vertical title on the left: still the drag handle,
        # but doesn't eat a full-height horizontal strip.
        QtWidgets.QDockWidget.DockWidgetVerticalTitleBar
    )
    dock.setToolTip(f"Studio Toolbar for MAX  v{VERSION} — drag this handle to move / float")
    mgr = StudioToolbar(parent=main)
    dock.setWidget(mgr)
    mgr.setFixedHeight(PANEL_H + 6)
    dock.setStyleSheet(f"""
        QDockWidget {{
            color: {MX_TEXT_DIM};
            font-family: "Tahoma", "Segoe UI", sans-serif;
            font-size: 8pt;
        }}
        QDockWidget::title {{
            background: #303030;
            border-right: 1px solid {MX_SEP};
            padding: 4px 1px;
            text-align: center;
        }}
        QDockWidget::close-button, QDockWidget::float-button {{
            background: transparent; border: none; padding: 0px; icon-size: 10px;
        }}
        QDockWidget::close-button:hover, QDockWidget::float-button:hover {{ background: #505050; }}
    """)
    # Top corners to the top area — the dock spans the full width edge to edge
    main.setCorner(QtCore.Qt.TopLeftCorner,  QtCore.Qt.TopDockWidgetArea)
    main.setCorner(QtCore.Qt.TopRightCorner, QtCore.Qt.TopDockWidgetArea)
    main.addDockWidget(QtCore.Qt.TopDockWidgetArea, dock)

    # Allow re-docking: when the dock becomes top-level (floating)
    # and the user drags it back, Qt handles it with DockWidgetMovable.
    # The issue is setFixedHeight — floating needs free height, docking makes it fixed again.
    def _on_top_level_changed(floating):
        if floating:
            mgr.setMinimumHeight(0)
            mgr.setMaximumHeight(16777215)  # QWIDGETSIZE_MAX
        else:
            mgr.setFixedHeight(PANEL_H + 6)
            main.addDockWidget(QtCore.Qt.TopDockWidgetArea, dock)

    dock.topLevelChanged.connect(_on_top_level_changed)
    dock.show()


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    show_studio_toolbar()
