// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncsched.cpp
// Noon OS file, not Symbian's: the thread switch, interrupts off and on, and the kernel
// lock. The thread switch is still a stub.
//

#include <aarch64.h>

__STUB void TScheduler::Reschedule()
	{ __STUB_STOP(); }

__STUB void TScheduler::YieldTo(NThreadBase* /*aThread*/)
	{ __STUB_STOP(); }


// --- Interrupts off and on ---
// DAIF holds the interrupt masks: bit 7 (I) for IRQ, bit 6 (F) for FIQ; 1 means off. In
// DAIFSET and DAIFCLR the same two are bits 1 and 0. Source: Arm Architecture Reference
// Manual for A-profile (DDI 0487), "DAIF, Interrupt Mask Bits".
//
// "memory" stops the compiler from moving memory accesses across the change.
const TUint64 KDaifIrqFiq = 0xc0;

/** Disable all maskable interrupts

@return	Cookie to pass into RestoreInterrupts(): the old mask bits, 0 if both were on
*/
EXPORT_C TInt NKern::DisableAllInterrupts()
	{
	TUint64 daif;
	asm volatile("mrs %0, daif" : "=r"(daif));
	asm volatile("msr daifset, #3" : : : "memory");
	return (TInt)(daif & KDaifIrqFiq);
	}

/** Enable all maskable interrupts
*/
EXPORT_C void NKern::EnableAllInterrupts()
	{
	asm volatile("msr daifclr, #3" : : : "memory");
	}

/** Restore the interrupt mask to the state before DisableAllInterrupts()

@param	aLevel Cookie returned by DisableAllInterrupts()
*/
EXPORT_C void NKern::RestoreInterrupts(TInt aLevel)
	{
	TUint64 daif;
	asm volatile("mrs %0, daif" : "=r"(daif));
	daif = (daif & ~KDaifIrqFiq) | ((TUint64)aLevel & KDaifIrqFiq);
	asm volatile("msr daif, %0" : : "r"(daif) : "memory");
	}


// --- Kernel lock ---
// An interrupt can come between any two instructions here, so the order of the reads and
// writes matters, and volatile keeps it. Adding to the count needs no atomic instruction:
// an interrupt leaves the count as it found it.
static inline volatile TInt& KernCSLocked()
	{ return TheScheduler.iKernCSLocked; }

// ARM and x86 read both flags as one word.
static inline TBool ReschedulePending()
	{
	return *(volatile TUint8*)&TheScheduler.iRescheduleNeededFlag
		|| *(volatile TUint8*)&TheScheduler.iDfcPendingFlag;
	}

/**	Locks the kernel
Increments iKernCSLocked, thereby deferring IDFCs and preemption.

@pre	Thread or IDFC context. Don't call from ISRs.
*/
EXPORT_C void NKern::Lock()
	{
	KernCSLocked() = KernCSLocked() + 1;
	}

/**	Locks the kernel and returns a pointer to the current thread
Increments iKernCSLocked, thereby deferring IDFCs and preemption.

@pre	Thread or IDFC context. Don't call from ISRs.
*/
EXPORT_C NThread* NKern::LockC()
	{
	KernCSLocked() = KernCSLocked() + 1;
	return (NThread*)TheScheduler.iCurrentThread;
	}

/**	Unlocks the kernel
Decrements iKernCSLocked; if it becomes zero and IDFCs or a reschedule are
pending, calls the scheduler to process them.

@pre	Thread or IDFC context. Don't call from ISRs.
*/
EXPORT_C void NKern::Unlock()
	{
	const TInt count = KernCSLocked() - 1;
	KernCSLocked() = count;
	// Look at the flags only after unlocking. The other way round, an interrupt in between
	// would find the kernel locked and leave a reschedule that nobody runs.
	if (count == 0 && ReschedulePending())
		{
		KernCSLocked() = 1;
		TScheduler::Reschedule();	// returns with the kernel unlocked and interrupts off
		NKern::EnableAllInterrupts();
		}
	}

/**	The end of an interrupt: lets a waiting thread or IDFC run
Called by the interrupt entry in vectors.S, on the interrupted stack, with interrupts
disabled, and only if no other interrupt is still being handled.
*/
extern "C" void __AArch64IrqPostamble()
	{
	if (KernCSLocked() != 0 || !ReschedulePending())
		return;						// if locked, NKern::Unlock does it later
	KernCSLocked() = 1;
	NKern::EnableAllInterrupts();
	TScheduler::Reschedule();		// returns with the kernel unlocked and interrupts off
	}

/**	Allows IDFCs and rescheduling if they are pending.
If IDFCs or a reschedule are pending and iKernCSLocked is exactly equal to 1
calls the scheduler to process the IDFCs and possibly reschedule.

@return	Nonzero if the scheduler was called, zero if not.
@pre	Thread or IDFC context. Don't call from ISRs.
*/
EXPORT_C TInt NKern::PreemptionPoint()
	{
	if (!ReschedulePending() || KernCSLocked() != 1)
		return EFalse;
	TScheduler::Reschedule();		// returns with the kernel unlocked and interrupts off
	KernCSLocked() = 1;
	NKern::EnableAllInterrupts();
	return ETrue;
	}
