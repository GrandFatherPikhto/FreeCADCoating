"""Закрытие оболочки перехода на кривом днище: общие рёбра границ."""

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


print("makeCircle:", Part.makeCircle.__doc__)
print("makeRuledSurface:", Part.makeRuledSurface.__doc__)

core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])

rows = []
for k in range(N):
    theta = 2.0 * math.pi * k / N
    er = e1 * math.cos(theta) + e2 * math.sin(theta)
    p = exit_point + er * BIG_R
    q = section_line(core, p, -d)[0]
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
sm_face = loft.Faces[0]
print("Sm face: valid=%s edges=%d" % (sm_face.isValid(), len(sm_face.Edges)))
for i, e in enumerate(sm_face.Edges):
    print("  edge", i, "len=%.4f" % e.Length, "closed=%s" % e.isClosed(),
          "start=", tuple(round(c, 3) for c in tuple(e.valueAt(e.FirstParameter))),
          "end=", tuple(round(c, 3) for c in tuple(e.valueAt(e.LastParameter))))

# ближняя к основанию и к верху границы
base_edge = min(sm_face.Edges, key=lambda e: e.distToShape(Part.Vertex(rows[0][1]))[0])
top_edge = min(sm_face.Edges, key=lambda e: e.distToShape(Part.Vertex(rows[0][5]))[0])
print("base edge len=%.5f top edge len=%.5f (2*pi*R=%.5f, 2*pi*Rbig=%.5f)" % (
    base_edge.Length, top_edge.Length, 2 * math.pi * R, 2 * math.pi * BIG_R))

h_max = max(-(row[1] - exit_point).dot(d) for row in rows)
depth = h_max + 0.2
deep_center = exit_point - d * depth
top_center = exit_point + d * L

deep_wire = Part.Wire([Part.makeCircle(BIG_R, deep_center, d)])
top_face = Part.Face(Part.Wire([top_edge]))
deep_face = Part.Face(deep_wire)
print("top_face valid", top_face.isValid(), "area %.4f (pi r^2=%.4f)" % (top_face.Area, math.pi * R * R))
print("deep_face valid", deep_face.isValid(), "area %.4f (pi R^2=%.4f)" % (deep_face.Area, math.pi * BIG_R * BIG_R))

print("== closure variants ==")
variants = {}
try:
    strip = Part.makeLoft([Part.Wire([base_edge]), deep_wire], False, True, False, 1)
    variants["loft-two-wires"] = strip
    print("loft-two-wires:", strip.ShapeType, "faces", len(strip.Faces), "valid", strip.isValid(),
          "area %.4f" % strip.Area)
except Exception as exc:
    print("loft-two-wires FAIL", type(exc).__name__, exc)
try:
    ruled = Part.makeRuledSurface(base_edge, deep_wire)
    variants["ruled"] = ruled
    print("ruled:", ruled.ShapeType, "faces", len(ruled.Faces), "valid", ruled.isValid(),
          "area %.4f" % ruled.Area)
except Exception as exc:
    print("ruled FAIL", type(exc).__name__, exc)

for key, strip in variants.items():
    try:
        faces = [sm_face] + list(strip.Faces) + [top_face, deep_face]
        shell = Part.Shell(faces)
        print(key, "shell closed=", shell.isClosed(), "valid=", shell.isValid(), "faces=", len(shell.Faces))
        solid = Part.Solid(shell)
        print(key, "solid valid=", solid.isValid(), "volume=%.6f" % solid.Volume,
              "faces=%d" % len(solid.Faces))
    except Exception as exc:
        print(key, "solid FAIL", type(exc).__name__, exc)
