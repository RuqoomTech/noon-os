// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\memmodel\epoc\flexible\mmu\aarch64\xmmu.h
// Noon OS file, not Symbian's: the page table entries and the TLB of AArch64. It follows
// ..\arm\xmmu.h, by Nokia Corporation. The entries are described in mmboot.h.
//
// Sources: Arm Architecture Reference Manual for A-profile (DDI 0487), "TLBI VAE1", "TLBI
// ASIDE1" and "TLBI VMALLE1"; Arm, "Learn the architecture - AArch64 memory management"
// (101811) for the order of the barriers.
//

#include "cache_maintenance.inl"

/**
Makes a change to the page tables visible to the processor's own walks of the tables, and
waits for TLB maintenance to finish.
*/
FORCE_INLINE void __aarch64_dsb()
	{
	asm volatile("dsb sy" : : : "memory");
	}

FORCE_INLINE void __aarch64_isb()
	{
	asm volatile("isb" : : : "memory");
	}


/**
This will make sure that the change in page directory is visible by H/W Page-Table Walk.
Call this function when a single entry in page directory is changed.
*/
FORCE_INLINE void SinglePdeUpdated(TPde* aPde)
	{
	CacheMaintenance::SinglePdeUpdated((TLinAddr)aPde);
	}


/**
Invalidate a single I+D TLB entry on this CPU core only.

TLBI VAE1 takes bits 55 to 12 of the address in its bits 43 to 0, and the ASID in its top 16
bits. Global entries are invalidated whatever the ASID.

@param aLinAddrAndAsid Virtual address of a page of memory ORed with the ASID value.
*/
FORCE_INLINE void LocalInvalidateTLBForPage(TLinAddr aLinAddrAndAsid)
	{
	const TUint64 page = (aLinAddrAndAsid>>KPageShift) & 0xFFFFFFFFFFFul;
	const TUint64 asid = aLinAddrAndAsid & KMmuAsidMask;
	__aarch64_dsb();
	asm volatile("tlbi vae1, %0" : : "r"(page | asid<<48));
	__aarch64_dsb();
	__aarch64_isb();
	}


/**
Invalidate a single I+D TLB entry
@param aLinAddrAndAsid Virtual address of a page of memory ORed with the ASID value.
*/
FORCE_INLINE void InvalidateTLBForPage(TLinAddr aLinAddrAndAsid)
	{
	LocalInvalidateTLBForPage(aLinAddrAndAsid);
	}


/**
Invalidate entire TLB
*/
FORCE_INLINE void InvalidateTLB()
	{
	__aarch64_dsb();
	asm volatile("tlbi vmalle1");
	__aarch64_dsb();
	__aarch64_isb();
	}


/**
Invalidate all TLB entries which match the given ASID value
ASID 0 means kernel memory, whose entries are global: only the whole TLB covers them.
*/
FORCE_INLINE void InvalidateTLBForAsid(TUint aAsid)
	{
	aAsid &= KMmuAsidMask;
	if(aAsid==KKernelOsAsid)
		{
		InvalidateTLB();
		return;
		}
	__aarch64_dsb();
	asm volatile("tlbi aside1, %0" : : "r"((TUint64)aAsid<<48));
	__aarch64_dsb();
	__aarch64_isb();
	}


/**
Number of entries in the page directory of an address space, both halves together, and the
mask that turns an address shifted by #KChunkShift into an index.

Symbian's addresses have 32 bits, so there the shift is enough. Here the upper half of the
page directory belongs to addresses that start with FFFFFFFF.
*/
const TInt KPageDirectoryEntries = KPageDirectorySize/sizeof(TPde);
const TInt KPageDirectoryIndexMask = KPageDirectoryEntries-1;

FORCE_INLINE TUint PageDirectoryIndex(TLinAddr aAddress)
	{
	return (TUint)(aAddress>>KChunkShift)&KPageDirectoryIndexMask;
	}


