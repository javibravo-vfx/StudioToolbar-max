"""Paste From › Nuke checks: Camera nodes copied in Nuke rebuild the same camera in Max.
    QT_QPA_PLATFORM=offscreen python dev/test_nuke_paste.py StudioToolbar-max.py
"""
import sys, os, math, random
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1]
sys.argv = ['x', SRC, '/dev/null']
code = open(os.path.join(HERE, 'render_toolbar.py')).read()
exec(code.replace('pix.save(OUT)', 'pass').replace('print("saved"', '0 and print("saved"'))

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
    if not cond: fails.append(name)
def rx(a): c, s = math.cos(a), math.sin(a); return [[1,0,0],[0,c,-s],[0,s,c]]
def ry(a): c, s = math.cos(a), math.sin(a); return [[c,0,s],[0,1,0],[-s,0,c]]
def rz(a): c, s = math.cos(a), math.sin(a); return [[c,-s,0],[s,c,0],[0,0,1]]
def mm(A, B): return [[sum(A[i][k]*B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def col(R, j): return tuple(R[i][j] for i in range(3))
def close(a, b, e=1e-4): return all(abs(x - y) < e for x, y in zip(a, b))

# 1 — round trip: Send To › Nuke text → nuke_cameras gives back the same camera
rng = random.Random(3)
FILM, MPU = 36.0, 0.01
smp = []
for f in range(1001, 1013):
    R = mm(rz(rng.uniform(-3, 3)), mm(ry(rng.uniform(-1.2, 1.2)), rx(rng.uniform(0.2, 2.9))))
    smp.append({"frame": f, "x": col(R, 0), "y": col(R, 1), "z": col(R, 2),
                "pos": tuple(rng.uniform(-800, 800) for _ in range(3)), "hfov": rng.uniform(20, 80)})
nk = stm.cam_to_nuke(smp, "CAM_A", FILM, 16 / 9, MPU)
items, warns = stm.nuke_cameras(nk)
check("round trip: one camera, no warnings", len(items) == 1 and not warns, str(warns))
back = items[0]["samples"]
check("round trip: same frames", [s["frame"] for s in back] == [s["frame"] for s in smp])
ok = all(close(b[k], a[k]) for a, b in zip(smp, back) for k in ("x", "y", "z"))
check("round trip: same axes", ok)
check("round trip: same position (m)", all(close(b["pos"], [c * MPU for c in a["pos"]], 1e-3) for a, b in zip(smp, back)))
check("round trip: same FOV", all(abs(a["hfov"] - b["hfov"]) < 1e-3 for a, b in zip(smp, back)))
mx = stm.export_max(items, 1.0, "Studio Toolbar · Nuke · test")
check("MAXScript: Freecamera, animated", "Freecamera" in mx and "at time 1012" in mx)
mr = stm.export_max(items, 1.0, "Studio Toolbar · Nuke · test", root="CAM_A_trackRoot")
check("root null at 0,0,0, camera parented before its keys",
      'Point name:(uniqueName "CAM_A_trackRoot_")' in mr and "r.transform = matrix3 1" in mr
      and mr.index("c.parent = r") < mr.index("with animate on"))
check("Send To › 3ds Max has no root", "c.parent" not in mx)
check("source detected as Nuke", stm.StudioToolbar._camera_source(nk) == "Nuke")

# 2 — a CameraTracker-like camera (double braces, flags, static channels, Camera3)
CT = """set cut_paste_input [stack 0]
version 17.0 v1
Camera3 {
 inputs 0
 rot_order ZXY
 translate {{curve x1 0 1 2} 1.5 {curve x1 10 10 10}}
 rotate {{curve K x1 0 s0 0 0} {curve x1 0 45 90} 0}
 focal {{curve x1 35 35 35}}
 haperture 36
 vaperture 20.25
 name Camera_CT
 label "solve"
 selected true
 xpos 0
 ypos 0
}
"""
items, warns = stm.nuke_cameras(CT, 0.5)
check("Camera3 read", len(items) == 1 and items[0]["name"] == "Camera_CT", str(warns))
s = items[0]["samples"]
check("frames 1-3", [x["frame"] for x in s] == [1, 2, 3])
check("pos frame 2 in Max axes, scaled 0.5", close(s[1]["pos"], (0.5, -5.0, 0.75)), str(s[1]["pos"]))
# frame 2: rotate Y 45 → camera looks down -Z rotated 45° about Y: forward (-sin45, 0, -cos45) in Nuke
fwd = [-c for c in s[1]["z"]]
check("frame 2 forward", close(fwd, stm._max_from_nuke((-math.sin(math.pi/4), 0, -math.cos(math.pi/4)))), str(fwd))
check("frame 3 up stays Max +Z", close(s[2]["y"], (0, 0, 1)))
check("35 mm on 36 mm film", abs(s[0]["hfov"] - math.degrees(2 * math.atan(18 / 35))) < 1e-6)
check("summary", "Camera_CT" in stm.nuke_summary(items) and "35 mm" in stm.nuke_summary(items), stm.nuke_summary(items))

# 3 — rot_order XYZ: R = Rz · Ry · Rx
XYZ = "Camera2 {\n rot_order XYZ\n rotate {30 40 50}\n name C\n}\n"
it, _ = stm.nuke_cameras(XYZ)
R = mm(rz(math.radians(50)), mm(ry(math.radians(40)), rx(math.radians(30))))
check("rot_order XYZ", close(it[0]["samples"][0]["x"], stm._max_from_nuke(col(R, 0))))
check("static camera: one sample", len(it[0]["samples"]) == 1)

# 4 — warnings
W = "Camera2 {\n translate {{parent.translate} 0 0}\n win_translate {0.1 0}\n name C\n}\n"
_, w = stm.nuke_cameras(W)
check("expression + win_translate warned", any("expression" in x for x in w) and any("win_translate" in x for x in w), str(w))
check("CameraTracker node itself is not a camera", stm.nuke_cameras("CameraTracker {\n name CT\n}\n")[0] == [])
check("non-Nuke text not Nuke", stm.StudioToolbar._camera_source("hello") == "")

print("\n%d failed" % len(fails) if fails else "\nALL PASS")
