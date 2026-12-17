# -*- coding: utf-8 -*-
"""
stm_pipeline — shared pipeline navigation core for Studio Toolbar
Author: Javi Bravo (VFX)

Pure Python, no DCC imports. Used by the Houdini panel and the Blender add-on
(the 3ds Max toolbar has its own copy of these rules; both read the same config).

Folder convention (same as Studio Toolbar for MAX):
    <root>/<prefix><PROJECT>/<SEQ>/<PROJECT>_<SHOT>/3D/<TASK>/<sub_projects|sub_review|sub_publish>/

Config: ~/.studio-toolbar/pipeline_config.ini (JSON, written by the Max Setup dialog).
Last selection: ~/.studio-toolbar/pipeline_state.ini (shared with Max: keys project/sequence/shot/task).
"""

import os, re, json, sys, subprocess
from datetime import datetime

CORE_VERSION = "0.6.2"

# ── Defaults (mirror USER CONFIG in StudioToolbar-max.py) ─────────────────────
PIPELINE_DEFAULTS = {
    "root_drive":         "T:",
    "project_prefix":     "",             # "" = every folder in the root is a project
    "seq_exclude":        "",
    "tasks":              "1_matchmove,2_model,3_retopo,4_rigging,5_shaders,6_animation,7_fx,8_lighting",
    "sub_projects":       "1_projects",
    "sub_review":         "2_review",
    "sub_publish":        "3_publish",
    "extra_subs":         "",
    "task_projects_subs": json.dumps({          # same as EXAMPLE_SETUP and VFX Explorer
        "1_matchmove": ["footage", "scan", "undistort", "import"],
        "2_model":     ["textures", "import", "refs"],
        "3_retopo":    [],
        "4_rigging":   ["import"],
        "5_shaders":   ["textures", "refs"],
        "6_animation": ["cache", "import"],
        "7_fx":        ["textures", "cache"],
        "8_lighting":  ["textures", "hdri", "lightrig", "import", "refs", "cache"],
    }),
    "thumb_subfolder":    "2_review",
    "thumb_subdir":       "snapshots",
    "snap_inc_maxfile":   False,
    "snap_inc_shot":      False,
    "snap_inc_task":      False,
    "snap_inc_camera":    True,
    "render_sep":         "_",
    # Folder filters (like VFX Explorer): comma-separated, wildcards * ? [0-9], case-insensitive,
    # {project} = the project code. Empty Show = every folder. Sequence Hide = seq_exclude.
    # Off by default (every folder listed); the example values are in EXAMPLE_SETUP.
    "seq_show":           "",
    "shot_show":          "",
    "shot_hide":          "",
    "plates_folder":      "_input",
}

# Ready-made studio setup: Pipeline Setup ▸ Load example (button), never applied by itself.
# VFX Explorer has the same one (Settings › Pipeline ▸ Load example).
EXAMPLE_SETUP = dict(PIPELINE_DEFAULTS,
    root_drive="T:", project_prefix="VFX-",
    seq_show="[0-9]*", seq_exclude="3D,SOURCE,FOOTAGE,AUDIO,RENDER", seq_hide="",
    shot_show="{project}_*", shot_hide="_*",
    tasks="1_matchmove,2_model,3_retopo,4_rigging,5_shaders,6_animation,7_fx,8_lighting",
    sub_projects="1_projects", sub_review="2_review", sub_publish="3_publish", extra_subs="",
    task_projects_subs=json.dumps({
        "1_matchmove": ["footage", "scan", "undistort", "import"],
        "2_model":     ["textures", "import", "refs"],
        "3_retopo":    [],
        "4_rigging":   ["import"],
        "5_shaders":   ["textures", "refs"],
        "6_animation": ["cache", "import"],
        "7_fx":        ["textures", "cache"],
        "8_lighting":  ["textures", "hdri", "lightrig", "import", "refs", "cache"],
    }),
    departments=json.dumps([
        {"name": "3D", "has_tasks": True},
        {"name": "DMP", "has_tasks": False, "folders": ["1_projects", "2_review", "3_publish"],
         "master": "1_projects", "inner": []},
        {"name": "Comp", "has_tasks": False, "folders": ["0_assets", "1_projects", "2_prerenders", "3_review", "4_publish"],
         "master": "1_projects", "inner": []},
    ]),
    thumb_subfolder="2_review", thumb_subdir="snapshots",
    snap_inc_maxfile=False, snap_inc_shot=False, snap_inc_task=False, snap_inc_camera=True,
    render_sep="_", plates_folder="_input",
)

