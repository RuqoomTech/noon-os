// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncthrd.cpp
// Noon OS file, not Symbian's: thread creation and exit. It follows
// e32\nkern\x86\ncthrd.cpp and e32\nkern\arm\ncthrd.cpp, by Nokia Corporation.
//

#include <e32cmn.h>
#include <aarch64.h>

// Room for an interrupt, a thread switch that runs an IDFC, and one more interrupt during
// it: about 670 bytes, plus what the IDFC and the thread itself need
const TInt KNThreadMinStackSize = 0x400;

// The processor needs this much alignment for the stack pointer
const TInt KStackAlign = 16;

extern "C" void __StartThread();		// ncthrd.S
extern "C" void __DoForcedExit();

/**	Builds a new thread's first stack frame, so that Reschedule can switch to it.
The initial thread is the code that is already running, so it needs no frame.

@return	KErrNone, or KErrArgument if the stack, the parameter block or the priority is wrong
*/
TInt NThread::Create(SNThreadCreateInfo& aInfo, TBool aInitial)
	{
	const TInt blockSize = aInfo.iParameterBlockSize;
	if (blockSize < 0 || (blockSize & 7) != 0)
		return KErrArgument;
	if (!aInfo.iStackBase || aInfo.iStackSize < KNThreadMinStackSize
		|| aInfo.iStackSize - KNThreadMinStackSize < blockSize)
		return KErrArgument;
	TInt r=NThreadBase::Create(aInfo,aInitial);
	if (r!=KErrNone)
		return r;
	iUserCall = EFalse;
	memclr(iFpState, sizeof(iFpState));
	if (!aInitial)
		{
		// From the top of the stack down: the parameter block, if there is one, then the frame
		TLinAddr sp = (iStackBase + iStackSize - blockSize) & ~TLinAddr(KStackAlign-1);
		const TAny* parameter = aInfo.iParameterBlock;
		if (blockSize)
			{
			wordmove((TAny*)sp, aInfo.iParameterBlock, blockSize);
			parameter = (const TAny*)sp;
			}
		SThreadStack* stack = (SThreadStack*)sp - 1;
		memclr(stack, sizeof(SThreadStack));	// x29 = 0 also ends the list of stack frames
		stack->iX[KFrameFunction] = (TUint64)aInfo.iFunction;
		stack->iX[KFrameParameter] = (TUint64)parameter;
		stack->iLr = (TUint64)__StartThread;
		iSavedSP = (TLinAddr)stack;
		}
	else
		{
		NKern::EnableAllInterrupts();
		}
#ifdef BTRACE_THREAD_IDENTIFICATION
	BTrace4(BTrace::EThreadIdentification,BTrace::ENanoThreadCreate,this);
#endif
	return KErrNone;
	}

// Called by a thread which has been forced to exit, instead of what it was doing.
// Interrupts are off here and the kernel is unlocked.
void __DoForcedExit()
	{
	NKern::EnableAllInterrupts();
	NKern::Lock();				// before iCsCount=0, or the thread could be suspended
	NThreadBase* pC = TheScheduler.iCurrentThread;
	pC->iCsCount = 0;
	pC->Exit();					// this won't return
	}

/**	Makes a thread that is not running call Exit when it next runs.
@pre	Kernel locked.
*/
void NThreadBase::ForceExit()
	{
	((SThreadStack*)iSavedSP)->iLr = (TUint64)__DoForcedExit;
	}

// ARM notes here how the thread last left user mode, for a debugger that reads the user's
// registers of a dead thread. Here they are always in the same place. Empty on x86.
void NThreadBase::OnKill()
	{
	}

void NThreadBase::OnExit()
	{
	NKern::Lock();
	if (AArch64::FpThread==this)
		AArch64::FpThread = 0;		// nobody needs its floating-point registers any more
	NKern::Unlock();
	}
