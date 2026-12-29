// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\include\kernel\aarch64\aarch64.h
// Noon OS file, not Symbian's: the AArch64 processor header (ADR 0011), the counterpart of
// e32\include\kernel\x86\x86.h.
//

/**
 @file
 @internalComponent
*/

#ifndef __AARCH64_H__
#define __AARCH64_H__
#include <nk_priv.h>

/**
What the interrupt entry in nkern/aarch64/vectors.S needs. It uses the offsets below.
*/
struct SAArch64InterruptInfo
	{
	TLinAddr iIrqHandler;		// set by the board, 0 until then
	TInt iIrqNestCount;			// -1 outside interrupts, 0 in one, 1 in one on top of that
	};

__ASSERT_COMPILE(_FOFF(SAArch64InterruptInfo,iIrqHandler) == 0);
__ASSERT_COMPILE(_FOFF(SAArch64InterruptInfo,iIrqNestCount) == 8);

extern "C" SAArch64InterruptInfo AArch64InterruptInfo;
extern "C" TUint64 AArch64_IrqStack[IRQ_STACK_SIZE/8];
__ASSERT_COMPILE(IRQ_STACK_SIZE == 4096);

class AArch64
	{
public:
	IMPORT_C static void SetIrqHandler(TLinAddr aHandler);
	};

/**
The registers at an exception, as nkern/aarch64/vectors.S saves them. The counterpart of
TArmExcInfo and TX86ExcInfo.
*/
class TAArch64ExcInfo
	{
public:
	TUint64	iX[31];				// x0 to x30. x30 is the link register
	TUint64	iSp;				// SP_EL1, the kernel's stack pointer
	TUint64	iSpEl0;				// SP_EL0, the user's
	TUint64	iPc;				// ELR_EL1
	TUint64	iPstate;			// SPSR_EL1
	TUint64	iSyndrome;			// ESR_EL1: the reason
	TUint64	iFaultAddress;		// FAR_EL1
	TUint64	iVector;			// entry of the vector table, 0 to 15
	};

__ASSERT_COMPILE(_FOFF(TAArch64ExcInfo,iSp) == 248);
__ASSERT_COMPILE(_FOFF(TAArch64ExcInfo,iPc) == 264);
__ASSERT_COMPILE(_FOFF(TAArch64ExcInfo,iSyndrome) == 280);
__ASSERT_COMPILE(_FOFF(TAArch64ExcInfo,iVector) == 296);
__ASSERT_COMPILE(sizeof(TAArch64ExcInfo) == 304);

/**
Prints the name of the stub that was called and stops. The board supplies it.
*/
extern "C" void NKStub(const char* aName) __attribute__((noreturn));

/**
A stub: a function that the nanokernel needs and that is not written yet (ADR 0014).

	__STUB void NKern::Lock()
		{ __STUB_STOP(); }

__STUB puts it in a section of its own. The linker script marks where that section starts
and ends, so the list of stubs can be read from the image.
*/
#define	__STUB			__attribute__((section(".text.stub"), noinline))
#define	__STUB_STOP()	NKStub(__PRETTY_FUNCTION__)

#endif
