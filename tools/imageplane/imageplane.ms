-- ============================================================
--  STM ImagePlane
--  Version : 04
--  Author  : javibravovfx
--  License : MIT
-- ------------------------------------------------------------
--  DESCRIPTION
--    Attaches a camera-aligned image plane to any 3ds Max
--    camera as a modifier. The plane is sized to match the
--    camera frustum at a given distance (Maya-style), lives on
--    a dedicated frozen layer (ImagePlanes), and is
--    non-renderable by default so it never appears in output.
--
--  FEATURES
--    - Works with Target, Free, VRay Physical, and other
--      cameras; uses a robust 4-fallback distance resolver.
--    - Lock Optical Size: keeps the apparent screen size
--      constant as you change the distance. When active,
--      X/Y offsets are also scaled proportionally so the
--      plane stays at the same screen position.
--    - Alpha-aware material setup (Mix map for opacity).
--    - Visibility toggle synced correctly on rollout reopen.
--    - Reset Offsets X/Y button.
--    - Link to Lens Shift: the plane follows the lens shift of a
--      Physical or V-Ray camera, animated too. Offset X/Y stay
--      free, on top of it.
--    - Link to Lens Size: the plane keeps filling the frame when
--      the focal length, zoom, lens breathing or field of view
--      change, animated too. Scale (%) stays on top of it.
--    - Image: Fit, Fill or Stretch when its aspect isn't the
--      render's.
--    - Sequences: picking a numbered image offers the whole
--      sequence; Start Frame is the scene frame of its first image.
--    - Export button: clones the plane to the active layer as
--      a fully independent, unfrozen, renderable object.
--
--  INSTALLATION
--    Drag-and-drop this file onto the 3ds Max viewport, or
--    run it via MAXScript > Run Script.
--    The floating dialog opens automatically, unless the global
--    STM_IP_NoDialog is true: the Studio Toolbar sets it and calls
--    STM_IP_create / STM_IP_delete from its own Image Plane menu.
--
--  USAGE
--    1. Select a camera.
--    2. Click CREATE IMAGE PLANE.
--    3. In the modifier panel, click SELECT IMAGE... to pick
--       a bitmap. The plane is created and positioned at the
--       camera's target distance.
--    4. Adjust Distance, Scale, Offset, and Opacity as needed.
--    5. EXPORT TO SCENE copies the plane to the active layer
--       as a free object (no longer tied to the modifier).
--    6. DELETE IMAGE PLANE removes the modifier and the plane.
--
--  TESTED ON  3ds Max 2022 - 2026
-- ============================================================

