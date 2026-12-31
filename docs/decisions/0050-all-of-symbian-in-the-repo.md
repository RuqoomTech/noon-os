<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0050 — All of Symbian is in the repo

Date: 2026-12-31. Status: Accepted, by Omar's decision. Replaces ADR 0012 and the copying rule of
ADR 0044, and changes ADR 0007 on Qt.

## Context

Until now a part of Symbian came into the repo when the first program needed it. Omar wants all of
it here: every package will be used and updated, those written with Qt too.

## Decision

- Every package of the public Symbian^3 source is in `symbian/`, whole, with its tests and
  documents: the system (`os`), the middleware (`mw`), the apps (`app`), the adaptations for
  hardware, the public headers and the old build tools. Qt 4 and Nokia's Orbit (`hb`) are among
  them.
- `symbian/buildtools/import/package.py` brings them, one commit for each, as the same bytes. Files
  that were here keep our changes. `UPSTREAM.md` in each package names its commit.
- Places: `symbian/<package>/`, as before. The adaptations are in `symbian/adaptation/`, because one
  is called Qemu, which Windows cannot tell from our `symbian/qemu`. Symbian's build tools are
  beside ours in `symbian/buildtools/`. The headers of the public API are in `symbian/publicapi/`, and the
  kit's build tools in `symbian/devbuild/`.
- `symbian/components.txt` now lists what the build uses, not what is here.
- **Qt is a part of the system to port**, after Avkon. What was changed to do without it
  (ADR 0007, ADR 0049) stays until Qt runs.

## Left out

- 68 files of Cypress's USB driver for the BeagleBoard. They are marked "confidential and
  proprietary information", "unpublished", and a public repo cannot take a file back.
- Two files whose names differ from another file only in capital letters, with the same content.
- 18 packages that are empty in the public source, and the repositories that are not a part of the
  system: interim tools, incubator projects and documents.

## Consequences

- About 303,000 files and 6.5 GB. A first clone takes long; `git sparse-checkout` can leave folders
  out of a working copy.
- The source holds Symbian's and Nokia's test certificates with their private keys. They were public
  since 2010 and protect nothing. Nothing of ours may ever be signed with them.
- Some old tools in it are ready-made programs of others. We keep them as they are, and do not run
  or ship them, as ADR 0006 says for `kernelhwsrv`.
