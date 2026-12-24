# -*- coding: utf-8 -*-
"""
Camera Monitor — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Camera Monitor).

The data of an on-set monitor over the camera view, for previz: lens, iris, focus, pan / tilt / roll with a level,
camera height, timecode, frame lines and a speedometer for a moving object (km/h and drift angle).
It is a click-through layer on top of the active viewport: nothing is added to the scene. The same drawing goes
into the review images.

Loaded by StudioToolbar-max.py when it starts: this file runs in the toolbar's namespace, so it uses the
toolbar's widgets, colours and glyphs without importing them. Not meant to be run on its own.
"""

import tempfile

# ── numbers (no Max here, tested on their own) ───────────────────────────────
def cm_angles(right, up, back):
    """(pan, tilt, roll) in degrees from the camera's axes in world (rows of its transform; it looks along -back).
    Pan 0–360 clockwise from world +Y seen from above; tilt + up; roll + when the camera leans to its right."""
    f = [-c for c in back]
    tilt = math.degrees(math.asin(max(-1.0, min(1.0, f[2]))))
    pan = math.degrees(math.atan2(f[0], f[1])) % 360.0
    roll = math.degrees(math.atan2(-right[2], up[2])) if abs(right[2]) + abs(up[2]) > 1e-9 else 0.0
    return pan, tilt, roll


def cm_speed(prev, nxt, frames, fps, unit_m):
    """km/h between two positions that are `frames` apart."""
    if not frames or not fps:
        return 0.0
    return math.dist(prev, nxt) * unit_m / (frames / float(fps)) * 3.6


def cm_drift(prev, nxt, nose, kmh):
    """Slip angle in degrees, seen from above: from where the nose points to where it really goes.
    + it slides to its right, - to its left. None when it is almost still (there is no direction)."""
    vx, vy = nxt[0] - prev[0], nxt[1] - prev[1]
    if kmh < 1.0 or math.hypot(vx, vy) < 1e-9 or math.hypot(nose[0], nose[1]) < 1e-9:
        return None
    return math.degrees(math.atan2(nose[1] * vx - nose[0] * vy, nose[0] * vx + nose[1] * vy))


def cm_timecode(frame, fps):
    base = max(1, int(round(fps)))
    f = abs(int(round(frame)))
    s, ff = divmod(f, base)
    return f"{'-' if frame < 0 else ''}{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{ff:02d}"


def cm_fit(w, h, aspect):
    """Centered rectangle with that aspect inside w × h: (x, y, w, h)."""
    if w <= 0 or h <= 0 or aspect <= 0:
        return 0.0, 0.0, float(max(w, 0)), float(max(h, 0))
    rw, rh = (w, w / aspect) if w / aspect <= h else (h * aspect, h)
    return (w - rw) / 2.0, (h - rh) / 2.0, float(rw), float(rh)


def cm_dial_max(kmh):
    """End of the speedometer scale for that speed."""
    for m in (60, 120, 180, 240, 320, 400):
        if kmh <= m * 0.95:
            return m
    return int(math.ceil(kmh * 1.2 / 100.0) * 100)


CM_RATIOS = (("None", 0), ("2.39", 2.39), ("2.00", 2.0), ("1.85", 1.85), ("1.78", 16 / 9.0), ("1.33", 4 / 3.0),
             ("1:1", 1.0), ("9:16", 9 / 16.0))
CM_NOSE = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
CM_SHOW = (("camera", "Lens and exposure", True), ("angles", "Pan · tilt · roll", True), ("level", "Level", True),
           ("height", "Height", True), ("time", "Timecode and frame", True), ("speed", "Speedometer", True),
           ("camspeed", "Camera speed", False), ("cross", "Center cross", True), ("thirds", "Thirds", False),
           ("safe", "Safe areas 90 / 80", False))


