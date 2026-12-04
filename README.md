<p align="center">
  <img src="assets/logo/noon-icon-dark.svg" width="120" alt="Noon OS logo">
</p>

<h1 align="center">Noon OS · نون</h1>

<p align="center"><i>Classic soul, modern core.</i></p>

Noon OS is an all-64-bit port of the Symbian^3 platform to modern ARM hardware.
The EKA2 real-time kernel, the original Avkon/S60 interface and the Symbian C++ APIs,
rebuilt with Clang for AArch64. The first target device is the Samsung Galaxy A21s
(Exynos 850).

**Status:** Phase 0, setup and audit. Nothing boots yet.

## Goals for 1.0 "Kufi"

- Boots to the Avkon home screen on the Galaxy A21s
- Daily offline use: audio, battery and sleep, USB file transfer, built-in apps
- Language picker on first boot (Arabic, English)
- A QEMU image anyone can run

## Licensing

- Code under `symbian/` comes from the Symbian Foundation release and stays under the
  Eclipse Public License 2.0.
- All new code is under the Apache License 2.0.
- Every file carries an SPDX license header. See `LICENSES/`.

Noon OS is based on the Symbian Platform source code released under the EPL.
It is not affiliated with Nokia, HMD Global or the Symbian Foundation.

A RuqoomTech project.
