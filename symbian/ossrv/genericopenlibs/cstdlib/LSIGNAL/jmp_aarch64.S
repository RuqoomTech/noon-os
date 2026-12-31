/*
* Copyright (c) 2026 RuqoomTech.
* All rights reserved.
* This component and the accompanying materials are made available
* under the terms of "Eclipse Public License v1.0"
* which accompanies this distribution, and is available
* at the URL "http://www.eclipse.org/legal/epl-v10.html".
*
* Description:
* setjmp and longjmp for AArch64, as JMP_MARM.CIA is for ARM. A jmp_buf (setjmp.h) holds what a
* function must keep for its caller (Arm IHI 0055, "Procedure Call Standard", 6.1): x19 to x30, the
* stack pointer and the low halves of v8 to v15.
*/

	.text

	// int setjmp(jmp_buf) - returns 0
	.globl	setjmp
	.type	setjmp, %function
	.p2align 2
setjmp:
	mov	x9, sp
	stp	x19, x20, [x0]
	stp	x21, x22, [x0, #16]
	stp	x23, x24, [x0, #32]
	stp	x25, x26, [x0, #48]
	stp	x27, x28, [x0, #64]
	stp	x29, x30, [x0, #80]		// x30: where setjmp returns
	str	x9, [x0, #96]
	stp	d8, d9, [x0, #112]
	stp	d10, d11, [x0, #128]
	stp	d12, d13, [x0, #144]
	stp	d14, d15, [x0, #160]
	mov	w0, #0
	ret
	.size	setjmp, . - setjmp

	// void longjmp(jmp_buf, int value) - setjmp returns again, with value, or 1 if value is 0
	.globl	longjmp
	.type	longjmp, %function
	.p2align 2
longjmp:
	ldp	x19, x20, [x0]
	ldp	x21, x22, [x0, #16]
	ldp	x23, x24, [x0, #32]
	ldp	x25, x26, [x0, #48]
	ldp	x27, x28, [x0, #64]
	ldp	x29, x30, [x0, #80]
	ldr	x9, [x0, #96]
	ldp	d8, d9, [x0, #112]
	ldp	d10, d11, [x0, #128]
	ldp	d12, d13, [x0, #144]
	ldp	d14, d15, [x0, #160]
	mov	sp, x9
	cmp	w1, #0
	csinc	w0, w1, wzr, ne			// value, or 0 + 1
	ret
	.size	longjmp, . - longjmp
