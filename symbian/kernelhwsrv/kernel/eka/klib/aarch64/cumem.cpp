// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\klib\aarch64\cumem.cpp
// Noon OS file, not Symbian's: copies between the kernel and the caller of a system call. The
// counterpart of ..\arm\cumem.cia, by Nokia Corporation. klib.h describes the functions.
//
// Those that start with "ku" serve a user or the kernel. NThread::iUserCall says which.
//

#include <aarch64_mem.h>

extern "C" {

// In cumem.S. They move words where the addresses allow it, as the "32" functions promise.
void AArch64UserGet(TAny* aKernAddr, const TAny* aUserAddr, TInt aLength);
void AArch64UserPut(TAny* aUserAddr, const TAny* aKernAddr, TInt aLength);
void AArch64UserCopy(TAny* aUserDst, const TAny* aUserSrc, TInt aLength);
void AArch64UserSet(TAny* aUserAddr, TUint aValue, TInt aLength);

static inline TBool CallerIsUser()
	{
	return ((NThread*)NKern::CurrentThread())->iUserCall;
	}

void kumemget_no_paging_assert(TAny* aKernAddr, const TAny* aAddr, TInt aLength)
	{
	if (CallerIsUser())
		AArch64UserGet(aKernAddr, aAddr, aLength);
	else
		memcpy(aKernAddr, aAddr, aLength);
	}

void kumemput_no_paging_assert(TAny* aAddr, const TAny* aKernAddr, TInt aLength)
	{
	if (CallerIsUser())
		AArch64UserPut(aAddr, aKernAddr, aLength);
	else
		memcpy(aAddr, aKernAddr, aLength);
	}

EXPORT_C void kumemget(TAny* aKernAddr, const TAny* aAddr, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	kumemget_no_paging_assert(aKernAddr, aAddr, aLength);
	}

EXPORT_C void kumemget32(TAny* aKernAddr, const TAny* aAddr, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	kumemget_no_paging_assert(aKernAddr, aAddr, aLength);
	}

EXPORT_C void kumemput(TAny* aAddr, const TAny* aKernAddr, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	kumemput_no_paging_assert(aAddr, aKernAddr, aLength);
	}

EXPORT_C void kumemput32(TAny* aAddr, const TAny* aKernAddr, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	kumemput_no_paging_assert(aAddr, aKernAddr, aLength);
	}

EXPORT_C void kumemset(TAny* aAddr, const TUint8 aValue, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	if (CallerIsUser())
		AArch64UserSet(aAddr, aValue, aLength);
	else
		memset(aAddr, aValue, aLength);
	}

EXPORT_C void umemget(TAny* aKernAddr, const TAny* aUserAddr, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	AArch64UserGet(aKernAddr, aUserAddr, aLength);
	}

EXPORT_C void umemget32(TAny* aKernAddr, const TAny* aUserAddr, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	AArch64UserGet(aKernAddr, aUserAddr, aLength);
	}

EXPORT_C void umemput(TAny* aUserAddr, const TAny* aKernAddr, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	AArch64UserPut(aUserAddr, aKernAddr, aLength);
	}

EXPORT_C void umemput32(TAny* aUserAddr, const TAny* aKernAddr, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	AArch64UserPut(aUserAddr, aKernAddr, aLength);
	}

EXPORT_C void umemset(TAny* aUserAddr, const TUint8 aValue, TInt aLength)
	{
	CHECK_DATA_PAGING_SAFE;
	AArch64UserSet(aUserAddr, aValue, aLength);
	}

void uumemcpy(TAny* aUserDst, const TAny* aUserSrc, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	AArch64UserCopy(aUserDst, aUserSrc, aLength);
	}

void uumemcpy32(TAny* aUserDst, const TAny* aUserSrc, TInt aLength)
	{
	CHECK_PAGING_SAFE;
	AArch64UserCopy(aUserDst, aUserSrc, aLength);
	}

}
