# Security policy

## Supported versions

Only the latest release receives fixes. The snap updates itself, so most users
are on the latest release already.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through
[GitHub's vulnerability reporting](https://github.com/durguto/gtkdraw/security/advisories/new)
instead, with the steps to reproduce it and the version you tested.

You should get a reply within a week. Once the problem is confirmed, a fix is
released as soon as possible and the advisory is published with credit to you,
unless you prefer otherwise.

## What counts

GTKDraw opens files from disk and shows them in a WebKit web view, so these are
in scope:

- a drawing file that runs script, reaches the network or reads other files when
  opened
- writing, renaming, moving or trashing files outside the folder the user chose
- ways around the snap's confinement that the app itself makes possible

Bugs in Excalidraw, WebKitGTK or snapd themselves belong to those projects.
