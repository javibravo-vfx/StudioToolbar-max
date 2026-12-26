#include "monitor.hpp"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <cwchar>
using namespace monitor;
static int bad = 0;
#define OK(c) do { if (!(c)) { std::printf("FAIL %d: %s\n", __LINE__, #c); ++bad; } } while (0)
static bool near(double a, double b, double e = 1e-6) { return std::abs(a - b) < e; }
// close to Arial's
static double width(const std::wstring& t, int p, bool b) {
 double w = 0; for (wchar_t c : t) w += c == L'M' || c == L'W' ? 0.85 : c == L'm' ? 0.86 : wcschr(L"iljI.,: /", c) ? 0.29 : c >= L'A' && c <= L'Z' ? 0.70 : c == L'\u00b0' ? 0.40 : 0.55;
 return w * std::round(p * 96 / 72.0) * (b ? 1.04 : 1); }
int main(int argc, char** argv) {
 const double s = std::sin(10 / 57.29577951308232), c = std::cos(10 / 57.29577951308232);
 auto a = angles({1,0,0}, {0,0,1}, {0,-1,0}); OK(near(a.pan,0) && near(a.tilt,0) && near(a.roll,0));
 a = angles({0,-1,0}, {0,0,1}, {-1,0,0}); OK(near(a.pan, 90));                 // looks to +X
 a = angles({1,0,0}, {0,-s,c}, {0,-c,-s}); OK(near(a.tilt, 10));                // looks up
 a = angles({c,0,-s}, {s,0,c}, {0,-1,0}); OK(near(a.roll, 10));                 // leans to its right
 OK(near(kmh({0,0,0}, {0,-1000,0}, 1, 0.01), 36));
 double g = 0; OK(drift({0,0,0}, {0,10,0}, {0,1,0}, 50, g) && near(g, 0));
 OK(drift({0,0,0}, {10,10,0}, {0,1,0}, 50, g) && near(g, 45)); OK(!drift({0,0,0}, {0,1,0}, {0,1,0}, 0.2, g));
 OK(timecode(24 * 3661 + 5, 24) == L"01:01:01:05" && timecode(-5, 24) == L"-00:00:00:05");
 OK(aspectName(1920 / 1080.0) == L"16:9" && aspectName(2.39) == L"2.39");
 Data d; d.camera = L"PREVIZ_cam_A"; d.scene = L"ERSO_2500_previz_v012"; d.lens = 35; d.hasFocus = true; d.focus = 8.4; d.height = 1.35; d.hasObject = true;
 d.distance = 8.92; d.a = {47.3, -4.2, 1.8}; d.speed = 72; d.hasDrift = true; d.drift = 17; d.frame = 1042;
 Options o;
 if (argc > 5 && !std::strcmp(argv[1], "dump")) { // W H aspect framing: the drawing, for tools/preview.py
  d.aspect = std::atof(argv[4]); o.framing = std::atof(argv[5]);
  for (auto& i : layout(std::atof(argv[2]), std::atof(argv[3]), d, o, width))
   std::printf("%d\t%.2f\t%.2f\t%.2f\t%.2f\t%d\t%d\t%d\t%ls\n", int(i.kind), i.x0, i.y0, i.x1, i.y1, int(i.ink), i.points, int(i.bold), i.text == L"" ? L"" : [&]{ static std::wstring z; z = i.text; for (auto& q : z) if (q == 0xb0) q = L'~'; return z.c_str(); }());
  return 0;
 }
 // Every size and aspect: nothing outside the viewport, texts of a row don't touch, the picture keeps its aspect.
 for (double W : {480., 960., 1600., 1920., 3840.}) for (double H : {400., 720., 1080., 2000.}) for (double as : {16/9., 2.39, 4/3., 1., 9/16.}) for (double fr : {0., 2.39}) {
  d.aspect = as; o.framing = fr; o.level = o.thirds = o.cross = true;
  auto items = layout(W, H, d, o, width); OK(!items.empty());
  for (size_t i = 0; i < items.size(); ++i) { auto& q = items[i];
   OK(q.x0 >= -0.01 && q.y0 >= -0.01 && q.x0 <= W + 0.01 && q.y0 <= H + 0.01 && q.x1 <= W + 0.01 && q.y1 <= H + 0.01);
   if (q.kind == Item::Text && W >= 960) { OK(q.x0 + width(q.text, q.points, q.bold) <= W + 1);
    if (i + 2 < items.size() && items[i+2].kind == Item::Text && items[i+2].y0 == q.y0 && items[i+2].x0 > q.x0) OK(q.x0 + width(q.text, q.points, q.bold) <= items[i+2].x0); }
   // the frame never covers the picture
   if (q.kind == Item::Fill && q.ink == Ink::Band) { const Rect im = fit(W, H, as); OK(q.x1 <= im.x + 0.6 || q.x0 >= im.x + im.w - 0.6 || q.y1 <= im.y + 0.6 || q.y0 >= im.y + im.h - 0.6); }
  }
 }
 d.hasObject = false; d.hasFocus = false; o = {}; d.aspect = 16/9.;
 for (auto& i : layout(1920, 1080, d, o, width)) OK(i.text != L"KM/H" && i.text != L"FOCUS");
 auto t0 = std::chrono::steady_clock::now(); size_t n = 0; d.hasObject = true;
 for (int i = 0; i < 20000; ++i) n += layout(3840, 2160, d, o, width).size();
 const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count() / 20000;
 std::printf("%d failures; layout %.1f us, %zu items\n", bad, us, n / 20000); return bad != 0;
}
