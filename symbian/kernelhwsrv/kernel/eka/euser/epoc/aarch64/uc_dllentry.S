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
	.balign	4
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

	.section .note.GNU-stack, "", %progbits
