// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_dll.cpp
// Noon OS file, not Symbian's: what a DLL does when it is entered, called from uc_dllentry.S.
// It follows ..\x86\uc_dll.cpp, by Nokia Corporation.
//

#include "statics.inl"

extern "C" TInt _E32Dll_Body(TInt aReason)
	{
	if (aReason==KModuleEntryReasonProcessAttach)
		constructStatics();
	else if (aReason==KModuleEntryReasonProcessDetach)
		destroyStatics();
	return KErrNone;
	}
