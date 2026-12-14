"""Blender: exploded views in the left front hip frame. Distances are in mm."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1 :]
work = Path(args[0])
density, samples = map(int, args[1:3])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(work / "FL.glb"))
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    if any(d.type == "CUDA" for d in prefs.devices):
        for d in prefs.devices:
            d.use = d.type == "CUDA"
        scene.cycles.device = "GPU"
except TypeError:
    pass
scene.world = bpy.data.worlds.new("sky")
scene.world.use_nodes = True
sky = scene.world.node_tree.nodes["Background"].inputs
sky["Color"].default_value = (0.88, 0.94, 1, 1)
sky["Strength"].default_value = 0.77
lights = []
for power in (2.65, 1.4):
    data = bpy.data.lights.new("soft light", "SUN")
    data.energy = power
    data.angle = 0.45
    light = bpy.data.objects.new("light", data)
    scene.collection.objects.link(light)
    lights.append(light)
cam = bpy.data.cameras.new("camera")
camera = bpy.data.objects.new("guide", cam)
scene.collection.objects.link(camera)
scene.camera = camera
cam.type = "ORTHO"
cam.clip_start = 0.0002


def material(name, rgb, metal=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    inputs = mat.node_tree.nodes["Principled BSDF"].inputs
    inputs["Base Color"].default_value = (*rgb, 1)
    inputs["Metallic"].default_value = metal
    inputs["Roughness"].default_value = 0.38
    return mat


polymer = material("polymer", (0.072, 0.14, 0.205))
thigh = material("thigh", (0.91, 0.266, 0.029))
motor = material("motor", (0.038, 0.049, 0.065), 0.32)
steel = material("steel", (0.29, 0.38, 0.47), 0.65)
dark = material("fastener", (0.092, 0.148, 0.21), 0.62)
teal = material("machined", (0.013, 0.30, 0.255), 0.42)
gold = material("pin", (0.86, 0.38, 0.026), 0.4)
rubber = material("foot", (0.02, 0.027, 0.035))
colors = {
    polymer: "yoke_in yoke_out shank bulkhead",
    thigh: "thigh",
    motor: "RS02_body",
    rubber: "R10_assumed",
    teal: "HFE_shoe HAA_shoe KFE_fin crank lever_bush PHS6_A PHS6_B",
    dark: "bridge stud jam_A jam_B axle knee_nut crank_pin lever_pin HAA_M4 HFE_M4 KFE_M4 HAA_M3 HFE_M3",
    gold: "RS02_XT30PB(2+2) HAA_pins HFE_pins KFE_pins shim_inner shim_outer_05 shim_outer_10 crank_spacer lever_spacer seat_3mm M6_insert_nominal",
}
by_name = {key: mat for mat, names in colors.items() for key in names.split()}
parts = {}
for obj in list(scene.objects):
    if obj.type != "MESH":
        continue
    key = obj.name.split(".")[0]
    mat = by_name.get(key, steel)
    name = key if obj.parent.name == "leg_FL" else obj.parent.name
    parts.setdefault(name, []).append((obj, obj.matrix_world.copy()))
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True


def shot(name, size, eye, centre, width, *placements, up=(0, 0, 1)):
    """Offsets and the orthographic field width use the leg's local mm coordinates.

    Restore each imported world matrix first so explosions never accumulate.
    Export the camera basis for leader placement on the printed sheet.
    """
    offsets = {}
    for placement in placements:
        names, delta = (
            (placement, (0, 0, 0)) if isinstance(placement, str) else placement
        )
        for key in names.split():
            if key not in parts or key in offsets:
                raise ValueError((name, key))
            offsets[key] = Vector(delta)
    for key, group in parts.items():
        for obj, world in group:
            obj.hide_render = key not in offsets
            if not obj.hide_render:
                new = world.copy()
                new.translation += offsets[key] / 1000
                obj.matrix_world = new
    w, h = size
    normal = Vector(eye).normalized()
    right = Vector(up).cross(normal).normalized()
    vertical = normal.cross(right)
    camera.rotation_euler = Matrix((right, vertical, normal)).transposed().to_euler()
    camera.location = Vector(centre) / 1000 + normal * 1.4
    for lamp, direction in zip(
        lights, (normal - right + 1.6 * vertical, right + 0.4 * vertical - 0.5 * normal)
    ):
        lamp.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = w * density, h * density
    cam.ortho_scale = (width / 1000) * max(1, h / w)
    scene.render.filepath = str(work / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    info = [w, h, centre, width, list(right), list(vertical)]
    (work / (name + ".json")).write_text(json.dumps(info))


inner = "yoke_in M_HAA HAA_case_M3 M_HFE HFE_case_M3"
upper = "thigh HFE_shoe HFE_M3 HFE_M4 HFE_pins"
outer = "yoke_out KFE_fin M_KFE KFE_case_M3 crank KFE_M4 KFE_pins"
rod = "PHS6_A jam_A stud jam_B PHS6_B"
links = "crank_pin crank_spacer lever_pin lever_spacer"
lower = "shank lever_bush R10_assumed seat_3mm M6x15 M6_insert_nominal"
knee = (
    "608_0 608_1 collar shim_inner shim_outer_05 shim_outer_10 axle nut_washer knee_nut"
)
all_leg = f"{inner} {upper} {outer} bridge {rod} {links} {lower} {knee}"
shot("whole", (84, 116), (-0.56, 1, 0.22), (-40, 55, -124), 300, all_leg)
shot(
    "apart",
    (183, 143),
    (1, 0.42, 0.32),
    (-30, 60, -155),
    638,
    (inner, (0, -163, 0)),
    upper,
    (outer + " bridge", (0, 197, 0)),
    (rod + " " + links, (0, 89, 0)),
    (lower + " " + knee, (0, 0, -68)),
)
shot(
    "motors",
    (144, 74),
    (-0.94, -1, 0.39),
    (-19, -26, 9),
    300,
    "yoke_in M_HAA HAA_case_M3",
    ("M_HFE", (0, -106, 0)),
)
shot(
    "hub",
    (184, 77),
    (1, 0.41, 0.16),
    (0, 129, 9),
    322,
    inner,
    ("HFE_pins", (0, 27, 0)),
    ("HFE_shoe", (0, 61, 0)),
    ("thigh", (0, 104, 0)),
    ("HFE_M3", (0, 151, 0)),
    ("HFE_M4", (0, 201, 0)),
)
shot(
    "outside",
    (266, 91),
    (1, -0.42, 0.22),
    (0, 80, 6),
    394,
    ("KFE_M4", (0, -171, 0)),
    ("crank", (0, -117, 0)),
    ("KFE_pins", (0, -71, 0)),
    ("KFE_case_M3", (0, -39, 0)),
    "yoke_out",
    ("KFE_fin", (0, 62, 0)),
    ("M_KFE", (0, 139, 0)),
)
shot("plate", (70, 77), (0, 1, 0), (0, 82, 6), 116, "KFE_fin")
shot("arm", (77, 67), (0.07, -1, -0.15), (0, 90, 10), 151, outer)
shot(
    "rod",
    (160, 31),
    (0, 1, 0),
    (-66.09, 61.9, -43.06),
    225,
    rod,
    up=(0.86111, 0, -0.50842),
)
shot(
    "rodtop",
    (121, 63),
    (1, -0.55, 0.27),
    (-19, 39, 28),
    141,
    ("crank_pin", (0, -69, 0)),
    ("PHS6_A jam_A stud", (0, -33, 0)),
    ("crank_spacer", (0, -13, 0)),
    "crank",
)
shot(
    "joint",
    (81, 74),
    (-0.68, -1, 0.22),
    (-11, 77, 4),
    156,
    outer,
    rod,
    "crank_pin crank_spacer",
)
shot(
    "close",
    (144, 80),
    (1, -0.48, 0.32),
    (-32, 96, 4),
    327,
    inner,
    upper,
    (outer + " " + rod + " crank_pin crank_spacer", (0, 108, 0)),
)
shot(
    "pin",
    (155, 91),
    (1, 0.49, 0.26),
    (-110, 48, -128),
    142,
    ("lever_pin", (0, -66, 0)),
    ("PHS6_B jam_B stud", (0, -30, 0)),
    ("lever_spacer", (0, -12, 0)),
    "shank",
    ("lever_bush", (0, 27, 0)),
)
shot(
    "fork",
    (99, 81),
    (-0.46, 1, 0.31),
    (-91, 55, -152),
    126,
    "shank lever_bush lever_pin lever_spacer thigh PHS6_B jam_B stud",
    "608_0 608_1 collar",
    "axle shim_inner shim_outer_05 shim_outer_10 nut_washer knee_nut",
)
shot(
    "stack",
    (265, 54),
    (1, 0.4, 0.16),
    (-91.52, 54, -155),
    244,
    ("axle", (0, -94, 0)),
    ("shim_inner", (0, -35, 0)),
    ("608_0", (0, -16, 0)),
    "collar",
    ("608_1", (0, 16, 0)),
    ("shim_outer_05", (0, 32, 0)),
    ("shim_outer_10", (0, 45, 0)),
    ("nut_washer", (0, 60, 0)),
    ("knee_nut", (0, 78, 0)),
)
shot(
    "foot",
    (94, 104),
    (0, 1, 0),
    (6, 57.5, -323),
    110,
    "shank",
    ("M6_insert_nominal", (10.17, 0, -17.22)),
    ("seat_3mm", (17.8, 0, -30.14)),
    ("R10_assumed M6x15", (27.97, 0, -47.36)),
)
shot(
    "wall",
    (251, 93),
    (-0.29, -1, 0.19),
    (-170, -6, 8),
    493,
    ("HAA_M4", (-270, 0, 0)),
    ("HAA_M3", (-214, 0, 0)),
    ("bulkhead", (-156, 0, 0)),
    ("HAA_shoe", (-93, 0, 0)),
    ("HAA_pins", (-46, 0, 0)),
    inner,
)
shot(
    "mounted",
    (98, 79),
    (-0.8, -1, 0.04),
    (-95, -30, 19),
    238,
    "bulkhead HAA_M3 HAA_M4 HAA_shoe HAA_pins",
    all_leg,
)
shot(
    "forkopen",
    (91, 71),
    (1, -0.45, 0.18),
    (-91.5, 63, -150),
    136,
    "thigh collar",
    ("608_0", (0, -20, 0)),
    ("608_1", (0, 20, 0)),
    ("shim_inner", (0, -40, 0)),
    ("shim_outer_05", (0, 38, 0)),
    ("shim_outer_10", (0, 52, 0)),
)
shot(
    "retained",
    (79, 70),
    (-1, 0, 0),
    (-100, 0, 0),
    74,
    "bulkhead HAA_M3 HAA_M4 HAA_shoe HAA_pins",
    all_leg,
)
