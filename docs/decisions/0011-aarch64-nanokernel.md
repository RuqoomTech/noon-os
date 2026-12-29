# ADR 0011 — Which nanokernel, and where its AArch64 files live

Date: 2026-12-26
Status: Accepted

Task 1.2 mapped the nanokernel. The facts behind this ADR are in
[nanokernel-map.md](../research/nanokernel-map.md).

## Decision 1: start from `nkern`, not `nkernsmp`

Symbian has two nanokernels: `nkern` for one core and `nkernsmp` for several.

| Lines of code | `nkern` | `nkernsmp` |
| --- | --- | --- |
| Shared | 4,068 | 9,436 |
| ARM | 7,449 | 10,641 |
| x86 | 2,536 | 6,397 |

- The proof in Phase 2 is two threads taking turns, which needs one core.
- `nkern` has much less to port and to debug.
- Cost: the phone's other cores stay idle until a later move to `nkernsmp`. That move
  replaces the thread switch and interrupt entry written now. The headers, atomics, board
  code and 64-bit fixes carry over in large part.

## Decision 2: AArch64 files sit beside the ARM and x86 ones

| Files | Place |
| --- | --- |
| Nanokernel | `symbian/kernelhwsrv/kernel/eka/nkern/aarch64/` |
| Nanokernel headers | `symbian/kernelhwsrv/kernel/eka/include/nkern/aarch64/` |
| Processor headers | `symbian/kernelhwsrv/kernel/eka/include/kernel/aarch64/` |
| Atomics and memory functions | `symbian/kernelhwsrv/kernel/eka/common/aarch64/` |
| Board code for `virt` | `noon/baseport/virt/`, as already decided |

- Symbian's own `.mmp` and `.mmh` files pick a processor by folder, so AArch64 needs one
  more branch in each, marked `// NOON:`.
- The other choice was `noon/`, which keeps `symbian/` closer to upstream. But the build
  files and include paths would then have to reach out of the package, and the port would
  be harder to compare with the ARM version.
- New files there are ours, not upstream's. Each says so in its header, and
  `symbian/kernelhwsrv/UPSTREAM.md` lists the new folders.

## Consequences

- Task 1.3 builds `nkern.mmp` and `nk_exe.mmp` with an AArch64 branch.
- Task 1.4 creates `include/nkern/aarch64/`. Task 1.5 creates `include/kernel/aarch64/`
  (changed by ADR 0013) and the code folders.
