# DBS_SplatTrain - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Matte splats: a copy of a splat whose splats inside a FieldShape are white and the rest opaque
black (plain Python: Nuke ships no numpy).

Rendered through the track camera it gives a matte of what the shape holds, with the splat's own
occlusion (black splats in front cover it) and soft edges. Up to three shapes, one per channel
(red, green, blue). Positions, sizes and opacity stay as they are; the copy has SH degree 0 (one
colour per splat), so it is about 4 times lighter.

A splat is inside a shape when its centre is: the same test GeoDeletePoints makes, so the matte
holds exactly the splats a GeoDeletePoints with that FieldShape deletes.

FieldShape (Nuke 17): the shape in its local space, moved by its transform (translate, rotate,
scale...). Shapes, as Nuke draws them (checked against GeoDeletePoints renders):
  sphere     radius, centred
  ellipsoid  the bounds box's half sizes as radii, around its centre
  box        the bounds box
  cylinder   radius, height, along Y, centred
  cone       radius at the bottom, top radius at the top, height, along Y, centred
  torus      radius (ring), minor radius (tube), around Y
  line_segment  point a to point b, radius around it (a capsule)
  plane      below the XZ plane (y <= 0)
"""

import array
import math
import os
import sys

from .splat_ply import PlyError, header

C0 = 0.28209479177387814          # SH degree 0: colour = 0.5 + C0 * f_dc
SHAPES = ("sphere", "ellipsoid", "box", "cylinder", "torus", "cone", "plane", "line_segment")
KEEP = ("x", "y", "z", "opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3")


# ---- the shape --------------------------------------------------------------------------

def matrix_from_rows(text):
    """A FieldShape's transform from Tcl 'value <node>.matrix' (its full transform at the current
    frame, rows: ' {1 0 0 tx} {0 1 0 ty} ...'; it matches the node's own matrix exactly, with
    skew and pivots) -> 16 floats, column-major."""
    rows = [float(v) for v in text.replace("{", " ").replace("}", " ").split()]
    if len(rows) != 16:
        raise ValueError("not a 4x4 matrix: %r" % text)
    return [rows[r * 4 + c] for c in range(4) for r in range(4)]


def inverse(m):
    """Inverse of a 4x4 affine matrix given as 16 floats, column-major (Nuke's order: the last
    four are the translation). Returns the same layout."""
    a = [[m[c * 4 + r] for c in range(3)] for r in range(3)]       # 3x3, rows
    t = [m[12], m[13], m[14]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
           - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-20:
        raise ValueError("the shape's transform is flat (a scale of 0)")
    inv = [[0.0] * 3 for _ in range(3)]
    for r in range(3):
        for c in range(3):
            r1, r2 = [i for i in range(3) if i != c]
            c1, c2 = [i for i in range(3) if i != r]
            minor = a[r1][c1] * a[r2][c2] - a[r1][c2] * a[r2][c1]
            inv[r][c] = (-1) ** (r + c) * minor / det
    it = [-(inv[r][0] * t[0] + inv[r][1] * t[1] + inv[r][2] * t[2]) for r in range(3)]
    out = [0.0] * 16
    for c in range(3):
        for r in range(3):
            out[c * 4 + r] = inv[r][c]
    out[12], out[13], out[14], out[15] = it[0], it[1], it[2], 1.0
    return out


def inside_test(shape):
    """A function (x, y, z) -> bool in the shape's local space. shape: dict with 'shape' and its
    parameters (radius, height, minor_radius, top_radius, bounds [6], point_a, point_b)."""
    kind = shape["shape"]
    r = float(shape.get("radius", 0.5))
    h = float(shape.get("height", 1.0))
    if kind == "sphere":
        rr = r * r
        return lambda x, y, z: x * x + y * y + z * z <= rr
    if kind in ("box", "ellipsoid"):
        x0, y0, z0, x1, y1, z1 = (float(v) for v in shape.get("bounds", (-0.5, -0.5, -0.5, 0.5, 0.5, 0.5)))
        if kind == "box":
            return lambda x, y, z: x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1
        cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
        ax, ay, az = (max(abs(x1 - x0) / 2, 1e-9), max(abs(y1 - y0) / 2, 1e-9), max(abs(z1 - z0) / 2, 1e-9))
        return lambda x, y, z: ((x - cx) / ax) ** 2 + ((y - cy) / ay) ** 2 + ((z - cz) / az) ** 2 <= 1.0
    if kind == "cylinder":
        rr, hh = r * r, h / 2
        return lambda x, y, z: -hh <= y <= hh and x * x + z * z <= rr
    if kind == "cone":
        top, hh = float(shape.get("top_radius", 0.3)), h / 2

        def cone(x, y, z):
            if not -hh <= y <= hh:
                return False
            rad = r + (top - r) * (y + hh) / h if h else r
            return x * x + z * z <= rad * rad
        return cone
    if kind == "torus":
        minor = float(shape.get("minor_radius", 0.3))
        mm = minor * minor

        def torus(x, y, z):
            q = math.sqrt(x * x + z * z) - r
            return q * q + y * y <= mm
        return torus
    if kind == "line_segment":
        ax, ay, az = (float(v) for v in shape.get("point_a", (0, 0, 0)))
        bx, by, bz = (float(v) for v in shape.get("point_b", (0, 1, 0)))
        dx, dy, dz = bx - ax, by - ay, bz - az
        dd = dx * dx + dy * dy + dz * dz or 1e-20
        rr = r * r

        def capsule(x, y, z):
            t = ((x - ax) * dx + (y - ay) * dy + (z - az) * dz) / dd
            t = 0.0 if t < 0 else (1.0 if t > 1 else t)
            px, py, pz = x - ax - t * dx, y - ay - t * dy, z - az - t * dz
            return px * px + py * py + pz * pz <= rr
        return capsule
    if kind == "plane":
        return lambda x, y, z: y <= 0.0
    raise ValueError("unknown shape: %s" % kind)


# ---- the matte splat --------------------------------------------------------------------

def write_matte(src, dst, shapes):
    """Write dst: src's splats, white (per channel) inside shapes[i] for channel i (0 red,
    1 green, 2 blue; None = no shape for it), black elsewhere. Each shape: dict with 'matrix'
    (16 floats, column-major, the FieldShape's transform) and the shape's parameters.
    Returns (number of splats inside each shape, total)."""
    n, props, start, _ = header(src)
    missing = [p for p in KEEP if p not in props]
    if missing:
        raise PlyError("no '%s' property: is it a Gaussian splat? %s" % (missing[0], src))
    k = len(props)
    with open(src, "rb") as f:
        f.seek(start)
        vals = array.array("f")
        vals.frombytes(f.read(n * k * 4))
    if len(vals) < n * k:
        raise PlyError("file is shorter than its header says: %s" % src)
    if sys.byteorder != "little":
        vals.byteswap()

    tests = []
    for s in shapes:
        if s is None:
            tests.append(None)
            continue
        m = inverse(s["matrix"])
        tests.append((m, inside_test(s)))

    ix, iy, iz = props.index("x"), props.index("y"), props.index("z")
    keep = [props.index(p) for p in KEEP]
    white, black = 0.5 / C0, -0.5 / C0
    out = array.array("f")
    counts = [0] * len(tests)
    for r in range(0, n * k, k):
        x, y, z = vals[r + ix], vals[r + iy], vals[r + iz]
        col = [black, black, black]
        for c, test in enumerate(tests):
            if test is None:
                continue
            m, inside = test
            lx = m[0] * x + m[4] * y + m[8] * z + m[12]
            ly = m[1] * x + m[5] * y + m[9] * z + m[13]
            lz = m[2] * x + m[6] * y + m[10] * z + m[14]
            if inside(lx, ly, lz):
                col[c] = white
                counts[c] += 1
        out.extend(vals[r + i] for i in keep[:3])
        out.extend(col)
        out.extend(vals[r + i] for i in keep[3:])
    if sys.byteorder != "little":
        out.byteswap()

    names = list(KEEP[:3]) + ["f_dc_0", "f_dc_1", "f_dc_2"] + list(KEEP[3:])
    head = "ply\nformat binary_little_endian 1.0\ncomment DBS_SplatTrain matte of %s\nelement vertex %d\n" % (
        os.path.basename(src), n)
    head += "".join("property float %s\n" % p for p in names) + "end_header\n"
    tmp = dst + ".part"
    with open(tmp, "wb") as f:
        f.write(head.encode("ascii"))
        out.tofile(f)
    if os.path.exists(dst):
        os.remove(dst)
    os.rename(tmp, dst)
    return counts, n
