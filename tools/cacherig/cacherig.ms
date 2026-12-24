/*
Script Name:    cacherig.ms
Version:        v1.0.0
Description:
    Cache Rig (Studio Toolbar, TOOLS > Cache Rig): lists the cache files the scene reads (Alembic, VDB, V-Ray proxies,
    Phoenix, Point Cache, USD) and changes them to another version. Only the file path changes: the nodes,
    their materials, layers, IDs and modifiers are never touched.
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

fn STM_CR_look obj o out =
(
    if obj != undefined do
        for p in (STM_CR_propsOf obj) do
        (
            local v = try (getProperty obj p) catch (undefined)
            if STM_CR_isCache v do
            (
                append STM_CR_refs #(obj, p, o)
                append out #(STM_CR_refs.count, o.inode.handle, o.name, (classOf obj) as string, v)
            )
        )
)

-- #(#(reference, node handle, node name, class, path), ...)
fn STM_CR_scan =
(
    STM_CR_refs = #()
    STM_CR_props = #()
    local out = #()
    for o in objects do
    (
        STM_CR_look o.baseObject o out
        for m in o.modifiers do STM_CR_look m o out
        local c = try (o.transform.controller) catch (undefined)
        if c != undefined and (matchPattern ((classOf c) as string) pattern:"Alembic*") do STM_CR_look c o out
    )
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

fn STM_CR_select handles =
(
    local nodes = #()
    for h in handles do
    (
        local n = maxOps.getNodeByHandle h
        if isValidNode n do appendIfUnique nodes n
    )
    select nodes
    nodes.count
)
