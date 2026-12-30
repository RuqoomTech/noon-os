// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\memmodel\epoc\flexible\aarch64\xsched.cpp
// Noon OS file, not Symbian's: switching between address spaces. It follows
// ..\arm\xsched.cia, by Nokia Corporation.
//
// Source: Arm Architecture Reference Manual for A-profile (DDI 0487), "TTBR0_EL1".
//

#define INCLUDED_FROM_ASM	// Make DMemModelProcess::iOsAsid public. The process of the thread
							// that runs next can not lose it, and OsAsid() checks only for the
							// thread that runs now.
#include <aarch64_mem.h>
#include "mm.h"
#include "mmu.h"

/**
Makes the lower half of the memory map that of a process.

@pre Interrupts are off, or the kernel is locked.
*/
static inline void SetAddressSpace(DMemModelProcess* aProcess)
	{
	asm volatile("msr ttbr0_el1, %0 \n isb"
		: : "r"(AddressSpaceRegister(aProcess->iOsAsid)) : "memory");
	}

/**
Switches to the address space of the thread that runs next, and restores its IPC alias. The
thread switch calls it, through TScheduler::iProcessHandler, for threads with the attribute
KThreadAttAddressSpace.

@pre Kernel locked, and TScheduler::iCurrentThread is already the new thread.
*/
void DoProcessSwitch()
	{
	NThreadBase* nt = TheScheduler.iCurrentThread;
	DMemModelProcess* process = (DMemModelProcess*)nt->iAddressSpace;
	if (process!=TheScheduler.iAddressSpace)
		{
		SetAddressSpace(process);
		TheScheduler.iAddressSpace = process;
		}

	DMemModelThread* t = _LOFF(nt,DMemModelThread,iNThread);
	if (t->iAliasLinAddr)
		SetAliasPde(t->iAliasPdePtr,t->iAliasPde,t->iAliasLinAddr|process->iOsAsid);
	}

/**
Restore the address space of the current thread so it matches its owning process.
*/
void DMemModelThread::RestoreAddressSpace()
	{
	DMemModelProcess* process = (DMemModelProcess*)TheCurrentThread->iOwningProcess;
	TInt irq = NKern::DisableAllInterrupts();
	SetAddressSpace(process);
	TheScheduler.iAddressSpace = process;
	TheCurrentThread->iNThread.iAddressSpace = process;
	NKern::RestoreInterrupts(irq);
	}
