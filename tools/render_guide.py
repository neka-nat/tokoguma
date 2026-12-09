"""Blender batch renderer for the assembly-guide panels.

    blender -b -P tools/render_guide.py -- manifest.json result.json

manifest.json : {"panels": [{"name", "glb", "png", "view": [x, y, z], "up": [x, y, z],
                 "res": [w, h], "fill": 0.74, "samples": 24, "bbox": [[min], [max]],
                 "points": [[x, y, z], ...]}, ...]}          (model units: mm)
result.json   : {name: {"px": [[u, v], ...], "res": [w, h]}}  pixel position of every point

Each panel is rendered with a transparent film (the alpha channel is used by
the annotation step to find empty space for the balloons) and Freestyle
outlines, with an orthographic camera looking from `view` toward the model.
"""
import json
import math
import sys

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
manifest = json.load(open(argv[0]))
results = {}


def setup_scene(res, samples):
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
    scn.render.resolution_percentage = 100
    scn.render.film_transparent = True
    scn.render.image_settings.file_format = "PNG"
    scn.render.image_settings.color_mode = "RGBA"
    scn.view_settings.view_transform = "Standard"
    scn.view_settings.look = "None"
    world = bpy.data.worlds.new("w")
    scn.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = 0.95
    # outlines
    try:
        scn.render.use_freestyle = True
        scn.render.line_thickness_mode = "ABSOLUTE"
        scn.render.line_thickness = 1.1
        vl = bpy.context.view_layer
        vl.use_freestyle = True
        fs = vl.freestyle_settings
        fs.crease_angle = math.radians(140)
        ls = fs.linesets.new("outline")
        ls.select_silhouette = True
        ls.select_border = True
        ls.select_crease = True
        ls.linestyle.color = (0.10, 0.11, 0.13)
        ls.linestyle.thickness = 1.1
    except Exception as e:  # noqa: BLE001
        print("freestyle unavailable:", e)
    return scn


def render_panel(p):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = tuple(p.get("res", (1200, 900)))
    scn = setup_scene(res, p.get("samples", 24))
    bpy.ops.import_scene.gltf(filepath=p["glb"])
    objs = [o for o in scn.objects if o.type == "MESH"]
    mn = mathutils.Vector((1e9,) * 3)
    mx = mathutils.Vector((-1e9,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            mn = mathutils.Vector(map(min, mn, w))
            mx = mathutils.Vector(map(max, mx, w))
        for poly in o.data.polygons:
            poly.use_smooth = False
    for mat in bpy.data.materials:
        if mat.node_tree:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Roughness"].default_value = 0.6
                bsdf.inputs["Metallic"].default_value = 0.0
    # model (mm) -> blender scale
    bmn, bmx = mathutils.Vector(p["bbox"][0]), mathutils.Vector(p["bbox"][1])
    # glTF is written in metres with the same axes as the model.  The model bbox
    # (not always tight for rotated curved parts) is only used as a sanity check.
    scale = 0.001
    ratio = (mx - mn).length / max((bmx - bmn).length, 1e-9) / scale
    if not 0.9 < ratio < 1.1:
        print(f"WARNING {p['name']}: unexpected model/blender scale ratio {ratio:.3f}")
    ctr = (mn + mx) / 2
    size = (mx - mn).length

    for rot, energy in (((50, 10, 30), 2.0), ((60, 0, 200), 0.7)):
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy = energy
        sun.angle = 0.5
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
    d = mathutils.Vector(p["view"]).normalized()
    up = mathutils.Vector(p.get("up", (0, 0, 1))).normalized()
    # camera axes: -Z looks along -d, +Y is the projection of `up`
    zc = d
    xc = up.cross(zc).normalized()
    yc = zc.cross(xc).normalized()
    rot = mathutils.Matrix((xc, yc, zc)).transposed()
    co.matrix_world = mathutils.Matrix.Translation(ctr + d * size * 3) @ rot.to_4x4()
    bpy.context.view_layer.update()
    inv = co.matrix_world.inverted()
    xs, ys = [], []
    for o in objs:
        for c in o.bound_box:
            q = inv @ (o.matrix_world @ mathutils.Vector(c))
            xs.append(q.x)
            ys.append(q.y)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    co.matrix_world = mathutils.Matrix.Translation(co.matrix_world @ mathutils.Vector((cx, cy, 0))) @ rot.to_4x4()
    aspect = res[0] / res[1]
    cam.ortho_scale = max(w, h * aspect) / p.get("fill", 0.74)
    if p.get("focus"):                      # manual framing: centre point + width of the view (mm)
        q = inv @ (mathutils.Vector(p["focus"][0]) * scale)
        co.matrix_world = mathutils.Matrix.Translation(co.matrix_world @ mathutils.Vector((q.x - cx, q.y - cy, 0))) @ rot.to_4x4()
        cam.ortho_scale = p["focus"][1] * scale
    bpy.context.view_layer.update()

    scn.render.filepath = p["png"]
    bpy.ops.render.render(write_still=True)
    px = []
    for pt in p.get("points", []):
        v = world_to_camera_view(scn, co, mathutils.Vector(pt) * scale)
        px.append([v.x * res[0], (1.0 - v.y) * res[1]])
    results[p["name"]] = {"px": px, "res": list(res)}
    print("rendered", p["name"])


for panel in manifest["panels"]:
    render_panel(panel)
json.dump(results, open(argv[1], "w"))
