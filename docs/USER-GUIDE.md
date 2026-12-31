# Studio Toolbar for 3ds Max

> Full reference. For download and install, see the [README](../README.md).

[![3ds Max](https://img.shields.io/badge/3ds%20Max-2024%2B-0696D7)](https://www.autodesk.com/products/3ds-max/) ![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white) ![Qt](https://img.shields.io/badge/PySide-6-41CD52?logo=qt&logoColor=white) ![Platform](https://img.shields.io/badge/platform-Windows-555) [![Houdini](https://img.shields.io/badge/also%20for-Houdini-FF4713)](https://github.com/javibravo-vfx/StudioToolbar-houdini) [![Maya](https://img.shields.io/badge/also%20for-Maya-37A5CC)](https://github.com/javibravo-vfx/StudioToolbar-maya) [![Blender](https://img.shields.io/badge/also%20for-Blender-E87D0D?logo=blender&logoColor=white)](https://github.com/javibravo-vfx/StudioToolbar-blender)

A dockable pipeline toolbar for **3ds Max** built with Python / PySide6.  
Designed for VFX studios — manages resolution, film size, FPS, pipeline navigation, and shot actions from a single persistent dock.

![Studio Toolbar](screenshot.png)

---

## Features

| Section | What it does |
|---|---|
| **Tools** | Quick-launch buttons: **Image Plane** (menu: create on the selected camera, controls, delete), Remove Background, **Paste From** (creates what was copied in 3D Camera Pin, BackplateLab, Send To, or a Camera node copied in Nuke with Ctrl+C — matchmoves without Alembic), **Send To** (the selection — cameras, lights, objects as cards / solids from their pivot — with its animation, for Nuke, After Effects, Houdini or another Max; no files), **Lookdev Rig** (camera, chrome/grey balls, colour chart, shadow catcher and HDRI dome turntable around the selection; uses a selected camera's framing; live camera Orbit / Height / Distance / Zoom and From view; turntable start / frames / direction live; render queue of several HDRIs with beauty and clay passes; clay toggle; live HDRI swap / rotation / exposure; settings kept through Delete + Build, Reset to defaults; library thumbnails — drag one onto any Bitmap / VRayBitmap slot, or double-click / right-click › Apply on selected light for any dome in the scene), Studio Library — plus a **TOOLS ▾** menu with Overscan, Show Textures, Bake Camera (any camera, Alembic too, baked to a Standard, Physical or V-Ray camera) and every script in `tools/` (subfolders become submenus — **Magic Tools**: Dummy ⇄ Point keeping links / keys / references, a Point or Dummy box that wraps a picked object without moving its pivot, one-click pivots on the bounding box, Match transform / size, Bake to world, helper at selection, Freeze transform). Right-click the toolbar background for Overscan / Show Textures / Bake Camera / Pipeline Setup |
| **Resolution** | W×H spinners, live aspect ratio, aspect lock, ×2 / ½. Preset list (arrow inside the label field) with your saved presets and standard formats (HD, UHD, DCI 2K/4K, Scope, square, vertical…) |
| **Film gate** | Reads/writes aperture for Standard, V-Ray and Physical cameras. Preset list includes common cinema sensor widths (ARRI Alexa 35 / Mini / Mini LF, RED V-Raptor / Komodo, Sony Venice 2, Blackmagic, Super 35…) |
| **FPS / Units** | Live sync; click FPS to switch frame rate |
| **Pipeline** | Project → Sequence → Shot → Task dropdowns from the filesystem, **+** to create task folders, folder button to open shot / task / subfolders in Explorer |
| **Viewport Snapshot** | Saves a `.jpg` of the active viewport — configurable filename parts and destination. Right-click opens the snapshots folder |
| **Actions** | **OPEN ▾** (browse, or pick a recent version of the task) · **SAVE ▾** (dialog, or save next version in one click) · **GET** (reads shot/task from the open file — glows amber when the dropdowns don't match the open file) · **PATHS** (project paths, stored in the .max and restored on open) · **SET RENDER** (publish output incl. render elements / V-Ray / Arnold; asks before overwriting) · **RESET** |
| **Status** | Coloured result of the last action; click for a history with full paths (click an entry to copy) |
| **Setup** | Pipeline Setup shared by every Studio Toolbar — Project (folder filters) · Departments · Tasks · Output · About — with presets |

---

## Requirements

- **3ds Max 2024+** (PySide6)
- **pymxs** + **qtmax** (bundled with Max)
- Python 3.x (bundled with Max)

---

## Installation

1. **Copy the repo to your studio drive**, e.g.:
   ```
   T:\.studio-toolbar\max\
   ```
   (`dev/` and `docs/` are not needed there.)

2. **Make it start with 3ds Max** — copy `startup/StudioToolbar-max_Start.ms` into a Max startup folder:

   | Scope | Folder |
   |---|---|
   | Per user (no admin) | `%LOCALAPPDATA%\Autodesk\3dsMax\<version> - 64bit\ENU\scripts\startup\` |
   | All users (admin) | `C:\Program Files\Autodesk\3ds Max <version>\scripts\Startup\` |

   Restart Max — the toolbar docks at the top. If the toolbar lives somewhere other than
   `T:\.studio-toolbar\max\`, edit `TOOLBAR_PATH` inside the startup file.

3. **Configure your pipeline** with the ⚙ Setup button (root drive, project prefix, folder filters,
   departments, tasks, snapshots) — the same Pipeline Setup as the Nuke, Maya, Houdini and Blender toolbars. Settings are saved per user in `%USERPROFILE%\.studio-toolbar\`.
   The **USER CONFIG** block at the top of `StudioToolbar-max.py` only holds the defaults used
   the first time. The tools are found next to the toolbar (`max\tools\…`), so the toolbar runs from any drive.

To launch it manually instead (e.g. to test a new version):
```maxscript
python.ExecuteFile @"T:\.studio-toolbar\max\StudioToolbar-max.py"
```

---

## Folder Structure

On the studio drive (Studio Installer puts `max` and `shared` there; `addons` and `scripts` are yours):

```
T:\.studio-toolbar\
  max\                      ← this repo (core) — don't edit by hand, updates replace it
  shared\                   ← data and code shared by every DCC toolbar (lookdev, light rig, poses)
  addons\<add-on>\          ← add-ons: Max2ALL, DrivingLab, Studio Outliner… each with an addon.json
  scripts\                  ← your own scripts → TOOLS ▾ › Scripts
```

The repo:

```
StudioToolbar-max.py     ← main script (run this): toolbar, menus, Pipeline Setup; loads each tools/*/ui.py
pipeline/                ← shared core + Pipeline Setup (same files as the other toolbars) — needed
  stm_pipeline.py
  stm_qt.py
tools/                   ← the toolbar's tools, one folder each
  overscan/        overscan.ms + ui.py (window)
  bakecamera/      bakecamera.ms + ui.py
  imageplane/      imageplane.ms, removeback.ms
  showtextures/    showtextures.ms
  lookdev/         lookdev.py (launcher) + studio_lookdev_max/ (builder, dialog, render-engine adapters)
  lightrig/        studio_lightrig_max/ (publish / sync / shot setup) + ui.py
  renderpasses/    studio_passes_max/passes.py (engine) + ui.py
  vdb/             studio_vdb_max/vdb.py (engine) + ui.py
  studiolibrary/   studiolibrary.py
  magictools/      magictools.ms + ui.py   ← Dummy ⇄ Point, Fit Box, Pivot, Match, Bake, Rig, Track, Drop, Cull
  cacherig/        cacherig.ms + ui.py     ← versions of the scene's caches
  preflight/       preflight.ms + ui.py    ← checks before a render
  superattach/     superattach.ms + ui.py
startup/                 ← copy into a Max scripts\startup folder (see Installation)
  StudioToolbar-max_Start.ms
docs/                    ← screenshots and documentation (not needed on the studio drive)
dev/                     ← offline test harness (not needed on the studio drive)
```

### TOOLS ▾ menu

| Section | Tools |
|---|---|
| Shot | Shot Rig (lights, shading, caches and render settings of the shot) · Render Passes · VDB Volumes · Preflight |
| Lookdev | HDRI Library · Turntable · PBR Material Builder · Show Textures |
| Camera | Overscan · Bake Camera · Image Plane · Remove Background |
| Exchange | Paste From · Send To |
| Rigging | Magic Tools · Super Attach |
| Animation | Studio Library |
| Add-ons | every folder in `addons\` with an `addon.json` (only what is installed) |
| Scripts | `scripts\` (and, until Studio Installer moves them, your scripts left in `max\tools` from before 3.0) |

An add-on's `addon.json`:

```json
{"name": "Max2ALL", "version": "1.2.0", "description": "Send cameras, lights and objects to other apps",
 "entry": "Max2ALL.ms",          "glyph": "camera"}
```

`entry` is a script in the add-on folder (`.ms`, `.mse`, `.py`); a plugin can give a MAXScript `command` instead.
`glyph` (optional): `driving`, `camera`, `light`, `magic`, `attach`, `script`.

### Render Passes

Several renders of the same scene (the main object, its surroundings, FX…) from one dropdown. **Base** is the scene as you work on it.

1. **Set Render** first: the passes save inside that version, one folder each (`…_v012\ENV\SHOT_lighting_ENV_v012_.exr`).
2. **Presets ▾** makes the passes and guesses the rules from the layer names, or **+ Pass**. Red cells need a rule.
   - The layers have a color by how their name starts (`FX_VDB_`, `FX_`, `ENV_`, `AMB_`…).
   - In *Lights*, click on the name of a light to select it in the scene. `↑`: the rule comes from *All lights*.
   - Drag the title of a pass to change the order (also the one they render in), or its edge to change the width.
   - *MAIN · FX · FG*: all CG. The whole scene in one render, the dust and smoke, and what is close to the camera (layers with `cerca`, `near`, `fg` or `foreground`). In Nuke: MAIN, FX **over**, FG **over**.
   - *HERO · ENV · FX*: all CG, with the main object apart.
   - *HERO · SHADOW · LIGHT · FX*: over a real plate.
   - *Saved*: the ones you saved from a scene, for the project or only for you.
3. Choose a pass in the dropdown: the scene changes. **Objects**: *Visible*, *Matte* (V-Ray matte, alpha -1: cuts a hole), *Invisible to cam* (the camera doesn't see it, what is behind renders whole, and it still casts shadows), *Shadow catcher* (only the shadow it receives), *Hide* (not in the render, not even its shadow). Volume grids can't be a matte or invisible: they are hidden. A layer that is off in Base is switched on by the passes that give it a rule; without one it stays off.
4. **Lights**: multipliers relative to Base. A light adjusted by hand while a pass is on becomes that pass's own; anything else you change (animation, transforms) is common to every pass.
5. **Materials**: *+ Layer…* or *+ Selected objects*, then the material it wears in each pass. *Clay* is a grey that keeps the cut-out of leaves and grass. Editing a material changes it in every pass that uses it.
6. **Render passes** renders the ticked ones in a row and goes back to Base. *Current frame* or a reduced size go to `_preview`.

HERO and ENV cut each other out, so in Nuke they are added with **plus**, not over. The rules are saved in the `.max`; presets go to `.renderpasses\` in the project. Matte needs V-Ray. Objects of XRef Scenes can't be changed; XRef Objects can.

**Over a real plate**: *Presets ▾ › HERO · SHADOW · LIGHT · FX*. In **Materials**, give the ground a VRayMtl with the plate in its diffuse, in LIGHT (or keep a copy of the ground in a layer called `PISO_LUZ` or `FLOOR_LIGHT`, off in Base). SHADOW renders the ground's shadow without the lights the object carries (headlights, lamps), LIGHT only what those lights add. In Nuke: plate × (1 − SHADOW alpha), then LIGHT **plus** (RGB), HERO **over**, FX **over**.

### VDB Volumes

Dust and smoke from VDB sequences, as V-Ray volumes. Needs V-Ray.

1. **Load VDB folder…**: the folder of the sequences or the one above. Each one gets its volume and its layer; frame 1001 of the files is frame 1001 of the scene. Loading a newer version of a sequence changes its files and keeps the look.
2. Select in the list what you want to change, one or all, and use the controls under it. *÷ 2* and *× 2* start from each volume's own value. Right click on a volume: copy its color or its whole look, and paste it on the selected ones, also in another scene.
3. **Brightness** is V-Ray's Master Multiplier. **Opacity** is relative to the one it was loaded with. With **Scattering** on, the dust gets much brighter.
4. **Quality**: *Sharp* for the final render; *Draft* can show blotches.
5. **Motion blur**: *No velocity* means the files don't have it. With *Not connected*, use **Reconnect velocity**.
6. **Presets ▾**: a look saved from one volume goes to all the selected ones; saved from several, each goes to the volume of the same name. Project presets are in `.vdblooks\`.

### Lookdev Rig shared data

The Lookdev Rig reads data shared by every DCC toolbar, outside this repo:

```
T:\.studio-toolbar\shared\
  lookdev\hdri\        ← drop HDRIs here (.exr/.hdr) + optional name.json sidecar + name.jpg thumbnail
  lookdev\hdri\_cache\ ← generated by Refresh library: name.thumb.jpg, name.bg.exr (blurred background)
  lookdev\_library_cache\ ← same for other HDRI folders opened in the Lookdev Rig (safe to delete)
  lookdev\presets\     ← turntable_default.json (counter-clockwise), turntable_cw.json — framing, refs, turntable length / start / direction
  lookdev\reference\   ← colorchecker24.json
  python\studio_lookdev\core.py   ← DCC-agnostic framing / layout / colour math
  python\studio_lookdev\library.py ← library maintenance (thumbnails, blurred backgrounds, .tx)
```

If the shared folder is missing, the Lookdev button says so. Use `STUDIO_TOOLBAR_ROOT` to point elsewhere.

The shared folder is versioned in [StudioToolbar-shared](https://github.com/javibravo-vfx/StudioToolbar-shared) (code, presets and charts; HDRIs and caches stay only on the studio drive).

**Light textures:** the **HDRI | Lights** switch at the top of the Lookdev Rig opens a second library of light textures (softboxes, strips… `.exr` / `.hdr`), by default `T:\.studio-toolbar\shared\lookdev\lights\` (made the first time), or any folder. Select area lights — V-Ray Plane / Disc / Sphere / Mesh, Arnold Quad / Disk / Cylinder / Mesh, or another engine's light with a texture slot — and double-click a texture (or right-click › Apply on selected lights). Browsing light textures never touches the rig.

**Project HDRIs:** when the open .max has an `hdri` folder next to it (e.g. `…\8_lighting\1_projects\hdri`, made with the task folders), the Lookdev Rig lists it first as **Project · hdri** and opens on it. From any other library, right-click a thumbnail › **Copy to project hdri** (or **Copy to project and use on the rig**) to keep the HDRI with the shot.

---

## Pipeline Config

On first run the toolbar creates `~/.studio-toolbar/` with three files:

| File | Purpose |
|---|---|
| `pipeline_state.ini` | Saves last used resolution/film presets and pipeline state |
| `pipeline_config.ini` | Active pipeline config (written by the Setup ⚙ dialog) |
| `pipeline_presets.json` | Named pipeline presets you save from the Setup dialog |

The **Setup dialog** (⚙ button at the right of the toolbar) lets you configure everything without editing the script — and save/load named presets for different projects or studios.

---

## Expected Folder Structure on Disk

```
T:/
  VFX-MOR/
    101/
      010/
        3D/
          8_lighting/
            1_projects/
            2_review/
            3_publish/
```

---

## Viewport Snapshot

The camera icon button captures the active viewport and saves a `.jpg` to the configured task subfolder.

Filename format is configurable via the Setup dialog — you can toggle which parts are included:
- ☑ Max filename
- ☐ Shot name  
- ☐ Task
- ☑ Camera / view name

Example: `MOR_010_0010_lighting_v003_A_cam_001_v001.jpg`

---

## Version

Current: **v2.6.3**  
See [CHANGELOG.md](CHANGELOG.md) for history.

---

## Author

**Javi Bravo** — VFX / 3D Artist  
