# The AArch64 memory map

Task 3.1, 2026-12-29. The header is
`symbian/kernelhwsrv/kernel/eka/include/memmodel/epoc/flexible/aarch64/mmboot.h`, and the
decisions are in [ADR 0023](../decisions/0023-memory-map.md). This page gives every constant
of Symbian's x86 and ARM headers an AArch64 value or a reason to go.

The checks in `noon/baseport/virt/selftest/memorymap.cpp` are done by the compiler. Task 3.2
uses the table entries and the 2 GB halves in QEMU, but still with addresses that map to
themselves. The addresses of the map itself have not run yet.

## The map

Addresses from `80000000` up are written without the `FFFFFFFF` in front.

| From | To | What | Compared with ARM |
| --- | --- | --- | --- |
| `00400000` | `7F000000` | A program's own code and data | Same |
| `7F000000` | `80000000` | IPC alias: another program's memory, seen for a moment | Same |
| `80000000` | `90000000` | ROM, then memory shared by programs | Same |
| `90000000` | `C6000000` | Kernel memory | Same |
| `C6000000` | `C8000000` | Devices | Same |
| `C8000000` | `F0000000` | Kernel data | Same |
| `F0000000` | `F0001000` | Super page and machine configuration | Same |
| `F0010000` | `F0010800` | One bit for each page of page records | 2 KB, was 1 KB |
| `F0040000` | `F0050000` | Level 1 tables | New. ARM has exception stacks here |
| `F0080000` | `F0100000` | Temporary mappings | Same |
| `F0C00000` | `F1000000` | Page table records | Same |
| `F1000000` | `F2000000` | Page arrays | Same |
| `F2000000` | `F3000000` | Page directories | Was at `F4000000`, 64 MB |
| `F4000000` | `F8000000` | Page records | Was at `F2000000`, 32 MB |
| `F8000000` | `FFE00000` | Page tables | Ends 1 MB earlier |

## How the tables fit

| | Symbian on ARM | AArch64 here |
| --- | --- | --- |
| Page table | 256 entries of 4 bytes, covers 1 MB | 512 entries of 8 bytes, covers 2 MB: a level 3 table [1] |
| Page directory | 4096 entries, 16 KB | 2048 entries, 16 KB: four level 2 tables in a row |
| Above it | Nothing | Level 1 table with two entries, each for 1 GB |
| A program's half | First half of its page directory | The same, through `TTBR0_EL1` |
| The shared half | Second half, one copy for all | The same, through `TTBR1_EL1` |

- Address bit 55 chooses the register, and `T0SZ` and `T1SZ` set the size of each half [2].
  Both are 33 for 2 GB. With 4 KB pages that starts at level 1, and 33 is the largest value
  that does [3].
- A two-entry table would only need 16-byte alignment, but `TTBR0_EL1` has no room for address
  bits below bit 6 [4]. So level 1 tables are 64 bytes apart. 257 of them take 16,448 bytes.
- The ASID, the number of the address space, is in bits 63 to 48 of `TTBR0_EL1`. A processor
  has 8 or 16 bits of it [4]. We use 8.

## Table entries

| Bits | Name | Meaning |
| --- | --- | --- |
| 0 | `KA64PteValid`, `KA64PdeValid` | The entry is in use |
| 1 | `KA64PtePage`, `KA64PdePageTable` | Set in every page entry, and in an entry that points to a table. Clear in one that maps 2 MB directly |
| 4 to 2 | `KA64PteAttrMask` | Which of eight memory types in `MAIR_EL1` |
| 6 | `KA64PteUser` | Programs have access |
| 7 | `KA64PteRO` | Nobody can write |
| 9, 8 | `KA64PteInnerShareable` | Kept the same between cores |
| 10 | `KA64PteAF` | Must be set, or the first access is a fault |
| 11 | `KA64PteNG` | For one address space only |
| 47 to 12 | `KA64PtePageAddrMask` | Physical address |
| 53, 54 | `KA64PtePXN`, `KA64PteUXN` | The kernel, or programs, cannot execute it |