# ── drawing ──────────────────────────────────────────────────────────────────
class CamHud:
    """Paints the monitor on a QPainter, over the image rectangle. `d`: the data; `o`: the options."""
    INK, DIM, OK, WARN, REC = "#f2f2f2", "#a9b0b3", "#5fd38a", "#f0b94a", "#ff4b3e"

    def __init__(self, options):
        self.o = options

    def _font(self, px, bold=False, mono=False):
        f = QtGui.QFont("Consolas" if mono else "Segoe UI")
        f.setStyleHint(QtGui.QFont.Monospace if mono else QtGui.QFont.SansSerif)
        f.setPixelSize(max(7, int(round(px))))
        f.setBold(bold)
        return f

    def _text(self, p, x, y, text, px, color=None, bold=False, mono=False, align="l"):
        """Text on its baseline, with a thin dark edge so it reads over any image. Returns its width."""
        f = self._font(px, bold, mono)
        w = QtGui.QFontMetricsF(f).horizontalAdvance(text)
        x -= w if align == "r" else w / 2.0 if align == "c" else 0
        path = QtGui.QPainterPath(); path.addText(QtCore.QPointF(x, y), f, text)
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 150), max(1.5, px * 0.13), QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
        p.setBrush(QtCore.Qt.NoBrush); p.drawPath(path)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(color or self.INK)); p.drawPath(path)
        return w

    def _lines(self, p, segs, color, width):
        for c, extra in ((QtGui.QColor(0, 0, 0, 130), 2.0), (QtGui.QColor(color), 0)):
            p.setPen(QtGui.QPen(c, width + extra, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap))
            for a in segs:
                p.drawLine(QtCore.QPointF(a[0], a[1]), QtCore.QPointF(a[2], a[3]))

    def paint(self, p, rect, d):
        x, y, w, h = rect
        if w < 120 or h < 80:
            return
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setClipRect(QtCore.QRectF(x, y, w, h))
        u = min(w / 1920.0, h / 1080.0 * 1.15)               # sizes below are for a 1920 image
        u = max(u, 0.42)
        show = self.o.get
        if d.get("camera"):
            self._frame_lines(p, x, y, w, h, u)
            if show("level", True): self._level(p, x, y, w, h, u, d)
            self._top(p, x, y, w, h, u, d)
            self._bottom(p, x, y, w, h, u, d)
        if show("speed", True) and d.get("kmh") is not None:
            self._speed(p, x, y, w, h, u, d)
        p.restore()

    # frame lines, matte, cross, thirds, safe areas
    def _frame_lines(self, p, x, y, w, h, u):
        ratio, matte = float(self.o.get("ratio", 0) or 0), float(self.o.get("matte", 50))
        fx, fy, fw, fh = 0, 0, w, h
        if ratio and abs(ratio - w / h) > 0.01:
            fx, fy, fw, fh = cm_fit(w, h, ratio)
            if matte > 0:
                out = QtGui.QPainterPath(); out.addRect(QtCore.QRectF(x, y, w, h))
                hole = QtGui.QPainterPath(); hole.addRect(QtCore.QRectF(x + fx, y + fy, fw, fh))
                p.fillPath(out.subtracted(hole), QtGui.QColor(0, 0, 0, int(matte * 2.55)))
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 190), max(1.0, 1.5 * u))); p.setBrush(QtCore.Qt.NoBrush)
            p.drawRect(QtCore.QRectF(x + fx, y + fy, fw, fh))
        a, b = x + fx, y + fy
        if self.o.get("thirds"):
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 80), max(1.0, u)))
            for i in (1, 2):
                p.drawLine(QtCore.QPointF(a + fw * i / 3, b), QtCore.QPointF(a + fw * i / 3, b + fh))
                p.drawLine(QtCore.QPointF(a, b + fh * i / 3), QtCore.QPointF(a + fw, b + fh * i / 3))
        if self.o.get("safe"):
            p.setBrush(QtCore.Qt.NoBrush)
            for k in (0.9, 0.8):
                p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 110), max(1.0, u), QtCore.Qt.DashLine))
                p.drawRect(QtCore.QRectF(a + fw * (1 - k) / 2, b + fh * (1 - k) / 2, fw * k, fh * k))
        if self.o.get("cross", True):
            cx, cy, s = x + w / 2, y + h / 2, 16 * u
            self._lines(p, [(cx - s, cy, cx + s, cy), (cx, cy - s, cx, cy + s)], self.INK, max(1.0, 1.4 * u))

    # electronic level: fixed marks, and the horizon that turns with the roll and climbs with the tilt
    def _level(self, p, x, y, w, h, u, d):
        cx, cy = x + w / 2, y + h / 2
        roll, tilt = d["roll"], d["tilt"]
        good = abs(roll) < 0.25
        r0, r1 = 120 * u, 210 * u
        self._lines(p, [(cx - r1, cy, cx - r0, cy), (cx + r0, cy, cx + r1, cy)], self.INK, max(1.0, 1.6 * u))
        p.save()
        p.translate(cx, cy); p.rotate(-roll)
        off = max(-150.0, min(150.0, tilt * 6.0)) * u
        a, b = 64 * u, 112 * u
        self._lines(p, [(-b, off, -a, off), (a, off, b, off)], self.OK if good else self.WARN, max(1.6, 3 * u))
        p.restore()

    def _cells(self, p, cells, x0, x1, yb, u):
        """Label over value, spread between x0 and x1."""
        if not cells:
            return
        lab, val = 15 * u, 27 * u
        ws = [max(QtGui.QFontMetricsF(self._font(val, True)).horizontalAdvance(v),
                  QtGui.QFontMetricsF(self._font(lab)).horizontalAdvance(t)) for t, v, _ in cells]
        room = (x1 - x0) - sum(ws)
        if room < 14 * u * (len(cells) - 1):                 # a narrow (vertical) frame: smaller
            k = max(0.5, (x1 - x0) / (sum(ws) + 14 * u * (len(cells) - 1)))
            lab, val, ws = lab * k, val * k, [v * k for v in ws]
            room = (x1 - x0) - sum(ws)
        gap = min(room / max(1, len(cells) - 1), 64 * u)
        cx = x0
        for (t, v, c), cw in zip(cells, ws):
            self._text(p, cx, yb - val * 1.08, t, lab, self.DIM)
            self._text(p, cx, yb, v, val, c, True)
            cx += cw + gap

    def _strip(self, p, x, y, w, sh, top):
        g = QtGui.QLinearGradient(0, y, 0, y + sh)
        g.setColorAt(0 if top else 1, QtGui.QColor(0, 0, 0, 165)); g.setColorAt(1 if top else 0, QtGui.QColor(0, 0, 0, 0))
        p.fillRect(QtCore.QRectF(x, y, w, sh), g)

    def _top(self, p, x, y, w, h, u, d):
        m = 28 * u
        self._strip(p, x, y, w, 110 * u, True)
        yb = y + 62 * u
        rec = d.get("rec")
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(self.REC if rec else self.OK))
        p.drawEllipse(QtCore.QPointF(x + m + 8 * u, yb - 9 * u), 8 * u, 8 * u)
        tw = self._text(p, x + m + 26 * u, yb, "REC" if rec else "STBY", 27 * u, self.REC if rec else self.OK, True)
        left = x + m + 26 * u + tw + 26 * u
        narrow = w < 1150 * u
        if d.get("clip") and not narrow:
            f = self._font(20 * u)
            clip = QtGui.QFontMetricsF(f).elidedText(d["clip"], QtCore.Qt.ElideMiddle, max(60.0, x + w / 2 - 150 * u - left))
            self._text(p, left, yb, clip, 20 * u)
        if self.o.get("time", True):
            tc = d["tc"]
            if narrow:
                self._text(p, x + w - m, yb, tc, 26 * u, None, True, True, "r")
            else:
                self._text(p, x + w / 2, yb, tc, 34 * u, None, True, True, "c")
        if not narrow:
            cells = [("FPS", d["fps"], None)]
            if self.o.get("camera", True):
                cells += [(t, v, None) for t, v in d.get("sensor", [])]
            if self.o.get("time", True):
                cells.append(("FRAME", str(d["frame"]), None))
            lab, val = 15 * u, 25 * u
            cx = x + w - m
            for t, v, _ in reversed(cells):
                fw = max(QtGui.QFontMetricsF(self._font(val, True)).horizontalAdvance(v),
                         QtGui.QFontMetricsF(self._font(lab)).horizontalAdvance(t))
                if cx - fw < x + w / 2 + 130 * u:
                    break
                self._text(p, cx, yb - val * 1.08, t, lab, self.DIM, align="r")
                self._text(p, cx, yb, v, val, None, True, align="r")
                cx -= fw + 24 * u

    def _bottom(self, p, x, y, w, h, u, d):
        m = 28 * u
        cells = []
        if self.o.get("camera", True):
            cells += [(t, v, None) for t, v in d.get("lens", [])]
        if self.o.get("angles", True):
            cells += [("PAN", f"{d['pan']:.1f}°", None), ("TILT", f"{d['tilt']:+.1f}°", None),
                      ("ROLL", f"{d['roll']:+.1f}°", self.OK if abs(d["roll"]) < 0.25 else self.WARN)]
        if self.o.get("height", True):
            cells.append(("HEIGHT", d["height"], None))
        if d.get("distance"):
            cells.append(("TO SUBJECT", d["distance"], None))
        if self.o.get("camspeed") and d.get("camspeed"):
            cells.append(("CAM SPEED", d["camspeed"], None))
        if cells:
            self._strip(p, x, y + h - 110 * u, w, 110 * u, False)
            self._cells(p, cells, x + m, x + w - m, y + h - 24 * u, u)

    def _speed(self, p, x, y, w, h, u, d):
        """Dial at the bottom right: speed, and the object from above with the way it really goes."""
        R = 92 * u
        cx, cy = x + w - 28 * u - R, y + h - 128 * u - R
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(0, 0, 0, 135)); p.drawEllipse(QtCore.QPointF(cx, cy), R * 1.1, R * 1.1)
        top, sp = float(d["dial"]), d["speed"]
        box = QtCore.QRectF(cx - R * 0.94, cy - R * 0.94, R * 1.88, R * 1.88)
        k = max(0.0, min(1.0, sp / top))
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 60), 7 * u, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap))
        p.drawArc(box, int(225 * 16), int(-270 * 16))
        p.setPen(QtGui.QPen(QtGui.QColor(IC_ACCENT), 7 * u, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap))
        p.drawArc(box, int(225 * 16), int(-270 * k * 16))
        for i in range(7):
            a = math.radians(225 - 45 * i)
            c, s = math.cos(a), -math.sin(a)
            self._lines(p, [(cx + c * R * 0.72, cy + s * R * 0.72, cx + c * R * 0.82, cy + s * R * 0.82)], self.DIM, max(1.0, 1.6 * u))
        self._text(p, cx, cy + 12 * u, f"{sp:.0f}", 58 * u, None, True, align="c")
        self._text(p, cx, cy + 34 * u, d["speed_unit"], 17 * u, self.DIM, align="c")
        self._text(p, cx, cy + R * 0.92, f"0 – {top:.0f}", 13 * u, self.DIM, align="c")
        drift = d.get("drift")
        # the object from above, nose up; the arrow is its direction of travel
        bx, by = cx - R * 1.1 - 62 * u, cy + R * 0.2
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 150), 1)); p.setBrush(QtGui.QColor(242, 242, 242, 215))
        body = QtGui.QPainterPath()
        body.moveTo(bx - 13 * u, by + 28 * u); body.lineTo(bx + 13 * u, by + 28 * u); body.lineTo(bx + 13 * u, by - 18 * u)
        body.lineTo(bx + 6 * u, by - 30 * u); body.lineTo(bx - 6 * u, by - 30 * u); body.lineTo(bx - 13 * u, by - 18 * u); body.closeSubpath()
        p.drawPath(body)
        if drift is not None:
            col = self.WARN if abs(drift) > 8 else self.OK
            p.save(); p.translate(bx, by); p.rotate(drift)
            self._lines(p, [(0, 0, 0, -50 * u)], col, max(2.0, 3.4 * u))
            head = QtGui.QPolygonF([QtCore.QPointF(0, -62 * u), QtCore.QPointF(-8 * u, -46 * u), QtCore.QPointF(8 * u, -46 * u)])
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(col)); p.drawPolygon(head)
            p.restore()
        self._text(p, bx, by + 58 * u, "DRIFT", 15 * u, self.DIM, align="c")
        self._text(p, bx, by + 84 * u, "–" if drift is None else f"{abs(drift):.0f}°" + ("" if abs(drift) < 0.5 else " R" if drift > 0 else " L"),
                   25 * u, None, True, align="c")


