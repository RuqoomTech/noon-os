// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\memmodel\epoc\flexible\mmu\aarch64\xmmu.cpp
// Noon OS file, not Symbian's: page tables, IPC aliases and page faults of AArch64. It
// follows ..\arm\xmmu.cpp, by Nokia Corporation, and takes over whole functions from it.
//
// Sources: Arm Architecture Reference Manual for A-profile (DDI 0487): "ESR_EL1" for the
// reasons of a fault, "TCR_EL1", "TTBR0_EL1" and "ID_AA64MMFR0_EL1".
//

#include <aarch64_mem.h>
#include "mm.h"
#include "mmu.h"
#include "mpager.h"

#include "cache_maintenance.inl"
#include "execs.h"


//
// Functions for class Mmu
//

/**
Return the physical address of the memory mapped by a Page Table Entry (PTE).

@param aPte			The value contained in the PTE.
@param aPteIndex	The index of the PTE within its page table.
*/
TPhysAddr Mmu::PtePhysAddr(TPte aPte, TUint /*aPteIndex*/)
	{
	if(aPte&KA64PteValid)
		return (TPhysAddr)(aPte&KA64PtePageAddrMask);
	return KPhysAddrInvalid;
	}


// The page table that an entry points to, found through the record of the page it is in.
// A page table fills a page, so there is nothing to add for its place in the page.
static inline TPhysAddr PageTableFromPdeBits(TPde aPde)
	{
	return (TPhysAddr)(aPde&KA64PdePageTableAddrMask);
	}

static inline TPte* PageTableAt(TUint aIndex)
	{
	return (TPte*)(KPageTableBase+((TLinAddr)aIndex<<KPageShift));
	}

__ASSERT_COMPILE(KPageTableSize==KPageSize);


/**
Return the virtual address of the page table referenced by the given
Page Directory Entry (PDE) \a aPde. If the PDE doesn't refer to a
page table then the null-pointer is returned.

If the page table was not one allocated by the kernel then the
results are unpredictable and may cause a system fault.

@pre #MmuLock held.
*/
TPte* Mmu::PageTableFromPde(TPde aPde)
	{
	if(PdeMapsPageTable(aPde))
		return PageTableAt(SPageInfo::FromPhysAddr(PageTableFromPdeBits(aPde))->Index());
	return 0;
	}


/**
Perform the action of #PageTableFromPde but without the possibility of
a system fault caused the page table not being one allocated by the kernel.

@pre #MmuLock held.
*/
TPte* Mmu::SafePageTableFromPde(TPde aPde)
	{
	if(PdeMapsPageTable(aPde))
		{
		SPageInfo* pi = SPageInfo::SafeFromPhysAddr(PageTableFromPdeBits(aPde));
		if(pi)
			return PageTableAt(pi->Index());
		}
	return 0;
	}


/**
Return the base phsical address of the section table referenced by the given
Page Directory Entry (PDE) \a aPde. If the PDE doesn't refer to a
section then KPhysAddrInvalid is returned.

@pre #MmuLock held.
*/
TPhysAddr Mmu::SectionBaseFromPde(TPde aPde)
	{
	return PdePhysAddr(aPde);
	}


/**
Return a pointer to the Page Table Entry (PTE) which maps the
virtual address \a aAddress in the address space \a aOsAsid.

If no page table exists or it was not one allocated by the kernel
then the results are unpredictable and may cause a system fault.

@pre #MmuLock held.
*/
TPte* Mmu::PtePtrFromLinAddr(TLinAddr aAddress, TInt aOsAsid)
	{
	TPde pde = *PageDirectoryEntry(aOsAsid,aAddress);
	TPte* pt = PageTableAt(SPageInfo::FromPhysAddr(PageTableFromPdeBits(pde))->Index());
	return pt+((aAddress&KChunkMask)>>KPageShift);
	}


/**
Perform the action of #PtePtrFromLinAddr but without the possibility
of a system fault. If the page table is not present or not one
allocated by the kernel then the null-pointer is returned.

@pre #MmuLock held.
*/
TPte* Mmu::SafePtePtrFromLinAddr(TLinAddr aAddress, TInt aOsAsid)
	{
	TPte* pt = SafePageTableFromPde(*PageDirectoryEntry(aOsAsid,aAddress));
	if(pt)
		pt += (aAddress&KChunkMask)>>KPageShift;
	return pt;
	}


