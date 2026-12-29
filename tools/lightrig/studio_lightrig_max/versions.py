"""Versions of a published rig: hide one (Retire), bring it back, or copy an older one as the latest.

Files are never deleted or renumbered: a scene only stores "rig + version", and reads the values from the file.
Retired versions are listed in <rig>/_retired.json. install() makes the shared list_versions skip them, so every
"latest" and every selector does. Loading a retired version by number keeps working.
"""

import copy
import json
import os

FILE = "_retired.json"


def _path(root, name):
    return os.path.join(root, name, FILE)


def retired(root, name):
    try:
        with open(_path(root, name), encoding="utf-8") as f:
            return {int(v) for v in json.load(f).get("retired", [])}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def install(R):
    if hasattr(R, "_every_version"):
        return
    every = R._every_version = R.list_versions

    def list_versions(root, name):
        found = every(root, name)
        hidden = retired(root, name) if found else set()
        return [v for v in found if v[0] not in hidden] or found

    R.list_versions = list_versions


def every_version(R, root, name):
    return getattr(R, "_every_version", R.list_versions)(root, name)


def next_version(R, root, name):
    """The number the next publication gets. A retired number is never used again."""
    return max([v for v, _ in every_version(R, root, name)] + [0]) + 1


def _store(root, name, hidden):
    path = _path(root, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "retired": sorted(hidden)}, f)
    os.replace(tmp, path)


def retire(R, root, name, version):
    """Hides a version. Returns the one that is now the latest."""
    shown = [v for v, _ in R.list_versions(root, name)]
    if version not in shown:
        raise ValueError("v%03d is not in the list." % version)
    if len(shown) == 1:
        raise ValueError("It is the only version of %s. Publish another one first." % name)
    _store(root, name, retired(root, name) | {version})
    return R.latest(root, name)[0]


def bring_back(R, root, name, version):
    _store(root, name, retired(root, name) - {version})


def make_latest(R, root, name, version, shot=""):
    """Publishes a copy of an older version as the newest one."""
    rig = copy.deepcopy(R.load_rig(R.version_path(root, name, version)))
    rig["note"] = "Copy of v%03d" % version
    rig["source"] = dict(rig.get("source") or {}, user=R._user(), date=R._now(), piece_from=shot)
    return R.save_rig(root, rig)[0]
