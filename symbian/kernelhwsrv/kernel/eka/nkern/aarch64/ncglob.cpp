// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncglob.cpp
// Noon OS file, not Symbian's: the nanokernel's global data. It follows
// e32\nkern\x86\ncglob.cpp, by Nokia Corporation.
//

#include <aarch64.h>

TScheduler TheScheduler;

SBTraceData BTraceData = { {0}, 0, 0 };
