// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\include\memmodel\epoc\flexible\aarch64\mmboot.h
// Noon OS file, not Symbian's: the AArch64 memory map (ADR 0023).
// It follows e32\include\memmodel\epoc\flexible\arm\mmboot.h, by Nokia Corporation.
//
// Every address is Symbian's own, with bit 31 copied into the 32 bits above it. The areas
// that differ from the ARM map say why. The reason for each constant, and Arm's sources, are
// in docs/research/memory-map.md. The self-test checks the map (selftest/memorymap.cpp).

/**
 @file
 @internalComponent
*/

#ifndef __MMBOOT_H__
#define __MMBOOT_H__

#include <e32def.h>

// Linear address map
//
// The lower half, one for each process (TTBR0_EL1):
// 00000000_00000000-003FFFFF	Unmapped
// 00000000_00400000-7EFFFFFF	Local data
// 00000000_7F000000-7FFFFFFF	IPC alias region
//
// The upper half, the same for every process (TTBR1_EL1):
// FFFFFFFF_80000000-			ROM
//                  -8FFFFFFF	Global user area
// FFFFFFFF_90000000-EFFFFFFF	Kernel memory
// FFFFFFFF_F0000000-FFDFFFFF	Fixed kernel mappings
// FFFFFFFF_FFE00000-FFFFFFFF	Unmapped
//
// Every other address is outside both halves and causes a fault.

/** Bits of an address that each half resolves: 2GB. TCR_EL1.T0SZ and T1SZ are 64 minus this. */
const TInt KHalfAddressBits				=31;

// Linear addresses

const TLinAddr KUserLocalDataBase		=0x0000000000400000ul;
const TLinAddr KUserLocalDataEnd		=0x000000007F000000ul;

const TLinAddr KIPCAlias				=0x000000007F000000ul;
const TLinAddr KIPCAliasAreaSize		=0x0000000001000000ul;

/** Everything above here is global (visible to all processes).*/
const TLinAddr KGlobalMemoryBase		=0xFFFFFFFF80000000ul;

const TLinAddr KRomLinearBase			=0xFFFFFFFF80000000ul;

/** Everything below here has user access permissions, everything above is supervisor only. */
const TLinAddr KUserMemoryLimit			=0xFFFFFFFF90000000ul;

const TLinAddr KKernelSectionBase		=0xFFFFFFFF90000000ul;

const TLinAddr KPrimaryIOBase			=0xFFFFFFFFC6000000ul;
const TLinAddr KPrimaryIOEnd			=0xFFFFFFFFC8000000ul;

const TLinAddr KKernelDataBase			=0xFFFFFFFFC8000000ul;

const TLinAddr KKernelSectionEnd		=0xFFFFFFFFF0000000ul;

const TLinAddr KSuperPageLinAddr		=0xFFFFFFFFF0000000ul;
const TLinAddr KMachineConfigLinAddr	=0xFFFFFFFFF0000800ul;
const TLinAddr KPageInfoMap				=0xFFFFFFFFF0010000ul;

// The level 1 tables, which Symbian's processors do not have. ARM keeps the stacks of its
// exception modes here, and AArch64 has none.
const TLinAddr KLevel1TableBase			=0xFFFFFFFFF0040000ul;
const TLinAddr KLevel1TableEnd			=0xFFFFFFFFF0050000ul;

const TLinAddr KTempAddr				=0xFFFFFFFFF0080000ul;
const TLinAddr KTempAddrEnd				=0xFFFFFFFFF0100000ul;

const TLinAddr KPageTableInfoBase		=0xFFFFFFFFF0C00000ul;
const TLinAddr KPageTableInfoEnd		=0xFFFFFFFFF1000000ul;

const TLinAddr KPageArraySegmentBase	=0xFFFFFFFFF1000000ul;
const TLinAddr KPageArraySegmentEnd		=0xFFFFFFFFF2000000ul;

// These two areas have changed places: SPageInfo is twice as large here, so its area is too,
// and SPageInfo::PhysAddr() needs it to start at a multiple of its size.
const TLinAddr KPageDirectoryBase		=0xFFFFFFFFF2000000ul;
const TLinAddr KPageDirectoryEnd		=0xFFFFFFFFF3000000ul;

const TLinAddr KPageInfoLinearBase		=0xFFFFFFFFF4000000ul;
const TLinAddr KPageInfoLinearEnd		=0xFFFFFFFFF8000000ul;

const TLinAddr KPageTableBase			=0xFFFFFFFFF8000000ul;
const TLinAddr KPageTableEnd			=0xFFFFFFFFFFE00000ul;	// ARM: FFF00000, half a chunk here


