"""tokoguma: 3D-printable quadruped robot (RobStride RS02 x 12, Raspberry Pi 5) - parametric CAD.

Command line (``uv run tokoguma <command>``):

    build   export STEP / STL / GLB / BOM CSV into ./out
    check   run the interference checks over the joint range
    info    print the main dimensions and the mass budget
    guide   render the illustrated assembly guide (docs/assembly.md, needs Blender)
"""

from __future__ import annotations

import sys
import time
from pathlib import Path


def _robot_with_harness(pose=None, with_lids=True):
    from . import assembly as asm
    from . import harness as hz
    from .geom import group

    r = asm.robot(pose, with_lids=with_lids)
    return group("tokoguma_with_harness", list(r.children) + [hz.harness_model()])


def build(out: Path) -> None:
    from build123d import export_gltf, export_step, export_stl

    from . import assembly as asm
    from . import bom
    from . import harness as hz
    from . import parts_body as pb
    from .geom import group
    from .kin import stand_pose
    from .params import P

    t0 = time.time()
    (out / "step" / "parts").mkdir(parents=True, exist_ok=True)
    (out / "stl").mkdir(parents=True, exist_ok=True)
    (out / "glb").mkdir(parents=True, exist_ok=True)

    parts = bom.printed_parts()
    for p in parts:
        export_step(p["model"], out / "step" / "parts" / f"{p['name']}.step")
        export_stl(p["shape"], out / "stl" / f"{p['name']}.stl", tolerance=0.02, angular_tolerance=0.15)
    print(f"[{time.time() - t0:5.1f}s] printed parts: {len(parts)} STEP + STL (print orientation)")

    pose = asm.Pose.stand(280.0)
    full = _robot_with_harness(pose)
    export_step(full, out / "step" / "tokoguma_assembly.step")
    th, g = stand_pose(280.0)
    export_step(asm.leg_module(th, g), out / "step" / "leg_module_left.step")
    print(f"[{time.time() - t0:5.1f}s] assembly STEP")

    gl = dict(linear_deflection=0.08, angular_deflection=0.3, binary=True)
    export_gltf(full, str(out / "glb" / "robot.glb"), **gl)
    export_gltf(_robot_with_harness(pose, with_lids=False), str(out / "glb" / "robot_open.glb"), **gl)
    export_gltf(group("body_open", list(pb.body_assembly(with_lids=False).children) + [k for k in hz.harness_model().children if not k.label.startswith(("W2", "W3"))]), str(out / "glb" / "body_open.glb"), **gl)
    leg = asm.leg_module(th, g)
    legh = [k for k in hz.harness_model().children if k.label.endswith("-FL")]
    from build123d import Pos

    export_gltf(group("leg_FL", [Pos(P.hip_x, P.body.hip_y, 0) * leg] + legh), str(out / "glb" / "leg_module.glb"), **gl)
    export_gltf(asm.robot(asm.Pose.stand(170.0)), str(out / "glb" / "robot_crouch.glb"), **gl)
    print(f"[{time.time() - t0:5.1f}s] GLB for rendering")

    bom.write_csv(out / "bom")
    bom.write_markdown(Path("docs") / "bom.md")
    print(f"[{time.time() - t0:5.1f}s] BOM CSV")
    info()


def check() -> None:
    from . import checks as ck
    from . import parts_body as pb
    from .assembly import LEGS, Pose
    from .kin import stand_pose
    from .params import P

    lg = P.leg
    t0 = time.time()
    total = 0
    thetas = [lg.hfe_min, -35.0, 0.0, 35.0, lg.hfe_max]
    gammas = [lg.knee_min, 65.0, 90.0, 115.0, lg.knee_max]
    for side, ks in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        n = 0
        for th in thetas:
            for g in gammas:
                tl = th if ks > 0 else -th
                cl = ck.leg_clashes(tl, g, ks, include_static=(n == 0), side=side)
                n += 1
                total += len(cl)
                for a, b, v in cl:
                    print(f"  leg side={side} knee_sign={ks} theta={tl} gamma={g}: {a} x {b} = {v:.0f} mm3")
        print(f"[{time.time() - t0:5.1f}s] leg module side={side:+d} knee_sign={ks:+d}: {n} poses checked")
    st = ck.static_body_clashes()
    total += len(st)
    for a, b, v in st:
        print(f"  body: {a} x {b} = {v:.0f} mm3")
    print(f"[{time.time() - t0:5.1f}s] body + electronics static check: {len(st)} clashes")
    body = ck.body_bodies()
    for i, sp in enumerate(pb.seat_spacers()):
        body[f"body.seat_spacer_{i + 1}"] = sp
    th, g = stand_pose(280.0)
    poses = {
        "stand 280": Pose.stand(280.0),
        "crouch 150": Pose.stand(150.0),
        "tall 330": Pose.stand(330.0),
        "abduct +35": Pose({l: (lg.haa_range, th, g) for l in LEGS}),
        "adduct -15": Pose({l: (-15.0, th, g) for l in LEGS}),
        "FL adduct -35": Pose({"FL": (-lg.haa_range, th, g)}),
        "thigh +70 knee 40": Pose({l: (0.0, 70.0, 40.0) for l in LEGS}),
        "thigh +70 knee 140": Pose({l: (0.0, 70.0, 140.0) for l in LEGS}),
        "thigh -70 knee 40": Pose({l: (0.0, -70.0, 40.0) for l in LEGS}),
        "thigh +70 knee 60 abduct +35": Pose({l: (lg.haa_range, 70.0, 60.0) for l in LEGS}),
        "thigh +70 knee 60 adduct -10": Pose({l: (-10.0, 70.0, 60.0) for l in LEGS}),
    }
    for label, pose in poses.items():
        cl = ck.robot_clashes(pose, body=body)
        total += len(cl)
        print(f"[{time.time() - t0:5.1f}s] robot pose '{label}': {len(cl)} clashes")
        for a, b, v in cl:
            print(f"     {a} x {b} = {v:.0f} mm3")
    print("assembly paths (parts moved along the directions shown in docs/assembly.md):")
    ap = ck.assembly_path_checks()
    total += len(ap)
    print(f"[{time.time() - t0:5.1f}s] assembly-path check: {len(ap)} clashes")
    print("TOTAL CLASHES:", total)


def info() -> None:
    from . import bom
    from .params import P

    print(P.summary())
    mb = bom.mass_budget()
    print("mass budget [g]: " + ", ".join(f"{k}={v:.0f}" for k, v in mb.items()))


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
    if cmd == "build":
        build(Path(sys.argv[2]) if len(sys.argv) > 2 else Path("out"))
    elif cmd == "check":
        check()
    elif cmd == "info":
        info()
    elif cmd == "guide":
        from .guide_doc import write_doc

        write_doc(Path("docs") / "assembly.md", Path("out") / "guide", force="--force" in sys.argv)
    else:
        print(__doc__)
        raise SystemExit(2)
