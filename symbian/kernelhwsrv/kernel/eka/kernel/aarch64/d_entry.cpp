// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\d_entry.cpp
// Noon OS file, not Symbian's: where the kernel enters a device driver.
// It follows ..\x86\d_entry.cpp, by Nokia Corporation.
//

#include "entry.inl"

GLREF_C TInt KernelModuleEntry(TInt);

extern "C" TInt _E32Dll(TInt aReason)
	{
	if (aReason==KModuleEntryReasonProcessDetach)
		return KErrNone;
	if (aReason==KModuleEntryReasonExtensionInit1 || aReason==KModuleEntryReasonProcessAttach)
		constructStatics();
	return KernelModuleEntry(aReason);
	}
