/*
 * Memory layout of every program for QEMU's virt board. noon/build/generate.py links with it.
 *
 * RAM starts at 0x40000000 and QEMU puts the 1 MB device tree there, so the program
 * starts 2 MB in (ADR 0010). Sources: docs/research/qemu-virt.md.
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

    .text :
    {
        *(.text.start)
        __stubs_start = .;              /* functions not written yet (ADR 0014) */
        *(.text.stub)
        __stubs_end = .;
        *(.text*)
    } :code
    .rodata : { *(.rodata*) } :code

    .init_array : ALIGN(8)              /* addresses of the global constructors */
    {
        __init_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
        KEEP(*(.init_array))
        __init_array_end = .;
    } :code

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
        __stack_base = .;
        . += 0x4000;                    /* 16 KB */
        __stack_top = .;
    } :data

    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.*) }
}
