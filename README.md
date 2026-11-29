<p align="center">
  <img src="data/com.durguto.GTKDraw.svg" width="96" height="96" alt="">
</p>

<h1 align="center">GTKDraw</h1>

<p align="center">
  Edit <a href="https://excalidraw.com">Excalidraw</a> drawings as plain files, in a native GNOME app.<br>
  <a href="https://gtkdraw.durguto.com">gtkdraw.durguto.com</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="data/screenshots/dark.png">
  <img src="data/screenshots/light.png" alt="GTKDraw with a folder of drawings in the sidebar and a flowchart open on the canvas">
</picture>

GTKDraw opens a folder of `.excalidraw` files and lets you sketch in them. The canvas
is Excalidraw, running in WebKitGTK; everything around it is GTK 4 and libadwaita:
the sidebar, tabs, tool bar, menus and dialogs. It works offline and follows your
light or dark style, accent color, font and language.

GTKDraw is not affiliated with the Excalidraw project.

## Features

- **Your files, your folders.** The sidebar shows a drawings folder with subfolders
  as groups. Create, rename, duplicate, drag between groups or move to the trash.
- **Tabs.** Open several drawings, reopen a closed one, and pick up where you left
  off after a restart.
- **Saves as you draw.** If another program changes a drawing, GTKDraw reloads it,
  and it never silently overwrites changes made elsewhere.
- **Search everything.** Find drawings by name or by the text written in them.
- **Feels native.** GTK tool bar with shortcut hints, touchpad pinch to zoom,
  keyboard shortcuts, PNG and SVG export.

## Install

The snap is on its way to the Snap Store. Until then, build it from source.

On Ubuntu 26.04, or any system with GTK 4.10+, libadwaita 1.8+ and WebKitGTK 6.0:

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0
git clone https://github.com/durguto/gtkdraw && cd gtkdraw
```

Building the canvas needs Node.js and npm:

```sh
cd web && npm ci --ignore-scripts && npm run build && cd ..
python3 -m gtkdraw
```

To install it for your user, with a desktop entry and `.excalidraw` file
association, run `./install.sh`; `./install.sh --uninstall` removes it.

### Snap

To build and install the snap locally (uses LXD):

```sh
snapcraft pack
sudo snap install --dangerous ./gtkdraw_*.snap
```

## Contributing

Bug reports, translations and pull requests are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md). Each translation is one JSON file in
`gtkdraw/locale/`, and [`tr.json`](gtkdraw/locale/tr.json) is a complete example.
Report security problems privately, as described in [SECURITY.md](SECURITY.md).
Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Notes

GTKDraw selects GTK's GL renderer (`GSK_RENDERER=gl`, or `ngl` before GTK 4.24)
unless you set `GSK_RENDERER` yourself. On some GPUs, GTK's Vulkan renderer cannot
import WebKit's frames and copies each one through the CPU.

## License

MIT, see [LICENSE](LICENSE). Excalidraw is MIT licensed, © 2020 Excalidraw.
