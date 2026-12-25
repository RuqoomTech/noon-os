# Nanokernel map (draft)

Task 1.2, **unfinished**, saved 2026-12-25. Paths are relative to
`symbian/kernelhwsrv/kernel/eka/` unless they start with `kerneltest/`, which is in
`symbian/kernelhwsrv/`. Nothing under `symbian/` was changed.

## Still to do

1. Turn the function lists at the end into tables: what each one does, its ARM and x86
   file, and whether it is needed to link, to run two threads, or only later. Do the same
   for the macros.
2. Add a size (S/M/L) for each group.
3. Check that every file in `nk_exe.mmp`, and what it includes, is in the map, and that
   every missing symbol below has a row.
4. Write ADR 0011 as Proposed and wait for Omar's OK.
5. Update PROGRESS and the log.

Not yet looked up: where ARM defines `NKIdle`; which functions `common/arm/atomics.cia`,
`common/arm/cmem.cia` and `cgcchelp.*` supply.

## Direction for the ADR (not decided)

- `nkern`, not `nkernsmp`: the proof needs one core, and `nkern/arm` is about 7,400 lines
  against 10,600 for `nkernsmp/arm`. Cost: a later move to use all the phone's cores.
- Leaning to `nkern/aarch64/` beside `arm` and `x86`, with headers in
  `include/nkern/aarch64/`. This is the pattern the `.mmp` and `.mmh` files already use.

## What the standalone build is made of

Three libraries. The final link is not in the released source: the board's own `nktest`
`.mmp` would have done it.

| Library | Defined in | Contents |
| --- | --- | --- |
| `nk_exe` | `nkern/nk_exe.mmp` | Only the entry code: `nk_entry.cia` (ARM), `nk_entry.cpp` and `nk_entry.cia` (x86). The Windows entry file it names does not exist |
| `nkern` | `nkern/nkern_sa.mmp`, which includes `nkern.mmp` | The nanokernel |
| `nktest_lib` | `kerneltest/e32test/nkernsa/nktest_lib.mmp` | The test program, including `KernelMain` |

Shared files, all in `nkern/`: `nkern.cpp`, `nklib.cpp`, `nkerns.cpp`, `sched.cpp`,
`dfcs.cpp`, `nk_timer.cpp`.

Not in the standalone build: `nk_old.cpp` (used by `ekern.mmp`), `nk_mon.cpp` and
`ncmonitor.*` (used by `exmoncommon.mmp`), and `nirqx.cpp` in the test folder.

Build files: `nkern_int.mmh` and `nkern_ext.mmh` add the include paths `include`,
`include/nkern`, `include/nkern/<processor>` and `include/kernel/<processor>`.

Headers the shared files include: `cpudefs.h`, `e32atomics.h`, `e32btrace.h`,
`e32capability.h`, `e32cmn.h`, `e32cmn.inl`, `e32cmn_private.h`, `e32const.h`,
`e32const_private.h`, `e32def.h`, `e32def_private.h`, `e32des8.h`, `e32des8_private.h`,
`e32err.h`, `e32lang.h`, `e32reg.h`; in `nkern/`: `dfcs.h`, `nk_cpu.h`, `nk_priv.h`,
`nk_trace.h`, `nkern.h`, `nklib.h`; and the processor's own `nk_plat.h`. x86 adds `gcc.h`;
ARM adds `arm_vfp.h`.

## The assembly switches

Each processor's `nk_plat.h` chooses assembly or the shared C++ with these:
`__SCHEDULER_MACHINE_CODED__`, `__DFC_MACHINE_CODED__`, `__MSTIM_MACHINE_CODED__`,
`__PRI_LIST_MACHINE_CODED__`, `__FAST_SEM_MACHINE_CODED__`,
`__FAST_MUTEX_MACHINE_CODED__`. `nk_cpu.h` adds `__SRATIO_MACHINE_CODED__`.

ARM defines all of them. x86 defines none, so it runs on the shared C++. **AArch64 should
do as x86 does**, which removes most of `ncsched.cia`, `nctimer.cia` and `nklib.cia` from
the work. `__MINIMUM_MACHINE_CODE__` does not control these switches. It covers memory,
descriptor and similar code outside the nanokernel.

