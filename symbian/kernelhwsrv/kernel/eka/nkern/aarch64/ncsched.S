// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncsched.S
// Noon OS file, not Symbian's: the part of the thread switch that needs exact registers. The
// rest is __AArch64Reschedule in ncsched.cpp. The offsets are those of SThreadStack.
//

	.text

// void TScheduler::Reschedule()
//
// Enter with the kernel locked, interrupts on or off.
// Returns with the kernel unlocked and interrupts off, when this thread runs again.
	.globl	_ZN10TScheduler10RescheduleEv
	.type	_ZN10TScheduler10RescheduleEv, %function
_ZN10TScheduler10RescheduleEv:
	sub		sp, sp, #112					// an SThreadStack on this thread's stack
	mrs		x2, sp_el0
	mrs		x3, tpidr_el0
	stp		x2, x3, [sp]
	stp		x19, x20, [sp, #16]
	stp		x21, x22, [sp, #32]
	stp		x23, x24, [sp, #48]
	stp		x25, x26, [sp, #64]
	stp		x27, x28, [sp, #80]
	stp		x29, x30, [sp, #96]
	mov		x0, sp
	bl		__AArch64Reschedule				// picks the next thread, returns its iSavedSP

	mov		sp, x0							// from here on, the next thread's stack
	ldp		x2, x3, [sp]
	msr		sp_el0, x2
	msr		tpidr_el0, x3
	ldp		x19, x20, [sp, #16]
	ldp		x21, x22, [sp, #32]
	ldp		x23, x24, [sp, #48]
	ldp		x25, x26, [sp, #64]
	ldp		x27, x28, [sp, #80]
	ldp		x29, x30, [sp, #96]
	add		sp, sp, #112
	ret										// to its x30; __StartThread if it is new
	.size	_ZN10TScheduler10RescheduleEv, . - _ZN10TScheduler10RescheduleEv

// void __AArch64FpSave(TUint64* aState), void __AArch64FpLoad(const TUint64* aState)
// The floating-point registers of a program. The assembler refuses them otherwise.
	.arch_extension	simd
	.globl	__AArch64FpSave
	.type	__AArch64FpSave, %function
__AArch64FpSave:
	st1		{v0.2d-v3.2d}, [x0], #64		// unlike stp, this needs only 8 bytes of alignment
	st1		{v4.2d-v7.2d}, [x0], #64
	st1		{v8.2d-v11.2d}, [x0], #64
	st1		{v12.2d-v15.2d}, [x0], #64
	st1		{v16.2d-v19.2d}, [x0], #64
	st1		{v20.2d-v23.2d}, [x0], #64
	st1		{v24.2d-v27.2d}, [x0], #64
	st1		{v28.2d-v31.2d}, [x0], #64
	mrs		x1, fpcr
	mrs		x2, fpsr
	stp		x1, x2, [x0]
	ret
	.size	__AArch64FpSave, . - __AArch64FpSave

	.globl	__AArch64FpLoad
	.type	__AArch64FpLoad, %function
__AArch64FpLoad:
	ld1		{v0.2d-v3.2d}, [x0], #64
	ld1		{v4.2d-v7.2d}, [x0], #64
	ld1		{v8.2d-v11.2d}, [x0], #64
	ld1		{v12.2d-v15.2d}, [x0], #64
	ld1		{v16.2d-v19.2d}, [x0], #64
	ld1		{v20.2d-v23.2d}, [x0], #64
	ld1		{v24.2d-v27.2d}, [x0], #64
	ld1		{v28.2d-v31.2d}, [x0], #64
	ldp		x1, x2, [x0]
	msr		fpcr, x1
	msr		fpsr, x2
	ret
	.size	__AArch64FpLoad, . - __AArch64FpLoad

	.section .note.GNU-stack, "", %progbits
