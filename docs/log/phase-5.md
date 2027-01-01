# Noon OS — Phase 5 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2027-01-01 — 5.24a, the services of the home screen
  ([ADR 0053](../decisions/0053-the-home-screen-of-the-release-line.md)).
  - Three packages of Symbian^3's release line are in `symbian/rcl3/`. Of the first, `homescreensrv`,
    38 programs are built, with what they need: Symbian's service framework and its security
    manager, SQLite and the SQL server, the older database server, and three readers of XML.
  - Check: `run.py home`. It asks the service framework for the content server by name, puts an item
    in, and finds it again with its text. The theme server starts and says that it has no home
    screen. The others are linked into the ROM, but nothing has started them yet. Only
    `homescreen.exe` is not in it: it waits for `aifw.dll`.
  - New tool: `stringtable.py`, in the place of Symbian's Perl script, for lists of fixed words
    (`START STRINGTABLE` in an `.mmp` file).
  - What 64 bits changed: functions that took both `TInt32` and `TBool`, or `TInt` and `TInt32`, are
    one function now, as those are one type. SQLite calculated with `long double`, which has 128
    bits here; it uses `double`, as on 32-bit ARM.
  - Left out: the fast memory allocator of the web browser, which two servers asked for.
  - Found on the way: the content server says "locked" to everything until Symbian's System Agent
    has said that no backup runs, so that program starts first.
  - Next: `aifw.dll`, then the package `homescreen`.
