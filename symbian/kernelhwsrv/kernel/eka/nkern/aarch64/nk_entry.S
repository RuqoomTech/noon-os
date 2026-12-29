// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\nk_entry.S
// Noon OS file, not Symbian's: the kernel's first code after the board's own start-up.
// It follows the GCC version in e32\nkern\arm\nk_entry.cia, by Nokia Corporation.
//

	.text

// void _E32Startup(TLinAddr aRomHeader, TLinAddr aSuperPage)
//
// Needs a stack and a cleared .bss. Does not return. The linker script supplies
// __init_array_start and __init_array_end.
	.globl	_E32Startup
	.type	_E32Startup, %function
_E32Startup:
	adrp	x2, RomHeaderAddress				// page that holds RomHeaderAddress
	str		x0, [x2, :lo12:RomHeaderAddress]	// store aRomHeader there
	adrp	x2, SuperPageAddress				// page that holds SuperPageAddress
	str		x1, [x2, :lo12:SuperPageAddress]	// store aSuperPage there

	adrp	x2, __AArch64Vectors				// from here on an exception is reported
	add		x2, x2, :lo12:__AArch64Vectors
	msr		vbar_el1, x2
	isb											// before the next instruction runs

	bl		HwInit0								// the board's first setup

	adrp	x19, __init_array_start				// x19 = first global constructor. Calls keep
	add		x19, x19, :lo12:__init_array_start	//   x19 and x20
	adrp	x20, __init_array_end				// x20 = end of the list
	add		x20, x20, :lo12:__init_array_end
1:	cmp		x19, x20							// all called?
	b.hs	2f
	ldr		x0, [x19], #8						// take the next address and move on
	blr		x0									// call that constructor
	b		1b

2:	bl		KernelMain							// does not return
	brk		#0xff								// stop if it does. The same number as __crash()
	.size	_E32Startup, . - _E32Startup

	.section .note.GNU-stack, "", %progbits		// this file needs no executable stack
