// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\common\aarch64\atomics.cpp
// Noon OS file, not Symbian's: the atomic and bit functions of e32atomics.h.
//

#ifdef __KERNEL_MODE__
#include <aarch64.h>
#else
#include <e32cmn.h>
#endif
#include <e32atomics.h>

// Clang turns each of these into one instruction (such as SWPAL, LDADDAL, CAS, LDAR or STLR),
// except "tas", which is a loop. "ord" is sequentially consistent, "acq" and "rel" order one
// side only, and "rlx" sets no order.
//
// They are for normal memory only, as e32atomics.h says. While the MMU is off, all memory
// counts as device memory, so the start-up code switches it on first (ADR 0016, ADR 0024).

extern "C" {

EXPORT_C void __e32_memory_barrier()
	{ __atomic_thread_fence(__ATOMIC_SEQ_CST); }

// Waits until the accesses are complete, devices included.
EXPORT_C void __e32_io_completion_barrier()
	{ asm volatile("dsb sy" : : : "memory"); }

#define	P(a,n)	((volatile TUint##n*)(a))

// An operation in each of the four orders
#define	ORDERS(OP,n)															\
	OP(n,rlx,__ATOMIC_RELAXED,__ATOMIC_RELAXED)									\
	OP(n,acq,__ATOMIC_ACQUIRE,__ATOMIC_ACQUIRE)									\
	OP(n,rel,__ATOMIC_RELEASE,__ATOMIC_RELAXED)									\
	OP(n,ord,__ATOMIC_SEQ_CST,__ATOMIC_SEQ_CST)

// The second order is for a compare that fails, which writes nothing.
#define	SIMPLE(n,yyy,order,failed)												\
EXPORT_C TUint##n __e32_atomic_swp_##yyy##n(volatile TAny* a, TUint##n v)		\
	{ return __atomic_exchange_n(P(a,n), v, order); }							\
EXPORT_C TUint##n __e32_atomic_add_##yyy##n(volatile TAny* a, TUint##n v)		\
	{ return __atomic_fetch_add(P(a,n), v, order); }							\
EXPORT_C TUint##n __e32_atomic_and_##yyy##n(volatile TAny* a, TUint##n v)		\
	{ return __atomic_fetch_and(P(a,n), v, order); }							\
EXPORT_C TUint##n __e32_atomic_ior_##yyy##n(volatile TAny* a, TUint##n v)		\
	{ return __atomic_fetch_or(P(a,n), v, order); }								\
EXPORT_C TUint##n __e32_atomic_xor_##yyy##n(volatile TAny* a, TUint##n v)		\
	{ return __atomic_fetch_xor(P(a,n), v, order); }							\
EXPORT_C TBool __e32_atomic_cas_##yyy##n(volatile TAny* a, TUint##n* q, TUint##n v)	\
	{ return __atomic_compare_exchange_n(P(a,n), q, v, 0, order, failed); }

// Replaces the value by one computed from it, "old", and returns the old one. Another
// processor or an interrupt may write in between; then it starts again.
#define	LOOP(n,order,value)														\
	TUint##n old = __atomic_load_n(P(a,n), __ATOMIC_RELAXED);					\
	while (!__atomic_compare_exchange_n(P(a,n), &old, (TUint##n)(value), 0, order, __ATOMIC_RELAXED))	\
		{}

#define	LOOPS(n,yyy,order,failed)												\
EXPORT_C TUint##n __e32_atomic_axo_##yyy##n(volatile TAny* a, TUint##n u, TUint##n v)	\
	{ LOOP(n, order, (old & u) ^ v) return old; }								\
EXPORT_C TUint##n __e32_atomic_tau_##yyy##n(volatile TAny* a, TUint##n t, TUint##n u, TUint##n v)	\
	{ LOOP(n, order, old + (old >= t ? u : v)) return old; }					\
EXPORT_C TInt##n __e32_atomic_tas_##yyy##n(volatile TAny* a, TInt##n t, TInt##n u, TInt##n v)	\
	{ LOOP(n, order, old + (TUint##n)((TInt##n)old >= t ? u : v)) return (TInt##n)old; }

// A plain store could still be overtaken by a later read, so "ord" swaps.
#define	SIZE(n)																	\
EXPORT_C TUint##n __e32_atomic_load_acq##n(const volatile TAny* a)				\
	{ return __atomic_load_n((const volatile TUint##n*)a, __ATOMIC_ACQUIRE); }	\
EXPORT_C TUint##n __e32_atomic_store_rel##n(volatile TAny* a, TUint##n v)		\
	{ __atomic_store_n(P(a,n), v, __ATOMIC_RELEASE); return v; }				\
EXPORT_C TUint##n __e32_atomic_store_ord##n(volatile TAny* a, TUint##n v)		\
	{ __atomic_exchange_n(P(a,n), v, __ATOMIC_SEQ_CST); return v; }				\
ORDERS(SIMPLE,n)																\
ORDERS(LOOPS,n)

SIZE(8)
SIZE(16)
SIZE(32)
SIZE(64)

// Bit numbers, or -1 for zero. The built-ins do not define a result for zero.
EXPORT_C TInt __e32_find_ms1_32(TUint32 v)
	{ return v ? 31 - __builtin_clz(v) : -1; }

EXPORT_C TInt __e32_find_ls1_32(TUint32 v)
	{ return v ? __builtin_ctz(v) : -1; }

EXPORT_C TInt __e32_bit_count_32(TUint32 v)
	{ return __builtin_popcount(v); }

EXPORT_C TInt __e32_find_ms1_64(TUint64 v)
	{ return v ? 63 - __builtin_clzll(v) : -1; }

EXPORT_C TInt __e32_find_ls1_64(TUint64 v)
	{ return v ? __builtin_ctzll(v) : -1; }

EXPORT_C TInt __e32_bit_count_64(TUint64 v)
	{ return __builtin_popcountll(v); }

}
