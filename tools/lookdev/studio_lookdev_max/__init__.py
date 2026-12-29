"""Studio Toolbar · Lookdev Rig for 3ds Max (turntable / lookdev setup with shared HDRIs)."""

__version__ = "0.10.0"


def show(view="shading", icons=None):
    """view: shading (Lookdev Rig), library (HDRI Library) or turntable."""
    from . import ui
    return ui.show(view, icons)
