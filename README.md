<div align="center">
  <img src="assets/icon256.png" width="96" alt="Studio Toolbar logo">
  <h1>Studio Toolbar for 3ds Max</h1>
  <p><strong>A pipeline toolbar for 3ds Max: projects, shots, versions, cameras and renders in one dock.</strong></p>
</div>

## Download

| 3ds Max | Download |
| :--- | :--- |
| 3ds Max 2024 or newer (Windows) | **[Download Studio Toolbar for 3ds Max — ZIP](https://github.com/javibravo-vfx/StudioToolbar-max/releases/latest)** |

1. Unzip it and copy its `StudioToolbar-max` folder's contents to the studio drive, e.g. `T:\.studio-toolbar\max\` (so `StudioToolbar-max.py` and the `pipeline` folder are right inside it).
2. Copy `startup\StudioToolbar-max_Start.ms` to Max's startup folder: `%LOCALAPPDATA%\Autodesk\3dsMax\<version> - 64bit\ENU\scripts\startup\`.
   (If the toolbar isn't in `T:\.studio-toolbar\max\`, edit `TOOLBAR_PATH` inside that file.)
3. Restart Max. The toolbar docks at the top.

Nothing else to install. Set your root, project prefix and folder layout in **⚙ Pipeline Setup**.

**Part of Studio Toolbar** — also for [Maya](https://github.com/javibravo-vfx/StudioToolbar-maya), [Houdini](https://github.com/javibravo-vfx/StudioToolbar-houdini), [Blender](https://github.com/javibravo-vfx/StudioToolbar-blender) and [Nuke](https://github.com/javibravo-vfx/StudioToolbar-nuke), with the same pipeline settings.

## Features

- **Pipeline navigation** — Project › Sequence › Shot › Task dropdowns, read from disk; **+** creates task folders.
- **Versioned scenes** — open recent versions, save the next one in one click; GET reads the shot from the open file.
- **Camera tools** — resolution and film gate presets, Overscan, Bake Camera, Image Plane.
- **Paste From / Send To** — cameras from 3D Camera Pin, BackplateLab or a Nuke Camera node, and cameras, lights and cards to Nuke, After Effects, Houdini or another Max — no files.
- **PBR Material Builder** — a V-Ray, Physical or OpenPBR material in Slate from a folder of textures, UDIMs too. Also saves it as MaterialX (.mtlx).
- **HDRI Library** — HDRIs and light textures with previews: drag them, or put them on the selected lights.
- **Turntable** — chrome / grey balls, colour chart and HDRI dome turntable around the selection.
- **Shot Rig** — what the open shot uses (lights, shading, caches, render settings), what is newer, and one place to update it.
- **Render Passes** — several renders of the same scene from a dropdown: visible / matte / invisible to camera / shadow catcher / hide per layer, lights on, off, multiplied or invisible to camera, elements and output folder per pass.
- **VDB Volumes** — loads VDB dust and smoke in V-Ray and sets color, brightness, opacity and quality on one volume or all of them.
- **Set Render** — publish output with render elements (V-Ray, Arnold), versioned with the scene.
- **Snapshots** — the viewport, saved and versioned in the task's review folder.
- **One Pipeline Setup** — folder filters, departments, tasks and outputs for any studio layout, shared by every Studio Toolbar.

## Screenshots

**Toolbar**

![Studio Toolbar for 3ds Max — Toolbar](docs/screenshot.png)

**Pipeline Setup**

![Studio Toolbar for 3ds Max — Pipeline Setup](docs/pipeline-setup.png)

---

[User guide](docs/USER-GUIDE.md) · [Release notes](https://github.com/javibravo-vfx/StudioToolbar-max/releases)

Created by **Javi Bravo**.

---

<p align="center">If this keeps your 3ds Max pipeline tidy and you'd like to support the project, buy me a coffee! ☕</p>

<p align="center">
  <a href="https://ko-fi.com/R6R51FQ52H"><img src="assets/kofi-support.svg" width="212" alt="Support me on Ko-fi"></a>
</p>
