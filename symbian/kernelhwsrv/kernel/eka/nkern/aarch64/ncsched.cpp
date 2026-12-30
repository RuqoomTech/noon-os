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
// lock.
//

#define __INCLUDE_NTHREADBASE_DEFINES__
#include <aarch64.h>

// --- Thread switch ---

/**	Picks the thread that should run now
The rules are those of e32\nkern\win32\ncsched.cpp, which is Symbian's own C++ version.
*/
static NThreadBase* SelectThread(TScheduler& aS)
	{
	NThreadBase* t = (NThreadBase*)aS.First();		// never empty: the null thread is ready

	if (t->iTime == 0 && !t->Alone())
		{
		// Its timeslice is over and another thread has the same priority
		aS.iTimeSliceExpireCounter++;
		if (t->iHeldFastMutex)
			{
			t->iHeldFastMutex->iWaiting = 1;		// the other one's turn comes at the signal
			return t;
			}
		t->iTime = t->iTimeslice;
		t = (NThreadBase*)t->iNext;
		aS.iQueue[t->iPriority] = t;				// now the first of its priority
		}

	const TBool needsSystemLock = t->i_ThrdAttr & KThreadAttImplicitSystemLock;
	if (t->iHeldFastMutex)
		{
		if (t->iHeldFastMutex != &aS.iLock && needsSystemLock && aS.iLock.iHoldingThread)
			t->iHeldFastMutex->iWaiting = 1;
		}
	else if (t->iWaitFastMutex && t->iWaitFastMutex->iHoldingThread)
		{
		t = t->iWaitFastMutex->iHoldingThread;		// let it finish with the mutex
		}
	else if (needsSystemLock && aS.iLock.iHoldingThread)
		{
		t = aS.iLock.iHoldingThread;
		aS.iLock.iWaiting = 1;
		}
	return t;
	}

/**	The C++ part of TScheduler::Reschedule, called by it in ncsched.S
Runs waiting DFCs and picks the next thread, until no interrupt has asked for more. All of
this still happens on the old thread's stack.

@param	aSavedSP Where the old thread's registers are
@return	Where the next thread's are, with interrupts off and the kernel unlocked. It is the
		same place if the thread stays the same.
*/
extern "C" TLinAddr __AArch64Reschedule(TLinAddr aSavedSP)
	{
	TScheduler& s = TheScheduler;
	s.iCurrentThread->iSavedSP = aSavedSP;
	FOREVER
		{
		NKern::DisableAllInterrupts();
		if (s.iDfcPendingFlag)
			s.QueueDfcs();							// returns with interrupts off
		if (!s.iRescheduleNeededFlag)
			break;
		s.iRescheduleNeededFlag = FALSE;
		NKern::EnableAllInterrupts();

		NThreadBase* t = SelectThread(s);
#ifdef BTRACE_CPU_USAGE
		if (s.iCpuUsageFilter)
			s.iBTraceHandler(BTRACE_HEADER_C(4,BTrace::ECpuUsage,BTrace::ENewThreadContext),
				0,BTRACE_WORD(t),0,0,0,0,0);
#endif
		s.iCurrentThread = t;
		if (t->i_ThrdAttr & KThreadAttAddressSpace)
			((void (*)())s.iProcessHandler)();		// it looks at iCurrentThread
		}
	// Another thread's floating-point registers may be loaded. They are exchanged only when this
	// thread uses them: __AArch64FpTrap.
	AArch64::AllowFp(AArch64::FpThread==s.iCurrentThread);
	s.iKernCSLocked = 0;
	return s.iCurrentThread->iSavedSP;
	}

/**	Lets the holder of a fast mutex run, because the current thread waits for the mutex
As on x86, Reschedule finds the holder by itself. A thread of higher priority goes first.

@pre	Kernel locked. Returns with the kernel unlocked and interrupts off.
*/
void TScheduler::YieldTo(NThreadBase*)
	{
	RescheduleNeeded();
	TScheduler::Reschedule();
	}

/**	Says what kind of code is running
@return	One of NKern::TContext, without EEscaped
*/
EXPORT_C TInt NKern::CurrentContext()
	{
	if (AArch64InterruptInfo.iIrqNestCount >= 0)
		return NKern::EInterrupt;
	if (TheScheduler.iInIDFC)
		return NKern::EIDFC;
	return NKern::EThread;
	}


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

// Records the start or the end of an interrupt, if that is switched on.
static inline void TraceInterrupt(BTrace::TCpuUsage aWhat)
	{
#ifdef BTRACE_CPU_USAGE
	if (TheScheduler.iCpuUsageFilter)
		TheScheduler.iBTraceHandler(BTRACE_HEADER(4,BTrace::ECpuUsage,aWhat),0,0,0,0,0,0,0);
#else
	(void)aWhat;
#endif
	}

/**	Calls the board's interrupt handler
Called by the interrupt entry in vectors.S, on the interrupt stack, with interrupts disabled.
*/
extern "C" void __AArch64IrqDispatch()
	{
	TraceInterrupt(BTrace::EIrqStart);
	((void (*)())AArch64InterruptInfo.iIrqHandler)();
	}

/**	The end of an interrupt: lets a waiting thread or IDFC run
Called by the interrupt entry in vectors.S, on the interrupted stack, with interrupts
disabled.
*/
extern "C" void __AArch64IrqPostamble()
	{
	// Not if this interrupt came on top of another. If the kernel is locked, NKern::Unlock
	// does it later.
	if (AArch64InterruptInfo.iIrqNestCount < 0 && KernCSLocked() == 0 && ReschedulePending())
		{
		KernCSLocked() = 1;
		NKern::EnableAllInterrupts();
		TScheduler::Reschedule();	// returns with the kernel unlocked and interrupts off
		return;						// its own trace records already say that this one ended
		}
	TraceInterrupt(BTrace::EIrqEnd);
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
