// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32test\nkernsa\aarch64\aarch64utils.cpp
// Noon OS file, not Symbian's: what the nanokernel tests need from the processor. Only what
// the tests ported so far use. The functions are those of arm/armutils.cpp and armutils.cia.
//

#include <aarch64.h>
#include <nktest/nkutils.h>

extern "C" {

TUint32 nfcf;
TUint32 nfcfs;

// The number of this core. There is only one.
TUint32 __cpu_id()
	{
	TUint64 id;
	asm("mrs %0, mpidr_el1" : "=r"(id));
	return (TUint32)id;
	}

TUint32 __trace_cpu_num()
	{
	return __cpu_id() & 15;
	}

// The core's virtual counter, and its speed (ADR 0018). ARM has to measure the speed.
TUint64 fast_counter()
	{
	TUint64 count;
	asm volatile("isb \n mrs %0, cntvct_el0" : "=r"(count));
	return count;
	}

TUint64 fast_counter_freq()
	{
	TUint64 speed;
	asm("mrs %0, cntfrq_el0" : "=r"(speed));
	return speed;
	}

// The same counter, slowed down to 1 to 2 MHz.
TUint32 norm_fast_counter()
	{
	return (TUint32)(fast_counter() >> nfcfs);
	}

TUint32 norm_fast_counter_freq()
	{
	return nfcf;
	}

void init_fast_counter()
	{
	TUint64 f = fast_counter_freq();
	nfcfs = 0;
	while (f > 2000000)
		f>>=1, ++nfcfs;
	nfcf = (TUint32)f;

	DEBUGPRINT("fcf=%lx",fast_counter_freq());
	DEBUGPRINT("nfcf=%d",nfcf);
	}

TInt __microseconds_to_fast_counter(TInt us)
	{
	return (TInt)((TUint64(TUint32(us)) * fast_counter_freq() + 500000) / 1000000);
	}

TInt __microseconds_to_norm_fast_counter(TInt us)
	{
	return (TInt)((TUint64(TUint32(us)) * nfcf + 500000) / 1000000);
	}

void fcfspin(TUint64 aTicks)
	{
	TUint64 start = fast_counter();
	while (fast_counter() - start < aTicks)
		{}
	}

void nfcfspin(TUint32 aTicks)
	{
	fcfspin(TUint64(aTicks) << nfcfs);
	}

// Which interrupts are off, and the exception level. ARM prints its CPSR.
void CheckPoint()
	{
	TUint64 daif;
	TUint64 level;
	asm volatile("mrs %0, daif" : "=r"(daif));
	asm("mrs %0, currentel" : "=r"(level));
	KPrintf("DAIF=%08x CurrentEL=%08x", (TUint32)daif, (TUint32)level);
	}

}

// The tests' heap takes 32-bit sizes.
static TAny* Allocate(T_Size aSize)
	{
	return aSize > (T_Size)KMaxTInt ? 0 : malloc((TUint32)aSize);
	}

// Completes a request, unless someone else has done so already. As in arm/armutils.cia.
void RequestComplete(NThread* aThread, NRequestStatus*& aStatus, TInt aValue)
	{
	NRequestStatus* status = (NRequestStatus*)__e32_atomic_swp_ord_ptr(&aStatus, 0);
	if (status)
		{
		*(volatile NRequestStatus*)status = aValue;
		NKern::ThreadRequestSignal(aThread);
		}
	}

TAny* operator new(T_Size aSize) __NO_THROW
	{
	return Allocate(aSize);
	}

TAny* operator new[](T_Size aSize) __NO_THROW
	{
	return Allocate(aSize);
	}

void operator delete(TAny* aPtr) __NO_THROW
	{
	free(aPtr);
	}

void operator delete[](TAny* aPtr) __NO_THROW
	{
	free(aPtr);
	}
