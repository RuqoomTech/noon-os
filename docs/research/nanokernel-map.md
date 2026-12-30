# Nanokernel map

What must be written to run the Symbian nanokernel on AArch64. Task 1.2, 2026-12-26. The
list of stubs is from task 1.5a, 2026-12-29. Task 1.4a moved some lines in the shared
headers, so a line number there can be off by up to about 40.

Paths are relative to `symbian/kernelhwsrv/kernel/eka/`, except the test program's, which
are relative to `symbian/kernelhwsrv/kerneltest/e32test/nkernsa/`. In the function tables
a bare file name in the ARM column is in `nkern/arm/`, and one in the x86 column is in
`nkern/x86/`. The number after the colon is the line.

## Summary

- The six shared C++ files hold most of the nanokernel. They already compile for AArch64
  with scratch copies of the headers, so the approach works.
- The shared files need **26 symbols** from outside in a release build and **30** in a
  debug build. Only one of them is hard: `TScheduler::Reschedule`, the thread switch.
- ARM replaces much of the shared C++ with hand-written assembly. x86 does not. AArch64
  should follow x86, which removes about 2,400 of the 5,800 lines of ARM assembly.
- Two threads need eleven groups of code, plus new headers and board code. The thread
  switch and the interrupt entry are medium; the other nine are small.
- The final link is not in the released source. Since task 1.5a our board does it, and the
  image links with every missing function as a stub.

## Stubs

What is real and what is a stub since task 1.5a ([ADR 0014](../decisions/0014-stubs-and-link.md)).
A stub prints its own name and stops. CI compares this table with the linked image
(`symbian/qemu/baseport/virt/run.py --check-map`), so it must change when a stub becomes real. The
groups are those of the function tables below.

| Function | File | Group |
| --- | --- | --- |
| `KPrintf` | `symbian/qemu/baseport/virt/standin.cpp` | board |

`KPrintf` prints debug messages. Nothing calls it as long as `KDebugNum` says that no kind
of message is on, which is always the case for now. `run.py nktest` has the real one, which
is part of Symbian's test program (`kprintf.cpp`). The full kernel brings another one in
Phase 3.

**Real**

- `nkern/`: everything in the six shared files.
- `nkern/aarch64/ncglob.cpp`: `TheScheduler` and `BTraceData`.
- `nkern/aarch64/nk_entry.S`: `_E32Startup`.
- `nkern/aarch64/vectors.S`: the exception vectors. An interrupt in the kernel goes to the
  board's handler (task 2.4). Everything else is fatal for now, and `run.py crash` checks the
  reports (task 2.2).
- `NKern::Init0`, which has nothing to do yet, and `AArch64::SetIrqHandler` (task 2.4).
- `NKIdle`: the core sleeps until the next interrupt (task 2.7).
- `nkern/aarch64/ncthrd.cpp` and `ncthrd.S`: thread creation and exit (task 2.5).
  `NThreadBase::SetEntry` is left out, because nothing calls it.
- `BTrace::Out` and `BTrace::OutX`: threads and fast mutexes call them in the debug build
  (tasks 2.5, 2.6). `BTrace::OutBig`: the test program's `KPrintf` calls it (task 3.4b).
- `NKern::FastCounter`: the low half of `CNTVCT_EL0` (task 3.4b).
- `symbian/qemu/baseport/virt/interrupt.cpp`, `timer.cpp` and `tick.cpp`: the interrupt controller,
  the timer, and the interrupt that calls `NTimerQ::Tick` (tasks 2.3, 2.4).
- `common/aarch64/atomics.cpp`: the atomic and bit functions that the nanokernel calls, checked
  by `run.py selftest` (task 2.1). The memory functions are Symbian's own, in `common/mem.cpp`.
- `nkern/aarch64/ncsched.cpp` and `ncsched.S`: interrupts off and on, the kernel lock
  (task 2.1), the thread switch, and `NKern::CurrentContext` (task 2.6).
- `symbian/qemu/baseport/virt/`: `HwInit0`, `KernelMain`, `NKFault`, `ExcFault`, `KDebugNum` and `KCrazySchedulerEnabled`.

**Missing from the interrupt entry.** Nothing reports it, because no stub is involved:
interrupts in user mode, and the callbacks on the way back there. Phase 3. The trace records
at the start and end of an interrupt are in `ncsched.cpp` since task 2.7.

**Missing from tracing.** The functions marked "Later" and "Test" in group 8, such as
`BTrace::SetFilter` and `BTrace::OutN`. Nothing in the image calls them.

The image is the Phase 2 demo: two threads take turns, by semaphore and by timer. It does not
reach the stub.

**Missing from the thread switch.** No stub reports these either:

- switching the address space (`iProcessHandler`): Phase 3. A thread that asks for it stops
  the system.
- the CPU time of each thread (`MONITOR_THREAD_CPU_TIME`).

## What the standalone build is made of

Three libraries. The board's own `nktest.mmp` linked them, and it is not in the release. Ours is
`symbian/qemu/baseport/virt/nktest/nktest.mmp` (task 3.4b).

| Library | Defined in | Contents |
| --- | --- | --- |
| `nk_exe` | `nkern/nk_exe.mmp` | Only the entry code |
| `nkern` | `nkern/nkern_sa.mmp`, which includes `nkern/nkern.mmp` | The nanokernel |
| `nktest_lib` | `nktest_lib.mmp` (test program) | The tests, including `KernelMain` |

### Source files

| Part | Shared | ARM | x86 | win32 | AArch64 |
| --- | --- | --- | --- | --- | --- |
| `nk_exe` | none | `nk_entry.cia` | `nk_entry.cpp`, `nk_entry.cia` | `nk_entry.cpp`, which does not exist | `nk_entry.S` |
| `nkern` | `nkern.cpp`, `nklib.cpp`, `nkerns.cpp`, `sched.cpp`, `dfcs.cpp`, `nk_timer.cpp` | `vectors.cia`, `ncsched.cpp`, `ncsched.cia`, `nctimer.cia`, `ncutilf.cia`, `nklib.cia`, `ncutils.cia`, `ncutils.cpp`, `ncthrd.cpp`, `ncglob.cpp` | `ncsched.cia`, `ncthrd.cia`, `ncutilf.cia`, `ncutils.cia`, `vectors.cia`, `ncsched.cpp`, `nctimer.cpp`, `ncutilf.cpp`, `ncutils.cpp`, `vectors.cpp`, `ncthrd.cpp`, `ncglob.cpp` | `vectors.cpp`, `ncsched.cpp`, `nctimer.cpp`, `ncutilf.cpp`, `ncutils.cpp`, `ncthrd.cpp`, `ncglob.cpp` | `vectors.S`, `ncsched.S`, `ncthrd.S`, `ncsched.cpp`, `ncutils.cpp`, `ncthrd.cpp`, `ncglob.cpp` |
| Atomics, in `nkern` | none | `common/arm/atomics.cia` | `common/x86/atomics.cia` (GCC), `common/win32/atomics.cpp` (Visual C++) | `common/win32/atomics.cpp` | `common/aarch64/atomics.cpp` |
| Memory functions | none | `common/arm/cmem.cia`, in `nktest_lib` | `common/x86/cmem.cia`, in `nkern_sa.mmp` (GCC) and in `nktest_lib` | none | `common/mem.cpp`, in `nkern_sa.mmp` |
| Compiler helpers, in `nktest_lib` | none | `common/arm/cgcchelp.cpp` and `cgcchelp.cia` (GCC), or `common/arm/armcchlp.cpp` and `armcchlp.cia` (RVCT) | none | none | none |
| Test program | `init.cpp`, `kprintf.cpp`, `tlsf.cpp`, `nkutils.cpp`, `diag.cpp`, `main.cpp`, `testutils.cpp`, `threadbasic.cpp`, `fastsem.cpp`, `fastmutex.cpp`, `debug.cpp`, `testipi.cpp`, `testdfc.cpp`, `fastbuf.cpp`, `benchmark.cpp`, `rwspinlock.cpp`, `tiedevents.cpp` | `arm/armutils.cpp`, `arm/armutils.cia` | `x86/x86utils.cpp`, `x86/x86utils.cia` | stops with "Not yet implemented" | `aarch64/aarch64utils.cpp` |

On AArch64 the test program builds only `init.cpp`, `kprintf.cpp`, `tlsf.cpp`, `nkutils.cpp`,
`main.cpp`, `testutils.cpp`, `fastsem.cpp`,
`threadbasic.cpp`, `fastmutex.cpp` and `debug.cpp` so far. The rest is task 3.4d.

x86 `nctimer.cpp` and `ncutilf.cia`, and win32 `nctimer.cpp`, contain no code.

