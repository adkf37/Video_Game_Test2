#!/usr/bin/env bash
# Run from the repository root on Linux x86_64. Keep tools outside the image.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
release=https://github.com/godotengine/godot-builds/releases/download/4.6.3-stable
fetch() {
  curl -fsSL --retry 3 --max-time 420 "$release/Godot_v4.6.3-stable_$1" -o "$tmp/$1"
  echo "$2  $tmp/$1" | sha256sum -c -
}
fetch linux.x86_64.zip d0bc2113065e481c9c2c2b2c37daa4e8be3fe9e27f0ab9ab0b6096e9a37907f3
fetch export_templates.tpz 3fbe2c0e2dec9d537ab9ec97bcf8da91dcf23357fc51f67092dd068d839290a8
export XDG_DATA_HOME="$tmp/data" XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache"
templates="$XDG_DATA_HOME/godot/export_templates/4.6.3.stable"
mkdir -p "$templates" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
unzip -q "$tmp/linux.x86_64.zip" -d "$tmp"
unzip -jq "$tmp/export_templates.tpz" '*/web_nothreads_release.zip' '*/web_nothreads_debug.zip' -d "$templates"
godot="$tmp/Godot_v4.6.3-stable_linux.x86_64"
chmod +x "$godot"
"$godot" --version
# On a fresh clone the autoload can resolve its audio preloads before the
# first import finishes. Warm the cache, then run the strict import and export.
"$godot" --headless --path godot --import >"$tmp/import.log" 2>&1 || { tail -100 "$tmp/import.log"; exit 1; }
python3 tools/build_web.py --godot "$godot" "$@"
for suite in race_smoke boundary_test mobile_test hazard_test; do
  timeout 120 "$godot" --headless --path godot --fixed-fps 60 --script "res://tests/$suite.gd" 2>&1 | tee "$tmp/$suite.log"
  grep -Eq 'RESULT: [1-9][0-9]* checks, 0 failures' "$tmp/$suite.log"
  if grep -q 'SCRIPT ERROR:' "$tmp/$suite.log"; then exit 1; fi
done
