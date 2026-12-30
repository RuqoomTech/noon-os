// Entry point of every program for QEMU's virt board.
//
// QEMU jumps here with the MMU and caches off, on one core. There is no stack yet, and
// nothing has cleared .bss. This part and mmu.cpp are linked at the addresses they are loaded
// at. Everything else is linked in the top half and needs the MMU (virt.ld, ADR 0025).

    .section .text.start, "ax"
    .globl  _start
    .type   _start, %function
_start:
    adrp    x0, __stack_top_physical    // page that holds the top of the stack
    add     x0, x0, :lo12:__stack_top_physical  // plus the offset inside that page
    mov     sp, x0                      // the stack grows down from here

    adrp    x0, __bss_start_physical    // x0 = first byte to clear
    add     x0, x0, :lo12:__bss_start_physical
    adrp    x1, __bss_end_physical      // x1 = end of .bss
    add     x1, x1, :lo12:__bss_end_physical
1:  cmp     x0, x1                      // the linker script aligns both to 16 bytes
    b.hs    2f                          // done when x0 reaches the end
    stp     xzr, xzr, [x0], #16         // write 16 zero bytes, then move on
    b       1b

2:  bl      MmuOn                       // page tables, MMU and caches (mmu.cpp)
    ldr     x0, =TopHalf                // its whole address: too far away for a branch
    br      x0
    .ltorg
    .size   _start, . - _start

    .section .text.tophalf, "ax"
    .type   TopHalf, %function
TopHalf:
    adrp    x0, __stack_top             // the same stack, at its address in the top half
    add     x0, x0, :lo12:__stack_top
    mov     sp, x0

    mrs     x0, tcr_el1                 // The bottom half is no longer needed.
    orr     x0, x0, #1 << 7             // EPD0: do not look for its tables,
    msr     tcr_el1, x0
    msr     ttbr0_el1, xzr              //   and forget where they are
    isb                                 // both take effect before
    tlbi    vmalle1                     // the old translations are dropped
    dsb     nsh                         // wait until they are
    isb

    bl      BoardMain                   // the program; should not return
3:  wfe                                 // it did: sleep, so that run.py reports a
    b       3b                          // timeout
    .size   TopHalf, . - TopHalf

    .section .note.GNU-stack, "", %progbits
