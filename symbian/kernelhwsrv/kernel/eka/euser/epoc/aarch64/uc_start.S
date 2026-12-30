// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_start.S
// Noon OS file, not Symbian's: where the kernel enters a program, for each of its threads and
// for each exception that a thread handles by itself.
//
// x0 = why: KModuleEntryReasonProcessInit (0), ThreadInit (1) or Exception (4), of u32std.h
// x1 = the thread's creation info, on the stack, for the first two
// sp = SAArch64UserExcFrame of kernel/aarch64/aarch64.h, for an exception
//

#define FRAME_X			8			// offset of iInfo.iX in SAArch64UserExcFrame
#define FRAME_SP		264			// iInfo.iSpEl0, the stack pointer at the exception
#define FRAME_PC		272			// iInfo.iPc

	.text
	.globl	_E32Startup
	.type	_E32Startup, %function
_E32Startup:
	cmp		w0, #1
	b.hi	1f
	mov		x29, #0						// there is nobody to return to
	mov		x30, #0
	b		RunThread					// RunThread(TBool aNotFirst, SThreadCreateInfo& aInfo)

1:	cmp		w0, #4
	b.ne	CallUserInvariant			// not a reason we know
	mov		x0, sp
	bl		CallUserHandleException		// if the handler leaves, it does not return

	// Go on where the exception was. User mode has no instruction that loads the program
	// counter without using a register, so x17 is lost: the calling convention lets any
	// call destroy it. The flags come back too.
	ldr		x17, [sp, #FRAME_PC+8]		// iInfo.iPstate
	msr		nzcv, x17
	ldp		x0, x1, [sp, #FRAME_X]
	ldp		x2, x3, [sp, #FRAME_X+16]
	ldp		x4, x5, [sp, #FRAME_X+32]
	ldp		x6, x7, [sp, #FRAME_X+48]
	ldp		x8, x9, [sp, #FRAME_X+64]
	ldp		x10, x11, [sp, #FRAME_X+80]
	ldp		x12, x13, [sp, #FRAME_X+96]
	ldp		x14, x15, [sp, #FRAME_X+112]
	ldr		x18, [sp, #FRAME_X+144]
	ldp		x19, x20, [sp, #FRAME_X+152]
	ldp		x21, x22, [sp, #FRAME_X+168]
	ldp		x23, x24, [sp, #FRAME_X+184]
	ldp		x25, x26, [sp, #FRAME_X+200]
	ldp		x27, x28, [sp, #FRAME_X+216]
	ldp		x29, x30, [sp, #FRAME_X+232]
	ldr		x16, [sp, #FRAME_SP]		// put x16 and the address below the old stack, so
	ldr		x17, [sp, #FRAME_X+128]		// that they can be loaded after sp is right
	str		x17, [x16, #-16]!
	ldr		x17, [sp, #FRAME_PC]
	str		x17, [x16, #8]
	mov		sp, x16
	ldp		x16, x17, [sp], #16
	br		x17
	.size	_E32Startup, . - _E32Startup

	.section .note.GNU-stack, "", %progbits