# ── reading the scene ────────────────────────────────────────────────────────
class CamReader:
    """Reads the camera and the tracked object from Max at the current time."""
    def __init__(self, toolbar):
        self.tb = toolbar
        self._seen = {}                                      # handle → {frame: position}, for Alembic (see speed)

    @staticmethod
    def _v(p3):
        return float(p3.x), float(p3.y), float(p3.z)

    @staticmethod
    def _norm(v):
        n = math.sqrt(sum(c * c for c in v)) or 1.0
        return tuple(c / n for c in v)

    @staticmethod
    def node(handle):
        try:
            n = rt.maxOps.getNodeByHandle(int(handle)) if handle else None
            return n if n is not None and rt.isValidNode(n) else None
        except Exception:
            return None

    @classmethod
    def named(cls, o, key):
        """The object kept under `key`: its handle, checked with its name (another scene can reuse the handle)."""
        n = cls.node(o.get(key))
        return n if n is not None and str(n.name) == o.get(key + "_name") else None

    def _axes(self, node):
        tm = node.transform
        return [self._norm(self._v(getattr(tm, r))) for r in ("row1", "row2", "row3")] + [self._v(tm.row4)]

    def unit_m(self):
        """Metres in one scene unit."""
        try:
            return float(self.tb._meters_per_unit())
        except Exception:
            return 0.01

    def motion(self, node, frame):
        """(previous position, next position, frames between them) around the frame."""
        now = self._v(node.transform.row4)
        pos = []
        for t in (frame - 1, frame + 1):
            with pymxs.attime(t):
                pos.append(self._v(node.transform.row4))
        seen = self._seen.setdefault(int(node.inode.handle), {})
        if len(seen) > 4000: seen.clear()
        seen[round(frame)] = now
        if math.dist(pos[0], now) < 1e-7 and math.dist(pos[1], now) < 1e-7:
            # some caches only move with the time slider: use the frames already seen while playing
            a, b = seen.get(round(frame) - 1), seen.get(round(frame) + 1)
            if a and b: return a, b, 2
            if a: return a, now, 1
            if b: return now, b, 1
        return pos[0], pos[1], 2

    def _exposure(self, cam):
        """What the camera itself knows: ([lens cells], [sensor cells]). Nothing is made up."""
        g = lambda n, dflt=None: self.tb._g(cam, n, dflt)
        num = lambda v: None if v is None else float(v)
        lens, sensor = [], []
        fov, film = self.tb._cam_lens(cam)
        focal = film / (2.0 * math.tan(math.radians(fov) / 2.0))
        lens.append(("LENS", f"{focal:.1f} mm" if focal < 99.95 else f"{focal:.0f} mm"))
        phys, vray = g("film_width_mm") is not None, g("film_width") is not None
        try:
            if phys or vray:
                if num(g("f_number")): lens.append(("IRIS", f"f/{num(g('f_number')):.1f}"))
                iso = num(g("iso", g("ISO")))
                fps = float(rt.frameRate)
                deg = None
                if phys and num(g("shutter_length_seconds")):
                    deg = num(g("shutter_length_seconds")) * fps * 360.0
                elif vray and int(g("type", 0) or 0) == 1 and num(g("shutter_angle")):
                    deg = num(g("shutter_angle"))
                elif vray and int(g("type", 0) or 0) == 0 and num(g("shutter_speed")):
                    deg = 360.0 * fps / num(g("shutter_speed"))
                if deg: sensor.append(("SHUTTER", f"{deg:.0f}°" if deg >= 9.95 else f"{deg:.1f}°"))
                if iso: sensor.append(("EI", f"{iso:.0f}"))
                kelvin = num(g("white_balance_kelvin")) if phys and int(g("white_balance_type", 0) or 0) == 1 else None
                if kelvin: sensor.append(("WB", f"{kelvin:.0f}K"))
        except Exception as e:
            print(f"[Camera Monitor] exposure: {e}")
        return lens, sensor

    def _focus(self, cam):
        g = lambda n: self.tb._g(cam, n)
        try:
            if g("specify_focus") and g("focus_distance"): return float(g("focus_distance"))
            if g("targeted") and g("target_distance"): return float(g("target_distance"))
        except Exception:
            pass
        return None

    def _ground_z(self, pos, o):
        g = self.named(o, "ground")
        if g is None: return 0.0
        try:
            hit = rt.intersectRay(g, rt.ray(rt.Point3(*pos), rt.Point3(0, 0, -1)))
            return None if hit is None else float(hit.pos.z)
        except Exception:
            return None

    def read(self, cam, o):
        """The data for CamHud. cam: a camera node or None (only the speedometer)."""
        frame = float(rt.sliderTime.frame)
        fps = float(rt.frameRate)
        mpu = self.unit_m()
        imperial = bool(o.get("imperial"))
        dist = (lambda v: f"{v * mpu / 0.3048:.1f} ft") if imperial else (
            lambda v: f"{v * mpu:.2f} m" if abs(v * mpu) < 100 else f"{v * mpu:.0f} m")
        speed = (lambda k: k * 0.621371) if imperial else (lambda k: k)
        unit = "mph" if imperial else "km/h"
        name = os.path.splitext(str(rt.maxFileName or ""))[0]
        d = {"camera": None, "frame": int(round(frame)), "fps": f"{fps:.3f}".rstrip("0").rstrip("."),
             "tc": cm_timecode(frame, fps), "clip": o.get("clip") or name, "rec": False}
        try:
            d["rec"] = bool(rt.isAnimPlaying())
        except Exception:
            pass
        pos = None
        if cam is not None:
            right, up, back, pos = self._axes(cam)
            d["camera"] = str(cam.name)
            d["pan"], d["tilt"], d["roll"] = cm_angles(right, up, back)
            for k in ("tilt", "roll"):
                if abs(d[k]) < 0.05: d[k] = 0.0              # no "-0.0"
            d["lens"], d["sensor"] = self._exposure(cam)
            f = self._focus(cam)
            if f: d["lens"].append(("FOCUS", dist(f)))
            z = self._ground_z(pos, o)
            d["height"] = "no ground" if z is None else dist(pos[2] - z)
            if o.get("camspeed"):
                a, b, n = self.motion(cam, frame)
                d["camspeed"] = f"{speed(cm_speed(a, b, n, fps, mpu)):.1f} {unit}"
        obj = self.named(o, "object")
        d["kmh"] = None
        if obj is not None:
            a, b, n = self.motion(obj, frame)
            kmh = cm_speed(a, b, n, fps, mpu)
            axes = self._axes(obj)
            k = CM_NOSE.index(o.get("nose", "-Y")) if o.get("nose", "-Y") in CM_NOSE else 3
            nose = [c * (-1 if k % 2 else 1) for c in axes[k // 2]]
            peak = float(o.get("peak") or 0)
            d.update(kmh=kmh, speed=speed(kmh), speed_unit=unit, drift=cm_drift(a, b, nose, kmh),
                     dial=cm_dial_max(max(speed(kmh), speed(peak))))
            if pos is not None: d["distance"] = dist(math.dist(pos, axes[3]))
        return d


def cm_viewport():
    """The active viewport: (x, y, w, h) on the screen in Qt units and its camera node (None: not a camera view)."""
    size = rt.getViewSize()
    w, h = float(size.x), float(size.y)
    m = rt.mouse
    try:                                                     # physical pixels, whatever the UI scaling
        a, b = m.screenposUnscaled, m.posUnscaled
        x, y = float(a.x) - float(b.x), float(a.y) - float(b.y)
    except Exception:
        a, b = m.screenpos, m.pos
        x, y = float(a.x) - float(b.x), float(a.y) - float(b.y)
    cam = rt.viewport.getCamera()
    try:
        if cam is not None and "light" in str(rt.superClassOf(cam)).lower(): cam = None      # a light's view
    except Exception:
        pass
    # Windows pixels → Qt units: each screen keeps its corner and divides by its scale
    for s in QtGui.QGuiApplication.screens():
        g, k = s.geometry(), s.devicePixelRatio()
        if g.x() <= x + w / 2 < g.x() + g.width() * k and g.y() <= y + h / 2 < g.y() + g.height() * k:
            return (g.x() + (x - g.x()) / k, g.y() + (y - g.y()) / k, w / k, h / k), cam
    return (x, y, w, h), cam


class CamOverlay(QtWidgets.QWidget):
    """Transparent, click-through layer over the active viewport."""
    def __init__(self, toolbar, options):
        super().__init__(GetQMaxMainWindow(), QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint
                         | QtCore.Qt.WindowTransparentForInput | QtCore.Qt.WindowDoesNotAcceptFocus)
        for w in QtWidgets.QApplication.topLevelWidgets():   # one left by a toolbar loaded before
            if w.objectName() == "StudioCameraMonitor":
                w.stop(); w.deleteLater()
        self.setObjectName("StudioCameraMonitor")
        for a in (QtCore.Qt.WA_TranslucentBackground, QtCore.Qt.WA_TransparentForMouseEvents, QtCore.Qt.WA_ShowWithoutActivating):
            self.setAttribute(a, True)
        self.reader, self.o, self.data, self.error = CamReader(toolbar), options, {}, ""
        self.timer = QtCore.QTimer(self); self.timer.setInterval(40); self.timer.timeout.connect(self.tick)

    def start(self):
        self.timer.start(); self.tick()

    def stop(self):
        self.timer.stop(); self.hide()

    def tick(self):
        try:
            geo, cam = cm_viewport()
            self.data = self.reader.read(cam, self.o)
            self.error = ""
        except Exception as e:
            if str(e) != self.error:
                self.error = str(e); print(f"[Camera Monitor] {e}")
            self.hide(); return
        if geo[2] < 120 or (cam is None and self.data.get("kmh") is None):
            self.hide(); return
        r = QtCore.QRect(*(int(round(v)) for v in geo))
        if self.geometry() != r: self.setGeometry(r)
        if not self.isVisible(): self.show()
        self.update()

    def paintEvent(self, e):
        if not self.data: return
        p = QtGui.QPainter(self)
        CamHud(self.o).paint(p, cm_image_rect(self.width(), self.height(), bool(self.data.get("camera"))), self.data)
        p.end()


def cm_image_rect(w, h, camera=True):
    """Where the rendered frame is inside the viewport (Safe Frames on)."""
    if not camera: return 0.0, 0.0, float(w), float(h)
    try:
        aspect = rt.renderWidth * float(rt.renderPixelAspect) / rt.renderHeight
    except Exception:
        aspect = 16 / 9.0
    return cm_fit(w, h, aspect)


# ── window ───────────────────────────────────────────────────────────────────
class CameraMonitorDialog(StmToolDialog):
    CFG = os.path.join(PIPE_DIR, "cameramonitor.json")
    OVERLAY = None                                           # one for the session; stays when the window closes

    def __init__(self, parent=None):
        super().__init__(G_MONITOR, "Camera Monitor",
                         "The data of an on-set monitor over the camera view, for previz — lens, tilt, roll, height, "
                         "frame lines and a speedometer. Nothing is added to the scene.", parent)
        live = CameraMonitorDialog.OVERLAY
        self.o = live.o if live is not None else self._load()
        c = self.card("Monitor")
        row = QtWidgets.QHBoxLayout()
        self.lbl_cam = self.label("", "value_big"); row.addWidget(self.lbl_cam, 1)
        self.lbl_sub = self.label("", "value"); row.addWidget(self.lbl_sub)
        c.addLayout(row)

        c = self.card("Show")
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(18); grid.setVerticalSpacing(6)
        self.chk = {}
        for i, (key, text, default) in enumerate(CM_SHOW):
            cb = QtWidgets.QCheckBox(text); cb.setChecked(bool(self.o.setdefault(key, default)))
            cb.toggled.connect(lambda v, k=key: self._set(k, v))
            self.chk[key] = cb; grid.addWidget(cb, i // 2, i % 2)
        grid.setColumnStretch(2, 1)
        c.addLayout(grid)
        self.seg_units = SuperAttachDialog._segment(self, c, ["Metres · km/h", "Feet · mph"], 2 if self.o.get("imperial") else 1)
        self.seg_units.button(2).toggled.connect(lambda v: self._set("imperial", v))

        c = self.card("Frame lines")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.cb_ratio = QtWidgets.QComboBox()
        for t, r in CM_RATIOS: self.cb_ratio.addItem(t, r)
        self.cb_ratio.setCurrentIndex(max(0, [round(r, 3) for _, r in CM_RATIOS].index(round(self.o.get("ratio", 0), 3))
                                          if round(self.o.get("ratio", 0), 3) in [round(r, 3) for _, r in CM_RATIOS] else 0))
        self.cb_ratio.currentIndexChanged.connect(lambda i: self._set("ratio", self.cb_ratio.itemData(i)))
        self.sp_matte = QtWidgets.QSpinBox(); self.sp_matte.setRange(0, 100); self.sp_matte.setSuffix(" %")
        self.sp_matte.setValue(int(self.o.setdefault("matte", 50))); self.sp_matte.valueChanged.connect(lambda v: self._set("matte", v))
        row.addWidget(self.label("Ratio", "field_lbl")); row.addWidget(self.cb_ratio); row.addSpacing(10)
        row.addWidget(self.label("Darken outside", "field_lbl")); row.addWidget(self.sp_matte); row.addStretch()
        c.addLayout(row)

        c = self.card("Speedometer")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.lbl_obj = self.label("", "value_big"); row.addWidget(self.lbl_obj, 1)
        b = QtWidgets.QPushButton("Use selected"); b.setAutoDefault(False)
        b.setToolTip("The object that moves: a car's body control or main helper"); b.clicked.connect(lambda: self._use("object"))
        row.addWidget(b); row.addWidget(self.flat_button("Clear", lambda: self._set("object", 0)))
        c.addLayout(row)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.cb_nose = QtWidgets.QComboBox(); self.cb_nose.addItems(CM_NOSE)
        self.cb_nose.setCurrentText(self.o.setdefault("nose", "-Y"))
        self.cb_nose.setToolTip("The object's local axis that points to its front. The drift angle is measured from it")
        self.cb_nose.currentTextChanged.connect(lambda t: self._set("nose", t))
        row.addWidget(self.label("Front axis", "field_lbl")); row.addWidget(self.cb_nose)
        row.addWidget(self.flat_button("Find top speed", self._peak, "Reads the whole scene range and fixes the dial's scale to it"))
        self.lbl_peak = self.label("", "value"); row.addWidget(self.lbl_peak); row.addStretch()
        c.addLayout(row)

        c = self.card("Height")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.lbl_ground = self.label("", "value"); row.addWidget(self.lbl_ground, 1)
        b = QtWidgets.QPushButton("From selected ground"); b.setAutoDefault(False); b.clicked.connect(lambda: self._use("ground"))
        row.addWidget(b); row.addWidget(self.flat_button("World zero", lambda: self._set("ground", 0)))
        c.addLayout(row)

        self.body.addStretch()
        self.info = self.label("", "result"); self.info.setWordWrap(True); self.foot.addWidget(self.info, 1)
        self.foot.addWidget(self.flat_button("Save review…", self._review, "Images of the scene range with the monitor on them"))
        self.btn_on = self.main_button("", self._toggle); self.foot.addWidget(self.btn_on)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._refresh); self._timer.start(400)
        self._refresh()
        self.resize(500, self.sizeHint().height())

    # ── state ──
    def _load(self):
        try:
            with open(self.CFG, encoding="utf-8") as f:
                o = json.load(f)
        except Exception:
            o = {}
        return {k: v for k, v in o.items() if self._keep(k)}

    @staticmethod
    def _keep(key):
        """The object, the ground… belong to a scene: they aren't saved."""
        return not key.startswith(("_", "object", "ground", "peak", "clip"))

    def _save(self):
        try:
            os.makedirs(PIPE_DIR, exist_ok=True)
            with open(self.CFG, "w", encoding="utf-8") as f:
                json.dump({k: v for k, v in self.o.items() if self._keep(k)}, f, indent=2)
        except Exception:
            pass

    def _set(self, key, value):
        self.o[key] = value
        if key == "object": self.o["peak"] = 0
        self._save(); self._refresh()

    def _use(self, key):
        sel = list(rt.selection)
        if not sel:
            self.info.setText("Select the object first"); return
        self.info.setText("")
        self.o[key + "_name"] = str(sel[0].name)
        self._set(key, int(sel[0].inode.handle))

    def _refresh(self):
        ov = CameraMonitorDialog.OVERLAY
        on = ov is not None and ov.timer.isActive()
        self.btn_on.setText("Turn off" if on else "Turn on")
        try:
            cam = rt.viewport.getCamera()
        except Exception:
            cam = None
        self.lbl_cam.setText(str(cam.name) if cam is not None else "The active viewport isn't a camera")
        self.lbl_sub.setText("on" if on else "off")
        for key, lbl, none in (("object", self.lbl_obj, "No object"), ("ground", self.lbl_ground, "Measured from world zero")):
            n = CamReader.named(self.o, key)
            lbl.setText(str(n.name) if n is not None else none)
        pk = self.o.get("peak")
        self.lbl_peak.setText("" if not pk else f"top {pk * (0.621371 if self.o.get('imperial') else 1):.0f} {'mph' if self.o.get('imperial') else 'km/h'}")
        if on and ov.error: self.info.setText("Couldn't read the viewport: " + ov.error)

    # ── actions ──
    def _toggle(self):
        ov = CameraMonitorDialog.OVERLAY
        if ov is not None and ov.timer.isActive():
            ov.stop()
            if self.o.pop("_safe", None) is False: rt.displaySafeFrames = False
        else:
            if ov is None:
                ov = CameraMonitorDialog.OVERLAY = CamOverlay(self.parent(), self.o)
            # the frame lines need the render's framing in the viewport
            if not bool(rt.displaySafeFrames):
                self.o["_safe"] = False
                rt.displaySafeFrames = True
            ov.start()
        self._refresh()

    @staticmethod
    def _range():
        return int(round(float(rt.animationRange.start.frame))), int(round(float(rt.animationRange.end.frame)))

    def _peak(self):
        n = CamReader.named(self.o, "object")
        if n is None:
            self.info.setText("Set the object first"); return
        a, b = self._range()
        fps, mpu, best, at = float(rt.frameRate), CamReader(self.parent()).unit_m(), 0.0, a
        pos = []
        for f in range(a, b + 1):
            with pymxs.attime(f):
                pos.append(CamReader._v(n.transform.row4))
        for i in range(1, len(pos)):
            k = cm_speed(pos[i - 1], pos[i], 1, fps, mpu)
            if k > best: best, at = k, a + i
        self._set("peak", best)
        self.info.setText(f"Top speed at frame {at}" if best > 0.01 else "It doesn't move in this range")

    def _review(self):
        """Every frame of the scene range as the viewport shows it, cropped to the frame, with the monitor on top."""
        geo, cam = cm_viewport()
        if cam is None:
            self.info.setText("Look through the camera first"); return
        tb = self.parent()
        start = ""
        try:
            start = tb._snapshot_dir() or ""
        except Exception:
            pass
        base = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder for the review images", start if os.path.isdir(start) else "")
        if not base: return
        name = re.sub(r'[\\/:*?"<>|]+', "_", os.path.splitext(str(rt.maxFileName or ""))[0] or "scene") + "_monitor"
        out = os.path.join(base, next_version_folder(base, name))
        self.save_review(cam, out, os.path.basename(out))

    def save_review(self, cam, out, name):
        a, b = self._range()
        os.makedirs(out, exist_ok=False)
        ov = CameraMonitorDialog.OVERLAY
        was_on = ov is not None and ov.timer.isActive()
        if was_on: ov.stop()
        keep, safe = float(rt.sliderTime.frame), bool(rt.displaySafeFrames)
        rt.displaySafeFrames = True
        prog = QtWidgets.QProgressDialog("Saving the review…", "Cancel", a, b + 1, self); prog.setMinimumDuration(0)
        prog.setWindowModality(QtCore.Qt.WindowModal)
        tmp = os.path.join(tempfile.gettempdir(), f"studio_monitor_{os.getpid()}.png")
        reader, hud, done, err = CamReader(self.parent()), CamHud(self.o), 0, ""
        try:
            for f in range(a, b + 1):
                prog.setValue(f)
                QtWidgets.QApplication.processEvents()
                if prog.wasCanceled(): err = "cancelled"; break
                rt.sliderTime = f
                rt.redrawViews()
                if os.path.exists(tmp): os.remove(tmp)
                img = QtGui.QImage(tmp) if capture_viewport_to_file(tmp) else QtGui.QImage()
                if img.isNull(): err = f"the viewport couldn't be captured at frame {f}"; break
                x, y, w, h = cm_image_rect(img.width(), img.height())
                img = img.copy(int(round(x)), int(round(y)), int(w) // 2 * 2, int(h) // 2 * 2).convertToFormat(QtGui.QImage.Format_RGB32)
                d = reader.read(cam, self.o); d["rec"] = True
                p = QtGui.QPainter(img); hud.paint(p, (0, 0, img.width(), img.height()), d); p.end()
                if not img.save(os.path.join(out, f"{name}.{f:04d}.jpg"), "JPG", 93):
                    err = "couldn't write in that folder"; break
                done += 1
        except Exception as e:
            err = str(e)
        finally:
            prog.close()
            rt.sliderTime = keep
            rt.displaySafeFrames = safe
            try: os.remove(tmp)
            except OSError: pass
            if was_on: ov.start()
        self.info.setText(f"{done} images in {os.path.basename(out)}" + (f"  ·  {err}" if err else ""))
        if done and hasattr(self.parent(), "_set_status"):
            self.parent()._set_status("Review saved", "#70aa70" if not err else "#d4a017", out)
        return done

    def closeEvent(self, e):
        self._save()
        super().closeEvent(e)
