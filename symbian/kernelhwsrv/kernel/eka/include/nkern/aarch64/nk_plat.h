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
public:
	// Whether a user or the kernel called the function that runs now. ARM finds it in spsr_svc.
	TBool iUserCall;
	// The user's floating-point registers while another thread's are loaded: v0 to v31, FPCR, FPSR
	TUint64 iFpState[66];
	};

/**
What a thread that is not running has on its stack, at iSavedSP: the registers that a C++
function keeps for its caller. The thread switch saves and loads them. NThread::Create
builds one for a new thread. The counterpart of SThreadStack on x86.
*/
struct SThreadStack
	{
	TUint64	iSpEl0;				// SP_EL0, the user's stack pointer
	TUint64	iTpidrEl0;			// TPIDR_EL0, the user's thread ID
	TUint64	iX[10];				// x19 to x28
	TUint64	iFp;				// x29
	TUint64	iLr;				// x30: where the thread goes on
	};

__ASSERT_COMPILE(_FOFF(SThreadStack,iX) == 16);
__ASSERT_COMPILE(_FOFF(SThreadStack,iLr) == 104);
__ASSERT_COMPILE(sizeof(SThreadStack) == 112);		// a multiple of 16, as sp must be

// Where __StartThread, in ncthrd.S, looks for them
const TInt KFrameFunction = 0;		// x19
const TInt KFrameParameter = 1;		// x20

#endif
