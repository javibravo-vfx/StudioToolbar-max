/*
Script Name:    cacherig.ms
Version:        v1.1.0
Description:
    Cache Rig (Studio Toolbar, TOOLS > Cache Rig): lists the cache files the scene reads (Alembic, VDB, V-Ray proxies,
    Phoenix, Point Cache, USD) and changes them to another version. Only the file path changes: the nodes,
    their materials, layers, IDs and modifiers are never touched.
    XRef Scenes (nested too) and XRef Objects are read as well, with the .max each cache comes from: only to be
    seen, since what an XRef holds is changed in its own file.
    No window of its own: the toolbar opens it. Loaded with rt.fileIn().
*/

global STM_CR_exts = #(".abc", ".vdb", ".vrmesh", ".aur", ".f3d", ".pc2", ".mc", ".xml", ".usd", ".usda", ".usdc", ".usdz", ".vrscene", ".prt")
global STM_CR_refs = #()     -- #(object that holds the path, property, node) of the last scan
global STM_CR_props = #()    -- #(class, #(properties that can hold a path)), read once per class

fn STM_CR_isCache v =
(
    local ok = false
    if classOf v == String and v.count > 4 do
    (
        local low = toLower v
        for e in STM_CR_exts while not ok do
            if low.count > e.count and (substring low (low.count - e.count + 1) -1) == e do ok = true
    )
    ok
)

-- the properties of a class that hold a text or are named like a file
fn STM_CR_propsOf obj =
(
    local cls = classOf obj
    local found = undefined
    for c in STM_CR_props while found == undefined where c[1] == cls do found = c[2]
    if found == undefined do
    (
        found = #()
        local names = try (getPropNames obj) catch (#())
        for p in names do
        (
            local v = try (getProperty obj p) catch (undefined)
            local n = toLower (p as string)
            if classOf v == String or (findString n "file") != undefined or (findString n "source") != undefined or (findString n "path") != undefined do append found p
        )
        append STM_CR_props #(cls, found)
    )
    found
)

-- own: the node is in the open scene, so it can be selected (true for an XRef Object, not for what is in an XRef Scene)
fn STM_CR_look obj o out src:"" own:true =
(
    if obj != undefined do
        for p in (STM_CR_propsOf obj) do
        (
            local v = try (getProperty obj p) catch (undefined)
            if STM_CR_isCache v do
            (
                append STM_CR_refs #(obj, p, o)
                append out #(STM_CR_refs.count, (if own then o.inode.handle else 0), o.name, (classOf obj) as string, v, src)
            )
        )
)

-- everything a node can hold a cache in; src: the .max it comes from, "" for the open scene
fn STM_CR_node o out src:"" =
(
    local bo = try (o.baseObject) catch (undefined)
    if bo != undefined and (matchPattern ((classOf bo) as string) pattern:"XRef*Object") then
    (
        -- XRef Object: what it stands for, read from its file
        local file = try (bo.srcFileName) catch (undefined)
        if classOf file != String or file == "" do file = try (bo.fileName) catch (undefined)
        if classOf file != String or file == "" do file = "XRef Object"
        local real = try (bo.actualBaseObject) catch (undefined)
        local mods = #()
        local source = try (bo.GetSourceObject true modifiers:&mods) catch (undefined)
        if real == undefined or real == bo do real = source
        if real != undefined and real != bo do try (STM_CR_look real o out src:file own:(src == "")) catch ()
        if classOf mods == Array do for m in mods do try (STM_CR_look m o out src:file own:(src == "")) catch ()
    )
    else if bo != undefined do STM_CR_look bo o out src:src own:(src == "")
    local mds = try (o.modifiers) catch (#())
    for m in mds do STM_CR_look m o out src:src own:(src == "")
    local c = try (o.transform.controller) catch (undefined)
    if c != undefined and (matchPattern ((classOf c) as string) pattern:"Alembic*") do STM_CR_look c o out src:src own:(src == "")
)

fn STM_CR_tree root out src =
(
    local kids = try (root.children) catch (#())
    for o in kids do
    (
        try (STM_CR_node o out src:src) catch ()
        STM_CR_tree o out src
    )
)

-- the XRef Scenes under a root (undefined: the open scene), and theirs
fn STM_CR_xrefs root out depth:0 =
(
    if depth < 8 do
    (
        local n = try (if root == undefined then xrefs.getXRefFileCount() else xrefs.getXRefFileCount root:root) catch (0)
        for i = 1 to n do
        (
            local x = try (if root == undefined then xrefs.getXRefFile i else xrefs.getXRefFile i root:root) catch (undefined)
            local tree = if x != undefined then (try (x.tree) catch (undefined)) else undefined
            if tree != undefined do
            (
                local file = try (x.filename) catch ("")
                if classOf file != String or file == "" do file = "XRef Scene"
                STM_CR_tree tree out file
                STM_CR_xrefs tree out depth:(depth + 1)
            )
        )
    )
)

-- #(#(reference, node handle, node name, class, path, .max of the XRef or ""), ...)
fn STM_CR_scan =
(
    STM_CR_refs = #()
    STM_CR_props = #()
    local out = #()
    for o in objects do STM_CR_node o out
    STM_CR_xrefs undefined out
    out
)

-- changes the path of those references of the last scan; returns the ones that didn't take it
fn STM_CR_set ids path =
(
    local bad = #()
    for i in ids do
    (
        local r = STM_CR_refs[i]
        local ok = false
        if r != undefined do try
        (
            if (getProperty r[1] r[2]) != path do setProperty r[1] r[2] path
            ok = true
        )
        catch ()
        if not ok do append bad i
    )
    bad
)

-- selects them; returns how many could be: hidden and frozen objects can't
fn STM_CR_select handles =
(
    local nodes = #()
    for h in handles do
    (
        local n = maxOps.getNodeByHandle h
        if isValidNode n and not n.isHidden and not n.isFrozen do append nodes n
    )
    undo "Cache Rig: select" on (if nodes.count > 0 then select nodes else clearSelection())
    completeRedraw()
    selection.count
)
