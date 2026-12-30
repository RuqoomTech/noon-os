// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cache.cpp
// Noon OS file, not Symbian's: cache maintenance. It follows ..\arm\cache_maintenance.cpp
// and cache.cpp, by Nokia Corporation, for ARMv7 without an external cache.
//
// Everything here works line by line, by address. That reaches all levels of cache and all
// processors. ARM treats the whole cache at once above a certain size, which is quicker for
// large areas but is not safe on AArch64 while the caches are on.
//
// Source: Arm Architecture Reference Manual for A-profile (DDI 0487), "CTR_EL0" and
// "A64 Cache maintenance instructions".
//

#include <aarch64_mem.h>
#include <kernel/cache.h>
#include "cache_maintenance.h"

#define CACHEFAULT()	CacheFault(__LINE__)

void CacheFault(TInt aLine)
	{
	Kern::Fault("CacheFault",aLine);
	}

SCacheInfo InternalCache::Info[KNumCacheInfos];

// CTR_EL0 has the size of the smallest line, as a power of two in words: in bits 3 to 0 for
// instructions, and in bits 19 to 16 for data.
static inline TUint32 CacheTypeRegister()
	{
	TUint64 ctr;
	asm volatile("mrs %0, ctr_el0" : "=r"(ctr));
	return (TUint32)ctr;
	}

static inline TUint InstructionLineSize()
	{ return 4u<<(CacheTypeRegister()&0xf); }

static inline TUint DataLineSize()
	{ return 4u<<((CacheTypeRegister()>>16)&0xf); }

// Applies one instruction to each cache line of an area
#define FOR_EACH_LINE(aInstruction, aBase, aSize, aLineSize)					\
	{																			\
	const TUint lineSize = (aLineSize);											\
	const TLinAddr end = (aBase)+(aSize);										\
	for (TLinAddr line = (aBase)&~(TLinAddr)(lineSize-1); line<end; line+=lineSize)	\
		asm volatile(aInstruction ", %0" : : "r"(line) : "memory");				\
	}

static inline void DrainBuffers()
	{ asm volatile("dsb sy" : : : "memory"); }

// Writes changed lines to memory
static void Clean(TLinAddr aBase, TUint aSize)
	{
	FOR_EACH_LINE("dc cvac", aBase, aSize, DataLineSize());
	DrainBuffers();
	}

// Forgets the lines. What was changed is lost.
static void Invalidate(TLinAddr aBase, TUint aSize)
	{
	FOR_EACH_LINE("dc ivac", aBase, aSize, DataLineSize());
	DrainBuffers();
	}

static void CleanAndInvalidate(TLinAddr aBase, TUint aSize)
	{
	FOR_EACH_LINE("dc civac", aBase, aSize, DataLineSize());
	DrainBuffers();
	}

static void InvalidateInstructions(TLinAddr aBase, TUint aSize)
	{
	FOR_EACH_LINE("ic ivau", aBase, aSize, InstructionLineSize());
	asm volatile("dsb ish \n isb" : : : "memory");
	}


void CacheMaintenance::Init1()
	{
	SCacheInfo& i = InternalCache::Info[KCacheInfoI];
	i.iLineLength = (TUint16)InstructionLineSize();
	i.iLineLenLog2 = (TUint8)__e32_find_ms1_32(i.iLineLength);
	SCacheInfo& d = InternalCache::Info[KCacheInfoD];
	d.iLineLength = (TUint16)DataLineSize();
	d.iLineLenLog2 = (TUint8)__e32_find_ms1_32(d.iLineLength);
	__KTRACE_OPT(KBOOT,Kern::Printf("Cache lines: %d for code, %d for data", i.iLineLength, d.iLineLength));
	}

TBool CacheMaintenance::PageToReuse(TLinAddr aLinAddr, TMemoryType aOldType, TPhysAddr /*aPhysAddr*/, TInt aMask)
	{
	__ASSERT_DEBUG((aLinAddr&KPageMask)==0, CACHEFAULT());
	if (!IsCached(aOldType))
		{
		DrainBuffers();
		return EFalse;
		}
	if (aMask&(EPageHasBeenPartiallySynced|EOldAndNewMappingMatch))
		return EFalse;
	// Clean the lines too, where ARM only invalidates them: aLinAddr may be mapped with other
	// attributes than the lines were made with, and the manual allows only this for that.
	CleanAndInvalidate(aLinAddr, KPageSize);
	return ETrue;
	}

TBool CacheMaintenance::IsPageToReuseThresholdReached(TUint /*aPageCount*/)
	{
	return EFalse;
	}

void CacheMaintenance::PageToPreserveAndReuse(TLinAddr aLinAddr, TMemoryType aOldType, TPhysAddr /*aPhysAddr*/)
	{
	__ASSERT_DEBUG((aLinAddr&KPageMask)==0, CACHEFAULT());
	if (IsCached(aOldType))
		CleanAndInvalidate(aLinAddr, KPageSize);
	else
		DrainBuffers();
	}

TMemoryType CacheMaintenance::TemporaryMapping()
	{
	return EMemAttNormalUncached;	// due to speculative read, as on ARMv7
	}

