// Where the ROM starts. The first instruction of the ROM header branches here.
//
// QEMU jumps to the ROM with the MMU and caches off, on one core. This code is linked at the
// physical address where it is loaded, and boot.cpp uses only physical addresses until EnterKernel.

#include "boot.h"

    .section .text.start, "ax"
    .globl  _start
    .type   _start, %function
_start:
    mov     x0, #BOOT_STACK_TOP         // free memory just below the ROM (boot.h)
    mov     sp, x0
    b       BootMain                    // does not return
    .size   _start, . - _start

// void EnterKernel(const Handover*): switch the MMU on, and call the kernel in the top half.
    .section .text.enter, "ax"
    .globl  EnterKernel
    .type   EnterKernel, %function
EnterKernel:
    ldp     x1, x2, [x0, #0]            // MAIR_EL1, TCR_EL1
    ldp     x3, x4, [x0, #16]           // TTBR0_EL1: temporary, and the kernel's own
    ldp     x5, x6, [x0, #32]           // TTBR1_EL1, SCTLR_EL1
    ldp     x7, x8, [x0, #48]           // from physical to linear in the ROM, the kernel's entry
    ldp     x9, x10, [x0, #64]          // the kernel's stack, the address of the ROM header
    ldr     x11, [x0, #80]              // the address of the super page

    msr     mair_el1, x1
    msr     tcr_el1, x2
    msr     ttbr0_el1, x3
    msr     ttbr1_el1, x5
    dsb     sy                          // the tables are in memory
    tlbi    vmalle1                     // forget old translations
    ic      iallu                       //   and old instructions
    dsb     sy                          // both are done
    isb
    msr     sctlr_el1, x6               // on. The temporary tables map this code where it is
    isb

    adr     x12, 1f                     // go on in the same ROM, at its linear address
    add     x12, x12, x7
    br      x12
1:  msr     ttbr0_el1, x4               // drop the temporary tables
    isb
    tlbi    vmalle1
    dsb     nsh
    isb

    mov     sp, x9
    mov     x29, xzr                    // the end of the list of stack frames
    mov     x0, x10
    mov     x1, x11
    blr     x8                          // _E32Startup_Body(ROM header, super page)
2:  wfe                                 // it does not return
    b       2b
    .size   EnterKernel, . - EnterKernel

    .section .note.GNU-stack, "", %progbits
