# GTKDraw

GTKDraw is a GTK 4 and libadwaita app for editing [Excalidraw](https://excalidraw.com)
drawings stored as plain `.excalidraw` files on your disk.

The canvas is Excalidraw, running in WebKitGTK. Everything around it is GTK: the
folder sidebar, tabs, tool bar, menus and dialogs. It works offline and follows the
system theme, accent color, font and language.

GTKDraw is not affiliated with the Excalidraw project.

## Features

- A folder of drawings in the sidebar, with groups (subfolders), drag and drop,
  rename, duplicate and move to trash
- Tabs, with session restore and reopening closed tabs
- Autosave; files changed by other programs reload automatically, and a conflict
  is never overwritten silently
- Search across file names and the text inside drawings
- PNG and SVG export

## Requirements

Ubuntu 26.04 or another distribution with GTK 4.10+, libadwaita 1.8+ and
WebKitGTK 6.0:

    sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0

Building the canvas also needs Node.js and npm.

## Building and running

    cd web
    npm ci --ignore-scripts
    npm run build
    cd ..
    python3 -m gtkdraw

To install for the current user, with a desktop entry and file association:

    ./install.sh
    ./install.sh --uninstall

To build the snap (uses LXD):

    snapcraft pack
    sudo snap install --dangerous ./gtkdraw_*.snap

## Translations

Interface strings are English. Translations live in `gtkdraw/locale/<language>.json`,
mapping each English string to its translation; see `tr.json`.

## Notes

GTKDraw selects GTK's GL renderer (`GSK_RENDERER=gl`, or `ngl` before GTK 4.24)
unless you set `GSK_RENDERER` yourself. On some GPUs, GTK's
Vulkan renderer cannot import WebKit's frames and copies each one through the CPU.

## License

MIT, see [LICENSE](LICENSE). Excalidraw is MIT licensed, Copyright (c) 2020
Excalidraw.
