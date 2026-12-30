// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\k_entry.cpp
// Noon OS file, not Symbian's: where the bootstrap enters the kernel. It follows
// ..\x86\k_entry.cpp, by Nokia Corporation.
//

#include <aarch64_mem.h>

extern "C" void KernelMain();

typedef void (*TConstructor)();
extern "C" const TConstructor __init_array_start[];		// the linker makes these two
extern "C" const TConstructor __init_array_end[];

/**
The main startup program

@param aRomHeader	address of ROM header passed in by bootstrap
@param aSuperPage	address of super page passed in by bootstrap

@pre	The bootstrap has cleared the kernel's data and copied the part with values.
*/
extern "C" void _E32Startup_Body(TLinAddr aRomHeader, TLinAddr aSuperPage)
	{
	PP::InitSuperPageFromRom(aRomHeader, aSuperPage);
	for (const TConstructor* f=__init_array_start; f<__init_array_end; ++f)
		(*f)();
	KernelMain();
	}

/** Gets called for any unreplaced pure virtual methods. */
extern "C" void __cxa_pure_virtual()
	{
	KL::Panic(KL::EPureCall);
	}

/** The kernel never exits, so nothing has to be destroyed then. */
extern "C" int atexit(void (*)())
	{
	return 0;
	}
