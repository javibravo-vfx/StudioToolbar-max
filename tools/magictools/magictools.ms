-- ============================================================
--  STM Magic Tools
--  Version : 06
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
--      every reference other objects have to it. The box keeps its
--      sides: a Point gets them through its object scale.
--    - Fit Box: pick an object and the selected Point / Dummy box
--      wraps it. Around pivot (transform untouched) or Centered on
--      object (object offset only - transform, keys and children
--      don't move). Padding %, optionally the object's children.
--      Points stretch through their object scale, like a Dummy box.
--    - Pivot: 27 bounding-box spots (world or local box, each object
--      or the whole selection), world 0,0,0, align to world, reset,
--      pivot to a picked object.
--    - Match Transform (Maya): position / rotation / scale of a picked
--      object, once or keyed on every frame of a range.
--    - Match Size (Houdini): scales and moves the selection into a
--      picked object's box (uniform / stretch / move only).
--    - Bake to World (Maya Bake Simulation): keys the world motion on
--      every frame, removes constraints / links, unwraps Euler flips.
--    - Helper at selection (Houdini Extract Centroid): Point / Dummy
--      at the center of selected vertices / edges / faces or objects,
--      oriented to the world, the object or the normal.
--    - Freeze Transform / back to frozen pose (Maya Freeze).
--    - Realign track: moves the null of a new matchmove so its camera
--      lands on the old one at a frame (scale optional).
--    - Drop to surface: sits objects on the ground, slope / spin / size.
--    - Camera cull: finds, selects or hides what a camera never sees.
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
--  helper boxes
--  A Point's box is a cube half its `size` wide (size 20 = 10x10x10), and its object scale (Affect Object Only) stretches the box
--  without scaling the transform, so Points fit any box like Dummies do.
-- ------------------------------------------------------------
-- rotation of the object offset (no scale, no translation)
fn STM_MT_offsetRot n = (n.objectTransform * (inverse n.transform)).rotationpart as matrix3

-- sides of the drawn box, in box space: Dummy boxsize / Point size, times the object scale
fn STM_MT_boxDims n =
(
	local o = n.baseObject
	local b = if classOf o == Point then [o.size / 2.0, o.size / 2.0, o.size / 2.0] else o.boxsize
	b * n.objectOffsetScale
)

-- box V wide (full sides): Dummy through boxsize, Point through size + object scale (Affect Object Only)
fn STM_MT_setBoxDims n V =
(
	V = [amax (abs V.x) 1e-3, amax (abs V.y) 1e-3, amax (abs V.z) 1e-3]
	local o = n.baseObject
	if classOf o == Point then
	(
		local sz = amax #(V.x, V.y, V.z)
		o.size = 2.0 * sz                    -- the box is half the size
		n.objectOffsetScale = V / sz
	)
	else
	(
		local os = n.objectOffsetScale
		o.boxsize = [V.x / (amax (abs os.x) 1e-6), V.y / (amax (abs os.y) 1e-6), V.z / (amax (abs os.z) 1e-6)]
	)
)

-- box center onto C (box space) by moving only the object offset
fn STM_MT_moveBoxCenter n C = n.objectOffsetPos = C * (STM_MT_offsetRot n)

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
				-- the box as it looks now (object offset scale / position stay on the node)
				local V = STM_MT_boxDims n
				local obj
				if toPoint then
				(
					obj = createInstance Point
					obj.size = 2.0 * (amax #(V.x, V.y, V.z))
					obj.box = showBox
					obj.cross = showCross
					obj.axistripod = showAxis
					obj.centermarker = showCenter
				)
				else
				(
					obj = createInstance Dummy
					obj.boxsize = V
				)
				if STM_MT_swapObject n obj then
				(
					-- a Dummy keeps its sides in boxsize: no object scale needed
					if not toPoint do n.objectOffsetScale = [1, 1, 1]
					STM_MT_setBoxDims n V
					done += 1
				)
				else failed += 1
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

-- hlp: Point / Dummy · targets: nodes · centered: the box goes to the object's center (object offset only)
-- movePivot (centered): the pivot goes to the center too, the box sits on it
fn STM_MT_fit hlp targets centered pad kids showBox movePivot =
(
	if not STM_MT_isHelper hlp do return "Select a Point or Dummy first"
	local objs = #()
	for t in targets where isValidNode t do STM_MT_collect t objs kids
	objs = for o in objs where o != hlp collect o
	if objs.count == 0 do return "Nothing to fit to"
	local k = 1.0 + (pad / 100.0)
	local ro = STM_MT_offsetRot hlp
	local S = ro * hlp.transform
	local tb = STM_MT_boundsIn objs S
	if tb == undefined do return "Couldn't read the object's size"
	local C, half
	if centered then
	(
		C = (tb[1] + tb[2]) / 2.0
		half = (tb[2] - tb[1]) / 2.0
	)
	else
	(
		C = [0, 0, 0]                       -- the pivot
		half = [amax (abs tb[1].x) (abs tb[2].x), amax (abs tb[1].y) (abs tb[2].y), amax (abs tb[1].z) (abs tb[2].z)]
	)
	half *= k
	local pivMoved = false
	with animate off
	(
		if STM_MT_isPoint hlp and showBox do hlp.baseObject.box = true
		STM_MT_setBoxDims hlp (2.0 * half)
		STM_MT_moveBoxCenter hlp C
		if centered and movePivot do
		(
			hlp.pivot = C * S                -- Affect Pivot Only: the box and the children stay
			hlp.objectOffsetPos = [0, 0, 0]
			pivMoved = true
		)
	)
	completeRedraw()
	local what = if objs.count == 1 then objs[1].name else (objs.count as string) + " objects"
	hlp.name + " fits " + what + (if not centered then "  ·  around pivot" else if pivMoved then "  ·  pivot moved to the center" else "  ·  centered (object offset)")
)

fn STM_MT_pickFilter o = isValidNode o and o != STM_MT_pickHelper and (findItem STM_MT_pickSkip o) == 0

-- selected Point / Dummy + click an object in the viewport
fn STM_MT_pickFit centered pad kids showBox movePivot =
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
	undo "Magic Tools · Fit Box" on ( msg = STM_MT_fit hlp #(tgt) centered pad kids showBox movePivot )
	select hlp
	msg
)

fn STM_MT_helperFilter o = (STM_MT_isHelper o) and (findItem STM_MT_pickSkip o) == 0

-- the selection is what to wrap: click the Point / Dummy that wraps it
fn STM_MT_pickHelperFit centered pad kids showBox movePivot =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects to wrap first"
	STM_MT_pickSkip = objs
	local hlp = pickObject message:"Pick the Point or Dummy that wraps the selection" filter:STM_MT_helperFilter select:false
	STM_MT_pickSkip = #()
	if not isValidNode hlp do return "Cancelled"
	local msg = undefined
	undo "Magic Tools · Fit Box" on ( msg = STM_MT_fit hlp objs centered pad kids showBox movePivot )
	msg
)

-- first Point / Dummy of the selection fits the rest of the selection
fn STM_MT_fitSelection centered pad kids showBox movePivot =
(
	local sel = selection as array
	local hs = for o in sel where STM_MT_isHelper o collect o
	if hs.count == 0 do return "Select a Point or Dummy and the objects to fit"
	local hlp = hs[1]
	local rest = for o in sel where o != hlp collect o
	if rest.count == 0 do return "Select the objects to fit too (or use Pick object)"
	STM_MT_fit hlp rest centered pad kids showBox movePivot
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
--  shared: frames, hierarchy order, compose
-- ------------------------------------------------------------
fn STM_MT_frames startF endF stepF =
(
	if stepF < 1 do stepF = 1
	if endF < startF do ( local tmp = startF; startF = endF; endF = tmp )
	local fr = #()
	local t = startF
	while t <= endF do ( append fr t; t += stepF )
	if fr[fr.count] != endF do append fr endF
	fr
)

fn STM_MT_depth o = ( local d = 0; local p = o.parent; while p != undefined do ( d += 1; p = p.parent ); d )
fn STM_MT_cmpDepth a b = a[1] - b[1]
-- parents before children
fn STM_MT_byDepth objs =
(
	local pr = for o in objs collect #(STM_MT_depth o, o)
	qsort pr STM_MT_cmpDepth
	for x in pr collect x[2]
)
-- objects whose parent chain holds no other object of the list
fn STM_MT_hasAncestorIn o objs =
(
	local p = o.parent, inside = false
	while p != undefined and not inside do ( if (findItem objs p) > 0 do inside = true; p = p.parent )
	inside
)
fn STM_MT_topLevel objs = for o in objs where not (STM_MT_hasAncestorIn o objs) collect o

fn STM_MT_composeTM src dst doP doR doS =
(
	local sc = if doS then src.scalepart else dst.scalepart
	local ro = if doR then src.rotationpart else dst.rotationpart
	local po = if doP then src.translationpart else dst.translationpart
	(scaleMatrix sc) * (ro as matrix3) * (transMatrix po)
)

fn STM_MT_pickOther msg objs =
(
	STM_MT_pickHelper = undefined
	STM_MT_pickSkip = objs
	local tgt = pickObject message:msg filter:STM_MT_pickFilter select:false
	STM_MT_pickSkip = #()
	tgt
)

-- ------------------------------------------------------------
--  4 · Match Transform / Match Size
-- ------------------------------------------------------------
fn STM_MT_matchTransform doP doR doS everyFrame useScene startF endF stepF =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects to move"
	if not (doP or doR or doS) do return "Turn on Position, Rotation or Scale"
	local tgt = STM_MT_pickOther "Pick the object to match" objs
	if not isValidNode tgt do return "Cancelled"
	objs = STM_MT_byDepth objs
	if useScene do ( startF = animationRange.start.frame as integer; endF = animationRange.end.frame as integer )
	undo "Magic Tools · Match Transform" on
	(
		if everyFrame then
		(
			local fr = STM_MT_frames startF endF stepF
			local ttm = for t in fr collect (at time t tgt.transform)
			local otm = for o in objs collect (for t in fr collect (at time t o.transform))
			with animate on
			(
				for i = 1 to objs.count do
					for k = 1 to fr.count do
						at time fr[k] ( objs[i].transform = STM_MT_composeTM ttm[k] otm[i][k] doP doR doS )
			)
		)
		else
		(
			local otm = for o in objs collect o.transform
			for i = 1 to objs.count do objs[i].transform = STM_MT_composeTM tgt.transform otm[i] doP doR doS
		)
	)
	select objs
	completeRedraw()
	local parts = #()
	if doP do append parts "position"
	if doR do append parts "rotation"
	if doS do append parts "scale"
	local txt = ""
	for i = 1 to parts.count do txt += (if i > 1 then " + " else "") + parts[i]
	(STM_MT_plural objs.count "object") + " → " + tgt.name + "  ·  " + txt + (if everyFrame then "  ·  keyed" else "")
)

-- scaleMode 1 uniform (fits inside) · 2 stretch (world axes) · 3 move only · alignMode 1 center · 2 sit on the bottom
fn STM_MT_matchSize scaleMode alignMode =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects to resize"
	local tgt = STM_MT_pickOther "Pick the object whose size to match" objs
	if not isValidNode tgt do return "Cancelled"
	local tb = STM_MT_boundsIn (STM_MT_collect tgt #() true) (matrix3 1)
	if tb == undefined do return "Couldn't read the target's size"
	local szT = tb[2] - tb[1]
	local cT0 = (tb[1] + tb[2]) / 2.0
	local n = 0
	undo "Magic Tools · Match Size" on
	(
		with animate off
		(
			for o in (STM_MT_topLevel objs) do
			(
				local ob = STM_MT_boundsIn (STM_MT_collect o #() true) (matrix3 1)
				if ob != undefined do
				(
					local szO = ob[2] - ob[1]
					local f = [1, 1, 1]
					if scaleMode != 3 do
					(
						local r = for a = 1 to 3 collect (if szO[a] > 1e-4 then szT[a] / szO[a] else undefined)
						local valid = for x in r where x != undefined collect x
						if scaleMode == 1 then
						(
							local u = if valid.count > 0 then amin valid else 1.0
							f = [u, u, u]
						)
						else f = [(if r[1] != undefined then r[1] else 1.0), (if r[2] != undefined then r[2] else 1.0), (if r[3] != undefined then r[3] else 1.0)]
					)
					local cO = (ob[1] + ob[2]) / 2.0
					local cT = copy cT0
					if alignMode == 2 do cT.z = tb[1].z + (szO.z * f.z) / 2.0
					o.transform = o.transform * (transMatrix (-cO)) * (scaleMatrix f) * (transMatrix cT)
					n += 1
				)
			)
		)
	)
	select objs
	completeRedraw()
	(STM_MT_plural n "object") + " → size of " + tgt.name
)

-- ------------------------------------------------------------
--  5 · Bake to World
-- ------------------------------------------------------------
-- Euler keys without 360° jumps
fn STM_MT_unwrapEuler o fr =
(
	local rc = o.rotation.controller
	if classOf rc != Euler_XYZ do return false
	local ang = for t in fr collect (at time t #(rc.x_rotation, rc.y_rotation, rc.z_rotation))
	local changed = false
	for k = 2 to ang.count do
		for a = 1 to 3 do
		(
			local v = ang[k][a]
			while v - ang[k-1][a] > 180 do v -= 360
			while v - ang[k-1][a] < -180 do v += 360
			if v != ang[k][a] do ( ang[k][a] = v; changed = true )
		)
	if changed do with animate on
	(
		for k = 1 to fr.count do at time fr[k] ( rc.x_rotation = ang[k][1]; rc.y_rotation = ang[k][2]; rc.z_rotation = ang[k][3] )
	)
	true
)

fn STM_MT_bake useScene startF endF stepF unlink =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects to bake"
	if useScene do ( startF = animationRange.start.frame as integer; endF = animationRange.end.frame as integer )
	local fr = STM_MT_frames startF endF stepF
	objs = STM_MT_byDepth objs
	-- every world transform first, before anything changes
	local all = for o in objs collect (for t in fr collect (at time t o.transform))
	undo "Magic Tools · Bake to World" on
	(
		for i = 1 to objs.count do
		(
			local o = objs[i]
			with animate off
			(
				if unlink do o.parent = undefined
				o.controller = prs()
			)
			with animate on ( for k = 1 to fr.count do at time fr[k] ( o.transform = all[i][k] ) )
			STM_MT_unwrapEuler o fr
		)
	)
	completeRedraw()
	(STM_MT_plural objs.count "object") + " baked  ·  " + (fr.count as string) + " keys (" + (fr[1] as string) + "–" + \
	(fr[fr.count] as string) + ")" + (if unlink then "  ·  unlinked to world" else "  ·  parent kept")
)

-- ------------------------------------------------------------
--  6 · Helper at selection · Freeze
-- ------------------------------------------------------------
fn STM_MT_norm v = ( local l = length v; if l < 1e-9 then [0, 0, 1] else v / l )

fn STM_MT_frameFromNormal n p =
(
	local z = STM_MT_norm n
	local up = if abs (dot z [0, 0, 1]) > 0.99 then [0, 1, 0] else [0, 0, 1]
	local x = STM_MT_norm (cross up z)
	local y = cross z x
	matrix3 x y z p
)

-- sub-object selection of an Editable Poly / Mesh: #(world points, summed normal) or undefined
fn STM_MT_subSelection o =
(
	local lvl = subObjectLevel
	if lvl == undefined or lvl == 0 do return undefined
	local b = o.baseObject
	local verts = #{}, nrm = [0, 0, 0], pts = #()
	if classOf b == Editable_Poly then
	(
		if lvl == 1 then verts = polyop.getVertSelection o
		else if lvl < 4 then verts = polyop.getVertsUsingEdge o (polyop.getEdgeSelection o)
		else
		(
			local fs = polyop.getFaceSelection o
			verts = polyop.getVertsUsingFace o fs
			for f in fs do nrm += polyop.getFaceNormal o f
		)
		if verts.numberSet == 0 do return undefined
		pts = for v in verts collect polyop.getVert o v
		if lvl < 4 do for f in (polyop.getFacesUsingVert o verts) do nrm += polyop.getFaceNormal o f
	)
	else if classOf b == Editable_Mesh then
	(
		if lvl == 1 then verts = getVertSelection o
		else if lvl == 2 then verts = meshop.getVertsUsingEdge o (getEdgeSelection o)
		else
		(
			local fs = getFaceSelection o
			verts = meshop.getVertsUsingFace o fs
			for f in fs do nrm += getFaceNormal o f
		)
		if verts.numberSet == 0 do return undefined
		pts = for v in verts collect getVert o v
		if lvl < 3 do for f in (meshop.getFacesUsingVert o verts) do nrm += getFaceNormal o f
	)
	else return undefined
	#(pts, nrm)
)

-- kind 1 Point · 2 Dummy · orient 1 world · 2 object · 3 normal
-- linkMode 1 no link · 2 helper linked to the object · 3 the selected objects linked to the helper
fn STM_MT_helperAt kind orient sz linkMode =
(
	local sel = selection as array
	if sel.count == 0 do return "Select objects, or vertices / edges / faces"
	local src = sel[1]
	local sub = if sel.count == 1 then (try (STM_MT_subSelection src) catch (undefined)) else undefined
	local center = [0, 0, 0], nrm = undefined, what = ""
	if sub != undefined then
	(
		for p in sub[1] do center += p
		center /= sub[1].count
		nrm = sub[2]
		what = (sub[1].count as string) + (if sub[1].count == 1 then " vertex" else " vertices") + " of " + src.name
	)
	else
	(
		local bb = STM_MT_boundsIn sel (matrix3 1)
		if bb == undefined do return "Couldn't read the selection's size"
		center = (bb[1] + bb[2]) / 2.0
		what = if sel.count == 1 then src.name else (sel.count as string) + " objects"
	)
	local tm = transMatrix center
	if orient == 2 then ( tm = src.transform.rotationpart as matrix3; tm.row4 = center )
	else if orient == 3 then
	(
		local n = if nrm != undefined and (length nrm) > 1e-6 then nrm else src.transform.row3
		tm = STM_MT_frameFromNormal n center
	)
	local h
	undo "Magic Tools · Helper at selection" on
	(
		h = if kind == 2 then Dummy boxsize:[sz, sz, sz] else Point size:sz box:true cross:true axistripod:false centermarker:false
		h.name = uniqueName ((if kind == 2 then "DM_" else "PT_") + src.name + "_")
		h.transform = tm
		if linkMode == 2 do h.parent = src
		if linkMode == 3 do for o in sel where isValidNode o do o.parent = h
	)
	completeRedraw()
	local tail = ""
	if linkMode == 2 do tail = "  ·  linked to " + src.name
	if linkMode == 3 do tail = "  ·  " + (if sel.count == 1 then src.name else (sel.count as string) + " objects") + " linked to it"
	h.name + " at " + what + tail
)

fn STM_MT_isAnim o = try ( o.position.isAnimated or o.rotation.isAnimated ) catch ( false )

-- Freeze Transform: position / rotation lists whose second (active) entry starts at zero
fn STM_MT_freeze =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects to freeze"
	local done = 0, skipped = 0
	for o in (STM_MT_byDepth objs) do
	(
		if STM_MT_isAnim o then skipped += 1
		else with animate off
		(
			local tm = o.transform
			o.position.controller = Bezier_Position()
			o.rotation.controller = Euler_XYZ()
			o.transform = tm
			o.rotation.controller = Rotation_List()
			o.rotation.controller.available.controller = Euler_XYZ()
			o.rotation.controller.setName 1 "Frozen Rotation"
			o.rotation.controller.setName 2 "Zero Euler XYZ"
			o.rotation.controller.setActive 2
			o.position.controller = Position_List()
			o.position.controller.available.controller = Position_XYZ()
			o.position.controller.setName 1 "Frozen Position"
			o.position.controller.setName 2 "Zero Pos XYZ"
			o.position.controller.setActive 2
			done += 1
		)
	)
	completeRedraw()
	local msg = (STM_MT_plural done "object") + " frozen"
	if skipped > 0 do msg += "  ·  " + (skipped as string) + " animated, skipped"
	msg
)

-- active entry of the frozen lists back to zero = back to the frozen pose (keys it with Auto Key on)
fn STM_MT_toZero =
(
	local objs = selection as array
	if objs.count == 0 do return "Select the objects"
	local n = 0
	for o in objs do
	(
		local hit = false
		local pc = o.position.controller
		if classOf pc == Position_List and pc.count >= 2 do
		(
			local c = pc[pc.active].controller
			try ( c.x_position = 0; c.y_position = 0; c.z_position = 0; hit = true ) catch ( try ( c.value = [0, 0, 0]; hit = true ) catch () )
		)
		local rc = o.rotation.controller
		if classOf rc == Rotation_List and rc.count >= 2 do
		(
			local c = rc[rc.active].controller
			try ( c.x_rotation = 0; c.y_rotation = 0; c.z_rotation = 0; hit = true ) catch ( try ( c.value = quat 0 0 0 1; hit = true ) catch () )
		)
		if hit do n += 1
	)
	completeRedraw()
	if n == 0 then "Nothing frozen in the selection (Freeze first)" else (STM_MT_plural n "object") + " back to the frozen pose"
)

-- ------------------------------------------------------------
--  7 · Realign track
-- ------------------------------------------------------------
fn STM_MT_rigid tm = matrix3 (normalize tm.row1) (normalize tm.row2) (normalize tm.row3) tm.row4
fn STM_MT_isCamera o = isValidNode o and superClassOf o == camera
fn STM_MT_topNode o = ( while o.parent != undefined do o = o.parent; o )

-- handle of the first camera of the selection (0: none); the window keeps handles, not names
fn STM_MT_selCamera =
(
	local cams = for o in selection where STM_MT_isCamera o collect o
	if cams.count == 0 then 0 else cams[1].inode.handle
)
fn STM_MT_nodeOf h = ( local n = maxOps.getNodeByHandle h; if isValidNode n then n else undefined )
fn STM_MT_nameOf h = ( local n = STM_MT_nodeOf h; if n == undefined then "" else n.name )

-- length of the path the camera travels, in 10 steps (so the jitter of a track doesn't add up)
fn STM_MT_travel cam frA frB =
(
	local len = 0.0, prev = undefined
	for i = 0 to 10 do
	(
		local t = frA + (frB - frA) * i / 10.0
		local p = at time t cam.transform.row4
		if prev != undefined do len += distance p prev
		prev = p
	)
	len
)

fn STM_MT_angleBetween tmA tmB =
(
	local ca = (dot tmA.row1 tmB.row1 + dot tmA.row2 tmB.row2 + dot tmA.row3 tmB.row3 - 1.0) / 2.0
	acos (amin 1.0 (amax -1.0 ca))
)

-- moves the null of the new track so its camera lands on the old one at the frame fr
fn STM_MT_realign hOld hNew fr scaleIt frA frB =
(
	local camA = STM_MT_nodeOf hOld, camB = STM_MT_nodeOf hNew
	if camA == undefined or camB == undefined do return "Select and set both cameras first"
	if camA == camB do return "Select two different cameras"
	local tgt = try ( camB.target ) catch ( undefined )
	if isValidNode tgt do return "Couldn't realign: the new camera has a target (Bake Camera first)"
	local root = STM_MT_topNode camB
	if root == STM_MT_topNode camA do return "Couldn't realign: both cameras hang from the same null"
	if root != camB and STM_MT_isAnim root do return "Couldn't realign: " + root.name + " has keys, it has to be still"
	local sc = 1.0
	if scaleIt do
	(
		local lenA = STM_MT_travel camA frA frB, lenB = STM_MT_travel camB frA frB
		if lenA < 1e-4 or lenB < 1e-4 do return "Couldn't match the scale: a camera doesn't travel in this range"
		sc = lenA / lenB
	)
	with animate off
	(
		if root == camB do
		(
			root = Point size:20 box:true cross:true
			root.name = uniqueName (camB.name + "_align_")
			root.transform = matrix3 1
			camB.parent = root
		)
		local tmA = STM_MT_rigid (at time fr camA.transform)
		local tmB = STM_MT_rigid (at time fr camB.transform)
		root.transform = root.transform * (inverse tmB) * (scaleMatrix [sc, sc, sc]) * tmA
	)
	-- how far apart they are at the ends of the range
	local worst = 0.0, worstAng = 0.0
	for t in #(frA, fr, frB) do
	(
		local a = STM_MT_rigid (at time t camA.transform), b = STM_MT_rigid (at time t camB.transform)
		worst = amax worst (distance a.row4 b.row4)
		worstAng = amax worstAng (STM_MT_angleBetween a b)
	)
	completeRedraw()
	root.name + " moved  ·  cameras match at " + (fr as string) + "  ·  largest difference in the range " + \
	(units.formatValue worst) + ", " + (formattedPrint worstAng format:".2f") + "°" + \
	(if scaleIt then "  ·  scale ×" + (formattedPrint sc format:".4g") else "")
)

-- ------------------------------------------------------------
--  8 · Drop to surface
-- ------------------------------------------------------------
global STM_MT_ground = #()
fn STM_MT_validGround = for g in STM_MT_ground where isValidNode g collect g
fn STM_MT_setGround =
(
	STM_MT_ground = for o in selection where superClassOf o == GeometryClass collect o
	STM_MT_ground.count
)
fn STM_MT_groundName =
(
	local g = STM_MT_validGround()
	case g.count of ( 0: ""; 1: g[1].name; default: g[1].name + " + " + ((g.count - 1) as string) )
)

-- highest hit under the point p: a ray (pos, dir = normal) or undefined
fn STM_MT_groundHit p grounds =
(
	local best = undefined
	for g in grounds do
	(
		local r = intersectRay g (ray p [0, 0, -1])
		if r != undefined and (best == undefined or r.pos.z > best.pos.z) do best = r
	)
	best
)

-- turns a (unit) into b (unit) through the shortest way
fn STM_MT_turn a b =
(
	local axis = cross a b
	if (length axis) < 1e-6 do return (matrix3 1)
	local ang = acos (amin 1.0 (amax -1.0 (dot a b)))
	local r = (angleaxis ang (normalize axis)) as matrix3
	r.row4 = [0, 0, 0]
	local r2 = inverse r
	if (distance (a * r) b) <= (distance (a * r2) b) then r else r2
)

-- fromTop: the highest surface · else the one under each object · restLow: lowest point (else the pivot)
-- follow 0-100 the slope · spin ± degrees · vary ± % of size · sink: units into the ground
fn STM_MT_drop fromTop restLow follow spin vary sink =
(
	local grounds = STM_MT_validGround()
	if grounds.count == 0 do return "Select the ground and press Set ground"
	local objs = for o in (STM_MT_topLevel (selection as array)) where (findItem grounds o) == 0 collect o
	if objs.count == 0 do return "Select the objects to drop"
	local topZ = -1e30
	for g in grounds do topZ = amax topZ g.max.z
	local done = 0, missed = 0
	with animate off
	(
		for o in objs do
		(
			local p = o.transform.row4
			local bb = STM_MT_boundsIn (STM_MT_collect o #() true) (matrix3 1)
			local high = if bb == undefined then p.z else amax p.z bb[2].z
			local hit = STM_MT_groundHit [p.x, p.y, (if fromTop then topZ else high) + 1.0] grounds
			if hit == undefined then missed += 1
			else
			(
				local tm = o.transform
				tm.row4 = [0, 0, 0]
				local axis = [0, 0, 1]
				if follow > 0 do
				(
					local nrm = normalize hit.dir
					if nrm.z < 0 do nrm = -nrm
					local k = follow / 100.0
					axis = normalize ([0, 0, 1] * (1.0 - k) + nrm * k)
					tm = tm * (STM_MT_turn (normalize tm.row3) axis)
				)
				if spin > 0 do tm = tm * ((angleaxis (random (-1.0 * spin) (1.0 * spin)) axis) as matrix3)
				if vary > 0 do
				(
					local k = 1.0 + (random (-1.0 * vary) (1.0 * vary)) / 100.0
					tm = (scaleMatrix [k, k, k]) * tm
				)
				tm.row4 = p
				if follow > 0 or spin > 0 or vary > 0 do o.transform = tm
				local low = p.z
				if restLow do
				(
					local b2 = STM_MT_boundsIn (STM_MT_collect o #() true) (matrix3 1)
					if b2 != undefined do low = b2[1].z
				)
				in coordsys world move o [0, 0, hit.pos.z - low - sink]
				done += 1
			)
		)
	)
	completeRedraw()
	local msg = (STM_MT_plural done "object") + " on the ground"
	if missed > 0 do msg += "  ·  " + (missed as string) + " with no ground below, not moved"
	msg
)

-- ------------------------------------------------------------
--  9 · Camera cull
-- ------------------------------------------------------------
global STM_MT_outside = #()

-- tangent of half the horizontal FOV at the current time
fn STM_MT_halfTan cam aspect =
(
	local spec = try ( cam.specify_fov ) catch ( false )
	local zf = try ( cam.zoom_factor ) catch ( 1.0 )
	if zf == undefined or zf <= 0 do zf = 1.0
	if (isProperty cam #film_width_mm) and spec != true do return (cam.film_width_mm / (2.0 * cam.focal_length_mm * zf))
	if (isProperty cam #film_width) and (isProperty cam #focal_length) and spec != true do return (cam.film_width / (2.0 * cam.focal_length * zf))
	local t = tan (cam.fov / 2.0)
	local ft = try ( cam.fovType ) catch ( 1 )
	case ft of ( 2: t * aspect; 3: t * aspect / (sqrt (1.0 + aspect * aspect)); default: t )
)

fn STM_MT_box8 bb =
(
	local a = bb[1], b = bb[2]
	#(a, [b.x, a.y, a.z], [a.x, b.y, a.z], [b.x, b.y, a.z], [a.x, a.y, b.z], [b.x, a.y, b.z], [a.x, b.y, b.z], b)
)

-- lens shift in film widths, as [across, up]; its side doesn't matter here: the frame is opened to both
fn STM_MT_shift cam =
(
	local g = [0, 0]
	try
	(
		if isProperty cam #film_width_mm then g = [cam.horizontal_shift, cam.vertical_shift] / 100.0
		else if isProperty cam #film_width do g = [cam.horizontal_offset, cam.vertical_offset]
	)
	catch ( g = [0, 0] )
	[abs g.x, abs g.y]
)

-- true when the 8 points (camera space) are all on the outer side of one plane of the frustum
fn STM_MT_isOutside pts tx ty =
(
	local l = true, r = true, u = true, d = true, back = true
	for p in pts do
	(
		local w = -p.z
		if w > 0 do back = false
		if p.x > -w * tx do l = false
		if p.x < w * tx do r = false
		if p.y < w * ty do u = false
		if p.y > -w * ty do d = false
	)
	l or r or u or d or back
)

-- geometry the camera never sees in the range, into STM_MT_outside; returns the message
fn STM_MT_cullFind hCam useScene startF endF stepF margin =
(
	STM_MT_outside = #()
	local cam = STM_MT_nodeOf hCam
	if cam == undefined do return "Select a camera and set it first"
	if useScene do ( startF = animationRange.start.frame as integer; endF = animationRange.end.frame as integer )
	local fr = STM_MT_frames startF endF stepF
	local aspect = renderWidth * renderPixelAspect / (renderHeight as float)
	local k = 1.0 + margin / 100.0
	local left = for o in geometry where not o.isHiddenInVpt and classOf o != TargetObject collect o
	local total = left.count
	-- each object's own box (its shape at the current frame); its transform moves it in time
	local boxes = for o in left collect (STM_MT_box8 (nodeGetBoundingBox o o.transform))
	for t in fr while left.count > 0 do
	(
		local inv = inverse (STM_MT_rigid (at time t cam.transform))
		local tx = (at time t (STM_MT_halfTan cam aspect))
		local sh = at time t (STM_MT_shift cam)
		local ty = (tx / aspect + 2.0 * sh.y * tx) * k
		tx = tx * (1.0 + 2.0 * sh.x) * k
		for i = left.count to 1 by -1 do
		(
			local tm = (at time t left[i].transform) * inv
			local pts = for c in boxes[i] collect (c * tm)
			if not (STM_MT_isOutside pts tx ty) do ( deleteItem left i; deleteItem boxes i )
		)
	)
	STM_MT_outside = left
	(left.count as string) + " of " + (total as string) + " visible objects never in " + cam.name + "'s frame  ·  " + \
	(fr.count as string) + " frames checked"
)

fn STM_MT_cullSelect =
(
	local objs = for o in STM_MT_outside where isValidNode o collect o
	if objs.count == 0 do return "Nothing outside the frame"
	select objs
	(STM_MT_plural objs.count "object") + " selected"
)

-- the hidden ones go to a selection set, saved with the scene, to bring them back
fn STM_MT_cullHide =
(
	local objs = for o in STM_MT_outside where isValidNode o and not o.isHidden collect o
	if objs.count == 0 do return "Nothing outside the frame"
	local old = selectionSets["CAMERA_CULL"]
	local all = if old == undefined then #() else (for o in old collect o)
	for o in objs do appendIfUnique all o
	selectionSets["CAMERA_CULL"] = all
	hide objs
	completeRedraw()
	(STM_MT_plural objs.count "object") + " hidden  ·  kept in the selection set CAMERA_CULL"
)

fn STM_MT_cullShow =
(
	local old = selectionSets["CAMERA_CULL"]
	if old == undefined do return "Nothing hidden by Camera cull"
	local objs = for o in old collect o
	unhide objs
	deleteItem selectionSets "CAMERA_CULL"
	completeRedraw()
	(STM_MT_plural objs.count "object") + " visible again"
)

-- ------------------------------------------------------------
--  dialog (only when the script runs on its own)
-- ------------------------------------------------------------
try ( destroyDialog STM_MagicTools_RO ) catch ()

rollout STM_MagicTools_RO "Magic Tools — Studio Toolbar" width:220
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
		radiobuttons rdFit labels:#("Centered", "Around pivot") default:1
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
	group "Match"
	(
		checkbox ckP "Pos" checked:true across:3
		checkbox ckR "Rot" checked:true
		checkbox ckS "Scale" checked:false
		button btMatchT "Match transform…" width:96 across:2
		button btMatchS "Match size…" width:96
	)
	group "Bake to World"
	(
		spinner spStep "Every" range:[1, 100, 1] type:#integer fieldwidth:35 across:2
		checkbox ckUnlink "Unlink" checked:true
		button btBake "Bake (scene range)" width:200
	)
	group "Rig"
	(
		button btHelper "Point at selection" width:96 across:2
		button btHelperN "…on the normal" width:96
		button btFreeze "Freeze" width:96 across:2
		button btZero "To frozen pose" width:96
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
	on btPick pressed do say (STM_MT_pickFit (rdFit.state == 1) spPad.value ckKids.checked true false)
	on btFitSel pressed do ( local m; undo "Magic Tools · Fit Box" on ( m = STM_MT_fitSelection (rdFit.state == 1) spPad.value ckKids.checked true false ); say m )
	on btCenter pressed do piv 1 1 1
	on btBottom pressed do piv 1 1 0
	on btTop pressed do piv 1 1 2
	on btCorner pressed do piv 0 0 0
	on btOrigin pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotOrigin() ); say m )
	on btPivPick pressed do say (STM_MT_pivotPick())
	on btWorld pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotRot #world ); say m )
	on btMatchT pressed do say (STM_MT_matchTransform ckP.checked ckR.checked ckS.checked false true 0 0 1)
	on btMatchS pressed do say (STM_MT_matchSize 1 1)
	on btBake pressed do say (STM_MT_bake true 0 0 spStep.value ckUnlink.checked)
	on btHelper pressed do say (STM_MT_helperAt 1 1 10.0 1)
	on btHelperN pressed do say (STM_MT_helperAt 1 3 10.0 1)
	on btFreeze pressed do ( local m; undo "Magic Tools · Freeze" on ( m = STM_MT_freeze() ); say m )
	on btZero pressed do ( local m; undo "Magic Tools · To frozen pose" on ( m = STM_MT_toZero() ); say m )
	on btReset pressed do ( local m; undo "Magic Tools · Pivot" on ( m = STM_MT_pivotRot #reset ); say m )
)

if STM_MT_NoDialog != true do createDialog STM_MagicTools_RO
