"""Export an assembly to GLB for rendering.  usage: quick_view.py what out.glb [args]"""
import sys

from build123d import export_gltf

from tokoguma import assembly as asm
from tokoguma.kin import stand_pose
from tokoguma.onboard.assembly import HEIGHT

what, out = sys.argv[1], sys.argv[2]
if what == "leg":
    h = float(sys.argv[3]) if len(sys.argv) > 3 else HEIGHT
    th, g = stand_pose(h)
    shape = asm.leg_module(th, g)
elif what == "robot":
    h = float(sys.argv[3]) if len(sys.argv) > 3 else HEIGHT
    shape = asm.robot(asm.Pose.stand(h))
else:
    raise SystemExit("unknown")
export_gltf(shape, out, binary=True, linear_deflection=0.08, angular_deflection=0.3)
print("exported", out)
