#!/bin/sh
# Installs for the current user only (no sudo). To remove: ./install.sh --uninstall
set -eu
cd "$(dirname "$0")"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin/gtkdraw"
ID=com.durguto.GTKDraw
APP="$DATA/gtkdraw"
refresh() {
  touch "$DATA/icons/hicolor" 2>/dev/null || true
  [ -f "$DATA/icons/hicolor/icon-theme.cache" ] && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
  update-desktop-database -q "$DATA/applications" 2>/dev/null || true
  update-mime-database "$DATA/mime" 2>/dev/null || true
}
if [ "${1:-}" = "--uninstall" ]; then
  rm -rf "$APP/gtkdraw"; rmdir "$APP" 2>/dev/null || true
  rm -f "$BIN" "$DATA/applications/$ID.desktop" "$DATA/mime/packages/gtkdraw-mime.xml" \
        "$DATA/icons/hicolor/scalable/apps/$ID.svg" \
        "$DATA/icons/hicolor/symbolic/apps/$ID-symbolic.svg" \
        "$DATA/metainfo/$ID.metainfo.xml"
  refresh
  echo "Removed. Your drawings and settings were left alone."
  exit 0
fi
[ -f gtkdraw/web/index.html ] || { echo "Build first: cd web && npm ci --ignore-scripts && npm run build" >&2; exit 1; }
mkdir -p "$APP" "$HOME/.local/bin" "$DATA/applications" "$DATA/mime/packages" "$DATA/icons/hicolor/scalable/apps" "$DATA/icons/hicolor/symbolic/apps" "$DATA/metainfo"
rm -rf "$APP/gtkdraw"
cp -r gtkdraw "$APP/gtkdraw"
rm -rf "$APP/gtkdraw/__pycache__"
cat > "$BIN" <<EOF
#!/bin/sh
PYTHONPATH="$APP" exec /usr/bin/python3 -m gtkdraw "\$@"
EOF
chmod +x "$BIN"
# GNOME Shell only picks up a new Name once the entry disappears and comes back.
ENTRY="$DATA/applications/$ID.desktop"
if [ -f "$ENTRY" ] && [ "$(sed -n 's/^Name=//p' "$ENTRY")" != "$(sed -n 's/^Name=//p' "data/$ID.desktop")" ]; then
  rm -f "${ENTRY:?}"; refresh; sleep 3
fi
sed "s#@BIN@#\"$BIN\"#" "data/$ID.desktop" > "$DATA/applications/.$ID.tmp"
mv "$DATA/applications/.$ID.tmp" "$ENTRY"
cp "data/$ID.svg" "$DATA/icons/hicolor/scalable/apps/"
cp "data/$ID-symbolic.svg" "$DATA/icons/hicolor/symbolic/apps/"
cp data/gtkdraw-mime.xml "$DATA/mime/packages/"
cp "data/$ID.metainfo.xml" "$DATA/metainfo/"
refresh
echo "Installed: $BIN"
