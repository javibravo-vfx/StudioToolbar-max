# -*- coding: utf-8 -*-
"""
Camera Monitor — window of the Studio Toolbar for 3ds Max (TOOLS ▾ › Camera Monitor).

The data of an on-set monitor over the camera view, for previz: laid out like a digital cinema camera's output: the image in a
white frame and the data around it (fps, shutter, ND, EI and white balance above; roll, tilt, lens, focus and stop on the
left; height, distance and speed on the right; timecode, standby / rec and clip below), with a speedometer.
Two ways: a window of its own that shows the viewport's image inside the frame (for the second screen), or a click-through
layer on the viewport. Nothing is added to the scene and the camera isn't touched. The review images use the same drawing.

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
CM_SHOW = (("camera", "Lens and exposure", True), ("angles", "Pan · tilt · roll", True), ("level", "Roll scale", True),
           ("height", "Height", True), ("time", "Timecode and frame", True), ("speed", "Speed and drift", True),
           ("dial", "Speedometer dial", True), ("camspeed", "Camera speed", False), ("cross", "Center cross", False),
           ("thirds", "Thirds", False), ("safe", "Safe areas 90 / 80", False))
# what the camera in Max doesn't say can be typed: (key, label, hint)
CM_TYPED = (("letter", "Camera", "A"), ("nd", "ND", "Clear"), ("shutter", "Shutter °", "auto"),
            ("ei", "EI", "auto"), ("wb", "WB", "auto"))
CM_SIDE, CM_TOP, CM_FOOT = 0.057, 0.050, 0.046               # the bands around the image, as a part of its width


def cm_bands(iw, ih):
    """(unit, side, top, foot) in pixels for an image of that size. A tall image takes its unit from its height."""
    u = max(iw, ih * 0.8)
    return u, u * CM_SIDE, u * CM_TOP, u * CM_FOOT


def cm_canvas(iw, ih):
    """Size of the whole monitor around an image, even, and where the image goes: (w, h, x, y)."""
    _, sd, tp, ft = cm_bands(iw, ih)
    x, y = int(round(sd)), int(round(tp))
    return iw + 2 * x, (ih + y + int(round(ft))) // 2 * 2, x, y


def cm_place(w, h, aspect):
    """The image rectangle, with that aspect, so image and bands fill w × h."""
    cw, ch, _, _ = (float(v) for v in cm_canvas(10000, int(round(10000 / aspect))))
    k = min(w / cw, h / ch)
    iw, ih = 10000 * k, 10000 / aspect * k
    _, sd, tp, _ = cm_bands(iw, ih)
    return (w - cw * k) / 2 + sd, (h - ch * k) / 2 + tp, iw, ih


def cm_ratio_name(a):
    for t, r in (("16:9", 16 / 9.0), ("17:9", 256 / 135.0), ("4:3", 4 / 3.0), ("3:2", 1.5), ("6:5", 1.2), ("1:1", 1.0), ("9:16", 9 / 16.0), ("4:5", 0.8)):
        if abs(a - r) < 0.006: return t
    return f"{a:.2f}"


# ── drawing ──────────────────────────────────────────────────────────────────
class CamHud:
    """Paints the monitor. `d`: the data; `o`: the options."""
    INK, OK, REC, BAND, BOX = "#f1f2f2", "#4fc46a", "#ff4338", "#20242b", "#d4d8d6"

    def __init__(self, options):
        self.o = options

    def _font(self, px, bold=False, mono=False):
        f = QtGui.QFont("Consolas" if mono else "Arial")
        f.setStyleHint(QtGui.QFont.Monospace if mono else QtGui.QFont.SansSerif)
        f.setPixelSize(max(6, int(round(px))))
        f.setBold(bold)
        return f

    def _wide(self, text, px, mono=False, bold=False):
        return QtGui.QFontMetricsF(self._font(px, bold, mono)).horizontalAdvance(text)

    def _text(self, p, x, y, text, px, color=None, align="l", mono=False, bold=False):
        """On its baseline, with a thin dark edge so it also reads when a band lies over the image."""
        w = self._wide(text, px, mono, bold)
        x -= w if align == "r" else w / 2.0 if align == "c" else 0
        path = QtGui.QPainterPath(); path.addText(QtCore.QPointF(x, y), self._font(px, bold, mono), text)
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 120), max(1.0, px * 0.1), QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
        p.setBrush(QtCore.Qt.NoBrush); p.drawPath(path)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(color or self.INK)); p.drawPath(path)
        return w

    @staticmethod
    def _line(p, x0, y0, x1, y1, color, width):
        p.setPen(QtGui.QPen(QtGui.QColor(color), width, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap))
        p.drawLine(QtCore.QPointF(x0, y0), QtCore.QPointF(x1, y1))

    def paint(self, p, outer, image, d):
        """outer: all there is to draw on; image: where the frame is inside it. The bands go outside the image as far as
        there is room, and over its edges where there isn't."""
        ox, oy, ow, oh = outer
        x, y, w, h = image
        if ow < 160 or oh < 90 or w < 100 or h < 50: return
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing, True); p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        p.setClipRect(QtCore.QRectF(ox, oy, ow, oh))
        if not d.get("camera"):                              # not a camera's view: only the speedometer
            if d.get("kmh") is not None: self._dial(p, (ox, oy, ow, oh), max(ow, oh * 0.8), d)
            p.restore(); return
        U, sd, tp, ft = cm_bands(w, h)
        l, t = max(ox, x - sd), max(oy, y - tp)              # the monitor…
        r, b = min(ox + ow, x + w + sd), min(oy + oh, y + h + ft)
        il, it, ir, ib = max(x, l + sd), max(y, t + tp), min(x + w, r - sd), min(y + h, b - ft)   # …and its window
        inner = (il, it, ir - il, ib - it)
        bands = QtGui.QPainterPath(); bands.addRect(QtCore.QRectF(l, t, r - l, b - t))
        hole = QtGui.QPainterPath(); hole.addRect(QtCore.QRectF(*inner)); bands = bands.subtracted(hole)
        img = QtGui.QPainterPath(); img.addRect(QtCore.QRectF(x, y, w, h))
        solid, over = QtGui.QColor(self.BAND), QtGui.QColor(self.BAND); over.setAlpha(205)
        p.fillPath(bands.subtracted(img), solid); p.fillPath(bands.intersected(img), over)
        p.setClipRect(QtCore.QRectF(*inner)); self._frame_lines(p, image, U, d)
        if self.o.get("speed", True) and self.o.get("dial", True) and d.get("kmh") is not None: self._dial(p, inner, U, d)
        if self.o.get("level", True): self._roll_scale(p, inner, U, d)
        p.setClipRect(QtCore.QRectF(ox, oy, ow, oh))
        p.setPen(QtGui.QPen(QtGui.QColor(self.INK), max(1.2, U * 0.0022))); p.setBrush(QtCore.Qt.NoBrush)
        p.drawRect(QtCore.QRectF(*inner))
        pad = U * 0.006
        self._top(p, l + pad, r - pad, it - tp * 0.30, U, d)
        self._foot(p, l + pad, r - pad, ib + ft * 0.70, U, d)
        self._column(p, l + pad, il - pad, it, ib, U, self._left(d), "r")
        self._column(p, ir + pad, r - pad, it, ib, U, self._right(d), "c")
        p.restore()

    # inside the image: frame lines, thirds, safe areas, cross
    def _frame_lines(self, p, image, U, d):
        x, y, w, h = image
        ratio, matte = float(self.o.get("ratio", 0) or 0), float(self.o.get("matte", 25))
        a, b, fw, fh = x, y, w, h
        thin = max(1.0, U * 0.0009)
        p.setBrush(QtCore.Qt.NoBrush)
        if ratio and abs(ratio - w / h) > 0.01:
            fx, fy, fw, fh = cm_fit(w, h, ratio)
            a, b = x + fx, y + fy
            if matte > 0:
                out = QtGui.QPainterPath(); out.addRect(QtCore.QRectF(x, y, w, h))
                hole = QtGui.QPainterPath(); hole.addRect(QtCore.QRectF(a, b, fw, fh))
                p.fillPath(out.subtracted(hole), QtGui.QColor(20, 24, 32, int(matte * 2.55)))
            bold = max(1.2, U * 0.0022)
            if fx < 0.5:
                for yy in (b, b + fh): self._line(p, x, yy, x + w, yy, self.INK, bold)
            else:
                for xx in (a, a + fw): self._line(p, xx, y, xx, y + h, self.INK, bold)
        soft = QtGui.QColor(255, 255, 255, 105)
        if self.o.get("thirds"):
            for i in (1, 2):
                self._line(p, a + fw * i / 3, b, a + fw * i / 3, b + fh, soft, thin)
                self._line(p, a, b + fh * i / 3, a + fw, b + fh * i / 3, soft, thin)
        if self.o.get("safe"):
            p.setBrush(QtCore.Qt.NoBrush); p.setPen(QtGui.QPen(soft, thin, QtCore.Qt.DashLine))
            for k in (0.9, 0.8): p.drawRect(QtCore.QRectF(a + fw * (1 - k) / 2, b + fh * (1 - k) / 2, fw * k, fh * k))
        if self.o.get("cross"):
            cx, cy, s = x + w / 2, y + h / 2, U * 0.009
            self._line(p, cx - s, cy, cx + s, cy, self.INK, thin * 1.4); self._line(p, cx, cy - s, cx, cy + s, self.INK, thin * 1.4)

    def _roll_scale(self, p, inner, U, d):
        """Scale at the bottom of the image, a mark per degree: grey is level, white is the camera's roll."""
        x, y, w, h = inner
        half = min(U * 0.23, w * 0.42); cx, yy = x + w / 2, y + h - U * 0.0215
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(20, 24, 32, 110)); p.drawRect(QtCore.QRectF(cx - half * 1.05, yy - U * 0.004, half * 2.1, U * 0.020))
        for i in range(-10, 11):
            if i: self._line(p, cx + half * i / 10, yy + U * 0.003, cx + half * i / 10, yy + U * 0.010, self.INK, max(1.0, U * 0.001))
        self._line(p, cx, yy, cx, yy + U * 0.013, "#8d9294", max(2.0, U * 0.0042))
        k = max(-10.0, min(10.0, d["roll"])) / 10
        self._line(p, cx + half * k, yy, cx + half * k, yy + U * 0.013, self.OK if abs(d["roll"]) < 0.25 else self.INK, max(2.0, U * 0.0042))

    # around the image
    def _spread(self, p, cells, x0, x1, y, px):
        """Cells [(text, colour, mono)] from edge to edge, the last one against the right; smaller if they don't fit."""
        cells = [c for c in cells if c and c[0]]
        if not cells: return
        ws = [self._wide(t, px, m) for t, _, m in cells]
        need = sum(ws) + px * 0.9 * (len(cells) - 1)
        if need > x1 - x0:
            px *= (x1 - x0) / need * 0.99; ws = [self._wide(t, px, m) for t, _, m in cells]
        gap = (x1 - x0 - sum(ws)) / max(1, len(cells) - 1)
        for (t, c, m), cw in zip(cells, ws):
            self._text(p, x0, y, t, px, c, mono=m); x0 += cw + gap

    def _top(self, p, x0, x1, y, U, d):
        px = U * 0.0205
        w = self._text(p, x0, y, d["letter"], px * 1.35, bold=True)
        cells = [(f"{d['fps']} FPS", None, False)]
        if self.o.get("camera", True):
            if d.get("shutter"): cells.append(("⊿" + d["shutter"], None, False))
            if d.get("nd"): cells.append((f"ND {d['nd']}", None, False))
            if d.get("ei"): cells.append((f"{d['ei']} EI", None, False))
            if d.get("wb"): cells.append((d["wb"], None, False))
        if self.o.get("time", True): cells.append((f"FRAME {d['frame']}", None, False))
        self._spread(p, cells, x0 + max(w + px, U * CM_SIDE), x1 - U * 0.012, y, px)

    def _foot(self, p, x0, x1, y, U, d):
        rec = d.get("rec")
        cells = [(d["tc"], None, True)] if self.o.get("time", True) else []
        clip, px = d.get("clip") or "", U * 0.0195
        if clip:
            clip = QtGui.QFontMetricsF(self._font(px * 0.9)).elidedText(clip, QtCore.Qt.ElideMiddle, max(U * 0.12, (x1 - x0) * 0.34))
        cells += [(clip, None, False), ("● Rec" if rec else "Stby", self.REC if rec else self.OK, False), (d["camera"], None, False)]
        if self.o.get("time", True) and d.get("left"): cells.append((d["left"], None, False))
        self._spread(p, cells, x0, x1, y, px)

    def _left(self, d):
        g = [[("box", d["size"]), ("box", d["ratio"])]]
        if self.o.get("camera", True) and d.get("film"): g.append([("text", "Film"), ("box", d["film"])])
        if self.o.get("angles", True):
            g.append([("text", "R:" + ("-" if d["roll"] < 0 else "+")), ("mono", f"{abs(d['roll']):.1f}"),
                      ("text", "T:" + ("-" if d["tilt"] < 0 else "+")), ("mono", f"{abs(d['tilt']):.1f}"),
                      ("text", "Pan"), ("mono", f"{d['pan']:.1f}")])
        if self.o.get("camera", True):
            lens = []
            for v, unit in (d.get("lens"), d.get("focus")):
                if v: lens += [("start", v), ("text", unit)]
            if d.get("iris"): lens.append(("mono", d["iris"]))
            if lens: g.append(lens)
        return g

    def _right(self, d):
        g = []
        if self.o.get("height", True): g.append([("text", "Height"), ("box", d["height"])])
        if d.get("distance"): g.append([("text", "Subject"), ("box", d["distance"])])
        if self.o.get("speed", True) and not self.o.get("dial", True) and d.get("kmh") is not None:
            g.append([("text", d["speed_unit"]), ("box", f"{d['speed']:.0f}")])
            g.append([("text", "Drift"), ("box", self.drift(d))])
        if self.o.get("camspeed") and d.get("camspeed"): g.append([("text", "Cam " + d["speed_unit"]), ("box", d["camspeed"])])
        return g

    @staticmethod
    def drift(d):
        v = d.get("drift")
        return "–" if v is None else f"{abs(v):.0f}°" + ("" if abs(v) < 0.5 else " R" if v > 0 else " L")

    def _column(self, p, x0, x1, y0, y1, U, groups, align):
        """Groups of short lines, spread down a side band. box: dark on a light plate; start: against the left edge."""
        if not groups: return
        lh, gap = U * 0.0225, U * 0.0225
        lines = sum(len(g) for g in groups)
        k = min(1.0, (y1 - y0) * 0.97 / (lines * lh + (len(groups) - 1) * gap * 0.45))
        lh *= k; px = lh * 0.80
        free = (y1 - y0) - lines * lh
        step = min(free / max(1, len(groups) - 1), U * 0.055) if len(groups) > 1 else 0
        y = y0 + (min(U * 0.008, free) if align == "r" else max(0.0, (free - step * (len(groups) - 1)) / 2))
        for g in groups:
            for kind, text in g:
                mono, size = kind in ("mono", "start"), px
                w = self._wide(text, size, mono)
                if w > (x1 - x0) * 0.97: size *= (x1 - x0) * 0.97 / w
                base = y + lh * 0.5 + size * 0.36
                if kind == "box":
                    p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(self.BOX)); p.drawRect(QtCore.QRectF(x0, y + lh * 0.04, x1 - x0, lh * 0.92))
                    path = QtGui.QPainterPath(); fw = self._wide(text, size)
                    path.addText(QtCore.QPointF((x0 + x1 - fw) / 2, base), self._font(size), text)
                    p.setBrush(QtGui.QColor("#23272c")); p.drawPath(path)
                elif kind == "start" : self._text(p, x0, base, text, size, mono=True)
                elif align == "c": self._text(p, (x0 + x1) / 2, base, text, size, align="c", mono=mono)
                else: self._text(p, x1, base, text, size, align="r", mono=mono)
                y += lh
            y += step

    def _dial(self, p, inner, U, d):
        """Speedometer at the bottom right of the image, with the object from above and the way it really goes."""
        x, y, w, h = inner
        u = min(U / 1920.0, h / 560.0)
        R = 84 * u
        cx, cy = x + w - 26 * u - R, y + h - 58 * u - R
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(16, 19, 24, 165)); p.drawEllipse(QtCore.QPointF(cx, cy), R * 1.12, R * 1.12)
        top, sp = float(d["dial"]), d["speed"]
        box = QtCore.QRectF(cx - R * 0.95, cy - R * 0.95, R * 1.9, R * 1.9)
        p.setBrush(QtCore.Qt.NoBrush)
        for color, k in ((QtGui.QColor(255, 255, 255, 60), 1.0), (QtGui.QColor(self.INK), max(0.0, min(1.0, sp / top)))):
            p.setPen(QtGui.QPen(color, 6 * u, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap)); p.drawArc(box, 225 * 16, int(-270 * k * 16))
        for i in range(7):
            a = math.radians(225 - 45 * i); c, s = math.cos(a), -math.sin(a)
            self._line(p, cx + c * R * 0.74, cy + s * R * 0.74, cx + c * R * 0.84, cy + s * R * 0.84, "#a9b0b3", max(1.0, 1.6 * u))
        self._text(p, cx, cy + 13 * u, f"{sp:.0f}", 54 * u, align="c", bold=True)
        self._text(p, cx, cy + 35 * u, d["speed_unit"], 17 * u, align="c")
        self._text(p, cx, cy + R * 0.90, f"0 – {top:.0f}", 13 * u, "#a9b0b3", align="c")
        bx, by = cx - R * 1.12 - 50 * u, cy + 8 * u
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 150), 1)); p.setBrush(QtGui.QColor(241, 242, 242, 220))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(bx + a * u, by + b * u) for a, b in ((-12, 26), (12, 26), (12, -16), (6, -27), (-6, -27), (-12, -16))]))
        drift = d.get("drift")
        if drift is not None:
            col = "#f0b94a" if abs(drift) > 8 else self.OK
            p.save(); p.translate(bx, by); p.rotate(drift)
            self._line(p, 0, 0, 0, -44 * u, col, max(2.0, 3.2 * u))
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(col))
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(0, -56 * u), QtCore.QPointF(-7 * u, -42 * u), QtCore.QPointF(7 * u, -42 * u)]))
            p.restore()
        self._text(p, bx, by + 56 * u, self.drift(d), 22 * u, align="c")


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

    def _exposure(self, cam, o):
        """What the camera itself knows; what it doesn't, as typed in the window. Nothing is made up."""
        g = lambda n, dflt=None: self.tb._g(cam, n, dflt)
        num = lambda v: None if v is None else float(v)
        fov, film = self.tb._cam_lens(cam)
        focal = film / (2.0 * math.tan(math.radians(fov) / 2.0))
        if not g("specify_fov"):                             # the lens as set, like a real monitor: no zoom, breathing or overscan in it
            focal = num(g("focal_length_mm", g("focal_length"))) or focal
        d = {"lens": (f"{focal:.0f}" if abs(focal - round(focal)) < 0.05 else f"{focal:.1f}", "mm"), "film": f"{film:.1f}"}
        phys, vray = g("film_width_mm") is not None, g("film_width") is not None
        try:
            if phys or vray:
                if num(g("f_number")): d["iris"] = f"f{num(g('f_number')):.1f}"
                iso, fps, deg = num(g("iso", g("ISO"))), float(rt.frameRate), None
                if phys and num(g("shutter_length_seconds")):
                    deg = num(g("shutter_length_seconds")) * fps * 360.0
                elif vray and int(g("type", 0) or 0) == 1 and num(g("shutter_angle")):
                    deg = num(g("shutter_angle"))
                elif vray and int(g("type", 0) or 0) == 0 and num(g("shutter_speed")):
                    deg = 360.0 * fps / num(g("shutter_speed"))
                if deg: d["shutter"] = f"{deg:.1f}"
                if iso: d["ei"] = f"{iso:.0f}"
                kelvin = num(g("white_balance_kelvin")) if phys and int(g("white_balance_type", 0) or 0) == 1 else None
                if kelvin: d["wb"] = f"{kelvin:.0f}K"
        except Exception as e:
            print(f"[Camera Monitor] exposure: {e}")
        for k in ("shutter", "ei", "wb"):
            if str(o.get("t_" + k) or "").strip(): d[k] = str(o["t_" + k]).strip()
        d["nd"] = str(o.get("t_nd") or "").strip() or "Clear"
        d["letter"] = (str(o.get("t_letter") or "").strip() or "A")[:2]
        return d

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
        def length(v):
            v = v * mpu / (0.3048 if imperial else 1.0)
            return f"{v:.0f}" if abs(v) >= 100 else f"{v:.1f}" if imperial or abs(v) >= 10 else f"{v:.2f}"
        lu = "ft" if imperial else "m"
        dist = lambda v: f"{length(v)} {lu}"
        speed = (lambda k: k * 0.621371) if imperial else (lambda k: k)
        unit = "mph" if imperial else "km/h"
        name = os.path.splitext(str(rt.maxFileName or ""))[0]
        d = {"camera": None, "speed_unit": unit, "frame": int(round(frame)), "fps": f"{fps:.2f}",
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
            d.update(self._exposure(cam, o))
            f = self._focus(cam)
            d["focus"] = (length(f), lu) if f else (None, None)
            rw, rh = int(rt.renderWidth), int(rt.renderHeight)
            d["size"] = f"{rw / 1000.0:.1f}K"
            d["ratio"] = cm_ratio_name(rw * float(rt.renderPixelAspect or 1) / rh)
            last = float(rt.animationRange.end.frame)
            d["left"] = f"{max(0.0, (last - frame) / fps):.1f} s left"
            z = self._ground_z(pos, o)
            d["height"] = "–" if z is None else dist(pos[2] - z)
            if o.get("camspeed"):
                a, b, n = self.motion(cam, frame)
                d["camspeed"] = f"{speed(cm_speed(a, b, n, fps, mpu)):.1f}"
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


class CamView(QtWidgets.QWidget):
    """What both outputs share: a clock that reads the scene and asks for a repaint."""
    def __init__(self, parent, flags, toolbar, options):
        super().__init__(parent, flags)
        for w in QtWidgets.QApplication.topLevelWidgets():   # one left by a toolbar loaded before
            if w is not self and w.objectName() == "StudioCameraMonitor":
                try: w.stop()
                except Exception: w.hide()
                w.deleteLater()
        self.setObjectName("StudioCameraMonitor")
        self.reader, self.o, self.data, self.error = CamReader(toolbar), options, {}, ""
        self.timer = QtCore.QTimer(self); self.timer.setInterval(40); self.timer.timeout.connect(self.tick)

    def start(self):
        self.timer.start(); self.tick()

    def stop(self):
        self.timer.stop(); self.hide()

    def read(self):
        """The viewport's place and its data; None when it can't be read (the reason, once, in the Listener)."""
        try:
            geo, cam = cm_viewport()
            self.data = self.reader.read(cam, self.o)
            self.error = ""
            return geo
        except Exception as e:
            if str(e) != self.error:
                self.error = str(e); print(f"[Camera Monitor] {e}")
            return None


class CamOverlay(CamView):
    """Transparent, click-through layer over the active viewport."""
    def __init__(self, toolbar, options):
        super().__init__(GetQMaxMainWindow(), QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint
                         | QtCore.Qt.WindowTransparentForInput | QtCore.Qt.WindowDoesNotAcceptFocus, toolbar, options)
        for a in (QtCore.Qt.WA_TranslucentBackground, QtCore.Qt.WA_TransparentForMouseEvents, QtCore.Qt.WA_ShowWithoutActivating):
            self.setAttribute(a, True)

    def tick(self):
        geo = self.read()
        if geo is None or geo[2] < 120 or (not self.data.get("camera") and self.data.get("kmh") is None):
            self.hide(); return
        r = QtCore.QRect(*(int(round(v)) for v in geo))
        if self.geometry() != r: self.setGeometry(r)
        if not self.isVisible(): self.show()
        self.update()

    def paintEvent(self, e):
        if not self.data: return
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        CamHud(self.o).paint(p, (0, 0, w, h), cm_image_rect(w, h, bool(self.data.get("camera"))), self.data)
        p.end()


class CamWindow(CamView):
    """The monitor as a window: the viewport's image, smaller, with the data around it. It copies what the screen shows of
    the viewport, so the viewport has to stay in sight. Double click: full screen."""
    def __init__(self, toolbar, options):
        super().__init__(GetQMaxMainWindow(), QtCore.Qt.Window, toolbar, options)
        self.setWindowTitle("Camera Monitor")
        self.setStyleSheet("background: #0d0f12;")
        self.setMinimumSize(420, 260)
        g = options.get("window")
        if isinstance(g, list) and len(g) == 4 and any(s.geometry().intersects(QtCore.QRect(*g)) for s in QtGui.QGuiApplication.screens()):
            self.setGeometry(*g)
        else:
            self.resize(1120, 660)
        self.shot, self.note = None, ""

    def start(self):
        self.show()
        super().start()

    @staticmethod
    def grab_screen(geo):
        """What the screen shows in that rectangle (Qt units)."""
        c = QtCore.QPoint(int(geo[0] + geo[2] / 2), int(geo[1] + geo[3] / 2))
        s = QtGui.QGuiApplication.screenAt(c) or QtGui.QGuiApplication.primaryScreen()
        o = s.geometry()
        return s.grabWindow(0, int(round(geo[0] - o.x())), int(round(geo[1] - o.y())), int(round(geo[2])), int(round(geo[3])))

    def tick(self):
        if not self.isVisible():
            self.timer.stop(); return
        if self.isMinimized(): return
        geo = self.read()
        if geo is None: self.note = "The viewport can't be read"
        elif not self.data.get("camera"): self.note = "Look through a camera in the active viewport"
        else:
            x, y, w, h = cm_image_rect(geo[2], geo[3])
            self.shot, self.note = self.grab_screen((geo[0] + x, geo[1] + y, w, h)), ""
        self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor("#0d0f12"))
        if self.note or self.shot is None or self.shot.isNull():
            p.setPen(QtGui.QColor("#9a9a9a")); p.drawText(self.rect(), QtCore.Qt.AlignCenter, self.note)
        else:
            img = cm_place(w, h, cm_aspect())
            p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
            p.drawPixmap(QtCore.QRectF(*img), self.shot, QtCore.QRectF(self.shot.rect()))
            CamHud(self.o).paint(p, (0, 0, w, h), img, self.data)
        p.end()

    def mouseDoubleClickEvent(self, e):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key_Escape and self.isFullScreen(): self.showNormal()
        else: super().keyPressEvent(e)

    def hideEvent(self, e):
        if not self.isFullScreen() and not self.isMinimized():
            g = self.geometry(); self.o["window"] = [g.x(), g.y(), g.width(), g.height()]
        super().hideEvent(e)

    def closeEvent(self, e):
        self.timer.stop()
        if self.o.pop("_safe", None) is False: rt.displaySafeFrames = False
        super().closeEvent(e)


