// Copyright (c) 2008-2009 Nokia Corporation and/or its subsidiary(-ies).
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "ARM EABI LICENCE.txt"
// which accompanies this distribution, and is available
// in kernel/eka/compsupp.
//
// Initial Contributors:
// Nokia Corporation - initial contribution.
//
// Contributors:
//
// Description:
// This file is part of scppnwdl.dll.
// 
//

#ifdef __KERNEL_MODE__	// NOON: in ekern.exe, which exports them
#include <kernel/kernel.h>	// NOON:
#define User	Kern	// NOON: the kernel's heap
#else	// NOON:
#include <e32std.h>
#include <e32std_private.h>
#endif	// NOON:

// NOON: the heap's sizes stay 32 bits. A larger one must not become a small one.
static inline TInt HeapSize(T_Size aSize)
	{
	return aSize>(T_Size)KMaxTInt ? KMaxTInt : (TInt)aSize;
	}

EXPORT_C TAny* operator new(T_Size aSize) __NO_THROW	// NOON: was TUint aSize
//
// The global new operator.
//
	{
	return User::Alloc(HeapSize(aSize));	// NOON:
	}

EXPORT_C TAny* operator new[](T_Size aSize) __NO_THROW	// NOON: was TUint aSize
	{
	return User::Alloc(HeapSize(aSize));	// NOON:
	}

#ifndef __KERNEL_MODE__	// NOON: kernel code has no std::nothrow
EXPORT_C TAny* operator new(T_Size aSize, const std::nothrow_t& aNoThrow) __NO_THROW	// NOON: was TUint aSize
//
// The global new operator.
//
	{
	(void) aNoThrow;
	return User::Alloc(HeapSize(aSize));	// NOON:
	}

EXPORT_C TAny* operator new[](T_Size aSize, const std::nothrow_t& aNoThrow) __NO_THROW	// NOON: was TUint aSize
	{
	(void) aNoThrow;
	return User::Alloc(HeapSize(aSize));	// NOON:
	}

#endif	// NOON:

EXPORT_C TAny* operator new(T_Size aSize,TUint anExtraSize) __NO_THROW	// NOON: was TUint aSize
//
// Allocate the requested size plus the extra.
//
	{
	return User::Alloc(HeapSize(aSize + anExtraSize));	// NOON:
	}
