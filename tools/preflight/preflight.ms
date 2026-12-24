/*
Script Name:    preflight.ms
Version:        v1.0.0
Description:
    Preflight (Studio Toolbar, TOOLS > Preflight): what the toolbar's window asks the scene before a render.
    Only reads. No window of its own. Loaded with rt.fileIn().
*/

fn STM_PF_add name arr = appendIfUnique arr name

-- files the render needs: #(all, missing)
fn STM_PF_files =
(
    local all = #(), missing = #()
    enumerateFiles STM_PF_add all #render
    enumerateFiles STM_PF_add missing #render #missing
    #(all, missing)
)

-- #(time type, first, last, every nth, frames text)
fn STM_PF_time =
(
    local a = currentTime.frame as integer, b = a
    case rendTimeType of
    (
        2: (a = animationRange.start.frame as integer; b = animationRange.end.frame as integer)
        3: (a = rendStart.frame as integer; b = rendEnd.frame as integer)
    )
    #(rendTimeType, a, b, (if rendTimeType == 2 or rendTimeType == 3 then rendNThFrame else 1), (rendPickupFrames as string))
)

fn STM_PF_area = (getRenderType()) as string