/**
Return the physical address for the page table whose virtual
address is \a aPt.

If the page table was not one allocated by the kernel then the
results are unpredictable and may cause a system fault.

@pre #MmuLock held.
*/
TPhysAddr Mmu::PageTablePhysAddr(TPte* aPt)
	{
	__NK_ASSERT_DEBUG(MmuLock::IsHeld() || PageTablesLockIsHeld());

	TPde pde = *PageDirectoryEntry(KKernelOsAsid,(TLinAddr)aPt);
	__NK_ASSERT_DEBUG(PdeMapsPageTable(pde));

	TPte* pt = PageTableAt(SPageInfo::FromPhysAddr(PageTableFromPdeBits(pde))->Index(true));
	TPte pte = pt[((TLinAddr)aPt&KChunkMask)>>KPageShift];
	__NK_ASSERT_DEBUG(pte&KA64PteValid);

	return (TPhysAddr)(pte&KA64PtePageAddrMask);
	}


/**
Perform a page table walk to return the physical address of
the memory mapped at virtual address \a aLinAddr in the
address space \a aOsAsid.

If the page table used was not one allocated by the kernel
then the results are unpredictable and may cause a system fault.

Use of this function should be avoided, use instead Mmu::LinearToPhysical
which contains debug assertions for its preconditions.

@pre #MmuLock held.
*/
TPhysAddr Mmu::UncheckedLinearToPhysical(TLinAddr aLinAddr, TInt aOsAsid)
	{
	TRACE2(("Mmu::UncheckedLinearToPhysical(%08x,%d)",aLinAddr,aOsAsid));
	if(!IsInAddressMap(aLinAddr))
		return KPhysAddrInvalid;
	TPde pde = *PageDirectoryEntry(aOsAsid,aLinAddr);
	if(PdeMapsPageTable(pde))
		{
		TPte* pt = PageTableAt(SPageInfo::FromPhysAddr(PageTableFromPdeBits(pde))->Index(true));
		TPte pte = pt[(aLinAddr&KChunkMask)>>KPageShift];
		if(pte&KA64PteValid)
			return (TPhysAddr)((pte&KA64PtePageAddrMask)|(aLinAddr&KPageMask));
		}
	else if(PdeMapsSection(pde))
		return (TPhysAddr)((pde&KA64PdeSectionAddrMask)|(aLinAddr&KChunkMask));
	return KPhysAddrInvalid;
	}


//
// Level 1 tables
//
// Symbian's processors do not have them, so there is nothing about them in the rest of the
// memory model. Each address space has a table with two entries, for the two level 2 tables
// that are the lower half of its page directory. One more table, for all address spaces,
// does the same for the upper half. The bootstrap makes that one, and the kernel's own.
// All of them are next to each other in physical memory too.
//

static TPhysAddr Level1TablesPhys;

/**
Makes the level 1 table of an address space.

@param aOsAsid			The address space.
@param aPageDirectory	The physical address of its page directory.

@pre The address space is not in use yet.
*/
void InitLevel1Table(TUint aOsAsid, TPhysAddr aPageDirectory)
	{
	TPde* table = (TPde*)(KLevel1TableBase+((TLinAddr)aOsAsid<<KLevel1TableShift));
	for(TInt i=0; i<KLevel1LocalEntries; ++i)
		table[i] = (TPde)(aPageDirectory+i*KPageSize)|KA64PdeValid|KA64PdePageTable;
	CacheMaintenance::PdesInitialised((TLinAddr)table,KLevel1TableSize);
	// A processor may remember level 1 entries of the last address space with this number
	InvalidateTLBForAsid(aOsAsid);
	}

/**
@return	What TTBR0_EL1 must hold to use an address space: the physical address of its level 1
		table, with its number in the top 16 bits.
*/
TUint64 AddressSpaceRegister(TUint aOsAsid)
	{
	return (Level1TablesPhys+(aOsAsid<<KLevel1TableShift))|(TUint64)aOsAsid<<48;
	}


// TCR_EL1: T0SZ is in bits 5 to 0 and T1SZ in bits 21 to 16
static TUint64 TranslationControl()
	{
	TUint64 tcr;
	asm volatile("mrs %0, tcr_el1" : "=r"(tcr));
	return tcr;
	}


