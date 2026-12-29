// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\vectors.S
// Noon OS file, not Symbian's: the exception vectors.
//
// An interrupt (IRQ) in the kernel goes to the board's handler. It follows __X86VectorIrq in
// e32\nkern\x86\vectors.cia, by Nokia Corporation.
//
// For now everything else is fatal: the registers are saved and ExcFault, in the kernel or
// the board, reports them. System calls, and interrupts in user mode, come in Phase 3.
//
// Sources: Arm, "Learn the architecture - AArch64 Exception Model" (102412, version 1.3),
// section 5.1.3: table 5-4 has the offsets, and each entry holds 32 instructions. The table
// is aligned to 2 KB.
//

// Offsets in TAArch64ExcInfo. aarch64.h checks them against the class.
#define	EXC_X(n)		((n) * 8)
#define	EXC_SP			248
#define	EXC_SP_EL0		256
#define	EXC_PC			264
#define	EXC_PSTATE		272
#define	EXC_SYNDROME	280
#define	EXC_ADDRESS		288
#define	EXC_VECTOR		296
#define	EXC_SIZE		304

#define	EXC_STACK_SIZE	4096

// Offsets in SAArch64InterruptInfo, also checked by aarch64.h
#define	IRQ_HANDLER		0
#define	IRQ_NEST_COUNT	8
#define	IRQ_STACK_SIZE	4096

// What an interrupt saves on the interrupted stack: x0 to x18, x30, and the two registers
// that the next interrupt overwrites. A C++ function keeps the other registers.
#define	FRAME_X(n)		((n) * 8)
#define	FRAME_X30		152
#define	FRAME_PC		160
#define	FRAME_SIZE		176					// a multiple of 16, as sp must be