## What the shared code needs from outside

Found by compiling the shared files for 32-bit x86 and comparing symbols. Release build:

- Interrupts and locking: `NKern::DisableAllInterrupts`, `EnableAllInterrupts`,
  `RestoreInterrupts`, `Lock`, `LockC`, `Unlock`, `PreemptionPoint`
- Scheduler: `TScheduler::Reschedule`, `TScheduler::YieldTo`, `TheScheduler`
- Threads: `NThread::Create`, `NThreadBase::ForceExit`, `OnExit`, `OnKill`
- Idle, faults and tracing: `NKIdle`, `NKFault`, `ExcFault`, `BTrace::Out`, `BTraceData`
- Helpers: `memclr`, `__e32_atomic_add_ord32`, `__e32_atomic_swp_ord32`,
  `__e32_atomic_swp_ord8`, `__e32_find_ls1_32`, `__e32_find_ms1_32`, `__e32_find_ms1_64`

A debug build adds `BTrace::OutX`, `KCrazySchedulerEnabled`, `KDebugNum` and `KPrintf`.
In the full kernel, `NKFault`, `ExcFault` and `NKCrashHandler` come from `kernel/`. Here
the board must supply them.

## What the board supplies

- `variant.mmh`: the processor macro, `VariantTarget(name,ext)`, and optionally
  `VariantNKernIncludePath`, `AsspNKernIncludePath`, `ExtraNKernIncludePath` and `SMP`.
- Called by the entry code: `HwInit0`.
- Called by the test program: `Hw_Init1`, `Hw_Init3`, `__timer_period`, `DebugPrint`,
  `__finish`, `__fast_counter_to_timeslice_ticks`, `__microseconds_to_timeslice_ticks`.
- Faults: `ExcFault`, `NKFault`, `NKCrashHandler`.
- An interrupt dispatcher (registered with `Arm::SetIrqHandler` on ARM) and a timer
  interrupt that calls `NTimerQ::Tick`.

The test program also needs its own processor file, like `arm/armutils.*`.

## 64-bit problems found so far

From trial compiles for AArch64 with scratch copies of the headers.

- **`TInt32` and `TUint32` are `long` types** (`e32def.h:554` and `578`), so they become
  64-bit on AArch64. They must become `int` types. `T_UintPtr` and `TUintPtr` must become
  64-bit at the same time. Left alone, this hides the other problems: casts look safe
  while every "32-bit" field doubles in size.
- With that fixed, `TUint32` and `TUint` are the same type, so two pairs of overloads in
  `nkern.h` clash (lines 922 and 928).
- `operator new` takes `TUint`; it must take a 64-bit size (`nklib.h`, `e32cmn.h`,
  `e32cmn.inl`).
- The pointer atomics (`__e32_atomic_*_ptr`) are macros over the 32-bit versions and must
  use the 64-bit ones.
- Pointers cut to 32 bits in the shared files: `nkern.cpp` lines 83, 109, 241, 1117 and
  1750; `nkerns.cpp` lines 273, 284, 371 and 393; `dfcs.cpp` line 459.
- The test program has more, mostly in `tlsf.cpp` (its memory allocator), `testdfc.cpp`
  and `kprintf.cpp`.
- `sizeof(TRomHeader)` changes, so its check in `e32rom.h` fails.

## Function lists

Extracted by a script: line number, name, and the condition it is compiled under. Not yet
checked by hand.

### `nkern/arm/ncglob.cpp`


### `nkern/arm/ncsched.cia`

