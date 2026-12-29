// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\common\aarch64\cmem.cpp
// Noon OS file, not Symbian's: memory functions. Only those that the nanokernel needs so
// far. Stubs until Phase 2.
//

#include <aarch64.h>

extern "C" {

__STUB TAny* memclr(TAny* /*aTrg*/, unsigned int /*aLength*/)
	{ __STUB_STOP(); }

// Clang also calls this one by itself, to clear a structure.
__STUB TAny* memset(TAny* /*aTrg*/, TInt /*aValue*/, unsigned int /*aLength*/)
	{ __STUB_STOP(); }

__STUB TAny* wordmove(TAny* /*aTrg*/, const TAny* /*aSrc*/, unsigned int /*aLength*/)
	{ __STUB_STOP(); }

}
