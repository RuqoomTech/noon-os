<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Contributing to Noon OS

Thank you for your interest.

Noon OS is public to read, but **outside pull requests are not accepted yet**
(ADR 0003). The project is early and its foundations are still moving.

What helps right now:

- **Issues.** Bug reports, questions, and pointers to Symbian source, documentation or
  hardware facts for the Exynos 850 and Galaxy A21s.
- **Sources.** If you know where a missing Symbian package or a hardware detail is
  documented, open an issue with the link.

When pull requests open, this file will describe the process, the sign-off rule and
the licensing checks.

## Licensing

- Files under `symbian/` stay under their upstream Eclipse Public License.
- All other files are under the Apache License 2.0.
- Every file carries an SPDX header; `reuse lint` must pass.
- Samsung's kernel source (GPL-2.0) is used for reference only. Never copy or translate
  its code into Noon OS.
