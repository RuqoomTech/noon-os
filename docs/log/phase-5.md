# Noon OS — Phase 5 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-31 — Tasks 5.1 and 5.2, the resource and picture compilers
  ([ADR 0045](../decisions/0045-host-tools-in-python.md)).
  - `rcomp.py` makes `.rsc` files and their `.rsg` headers, `mbm.py` makes `.mbm` files and their
    `.mbg` headers. Both give the bytes of Symbian's own programs, which were built on this PC to
    compare.
  - Check: 2,786 resource files and 873 pictures; nine unit tests with bytes of Symbian's.
  - Not covered: the two tools run on their own; the build does not call them yet (5.3).
  - Next: task 5.3, the build tool takes many packages.