void Mmu::Init1()
	{
	TRACEB(("Mmu::Init1"));

	// check that the halves of the address space have the size of KLocalPdSize...
	const TUint64 tcr = TranslationControl();
	__NK_ASSERT_ALWAYS((tcr&0x3f)==(TUint64)(64-KHalfAddressBits));
	__NK_ASSERT_ALWAYS(((tcr>>16)&0x3f)==(TUint64)(64-KHalfAddressBits));

	// check that the processor has 4KB pages: TGran4, in bits 31 to 28, is 15 without them
	TUint64 mmfr0;
	asm volatile("mrs %0, id_aa64mmfr0_el1" : "=r"(mmfr0));
	TRACEB(("mmfr0 = %016lx",mmfr0));
	__NK_ASSERT_ALWAYS(((mmfr0>>28)&0xf)!=0xf);

	Init1Common();
	}

void Mmu::Init2()
	{
	TRACEB(("Mmu::Init2"));

	Init2Common();
	}

DMemoryObject* Level1Tables;

void Mmu::Init2Final()
	{
	TRACEB(("Mmu::Init2Final"));

	Init2FinalCommon();

	// initialise memory object for the level 1 tables...
	TMappingCreateFlags mapFlags = (TMappingCreateFlags)(EMappingCreateFixedVirtual|EMappingCreateReserveAllResources);
	TInt r = MM::InitFixedKernelMemory(Level1Tables, KLevel1TableBase, KLevel1TableEnd, KLevel1TablesSize, EMemoryObjectUnpaged, EMemoryCreateNoWipe, EMemoryAttributeStandard, mapFlags);
	__NK_ASSERT_ALWAYS(r==KErrNone);
	Level1TablesPhys = Mmu::LinearToPhysical(KLevel1TableBase);
	}


/**
Return the page directory entry (PDE) value to use for when mapping page tables intended
to map memory with the given attributes.
The returned value has the physical address component being zero, so a page table's physical
address can be simply ORed in.
*/
TPde Mmu::BlankPde(TMemoryAttributes aAttributes)
	{
	(void)aAttributes;
	TPde pde = KA64PdeValid|KA64PdePageTable;
	TRACE2(("Mmu::BlankPde(%x) returns 0x%lx",aAttributes,pde));
	return pde;
	}


/**
Return the page directory entry (PDE) value to use for when creating a section mapping for memory
with the given attributes and #TPteType.
The returned value has the physical address component being zero, so the section's physical address
can be simply ORed in.
*/
TPde Mmu::BlankSectionPde(TMemoryAttributes aAttributes, TUint aPteType)
	{
	return PageToSectionEntry(BlankPte(aAttributes, aPteType), BlankPde(aAttributes));
	}


/**
Return the page table entry (PTE) to use when mapping memory pages
with the given attributes and #TPteType.
This value has the physical address component being zero, so a page's physical
address can be simply ORed in.

The number of the memory type is the index into MAIR_EL1, which the bootstrap fills to match.
*/
TPte Mmu::BlankPte(TMemoryAttributes aAttributes, TUint aPteType)
	{
	TUint attr = CanonicalMemoryAttributes(aAttributes);

	TPte pte = KA64PteValid|KA64PtePage|KA64PteAF;
	pte |= (TPte)(attr&EMemoryAttributeTypeMask)<<KA64PteAttrShift;
	if(attr&EMemoryAttributeShareable)
		pte |= KA64PteInnerShareable;
	if(aPteType&EPteTypeUserAccess)
		pte |= KA64PteUser;
	if((aPteType&EPteTypeWritable)==false)
		pte |= KA64PteRO;
	if((aPteType&EPteTypeGlobal)==false)
		pte |= KA64PteNG;

	// Users and the kernel both run code in the ROM, which is global. The kernel never runs
	// code that belongs to one process.
	if((aPteType&EPteTypeExecutable)==false)
		pte |= KA64PteUXN|KA64PtePXN;
	else if((aPteType&EPteTypeUserAccess)==false)
		pte |= KA64PteUXN;
	else if((aPteType&EPteTypeGlobal)==false)
		pte |= KA64PtePXN;

	TRACE2(("Mmu::BlankPte(%x,%x) returns 0x%lx",aAttributes,aPteType,pte));
	return pte;
	}


