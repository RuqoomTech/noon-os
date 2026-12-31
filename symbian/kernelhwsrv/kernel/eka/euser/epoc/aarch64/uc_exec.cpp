// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_exec.cpp
// Noon OS file, not Symbian's: system calls that need more than the usual instruction. It
// follows ..\x86\uc_exec.cpp and uc_exec.cia, by Nokia Corporation.
//

#define __GEN_USER_EXEC_CODE__

#include <e32svr.h>
#include <e32atomics.h>
#include <u32exec.h>

/******************************************************************************
 * The kernel copies the array or structure of the third argument itself (ADR 0033)
 ******************************************************************************/
__NAKED__ TInt Exec::SessionSend(TInt /*aHandle*/, TInt /*aFunction*/, TAny* /*aPtr*/, TRequestStatus* /*aStatus*/)
	{
	SLOW_EXEC4(EExecSessionSend);
	}

__NAKED__ TInt Exec::SessionSendSync(TInt /*aHandle*/, TInt /*aFunction*/, TAny* /*aPtr*/, TRequestStatus* /*aStatus*/)
	{
	SLOW_EXEC4(EExecSessionSendSync);
	}

__NAKED__ TInt Exec::MessageIpcCopy(TInt /*aHandle*/, TInt /*aParam*/, SIpcCopyInfo& /*aInfo*/, TInt /*anOffset*/)
	{
	SLOW_EXEC4(EExecMessageIpcCopy);
	}

__NAKED__ TInt Exec::BTraceOut(TUint32 /*a0*/, TUint32 /*a1*/, const BTrace::SExecExtension& /*aExtension*/, TInt /*aDataSize*/)
	{
	SLOW_EXEC4(EExecBTraceOut);
	}

__NAKED__ TInt Exec::BTraceOutBig(TUint32 /*a0*/, TUint32 /*a1*/, const BTrace::SExecExtension& /*aExtension*/, TInt /*aDataSize*/)
	{
	SLOW_EXEC4(EExecBTraceOutBig);
	}

__NAKED__ TInt Exec::UTraceOut(TUint32 /*a0*/, TUint32 /*a1*/, const BTrace::SExecExtension& /*aExtension*/, TInt /*aDataSize*/)
	{
	SLOW_EXEC4(EExecUTraceOut);
	}

void ExitCurrentThread(TExitType aType, TInt aReason, const TDesC8* aCategory)
	{
	Exec::ThreadKill(KCurrentThreadHandle, aType, aReason, aCategory);
	}

EXPORT_C void RThread::RequestComplete(TRequestStatus*& aStatus, TInt aReason) const
/**
Signals this thread that an asynchronous request originating from this thread,
is complete.

The request is associated with the specified request status object supplied
by this thread.

Typically, the caller of this function is the service provider responsible
for satisfying the request made by this thread.

The request is completed with the completion code passed in aReason. This
value is copied into this thread's request status, *aStatus, before signalling
this thread's request semaphore.

The meaning of the completion code is a matter of convention to be decided
between the service provider and this thread.

In a client-server situation, completion of a request takes place in the context
of the server thread, but the pointer is interpreted in the address space
of the client.

It is often the case in client-server situations that the client and the server
are in the same address space (i.e. the same process).

Setting the pointer to the request status to NULL is a convenience, not all
servers need it.

@param aStatus A reference to a pointer to the request status originally
supplied by this thread. This is a pointer into this thread's
address space, which may be different to the thread currently
executing (this code). On return, the pointer to the request
status is set to NULL.

@param aReason The completion code of this request.
*/
	{
	TRequestStatus* const status = (TRequestStatus*)__e32_atomic_swp_ord_ptr(&aStatus, 0);
	if (status)
		{
		*(TInt*)status = aReason;	// only the reason: the flags say that the request was pending, which the (NOON: 64-bit)
									// active scheduler checks
		Exec::ThreadRequestSignal(iHandle);
		}
	}

