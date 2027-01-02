# Changelog — Studio Toolbar for 3ds Max

## v4.28.1
- Render Passes › Lights: **a light selected in the viewport is selected in the list** too, and the list scrolls to it. It worked only from the list to the viewport. If you had cells of one pass selected, it stays in that pass: click a cell of FG, pick the headlights in the viewport, and the button changes only FG.

## v4.28.0
- Render Passes › Lights: **Invisible to cam**, per pass. The light keeps lighting, with its shadows and reflections, and the camera doesn't see the light itself. So a headlight shows with its motion blur in MAIN and doesn't come out again in the other passes. On one light or on *All lights*, and together with a multiplier. In Base the light isn't changed.
- Right click also has **Visible to cam**, for a light that is Invisible in Base or because of *All lights*.

## v4.27.0
- PBR Material Builder: **OpenPBR**, next to V-Ray and Physical, in 3ds Max versions that have it. V-Ray and Arnold render it, and it is the one to choose for USD. Its UDIMs are OSL Uber Bitmaps. V-Ray stays as the default.
- PBR Material Builder: **Save .mtlx…** writes a MaterialX file with an OpenPBR surface and paths relative to the textures. It turns DirectX normals into the OpenGL ones MaterialX reads. The height map is left out.
- PBR Material Builder: **emissive** maps, with a multiplier, and **ORM / ARM** files (also RMA): the roughness and the metalness are taken from their channel. If a set also has a roughness or metalness file of its own, that one is used.
- PBR Material Builder: **click on a map** to choose its file, use one that wasn't recognized, or leave it out. Click on a file in Not used to say which map it is. A folder whose names can't be read opens too.
- PBR Material Builder: **Create all** makes a material for each set of the folder, in one Slate view. It skips the ones the scene already has.
- PBR Material Builder: **Put it on the selected objects**, with undo. Off by default.

## v4.26.1
- Shot Rig › Render: a profile with a **MultiMatte** (or any render element that lists objects) can be used in another shot. It stopped with "Unresolved lights in pass:MM_…". The element comes with its settings and each shot keeps its own objects. Profiles already published work.
- The button that publishes Preview as Final is now **Publish as Final…**, and it isn't cut.

## v4.26.0
- Shot Rig › Render: in Preview, the row of Final has **Publish Preview as Final…**: the settings the shot has now go to Final as a new version, without leaving Preview. It lists what changes; untick what Final should keep, like its resolution. It works the other way round too.
- Shot Rig › Render: **Light Selects ▾** copies the Light Selects of a shot and pastes them in another whose lights have the same names. It says which ones are new, which lights are missing, and no light ends up in two.

## v4.25.1
- Render Passes › Lights: **click on the name of a light to select it in the scene**. Ctrl or Shift + click: several.
- Render Passes › Lights: a light that is off, on or multiplied because of *All lights* says so (`Off ↑`). It said *Base*.

## v4.25.0
- Render Passes: the layers have a **color by how their name starts**: one for `FX_VDB_`, another for the rest of `FX_`, for `ENV_`, for the ambulance or vehicles (`AMB_`, `CAR_`, `VEH_`), `CHAR_` and `PROP_`. Any other start shared by two or more layers gets its own. Only in this window: the scene isn't changed.
- The presets of Render Passes also understand layers that start with `ENV_` or `SET_`.

## v4.24.0
- Render Passes: **drag the title of a pass** to change the order. It changes in Objects, Lights, Materials and Render elements, in the list and when rendering. The order is saved in the scene.
- Render Passes: the **width of the passes and of the layer names** can be changed by dragging their edges. Double click on the edge of the names: automatic.
- Render Passes and VDB Volumes remember their size, place and column widths.

## v4.23.1
- VDB Volumes: right click on a volume, or on the color of Look, to **copy and paste the color**, or the whole **look** (color, brightness, opacity, quality and scattering), also between scenes. It also pastes a color copied from another program as `#80703c` or `128, 112, 60`.

## v4.23.0
- Render Passes: new preset **MAIN · FX · FG**, for scenes that are all CG: the whole scene in one render, the dust and smoke, and what is close to the camera.
- **HERO · ENV · FX** is for CG scenes: the ground renders in ENV (it was a shadow catcher, as over a plate). For a plate, **HERO · SHADOW · LIGHT · FX**.
- The presets know more layer names: near / cerca / fg, hojas, tierra, champas, terrones, leaves, weeds, branches, dirt, rocks, stones. The menu tells apart the new ones from the saved ones.

## v4.22.4
- VDB Volumes: the list shows the **Scattering** of each volume.

## v4.22.3
- VDB Volumes: the motion blur of the volumes works. The velocity was connected with names V-Ray doesn't use, and it warned "There is no Grid Velocity channel". In the scenes already made, the volumes show **Not connected**: select them and use **Reconnect velocity** once.

## v4.22.2
- VDB Volumes: the color of the volumes is read (it showed grey, with an error at the bottom).

## v4.22.1
- VDB Volumes: the list came out empty in scenes that do have VDB volumes. They are found by their properties now.
- A volume with a value that can't be read is listed anyway, and the window says what failed. **Presets ▾ › Copy values** also works with the list empty.

## v4.22.0
- New tool **VDB Volumes** (TOOLS ▾ › Shot): loads the VDB sequences of a folder as V-Ray volumes, each in its layer and on its own frames, and sets their color, brightness, opacity, quality and scattering. What you change goes to the selected volumes, one or all.
- **Quality › Sharp** takes out the blotches of the light cache and makes the dust finer. Draft and Medium are faster.
- **Motion blur** tells if each sequence has velocity and if it is connected; **Reconnect velocity** connects it.
- **Presets ▾** saves a look, for you or for the project, and takes it to another shot. The opacity is relative, so it works with another voxel size.
- Loading a newer version of a sequence only changes its files: the look stays.

## v4.21.2
- Set Render: when the V-Ray Frame Buffer saves the render (raw image file or separate channels), Max's Save File stays off, so the frames aren't saved twice. Without them, it turns Save File on as always.
- Render Passes: the same, also in scenes where Save File was left on.
- Set Render switches off V-Ray's **Dot-delimited frame number**: the name already ends with its separator (`v010_1001.exr`).
- V-Ray's output paths stay absolute. Max can make them relative to the project (`..\publish\…`), and then V-Ray writes the file names in capitals: they are put back when the scene is opened, and by Render Passes.

## v4.21.1
- Render Passes: clearer names for the rules of the objects: **Visible, Matte, Invisible to cam, Shadow catcher, Hide** (they were Invisible, Shadow and Off). They do the same, and the passes and presets already made keep working. Lights and render elements still say Off.

## v4.21.0
- Render Passes: new rule **Invisible**. The camera doesn't see the layer and what is behind it renders whole, but it still casts shadows, light and reflections. Matte cuts a hole instead. Base gets back what each object had, also when its Rendering Control is By Layer.
- Render Passes: new start preset **HERO · SHADOW · LIGHT · FX**, to put a scene over a real plate. SHADOW is the shadow on the ground without the lights of the vehicle, LIGHT only what those lights add to it.
- Render Passes: new tab **Materials**, to give a layer or an object another material in a pass. Only what you add is listed. **Clay** is a grey that keeps the cut-out of leaves and grass. The Base materials are saved with the .max while a pass is on.
- Shot Rig › Shading: with a pass that changes materials, it compares the Base ones, and asks to go back to Base before writing or publishing.
- Render Passes: AMB · VEG · FX is now **HERO · ENV · FX**, for any scene. The passes a scene already has keep their names.
- Render Passes: saved presets can be deleted, in **Presets ▾ › Delete a preset**.

## v4.20.1
- Shading: Sync in a scene saved from another shot failed with "Local material unavailable", because the scene still carried that shot's overrides. They are left out when the objects are linked for the first time, and the published materials are used. The overrides a shot saved for itself are kept as always.

## v4.20.0
- Shot Rig › Shading: Sync works on XRef Objects. The material is assigned in this scene and the .max they come from doesn't change. It used to leave them out as "protected".
- Shading: **Apply to the selection**, in the right click of a material, puts a published material on any object, whatever its name.
- Shading: **Match by name…** for another build of the same asset: it proposes the material of each selected object from its name (AMB_crossPanel_GEO, AMB_crossPanel_MAP), and you review the list before applying.
- Shading: a published material that isn't in the scene can be opened in the Material Editor or dragged to it.
- Objects that only this shot has wear the asset's materials and get their updates, and aren't added to the asset when you publish.

## v4.19.2
- Shot Rig › Lights: a rig comes in even when the objects its lights were linked to aren't in the shot. Those lights are placed where they were published, loose, and Differences says what they were linked to. Import, switch, Restore, Check updates and Clear all failed with "Missing or ambiguous parent".
- In that shot, Restore, Check updates and changing the version don't move a light you already placed, and publishing keeps the links for the shots that do have the object.

## v4.19.1
- PBR Material Builder: the window closes again, with the X, Close or Escape.

## v4.19.0
- PBR Material Builder has the look of the other windows. The list shows every channel with its file, how its color is read and where it goes, also the ones the set doesn't have, and the images that are not used and why.
- PBR Material Builder reads the names of Poly Haven, ambientCG, Megascans and Poliigon: 2K / 4K and v001 at the end, diff, nor_gl, col. With NormalDX and NormalGL together it takes DX; with bump and displacement, bump; with several sizes or versions of a map, the largest or newest.
- PBR Material Builder: glossiness maps, in V-Ray and Physical.
- PBR Material Builder: a folder with several sets has a Set list to choose one. Before it was an error.
- PBR Material Builder: Specular Color, Coat Roughness and the like are no longer taken for the color or the roughness. When a normal map doesn't say if it is OpenGL or DirectX, it asks to check it.
- PBR Material Builder: Enter in the folder reads it. Before it also created the material. The window stays open, leaves Max free, and takes a folder dropped on it.

## v4.18.1
- Shot Rig: Sync render… always looks like Sync in Shading. When something is pending it only gets a dot.

## v4.18.0
- TOOLS ▾: Light Rig, Lookdev Rig and Cache Rig are no longer listed on their own: they are the Lights, Shading and Caches tabs of Shot Rig. A button on the bar for any of them now opens Shot Rig.
- TOOLS ▾: Shot Rig, Render Passes and Preflight are together in Shot.
- Preflight opens the caches in Shot Rig.
- Shot Rig: the buttons at the bottom have the same size in every tab. Rename lights and Backup are only in Lights.
- Shot Rig: what publishes or updates is at the bottom right in every tab: **Publish version…** and **Check updates…** in Lights, **Revert selected…** and **Sync render…** in Render, like Shading. Sync render turns amber when something is pending.
- Shot Rig › Lights: Save shot lighting and Load shot lighting are together in **Backup ▾**.
- Shot Rig › Lights: **Rename lights…** is a button again (it was only in the right click on the rig). It works before publishing a rig too, and with lights brought by Import rig, which it used to skip. Those keep their layer. A new name is a change of the shot until the rig is published.

## v4.17.0
- Shot Rig remembers the width of the columns of every list, and which folders were left open or closed.
- Shot Rig, Light Rig: the Render tab is a list like the first page. The Preview and Final profiles are on top, each with its version, who published it and its buttons. Then the size, the quality settings (subdivs, noise, light cache, motion blur and its samples, firefly removal…), what differs from the profile and the render elements, with the value in this shot next to the one in the profile. The settings that are the same are folded in one row.
- Shot Rig shows the active renderer at the top right, V-Ray CPU or GPU and its version. In Render it is compared with the one the profile was published with.

## v4.16.0
- **HDRI Library** and **Turntable** are now windows of their own (TOOLS ▾ › Lookdev). Lookdev Rig keeps the materials of an asset, like the Shading tab of Shot Rig.
- HDRI Library: browsing never changes a turntable. Double click, or Put on the selected light, uses the HDRI or light texture on your lights. Use in Turntable sends the HDRI there.
- Turntable: its own list of HDRIs, from the same folders and previews, next to the dome, camera and render queue. With a rig built, picking an HDRI still changes its dome.
- TOOLS ▾ in new groups: Shot, Render, Lookdev, Camera, Exchange, Rigging and Animation. Render Passes is in Render, with Preflight. HDRI Library and Turntable can have a button on the bar.

## v4.15.0
- Shot is now **Shot Rig**. Its first page is one list, with the arrows and icons of Render Passes: every light rig, asset, cache and render profile, who published that version, and what this shot changed, by name.
- Shot Rig: coming back to the window no longer goes through every object of the scene. The Listener says how long each part took to open.
- Shot Rig: icons on the tabs, versions in teal labels, and Update all looks off when there is nothing to update. The window can be minimized.
- Shot Rig: Shading no longer repeats the shot. Storage, Details and the version in the scene are next to the asset.
- Light Rig, Lookdev Rig and Cache Rig have the same backgrounds and lists, also as tabs of Shot Rig.

## v4.14.0
- **Shot** (Scene): one window with what the open shot uses: rig, assets, caches and render profile, the version of each and what is newer. Update one or all, each with its own list of changes.
- Shot has Light Rig, Lookdev Rig's Shading and Cache Rig as tabs. They are the same tools with the same scene data, so their own windows stay and can be used in parallel. Preview and Final are always at hand.
- Shot says when a render pass is on, and goes back to Base.
- Light Rig, Lookdev Rig and Cache Rig notice what another window changed when they come back to the front.

## v4.13.1
- Light Rig: a shot that took only Preview from a profile gets the notice when its Final is published, and the other way round.

## v4.13.0
- Light Rig: Light Selects travel with the rig. Publish lists them with the lights, and import, update or change version offers the ones the scene lacks. Local lights already in one stay.
- Light Rig: a rig no longer carries samples, GI or other passes. Those belong to the Preview and Final profiles, which leave Light Selects alone, so shots with different rigs can share a profile.
- Light Rig: publishing a profile lists each setting that changed, with a tick, and has a comment. Unticked ones stay as this shot's. What a newer version changed is marked and starts unticked.
- Light Rig: a notice next to Preview and Final when the profile has a newer version. Click to see what it changes and take it.

