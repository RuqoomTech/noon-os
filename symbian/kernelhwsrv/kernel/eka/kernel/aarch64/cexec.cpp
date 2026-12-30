// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cexec.cpp
// Noon OS file, not Symbian's: system calls. It follows ..\x86\cexec.cpp, and the system call
// dispatch in C++ of ..\win32\cexec.cpp, both by Nokia Corporation.
//

#include <aarch64_mem.h>
#include "u32std.h"
#include <kernel/cache.h>

GLREF_C TInt CalcKernelHeapUsed();
void GetLatencyValues(TInt aMode, TInt& aCount, TInt* aDest);
void KernMsgTest();
void InvalidExecHandler();
void InvalidFastExec();
void PreprocessHandler(TUint64* aArgs, TUint32 aFlags);

#define __GEN_KERNEL_EXEC_CODE__

#include "execs.h"


/***********************************************************************************
 * User-side executive handlers
 ***********************************************************************************/

#ifdef KEXEC
/** Where the user's code goes on after this system call: the first thing on its stack. */
TLinAddr UserReturnAddress()
	{
	const TLinAddr top = AArch64::SupervisorStackTop(TheCurrentThread->iNThread);
	return ((TAArch64ExcInfo*)top - 1)->iPc;
	}
#endif

TInt ExecHandler::BreakPoint()
	{
	__KTRACE_OPT(KEXEC,Kern::Printf("ExecHandler::Breakpoint"));
	return 0;
	}

TInt ExecHandler::ProfileStart(TInt aProfile)
	{
	(void)aProfile;
	__KTRACE_OPT(KEXEC,Kern::Printf("ExecHandler::ProfileStart(%d) called from %08x",
		aProfile,UserReturnAddress()));
	return 0;
	}

TInt ExecHandler::ProfileEnd(TInt aProfile)
	{
	(void)aProfile;
	__KTRACE_OPT(KEXEC,Kern::Printf("ExecHandler::ProfileEnd(%d) called from %08x",
		aProfile,UserReturnAddress()));
	return 0;
	}

/***********************************************************************************
 * Exec dispatch code
 ***********************************************************************************/

void InvalidExecHandler()
	{
	K::PanicKernExec(EInvalidSystemCall);
	}

/** Fast calls run with interrupts off, and a panic needs them on. */
void InvalidFastExec()
	{
	NKern::EnableAllInterrupts();
	InvalidExecHandler();
	}

/***************************************************************************
 * Look up a handle in the current thread or process handles array
 * On entry aFlags=0xY000000X, where bits 0-5 indicate the type of object referenced.
 * Replaces the first argument by the address of the object, or panics the thread if the
 * handle is invalid.
 * Enter and leave with system locked
 ***************************************************************************/

void PreprocessHandler(TUint64* aArgs, TUint32 aFlags)
	{
	DThread* t = TheCurrentThread;
	aFlags &= 0x3f;
	const TInt handle = (TInt)aArgs[0];
	if (aFlags >= EIpcMessageD)
		{
		RMessageK* m = RMessageK::MessageK(handle, t);
		if (m == NULL || (aFlags != EIpcMessageD && m->iFunction == RMessage2::EDisConnect))
			K::PanicCurrentThread(EBadMessageHandle);
		aArgs[0] = aFlags == EIpcClient ? (TLinAddr)m->iClient : (TLinAddr)m;
		return;
		}
	DObject* obj = Kern::ObjectFromHandle(t, handle, TObjectType(TInt(aFlags)-1));
	if (!obj)
		K::PanicCurrentThread(EBadHandle);
	aArgs[0] = (TLinAddr)obj;
	}

/**
Execute a HAL function. The handler treats pointers as those of its caller, and the caller is
the kernel here, also when a user thread made the system call that led to this.
*/
static TInt HalFunctionForKernel(TInt aGroup, TInt aFunction, TAny* a1, TAny* a2)
	{
	NThread& t = TheCurrentThread->iNThread;
	const TBool user = t.iUserCall;
	t.iUserCall = EFalse;
	const TInt r = ExecHandler::HalFunction(aGroup, aFunction, a1, a2);
	t.iUserCall = user;
	return r;
	}

/**
@pre    No fast mutex can be held.
@pre	Call in a thread context.
@pre	Kernel must be unlocked
@pre	interrupts enabled
*/
EXPORT_C TInt Kern::HalFunction(TInt aGroup, TInt aFunction, TAny* a1, TAny* a2)
	{
	CHECK_PRECONDITIONS(MASK_THREAD_STANDARD,"Kern::HalFunction(TInt, TInt, TAny*, TAny*)");
	return HalFunctionForKernel(aGroup, aFunction, a1, a2);
	}

/**
@pre    No fast mutex can be held.
@pre	Call in a thread context.
@pre	Kernel must be unlocked
@pre	interrupts enabled
*/
EXPORT_C TInt Kern::HalFunction(TInt aGroup, TInt aFunction, TAny* a1, TAny* a2, TInt aDeviceNumber)
	{
	CHECK_PRECONDITIONS(MASK_THREAD_STANDARD,"Kern::HalFunction(TInt, TInt, TAny*, TAny*, TInt)");
	return HalFunctionForKernel(aGroup | (aDeviceNumber<<16), aFunction, a1, a2);
	}


void GetLatencyValues(TInt /*aMode*/, TInt& /*aCount*/, TInt* /*aDest*/)
	{
	}

void dummyMsg(TAny*);
TMessageQue DummyMsgQ(dummyMsg,NULL,NULL,1);

GLDEF_C void InitDummyMsgQ()
	{
	DummyMsgQ.SetDfcQ(K::DfcQ0);
	DummyMsgQ.Receive();
	}

void dummyMsg(TAny*)
	{
	DummyMsgQ.iMessage->Complete(KErrNone,ETrue);
	}

void KernMsgTest()
	{
	TMessageBase& m=Kern::Message();
	m.SendReceive(&DummyMsgQ);
	}


// The nanokernel copies the extra arguments of a system call as 64-bit words (ADR 0036)
__ASSERT_COMPILE(sizeof(SIpcCopyInfo)==3*sizeof(TUint64));
__ASSERT_COMPILE(sizeof(BTrace::SExecExtension)==3*sizeof(TUint64));

TInt ExecHandler::SetFloatingPointMode(TFloatingPointMode /*aMode*/, TFloatingPointRoundingMode /*aRoundingMode*/)
	{
	return KErrNotSupported;
	}
