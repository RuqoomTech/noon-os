// QEMU's firmware configuration device: named files that QEMU's command line gives the machine,
// such as "-fw_cfg name=opt/noon/crash,string=2".

#ifndef NOON_VIRT_FWCFG_H
#define NOON_VIRT_FWCFG_H

namespace virt {

// Copies the start of the file. Returns the size of the whole file, or -1 if there is none.
int FwCfgRead(const char* name, void* buffer, unsigned size);

// Changes a file that QEMU lets the machine write, such as "etc/ramfb". The new content is at the
// start of "memory", which has this size, stays where it is and has the given physical address.
constexpr unsigned kFwCfgWriteSize = 512;
bool FwCfgWrite(const char* name, void* memory, unsigned long physical, unsigned size);

}  // namespace virt

#endif
