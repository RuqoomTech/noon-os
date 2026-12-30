// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\entry.inl
// Noon OS file, not Symbian's: what the entry points of the variant, extensions and drivers
// share. Symbian's are assembly for each processor, with a word of zeros after the first
// instruction that told its old compilers apart. Nothing reads that word here.
//

#ifndef __ENTRY_INL__
#define __ENTRY_INL__

#include <kernel/kernel.h>

typedef void (*TConstructor)();
extern "C" const TConstructor __init_array_start[];		// the linker makes these two
extern "C" const TConstructor __init_array_end[];

static inline void constructStatics()
	{
	for (const TConstructor* f=__init_array_start; f<__init_array_end; ++f)
		(*f)();
	}

/** Kernel code is never unloaded in a way that destroys its global objects. */
extern "C" int __cxa_atexit(void (*)(void*), void*, void*)
	{
	return 0;
	}

#endif