- 121: `TDfcQue::ThreadFunction` (`__DFC_MACHINE_CODED__`)
- 216: `TDfc::Cancel` (`__DFC_MACHINE_CODED__`)
- 287: `NFastSemaphore::Wait` (`__FAST_SEM_MACHINE_CODED__`)
- 320: `NKern::WaitForAnyRequest` (`__FAST_SEM_MACHINE_CODED__`)
- 382: `NFastSemaphore::SignalN` (`__FAST_SEM_MACHINE_CODED__`)
- 398: `NFastSemaphore::WaitCancel` (`__FAST_SEM_MACHINE_CODED__`)
- 418: `NFastSemaphore::Reset` (`__FAST_SEM_MACHINE_CODED__`)
- 445: `TScheduler::Remove` (`__SCHEDULER_MACHINE_CODED__`)
- 495: `TPriListBase::Remove` (`__SCHEDULER_MACHINE_CODED__`)
- 520: `NFastSemaphore::Signal` (`__SCHEDULER_MACHINE_CODED__`)
- 546: `NThreadBase::CheckSuspendThenReady` (`__SCHEDULER_MACHINE_CODED__`)
- 570: `NThreadBase::Ready` (`__SCHEDULER_MACHINE_CODED__`)
- 613: `NThreadBase::DoReady` (`__SCHEDULER_MACHINE_CODED__`)
- 678: `TScheduler::QueueDfcs` (`__SCHEDULER_MACHINE_CODED__`)
- 805: `TDfc::Add` (`__DFC_MACHINE_CODED__`)
- 832: `TDfc::RawAdd` (`__DFC_MACHINE_CODED__`)
- 917: `TDfc::DoEnque` (`__DFC_MACHINE_CODED__`)
- 982: `NFastMutex::Signal` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1048: `NFastMutex::Wait` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1110: `NKern::UnlockSystem` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1127: `NKern::FMSignal` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1212: `NKern::LockSystem` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1237: `NKern::FMWait` (`__FAST_MUTEX_MACHINE_CODED__`)
- 1329: `TScheduler::YieldTo`
- 1442: `TScheduler::Reschedule`
- 1990: `NKern::SchedulerHooks`
- 2017: `NKern::InsertSchedulerHooks`
- 2059: `NKern::RemoveSchedulerHooks`
- 2094: `NKern::SetRescheduleCallback`
- 2120: `NKern::DisableInterrupts`
- 2148: `NKern::DisableAllInterrupts`
- 2168: `NKern::EnableAllInterrupts`
- 2190: `NKern::RestoreInterrupts`
- 2213: `NKern::Unlock`
- 2243: `NKern::Lock`
- 2261: `NKern::LockC`
- 2287: `NKern::PreemptionPoint`
- 2323: `NKern::CurrentContext`
- 2365: `NKern::FlashSystem` (`__FAST_MUTEX_MACHINE_CODED__`)
- 2389: `NKern::FMFlash` (`__FAST_MUTEX_MACHINE_CODED__`)
- 2443: `BtraceFastMutexHolder` (`BTRACE_FAST_MUTEX`)

### `nkern/arm/ncsched.cpp`

- 24: `__DebugMsgWaitForAnyRequest` (`defined(_DEBUG)`)
- 29: `__DebugMsgResched` (`defined(_DEBUG)`)
- 34: `__DebugMsgInitSelection` (`defined(_DEBUG)`)
- 47: `__DebugMsgRR` (`defined(_DEBUG)`)
- 53: `__DebugMsgBlockedFM` (`defined(_DEBUG)`)
- 59: `__DebugMsgImpSysHeld` (`defined(_DEBUG)`)
- 65: `__DebugMsgFMSignal` (`defined(_DEBUG)`)
- 72: `__DebugMsgFMWait` (`defined(_DEBUG)`)
- 79: `__DebugMsgFMWaitYield` (`defined(_DEBUG)`)
- 84: `__DebugMsgNKFMSignal` (`defined(_DEBUG)`)
- 90: `__DebugMsgNKFMWait` (`defined(_DEBUG)`)
- 96: `__DebugMsgNKFMWaitYield` (`defined(_DEBUG)`)
- 101: `__DebugMsgNKFMFlash` (`defined(_DEBUG)`)
- 109: `PanicFastSemaphoreWait` (`__FAST_SEM_MACHINE_CODED__`)

### `nkern/arm/ncthrd.cpp`

