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
// A system call (SVC) goes to the thread's own tables, through vectors.cpp. The first use of
// floating point by a program, after another program used it, exchanges the registers.
//
// Anything else is an exception. If a thread caused it, the thread's own handler gets it: in
// the full kernel, Exc::Dispatch. If not, it is fatal: ExcFault, in the kernel or the board,
// reports the registers.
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
	FATAL	\index
	.endm

	.macro	FATAL index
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
	.balign	128								// from user mode, 64-bit
	// The supervisor stack is empty then, and always there. Its first thing is a TAArch64ExcInfo.
	sub		sp, sp, #EXC_SIZE
	stp		x0, x1, [sp, #EXC_X(0)]
	mrs		x1, esr_el1
	ubfx	x0, x1, #26, #6					// what kind of exception?
	cmp		x0, #0x15						// KEsrClassSvc
	b.eq	SystemCall
	cmp		x0, #0x07						// KEsrClassFp
	b.eq	FloatingPoint
	ldp		x0, x1, [sp, #EXC_X(0)]
	add		sp, sp, #EXC_SIZE
	FATAL	8
	.balign	128
	b		UserIrqEntry
	VECTOR	10
	VECTOR	11
	.irp	index, 12, 13, 14, 15			// from user mode, 32-bit
	VECTOR	\index
	.endr
	.balign	128
	.size	__AArch64Vectors, . - __AArch64Vectors

// An interrupt. The processor has switched interrupts off. From user mode, the stack here is
// the thread's supervisor stack, which is empty then. The thread switch keeps SP_EL0.
	.macro	IRQ_ENTRY name, index, user
	.type	\name, %function
\name:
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
	bl		__AArch64IrqDispatch			// calls the board's handler
	ldr		x1, [sp]
	mov		sp, x1							// back to the interrupted stack

	adrp	x0, AArch64InterruptInfo
	add		x0, x0, :lo12:AArch64InterruptInfo
	ldr		w3, [x0, #IRQ_NEST_COUNT]
	sub		w3, w3, #1
	str		w3, [x0, #IRQ_NEST_COUNT]
	bl		__AArch64IrqPostamble			// lets a waiting thread run
	.if		\user
	bl		__AArch64UserModeCallbacks
	.endif
	RESTORE_FRAME
	eret									// back to the interrupted instruction

3:	RESTORE_FRAME
	VECTOR	\index							// what the table would do without this entry
	.size	\name, . - \name
	.endm

	IRQ_ENTRY IrqEntry, 5, 0
	IRQ_ENTRY UserIrqEntry, 9, 1

// SVC in user mode: x0 and x1 are saved, x1 = ESR_EL1, and its low 16 bits are the number in the
// instruction. The program's arguments were in x0 to x3. Interrupts are off.
	.type	SystemCall, %function
SystemCall:
	stp		x29, x30, [sp, #EXC_X(29)]
	mrs		x29, elr_el1					// where the program goes on
	mrs		x30, spsr_el1
	stp		x29, x30, [sp, #EXC_PC]
	add		x29, sp, #EXC_X(29)				// a frame, so that a report can say who called
	tbz		w1, #15, 1f						// EXECUTIVE_FAST

	ldr		x0, [sp, #EXC_X(0)]				// a fast call: its argument. The vector used x0
	and		w1, w1, #0x7fff
	bl		__AArch64FastExec				// keeps x19 to x28, as any function does
	ldp		x29, x30, [sp, #EXC_PC]
	msr		elr_el1, x29
	msr		spsr_el1, x30
	ldp		x29, x30, [sp, #EXC_X(29)]
	add		sp, sp, #EXC_SIZE
	eret

1:	stp		x2, x3, [sp, #EXC_X(2)]			// a slow call: all registers are saved
	stp		x4, x5, [sp, #EXC_X(4)]
	stp		x6, x7, [sp, #EXC_X(6)]
	stp		x8, x9, [sp, #EXC_X(8)]
	stp		x10, x11, [sp, #EXC_X(10)]
	stp		x12, x13, [sp, #EXC_X(12)]
	stp		x14, x15, [sp, #EXC_X(14)]
	stp		x16, x17, [sp, #EXC_X(16)]
	stp		x18, x19, [sp, #EXC_X(18)]
	stp		x20, x21, [sp, #EXC_X(20)]
	stp		x22, x23, [sp, #EXC_X(22)]
	stp		x24, x25, [sp, #EXC_X(24)]
	stp		x26, x27, [sp, #EXC_X(26)]
	str		x28, [sp, #EXC_X(28)]
	mrs		x2, sp_el0
	add		x3, sp, #EXC_SIZE
	stp		x3, x2, [sp, #EXC_SP]
	mov		x2, #8
	stp		x1, xzr, [sp, #EXC_SYNDROME]
	str		x2, [sp, #EXC_VECTOR]
	and		w1, w1, #0x7fff
	mov		x0, sp
	bl		__AArch64SlowExec				// puts the result in the saved x0
	b		RestoreAll
	.size	SystemCall, . - SystemCall

// A program used a floating-point register that belongs to another thread. Interrupts are off.
	.type	FloatingPoint, %function
FloatingPoint:
	ldp		x0, x1, [sp, #EXC_X(0)]
	add		sp, sp, #EXC_SIZE
	SAVE_FRAME
	bl		__AArch64FpTrap
	RESTORE_FRAME
	eret									// the instruction runs again
	.size	FloatingPoint, . - FloatingPoint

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
	b.ne	3f								// that failed too: give up
	b		2f
1:	mov		x19, x0							// x19 = the registers
	mov		x29, #0							// nobody to return to
	mov		x30, #0
	bl		__AArch64ExcFrame				// can a thread's own handler have it?
	cbnz	x0, HandleException
	mov		x0, x19
2:	mov		x29, #0
	mov		x30, #0
	bl		ExcFault						// ExcFault(TAny* aExcInfo) should not return
3:	wfe
	b		3b
	.size	SaveAndReport, . - SaveAndReport

// x0 = the registers, now on the thread's supervisor stack
	.type	HandleException, %function
HandleException:
	adrp	x2, ExcCount
	str		wzr, [x2, :lo12:ExcCount]		// this one is no longer in ExcInfo
	mov		sp, x0							// the stack goes on below them
	// Make a frame, so that a report can say who was running
	ldr		x29, [x0, #EXC_X(29)]
	ldr		x30, [x0, #EXC_PC]
	stp		x29, x30, [sp, #-16]!
	mov		x29, sp
	bl		__AArch64ExcDispatch
	add		sp, sp, #16

RestoreAll:
	ldp		x0, x1, [sp, #EXC_PC]			// the handler may have changed any of them
	msr		elr_el1, x0
	msr		spsr_el1, x1
	ldr		x0, [sp, #EXC_SP_EL0]
	msr		sp_el0, x0
	ldp		x0, x1, [sp, #EXC_X(0)]
	ldp		x2, x3, [sp, #EXC_X(2)]
	ldp		x4, x5, [sp, #EXC_X(4)]
	ldp		x6, x7, [sp, #EXC_X(6)]
	ldp		x8, x9, [sp, #EXC_X(8)]
	ldp		x10, x11, [sp, #EXC_X(10)]
	ldp		x12, x13, [sp, #EXC_X(12)]
	ldp		x14, x15, [sp, #EXC_X(14)]
	ldp		x16, x17, [sp, #EXC_X(16)]
	ldp		x18, x19, [sp, #EXC_X(18)]
	ldp		x20, x21, [sp, #EXC_X(20)]
	ldp		x22, x23, [sp, #EXC_X(22)]
	ldp		x24, x25, [sp, #EXC_X(24)]
	ldp		x26, x27, [sp, #EXC_X(26)]
	ldp		x28, x29, [sp, #EXC_X(28)]
	ldr		x30, [sp, #EXC_X(30)]
	add		sp, sp, #EXC_SIZE				// where the stack was: __AArch64ExcFrame checks that
	eret
	.size	HandleException, . - HandleException

	.bss
	.balign	16
ExcInfo:	.space	EXC_SIZE
	.balign	16
ExcStack:	.space	EXC_STACK_SIZE
ExcCount:	.space	4

	.section .note.GNU-stack, "", %progbits	// this file needs no executable stack
