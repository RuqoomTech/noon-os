// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cexec.S
// Noon OS file, not Symbian's: the parts of the kernel that need exact control of the
// registers. ..\arm\ckernel.cia and csched.cia, by Nokia Corporation, have the same parts.
//
// ldtr and sttr are a load and a store with the rights of user mode. Source: Arm Architecture
// Reference Manual for A-profile (DDI 0487), "LDTR" and "STTR".
//

	.text

/*
 * Exception traps. Trap() returns twice, as setjmp() does: first with 0, and then, if
 * something goes wrong, with the reason. AArch64TrapWithHandler and the others, in
 * ckernel.cpp, return 0 to whoever called Trap().
 */
	.macro	SAVE_STATE
	mov		x9, sp
	stp		x19, x20, [x0]
	stp		x21, x22, [x0, #16]
	stp		x23, x24, [x0, #32]
	stp		x25, x26, [x0, #48]
	stp		x27, x28, [x0, #64]
	stp		x29, x30, [x0, #80]
	str		x9, [x0, #96]
	.endm

	.macro	FUNCTION name
	.globl	\name
	.type	\name, %function
\name:
	.endm

	.macro	END name
	.size	\name, . - \name
	.endm

FUNCTION _ZN8TExcTrap4TrapEv									// TExcTrap::Trap()
	SAVE_STATE
	b		AArch64Trap
END _ZN8TExcTrap4TrapEv

FUNCTION _ZN8TExcTrap4TrapEPFvPS_P7DThreadPvE					// TExcTrap::Trap(TExcTrapHandler)
	SAVE_STATE
	b		AArch64TrapWithHandler
END _ZN8TExcTrap4TrapEPFvPS_P7DThreadPvE

FUNCTION _ZN11TIpcExcTrap4TrapEP7DThread						// TIpcExcTrap::Trap(DThread*)
	SAVE_STATE
	b		AArch64TrapIpc
END _ZN11TIpcExcTrap4TrapEP7DThread

FUNCTION _ZN14TPagingExcTrap4TrapEv								// TPagingExcTrap::Trap()
	SAVE_STATE
	b		AArch64TrapPaging
END _ZN14TPagingExcTrap4TrapEv

// AArch64RestoreTrap(TAny* aState, TInt aResult): Trap() returns once more
FUNCTION AArch64RestoreTrap
	ldp		x19, x20, [x0]
	ldp		x21, x22, [x0, #16]
	ldp		x23, x24, [x0, #32]
	ldp		x25, x26, [x0, #48]
	ldp		x27, x28, [x0, #64]
	ldp		x29, x30, [x0, #80]
	ldr		x9, [x0, #96]
	mov		sp, x9
	mov		w0, w1
	ret
END AArch64RestoreTrap

/*
 * AArch64EnterUserMode(TLinAddr aAddress, TInt aReason, TLinAddr aUserStack, TLinAddr aKernelStack)
 *
 * The program starts with the reason in x0 and its stack pointer in x1. The other registers
 * are cleared, because they hold kernel data. aKernelStack is where the kernel's stack starts
 * at the next system call.
 */
FUNCTION AArch64EnterUserMode
	msr		daifset, #3						// an interrupt here would overwrite elr and spsr
	mov		sp, x3
	msr		elr_el1, x0
	msr		spsr_el1, xzr					// user mode, 64-bit, interrupts on
	msr		sp_el0, x2
	msr		tpidr_el0, xzr
	mov		w0, w1
	mov		x1, x2
	.irp	n, 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30
	mov		x\n, xzr
	.endr
	eret
END AArch64EnterUserMode

// void KPrintf(const char*, ...): the same function, with the name that the nanokernel uses
FUNCTION _Z7KPrintfPKcz
	b		_ZN4Kern6PrintfEPKcz
END _Z7KPrintfPKcz

/*
 * Copies that survive a bad address. They return 0, or the address that could not be reached.
 *
 * Everything between AArch64SafeAccessStart and AArch64SafeAccessEnd follows one rule, which
 * Exc::Dispatch relies on: the return address stays in x30 and sp does not change. After a
 * fault it puts the bad address in x0 and goes on at x30.
 */
	.globl	AArch64SafeAccessStart
AArch64SafeAccessStart:

// x0 = from, x1 = to, w2 = size: a multiple of 4, not 0
	.macro	SAFE_READ load
1:	\load	w3, [x0]
	add		x0, x0, #4
	str		w3, [x1], #4
	subs	w2, w2, #4
	b.ne	1b
	mov		x0, #0
	ret
	.endm

// x0 = to, x1 = from, w2 = size: a multiple of 4, not 0
	.macro	SAFE_WRITE store
1:	ldr		w3, [x1], #4
	\store	w3, [x0]
	add		x0, x0, #4
	subs	w2, w2, #4
	b.ne	1b
	mov		x0, #0
	ret
	.endm

FUNCTION _ZN1K9USafeReadEPKvPvi									// K::USafeRead
	SAFE_READ ldtr
END _ZN1K9USafeReadEPKvPvi

FUNCTION _ZN4Kern8SafeReadEPKvPvi								// Kern::SafeRead
	SAFE_READ ldr
END _ZN4Kern8SafeReadEPKvPvi

FUNCTION _ZN1K10USafeWriteEPvPKvi								// K::USafeWrite
	SAFE_WRITE sttr
END _ZN1K10USafeWriteEPvPKvi

FUNCTION _ZN4Kern9SafeWriteEPvPKvi								// Kern::SafeWrite
	SAFE_WRITE str
END _ZN4Kern9SafeWriteEPvPKvi

	.globl	AArch64SafeAccessEnd
AArch64SafeAccessEnd:

	.section .note.GNU-stack, "", %progbits	// this file needs no executable stack
