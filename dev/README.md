# dev — test the toolbar without 3ds Max

These scripts fake `pymxs` / `qtmax` and a pipeline folder tree, then build the real
toolbar with PySide6 so it can be rendered and tested on any machine.

```
pip install PySide6-Essentials
QT_QPA_PLATFORM=offscreen python dev/render_toolbar.py StudioToolbar-max.py toolbar.png
QT_QPA_PLATFORM=offscreen python dev/test_features.py  StudioToolbar-max.py
QT_QPA_PLATFORM=offscreen python dev/preview.py        StudioToolbar-max.py   # toolbar + menus PNGs
QT_QPA_PLATFORM=offscreen python dev/test_copycam.py  StudioToolbar-max.py   # Send To: Nuke / AE / Houdini / Max
QT_QPA_PLATFORM=offscreen python dev/test_nuke_paste.py StudioToolbar-max.py  # Paste From › Nuke
QT_QPA_PLATFORM=offscreen python dev/test_tools.py    StudioToolbar-max.py   # Overscan, Bake Camera, Image Plane, panels
QT_QPA_PLATFORM=offscreen python dev/test_magictools.py StudioToolbar-max.py   # Magic Tools window
QT_QPA_PLATFORM=offscreen python dev/test_renderpasses.py StudioToolbar-max.py   # Render Passes: engine + window
QT_QPA_PLATFORM=offscreen python dev/test_vdb.py       StudioToolbar-max.py   # VDB Volumes: engine + window
QT_QPA_PLATFORM=offscreen python dev/test_setup.py     StudioToolbar-max.py   # Setup dialog tests
QT_QPA_PLATFORM=offscreen python dev/render_setup_pages.py StudioToolbar-max.py setup_   # Setup pages PNGs
QT_QPA_PLATFORM=offscreen python dev/test_studiolibrary.py tools/studiolibrary/studiolibrary.py   # pose engine + UI
python dev/test_lookdev.py "T:\.studio-toolbar\shared"   # Lookdev Rig: build / clay / camera / engines
PYTHONPATH=<StudioToolbar-shared>/python python dev/test_rig_changes.py   # Light Rig: publish list, updates, versions, Light Selects
python dev/test_lightrig.py "T:\.studio-toolbar\shared"  # Light Rig engine: publish / sync / overrides
QT_QPA_PLATFORM=offscreen python dev/test_lightrig_ui.py StudioToolbar-max.py "T:\.studio-toolbar\shared"   # Light Rig window
```

They are not used by the toolbar itself. Fonts differ from Windows (no Tahoma), so
check final looks inside Max.
