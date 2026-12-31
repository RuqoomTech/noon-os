// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_dllentry.S
// Noon OS file, not Symbian's: where a DLL is entered. It follows ..\arm\uc_dll.cia, by
// Nokia Corporation.
//

	.text
	.balign	8							// the loader wants it so
	.globl	_E32Dll
	.type	_E32Dll, %function
_E32Dll:							// _E32Dll(TInt aReason)
	b		_E32Dll_Body				// in uc_dll.cpp
	nop
	nop
	.word	0						// The loader puts the number of the code segment here if the
									// DLL is in RAM. It must be 12 bytes after the entry point:
									// Dll::Tls() reads it, in ..\up_dll_tls.cpp
	.size	_E32Dll, . - _E32Dll

// Where the tables of this program are that say how an exception goes through its functions. The
// loader and the ROM builder know it by its name, as on ARM. The linker supplies the addresses.
	.section .rodata.exception_descriptor, "a", %progbits
	.balign	8
	.globl	"Symbian$$CPP$$Exception$$Descriptor"
	.hidden	"Symbian$$CPP$$Exception$$Descriptor"
"Symbian$$CPP$$Exception$$Descriptor":	// TExceptionDescriptor of e32def_private.h
	.quad	__exception_index_start
	.quad	__exception_index_end
	.quad	__code_start
	.quad	__code_end

	.section .note.GNU-stack, "", %progbits
