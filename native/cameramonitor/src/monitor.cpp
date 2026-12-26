#include "monitor.hpp"
#include <algorithm>
#include <cmath>
#include <cwchar>
namespace monitor {
namespace {
constexpr double kDeg = 57.29577951308232, kWide = 16.0 / 9;
constexpr double kSide = 0.057, kTop = 0.050, kFoot = 0.046; // bands, as a part of the screen's width
struct Cell { std::wstring label, value; Ink ink = Ink::White; };
std::wstring num(double v, int decimals, bool sign = false) {
 if (std::abs(v) < 0.5 * std::pow(10.0, -decimals)) { v = 0; sign = false; } // no "-0.0"
 wchar_t b[64]; std::swprintf(b, 64, sign ? L"%+.*f" : L"%.*f", decimals, v); return b;
}
std::wstring length(double metres, bool imperial) {
 const double v = imperial ? metres / 0.3048 : metres;
 return num(v, std::abs(v) >= 100 ? 0 : imperial || std::abs(v) >= 10 ? 1 : 2) + (imperial ? L" ft" : L" m");
}
}
Angles angles(Vec r, Vec u, Vec b) {
 Angles a;
 a.tilt = std::asin(std::clamp(-b.z, -1.0, 1.0)) * kDeg;
 a.pan = std::fmod(std::atan2(-b.x, -b.y) * kDeg + 360, 360);
 a.roll = std::abs(r.z) + std::abs(u.z) > 1e-9 ? std::atan2(-r.z, u.z) * kDeg : 0;
 return a;
}
double kmh(Vec a, Vec b, double s, double m) {
 return s > 0 ? std::sqrt((b.x-a.x)*(b.x-a.x) + (b.y-a.y)*(b.y-a.y) + (b.z-a.z)*(b.z-a.z)) * m / s * 3.6 : 0;
}
bool drift(Vec a, Vec b, Vec n, double speed, double& deg) {
 const double x = b.x - a.x, y = b.y - a.y;
 if (speed < 1 || std::hypot(x, y) < 1e-9 || std::hypot(n.x, n.y) < 1e-9) return false;
 deg = std::atan2(n.y * x - n.x * y, n.x * x + n.y * y) * kDeg; return true;
}
std::wstring timecode(int frame, double fps) {
 const int base = std::max(1, int(std::lround(fps))), f = std::abs(frame), s = f / base;
 wchar_t b[48]; std::swprintf(b, 48, L"%ls%02d:%02d:%02d:%02d", frame < 0 ? L"-" : L"", s / 3600, s / 60 % 60, s % 60, f % base); return b;
}
std::wstring aspectName(double a) {
 struct N { const wchar_t* t; double v; };
 for (auto& n : {N{L"16:9", kWide}, N{L"4:3", 4.0/3}, N{L"1:1", 1}, N{L"9:16", 9.0/16}, N{L"4:5", 0.8}}) if (std::abs(a - n.v) < 0.006) return n.t;
 return num(a, 2);
}
Rect fit(double w, double h, double a) {
 if (w <= 0 || h <= 0 || a <= 0) return {0, 0, std::max(w, 0.0), std::max(h, 0.0)};
 const double rw = w / a <= h ? w : h * a, rh = w / a <= h ? w / a : h;
 return {(w - rw) / 2, (h - rh) / 2, rw, rh};
}
std::vector<Item> layout(double W, double H, const Data& d, const Options& o, const Measure& measure, double dpi) {
 std::vector<Item> out;
 const Rect im = fit(W, H, d.aspect);
 if (W < 160 || H < 90 || im.w < 100 || im.h < 50) return out;
 out.reserve(64);
 auto fill = [&](double x0, double y0, double x1, double y1, Ink c) { if (x1 - x0 > 0.5 && y1 - y0 > 0.5) out.push_back({Item::Fill, x0, y0, x1, y1, c, 0, false, {}}); };
 auto line = [&](double x0, double y0, double x1, double y1, Ink c) { out.push_back({Item::Line, x0, y0, x1, y1, c, 0, false, {}}); };
 auto points = [&](double px) { return std::max(6, int(std::floor(px * 72 / dpi))); };
 auto text = [&](double x, double y, const std::wstring& t, double px, Ink c, bool bold) {
  const int p = points(px); // a dark copy under it, to read over the picture
  out.push_back({Item::Text, x + 1, y + 1, 0, 0, Ink::Black, p, bold, t}); out.push_back({Item::Text, x, y, 0, 0, c, p, bold, t}); };
 auto wide = [&](const std::wstring& t, double px, bool bold) { return measure(t, points(px), bold); };

 // The screen is 16:9; another aspect sits in it between black bars. The frame only takes the room the viewport leaves
 // around it: the picture is never covered, so what is seen is the real framing. Without room, the data lies over it.
 const double sw = im.w / im.h >= kWide ? im.w : im.h * kWide, sh = sw / kWide;
 const double X = im.x - (sw - im.w) / 2, Y = im.y - (sh - im.h) / 2, U = sw;
 const double sd = U * kSide, tp = U * kTop, ft = U * kFoot;
 const double l = std::max(0.0, X - sd), t = std::max(0.0, Y - tp), r = std::min(W, X + sw + sd), b = std::min(H, Y + sh + ft);
 const double il = std::max(X, l + sd), it = std::max(Y, t + tp), ir = std::min(X + sw, r - sd), ib = std::min(Y + sh, b - ft);
 // what is seen of the image, framed at another aspect if asked
 Rect f = im;
 if (o.framing > 0 && std::abs(o.framing - d.aspect) > 0.01) { f = fit(im.w, im.h, o.framing); f.x += im.x; f.y += im.y; }
 const double pl = std::max(f.x, 0.0), pt = std::max(f.y, 0.0), pr = std::min(f.x + f.w, W), pb = std::min(f.y + f.h, H);
 const double sl = std::max(X, 0.0), st = std::max(Y, 0.0), sr = std::min(X + sw, W), sb = std::min(Y + sh, H); // the screen, as far as it is seen
 fill(sl, st, sr, pt, Ink::Black); fill(sl, pb, sr, sb, Ink::Black); fill(sl, pt, pl, pb, Ink::Black); fill(pr, pt, sr, pb, Ink::Black);
 if (o.thirds) for (int i = 1; i < 3; ++i) {
  const double x = f.x + f.w * i / 3, y = f.y + f.h * i / 3;
  if (x > pl && x < pr) line(x, pt, x, pb, Ink::Soft);
  if (y > pt && y < pb) line(pl, y, pr, y, Ink::Soft);
 }
 if (o.cross) { const double x = f.x + f.w / 2, y = f.y + f.h / 2, s = U * 0.009; line(x - s, y, x + s, y, Ink::White); line(x, y - s, x, y + s, Ink::White); }
 if (o.level) {
  const double half = std::min(U * 0.23, (pr - pl) * 0.42), c = (pl + pr) / 2, y = pb - U * 0.0215;
  for (int i = -10; i <= 10; ++i) line(c + half * i / 10, y + (i ? U * 0.003 : 0), c + half * i / 10, y + U * (i ? 0.010 : 0.013), i ? Ink::White : Ink::Dim);
  const double x = c + half * std::clamp(d.a.roll, -10.0, 10.0) / 10, k = std::max(1.0, U * 0.002);
  fill(x - k, y, x + k, y + U * 0.013, std::abs(d.a.roll) < 0.25 ? Ink::Green : Ink::Amber);
 }
 if (o.frame) {
  fill(l, t, r, st, Ink::Band); fill(l, sb, r, b, Ink::Band); fill(l, st, sl, sb, Ink::Band); fill(sr, st, r, sb, Ink::Band);
  const double x0 = std::max(sl, 0.5), y0 = std::max(st, 0.5), x1 = std::min(sr, W - 1), y1 = std::min(sb, H - 1);
  line(x0, y0, x1, y0, Ink::White); line(x1, y0, x1, y1, Ink::White); line(x1, y1, x0, y1, Ink::White); line(x0, y1, x0, y0, Ink::White);
 }

 // Data: what the scene doesn't have isn't there.
 std::vector<Cell> top, foot, left, right;
 if (o.camera) {
  if (d.lens > 0) top.push_back({L"LENS", num(d.lens, std::abs(d.lens - std::round(d.lens)) < 0.05 ? 0 : 1) + L" mm"});
  if (d.hasFocus) top.push_back({L"FOCUS", length(d.focus, o.imperial)});
 }
 if (o.height) top.push_back({L"HEIGHT", length(d.height, o.imperial)});
 top.push_back({L"ASPECT", aspectName(o.framing > 0 ? o.framing : d.aspect)});
 foot.push_back({L"", d.camera});
 if (o.scene && !d.scene.empty()) foot.push_back({L"", d.scene});
 if (o.time) { foot.push_back({L"FRAME", std::to_wstring(d.frame)}); foot.push_back({L"TC", timecode(d.frame, d.fps)}); }
 if (o.angles) {
  left.push_back({L"TILT", num(d.a.tilt, 1, true) + L"\u00b0"});
  left.push_back({L"ROLL", num(d.a.roll, 1, true) + L"\u00b0", std::abs(d.a.roll) >= 0.25 ? Ink::Amber : Ink::White});
  left.push_back({L"PAN", num(d.a.pan, 1) + L"\u00b0"});
 }
 if (o.speed && d.hasObject) {
  right.push_back({L"DIST", length(d.distance, o.imperial)});
  right.push_back({o.imperial ? L"MPH" : L"KM/H", num(o.imperial ? d.speed * 0.621371 : d.speed, 0)});
  const double v = std::abs(d.drift);
  right.push_back({L"DRIFT", d.hasDrift ? num(v, 0) + L"\u00b0" + (v < 0.5 ? L"" : d.drift > 0 ? L" R" : L" L") : L"-", d.hasDrift && v > 8 ? Ink::Amber : Ink::White});
 }
 auto row = [&](double y, std::vector<Cell> cells) {
  double px = U * 0.0190; const double room = ir - il;
  auto one = [&](const Cell& c, double k) { return (c.label.empty() ? 0 : wide(c.label, k * 0.76, false) + k * 0.42) + wide(c.value, k, true); };
  double need = 0;
  for (int pass = 0; pass < 6; ++pass) { need = 0; for (auto& c : cells) need += one(c, px); if (need + px * 1.2 * (cells.size() - 1) <= room) break; px *= 0.88; }
  while (cells.size() > 1 && need + px * 0.5 * (cells.size() - 1) > room) { need -= one(cells.back(), px); cells.pop_back(); } // a tiny viewport
  const double gap = cells.size() > 1 ? std::max(px * 0.5, (room - need) / (cells.size() - 1)) : 0;
  double x = il;
  for (auto& c : cells) {
   if (!c.label.empty()) { text(x, y, c.label, px * 0.76, Ink::Dim, false); x += wide(c.label, px * 0.76, false) + px * 0.42; }
   text(x, y, c.value, px, c.ink, true); x += wide(c.value, px, true) + gap;
  }
 };
 const double room = std::min(il - l, r - ir) * 0.94;
 auto columnSize = [&] {
  double px = std::min(U * 0.0190, (ib - it) / 3 * 0.34);
  for (int pass = 0; pass < 6; ++pass) { double m = 0; for (auto* v : {&left, &right}) for (auto& c : *v) m = std::max({m, wide(c.value, px, true), wide(c.label, px * 0.76, false)}); if (m <= room) break; px *= 0.88; }
  return px;
 };
 const double px = columnSize();
 auto column = [&](double x0, double x1, const std::vector<Cell>& cells) {
  if (cells.empty()) return;
  const double h = ib - it, step = std::min(h / cells.size(), U * 0.13); double y = it + (h - step * cells.size()) / 2 + step / 2; const double c0 = (x0 + x1) / 2;
  for (auto& c : cells) {
   text(c0 - wide(c.label, px * 0.76, false) / 2, y - px * 0.30, c.label, px * 0.76, Ink::Dim, false);
   text(c0 - wide(c.value, px, true) / 2, y + px * 0.95, c.value, px, c.ink, true); y += step;
  }
 };
 row(it - tp * 0.32, top); row(ib + ft * 0.68, foot); column(l, il, left); column(ir, r, right);
 return out;
}
}
