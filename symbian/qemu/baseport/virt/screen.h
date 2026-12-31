// The size of the virt board's screen, for its driver and for the pointer's.

#ifndef NOON_VIRT_SCREEN_H
#define NOON_VIRT_SCREEN_H

namespace virt {

// 360x800 at 2x, the size of the phone of Phase 7. "-fw_cfg name=opt/noon/lines,string=960" makes
// it shorter: a PC's screen has no room for 1600 lines at full size.
constexpr int kScreenWidth = 720;
constexpr int kScreenHeight = 1600;
int ScreenHeight();

}  // namespace virt

#endif
