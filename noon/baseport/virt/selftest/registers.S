// Finds out whether an interrupt loses a register.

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

    .section .note.GNU-stack, "", %progbits