Not in the standalone build: `nk_old.cpp` (used by `ekern.mmp`), `nk_mon.cpp` and
`ncmonitor.*` (used by `exmoncommon.mmp`), and `nirqx.cpp` in the test folder (unused).

### Build include files

| File | What it does |
| --- | --- |
| `nkern/nkern_int.mmh` | Include paths for the nanokernel: `include`, `include/nkern`, `include/nkern/<processor>`, `include/kernel/<processor>`, and the board's |
| `nkern/nkern_ext.mmh` | The same for code that uses the nanokernel, such as the test program |
| `variant.mmh` | From the board; see below |

### Headers

Taken from the compiler's own include lists.

| Used by | Headers |
| --- | --- |
| Shared files, in `include/` | `cpudefs.h`, `e32atomics.h`, `e32btrace.h`, `e32capability.h`, `e32cmn.h`, `e32cmn.inl`, `e32cmn_private.h`, `e32const.h`, `e32const_private.h`, `e32def.h`, `e32def_private.h`, `e32des8.h`, `e32des8_private.h`, `e32err.h`, `e32lang.h`, `e32reg.h` |
| Shared files, in `include/nkern/` | `dfcs.h`, `nk_cpu.h`, `nk_priv.h`, `nk_trace.h`, `nkern.h`, `nklib.h` |
| Processor files, both | `nk_plat.h`, `e32event.h`, `e32event_private.h`, `e32hal.h`, `e32ldr.h`, `e32ldr_private.h`, `e32lmsg.h`, `e32panic.h`, `e32power.h`, `e32property.h`, `e32shbuf_priv.h`, `e32shbufcmn.h`, `u32hal.h`, `u32property.h`, `u32std.h` |
| ARM only | `arm_vfp.h`, `e32cia.h`, `include/kernel/arm/arm.h`, `include/kernel/arm/arm_types.h`, `include/kernel/kernboot.h`, `include/nkern/arm/entry.h`, `include/nkern/emievents.h`, `include/nkern/highrestimer.h`, `common/common.h`, `common/arm/atomic_ops.h`, `atomic_32_v6.h`, `atomic_64_v6_v5.h`, `atomic_8_16_32_irq.h` |
| x86 only | `gcc.h`, `include/kernel/x86/x86.h`, `include/kernel/x86/x86boot.h`, `nkern/x86/vectors.h`, `nwdl.h`, `win32crt.h`, `x86hlp.inl`, `x86hlp_gcc.inl`, `common/common.h`, `common/x86/atomic_skeleton.h` |
| Test program | `diag.h`, `interrupts.h`, `nkutils.h`, `utils.h` |

Which ARM atomics headers are used depends on the ARM version chosen. The list above is
for the ARMv6 settings of the trial run.

## The assembly switches

Each processor's `nk_plat.h` chooses assembly or shared C++. ARM defines all of these.
x86 has the same lines commented out, or does not have them.

| Switch | ARM | Covers | AArch64 |
| --- | --- | --- | --- |
| `__SCHEDULER_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:32` | Ready list, DFC queueing, request signals | Undefined |
| `__DFC_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:33` | DFCs | Undefined |
| `__MSTIM_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:34` | Timers | Undefined |
| `__PRI_LIST_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:35` | Priority lists | Undefined |
| `__FAST_SEM_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:36` | Fast semaphores | Undefined |
| `__FAST_MUTEX_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:37` | Fast mutexes and the system lock | Undefined |
| `__USER_CONTEXT_TYPE_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:38` | `NThread::UserContextType`, ARM files only | Undefined |
| `__CLIENT_REQUEST_MACHINE_CODED__` | `include/nkern/arm/nk_plat.h:39` | Code in `kernel/`, outside the nanokernel | Undefined |
| `__SRATIO_MACHINE_CODED__` | `include/nkern/nk_cpu.h:691` | `SRatio` arithmetic | Undefined |

`__MINIMUM_MACHINE_CODE__` does not control these. It covers memory, descriptor and
similar code outside the nanokernel (`include/cpudefs.h:214` and `239`).

## Functions, one row each

The "Needed" column:

| Value | Meaning |
| --- | --- |
| **Link, threads** | The link fails without it, and it must really work before two threads can run |
| **Link** | The link fails without it. A stub or an empty body is enough for two threads |
| **Threads** | Nothing in the shared files names it, but two threads cannot run without it |
| **Test** | Only the test program needs it |
| **Later** | Not needed in Phases 1 and 2, or only by the full kernel or by debugging tools |
| **No** | Never needed on AArch64: the shared C++ does it, or it exists for 32-bit ARM or x86 only |

"Two threads" means two nanokernel threads that switch on a semaphore and on a timer
interrupt, with no user mode.

Sizes: **S** is under about 100 lines, **M** 100 to 400, **L** more than 400. They count
only the AArch64 code needed for two threads, and they are estimates.

### Group 1: thread switch — size M

ARM and x86 write the whole of `Reschedule` in assembly. win32 has a C++ version of the
choice of thread (`SelectThread`, `nkern/win32/ncsched.cpp:32`). If AArch64 uses C++ for
that part, only the register save and restore needs assembly.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `TScheduler::Reschedule` | Runs waiting DFCs, picks the next thread, and swaps stacks and registers. Enters with the kernel locked; returns with it unlocked and interrupts off | `ncsched.cia:1442` | `ncsched.cia:56` | Link, threads |
| `TScheduler::YieldTo` | Switches straight to the holder of a fast mutex. x86 sets the reschedule flag and calls `Reschedule` | `ncsched.cia:1329` | `ncsched.cia:33` | Link, threads |
| `NKern::SchedulerHooks` | Returns the range of code that the hooks change, so that a debugger can make it writable | `ncsched.cia:1990` | none | Later |
| `NKern::InsertSchedulerHooks` | Changes that code to call a function on every thread switch | `ncsched.cia:2017` | none | Later |
| `NKern::RemoveSchedulerHooks` | Puts the code back | `ncsched.cia:2059` | none | Later |
| `NKern::SetRescheduleCallback` | Sets the function to call | `ncsched.cia:2094` | none | Later |

### Group 2: interrupts off and on, kernel lock — size S

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `NKern::DisableAllInterrupts` | Turns interrupts off and returns the old state | `ncsched.cia:2148` | `ncsched.cia:285` | Link, threads |
| `NKern::EnableAllInterrupts` | Turns interrupts on | `ncsched.cia:2168` | `ncsched.cia:315` | Link, threads |
| `NKern::RestoreInterrupts` | Puts back a saved interrupt state | `ncsched.cia:2190` | `ncsched.cia:299` | Link, threads |
| `NKern::DisableInterrupts` | Turns interrupts off down to a level. One caller found, a serial driver | `ncsched.cia:2120` | `ncsched.cia:267` | Later |
| `NKern::Lock` | Stops preemption by adding one to `iKernCSLocked` | `ncsched.cia:2243` | `ncsched.cia:350` | Link, threads |
| `NKern::LockC` | The same, and returns the current thread | `ncsched.cia:2261` | `ncsched.cia:362` | Link, threads |
| `NKern::Unlock` | Allows preemption again, and calls `Reschedule` if one is waiting | `ncsched.cia:2213` | `ncsched.cia:328` | Link, threads |
| `NKern::PreemptionPoint` | If the kernel is locked exactly once, runs waiting DFCs and any waiting reschedule. Called by `NKern::FMFlash` | `ncsched.cia:2287` | `ncsched.cia:377` | Link, threads |
| `NKern::CurrentContext` | Says whether the code is running in a thread, a DFC or an interrupt | `ncsched.cia:2323` | `vectors.cpp:142` | Test |

win32 has its own version of each (`nkern/win32/ncsched.cpp:561` to `715`).

### Group 3: thread creation and exit — size S

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `NThread::Create` | Builds a new thread's first stack frame, so that `Reschedule` can switch to it | `ncthrd.cpp:39` | `ncthrd.cpp:41` | Link, threads |
| `__StartThread` | First code of a new thread: calls its function, then `NKern::Exit` | `ncutils.cia:211` | `ncthrd.cia:24` | Threads |
| `__DoForcedExit` | First code of a killed thread: turns interrupts on, locks the kernel, and calls `NThreadBase::Exit` | `ncutils.cia:224` | `ncthrd.cia:40` | Later |
| `NThreadBase::ForceExit` | Changes a killed thread's saved address to `__DoForcedExit` | `ncthrd.cpp:162` | `ncthrd.cpp:84` | Link |
| `NThreadBase::OnKill` | Saves the user context type when a thread is killed. Empty on x86 | `ncthrd.cpp:117` | `ncthrd.cpp:24` | Link |
| `NThreadBase::OnExit` | The same when a thread exits. Empty on x86 | `ncthrd.cpp:155` | `ncthrd.cpp:29` | Link |
| `NThreadBase::SetEntry` | Changes the function of a thread that has not started. No callers found | `ncthrd.cpp:33` | `ncthrd.cpp:34` | Later |
| `initialiseState` | Sets the processor mode, with interrupts off | `ncutils.cia:200` | none | No: startup code sets EL1 |

