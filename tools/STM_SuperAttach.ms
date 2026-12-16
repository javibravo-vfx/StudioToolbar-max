-- ============================================================
--  STM SuperAttach
--  Version : 02
--  Author  : javibravovfx
--  License : MIT
-- ------------------------------------------------------------
--  DESCRIPTION
--    Attaches all selected objects into one or more meshes,
--    handling materials correctly regardless of count.
--    Based on Quick Attach v1.82 by Morozov Anton, extended
--    with a bucket-by-material strategy: objects are grouped
--    into buckets of up to 1000 unique materials each, and
--    each bucket produces one output mesh. This respects the
--    3ds Max MultiMaterial 1000-slot hard limit without losing
--    or corrupting any material.
--
--  FEATURES
--    - Supports Editable Poly, Editable Mesh, and Splines.
--    - Batch processing (configurable objects per part) with
--      the 3ds Max progress bar; Cancel (or Escape) aborts.
--    - Buckets objects by unique material count so no output
--      mesh ever exceeds 1000 MultiMaterial slots.
--    - If total unique materials <= 1000: produces one mesh.
--    - If total unique materials > 1000: produces N meshes,
--      each with up to 1000 materials, and reports the count.
--    - "Divide by Material" mode: one mesh per unique material.
--    - Output placed in source layer or a new layer (optional).
--    - Live selection counter via callbacks.
--    - Normals utilities: Specify and Reset via Edit Normals.
--    - Full Undo support.
--
--  INSTALLATION
--    Drag-and-drop this file onto the 3ds Max viewport, or
--    run it via MAXScript > Run Script.
--    The floating dialog opens automatically, unless the global
--    STM_SA_NoDialog is true: the Studio Toolbar sets it and uses
--    STM_SA_run / STM_SA_normals from its own SuperAttach window.
--
--  USAGE
--    1. Select the objects you want to attach.
--    2. Choose output type: Editable Poly, Mesh, or Splines.
--    3. Choose attach method: all in one mesh, or divide by Material.
--    4. Adjust "Objects in one part" if memory is limited.
--    5. Optionally check "Create in new layer".
--    6. Click Attach.
--    7. Press Cancel in the progress bar (or Escape) to abort.
--
--  TESTED ON  3ds Max 2022 - 2026
-- ============================================================

try destroyDialog Quick_Attach catch()

-- Remove any previous selection callback registered by this script
callbacks.removeScripts id:#stm_superattach

global STM_SA_NoDialog
global Quick_Attach
STM_SA_seq = 300

-- ------------------------------------------------------------------
-- Group objects into buckets of up to maxSlots unique materials each.
-- Returns array of arrays (buckets).
-- ------------------------------------------------------------------
fn STM_SA_bucketByMaterial arr maxSlots =
(
	local buckets    = #()
	local bucketMats = #()

	for obj in arr do
	(
		local m = obj.material
		local placed = false

		for b = 1 to buckets.count while not placed do
		(
			local alreadyIn = false
			for k = 1 to bucketMats[b].count while not alreadyIn do
				if bucketMats[b][k] == m do alreadyIn = true

			local wouldAdd = if alreadyIn then 0 else 1

			if (bucketMats[b].count + wouldAdd) <= maxSlots do
			(
				append buckets[b] obj
				if not alreadyIn do append bucketMats[b] m
				placed = true
			)
		)

		if not placed do
		(
			append buckets   #(obj)
			append bucketMats #(m)
		)
	)
	buckets
)

-- ------------------------------------------------------------------
-- Move obj to layer by name. Creates the layer if it doesn't exist.
-- ------------------------------------------------------------------
fn STM_SA_moveToLayer obj layerName =
(
	local lyr = LayerManager.getLayerFromName layerName
	if lyr == undefined do lyr = LayerManager.newLayer()
	if lyr != undefined do
	(
		lyr.setName layerName
		lyr.addNode obj
	)
)

