// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\include\nkern\aarch64\nk_plat.h
// Noon OS file, not Symbian's: the AArch64 part of the nanokernel's headers (ADR 0011).
// It follows e32\include\nkern\x86\nk_plat.h, by Nokia Corporation.
//
// None of the *_MACHINE_CODED__ switches is defined, so the nanokernel uses its shared C++
// versions, as on x86.

/**
 @file
 @internalComponent
*/

#ifndef __NK_AARCH64_H__
#define __NK_AARCH64_H__
#include <nk_cpu.h>

// The sizes the port relies on (ADR 0013).
__ASSERT_COMPILE(sizeof(TInt)==4 && sizeof(TUint)==4);
__ASSERT_COMPILE(sizeof(TInt32)==4 && sizeof(TUint32)==4);
__ASSERT_COMPILE(sizeof(TInt64)==8 && sizeof(TUint64)==8);
__ASSERT_COMPILE(sizeof(TAny*)==8);
__ASSERT_COMPILE(sizeof(T_IntPtr)==8 && sizeof(T_UintPtr)==8 && sizeof(TLinAddr)==8);
__ASSERT_COMPILE(sizeof(T_Size)==sizeof(sizeof(TInt)));

// TScheduler member data
#define	i_ExcInfo			iExtras[15]		// pointer to exception info for crash debugger

#define	IRQ_STACK_SIZE		4096

class NThread : public NThreadBase
	{
public:
	TInt Create(SNThreadCreateInfo& aInfo, TBool aInitial);
	inline void Stillborn()
		{}
	};

#endif
