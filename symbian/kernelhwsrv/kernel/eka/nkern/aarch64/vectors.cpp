// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\vectors.cpp
// Noon OS file, not Symbian's: what to do with an exception that is not an interrupt or a
// system call. It follows __X86VectorExc in e32\nkern\x86\vectors.cia, by Nokia Corporation.
// vectors.S calls it.
//

#define __INCLUDE_NTHREADBASE_DEFINES__
#include <aarch64.h>

// What a handler needs of the stack, at least
const TInt KExceptionStackRoom = 0x200;

/**	Finds a place for the registers on the stack of the thread that caused the exception

The thread's own handler can only run there, because another thread may run before it is done.
An exception in an interrupt, or while the kernel is locked, has no handler; nor has one when
the stack itself may be what went wrong.

@param	aInfo The registers
@return	Where they are now, which is where the stack goes on, or 0 if the exception is fatal
@pre	Interrupts are off. This runs on a stack of its own.
*/
extern "C" TAArch64ExcInfo* __AArch64ExcFrame(const TAArch64ExcInfo* aInfo)
	{
	const TUint entry = (TUint)aInfo->iVector;
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	if ((entry!=4 && entry!=8)					// not caused by the thread's own instruction
			|| !t || !t->iHandlers || !t->iHandlers->iExceptionHandler
			|| AArch64InterruptInfo.iIrqNestCount>=0 || TheScheduler.iKernCSLocked!=0)
		return 0;

	const TLinAddr top = AArch64::SupervisorStackTop(*t);
	const TLinAddr sp = entry==8 ? top : aInfo->iSp;
	if ((sp&15) || sp>top || sp<t->iStackBase+sizeof(TAArch64ExcInfo)+KExceptionStackRoom)
		return 0;
	TAArch64ExcInfo* const frame = (TAArch64ExcInfo*)sp-1;
	*frame = *aInfo;
	return frame;
	}

/**	Calls the thread's exception handler

@param	aInfo The registers. The thread goes on with them, as the handler leaves them.
@pre	Interrupts are off. This runs on the thread's own supervisor stack.
@post	Interrupts are off
*/
extern "C" void __AArch64ExcDispatch(TAArch64ExcInfo* aInfo)
	{
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	const TBool user = AArch64::FromUserMode(*aInfo);
	if (user)
		t->iUserCall = ETrue;
	NKern::EnableAllInterrupts();
	t->iHandlers->iExceptionHandler(aInfo, t);
	NKern::DisableAllInterrupts();
	if (user)
		t->CallUserModeCallbacks();
	}

/**	Before an interrupt returns to user mode
@pre	Interrupts are off
*/
extern "C" void __AArch64UserModeCallbacks()
	{
	TheScheduler.iCurrentThread->CallUserModeCallbacks();
	}
