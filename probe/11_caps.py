"""Закрытие открытой поверхности перехода по её точным рёбрам."""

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


def report(name, shape):
    print("%s: type=%s valid=%s solids=%d vol=%.6f faces=%d edges=%d" % (
        name, shape.ShapeType, shape.isValid(), len(shape.Solids), shape.Volume,
        len(shape.Faces), len(shape.Edges)))


core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])

edges = []
q_list = []
for k in range(N):
    theta = 2.0 * math.pi * k / N
    er = e1 * math.cos(theta) + e2 * math.sin(theta)
    p = exit_point + er * BIG_R
    q = section_points(core, p, -d)[0]
    q_list.append(q)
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
    edges.append(bezier_curve(q, q + t * k0, w - d * k1, w).toShape())

sm = Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 3)
report("Sm", sm)
sm_face = sm.Faces[0]
print("Sm edges:")
for i, e in enumerate(sm_face.Edges):
    print("  ", i, "closed=%s len=%.5f" % (e.isClosed(), e.Length))
loops = [e for e in sm_face.Edges if e.isClosed()]
base_edge = max(loops, key=lambda e: e.Length)
top_edge = min(loops, key=lambda e: e.Length)
h_max = max(-(q - exit_point).dot(d) for q in q_list)
print("h_max=%.5f" % h_max)

deep_center = exit_point - d * (h_max + 0.2)
deep_circle = Part.makeCircle(BIG_R, deep_center, d)
tiny_center = exit_point + d * (L - 0.2)
tiny_circle = Part.makeCircle(0.05, tiny_center, d)

print("== проверка makeRuledSurface ==")
try:
    top_ruled = Part.makeRuledSurface(top_edge, tiny_circle)
    report("top_ruled", top_ruled)
    print("top_ruled edges:", [(e.isClosed(), round(e.Length, 5)) for e in top_ruled.Edges])
except Exception as exc:
    print("top_ruled FAIL", type(exc).__name__, exc)
    top_ruled = None
try:
    base_ruled = Part.makeRuledSurface(base_edge, deep_circle)
    report("base_ruled", base_ruled)
    print("base_ruled edges:", [(e.isClosed(), round(e.Length, 5)) for e in base_ruled.Edges])
except Exception as exc:
    print("base_ruled FAIL", type(exc).__name__, exc)
    base_ruled = None

tiny_face = Part.Face(Part.Wire([tiny_circle]))
deep_face = Part.Face(Part.Wire([deep_circle]))
report("tiny_face", tiny_face)
report("deep_face", deep_face)

if top_ruled is not None and base_ruled is not None:
    faces = [sm_face] + list(top_ruled.Faces) + list(base_ruled.Faces) + [tiny_face, deep_face]
    shell = Part.Shell(faces)
    print("shell closed=%s valid=%s faces=%d" % (shell.isClosed(), shell.isValid(), len(shell.Faces)))
    shell.sewShape(1e-4)
    print("after sew: closed=%s valid=%s" % (shell.isClosed(), shell.isValid()))
    solid = Part.Solid(shell)
    report("solid", solid)
    try:
        solid.check(True)
        print("check ok")
    except Exception as exc:
        print("check:", type(exc).__name__, str(exc)[:200])
    print("inside sample:", solid.isInside(exit_point + e1 * 0.8 + d * 0.5, 0.0, True))
    fused = core.fuse(solid)
    report("F", fused)
    metal = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
    resin = fused.cut(core).cut(metal)
    report("resin", resin)
    try:
        resin.check(True)
        print("resin check ok")
    except Exception as exc:
        print("resin check:", type(exc).__name__, str(exc)[:200])
    print("resin common metal:", resin.common(metal).Volume)
