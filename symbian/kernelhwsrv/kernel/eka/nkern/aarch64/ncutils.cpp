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

extern "C" const TUint8 __AArch64Vectors[];		// vectors.S

/** Makes the processor use the kernel's vector table. The bootstrap has one of its own. */
void AArch64::Init1Interrupts()
	{
	asm volatile("msr vbar_el1, %0 \n isb" : : "r"(__AArch64Vectors) : "memory");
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

// The low half of the core's virtual counter (ADR 0018). A read could otherwise be done
// earlier than the instructions before it.
EXPORT_C TUint32 NKern::FastCounter()
	{
	TUint64 count;
	asm volatile("isb \n mrs %0, cntvct_el0" : "=r"(count));
	return (TUint32)count;
	}

/**	Sleeps until the next interrupt
Called by NKern::Idle, in the null thread, when no other thread can run. As on x86, there is
no idle handler and no power management yet.
*/
extern "C" void NKIdle(TUint32 /*aStage*/)
	{
	asm volatile("wfi" : : : "memory");
	}

EXPORT_C TBool BTrace::Out(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff])
		return FALSE;
	const TUint32 pc = (TUint32)(TLinAddr)__builtin_return_address(0);	// records have 32-bit words
	return traceData.iHandler(a0,0,0,a1,a2,a3,0,pc);
	}

// Which thread, or what else, was running. Records have 32-bit words.
static TUint32 ContextId()
	{
	switch (NKern::CurrentContext())
		{
	case NKern::EThread:
		return BTRACE_WORD(NKern::CurrentThread());
	case NKern::EIDFC:
		return 3;
	case NKern::EInterrupt:
		return 2;
	default:
		return 0;
		}
	}

// Any amount of data. DoOutBig splits what does not fit into one record.
EXPORT_C TBool BTrace::OutBig(TUint32 a0, TUint32 a1, const TAny* aData, TInt aDataSize)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff])
		return FALSE;
	const TUint32 pc = (TUint32)(TLinAddr)__builtin_return_address(0);
	return DoOutBig(a0,a1,aData,aDataSize,ContextId(),pc);
	}

// Only a debug build calls this one.
EXPORT_C TBool BTrace::OutX(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff])
		return FALSE;
	const TUint32 pc = (TUint32)(TLinAddr)__builtin_return_address(0);
	return traceData.iHandler(a0,0,ContextId(),a1,a2,a3,0,pc);
	}
