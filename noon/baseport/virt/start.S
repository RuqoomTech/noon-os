// Entry point of every program for QEMU's virt board.
//
// QEMU jumps here with the MMU and caches off, on one core. There is no stack yet, and
// nothing has cleared .bss.

    .section .text.start, "ax"
    .globl  _start
    .type   _start, %function
_start:
    adrp    x0, __stack_top             // page that holds the top of the stack
    add     x0, x0, :lo12:__stack_top   // plus the offset inside that page
    mov     sp, x0                      // the stack grows down from here

    adrp    x0, __bss_start             // x0 = first byte to clear
    add     x0, x0, :lo12:__bss_start
    adrp    x1, __bss_end               // x1 = end of .bss
    add     x1, x1, :lo12:__bss_end
1:  cmp     x0, x1                      // the linker script aligns both to 16 bytes
    b.hs    2f                          // done when x0 reaches the end
    stp     xzr, xzr, [x0], #16         // write 16 zero bytes, then move on
    b       1b

2:  bl      MmuOn                       // page tables, MMU and caches (mmu.cpp)
    bl      BoardMain                   // the program; should not return

3:  wfe                                 // it did: sleep, so that run.py reports a
    b       3b                          // timeout
    .size   _start, . - _start

    .section .note.GNU-stack, "", %progbits