/**
Calculate PDE and PTE which represent a page table mapping for an existing
section mapping.

@param[in] aPde The PDE for the existing section mapping.
@param[out] aPde A PDE for a page table mapping, with physical address == 0.

@return The PTE value for the first entry in the page table.
*/
TPte Mmu::SectionToPageEntry(TPde& aPde)
	{
	TPte pte = aPde|KA64PtePage;
	aPde = KA64PdeValid|KA64PdePageTable;
	return pte;
	}


/**
Calculate a PDE entry which represents a section mapping for an existing
page table mapping.

@pre The existing page table contains mappings for a chunk sized and
	 aligned contiguous region.

@param aPte A PTE from the existing page table.
@param aPde The existing PDE for the page table mappings.
			(Physical address portion is ignored.)

@return A PDE entry value for a section mapping.
*/
TPde Mmu::PageToSectionEntry(TPte aPte, TPde /*aPde*/)
	{
	return aPte&~((KA64PtePageAddrMask&~KA64PdeSectionAddrMask)|KA64PtePage);
	}


/**
Tranform the specified memory attributes into the canonical form relevant to
the platform the code is running on. This applies defaults and overrides to
the attributes to return what should be used with the MMU.
*/
TMemoryAttributes Mmu::CanonicalMemoryAttributes(TMemoryAttributes aAttr)
	{
	TUint attr = aAttr;
	if(attr&EMemoryAttributeDefaultShareable)
		{
		// sharing not specified, use default...
		attr &= ~EMemoryAttributeShareable;
		}

	TMemoryType type = (TMemoryType)(attr&KMemoryTypeMask);
	if(CacheMaintenance::IsCached(type))
		{
		// Force cached memory to be shared memory. The exclusive loads and stores of the atomic
		// operations are only sure to work there, and one processor loses nothing by it.
		attr |= EMemoryAttributeShareable;
		}

	return (TMemoryAttributes)(attr&EMemoryAttributeMask);
	}

