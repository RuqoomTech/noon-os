// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\vectors.cpp
// Noon OS file, not Symbian's: system calls, and exceptions that are not an interrupt. It
// follows __X86Vector20, 21 and __X86VectorExc in e32\nkern\x86\vectors.cia, by Nokia
// Corporation. vectors.S calls it.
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

extern "C" void __AArch64UserModeCallbacks();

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
		__AArch64UserModeCallbacks();
	}

/**	Before going back to user mode
@pre	Interrupts are off
*/
extern "C" void __AArch64UserModeCallbacks()
	{
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	__NK_ASSERT_DEBUG(TheScheduler.iKernCSLocked==0 && !t->iHeldFastMutex);
	t->iUserCall = ETrue;
	t->CallUserModeCallbacks();
	}

/**	Calls the thread's handler for a system call that does not exist */
static void InvalidCall(NThread* aThread)
	{
	NKern::EnableAllInterrupts();
	((void (*)())_LOFF(aThread->iSlowExecTable,SSlowExecTable,iEntries)->iInvalidExecHandler)();
	}

/**	A fast system call: one argument, and it runs with interrupts off

@param	aArgument What the program gave
@param	aNumber Which function
@return	The function's result
@pre	Interrupts are off
@post	Interrupts are off
*/
extern "C" TUint64 __AArch64FastExec(TUint64 aArgument, TUint aNumber)
	{
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	t->iUserCall = ETrue;
	TUint64 r = 0;
	if (aNumber==0)					// not in the table
		{
		NKern::EnableAllInterrupts();
		NKern::WaitForAnyRequest();
		}
	else if (aNumber<(TUint)t->iFastExecTable->iFastExecCount)
		r = ((TUint64 (*)(TUint64))t->iFastExecTable->iFunction[aNumber-1])(aArgument);
	else
		InvalidCall(t);
	NKern::DisableAllInterrupts();
	__AArch64UserModeCallbacks();
	return r;
	}

/**	A slow system call: up to four arguments, and the table says how to call the function

More arguments come in an array of 64-bit words, and the program gives its address as the third
argument. The function gets the address of a copy.

@param	aInfo The program's registers
@param	aNumber Which function
@pre	Interrupts are off
@post	Interrupts are off
*/
extern "C" void __AArch64SlowExec(TAArch64ExcInfo* aInfo, TUint aNumber)
	{
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	t->iUserCall = ETrue;
	const SSlowExecTable* table = _LOFF(t->iSlowExecTable,SSlowExecTable,iEntries);
	if (aNumber>=(TUint)table->iSlowExecCount)
		InvalidCall(t);
	else
		{
		NKern::EnableAllInterrupts();
		const SSlowExecEntry& entry = table->iEntries[aNumber];
		TUint64 args[4] = {aInfo->iX[0], aInfo->iX[1], aInfo->iX[2], aInfo->iX[3]};
		TUint64 extra[8];
		if (entry.iFlags & KExecFlagExtraArgMask)
			{
			const TInt count = ((entry.iFlags & KExecFlagExtraArgMask)>>26) + 1;
			const TUint64* from = (const TUint64*)args[2];
			for (TInt i=0; i<count; ++i)
				{
				extra[i] = 0;
				if (from)			// with the rights of the program: a bad address ends it
					asm volatile("ldtr %0, [%1]" : "=r"(extra[i]) : "r"(from+i) : "memory");
				}
			args[2] = (TUint64)extra;
			}
		if (entry.iFlags & KExecFlagClaim)
			NKern::LockSystem();
		if (entry.iFlags & KExecFlagPreprocess)
			((void (*)(TUint64*, TUint32))table->iPreprocessHandler)(args, entry.iFlags);
		aInfo->iX[0] = ((TUint64 (*)(TUint64, TUint64, TUint64, TUint64))entry.iFunction)
			(args[0], args[1], args[2], args[3]);
		if (entry.iFlags & KExecFlagRelease)
			NKern::UnlockSystem();
		}
	NKern::DisableAllInterrupts();
	__AArch64UserModeCallbacks();
	}

// In ncsched.S
extern "C" void __AArch64FpSave(TUint64* aState);
extern "C" void __AArch64FpLoad(const TUint64* aState);

NThread* AArch64::FpThread;

/**	Gives the floating-point registers to the current thread, which has just used one
@pre	Interrupts are off
*/
extern "C" void __AArch64FpTrap()
	{
	NThread* t = (NThread*)TheScheduler.iCurrentThread;
	if (AArch64::FpThread && AArch64::FpThread!=t)
		__AArch64FpSave(AArch64::FpThread->iFpState);
	if (AArch64::FpThread!=t)
		__AArch64FpLoad(t->iFpState);
	AArch64::FpThread = t;
	AArch64::AllowFp(ETrue);
	}
