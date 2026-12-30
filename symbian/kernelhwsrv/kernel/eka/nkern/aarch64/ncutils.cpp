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

/** Get the frequency of counter queried by NKern::FastCounter(). */
EXPORT_C TInt NKern::FastCounterFrequency()
	{
	TUint64 frequency;
	asm("mrs %0, cntfrq_el0" : "=r"(frequency));
	return (TInt)frequency;
	}

EXPORT_C TUint32 NKern::CpuTimeMeasFreq()
	{
#ifdef MONITOR_THREAD_CPU_TIME
	return NKern::FastCounterFrequency();
#else
	return 0;
#endif
	}

#ifndef __STANDALONE_NANOKERNEL__
extern "C" void NKCrashHandler(TInt aPhase, const TAny* a0, TInt a1);

/** @internalTechnology

	Called to indicate that the system has crashed and all CPUs should be
	halted and should dump their registers. Doesn't return.

	After an exception, i_ExcInfo already has the registers. Otherwise this keeps what a
	report can use: who called, and the stack.
*/
void NKern::NotifyCrash(const TAny* a0, TInt a1)
	{
	static TAArch64ExcInfo info;
	asm volatile("msr daifset, #3");
	CrashState = 1;
	if (!TheScheduler.i_ExcInfo)
		{
		info.iPc = (TUint64)__builtin_return_address(0);
		info.iX[29] = (TUint64)__builtin_frame_address(0);
		info.iSp = info.iX[29];
		TheScheduler.i_ExcInfo = &info;
		}
	NKCrashHandler(0,0,0);
	NKCrashHandler(1,a0,a1);
	__crash();
	}
#endif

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

#ifndef __STANDALONE_NANOKERNEL__
// Up to KMaxBTraceDataArray bytes of data; the rest is cut off. Four bytes or fewer go into the
// record itself. For more, a record has the low half of the address, which is enough to find
// any kernel or user address again (ADR 0023).
static TBool OutData(TUint32 a0, TUint32 aContext, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize, TUint32 aPc)
	{
	if (TUint(aDataSize)>KMaxBTraceDataArray)
		{
		aDataSize = KMaxBTraceDataArray;
		a0 |= BTrace::ERecordTruncated<<(BTrace::EFlagsIndex*8);
		}
	a0 += aDataSize<<(BTrace::ESizeIndex*8);
	TUint32 a3 = 0;
	if (aDataSize>4)
		a3 = BTRACE_WORD(aData);
	else
		memcpy(&a3,aData,aDataSize);
	return BTraceData.iHandler(a0,0,aContext,a1,a2,a3,0,aPc);
	}

EXPORT_C TBool BTrace::OutN(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	if (!BTraceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff])
		return FALSE;
	return OutData(a0,0,a1,a2,aData,aDataSize,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutNX(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	if (!BTraceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff])
		return FALSE;
	return OutData(a0,ContextId(),a1,a2,aData,aDataSize,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

// The "filtered" ones also look at the second filter, which is about a1.
EXPORT_C TBool BTrace::OutFiltered(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff] || !traceData.CheckFilter2(a1))
		return FALSE;
	return traceData.iHandler(a0,0,0,a1,a2,a3,0,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutFilteredX(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff] || !traceData.CheckFilter2(a1))
		return FALSE;
	return traceData.iHandler(a0,0,ContextId(),a1,a2,a3,0,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutFilteredN(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff] || !traceData.CheckFilter2(a1))
		return FALSE;
	return OutData(a0,0,a1,a2,aData,aDataSize,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutFilteredNX(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff] || !traceData.CheckFilter2(a1))
		return FALSE;
	return OutData(a0,ContextId(),a1,a2,aData,aDataSize,(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutFilteredBig(TUint32 a0, TUint32 a1, const TAny* aData, TInt aDataSize)
	{
	SBTraceData& traceData = BTraceData;
	if (!traceData.iFilter[(a0>>BTrace::ECategoryIndex*8)&0xff] || !traceData.CheckFilter2(a1))
		return FALSE;
	return DoOutBig(a0,a1,aData,aDataSize,ContextId(),(TUint32)(TLinAddr)__builtin_return_address(0));
	}

EXPORT_C TBool BTrace::OutFilteredPcFormatBig(TUint32, TUint32, TUint32, TUint16, const TAny*, TInt)
	{
	return EFalse;	//kernel side not implemented yet
	}

TInt BTraceDefaultControl(BTrace::TControl /*aFunction*/, TAny* /*aArg1*/, TAny* /*aArg2*/)
	{
	return KErrNotSupported;
	}

EXPORT_C void BTrace::SetHandlers(BTrace::THandler aNewHandler, BTrace::TControlFunction aNewControl, BTrace::THandler& aOldHandler, BTrace::TControlFunction& aOldControl)
	{
	TUint irq = NKern::DisableAllInterrupts();

	aOldHandler = BTraceData.iHandler;
	BTraceData.iHandler = aNewHandler;
	TheScheduler.iBTraceHandler = aNewHandler;

	aOldControl = BTraceData.iControl;
	BTraceData.iControl = aNewControl ? aNewControl : BTraceDefaultControl;

	NKern::RestoreInterrupts(irq);
	}

EXPORT_C TInt BTrace::SetFilter(TUint aCategory, TInt aValue)
	{
	if (!IsSupported(aCategory))
		return KErrNotSupported;
	TUint8* filter = BTraceData.iFilter+aCategory;
	TUint oldValue = *filter;
	if (TUint(aValue)<=1u)
		{
		*filter = (TUint8)aValue;
		BTraceContext4(BTrace::EMetaTrace, BTrace::EMetaTraceFilterChange, (TUint8)aCategory | (aValue<<8));
		if (aCategory==ECpuUsage)
			TheScheduler.iCpuUsageFilter = (TUint8)aValue;
		}
	return oldValue;
	}
#endif // __STANDALONE_NANOKERNEL__
