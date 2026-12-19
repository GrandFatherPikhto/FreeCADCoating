"""Сборка твёрдого наплыва на цилиндрическом днище и булевы операции."""

import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50
TH = 0.30
N = 32


def capsule():
    a1 = Part.Arc(V(0, -3, 3), V(0, 0, 0), V(0, 3, 3))
    l1 = Part.makeLine(V(0, 3, 3), V(0, 3, 7))
    a2 = Part.Arc(V(0, 3, 7), V(0, 0, 10), V(0, -3, 7))
    l2 = Part.makeLine(V(0, -3, 7), V(0, -3, 3))
    face = Part.Face(Part.Wire([a1.toShape(), l1, a2.toShape(), l2]))
    solid = face.extrude(V(16, 0, 0))
    solid.translate(V(-8, 0, 0))
    return solid


def cubic_curve(p0, p1, p2, p3):
    c = Part.BSplineCurve()
    c.buildFromPolesMultsKnots([p0, p1, p2, p3], [4, 4], [0.0, 1.0], False, 3)
    return c


def section_line(shape, p, direction, limit=50.0):
    line = Part.makeLine(p, p + direction * limit)
    cut = shape.section(line)
    points = []
    for vertex in cut.Vertexes:
        q = V(vertex.Point.x, vertex.Point.y, vertex.Point.z)
        if all((q - other).Length > 1e-7 for other in points):
            points.append(q)
    points.sort(key=lambda q: (q - p).Length)
    return points


def report(name, shape):
    bb = shape.optimalBoundingBox()
    bad = [i for i, f in enumerate(shape.Faces) if f.Area <= 1e-9]
    zero = [i for i, e in enumerate(shape.Edges) if e.Length <= 1e-9]
    print("%s: type=%s valid=%s solids=%d vol=%.6f faces=%d edges=%d bad=%s zero=%s bbox=(%0.3f..%0.3f,%0.3f..%0.3f,%0.3f..%0.3f)" % (
        name, shape.ShapeType, shape.isValid(), len(shape.Solids), shape.Volume,
        len(shape.Faces), len(shape.Edges), bad, zero,
        bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))


def meniscus(E, exit_point, d):
    e1 = V(1, 0, 0)
    e2 = d.cross(e1)
    base_face = min(E.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])
    rows = []
    for k in range(N):
        theta = 2.0 * math.pi * k / N
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        p = exit_point + er * BIG_R
        hits = section_line(E, p, -d)
        if not hits:
            raise AssertionError("нет проекции theta=%.3f" % theta)
        q = hits[0]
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
        rows.append((er, q, q, q + t * k0, w - d * k1, w))
    edges = [cubic_curve(row[2], row[3], row[4], row[5]).toShape() for row in rows]
    loft = Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 3)
    print("loft: faces=%d valid=%s" % (len(loft.Faces), loft.isValid()))
    face = loft.Faces[0]
    h_max = max(-(row[1] - exit_point).dot(d) for row in rows)
    depth = h_max + 0.2
    deep_center = exit_point - d * depth
    rulings = []
    for k in range(N):
        er, q = rows[k][0], rows[k][1]
        deep = deep_center + er * BIG_R
        rulings.append(Part.Wire([Part.makeLine(deep, q)]))
    strip = Part.makeLoft(rulings, False, True, True, 1)
    print("base strip: type=%s faces=%d valid=%s" % (strip.ShapeType, len(strip.Faces), strip.isValid()))
    deep_face = Part.Face(Part.Wire([Part.makeCircle(BIG_R, deep_center, d)]))
    top_center = exit_point + d * L
    top_face = Part.Face(Part.Wire([Part.makeCircle(R, top_center, d)]))
    print("deep face valid=%s inside=%s" % (
        deep_face.isValid(), E.isInside(deep_center + V(0.5, 0, 0), 0.0, True)))
    bad_inside = 0
    for k in range(N):
        er = rows[k][0]
        for s in (0.2, 0.5, 0.8):
            pt = deep_center + er * BIG_R * (1 - s) + rows[k][1] * s
            if not E.isInside(pt, 0.0, True):
                bad_inside += 1
    print("ruling points outside E:", bad_inside)
    faces = [face] + list(strip.Faces) + [deep_face, top_face]
    shell = Part.Shell(faces)
    print("shell valid=%s closed=%s" % (shell.isValid(), shell.isClosed()))
    solid = Part.Solid(shell)
    print("solid valid=%s volume=%.6f" % (solid.isValid(), solid.Volume))
    try:
        solid.check(True)
        print("solid check ok")
    except Exception as exc:
        print("solid check:", type(exc).__name__, exc)
    return solid


core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
solid = meniscus(core, exit_point, d)
report("B_m", solid)
metal = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
F = core.fuse(solid)
report("F", F)
resin = F.cut(core).cut(metal)
report("resin", resin)
print("expected flat ring volume:", 0.216 * math.pi)
inter = resin.common(metal)
print("resin-metal common volume:", inter.Volume if not inter.isNull() else 0.0)