-- ------------------------------------------------------------------
-- Attach one bucket of objects into a single mesh.
--   createType: 1 Editable Poly, 2 Editable Mesh, 3 Splines / Shapes
--   incShapes:  attach renderable shapes too (poly / mesh)
--   newLayer:   put the result in a new layer named after it
--   done:       #(attached so far, total, cancelled) — shared by all buckets
-- ------------------------------------------------------------------
fn STM_SA_attachBucket arr seqVal baseName srcLayer createType incShapes newLayer done =
(
	if arr.count == 0 do return undefined

	if arr.count == 1 do
	(
		local solo = arr[1]
		if createType == 1 do convertTo solo Editable_Poly
		if createType == 2 do convertTo solo Editable_Mesh
		solo.name = baseName
		done[1] += 1
		return solo
	)

	local b = undefined
	if createType == 3 then
		b = splineShape()
	else
		b = Editable_Mesh()
	if createType == 1 do convertTo b Editable_Poly
	b.name = baseName

	local count = 0
	for i = 1 to arr.count while not done[3] do
	(
		if not IsValidNode arr[i] do continue

		done[1] += 1
		count += 1
		if count >= seqVal do
		(
			count = 0
			gc()
			if not (progressUpdate (100.0 * done[1] / done[2])) do done[3] = true
			if keyboard.EscPressed do done[3] = true
		)

		if (createType == 3) and (SuperClassOf arr[i] == Shape) do
		(
			convertTo arr[i] SplineShape
			addandweld b arr[i] -1
			continue
		)

		if SuperClassOf arr[i] == GeometryClass then
		(
			case createType of
			(
				1: polyop.attach b arr[i]
				2: meshop.attach b arr[i] attachMat:#IDToMat condenseMat:true deleteSourceNode:true
			)
		)
		else
		(
			if incShapes and (SuperClassOf arr[i] == Shape) and (arr[i].render_renderable) do
			(
				arr[i].render_displayRenderMesh = true
				case createType of
				(
					1: polyop.attach b arr[i]
					2: meshop.attach b arr[i] attachMat:#IDToMat condenseMat:true deleteSourceNode:true
				)
			)
		)
	)

	local mymax = b.max
	local mymin = b.min
	b.pivot = [(mymax.x+mymin.x)/2, (mymax.y+mymin.y)/2, (mymax.z+mymin.z)/2]

	-- Layer placement
	if newLayer then
		STM_SA_moveToLayer b baseName
	else if srcLayer != undefined do
		srcLayer.addNode b

	b
)

-- ------------------------------------------------------------------
-- Main attach. Returns a short message for the caller to show.
--   method: 1 all in one mesh (split by 1000 materials), 2 one per material
-- ------------------------------------------------------------------
fn STM_SA_run createType method incShapes newLayer seqVal =
(
	if selection.count == 0 do return "Select objects first"

	local allObjs  = (selection as array)
	local baseName = allObjs[1].name
	local srcLayer = LayerManager.getLayerFromName allObjs[1].layer.name
	local done = #(0, allObjs.count, false)
	local msg = ""

	clearSelection()
	progressStart "SuperAttach"

	case method of
	(
		1: (
			local buckets = STM_SA_bucketByMaterial allObjs 1000
			local results = #()
			for b = 1 to buckets.count while not done[3] do
			(
				local name = if buckets.count == 1 then baseName \
				             else (baseName + "_part" + b as string)
				local res = STM_SA_attachBucket buckets[b] seqVal name srcLayer createType incShapes newLayer done
				if res != undefined do append results res
			)
			for r in results where isValidNode r do selectMore r
			msg = if results.count == 1 then ("Attached into " + results[1].name) \
			      else (results.count as string + " meshes (over 1000 materials, up to 1000 each)")
		)

		2: (
			local mtlArr    = #()
			local ObjByMats = #()
			for obj in allObjs do
			(
				local i = findItem mtlArr obj.material
				if i == 0 do
				(
					append mtlArr obj.material
					append ObjByMats #(obj)
				)
				if i > 0 do append ObjByMats[i] obj
			)
			for i = 1 to ObjByMats.count while not done[3] do
			(
				local name = if mtlArr[i] != undefined then mtlArr[i].name \
				             else (baseName + "_" + i as string)
				local res = STM_SA_attachBucket ObjByMats[i] seqVal name srcLayer createType incShapes newLayer done
				if res != undefined and isValidNode res do selectMore res
			)
			msg = ObjByMats.count as string + " objects, one per material"
		)
	)

	progressEnd()
	free allObjs
	if done[3] then "Cancelled — " + done[1] as string + " of " + done[2] as string + " attached" else msg
)