- 33: `NThreadBase::SetEntry`
- 39: `NThread::Create`
- 117: `NThreadBase::OnKill`
- 155: `NThreadBase::OnExit`
- 162: `NThreadBase::ForceExit`
- 168: `DumpExcInfo`
- 179: `DumpFullRegSet`
- 636: `NThread::UserContextTables`
- 657: `NThread::UserContextType` (`!__USER_CONTEXT_TYPE_MACHINE_CODED__`)
- 717: `NThread::GetContext`
- 765: `NThread::GetUserContext`
- 772: `NThread::GetSystemContext`
- 778: `NThread::SetUserContext`
- 859: `NThread::ModifyUsp`
- 897: `NKern::ThreadGetUserContext`
- 925: `NKern::ThreadGetSystemContext`
- 950: `NKern::ThreadSetUserContext`
- 960: `NKern::ThreadModifyUsp`
- 968: `NThread::Dacr` (`__CPU_ARM_USE_DOMAINS`)
- 979: `NThread::SetDacr` (`__CPU_ARM_USE_DOMAINS`)
- 989: `NThread::ModifyDacr` (`__CPU_ARM_USE_DOMAINS`)
- 1003: `NThread::SetCar` (`__CPU_HAS_COPROCESSOR_ACCESS_REG`)
- 1024: `NThread::Car`
- 1053: `NThread::ModifyCar`
- 1071: `NThread::SetFpExc` (`__CPU_HAS_VFP`)
- 1092: `NThread::FpExc`
- 1121: `NThread::ModifyFpExc`

### `nkern/arm/nctimer.cia`

- 73: `NTimer::Again` (`__MSTIM_MACHINE_CODED__`)
- 102: `NTimer::OneShot` (`__MSTIM_MACHINE_CODED__`)
- 121: `NTimer::OneShot` (`__MSTIM_MACHINE_CODED__`)
- 200: `NTimer::OneShot` (`__MSTIM_MACHINE_CODED__`)
- 234: `NTimer::Cancel` (`__MSTIM_MACHINE_CODED__`)
- 304: `NTimerQ::IdleTime` (`__MSTIM_MACHINE_CODED__`)
- 364: `NTimerQ::Tick` (`__MSTIM_MACHINE_CODED__`)
- 501: `NTimerQ::DfcFn` (`__MSTIM_MACHINE_CODED__`)

### `nkern/arm/ncutilf.cia`

- 35: `NKern::ThreadRequestSignal` (`__SCHEDULER_MACHINE_CODED__`)
- 65: `NKern::ThreadRequestSignal` (`__SCHEDULER_MACHINE_CODED__`)
- 93: `RescheduledAfterInterrupt` (`!__USER_CONTEXT_TYPE_MACHINE_CODED__`)
- 117: `NThread::UserContextType` (`ELSE(!__USER_CONTEXT_TYPE_MACHINE_CODED__)`)
- 200: `Arm::GetUserSpAndLr`
- 207: `Arm::SetUserSpAndLr`
- 215: `Arm::Dacr` (`__CPU_ARM_USE_DOMAINS`)
- 221: `Arm::SetDacr` (`__CPU_ARM_USE_DOMAINS`)
- 228: `Arm::ModifyDacr` (`__CPU_ARM_USE_DOMAINS`)
- 241: `Arm::SetCar` (`__CPU_HAS_COPROCESSOR_ACCESS_REG`)
- 258: `Arm::Car`
- 280: `Arm::ModifyCar`
- 296: `Arm::SetFpExc` (`__CPU_HAS_VFP`)
- 329: `Arm::FpExc`
- 351: `Arm::ModifyFpExc`
- 390: `Arm::FpScr`
- 412: `Arm::ModifyFpScr`
- 435: `Arm::NeonPresent` (`defined(__CPU_HAS_VFP) && defined(__VFP_V3)`)
- 459: `Arm::MmuActive` (`__CPU_HAS_MMU`)
- 468: `Arm::MmuTTBR0` (`__CPU_HAS_MMU`)
- 483: `NKern::FastCounter` (`HAS_HIGH_RES_TIMER`)
- 489: `NKern::FastCounter` (`ELSE(HAS_HIGH_RES_TIMER)`)
- 499: `NKern::FastCounterFrequency`