## v4.12.0
- Light Rig: Publish shows what is new, what changed and what leaves the rig, light by light, with a tick on each. In another shot's rig it warns, leaves the values that differ unticked and offers a rig of its own. The render settings are an option.
- Light Rig: publishing no longer asks to update first. What a newer version changed is marked and starts unticked. Keep mine publishes this scene's values.
- Light Rig: Check updates also brings the lights the rig got, into the same instance. Lights taken out of the shot stay out, and the ones no longer in the rig stay until ticked.
- Light Rig: changing version lists the lights and local changes the scene would lose, to keep any of them.
- Light Rig: right click on Rig has Make latest, Retire and Bring back for its versions. Files are never deleted.
- Light Rig: lights that are recreated go back to their Light Selects, and it tells which lights are in none.

## v4.11.0
- Light Rig: choosing another version replaces the whole rig. When one of its lights had been published from this scene, only that light was replaced and the others stayed, repeated next to the new ones. Restore rig has the same fix. Second copies imported on purpose stay.

## v4.10.9
- Render Passes: the list looks like the Scene Explorer: arrows for the sublayers, eye, layer icon, number of objects, and layers that are off in grey. In Base the eye switches the layer on and off.
- Render Passes: rules are compact labels, and a selected cell keeps its colour.

## v4.10.8
- Render Passes: a layer that stays off in the pass no longer counts as "don't follow it". Its objects aren't touched.

## v4.10.7
- Render Passes: a layer that is off in Base can be used in a pass. Visible, Matte or Shadow switch it on for that pass, and it goes off again in Base. Without a rule it stays off, and the grid says so.
- Render Passes: right click on a cell, a selection or the title of a row / column to choose its rule, light multiplier or element.
- Render Passes: the window opens larger, and remembers its size, place and tab.
- Render Passes: sublayers go under their parent layer, which can carry the rule for all of them. The layers with only lights, cameras or helpers are named under the grid.

## v4.10.6
- Cache Rig: the caches inside an XRef carry an XREF label, with the .max next to it.
- Cache Rig: Select objects works with XRef Objects, and double click on a row does the same. It says how many were selected and how many are hidden or frozen.
- Cache Rig: columns can be dragged freely, and the window opens with the size, place and columns it was left with. Buttons that can't be used look off.

## v4.10.5
- Cache Rig sees the caches inside XRef Scenes (nested too) and XRef Objects, with the .max each one comes from. Those are only shown: their version is changed in that file.
- XRef Objects keep the movement of an Alembic in the open scene and its geometry in the other file. Cache Rig shows both, and warns when they are on different versions ("XRef on v008").
- Cache Rig and Preflight say when a cache was left out of the last version published ("Not in v008") instead of "Up to date".

## v4.10.4
- Image Plane: sequences are out. It is for matching a camera to one frame of the plate, so picking a numbered image just loads it.

## v4.10.3
- Image Plane: **Link to lens shift**, a button in the modifier. The plane follows the shift of the Physical or V-Ray camera, animated too, and Offset X/Y are added on top.
- Image Plane: **Link to lens size**. The plane keeps filling the frame when focal length, zoom, Lens Breathing or FOV change, animated too; Scale is added on top.
- Image Plane: **Fit, Fill or Stretch** when the image and the render have different aspects. New planes use Fit: the image is no longer deformed.
- Image Plane: **sequences**. Picking a numbered image offers to load all of them; **Start Frame** says where the first one goes. The list of images is saved next to the scene, in `imageplanes`, never next to the plate.
- Planes made before this version need to be created again to get the buttons.

## v4.10.2
- Camera Monitor is out of the toolbar: it slowed the scene down. It is being rebuilt as a native camera modifier.

## v4.10.1
- Camera Monitor simplified: same frame around the image, only with what the scene really has. The screen is always 16:9, like a real monitor, and the image sits in it with the render's aspect between black bars, without lines over it. Lens, focus, height and aspect above; tilt, roll and pan on the left; distance, speed and drift on the right; camera, scene, frame and timecode below. Amber marks a camera that isn't level or an object that drifts. ND, EI, white balance, shutter, stop, camera letter and standby / rec are gone; the dial and the roll scale are options, off.

## v4.10.0
- **Camera Monitor** (Camera): your camera as seen on a set monitor, for previz. The image in a white frame and the data around it, laid out like a digital cinema camera's output: fps, shutter, ND, EI and white balance above; size, film, roll, tilt, pan, lens, focus and stop on the left; height and distance on the right; timecode, standby / rec, scene and camera below; a roll scale, frame lines, thirds and safe areas. In its own window (second screen, full screen) or as a click-through layer on the viewport. **Speedometer** for a moving object: km/h (or mph), drift angle and top speed. The camera and the scene aren't touched. Save review writes the range as JPGs with the monitor around the image.
- **Cache Rig** (Scene): the Alembic, VDB and V-Ray proxy caches of the scene, the version each one uses and the newer ones on disk. Changing version only changes the file path, in one undo.
- **Preflight** (Scene): checks frames against the plate, size, camera, output, missing files, caches, motion blur and disk space before a render.
- **Magic Tools**, three new tabs. Track: moves the null of a new matchmove so its camera lands on the old one at a frame. Drop: sits objects on the ground, with slope, spin and size variation. Cull: finds, selects or hides what a camera never sees in the range.

## v4.9.8
- Overscan: the V-Ray camera's lens shift is compensated too, so the plate stays in place.

## v4.9.7
- Send To Nuke: the V-Ray camera's vertical shift went too far up; fixed.

## v4.9.6
- Send To: the V-Ray camera's vertical shift goes to the right side and by the right amount.

## v4.9.5
- Send To: the V-Ray Physical Camera's lens shift (Tilt & Shift › Shift) also goes to Nuke and Houdini.

## v4.9.4
- Send To: the Physical camera's lens shift now goes to Nuke (win_translate) and Houdini (screen window). After Effects cameras have no lens shift: the status line says it wasn't transferred.

## v4.9.3
- Send To: rotated planes and objects arrive as a card / solid of their real size — before, only those lying flat did; the others came in thin or as a null.

## v4.9.2
- Overscan: Physical and V-Ray cameras with Specify FOV on now open up too (before, only the resolution grew and the frame lost its size).
- Overscan: a Physical camera's lens shift keeps its offset, so the original frame stays in place.

## v4.9.1
- Send To: the Physical camera's Zoom and Lens Breathing are now part of the framing sent to Nuke, After Effects, Houdini and 3ds Max. With Lens Breathing at 0 and Zoom at 1 nothing changes.
- Bake Camera: a baked Physical camera is created with Lens Breathing at 0, so it keeps the framing of the source.

## v4.9.0
- New **Render Passes** (TOOLS ▾ › Lighting): several renders of the same scene from a dropdown, without duplicating objects. Each layer is Visible, Matte, Shadow or Off in each pass, with light multipliers, render elements and an output folder per pass. Back in Base, the scene is as it was.
- Render passes renders the ticked passes one after the other, or a quick preview of the current frame at a reduced size, and leaves the scene in Base. Rules can be saved as presets for the other shots of the project.
- Set Render keeps the active pass in its own folder, and no longer counts empty folders as existing renders.
- Light Rig reads the Base values while a render pass is on and asks to go back to Base before publishing or syncing.

## v4.8.2
- Light Rig gives the version selector the same room as Lookdev and marks latest and pinned versions separately.

## v4.8.1
- Light Rig recognizes V-Ray's moblur_on, gives it priority over generic switches, and verifies the value after refreshing Render Setup.

## v4.8.0
- Light Rig adds independent Preview and Final render profile versions, shot sources, optional updates and a Motion Blur switch with per-quality overrides.

## v4.7.9
- Light Rig controls the Render Elements master switch and pass flags in Preview, refreshes Render Setup and restores Final states. Set standard now includes Preview size by plate percentage, width or height. Sync render highlights pending settings in amber.

## v4.7.8
- Lookdev Rig preloads detected shading rebuilds before scene undo and retains source libraries during assignment. Sync counts same-name replacements and logs graph differences, duplicate bindings on rebuild and shot cache verification.

## v4.7.7
- Lookdev Rig reduces duplicate material reads during Sync, skips unused master materials and pauses selection polling when hidden. The Listener logs library loads and the end of the panel refresh for troubleshooting.

## v4.7.6
- Lookdev Rig Shading gives Version more room, places Publish version beside it and groups larger Publish and Sync buttons in the footer. Update alerts now share the texture collection row.

## v4.7.5
- Lookdev Rig can repair converted IDs already saved in older publications during full Sync. The scene and prior ID must agree uniquely on the same part. Conflicts and assignment overrides stay protected.

## v4.7.4
- Fixed the version displayed in Lookdev Rig and Light Rig. Release tests now check both against Studio Toolbar.

## v4.7.3
- Whole-asset Sync can repair converted IDs while switching versions. It checks both publications, asks before changing IDs, then verifies links and continues syncing. Remaining warnings keep the previous version pinned.

## v4.7.2
- Lookdev Rig reads object IDs as literal text and prefixes new IDs to prevent number and time conversion in Max.
- Whole-asset Sync offers a separate, undoable ID repair for unique legacy matches on the pinned version. Assignments and materials stay untouched during repair.

## v4.7.1
- Lookdev Rig preserves absent master objects and their exclusive material graphs when publishing from a smaller shot. Shared materials still update by name.
- Absent objects and materials used only by them appear as Not in scene and are excluded from missing material warnings.
- Objects > Remove from master publishes an explicit removal without deleting geometry. Use Publish selected on the assignment to include it again. Prior versions stay available.

## v4.7.0
- Lookdev Rig replaces Key shot and Shot modes with a shared, versioned master. Any shot can publish the full asset or selected materials and assignments. Existing shot setups keep their pinned versions.
- Review updates on open and focus. Sync respects local edits. Restore asset resets linked objects to the selected master version.
- Whole-asset publishing requires a current version. Older shots can publish nonconflicting selections onto the latest master while keeping their own version. Publication checks the latest version again under the write lock.
- Light Rig shows an available version next to the current rig version.

## v4.6.1
- Lookdev Rig attaches Shading filters to their page before showing them. This removes four transient windows at startup.
- Light Rig separates Render settings and Storage in Project. Published rigs show the shared location and Shot lighting shows the current shot. Hover for paths. Change the shared location explicitly or open Settings for custom storage.

## v4.6.0
- Light Rig (Project) and Lookdev Rig (Shading) share Storage. Keep automatic pipeline detection or choose a custom folder and optional shot name per scene. Save the .max to keep that choice.
- Save shot lighting writes a versioned JSON of evaluated lights, active and parked setups, links, local edits, render settings and passes. Animation controllers remain in the .max. Referenced textures must stay accessible.
- Load shot lighting can restore another shot, with render settings optional. It replaces scene lights after confirmation and saves a recovery snapshot first. Load trusted studio files only.

## v4.5.1
- Light Rig follows viewport selections in the Lights list. Sync selection works both ways and preserves mixed geometry selections when filtering.

## v4.5.0
- Light Rig returns to the previous loaded rig after Clear. Layer icons distinguish the active setup, hidden setups, mixed imports and publications.
- Copy to rig previews unique names and adds independent local lights to another setup. An unloaded destination loads switched off. Save the .max to keep the copies and publish a version to share them.

## v4.4.0
- The version picker replaces the primary instance without stacking copies. Fresh loads use latest. Restore rig resets the selected version directly, preserving the other setups.
- Clear removes managed children first, preserves unrelated children and removes empty rig layers. Resolve light parents within their own instance when names overlap.
- While Lights is visible, coalesce Max node events and refresh only edited lights and targets. Refresh remains available for manual checks.

## v4.3.0
- Light Rig routes lights and targets to LGT_<rig> and compares older linked lights against their pinned version. Right-click Restore all resets selected lights.
- Restore rig resets the primary instance to the latest publication, including additions and removals. Clear rig from scene removes active rig lights and temporary imports while keeping local lights, parked setups and published files. Both actions ask first.

## v4.2.1
- Capture all light and target states before switching rigs, including shared on/off controls. Validate node identity independently from live lighting values. Keep the current rig visible in the selector until the switch succeeds.

## v4.2.0
- Switch entire lighting setups from Rig. Inactive lights are kept off and hidden in the scene. Returning restores local edits, links and power states. Import rig still adds lights. Save the .max to persist the switch.
- Publish versions or selected lights and render settings directly from the workspace. Right-click Rig for folder, relink, cleanup and recovery. Sequence shot is in Project. Copy lights to other shots as independent copies.
- Removed the extra authoring window from the panel. For earlier links, right-click linked lights and choose Track in Lights.

## v4.1.0
- Light Rig now keeps Preview, Final and the preview passes switch above Lights, Render and Project. Classic publishing and recovery remain under the overflow menu.
- Choose a render source independently from the light mix. Sync project settings alone or include a rig version and its passes. Importing lights leaves render settings alone.

## v4.0.0
- Light Rig opens a scene-wide Lights panel. Import all or selected lights, even multiple instances of a rig. Search by light or rig and filter local edits, missing lights and updates.
- Open Instances to mute or restore a rig, select its lights, update or remove it. Right-click lights for per-property restore, update review, local copies, changing source and removal. Missing entries can be rebuilt explicitly.
- Save the .max to retain the mix. Render and Project stay separate. Open Advanced for classic publishing, recovery, Preview and Final. Existing lights remain Classic until explicitly adopted in a non-key shot.
- Save as new rig publishes the entire scene as an independent key shot. Unmute instances first and save a separate scene copy if you also want to retain the original mix.

