// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\memmodel\epoc\flexible\aarch64\xinit.cpp
// Noon OS file, not Symbian's: the counterpart of ..\x86\xinit.cpp.
//

#include <aarch64_mem.h>

// Set up virtual addresses used for cache flushing if this is
// done by data read or line allocate. AArch64 has instructions for it.
void M::SetupCacheFlushPtr(TInt /*aCache*/, SCacheInfo& /*aInfo*/)
	{
	}
