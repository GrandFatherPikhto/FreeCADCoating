"""Закрытие поверхности перехода: выравнивание швов и проверка булевых."""

import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50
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


def edge_start_tangent(edge, h=1e-5):
    u0 = edge.FirstParameter
    u1 = edge.LastParameter
    p0 = edge.valueAt(u0)
    u = u0 + h * (u1 - u0) / (2 * math.pi)
    p1 = edge.valueAt(u)
    return p0, p1 - p0


def aligned_circle(loop_edge, radius, center, d):
    p0, t_loop = edge_start_tangent(loop_edge)

    def radial(v):
        w = v - d * v.dot(d)
        return w.normalize()

    target = radial(p0 - center)
    e = Part.makeCircle(radius, center, d).Edges[0]
    q0, t_circle = edge_start_tangent(e)
    source = radial(q0 - center)
    angle = math.degrees(math.atan2(d.dot(source.cross(target)), source.dot(target)))
    circle = Part.makeCircle(radius, center, d)
    circle.rotate(center, d, angle)
    e = circle.Edges[0]
    q0, t_circle = edge_start_tangent(e)
    same = radial(t_circle).dot(radial(t_loop)) > 0
    return e, angle, same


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
sm_face = sm.Faces[0]
loops = [e for e in sm_face.Edges if e.isClosed()]
base_edge = max(loops, key=lambda e: e.Length)
top_edge = min(loops, key=lambda e: e.Length)
h_max = max(-(q - exit_point).dot(d) for q in q_list)
deep_center = exit_point - d * (h_max + 0.2)
tiny_center = exit_point + d * (L - 0.2)

base_circle, a1, same1 = aligned_circle(base_edge, BIG_R, deep_center, d)
top_circle, a2, same2 = aligned_circle(top_edge, 0.05, tiny_center, d)
print("aligned: base angle=%.2f same=%s, top angle=%.2f same=%s" % (a1, same1, a2, same2))

for name, loop, circle in (("base", base_edge, base_circle), ("top", top_edge, top_circle)):
    try:
        loft = Part.makeLoft([Part.Wire([loop]), Part.Wire([circle])], False, True, False, 1)
        print(name, "loft2: type=%s faces=%d valid=%s" % (loft.ShapeType, len(loft.Faces), loft.isValid()))
    except Exception as exc:
        print(name, "loft2 FAIL", type(exc).__name__, exc)
    try:
        ruled = Part.makeRuledSurface(loop, circle)
        print(name, "ruled: faces=%d valid=%s" % (len(ruled.Faces), ruled.isValid()))
    except Exception as exc:
        print(name, "ruled FAIL", type(exc).__name__, exc)

top_face = Part.makeRuledSurface(top_edge, top_circle).Faces[0]
base_face_strip = Part.makeRuledSurface(base_edge, base_circle).Faces[0]
tiny_disk = Part.Face(Part.Wire([top_circle]))
deep_disk = Part.Face(Part.Wire([base_circle]))
for name, f in (("top_face", top_face), ("base_strip", base_face_strip), ("tiny", tiny_disk), ("deep", deep_disk)):
    print(name, "valid=%s area=%.5f" % (f.isValid(), f.Area))
    try:
        f.check(True)
        print("  check ok")
    except Exception as exc:
        print("  check:", type(exc).__name__, str(exc)[:120])

shell = Part.Shell([sm_face, top_face, base_face_strip, tiny_disk, deep_disk])
print("shell closed=%s valid=%s" % (shell.isClosed(), shell.isValid()))
solid = Part.Solid(shell)
report("solid", solid)
try:
    solid.check(True)
    print("solid check ok")
except Exception as exc:
    print("solid check:", type(exc).__name__, str(exc)[:200])
try:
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
except Exception as exc:
    print("boolean FAIL", type(exc).__name__, exc)