// One entry of the table. The stack that was in use may be what went wrong, so nothing here
// uses it. TPIDR_EL1 is a register the processor leaves to software: it holds x0 for a
// moment, and nothing else may use it.
	.macro	VECTOR index
	.balign	128
	msr		tpidr_el1, x0
	adrp	x0, ExcInfo						// x0 = where the registers are saved
	add		x0, x0, :lo12:ExcInfo
	str		x1, [x0, #EXC_X(1)]
	mov		x1, #\index						// x1 = which entry this is
	b		SaveAndReport
	.endm

	.macro	SAVE_FRAME
	sub		sp, sp, #FRAME_SIZE
	stp		x0, x1, [sp, #FRAME_X(0)]
	stp		x2, x3, [sp, #FRAME_X(2)]
	stp		x4, x5, [sp, #FRAME_X(4)]
	stp		x6, x7, [sp, #FRAME_X(6)]
	stp		x8, x9, [sp, #FRAME_X(8)]
	stp		x10, x11, [sp, #FRAME_X(10)]
	stp		x12, x13, [sp, #FRAME_X(12)]
	stp		x14, x15, [sp, #FRAME_X(14)]
	stp		x16, x17, [sp, #FRAME_X(16)]
	stp		x18, x30, [sp, #FRAME_X(18)]
	mrs		x0, elr_el1						// address of the interrupted instruction
	mrs		x1, spsr_el1					// PSTATE at that moment
	stp		x0, x1, [sp, #FRAME_PC]
	.endm

	.macro	RESTORE_FRAME
	ldp		x0, x1, [sp, #FRAME_PC]
	msr		elr_el1, x0
	msr		spsr_el1, x1
	ldp		x0, x1, [sp, #FRAME_X(0)]
	ldp		x2, x3, [sp, #FRAME_X(2)]
	ldp		x4, x5, [sp, #FRAME_X(4)]
	ldp		x6, x7, [sp, #FRAME_X(6)]
	ldp		x8, x9, [sp, #FRAME_X(8)]
	ldp		x10, x11, [sp, #FRAME_X(10)]
	ldp		x12, x13, [sp, #FRAME_X(12)]
	ldp		x14, x15, [sp, #FRAME_X(14)]
	ldp		x16, x17, [sp, #FRAME_X(16)]
	ldp		x18, x30, [sp, #FRAME_X(18)]
	add		sp, sp, #FRAME_SIZE
	.endm

	.text

	.balign	2048
	.globl	__AArch64Vectors
	.type	__AArch64Vectors, %function
__AArch64Vectors:
// In each group of four: synchronous, IRQ, FIQ, SError
	.irp	index, 0, 1, 2, 3				// from the kernel, on the stack pointer SP_EL0
	VECTOR	\index
	.endr
	VECTOR	4								// from the kernel, on SP_EL1: the normal case
	.balign	128
	b		IrqEntry
	VECTOR	6
	VECTOR	7
	.irp	index, 8, 9, 10, 11				// from user mode, 64-bit
	VECTOR	\index
	.endr
	.irp	index, 12, 13, 14, 15			// from user mode, 32-bit
	VECTOR	\index
	.endr
	.balign	128
	.size	__AArch64Vectors, . - __AArch64Vectors

// An interrupt in the kernel. The processor has switched interrupts off.
	.type	IrqEntry, %function
IrqEntry:
	SAVE_FRAME
	adrp	x0, AArch64InterruptInfo
	add		x0, x0, :lo12:AArch64InterruptInfo
	ldr		x2, [x0, #IRQ_HANDLER]
	cbz		x2, 3f							// the board has none: report it
	mov		x1, sp							// x1 = where the registers are

	ldr		w3, [x0, #IRQ_NEST_COUNT]
	add		w3, w3, #1
	str		w3, [x0, #IRQ_NEST_COUNT]
	cbnz	w3, 1f							// already on the interrupt stack: stay there
	adrp	x3, AArch64_IrqStack
	add		x3, x3, :lo12:AArch64_IrqStack
	add		sp, x3, #IRQ_STACK_SIZE			// the stack grows down from here
1:	str		x1, [sp, #-16]!
	blr		x2								// the board's handler
	ldr		x1, [sp]
	mov		sp, x1							// back to the interrupted stack

	adrp	x0, AArch64InterruptInfo
	add		x0, x0, :lo12:AArch64InterruptInfo
	ldr		w3, [x0, #IRQ_NEST_COUNT]
	sub		w3, w3, #1
	str		w3, [x0, #IRQ_NEST_COUNT]
	tbz		w3, #31, 2f						// not negative: another one is not finished
	bl		__AArch64IrqPostamble			// lets a waiting thread run
2:	RESTORE_FRAME
	eret									// back to the interrupted instruction

3:	RESTORE_FRAME
	VECTOR	5								// what the table would do without this entry
	.size	IrqEntry, . - IrqEntry

// x0 = ExcInfo, x1 = number of the entry. x1 is already saved, x0 is in TPIDR_EL1. The
// processor has switched interrupts off.
	.type	SaveAndReport, %function
SaveAndReport:
	str		x1, [x0, #EXC_VECTOR]
	mrs		x1, tpidr_el1					// the original x0
	str		x1, [x0, #EXC_X(0)]
	stp		x2, x3, [x0, #EXC_X(2)]
	stp		x4, x5, [x0, #EXC_X(4)]
	stp		x6, x7, [x0, #EXC_X(6)]
	stp		x8, x9, [x0, #EXC_X(8)]
	stp		x10, x11, [x0, #EXC_X(10)]
	stp		x12, x13, [x0, #EXC_X(12)]
	stp		x14, x15, [x0, #EXC_X(14)]
	stp		x16, x17, [x0, #EXC_X(16)]
	stp		x18, x19, [x0, #EXC_X(18)]
	stp		x20, x21, [x0, #EXC_X(20)]
	stp		x22, x23, [x0, #EXC_X(22)]
	stp		x24, x25, [x0, #EXC_X(24)]
	stp		x26, x27, [x0, #EXC_X(26)]
	stp		x28, x29, [x0, #EXC_X(28)]
	str		x30, [x0, #EXC_X(30)]
	mov		x1, sp
	mrs		x2, sp_el0
	stp		x1, x2, [x0, #EXC_SP]			// both stack pointers
	mrs		x1, elr_el1						// address of the instruction, or of the next one
	mrs		x2, spsr_el1					// PSTATE at that moment
	stp		x1, x2, [x0, #EXC_PC]
	mrs		x1, esr_el1						// why it happened
	mrs		x2, far_el1						// the address that could not be reached
	stp		x1, x2, [x0, #EXC_SYNDROME]

	adrp	x1, ExcStack					// a stack that nothing else uses
	add		x1, x1, :lo12:ExcStack
	add		sp, x1, #EXC_STACK_SIZE

	adrp	x2, ExcCount					// how many exceptions so far?
	ldr		w3, [x2, :lo12:ExcCount]
	add		w4, w3, #1
	str		w4, [x2, :lo12:ExcCount]
	cbz		w3, 1f							// the first: report it
	mov		x0, #0							// the report itself failed: say only that
	cmp		w3, #1
	b.ne	2f								// that failed too: give up
1:	mov		x29, #0							// nobody to return to
	mov		x30, #0
	bl		ExcFault						// ExcFault(TAny* aExcInfo) should not return
2:	wfe
	b		2b
	.size	SaveAndReport, . - SaveAndReport

	.bss
	.balign	16
ExcInfo:	.space	EXC_SIZE
	.balign	16
ExcStack:	.space	EXC_STACK_SIZE
ExcCount:	.space	4

	.section .note.GNU-stack, "", %progbits	// this file needs no executable stack
