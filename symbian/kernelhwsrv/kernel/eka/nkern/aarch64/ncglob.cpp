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

// The interrupt handler, and a nesting count that is -1 outside interrupts
SAArch64InterruptInfo AArch64InterruptInfo = { 0, -1 };

TUint64 AArch64_IrqStack[IRQ_STACK_SIZE/8] __attribute__((aligned(16)));

SBTraceData BTraceData = { {0}, 0, 0 };
