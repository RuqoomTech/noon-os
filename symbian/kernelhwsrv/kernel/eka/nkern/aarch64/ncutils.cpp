// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncutils.cpp
// Noon OS file, not Symbian's: first setup, idle and tracing. Stubs until Phase 2.
//

#include <aarch64.h>

// Nothing to do yet. ARM chooses here where to save the registers at a crash, and
// vectors.S has a fixed place for them. x86 starts floating point, which is still off.
void NKern::Init0(TAny* /*aVariantData*/)
	{
	}

/** Register the global IRQ handler
	Called by the base port at boot time. Should not be called at any other time.

	The handler is a function without parameters. It is called with interrupts disabled, on
	the interrupt stack, and must return with interrupts disabled. It may enable them for a
	while, and then another interrupt can come on top of this one.

	@param	aHandler The address of the top level IRQ dispatcher routine
 */
EXPORT_C void AArch64::SetIrqHandler(TLinAddr aHandler)
	{
	AArch64InterruptInfo.iIrqHandler=aHandler;
	}

extern "C" __STUB void NKIdle(TUint32 /*aStage*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TBool BTrace::Out(TUint32 /*a0*/, TUint32 /*a1*/, TUint32 /*a2*/, TUint32 /*a3*/)
	{ __STUB_STOP(); }

// Only a debug build calls this one.
__STUB EXPORT_C TBool BTrace::OutX(TUint32 /*a0*/, TUint32 /*a1*/, TUint32 /*a2*/, TUint32 /*a3*/)
	{ __STUB_STOP(); }