/**
@return	True for an address in one of the two halves of the memory map. The page directory
		says nothing about any other address, but its index would look like one that does.
*/
FORCE_INLINE TBool IsInAddressMap(TLinAddr aAddress)
	{
	const TLinAddr top = aAddress>>KHalfAddressBits;
	return top==0 || top==KGlobalMemoryBase>>KHalfAddressBits;
	}


// Level 1 tables, in xmmu.cpp
extern void InitLevel1Table(TUint aOsAsid, TPhysAddr aPageDirectory);
extern TUint64 AddressSpaceRegister(TUint aOsAsid);
extern void SetAliasPde(TPde* aPdePtr, TPde aPde, TLinAddr aLinAddrAndAsid);


/**
Return the virtual address of the page directory used for address space
\a aOsAsid. The part for the lower half, which each address space has its
own of, is followed by the part for the upper half, which is the same for
all, as if it was a single page directory. See PageDirectoryIndex().
*/
FORCE_INLINE TPde* Mmu::PageDirectory(TInt aOsAsid)
	{
	return (TPde*)(KPageDirectoryBase+((TLinAddr)aOsAsid<<KPageDirectoryShift));
	}


/**
Return the virtual address of the Page Directory Entry (PDE) used to map
the region containing the virtual address \a aAddress in the address space
\a aOsAsid.
*/
FORCE_INLINE TPde* Mmu::PageDirectoryEntry(TInt aOsAsid, TLinAddr aAddress)
	{
	return PageDirectory(aOsAsid) + PageDirectoryIndex(aAddress);
	}


/**
Return the physical address mapped by the section mapping contained
in the given Page Directory Entry \a aPde. If \a aPde is not a
section mapping, then KPhysAddrInvalid is returned.
*/
FORCE_INLINE TPhysAddr Mmu::PdePhysAddr(TPde aPde)
	{
	if((aPde&KA64PdeTypeMask)==KA64PdeValid)
		return (TPhysAddr)(aPde&KA64PdeSectionAddrMask);
	return KPhysAddrInvalid;
	}


/**
Modify a Page Table Entry (PTE) value so it restricts access to the memory it maps.
The returned PTE value is the same as \a aPte but with its access permissions set
to read-only if \a aReadOnly is true, and set to allow no access if \a aReadOnly is false.

An entry without access only loses its valid bit. The processor ignores the rest of it, so
MakePteAccessible() can restore the entry.
*/
FORCE_INLINE TPte Mmu::MakePteInaccessible(TPte aPte, TBool aReadOnly)
	{
	if(aPte&KA64PteValid)
		{
		if(aReadOnly)
			aPte |= KA64PteRO;
		else
			aPte &= ~KA64PteValid;
		}
	return aPte;
	}


/**
Modify a Page Table Entry (PTE) value so it allows greater access to the memory it maps.
The returned PTE value is the same as \a aPte but with its access permissions set
to read/write if \a aWrite is true, and set to read-only if \a aWrite is false.
*/
FORCE_INLINE TPte Mmu::MakePteAccessible(TPte aPte, TBool aWrite)
	{
	if((aPte&KA64PteValid)==0)
		aPte |= KA64PteValid|KA64PteRO;
	if(aWrite)
		aPte &= ~KA64PteRO;
	return aPte;
	}


/**
Return true if a Page Table Entry (PTE) only allows read-only access to memory.
*/
FORCE_INLINE TBool Mmu::IsPteReadOnly(TPte aPte)
	{
	__NK_ASSERT_DEBUG(aPte&KA64PteValid); // read-only state is ambiguous if pte not present
	return (aPte&KA64PteRO)!=0;
	}


/**
Return true if a Page Table Entry (PTE) doesn't allow any access to the memory.
*/
FORCE_INLINE TBool Mmu::IsPteInaccessible(TPte aPte)
	{
	return !(aPte&KA64PteValid);
	}


/**
Return true if the Page Table Entry \a aNewPte allows greater access to
memory that \a aOldPte. Only the permissions read/write, read-only and no-access
are considered, not any execute or privileged access.
*/
FORCE_INLINE TBool Mmu::IsPteMoreAccessible(TPte aNewPte, TPte aOldPte)
	{
	if(aNewPte&aOldPte&KA64PteValid)				// if ptes both present
		return (aOldPte&~aNewPte&KA64PteRO)!=0;		//   check for more writable
	return (aNewPte&KA64PteValid)!=0;				// else check for new pte being present
	}


