# Noon OS — Phase 4 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-31 — Task 4.1, `hal.dll`.
  - `halcfg.py` writes the board's settings as C++, as Symbian's `halcfg.pl` did. For the template
    board both give the same tables. The settings of our board are in `virt/hal/`.
  - Six more of Symbian's tests run: `t_buf`, `t_hashtab`, `t_time`, `t_semutx`, `t_timer`, `t_inf`.
    `run.py e32test` takes several names.
  - Found by `t_hashtab`: a set of pointers wrote 8 bytes into the next element, because a size was
    compared with 12, three pointers of 4 bytes. It is fixed, and the rest of the kernel and the user
    library has no other comparison like it.
  - Found by reading: setting the click volume asked for the loudest value and gave the address 0 to
    put it in, a mistake of Symbian's.
  - Tests changed: `t_time` sets the language settings itself, as `t_lex`; `t_timer` stops Clang from
    reading a status only once; `t_buf` hands `TRealX` to `Format` as plain bytes. The build tool's
    own test lists seven programs more.
  - Check: 50 programs pass in release and debug.
  - Not covered: `t_chunk`, `t_svr` and `t_atomic` need the loader (4.5). Attributes of the screen,
    keyboard and mouse answer "not supported" until there are drivers.
  - Next: task 4.2, the file server compiles.
