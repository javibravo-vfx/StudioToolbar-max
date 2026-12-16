
## Install

1. Download **StudioToolbar-max-VERSION.zip** below, unzip it and copy its `StudioToolbar-max` folder's contents to the studio drive, e.g. `T:\.studio-toolbar\max\` (so `StudioToolbar-max.py` and the `pipeline` folder are right inside it).
2. Copy `startup\StudioToolbar-max_Start.ms` to Max's startup folder: `%LOCALAPPDATA%\Autodesk\3dsMax\<version> - 64bit\ENU\scripts\startup\`.
   (If the toolbar isn't in `T:\.studio-toolbar\max\`, edit `TOOLBAR_PATH` inside that file.)
3. Restart Max. The toolbar docks at the top.

Nothing else to download. The folder filters are off by default, so any studio layout lists every folder; set the root, prefix and filters in ⚙ ▸ Pipeline Setup (*Load example* fills it with a ready-made studio setup).
Settings are saved per user in `~/.studio-toolbar/`, shared with the other Studio Toolbars.