/**
Bit flag values representing the memory mapping differences governed by
MMU Page Directory Entries (PDEs). Memory which differs in #TPdeType can
not be mapped using the same Page Table, as they would share the same PDE
entry.

There are no differences here.
*/
enum TPdeType
	{
	ENumPdeTypes			= 1
	};


/**
Bit flag values representing the memory mapping differences governed by
MMU Page Table Entries (PTEs).
*/
enum TPteType
	{
	/**
	PTE user access flag, set if a PTE is accessible by user mode.
	*/
	EPteTypeUserAccess		= EUser,

	/**
	PTE writable flag, set if a PTE is writable.
	*/
	EPteTypeWritable		= EReadWrite,

	/**
	PTE executable flag, set if a PTE maps memory which can be executed.
	*/
	EPteTypeExecutable		= EExecute,

	/**
	PTE global flag, set if a PTE is intended to map memory in the upper half,
	which is the same in every address space.
	*/
	EPteTypeGlobal			= 1<<3,

	/**
	The number of legitimate values for bitmasks formed from TPteType values.
	*/
	ENumPteTypes			= 16
	};

__ASSERT_COMPILE(EPteTypeUserAccess==(1<<0));
__ASSERT_COMPILE(EPteTypeWritable==(1<<1));
__ASSERT_COMPILE(EPteTypeExecutable==(1<<2));


#define MMU_SUPPORTS_EXECUTE_NEVER


/**
Return the #TPdeType for memory with the given attributes value.
*/
FORCE_INLINE TUint Mmu::PdeType(TMemoryAttributes /*aAttributes*/)
	{
	return 0;
	}


/**
Return the #TPteType to use for memory mappings requiring the given access permissions
and global attribute.
*/
FORCE_INLINE TUint Mmu::PteType(TMappingPermissions aPermissions, TBool aGlobal)
	{
	__NK_ASSERT_DEBUG(aPermissions&EUser || aGlobal); // can't have supervisor local memory

	TUint pteType =	(aPermissions&(EUser|EReadWrite|EExecute));
	if(aGlobal)
		pteType |= EPteTypeGlobal;

	__NK_ASSERT_DEBUG(pteType<ENumPteTypes);

	return pteType;
	}


/**
Test if a memory access is allowed by a given mapping type.

@param aPteType 			#TPteType used for a mapping.
@param aAccessPermissions	Flags from #TMappingPermissions indicating the memory access
							required.

@return True if a memory access requested with permissions \a aAccessPermissions
		is allowed on a mapping of the specified #TPteType.
		False if the access is not allowed.
*/
FORCE_INLINE TBool Mmu::CheckPteTypePermissions(TUint aPteType, TUint aAccessPermissions)
	{
	aAccessPermissions &= EUser|EReadWrite|EExecute;
	return (aPteType&aAccessPermissions)==aAccessPermissions;
	}


/**
Extract the #TMappingPermissions corresponding to a given #TPteType.
*/
FORCE_INLINE TMappingPermissions Mmu::PermissionsFromPteType(TUint aPteType)
	{
	return (TMappingPermissions)(aPteType&(EPteTypeUserAccess|EPteTypeWritable|EPteTypeExecutable));
	}

extern void UserWriteFault(TLinAddr aAddr);
extern void UserReadFault(TLinAddr aAddr);


/**
Indicate whether a PDE entry maps a page table.

@param aPde The PDE entry in question.
*/
FORCE_INLINE TBool Mmu::PdeMapsPageTable(TPde aPde)
	{
	return (aPde&KA64PdeTypeMask)==(KA64PdeValid|KA64PdePageTable);
	}


/**
Indicate whether a PDE entry maps a section.

@param aPde The PDE entry in question.
*/
FORCE_INLINE TBool Mmu::PdeMapsSection(TPde aPde)
	{
	return (aPde&KA64PdeTypeMask)==KA64PdeValid;
	}
