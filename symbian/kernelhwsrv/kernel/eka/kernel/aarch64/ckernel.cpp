// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\ckernel.cpp
// Noon OS file, not Symbian's: threads, exceptions and exception traps. It follows
// ..\arm\ckernel.cpp and ckernel.cia, by Nokia Corporation.
//

#include <aarch64_mem.h>

#define iMState		iWaitLink.iSpare1
#define iExiting	iWaitLink.iSpare2

// In cexec.S
extern "C" void AArch64EnterUserMode(TLinAddr aAddress, TInt aReason, TLinAddr aUserStack, TLinAddr aKernelStack) __attribute__((noreturn));
extern "C" void AArch64RestoreTrap(TAny* aState, TInt aResult) __attribute__((noreturn));
extern "C" const TUint8 AArch64SafeAccessStart[];
extern "C" const TUint8 AArch64SafeAccessEnd[];

/********************************************
 * Thread
 ********************************************/

DAArch64PlatThread::~DAArch64PlatThread()
	{
	DThread::Destruct();
	}

TInt DAArch64PlatThread::Context(TDes8& /*aDes*/)
	{
	return KErrNotSupported;
	}

void DAArch64PlatThread::DoExit2()
	{
	}

DProcess* P::NewProcess()
	{
	return new DAArch64PlatProcess;
	}

TInt DAArch64PlatProcess::GetNewThread(DThread*& aThread, SThreadCreateInfo& /*aInfo*/)
//
// Create a new DAArch64PlatThread object
// If aThread=NULL on entry, allocate it on the kernel heap,
// otherwise do in-place construction.
//
	{
	DAArch64PlatThread* pT=(DAArch64PlatThread*)aThread;
	if (!pT)
		pT=(DAArch64PlatThread*)Kern::AllocZ(sizeof(DAArch64PlatThread));
	if (!pT)
		return KErrNoMemory;
	new (pT) DAArch64PlatThread;
	aThread=pT;
	pT->iOwningProcess=this;
	return KErrNone;
	}

/**
Where every thread but the nanokernel's own starts. A user thread goes on in user mode, with
the creation info on its stack.
*/
void DThread::EpocThreadFunction(TAny* aPtr)
	{
	SThreadCreateInfo& info = *(SThreadCreateInfo*)aPtr;	// on the supervisor stack
	DThread* t = TheCurrentThread;
	if (t->iThreadType!=EThreadUser)
		Kern::Exit((*info.iFunction)(info.iPtr));

	// The memory model has filled the stack with 0x29
	const TLinAddr userStack = (t->iUserStackRunAddress+t->iUserStackSize-info.iTotalSize)&~(TLinAddr)15;
	umemput((TAny*)userStack, &info, info.iTotalSize);
	t->iUserThreadState = EUserThreadRunning;

	TLinAddr address;
	TInt reason;
	if (t->iFlags&KThreadFlagOriginal)		// is this first thread in process?
		{
		address = t->iOwningProcess->iCodeSeg->iEntryPtVeneer;
		reason = KModuleEntryReasonProcessInit;
		}
	else
		{
		address = t->iOwningProcess->iReentryPoint;
		reason = KModuleEntryReasonThreadInit;
		}
	AArch64EnterUserMode(address, reason, userStack, AArch64::SupervisorStackTop(t->iNThread));
	}

/********************************************
 * Exceptions
 ********************************************/

static void DumpExcInfo(const TAArch64ExcInfo& a)
	{
	Kern::Printf("Exc %d Esr=%08x Far=%lx", (TInt)a.iVector, (TUint)a.iSyndrome, a.iFaultAddress);
	Kern::Printf("Pc=%lx Pstate=%08x Sp=%lx SpEl0=%lx", a.iPc, (TUint)a.iPstate, a.iSp, a.iSpEl0);
	TInt i;
	for (i=0; i<28; i+=4)
		Kern::Printf("X%02d %lx %lx %lx %lx", i, a.iX[i], a.iX[i+1], a.iX[i+2], a.iX[i+3]);
	Kern::Printf("X%02d %lx %lx %lx", i, a.iX[i], a.iX[i+1], a.iX[i+2]);
	}

