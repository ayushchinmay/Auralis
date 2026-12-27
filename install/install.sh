#!/bin/sh
# Run as the desktop user, never with sudo.
set -eu
version=0.83.0
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
setup="Open-Computer-Use-$version-Setup.pyw"
if [ "$(id -u)" = 0 ]; then echo "Run setup as your desktop user." >&2; exit 2; fi
case "$#" in
  0) launch=yes ;;
  1) [ "$1" = "--no-launch" ] || exit 2; launch=no ;;
  *) exit 2 ;;
esac
cd "$here"
expected=$(awk -v file="$setup" '$2 == file { print $1 }' SHA256SUMS.txt)
actual=$(sha256sum "$setup" | cut -d ' ' -f 1)
[ -n "$expected" ] && [ "$actual" = "$expected" ] || { echo "Setup checksum mismatch." >&2; exit 2; }

ready() {
    python3 -I -B -c 'import sys, tkinter, gi, cairo, Xlib
assert sys.version_info >= (3,11)
gi.require_version("Gtk", "3.0")
gi.require_version("Atspi", "2.0")
from gi.repository import Gtk, Atspi' >/dev/null 2>&1
}
if ! ready; then
    if [ -x /usr/bin/apt-get ]; then
        set -- /usr/bin/apt-get --no-remove install python3 python3-tk python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-atspi-2.0 python3-xlib
    elif [ -x /usr/bin/dnf ]; then
        set -- /usr/bin/dnf install python3 python3-tkinter python3-gobject python3-cairo gtk3 at-spi2-core python3-xlib
    elif [ -x /sbin/apk ]; then
        set -- /sbin/apk add python3 python3-tkinter py3-gobject3 py3-cairo gtk+3.0 at-spi2-core py3-xlib
    else
        echo "Install Python 3.11+, Tk, GTK 3, PyGObject, Cairo, AT-SPI and Python Xlib for your distribution." >&2
        exit 2
    fi
    printf 'Missing desktop dependencies. Install with administrator rights?\n  sudo %s\nType yes to proceed: ' "$*"
    read -r answer && [ "$answer" = yes ] || exit 2
    if [ -x /usr/bin/sudo ]; then (cd / && /usr/bin/sudo "$@")
    elif [ -x /usr/bin/doas ]; then (cd / && /usr/bin/doas "$@")
    else echo "Ask your administrator to install the packages above." >&2; exit 2; fi
    ready || { echo 'Check that python3 selects the distribution Python 3.11+ with Tk.' >&2; exit 2; }
fi

# The application itself always runs unprivileged.
app="$HOME/.open-computer-use/app"
if [ ! -e "$HOME/.open-computer-use" ] && [ -f "$HOME/.skyfall-desktop/.owner" ]; then
    app="$HOME/.skyfall-desktop/app"
fi
if [ -d "$app" ]; then
    state=$(python3 -I -B "$setup" status)
    if [ "$state" != "Installed $version" ]; then python3 -I -B "$setup" update; fi
else
    python3 -I -B "$setup" install
fi
echo "Open Computer Use $version is ready in $app"
if [ "$launch" = yes ]; then exec python3 -I -B "$app/Open Computer Use.pyw"; fi