global STM_IP_NoDialog
global STM_IP_attribs
global STM_IP_camera, STM_IP_has, STM_IP_create, STM_IP_delete
global STM_IP_findSequence, STM_IP_writeIFL, STM_IP_byNumber
(
	-- --------------------------------------------------------
	-- 0. SEQUENCES
	--    Here and not in the modifier: code saved in a scene can't write files.
	-- --------------------------------------------------------
	fn STM_IP_byNumber a b = (if a[1] < b[1] then -1 else if a[1] > b[1] then 1 else 0)

	-- The images numbered like this one, in order: #(#(number, file), ...). Empty when it is alone.
	fn STM_IP_findSequence file = (
		local digits = "0123456789"
		local base   = getFilenameFile file
		local n      = base.count
		while n > 0 and (findString digits base[n]) != undefined do n -= 1
		if n == base.count then return #()

		local prefix = if n == 0 then "" else substring base 1 n
		local found  = #()
		for f in (getFiles ((getFilenamePath file) + prefix + "*" + (getFilenameType file))) do (
			local b = getFilenameFile f
			if b.count > n and (n == 0 or (toLower (substring b 1 n)) == (toLower prefix)) do (
				local num = substring b (n + 1) -1
				local ok  = num.count < 10
				for c = 1 to num.count while ok do ok = (findString digits num[c]) != undefined
				if ok do append found #(num as integer, f)
			)
		)
		qsort found STM_IP_byNumber
		if found.count > 1 then found else #()
	)

	-- Writes the list Max plays as a sequence, next to the scene and not next to the plate. A missing image repeats the last one.
	fn STM_IP_writeIFL seq = (
		local folder = if maxFilePath != "" then maxFilePath + "imageplanes\\" else (getDir #image) + "\\"
		makeDir folder
		local first = seq[1][2]
		local name  = trimRight (getFilenameFile first) "0123456789"
		name = trimRight name "._- "
		if name == "" do name = "sequence"
		local ifl = folder + name + "_" + ((abs (getHashValue (toLower first) 17)) as string) + ".ifl"
		local f = createFile ifl
		if f == undefined then return undefined
		for i = 1 to seq.count do (
			local times = if i < seq.count then seq[i + 1][1] - seq[i][1] else 1
			for t = 1 to times do format "%\n" seq[i][2] to:f
		)
		close f
		ifl
	)

	-- --------------------------------------------------------
	-- 1. MODIFIER CUSTOM ATTRIBUTES
	-- --------------------------------------------------------
	STM_IP_attribs = attributes imagePlane_Props (
		parameters main rollout:params (
			pRefPlane type:#maxobject
			pScale    type:#float      default:100.0  ui:spnScale
			pOffsetX  type:#worldunits default:0      ui:spnOffsetX
			pOffsetY  type:#worldunits default:0      ui:spnOffsetY
			pOffsetZ  type:#worldunits default:100.0  ui:spnOffsetZ
			pOpacity  type:#float      default:100.0  ui:spnOpacity
			pLockOpt  type:#boolean    default:false  ui:chkLockOpt
			pLinkShift type:#boolean   default:false  ui:btnShift
			pLinkLens  type:#boolean   default:false  ui:btnLens
			pFit       type:#integer   default:1      ui:ddlFit
			pStart     type:#integer   default:0      ui:spnStart
			pImgAspect type:#float     default:0.0
			pFitW      type:#float     default:1.0
			pFitH      type:#float     default:1.0
		)

		rollout params "Image Plane Controls" (

			-- Returns the reference plane node (or undefined)
			fn getRP = (
				local md = custAttributes.getOwner this
				if (classof md.pRefPlane) == NodeTransformMonitor then md.pRefPlane.node else undefined
			)

			-- ------------------------------------------------
			-- Robust target-distance resolver.
			-- Handles: Target Camera, Free Camera, VRay
			-- Physical Camera (with/without target node), and
			-- any camera that exposes a focus/target property.
			-- ------------------------------------------------
			fn getCamTargetDist cam = (
				local d = undefined

				-- Priority 1: real target node (Target Cam, VRay Target, etc.)
				if isProperty cam #target and cam.target != undefined then
					d = distance cam cam.target

				-- Priority 2: read the parameter directly from baseObject
				if d == undefined or d == 0 then (
					local bo = cam.baseObject
					local propNames = #(#targetDistance, #target_distance, #focus_distance, #focusDistance, #tDist)

					for pn in propNames while (d == undefined or d <= 0) do (
						if isProperty bo pn then (
							local raw = getProperty bo pn
							if raw != undefined and (raw as float) > 0 then d = raw as float
						)
					)

					if d == undefined or d <= 0 then (
						for pn in propNames while (d == undefined or d <= 0) do (
							if isProperty cam pn then (
								local raw = getProperty cam pn
								if raw != undefined and (raw as float) > 0 then d = raw as float
							)
						)
					)
				)

				-- Priority 3: parameterBlock scan (world-unit safe)
				if d == undefined or d <= 0 then (
					try (
						local bo = cam.baseObject
						local pb = bo.parameterBlock
						if pb != undefined then (
							local nParams = pb.count
							for i = 1 to nParams while (d == undefined or d <= 0) do (
								local pName = pb.paramName i
								if (findString (toLower (pName as string)) "target") != undefined or \
								   (findString (toLower (pName as string)) "focus")  != undefined then (
									local v = pb[i]
									if v != undefined and (v as float) > 0 then d = v as float
								)
							)
						)
					) catch ()
				)

				-- Priority 4: unit conversion fallback
				if d == undefined or d <= 0 then (
					try (
						local rawDist = if isProperty cam.baseObject #targetDistance \
										then cam.baseObject.targetDistance \
										else if isProperty cam #targetDistance \
										then cam.targetDistance \
										else undefined

						if rawDist != undefined and rawDist > 0 then
							d = maxOps.unitsConvert rawDist #inches #current
					) catch ()
				)

				if d == undefined or d <= 0 then d = 100.0
				return (d as float)
			)

			-- ------------------------------------------------
			-- Central position function.
			-- Writes X/Y/Z in one coordsys parent assignment to
			-- avoid multiple viewport redraws per spinner event.
			--   local X = right
			--   local Y = up
			--   local Z = -forward  (negate: positive distance = in front)
			-- ------------------------------------------------
			-- With Link to Lens Shift on, X and Y belong to two script
			-- controllers: the camera's shift, plus Offset X/Y.
			-- ------------------------------------------------

			-- "physical", "vray" or undefined (cameras without lens shift)
			fn shiftKind cam = (
				local bo = if isValidNode cam then cam.baseObject else undefined
				if bo == undefined then undefined
				else if isProperty bo #film_width_mm and isProperty bo #horizontal_shift then "physical"
				else if isProperty bo #film_width and isProperty bo #horizontal_offset then "vray"
				else undefined
			)

			-- Width of what the camera sees, at 1 unit of distance.
			-- Physical: focal x zoom, with Lens Breathing (focusing moves the lens away from the film).
			fn frameExpression cam = (
				local bo = cam.baseObject
				if isProperty bo #film_width_mm and isProperty bo #focal_length_mm then
					"(if cam.specify_fov then 2.0 * tan (cam.fov / 2.0) else (" + \
					"local f = cam.focal_length_mm; " + \
					"local br = try (cam.lens_breathing_amount) catch (0.0); " + \
					"if br > 0 do (" + \
					"local d = try (if cam.specify_focus == 1 then cam.focus_distance " + \
					"else if cam.targeted then distance node.transform.position node.target.transform.position " + \
					"else cam.target_distance) catch (cam.target_distance); " + \
					"d = d / mm; " + \
					"if d > f * 1.001 do f += br * (f * d / (d - f) - f)); " + \
					"cam.film_width_mm / (f * cam.zoom_factor)))"
				else if isProperty bo #film_width and isProperty bo #focal_length and isProperty bo #zoom_factor then
					"(if cam.specify_fov then 2.0 * tan (cam.fov / 2.0) else cam.film_width / (cam.focal_length * cam.zoom_factor))"
				else "(2.0 * tan (cam.fov / 2.0))"
			)

			-- The shift moves the picture right / up, so the centre of the frame is at the other side.
			-- Both cameras measure it, across and up, in widths of the frame.
			fn shiftExpression cam kind axis = (
				local side = if axis == 1 then "horizontal" else "vertical"
				local amount = if kind == "physical" then "cam." + side + "_shift / 100.0" else "cam." + side + "_offset"
				"try (ofs - (" + amount + ") * dist * " + (frameExpression cam) + ") catch (ofs)"
			)

			-- Puts a script controller on a track, or updates the one it has
			fn linkTrack track cam names vals expr = (
				if classOf track.controller == Float_Script then (
					local c = track.controller
					for i = 1 to names.count do c.setConstant names[i] (vals[i] as float)
					c.update()
				)
				else (
					local c = Float_Script()
					for i = 1 to names.count do c.addConstant names[i] (vals[i] as float)
					c.addConstant "mm" (units.decodeValue "1mm")
					c.addObject "cam" cam.baseObject
					try (c.addNode "node" cam) catch ()
					c.setExpression expr
					track.controller = c
				)
			)

			fn frameAspect = (renderWidth * renderPixelAspect / (renderHeight as float))

			-- Width and height of the plane, in widths of the frame: Fit, Fill or Stretch
			fn fitFactors = (
				local asp = frameAspect()
				if pFit == 3 or pImgAspect <= 0 then #(1.0, 1.0 / asp)
				else (
					local k = pImgAspect / asp
					local w = if pFit == 2 then (amax k 1.0) else (amin k 1.0)
					#(w, w / pImgAspect)
				)
			)

			-- Linked to the lens: width and height follow the frame. Unlinked: they stay as they are now.
			fn applySize rp = (
				if isValidNode rp then (
					local tw = rp.baseObject[#width], tl = rp.baseObject[#length]
					if pLinkLens and isValidNode rp.parent then (
						local fr = frameExpression rp.parent
						local k  = fitFactors()
						pFitW = k[1]; pFitH = k[2]
						linkTrack tw rp.parent #("dist", "part", "fall") #(pOffsetZ, k[1], rp.width)  ("try (abs (dist * part * " + fr + ")) catch (fall)")
						linkTrack tl rp.parent #("dist", "part", "fall") #(pOffsetZ, k[2], rp.length) ("try (abs (dist * part * " + fr + ")) catch (fall)")
					)
					else if classOf tw.controller == Float_Script do (
						local w = rp.width, h = rp.length
						tw.controller = Bezier_Float()
						tl.controller = Bezier_Float()
						rp.width  = w
						rp.length = h
					)
				)
			)

			-- Another image, or another way to fit it: the plane keeps its place and scale
			fn applyFit rp = (
				if isValidNode rp then (
					if pLinkLens then applySize rp
					else (
						local k = fitFactors()
						rp.width  = rp.width  * k[1] / pFitW
						rp.length = rp.length * k[2] / pFitH
						pFitW = k[1]; pFitH = k[2]
					)
				)
			)

			-- Scene frame of the first image; holds the ends
			fn applyStart rp = (
				if isValidNode rp and rp.material != undefined and rp.material.diffuseMap != undefined do (
					local m = rp.material.diffuseMap
					m.startTime    = pStart as time
					m.playBackRate = 1.0
					m.endCondition = 2
				)
			)

			fn applyPosition rp = (
				if isValidNode rp then (
					local kind = if pLinkShift then shiftKind rp.parent else undefined
					local pc   = rp.position.controller
					if kind != undefined then (
						if classOf pc != Position_XYZ do (
							rp.position.controller = Position_XYZ()
							pc = rp.position.controller
						)
						linkTrack pc[1] rp.parent #("ofs", "dist") #(pOffsetX, pOffsetZ) (shiftExpression rp.parent kind 1)
						linkTrack pc[2] rp.parent #("ofs", "dist") #(pOffsetY, pOffsetZ) (shiftExpression rp.parent kind 2)
						pc.z_position = -pOffsetZ
					)
					else (
						-- Unlinked: plain controllers again
						if classOf pc == Position_XYZ do (
							for i = 1 to 2 where classOf pc[i].controller == Float_Script do pc[i].controller = Bezier_Float()
						)
						in coordsys parent rp.pos = [pOffsetX, pOffsetY, -pOffsetZ]
					)
					applySize rp
				)
			)

			-- ------------------------------------------------
			-- UI CONTROLS
			-- ------------------------------------------------
			checkbox chkVis  "Visible" checked:true align:#left
			button   btnLoad "SELECT IMAGE..." width:150 height:35 color:(color 255 200 100)

			group "Image" (
				dropdownlist ddlFit "" items:#("Fit", "Fill", "Stretch") width:140 \
					tooltip:"When the image and the render have different aspects: whole image, whole frame covered, or deformed to the frame"
				spinner spnStart "Start Frame" range:[-1000000,1000000,0] type:#integer \
					tooltip:"Sequences: scene frame where the first image goes"
			)

			group "Distance & Optical Lock" (
				spinner  spnOffsetZ     "Distance"          range:[-1e9,1e9,100] type:#worldunits
				button   btnResetDist   "RESET DISTANCE"    width:140 height:22
				button   btnRecalc      "RECALCULATE"       width:140 height:22
				button   btnResetOffsets "RESET OFFSETS X/Y" width:140 height:22
				checkbox chkLockOpt    "Lock Optical Size"
			)

			group "Transforms" (
				spinner spnScale   "Scale (%)"  range:[0.01,1e9,100]
				spinner spnOffsetX "Offset X"   range:[-1e9,1e9,0] type:#worldunits
				spinner spnOffsetY "Offset Y"   range:[-1e9,1e9,0] type:#worldunits
				spinner spnOpacity "Opacity (%)" range:[0,100,100]
				checkbutton btnLens "LINK TO LENS SIZE" width:140 height:22 highlightColor:(color 255 200 100) \
					tooltip:"The plane keeps filling the frame when focal length, zoom, lens breathing or FOV change. Scale is added to it."
				checkbutton btnShift "LINK TO LENS SHIFT" width:140 height:22 highlightColor:(color 255 200 100) \
					tooltip:"The plane follows the lens shift of the Physical / V-Ray camera. Offset X/Y are added to it."
			)

			button btnExport "EXPORT TO SCENE" width:160 height:30 color:(color 120 200 120)

			-- lastD: the Distance value from the previous spnOffsetZ event.
			-- Used by Lock Optical Size to compute the scale/offset ratio.
			local lastD = 100.0

			-- ------------------------------------------------
			-- Create or update the image plane for a camera
			-- ------------------------------------------------
			fn updateImagePlane cam = (
				local bmap = selectBitMap()
				if bmap == undefined then return false

				-- One image of a sequence: the whole of it?
				local file  = bmap.filename
				local first = undefined
				if STM_IP_findSequence != undefined do (
					local seq = try (STM_IP_findSequence file) catch (#())
					if seq.count > 1 do (
						local ask = "It is part of a sequence: " + (seq[1][1] as string) + " - " + (seq[seq.count][1] as string) + ".\nLoad the whole sequence?"
						if queryBox ask title:"Image Plane" do (
							local ifl = try (STM_IP_writeIFL seq) catch (undefined)
							if ifl != undefined then (
								file  = ifl
								first = seq[1][1]
							)
							else messagebox "The list of images couldn't be written, so only this image is loaded. Save the scene in a folder with write access and try again."
						)
					)
				)
				if bmap.width > 0 and bmap.height > 0 do (
					local px = try (bmap.aspect) catch (1.0)
					if px == undefined or px <= 0 do px = 1.0
					pImgAspect = bmap.width * px / (bmap.height as float)
				)

				local tDist = getCamTargetDist cam

				-- Frustum-correct sizing (Maya-style)
				local fit = fitFactors()
				local w = 2.0 * tDist * tan(cam.fov / 2.0)
				local h = w * fit[2]
				w = w * fit[1]

				local rp    = getRP()
				local isNew = (not isValidNode rp)

				if isNew then (
					rp = Plane length:h width:w lengthsegs:1 widthsegs:1 \
					           name:(uniquename (cam.name + "_ImagePlane"))
					rp.material         = Standardmaterial name:(uniquename "Mat_IP")
					rp.parent           = cam
					rp.renderable       = false
					rp.showFrozenInGray = false

					local layName = "ImagePlanes"
					local nLayer  = LayerManager.getLayerFromName layName
					if nLayer == undefined then nLayer = LayerManager.newLayerFromName layName
					nLayer.addNode rp
					nLayer.isFrozen = true

					local md = custAttributes.getOwner this
					md.pRefPlane = nodeTransformMonitor node:rp forwardTransformChangeMsgs:false
				)

				-- Material setup
				if rp.material.diffuseMap == undefined then rp.material.diffuseMap = Bitmaptexture()
				rp.material.diffuseMap.fileName = file
				if first != undefined or (matchPattern file pattern:"*.ifl") do (
					-- at its own number when the scene has that frame, otherwise at the start of the scene
					local a = animationRange.start.frame as integer, b = animationRange.end.frame as integer
					spnStart.value = pStart = if first != undefined and first >= a and first <= b then first else a
					applyStart rp
				)

				if bmap.hasAlpha then (
					rp.material.diffuseMap.monoOutput  = 1
					rp.material.diffuseMap.alphasource = 0
					rp.material.opacityMap = Mix color1:white map1:rp.material.diffuseMap color2:black
				)

				rp.material.selfIllumAmount = 100.0
				showTextureMap rp.material on

				-- Position at the correct frustum depth (new planes only)
				if isNew then (
					rp.transform = cam.transform
					spnOffsetZ.value = pOffsetZ = tDist
					spnOffsetX.value = pOffsetX = 0
					spnOffsetY.value = pOffsetY = 0
					lastD = tDist
					pFitW = fit[1]; pFitH = fit[2]
					applyPosition rp
				)
				else applyFit rp

				btnLoad.text = filenameFromPath file
			)

			-- ------------------------------------------------
			-- EVENT HANDLERS
			-- ------------------------------------------------

			-- Sync all UI controls to the current node state on open
			on params open do (
				local rp = getRP()
				if isValidNode rp then (
					local camNodes = refs.dependentnodes (custAttributes.getOwner this)
					local cam = undefined
					for n in camNodes where (superClassOf n == camera) do cam = n

					if cam != undefined then (
						-- Read back position from local coords to restore spinners correctly
						-- (linked to the lens shift, X and Y aren't the offsets alone: those stay as saved)
						in coordsys parent (
							if not pLinkShift do (
								spnOffsetX.value = pOffsetX = rp.pos.x
								spnOffsetY.value = pOffsetY = rp.pos.y
							)
							spnOffsetZ.value = pOffsetZ = -(rp.pos.z)
						)
						lastD = pOffsetZ

						if rp.material.diffuseMap != undefined then
							btnLoad.text = filenameFromPath rp.material.diffuseMap.fileName
					)

					-- Sync visibility checkbox with the actual node state
					chkVis.checked = not rp.isHidden
				)
			)

			on btnLoad pressed do (
				local camNodes = refs.dependentnodes (custAttributes.getOwner this)
				local cam = undefined
				for n in camNodes where (superClassOf n == camera) do cam = n

				if cam != undefined then updateImagePlane cam
			)

			on btnResetDist pressed do (
				local camNodes = refs.dependentnodes (custAttributes.getOwner this)
				local cam = undefined
				for n in camNodes where (superClassOf n == camera) do cam = n

				local rp = getRP()
				if cam != undefined and isValidNode rp then (
					local tDist = getCamTargetDist cam
					spnOffsetZ.value = pOffsetZ = tDist
					lastD = tDist
					applyPosition rp
				)
			)

			on btnRecalc pressed do (
				local camNodes = refs.dependentnodes (custAttributes.getOwner this)
				local cam = undefined
				for n in camNodes where (superClassOf n == camera) do cam = n

				local rp = getRP()
				if cam != undefined and isValidNode rp then (
					local tDist = spnOffsetZ.value

					local fit = fitFactors()
					local w = 2.0 * tDist * tan(cam.fov / 2.0)
					local h = w * fit[2]
					w = w * fit[1]

					spnScale.value = pScale = 100.0
					rp.scale  = [1.0, 1.0, 1.0]
					if pLinkLens then applySize rp
					else (
						rp.width  = w
						rp.length = h
						pFitW = fit[1]; pFitH = fit[2]
					)
				)
			)

			on ddlFit selected i do (
				pFit = i
				applyFit (getRP())
				redrawViews()
			)

			on spnStart changed val do (
				applyStart (getRP())
				redrawViews()
			)

			-- When distance changes:
			--   Always reposition keeping X/Y offsets (via applyPosition).
			--   If Lock Optical Size is ON:
			--     - Scale the plane so apparent screen size stays constant.
			--     - Scale X/Y offsets by the same ratio so the plane also
			--       stays at the same screen position (closer = smaller offset
			--       in world units, farther = larger offset in world units).
			--   ratio = newDist / oldDist  — the same linear perspective factor.
			--   All scale + position writes are batched inside disableSceneRedraw
			--   so the viewport only redraws once per spinner tick.
			on spnOffsetZ changed val do (
				local rp = getRP()
				if isValidNode rp and lastD != 0 then (
					disableSceneRedraw()
					if pLockOpt then (
						local ratio = val / lastD

						-- Keep apparent screen size constant
						-- (linked to the lens, the size already follows the distance)
						if not pLinkLens do (
							local newScale = spnScale.value * ratio
							spnScale.value = pScale = newScale
							rp.scale = [newScale, newScale, newScale] / 100.0
						)

						-- Keep screen position constant
						spnOffsetX.value = pOffsetX = pOffsetX * ratio
						spnOffsetY.value = pOffsetY = pOffsetY * ratio
					)

					lastD = val
					applyPosition rp
					enableSceneRedraw()
					redrawViews()
				)
			)

			on spnScale changed val do (
				local rp = getRP()
				if isValidNode rp then rp.scale = [val,val,val] / 100.0
			)

			on spnOffsetX changed val do (
				local rp = getRP()
				applyPosition rp
			)

			on spnOffsetY changed val do (
				local rp = getRP()
				applyPosition rp
			)

			on btnResetOffsets pressed do (
				local rp = getRP()
				if isValidNode rp then (
					spnOffsetX.value = pOffsetX = 0
					spnOffsetY.value = pOffsetY = 0
					applyPosition rp
				)
			)

			on btnLens changed state do (
				pLinkLens = state
				applySize (getRP())
				redrawViews()
			)

			on btnShift changed state do (
				local cam = undefined
				for n in (refs.dependentnodes (custAttributes.getOwner this)) where (superClassOf n == camera) do cam = n

				if state and (shiftKind cam) == undefined then (
					btnShift.checked = pLinkShift = false
					messagebox "This camera has no lens shift: it works with Physical and V-Ray cameras."
				)
				else (
					pLinkShift = state
					applyPosition (getRP())
					redrawViews()
				)
			)

			on spnOpacity changed val do (
				local rp = getRP()
				if isValidNode rp and rp.material != undefined then (
					if (isProperty rp.material #opacityMap) and rp.material.opacityMap != undefined then
						rp.material.opacityMap.mixAmount = 100.0 - val
					else
						rp.material.opacity = val
				)
			)

			on chkVis changed state do (
				local rp = getRP()
				if isValidNode rp then rp.isHidden = not state
			)

			-- Export: copies the plane to the active layer as a free,
			-- unfrozen, renderable object. The original stays intact.
			on btnExport pressed do (
				local rp = getRP()
				if not isValidNode rp then (
					messagebox "No active Image Plane found to export."
					return false
				)

				local tm                  = rp.transform
				local exported            = copy rp
				exported.name             = uniquename (rp.name + "_exported")
				exported.parent           = undefined
				if pLinkLens do (
					local w = rp.width, h = rp.length
					exported.baseObject[#width].controller  = Bezier_Float()
					exported.baseObject[#length].controller = Bezier_Float()
					exported.width  = w
					exported.length = h
				)
				if pLinkShift do (  -- a free object: without the link to the camera
					exported.position.controller = Position_XYZ()
					exported.transform = tm
				)
				exported.isFrozen         = false
				exported.showFrozenInGray = false
				exported.renderable       = true

				local activeLayer = LayerManager.current
				activeLayer.addNode exported
				select exported

				messagebox ("\"" + exported.name + "\" exported to layer \"" + activeLayer.name + "\".")
			)
		)
	)

	-- --------------------------------------------------------
	-- 2. ACTIONS (used by the dialog and by the Studio Toolbar)
	--    Each returns a short message for the caller to show.
	-- --------------------------------------------------------
	fn STM_IP_camera = (
		if selection.count == 1 and (superClassOf selection[1]) == camera then selection[1] else undefined
	)

	fn STM_IP_has cam = (
		local hasMod = false
		if cam != undefined do for m in cam.modifiers where m.name == "Image Plane" do hasMod = true
		hasMod
	)

	fn STM_IP_create = (
		local cam = STM_IP_camera()
		if cam == undefined then "Select one camera"
		else if STM_IP_has cam then (
			max modify mode
			"This camera already has an Image Plane"
		)
		else (
			local eMod = EmptyModifier name:"Image Plane"
			addModifier cam eMod
			custAttributes.add eMod STM_IP_attribs
			max modify mode
			modPanel.setCurrentObject eMod
			"Image Plane added: pick the image in the modifier"
		)
	)

	fn STM_IP_delete = (
		local cam = STM_IP_camera()
		if cam == undefined then "Select one camera"
		else if not (STM_IP_has cam) then "This camera has no Image Plane"
		else (
			local rp           = undefined
			local modsToDelete = #()

			for m in cam.modifiers where m.name == "Image Plane" do (
				if (isProperty m #pRefPlane) and (classof m.pRefPlane) == NodeTransformMonitor then
					rp = m.pRefPlane.node
				append modsToDelete m
			)

			for m in modsToDelete do deleteModifier cam m
			if isValidNode rp then delete rp

			local nLayer = LayerManager.getLayerFromName "ImagePlanes"
			if nLayer != undefined then (
				local nodes; nLayer.nodes &nodes
				if nodes.count == 0 then LayerManager.deleteLayerByName "ImagePlanes"
			)
			"Image Plane deleted"
		)
	)

	-- --------------------------------------------------------
	-- 3. MAIN FLOATING DIALOG (when run on its own)
	-- --------------------------------------------------------
	rollout rPipeIP "Image Plane — Studio Toolbar" width:200
	(
		button btnCreate "CREATE IMAGE PLANE" width:180 height:45
		button btnDelete "DELETE IMAGE PLANE" width:180 height:35

		on btnCreate pressed do (
			local msg = STM_IP_create()
			if (findString msg "added") == undefined do messagebox msg
		)
		on btnDelete pressed do (
			local msg = STM_IP_delete()
			if msg != "Image Plane deleted" do messagebox msg
		)
	)

	if STM_IP_NoDialog != true do createDialog rPipeIP
)