win32: `nkern/win32/ncthrd.cpp:379` (`Create`), `608` (`ForceExit`), `616` (`OnExit`),
`620` (`OnKill`).

### Group 4: globals and first setup — size S

| Name | What it is | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `TheScheduler` | The scheduler's data | `ncglob.cpp:35` | `ncglob.cpp:33` | Link, threads |
| `BTraceData` | The trace system's data | `ncglob.cpp:37` | `ncglob.cpp:35` | Link |
| `NKern::Init0` | First setup call, made by the board. ARM records where to save registers at a crash; x86 starts floating point; win32 does nothing | `ncutils.cpp:37` | `ncutils.cpp:254` | Threads |
| `ArmInterruptInfo` | Interrupt handlers, nesting count and idle handler | `ncglob.cpp:21` | none | Threads, as an AArch64 version |
| `X86_IrqStack` | The interrupt stack | none | `ncglob.cpp:22` | Threads, as an AArch64 version |
| `X86_IrqHandler` | The board's interrupt handler | none | `ncglob.cpp:24` | No: x86 form of `ArmInterruptInfo` |
| `X86_IrqNestCount` | Interrupt nesting count | none | `ncglob.cpp:25` | No: x86 form of `ArmInterruptInfo` |
| `CpuIdleHandler` | Idle handler | none | `ncglob.cpp:26` | No: x86 form of `ArmInterruptInfo` |
| `ArmRegs` | Registers saved at a crash | `ncutils.cpp:22` | none | Later |
| `X86_Regs` | The same | none | `ncglob.cpp:23` | Later |
| `Arm::VfpThread` | The thread whose floating point state is loaded | `ncglob.cpp:25` | none | Later |
| `Arm::DefaultDomainAccess` | Memory domains | `ncglob.cpp:28` | none | No: 32-bit ARM only |
| `Arm::DefaultCoprocessorAccess` | Coprocessor access for new threads | `ncglob.cpp:32` | none | No: 32-bit ARM only |
| `DefaultCoprocessorState` | Floating point state for new threads | none | `ncglob.cpp:29` | Later |
| `X86_TSS_Ptr` | x86 task segment | none | `ncglob.cpp:27` | No: x86 only |
| `X86_UseGlobalPTEs` | x86 page table option | none | `ncglob.cpp:28` | No: x86 only |
| `X86::DefaultCR0` | x86 control register for new threads | none | `ncglob.cpp:31` | No: x86 only |

win32 keeps `TheScheduler` and `BTraceData` in `nkern/win32/ncglob.cpp:20` and `29`.

### Group 5: interrupt entry — size M

A timer interrupt needs an exception vector table, a stack for interrupts, a nesting count
and a call to `Reschedule` on the way out. The GIC driver is the board's job and is not
counted here.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__ArmVectorIrq` | Interrupt entry and exit. Calls the board's handler, then reschedules if needed | `vectors.cia:348` | none | Threads |
| `__X86VectorIrq` | The same on x86 | none | `vectors.cia:297` | No: x86 form of the row above |
| `Arm::SetIrqHandler` | The board registers its interrupt handler | `ncutils.cpp:63` | none | Threads |
| `X86::SetIrqHandler` | The same on x86 | none | `vectors.cpp:58` | No: x86 form of the row above |
| `Arm::Init1Interrupts` | Sets the processor mode, with interrupts off | `ncutils.cpp:103` | none | No: AArch64 starts that way |
| `X86::Init1Interrupts` | Fills the x86 interrupt table | none | `vectors.cpp:95` | No: x86 only. AArch64 sets `VBAR_EL1` in `nk_entry.S` |
| `X86::IrqStackTop` | Address of the interrupt stack's top | none | `vectors.cpp:68` | Later |
| `IrqReturnAddress` | Address of the stack slot that holds the interrupted address, for profiling | `ncutils.cpp:43` | none | Later |
| `X86::IrqReturnAddress` | The same on x86 | none | `vectors.cia:578` | Later |
| `__ArmVectorIrqPostambleNoResched` | Interrupt exit without a reschedule, for another system running beside this one | `vectors.cia:453` | none | Later |
| `__ArmVectorFiq` | Fast interrupt entry | `vectors.cia:468` | none | Later |
| `__ArmVectorFiqPostambleNoResched` | The same for fast interrupts | `vectors.cia:552` | none | Later |
| `Arm::SetFiqHandler` | The board registers its fast interrupt handler | `ncutils.cpp:82` | none | Later |
| `CheckLockState` | Debug check on return to user mode: kernel unlocked, no fast mutex held | `vectors.cia:39` | none | Later |
| `check_lock_state` | The same on x86 | none | `vectors.cia:42` | Later |
| `CallUserModeCallbacks` | Runs callbacks queued for a thread returning to user mode | `vectors.cia:61` | none | Later |

### Group 6: exceptions and system calls — size S

For two threads, every exception can go to one handler that prints the registers and
stops. System calls come with user mode in Phase 2.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__ArmVectorAbortData` | Memory access fault. Also holds the shared exception path | `vectors.cia:567` | none | Later; print and stop first |
| `__ArmVectorAbortPrefetch` | Fault on fetching an instruction | `vectors.cia:760` | none | Later; print and stop first |
| `__ArmVectorUndef` | Undefined instruction | `vectors.cia:776` | none | Later; print and stop first |
| `__X86VectorExc` | All x86 exceptions | none | `vectors.cia:398` | No: x86 form of the three above |
| `__X86ExcFault` | Passes an x86 exception to `ExcFault` | none | `vectors.cpp:152` | No: x86 only |
| `__ArmVectorSwi` | System call entry, fast and slow | `vectors.cia:136` | none | Later |
| `__X86Vector20` | Fast system call entry | none | `vectors.cia:75` | No: x86 form of the row above |
| `__X86Vector21` | Slow system call entry | none | `vectors.cia:183` | No: x86 form of the row above |
| `__ArmVectorReset` | Reset vector. Stops with a fault | `ncutils.cpp:114` | none | No: 32-bit ARM only |
| `__ArmVectorReserved` | Reserved vector. Stops with a fault | `ncutils.cpp:123` | none | No: 32-bit ARM only |
| `SetTrapGate` | Fills an x86 table entry | none | `vectors.cpp:74` | No: x86 only |
| `SetInterruptGate` | Fills an x86 table entry | none | `vectors.cpp:80` | No: x86 only |
| `SetTssDescriptor` | Fills an x86 table entry | none | `vectors.cpp:86` | No: x86 only |
| `get_cr0` | Reads an x86 register | none | `vectors.cia:586` | No: x86 only |
| `get_cr3` | Reads an x86 register | none | `vectors.cia:592` | No: x86 only |
| `get_esp` | Reads an x86 register | none | `vectors.cia:598` | No: x86 only |
| `__lidt` | Loads the x86 interrupt table | none | `vectors.cia:604` | No: x86 only |

win32 has only `Dispatch` (`nkern/win32/vectors.cpp:31`).

### Group 7: idle, faults and crash state — size S

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `NKIdle` | Sleeps until the next interrupt; `wfi` on AArch64. Called by `NKern::Idle` (`nkern/dfcs.cpp:371`) | not in nkern: `kernel/arm/cinit.cpp:25` | `ncutils.cia:26` | Link, threads |
| `NKFault` | Reports a failed check and stops | not in nkern: board | not in nkern: board | Link |
| `ExcFault` | Reports an exception and stops | not in nkern: board | not in nkern: board | Link |
| `NKCrashHandler` | Called by `NotifyCrash` before and after saving state | not in nkern: board | not in nkern: board | Later |
| `NKern::NotifyCrash` | Saves all registers and calls the crash handler. Does not return | `ncutils.cia:255` | `ncutils.cia:59` | Later |
| `DumpExcInfo` | Prints an exception's registers | `ncthrd.cpp:168` | `ncthrd.cpp:91` | Later |
| `DumpFullRegSet` | Prints every register | `ncthrd.cpp:179` | none | Later |
| `Arm::SaveState` | Saves all registers, including each mode's own | `ncutils.cia:638` | none | Later |
| `Arm::UpdateState` | Adds an exception's registers to the saved state | `ncutils.cia:875` | none | Later |
| `Arm::Reg` | Finds one register in the saved state | `ncutils.cia:927` | none | Later |
| `Arm::RestoreState` | Meant to load a saved state. Empty in the released source | `ncutils.cia:980` | none | Later |
| `Arm::SetIdleHandler` | The board registers a handler that idle time calls | `ncutils.cpp:95` | none | Later |
| `NKern::CpuIdleHandler` | Returns that handler | `ncutils.cpp:182` | `ncutils.cpp:249` | Later |

