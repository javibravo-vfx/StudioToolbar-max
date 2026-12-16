-- ============================================================
--  STM Magic Tools
--  Version : 01
--  Author  : javibravovfx
--  License : MIT
-- ------------------------------------------------------------
--  DESCRIPTION
--    Rigging helpers: turns Dummies into Points (and back) in place,
--    fits a Point / Dummy box around an object without moving its
--    pivot, and places pivots on the bounding box in one click.
--
--  FEATURES
--    - Dummy <-> Point: only the object changes. The node keeps its
--      name, layer, colour, parent, children, transform controller
--      (keys, constraints, wires), modifiers, custom attributes and
--      every reference other objects have to it. Point size = the
--      dummy's largest side.
--    - Fit Box: pick an object and the selected Point / Dummy box
--      wraps it. Around pivot (transform untouched) or Centered on
--      object (object offset only - transform, keys and children
--      don't move). Padding %, optionally the object's children.
--    - Pivot: 27 bounding-box spots (world or local box, each object
--      or the whole selection), world 0,0,0, align to world, reset,
--      pivot to a picked object.
--
--  The Studio Toolbar opens its own window over these functions
--  (TOOLS > Magic Tools). Run on its own it opens a small dialog.
-- ============================================================

global STM_MT_NoDialog
global STM_MT_pickHelper = undefined
global STM_MT_pickSkip = #()

-- ------------------------------------------------------------
--  helpers
-- ------------------------------------------------------------
fn STM_MT_isDummy o = isValidNode o and classOf o.baseObject == Dummy
fn STM_MT_isPoint o = isValidNode o and classOf o.baseObject == Point
fn STM_MT_isHelper o = (STM_MT_isDummy o) or (STM_MT_isPoint o)

-- #(dummies, points, others) in the selection, for the window's counter
fn STM_MT_counts =
(
	local d = 0, p = 0, x = 0
	for o in selection do
	(
		if STM_MT_isDummy o then d += 1
		else if STM_MT_isPoint o then p += 1
		else x += 1
	)
	#(d, p, x)
)

-- first Point / Dummy of the selection (its name, "" if none)
fn STM_MT_helperName =
(
	local h = for o in selection where STM_MT_isHelper o collect o
	if h.count == 0 then "" else h[1].name
)

fn STM_MT_plural n word = (n as string) + " " + word + (if n == 1 then "" else "s")

-- swaps the object under a node: the node itself is never replaced
fn STM_MT_swapObject n newObj =
(
	local ok = true
	try ( replaceInstances n.baseObject newObj transferCAs:true )
	catch
	(
		-- fallback: make the node an instance of a temporary node's object
		ok = false
		local tmp = undefined
		try
		(
			tmp = if classOf newObj == Point then Point() else Dummy()
			for p in getPropNames newObj do try ( setProperty tmp.baseObject p (getProperty newObj p) ) catch ()
			instanceReplace n tmp
			ok = true
		)
		catch ()
		if isValidNode tmp do delete tmp
	)
	ok
)

-- ------------------------------------------------------------
--  1 · Dummy <-> Point
-- ------------------------------------------------------------
fn STM_MT_convert mode showBox showCross showAxis showCenter =
(
	local toPoint = (mode as string) != "toDummy"
	local nodes = for o in selection where (if toPoint then STM_MT_isDummy o else STM_MT_isPoint o) collect o
	if nodes.count == 0 do
		return (if toPoint then "Select one or more Dummies" else "Select one or more Points")
	local done = 0, failed = 0
	with animate off
	(
		for n in nodes where isValidNode n do
		(
			-- an instance of one already converted is done too
			if (if toPoint then STM_MT_isDummy n else STM_MT_isPoint n) do
			(
				local obj
				if toPoint then
				(
					local bs = n.baseObject.boxsize
					local s = amax #(abs bs.x, abs bs.y, abs bs.z)
					if s <= 0 do s = 10.0
					obj = createInstance Point
					obj.size = s
					obj.box = showBox
					obj.cross = showCross
					obj.axistripod = showAxis
					obj.centermarker = showCenter
				)
				else
				(
					local s = n.baseObject.size
					if s <= 0 do s = 10.0
					obj = createInstance Dummy
					obj.boxsize = [s, s, s]
				)
				if STM_MT_swapObject n obj then done += 1 else failed += 1
			)
		)
	)
	completeRedraw()
	local msg = (STM_MT_plural done (if toPoint then "Dummy" else "Point")) + " → " + (if toPoint then "Point" else "Dummy")
	if failed > 0 do msg += "  ·  " + (failed as string) + " couldn't be converted"
	msg
)

-- ------------------------------------------------------------
--  2 · Fit a Point / Dummy box around objects
-- ------------------------------------------------------------
fn STM_MT_collect o arr kids =
(
	appendIfUnique arr o
	if kids do for c in o.children do STM_MT_collect c arr kids
	arr
)

-- union of the objects' bounding boxes in the space of tm
fn STM_MT_boundsIn objs tm =
(
	local mn = undefined, mx = undefined
	for o in objs where isValidNode o do
	(
		local bb = try ( nodeGetBoundingBox o tm ) catch ( undefined )
		if bb != undefined do
		(
			if mn == undefined then ( mn = copy bb[1]; mx = copy bb[2] )
			else
			(
				mn = [amin mn.x bb[1].x, amin mn.y bb[1].y, amin mn.z bb[1].z]
				mx = [amax mx.x bb[2].x, amax mx.y bb[2].y, amax mx.z bb[2].z]
			)
		)
	)
	if mn == undefined then undefined else #(mn, mx)
)

-- hlp: Point / Dummy · targets: nodes · centered: move only the object offset to the object's center
fn STM_MT_fit hlp targets centered pad kids showBox =
(
	if not STM_MT_isHelper hlp do return "Select a Point or Dummy first"
	local objs = #()
	for t in targets where isValidNode t do STM_MT_collect t objs kids
	objs = for o in objs where o != hlp collect o
	if objs.count == 0 do return "Nothing to fit to"
	local k = 1.0 + (pad / 100.0)
	local half
	with animate off
	(
		if centered then
		(
			-- object-offset rotation / scale, no translation
			local rs = hlp.objectTransform * (inverse hlp.transform)
			rs.row4 = [0, 0, 0]
			local bb = STM_MT_boundsIn objs (rs * hlp.transform)
			if bb == undefined do return "Couldn't read the object's size"
			local c = (bb[1] + bb[2]) / 2.0
			half = (bb[2] - bb[1]) / 2.0
			-- object origin, in pivot space, onto the center (verified, whatever the offset order)
			local want = c * rs
			for i = 1 to 3 do
			(
				local now = (hlp.objectTransform * (inverse hlp.transform)).row4
				local d = want - now
				if (length d) < 1e-5 do exit
				hlp.objectOffsetPos += d
			)
		)
		else
		(
			local bb = STM_MT_boundsIn objs hlp.objectTransform
			if bb == undefined do return "Couldn't read the object's size"
			half = [amax (abs bb[1].x) (abs bb[2].x), amax (abs bb[1].y) (abs bb[2].y), amax (abs bb[1].z) (abs bb[2].z)]
		)
		half *= k
		if STM_MT_isPoint hlp then
		(
			hlp.baseObject.size = 2.0 * (amax #(half.x, half.y, half.z))
			if showBox do hlp.baseObject.box = true
		)
		else
			hlp.baseObject.boxsize = 2.0 * half
	)
	completeRedraw()
	local what = if objs.count == 1 then objs[1].name else (objs.count as string) + " objects"
	hlp.name + " fits " + what + (if centered then "  ·  centered (offset)" else "  ·  around pivot")
)

fn STM_MT_pickFilter o = isValidNode o and o != STM_MT_pickHelper and (findItem STM_MT_pickSkip o) == 0

-- selected Point / Dummy + click an object in the viewport
fn STM_MT_pickFit centered pad kids showBox =
(
	local hs = for o in selection where STM_MT_isHelper o collect o
	if hs.count == 0 do return "Select a Point or Dummy first"
	local hlp = hs[1]
	STM_MT_pickHelper = hlp
	STM_MT_pickSkip = #()
	local tgt = pickObject message:("Pick the object to wrap with " + hlp.name) rubberBand:hlp.pos \
	                       filter:STM_MT_pickFilter select:false
	STM_MT_pickHelper = undefined
	if not isValidNode tgt do return "Cancelled"
	local msg = undefined
	undo "Magic Tools · Fit Box" on ( msg = STM_MT_fit hlp #(tgt) centered pad kids showBox )
	select hlp
	msg
)

-- first Point / Dummy of the selection fits the rest of the selection
fn STM_MT_fitSelection centered pad kids showBox =
(
	local sel = selection as array
	local hs = for o in sel where STM_MT_isHelper o collect o
	if hs.count == 0 do return "Select a Point or Dummy and the objects to fit"
	local hlp = hs[1]
	local rest = for o in sel where o != hlp collect o
	if rest.count == 0 do return "Select the objects to fit too (or use Pick object)"
	STM_MT_fit hlp rest centered pad kids showBox
)

-- ------------------------------------------------------------
--  3 · Pivot
-- ------------------------------------------------------------
fn STM_MT_axis a b i = case i of ( 0: a; 1: (a + b) / 2.0; default: b )
fn STM_MT_spot bb ix iy iz = [STM_MT_axis bb[1].x bb[2].x ix, STM_MT_axis bb[1].y bb[2].y iy, STM_MT_axis bb[1].z bb[2].z iz]

-- ix iy iz: 0 min · 1 center · 2 max · localBox: the object's own axes · whole: one spot for the whole selection
fn STM_MT_pivotSel ix iy iz localBox whole =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects"
	local n = 0
	with animate off
	(
		if whole then
		(
			local tm = if localBox then objs[1].transform else (matrix3 1)
			local bb = STM_MT_boundsIn objs tm
			if bb == undefined do return "Couldn't read the selection's size"
			local p = (STM_MT_spot bb ix iy iz) * tm
			for o in objs do ( try ( o.pivot = p; n += 1 ) catch () )
		)
		else
		(
			for o in objs do
			(
				local tm = if localBox then o.transform else (matrix3 1)
				local bb = STM_MT_boundsIn #(o) tm
				if bb != undefined do try ( o.pivot = (STM_MT_spot bb ix iy iz) * tm; n += 1 ) catch ()
			)
		)
	)
	completeRedraw()
	local nm = #("min", "center", "max")
	"Pivot → " + (if ix == 1 and iy == 1 and iz == 1 then "center"
	              else ("X " + nm[ix+1] + " · Y " + nm[iy+1] + " · Z " + nm[iz+1])) + \
	"  ·  " + (STM_MT_plural n "object")
)

fn STM_MT_pivotOrigin =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects"
	with animate off ( for o in objs do try ( o.pivot = [0, 0, 0] ) catch () )
	completeRedraw()
	"Pivot → world 0,0,0  ·  " + (STM_MT_plural objs.count "object")
)

-- #world: pivot axes to the world · #reset: Reset Pivot (Hierarchy panel)
fn STM_MT_pivotRot mode =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects"
	local w = (mode as string) == "world"
	with animate off ( for o in objs do try ( if w then WorldAlignPivot o else ResetPivot o ) catch () )
	completeRedraw()
	(if w then "Pivot aligned to world" else "Pivot reset") + "  ·  " + (STM_MT_plural objs.count "object")
)

