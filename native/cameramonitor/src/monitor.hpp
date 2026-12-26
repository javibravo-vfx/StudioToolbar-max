// Camera Monitor core: numbers and layout. No 3ds Max here, so it is tested and drawn on its own.
// The plug-in only turns the list of items into viewport calls.
#pragma once
#include <functional>
#include <string>
#include <vector>
namespace monitor {
struct Vec { double x = 0, y = 0, z = 0; };
struct Angles { double pan = 0, tilt = 0, roll = 0; };
// right/up/back: axes of the camera in world (it looks along -back). Pan clockwise from +Y, tilt + up, roll + to its right.
Angles angles(Vec right, Vec up, Vec back);
double kmh(Vec a, Vec b, double seconds, double metresPerUnit);
// Angle between where the nose points and where it goes, from above. false: almost still.
bool drift(Vec a, Vec b, Vec nose, double speedKmh, double& degrees);
std::wstring timecode(int frame, double fps);
std::wstring aspectName(double aspect);

struct Rect { double x = 0, y = 0, w = 0, h = 0; };
Rect fit(double w, double h, double aspect);

struct Data {
 std::wstring camera, scene;
 double lens = 0, focus = 0, height = 0, distance = 0; // mm, metres (0: not there)
 bool hasFocus = false, hasObject = false, hasDrift = false;
 Angles a;
 double speed = 0, drift = 0, fps = 24, aspect = 16.0 / 9;
 int frame = 0;
};
struct Options {
 bool frame = true, camera = true, angles = true, height = true, speed = true, time = true, scene = true;
 bool level = false, thirds = false, cross = false, imperial = false;
 double framing = 0; // aspect the shot is framed for, 0 = the render's
};
enum class Ink { Band, Black, White, Dim, Green, Amber, Soft };
struct Item {
 enum Kind { Fill, Line, Text } kind;
 double x0, y0, x1, y1; // text: x0 = left edge, y0 = baseline
 Ink ink;
 int points = 0; bool bold = false; std::wstring text;
};
using Measure = std::function<double(const std::wstring&, int points, bool bold)>; // width in pixels
// w × h: the viewport in pixels. dpi: pixels per inch of the text.
std::vector<Item> layout(double w, double h, const Data&, const Options&, const Measure&, double dpi = 96);
}
