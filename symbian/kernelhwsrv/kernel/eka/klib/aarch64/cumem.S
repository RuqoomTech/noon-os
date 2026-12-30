// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\klib\aarch64\cumem.S
// Noon OS file, not Symbian's: copies from and to user memory, with the rights of the user.
// The counterpart of ..\arm\cumem.cia, by Nokia Corporation. cumem.cpp calls these.
//
// ldtr and sttr are a load and a store with the rights of user mode. A fault leads to
// Exc::Dispatch, which reads the page in or panics the thread. Unaligned addresses fault
// (ADR 0024), so the size of the steps depends on both addresses.
//

// ldtr and sttr can not move the address on, so every step has an add. x0 = to, x1 = from,
// w2 = size, which may be 0 or less
	.macro	COPY name, load, loadb, store, storeb
	.globl	\name
	.type	\name, %function
\name:
	orr		x4, x0, x1
	tst		x4, #7
	b.eq	1f
	tst		x4, #3
	b.eq	3f
	b		5f

0:	\load	x3, [x1]						// 8 bytes at a time
	add		x1, x1, #8
	\store	x3, [x0]
	add		x0, x0, #8
1:	subs	w2, w2, #8
	b.ge	0b
	add		w2, w2, #8						// what is left
	b		3f

2:	\load	w3, [x1]						// 4 bytes at a time
	add		x1, x1, #4
	\store	w3, [x0]
	add		x0, x0, #4
3:	subs	w2, w2, #4
	b.ge	2b
	add		w2, w2, #4
	b		5f

4:	\loadb	w3, [x1]						// 1 byte at a time
	add		x1, x1, #1
	\storeb	w3, [x0]
	add		x0, x0, #1
5:	subs	w2, w2, #1
	b.ge	4b
	ret
	.size	\name, . - \name
	.endm

	.text

	COPY	AArch64UserGet, ldtr, ldtrb, str, strb
	COPY	AArch64UserPut, ldr, ldrb, sttr, sttrb
	COPY	AArch64UserCopy, ldtr, ldtrb, sttr, sttrb

// AArch64UserSet(TAny* aUserAddr, TUint aValue, TInt aLength)
	.globl	AArch64UserSet
	.type	AArch64UserSet, %function
AArch64UserSet:
	and		w1, w1, #0xff
	mov		x3, #0x0101010101010101
	mul		x3, x1, x3						// the value in all 8 bytes
0:	cmp		w2, #0
	b.le	3f
	tst		x0, #7							// bytes, up to an address that is a multiple of 8
	b.eq	2f
	sttrb	w3, [x0]
	add		x0, x0, #1
	sub		w2, w2, #1
	b		0b
1:	sttr	x3, [x0]
	add		x0, x0, #8
2:	subs	w2, w2, #8
	b.ge	1b
	adds	w2, w2, #8
	b.eq	3f
4:	sttrb	w3, [x0]						// and bytes for the rest
	add		x0, x0, #1
	subs	w2, w2, #1
	b.ne	4b
3:	ret
	.size	AArch64UserSet, . - AArch64UserSet

	.section .note.GNU-stack, "", %progbits	// this file needs no executable stack