-- ------------------------------------------------------------------
-- Normals of the one selected object: #specify or #reset.
-- Converts it to Editable Poly. Returns a short message.
-- ------------------------------------------------------------------
fn STM_SA_normals mode =
(
	if selection.count != 1 then "Select 1 object"
	else
	(
		local b = selection[1]
		if (SuperClassOf b != GeometryClass) then "The selection is not geometry"
		else
		(
			undo "SuperAttach" on
			(
				if (ClassOf b != Editable_Poly) do convertTo b Editable_Poly
				modPanel.addModToSelection (Edit_Normals ()) ui:on
				local normcount = b.edit_normals.EditNormalsMod.GetNumNormals()
				b.edit_normals.EditNormalsMod.SetSelection #{1..normcount}
				if mode == #specify then b.edit_normals.EditNormalsMod.Specify()
				else b.edit_normals.EditNormalsMod.Reset()
				subobjectLevel = 0
				maxOps.CollapseNodeTo b 1 true
			)
			(if mode == #specify then "Normals specified" else "Normals reset") + ": " + b.name
		)
	)
)

-- ------------------------------------------------------------------
-- UI (when run on its own)
-- ------------------------------------------------------------------
rollout Quick_Attach "SuperAttach v2 — Studio Toolbar" width:176 height:500
(
	label        'lbl1'            "Selected objects:"          pos:[8,8]     width:160 height:16                                                     align:#left
	label        'lbl2'            "0"                          pos:[8,24]    width:160 height:16                                                     align:#left
	radiobuttons 'rdo1'            "Create:"    pos:[24,44]     width:104     height:62 labels:#("Editable Poly", "Editable Mesh", "Splines / Shapes") columns:1 align:#left
	radiobuttons 'attach_methods'  "Attach method:" pos:[24,112] width:109    height:46 labels:#("all in one mesh", "divide by Material") columns:1   align:#left
	checkbox     'chk1'            "include renderable shapes"  pos:[8,165]   width:160 height:18 checked:false                                       align:#left
	checkbox     'chk_newlayer'    "Create in new layer"        pos:[8,186]   width:160 height:18 checked:false                                       align:#left
	spinner      'spn1'            ""                           pos:[6,213]   width:62  height:16 enabled:true range:[1,10000,300] type:#integer       align:#left
	label        'lbl11'           "Objects in one part"        pos:[72,213]  width:101 height:17                                                     align:#left
	label        'lbl19'           "(reduce if not enough memory)" pos:[8,230] width:160 height:17                                                    align:#left
	button       'bt_attach'       "Attach"                     pos:[39,256]  width:96  height:29 toolTip:"Combine selected objects"                  align:#left
	label        'lbl9'            "To abort - Cancel in the progress bar or hold Escape. Cannot undo if selected more than objects in one part" pos:[8,292] width:162 height:54 align:#left
	GroupBox     'grp1'            "Normals"                    pos:[10,354]  width:158 height:119                                                    align:#left
	button       'bt_specify'      "Specify"                    pos:[43,376]  width:96  height:19 toolTip:"Edit normals - Specify"                    align:#left
	button       'bt_reset'        "Reset"                      pos:[43,410]  width:96  height:19 toolTip:"Reset normals"                             align:#left
	label        'lbl10'           "Object to be converted to Editable Poly" pos:[17,435] width:128 height:32                                         align:#left

	on Quick_Attach open do
	(
		spn1.value = STM_SA_seq
		callbacks.addScript #selectionSetChanged \
			"if (Quick_Attach != undefined) do try (Quick_Attach.lbl2.caption = (getCurrentSelection()).count as string) catch ()" \
			id:#stm_superattach
		lbl2.caption = (getCurrentSelection()).count as string
	)

	on Quick_Attach close do callbacks.removeScripts id:#stm_superattach

	on bt_attach pressed do
	(
		local msg
		undo "SuperAttach" on ( msg = STM_SA_run rdo1.state attach_methods.state chk1.checked chk_newlayer.checked spn1.value )
		lbl2.caption = (getCurrentSelection()).count as string
		messagebox msg title:"SuperAttach"
	)

	on bt_specify pressed do
	(
		local msg = STM_SA_normals #specify
		if (findString msg ":") == undefined do messagebox msg title:"SuperAttach"
	)

	on bt_reset pressed do
	(
		local msg = STM_SA_normals #reset
		if (findString msg ":") == undefined do messagebox msg title:"SuperAttach"
	)

	on rdo1 changed stat do
	(
		if rdo1.state == 3 then ( attach_methods.enabled = false; chk1.enabled = false )
		else ( attach_methods.enabled = true; chk1.enabled = true )
	)
)

if STM_SA_NoDialog != true do
(
	createDialog Quick_Attach
	Quick_Attach.lbl2.caption = (getCurrentSelection()).count as string
)