DEPT_FOLDER = "3D"     # department folder inside each shot (fixed in the Max toolbar too)

PIPE_DIR     = os.path.expanduser(os.path.join("~", ".studio-toolbar"))
STATE_PATH   = os.path.join(PIPE_DIR, "pipeline_state.ini")
CONFIG_PATH  = os.path.join(PIPE_DIR, "pipeline_config.ini")
PRESETS_PATH = os.path.join(PIPE_DIR, "pipeline_presets.json")
ICON_DIR     = os.path.join(PIPE_DIR, "icons")

IS_WIN = sys.platform.startswith("win")

# ── Config ────────────────────────────────────────────────────────────────────
_CFG_CACHE = {"mtime": None, "data": None}

# ── Existing installs keep their setup ────────────────────────────────────────
# Before core 0.6 the built-in defaults were a studio's own (prefix VFX-, numbered sequences…).
# A toolbar that was already used (config or state file on disk) gets those old values written
# into its config once, for any key it never saved, so an update never changes a working setup.
# A new install (no files yet) is marked right away and keeps the open defaults.
DEFAULTS_VERSION = 4
LEGACY_DEFAULTS = {
    "project_prefix": "VFX-",
    "seq_exclude":    "3D,SOURCE,FOOTAGE,AUDIO,RENDER",
    "seq_show":       "[0-9]*",
    "shot_show":      "{project}_*",
    "shot_hide":      "",
    # core 0.6.1: task folders and department order
    "task_projects_subs": json.dumps({
        "1_matchmove": ["textures", "import", "footage"], "2_model": ["textures"], "3_retopo": ["textures"],
        "4_rigging": ["textures"], "5_shaders": ["textures"], "6_animation": ["cache"], "7_fx": ["cache"],
        "8_lighting": ["textures", "hdri", "import", "refes", "cache"]}),
    "departments": json.dumps([
        {"name": "3D", "has_tasks": True},
        {"name": "Comp", "has_tasks": False, "folders": ["0_assets", "1_projects", "2_prerenders", "3_review", "4_publish"]},
        {"name": "DMP", "has_tasks": False, "folders": ["1_projects", "2_review", "3_publish"]}]),
}
_MIGRATED = {"done": False}

def _add_lightrig_folder(stored):
    """core 0.6.2: lighting tasks get a lightrig folder (Light Rig keeps each shot's setup there).
    Added to every task with 'light' in its name, in a config that lists its task folders."""
    raw = stored.get("task_projects_subs")
    if not raw: return
    try:
        m = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except Exception:
        return
    changed = False
    for task, subs in m.items():
        if "light" in str(task).lower() and isinstance(subs, list) and "lightrig" not in subs:
            i = subs.index("hdri") + 1 if "hdri" in subs else len(subs)
            subs.insert(i, "lightrig"); changed = True
    if changed:
        stored["task_projects_subs"] = json.dumps(m)