### `nkern/arm/ncutils.cia`

- 41: `TPriListBase::HighestPriority` (`__PRI_LIST_MACHINE_CODED__`)
- 85: `TPriListBase::First` (`__PRI_LIST_MACHINE_CODED__`)
- 125: `TPriListBase::Add` (`__PRI_LIST_MACHINE_CODED__`)
- 154: `TPriListBase::ChangePriority` (`__PRI_LIST_MACHINE_CODED__`)
- 200: `initialiseState`
- 211: `__StartThread`
- 224: `__DoForcedExit`
- 255: `NKern::NotifyCrash`
- 311: `BTrace::Out`
- 326: `BTrace::OutN`
- 352: `BTrace::OutX`
- 378: `BTrace::OutNX`
- 414: `BTrace::OutBig`
- 440: `DBTraceFilter2::Check`
- 464: `SBTraceData::CheckFilter2`
- 532: `BTrace::OutFiltered`
- 537: `BTrace::OutFilteredX`
- 562: `BTrace::OutFilteredN`
- 567: `BTrace::OutFilteredNX`
- 601: `BTrace::OutFilteredBig`
- 627: `BTrace::OutFilteredPcFormatBig`
- 638: `Arm::SaveState`
- 875: `Arm::UpdateState`
- 927: `Arm::Reg`
- 980: `Arm::RestoreState`

### `nkern/arm/ncutils.cpp`

- 26: `FastMutexNestAttempt` (`_DEBUG`)
- 31: `FastMutexSignalError` (`_DEBUG`)
- 37: `NKern::Init0`
- 43: `IrqReturnAddress`
- 63: `Arm::SetIrqHandler`
- 82: `Arm::SetFiqHandler`
- 95: `Arm::SetIdleHandler`
- 103: `Arm::Init1Interrupts`
- 114: `__ArmVectorReset`
- 123: `__ArmVectorReserved`
- 133: `BTraceDefaultControl`
- 139: `BTrace::SetHandlers`
- 155: `BTrace::SetFilter`
- 182: `NKern::CpuIdleHandler`
- 187: `NKern::CpuTimeMeasFreq`

### `nkern/arm/nk_entry.cia`

- 49: `_E32Startup` (`defined(__GCC32__)`)
- 89: `__record_needed_destruction` (`defined(__ARMCC__)`)
- 92: `__dso_handle` (`defined(__ARMCC__)`)
- 93: `__aeabi_atexit` (`defined(__ARMCC__)`)
- 97: `_E32Startup` (`defined(__ARMCC__)`)
- 108: `_E32Startup_Body` (`defined(__ARMCC__)`)

### `nkern/arm/nklib.cia`

- 22: `SRatio::Set` (`__SRATIO_MACHINE_CODED__`)
- 57: `SRatio::Reciprocal` (`__SRATIO_MACHINE_CODED__`)
- 108: `SRatio::Mult` (`__SRATIO_MACHINE_CODED__`)

### `nkern/arm/vectors.cia`

- 39: `CheckLockState` (`__CHECK_LOCK_STATE__`)
- 61: `CallUserModeCallbacks`
- 136: `__ArmVectorSwi`
- 348: `__ArmVectorIrq`
- 453: `__ArmVectorIrqPostambleNoResched`
- 468: `__ArmVectorFiq`
- 552: `__ArmVectorFiqPostambleNoResched`
- 567: `__ArmVectorAbortData`
- 760: `__ArmVectorAbortPrefetch`
- 776: `__ArmVectorUndef`

### `nkern/x86/ncglob.cpp`


### `nkern/x86/ncsched.cia`

- 33: `TScheduler::YieldTo`
- 56: `TScheduler::Reschedule`
- 267: `NKern::DisableInterrupts`
- 285: `NKern::DisableAllInterrupts`
- 299: `NKern::RestoreInterrupts`
- 315: `NKern::EnableAllInterrupts`
- 328: `NKern::Unlock`
- 350: `NKern::Lock`
- 362: `NKern::LockC`
- 377: `NKern::PreemptionPoint`

