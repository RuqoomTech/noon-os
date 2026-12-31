# ADR 0042 — The screen, the keyboard and the pointer in QEMU

Date: 2026-12-31. Status: Accepted. Tasks 4.13, 4.14 and 4.16.

## Context

The virt board has no screen of its own. QEMU offers several: `ramfb`, where the machine names a
piece of its memory and QEMU shows it, and `virtio-gpu`, where every change must be sent. For keys
and touches it has virtio devices, and USB.

Symbian's window servers, of the text shell and of the graphics, draw straight into a screen's
memory.

## Decision

**`ramfb`, 720 x 1600, 32 bits for each pixel.** That is the 360 x 800 layout at 2x. `ramfb` has no
16-bit form. The driver, `variant/lcd.cpp`, follows Symbian's template for a board and answers the
same questions (`EHalGroupDisplay`). It says 270 pixels to the inch, which
makes it a screen of 6.5 inches.

**The keyboard is `virtio-keyboard`.** `variant/keyb.cpp` turns QEMU's key numbers into Symbian's.
Which letter a key gives is Symbian's own table, `keymap.cpp` of its board template, unchanged:
`ekdata.dll`.

**The pointer is `virtio-tablet`, used as a touch screen.** A position counts only while the left
button is down. `variant/xyin.cpp` does not use Symbian's shared code for touch screens
(`d_xyin.cpp`), which smooths the samples of a real panel. Phase 7 will need that one.

**Each driver stays quiet when QEMU has no such device,** so one ROM serves every test.

**`run.py` drives the machine over QEMU's QMP:** it types, touches and takes pictures.

## Alternatives

- `virtio-gpu`: changes show at once only if each is sent, which Symbian's drawing code does not
  do. It may come back for Phase 5 if two pictures must be swapped without a flicker.
- USB keyboard and tablet: a USB driver first.

## Consequences

- The screen cannot be switched off; Symbian's order to do so is only remembered.
- QEMU takes the picture from memory whenever it wants, so a half-drawn picture can show.
- `TVideoInfoV01` has the screen's address in 32 bits. Kernel addresses are the last 2 GB, so
  widening the number with its sign gives the whole address.
- Only the program that has registered as the window server gets keys and touches: Symbian's rule.
