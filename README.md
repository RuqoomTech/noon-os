<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

<p align="center">
  <img src="assets/logo/noon-icon-dark.svg" width="120" alt="Noon OS logo">
</p>

<h1 align="center">Noon OS · نون</h1>

<p align="center"><i>Classic soul, modern core.</i></p>

Noon OS is an all-64-bit port of the Symbian^3 platform to modern ARM hardware:
the EKA2 real-time kernel, the original Avkon/S60 interface and the Symbian C++ APIs,
rebuilt with Clang for AArch64. User-side code is also brought up on a 64-bit Windows
emulator. The first target device is the Samsung Galaxy A21s (Exynos 850).

**Status:** Phase 0, setup and audit. Nothing boots yet. See
[docs/PROGRESS.md](docs/PROGRESS.md).

## Goals for 1.0 "Kufi"

- Boots to the Avkon home screen on the Galaxy A21s
- Daily offline use: audio, battery and sleep, USB file transfer, built-in apps
- Language picker on first boot (Arabic, English)
- A QEMU image anyone can run

## Documentation

- [docs/PROGRESS.md](docs/PROGRESS.md): current phase, tasks and open questions
- [docs/decisions/](docs/decisions/): architecture decision records
- [CLAUDE.md](CLAUDE.md): working summary of the plan and project rules

## Licensing

- Code under `symbian/` comes from the Symbian Foundation release and stays under its
  original Eclipse Public License.
- All other files are under the Apache License 2.0.
- Every file carries license information in the [REUSE](https://reuse.software) format.
  License texts are in [LICENSES/](LICENSES/).
- The Noon OS name and logo are trademarks; see [TRADEMARKS.md](TRADEMARKS.md).

## Contributing

The repo is public to read. Outside pull requests are not accepted yet; issues are
welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

Noon OS is based on the Symbian Platform source code released under the EPL.
It is not affiliated with Nokia, HMD Global, the Symbian Foundation or Samsung.

A RuqoomTech project.