- 2027-01-01 — The touch layout of the N8, part of 5.19
  ([ADR 0052](../decisions/0052-the-touch-layout-of-the-n8.md)).
  - A [study of the Nokia N8's last software](../research/n8-firmware.md): facts only, as a guide to
    the newest Symbian.
  - Avkon uses `10283389.dll`, as the N8 did, with larger rows and text. The five pictures of
    `run.py avkon` are new.
  - `crml.py` no longer doubles the backslashes of a path: `.confml` files already have two. 67
    settings for sounds and touch feedback were wrong. Nothing uses them yet.
  - Next: decide on the branch `RCL_3`, for the home screen.
- 2027-01-01 — CI builds the ROM with Avkon.
  - CI leaves out the packages that the build does not use. It now brings `adaptation/stubs`, where
    Symbian's stand-ins for the lights server are.
  - The build tool finds an include folder that an `.mmp` file writes with other capital letters, as
    it did for files: S60's list app says `../Inc`, OpenVG `Include`.
  - A resource waits for the headers that a hand-written `.rsg` of Symbian includes. Only a build
    from nothing showed this, so CI now also asks Ninja for headers that are made too late.
  - Symbian's compiler of themes includes what a newer `g++` on Linux wants.
  - Linux now finds the lists of what a DLL exports (`EABI/AVKONU.def`) in the capital letters that
    they have. It missed 106 of 219 before and said nothing, so its ROMs numbered those functions in
    another way than ours.
- 2027-01-01 — Tasks 5.20, 5.22 and 5.23, the first Avkon apps
  ([ADR 0051](../decisions/0051-the-first-avkon-apps.md)).
  - A ROM with Avkon, its servers, the default theme and S60's own test apps for lists and notes.
    `t_avkon` starts the servers in Symbian's order, then the apps.
  - Check: `run.py avkon` compares five pictures: the app, its menu, a list, the second app after
    the first was closed with its softkey, and a note.
  - New tools: `skin.py`, `crml.py`, `features.py`, each with tests. The theme's compiler is
    Symbian's own, built with `g++`.
  - Found on the way, old faults of Symbian: the icon server gave an icon back without its address;
    the skin server's memory was empty when a phone has no theme.
  - Found on the way, faults of 64 bits: the skin server kept places in its shared memory as
    addresses; Avkon read the settings of its layout from an address that is not a multiple of 8;
    some casts in Avkon, its key sounds and the state manager.
  - Slow: the software OpenVG took two powers for each pixel with our 128-bit `pow()`, minutes for
    a screen. With roots by Newton's method it is done in seconds.
  - Not done: the 360x800 layout at twice the size (5.19).
  - Next: that, then stage E.
- 2026-12-31 — The debug build of Avkon, and CI that sees when it fails.
  - One address in `EIKHFDLG.CPP`, in code only for debug, is whole now (ADR 0046). The debug build
    is complete, and `run.py window --debug` passes.
  - The release build passes on Linux since headers are found whatever their capital letters.
  - The step of CI that builds uses bash on Windows too. PowerShell reported only its last command,
    so runs passed there whose debug build had stopped.
- 2026-12-31 — All of Symbian is in the repo, Qt too
  ([ADR 0050](../decisions/0050-all-of-symbian-in-the-repo.md)).
  - 132 packages more or completed, one commit each: 284,284 files, 6.25 GB. `package.py` brings
    them as Git objects, so they are Symbian's bytes; files that we changed stay as they are.
  - Check: the plan of the build (programs, headers, sources) is the same as before the import.
  - The build tool skips the tests and documents of a component, and lists of exports for Symbian's
    compilers of before the common C++ ABI.
  - Headers that a source writes with other capital letters are found on Linux too: the build tool
    gives Clang a list of those names, 1,107 of them.
  - Next: the first ROM with Avkon, as `PROGRESS.md` says.
- 2026-12-31 — Tasks 5.18 and 5.21, Avkon compiles and links
  ([ADR 0049](../decisions/0049-avkon-without-the-phone.md)).
  - `avkon.dll`, Uikon's controls and dialogs, the skin server, the icon server, the SVG engine, the
    layouts of 360x640 and the servers they use: about 120 more programs, all of Symbian's source.
  - Check: every function that a program needs is in another program of the build.
  - The build tool: the list of phone features, icon files, S60's pictures out of their `.zip`,
    exports into Symbian's own tree. `mif.py` packs icons.
  - An old fault of Symbian: the comparison of two pictures in the SVG engine took pixels for an
    address.
  - Not done: nothing of this has run yet.
  - Next: task 5.19, layouts, and the first Avkon app.
- 2026-12-31 — Tasks 5.13 to 5.17, the app framework
  ([ADR 0048](../decisions/0048-apps-without-avkon-first.md)).
  - The control environment, the text layout (ETEXT, FORM, TAGMA), the app architecture with its
    server, the view server, input methods, the backup server and content access.
  - Check: `run.py app`: the app server lists the apps, starts one by its name, and it draws a line
    in English and one in Arabic; a picture is compared; a touch reaches it; the escape key ends it.
  - Check: `run.py texttest`: 38 scripts of Symbian's own tests of ETEXT and FORM.
  - Found on the way, old faults of Symbian that its compiler hid: the check of a text's format
    depended on which side of a plus is worked out first; the app server cancelled a request that
    was not active, when no installer runs; the view server asked for a state before it looked
    whether the connection had failed.
  - The build tool: `DEBUGLIBRARY` counts now in the debug build (without it `servicetest --debug`
    did not link); a `.def` file can be one that a package exports; the types `ani` and `plugin3`.
  - `t_storoom` and Symbian's test of number formatting need a console: they run with `shelltest`.
  - Expectations that changed: `TTIMES1.script` gives its test a heap of 4 MB in place of 1 MB, for
    900 documents with 64-bit addresses. In the build tool's tests, `ani` is no longer an error.
  - Tests left out: `form_formbenchmark` only measures time, and writes it to a drive E:;
    `form_formhindi` needs a font that was never released; Symbian's own tests of `apparc` and
    `cone` are apps that need Avkon.
  - Not done: Uikon's controls and dialogs, and icons; both need Avkon and moved to stage D.
  - Next: task 5.18, the stubs of ADR 0007.
- 2026-12-31 — Tasks 5.7 to 5.12, pictures, letters and windows
  ([ADR 0047](../decisions/0047-windows-drawn-by-software.md)).
  - GDI, BITGDI, the font store with FreeType, the bitmap server, the screen driver and the older
    window server, which draws by software. The start-up starts the window server, and that starts
    the first program.
  - Check: `run.py window`: two programs with windows, one over the other, with text in English and
    Arabic; a picture taken by QEMU is compared; keys and touches reach the right window.
  - Check: `run.py drawtest`: 36 scripts of Symbian's own tests, run by its TestExecute.
  - Found by those tests, all faults of 64 bits: the bitmap server stopped on a cache whose entries
    did not start on 8 bytes; compressed pictures kept half the address of a function; a picture
    inside a resource file was read from an odd address.
  - Found on the way, old faults of Symbian: the line breaker compared with a range that was never
    set; two test files had lost their CRs in the public source, and are whole again.
  - Expectations that changed in Symbian's tests: `tcompressed.cpp` now expects that a picture in
    the ROM is not compressed (it read a pixel there); `TDefect.cpp` had lists one value too short;
    `TAlphaBlend.cpp` and `TCLIP.CPP` run the shorter set that Symbian used for its slow builds, and
    alpha blending gets a larger heap, as our screen is far larger than theirs.
  - Tests left out: the glyph atlas and glyph data (need OpenVG); four cases of glyph selection
    (need fonts that were never released); outlines and shadows of letters (need Monotype's
    program); programs read when needed (three scripts; demand paging is not there).
  - An assertion of the debug window server is left out: it wants a window with the focus, also when
    the last window has gone.
  - Not covered: `TFntStoreServer`, Symbian's tests of the font store alone.
  - Next: task 5.13, the control environment.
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
  - Expectations that changed in the build tool's tests: two `.mmp` files of one name are allowed
    now and get their own folders; a resource block is no longer an error.
  - Tests left out: `t_storcrypt` (needs encryption), `t_baflutils` (needs the bitmap server),
    BAFL's `t_match` (the kernel's test has the same name), `t_rsc` (its files were made with Perl),
    `t_bafldefect` (needs a DLL for another language), Symbian's own of `charconv` (need
    TestExecute).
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