void CacheMaintenance::CodeChanged(TLinAddr aBase, TUint aSize, TCodeChangedBy aChangedBy)
	{
	switch (aChangedBy)
		{
	case ECPUThroughCache:
	case ECodeModifier:
		FOR_EACH_LINE("dc cvau", aBase, aSize, DataLineSize());		// as far as instructions need
		asm volatile("dsb ish" : : : "memory");
		break;
	case ECPUUncached:
		DrainBuffers();
		break;
	case EMemoryRemap:
		break;
	default:
		CACHEFAULT();
		}
	InvalidateInstructions(aBase, aSize);
	}

void CacheMaintenance::MakeCPUChangesVisible(TLinAddr aBase, TUint aSize, TUint32 aMapAttr, TPhysAddr /*aPhysAddr*/)
	{
	CHECK_PRECONDITIONS(MASK_THREAD_STANDARD,"CacheMaintenance::MakeCPUChangesVisible");
	if ((aMapAttr&EMapAttrL1CacheMask)>EMapAttrL1Uncached)
		Clean(aBase, aSize);
	else
		DrainBuffers();
	}

void CacheMaintenance::PrepareMemoryForExternalWrites(TLinAddr aBase, TUint aSize, TUint32 aMapAttr, TPhysAddr /*aPhysAddr*/)
	{
	CHECK_PRECONDITIONS(MASK_THREAD_STANDARD,"CacheMaintenance::PrepareMemoryForExternalWrites");
	if ((aMapAttr&EMapAttrL1CacheMask)>EMapAttrL1Uncached)
		Invalidate(aBase, aSize);
	else
		DrainBuffers();
	}

void CacheMaintenance::MakeExternalChangesVisible(TLinAddr aBase, TUint aSize, TUint32 aMapAttr, TPhysAddr /*aPhysAddr*/)
	{
	CHECK_PRECONDITIONS(MASK_THREAD_STANDARD,"CacheMaintenance::MakeExternalChangesVisible");
	if ((aMapAttr&EMapAttrL1CacheMask)>EMapAttrL1Uncached)
		Invalidate(aBase, aSize);
	}

TBool CacheMaintenance::IsNormal(TMemoryType aType)
	{
	return aType!=EMemAttStronglyOrdered && aType!=EMemAttDevice;
	}

TBool CacheMaintenance::IsCached(TMemoryType aType)
	{
	return IsNormal(aType) && aType!=EMemAttNormalUncached;
	}

TUint32 InternalCache::TypeToCachingAttributes(TMemoryType aType)
	{
	switch (aType)
		{
	case EMemAttStronglyOrdered:
		return EMapAttrFullyBlocking;
	case EMemAttDevice:
		return EMapAttrBufferedNC;
	case EMemAttNormalUncached:
		return EMapAttrBufferedC;
	default:
		return EMapAttrCachedMax;
		}
	}


// What drivers use. cache.h describes them.

EXPORT_C void Cache::IMB_Range(TLinAddr aBase, TUint aSize)
	{
	CacheMaintenance::CodeChanged(aBase, aSize);
	}

EXPORT_C void Cache::SyncMemoryBeforeDmaWrite(TLinAddr aBase, TUint aSize, TUint32 aMapAttr)
	{
	CacheMaintenance::MakeCPUChangesVisible(aBase, aSize, aMapAttr);
	}

EXPORT_C void Cache::SyncMemoryBeforeDmaRead(TLinAddr aBase, TUint aSize, TUint32 aMapAttr)
	{
	CacheMaintenance::PrepareMemoryForExternalWrites(aBase, aSize, aMapAttr);
	}

EXPORT_C void Cache::SyncMemoryAfterDmaRead(TLinAddr aBase, TUint aSize, TUint32 aMapAttr)
	{
	CacheMaintenance::MakeExternalChangesVisible(aBase, aSize, aMapAttr);
	}

EXPORT_C void Cache::SyncMemoryBeforeDmaWrite(TLinAddr aBase, TUint aSize)
	{
	SyncMemoryBeforeDmaWrite(aBase, aSize, EMapAttrCachedMax);
	}

EXPORT_C void Cache::SyncMemoryBeforeDmaRead(TLinAddr aBase, TUint aSize)
	{
	SyncMemoryBeforeDmaRead(aBase, aSize, EMapAttrCachedMax);
	}

EXPORT_C void Cache::SyncMemoryAfterDmaRead(TLinAddr aBase, TUint aSize)
	{
	SyncMemoryAfterDmaRead(aBase, aSize, EMapAttrCachedMax);
	}

EXPORT_C void Cache::AtomicSyncMemory()
	{
	DrainBuffers();
	}

// The next two are for a reset, or for switching a processor off, with data in the caches that
// must survive. Nothing in QEMU needs that. A phone's board support will: Phase 7.
EXPORT_C void Cache::CpuRetires()
	{
	DrainBuffers();
	}

EXPORT_C void Cache::KernelRetires()
	{
	DrainBuffers();
	}

EXPORT_C TInt Cache::GetThresholds(TCacheThresholds&, TUint)
	{
	return KErrNotSupported;
	}

EXPORT_C TInt Cache::SetThresholds(const TCacheThresholds&, TUint)
	{
	return KErrNotSupported;
	}

EXPORT_C TUint Cache::DmaBufferAlignment()
	{
	return DataLineSize();
	}
