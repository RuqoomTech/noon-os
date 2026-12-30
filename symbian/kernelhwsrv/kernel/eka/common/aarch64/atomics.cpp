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
// calls so far.
//

#include <aarch64.h>
#include <e32atomics.h>

// Clang turns each of these into one instruction (SWPALB, SWPAL, LDADDAL, CAS). "ord" is
// sequentially consistent; "rlx" sets no order.
//
// They are for normal memory only, as e32atomics.h says. While the MMU is off, all memory
// counts as device memory, so the start-up code switches it on first (ADR 0016, ADR 0024).

extern "C" {

EXPORT_C TUint8 __e32_atomic_swp_ord8(volatile TAny* a, TUint8 v)
	{ return __atomic_exchange_n((volatile TUint8*)a, v, __ATOMIC_SEQ_CST); }

EXPORT_C TUint64 __e32_atomic_swp_ord64(volatile TAny* a, TUint64 v)
	{ return __atomic_exchange_n((volatile TUint64*)a, v, __ATOMIC_SEQ_CST); }

EXPORT_C TUint32 __e32_atomic_add_ord32(volatile TAny* a, TUint32 v)
	{ return __atomic_fetch_add((volatile TUint32*)a, v, __ATOMIC_SEQ_CST); }

EXPORT_C TBool __e32_atomic_cas_rlx32(volatile TAny* a, TUint32* q, TUint32 v)
	{ return __atomic_compare_exchange_n((volatile TUint32*)a, q, v, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED); }

// Bit numbers, or -1 for zero. The built-ins do not define a result for zero.
EXPORT_C TInt __e32_find_ms1_32(TUint32 v)
	{ return v ? 31 - __builtin_clz(v) : -1; }

EXPORT_C TInt __e32_find_ls1_32(TUint32 v)
	{ return v ? __builtin_ctz(v) : -1; }

EXPORT_C TInt __e32_bit_count_32(TUint32 v)
	{ return __builtin_popcount(v); }

EXPORT_C TInt __e32_find_ms1_64(TUint64 v)
	{ return v ? 63 - __builtin_clzll(v) : -1; }

}
