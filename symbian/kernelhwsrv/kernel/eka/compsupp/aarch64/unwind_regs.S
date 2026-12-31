// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\compsupp\aarch64\unwind_regs.S
// Noon OS file, not Symbian's: the registers of a function that throws, and going on in the
// function that catches. The offsets are those of TUnwindRegs in cppabi.h.
//

#define REGS_SIZE	176
#define REGS_X		0				// x19 to x30
#define REGS_D		96				// d8 to d15
#define REGS_SP		160
#define REGS_PC		168

	.text

// Puts a TUnwindRegs for the caller on the stack, and calls \function with its address in \arg.
// The three functions below never return.
	.macro	CAPTURE	name, function, arg
	.globl	\name
	.type	\name, %function
\name:
	.cfi_startproc
	sub		sp, sp, #REGS_SIZE
	.cfi_adjust_cfa_offset REGS_SIZE
	stp		x19, x20, [sp, #REGS_X]
	stp		x21, x22, [sp, #REGS_X+16]
	stp		x23, x24, [sp, #REGS_X+32]
	stp		x25, x26, [sp, #REGS_X+48]
	stp		x27, x28, [sp, #REGS_X+64]
	stp		x29, x30, [sp, #REGS_X+80]
	.cfi_offset x30, REGS_X+88-REGS_SIZE
	stp		d8, d9, [sp, #REGS_D]
	stp		d10, d11, [sp, #REGS_D+16]
	stp		d12, d13, [sp, #REGS_D+32]
	stp		d14, d15, [sp, #REGS_D+48]
	add		x16, sp, #REGS_SIZE
	stp		x16, x30, [sp, #REGS_SP]	// the caller goes on at x30
	mov		\arg, sp
	bl		\function
	brk		#0
	.cfi_endproc
	.size	\name, . - \name
	.endm

// void __cxa_throw(TAny* aObject, std::type_info* aType, void (*aDestructor)(TAny*))
	CAPTURE	__cxa_throw, CxaThrow, x3
// void __cxa_rethrow()
	CAPTURE	__cxa_rethrow, CxaRethrow, x0
// void _Unwind_Resume(TThrown* aThrown): a function has destroyed its objects, go on
	CAPTURE	_Unwind_Resume, UnwindTo, x1

// void UnwindContinue(TThrown* aThrown, TInt aSelector, const TUnwindRegs& aRegs)
// The code that catches finds its arguments in x0 and x1.
	.globl	UnwindContinue
	.hidden	UnwindContinue
	.type	UnwindContinue, %function
UnwindContinue:
	ldp		x19, x20, [x2, #REGS_X]
	ldp		x21, x22, [x2, #REGS_X+16]
	ldp		x23, x24, [x2, #REGS_X+32]
	ldp		x25, x26, [x2, #REGS_X+48]
	ldp		x27, x28, [x2, #REGS_X+64]
	ldp		x29, x30, [x2, #REGS_X+80]
	ldp		d8, d9, [x2, #REGS_D]
	ldp		d10, d11, [x2, #REGS_D+16]
	ldp		d12, d13, [x2, #REGS_D+32]
	ldp		d14, d15, [x2, #REGS_D+48]
	ldp		x16, x17, [x2, #REGS_SP]
	mov		sp, x16
	br		x17
	.size	UnwindContinue, . - UnwindContinue

	.section .note.GNU-stack, "", %progbits
