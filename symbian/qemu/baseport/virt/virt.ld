/*
 * Memory layout of every program for QEMU's virt board. symbian/buildtools/sbsv3/generate.py links with it.
 *
 * RAM starts at 0x40000000 and QEMU puts the 1 MB device tree there, so the program
 * starts 2 MB in (ADR 0010). Sources: docs/research/qemu-virt.md.
 *
 * The program is linked at Symbian's addresses in the top half (ADR 0025), and loaded where
 * the RAM is. AT() gives the place in RAM. The same four numbers are in mmu.h.
 */

code_offset = 0xFFFFFFFF80000000 - 0x40200000;
data_offset = 0xFFFFFFFFC8000000 - 0x40400000;

ENTRY(_start)

/* Listed explicitly so that the linker does not load the ELF headers as well. */
PHDRS
{
    boot PT_LOAD FLAGS(5);              /* read, execute */
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);              /* read, write */
}

SECTIONS
{
    /* Runs before the MMU is on, so it is linked where it is loaded. */
    . = 0x40200000;
    .boot :
    {
        *(.text.start)
        *mmu.cpp.o(.text* .rodata*)
        . = ALIGN(4096);
    } :boot

    . += code_offset;
    __code_start = .;                   /* mmu.cpp maps from here, page by page */

    .text : AT(ADDR(.text) - code_offset)
    {
        __stubs_start = .;              /* functions not written yet (ADR 0014) */
        *(.text.stub)
        __stubs_end = .;
        *(.text*)
        . = ALIGN(4096);
        __text_end = .;                 /* code up to here, then constants */
    } :code
    .rodata : AT(ADDR(.rodata) - code_offset) { *(.rodata*) } :code

    /* Addresses of the global constructors. */
    .init_array : AT(ADDR(.init_array) - code_offset) ALIGN(8)
    {
        __init_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
        KEEP(*(.init_array))
        __init_array_end = .;
    } :code

    . = ALIGN(4096);
    __rodata_end = .;                   /* read-only up to here */
    ASSERT(. <= 0xFFFFFFFF80200000, "mmu.cpp gives code and constants 2 MB")

    . = 0xFFFFFFFFC8000000;
    .data : AT(ADDR(.data) - data_offset) { *(.data*) } :data

    .bss : AT(ADDR(.bss) - data_offset) ALIGN(16)
    {
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(16);
        __bss_end = .;
    } :data

    .stack (NOLOAD) : AT(ADDR(.stack) - data_offset) ALIGN(16)
    {
        __stack_base = .;
        . += 0x4000;                    /* 16 KB */
        __stack_top = .;
    } :data

    /* The last page is for run.py, which leaves the number of the crash there. */
    ASSERT(. <= 0xFFFFFFFFC81FF000, "mmu.cpp gives data and the stack 2 MB")

    /* For start.S, before the MMU is on. */
    __stack_top_physical = __stack_top - data_offset;
    __bss_start_physical = __bss_start - data_offset;
    __bss_end_physical = __bss_end - data_offset;

    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.*) }
}
