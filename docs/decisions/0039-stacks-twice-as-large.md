# ADR 0039 — A program's stack is twice what it asks for

Date: 2026-12-31. Status: Accepted. Tasks 4.4 and 4.5.

## Context

A Symbian program names the size of its stacks in its `.mmp` file or when it makes a thread, often
4 or 8 KB. Those numbers were measured on 32-bit ARM. With 64-bit registers and pointers, a
function's part of the stack is up to twice as large. `t_destruct` ran over a stack of 4 KB.

## Decision

On AArch64 the kernel doubles the size, in one place: `DThread::AllocateUserStack`. The check
against the largest size allowed comes first and uses the size that the program gave.

## Alternatives

- Change every number in every program: hundreds of places, and new ones are easy to miss.
- A larger smallest size only: a program that measured 20 KB would still run over.

## Consequences

- Symbian's numbers stay as they are, also in the code of Phase 5.
- A thread uses more address space. Memory too: the kernel gives a stack its pages at once.
- A program that asks how large its stack is sees the doubled size. `t_stacksize` expects that.
