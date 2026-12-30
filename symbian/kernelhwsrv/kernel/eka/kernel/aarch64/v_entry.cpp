// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\v_entry.cpp
// Noon OS file, not Symbian's: where the kernel enters the variant.
// It follows ..\x86\v_entry.cpp, by Nokia Corporation.
//

#include "entry.inl"

extern void AsicInitialise();

extern "C" {
TInt __Variant_Flags__ = 0;

TInt _E32Dll(TInt aReason)
	{
	if (aReason==KModuleEntryReasonVariantInit0)
		{
		constructStatics();
		AsicInitialise();
		return __Variant_Flags__;
		}
	return KErrGeneral;
	}
}