// Constants for the AArch64 MMU, with 4KB pages
//
// Symbian's page table is a level 3 table, and its page directory is four level 2 tables in a
// row. The first two describe the lower half, and the last two the upper half. The level 1
// table that joins two of them has two entries.
#ifndef __KPAGESIZE_DEFINED__
const TInt KPageShift=12;
const TInt KPageSize=1<<KPageShift;
const TInt KPageMask=KPageSize-1;
#define __KPAGESIZE_DEFINED__
#endif
const TInt KChunkShift=21;
const TInt KChunkSize=1<<KChunkShift;
const TInt KChunkMask=KChunkSize-1;
const TInt KPageTableShift=KChunkShift-KPageShift+3;	// PTE is 8 bytes
const TInt KPageTableSize=1<<KPageTableShift;
const TInt KPageTableMask=KPageTableSize-1;
const TInt KPtClusterShift=KPageShift-KPageTableShift;
const TInt KPtClusterSize=1<<KPtClusterShift;
const TInt KPtClusterMask=KPtClusterSize-1;
const TInt KPtBlockShift=KPageShift-5;					// sizeof(SPageTableInfo)=32
const TInt KPtBlockSize=1<<KPtBlockShift;
const TInt KPtBlockMask=KPtBlockSize-1;
const TInt KPagesInPDEShift=KChunkShift-KPageShift;
const TInt KPagesInPDE=1<<KPagesInPDEShift;
const TInt KPagesInPDEMask=KPagesInPDE-1;

const TInt KPageDirectoryShift=32-KChunkShift+3;		// PDE is 8 bytes
const TInt KPageDirectorySize=1<<KPageDirectoryShift;
const TInt KPageDirectoryMask=KPageDirectorySize-1;

/** Bits of an address that a level 1 entry covers: 1GB. */
const TInt KLevel1Shift=30;
/** Level 1 tables are 64 bytes apart: TTBR0_EL1 cannot hold a smaller step. */
const TInt KLevel1TableShift=6;
const TInt KLevel1TableSize=1<<KLevel1TableShift;
/** Entries that a level 1 table uses: the level 2 tables of one half. */
const TInt KLevel1LocalEntries=1<<(KHalfAddressBits-KLevel1Shift);

// Every AArch64 processor has at least 256 ASIDs.
const TInt KMmuAsidCount=256;
const TInt KMmuAsidMask=KMmuAsidCount-1;

const TUint KNumOsAsids=KMmuAsidCount;
const TUint KKernelOsAsid=0;

/** The level 1 tables: one for each address space, by its number, and then the shared one. */
const TInt KLevel1SharedTable=KMmuAsidCount;
const TInt KLevel1TablesSize=((KLevel1SharedTable+1)*KLevel1TableSize+KPageMask)&~KPageMask;

// Page directory entries. An entry points to a page table, or maps a whole chunk with the
// bits of a page table entry, except KA64PtePage.
const TUint64 KA64PdeValid				=0x0000000000000001ul;
const TUint64 KA64PdePageTable			=0x0000000000000002ul;	// points to a page table
const TUint64 KA64PdeTypeMask			=0x0000000000000003ul;
const TUint64 KA64PdePageTableAddrMask	=0x0000FFFFFFFFF000ul;
const TUint64 KA64PdeSectionAddrMask	=0x0000FFFFFFE00000ul;
// Limits on everything the page table maps:
const TUint64 KA64PdePXNTable			=0x0800000000000000ul;	// the kernel cannot execute it
const TUint64 KA64PdeUXNTable			=0x1000000000000000ul;	// users cannot execute it
const TUint64 KA64PdeAPTableNoUser		=0x2000000000000000ul;	// users cannot access it
const TUint64 KA64PdeAPTableRO			=0x4000000000000000ul;	// nobody can write it

// Page table entries
const TUint64 KA64PteValid				=0x0000000000000001ul;
const TUint64 KA64PtePage				=0x0000000000000002ul;	// always set in a page table
const TUint64 KA64PteTypeMask			=0x0000000000000003ul;
const TInt KA64PteAttrShift				=2;						// index into MAIR_EL1
const TUint64 KA64PteAttrMask			=0x000000000000001Cul;
const TUint64 KA64PteUser				=0x0000000000000040ul;	// AP[1]: users have access
const TUint64 KA64PteRO					=0x0000000000000080ul;	// AP[2]: nobody can write
const TUint64 KA64PteInnerShareable		=0x0000000000000300ul;
const TUint64 KA64PteShareableMask		=0x0000000000000300ul;
const TUint64 KA64PteAF					=0x0000000000000400ul;	// access flag; clear causes a fault
const TUint64 KA64PteNG					=0x0000000000000800ul;	// not global: for one ASID
const TUint64 KA64PtePXN				=0x0020000000000000ul;	// the kernel cannot execute it
const TUint64 KA64PteUXN				=0x0040000000000000ul;	// users cannot execute it
const TUint64 KA64PtePageAddrMask		=0x0000FFFFFFFFF000ul;

const TUint64 KPdeUnallocatedEntry=0;
const TUint64 KPteUnallocatedEntry=0;
const TUint64 KPdeMatchMask=0;
const TUint64 KPteMatchMask=0;

const TInt KPageInfoShift = 6;							// sizeof(SPageInfo)=64

const TInt KPageColourShift=0;
const TInt KPageColourCount=(1<<KPageColourShift);
const TInt KPageColourMask=KPageColourCount-1;

#endif	// __MMBOOT_H__
