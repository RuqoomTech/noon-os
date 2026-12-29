// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\common\aarch64\atomics.cpp
// Noon OS file, not Symbian's: atomic and bit functions. Only those that the nanokernel
// calls so far. Stubs until Phase 2.
//

#include <aarch64.h>
#include <e32atomics.h>

extern "C" {

__STUB EXPORT_C TUint8 __e32_atomic_swp_ord8(volatile TAny* /*a*/, TUint8 /*v*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TUint64 __e32_atomic_swp_ord64(volatile TAny* /*a*/, TUint64 /*v*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TUint32 __e32_atomic_add_ord32(volatile TAny* /*a*/, TUint32 /*v*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TInt __e32_find_ms1_32(TUint32 /*v*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TInt __e32_find_ls1_32(TUint32 /*v*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TInt __e32_find_ms1_64(TUint64 /*v*/)
	{ __STUB_STOP(); }

}
