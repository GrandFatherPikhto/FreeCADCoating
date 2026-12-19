"""Проверка самопересечений поверхности перехода от числа сечений."""

import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50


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


core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])


def make_sm(count, max_degree=3):
    edges = []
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
        edges.append(bezier_curve(q, q + t * k0, w - d * k1, w).toShape())
    return Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, max_degree)


for count in (8, 16, 24, 32, 48):
    sm = make_sm(count)
    face = sm.Faces[0]
    status = "ok"
    try:
        face.check(True)
    except Exception as exc:
        status = str(exc).splitlines()[0] + " | " + " ".join(str(exc).splitlines()[1:3])
    print("N=%d valid=%s area=%.5f edges=%d check=%s" % (
        count, face.isValid(), face.Area, len(face.Edges), status))
    # проверка нормали на шве
    if count == 32:
        print("  face edges:", [(e.isClosed(), round(e.Length, 4)) for e in face.Edges])
        try:
            face.check(False)
            print("  check(False) ok")
        except Exception as exc:
            print("  check(False):", exc)
