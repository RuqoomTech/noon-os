// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_utl.cpp
// Noon OS file, not Symbian's: the fast lock and hash functions, which Symbian has in assembly
// only. They follow ..\arm\uc_utl.cia, by Nokia Corporation.
//

#include <u32std.h>
#include <e32base.h>
#include <e32atomics.h>
#include <e32hashtab.h>
#include <e32panic.h>
#include <e32svr.h>

GLREF_C void Panic(TCdtPanic);

EXPORT_C void EmptyFunction()
 //Function with an empty body
	{
	}

/** Gets called for any unreplaced pure virtual methods. */
extern "C" EXPORT_C int __cxa_pure_virtual()
	{
	Panic(EPureVirtualCalled);
	return 0;
	}

/**
iCount is 0 when the lock is free. A thread that takes it or waits for it counts down, so
below -1 there are threads waiting on the semaphore.
*/
EXPORT_C void RFastLock::Wait()
	{
	if (__e32_atomic_add_acq32(&iCount, (TUint32)-1)!=0)
		RSemaphore::Wait();
	}

EXPORT_C TInt RFastLock::Poll()
	{
	TUint32 free=0;
	return __e32_atomic_cas_acq32(&iCount, &free, (TUint32)-1) ? KErrNone : KErrTimedOut;
	}

EXPORT_C void RFastLock::Signal()
	{
	if (__e32_atomic_add_rel32(&iCount, 1)!=(TUint32)-1)
		RSemaphore::Signal();
	}

const TUint32 KOneOverPhi = 0x9E3779B9;

static inline TUint32 Rotate8(TUint32 aVal)
	{
	return (aVal<<8)|(aVal>>24);
	}

/** Exclusive-ORs each four bytes into the hash and multiplies. The rest counts as one more. */
TUint32 DefaultStringHash(const TUint8* aPtr, TInt aLen)
	{
	TUint32 h=0;
	for (; aLen>=4; aLen-=4, aPtr+=4)
		h=(h^(aPtr[0]|(aPtr[1]<<8)|(aPtr[2]<<16)|((TUint32)aPtr[3]<<24)))*KOneOverPhi;
	if (aLen<=0)
		return h;
	h^=aPtr[0];
	if (aLen>1)
		h^=aPtr[1]<<8;
	if (aLen>2)
		h^=aPtr[2]<<16;
	return h*KOneOverPhi;
	}

/**
The same for 16-bit characters, four at a time. The last two are rotated by 8 bits, because
most characters use only their low byte. aLen is in bytes.
*/
TUint32 DefaultWStringHash(const TUint16* aPtr, TInt aLen)
	{
	TUint32 h=0;
	for (; aLen>=8; aLen-=8, aPtr+=4)
		h=(h^(aPtr[0]|((TUint32)aPtr[1]<<16))^Rotate8(aPtr[2]|((TUint32)aPtr[3]<<16)))*KOneOverPhi;
	if (aLen<=0)
		return h;
	h^=aPtr[0];
	if (aLen>=4)
		h^=(TUint32)aPtr[1]<<16;
	if (aLen>4)
		h^=Rotate8(aPtr[2]);
	return h*KOneOverPhi;
	}

/**
@publishedAll
@released

Calculate a 32 bit hash from a 32 bit integer.

@param	aInt	The integer to be hashed.
@return			The calculated 32 bit hash value.
*/
EXPORT_C TUint32 DefaultHash::Integer(const TInt& aInt)
	{
	return (TUint32)aInt*KOneOverPhi;
	}