static void DumpExcInfoX(const TAArch64ExcInfo& a)
	{
	DumpExcInfo(a);
	if (!NKern::CurrentThread())
		{
		Kern::Printf("No current thread");
		return;
		}
	DThread* thread = Kern::NThreadToDThread(NKern::CurrentThread());
	if (thread)
		{
		TFullName thread_name;
		thread->TraceAppendFullName(thread_name, EFalse);
		Kern::Printf("Thread full name=%S", &thread_name);
		Kern::Printf("Thread ID=%d, KernCSLocked=%d",thread->iId,NKern::KernelLocked());
		}
	else
		Kern::Printf("Thread N/A, KernCSLocked=%d",NKern::KernelLocked());
	}

static TExcType ExceptionType(const TAArch64ExcInfo& a)
	{
	switch (AArch64::ExceptionClass(a))
		{
	case KEsrClassBrk:
		return EExcBreakPoint;
	case KEsrClassPcAlignment:
	case KEsrClassSpAlignment:
		return EExcAlignment;
	case KEsrClassCodeUser:
	case KEsrClassDataUser:
		return EExcPageFault;
	case 0:						// an instruction that does not exist
		return EExcInvalidOpCode;
	default:
		return EExcGeneral;
		}
	}

/** @return True if an instruction of the functions in cexec.S that may meet a bad address. */
TBool Exc::IsMagic(TLinAddr aAddress)
	{
	return aAddress-(TLinAddr)AArch64SafeAccessStart < (TLinAddr)(AArch64SafeAccessEnd-AArch64SafeAccessStart);
	}

/**
Handles an exception in a thread, on its supervisor stack and with interrupts on. When it
returns, the thread goes on with the registers in aPtr.
*/
void Exc::Dispatch(TAny* aPtr, NThread*)
	{
	TAArch64ExcInfo& r=*(TAArch64ExcInfo*)aPtr;
	const TBool user=AArch64::FromUserMode(r);

	if (M::DemandPagingFault(aPtr)==KErrNone)
		return;
	if (M::RamDefragFault(aPtr)==KErrNone)
		return;

	if (!user && AArch64::IsDataAbort(r) && IsMagic(r.iPc))
		{
		// return from the function, with the faulted address
		r.iX[0]=r.iFaultAddress;
		r.iPc=r.iX[30];
		return;
		}

	DThread* pT=TheCurrentThread;
	TExcTrap* xt=pT->iExcTrap;
	if (xt)
		{
		__KTRACE_OPT(KPANIC,DumpExcInfoX(r));
		// current thread wishes to handle exceptions
		(*xt->iHandler)(xt,pT,aPtr);
		}

	if (NKern::HeldFastMutex())	// thread held fast mutex when exception occurred
		Exc::Fault(aPtr);

	NKern::LockSystem();
	if (pT->iThreadType==EThreadUser && user)
		{
		const TExcType type=ExceptionType(r);
		if (pT->IsExceptionHandled(type))
			{
			pT->iFlags |= KThreadFlagLastChance;
			NKern::UnlockSystem();

			// tweak context to call exception handler
			SAArch64UserExcFrame frame;
			memclr(&frame, sizeof(frame));
			frame.iType=type;
			frame.iInfo=r;
			const TLinAddr sp=(r.iSpEl0-sizeof(frame))&~(TLinAddr)15;
			umemput((TAny*)sp, &frame, sizeof(frame));
			r.iSpEl0=sp;
			r.iPc=pT->iOwningProcess->iReentryPoint;
			r.iX[0]=KModuleEntryReasonException;
			return;
			}
		}
	// Fault system before attempting to signal kernel event handler as going to
	// crash anyway so no point trying to handle the event.  Also, stops
	// D_EXC hanging system on crash of critical/permanent thread.
	if (pT->iFlags & (KThreadFlagSystemCritical|KThreadFlagSystemPermanent))
		Exc::Fault(aPtr);
	NKern::UnlockSystem();

	TUint m = DKernelEventHandler::Dispatch(EEventHwExc, aPtr, NULL);
	if (m & (TUint)DKernelEventHandler::EExcHandled)
		return;

	DumpExcInfoX(r);

	// panic current thread
	K::PanicKernExec(ECausedException);
	}

