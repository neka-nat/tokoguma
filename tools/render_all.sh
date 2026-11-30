#!/usr/bin/env bash
# Render the documentation images from out/glb/*.glb (requires Blender >= 4)
set -euo pipefail
cd "$(dirname "$0")/.."
R="$PWD/docs/img"; G="$PWD/out/glb"; mkdir -p "$R"
B="blender -b -P tools/render_blender.py --"
$B "$G/robot.glb"        "$R/robot"       iso iso2 left front top --samples 32 --res 1500 1100
$B "$G/robot_open.glb"   "$R/robot_open"  top iso3            --samples 32 --res 1500 1100
$B "$G/body_open.glb"    "$R/body_open"   top iso3 iso4       --samples 32 --res 1500 1100
$B "$G/leg_module.glb"   "$R/leg"         iso iso2 right left --samples 32 --res 1300 1100
$B "$G/robot_crouch.glb" "$R/robot_crouch" iso left           --samples 32 --res 1500 1100
