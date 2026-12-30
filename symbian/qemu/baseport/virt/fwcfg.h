// QEMU's firmware configuration device: named files that QEMU's command line gives the machine,
// such as "-fw_cfg name=opt/noon/crash,string=2".

#ifndef NOON_VIRT_FWCFG_H
#define NOON_VIRT_FWCFG_H

namespace virt {

// Copies the start of the file. Returns the size of the whole file, or -1 if there is none.
int FwCfgRead(const char* name, void* buffer, unsigned size);

}  // namespace virt

#endif