## v3.10.5
- Light Rig adds Save as new rig. Preview the entire scene, including local copies, publish an independent v001 with unique names and fresh IDs, and make this shot its key shot. Sync warns before adding missing lights alongside a different rig.

## v3.10.4
- Light Rig adds Relink to rig in Shot mode. Preview one scene group against a published rig, match unique light names and classes, and keep local differences as overrides. A missing rig name now prompts for a published rig when alternatives exist.

## v3.10.3
- Light Rig compares linked lights in parent space and recognizes target-driven world-up orientation. Refresh in the pinned shot clears redundant pose flags when the old world comparison alone caused a difference. Local edits and unrelated overrides stay in place.

## v3.10.2
- Light Rig · Sync and Update now ask before restoring missing local lights or replaying saved overrides on recreated lights. Sync only keeps live overrides. Explicit recovery skips duplicate saved names.
- Clean Sync in Shot mode loads the latest key publication into an empty rig, backs up the shot file and resets lighting links, exclusions and saved light overrides. It pins the latest version without applying render settings.
- Read VRayLight unit mode and multiplier explicitly when omitted from property lists. Clean Sync verifies published power after redraw and prints the comparison in the Listener.

## v3.10.1
- Light Rig restores VRayLight multiplier after units, dimensions and transforms, then checks the actual value. Partial updates preserve a local multiplier when V-Ray recalculates it.
- To repair previously imported lights, select them and right-click → Restore from lighting source → Intensity. Check the source version and exclude intentional intensity overrides first.

## v3.10.0
- Light Rig and Lookdev Rig share window styling, versioned titles, Shot and Rig/Asset cards, tab layouts, search, filters and footers. Lookdev keeps Shading, Library and Turntable in its header.
- Light Rig remembers each user's window size. New windows open at 92% of available screen height within desktop limits. Lookdev preserves saved geometry and splitter settings.
- The middle panel scrolls on smaller screens while the main actions stay accessible.

## v3.9.0
- Lookdev Rig · In Shot mode, right-click selected local materials to publish overrides for other shots. In another shot of the same sequence and asset, select materials and choose From shot… to load their published graphs. The master asset and object assignments stay separate.
- Links pin each material version. Refresh and use Shot updates to choose which newer materials to take. Local edits start unchecked. Key shot and Local remain available, including multi-select and cached graph recovery.
- Both rigs show Source and Status, search, filters and an optional Differences column. Details expands the header. Light Rig keeps the global selector and adds a Selected scope and previous local light restoration from the context menu.
- With filters active, a full Sync with no selection asks before including hidden materials or lights.

## v3.8.0
- Light Rig · In Shot mode, use Publish shot lights to share a version of a shot's lighting without changing the sequence rig. Only-in-this-shot lights and render settings stay local.
- Pick Lighting source in a second shot using the same rig, or right-click selected lights to mix sources. Independent freezes the current lights. Circular links are blocked.
- Refresh and check updates after a new publication. Review changes per property, keep local overrides by default, replace linked values or keep the current look. Lights absent from the source are never deleted.

## v3.7.0
- Light Rig saves relative transforms and target offsets for every ancestor. Republish linked lights once from the key shot. Sync uses the nearest uniquely named parent available in the shot and checks the layer of both the light and its target.
- Right-click selected lights to restore pose and link, published root, intensity, other properties or layer independently. Old publishes retain world transforms.
- Lookdev Rig adds a multi-material Key shot / Override selector in Shot mode on the pinned version. Local material graphs are stored in a per-shot _overrides.mat beside the setup JSON. Select editable materials with unique names.
- Objects accepts pasted lists and partial names. Select matches sends visible results to Max.
- Update identifies local conflicts, applies checked changes and checks scene state and the saved version. Partial Sync no longer advances the whole shot to a different version.

## v3.6.3
- PBR Material Builder supports VRayNormalMap normal_map_multiplier and bump_map_multiplier. Height strength stays independent of normal strength. Unavailable secondary strength controls produce a warning and keep the graph available in Slate.

## v3.6.2
- PBR Material Builder connects Reflection, Reflect, Refl and Reflection Color maps when present. V-Ray uses the reflection map at 100% or leaves the slot off with white Reflect when absent. Roughness and Metalness stay independent. Physical Material uses the reflection color slot.

## v3.6.1
- PBR Material Builder checks V-Ray parameters omitted from getPropNames. It sets Reflect to white, leaves the reflection texture slot off and keeps reflection roughness and metalness connected. A missing color control now gives a warning after graph creation instead of stopping the build.

## v3.6.0
- Tools > Shading > PBR Material Builder replaces Lookdev Rig's PBR button. It supports shortcuts and runs independently from tools/pbrbuilder/PBRMaterialBuilder.py in 3ds Max 2025+.
- Choose V-Ray or 3ds Max Physical. The builder remembers the last successful material type and offers Physical when V-Ray is absent. Native MultiTile uses the source tile offsets.

## v3.5.0
- Lookdev Rig > Shading > PBR to V-Ray… builds a named VRayMtl in a new Slate view. Browse to a single texture set and review the detected channels. Existing materials and object assignments stay intact.
- Reads prepared folders such as Set_Full directly, including sparse UDIMs and single tiles. Partial Full, CrossOnly and TapeOnly sets can combine with sibling Paint using a separate _LookdevUDIM cache.
- Supports BaseColor, Roughness, Metallic, NormalGL/DX, Height and Opacity. Adjust green flip and secondary bump strength before creation. Verify the first render with your installed V-Ray version.

## v3.4.2
- Lookdev Rig reads object IDs as literal strings to avoid MAXScript converting them on reimport.
- Sync preserves the error inside Max Undo. The dialog identifies the stage and failed link or assignment. The Listener includes the traceback and the verified link count.

## v3.4.1
- Lookdev Rig > Shading > Sync can restore published object IDs after importing a replacement FBX. Clear row selections, check the proposed unique name matches and confirm Relink & Sync. Existing IDs take priority. Ambiguous names, unrelated assets and unlinked XRefs are skipped.
- Rebuilt materials are assigned to the asset's nodes instead of replacing instances across the scene. The selection timer pauses during Sync. Switching scene files refreshes the shot context.
- The Listener reports relink counts. Check the Objects tab for shot-specific differences.

## v3.4.0
- Lookdev Rig > Shading now offers **Collect textures on Publish** for full and partial publishes.
- Bitmap and UDIM families are stored under the project in `.lookrig/textures/<asset>/`. Identical sets are reused. A changed set gets a new folder so older published versions keep their maps.
- Publishing relinks the current materials and the saved .mat and JSON. Turn the checkbox off to keep working paths. Missing detected files stop the publish.
- Keep the published folders unchanged. Edit the source files and point the material back to them before publishing a revision.

## v3.3.0 — plugins live with the tools
- Plugins (a folder with `addon.json`: Max2ALL, DrivingLab, Studio Outliner…) are read from `max\tools`, next to the
  toolbar's own tools — the folder matches the menu: `max\tools` = TOOLS ▾, `scripts\max` = SCRIPTS ▾ (yours only).
  Studio Installer 0.6.0 moves them there; until then they are still found in `scripts\max` and `addons\`

## v3.2.0 — TOOLS ▾ by task, SCRIPTS ▾ yours
- **SCRIPTS ▾** on the left, **TOOLS ▾** on the right (same width)
- **TOOLS ▾**: everything to work with, by kind of work — the toolbar's tools and the installed plugins together:
  Max2ALL in Exchange (after Send To), DrivingLab in Rigging, Studio Outliner in Scene. A plugin picks its section
  with `"category"` in its addon.json (another name: a section of its own; none: *Plugins*, at the end). Paid or free
  doesn't show; a plugin that isn't installed isn't listed
- **SCRIPTS ▾**: only your scripts. Loose scripts first, then each folder of `scripts\max` is a title
  (`rigging\` → RIGGING) with its scripts below — the first level only, deeper folders aren't read
- The right-click menu lists the same as TOOLS ▾

## v3.1.1
- DrivingLab 2.7.2 renamed its engine `DrivingLab.ms` (was `STM_DrivingLab.ms`): a loose DrivingLab opens its window with either name

## v3.1.0 — TOOLS ▾ and SCRIPTS ▾, scripts per app, your shortcuts
- **TOOLS ▾**: the toolbar's own tools, by kind — Camera (Overscan, Bake Camera, Image Plane, Remove Background) ·
  Exchange (Paste From, Send To) · Lighting · Rigging · Animation · Viewport — and *Shortcuts…*
- **SCRIPTS ▾** (new, next to TOOLS ▾): **Plugins** (a folder with `addon.json`: Max2ALL, DrivingLab, Studio Outliner…,
  paid or free, with their version) · **Your scripts** (everything else you put there) · *Open scripts folder…*
- **Scripts per app**: `<root>\scripts\max\` (and `scripts\blender · houdini · maya · nuke` for the other toolbars).
  Plugins and your scripts live there, outside the toolbar's folder, so updating or removing the toolbar never touches
  them. Until Studio Installer moves them, the 3.0 folders (`addons\`, loose files in `scripts\`) and scripts left in
  `max\tools` still show
- **Shortcuts**: the six fixed buttons become up to **4 buttons you choose** (the bar can't get wider): right-click the
  bar or TOOLS ▾ › *Shortcuts…* — any tool or plugin, drag to order, *Restore Defaults*. Default: Paste From and
  Send To. Saved in the pipeline settings

## v3.0.0 — new layout: one folder per tool, add-ons, your scripts
- **One folder per tool**: `maintools/` is gone; every tool of the toolbar lives in `tools/<tool>/` —
  `overscan`, `bakecamera`, `imageplane` (+ Remove Background), `showtextures`, `lookdev`, `lightrig`, `studiolibrary`,
  `magictools`, `superattach`. File names lose the `STM_` prefix (the MAXScript functions inside keep theirs)
- **No fixed paths**: the tools are found next to `StudioToolbar-max.py`, so the toolbar runs from any drive or folder
- **TOOLS ▾ by kind of work**: Camera (Overscan, Bake Camera, Remove Background) · Lighting (Lookdev Rig, Light Rig) ·
  Rigging (Magic Tools, Super Attach) · Animation (Studio Library) · Viewport (Show Textures) · Add-ons · Scripts.
  The right-click menu on the toolbar shows the same tools
- **Add-ons** (new): every folder in `<root>\addons\` with an `addon.json` shows under TOOLS ▾ › Add-ons, with its
  version — Max2ALL, DrivingLab, Studio Outliner… An add-on runs a script of its folder (`entry`) or a MAXScript
  `command` (a plugin's own action)
- **Your scripts** go in `<root>\scripts\` (TOOLS ▾ › Scripts, *Open scripts folder…*). Scripts you kept in `max\tools`
  before 3.0 are still listed until Studio Installer moves them; DrivingLab still opens its window from there
- **Windows out of the main file**: Overscan, Bake Camera, Super Attach, Magic Tools and Light Rig have their window in
  `tools/<tool>/ui.py` (loaded when the toolbar starts, same look and behaviour). `StudioToolbar-max.py` goes from
  ~6,000 to ~4,700 lines. A missing window file shows in the status bar instead of breaking the toolbar
- Docs: the user guide shows the new layout, the menu and the `addon.json` format
- Everything up to v2.30.2 is in: Light Rig 0.8 (render, Preview / Final, the sequence's library, global ↔ only this
  shot) in `tools/lightrig/`, Lookdev Rig (Shading · Library · Turntable) in `tools/lookdev/`

## v2.30.2 — Light Rig: Publish in Preview
- **Publish works in Preview**: the lights go as they are and the look as Final (Preview's resolution, settings and
  passes are never published) — the scene stays in Preview. Same for *Make these the project standard…* and for
  render settings / passes published from a shot

## v2.30.1 — Light Rig: lights on the right layer, global ↔ only this shot
- Fix: in the key shot, Clean up sent new lights (not published yet) to `LGT_<rig>_shot`, and Publish kept that
  layer in the rig — so every shot put them there too. Now the key shot's Clean up puts them on `LGT_<rig>`, and
  Publish moves any light it publishes off the `_shot` layer onto the rig's (scene and rig). Publish once more to fix
  a version that has them on `_shot`
- **Right-click a light › Only in this shot / Move to the rig · Back to the rig**:
  key shot — *Only in this shot*: Publish leaves it out (it leaves the rig; other shots see it in Update) · *Move to
  the rig*: in the next Publish. Shot — *Only in this shot*: a rig light leaves the rig for this shot only, as its
  own light on the `_shot` layer; Sync doesn't bring the rig's back and it isn't Missing (kept in the shot file) ·
  *Back to the rig*: the rig's light again, what it changed as overrides. A light of the shot published to the rig
  moves to the rig's layer. Shown as *Only this shot*

## v2.30.0 — The sequence's library: HDRIs and light textures kept with the sequence's rigs
- **Lookdev Rig › Library** has three levels: **Sequence 107 · hdri / lights** (first, and where a shot opens when it
  has files) — kept with the sequence's rigs in `<sequence shot>/3D/8_lighting/3_publish/lightrig/_library/hdri ·
  lights` · **Shot · hdri / lights** (next to the .max; was "Project · hdri"; light textures get `lights`) ·
  **Studio** and any folder as before
- **Right-click** any HDRI or light texture: **Add to the sequence** (every shot sees it) · **Copy into this shot**
  (only when the shot wants its own variant — in Light Rig's Shot mode, using it becomes the shot's override) ·
  *Copy into this shot and use on the rig*. Previews, sidecar and .tx go with it
- Files the sequence's rig uses are marked **●** in the grid
- **Light Rig · Publish collects** the HDRIs (dome lights) and textures (area lights) its lights use into the
  sequence's library and points the version there — shots don't depend on the NAS or the studio library staying
  where they were. The key shot's lights follow; a missing file is reported. Shots read from the sequence: nothing
  is copied into every shot

## v2.29.4 — Lookdev Rig · Shading: Make materials local keeps the names
- Fix: the local copies took the source's name in the XRef file (or Max's copy renamed them); they keep the name the
  material has in this scene. If a name can't be set it says so in the Listener

## v2.29.3 — Lookdev Rig · Shading: XRef materials
- An asset whose materials come from an **XRef** (XRef Material, also inside a Multi/Sub) shows a warning: they're
  read-only, so they can't be compared, published or synced. **Make materials local** turns each into a local copy
  of its source (its override if it has one) — same name, instances kept — and **the geometry stays an XRef**, so
  modeling updates keep coming. Ctrl+Z undoes it. Their rows read *XRef*; Publish waits until they're local, Sync asks

## v2.29.2 — Lookdev Rig · Shading: materials ↔ objects ↔ viewport, Material Editor
- **Materials**: double-click a material → selects its objects in the viewport; right-click › *Select in the viewport*
  / *Open in the Material Editor*. **Drag a material out of the window and drop it over Max** → it opens in the
  Material Editor you use (Slate: a node in the active view, in its parameter editor · Compact: the active slot).
  Several rows: Ctrl / Shift + click (dragging on the rows drags the material)
- **Viewport → list**: selecting the asset's objects in the viewport selects their rows in Objects and their
  materials in Materials (and the other way round, as before)

## v2.29.1 — Light Rig: Passes in Preview always there
- **Passes in Preview** (Quality row) is always shown, not only when the Preview profile turned passes off. Unticked:
  this shot's Preview renders without passes (every render element off; Final puts them back). Ticked: Preview keeps
  them on, so comp can try them. Remembered per shot; *Make these settings Preview* sets it from the scene (passes
  off there → unticked)

## v2.29.0 — Lookdev Rig: Shading (an asset's materials, tracked like Light Rig) · Library · Turntable
- **Three tabs**: **Shading** (new) · **Library** (HDRIs and light textures as before: browse, drag, double-click onto
  the selected dome / area lights, Dome · live) · **Turntable** (rig, camera, turntable, references, render queue —
  the HDRI picked in Library)
- **Shading — an asset's materials as versions**: select the parts of an asset (a car: body, glass, wheels…) →
  *New from selection…* — the objects are tagged (*Add selection* / *Remove selection* / *Select parts*). Every
  material is read with its maps and sub-materials (Multi/Sub included) as values, so shots compare value by value
- **Scope per asset**, chosen at its first Publish: **Project** (`<project>/.lookrig/`, the same asset in every
  sequence) or **Sequence** (kept in the sequence's master shot, `3D/5_shaders/3_publish/lookrig`). *Asset ▾ › Move
  to the project / this sequence* moves every version
- **Key shot / Shot** like Light Rig: in the key shot what you change is the asset (Unpublished) — *Publish…* writes
  `<asset>_v###.json` (values) + `.mat` (the materials). In Shot mode the shot is pinned to a version and what it
  changes becomes its override on its own: a value of a material (more dirt…) or the material an object has. Saved
  in `<shot>/3D/5_shaders/1_projects/lookrig/<asset>_shot.json` with their values — a rebuilt scene gets them back