### `nkern/x86/ncsched.cpp`

- 26: `__DebugMsgWaitForAnyRequest` (`defined(KSCHED)`)
- 31: `__DebugMsgResched` (`defined(KSCHED)`)
- 36: `__DebugMsgInitSelection` (`defined(KSCHED)`)
- 49: `__DebugMsgRR` (`defined(KSCHED)`)
- 55: `__DebugMsgBlockedFM` (`defined(KSCHED)`)
- 61: `__DebugMsgImpSysHeld` (`defined(KSCHED)`)
- 67: `DebugMsgFMSignal` (`defined(KSCHED)`)
- 73: `DebugMsgFMWait` (`defined(KSCHED)`)
- 79: `DebugMsgFMWaitYield` (`defined(KSCHED)`)
- 84: `DebugMsgNKFMSignal` (`defined(KSCHED)`)
- 90: `DebugMsgNKFMWait` (`defined(KSCHED)`)
- 96: `DebugMsgNKFMWaitYield` (`defined(KSCHED)`)

### `nkern/x86/ncthrd.cia`

- 24: `__StartThread`
- 40: `__DoForcedExit`
- 57: `X86::GetCR0`
- 63: `X86::SetCR0`
- 70: `X86::ModifyCR0`

### `nkern/x86/ncthrd.cpp`

- 24: `NThreadBase::OnKill`
- 29: `NThreadBase::OnExit`
- 34: `NThreadBase::SetEntry`
- 41: `NThread::Create`
- 84: `NThreadBase::ForceExit`
- 91: `DumpExcInfo`
- 106: `NKern::ThreadGetUserContext`
- 428: `NKern::ThreadModifyUsp`

### `nkern/x86/nctimer.cpp`


### `nkern/x86/ncutilf.cia`


### `nkern/x86/ncutilf.cpp`

- 26: `NKern::FastCounter`
- 34: `NKern::FastCounterFrequency`

### `nkern/x86/ncutils.cia`

- 20: `X86::Timestamp`
- 26: `NKIdle`
- 32: `InitFpu`
- 59: `NKern::NotifyCrash`

### `nkern/x86/ncutils.cpp`

- 27: `ContextId`
- 42: `BTrace::Out`
- 52: `BTrace::OutX`
- 63: `BTrace::OutN`
- 85: `BTrace::OutNX`
- 108: `BTrace::OutBig`
- 118: `BTrace::OutFiltered`
- 130: `BTrace::OutFilteredX`
- 143: `BTrace::OutFilteredN`
- 167: `BTrace::OutFilteredNX`
- 192: `BTrace::OutFilteredBig`
- 204: `BTrace::OutFilteredPcFormatBig`
- 210: `BTraceDefaultControl`
- 216: `BTrace::SetHandlers`
- 231: `BTrace::SetFilter`
- 249: `NKern::CpuIdleHandler`
- 254: `NKern::Init0`
- 259: `NKern::CpuTimeMeasFreq`

### `nkern/x86/nk_entry.cia`

- 25: `_E32Startup`

### `nkern/x86/nk_entry.cpp`

- 36: `atexit`
- 47: `_E32Startup_Body`

### `nkern/x86/vectors.cia`

- 42: `check_lock_state` (`__CHECK_LOCK_STATE__`)
- 75: `__X86Vector20`
- 183: `__X86Vector21`
- 297: `__X86VectorIrq`
- 398: `__X86VectorExc`
- 578: `X86::IrqReturnAddress`
- 586: `get_cr0`
- 592: `get_cr3`
- 598: `get_esp`
- 604: `__lidt`

### `nkern/x86/vectors.cpp`

- 58: `X86::SetIrqHandler`
- 68: `X86::IrqStackTop`
- 74: `SetTrapGate`
- 80: `SetInterruptGate`
- 86: `SetTssDescriptor`
- 95: `X86::Init1Interrupts`
- 142: `NKern::CurrentContext`
- 152: `__X86ExcFault`
