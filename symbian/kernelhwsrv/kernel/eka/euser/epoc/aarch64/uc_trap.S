// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_trap.S
// Noon OS file, not Symbian's: saves and restores the registers that a function must keep for
// its caller, for TRAP and User::Leave(). They follow ..\arm\uc_trp.cia, by Nokia Corporation.
//
// x0 = TTrap*. Its first member, iState, has room for the 21 registers.
//

	.text

// TInt TTrap::Trap(TInt& aResult)
// Returns 0. After a leave it returns once more, and then the result is 1.
	.globl	_ZN5TTrap4TrapERi
	.type	_ZN5TTrap4TrapERi, %function
_ZN5TTrap4TrapERi:
	stp		x19, x20, [x0]
	stp		x21, x22, [x0, #16]
	stp		x23, x24, [x0, #32]
	stp		x25, x26, [x0, #48]
	stp		x27, x28, [x0, #64]
	stp		x29, x30, [x0, #80]
	stp		d8, d9, [x0, #96]
	stp		d10, d11, [x0, #112]
	stp		d12, d13, [x0, #128]
	stp		d14, d15, [x0, #144]
	mov		x2, sp
	str		x2, [x0, #160]
	b		DoTrap						// TInt DoTrap(TTrap* aFrame, TInt& aResult)
	.size	_ZN5TTrap4TrapERi, . - _ZN5TTrap4TrapERi

// void DoLeave(TTrap* aFrame)
	.globl	DoLeave
	.hidden	DoLeave
	.type	DoLeave, %function
DoLeave:
	ldp		x19, x20, [x0]
	ldp		x21, x22, [x0, #16]
	ldp		x23, x24, [x0, #32]
	ldp		x25, x26, [x0, #48]
	ldp		x27, x28, [x0, #64]
	ldp		x29, x30, [x0, #80]
	ldp		d8, d9, [x0, #96]
	ldp		d10, d11, [x0, #112]
	ldp		d12, d13, [x0, #128]
	ldp		d14, d15, [x0, #144]
	ldr		x2, [x0, #160]
	mov		sp, x2
	mov		w0, #1
	ret									// to where Trap() was called
	.size	DoLeave, . - DoLeave

	.section .note.GNU-stack, "", %progbits
