<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

<p align="center">
  <img src="assets/logo/noon-icon-dark.svg" width="120" alt="Noon OS logo">
</p>

<h1 align="center">Noon OS · نون</h1>

<p align="center"><i>Classic soul, modern core.</i></p>

Noon OS keeps Symbian alive: the whole Symbian^3 system, rebuilt in 64-bit, simple and
fast on modest hardware. That means the EKA2 real-time kernel, the original Avkon/S60
interface and, through emulation, the original apps and games.

It is a personal project, built in the open. It runs in QEMU first; the Samsung Galaxy
A21s comes later.

**Status:** Phase 2 is finished: two Symbian threads take turns in QEMU, on a 64-bit
nanokernel. Phase 3, the full kernel, has started. See [docs/PROGRESS.md](docs/PROGRESS.md).

## The road

1. The nanokernel compiles for 64-bit
2. Two Symbian threads take turns in QEMU
3. The full kernel runs a program
4. Files and a text shell
5. The Avkon home screen
6. Original apps, emulated
7. The Galaxy A21s

## Documentation

- [docs/PLAN.md](docs/PLAN.md): philosophy, phases and gates
- [docs/PROGRESS.md](docs/PROGRESS.md): current phase, tasks and open questions
- [docs/decisions/](docs/decisions/): architecture decision records
- [CLAUDE.md](CLAUDE.md): project rules

## Licensing

The packages imported from the Symbian Foundation release, now `symbian/kernelhwsrv/`, are
under the Eclipse Public License 1.0. New Noon OS code, such as `symbian/qemu/` and
`symbian/buildtools/`, is under the Apache License 2.0. The texts are in
[LICENSES/](LICENSES/). The Noon OS name and logo are trademarks; see
[TRADEMARKS.md](TRADEMARKS.md).

## Contributing

The repo is public to read. Outside pull requests are not accepted yet; issues are
welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

Noon OS is based on the Symbian Platform source code released under the EPL.
It is not affiliated with Nokia, HMD Global, the Symbian Foundation or Samsung.

A RuqoomTech project.
