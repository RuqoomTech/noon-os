# Noon OS — Phase 5 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-31 — Tasks 5.3 to 5.6, the build tool takes many packages, and the first services
  ([ADR 0044](../decisions/0044-components-not-packages.md),
  [ADR 0046](../decisions/0046-addresses-in-32-bits.md)).
  - `symbian/components.txt` lists the parts of other packages; `component.py` copies them from the
    mirror. The build tool reads their headers, compiles their resources and pictures, and a ROM
    gets those of each program that it holds. Plug-ins are a type of program.
  - Services: `bafl.dll`, the stores (`estor.dll`), character sets (`charconv.dll`), ECom with its
    server, the central repository with its server, and Symbian's C library (`estlib.dll`).
  - Check: `run.py servicetest`, 40 programs: Symbian's own, and ours for the character sets.
  - Fixed on the way: entries of packed arrays and of lists of files start on 8 bytes, or a program
    that reads a file's date from a list stops; a resource file in the ROM had half its address; two
    faults of Symbian's own that ARM hid, a message with the address of a value that was gone.
  - `snm.py` makes the list of character set names, in place of a Perl tool of Symbian.
  - The C library has no network yet: `INC/nonet.h` answers "not supported".
  - Expectations that changed in Symbian's tests: `t_cell` and `t_desca` ended one level too many;
    `t_storconv` compares the size of a memory cell, which now is a multiple of 16; `t_storpage`
    leaves out its part with encryption.
  - Expectations that changed in the build tool's tests: two `.mmp` files of one name are allowed now
    and get their own folders; a resource block is no longer an error.
  - Tests left out: `t_storcrypt` (needs encryption), `t_baflutils` (needs the bitmap server),
    BAFL's `t_match` (the kernel's test has the same name), `t_rsc` (its files were made with Perl),
    `t_bafldefect` (needs a DLL for another language), Symbian's own of `charconv` (need TestExecute).
  - `t_command` needs a console and runs with `run.py shelltest`.
  - Next: task 5.7, GDI.
- 2026-12-31 — Tasks 5.1 and 5.2, the resource and picture compilers
  ([ADR 0045](../decisions/0045-host-tools-in-python.md)).
  - `rcomp.py` makes `.rsc` files and their `.rsg` headers, `mbm.py` makes `.mbm` files and their
    `.mbg` headers. Both give the bytes of Symbian's own programs, which were built on this PC to
    compare.
  - Check: 2,786 resource files and 873 pictures; nine unit tests with bytes of Symbian's.
  - Not covered: the two tools run on their own; the build does not call them yet (5.3).
  - Next: task 5.3, the build tool takes many packages.
