// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\statics.inl
// Noon OS file, not Symbian's: how a program or a DLL runs the constructors and destructors
// of its own global objects. Each program and DLL has its own copy of what is here.
//

#ifndef __STATICS_INL__
#define __STATICS_INL__

#include <u32std.h>
#include <e32std.h>

typedef void (*TConstructor)();
extern "C" const TConstructor __init_array_start[];		// the linker makes these two
extern "C" const TConstructor __init_array_end[];

struct SDestructor
	{
	SDestructor* iNext;
	void (*iFunction)(void*);
	void* iObject;
	};

static SDestructor* Destructors;		// the last object made is the first to go

/**
The compiler calls this after it has made a global object that has a destructor.

@return 0, or another number if there is no memory. Then the destructor never runs.
*/
extern "C" int __cxa_atexit(void (*aFunction)(void*), void* aObject, void*)
	{
	SDestructor* d = (SDestructor*)User::Alloc(sizeof(SDestructor));
	if (!d)
		return KErrNoMemory;
	d->iFunction = aFunction;
	d->iObject = aObject;
	d->iNext = Destructors;
	Destructors = d;
	return 0;
	}

static inline void constructStatics()
	{
	for (const TConstructor* f=__init_array_start; f<__init_array_end; ++f)
		(*f)();
	}

static inline void destroyStatics()
	{
	while (Destructors)
		{
		SDestructor* d = Destructors;
		Destructors = d->iNext;
		(*d->iFunction)(d->iObject);
		User::Free(d);
		}
	}

#endif