def migrate_legacy_defaults():
    if _MIGRATED["done"]: return
    _MIGRATED["done"] = True
    try:
        has_cfg, has_state = os.path.isfile(CONFIG_PATH), os.path.isfile(STATE_PATH)
        stored = {}
        if has_cfg:
            with open(CONFIG_PATH, "r") as f: stored = json.load(f)
        ver = int(stored.get("defaults_version", 1))
        if ver >= DEFAULTS_VERSION: return
        if ver < 3 and (has_cfg or has_state):
            for k, v in LEGACY_DEFAULTS.items(): stored.setdefault(k, v)
        if ver < 4:
            _add_lightrig_folder(stored)
        stored["defaults_version"] = DEFAULTS_VERSION
        os.makedirs(PIPE_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w") as f: json.dump(stored, f, indent=2)
        _CFG_CACHE["data"] = None
    except Exception as e:
        print(f"[STM] defaults migration skipped: {e}")

def cfg():
    """Active config (pipeline_config.ini merged over defaults). Re-read only when the file changes."""
    migrate_legacy_defaults()
    try:    mtime = os.path.getmtime(CONFIG_PATH)
    except OSError: mtime = None
    if _CFG_CACHE["data"] is not None and _CFG_CACHE["mtime"] == mtime:
        return dict(_CFG_CACHE["data"])
    data = dict(PIPELINE_DEFAULTS)
    if mtime is not None:
        try:
            with open(CONFIG_PATH, "r") as f:
                data.update(json.load(f))
        except Exception as e:
            print(f"[STM] pipeline_config read error: {e}")
    # Optional per-machine root override (handy on Linux/macOS where T: doesn't exist)
    env_root = os.environ.get("STM_ROOT")
    if env_root:
        data["root_drive"] = env_root
    _CFG_CACHE.update(mtime=mtime, data=data)
    return dict(data)

def cfg_raw():
    """Config exactly as stored (defaults + file), without the STM_ROOT override.
    Use this to edit and save the shared file, so a machine override never leaks into it."""
    migrate_legacy_defaults()
    data = dict(PIPELINE_DEFAULTS)
    try:
        with open(CONFIG_PATH, "r") as f:
            data.update(json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"[STM] pipeline_config read error: {e}")
    return data

def save_cfg(data):
    """Write pipeline_config.ini (shared with Max). Keys this tool doesn't know are kept."""
    merged = cfg_raw(); merged.update(data)
    os.makedirs(PIPE_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(merged, f, indent=2)
    _CFG_CACHE["data"] = None

def load_presets():
    try:
        with open(PRESETS_PATH, "r") as f: return json.load(f)
    except Exception: return {}

def save_presets(presets):
    os.makedirs(PIPE_DIR, exist_ok=True)
    with open(PRESETS_PATH, "w") as f: json.dump(presets, f, indent=2)

def prefix():
    return cfg().get("project_prefix", "") or ""

_SYSTEM_DIRS = {"system volume information", "recycler", "recycled", "lost+found"}

def is_project_dir(name, pfx=None):
    """A project folder: starts with the prefix (any folder when there is none), not a system folder."""
    pfx = prefix() if pfx is None else pfx
    return (name.startswith(pfx) and len(name) > len(pfx) and not name.startswith(("$", "."))
            and name.lower() not in _SYSTEM_DIRS)

def tasks_template():
    return [t.strip() for t in cfg()["tasks"].split(",") if t.strip()]

def subfolders():
    """Ordered task subfolders: projects, review, publish, extras."""
    c = cfg(); subs = []
    for key in ("sub_projects", "sub_review", "sub_publish"):
        v = c.get(key, "").strip()
        if v: subs.append(v)
    subs += [v.strip() for v in c.get("extra_subs", "").split(",") if v.strip()]
    return subs

def seq_exclude():
    return [s.strip().upper() for s in cfg()["seq_exclude"].split(",") if s.strip()]

def task_projects_subs(task):
    raw = cfg().get("task_projects_subs", "")
    if raw:
        try:
            mapping = json.loads(raw) if isinstance(raw, str) else raw
            if task in mapping: return list(mapping[task])
        except Exception: pass
    return ["textures"]

# ── State (shared with Max) ───────────────────────────────────────────────────
def load_state():
    try:
        with open(STATE_PATH, "r") as f: return json.load(f)
    except Exception: return {}

def save_state(data):
    try:
        os.makedirs(PIPE_DIR, exist_ok=True)
        cur = load_state(); cur.update(data)
        with open(STATE_PATH, "w") as f: json.dump(cur, f, indent=2)
    except Exception as e:
        print(f"[STM] state write error: {e}")

# ── Paths ─────────────────────────────────────────────────────────────────────
def _split(path):
    return [p for p in str(path or "").replace("\\", "/").split("/") if p]

def pipeline_base(hint_path=None):
    """Folder that contains the <prefix>XXX projects.
    If hint_path (the open scene) is inside a project, use the folder above it;
    otherwise the configured root_drive."""
    pfx = prefix()
    if hint_path and pfx:
        norm = str(hint_path).replace("\\", "/")
        parts = norm.split("/")
        for i, p in enumerate(parts):
            if p.startswith(pfx) and i > 0:
                base = "/".join(parts[:i])
                if base == "": base = "/"
                if re.fullmatch(r"[A-Za-z]:", base): base += "/"
                return os.path.normpath(base)
    root = str(cfg().get("root_drive", "T:")).rstrip("/\\")
    if re.fullmatch(r"[A-Za-z]:", root): root += os.sep      # "T:" → "T:\" (drive root, not cwd)
    return os.path.normpath(root or "/")

def project_index(parts):
    """Index of the project folder in a split path (see _split): the first folder with the prefix,
    or — with no prefix — the folder right under the root."""
    pfx = prefix()
    if pfx:
        return next((i for i, p in enumerate(parts) if p.startswith(pfx) and len(p) > len(pfx)), None)
    rp = [x.lower() for x in _split(pipeline_base())]
    n = len(rp)
    if n and len(parts) > n and [x.lower() for x in parts[:n]] == rp and is_project_dir(parts[n], ""):
        return n
    return None

def project_of(path):
    """Project name of a path inside the pipeline, or ""."""
    parts = _split(path); i = project_index(parts)
    return parts[i][len(prefix()):] if i is not None else ""

def listdirs(path):
    """Subfolders, sorted. os.scandir knows what's a folder without asking the disk again
    for every entry (on a network drive that's one round trip instead of hundreds)."""
    try:
        with os.scandir(path) as it:
            return sorted(e.name for e in it if e.is_dir())
    except Exception:
        return []

def reachable(path, timeout=3.0):
    """True when path answers within timeout. A dead network drive can block os calls for a
    minute on Windows, so the check runs in a helper thread and we stop waiting after timeout."""
    import threading
    box = {}
    def probe():
        try: box["ok"] = os.path.isdir(path)
        except Exception: box["ok"] = False
    t = threading.Thread(target=probe, daemon=True); t.start(); t.join(timeout)
    return bool(box.get("ok"))

def project_dir(project, base=None):
    return os.path.join(base or pipeline_base(), f"{prefix()}{project}")

def shot_dir(project, seq, shot, base=None):
    if not all([project, seq, shot]): return None
    return os.path.join(project_dir(project, base), seq, shot)

def task_dir(project, seq, shot, task, sub=None, base=None):
    sd = shot_dir(project, seq, shot, base)
    if not sd or not task: return None
    d = os.path.join(sd, DEPT_FOLDER, task)
    return os.path.join(d, sub) if sub else d

def scenes_dir(project, seq, shot, task, base=None):
    return task_dir(project, seq, shot, task, cfg()["sub_projects"], base)

def review_dir(project, seq, shot, task, base=None):
    return task_dir(project, seq, shot, task, cfg()["sub_review"], base)

def publish_dir(project, seq, shot, task, base=None):
    return task_dir(project, seq, shot, task, cfg()["sub_publish"], base)

def snapshot_dir(project, seq, shot, task, base=None):
    c = cfg()
    d = task_dir(project, seq, shot, task, c.get("thumb_subfolder", c.get("sub_review")), base)
    sub = c.get("thumb_subdir", "").strip()
    return os.path.join(d, sub) if d and sub else d

# ── Folder filters (Pipeline Setup ▸ Project) ─────────────────────────────────
def patterns(key):
    """A filter from the config as a list; a missing key uses the default, an empty one = no filter."""
    v = cfg().get(key)
    v = PIPELINE_DEFAULTS.get(key, "") if v is None else v
    return [x.strip() for x in str(v).replace("\n", ",").split(",") if x.strip()]

def match_any(name, pats, project=""):
    import fnmatch
    n = name.lower()
    return any(fnmatch.fnmatchcase(n, p.replace("{project}", project or "").replace("{PROJECT}", project or "").lower())
               for p in pats)

def filter_dirs(dirs, show, hide, project=""):
    if show: dirs = [d for d in dirs if match_any(d, show, project)]
    if hide: dirs = [d for d in dirs if not match_any(d, hide, project)]
    return dirs

# ── Listing ───────────────────────────────────────────────────────────────────
def list_projects(base=None):
    pfx = prefix()
    return [d[len(pfx):] for d in listdirs(base or pipeline_base()) if is_project_dir(d, pfx)]

def list_sequences(project, base=None):
    """Sequence / episode folders: Show (default: every folder) minus Hide (seq_exclude: 3D, FOOTAGE…)."""
    if not project: return []
    dirs = [d for d in listdirs(project_dir(project, base)) if not d.startswith(".")]
    return filter_dirs(dirs, patterns("seq_show"), patterns("seq_exclude") + patterns("seq_hide"), project)

def list_shots(project, seq, base=None):
    """Shot folders: Show (default: every folder) minus Hide."""
    if not (project and seq): return []
    dirs = [d for d in listdirs(os.path.join(project_dir(project, base), seq)) if not d.startswith(".")]
    return filter_dirs(dirs, patterns("shot_show"), patterns("shot_hide"), project)

# ── Departments (Pipeline Setup ▸ Departments) ────────────────────────────────
# Folders at the 3D level of each shot. Like VFX Explorer, each one either has tasks
# (Dept/<task>/<folders>) or goes straight to its folders (Comp/1_projects…).
# 3D keeps its tasks and folders in the classic keys (tasks, sub_*, task_projects_subs) so
# every toolbar reads them as before; the others are stored in "departments":
#   [{"name": "3D", "has_tasks": true},
#    {"name": "Comp", "has_tasks": false, "folders": [...], "master": "1_projects", "inner": [...]},
#    {"name": "FX2", "has_tasks": true, "folders": [...], "master": "1_projects", "tasks": [["1_sim", ["cache"]], ...]}]
# "master" is the scenes / scripts folder (ticked in the Setup); 3D's is sub_projects.
DEFAULT_DEPARTMENTS = [                                   # same order as EXAMPLE_SETUP and VFX Explorer
    {"name": DEPT_FOLDER, "has_tasks": True},
    {"name": "DMP",  "has_tasks": False, "folders": ["1_projects", "2_review", "3_publish"]},
    {"name": "Comp", "has_tasks": False, "folders": ["0_assets", "1_projects", "2_prerenders", "3_review", "4_publish"]},
]
DEFAULT_STAGES = ["1_projects", "2_review", "3_publish"]

def _subs_of(c):
    subs = [c.get(k, "").strip() for k in ("sub_projects", "sub_review", "sub_publish") if c.get(k, "").strip()]
    return subs + [v.strip() for v in str(c.get("extra_subs", "")).split(",") if v.strip()]

def _psubs_of(c):
    raw = c.get("task_projects_subs", "")
    try:
        m = json.loads(raw) if isinstance(raw, str) and raw else (raw or {})
        return {str(k): [str(x) for x in v] for k, v in m.items()}
    except Exception:
        return {}

def master_of(folders, master=None):
    """The scenes / scripts folder: the ticked one, else the first named …project…, else the first."""
    folders = list(folders or [])
    if master and any(f.lower() == str(master).lower() for f in folders):
        return next(f for f in folders if f.lower() == str(master).lower())
    return next((f for f in folders if "project" in f.lower()), folders[0] if folders else None)

def departments(c=None):
    """[{name, has_tasks, folders, master, tasks: [(task, [subfolders inside its master folder])]}] in Setup order.
    3D is always there, with its tasks / folders from the classic keys."""
    c = cfg() if c is None else c
    raw = c.get("departments") or c.get("nuke_depts")
    items = None
    if raw:
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(data, dict):                          # 0.5: {"Comp": [folders]}
                items = [{"name": k, "has_tasks": False, "folders": list(v)} for k, v in data.items()]
            elif isinstance(data, list):
                items = [dict(d) for d in data if isinstance(d, dict) and str(d.get("name", "")).strip()]
        except Exception:
            items = None
    if not items:
        items = [dict(d) for d in DEFAULT_DEPARTMENTS]
    out, seen = [], set()
    for d in items:
        name = str(d["name"]).strip()
        if name.lower() in seen: continue
        seen.add(name.lower())
        if name.lower() == DEPT_FOLDER.lower():
            out.append(_three_d(c))
        elif d.get("has_tasks"):
            folders = [str(x) for x in d.get("folders") or DEFAULT_STAGES]
            out.append({"name": name, "has_tasks": True, "folders": folders, "master": master_of(folders, d.get("master")),
                        "tasks": [(str(t[0]), [str(x) for x in t[1]]) for t in d.get("tasks", []) if t]})
        else:
            folders = [str(x) for x in d.get("folders", DEFAULT_STAGES)]
            out.append({"name": name, "has_tasks": False, "folders": folders, "master": master_of(folders, d.get("master")),
                        "inner": [str(x) for x in d.get("inner", [])], "tasks": []})
    if DEPT_FOLDER.lower() not in seen:
        out.insert(0, _three_d(c))
    return out

def _three_d(c):
    psubs = _psubs_of(c)
    tasks = [t.strip() for t in str(c.get("tasks", "")).split(",") if t.strip()]
    folders = _subs_of(c) or list(DEFAULT_STAGES)
    return {"name": DEPT_FOLDER, "has_tasks": True, "folders": folders,
            "master": (c.get("sub_projects") or "").strip() or folders[0],
            "tasks": [(t, psubs.get(t, ["textures"])) for t in tasks]}

def department(name, c=None):
    return next((d for d in departments(c) if d["name"].lower() == str(name or "").lower()), None)

def create_dept(project, seq, shot, dept, base=None):
    """A department without tasks: its folders, and the inner folders inside its master."""
    sd = shot_dir(project, seq, shot, base)
    if not sd: return None
    d = department(dept) or {"folders": [], "master": None, "inner": []}
    dd = os.path.join(sd, dept)
    os.makedirs(dd, exist_ok=True)
    for f in d.get("folders", []):
        os.makedirs(os.path.join(dd, f), exist_ok=True)
    if d.get("master"):
        for x in d.get("inner", []):
            os.makedirs(os.path.join(dd, d["master"], x), exist_ok=True)
    return dd

def create_dept_task(project, seq, shot, dept, task, base=None):
    """Dept/<task>/<1st folder>/<inner…> + the other folders (any department with tasks)."""
    if str(dept).lower() == DEPT_FOLDER.lower():
        return create_task(project, seq, shot, task, base)
    d = department(dept)
    sd = shot_dir(project, seq, shot, base)
    if not (d and sd and task): return None
    td = os.path.join(sd, dept, task)
    folders = d["folders"] or list(DEFAULT_STAGES)
    master = d.get("master") or folders[0]
    inner = dict(d["tasks"]).get(task, [])
    for x in inner or [""]:
        os.makedirs(os.path.join(td, master, x) if x else os.path.join(td, master), exist_ok=True)
    for f in folders:
        os.makedirs(os.path.join(td, f), exist_ok=True)
    return td

def plates_rel():
    """Plates folder inside each shot (Pipeline Setup ▸ Departments)."""
    c = cfg()
    v = c.get("plates_folder") or PIPELINE_DEFAULTS["plates_folder"]
    return "/".join(x for x in str(v).replace("\\", "/").split("/") if x.strip())

def list_tasks(project, seq, shot, base=None):
    sd = shot_dir(project, seq, shot, base)
    return listdirs(os.path.join(sd, DEPT_FOLDER)) if sd else []

def missing_tasks(project, seq, shot, base=None):
    existing = set(list_tasks(project, seq, shot, base))
    return [t for t in tasks_template() if t not in existing]

# ── Parse a file path back into the pipeline ──────────────────────────────────
def parse_path(path):
    """…/<prefix>XXX/seq/shot/3D/task/… → dict(project, seq, shot, task) or None."""
    pfx = prefix()
    parts = _split(path)
    idx = project_index(parts)
    if idx is None or len(parts) <= idx + 2: return None
    return {
        "project": parts[idx][len(pfx):],
        "seq":     parts[idx + 1],
        "shot":    parts[idx + 2],
        "task":    parts[idx + 4] if len(parts) > idx + 4 and parts[idx + 3].lower() == DEPT_FOLDER.lower() else "",
    }

def same_place(a, b, keys=("project", "seq", "shot", "task")):
    """Case-insensitive compare of two pipeline dicts (Windows paths are case-insensitive)."""
    if not a or not b: return False
    return all(str(a.get(k) or "").lower() == str(b.get(k) or "").lower() for k in keys)

# ── Scene versions ────────────────────────────────────────────────────────────
def task_clean(task):
    """'2_model' → 'model'"""
    return task.split("_", 1)[-1] if "_" in task else task

def scene_base_name(shot, task):
    return f"{shot}_{task_clean(task)}"

def list_scenes(folder, exts):
    """Scene files in folder (exts like ('.hip','.hiplc')), newest first."""
    if not folder or not os.path.isdir(folder): return []
    exts = tuple(e.lower() for e in exts)
    files = [f for f in os.listdir(folder) if f.lower().endswith(exts)]
    return sorted(files, key=lambda f: os.path.getmtime(os.path.join(folder, f)), reverse=True)

def latest_version(folder, base_name, exts):
    """Highest _v### for base_name with any of exts (0 if none)."""
    if not folder or not os.path.isdir(folder): return 0
    alt = "|".join(re.escape(e.lstrip(".")) for e in exts)
    rx = re.compile(r"^" + re.escape(base_name) + r"_v(\d+)\.(?:" + alt + r")$", re.IGNORECASE)
    best = 0
    for f in os.listdir(folder):
        m = rx.match(f)
        if m: best = max(best, int(m.group(1)))
    return best

def next_scene_path(project, seq, shot, task, ext, all_exts=None, base=None):
    """<scenes>/<shot>_<task>_v###<ext> with the next free version.
    all_exts: every extension that counts as a version (e.g. .hip/.hiplc/.hipnc)."""
    folder = scenes_dir(project, seq, shot, task, base)
    if not folder: return None
    name = scene_base_name(shot, task)
    v = latest_version(folder, name, all_exts or (ext,)) + 1
    return os.path.join(folder, f"{name}_v{v:03d}{ext}")

def render_target(publish_base, shot, task, scene_name, use_shot_name):
    """Max SET RENDER naming. Returns (prefix, version, pad):
    prefix  = <shot>_<task> (use_shot_name or no scene name) or the scene name without _v###
    version = always the open scene's _v### (1 if it has none)."""
    raw = os.path.splitext(os.path.basename(scene_name or ""))[0]
    if use_shot_name or not raw:
        pfx = scene_base_name(shot, task)
    else:
        m = re.match(r"^(.+?)(_v\d+)?$", raw)
        pfx = m.group(1) if m else raw
    mv = re.search(r"_v(\d+)$", raw)
    ver, pad = (int(mv.group(1)), len(mv.group(1))) if mv else (1, 3)
    return pfx, ver, pad

def next_free_render_version(publish_base, prefix, current, pad):
    rx = re.compile(r"^" + re.escape(prefix) + r"_v(\d+)$", re.IGNORECASE)
    used = []
    if os.path.isdir(publish_base):
        used = [int(m.group(1)) for d in os.listdir(publish_base) if (m := rx.match(d))]
    return f"{prefix}_v{max(used + [current]) + 1:0{pad}d}"

def describe_file(path):
    when = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d %b %H:%M")
    return f"{os.path.basename(path)}      {when}"

# ── Folder creation ───────────────────────────────────────────────────────────
def create_task(project, seq, shot, task, base=None):
    """Create a task folder with the configured subfolders (same as the + button in Max)."""
    tdir = task_dir(project, seq, shot, task, base=base)
    if not tdir: return None
    subs = subfolders()
    proj_sub = subs[0] if subs else "1_projects"
    psubs = task_projects_subs(task)
    for ps in psubs:
        os.makedirs(os.path.join(tdir, proj_sub, ps), exist_ok=True)
    if not psubs:
        os.makedirs(os.path.join(tdir, proj_sub), exist_ok=True)
    for sub in subs[1:]:
        os.makedirs(os.path.join(tdir, sub), exist_ok=True)
    return tdir

# ── OS helpers ────────────────────────────────────────────────────────────────
def open_folder(path):
    """Open a folder in the OS file browser (Explorer / Finder / xdg-open)."""
    if not path or not os.path.isdir(path): return False
    try:
        if IS_WIN:                    os.startfile(path)
        elif sys.platform == "darwin": subprocess.Popen(["open", path])
        else:                         subprocess.Popen(["xdg-open", path])
        return True
    except Exception as e:
        print(f"[STM] open folder: {e}")
        return False