/**
Method called to initialise RAM pages when they are allocated for a new use.
This performs any cache synchronisation required to remove old entries
and also wipes the contents of the memory (if requested via \a aFlags).

@param aPageList	Pointer to a list of physical addresses for the RAM pages,
					or, if the least significant bit of this value is set, then
					the rest of the value is the physical address of a contiguous
					region of RAM pages being allocated.

@param aCount		The number of pages.

@param aFlags		A set of flag values from #TRamAllocFlags which indicate
					the memory type the pages will be used for and whether
					the contents should be wiped.

@param aReallocate	True, if the RAM pages have already been previously allocated
					and are being reinitilised e.g. by DMemoryManager::ReAllocDecommitted.
					False, to indicate that these pages have been newly allocated (are in
					the SPageInfo::EUnused state.)

@pre #RamAllocLock held.
*/
void Mmu::PagesAllocated(TPhysAddr* aPageList, TUint aCount, TRamAllocFlags aFlags, TBool aReallocate)
	{
	TRACE2(("Mmu::PagesAllocated(0x%08x,%d,0x%x,%d)",aPageList, aCount, aFlags, (bool)aReallocate));
	__NK_ASSERT_DEBUG(RamAllocLock::IsHeld());

	TBool wipe = !(aFlags&EAllocNoWipe); // do we need to wipe page contents?
	TUint8 wipeByte = (aFlags&EAllocUseCustomWipeByte) ? (aFlags>>EAllocWipeByteShift)&0xff : 0x03; // value to wipe memory with

	// process each page in turn...
	while(aCount--)
		{
		// get physical address of next page...
		TPhysAddr pagePhys;
		if((TLinAddr)aPageList&1)
			{
			// aPageList is actually the physical address to use...
			pagePhys = (TPhysAddr)(TLinAddr)aPageList&~1;
			aPageList = (TPhysAddr*)((TLinAddr)aPageList+KPageSize);
			}
		else
			pagePhys = *aPageList++;
		__NK_ASSERT_DEBUG((pagePhys&KPageMask)==0);

		// get info about page...
		SPageInfo* pi = SPageInfo::FromPhysAddr(pagePhys);
		TMemoryType oldType = (TMemoryType)(pi->Flags(true)&KMemoryTypeMask);
		TBool oldTypeNormal = CacheMaintenance::IsNormal(oldType);

		TRACE2(("Mmu::PagesAllocated page=0x%08x, oldType=%d, wipe=%d, colour=%d",pagePhys,oldType,wipe,pi->Index(true)&KPageColourMask));
		if(wipe || oldTypeNormal)
			{
			// work out temporary mapping values...
			TUint colour = pi->Index(true)&KPageColourMask;
			TLinAddr tempLinAddr = iTempMap[0].iLinAddr+colour*KPageSize;
			TPte* tempPte = iTempMap[0].iPtePtr+colour;

			if(oldTypeNormal)
				{
				// cache maintenance required. Prepare temporary mapping.
				*tempPte = (TPte)pagePhys | iTempPteCacheMaintenance;
				CacheMaintenance::SinglePteUpdated((TLinAddr)tempPte);
				InvalidateTLBForPage(tempLinAddr|KKernelOsAsid);

				// will hold additional arguments in CacheMaintenance::PageToReuse call
				TInt pageToReuseMask = 0;
				
				// check if old and new mappings are the same. (Wiping needs temporary
				// mapping which may not be the same as the old and new mapping.)
				TMemoryType newType = (TMemoryType)(aFlags&KMemoryTypeMask); // memory type that pages will be used for
				if (!wipe && (newType ==oldType))
					pageToReuseMask |= CacheMaintenance::EOldAndNewMappingMatch;

				MmuLock::Lock();

				// decide wether to trigger maintenance of entire cache(s).
				if(CacheMaintenance::IsPageToReuseThresholdReached(iCacheInvalidatePageCount))
					{
					// enough pages to make it worth triggering maintenance of entire cache(s)
					pageToReuseMask |= CacheMaintenance::EThresholdReached;
					++iCacheInvalidateCounter;
					iCacheInvalidatePageCount = 0; // all pages will be partially synced 
					}
				
				if(CacheMaintenance::IsCached(oldType) && !aReallocate)
					{
					if(pi->CacheInvalidateCounter()==(TUint32)iCacheInvalidateCounter)
						{
						// one less unused page in the L1 cache...
						__NK_ASSERT_DEBUG(iCacheInvalidatePageCount);
						--iCacheInvalidatePageCount;
						}
					else
						{
						// our page has been already partially maintained in cache
						// by a previous PageToReuse call.
						pageToReuseMask |= CacheMaintenance::EPageHasBeenPartiallySynced;
						}
					}
				
				MmuLock::Unlock();
				
				TBool pageRemovedFromCache = CacheMaintenance::PageToReuse(tempLinAddr, oldType, pagePhys, pageToReuseMask);
				if(pageRemovedFromCache && !aReallocate)
					pi->SetUncached();
				}

			if(wipe)
				{
				//We need uncached normal temporary mapping to wipe. Change it if necessary.
				//or , in case of !oldTypeNormal it is not configured yet.
				if (!oldTypeNormal || (CacheMaintenance::TemporaryMapping()!=EMemAttNormalUncached))
					{
					*tempPte = (TPte)pagePhys | iTempPteUncached;
					CacheMaintenance::SinglePteUpdated((TLinAddr)tempPte);
					InvalidateTLBForPage(tempLinAddr|KKernelOsAsid);
					}
				// wipe contents of memory...
				memset((TAny*)tempLinAddr, wipeByte, KPageSize);
				CacheMaintenance::PageToReuse(tempLinAddr, EMemAttNormalUncached, pagePhys);
				}

			// invalidate temporary mapping...
			*tempPte = KPteUnallocatedEntry;
			CacheMaintenance::SinglePteUpdated((TLinAddr)tempPte);
			InvalidateTLBForPage(tempLinAddr|KKernelOsAsid);
			}

		// indicate page has been allocated...
		if(!aReallocate)
			pi->SetAllocated();

		// loop round for next page...
		} // end of while(aCount--)
	}


