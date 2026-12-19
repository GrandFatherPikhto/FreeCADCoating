"""Замкнутый меридиональный профиль: вращение и loft твёрдого воротника."""

import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50
TH = 0.30
N = 32
DELTA = 0.05
DEPTH = 0.15


def box():
    return Part.makeBox(16, 6, 10, V(-8, -3, 0))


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


def basis(d):
    e1 = V(1, 0, 0) if abs(d.dot(V(1, 0, 0))) < 0.9 else V(0, 1, 0)
    e1 = (e1 - d * d.dot(e1)).normalize()
    return e1, d.cross(e1)


def profile_wire(exit_point, d, er, q, t, face_normal):
    """Замкнутый меридиональный контур семени воротника."""
    w = exit_point + d * L + er * R
    zq = (q - exit_point).dot(d)
    k0 = 2.0 / 3.0 * (BIG_R - R)
    k1 = 2.0 / 3.0 * L
    p1 = q + t * k0
    p2 = w - d * k1
    curve = bezier_curve(q, p1, p2, w).toShape()
    wi = exit_point + d * (L - DELTA) + er * (R - DELTA)
    b1 = exit_point + er * (R - DELTA) + d * (zq - DEPTH)
    b2 = exit_point + er * BIG_R + d * (zq - DEPTH)
    edges = [
        curve,
        Part.makeLine(w, wi),
        Part.makeLine(wi, b1),
        Part.makeLine(b1, b2),
        Part.makeLine(b2, q),
    ]
    return Part.Wire(edges)


def build_seed(E, exit_point, d, planar):
    base_face = min(E.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])
    e1, e2 = basis(d)
    if planar:
        er = e1
        q = exit_point + er * BIG_R
        uu, vv = base_face.Surface.parameter(q)
        n = base_face.normalAt(uu, vv)
        if n.dot(d) < 0:
            n = -n
        m = d.cross(er)
        t = n.cross(m)
        t.normalize()
        if t.dot(er) > 0:
            t = -t
        wire = profile_wire(exit_point, d, er, q, t, n)
        rev = wire.revolve(exit_point, d, 360)
        return Part.Solid(rev.Shells[0])
    wires = []
    for k in range(N):
        theta = 2.0 * math.pi * k / N
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        p = exit_point + er * BIG_R
        hits = section_points(E, p, -d)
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
        wires.append(profile_wire(exit_point, d, er, q, t, n))
    loft = Part.makeLoft(wires, True, False, True, 3)
    return loft


def report(name, shape):
    bb = shape.optimalBoundingBox()
    bad = [i for i, f in enumerate(shape.Faces) if f.Area <= 1e-9]
    zero = [i for i, e in enumerate(shape.Edges) if e.Length <= 1e-9]
    print("%s: type=%s valid=%s solids=%d vol=%.6f faces=%d edges=%d bad=%s zero=%s bbox=(%0.3f..%0.3f,%0.3f..%0.3f,%0.3f..%0.3f)" % (
        name, shape.ShapeType, shape.isValid(), len(shape.Solids), shape.Volume,
        len(shape.Faces), len(shape.Edges), bad, zero,
        bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))


def build_case(core, mode, exit_point, d, planar, label):
    if mode == "BareCore":
        E = core.makeOffsetShape(TH, 1e-3, join=0)
    else:
        E = core
    seed = build_seed(E, exit_point, d, planar)
    report(label + " seed", seed)
    metal = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
    F = E.fuse(seed)
    report(label + " F", F)
    resin = F.cut(core).cut(metal)
    report(label + " resin", resin)
    return E, seed, metal, resin


print("== A плоский, FinishedEnvelope ==")
core_a = box()
E, seed, metal, resin = build_case(core_a, "FinishedEnvelope", V(-5, 0, 0), V(0, 0, -1), True, "A-FE")
expected = 0.216 * math.pi
print("A volume %.9f expected %.9f rel %.6f%%" % (
    resin.Volume, expected, abs(resin.Volume - expected) / expected * 100.0))

print("== B капсула, FinishedEnvelope ==")
core_b = capsule()
E, seed, metal, resin = build_case(core_b, "FinishedEnvelope", V(-5, 0, 0), V(0, 0, -1), False, "B-FE")

print("== B капсула, BareCore ==")
core_b2 = capsule()
E2, seed2, metal2, resin2 = build_case(core_b2, "BareCore", V(-5, 0, -TH), V(0, 0, -1), False, "B-BC")
