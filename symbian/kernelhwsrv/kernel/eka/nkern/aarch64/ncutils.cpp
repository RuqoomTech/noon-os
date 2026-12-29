// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncutils.cpp
// Noon OS file, not Symbian's: first setup, idle and tracing. Stubs until Phase 2.
//

#include <aarch64.h>

__STUB void NKern::Init0(TAny* /*aVariantData*/)
	{ __STUB_STOP(); }

extern "C" __STUB void NKIdle(TUint32 /*aStage*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TBool BTrace::Out(TUint32 /*a0*/, TUint32 /*a1*/, TUint32 /*a2*/, TUint32 /*a3*/)
	{ __STUB_STOP(); }

// Only a debug build calls this one.
__STUB EXPORT_C TBool BTrace::OutX(TUint32 /*a0*/, TUint32 /*a1*/, TUint32 /*a2*/, TUint32 /*a3*/)
	{ __STUB_STOP(); }