- **Sync** sets the values that differ (never the overridden ones) and gives each object the asset's material; a
  material the shot lacks, or whose maps / sub-materials changed, comes from the published `.mat` (its overridden
  values put back). Objects the shot doesn't have are reported. *Revert* on selected materials / objects
- **A shot's pieces to the asset** (right-click a material or object, Shot mode): *Publish to the asset (v00N)…* —
  only those, from the latest version
- **Update à la carte**: what the newer version brings (materials, objects) with ticks; what you untick stays as the
  shot has it
- *Delete the asset…* (Asset ▾): every version, this shot's setup file and the tags of this scene's objects
- Light Rig: a light / pass published from a shot keeps the rig's key shot (records where the piece came from)

## v2.28.0 — Light Rig 0.6.0: sizes by width / height, Preview of the plate, passes in Preview, a shot's pieces to the rig, Copy to…
- **Sizes against the plate, by %, width or height** (the plate's aspect): Final 2500 wide → 2500×1406, Preview 1920
  wide → 1920×1080. The three *Make these…* (standard, Preview, Final) ask for the size, with **presets** (1920 / 2048
  / 2500 wide, 100 / 50 / 25%) and *Save as preset* (kept in the project)
- **Preview is a size of the plate**, not a % of the Final (a 0.5 project file is converted: 50% of a 50% Final → 25%
  of the plate). A shot of its own size (undistort, Overscan Modifier) gets it at the same ratio Preview / Final.
  The Preview size shows in the project line and in the Quality row
- **Passes in Preview** (Quality row, per shot): on — Preview keeps the passes so comp can try them; off — the first
  renders go without them. Applies right away when the shot is in Preview
- **A shot's pieces to the rig** (right-click): in Shot mode, selected passes / render settings (Render tab) or lights
  (Lights tab: a light of the shot, a light with overrides) → *Publish to the rig (v00N)…* — a new version from the
  latest with only those; nothing else of the shot goes. A Light Select that points at lights the rig doesn't have is
  flagged. Passes → *Add to the project standard…* (every sequence)
- **Update à la carte**: Update lists what the new version brings — lights (changes, new lights) and render
  settings / passes — with ticks; what you untick stays as this shot has it (an override; a new light isn't created)
- **Copy to shots…** (right-click on lights): pick the shots of the sequence; when one opens, Light Rig shows what
  came (from which shot) with Import / Dismiss. A light of the shot comes as that shot's own; a rig light brings its
  values (overrides in Shot mode). Kept in `<shot>/3D/8_lighting/1_projects/lightrig/inbox/`

## v2.27.0 — Light Rig 0.5.0: render (resolution, V-Ray settings, passes), Preview / Final, Check
- **Tabs Lights · Render · Project** in the Light Rig window; the render travels between shots like the lights
- **Project line** at the top of the window: the project (from the shot's path), its plate, Final scale, Preview %,
  and the camera with an Overscan Modifier when there's one
- **Project** (the show's standard, `<project>/.lightrig/project.json`): the **plate** (how the footage arrives — UHD…)
  and the **Final render scale** (e.g. 50% → 1920×1080: nobody renders the plate size), the standard passes (every
  shot has them, same names, so comp's templates work everywhere) and the Preview profile.
  *Make these the project standard…* asks for plate + Final scale and takes the passes from the scene
- **Render, in the rig** (the sequence's look): a key shot's Publish… also publishes its V-Ray settings and the passes
  that aren't the standard (Light Selects, tied to the rig's lights by id — they follow a renamed or re-created light).
  Paths, frames, camera, output, DR and log settings never travel
- **Sync takes Lights · Render** — two ticks next to Sync, remembered per shot. Something selected → only that, in the
  tab you're on. Sync creates the missing passes without asking, but **asks before changing render settings the shot
  already has** (it lists them: resolution 1280×720 → 1920×1080, threshold 0.03 → 0.005…): Apply / **Keep this
  shot's** (they become its overrides) / Cancel. Ctrl+Z undoes a Sync
- **A shot's own size** (an undistort, overscan by hand): *Keep as this shot's* in the Render tab (or Keep this shot's
  when Sync asks) — shown as Own; Sync and a new standard leave it, Preview scales it, Revert gives the project's back.
  A key shot's own size stays when it publishes
- **Overscan Modifier**: a camera with an active one drives the resolution — Light Rig never writes it, doesn't ask
  about it and Check doesn't complain; the Render tab shows it as Overscan. Preview still scales it (50% of the
  overscan size) and Final puts the exact size back
- In Shot mode a look setting changed in the shot becomes its override automatically; the project's own keys
  (resolution, standard passes) never do: a new standard reaches every shot with Sync. Revert in the Render tab puts
  back the selected settings or passes. Update brings the newer version's render too
- **Quality: Preview | Final** per shot (Shot card; orange warning while in Preview). Preview applies the project's
  Preview profile (resolution % of what the shot has, settings, passes off) and keeps what it replaced; Final puts
  exactly that back — unpublished key-shot changes are never lost. Sync in Preview syncs as Final and applies Preview
  again. *Make these settings Preview* stores what the scene has compared with Final as the profile (as differences,
  so it follows the Final); *Make these settings Final* makes the scene count as Final and can give the project its
  Final scale (the current size as a % of the plate). Publishing in Preview is blocked
- **Check** (footer): before rendering — Preview on, resolution not the project's (unless it's the shot's own or an
  Overscan Modifier's), standard passes missing or off, rig passes or lights not in step, a newer rig version,
  unpublished key-shot changes, no project standard

## v2.26.0 — Light Rig 0.4.0: key shot, sequence shot, pinned versions
- **Sequence shot** — the shot that keeps the sequence's rigs (`3D/8_lighting/3_publish/lightrig`): pick it in the
  *Sequence shot* list of any shot (the `*_0000*` shot by default). Nobody needs to open it. When the sequence has none,
  the list and Publish… offer to **create it as a shot of the pipeline** (`ERSO_5027_0000_WAN` worked out from the open
  shot: the shot number becomes zeros; editable) with its lighting task and folders, like the toolbar's + button — or to
  keep the rigs in the open shot. Changing it copies the rig versions (nothing overwritten)
- **Working as: Key shot / Shot** (Shot card). *Key shot*: light the base in any shot; what you change is the rig —
  *Unpublished* in the list, **Publish…** is the main button and sends it to the sequence shot (the rig says which key
  shot it came from). *Shot*: the shot is pinned to a rig version and **what you change becomes an override on its own**
  (no Keep as override), saved with the shot; **Sync** is the main button. The mode is saved with the shot
- **This is the base**: switching a key shot to Shot offers to Publish first, or to keep the unpublished changes as that
  shot's overrides. Switching back to Key shot keeps or drops the overrides
- **Pinned versions**: a shot stays on the version it was synced to. When a newer one is published it shows
  *v004 available — this shot is pinned to v003* and **Update…** lists what changes light by light (and what stays because
  the shot overrides it) before bringing it in. The version list marks *latest* and *pinned*
- Opening another .max with the window open reloads it for that shot (mode, version) when the window comes back
- *Make this shot the master* is replaced by the Sequence shot list; Keep as override is automatic in Shot mode

## v2.25.0 — Light Rig 0.3.0
- **Choose the master shot**: *Make this shot the master* (in the Shot card of any shot that isn't it) makes the open
  shot the sequence's master, whatever its number. It writes `MASTER.json` in the shot's
  `3D/8_lighting/3_publish/lightrig/` and copies the old master's rig versions there (nothing overwritten, the old files
  stay), so every shot finds them. The other shots find the master by that mark; with no mark, the `*_0000*` shot as before.
  The Shot card says whether the master was *chosen* or *matches *_0000**
- **Clean up…** (new): one name and one layer for every light of the scene — `LGT_<role>_<what>` (`LGT_key_window`,
  `LGT_fill_01`, `LGT_env_dome`, `LGT_practical_lamp_desk`), on the layer `LGT_<rig>` (lights only a shot has on
  `LGT_<rig>_shot`). The role comes from the name (key, fill, rim/back, kick, bounce, spec, env/dome/hdri, sun, sky,
  practical/lamp) or from the light (dome → env, VRaySun → sun, IES → practical), and can be changed per light in the
  list. Repeated names get `_01`, `_02`; targets follow (`<name>.Target`). Preview before applying, one undo, running it
  twice changes nothing
- **Publish with no master**: in a sequence with no master shot (none chosen, no `…_0000`), Publish… offers to make the
  open shot the master and publishes there — no `_0000` shot is created
- **Delete rig…** (new, Rig card): deletes the rig from the whole sequence without traces — every version in the master
  and in old masters that kept a copy, and every shot's setup file (+ `.bak`). It lists what it will delete first and
  asks; it can't be undone. The lights stay in the scenes; a checkbox takes the rig's tags off this scene's lights
  (other `.max` files: open them and use Delete rig there too). The master mark and other rigs are left alone
- **Names and layers travel with the rig**: a published rig stores each light's layer; Sync gives every shot the
  master's names and layers (a renamed light shows *Changed: name*; Keep as override if a shot must keep its own).
  Lights created by Sync go straight to their layer. Rigs published before 0.3 have no layer: lights stay where they are

## v2.24.2
- **Lighting tasks get a `lightrig` folder**: `8_lighting/1_projects/` is now created with `textures, hdri, lightrig,
  import, refs, cache` — Light Rig keeps each shot's lighting setup there, so it stays with the shot.
  A setup you already use gets `lightrig` added once to every task with *light* in its name (after `hdri`);
  nothing else in your folders changes (pipeline core 0.6.2)
- **New task folders** (defaults and Pipeline Setup ▸ Load example; tasks themselves unchanged):
  `1_matchmove` footage, scan, undistort, import · `2_model` textures, import, refs · `3_retopo` none ·
  `4_rigging` import · `5_shaders` textures, refs · `6_animation` cache, import · `7_fx` textures, cache ·
  `8_lighting` textures, hdri, lightrig, import, refs, cache. A setup you already saved keeps its folders
  (only `lightrig` is added); Load example brings the new ones
- Set Paths: a task without a `textures` folder (rigging, retopo) points Max's Images path at its projects folder

## v2.24.1 — Light Rig 0.2.0
- **Light Rig · shot setup saved with the shot**: what a shot changes is written to
  `<shot>/3D/8_lighting/1_projects/lightrig/<rig>_shot.json` (next to `hdri`) every time you Sync, Keep as override,
  Revert or Publish — the override **values** (not only which keys), the rig version it is based on, and the lights only
  this shot has. The previous file stays as `.bak`
- If the .max is lost or rebuilt, **Sync** puts the shot back as it was: lights with no overrides in the scene get the
  shot file's values back (and their overrides tagged again), and the shot's own lights are recreated. Revert ignores it
- The window shows the shot file under the shot (full path on hover); lights saved there read as **Shot light**.
  A Shift-copied light becomes a light of the shot when the setup is saved (it drops its original's rig tags)
- Long paths in the window are shortened to their last folders (full path on hover)

## v2.24.0 — Light Rig 0.1.0
- **TOOLS › Lighting › Light Rig** (new): the lighting of a sequence as a versioned file. It is published from the
  sequence's master shot — the shot whose folder matches `*_0000*` (e.g. `ERSO_5027_0000_WAN`) — into
  `<master>/3D/8_lighting/3_publish/lightrig/<rig>/<rig>_v###.json`, and every other shot syncs from it
- Each light gets a stable id (user props on the light), so it stays the same light in every shot even if renamed.
  Lights are read generically: every V-Ray light (plane / dome / sphere / mesh / disc, Sun, IES…) and the standard
  lights travel — values, colours, enums, texture maps (the dome's HDRI included) and include / exclude lists (by
  object name)
- The window compares the open shot with a rig version: **OK**, **Changed** (Sync puts it back), **Override** (the
  shot keeps it), **Missing** (Sync creates it, on layer `LGT_<rig>`), **Not in rig**, **Untracked** (Publish adds it).
  A Shift-copied light reads as untracked instead of fighting its original for the id
- **Sync** (selected rows, or every light of the rig) · **Keep as override** · **Revert** (drops overrides, syncs) ·
  **Publish…** (new version, never overwrites, optional note; warns when you are not in the master shot). Sync is one undo
- Engine: `maintools/studio_lightrig_max/scene.py` (Max) + `shared/python/studio_lighting/rig.py` (any DCC).
  Tests: `dev/test_lightrig.py` (engine, fake pymxs) and `dev/test_lightrig_ui.py` (window)

## v2.23.9
- **Magic Tools · Fit Box the other way round**: *Select the objects, pick the helper* — select everything the box
  should wrap (any number of objects), click **Pick helper…** and click the Point / Dummy in the viewport (only helpers
  outside the selection can be picked). *Select the helper, pick the object* stays the default

## v2.23.8 — Studio Library MAX 2.3.1
- **Studio Library minimizes with 3ds Max**: its window now belongs to Max (Max's main window is its parent, like
  Magic Tools or Lookdev Rig), so it goes away when Max is minimized or another application comes to the front,
  instead of staying on top of everything. Still a plain window: its close button works as before

## v2.23.7
- **Magic Tools · a Point's box is half its size** (size 20 = a 10 × 10 × 10 box): Dummy ⇄ Point and Fit Box use
  that, so a converted Point / Dummy shows the same box and a fitted Point is no longer twice as big

## v2.23.6
- **Magic Tools · helper boxes from their parameters**: Max doesn't report a Point's box in its bounding box, so
  measuring it (v2.23.3–5) made Points huge and Dummy ⇄ Point miss the size. Now the box is worked out: Dummy =
  boxsize × object scale, Point = size × object scale on each side. Dummy → Point keeps every side through the
  Point's object scale; Point → Dummy puts them in boxsize (object scale 1)
- **Fit Box**: *Centered on object* first and the default; new **Move the pivot to the object's center too**
  (the pivot goes to the center of the box, Affect Pivot Only — children and box stay); *Around pivot* second.
  Points work like Dummies in both
- Tabs: the selected one is no longer bold (its text was cut by a few pixels); an accent line marks it

## v2.23.5
- **Magic Tools didn't open (again)**: a variable named `off` — a MAXScript keyword — stopped the script from loading.
  Renamed
- `dev/test_magictools.py` also catches keywords used as names (`local off`, `on = …`, fn parameters, loop variables)
  in every `.ms` of `tools/` and `maintools/`, so a release with one fails

## v2.23.4
- **Magic Tools · Points stretch like Dummies**: a Point's box is a cube of *size*, but its object scale (Affect Object
  Only) stretches it without scaling the transform. Dummy → Point now keeps every side of the dummy's box (and its
  center); Point → Dummy puts the stretched box back into boxsize (object scale back to 1). Every size is set, measured
  as Max draws it and corrected
- **Fit Box with a Point in Centered on object** was off: the box is now sized on each side and centered by measuring
  where Max draws it, so a Point fits exactly like a Dummy. *Around pivot* also puts a box that was moved by a
  previous Centered back on the pivot. If a box doesn't follow the object offset the result line says so
- **A short description under the tabs** says what each section does
- **Rig · Helper at selection**: *No link* / *Link helper to object* (the helper follows the object) / *Link object to
  helper* (the selected objects become its children)

## v2.23.3
- **Magic Tools · Dummy ⇄ Point keeps the box size on screen**: a Point's *size* isn't the width its box is drawn
  at, so the converted helper came out bigger / smaller. Now the box is measured as Max draws it (a Point with only
  Box on, so cross / tripod don't count) before the swap, and the new Point / Dummy is set and checked against
  that measure. Fit Box sizes Points and Dummies the same way. A non-cubic Dummy becomes a Point as wide as its
  largest side

## v2.23.2
- **Magic Tools didn't open**: a variable named `dO` in Match Size reads as the keyword `do` to MAXScript
  (it ignores case), so the whole script failed to load. Renamed; Helper at selection says "vertices"
- `dev/test_magictools.py` now also checks every `.ms` in `tools/` and `maintools/` for names that are
  MAXScript keywords in another case (`dO`, `To`, `On`…)

## v2.23.1
- **Studio Library MAX v2.3.0** — opens the shared studio library (`T:\.studio-toolbar\shared\studiolibrarymax`,
  or `STUDIO_TOOLBAR_ROOT\shared\studiolibrarymax`) when no library was picked yet or the saved one is no longer
  reachable. Picking another folder still works and is remembered per user
- **No more "STM" on screen**: every window is titled *Tool — Studio Toolbar* — Studio Library
  (`Studio Library  v2.3.0  —  Studio Toolbar`), Lookdev Rig (was `Lookdev Rig · Studio Toolbar`), and the
  MAXScript dialogs Overscan, Image Plane, Bake Camera, SuperAttach, Magic Tools. Undo entries, message boxes and Listener
  messages drop it too (Apply Pose, Select Pose Objects, SuperAttach, Bake Camera). File names
  (`STM_*.ms / .py`) stay as they are so installed toolbars and hooks keep working
- **Car Rig v1.7 removed** from `tools/`: DrivingLab replaces it (it opens and simulates rigs made with Car Rig /
  RideRig). The Studio Installer removes the old `STM_CarRig.ms` from the studio drive on the next update, unless
  it was edited there. DrivingLab, when it's in `tools/`, still shows in the TOOLS menu as *Driving Lab*

## v2.23.0
- **Magic Tools** (TOOLS ▾ › Magic Tools, `tools/STM_MagicTools.ms`) — rigging helpers in one window, three tabs:
  - **Dummy ⇄ Point**: swaps only the object under the node (`replaceInstances … transferCAs:true`), so name,
    layer, colour, parent, children, transform controller (keys, constraints, wires), modifiers, custom
    attributes and every reference to the node stay. Point size = the dummy's largest side; Point display
    (Box / Cross / Axis tripod / Center marker). Point → Dummy makes a cube of the point's size.
  - **Fit Box**: select a Point / Dummy, Pick object… and click an object — the box wraps it (children
    included if wanted, padding %). *Around pivot* never touches the transform; *Centered on object* moves only
    the object offset. Dummies fit each side, Points the largest. *Fit to selection* works without picking.
  - **Pivot**: Height (Top / Middle / Bottom) + a 3×3 top-view grid = the 27 bounding-box spots; quick
    Center / Bottom center / Top center / World 0,0,0; world or local box, each object or the whole selection;
    Align to world, Reset pivot, To picked object….
  - **Match** — *Match transform* (Maya): the selection takes a picked object's position / rotation / scale,
    once or keyed on every step of the Bake range. *Match size* (Houdini): scales and moves the selection
    (children included) into the picked object's world box — Uniform / Stretch / Move only, centered or
    sitting on the bottom.
  - **Bake** — *Bake to world* (Maya Bake Simulation): keys the real motion (links, constraints, wires) on every
    step of the scene or a custom range, then a plain PRS with those keys; unlinks to world or keeps the parent;
    Euler flips unwrapped.
  - **Rig** — *Helper at selection* (Houdini Extract Centroid): Point / Dummy at the center of selected
    vertices / edges / faces (Editable Poly / Mesh) or objects, oriented World / Object / Normal, optionally
    linked. *Freeze transform* / *Back to frozen pose* (Maya Freeze, the quad menu's Transform To Zero).
  - Run on its own, the script opens a small MAXScript dialog with the same functions.
- `dev/test_magictools.py`: window, calls into the engine, remembered settings, TOOLS ▾ entry

## v2.22.3
- **Factory defaults = the Load example structure**: departments in the order 3D · DMP · Comp and the
  folders inside each task: 1_matchmove textures, import, footage · 2–5 textures · 6_animation cache ·
  7_fx textures, cache · 8_lighting textures, hdri, import, refs, cache. Filters and prefix stay open.
- A toolbar already in use keeps its old task folders and department order (written once into
  `pipeline_config.ini`, `defaults_version: 3`); values already saved are kept as they are.

## v2.22.2
- **Load example** — new button in the Pipeline Setup footer, next to the presets (the *Example* preset
  is gone from the dropdown): fills every page with a ready-made studio setup — root `T:`, prefix `VFX-`,
  Sequence Show `[0-9]*` / Hide `3D, SOURCE, FOOTAGE, AUDIO, RENDER`, Shot Show `{project}_*` / Hide `_*`,
  departments 3D · DMP · Comp, tasks and the folders inside them (lighting: textures, hdri, import, refs,
  cache), snapshots and plates (`_input`). Applied with Save & Apply. The same setup as VFX Explorer's
  Load example.

## v2.22.1
- **Folder filters off by default**: no project prefix, and Sequence / Shot Show and Hide all
  empty — every folder in the root is a project and every folder is listed, so a studio with another layout
  always sees its files. The old defaults (`VFX-`, `[0-9]*`, `{project}_*`, `3D, SOURCE, FOOTAGE, AUDIO, RENDER`)
  are now the grey examples in the empty fields and the built-in **Example** preset
  (⚙ ▸ Pipeline Setup ▸ Preset ▸ Load, then Save & Apply).
- **Existing setups don't change**: a toolbar already used on this computer gets the old defaults written
  once into `pipeline_config.ini` for any value it never saved (`defaults_version: 2`); values already
  saved are kept as they are. Only new installs start with the open defaults.
- With no prefix, the project of a scene is the folder right under the root; `$RECYCLE.BIN`,
  `System Volume Information` and `.` folders are never projects.
- Pipeline core 0.6.0 (same `stm_pipeline.py` / `stm_qt.py` in every Studio Toolbar).

## v2.22.0
- **Lookdev Rig 0.10.0 · reference size**: References › Size — Small (the classic size), Medium (×1.5)
  and Large (×2) for the chrome / grey balls and the chart together; live on the rig, used by the
  next Build, remembered, saved with the rig (rigs built before keep Small). Reset puts it back to the
  preset's (`refs.size` in a preset sets it, default small)
- `dev/test_lookdev.py`: sizes on the rig and from the window (175)

## v2.21.0
- **Lookdev Rig 0.9.0 · From view** (Camera · live): frame it by hand in a Perspective or camera
  viewport and click — orbit, height, distance and zoom come from that view (the rig camera always
  aims at the asset centre). Works before the build (asset selected) or live on the rig
- **Turntable · live**: start frame, frames of the object turn and of the HDRI turn (0 skips that
  turn) and direction, in the window instead of only in the preset; with a rig built they re-key
  it at once (old keys removed), the Turntable tick removes / puts back the keys. Picking a preset
  loads its values; Reset too
- **Render queue**: select several HDRIs in the grid (Ctrl / Shift + click), tick Beauty and / or
  Clay, choose Full turntable / Object turn only / Still, and render them all in one go —
  one sequence per HDRI and pass in `<render output>\<name>_<hdri>_<pass>\`, named after Set Render
  (or the scene, or a folder you pick). Each HDRI gets the same turn over its own default rotation and
  the same EV; render elements and V-Ray raw / split outputs that are on go to each folder and are put
  back after. Asks before starting (says which folders already have files); cancelling a render in
  Max stops the queue; the rig's HDRI, rotation, EV and clay are restored
- `dev/test_lookdev.py`: turntable re-key, From view, render queue (passes, naming, elements, cancel,
  restore) and their dialog parts (171)

## v2.20.0
- **Lookdev Rig 0.8.0 · Camera · live**: Orbit (where the turntable starts, 0 = front), Height (degrees
  above the asset centre), Distance (dolly, % of the automatic framing) and Zoom (lens in mm, the camera
  doesn't move). They set the next Build and, with a rig built, move LKD_cam live at the first
  turntable frame; balls and chart are re-laid once the slider rests, same size on screen. With a
  camera selected with the asset the rig still copies it; moving a slider switches to the orbit camera
- **Settings kept through Delete rig + Build**: camera sliders, dome rotation (as a turn over the
  HDRI's own default, so it carries to another HDRI), exposure and background stay in the window and
  in `lookdev_rig.ini`; the sliders work with no rig too
- **Reset** next to Delete rig: camera, references, dome, turntable / shadow catcher back to the
  preset's defaults, on the rig too if it is built (clay is left as it is)
- Scrollbars of the HDRI grid and the panel: cyan handle, bright while you drag it
- `dev/test_lookdev.py`: camera options on build and live, dome values carried into a rebuild,
  dialog Delete + Build / Reset (148)

## v2.19.0
- **Pipeline Setup unified** with Nuke, Maya, Houdini and Blender — same pages, same file:
  - **Project**: root, prefix and **folder filters** like VFX Explorer — Sequence Show `[0-9]*` / Hide
    (3D, SOURCE…), Shot Show `{project}_*` / Hide. Wildcards `* ? [0-9]`, `{project}`; clear Show to list
    every folder, so any studio layout works. The dropdowns follow them.
  - **Departments** (new, between Project and Tasks): the folders next to 3D (Comp, DMP…), each with
    tasks or straight to its folders, a ticked master folder and folders inside it; plates folder (`_input`).
  - **Tasks**: pick the department; its tasks, the folders inside every task (tick the master folder)
    and what goes inside the master per task — the old Folders page lives here now.
  - **Output**: snapshots and frame separator, with a 1001 example.
  - About stays as the last page.
- The dialog comes from `pipeline/` (`stm_pipeline.py`, `stm_qt.py`, the same files as the other
  toolbars). **Copy the `pipeline` folder next to `StudioToolbar-max.py`** on the studio drive; without
  it the toolbar still works and ⚙ says what's missing.
- Wanka defaults in the USER CONFIG: task subfolders (lighting: textures, hdri, import, refes, cache…),
  snapshots into `2_review/snapshots`, filters, plates in `_input`.
- Shots are listed sorted.

## v2.18.0
- **Paste From › Nuke**: select a Camera node in Nuke (Camera / Camera2 / Camera3, e.g. the one CameraTracker creates), Ctrl+C, then Paste From in Max — no Alembic, no script on the Nuke side
  - Reads translate / rotate (any rot_order and xform_order), focal and haperture, animated or static; curves with flags and slopes; several cameras at once
  - Asks how many meters a Nuke unit is (remembered for the session; 1 if the solve was scaled to meters in Nuke)
  - Builds a Free Camera (horizontal FOV keyed per frame, same frame numbers as Nuke), Nuke Y up → Max Z up, in one Undo
  - The camera comes parented to a **`<camera>_trackRoot` Point helper at 0,0,0**: move / rotate / uniformly scale it to place the track in the scene; a new solve pasted later gets its own root, so you line it up the same way
  - The menu shows the camera names, frame range, lens and film; notes for expressions (bake them first: CameraTracker Export with Link output off), win_translate (film offset) and scale on the camera
- `dev/test_nuke_paste.py`: Send To › Nuke → Paste From round trip, CameraTracker-style text, rot orders, warnings (19)

## v2.17.3
- **Studio Library MAX v2.2.1**: Folders and Poses panels on the darker field background; pose names below the thumbnail (up to two lines, then "…") instead of covering it; the selected folder no longer paints a block in the indent

## v2.17.2
- **Studio Library MAX v2.2.0** (`maintools/STM_StudioLibraryMAX.py`) with the toolbar look: header with the library icon, the library and the project; folders, poses and the Details panel as cards with small spaced captions; darker rounded fields with a cyan focus; *+ Save Pose* and *Apply Pose* as the cyan main buttons; selected poses framed in cyan; right-click menus with an icon per item and the folder / pose name as caption; Details and Batch Rename dialogs in the same style. No behaviour changes

## v2.17.1
- TOOLS ▾ doesn't list `*_ui.py` files: they are a tool's window, opened by its script

## v2.17.0
- TOOLS ▾ › **Driving Lab** (car rig, kept outside this repo) opens its own window: loads `STM_DrivingLab.ms` without its dialog and shows `drivinglab_ui.py` from the tools folder (the classic floater when that file isn't there)

## v2.16.0
- **SuperAttach opens a window with the toolbar look** (TOOLS ▾ › Super Attach): live selection count (geometry / shapes), Create as Editable Poly / Mesh / Splines, All in one mesh or One per material, renderable shapes, result in a new layer, objects per part; Normals (one object) Specify / Reset; result line and status. Settings are remembered (`~/.studio-toolbar/superattach.json`)
- `tools/STM_SuperAttach.ms` v02: the attach and normals are functions (`STM_SA_run`, `STM_SA_normals`) that take their settings and return a message instead of reading the dialog; progress in the 3ds Max progress bar with **Cancel** (Escape still works). Run on its own it opens its dialog as before
- TOOLS ▾: scripts of the tools folder that have a toolbar window show its icon and open it
- `dev/test_tools.py`: SuperAttach window checks (41)

## v2.15.2
- Pipeline Setup: the side column is as wide as the logo + name need with Max's font ("Studio Toolbar · for 3ds Max · v…" was cropped)

## v2.15.1
- Bar captions one point bigger (TOOLS ▾, RESOLUTION, FILM, UNIT, PIPELINE: 8 pt)
- Roomier panels: 12 px inner margins, 4 px between items — less empty bar between them, less packed inside
- Wider pipeline fields (project 140, shot 300, task 190 px) and the open lists are as wide as their longest entry: nothing cropped
- Plain type again on FPS, OPEN / SAVE / GET / PATHS / SET RENDER, SHOT NAME and RESET (the small bold spaced capitals looked odd in Max)
- Overall width: about the same as v2.11.0, before the redesign

## v2.15.0
- **Tool icons back to their old size** (28 px, in 32 px buttons that fill the panel); panels a bit closer together (4 px gaps, 7 px inner margins)
- **Resolution / Film**: the save, delete, ×2 and ½ buttons are gone from the bar (~190 px narrower overall)
  - 💾 inside the label field, only when the label isn't saved for this size / width yet (and isn't a standard name)
  - The ▾ menu gets **SCALE** (Double ×2 / Half ½ with the resulting size) and **THIS SIZE / THIS FILM WIDTH** (Save as “label”, Delete preset “label”)
- **Pipeline with the menus' look**: project / sequence / shot / task lists with an icon per entry (folder / tree / camera / tasks) and the menus' rows; the folder menu (Open in Explorer, shot and task names as hints) and the + new-task menu styled too
- `dev/test_tools.py`: preset save icon, scale / delete in the menus, no extra buttons on the bar, pipeline icons (31)

## v2.14.0
- **Every panel of the bar has the same height** (34 px, between the old field rows and the old icon rows); the bar is 40 px tall and narrower again. Icon buttons are 30 px with icons drawn at 2× (sharp on 4K / scaled screens), rounded hover; BG swatch and Library button rounded
- **All the dropdowns have the TOOLS look** (pipeline dropdowns aside): resolution presets, film sizes, FPS, viewport background (colour swatches), OPEN ▾ recent scenes, SAVE ▾, snapshot right-click and the status history — icon per item, captions, right-aligned values, the current option bold with ✓
- **Image Plane**: the button opens a menu instead of a floating window — the selected camera and whether it has a plane, *Create image plane*, *Image plane controls* (Modify panel, on the modifier), *Delete image plane*. `STM_ImagePlane.ms` v03 exposes `STM_IP_create` / `STM_IP_delete`; run on its own it still opens its dialog
- **Overscan** and **Bake Camera** open windows with the toolbar look (header, cards, main button):
  - Overscan: current size and the camera that changes (viewport or selected), +2 / 5 / 10 / 15 / 20 % chips, *Add pixels* or *Final size*, keep aspect, live result line, work on a copy, key at the current frame. Free / Target cameras widen the FOV; **Physical / V-Ray now keep the focal length and widen the film back** (the old script also changed the FOV of a Physical camera)
  - Bake Camera: live source, bake to + film width, frames + animation range, the three options (remembered as before). The bake itself is still `STM_BakeAlembic.ms` (v2.2.0: no dialog when the toolbar loads it)
- **TOOLS ▾**: one colour for every section and script icon
- **Pipeline Setup**: side column with the toolbar's logo, name and version, icons on the sections, *Created by Javi Bravo · github.com/javibravo-vfx*; new **About** page (version, links to the repos and changelog, the Houdini / Blender / Maya toolbars, where settings live)
- `dev/test_tools.py`: Overscan maths and window, Bake Camera window, Image Plane menu, panel heights (23)

## v2.13.0
- **Interface redesign, same width or less** (the bar is ~40 px narrower than v2.11.0 at the same scale)
  - Each section (Tools, Resolution, Film, FPS/Unit, Pipeline, Actions, Status) is a rounded panel on a darker bar, instead of thin dividers
  - Section captions in small spaced capitals (TOOLS ▾ turns cyan on hover); the film caption reads `FILM · STANDARD / VRAYCAM / PHYSCAM`, still yellow / cyan per camera type
  - Fields: rounded, darker, cyan border when focused or open; flat spinner arrows; combo lists with roomier rows
  - Buttons: rounded, small bold capitals (OPEN / SAVE / GET / PATHS / SET RENDER), RESET as a red outline; GET keeps its yellow "attention" state
  - SHOT NAME checkbox: rounded, cyan with a check mark when on; FPS as a chip
- No behaviour changes

## v2.12.0
- **Lookdev Rig: light texture library.** New **HDRI | Lights** switch next to the library dropdown. Lights mode browses light textures (softboxes, strips… `.exr` / `.hdr`) from `shared\lookdev\lights` (made the first time you switch) or any folder, with its own recent folders and last selection
  - **Select area lights and double-click a texture** (or right-click › Apply on selected lights). V-Ray Plane / Disc / Sphere / Mesh get a VRayBitmap on the light's UVs (3ds Max standard mapping) with Texture on; Arnold Quad / Disk / Cylinder / Mesh get an ai_image with the texture on and the light's own colour off. Other engines: any light with a texture slot (Corona, Redshift…) gets a Bitmap. Intensity is not touched; one Undo step
  - A light that already has a texture keeps its map (tiling, rotation, resolution…); only the file changes
  - Domes, point / spot lights and geometry in the selection are skipped and named in the status bar. With no area light selected it says so; double-click in Lights never builds the rig, and browsing textures never changes the rig's HDRI
  - **Refresh library** in Lights mode: thumbnails with the texture's own proportions in the 512×256 frame (a 1×4 strip shows as a strip), exposed on the bright part instead of the average; no blurred background
  - The project `hdri` folder and Copy to project stay in HDRI mode
- Needs the updated `shared` (`core.LIGHTS_DIR`, `library` kind="lights")
- `dev/test_lookdev.py`: light texture checks (126)

## v2.11.0
- **Menus with icons**: TOOLS ▾, Send To, Paste From and the right-click menu share one look — glyph per item, coloured section captions, right-aligned hints, dividers
  - **TOOLS ▾**: CAMERA (Overscan, Bake Camera), VIEWPORT (Show Textures), SCRIPTS (the tools folder: folder icon on submenus, script icon — cyan .py, yellow .ms), Open tools folder…
  - Right-click: the same CAMERA / VIEWPORT items + Pipeline Setup…
- **Copy → Send To**: new name and icon (cube with an arrow going out). The menu opens with a header of what's selected (camera / light / card / null icons with counts), the four apps with a hint of where it lands (Ctrl+V in Nuke · into the open comp · Python Shell · Paste From), and FRAMES: Animation range (shows the range) / Current frame only (shows the frame) — the chosen one bold with ✓, the menu reopens after picking
- **Paste Cam → Paste From**: new icon (cube with an arrow coming in). Click opens a menu: header with what's in the clipboard (source, plate / names, range) and **Paste into the scene**; below, where each source copies from (3D Camera Pin, BackplateLab, Send To › 3ds Max). Empty clipboard → says so, no paste item
- Send To › 3ds Max header renamed `-- Studio Toolbar · Send To · …` (Paste From still reads the old `Copy Cam` one)
- `dev/test_copycam.py`: Paste From menu checks (42)

## v2.10.2
- **Copy → After Effects always keeps the Max frame numbers**, also when they don't fit in the open comp (before, a range outside the comp started at the comp start: Max 900 landed on AE 1001)
  - Animation running past the end of the comp → the comp gets longer to hold it
  - Frames before the comp start keep their keys there, outside the comp — the comp isn't grown backwards because that would shift every layer already in it

## v2.10.1
- **Copy → After Effects with no comp open:** the new comp started on 1000 (and the first key with it) instead of 1001. AE truncates the comp's start time to a frame and 1001 / fps came back a hair short; the script now sets the start as a whole frame (`displayStartFrame`) and, on versions without it, a hair past the frame. It also reads the comp start the way AE counts it, so keys line up in comps made by hand too

## v2.10.0
- **Copy is not only for cameras any more:** the button copies **everything selected** — cameras, lights and objects — with its animation (animation range, or Current frame only), always from the object's **pivot**
  | Selected in Max | Nuke | After Effects | Houdini | 3ds Max (Paste Cam) |
  |---|---|---|---|---|
  | Camera | Camera2 | One-Node Camera | cam | Free Camera |
  | Light | Light2 (point / spot / directional) | Point / Spot / Parallel light | hlight (point / spot / distant) | Point helper |
  | Object (geometry, shape) | Card2, the size of its local bounding box × its scale | 3D solid, the size of its bounding box (1 cm = 1 px), animated Scale | null, scale = card size | Point helper |
  | Helper / empty object | Axis2 | 3D null | null | Point helper |
  - Lights carry colour, multiplier (AE: Intensity %) and, for spots, cone (falloff) and softness (hotspot → Nuke penumbra / AE Cone Feather / Houdini cone delta). Spot = classes with "Spot"; Directional = "Direct" / "Sun"; the rest are point lights. Photometric / V-Ray intensities are not converted (multiplier only)
  - Targets of target cameras / lights are skipped (the camera or light already carries the aim). Alembic cameras are skipped with a note in the status (bake them first: CameraTracker Export with Link output off); the rest is still copied
  - Several items at once: Nuke nodes side by side, AE layers in one Undo (in the order selected, all selected after), Houdini nodes in /obj
  - Nothing selected → the camera of the active viewport, as before
- The menu header says what will be copied ("1 camera, 2 lights, 1 card")
- `dev/test_copycam.py`: lights, cards, nulls and mixed selections in the four formats (40 checks)

## v2.9.10
- **Copy Cam → After Effects: keys one frame early** (Max 1001 landed on AE 1000). The script now reads the project's **Frame Count** setting (Start at 0 / Start at 1, `app.project.displayStartFrame`), so Max 1001 lands on the frame AE shows as 1001 in both cases — also for the comp it creates
- The animation keeps the Max frame numbers whenever its first frame falls inside the comp (before, the whole range had to fit, or it started at the comp start)

## v2.9.9
- **Copy Cam → After Effects sends the camera straight to AE** instead of the clipboard (pasting keyframe data crashed AE): **After Effects · send to the open comp** runs a script with `AfterFX.exe -r` — the open AE runs it (if AE isn't open, it starts)
  - Adds a One-Node Camera (Auto-Orient Off) to the active comp with Position, X / Y / Z Rotation and Zoom keyed per frame (straight position path), one Undo in AE ("Copy Cam from 3ds Max"). No active comp → a new comp with the render size, fps and frame range
  - Keys land on the same frame numbers when the comp's frame range contains them (comp starting at 1001 → key 1001 on 1001); otherwise from the comp start. Zoom and centre follow the comp size
  - AfterFX.exe: the newest `C:\Program Files\Adobe\Adobe After Effects …` installed; if none is found it asks once and remembers it (`~/.studio-toolbar/copycam.json`). The script goes through one temp file (`%TEMP%\StudioToolbar_CopyCam.jsx`), overwritten every time

## v2.9.8
- **Copy Cam → After Effects now targets a One-Node Camera (Auto-Orient Off)** instead of a Two-Node one: pastes Position, **X / Y / Z Rotation** and Zoom (no Point of Interest; Orientation stays at 0). Pasting onto a one-node camera crashed AE with the old data. Rotations use AE's order (Rx · Ry · Rz in AE axes, like Blender's AE exporter) and are unwrapped frame to frame
- **Copy Cam → Houdini:** one line of Python in the clipboard — Windows › Python Shell, paste, Enter — creates a `cam` in `/obj`: translate in meters (Y up), rotate, focal, aperture (mm) and the render resolution / pixel aspect, keyed per frame (plain values when the camera doesn't move)
- `dev/test_copycam.py`: one-node AE camera and Houdini checks (29)

## v2.9.7
- **Overscan moved off the bar** to the **TOOLS ▾** menu and the right-click menu (like Show Textures / Bake Camera), so the bar fits again with Copy Cam and the ⚙ Setup button stays visible

## v2.9.6
- **Copy Cam** (new button, next to Paste Cam): copies the selected camera — or the camera of the active viewport — to the clipboard, ready to paste in another program. No files
  - Click it and pick the target:
    - **Nuke · Camera node**: Ctrl+V in the Node Graph. A `Camera2` node with translate (meters, Y up), rotate (ZXY), focal, haperture / vaperture (film back of the camera, vaperture from the render aspect). Animated knobs as curves on the Max frame numbers; values that don't change stay as plain numbers
    - **After Effects · camera keyframes**: select a **Two-Node Camera** in a comp the size of the render, put the time indicator on the first frame, Ctrl+V. Pastes Position, Point of Interest, Z Rotation (roll) and Zoom. 1 cm = 1 px, Max's world origin at the comp centre
    - **3ds Max · for Paste Cam**: rebuilds the camera in another Max (Free Camera, keys on transform and FOV, works across scene units). Paste Cam now also reads these (header `-- Studio Toolbar · Copy Cam`)
  - Animation range by default; **Current frame only** in the same menu
  - Reads Free / Target (horizontal, vertical or diagonal FOV), Physical and V-Ray Physical cameras (zoom factor included). Alembic cameras ask to be baked first (Bake Camera)
- `dev/test_copycam.py`: the Nuke and AE cameras rebuilt from the copied text project points onto the same pixels as the Max camera; menu, clipboard, Paste Cam round trip (21 checks)

## v2.9.5
- **Lookdev Rig: the shot's own HDRIs.** When the open .max has an `hdri` folder next to it (made by the toolbar with the task folders), the library dropdown shows **Project · hdri** first and opens on it
  - Follows the scene: open another shot and it switches to that shot's `hdri` when the window is opened or comes back to the front; with no `hdri` folder (or an unsaved scene) it goes back to the last library you picked
  - The project folder is never kept as "last library" or in the recent folders, so a shot's folder does not stick to the next one
- **Right-click › Copy to project hdri** (in any other library: Studio, the NAS…): copies the HDRI to `<folder of the .max>\hdri` (created if missing) with its sidecar, hand-made thumbnail, Arnold .tx, and the cached preview / blurred background / saved defaults, so it shows there at once without Refresh library. Same file already there → skipped; a different file of the same name → asks before replacing
- **Right-click › Copy to project and use on the rig:** the same, and the rig's dome points at the copy (rotation and EV stay)
- Needs the updated `shared` (`core.project_hdri_dir`, `core.copy_hdri`), now in the StudioToolbar-shared repo
- `dev/test_lookdev.py`: project folder, copy and dialog checks (107)

## v2.9.4
- **Lookdev Rig: dragging a thumbnail replaces the path of the map** instead of adding it after the one it had: on Windows the drag is now the same one Explorer makes for the file (the drag of Qt also carried the path as text, and the path field pasted it after its own)

## v2.9.3
- **Lookdev Rig: double-click a thumbnail with a dome light selected puts that HDRI on the light** (the same as right-click › Apply on selected light). With no dome light of the scene selected, double-click builds the rig as before
- **Dragging a thumbnail out of the library works:** the grid turned dragging off when it was set to icons, so the drag never started

## v2.9.2
- **Lookdev Rig: the library works for any HDRI of the scene**, not only the rig's
  - **Drag a thumbnail** out of the library: it goes as its file, like dragging the .exr / .hdr from a folder — onto a Bitmap / VRayBitmap map slot of the Material Editor, a path field, Explorer…
  - **Right-click › Apply on selected light:** puts the HDRI on the selected dome lights (V-Ray Dome, Arnold Skydome, or any light with a texture slot). A dome that already has a texture keeps it and only its file changes (mapping, rotation and the rest stay); one without a texture gets a spherical map with it. One Undo record ("Apply HDRI"); what was not a dome light is listed in the status bar
  - **Right-click › Copy path**

## v2.9.1
- **Bake Camera faster (STM_BakeAlembic v2.1.0):** the viewport backgrounds are turned off while it reads the camera (an animated plate loads one image per frame) and come back after — on by default
  - New **Fast: no viewport redraw** option (off by default, remembered): much faster; check the FOV of a zooming Alembic camera after, and bake again without it if the FOV comes out constant
  - The window shows how long the bake took

## v2.9.0
- **Bake Camera, rewritten (STM_BakeAlembic v2.0.0):** bakes any camera — an Alembic camera from Nuke, a camera with constraints, linked or on a path, a target camera — into a native editable camera with a key per frame, without the intermediate "linked camera" step
  - Fix: it baked a single frame and missed the FOV and the animation of Alembic cameras. Alembic objects only update at the scene time, so it now moves the time slider frame by frame (like a manual bake) and reads the FOV from the viewport looking through the source — works for any camera type, also Alembic ones whose parameters can't be seen
  - Window: **Bake to** Standard (Free Camera), Physical Camera or V-Ray Physical Camera (when installed; the choice is remembered), film width for Physical / V-Ray (focal length from the FOV; taken from the source when it has one), frame range (animation range by default), remove scale from the transform (on)
  - FOV / focal keys only when it changes; one Undo record ("Bake Camera"); progress bar with Cancel; the viewport and the time slider go back as they were
  - Selecting the Alembic container / xform also works: it finds the camera under it

## v2.8.9
- **Paste Cam reads BackplateLab cameras too:** the camera copied with BackplateLab's Copy button (target 3ds Max, Free or Physical camera) is created like the 3D Camera Pin one. Before, it warned "There is no Camera Pin camera in the clipboard" because BackplateLab names itself in the first line
  - It only runs the clipboard when its first line is a MAXScript comment (`--`) naming Camera Pin or BackplateLab, so the Nuke / Maya exports and other text are not run
  - Undo record named after the app ("Paste Camera Pin camera" / "Paste BackplateLab camera")
- `dev/test_features.py`: BackplateLab checks

## v2.8.8
- Lookdev Rig: previews / blurred backgrounds / defaults of other HDRI folders now go to the studio drive, `T:\.studio-toolbar\shared\lookdev\_library_cache\` (one sub-folder per library) instead of each user's profile — generated once for everybody, easy to wipe (Refresh library rebuilds them). New **Refresh library ▾ → Open cache folder**

## v2.8.7 — Lookdev Rig 0.7.0
- **Any folder as HDRI library** (top bar): pick a collection (e.g. on the NAS) to try HDRIs without copying them, and switch back to the Studio library. Recent folders are remembered. Sub-folders show as a FOLDERS tree in the sidebar and are searchable
  - Nothing is written into those folders: previews, blurred backgrounds and "Save as HDRI default" go to a local cache (`shared\lookdev\_library_cache\` since v2.8.8). Only the optional Arnold `.tx` is written next to the source
  - Refresh library asks before processing a big collection; it can be cancelled and resumed
  - The rig stores the HDRI's full path, so live controls and Save default work with any library
- **Right panel tidied:** aligned label / control columns, sections Rig · References · Dome; fixed-height HDRI details (nothing jumps when switching HDRIs), long text elided with full text in the tooltip, wider minimum width (no cut text), value boxes sized to their content and aligned, colour swatch the same height as the Background list
- `dev/test_lookdev.py`: external library checks (84 checks)

## v2.8.6 — Lookdev Rig 0.6.0
- **Delete rig leaves no trace:** the `LOOKDEV_RIG` layer is removed too (after restoring materials and scene background)
- **Rig layer frozen** so it can't be picked by accident, with *Show Frozen in Gray* off — it stays in colour in the viewport. The tool itself still updates it (refs, dome, background)
- **Background mode** (replaces the checkbox): HDRI / **Blurred HDRI** / Colour. Blurred uses the library copy (`_cache/<name>.bg.exr`, made by Refresh library) on a second dome that only the camera sees (`LKD_dome_bg`), so lighting and reflections stay sharp; it follows rotation, exposure, HDRI swaps and the turntable. HDRIs without a blurred copy fall back to HDRI
- **Presets:** shown by label; new **Turntable · clockwise** next to the default (counter-clockwise). The HDRI pass now spins in the same direction as the object pass
- `dev/test_lookdev.py`: 77 checks

## v2.8.5 — Lookdev Rig 0.5.0
- **References, live on the rig:** toggle Chrome / Grey / Chart individually (the rest pack towards the corner), pick the corner (bottom right default, bottom left, top right, top left) and the chart — only the references are rebuilt, the rest of the rig stays
- **Charts are data:** every `*.json` with patches in `shared\lookdev\reference\` shows in the Chart list (every toolbar). Patches can sit anywhere on a rows × cols grid and be given as CIELAB D50 (as X-Rite / Calibrite publish them), 8-bit sRGB or linear. `_TEMPLATE_chart.json` documents the format
- **Background colour when the dome is hidden:** colour swatch next to "Background visible in render" (default 18% grey). Sets the scene background colour (and turns the environment map off while hidden); the original scene background comes back when the dome is visible again or the rig is deleted
- Remembers refs, corner, chart and background colour with the other window settings
- `dev/test_lookdev.py`: 68 checks

## v2.8.4 — Lookdev Rig 0.4.0
- **Fix (V-Ray): the dome didn't rotate.** "Lock texture to icon" is now ticked on `LKD_dome` at build; without it the HDRI stays fixed in world space and neither the Rotation slider nor the HDRI turntable did anything. If a V-Ray build names the option differently, the window says so
- **New layout, Studio Library style** (same palette as StudioLibrary MAX): top bar with search (name / label / tags), renderer badge, Refresh library, Open folder · sidebar with All / Missing preview / tags from the sidecars · thumbnail grid · right panel · status bar
- **Resizable thumbnails:** size slider in the status bar or Ctrl + mouse wheel on the grid (96–512 px); never wider than the grid. Panels resizable with splitters; the preview scales with the right panel
- **Rig options moved to the right panel** (Preset, Turntable, Shadow catcher, Clay, Build / Delete) above the live dome controls
- **Remembers** window position and size, panel sizes, thumbnail size, sidebar filter, preset, last HDRI and rig options (`~/.studio-toolbar/lookdev_rig.ini`); re-centred if that monitor is gone
- Status bar with coloured result dot; click it for the message history. Right-click an HDRI: Build rig / Use on the rig / Show in folder. Double-click a slider resets it

## v2.8.3 — Lookdev Rig 0.3.0
- **Live dome controls** (right panel, act on the built rig without rebuilding): pick another HDRI in the grid and only the dome texture is swapped; Rotation, Exposure (EV) and "Background visible in render" (off = dome still lights, render gets alpha)
- **Save as HDRI default:** writes the current rotation and intensity into the HDRI `.json` sidecar in the shared library, so every toolbar (Max, Houdini, Blender, Maya) starts from them
- **Big preview** of the selected HDRI with its defaults and tags
- **Refresh library:** generates, for every HDRI missing them, a 512×256 auto-exposed thumbnail and a blurred low-res background into `hdri\_cache\` (shared by every DCC). Menu: Missing + Arnold `.tx` (uses MAXtoA's maketx when found), Rebuild all previews. Uses Max's own bitmap loaders, no extra dependencies; hand-made `.jpg` thumbnails next to the HDRI always win
- Rig: dome now sits under `LKD_hdri_spin` (the turntable spins the pivot), so the HDRI rotation can change live without re-keying
- Shared: `studio_lookdev/library.py` (what to regenerate + tonemap / blur math; DCCs only provide image read/write)
- `dev/test_lookdev.py`: live controls, sidecar saving and library checks (55 checks)

## v2.8.2 — Lookdev Rig 0.2.0
- **Shadow catcher:** ground plane under the asset that only shows shadows (V-Ray: VRayMtlWrapper matte with alpha -1; Arnold: ai_shadow_matte). Orbits with the rig so ground and light stay fixed to the camera. Toggle in the dialog or `ground.shadow_catcher` in the preset
- **Use the selected camera:** select a camera together with the asset and the rig takes its framing (`LKD_cam` copies its transform and FOV, so the turntable never moves the original). Works with any camera type; the dialog shows which camera will be used
- **Clay:** live toggle that swaps the asset materials for a grey diffuse (`clay.albedo`, 0.18 default); refs untouched. Originals are stored on the hidden `LKD_store` node (saved with the .max) and come back when clay is turned off, the rig is rebuilt or deleted
- Shared preset gains `ground` and `clay` sections; shared core and data now in English
- `dev/test_lookdev.py`: fake-pymxs end-to-end test of build / clay / remove, selected camera, V-Ray, Arnold and stub engines (35 checks)

## v2.8.1
- **Bake Camera** moved off the bar: now in **TOOLS ▾** (under Show Textures) and in the right-click menu — its slot is used by Lookdev Rig, so the toolbar keeps the v2.7.0 width
- `dev/test_features.py`: Bake Camera menu checks

## v2.8.0
- **New: Lookdev Rig** (TOOLS section, after Bake Camera) — select an asset and build a lookdev / turntable setup around it
  - Camera framed automatically from the asset's bounding sphere (works for any size; uses render aspect)
  - Chrome ball, 18% grey ball and a procedural 24-patch ColorChecker (values converted to ACEScg), parented to the camera at a fixed size on screen
  - Dome light with an HDRI picked from the shared library `T:\.studio-toolbar\shared\lookdev\hdri\` (optional `.json` sidecar for rotation offset / intensity, `.jpg` thumbnail)
  - Turntable without touching the asset: camera + refs + dome orbit together (object pass), then only the dome spins (HDRI pass)
  - Detects the renderer: V-Ray and Arnold implemented; Redshift and Octane adapters registered as stubs
  - Everything lives on layer `LOOKDEV_RIG` with prefix `LKD_`; rebuilding replaces it, **Delete rig** removes it; one Undo step
- Code: `maintools/STM_LookdevRig.py` (launcher) + `maintools/studio_lookdev_max/`; the DCC-agnostic core, presets and HDRIs live in `T:\.studio-toolbar\shared\` so the Houdini / Blender / Maya toolbars read the same data
- `dev/test_features.py`: Lookdev button checks

## v2.7.0
- **New: Paste Cam** (TOOLS section) — creates the camera copied with the Copy button of 3D Camera Pin
  - Reads the clipboard; if it is empty or doesn't contain "Camera Pin", warns and runs nothing
  - Runs the MAXScript inside one Undo record ("Paste Camera Pin" — Ctrl+Z removes the camera)
  - Status shows `Camera pasted: <name>` (full name in the tooltip / history); script errors open a dialog
- **Show Textures** moved off the bar (rarely used): now in **TOOLS ▾** (top item) and in the new right-click menu on the toolbar background (which also opens Pipeline Setup)
- Toolbar width unchanged

## v2.6.6 — StudioLibrary MAX 2.1.1
- StudioLibrary remembers window position/size, last folder and last pose, and reopens exactly there (re-centred if that monitor is gone)
- Opening StudioLibrary again brings the open window to the front instead of creating a second window
- Fix: changing folder kept the previous folder's pose as current (Apply could use it)

## v2.6.5
- Fix: `.mse` (encrypted MAXScript) scripts listed in TOOLS ▾ did nothing when clicked — they now run like `.ms`

## v2.6.4 — StudioLibrary MAX 2.1.0
- **Fix: poses of linked objects needed two pastes.** Poses were applied in selection order in world space, so a child placed before its parent got dragged away when the parent moved. Objects are now applied parents-first — one paste is enough
- Poses store full transforms (world + parent-relative). Default apply is relative to the parent (the pose follows the rig, like Maya's Studio Library); new **World space** option for the exact captured positions. Old poses still apply
- Apply Pose is one Undo step; Key uses pymxs animate / at time instead of generated MAXScript
- If some of the pose's objects are selected, only those receive it (status says "selected only")
- Mirror swaps L/R objects (L/R, Left/Right, Lft/Rgt) when the counterpart exists
- Duplicate object names: the selected one wins
- Thumbnail capture no longer changes display gamma, shading mode or viewport framing; previews stored at max 480 px (grid loads faster)
- Pose/folder names validated; failed saves leave no empty folders
- Comment saved 0.8 s after typing stops (it rewrote the JSON on every key and every time a pose was selected)
- Options remembered between sessions; checked boxes clearly visible; new context-menu **Select Objects**
- Renaming objects in a pose also updates parent references
- `dev/test_studiolibrary.py`: simulated Max scene with real parent/child behaviour (17 tests)

## v2.6.3
- **Install:** `startup/StudioToolbar-max_Start.ms` — copy into a Max `scripts\startup` folder so the toolbar opens with 3ds Max (checks the path and reports in the Listener if the toolbar file is missing). README has the per-user and all-users folders
- **Everything in English:** comments, docstrings and on-screen text of the toolbar and every bundled script (CarRig UI, StudioLibrary messages, MAXScript helpers). Verified with `dev/check_text_only.py`: only comments/strings changed, code identical
  - CarRig: internal identifiers and scene data keys untouched (existing rigs keep working); the viewport label now reads FRONT on newly created rigs
  - StudioLibrary re-saved as UTF-8 (it was cp1252 with a utf-8 header); lost placeholder glyph restored
- `dev/check_text_only.py`: verifies a change touched only comments/strings, and flags single-word strings that could be data keys

## v2.6.2
- Setup dialog: shrinking the window no longer squashes text — buttons and labels keep their text width (with Max's real font) and the dialog stops at its content's minimum size

## v2.6.1
- **Setup dialog redesigned:** sidebar with four pages (Project · Tasks · Folders · Output) instead of one 1280 px column
  - Project: Browse… for the root, live check — lists the projects found or warns if the root doesn't exist
  - Tasks: task list and its scenes-subfolders side by side — select a task to edit its subfolders
  - Folders: live preview of the resulting folder tree, with roles (scenes / review / renders / snapshots)
  - Output: snapshots (destination, name parts, example) and render frame separator
  - Footer: preset combo · Load · Save as… · delete · Config folder · Cancel · Save & Apply
- **Fix:** Save & Apply no longer wipes other settings stored in the same file (custom viewport BG colour presets were reset to defaults)
- Toolbar: FPS no longer truncated ("3…S"), "mm" no longer cut to "mn", bigger and bolder mini icons and spinner arrows, proper gear icon
- Width kept below v2.5 (shot dropdown slightly narrower)

## v2.6.0 — redesign (branch `v2.6`)
**Look**
- Dock title bar is now a vertical handle on the left → toolbar is 16 px shorter (still draggable / floatable)
- Small buttons use crisp SVG icons instead of letters/emoji: save, delete, lock, ×2, ½, +, folder, setup
- Combo / spinner / menu arrows are real chevrons (CSS triangles rendered as "=" bars in Qt)
- Status shows a coloured dot; text fades back to grey, the dot keeps the result colour
- Overall width slightly *narrower* than v2.5 despite the new controls

**Resolution & film gate**
- Preset list opens from an arrow inside the label field (replaces the separate L button)
- Built-in presets under your saved ones: standard resolutions and cinema camera sensor widths
- Label shows the matching preset name automatically (yours first, then built-in)
- Live aspect ratio next to W×H

**Pipeline & actions**
- Folder button: open Shot / Task / task subfolders / snapshots folder in Explorer
- OPEN ▾: recent .max versions of the selected task (asks to save changes first)
- SAVE ▾: save next version in one click (no dialog)
- GET glows amber when the open file belongs to a different shot/task than the dropdowns
- FPS is clickable: 24 / 25 / 30 / 48 / 50 / 60
- Snapshot button: right-click → open snapshots folder
- Status history (click the status): last 25 actions with time and full path; click to copy

## v2.5.42
- **AUTO → SHOT NAME.** Same function, clearer name: when ON, SET RENDER names the render after the dropdowns (`shot_task_v###`) instead of the open .max — for rendering several shots from one scene. State is remembered between sessions
- **INC removed.** The render version is always the .max version. If that version folder already has renders, SET RENDER asks: **Overwrite / New version / Cancel** (New version = next free number) instead of silently overwriting or silently bumping

## v2.5.41
- Fix: stored paths were skipped when the task couldn't be read from the file location (`3D` vs `3d`, or file not inside a task folder). Comparison is now case-insensitive and the task is only required when the file sits inside a task folder; project/seq/shot must always match
- GET also reads the task when the folder is `3d` (lowercase)

## v2.5.40
- Stored project paths are only restored if the file is still in the same project / sequence / shot / task they were saved for. A file copied or saved-as into another shot no longer gets the old shot's paths → status `Paths skipped` (reason printed to the Listener)
- Stamp now records project/seq/shot/task; v2.5.39 stamps are still understood
- GET and the restore check share one path parser (`_parse_pipeline_path`)

## v2.5.39
- **Project paths travel with the .max file.** 3ds Max does not store Project Paths in the scene, so after a reset, reopening a file showed whatever paths the session had.
  - Set Paths now also stores the paths (and the project folder) in the scene's AppData
  - On file open, after GET, stored paths are re-applied automatically → status `Paths restored`
  - Only files where Set Paths was used (and then saved) are affected
  - Toolbar Reset also removes the stored paths from the current scene

## v2.5.38
- **Set Render** now also points renderer-owned outputs to the publish folder (only outputs already enabled — nothing is switched on):
  - Max Render Elements → `<version>_<Element><sep>.exr`
  - V-Ray VFB Raw image file and Separate render channels
  - Arnold AOV Manager output path
  - Status shows `Render set +N` when extra outputs were updated; details printed to the Listener
- **TOOLS ▾** menu:
  - Subfolders inside `tools/` appear as submenus (empty ones hidden; `_` / `.` prefixed ignored)
  - Hover tooltip with the script's description, read from its header
  - `Open tools folder…` entry at the bottom
  - `.mse` (encrypted MAXScript) supported

## v2.5.37
- Fix: closing the toolbar (X) now really destroys it — the 500 ms sync timer and the `filePostOpen` callback no longer keep running / pointing at a dead widget
- Fix: startup no longer fires the project → sequence → shot chain once per list item (could pop "Create 3D folder?" for the wrong project)
- Fix: snapshot and Save Scene versioning match the exact base name (`cam` no longer counts `cam2` versions)
- Fix: GET matches the shot exactly and reports `Project not listed` instead of a false `GET OK`
- Perf: `pipeline_config.ini` cached by file mtime (was parsed from disk twice every 500 ms)
- `.py` tools run as real modules (`compile` + `exec`) with `__file__`, full tracebacks, UTF-8/cp1252 decoding, and their namespace kept alive
- Config read/write errors are printed instead of silently ignored

## v2.5.36
- New: **TOOLS ▾** dropdown — lists every `.ms`/`.py` in `tools/` (scanned on open, no code changes needed to add scripts)
- Fix: re-running the script no longer stacks duplicate toolbars (old dock is now detected and closed)
- Internal rename `Pipe3D` → `STM`: class `StudioToolbar`, `show_studio_toolbar()`, `STM_GlobalRefresh`, callback id `STM_Sync`, dock objectName `STM_ToolbarDock`
  - Legacy `Pipe3DSync` callback and `Pipe3DShotManagerDock` are still cleaned up automatically
  - Note: dock position must be re-arranged once after updating (new objectName)
- All MAXScript tools use the `STM_` prefix; SuperAttach globals namespaced as `STM_SA_*`
- `QMenu.exec_()` → `exec()` (PySide6)

## v2.5.35
- Viewport snapshot filename components configurable via Setup dialog (checkboxes)
- Viewport type names cleaned up: `persp_user` → `persp`, etc.
- Camera name taken directly from `cam_obj.name` (no type prefix, no coordinates)
- Status bar shows `Snap OK` instead of full filename
- Enter key in Setup dialog QLineEdits does `clearFocus()` instead of closing dialog
- Viewport Snapshot section separated into its own QGroupBox in Setup
- Optional sub-subfolder field for snapshot destination (e.g. `captures`)

## v2.5.3
- Fix: `persp_user` mapped to `persp` in viewport type names

## v2.5.2
- Snapshot filename components: 4 checkboxes in Setup (Max filename, Shot, Task, Camera/view)
- Live preview label in Setup showing resulting filename
- Status back to `Snap OK` (no full path)

## v2.5.1
- Camera name from `cam_obj.name` directly — no type prefix, no `@[coords]`

## v2.5.0
- Snapshot filename: cut everything after `@`, clean special chars from camera name

## v2.4.9
- Snapshot filename format: `maxfile_cameraname_vNNN.jpg` (incremental per base+camera)

## v2.4.8
- Enter key in Setup dialog QLineEdits: `clearFocus()` via eventFilter on all children

## v2.4.4 – v2.4.7
- Viewport Snapshot section extracted to its own QGroupBox in Setup dialog
- Optional sub-subfolder field (`thumb_subdir`) — creates folder automatically
- Fix: Enter in QLineEdit no longer closes Setup dialog

## v2.4.3
- Note fields narrowed (res: −28px, film: −14px) so Setup button fits in toolbar

## v2.4.2
- Summary version matching session history

## v2.5.3 (session base)
- All pipeline config keys (`thumb_subfolder`, `thumb_subdir`, `snap_inc_*`) saved to `pipeline_config.ini`
- Compatible with named pipeline presets

---

*Earlier history from v1.0 → v2.4.x available on request.*
