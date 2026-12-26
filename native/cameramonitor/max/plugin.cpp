// Camera Monitor - camera modifier for 3ds Max 2025, 2026 and 2027.
// It draws inside the viewport's own redraw (ViewportDisplayCallback, like Overscan Modifier): no window, no timer, no
// copy of the screen. When the viewport doesn't redraw, it costs nothing. The camera itself is passed through untouched.
#include <max.h>
#include <iparamb2.h>
#include <iparamm2.h>
#include <gencam.h>
#include <modstack.h>
#include <units.h>
#include <custcont.h>
#include <Scene/IPhysicalCamera.h>
#include <algorithm>
#include <cmath>
#include <map>
#include <string>
#include <tuple>
#include "monitor.hpp"
#include "resource.h"
namespace {
HINSTANCE instance{};
const Class_ID kMonitorClass(0x3d1c5e27, 0x52a94f0b);
constexpr wchar_t kName[] = L"Camera Monitor";
enum : ParamID { pFrame, pCamera, pAngles, pHeight, pSpeed, pTime, pScene, pLevel, pThirds, pCross, pImperial, pFraming, pObject, pFront, pGround };
void refresh(); // tells the viewports that what is drawn over them has changed
void redraw() { refresh(); if (auto* i = GetCOREInterface()) i->RedrawViews(i->GetTime()); }
CameraObject* baseCamera(INode* n) {
 if (!n || !n->GetObjectRef()) return nullptr;
 auto* b = n->GetObjectRef()->FindBaseObject();
 return b && b->SuperClassID() == CAMERA_CLASS_ID ? static_cast<CameraObject*>(b) : nullptr;
}
class MonitorDesc final : public ClassDesc2 {
public:
 int IsPublic() override { return TRUE; }
 void* Create(BOOL) override;
 const MCHAR* ClassName() override { return kName; }
 const MCHAR* NonLocalizedClassName() override { return kName; }
 SClass_ID SuperClassID() override { return OSM_CLASS_ID; }
 Class_ID ClassID() override { return kMonitorClass; }
 const MCHAR* Category() override { return L"VFX"; }
 const MCHAR* InternalName() override { return L"CameraMonitor"; }
 HINSTANCE HInstance() override { return instance; }
} desc;
class PanelProc final : public ParamMap2UserDlgProc {
public:
 INT_PTR DlgProc(TimeValue, IParamMap2* map, HWND, UINT msg, WPARAM wp, LPARAM) override {
  if (msg == WM_COMMAND && LOWORD(wp) == IDC_CLEAR && map && map->GetParamBlock()) {
   map->GetParamBlock()->SetValue(pObject, 0, static_cast<INode*>(nullptr)); redraw(); return TRUE;
  }
  return FALSE;
 }
 void DeleteThis() override {}
} panelProc;
#define FLAG(id, name, def, ctl) id, name, TYPE_BOOL, 0, 0, p_default, def, p_ui, TYPE_SINGLECHEKBOX, ctl, p_end
ParamBlockDesc2 block(0, L"monitor", 0, &desc, P_AUTO_CONSTRUCT | P_AUTO_UI, 0,
 IDD_MONITOR, 0, 0, 0, &panelProc,
 FLAG(pFrame, L"showFrame", TRUE, IDC_FRAME),
 FLAG(pCamera, L"showLens", TRUE, IDC_CAMERA),
 FLAG(pAngles, L"showAngles", TRUE, IDC_ANGLES),
 FLAG(pHeight, L"showHeight", TRUE, IDC_HEIGHT),
 FLAG(pSpeed, L"showSpeed", TRUE, IDC_SPEED),
 FLAG(pTime, L"showTime", TRUE, IDC_TIME),
 FLAG(pScene, L"showScene", TRUE, IDC_SCENE),
 FLAG(pLevel, L"rollScale", FALSE, IDC_LEVEL),
 FLAG(pThirds, L"thirds", FALSE, IDC_THIRDS),
 FLAG(pCross, L"cross", FALSE, IDC_CENTER),
 FLAG(pImperial, L"imperial", FALSE, IDC_IMPERIAL),
 pFraming, L"framing", TYPE_FLOAT, 0, 0, p_default, 0.0f, p_range, 0.0f, 10.0f,
  p_ui, TYPE_SPINNER, EDITTYPE_FLOAT, IDC_FRAMING, IDC_FRAMING_SPIN, 0.01f, p_end,
 pObject, L"speedObject", TYPE_INODE, 0, 0, p_ui, TYPE_PICKNODEBUTTON, IDC_OBJECT, p_end,
 pFront, L"frontAxis", TYPE_INT, 0, 0, p_default, 3,
  p_ui, TYPE_INT_COMBOBOX, IDC_FRONT, 0, p_end,
 pGround, L"groundZ", TYPE_WORLD, 0, 0, p_default, 0.0f, p_range, -1e9f, 1e9f,
  p_ui, TYPE_SPINNER, EDITTYPE_UNIVERSE, IDC_GROUND, IDC_GROUND_SPIN, SPIN_AUTOSCALE, p_end,
 p_end);
#undef FLAG

class MonitorMod final : public Modifier {
public:
 IParamBlock2* pb = nullptr;
 TimeValue lastTime = 0; Point3 lastPos; ULONG lastNode = 0; bool hasLast = false; // what the previous redraw saw
 explicit MonitorMod(bool loading) { if (!loading) desc.MakeAutoParamBlocks(this); }
 ~MonitorMod() override { DeleteAllRefsFromMe(); }
 void DeleteThis() override { delete this; }
 Class_ID ClassID() override { return kMonitorClass; }
 void GetClassName(MSTR& s, bool) const override { s = kName; }
 const MCHAR* GetObjectName(bool) const override { return kName; }
 // Pass-through: nothing about the camera changes (same route as Overscan Modifier).
 ChannelMask ChannelsUsed() override { return static_cast<ChannelMask>(0); }
 ChannelMask ChannelsChanged() override { return static_cast<ChannelMask>(0); }
 Class_ID InputType() override { return defObjectClassID; }
 bool AnyObjectFilter(Object* o) const override { auto* b = o ? o->FindBaseObject() : nullptr; return b && b->SuperClassID() == CAMERA_CLASS_ID; }
 void ModifyObject(TimeValue, ModContext&, ObjectState*, INode*) override {}
 Interval LocalValidity(TimeValue) override { return FOREVER; }
 CreateMouseCallBack* GetCreateMouseCallBack() override { return nullptr; }
 int NumParamBlocks() override { return 1; }
 IParamBlock2* GetParamBlock(int) override { return pb; }
 IParamBlock2* GetParamBlockByID(BlockID id) override { return pb && pb->ID() == id ? pb : nullptr; }
 int NumRefs() override { return 1; }
 RefTargetHandle GetReference(int i) override { return i == 0 ? pb : nullptr; }
 void SetReference(int i, RefTargetHandle r) override { if (i == 0) pb = static_cast<IParamBlock2*>(r); }
 int NumSubs() override { return 1; }
 Animatable* SubAnim(int i) override { return i == 0 ? pb : nullptr; }
 MSTR SubAnimName(int, bool) override { return L"Parameters"; }
 // The options and the object it follows never concern the camera: the message stops here, so a moving car doesn't make
 // the camera evaluate again.
 RefResult NotifyRefChanged(const Interval&, RefTargetHandle target, PartID&, RefMessage message, BOOL) override {
  if (message == REFMSG_CHANGE && target == pb) { hasLast = false; refresh(); block.InvalidateUI(pb->LastNotifyParamID()); return REF_STOP; }
  return REF_SUCCEED;
 }
 RefTargetHandle Clone(RemapDir& remap) override { auto* m = new MonitorMod(true); m->ReplaceReference(0, remap.CloneRef(pb)); BaseClone(this, m, remap); return m; }
 void BeginEditParams(IObjParam* ip, ULONG flags, Animatable* prev) override {
  desc.BeginEditParams(ip, this, flags, prev);
  if (auto* map = pb ? pb->GetMap() : nullptr) { // the axes; the block writes the chosen one
   HWND c = GetDlgItem(map->GetHWnd(), IDC_FRONT); SendMessageW(c, CB_RESETCONTENT, 0, 0);
   for (auto* t : {L"+X", L"-X", L"+Y", L"-Y", L"+Z", L"-Z"}) SendMessageW(c, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(t));
   SendMessageW(c, CB_SETCURSEL, pb->GetInt(pFront), 0);
  }
 }
 void EndEditParams(IObjParam* ip, ULONG flags, Animatable* next) override { desc.EndEditParams(ip, this, flags, next); }
};
void* MonitorDesc::Create(BOOL loading) { return new MonitorMod(loading != FALSE); }

MonitorMod* findMonitor(INode* node) {
 for (Object* o = node ? node->GetObjectRef() : nullptr; o && o->SuperClassID() == GEN_DERIVOB_CLASS_ID;) {
  auto* d = static_cast<IDerivedObject*>(o);
  for (int i = 0; i < d->NumModifiers(); ++i) if (auto* m = d->GetModifier(i); m && m->ClassID() == kMonitorClass) return static_cast<MonitorMod*>(m);
  o = d->GetObjRef();
 }
 return nullptr;
}
monitor::Vec vec(const Point3& p) { return {p.x, p.y, p.z}; }

// Lens as set in the camera, without zoom, breathing or overscan.
double lensMM(CameraObject* c, TimeValue t, double aperture) {
 for (int i = 0; i < c->NumParamBlocks(); ++i) {
  auto* b = c->GetParamBlock(i); if (!b) continue;
  for (auto* wanted : {L"focal_length_mm", L"focal_length"}) for (int j = 0; j < b->NumParams(); ++j) {
   const ParamID id = b->IndextoID(j); auto& def = b->GetParamDef(id);
   if (!def.int_name || _wcsicmp(def.int_name, wanted) || (def.type != TYPE_FLOAT && def.type != TYPE_WORLD)) continue;
   Interval v = FOREVER; const float mm = b->GetFloat(id, t, v); if (mm > 0) return mm;
  }
 }
 const double f = c->GetFOV(t); return f > 0 ? aperture / (2 * std::tan(f / 2)) : 0;
}

class Drawer final : public ViewportDisplayCallback {
 std::map<std::tuple<std::wstring, int, bool>, int> widths; // text sizes: labels don't change, so measure them once
 // Line by line along the longer side: how the SDK's own gw.wRect fills a rectangle, and it works in every display driver.
 static void fill(GraphicsWindow* gw, const monitor::Item& i) {
  const int x0 = int(std::lround(i.x0)), y0 = int(std::lround(i.y0)), x1 = int(std::lround(i.x1)), y1 = int(std::lround(i.y1));
  const Color c = color(i.ink); gw->setColor(LINE_COLOR, c.r, c.g, c.b);
  IPoint3 p[2];
  if (x1 - x0 >= y1 - y0) for (int y = y0; y < y1; ++y) { p[0] = IPoint3(x0, y, 0); p[1] = IPoint3(x1, y, 0); gw->wPolyline(2, p, nullptr, FALSE, nullptr); }
  else for (int x = x0; x < x1; ++x) { p[0] = IPoint3(x, y0, 0); p[1] = IPoint3(x, y1, 0); gw->wPolyline(2, p, nullptr, FALSE, nullptr); }
 }
public:
 bool used = false; // some camera in this session has drawn its monitor
 static Color color(monitor::Ink k) {
  switch (k) {
   case monitor::Ink::Band: return Color(0.125f, 0.141f, 0.169f); case monitor::Ink::Black: return Color(0.f, 0.f, 0.f);
   case monitor::Ink::Dim: return Color(0.78f, 0.80f, 0.82f); case monitor::Ink::Green: return Color(0.31f, 0.77f, 0.42f);
   case monitor::Ink::Amber: return Color(0.94f, 0.73f, 0.29f); case monitor::Ink::Soft: return Color(0.6f, 0.6f, 0.6f);
   default: return Color(0.957f, 0.957f, 0.957f);
  }
 }
 BOOL Foreground() override { return TRUE; }
 void GetViewportRect(TimeValue, ViewExp* v, Rect* r) override { RECT q{}; GetClientRect(v->GetHWnd(), &q); *r = q; }
 void read(monitor::Data& d, TimeValue t, INode* n, CameraObject* cam, MonitorMod* m, Interface* ip) {
  const double unit = GetSystemUnitScale(UNITS_METERS); auto* pb = m->pb;
  const Matrix3 tm = n->GetNodeTM(t); const Point3 at = tm.GetRow(3);
  d.a = monitor::angles(vec(Normalize(tm.GetRow(0))), vec(Normalize(tm.GetRow(1))), vec(Normalize(tm.GetRow(2))));
  d.camera = n->GetName(); d.height = (at.z - pb->GetFloat(pGround, t)) * unit;
  std::wstring file = ip->GetCurFileName().data(); if (auto dot = file.rfind(L'.'); dot != std::wstring::npos) file.resize(dot);
  d.scene = file; d.frame = t / GetTicksPerFrame(); d.fps = GetFrameRate();
  d.lens = lensMM(cam, t, ip->GetRendApertureWidth());
  if (auto* ph = dynamic_cast<MaxSDK::IPhysicalCamera*>(cam)) { Interval v = FOREVER; d.focus = ph->GetFocusDistance(t, v) * unit; d.hasFocus = d.focus > 0; }
  INode* o = pb->GetINode(pObject, t);
  if (!o || !pb->GetInt(pSpeed, t)) return;
  const Matrix3 om = o->GetNodeTM(t); const Point3 now = om.GetRow(3); const ULONG id = o->GetHandle(); const int f = GetTicksPerFrame();
  Point3 a = now, b = now; double seconds = 0;
  // While playing, the previous redraw already has the last position: nothing else is evaluated. Stopped, one frame
  // before and one after.
  if (ip->IsAnimPlaying() && m->hasLast && m->lastNode == id && t > m->lastTime && t - m->lastTime <= 5 * f) { a = m->lastPos; seconds = TicksToSec(t - m->lastTime); }
  else { a = o->GetNodeTM(t - f).GetRow(3); b = o->GetNodeTM(t + f).GetRow(3); seconds = TicksToSec(2 * f); }
  m->lastTime = t; m->lastPos = now; m->lastNode = id; m->hasLast = true;
  const int k = std::clamp(pb->GetInt(pFront, t), 0, 5); Point3 nose = om.GetRow(k / 2); if (k % 2) nose = -nose;
  d.hasObject = true; d.distance = Length(now - at) * unit; d.speed = monitor::kmh(vec(a), vec(b), seconds, unit);
  d.hasDrift = monitor::drift(vec(a), vec(b), vec(nose), d.speed, d.drift);
 }
 void Display(TimeValue t, ViewExp* v, int) override {
  if (!v || v->GetViewType() != VIEW_CAMERA) return;
  INode* n = v->GetViewCamera(); MonitorMod* m = findMonitor(n);
  if (!m || !m->pb || !m->IsEnabled() || !m->IsEnabledInViews()) return;
  auto* ip = GetCOREInterface(); auto* cam = baseCamera(n); auto* gw = v->getGW(); RECT q{};
  if (!ip || !cam || !gw || !GetClientRect(v->GetHWnd(), &q) || ip->GetRendHeight() < 1) return;
  used = true;
  try {
   monitor::Data d; d.aspect = double(ip->GetRendWidth()) * ip->GetRendPixelAspect() / ip->GetRendHeight();
   read(d, t, n, cam, m, ip);
   auto on = [&](ParamID id) { return m->pb->GetInt(id, t) != 0; };
   monitor::Options o; o.frame = on(pFrame); o.camera = on(pCamera); o.angles = on(pAngles); o.height = on(pHeight); o.speed = on(pSpeed);
   o.time = on(pTime); o.scene = on(pScene); o.level = on(pLevel); o.thirds = on(pThirds); o.cross = on(pCross); o.imperial = on(pImperial);
   o.framing = m->pb->GetFloat(pFraming, t);
   const DWORD limits = gw->getRndLimits(); const auto size = gw->GetTextPointSize(); const auto weight = gw->GetTextWeight();
   int curSize = -1; bool curBold = false;
   auto font = [&](int p, bool bold) { if (p != curSize || bold != curBold) { gw->SetTextPointSize(p); gw->SetTextWeight(bold ? 700 : 400); curSize = p; curBold = bold; } };
   auto measure = [&](const std::wstring& s, int p, bool bold) {
    if (widths.size() > 2000) widths.clear();
    auto [it, fresh] = widths.try_emplace(std::make_tuple(s, p, bold), 0);
    if (fresh) { font(p, bold); SIZE e{}; gw->getTextExtents(s.c_str(), &e); it->second = int(e.cx); }
    return double(it->second);
   };
   // How many pixels Max gives a point here (it depends on its own scaling): asked to its text, not to Windows.
   font(20, false); SIZE em{}; gw->getTextExtents(L"Hg", &em);
   const double dpi = em.cy > 5 ? em.cy / 1.15 * 72 / 20 : 96;
   const auto items = monitor::layout(q.right, q.bottom, d, o, measure, dpi);
   gw->setRndLimits(GW_WIREFRAME);
   for (auto& i : items) if (i.kind == monitor::Item::Fill) fill(gw, i);
   for (auto& i : items) if (i.kind == monitor::Item::Line) {
    const Color c = color(i.ink); gw->setColor(LINE_COLOR, c.r, c.g, c.b);
    IPoint3 p[2] = {IPoint3(int(std::lround(i.x0)), int(std::lround(i.y0)), 0), IPoint3(int(std::lround(i.x1)), int(std::lround(i.y1)), 0)}; gw->wPolyline(2, p, nullptr, FALSE, nullptr);
   }
   for (auto& i : items) if (i.kind == monitor::Item::Text) {
    const Color c = color(i.ink); gw->setColor(TEXT_COLOR, c.r, c.g, c.b); font(i.points, i.bold);
    IPoint3 p(int(std::lround(i.x0)), int(std::lround(i.y0)), 0); gw->wText(&p, i.text.c_str());
   }
   gw->SetTextPointSize(size); gw->SetTextWeight(weight); gw->setRndLimits(limits);
  } catch (...) {}
 }
} drawer;
void refresh() { if (auto* i = GetCOREInterface()) i->NotifyViewportDisplayCallbackChanged(FALSE, &drawer); }
// The numbers change with every frame: say so before the viewport draws it.
class Clock final : public TimeChangeCallback { public: void TimeChanged(TimeValue) override { if (drawer.used) refresh(); } } timeClock;
}
BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID) { if (reason == DLL_PROCESS_ATTACH) { instance = h; MaxSDK::Util::UseLanguagePackLocale(); DisableThreadLibraryCalls(h); } return TRUE; }
extern "C" {
__declspec(dllexport) const MCHAR* LibDescription() { return kName; }
__declspec(dllexport) int LibNumberClasses() { return 1; }
__declspec(dllexport) ClassDesc* LibClassDesc(int i) { return i == 0 ? &desc : nullptr; }
__declspec(dllexport) ULONG LibVersion() { return VERSION_3DSMAX; }
__declspec(dllexport) ULONG CanAutoDefer() { return 0; }
__declspec(dllexport) int LibInitialize() { GetCOREInterface()->RegisterViewportDisplayCallback(FALSE, &drawer); GetCOREInterface()->RegisterTimeChangeCallback(&timeClock); return TRUE; }
__declspec(dllexport) int LibShutdown() { GetCOREInterface()->UnRegisterTimeChangeCallback(&timeClock); GetCOREInterface()->UnRegisterViewportDisplayCallback(FALSE, &drawer); return TRUE; }
}