### Group 8: tracing — size S

BTrace writes events to a buffer when a category is on. All categories start off. x86 has
these in plain C++, which AArch64 can copy with two changes: wider pointers, and
`__builtin_return_address(0)` for the caller's address. x86 reads that address from the
stack beside the first argument, which does not work on AArch64.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `BTrace::Out` | Writes a trace record, if its category is on | `ncutils.cia:311` | `ncutils.cpp:42` | Link |
| `BTrace::OutX` | The same, adding which thread or interrupt was running | `ncutils.cia:352` | `ncutils.cpp:52` | Link, debug build |
| `BTrace::OutN` | A record with a block of data | `ncutils.cia:326` | `ncutils.cpp:63` | Later |
| `BTrace::OutNX` | The same, with the context | `ncutils.cia:378` | `ncutils.cpp:85` | Later |
| `BTrace::OutBig` | A record split into several parts | `ncutils.cia:414` | `ncutils.cpp:108` | Test |
| `BTrace::OutFiltered` | A record, if its secondary filter allows it | `ncutils.cia:532` | `ncutils.cpp:118` | Later |
| `BTrace::OutFilteredX` | The same, with the context | `ncutils.cia:537` | `ncutils.cpp:130` | Later |
| `BTrace::OutFilteredN` | A filtered record with data | `ncutils.cia:562` | `ncutils.cpp:143` | Later |
| `BTrace::OutFilteredNX` | The same, with the context | `ncutils.cia:567` | `ncutils.cpp:167` | Later |
| `BTrace::OutFilteredBig` | A filtered record in parts | `ncutils.cia:601` | `ncutils.cpp:192` | Later |
| `BTrace::OutFilteredPcFormatBig` | Not written for the kernel: returns 0 | `ncutils.cia:627` | `ncutils.cpp:204` | Later |
| `BTrace::SetHandlers` | Installs a trace handler | `ncutils.cpp:139` | `ncutils.cpp:216` | Later |
| `BTrace::SetFilter` | Turns a category on or off | `ncutils.cpp:155` | `ncutils.cpp:231` | Later |
| `BTraceDefaultControl` | Does nothing; used when no handler is set | `ncutils.cpp:133` | `ncutils.cpp:210` | Later |
| `DBTraceFilter2::Check` | Looks an ID up in the secondary filter. C++ version in `kernel/sbtrace.cpp:529` | `ncutils.cia:440` | none | Later |
| `SBTraceData::CheckFilter2` | The same for the whole filter. C++ version in `kernel/sbtrace.cpp:753` | `ncutils.cia:464` | none | Later |
| `BtraceFastMutexHolder` | Traces the holder of a fast mutex | `ncsched.cia:2443` | none | Later |
| `ContextId` | Returns the current context for a record | none | `ncutils.cpp:27` | Link, debug build: `OutX` uses it |

win32: the same set in `nkern/win32/ncutils.cpp:24` to `228`.

### Group 9: atomics and bit functions — size S

