// The parts of the self-test that need exact registers.

    .text

// uint64_t MixRegisters(uint64_t rounds)
//
// Adds x1 to x30 to each other, with the carry flag, over and over. A register or a carry
// that changes on the way, at any moment, changes the result. x0 counts the rounds.
    .globl  MixRegisters
    .type   MixRegisters, %function
MixRegisters:
    stp     x19, x20, [sp, #-96]!       // the caller wants these back
    stp     x21, x22, [sp, #16]
    stp     x23, x24, [sp, #32]
    stp     x25, x26, [sp, #48]
    stp     x27, x28, [sp, #64]
    stp     x29, x30, [sp, #80]

    .irp    n, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30
    mov     x\n, #\n * 0x0841          // a different start value in each
    .endr
    cmn     x1, #0                      // start with the carry clear

1:  adcs    x1, x1, x30
    .irp    n, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30
    adcs    x\n, x\n, x1
    ror     x1, x1, #1                  // or the low bits would never see the high ones
    .endr
    sub     x0, x0, #1                  // does not touch the carry
    cbnz    x0, 1b

    .irp    n, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30
    eor     x0, x\n, x0, ror #7
    .endr

    ldp     x21, x22, [sp, #16]
    ldp     x23, x24, [sp, #32]
    ldp     x25, x26, [sp, #48]
    ldp     x27, x28, [sp, #64]
    ldp     x29, x30, [sp, #80]
    ldp     x19, x20, [sp], #96
    ret
    .size   MixRegisters, . - MixRegisters

// An interrupt handler that calls the board's, then changes every register that a C++
// function may change. The interrupt entry must have saved them all.
    .globl  RudeInterrupt
    .type   RudeInterrupt, %function
RudeInterrupt:
    str     x30, [sp, #-16]!
    bl      BoardInterrupt
    ldr     x30, [sp], #16
    .irp    n, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18
    mov     x\n, #0xBAD
    .endr
    cmp     x0, x1                      // equal: sets the zero and carry flags
    ret
    .size   RudeInterrupt, . - RudeInterrupt

// uint64_t WaitKeepingRegisters(NFastSemaphore* semaphore, uint64_t seed)
//
// Calls NKern::FSWait with seed + n in every register that a thread switch must keep: x19 to
// x29, and as 31 and 32 the user's stack pointer and thread ID. Returns 0 if none changed.
    .globl  WaitKeepingRegisters
    .type   WaitKeepingRegisters, %function
WaitKeepingRegisters:
    stp     x19, x20, [sp, #-112]!      // the caller wants these back
    stp     x21, x22, [sp, #16]
    stp     x23, x24, [sp, #32]
    stp     x25, x26, [sp, #48]
    stp     x27, x28, [sp, #64]
    stp     x29, x30, [sp, #80]
    str     x1, [sp, #96]

    .irp    n, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29
    add     x\n, x1, #\n
    .endr
    add     x2, x1, #31
    msr     sp_el0, x2
    add     x2, x1, #32
    msr     tpidr_el0, x2
    bl      _ZN5NKern6FSWaitEP14NFastSemaphore

    ldr     x1, [sp, #96]
    mov     x0, #0                      // collects every bit that differs
    .irp    n, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29
    add     x2, x1, #\n
    eor     x2, x2, x\n
    orr     x0, x0, x2
    .endr
    add     x2, x1, #31
    mrs     x3, sp_el0
    eor     x2, x2, x3
    orr     x0, x0, x2
    add     x2, x1, #32
    mrs     x3, tpidr_el0
    eor     x2, x2, x3
    orr     x0, x0, x2

    ldp     x21, x22, [sp, #16]
    ldp     x23, x24, [sp, #32]
    ldp     x25, x26, [sp, #48]
    ldp     x27, x28, [sp, #64]
    ldp     x29, x30, [sp, #80]
    ldp     x19, x20, [sp], #112
    ret
    .size   WaitKeepingRegisters, . - WaitKeepingRegisters

// bool Attempt(void (*function)(void*), void* argument)
//
// Calls the function. Returns true when it returns, or false if it calls GiveUp on the way.
    .globl  Attempt
    .type   Attempt, %function
Attempt:
    stp     x19, x20, [sp, #-96]!       // the registers that a function must keep
    stp     x21, x22, [sp, #16]
    stp     x23, x24, [sp, #32]
    stp     x25, x26, [sp, #48]
    stp     x27, x28, [sp, #64]
    stp     x29, x30, [sp, #80]
    adrp    x9, attemptStack
    mov     x10, sp
    str     x10, [x9, :lo12:attemptStack]
    mov     x9, x0
    mov     x0, x1
    blr     x9
    mov     w0, #1
1:  ldp     x21, x22, [sp, #16]
    ldp     x23, x24, [sp, #32]
    ldp     x25, x26, [sp, #48]
    ldp     x27, x28, [sp, #64]
    ldp     x29, x30, [sp, #80]
    ldp     x19, x20, [sp], #96
    ret
    .size   Attempt, . - Attempt

// void GiveUp()
//
// Ends the last call of Attempt, from any depth.
    .globl  GiveUp
    .type   GiveUp, %function
GiveUp:
    adrp    x9, attemptStack
    ldr     x10, [x9, :lo12:attemptStack]
    mov     sp, x10                     // back to the frame of Attempt
    mov     w0, #0
    b       1b
    .size   GiveUp, . - GiveUp

    .bss
    .balign 8
attemptStack:
    .skip   8                           // the stack pointer in Attempt

    .section .note.GNU-stack, "", %progbits
