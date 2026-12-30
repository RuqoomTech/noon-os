// The options that QEMU's command line gives to programs, such as "-fw_cfg name=opt/noon/test,string=t_buf".
// The kernel reads them (variant/options.cpp) and publishes each as a property.

#ifndef NOON_VIRT_OPTIONS_H
#define NOON_VIRT_OPTIONS_H

#include <e32cmn.h>

namespace virt {

// The category of the properties. Symbian keeps the numbers from 0xE0000000 to 0xEFFFFFFF for
// software that is not given to others (e32uid.h has none of them).
constexpr TUid kOptions = {static_cast<TInt32>(0xE0000001)};
constexpr TInt kOptionSize = 128;

enum TOption {
    EOptionTest,                                // opt/noon/test: the program to run, then its command line
};

}  // namespace virt

#endif
