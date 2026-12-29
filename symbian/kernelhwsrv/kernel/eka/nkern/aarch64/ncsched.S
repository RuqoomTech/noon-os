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

	.section .note.GNU-stack, "", %progbits
