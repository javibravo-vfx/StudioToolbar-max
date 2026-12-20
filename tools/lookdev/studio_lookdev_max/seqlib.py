# -*- coding: utf-8 -*-
"""
The sequence's library for Lookdev Rig › Library: the HDRIs / light textures kept with the sequence's rigs
(<sequence shot>/3D/8_lighting/3_publish/lightrig/_library/hdri · lights — see shared studio_lighting/library.py),
and the shot's own folders (<folder of the .max>/hdri · lights).
"""

import os

from pymxs import runtime as rt

from studio_lighting import library as L
from studio_lighting import rig as LR

SHOT_LIGHTS_DIRNAME = "lights"


def _scene_path():
    try:
        return os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else ""
    except Exception:  # noqa: BLE001
        return ""


def context():
    """{"seq", "shot", "seq_shot", "rig_root"} of the open scene, or None outside the pipeline."""
    from .shading_tab import _pipeline
    P = _pipeline()
    path = _scene_path()
    if not (P and path):
        return None
    try:
        info = P.parse_path(path)
        if not info:
            return None
        base = P.pipeline_base(path)
        shots = P.list_shots(info["project"], info["seq"], base)
        task = LR.lighting_task(P.tasks_template())
        root_of = lambda sh: LR.rig_root(P.publish_dir(info["project"], info["seq"], sh, task, base))
        master = LR.find_master_shot(shots, LR.DEFAULT_MASTER_PATTERN, root_of=root_of)
        if not master:
            return None
        return {"seq": info["seq"], "shot": info["shot"], "seq_shot": master, "rig_root": root_of(master)}
    except Exception:  # noqa: BLE001
        return None


def sequence_dir(kind, ctx=None):
    """The sequence's library folder for "hdri" / "lights" (may not exist yet), or None."""
    ctx = ctx if ctx is not None else context()
    return L.library_dir(ctx["rig_root"], L.HDRI if kind == "hdri" else L.LIGHTS) if ctx else None


def used_files(ctx=None):
    ctx = ctx if ctx is not None else context()
    return L.used_files(ctx["rig_root"]) if ctx else set()


def shot_lights_dir(scene_dir, create=False):
    if not scene_dir:
        return None
    p = os.path.join(scene_dir, SHOT_LIGHTS_DIRNAME)
    if create:
        os.makedirs(p, exist_ok=True)
    return p if os.path.isdir(p) else None