/**
Signal this threads request semaphore.

This is similar to RThread::RequestComplete() except that no TRequestStatus object
is modified.

May only be used to signal a thread in the same process as the callers.

@panic KERN-EXEC 46 if the thread is not in the same process as the callers
*/
EXPORT_C void RThread::RequestSignal() const
	{
	Exec::ThreadRequestSignal(iHandle);
	}

/******************************************************************************
 * Trace records. Programs have addresses below 2 GB (ADR 0023), so they fit 32 bits.
 ******************************************************************************/

const TUint32 KFiltered = BTrace::EMissingRecord<<(BTrace::EFlagsIndex*8);	// this flag means filtered here

static inline TUint32 Address32(const TAny* aPtr)
	{
	return (TUint32)(T_UintPtr)aPtr;
	}

static TBool Trace(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3, TInt aDataSize, const TAny* aPc)
	{
	BTrace::SExecExtension ext;
	ext.iA2 = a2;
	ext.iA3 = a3;
	ext.iPc = Address32(aPc);
	return Exec::BTraceOut(a0,a1,ext,aDataSize);
	}

static TBool TraceBig(TUint32 a0, TUint32 a1, const TAny* aData, TInt aDataSize, const TAny* aPc)
	{
	const TUint32* data = (const TUint32*)aData;
	if((TUint)aDataSize>KMaxBTraceDataArray+4u)
		{
		BTrace::SExecExtension ext;
		ext.iA2 = 0;
		ext.iA3 = Address32(aData);
		ext.iPc = Address32(aPc);
		return Exec::BTraceOutBig(a0,a1,ext,aDataSize);
		}
	if((TUint)aDataSize>8u)
		return Trace(a0+4, a1, data[0], Address32(data+1), aDataSize-4, aPc);
	return Trace(a0+aDataSize, a1, aDataSize ? data[0] : 0,
		(TUint)aDataSize>4u ? data[1] : Address32(aData), 0, aPc);
	}

#define CALLER __builtin_return_address(0)

EXPORT_C TBool BTrace::Out(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	return Trace(a0, a1, a2, a3, 0, CALLER);
	}

EXPORT_C TBool BTrace::OutX(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	return Trace(a0, a1, a2, a3, 0, CALLER);
	}

EXPORT_C TBool BTrace::OutN(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	return Trace(a0, a1, a2, Address32(aData), aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutNX(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	return Trace(a0, a1, a2, Address32(aData), aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutBig(TUint32 a0, TUint32 a1, const TAny* aData, TInt aDataSize)
	{
	return TraceBig(a0, a1, aData, aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutFiltered(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	return Trace(a0|KFiltered, a1, a2, a3, 0, CALLER);
	}

EXPORT_C TBool BTrace::OutFilteredX(TUint32 a0, TUint32 a1, TUint32 a2, TUint32 a3)
	{
	return Trace(a0|KFiltered, a1, a2, a3, 0, CALLER);
	}

EXPORT_C TBool BTrace::OutFilteredN(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	return Trace(a0|KFiltered, a1, a2, Address32(aData), aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutFilteredNX(TUint32 a0, TUint32 a1, TUint32 a2, const TAny* aData, TInt aDataSize)
	{
	return Trace(a0|KFiltered, a1, a2, Address32(aData), aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutFilteredBig(TUint32 a0, TUint32 a1, const TAny* aData, TInt aDataSize)
	{
	return TraceBig(a0|KFiltered, a1, aData, aDataSize, CALLER);
	}

EXPORT_C TBool BTrace::OutFilteredPcFormatBig(TUint32 aHeader, TUint32 aModuleUid, TUint32 aPc, TUint16 aFormatId, const TAny* aData, TInt aDataSize)
	{
	BTrace::SExecExtension ext;
	ext.iA2 = aFormatId;
	ext.iA3 = Address32(aData);
	ext.iPc = aPc;
	aHeader |= KFiltered;

	if((TUint)aDataSize>KMaxBTraceDataArray)
		return Exec::UTraceOut(aHeader,aModuleUid,ext,aDataSize);
	return Exec::BTraceOut(aHeader+4,aModuleUid,ext,aDataSize);
	}
