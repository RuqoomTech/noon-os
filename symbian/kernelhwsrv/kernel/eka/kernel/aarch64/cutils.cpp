// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cutils.cpp
// Noon OS file, not Symbian's: it follows ..\x86\cutils.cpp and ..\arm\csched.cia, by Nokia
// Corporation.
//

#include <aarch64_mem.h>
#include <kernel/cache.h>

TInt A::VariantHal(TInt aFunction, TAny* a1, TAny* a2)
	{
	return AArch64::TheAsic->VariantHal(aFunction,a1,a2);
	}

static void DebugOutputChar(TUint aChar)
//
// Transmit one character from the UART (for debugging only)
//
	{
	if (AArch64::TheAsic)
		AArch64::TheAsic->DebugOutput(aChar);
	}

void A::DebugPrint(const TText* aPtr, TInt aLen, TBool aNewLine)
//
// Send the string to kernel trace port (UART)
//
	{
	const TText* pE=aPtr+aLen;
	if (aPtr!=pE)
		{
		do
			DebugOutputChar(*aPtr++);
		while(aPtr<pE);

		if (aNewLine)
			{
			DebugOutputChar(0x0d);
			DebugOutputChar(0x0a);
			}
		}
	}

EXPORT_C Asic* Arch::TheAsic()
	{
	return AArch64::TheAsic;
	}

TPtr8 A::MachineConfiguration()
	{
	return AArch64::TheAsic->MachineConfiguration();
	}

TInt A::SystemTimeInSecondsFrom2000(TInt& aTime)
	{
	return AArch64::TheAsic->SystemTimeInSecondsFrom2000(aTime);
	}

TInt A::SetSystemTimeInSecondsFrom2000(TInt aTime)
	{
	return AArch64::TheAsic->SetSystemTimeInSecondsFrom2000(aTime);
	}

TInt A::CallSupervisorFunction(TSupervisorFunction aFunction, TAny* aParameter)
	{
	return (*aFunction)(aParameter);
	}


extern "C" void NKCrashHandler(TInt aPhase, const TAny* a0, TInt a1)
	{
	if (aPhase==0)
		{
		Cache::CpuRetires();
		return;
		}
	Cache::KernelRetires();
	if (a1 != K::ESystemException)
		TheSuperPage().iKernelExcInfo.iCodeAddress = 0;		// there was no exception
	K::DoFault(a0,a1);
	}


/** Calls the crash debugger, if there is one, with the registers at the exception or NULL. */
void A::StartCrashDebugger(const TAny* /*a0*/, TInt /*a1*/)
	{
	typedef void (*PVFVP)(TAny*);
	PVFVP f = (PVFVP)PP::MonitorEntryPoint[0];
	if (f)
		(*f)(TheScheduler.i_ExcInfo);
	FOREVER;
	}


/**
Restart the system.
On hardware targets this calls the Restart Vector in the ROM Header.
Note, aMode is set to zero when this function is used by Kern::Fault()

@param aMode Argument passed to the restart routine. The meaning of this value
depends on the bootstrap implementation.
*/
EXPORT_C void Kern::Restart(TInt aMode)
	{
	TLinAddr f = (TLinAddr)&TheRomHeader().iRestartVector;
	(*(void (*)(TInt))f)(aMode);
	}


TInt K::FloatingPointTypes(TUint32& aTypes)
	{
	aTypes = EFpTypeNone;
	return KErrNotSupported;
	}

TInt K::FloatingPointSystemId(TUint32& /*aSysId*/)
	{
	return KErrNotSupported;
	}


extern "C" EXPORT_C void pagecpy(TAny* aTrg, const TAny* aSrc)
	{
	memcpy(aTrg, aSrc, KPageSize);
	}

extern "C" void fastcpy(TAny* aTrg, const TAny* aSrc, TUint8 aPower)
	{
	memcpy(aTrg, aSrc, 1<<aPower);
	}


/**
Default implementation for Kern::NanoWait, which waits for the specified time.

It reads the core's virtual counter. ARM counts loop cycles, which says little in QEMU.

@param aInterval The time to wait in nanoseconds.
*/
void K::DoNanoWait(TUint32 aInterval)
	{
	TUint64 frequency;		// ticks a second
	TUint64 start;
	TUint64 now;
	asm volatile("mrs %0, cntfrq_el0" : "=r"(frequency));
	asm volatile("isb \n mrs %0, cntvct_el0" : "=r"(start));
	const TUint64 ticks = aInterval*frequency/1000000000+1;
	do
		asm volatile("isb \n mrs %0, cntvct_el0" : "=r"(now));
	while (now-start<ticks);
	}


/**	Returns the current state of interrupts

@param	aRequest indicates which state of interrupts should be returned

@return if aRequest is ETrue, function returns ETrue if interrupts are enabled and EFalse otherwise
if aRequest is EFalse, function returns ETrue if interrupts are disabled and EFalse otherwise
*/
TBool InterruptsStatus(TBool aRequest)
	{
	TUint64 daif;
	asm volatile("mrs %0, daif" : "=r"(daif));
	const TBool enabled = (daif&(1<<7))==0;		// bit 7 is set when IRQs are off
	return aRequest ? enabled : !enabled;
	}


/***********************************************************************************
 * Memory of the caller of a system call, which may be a user or the kernel
 ***********************************************************************************/

EXPORT_C TAny* Kern::KUSafeRead(const TAny* aSrc, TAny* aDest, TInt aSize)
	{
	CHECK_DATA_PAGING_SAFE;
	return TheCurrentThread->iNThread.iUserCall ? K::USafeRead(aSrc,aDest,aSize) : SafeRead(aSrc,aDest,aSize);
	}

EXPORT_C TAny* Kern::KUSafeWrite(TAny* aDest, const TAny* aSrc, TInt aSize)
	{
	CHECK_DATA_PAGING_SAFE;
	return TheCurrentThread->iNThread.iUserCall ? K::USafeWrite(aDest,aSrc,aSize) : SafeWrite(aDest,aSrc,aSize);
	}

// The atomic instructions have no form with the rights of user mode. A read with those rights
// first shows that the user has this memory. A write needs no such test: memory that is read
// only for users is read only for the kernel too.
static void CheckUserAddress(TInt& aValue)
	{
	if (TheCurrentThread->iNThread.iUserCall)
		{
		TInt value;
		umemget32(&value, &aValue, sizeof(value));
		}
	}

/**	Increments atomically a counter that's initially positive

It checks the previous CPU mode and if it's User, it only applies user permissions when accessing aValue.
It doesn't increment if aValue is negative or zero.

@param aValue Reference to the counter to increment
@return Previous value of counter
*/
EXPORT_C TInt Kern::KUSafeInc(TInt& aValue)
	{
	CheckUserAddress(aValue);
	return __e32_atomic_tas_ord32(&aValue, 1, 1, 0);
	}

/**	Decrements atomically a counter that's initially positive

It checks the previous CPU mode and if it's User, it only applies user permissions when accessing aValue.
It doesn't decrement if aValue is negative or zero.

@param aValue Reference to the counter to decrement
@return Previous value of counter
*/
EXPORT_C TInt Kern::KUSafeDec(TInt& aValue)
	{
	CheckUserAddress(aValue);
	return __e32_atomic_tas_ord32(&aValue, 1, -1, 0);
	}
