# ADR 0041 — QEMU's virtual disk, by virtio

Date: 2026-12-31. Status: Accepted. Tasks 4.11 and 4.12.

## Context

Files must stay after a restart, and the PC must be able to put files on Symbian's disk. The virt
board has two ways: flash memory (`pflash`), which Symbian can drive with its own file system for
flash, and virtio-blk on the board's virtio bus.

## Decision

**virtio-blk, in the form of version 1.2 of the specification.** QEMU's virt board uses an older
form unless it is told otherwise, so `run.py` adds `-global virtio-mmio.force-legacy=false`.

**One shared part, `virt/virtio.cpp`,** finds a device, starts it and has its queues. The keyboard
and the pointer (4.14, 4.16) use it too. The disk itself is `variant/medvirtio.cpp`, a media driver
like Symbian's others. Its name must start with `med`: the file server loads those.

**It is local drive 0, and drive C: when QEMU has a disk.** Without one, C: is the disk in memory.

**One request at a time, through a buffer of 64 KB.** The driver has a thread of its own, which
waits for the disk. A request that does not fit the 512-byte sectors reads the sectors at its ends
first.

**What was written goes to the PC's disk when Symbian switches off** (the device's flush).

**The image has a list of partitions with one FAT32 partition.** `mkdisk.py` writes it in Python,
with long names, and reads FAT12, FAT16 and FAT32. An image without a list works as well.

## Alternatives

- `pflash`: small, slow to erase, and the PC cannot read Symbian's flash file system.
- Several requests at once, straight into the memory of the program: faster, and more to get wrong.
  A test that reads 1 KB at a time 325,000 times takes 57 seconds, where the disk in memory takes 11.
- An SD card: the virt board has none. Symbian's driver for cards waits for the phone (Phase 7).

## Consequences

- If QEMU is closed without switching Symbian off, the last writes are still in the image, because
  QEMU has handed them to the PC. Only a crash of the PC can lose them.
- The disk cannot be changed while Symbian runs.
