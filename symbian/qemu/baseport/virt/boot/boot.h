// Memory that the bootstrap uses before the kernel runs. For start.S and boot.cpp.
//
// The first 2 MB of RAM are not given to the kernel: QEMU puts the device tree there, in the
// first MB at most (docs/research/qemu-virt.md). The second MB is free for the bootstrap.

#ifndef NOON_VIRT_BOOT_H
#define NOON_VIRT_BOOT_H

#define DEVICE_TREE         0x40000000
#define TEMPORARY_TABLES    0x40100000  // 2 pages
#define BOOT_STACK_TOP      0x40200000  // the ROM starts here

#endif