/**
Method called to update the state of a RAM page when it is freed.
This sets the page state to SPageInfo::EUnused.

@param aPageInfo	The page information structure for the RAM page.

@pre #MmuLock held.
*/
void Mmu::PageFreed(SPageInfo* aPageInfo)
	{
	__NK_ASSERT_DEBUG(MmuLock::IsHeld());

	if(aPageInfo->Type()==SPageInfo::EUnused)
		return;

	aPageInfo->SetUnused();

	TMemoryType type = (TMemoryType)(aPageInfo->Flags()&KMemoryTypeMask);
	if(CacheMaintenance::IsCached(type))
		{
		// another unused page with L1 cache entries...
		aPageInfo->SetCacheInvalidateCounter(iCacheInvalidateCounter);
		++iCacheInvalidatePageCount;
		}

	TRACE2(("Mmu::PageFreed page=0x%08x type=%d colour=%d",aPageInfo->PhysAddr(),aPageInfo->Flags()&KMemoryTypeMask,aPageInfo->Index()&KPageColourMask));
	}

/**
Remove the contents of RAM pages from any memory caches.

@param aPages		Pointer to a list of physical addresses for the RAM pages,
					or, if the least significant bit of this value is set, then
					the rest of the value is the physical address of a contiguous
					region of RAM pages.

@param aCount		The number of pages.

@param aAttributes	The memory attributes of the pages.

@param aColour 		The colour for the first page;
					consecutive pages will be coloured accordingly.
					Only #KPageColourShift least significant bits are used,
					therefore an index into a memory object's memory can be
					used for this value.
*/
void Mmu::CleanAndInvalidatePages(TPhysAddr* aPages, TUint aCount, TMemoryAttributes aAttributes, TUint aColour)
	{
	TMemoryType type = (TMemoryType)(aAttributes&EMemoryAttributeTypeMask);

	if(!CacheMaintenance::IsNormal(type))
		{
		TRACE2(("Mmu::CleanAndInvalidatePages - nothing to do"));
		return;
		}
	
	RamAllocLock::Lock();

	while(aCount--)
		{
		TPhysAddr pagePhys = *aPages++;
		TRACE2(("Mmu::CleanAndInvalidatePages 0x%08x",pagePhys));

		// work out temporary mapping values...
		aColour &= KPageColourMask;
		TLinAddr tempLinAddr = iTempMap[0].iLinAddr+aColour*KPageSize;
		TPte* tempPte = iTempMap[0].iPtePtr+aColour;
		++aColour;

		// temporarily map page...
		*tempPte = (TPte)pagePhys | iTempPteCacheMaintenance;
		CacheMaintenance::SinglePteUpdated((TLinAddr)tempPte);
		InvalidateTLBForPage(tempLinAddr|KKernelOsAsid);

		// preserve memory content and remove from cache...
		CacheMaintenance::PageToPreserveAndReuse(tempLinAddr, type, pagePhys);

		// invalidate temporary mapping...
		*tempPte = KPteUnallocatedEntry;
		CacheMaintenance::SinglePteUpdated((TLinAddr)tempPte);
		InvalidateTLBForPage(tempLinAddr|KKernelOsAsid);

		RamAllocLock::Flash();
		}
	RamAllocLock::Unlock();
	}


/**
The entry to use in the IPC alias region for memory that \a aPde maps. Users must not reach it:
it belongs to another process. ARM uses a domain for this.
*/
TPde Mmu::AliasPde(TPde aPde)
	{
	if(PdeMapsPageTable(aPde))
		return aPde|KA64PdeAPTableNoUser;
	if(PdeMapsSection(aPde))
		return aPde&~KA64PteUser;
	return KPdeUnallocatedEntry;
	}


/**
Changes the entry of the page directory that makes an alias, and forgets the old one.

The manual asks for "break before make": an entry must not change from one page table to
another while the processor may still have the old one in its TLB.
*/
void SetAliasPde(TPde* aPdePtr, TPde aPde, TLinAddr aLinAddrAndAsid)
	{
	if(*aPdePtr!=KPdeUnallocatedEntry)
		{
		*aPdePtr = KPdeUnallocatedEntry;
		SinglePdeUpdated(aPdePtr);
		LocalInvalidateTLBForPage(aLinAddrAndAsid);
		}
	if(aPde!=KPdeUnallocatedEntry)
		{
		*aPdePtr = aPde;
		SinglePdeUpdated(aPdePtr);
		}
	}


