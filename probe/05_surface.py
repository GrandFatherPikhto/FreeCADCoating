"""Проверка поверхности перехода на цилиндрическом днище: loft и NSections."""

# Импорт FreeCAD очищает глобальные имена модуля __main__, поэтому он первый.
import FreeCAD as App
import Part

import math

V = App.Vector
R = 0.30
BIG_R = 1.20
L = 1.50
TH = 0.30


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


def bezier_edge(p0, p1, p2, p3):
    return cubic_curve(p0, p1, p2, p3).toShape()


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


core = capsule()
lead = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
print("e2", e2)

# Базовая грань — нижний цилиндр.
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])
print("base face surface:", base_face.Surface.__class__.__name__)
u, v = base_face.Surface.parameter(exit_point)
normal = base_face.normalAt(u, v)
print("exit normal", normal, "dot d", normal.dot(d))


def meridians(count):
    result = []
    for k in range(count):
        theta = 2.0 * math.pi * k / count
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        p = exit_point + er * BIG_R
        hits = section_line(core, p, -d)
        if not hits:
            raise AssertionError("нет пересечения при theta=%.3f" % theta)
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
        p0 = q
        p1 = q + t * k0
        p2 = w - d * k1
        result.append((theta, er, q, p0, p1, p2, w, t))
    return result


N = 24
samples = meridians(N)
print("theta=0:", samples[0][2], samples[0][6], "t=", samples[0][7])
print("theta=90deg:", samples[N // 4][2], "t=", samples[N // 4][7])

# Проверка: кривая не заходит внутрь E.
worst_inside = 0.0
for theta, er, q, p0, p1, p2, w, t in samples:
    curve = cubic_curve(p0, p1, p2, w)
    for i in range(1, 20):
        uu = i / 20.0
        pt = curve.value(uu)
        inside = core.isInside(pt, 0.0, True)
        if inside:
            dist = Part.Vertex(pt).distToShape(core)[0]
            depth = -dist
            worst_inside = min(worst_inside, depth)
print("min signed depth on meridians (should be >= 0):", worst_inside)

print("== вариант A: makeLoft ==")
try:
    edges = [bezier_edge(s[3], s[4], s[5], s[6]) for s in samples]
    loft = Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 3)
    print("loft:", loft.ShapeType, "valid", loft.isValid(), "faces", len(loft.Faces),
          "edges", len(loft.Edges), "area %.4f" % loft.Area)
    for i, f in enumerate(loft.Faces):
        print("  face", i, f.Surface.__class__.__name__, "area %.4f" % f.Area)
    # касательность у шва через нормаль поверхности
    face = loft.Faces[0]
    worst = 0.0
    for theta, er, q, p0, p1, p2, w, t in samples:
        uu, vv = face.Surface.parameter(q)
        n = face.normalAt(uu, vv)
        # сравниваем нормаль поверхности перехода с нормалью E у Q
        ue, ve = base_face.Surface.parameter(q)
        ne = base_face.normalAt(ue, ve)
        if ne.dot(d) < 0:
            ne = -ne
        if n.dot(d) < 0:
            n = -n
        ang = math.degrees(math.acos(max(-1.0, min(1.0, n.dot(ne)))))
        worst = max(worst, ang)
    print("loft max normal angle at seam, deg: %.4f" % worst)
except Exception as exc:
    import traceback
    traceback.print_exc()
    loft = None

print("== вариант B: BSplineSurface.buildFromNSections ==")
try:
    curves = []
    for i in range(4):
        pts = [s[3 + i] for s in samples]
        c = Part.BSplineCurve()
        c.interpolate(pts, True)
        curves.append(c)
    surf = Part.BSplineSurface()
    surf.buildFromNSections(curves)
    print("surface: Udeg", surf.UDegree, "Vdeg", surf.VDegree, "Uper", surf.isUPeriodic(),
          "Vper", surf.isVPeriodic(), "Upoles", surf.NbUPoles, "Vpoles", surf.NbVPoles)
    # проверить, совпадает ли середина V с кривой Безье
    mid_expected = cubic_curve(*samples[0][3:7]).value(0.37)
    mid_surface = surf.value(0.0, 0.37)
    print("  sample(0, 0.37) surface %s expected %s diff %.6f" % (
        tuple(mid_surface), tuple(mid_expected), (mid_surface - mid_expected).Length))
    shape = surf.toShape()
    print("  toShape:", shape.ShapeType, "valid", shape.isValid(), "faces", len(shape.Faces))
    face = shape.Faces[0]
    worst = 0.0
    for theta, er, q, p0, p1, p2, w, t in samples:
        uu, vv = face.Surface.parameter(q)
        n = face.normalAt(uu, vv)
        ue, ve = base_face.Surface.parameter(q)
        ne = base_face.normalAt(ue, ve)
        if ne.dot(d) < 0:
            ne = -ne
        if n.dot(d) < 0:
            n = -n
        ang = math.degrees(math.acos(max(-1.0, min(1.0, n.dot(ne)))))
        worst = max(worst, ang)
    print("nsections max normal angle at seam, deg: %.4f" % worst)
except Exception as exc:
    import traceback
    traceback.print_exc()
