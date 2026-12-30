// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\memmodel\epoc\flexible\aarch64\xkernel.cpp
// Noon OS file, not Symbian's: it follows ..\arm\xkernel.cpp, by Nokia Corporation.
//

#include <aarch64_mem.h>
#include "mm.h"

TInt DAArch64PlatThread::SetupContext(SThreadCreateInfo& /*aInfo*/)
	{
	iNThread.SetAddressSpace(iOwningProcess);
	iNThread.SetAttributes(KThreadAttAddressSpace);
	// OK to get this thread's owning process os asid as the process can't free
	// it's asid while this thread is being created because the current thread
	// has the same owning process.
	MM::IpcAliasPde(iAliasPdePtr,((DMemModelProcess*)iOwningProcess)->OsAsid());
	return KErrNone;
	}

// Whether aAddress is in [aBase, aBase+aSize). The copies in cumem.S move up to 8 bytes at a
// time, but never touch a byte outside the range. The subtraction can not go below zero, and
// an end that wraps round does no harm.
static inline TBool IsInRange(TLinAddr aAddress, TLinAddr aBase, TLinAddr aSize)
	{
	return aAddress>=aBase && aAddress-aBase<aSize;
	}

TIpcExcTrap::TExcLocation TIpcExcTrap::ExcLocation(DThread* aThread, TAny* aContext)
	{
	TAArch64ExcInfo& info=*(TAArch64ExcInfo*)aContext;
	if (AArch64::IsDataAbort(info))
		{
		const TLinAddr va=info.iFaultAddress;
		const TLinAddr aliasAddr = ((DMemModelThread*)aThread)->iAliasLinAddr;
		const TBool remoteError = aliasAddr ? (va^aliasAddr)<(TLinAddr)KPageSize
											: IsInRange(va,iRemoteBase,iSize);
		if (remoteError)
			return EExcRemote;
		if (iLocalBase && IsInRange(va,iLocalBase,iSize))
			return EExcLocal;
		}
	return EExcUnknown;
	}