`common/arm/atomics.cia` supplies the 164 functions of `include/e32atomics.h`. 156 of them
are atomics: 39 for each of 8, 16, 32 and 64 bits. Clang's built-in atomics can supply all
of them on AArch64. **These rows are per family, not per function.** The bodies come from
macros in `common/arm/atomic_ops.h` and in `common/x86/atomic_skeleton.h`.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__e32_atomic_load_acq*` | Reads | `common/arm/atomics.cia` | `common/x86/atomics.cia` | Test: 32 |
| `__e32_atomic_store_*` (`rel`, `ord`) | Writes | same | same | Test: `rel32`, `ord32` |
| `__e32_atomic_swp_*` (`rlx`, `acq`, `rel`, `ord`) | Swaps in a value | same | same | Link, threads: `__e32_atomic_swp_ord8` and `__e32_atomic_swp_ord64`. On 32-bit, pointers use `__e32_atomic_swp_ord32` instead |
| `__e32_atomic_cas_*` (four orders) | Writes if the old value matches | same | same | Later |
| `__e32_atomic_add_*` (four orders) | Adds | same | same | Link, threads: `__e32_atomic_add_ord32`. Test: the other three orders at 32 bits |
| `__e32_atomic_and_*` (four orders) | Bitwise and | same | same | Later |
| `__e32_atomic_ior_*` (four orders) | Bitwise or | same | same | Later |
| `__e32_atomic_xor_*` (four orders) | Bitwise exclusive or | same | same | Later |
| `__e32_atomic_axo_*` (four orders) | And, then exclusive or | same | same | Later |
| `__e32_atomic_tau_*` (four orders) | Adds one of two values, by unsigned comparison | same | same | Later |
| `__e32_atomic_tas_*` (four orders) | The same, by signed comparison | same | same | Test: `ord32` |
| `__e32_memory_barrier` | Orders memory accesses | `common/arm/atomics.cia:75` | `common/x86/atomics.cia:103` | Test |
| `__e32_io_completion_barrier` | Waits until earlier accesses are finished | `common/arm/atomics.cia:85` | `common/x86/atomics.cia:115` | Test |
| `__e32_find_ms1_32` | Highest set bit | `common/arm/atomics.cia:110` | `common/x86/atomics.cia:130` | Link, threads |
| `__e32_find_ls1_32` | Lowest set bit | `common/arm/atomics.cia:147` | `common/x86/atomics.cia:146` | Link, threads |
| `__e32_bit_count_32` | Number of set bits | `common/arm/atomics.cia:185` | `common/x86/atomics.cia:161` | Later |
| `__e32_find_ms1_64` | Highest set bit. Picks the highest ready priority | `common/arm/atomics.cia:213` | `common/x86/atomics.cia:194` | Link, threads |
| `__e32_find_ls1_64` | Lowest set bit | `common/arm/atomics.cia:255` | `common/x86/atomics.cia:214` | Later |
| `__e32_bit_count_64` | Number of set bits | `common/arm/atomics.cia:301` | `common/x86/atomics.cia:233` | Later |

### Group 10: memory functions and compiler helpers — size S

Shared C++ versions exist in `common/mem.cpp`. ARM and x86 do not use them in the standalone
build; AArch64 does. Clang may also call `memcpy` and `memset` by itself.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `memclr` | Fills with zeros | `common/arm/cmem.cia:55` | `common/x86/cmem.cia:183` | Link, threads |
| `memset` | Fills with a value. Clang calls it for our `KernelMain` | `common/arm/cmem.cia:63` | `common/x86/cmem.cia:137` | Link, threads |
| `memcpy` | Copies | `common/arm/cmem.cia:296` | `common/x86/cmem.cia:95` | Test |
| `memmove` | Copies, even if the blocks overlap | `common/arm/cmem.cia:287` | `common/x86/cmem.cia:26` | Later |
| `wordmove` | Copies whole words. `NThread::Create` uses it for a parameter block | `common/arm/cmem.cia:204` | `common/x86/cmem.cia:104` | Threads |
| `memcompare` | Compares | `common/arm/cmem.cia:939` | `common/x86/cmem.cia:229` | Later |
| `__division_by_zero` | Called on division by zero | `common/arm/cgcchelp.cpp:24` | none | No: 32-bit ARM helper |
| `__cxa_pure_virtual` | Called for a missing virtual function | `common/arm/cgcchelp.cpp:30` | none | Later |
| `__udivdi3` | 64-bit division. The x86 trial build asks for it | `common/arm/cgcchelp.cia` | none | No: AArch64 has the instruction |

`common/arm/cgcchelp.cia` holds more 32-bit arithmetic helpers: `__divsi3`, `__modsi3`,
`__udivsi3`, `__umodsi3`, `__divdi3`, `__moddi3`, `__umoddi3`, `__udivmoddi4`, `__muldi3`,
`__negdi2`, `__ashrdi3`, `__ashldi3`, `__lshrdi3`, `__cmpdi2`, `__ucmpdi2`. AArch64 needs
none of them. `armcchlp.*` does the same job for Arm's old compiler.

### Group 11: entry code — size S

Written in task 1.5a. The board's own start-up, `symbian/qemu/baseport/virt/start.S`, runs first.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `_E32Startup` | First code after the bootstrap: stores the ROM and super page addresses, calls `HwInit0`, runs C++ constructors, then calls `KernelMain`. On x86 and RVCT it only jumps to the row below | `nk_entry.cia:49` (GCC), `nk_entry.cia:97` (RVCT) | `nk_entry.cia:25` | Threads |
| `_E32Startup_Body` | The C++ part of it | `nk_entry.cia:108` (RVCT) | `nk_entry.cpp:47` | Threads, joined with the row above |
| `atexit` | Empty; the C++ runtime header asks for it | none | `nk_entry.cpp:36` | Later |
| `__record_needed_destruction` | Empty; keeps RVCT happy | `nk_entry.cia:89` | none | No: old compiler only |
| `__aeabi_atexit` | Empty; keeps RVCT happy | `nk_entry.cia:93` | none | No: old compiler only |
| `__dso_handle` | A symbol C++ start code may name | `nk_entry.cia:92` | none | Later |

### Group 12: replaced by shared C++ — size none

ARM has assembly for these. AArch64 uses the shared C++ and writes nothing. x86 already
does.

| Function | What it does | ARM | Shared C++ | Needed |
| --- | --- | --- | --- | --- |
| `NFastMutex::Wait` | Takes a fast mutex | `ncsched.cia:1048` | `nkern/nkern.cpp:66` | No |
| `NFastMutex::Signal` | Releases it | `ncsched.cia:982` | `nkern/nkern.cpp:102` | No |
| `NKern::FMWait` | Takes a fast mutex, from a thread | `ncsched.cia:1237` | `nkern/nkern.cpp:142` | No |
| `NKern::FMSignal` | Releases it | `ncsched.cia:1127` | `nkern/nkern.cpp:160` | No |
| `NKern::FMFlash` | Releases and takes it again if someone waits | `ncsched.cia:2389` | `nkern/nkern.cpp:226` | No |
| `NKern::LockSystem` | Takes the system lock | `ncsched.cia:1212` | `nkern/nkern.cpp:183` | No |
| `NKern::UnlockSystem` | Releases the system lock | `ncsched.cia:1110` | `nkern/nkern.cpp:199` | No |
| `NKern::FlashSystem` | Releases and takes it again if someone waits | `ncsched.cia:2365` | `nkern/nkern.cpp:273` | No |
| `NFastSemaphore::Wait` | Waits on a semaphore | `ncsched.cia:287` | `nkern/nkern.cpp:330` | No |
| `NFastSemaphore::Signal` | Signals it once | `ncsched.cia:520` | `nkern/nkern.cpp:363` | No |
| `NFastSemaphore::SignalN` | Signals it several times | `ncsched.cia:382` | `nkern/nkern.cpp:383` | No |
| `NFastSemaphore::Reset` | Sets the count to zero | `ncsched.cia:418` | `nkern/nkern.cpp:405` | No |
| `NFastSemaphore::WaitCancel` | Stops a wait | `ncsched.cia:398` | `nkern/nkern.cpp:426` | No |
| `NKern::WaitForAnyRequest` | Waits on the thread's own semaphore | `ncsched.cia:320` | `nkern/nkern.cpp:442` | No |
| `NKern::ThreadRequestSignal` | Signals a thread's own semaphore. Two forms | `ncutilf.cia:35`, `ncutilf.cia:65` | `nkern/nkern.cpp:1456`, `nkern/nkern.cpp:1480` | No |
| `NThreadBase::CheckSuspendThenReady` | Makes a thread ready unless it is suspended | `ncsched.cia:546` | `nkern/nkern.cpp:607` | No |
| `NThreadBase::Ready` | Makes a thread ready | `ncsched.cia:570` | `nkern/nkern.cpp:626` | No |
| `NThreadBase::DoReady` | Puts it on the ready list | `ncsched.cia:613` | `nkern/nkern.cpp:652` | No |
| `TPriListBase::HighestPriority` | Highest priority in a list | `ncutils.cia:41` | `nkern/nkern.cpp:2062` | No |
| `TPriListBase::First` | First entry at that priority | `ncutils.cia:85` | `nkern/nkern.cpp:2077` | No |
| `TPriListBase::Add` | Adds an entry | `ncutils.cia:125` | `nkern/nkern.cpp:2088` | No |
| `TPriListBase::Remove` | Removes an entry | `ncsched.cia:495` | `nkern/nkern.cpp:2111` | No |
| `TPriListBase::ChangePriority` | Moves an entry | `ncutils.cia:154` | `nkern/nkern.cpp:2136` | No |
| `TScheduler::Remove` | Takes a thread off the ready list | `ncsched.cia:445` | `nkern/sched.cpp:69` | No |
| `TScheduler::QueueDfcs` | Runs IDFCs and passes DFCs to their threads | `ncsched.cia:678` | `nkern/dfcs.cpp:380` | No |
| `TDfcQue::ThreadFunction` | Main loop of a DFC thread | `ncsched.cia:121` | `nkern/dfcs.cpp:184` | No |
| `TDfc::Add` | Queues a DFC from an interrupt | `ncsched.cia:805` | `nkern/dfcs.cpp:104` | No |
| `TDfc::RawAdd` | The same, without checks | `ncsched.cia:832` | `nkern/dfcs.cpp:126` | No |
| `TDfc::DoEnque` | Queues a DFC from a thread | `ncsched.cia:917` | `nkern/dfcs.cpp:158` | No |
| `TDfc::Cancel` | Takes a DFC off its queue | `ncsched.cia:216` | `nkern/dfcs.cpp:232` | No |
| `NTimer::OneShot` | Starts a timer. Three forms | `nctimer.cia:102`, `nctimer.cia:121`, `nctimer.cia:200` | `nkern/nk_timer.cpp:50`, `nkern/nk_timer.cpp:82`, `nkern/nk_timer.cpp:120` | No |
| `NTimer::Again` | Starts it again from its last time | `nctimer.cia:73` | `nkern/nk_timer.cpp:159` | No |
| `NTimer::Cancel` | Stops it | `nctimer.cia:234` | `nkern/nk_timer.cpp:201` | No |
| `NTimerQ::Tick` | Called by the board's timer interrupt | `nctimer.cia:364` | `nkern/nk_timer.cpp:439` | No |
| `NTimerQ::IdleTime` | Ticks until the next timer | `nctimer.cia:304` | `nkern/nk_timer.cpp:511` | No |
| `NTimerQ::DfcFn` | Runs expired timers | `nctimer.cia:501` | `nkern/nk_timer.cpp:322` | No |
| `SRatio::Set` | Stores a ratio | `nklib.cia:22` | `nkern/nklib.cpp:22` | No |
| `SRatio::Reciprocal` | Inverts it | `nklib.cia:57` | `nkern/nklib.cpp:38` | No |
| `SRatio::Mult` | Multiplies by it | `nklib.cia:108` | `nkern/nklib.cpp:78` | No |
| `PanicFastSemaphoreWait` | Stops when the wrong thread waits | `ncsched.cpp:109` | none; part of the shared `Wait` | No |
| `FastMutexNestAttempt` | Stops when a thread takes two fast mutexes | `ncutils.cpp:26` | none; checks in the shared code | No |
| `FastMutexSignalError` | Stops when the wrong thread releases one | `ncutils.cpp:31` | none; checks in the shared code | No |

### Group 13: debug messages from assembly — size none

They print a line in debug builds, called from assembly. C++ code prints directly, so
AArch64 needs none of them unless its switch code wants them.

| Function | What it prints | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__DebugMsgWaitForAnyRequest` | A thread waits for a request | `ncsched.cpp:24` | `ncsched.cpp:26` | No |
| `__DebugMsgResched` | The thread switched to | `ncsched.cpp:29` | `ncsched.cpp:31` | No |
| `__DebugMsgInitSelection` | The first choice of thread | `ncsched.cpp:34` | `ncsched.cpp:36` | No |
| `__DebugMsgRR` | A round-robin switch | `ncsched.cpp:47` | `ncsched.cpp:49` | No |
| `__DebugMsgBlockedFM` | The chosen thread waits on a mutex | `ncsched.cpp:53` | `ncsched.cpp:55` | No |
| `__DebugMsgImpSysHeld` | The system lock is held | `ncsched.cpp:59` | `ncsched.cpp:61` | No |
| `__DebugMsgFMSignal` | Mutex released | `ncsched.cpp:65` | `ncsched.cpp:67` | No |
| `__DebugMsgFMWait` | Mutex taken | `ncsched.cpp:72` | `ncsched.cpp:73` | No |
| `__DebugMsgFMWaitYield` | Yield to a mutex holder | `ncsched.cpp:79` | `ncsched.cpp:79` | No |
| `__DebugMsgNKFMSignal` | `NKern` mutex released | `ncsched.cpp:84` | `ncsched.cpp:84` | No |
| `__DebugMsgNKFMWait` | `NKern` mutex taken | `ncsched.cpp:90` | `ncsched.cpp:90` | No |
| `__DebugMsgNKFMWaitYield` | `NKern` yield to a holder | `ncsched.cpp:96` | `ncsched.cpp:96` | No |
| `__DebugMsgNKFMFlash` | `NKern` mutex flashed | `ncsched.cpp:101` | none | No |