An entry that points to a table can also limit everything below it: bits 59 to 62, the
`KA64PdePXNTable`, `KA64PdeUXNTable`, `KA64PdeAPTableNoUser` and `KA64PdeAPTableRO` constants.
Formats: [5]. Permissions: [6]. Access flag: [7]. Memory types and sharing: [8].

## Constants with a new value

| Constant | ARM | AArch64 | Why |
| --- | --- | --- | --- |
| `KChunkShift`, `KChunkSize`, `KChunkMask` | 20 | 21 | What one page table covers |
| `KPageTableShift`, `KPageTableSize`, `KPageTableMask` | 10 | 12 | 512 entries of 8 bytes |
| `KPtClusterShift`, `KPtClusterSize`, `KPtClusterMask` | 2 | 0 | One page table fills a page, as on x86 |
| `KPagesInPDEShift`, `KPagesInPDE`, `KPagesInPDEMask` | 8 | 9 | 512 pages |
| `KPageDirectoryShift`, `KPageDirectorySize`, `KPageDirectoryMask` | 14 | 14 | Half as many entries, twice as large |
| `KPtBlockShift`, `KPtBlockSize`, `KPtBlockMask` | 8 | 7 | A page table record, `SPageTableInfo`, grows from 16 to 32 bytes (24 are used) |
| `KPageInfoShift` | 5 | 6 | A page record, `SPageInfo`, grows from 32 to 64 bytes (56 are used) |
| `KPageInfoLinearBase`, `KPageInfoLinearEnd` | `F2000000` | `F4000000` | Twice the size. `SPageInfo::PhysAddr()` works only if the area starts at a multiple of its size |
| `KPageDirectoryBase`, `KPageDirectoryEnd` | `F4000000` | `F2000000` | Swapped with the page records. 256 directories need 4 MB of the 16 |
| `KPageTableEnd` | `FFF00000` | `FFE00000` | `FFF00000` is in the middle of a chunk. ARM's vectors are above it; ours are wherever `VBAR_EL1` says |
| `KPdeUnallocatedEntry`, `KPteUnallocatedEntry`, `KPdeMatchMask`, `KPteMatchMask` | 0 | 0 | The same, 64-bit |

The records are measured by compiling the structures for AArch64. `SPageTableInfo` still has
to be padded, in task 3.14.

## Constants that stay

From `80000000` up, "stays" means with the upper 32 bits set.

- The areas: `KUserLocalDataBase`, `KUserLocalDataEnd`, `KIPCAlias`, `KIPCAliasAreaSize`,
  `KGlobalMemoryBase`, `KRomLinearBase`, `KUserMemoryLimit`, `KKernelSectionBase`,
  `KPrimaryIOBase`, `KPrimaryIOEnd`, `KKernelDataBase`, `KKernelSectionEnd`,
  `KSuperPageLinAddr`, `KMachineConfigLinAddr`, `KPageInfoMap`, `KTempAddr`, `KTempAddrEnd`,
  `KPageTableInfoBase`, `KPageTableInfoEnd`, `KPageArraySegmentBase`, `KPageArraySegmentEnd`,
  `KPageTableBase`.
- Pages of 4 KB: `KPageShift`, `KPageSize`, `KPageMask`, with x86's `__KPAGESIZE_DEFINED__`.
- Address spaces: `KMmuAsidCount`, `KMmuAsidMask`, `KNumOsAsids` (1024 on x86),
  `KKernelOsAsid`.
- No page colours: `KPageColourShift`, `KPageColourCount`, `KPageColourMask`, as on x86 and
  on ARM processors without them. Revisit for the phone's caches in Phase 7.

Where x86 and ARM differ, we follow ARM: x86 has `KUserLocalDataEnd` at `80000000` and
`KIPCAlias` at `F6000000`, in the shared half.

## Constants that go

