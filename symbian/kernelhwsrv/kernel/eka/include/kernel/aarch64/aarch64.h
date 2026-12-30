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

#ifdef __STANDALONE_NANOKERNEL__
#include <nk_priv.h>
#else
#include <e32const.h>
#include <plat_priv.h>
#include <assp.h>
#endif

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

class TAArch64ExcInfo;

class AArch64
	{
public:
	IMPORT_C static void SetIrqHandler(TLinAddr aHandler);
	static void Init1Interrupts();
	static NThread* FpThread;		// whose floating-point registers are loaded, or 0
	inline static void AllowFp(TBool aAllow);
	inline static TLinAddr SupervisorStackTop(const NThread& aThread);
	inline static TUint ExceptionClass(const TAArch64ExcInfo& aInfo);
	inline static TBool IsDataAbort(const TAArch64ExcInfo& aInfo);
	inline static TBool FromUserMode(const TAArch64ExcInfo& aInfo);
public:
#ifndef __STANDALONE_NANOKERNEL__
	static Asic* TheAsic;
#endif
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

// Bits 31 to 26 of ESR_EL1 say what kind of exception it was. Source: Arm Architecture
// Reference Manual for A-profile (DDI 0487), "ESR_EL1, Exception Syndrome Register".
const TInt KEsrClassShift = 26;
const TUint KEsrClassMask = 0x3f;
const TUint KEsrClassFp = 0x07;				// floating point is switched off
const TUint KEsrClassSvc = 0x15;			// SVC: a system call
const TUint KEsrClassCodeUser = 0x20;		// no access to an instruction, in user mode
const TUint KEsrClassCodeKernel = 0x21;		// the same, in the kernel
const TUint KEsrClassPcAlignment = 0x22;
const TUint KEsrClassDataUser = 0x24;		// no access to data, in user mode
const TUint KEsrClassDataKernel = 0x25;		// the same, in the kernel
const TUint KEsrClassSpAlignment = 0x26;
const TUint KEsrClassBrk = 0x3c;			// BRK, which __crash() uses

inline TUint AArch64::ExceptionClass(const TAArch64ExcInfo& aInfo)
	{ return (TUint)(aInfo.iSyndrome>>KEsrClassShift)&KEsrClassMask; }

inline TBool AArch64::IsDataAbort(const TAArch64ExcInfo& aInfo)
	{
	const TUint c = ExceptionClass(aInfo);
	return c==KEsrClassDataUser || c==KEsrClassDataKernel;
	}

/**
Says whether a program may use the floating-point registers now, or should cause an exception.
The kernel itself always may. Bits 21 and 20 of CPACR_EL1 (DDI 0487, "CPACR_EL1").
*/
inline void AArch64::AllowFp(TBool aAllow)
	{ asm volatile("msr cpacr_el1, %0" : : "r"(aAllow ? TUint64(3)<<20 : TUint64(1)<<20)); }

/**
Where the supervisor stack of a user thread starts, whenever it enters the kernel. The first
thing there is a TAArch64ExcInfo with the user's registers.
*/
inline TLinAddr AArch64::SupervisorStackTop(const NThread& aThread)
	{ return (aThread.iStackBase+aThread.iStackSize)&~(TLinAddr)15; }

/** What a user thread finds on its stack when its exception handler starts. */
struct SAArch64UserExcFrame
	{
	TInt64 iType;				// TExcType
	TAArch64ExcInfo iInfo;
	};

/** @return True if it happened in user mode: PSTATE.M, bits 3 to 0, is 0 there. */
inline TBool AArch64::FromUserMode(const TAArch64ExcInfo& aInfo)
	{ return (aInfo.iPstate&0xf)==0; }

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