On x86 the six names from `__DebugMsgFMSignal` to `__DebugMsgNKFMWaitYield` have no leading
underscores.

### Group 14: user context, clocks and floating point — size none for now

The first ten rows read and change a stopped thread's user-mode registers, mostly for
debuggers. They return with user mode in Phase 2 or 3.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `NThread::UserContextTables` | Tables of where each register was saved | `ncthrd.cpp:636` | none | Later |
| `NThread::UserContextType` | How the thread entered the kernel | `ncthrd.cpp:657`, `ncutilf.cia:117` | none | Later |
| `RescheduledAfterInterrupt` | Whether an interrupt caused the last switch | `ncutilf.cia:93` | none | Later |
| `NThread::GetContext` | Reads registers through those tables | `ncthrd.cpp:717` | none | Later |
| `NThread::GetUserContext` | Reads the user registers | `ncthrd.cpp:765` | none | Later |
| `NThread::GetSystemContext` | Reads the kernel registers | `ncthrd.cpp:772` | none | Later |
| `NThread::SetUserContext` | Changes the user registers | `ncthrd.cpp:778` | none | Later |
| `NThread::ModifyUsp` | Changes the user stack pointer | `ncthrd.cpp:859` | none | Later |
| `NKern::ThreadGetUserContext` | Public form | `ncthrd.cpp:897` | `ncthrd.cpp:106` | Later |
| `NKern::ThreadGetSystemContext` | Public form | `ncthrd.cpp:925` | none | Later |
| `NKern::ThreadSetUserContext` | Public form | `ncthrd.cpp:950` | none | Later |
| `NKern::ThreadModifyUsp` | Public form | `ncthrd.cpp:960` | `ncthrd.cpp:428` | Later |
| `Arm::GetUserSpAndLr` | Reads the user stack pointer and link register | `ncutilf.cia:200` | none | Later |
| `Arm::SetUserSpAndLr` | Changes them | `ncutilf.cia:207` | none | Later |
| `NKern::FastCounter` | Reads a fast clock; `CNTVCT_EL0` on AArch64. x86 returns the tick count | `ncutilf.cia:483`, `ncutilf.cia:489` | `ncutilf.cpp:26` | Test |
| `NKern::FastCounterFrequency` | Its speed | `ncutilf.cia:499` | `ncutilf.cpp:34` | Later |
| `NKern::CpuTimeMeasFreq` | Clock speed used for thread CPU time | `ncutils.cpp:187` | `ncutils.cpp:259` | Later |
| `X86::Timestamp` | Reads the x86 clock | none | `ncutils.cia:20` | No: x86 only |
| `InitFpu` | Starts the x86 floating point unit and saves a clean state for new threads | none | `ncutils.cia:32` | Later, as an AArch64 version |
| `NThread::SetFpExc` | Changes a thread's floating point enable | `ncthrd.cpp:1071` | none | Later |
| `NThread::FpExc` | Reads it | `ncthrd.cpp:1092` | none | Later |
| `NThread::ModifyFpExc` | Changes some bits of it | `ncthrd.cpp:1121` | none | Later |
| `Arm::SetFpExc` | The same register, for the current thread | `ncutilf.cia:296` | none | Later |
| `Arm::FpExc` | Reads it | `ncutilf.cia:329` | none | Later |
| `Arm::ModifyFpExc` | Changes some bits of it | `ncutilf.cia:351` | none | Later |
| `Arm::FpScr` | Reads floating point status | `ncutilf.cia:390` | none | Later |
| `Arm::ModifyFpScr` | Changes it | `ncutilf.cia:412` | none | Later |
| `Arm::NeonPresent` | Whether the processor has NEON | `ncutilf.cia:435` | none | Later |
| `Arm::MmuActive` | Whether the MMU is on | `ncutilf.cia:459` | none | Later |
| `Arm::MmuTTBR0` | Address of the page tables | `ncutilf.cia:468` | none | Later |
| `NThread::Dacr` | Memory domains of a thread | `ncthrd.cpp:968` | none | No: 32-bit ARM only |
| `NThread::SetDacr` | Memory domains of a thread | `ncthrd.cpp:979` | none | No: 32-bit ARM only |
| `NThread::ModifyDacr` | Memory domains of a thread | `ncthrd.cpp:989` | none | No: 32-bit ARM only |
| `Arm::Dacr` | Memory domains now | `ncutilf.cia:215` | none | No: 32-bit ARM only |
| `Arm::SetDacr` | Memory domains now | `ncutilf.cia:221` | none | No: 32-bit ARM only |
| `Arm::ModifyDacr` | Memory domains now | `ncutilf.cia:228` | none | No: 32-bit ARM only |
| `NThread::SetCar` | Coprocessor access of a thread | `ncthrd.cpp:1003` | none | No: 32-bit ARM only |
| `NThread::Car` | Coprocessor access of a thread | `ncthrd.cpp:1024` | none | No: 32-bit ARM only |
| `NThread::ModifyCar` | Coprocessor access of a thread | `ncthrd.cpp:1053` | none | No: 32-bit ARM only |
| `Arm::SetCar` | Coprocessor access now | `ncutilf.cia:241` | none | No: 32-bit ARM only |
| `Arm::Car` | Coprocessor access now | `ncutilf.cia:258` | none | No: 32-bit ARM only |
| `Arm::ModifyCar` | Coprocessor access now | `ncutilf.cia:280` | none | No: 32-bit ARM only |
| `X86::GetCR0` | Reads an x86 register | none | `ncthrd.cia:57` | No: x86 only |
| `X86::SetCR0` | Changes it | none | `ncthrd.cia:63` | No: x86 only |
| `X86::ModifyCR0` | Changes some bits of it | none | `ncthrd.cia:70` | No: x86 only |

### Group 15: the test program's processor file — size S to M

An AArch64 version of `arm/armutils.*` and `x86/x86utils.*`. Needed only to run Symbian's
own nanokernel tests. Our own two-thread proof does not need it.

