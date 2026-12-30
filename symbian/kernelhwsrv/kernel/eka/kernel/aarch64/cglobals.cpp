// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cglobals.cpp
// Noon OS file, not Symbian's: it follows ..\x86\cglobals.cpp, by Nokia Corporation.
//

#include <aarch64.h>

Asic* AArch64::TheAsic=NULL;

#ifdef __DEBUGGER_SUPPORT__
CodeModifier* TheCodeModifier = NULL;
#endif
