#!/bin/bash
# Config refresh handles Mango and Waybar. User services live outside that tree.
set -euo pipefail

service_dir="$HOME/.config/service/omvoid-voice"
if [[ ! -e "$service_dir" && ! -L "$service_dir" ]]; then
  # runsvdir may already be watching. The down marker must precede the run file.
  mkdir -p "$service_dir"
  touch "$service_dir/down"
  install -m755 "$OMVOID_PATH/default/services/sv_runsvdir_local/omvoid-voice/run" "$service_dir/run"
fi

if ! python3 -I -c 'import cairo, gi; gi.require_version("GtkLayerShell", "0.1")' 2>/dev/null; then
  echo 'For the OMVOID Voice overlay, run sudo xbps-install gtk-layer-shell python3-gobject python3-cairo'
fi