| Function | What it does | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__cpu_idle` | Waits for an interrupt | `arm/armutils.cia:34` | `x86/x86utils.cia:30` | Test |
| `__cpu_yield` | Short pause | `arm/armutils.cia:40` | `x86/x86utils.cia:36` | Test |
| `__stack_pointer` | Reads the stack pointer | `arm/armutils.cia:46` | `x86/x86utils.cia:42` | Test |
| `__cpu_status_reg` | Reads the status register | `arm/armutils.cia:52` | `x86/x86utils.cia:48` | Test |
| `__cpu_id` | Reads the processor's number | `arm/armutils.cia:58` | `x86/x86utils.cia:55` | Test |
| `__trace_cpu_num` | The same, in trace form | `arm/armutils.cia:64` | `x86/x86utils.cia:62` | Test |
| `__get_rwno_tid` | Reads a thread ID register | `arm/armutils.cia:71` | none | No: multi-core tests |
| `__get_static_data` | Reads the first word of `TheScheduler` | `arm/armutils.cia:77` | none | Later: ARM part of `benchmark.cpp` only |
| `__get_local_timer_address` | Finds the core's own timer | `arm/armutils.cia:87` | none | No: multi-core tests |
| `__get_local_timer_count` | Reads it | `arm/armutils.cia:100` | none | No: multi-core tests |
| `__set_local_timer_count` | Sets it | `arm/armutils.cia:115` | none | No: multi-core tests |
| `__swp_local_timer_count` | Swaps it | `arm/armutils.cia:130` | none | No: multi-core tests |
| `fast_counter` | 64-bit clock. No ARM version in the release | none | `x86/x86utils.cia:71` | Test |
| `norm_fast_counter` | 32-bit clock, scaled to 1 to 2 MHz | `arm/armutils.cia:146` | `x86/x86utils.cia:77` | Test |
| `fast_counter_freq` | Clock speed | `arm/armutils.cpp:48` | `x86/x86utils.cpp:46` | Test |
| `norm_fast_counter_freq` | Clock speed, 32-bit clock | `arm/armutils.cpp:53` | `x86/x86utils.cpp:51` | Test |
| `init_fast_counter` | Measures the speed at the start | `arm/armutils.cpp:58` | `x86/x86utils.cpp:56` | Test |
| `__microseconds_to_fast_counter` | Converts a time | `arm/armutils.cpp:75` | `x86/x86utils.cpp:73` | Test |
| `__microseconds_to_norm_fast_counter` | Converts a time | `arm/armutils.cpp:85` | `x86/x86utils.cpp:83` | Test |
| `nfcfspin` | Waits in a loop, 32-bit clock | `arm/armutils.cpp:95` | `x86/x86utils.cia:85` | Test |
| `fcfspin` | Waits in a loop, 64-bit clock | `arm/armutils.cpp:102` | `x86/x86utils.cia:102` | Test |
| `set_bit0_if_nonnull` | Atomically sets bit 0 of a word that is not zero | `arm/armutils.cia:161` | `x86/x86utils.cia:119` | Test |
| `flip_bit0` | Atomically flips bit 0 | `arm/armutils.cia:178` | `x86/x86utils.cia:134` | Test |
| `swap_out_if_bit0_clear` | Atomically swaps a word if its bit 0 is clear | `arm/armutils.cia:191` | `x86/x86utils.cia:141` | Test |
| `__cpsr` | Reads the status register | `arm/armutils.cia:207` | none | Test, as an AArch64 version |
| `__eflags` | The same on x86 | none | `x86/x86utils.cia:155` | No: x86 form of the row above |
| `RequestComplete` | Finishes a request and signals the thread | `arm/armutils.cia:214` | `x86/x86utils.cia:163` | Test |
| `round_to_page` | Rounds a size up | `arm/armutils.cpp:32` | `x86/x86utils.cpp:30` | Test |
| `__initial_stack_base` | First thread's stack | `arm/armutils.cpp:38` | `x86/x86utils.cpp:36` | Test |
| `__initial_stack_size` | Its size | `arm/armutils.cpp:43` | `x86/x86utils.cpp:41` | Test |
| `CheckPoint` | Prints the status register | `arm/armutils.cpp:113` | `x86/x86utils.cpp:94` | Test |
| `thread_request_signal` | Calls `NKern::ThreadRequestSignal` | `arm/armutils.cpp:118` | `x86/x86utils.cpp:99` | Test |
| `operator new` | Allocates from the test program's heap. Six forms with `delete` | `arm/armutils.cpp:124` | none | Test |
| `operator delete` | Frees it | `arm/armutils.cpp:139` | none | Test |
| `TTIDfcFn` | Watchdog timer test | `arm/armutils.cpp:177` | none | No: multi-core tests |
| `TickTimerFn` | Watchdog timer test | `arm/armutils.cpp:189` | none | No: multi-core tests |
| `DoWatchdogTimerTest` | Watchdog timer test | `arm/armutils.cpp:210` | none | No: multi-core tests |

`kprintf.cpp` supplies `KPrintf`, `KDebugNum` and `KCrazySchedulerEnabled`, which a debug
build of the nanokernel also needs to link. A program without `nktest_lib` must supply
these three. Ours take them from `symbian/qemu/baseport/virt/standin.cpp`.

## Macros and types, one row each

Needed values as above. "Threads" here means a file for two threads will not compile or
work without it.

| Name | What it is | ARM | x86 | Needed |
| --- | --- | --- | --- | --- |
| `__CPU_ARM`, `__CPU_X86` | Names the processor family | `include/cpudefs.h:233` | `include/cpudefs.h:205` | Threads: add one for AArch64 |
| `__NAKED__` | A function with no compiler entry code | `include/cpudefs.h:231` | `include/cpudefs.h:210` | No: use `.S` files |
| `__crash` | Stops at once. `nklib.h` uses it in debug builds | `include/cpudefs.h:610` | `include/cpudefs.h:649` | Threads |
| `__ASM_CRASH` | The same inside assembly | `include/cpudefs.h:608` | none | Later |
| `__JUMP` | Return instruction for assembly | `include/cpudefs.h:320` | none | No: 32-bit ARM only |
| `EXC_TRAP_CTX_SZ` | Number of words an exception trap saves (`include/kernel/kern_priv.h:101`) | `include/cpudefs.h:317` | `include/cpudefs.h:641` | Later |
| `PRECOND_FUNCTION_CALLER` | Caller's address, for failed-check messages | `include/cpudefs.h:626` | `include/cpudefs.h:660` | Threads: the GCC form works |
| `IMPORT_C`, `EXPORT_C`, `__NO_THROW`, `NONSHARABLE_CLASS`, `VA_LIST` | Compiler words, from a header included before everything. `gcc.h` is for x86 only | from the ARM compiler's own header | `include/gcc.h:38` | Threads: a new header for AArch64 |
| `__chill` | Short pause in a loop | `include/nkern/nk_cpu.h:670` | `include/nkern/nk_cpu.h:708` | Test |
| `__snooze` | Waits for another core | `include/nkern/nk_cpu.h:677` | `include/nkern/nk_cpu.h:713` | Later |
| `__holler` | Wakes other cores | `include/nkern/nk_cpu.h:678` | `include/nkern/nk_cpu.h:714` | Later |
| `__CPU_HAS_*`, cache and TLB macros | What the processor has, and how to clean caches | `include/nkern/nk_cpu.h` | none | Later: with the MMU |
| `MODE_*` | ARM processor modes | `include/nkern/nk_cpu.h:605` | none | No: 32-bit ARM only |
| `CPS*` | Change mode or interrupt masks | `include/nkern/nk_cpu.h:572` | none | No: `msr daifset` and `daifclr` instead |
| `SET_MODE`, `SET_INTS`, `INTS_ON`, `INTS_OFF` | The same for all ARM versions | `include/nkern/nk_cpu.h:665` | none | No: as above |
| `USER_MEMORY_GUARD_*` | Block kernel access to user memory. Empty by default | `include/nkern/nk_cpu.h:804` | none | Later |
| `NThread` | The thread class | `include/nkern/arm/nk_plat.h:111` | `include/nkern/x86/nk_plat.h:43` | Threads |
| `i_Regs`, `i_ExcInfo` | Names for scheduler fields used by crash code | `include/nkern/arm/nk_plat.h:42` | `include/nkern/x86/nk_plat.h:40`, `i_ExcInfo` only | Later |
| `SP_*` | Positions of saved registers on a stopped thread's stack | `include/nkern/arm/nk_plat.h:89` | none | Threads, as a struct |
| `SThreadStack` | The same as a struct | none | `include/nkern/x86/nk_plat.h:59` | Threads: the form to copy |
| `SArmInterruptInfo` | Type of `ArmInterruptInfo` | `include/nkern/arm/nk_plat.h:174` | none | Threads, as an AArch64 version |
| `IRQ_STACK_SIZE` | Size of the interrupt stack | none | `include/nkern/x86/nk_plat.h:30` | Threads |
| `mb`, `wmb`, `smp_mb`, `smp_wmb` | Memory barriers. No users found in nkern | none | `include/nkern/x86/nk_plat.h:87` | Later |
| `Arm`, `X86` | Class of processor functions | `include/kernel/arm/arm.h:206` | `include/kernel/x86/x86.h:108` | Threads: a small AArch64 one |
| `TArmExcInfo`, `TX86ExcInfo` | Registers saved at an exception | `include/kernel/arm/arm.h:138` | `include/kernel/x86/x86.h:44` | Threads: a small AArch64 one |
| `SFullArmRegSet`, `SFullX86RegSet` | Every register, for crash reports | `include/kernel/arm/arm_types.h:251` | `include/kernel/x86/x86boot.h:307` | Later |
| `ASM_DEBUG0` to `ASM_DEBUG4` | Print from assembly | `include/kernel/arm/arm.h:381` | `include/kernel/x86/x86.h:182` | Later |
| `ASM_CDEBUG0` to `ASM_CDEBUG4` | The same, on a condition | `include/kernel/arm/arm.h:460` | `include/kernel/x86/x86.h:203` | Later |
| `ASM_CHECK_PRECONDITIONS` | Check the context from assembly | `include/kernel/arm/arm.h:490` | none | Later |
| `ASM_ASSERT_PAGING_SAFE`, `ASM_ASSERT_DATA_PAGING_SAFE` | Check that a page fault is allowed here | `include/kernel/arm/arm.h:517` | none | Later |
| `HAS_HIGH_RES_TIMER`, `GET_HIGH_RES_TICK_COUNT` | Fast clock for thread CPU time | `include/nkern/highrestimer.h:31` | none | Later |
| `BTRACE_MACHINE_CODED` | Defined for ARM. No users found | `include/e32btrace.h:5047` | none | No |
| `ASM_KILL_LINK` | Debug: spoils the links of a removed entry | `ncsched.cia:35` | none | No: assembly lists only |
| `ASM_KILL_LINK_OFFSET` | The same at an offset | `nctimer.cia:29` | none | No: assembly lists only |
| `__DEBUG_CALLBACK` | Debug: prints before a timer callback | `nctimer.cia:42` | none | No: shared C++ |
| `ALIGN_STACK_START`, `ALIGN_STACK_END` | Keep the stack aligned around a call | `ncsched.cia:44` | none | No: always aligned on AArch64 |
| `EXTRA_STACK_LIST` | Extra registers that a thread switch saves | `ncsched.cia:103` | none | No: a fixed list on AArch64 |
| `FPEXC_REG`, `FPEXC_REG3` | Registers used for that | `ncsched.cia:56` | none | No: as above |
| `TID_SP_REG`, `FPEXC_SP_REG`, `CAR_SP_REG`, `DACR_SP_REG`, `THUMB2EE_SP_REG` | Parts of that list | `ncsched.cia:73` | none | No: as above |
| `IQUEUED_WORD`, `IQUEUED_SHIFT` | Position of a DFC's queued flag | `ncsched.cia:850` | none | No: shared C++ |
| `CALC_HIGH_RES_DIFF`, `UPDATE_THREAD_CPU_TIME` | Add up thread CPU time | `ncsched.cia:1373` | none | Later |
| `EMI_EVENTLOGGER`, `EMI_CHECKDFCTAG`, `EMI_ADDDFC` | Optional event logging, on with `__EMI_SUPPORT__` | `ncsched.cia:1403` | none | No |
| `CONTEXT_ELEMENT_*` | Build the user context tables | `ncthrd.cpp:218` | none | Later |
| `EKA2_ENTRY_POINT_VERSION_IDENTIFIER` | An instruction that marks an EKA2 entry point | `nk_entry.cia:25` | none | Later: Phase 3 |
| `__USE_CP15_FAULT_INFO__` | Read fault details from the processor | `vectors.cia:27` | none | No: `ESR_EL1` always has them |
| `__CHECK_LOCK_STATE__` | Turns on the lock check | `vectors.cia:31` | `vectors.h:23` | Later |
| `__DECLARE_*_HANDLER` | Fill the vector table | `include/nkern/arm/entry.h:29` | none | No: AArch64's table is code |
| `DECLARE_X86_INT`, `DECLARE_X86_EXC_NOERR`, `DECLARE_X86_EXC_ERR` | Make one entry function per x86 vector | none | `vectors.cia:22` | No: x86 only |

## What the board supplies

`symbian/qemu/baseport/virt/` must supply these.

**Build settings, `variant.mmh`.** The release has only a template
(`bsptemplate/asspandvariant/template_variant/variant.mmh`) and a test board's copy
(`kerneltest/e32test/smr/ne1/variant.mmh`).

| Setting | Meaning | For `virt` |
| --- | --- | --- |
| Processor macro, such as `__CPU_ARM1176__` | Exact processor | Cortex-A55 |
| `VariantTarget(name,ext)` | Names the output files | Yes |
| `VariantNKernIncludePath`, `AsspNKernIncludePath` | Extra include paths. Optional | Not yet |
| `ExtraNKernIncludePath` | Path to `include/kernel/<processor>` in a standalone build | No: `nkern_int.mmh` sets it, as for ARM and x86 |
| `SMP` | Selects `nkernsmp` | Not defined |
| `MM_MULTIPLE` and similar | Memory model. The nanokernel does not use it | No |
| `__DEBUGGER_SUPPORT__`, `BTRACE_KERNEL_ALL` | Optional features | Not yet |

**Code.**

| Item | Called by | Needed |
| --- | --- | --- |
| `HwInit0` | Entry code | Threads |
| `KernelMain` | Entry code. `init.cpp` has the test program's | Threads |
| `NKern::Init0` and `Init1Interrupts` calls | The board makes them; the full kernel does it in `kernel/sinit.cpp` and `kernel/arm/cinit.cpp` | Threads |
| `NKFault`, `ExcFault` | Shared files | Link |
| `NKCrashHandler` | `NKern::NotifyCrash` | Later |
| `NKIdle` | `NKern::Idle`, if `nkern/aarch64` does not supply it | Link, threads |
| Interrupt dispatcher for the GIC | Interrupt entry | Threads |
| Timer interrupt that calls `NTimerQ::Tick` | Hardware | Threads |
| `DebugPrint` | Test program | Test |
| `fast_counter` on AArch64, if the test program's file does not supply it | Test program | Test |
| `Hw_Init1`, `Hw_Init3` | Test program | Test |
| `__finish` | Test program, at the end | Test |
| `__timer_period`, `__fast_counter_to_timeslice_ticks`, `__microseconds_to_timeslice_ticks` | Test program | Test |

`init.cpp` also supplies `RomHeaderAddress`, `SuperPageAddress` and `BTrace::IsSupported`.

## Sizes together

| Group | Size | For |
| --- | --- | --- |
| 1. Thread switch | M | Two threads |
| 2. Interrupts and kernel lock | S | Link |
| 3. Thread creation and exit | S | Link |
| 4. Globals and first setup | S | Link |
| 5. Interrupt entry | M | Two threads |
| 6. Exceptions | S | Two threads |
| 7. Idle and faults | S | Link |
| 8. Tracing | S | Link |
| 9. Atomics and bit functions | S | Link |
| 10. Memory functions | S | Link |
| 11. Entry code | S | Two threads |
| 12, 13. Shared C++, debug messages | none | |
| 14. User context, clocks, floating point | none now | Later |
| 15. Test program's processor file | S to M | Symbian's own tests |
| Processor headers and compiler header | M | Compiling at all |
| Board code: GIC, timer, faults | M | Two threads |

## 64-bit problems found so far

From trial compiles for AArch64 with scratch copies of the headers. Task 1.4a fixed those in
the shared nanokernel files ([ADR 0013](../decisions/0013-lp64-types.md)). `e32cmn.inl`, the
test program and `TRomHeader` remain.

- **`TInt32` and `TUint32` are `long` types** (`include/e32def.h:554` and `578`), so they
  become 64-bit on AArch64. They must become `int` types. `T_UintPtr` and `TUintPtr`
  (`589` and `590`) must become 64-bit at the same time; `TLinAddr` follows them. Left
  alone, this hides the other problems: casts look safe while every "32-bit" field doubles
  in size.
- With that fixed, `TUint32` and `TUint` are the same type, so two pairs of overloads in
  `include/nkern/nkern.h` clash: `SafeSwap` (line 922) and `CompareAndSwap` (line 928).
- `operator new` takes `TUint`; it must take a 64-bit size (`nklib.h`, `e32cmn.h`,
  `e32cmn.inl`).
- The pointer atomics (`__e32_atomic_*_ptr`) are macros over the 32-bit versions and must
  use the 64-bit ones. The compare-and-swap ones also cast to `T_UintPtr*`, which is a
  different type from `TUint64*` under LP64, so they need a cast.
- `__crash` has no AArch64 form, which stops debug builds.
- `include/e32cmn.inl` gives 24 warnings for casts between pointers and 32-bit integers.
- Trace records hold 32-bit words, so a pointer loses its top half: `nkern/nkern.cpp`
  lines 83, 109, 241, 1117 and 1750, and `nkern/nkerns.cpp` lines 371 and 393. Two
  alignment checks (`nkern/nkerns.cpp` lines 273 and 284) also cut a pointer, but only use
  its low bits. `nkern/dfcs.cpp` line 459 swaps a pointer, and is right once the pointer
  atomics are.
- The test program has more, mostly in `tlsf.cpp` (its memory allocator), `testdfc.cpp`
  and `kprintf.cpp`. Fixed since task 3.4b in the files built so far.
- `sizeof(TRomHeader)` changes, so its check in `e32rom.h` fails.

## How this was checked

- The shared files were compiled with Clang 23.1.7 for 32-bit x86, release and debug, and
  for AArch64 with scratch copies of the headers. The symbols they lack come from
  `llvm-nm`. The test program was compiled for x86 the same way.
- The header lists come from the compiler's dependency output.
- A throwaway script checked that every `file:line` in the tables holds the name in its
  row, that every function defined in the ARM and x86 files has a row, that every missing
  symbol appears, and that every file named in the four `.mmp` files, and every header
  they pull in, appears.
- Not checked: the descriptions and sizes come from reading the code. No AArch64 code has
  run yet, and the ARM files were preprocessed but not compiled.
