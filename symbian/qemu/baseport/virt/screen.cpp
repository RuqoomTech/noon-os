#include "screen.h"

#include "fwcfg.h"

int virt::ScreenHeight() {
    char digits[4];
    const int length = FwCfgRead("opt/noon/lines", digits, sizeof(digits));
    int lines = 0;
    for (int i = 0; i < length && i < static_cast<int>(sizeof(digits)); ++i) {
        if (digits[i] < '0' || digits[i] > '9') {
            return kScreenHeight;
        }
        lines = lines * 10 + digits[i] - '0';
    }
    return lines >= 200 && lines < kScreenHeight ? lines : kScreenHeight;
}
