"""Illustrated assembly guide - infrastructure.

A *step* (see guide_steps.py) owns one figure made of 1-2 *panels*.  A panel is
an exploded-view scene built from the CAD: already-assembled parts in grey,
the parts added in this step in colour, fasteners in red.  The scene is
rendered by Blender (tools/render_guide.py); balloons, motion arrows and screw
centre-lines are then drawn on top with Pillow, using the pixel positions of
the 3-D anchor points reported by the renderer.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from build123d import Color, Compound, Location, Part, Plane, Pos, Solid, Vector, export_gltf
from OCP.TopAbs import TopAbs_SOLID

from .geom import cyl_z, hexagon

ROOT = Path(__file__).resolve().parents[2]

GRAY = Color(0.74, 0.77, 0.81)
ORANGE = Color(0.97, 0.50, 0.08)
RED = Color(0.86, 0.10, 0.10)
STEEL = Color(0.55, 0.60, 0.68)
BLUE = Color(0.16, 0.42, 0.85)
NATURAL = None          # keep the colours of the vendor model


# ---------------------------------------------------------------------------
# small vector helpers (plain tuples)
# ---------------------------------------------------------------------------
def vadd(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def vnorm(a):
    n = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    return (a[0] / n, a[1] / n, a[2] / n)


def center(shape) -> tuple:
    bb = shape.bounding_box()
    return (0.5 * (bb.min.X + bb.max.X), 0.5 * (bb.min.Y + bb.max.Y), 0.5 * (bb.min.Z + bb.max.Z))


def moved_pt(loc: Location, p) -> tuple:
    q = loc * Pos(*p)
    return (q.position.X, q.position.Y, q.position.Z)


# ---------------------------------------------------------------------------
# colouring / placing
# ---------------------------------------------------------------------------
def paint(shape, color=None, inherit=None):
    """Independent copy of a shape tree; uniform `color`, or the original colours."""
    kids = list(getattr(shape, "children", ()) or ())
    own = getattr(shape, "color", None)
    if kids:
        return Compound(label=shape.label or "", children=[paint(k, color, own if own is not None else inherit) for k in kids])
    # Children store parent-relative locations -> place the copy at its global
    # location.  Built directly from the TopoDS (shares the geometry): Shape.located()
    # deep-copies the whole tree the leaf hangs in.
    w = shape.wrapped.Located(shape.global_location.wrapped)
    out = Solid(w) if w.ShapeType() == TopAbs_SOLID else Part(w)
    out.label = shape.label or ""
    c = color if color is not None else (own if own is not None else inherit)
    if c is not None:
        out.color = c
    return out


def place(model, origin, direction):
    """Put a fastener model (built along +z, seat plane z=0) at `origin`, shank along `direction`."""
    return Location(Plane(origin=Vector(*origin), z_dir=Vector(*direction))) * model


# ---------------------------------------------------------------------------
# fastener models: seat plane (underside of head / washer) at z=0, shank toward +z
# ---------------------------------------------------------------------------
def btn(d: float, length: float):
    """Button-head screw."""
    hd = {2: 3.8, 2.5: 4.7, 3: 5.7, 4: 7.6}[d]
    return cyl_z(d, 0, length) + cyl_z(hd, -0.55 * d, 0)


def cap(d: float, length: float, washer: bool = False):
    """Socket-head cap screw (optionally with a plain washer under the head)."""
    hd = {3: 5.5, 4: 7.0, 5: 8.5, 6: 10.0}[d]
    t = 0.8 if washer else 0.0
    out = cyl_z(d, -t, length - t) + cyl_z(hd, -t - d, -t)
    if washer:
        out += cyl_z(2 * d, -t, 0)
    return out


def hexb(d: float, length: float):
    """Hex-head bolt."""
    af, k = {6: (10.0, 4.0), 8: (13.0, 5.3)}[d]
    return cyl_z(d, 0, length) + hexagon(af, k, -k)


def nut(d: float, h: float | None = None):
    """Hex nut; seat plane z=0, body toward -z (the bolt enters from +z ... -z)."""
    af = {3: 5.5, 6: 10.0, 8: 13.0}[d]
    h = h or 0.8 * d
    return hexagon(af, h, -h) - cyl_z(d * 0.8, -h - 0.1, 0.1)


def washer(d: float, do: float, t: float):
    return cyl_z(do, -t, 0) - cyl_z(d + 0.4, -t - 0.1, 0.1)


def pin(d: float, length: float):
    return cyl_z(d, 0, length)


def standoff(af: float, h: float):
    return hexagon(af, h, 0)


def hex_key(short: float = 20.0, long: float = 63.0, s: float = 3.0):
    """L-shaped hex key: short arm along +z (tip at z=0 ... z=-short), long arm along +x."""
    from .geom import cyl_x

    return cyl_z(s, -short, 0) + cyl_x(s, 0, long, 0, -short)


# ---------------------------------------------------------------------------
# panel (one rendered view)
# ---------------------------------------------------------------------------
@dataclass
class Panel:
    view: tuple
    up: tuple = (0, 0, 1)
    fill: float = 0.72
    res: tuple = (1200, 900)
    tf: Location | None = None                     # scene transform (e.g. "on the bench" orientation)
    focus: tuple | None = None                     # ((x, y, z), width_mm): manual framing instead of fit-all
    kids: list = field(default_factory=list)
    arrows: list = field(default_factory=list)     # (p0, p1)
    lines: list = field(default_factory=list)      # (p0, p1) dashed centre-lines
    calls: list = field(default_factory=list)      # (label, point, qty, pref)
    texts: list = field(default_factory=list)      # (point, text)
    extra: list = field(default_factory=list)      # (call index, point): further leaders of a balloon

    # --- frame handling: callers always use the untransformed coordinates ----
    def _s(self, shape):
        return shape if self.tf is None else self.tf * shape

    def _p(self, p):
        return tuple(p) if self.tf is None else moved_pt(self.tf, p)

    def _d(self, d):
        return tuple(d) if self.tf is None else vsub(moved_pt(self.tf, d), moved_pt(self.tf, (0, 0, 0)))

    # --- geometry ---------------------------------------------------------
    def base(self, *shapes):
        """Parts that are already in place (grey)."""
        for s in shapes:
            self.kids.append(self._s(paint(s, GRAY)))
        return self

    def show(self, *shapes, color=NATURAL):
        """Parts drawn in place with their own (or a given) colour, no arrow."""
        for s in shapes:
            self.kids.append(self._s(paint(s, color)))
        return self

    def add(self, shape, off=(0, 0, 0), color=ORANGE, arrow=True, ref=None, a=(0.80, 0.28)):
        """A part added in this step, drawn displaced by `off` (exploded).

        Returns the centre of the displaced part.  `ref` is the point (in the
        assembled position) the motion arrow is attached to."""
        self.kids.append(self._s(Pos(*off) * paint(shape, color)))
        c = ref if ref is not None else center(shape)
        if arrow and any(abs(o) > 1e-6 for o in off):
            self.arrows.append((self._p(vadd(c, vmul(off, a[0]))), self._p(vadd(c, vmul(off, a[1])))))
        return vadd(c, off)

    def hw(self, model, seats, dist, color=RED, line=True, tip=0.0):
        """Fasteners at `seats` = [(origin, direction)], pulled back by `dist`
        against their insertion direction.  Returns the displaced origins."""
        out = []
        for o, d in seats:
            d = vnorm(d)
            p = vsub(o, vmul(d, dist))
            self.kids.append(self._s(place(paint(model, color), p, d)))
            if line and abs(dist) > 1e-6:
                self.lines.append((self._p(vadd(p, vmul(d, tip))), self._p(o)))
            out.append(p)
        return out

    # --- annotation -------------------------------------------------------
    def call(self, label, point, qty=None, pref=None, also=()):
        """Numbered balloon pointing at a 3-D point.  pref = preferred (dx, dy)
        direction of the balloon in the image (y down), else automatic.
        also = further points that get their own leader from the same balloon
        (use it when look-alike parts of different kinds sit side by side)."""
        self.calls.append((str(label), self._p(point), qty, pref))
        self.extra += [(len(self.calls) - 1, self._p(q)) for q in also]
        return self

    def arrow(self, p0, p1):
        self.arrows.append((self._p(p0), self._p(p1)))
        return self

    def line(self, p0, p1):
        self.lines.append((self._p(p0), self._p(p1)))
        return self

    def text(self, point, s):
        self.texts.append((self._p(point), s))
        return self

    def focus_on(self, point, width):
        self.focus = (self._p(point), float(width))
        return self

    # --- export -----------------------------------------------------------
    def points(self) -> list:
        pts = [c[1] for c in self.calls]
        for a, b in self.arrows:
            pts += [a, b]
        for a, b in self.lines:
            pts += [a, b]
        pts += [t[0] for t in self.texts]
        pts += [e[1] for e in self.extra]           # appended last: panels without them keep their cache key
        return [list(map(float, p)) for p in pts]

    def bbox(self):
        mn = [1e9] * 3
        mx = [-1e9] * 3
        for k in self.kids:
            bb = k.bounding_box()
            for i, (lo, hi) in enumerate(((bb.min.X, bb.max.X), (bb.min.Y, bb.max.Y), (bb.min.Z, bb.max.Z))):
                mn[i] = min(mn[i], lo)
                mx[i] = max(mx[i], hi)
        return [mn, mx]


@dataclass
class Step:
    sid: str                     # "A1"
    title: str
    panels: list                 # [Panel, ...]
    parts: list                  # [(label, name, qty, note)]
    text: list                   # numbered instructions (markdown strings)
    checks: list = field(default_factory=list)
    tools: str = ""
    intro: str = ""


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def _sig(glb: Path, entry: dict) -> str:
    h = hashlib.sha1()
    h.update(glb.read_bytes())
    h.update(json.dumps({k: entry[k] for k in ("view", "up", "res", "fill", "samples", "points", "focus")}, sort_keys=True).encode())
    h.update((ROOT / "tools" / "render_guide.py").read_bytes())
    return h.hexdigest()


def render_steps(steps: list, work: Path, samples: int = 28, force: bool = False) -> dict:
    """Export + render every panel (cached).  Returns {panel_name: {"png", "px"}}."""
    (work / "glb").mkdir(parents=True, exist_ok=True)
    (work / "raw").mkdir(parents=True, exist_ok=True)
    cache_file = work / "cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    todo, out = [], {}
    for st in steps:
        for i, p in enumerate(st.panels):
            name = f"{st.sid}_{'abcd'[i]}"
            glb = work / "glb" / f"{name}.glb"
            export_gltf(Compound(label=name, children=p.kids), str(glb), binary=True, linear_deflection=0.08, angular_deflection=0.3)
            entry = {
                "name": name, "glb": str(glb), "png": str(work / "raw" / f"{name}.png"),
                "view": list(p.view), "up": list(p.up), "res": list(p.res), "fill": p.fill,
                "samples": samples, "bbox": p.bbox(), "points": p.points(),
                "focus": [list(p.focus[0]), p.focus[1]] if p.focus else None,
            }
            sig = _sig(glb, entry)
            hit = cache.get(name)
            if not force and hit and hit["sig"] == sig and Path(entry["png"]).exists():
                out[name] = {"png": entry["png"], "px": hit["px"]}
            else:
                entry["sig"] = sig
                todo.append(entry)
    if todo:
        blender = shutil.which("blender")
        if blender is None:
            raise SystemExit("Blender (>= 4) is required to render the guide figures")
        manifest, result = work / "manifest.json", work / "result.json"
        manifest.write_text(json.dumps({"panels": todo}))
        print(f"rendering {len(todo)} panel(s) with Blender ...")
        proc = subprocess.run([blender, "-b", "-P", str(ROOT / "tools" / "render_guide.py"), "--", str(manifest), str(result)],
                              capture_output=True, text=True)
        for ln in proc.stdout.splitlines():
            if ln.startswith(("rendered", "WARNING", "freestyle", "GPU setup")):
                print("  " + ln)
        if proc.returncode != 0 or not result.exists():
            print(proc.stdout[-3000:], proc.stderr[-3000:])
            raise SystemExit("Blender rendering failed")
        res = json.loads(result.read_text())
        for e in todo:
            cache[e["name"]] = {"sig": e["sig"], "px": res[e["name"]]["px"]}
            out[e["name"]] = {"png": e["png"], "px": res[e["name"]]["px"]}
        cache_file.write_text(json.dumps(cache))
    return out


# ---------------------------------------------------------------------------
# annotation (Pillow)
# ---------------------------------------------------------------------------
SS = 2                        # super-sampling factor of the overlay
C_INK = (28, 32, 40)
C_ARROW = (20, 105, 215)
C_LINE = (45, 95, 170)
BALLOON_R = 19


def _font(size: int, bold: bool = True):
    from PIL import ImageFont

    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _dashed(draw, p0, p1, fill, width, dash=14, gap=9):
    L = math.dist(p0, p1)
    if L < 1:
        return
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    t = 0.0
    while t < L:
        e = min(t + dash, L)
        draw.line([(p0[0] + ux * t, p0[1] + uy * t), (p0[0] + ux * e, p0[1] + uy * e)], fill=fill, width=width)
        t += dash + gap


def _arrow(draw, p0, p1, fill, width, head=30):
    L = math.dist(p0, p1)
    if L < 4:
        return
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    head = min(head, 0.6 * L)
    bx, by = p1[0] - ux * head, p1[1] - uy * head
    hw = head * 0.48
    for col, grow in (((255, 255, 255), 5), (fill, 0)):
        draw.line([p0, (bx, by)], fill=col, width=width + 2 * grow)
        g = grow * 1.6
        draw.polygon([(p1[0] + ux * g, p1[1] + uy * g), (bx - uy * (hw + g) - ux * g, by + ux * (hw + g) - uy * g),
                      (bx + uy * (hw + g) - ux * g, by - ux * (hw + g) - uy * g)], fill=col)


def annotate(raw_png: str, px: list, panel: Panel, tag: str = ""):
    """Composite the raw render on white and draw arrows / centre-lines / balloons."""
    import numpy as np
    from PIL import Image, ImageDraw

    src = Image.open(raw_png).convert("RGBA")
    W, H = src.size
    alpha = np.asarray(src)[:, :, 3]
    img = Image.new("RGB", src.size, (255, 255, 255))
    img.paste(src, mask=src.split()[3])
    img = img.resize((W * SS, H * SS), Image.LANCZOS)
    dr = ImageDraw.Draw(img)

    it = iter(px)
    call_px = [next(it) for _ in panel.calls]
    arrow_px = [(next(it), next(it)) for _ in panel.arrows]
    line_px = [(next(it), next(it)) for _ in panel.lines]
    text_px = [next(it) for _ in panel.texts]
    more_px = {}                      # call index -> pixel positions of its additional leaders
    for (ci, _), q in zip(panel.extra, it):
        more_px.setdefault(ci, []).append(q)
    S = lambda p: (p[0] * SS, p[1] * SS)  # noqa: E731

    # occupancy (1x): rendered objects + arrows; balloons look for free space
    occ = Image.fromarray(((alpha > 10) * 255).astype("uint8"))
    od = ImageDraw.Draw(occ)
    for a, b in line_px:
        _dashed(dr, S(a), S(b), C_LINE, 2 * SS)
    for a, b in arrow_px:
        _arrow(dr, S(a), S(b), C_ARROW, 5 * SS, head=17 * SS)
        od.line([tuple(a), tuple(b)], fill=255, width=22)
    occ_a = (np.asarray(occ) > 0).astype(np.int32)
    integ = np.pad(occ_a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def busy(x0, y0, x1, y1):
        x0, y0, x1, y1 = (int(max(0, min(v, lim))) for v, lim in ((x0, W), (y0, H), (x1, W), (y1, H)))
        return int(integ[y1, x1] - integ[y0, x1] - integ[y1, x0] + integ[y0, x0])

    f_num, f_qty, f_txt = _font(22 * SS), _font(19 * SS), _font(21 * SS)
    placed = []                       # (x0, y0, x1, y1) of balloons already placed
    R = BALLOON_R
    cx0, cy0 = W / 2, H / 2
    for ci, ((label, _, qty, pref), a_px) in enumerate(zip(panel.calls, call_px)):
        tips = [tuple(a_px)] + [tuple(q) for q in more_px.get(ci, [])]
        ax, ay = sum(t[0] for t in tips) / len(tips), sum(t[1] for t in tips) / len(tips)
        spread = max(math.hypot(t[0] - ax, t[1] - ay) for t in tips)
        qw = (dr.textlength("×" + str(qty), font=f_qty) / SS + 8) if qty else 0
        if pref is not None:
            n = math.hypot(*pref)
            dirs0 = (pref[0] / n, pref[1] / n)
        else:
            n = math.hypot(ax - cx0, ay - cy0) or 1.0
            dirs0 = ((ax - cx0) / n, (ay - cy0) / n) if n > 30 else (0.0, -1.0)
        a0 = math.atan2(dirs0[1], dirs0[0])
        best = None
        for dist in range(int(R + 22 + spread), int(330 + spread), 9):
            for k in range(0, 17):
                for sgn in ((1,) if k == 0 else (1, -1)):
                    ang = a0 + sgn * k * math.radians(11.25)
                    bx, by = ax + dist * math.cos(ang), ay + dist * math.sin(ang)
                    box = (bx - R - 5, by - R - 5, bx + R + qw + 5, by + R + 5)
                    if box[0] < 6 or box[1] < 6 or box[2] > W - 6 or box[3] > H - 6:
                        continue
                    if any(not (box[2] < q[0] or q[2] < box[0] or box[3] < q[1] or q[3] < box[1]) for q in placed):
                        continue
                    cost = dist + 2.2 * k * 11.25 * (0.6 if pref is None else 1.5) + 0.6 * busy(*box)
                    if best is None or cost < best[0]:
                        best = (cost, bx, by, box)
            if best is not None and best[0] < dist:      # cannot be beaten by farther candidates
                break
        if best is None:
            best = (0, ax + 60, ay - 60, (ax + 40, ay - 80, ax + 80, ay - 40))
        _, bx, by, box = best
        placed.append(box)
        # leaders (one per tip; white halos first so that crossing leaders stay readable)
        ends = []
        for tx_, ty_ in tips:
            L = math.hypot(tx_ - bx, ty_ - by) or 1.0
            ends.append(((bx + (tx_ - bx) / L * R, by + (ty_ - by) / L * R), (tx_, ty_)))
        for e0, e1 in ends:
            dr.line([S(e0), S(e1)], fill=(255, 255, 255), width=5 * SS)
        for e0, e1 in ends:
            dr.line([S(e0), S(e1)], fill=C_INK, width=2 * SS)
            dr.ellipse([S((e1[0] - 5, e1[1] - 5)), S((e1[0] + 5, e1[1] + 5))], fill=C_INK, outline=(255, 255, 255), width=SS)
        dr.ellipse([S((bx - R, by - R)), S((bx + R, by + R))], fill=(255, 255, 255), outline=C_INK, width=int(2.5 * SS))
        dr.text(S((bx, by)), label, font=f_num, fill=C_INK, anchor="mm")
        if qty:
            dr.text(S((bx + R + 4, by)), "×" + str(qty), font=f_qty, fill=C_INK, anchor="lm", stroke_width=3 * SS, stroke_fill=(255, 255, 255))
    for (tx, ty), (_, s) in zip(text_px, panel.texts):
        w = dr.textlength(s, font=f_txt) / SS
        dr.rounded_rectangle([S((tx - w / 2 - 9, ty - 17)), S((tx + w / 2 + 9, ty + 17))], radius=8 * SS, fill=(255, 255, 255), outline=C_ARROW, width=2 * SS)
        dr.text(S((tx, ty)), s, font=f_txt, fill=C_ARROW, anchor="mm")
    if tag:
        dr.text(S((16, 12)), tag, font=_font(26 * SS), fill=C_INK, anchor="la")
    return img.resize((W, H), Image.LANCZOS)


def compose(images: list):
    """Join panels side by side (thin separator)."""
    from PIL import Image

    if len(images) == 1:
        return images[0]
    gap = 14
    W = sum(i.width for i in images) + gap * (len(images) - 1)
    H = max(i.height for i in images)
    out = Image.new("RGB", (W, H), (255, 255, 255))
    x = 0
    for k, im in enumerate(images):
        out.paste(im, (x, 0))
        x += im.width + gap
        if k < len(images) - 1:
            for yy in range(H):
                out.putpixel((x - gap // 2, yy), (205, 208, 214))
    return out


def make_figures(steps: list, work: Path, img_dir: Path, samples: int = 28, force: bool = False) -> dict:
    rendered = render_steps(steps, work, samples=samples, force=force)
    img_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for st in steps:
        ims = []
        for i, p in enumerate(st.panels):
            name = f"{st.sid}_{'abcd'[i]}"
            tag = f"({'abcd'[i]})" if len(st.panels) > 1 else ""
            ims.append(annotate(rendered[name]["png"], rendered[name]["px"], p, tag))
        fig = compose(ims)
        path = img_dir / f"{st.sid}.png"
        fig.save(path, optimize=True)
        out[st.sid] = path
    return out