| Constant | From | Why |
| --- | --- | --- |
| `KPdePtePresent`, `KPdePteWrite`, `KPdePteUser`, `KPdePteWriteThrough`, `KPdePteUncached`, `KPdePteAccessed`, `KPdePteDirty`, `KPdePteGlobal`, `KPdeLargePage`, `KPdePtePhysAddrMask`, `KPdeLargePagePhysAddrMask` | x86 | Entry bits: the `KA64Pde` and `KA64Pte` constants |
| `KArmV6Pde*`, `KArmV6Pte*`, `KPdePresentMask`, `KPdeTypeMask`, `KPtePresentMask`, `KPteTypeMask`, `KPdeSectionAddrMask`, `KPdePageTableAddrMask`, `KPteSmallPageAddrMask` | ARM | The same. Only processor code uses them |
| `KArmV6Perm*` | ARM | Permissions are two separate bits, `KA64PteUser` and `KA64PteRO` |
| `KArmV6MemAtt*` | ARM | Memory types are in `MAIR_EL1`. Task 3.2 sets two of them, and 3.23 the rest |
| `KLargePageShift`, `KLargePageSize`, `KLargePageMask`, `KLargeSmallPageRatio`, `KPteLargePageAddrMask` | ARM | 64 KB pages, an optional speed-up. AArch64 has a similar hint, the contiguous bit; add it only if measurements ask for it |
| `KIPCAliasDomain`, `KNumArmDomains`, `KDefaultDomainAccess`, `KSupervisorInitialDomainAccess`, `PDE_IN_DOMAIN` | ARM | No domains on AArch64. `KA64PdeAPTableNoUser` keeps programs out of the alias area |
| `KTTBRExtraBitsMask` | ARM | The table registers hold an ASID above the address instead |
| `KExcptStacksLinearBase`, `KExcptStacksLinearEnd`, `KAbtStackSize`, `KUndStackSize`, `KIrqStackSize`, `KFiqStackSize`, `KExcStackAddressSpace` | ARM | No separate stacks for exception modes. There is one interrupt stack (ADR 0019) |
| `KDummyUncachedAddr` | ARM | A workaround for faults in two old ARM cache controllers |
| `KAPBootPageDirLin`, `KAPBootPageTableLin`, `KAPBootPageLin`, `KApTrampolinePageLin`, `KMaxCPUs` | both | More than one core: later |
| `KBiosInfoLin` | x86 | PCs only |

New: `KHalfAddressBits`, `KLevel1Shift`, `KLevel1TableShift`, `KLevel1TableSize`,
`KLevel1TableBase` and `KLevel1TableEnd`.

## Left for later tasks

- **Mask the index.** `address >> KChunkShift` now has ones above bit 10 for shared memory.
  Every use as an index needs `& 2047`: `Mmu::PageDirectory(asid)[...]` in `mm.cpp`,
  `KGlobalMemoryBase >> KChunkShift` in `mpdalloc.cpp:169`, and the new `xmmu.cpp`
  (tasks 3.14 and 3.23).
- **Level 1 tables.** Nothing in Symbian's code fills them in. `mpdalloc.cpp` must do it
  when it makes a page directory (3.23).
- **An entry is no longer an address with low bits.** Its top bits are flags. `mpager.cpp:1562`
  and `2553` take the address with `pte & ~KPageMask`, which now stops the build; use
  `KA64PtePageAddrMask` (3.14). These are the only two warnings that 64-bit entries add to
  the count in [lp64-notes.md](lp64-notes.md).
- `memmodel/epoc/mmubase/mmubase.h` has its own 32-bit `TPde` and `TPte`, for the older
  models. Look at it if both headers meet (3.14).

## Trying the checks

36 deliberate mistakes, one at a time, in scratch copies of the header: wrong addresses,
sizes, shifts and bits. The compiler refused all of them.

## Sources

Arm Architecture Reference Manual for A-profile architecture, DDI 0487, version N.a:

1. D8.2.8, table D8-16: levels and entries for 4 KB pages.
2. D8.1.8, D8.1.9 and D8.2.4: two address ranges, their sizes, and how one is chosen.
3. D8.2.8.1, table D8-18: the first level for each `TnSZ`.
4. D24.2.215: `TTBR0_EL1`. The table's alignment is also in D8.2.5.
5. D8.3.1, tables D8-50 and D8-52.
6. D8.4.1, tables D8-63 and D8-64.
7. D8.5.1.
8. D8.6.1 and D8.6.2.

ASIDs are in D8.16.3. Symbian's side is `mmboot.h` for `x86` and `arm`, next to our header.