TInt DMemModelThread::Alias(TLinAddr aAddr, DMemModelProcess* aProcess, TInt aSize, TLinAddr& aAliasAddr, TUint& aAliasSize)
//
// Set up an alias mapping starting at address aAddr in specified process.
// Note: Alias is removed if an exception is trapped by DThread::IpcExcHandler.
//
	{
	TRACE2(("Thread %O Alias %08x+%x Process %O",this,aAddr,aSize,aProcess));
	__NK_ASSERT_DEBUG(this==TheCurrentThread); // many bad things can happen if false
	// If there is an existing alias it should be on the same process otherwise
	// the os asid reference may be leaked.
	__NK_ASSERT_DEBUG(!iAliasLinAddr || aProcess == iAliasProcess);

	if((aAddr^KIPCAlias)<KIPCAliasAreaSize || !IsInAddressMap(aAddr))
		return KErrBadDescriptor; // prevent access to alias region

#ifdef _DEBUG
	if (KDebugNum(KFORCEKUPAGEFAULTS))
		{
		TInt r = ThePager.FlushRegion(aProcess, aAddr, aSize);
		if (r != KErrNone)
			return r;
		}
#endif

	// Grab the mmu lock before opening a reference on os asid so that this thread 
	// is in an implicit critical section and therefore can't leak the reference by
	// dying before iAliasLinAddr is set.
	MmuLock::Lock();

	TInt osAsid;
	if (!iAliasLinAddr)
		{// There isn't any existing alias.
		// Open a reference on the aProcess's os asid so that it is not freed and/or reused
		// while we are aliasing an address belonging to it.
		osAsid = aProcess->TryOpenOsAsid();
		if (osAsid < 0)
			{// Couldn't open os asid so aProcess is no longer running.
			MmuLock::Unlock();
			return KErrBadDescriptor;
			}
		}
	else
		{
		// Just read the os asid of the process being aliased we already have a reference on it.
		osAsid = aProcess->OsAsid();
		}

	// Now we have the os asid check access to kernel memory.
	if(aAddr >= KUserMemoryLimit && osAsid != (TInt)KKernelOsAsid)
		{
		if (!iAliasLinAddr)
			{// Close the new reference as RemoveAlias won't do as iAliasLinAddr is not set.
			aProcess->AsyncCloseOsAsid();	// Asynchronous close as this method should be quick.
			}
		MmuLock::Unlock();
		return KErrBadDescriptor; // prevent access to supervisor only memory
		}

	// Now we know all accesses to global memory are safe so check if aAddr is global.
	if(aAddr >= KGlobalMemoryBase)
		{
		// address is in global section, don't bother aliasing it...
		if (!iAliasLinAddr)
			{// Close the new reference as not required.
			aProcess->AsyncCloseOsAsid(); // Asynchronous close as this method should be quick.
			MmuLock::Unlock();
			}
		else
			{// Remove the existing alias as it is not required.
			DoRemoveAlias(iAliasLinAddr);	// Releases mmulock.
			}
		aAliasAddr = aAddr;
		TInt maxSize = KChunkSize-(TInt)(aAddr&KChunkMask);
		aAliasSize = aSize<maxSize ? aSize : maxSize;
		TRACE2(("DMemModelThread::Alias() abandoned as memory is globally mapped"));
		return KErrNone;
		}

	TPde pde = Mmu::AliasPde(*Mmu::PageDirectoryEntry(osAsid,aAddr));
	// Get os asid, this is the current thread's process so no need for reference.
	TUint32 local_asid = ((DMemModelProcess*)iOwningProcess)->OsAsid();
	TLinAddr aliasAddr = KIPCAlias+(aAddr&(KChunkMask & ~KPageMask));
	if(pde==iAliasPde && iAliasLinAddr)
		{
		// pde already aliased, so just update linear address...
		iAliasLinAddr = aliasAddr;
		}
	else
		{
		// alias PDE changed...
		if(!iAliasLinAddr)
			TheMmu.iAliasList.Add(&iAliasLink); // add to list if not already aliased
		iAliasPde = pde;
		iAliasProcess = aProcess;
		iAliasLinAddr = aliasAddr;
		SetAliasPde(iAliasPdePtr,pde,aliasAddr|local_asid);
		}

	TRACE2(("DMemModelThread::Alias() PDEntry=%lx, iAliasLinAddr=%x",pde, aliasAddr));
	LocalInvalidateTLBForPage(aliasAddr | local_asid);
	TInt offset = (TInt)(aAddr&KPageMask);
	aAliasAddr = aliasAddr | offset;
	TInt maxSize = KPageSize - offset;
	aAliasSize = aSize<maxSize ? aSize : maxSize;
	iAliasTarget = aAddr & ~(TLinAddr)KPageMask;

	MmuLock::Unlock();

	return KErrNone;
	}


