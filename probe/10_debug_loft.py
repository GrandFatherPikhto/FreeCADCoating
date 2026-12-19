"""Диагностика твёрдого loft-семени на капсуле."""

import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50
N = 32
DELTA = 0.05
DEPTH = 0.15


def capsule():
    a1 = Part.Arc(V(0, -3, 3), V(0, 0, 0), V(0, 3, 3))
    l1 = Part.makeLine(V(0, 3, 3), V(0, 3, 7))
    a2 = Part.Arc(V(0, 3, 7), V(0, 0, 10), V(0, -3, 7))
    l2 = Part.makeLine(V(0, -3, 7), V(0, -3, 3))
    face = Part.Face(Part.Wire([a1.toShape(), l1, a2.toShape(), l2]))
    solid = face.extrude(V(16, 0, 0))
    solid.translate(V(-8, 0, 0))
    return solid


def bezier_curve(p0, p1, p2, p3):
    c = Part.BSplineCurve()
    c.buildFromPolesMultsKnots([p0, p1, p2, p3], [4, 4], [0.0, 1.0], False, 3)
    return c


def section_points(shape, p, direction, limit=50.0):
    line = Part.makeLine(p, p + direction * limit)
    cut = shape.section(line)
    points = []
    for vertex in cut.Vertexes:
        q = V(vertex.Point.x, vertex.Point.y, vertex.Point.z)
        if all((q - other).Length > 1e-7 for other in points):
            points.append(q)
    points.sort(key=lambda q: (q - p).Length)
    return points


def inspect(name, shape):
    print("%s: type=%s valid=%s orientation=%s solids=%d vol=%.6f" % (
        name, shape.ShapeType, shape.isValid(), shape.Orientation,
        len(shape.Solids), shape.Volume))
    for i, f in enumerate(shape.Faces):
        print("   face %d %-14s area=%9.5f orient=%s" % (
            i, f.Surface.__class__.__name__, f.Area, f.Orientation))
    for i, s in enumerate(shape.Solids):
        print("   solid %d orient=%s vol=%.6f" % (i, s.Orientation, s.Volume))


core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])


def make_wires(count, ruled=False, inner=0.29, depth=0.15):
    wires = []
    for k in range(count):
        theta = 2.0 * math.pi * k / count
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        p = exit_point + er * BIG_R
        q = section_points(core, p, -d)[0]
        uu, vv = base_face.Surface.parameter(q)
        n = base_face.normalAt(uu, vv)
        if n.dot(d) < 0:
            n = -n
        m = d.cross(er)
        t = n.cross(m)
        t.normalize()
        if t.dot(er) > 0:
            t = -t
        w = exit_point + d * L + er * R
        k0 = 2.0 / 3.0 * (BIG_R - R)
        k1 = 2.0 / 3.0 * L
        p1 = q + t * k0
        p2 = w - d * k1
        zq = (q - exit_point).dot(d)
        curve = bezier_curve(q, p1, p2, w).toShape()
        wi = exit_point + d * (L - DELTA) + er * inner
        b1 = exit_point + er * inner + d * (zq - depth)
        b2 = exit_point + er * BIG_R + d * (zq - depth)
        wire = Part.Wire([curve, Part.makeLine(w, wi), Part.makeLine(wi, b1),
                          Part.makeLine(b1, b2), Part.makeLine(b2, q)])
        wires.append(wire)
    return wires


wires = make_wires(N)
loft = Part.makeLoft(wires, True, False, True, 3)
inspect("loft solid", loft)

try:
    loft.check(True)
    print("check ok")
except Exception as exc:
    print("check:", type(exc).__name__, exc)

fixed = loft.copy()
print("fix:", fixed.fix(1e-7, 1e-7, 1e-7))
inspect("fixed", fixed)
fused = core.fuse(loft)
inspect("core.fuse(loft)", fused)
print("solids volumes:", [round(s.Volume, 6) for s in fused.Solids])
print("common:", core.common(loft).Volume)

loft8 = Part.makeLoft(make_wires(8), True, False, True, 3)
inspect("loft8", loft8)
fused8 = core.fuse(loft8)
inspect("core.fuse(loft8)", fused8)

loftr = Part.makeLoft(make_wires(16), True, True, True, 1)
inspect("loft-ruled16", loftr)
fuser = core.fuse(loftr)
inspect("core.fuse(loftr)", fuser)