-- pivot onto the pivot of an object picked in the viewport
fn STM_MT_pivotPick =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects"
	STM_MT_pickHelper = undefined
	STM_MT_pickSkip = objs
	local tgt = pickObject message:"Pick the object whose pivot to use" filter:STM_MT_pickFilter select:false
	STM_MT_pickSkip = #()
	if not isValidNode tgt do return "Cancelled"
	local p = tgt.pos
	undo "Magic Tools · Pivot" on ( with animate off ( for o in objs do try ( o.pivot = p ) catch () ) )
	select objs
	completeRedraw()
	"Pivot → " + tgt.name + "  ·  " + (STM_MT_plural objs.count "object")
)

-- ------------------------------------------------------------
--  dialog (only when the script runs on its own)
-- ------------------------------------------------------------
try ( destroyDialog STM_MagicTools_RO ) catch ()

rollout STM_MagicTools_RO "Magic Tools" width:220
(
	group "Dummy / Point"
	(
		button btDP "Dummy → Point" width:96 across:2
		button btPD "Point → Dummy" width:96
		checkbox ckBox "Box" checked:true across:2
		checkbox ckCross "Cross" checked:false
	)
	group "Fit Box"
	(
		radiobuttons rdFit labels:#("Around pivot", "Centered") default:1
		spinner spPad "Padding %" range:[0, 500, 5] type:#float fieldwidth:45
		checkbox ckKids "Include the object's children" checked:true
		button btPick "Pick object…" width:96 across:2
		button btFitSel "Fit selection" width:96
	)
	group "Pivot"
	(
		radiobuttons rdSpace labels:#("World box", "Local box") default:1
		checkbox ckWhole "Whole selection" checked:false
		button btCenter "Center" width:62 across:3
		button btBottom "Bottom" width:62
		button btTop "Top" width:62
		button btCorner "Corner" width:62 across:3 toolTip:"X min · Y min · Z min"
		button btOrigin "0,0,0" width:62
		button btPivPick "Pick…" width:62 toolTip:"Pivot onto a picked object's pivot"
		button btWorld "Align to world" width:96 across:2
		button btReset "Reset pivot" width:96
	)
	label lbInfo "" width:200 height:30

	fn say msg = lbInfo.text = msg as string
	fn piv ix iy iz =
	(
		local m
		undo "Magic Tools · Pivot" on ( m = STM_MT_pivotSel ix iy iz (rdSpace.state == 2) ckWhole.checked )
		say m
	)

	on btDP pressed do ( local m; undo "Magic Tools · Dummy → Point" on ( m = STM_MT_convert #toPoint ckBox.checked ckCross.checked false false ); say m )
	on btPD pressed do ( local m; undo "Magic Tools · Point → Dummy" on ( m = STM_MT_convert #toDummy true false false false ); say m )
	on btPick pressed do say (STM_MT_pickFit (rdFit.state == 2) spPad.value ckKids.checked true)
	on btFitSel pressed do ( local m; undo "Magic Tools · Fit Box" on ( m = STM_MT_fitSelection (rdFit.state == 2) spPad.value ckKids.checked true ); say m )
	on btCenter pressed do piv 1 1 1
	on btBottom pressed do piv 1 1 0
	on btTop pressed do piv 1 1 2
	on btCorner pressed do piv 0 0 0
	on btOrigin pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotOrigin() ); say m )
	on btPivPick pressed do say (STM_MT_pivotPick())
	on btWorld pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotRot #world ); say m )
	on btReset pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotRot #reset ); say m )
)

if STM_MT_NoDialog != true do createDialog STM_MagicTools_RO
