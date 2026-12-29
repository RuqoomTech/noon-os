# ADR 0017 — Every exception is fatal for now

Date: 2026-12-29
Status: Accepted

Until now an exception hung the machine. The rest of Phase 2 needs to see what went wrong.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| What happens | Save the registers, call Symbian's `ExcFault`, stop. No return to the program | Only a thread can handle its own exception, and there are no threads yet |
| Where the registers go | A fixed place in memory, with a separate stack for the report | The stack may be what went wrong. Symbian's ARM version does the same for fatal cases |
| Scratch register | `TPIDR_EL1` belongs to the exception entry. Nothing else may use it | The entry needs one free register before it can save the others |
| An exception inside the report | One short line, then stop. After that, give up | It must not loop for ever |
| Interrupts | Reported as unexpected | Task 2.4 gives them their own entry |
| The report | Ours, in `noon/baseport/virt/exception.cpp`. `run.py` adds the function and line | Symbian's own report is in the full kernel, Phase 3 |

## Consequences

- When threads exist, an exception in a thread must go to that thread's handler first, as in
  Symbian. This entry then serves only the fatal cases.
- There is one place for saved registers, so this works for one processor core.
