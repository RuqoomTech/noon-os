// What the kernel keeps from one start to the next, after Symbian's
// bsptemplate/asspandvariant/template_variant/inc/mconf.h. Its fields for a touch screen's
// calibration are left out: QEMU's pointer needs none.

#ifndef __MCONF_H__
#define __MCONF_H__

#include <kernel/kernel.h>

class TVirtMachineConfig : public TMachineConfig
	{
public:
	TSoundInfoV1 iSoundInfo;
	TOnOffInfoV1 iOnOffInfo;
	};

typedef TVirtMachineConfig TActualMachineConfig;	// the name that bpower.cpp uses

inline TActualMachineConfig& TheActualMachineConfig()
	{ return (TActualMachineConfig&)Kern::MachineConfig(); }

#endif