void DMemModelThread::RemoveAlias()
//
// Remove alias mapping (if present)
//
	{
	TRACE2(("Thread %O RemoveAlias", this));
	__NK_ASSERT_DEBUG(this==TheCurrentThread); // many bad things can happen if false

	TLinAddr addr = iAliasLinAddr;
	if(addr)
		{
		MmuLock::Lock();

		DoRemoveAlias(addr);	// Unlocks mmulock.
		}
	}


/**
Remove the alias mapping.

@pre Mmulock held
@post MmuLock released.
*/
void DMemModelThread::DoRemoveAlias(TLinAddr aAddr)
	{
	iAliasLinAddr = 0;
	iAliasPde = KPdeUnallocatedEntry;
	__NK_ASSERT_DEBUG((aAddr&KPageMask)==0);
	// Invalidate the tlb using os asid, no need to open a reference as this
	// is the current thread's process os asid.
	SetAliasPde(iAliasPdePtr,KPdeUnallocatedEntry,aAddr|((DMemModelProcess*)iOwningProcess)->OsAsid());
	iAliasLink.Deque();

	// Must close the os asid while holding MmuLock so we are in an implicit critical section.
	iAliasProcess->AsyncCloseOsAsid(); // Asynchronous close as this method should be quick.
	MmuLock::Unlock();
	}


// ESR_EL1, for a fault on memory: bits 5 to 0 are the status. 0001LL and 0011LL, where LL is
// the level of the table, are the two kinds that paging can cause. Bit 6 is set for a write,
// and bit 8 for cache maintenance, which also sets bit 6 but needs no permission to write.
const TUint KEsrFaultStatusMask = 0x3c;		// without the level
const TUint KEsrFaultTranslation = 0x04;
const TUint KEsrFaultPermission = 0x0c;
const TUint KEsrWrite = 1<<6;
const TUint KEsrCacheMaintenance = 1<<8;

TInt M::DemandPagingFault(TAny* aExceptionInfo)
	{
	TAArch64ExcInfo& exc=*(TAArch64ExcInfo*)aExceptionInfo;
	const TUint syndrome = (TUint)exc.iSyndrome;

	// permissions required by faulting memory access...
	TUint accessPermissions = EUser; // we only allow paging of user memory

	switch(AArch64::ExceptionClass(exc))
		{
	case KEsrClassCodeUser:
	case KEsrClassCodeKernel:
		// fault trying to read code to execute...
		accessPermissions |= EExecute;
		break;
	case KEsrClassDataUser:
	case KEsrClassDataKernel:
		if((syndrome&(KEsrWrite|KEsrCacheMaintenance))==KEsrWrite)
			accessPermissions |= EReadWrite;
		break;
	default:
		return KErrUnknown; // not a fault on memory
		}

	const TUint status = syndrome&KEsrFaultStatusMask;
	if(status!=KEsrFaultTranslation && status!=KEsrFaultPermission)
		return KErrUnknown;

	const TLinAddr faultAddress = exc.iFaultAddress;
	if(!IsInAddressMap(faultAddress))
		return KErrUnknown; // the page directory says nothing about this address

	// let TheMmu handle the fault...
	return TheMmu.HandlePageFault(exc.iPc, faultAddress, accessPermissions, aExceptionInfo);
	}


// Access an address as a user would, to cause the fault that a user would get
void UserWriteFault(TLinAddr aAddr)
	{
	asm volatile("sttrb wzr, [%0]" : : "r"(aAddr) : "memory");
	}

void UserReadFault(TLinAddr aAddr)
	{
	TUint value;
	asm volatile("ldtrb %w0, [%1]" : "=r"(value) : "r"(aAddr) : "memory");
	(void)value;
	}
