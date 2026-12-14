"""Blender batch renderer.

blender -b -P tools/render_blender.py -- model.glb out_prefix [view ...] [--res W H] [--samples N] [--zoom Z]
Views: iso, iso2, isob, front, back, left, right, top, bottom (ortho camera).
The glTF is imported as-is (Y-up converted by the importer), colours come from
the material base colours written by build123d.
"""
import math
import sys

import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
views, res, samples, zoom = [], (1400, 1050), 32, 1.0
i = 2
while i < len(argv):
    a = argv[i]
    if a == "--res":
        res = (int(argv[i + 1]), int(argv[i + 2])); i += 3
    elif a == "--samples":
        samples = int(argv[i + 1]); i += 2
    elif a == "--zoom":
        zoom = float(argv[i + 1]); i += 2
    else:
        views.append(a); i += 1
views = views or ["iso"]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
mn = mathutils.Vector((1e9,) * 3)
mx = mathutils.Vector((-1e9,) * 3)
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ mathutils.Vector(c)
        mn = mathutils.Vector(map(min, mn, w))
        mx = mathutils.Vector(map(max, mx, w))
    for poly in o.data.polygons:
        poly.use_smooth = False
ctr = (mn + mx) / 2
size = (mx - mn).length
for mat in bpy.data.materials:
    if mat.node_tree:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Roughness"].default_value = 0.55
            bsdf.inputs["Metallic"].default_value = 0.0

scn = bpy.context.scene
scn.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    used = False
    for d in prefs.devices:
        d.use = d.type == "CUDA"
        used = used or d.use
    scn.cycles.device = "GPU" if used else "CPU"
except Exception as e:  # noqa: BLE001
    print("GPU setup failed:", e)
scn.cycles.samples = samples
scn.cycles.use_denoising = True
scn.render.resolution_x, scn.render.resolution_y = res
scn.render.film_transparent = False
scn.view_settings.view_transform = "Standard"
scn.view_settings.look = "None"
world = bpy.data.worlds.new("w")
scn.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (1, 1, 1, 1)
bg.inputs[1].default_value = 0.85
for rot, energy in (((50, 10, 30), 2.2), ((60, 0, 200), 0.8)):
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = energy
    sun.angle = 0.4
    so = bpy.data.objects.new("sun", sun)
    scn.collection.objects.link(so)
    so.rotation_euler = tuple(math.radians(a) for a in rot)
cam = bpy.data.cameras.new("cam")
co = bpy.data.objects.new("cam", cam)
scn.collection.objects.link(co)
scn.camera = co
cam.type = "ORTHO"
cam.clip_start = 0.0005 * size
cam.clip_end = 100 * size
# Blender world after glTF import is Z-up with the model's +X = Blender +X, model +Y = Blender +Y
dirs = {
    "iso": (1, -1.25, 0.75), "iso2": (-1, 1.25, 0.7), "iso3": (1, 1.25, 0.75), "iso4": (-1, -1.25, 0.7),
    "isob": (1, -1.2, -0.8), "isob2": (-1, 1.2, -0.8),
    "front": (1, 0, 0), "back": (-1, 0, 0), "left": (0, 1, 0), "right": (0, -1, 0),
    "top": (0, 0, 1), "bottom": (0, 0.0001, -1), "plan": (0, 0, 1),
    "shell": (0.86, 1.65, 0.65),
    "frame": (0.5, -1.4, 1.3),
    "beams": (0.93, -1.7, 0.49),
    "corner": (0.85, 1.2, 0.88),
}
aspect = res[0] / res[1]
for vname in views:
    d = mathutils.Vector(dirs[vname]).normalized()
    co.location = ctr + d * size * 3
    up = "Y"
    # A straight-down camera has no unique roll. Match XY drill coordinates.
    co.rotation_euler = (0, 0, 0) if vname == "plan" else (-d).to_track_quat("-Z", up).to_euler()
    bpy.context.view_layer.update()
    # fit ortho scale to the projected bounding box
    inv = co.matrix_world.inverted()
    xs, ys = [], []
    for o in objs:
        for c in o.bound_box:
            p = inv @ (o.matrix_world @ mathutils.Vector(c))
            xs.append(p.x); ys.append(p.y)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    co.location = co.matrix_world @ mathutils.Vector((cx, cy, 0))
    # Blender AUTO scales by the larger render axis (including portrait).
    cam.ortho_scale = max(w, h * aspect) * 1.06 / (zoom * min(aspect, 1.0))
    if vname == "shell":
        # Detail view in the robot frame. Include the cassette and top guard.
        co.location = mathutils.Vector((0, 0, 0.022)) + d * size * 3
        cam.ortho_scale = 0.55
    scn.render.filepath = f"{out}_{vname}.png"
    bpy.ops.render.render(write_still=True)
    print("rendered", scn.render.filepath)