def cm_aspect():
    try:
        return rt.renderWidth * float(rt.renderPixelAspect) / rt.renderHeight
    except Exception:
        return 16 / 9.0


def cm_image_rect(w, h, camera=True):
    """Where the rendered frame is inside the viewport (Safe Frames on)."""
    return cm_fit(w, h, cm_aspect()) if camera else (0.0, 0.0, float(w), float(h))


# ── window ───────────────────────────────────────────────────────────────────
class CameraMonitorDialog(StmToolDialog):
    CFG = os.path.join(PIPE_DIR, "cameramonitor.json")
    OVERLAY = None                                           # one for the session; stays when the window closes

    def __init__(self, parent=None):
        super().__init__(G_MONITOR, "Camera Monitor",
                         "Your camera as seen on a set monitor, for previz: the image framed and its data around it. "
                         "The camera and the scene aren't touched.", parent)
        live = CameraMonitorDialog.OVERLAY
        self.o = live.o if live is not None else self._load()
        c = self.card("Monitor")
        row = QtWidgets.QHBoxLayout()
        self.lbl_cam = self.label("", "value_big"); row.addWidget(self.lbl_cam, 1)
        self.lbl_sub = self.label("", "value"); row.addWidget(self.lbl_sub)
        c.addLayout(row)
        self.seg_mode = SuperAttachDialog._segment(self, c, ["Its own window", "Over the viewport"], 2 if self.o.get("overlay") else 1)
        self.seg_mode.button(1).setToolTip("The whole image with the data around it. Good for the second screen; double click: full screen.\n"
                                           "Keep the viewport in sight: it shows what the screen shows")
        self.seg_mode.button(2).setToolTip("Click-through. The data goes around the image where the viewport has room, and over its edges where it doesn't")
        self.seg_mode.button(2).toggled.connect(self._mode)

        c = self.card("Show")
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(18); grid.setVerticalSpacing(6)
        self.chk = {}
        for i, (key, text, default) in enumerate(CM_SHOW):
            cb = QtWidgets.QCheckBox(text); cb.setChecked(bool(self.o.setdefault(key, default)))
            cb.toggled.connect(lambda v, k=key: self._set(k, v))
            self.chk[key] = cb; grid.addWidget(cb, i // 3, i % 3)
        grid.setColumnStretch(3, 1)
        c.addLayout(grid)
        self.seg_units = SuperAttachDialog._segment(self, c, ["Metres · km/h", "Feet · mph"], 2 if self.o.get("imperial") else 1)
        self.seg_units.button(2).toggled.connect(lambda v: self._set("imperial", v))

        c = self.card("Camera data")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        for key, text, hint in CM_TYPED:
            v = QtWidgets.QVBoxLayout(); v.setSpacing(2)
            v.addWidget(self.label(text, "field_lbl"))
            e = QtWidgets.QLineEdit(str(self.o.get("t_" + key) or "")); e.setPlaceholderText(hint)
            e.setToolTip("Empty: what the camera in Max has" if hint == "auto" else "")
            e.textChanged.connect(lambda t, k="t_" + key: self._set(k, t)); v.addWidget(e); row.addLayout(v)
        c.addLayout(row)

        c = self.card("Frame lines")
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8)
        self.cb_ratio = QtWidgets.QComboBox()
        for t, r in CM_RATIOS: self.cb_ratio.addItem(t, r)
        self.cb_ratio.setCurrentIndex(max(0, [round(r, 3) for _, r in CM_RATIOS].index(round(self.o.get("ratio", 0), 3))
                                          if round(self.o.get("ratio", 0), 3) in [round(r, 3) for _, r in CM_RATIOS] else 0))
        self.cb_ratio.currentIndexChanged.connect(lambda i: self._set("ratio", self.cb_ratio.itemData(i)))
        self.sp_matte = QtWidgets.QSpinBox(); self.sp_matte.setRange(0, 100); self.sp_matte.setSuffix(" %")
        self.sp_matte.setValue(int(self.o.setdefault("matte", 25))); self.sp_matte.valueChanged.connect(lambda v: self._set("matte", v))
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
    def _mode(self, overlay):
        self._set("overlay", overlay)
        if CameraMonitorDialog.OVERLAY is not None and CameraMonitorDialog.OVERLAY.timer.isActive():
            self._turn(False); self._turn(True)

    def _toggle(self):
        ov = CameraMonitorDialog.OVERLAY
        self._turn(not (ov is not None and ov.timer.isActive()))

    def _turn(self, on):
        ov = CameraMonitorDialog.OVERLAY
        if ov is not None:                                   # the window can also have been closed on its own
            ov.stop(); ov.deleteLater(); CameraMonitorDialog.OVERLAY = None
        if self.o.pop("_safe", None) is False: rt.displaySafeFrames = False
        if on:
            if not bool(rt.displaySafeFrames):               # the viewport has to show the render's framing
                self.o["_safe"] = False
                rt.displaySafeFrames = True
            ov = CameraMonitorDialog.OVERLAY = (CamOverlay if self.o.get("overlay") else CamWindow)(self.parent(), self.o)
            ov.start()
        self._save(); self._refresh()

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
        """Every frame of the scene range as the viewport shows it, cropped to the frame, with the monitor around it."""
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

    @staticmethod
    def compose(hud, img, d):
        """The image at its own size with the monitor around it."""
        w, h, x, y = cm_canvas(img.width(), img.height())
        out = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32); out.fill(QtGui.QColor(CamHud.BAND))
        p = QtGui.QPainter(out)
        p.drawImage(QtCore.QRect(x, y, img.width(), img.height()), img)
        hud.paint(p, (0, 0, w, h), (x, y, img.width(), img.height()), d); p.end()
        return out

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
                img = img.copy(int(round(x)), int(round(y)), int(w) // 2 * 2, int(h) // 2 * 2)
                d = reader.read(cam, self.o); d["rec"] = True
                img = self.compose(hud, img, d)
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
