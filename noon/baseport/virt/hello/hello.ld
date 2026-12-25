/*
 * Memory layout of the hello program on QEMU's virt board.
 *
 * RAM starts at 0x40000000 and QEMU puts the 1 MB device tree there, so the program
 * starts 2 MB in. Sources: docs/research/qemu-virt.md.
 */

ENTRY(_start)

/* Listed explicitly so that the linker does not load the ELF headers as well. */
PHDRS
{
    code PT_LOAD FLAGS(5);              /* read, execute */
    data PT_LOAD FLAGS(6);              /* read, write */
}

SECTIONS
{
    . = 0x40200000;

    .text : { *(.text.start) *(.text*) } :code
    .rodata : { *(.rodata*) } :code

    . = ALIGN(4096);
    .data : { *(.data*) } :data

    .bss : ALIGN(16)
    {
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(16);
        __bss_end = .;
    } :data

    .stack (NOLOAD) : ALIGN(16)
    {
        . += 0x4000;                    /* 16 KB */
        __stack_top = .;
    } :data

    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.*) }
}
