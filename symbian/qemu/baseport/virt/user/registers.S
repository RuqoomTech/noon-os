// TInt64 KeepRegisters(TUint64 aSeed, TUint64 aLoops)
//
// Gives every register that a program has a value of its own, waits, and looks whether they are
// all still there. Returns 0 if they are. Other threads run meanwhile, and interrupts arrive.

	.arch_extension	simd
	.text
	.globl	KeepRegisters
	.type	KeepRegisters, %function
KeepRegisters:
	stp		x29, x30, [sp, #-112]!
	stp		x19, x20, [sp, #16]
	stp		x21, x22, [sp, #32]
	stp		x23, x24, [sp, #48]
	stp		x25, x26, [sp, #64]
	stp		x27, x28, [sp, #80]
	str		x0, [sp, #96]				// the seed
	msr		tpidr_el0, x0
	mov		x2, x0
	.irp	n, 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	add		x3, x2, #(100 + \n)
	dup		v\n\().2d, x3
	.endr
	mov		x0, x1						// how long to wait
	mov		x1, x2
	.irp	n, 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30
	add		x\n, x1, #\n
	.endr
1:	subs	x0, x0, #1
	b.ne	1b

	.irp	n, 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30
	sub		x\n, x\n, x1				// n is left
	sub		x\n, x\n, #\n				// and now nothing
	orr		x0, x0, x\n
	.endr
	ldr		x2, [sp, #96]
	sub		x3, x1, x2
	orr		x0, x0, x3
	mrs		x3, tpidr_el0
	sub		x3, x3, x2
	orr		x0, x0, x3
	.irp	n, 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
	add		x3, x2, #(100 + \n)
	umov	x4, v\n\().d[0]
	umov	x5, v\n\().d[1]
	sub		x4, x4, x3
	sub		x5, x5, x3
	orr		x0, x0, x4
	orr		x0, x0, x5
	.endr

	ldp		x19, x20, [sp, #16]
	ldp		x21, x22, [sp, #32]
	ldp		x23, x24, [sp, #48]
	ldp		x25, x26, [sp, #64]
	ldp		x27, x28, [sp, #80]
	ldp		x29, x30, [sp], #112
	ret
	.size	KeepRegisters, . - KeepRegisters

	.section .note.GNU-stack, "", %progbits
