#!/usr/bin/env bash
# Render the battery-powered robot and its service units.
set -euo pipefail
cd "$(dirname "$0")/.."
design="${1:-$PWD/out/main}/glb"
images="${2:-$PWD/docs/main/img}"
mkdir -p "$images"
render_main_view() {
    blender -b --factory-startup --python-exit-code 1 -t 4 -P tools/render_blender.py -- "${5:-$design}/$1.glb" "$images/$1" "$2" --res "$3" "$4" --samples 24
    test -s "$images/${1}_$2.png"
}
render_main_view robot iso3 1480 1040
render_main_view robot left 1360 1020
render_main_view robot shell 1380 1020
render_main_view skeleton beams 1540 960
render_main_view chassis_exploded frame 1540 960
render_main_view body shell 1250 1080
render_main_view frame_trial corner 1540 900 "$design/../tooling/glb"
render_main_view battery iso3 1000 720
render_main_view battery isob2 1000 720
render_main_view layers iso3 960 1540
render_main_view lower plan 1040 750
render_main_view body_open plan 1040 750
render_main_view pwr1 plan 1340 900
render_main_view pwr1 bottom 1340 900
render_main_view pdb1 plan 1000 860
render_main_view spreader plan 1000 740