EXPORT_C void Exc::Fault(TAny* aPtr)
	{
	if (aPtr)
		{
		const TAArch64ExcInfo& r=*(const TAArch64ExcInfo*)aPtr;
		TExcInfo e;
		e.iCodeAddress=(TAny*)r.iPc;
		e.iDataAddress=(TAny*)r.iFaultAddress;
		e.iExtraData=(TInt)r.iSyndrome;
		DumpExcInfo(r);
		TheSuperPage().iKernelExcId=(TInt)r.iVector;
		TheSuperPage().iKernelExcInfo=e;
		}
	NKern::DisableAllInterrupts();
	TheScheduler.i_ExcInfo=aPtr;
	Kern::Fault("Exception",K::ESystemException);
	}

extern "C" void ExcFault(TAny* aExcInfo)
	{
	Exc::Fault(aExcInfo);
	}

/********************************************
 * Exception traps
 *
 * Trap() saves the registers that a C++ function keeps for its caller, in cexec.S, and then
 * goes on in one of these. They return to where Trap() was called.
 ********************************************/

static void DefaultExcTrapHandler(TExcTrap* aTrap, DThread*, TAny*)
	{
	aTrap->Exception(KErrBadDescriptor);
	}

extern "C" TInt AArch64TrapWithHandler(TExcTrap* aTrap, TExcTrapHandler aHandler)
	{
	DThread* t=TheCurrentThread;
	aTrap->iHandler=aHandler;
	aTrap->iThread=t;
	t->iExcTrap=aTrap;
	return 0;
	}

extern "C" TInt AArch64Trap(TExcTrap* aTrap)
	{
	return AArch64TrapWithHandler(aTrap, DefaultExcTrapHandler);
	}

extern "C" TInt AArch64TrapIpc(TIpcExcTrap* aTrap, DThread* aClient)
	{
	DThread* t=TheCurrentThread;
	__ASSERT_DEBUG(!t->iIpcClient, K::Fault(K::EIpcClientNotNull));
	t->iIpcClient=aClient;
	return AArch64TrapWithHandler(aTrap, DThread::IpcExcHandler);
	}

extern "C" TInt AArch64TrapPaging(TPagingExcTrap* aTrap)
	{
	DThread* t=TheCurrentThread;
	aTrap->iThread=t;
	t->iPagingExcTrap=aTrap;
	return 0;
	}

TBool TIpcExcTrap::IsTIpcExcTrap()
	{
	return iHandler==(TExcTrapHandler)DThread::IpcExcHandler;
	}

EXPORT_C void TExcTrap::Exception(TInt aResult)
	{
	iThread->iExcTrap=NULL;
	iThread->iPagingExcTrap=NULL;
	AArch64RestoreTrap(iState, aResult);
	}

void TPagingExcTrap::Exception(TInt aResult)
	{
	iThread->iPagingExcTrap=NULL;
	AArch64RestoreTrap(iState, aResult);
	}

// cexec.S expects the registers at the start: x19 to x30, and sp
__ASSERT_COMPILE(EXC_TRAP_CTX_SZ*sizeof(TUint32)==13*sizeof(TUint64));
__ASSERT_COMPILE(_FOFF(TExcTrap,iState)==0);
__ASSERT_COMPILE(_FOFF(TPagingExcTrap,iState)==0);
