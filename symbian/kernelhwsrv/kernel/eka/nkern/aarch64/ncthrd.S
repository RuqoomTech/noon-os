// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncthrd.S
// Noon OS file, not Symbian's: the first code of a new thread. It follows __StartThread in
// e32\nkern\arm\ncutils.cia, by Nokia Corporation.
//

	.text

// The thread switch comes here the first time a thread runs, with interrupts off and the
// kernel unlocked. NThread::Create put the function in x19 and its parameter in x20.
	.globl	__StartThread
	.type	__StartThread, %function
__StartThread:
	msr		daifclr, #3						// IRQ and FIQ on
	mov		x0, x20
	blr		x19
	bl		_ZN5NKern4ExitEv				// the function returned: NKern::Exit()
	.size	__StartThread, . - __StartThread

	.section .note.GNU-stack, "", %progbits
