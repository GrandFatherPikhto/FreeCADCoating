"""Почему loft-поверхность даёт SelfIntersect в BOPCheck."""

import FreeCAD as App
import Part

import math

V = App.Vector


def cubic(p0, p1, p2, p3):
    c = Part.BSplineCurve()
    c.buildFromPolesMultsKnots([p0, p1, p2, p3], [4, 4], [0.0, 1.0], False, 3)
    return c.toShape()


def check_face(label, shape):
    face = shape.Faces[0]
    status = "ok"
    try:
        face.check(True)
    except Exception as exc:
        lines = str(exc).splitlines()
        status = " | ".join(lines[:3])
    print("%s: type=%s valid=%s area=%.4f edges=%d -> %s" % (
        label, face.Surface.__class__.__name__, face.isValid(), face.Area, len(face.Edges), status))


def cone(count=16):
    edges = []
    for k in range(count):
        a = 2 * math.pi * k / count
        er = V(math.cos(a), math.sin(a), 0)
        edges.append(Part.makeLine(V(0, 0, 0) + er * 2, V(0, 0, 3) + er * 1))
    return Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 1)


def cylinder(count=16):
    edges = []
    for k in range(count):
        a = 2 * math.pi * k / count
        er = V(math.cos(a), math.sin(a), 0)
        edges.append(Part.makeLine(er * 2, V(0, 0, 3) + er * 2))
    return Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 1)


def rev_profile(count=16):
    edges = []
    for k in range(count):
        a = 2 * math.pi * k / count
        er = V(math.cos(a), math.sin(a), 0)
        p0 = er * 1.2
        p1 = er * 0.6
        p2 = V(0, 0, 0.5) + er * 0.3
        p3 = V(0, 0, 1.5) + er * 0.3
        edges.append(cubic(p0, p1, p2, p3))
    return Part.makeLoft([Part.Wire([e]) for e in edges], False, False, True, 3)


check_face("cone lines", cone())
check_face("cylinder lines", cylinder())
check_face("revolved-like cubic", rev_profile())
check_face("cone smooth deg3", Part.makeLoft(
    [Part.Wire([Part.makeLine(V(0, 0, 0) + V(math.cos(2 * math.pi * k / 16), math.sin(2 * math.pi * k / 16), 0) * 2,
                                  V(0, 0, 3) + V(math.cos(2 * math.pi * k / 16), math.sin(2 * math.pi * k / 16), 0) * 1)])
     for k in range(16)], False, False, True, 3))

# Собственная поверхность: проверить геометрию на самопересечение по сетке
sm = rev_profile()
face = sm.Faces[0]
surf = face.Surface
print("surface bounds:", surf.bounds(), "continuity:", face.Surface.Continuity)
# значения поверхности на сетке
pts = []
for i in range(25):
    u = i / 24.0
    row = []
    for j in range(48):
        v = j / 48.0
        row.append(surf.value(u, v))
    pts.append(row)
print("sample S(0,0)=", tuple(round(c, 4) for c in tuple(pts[0][0])),
      "S(1,0)=", tuple(round(c, 4) for c in tuple(pts[-1][0])))
# расстояние между несоседними точками
worst = 1e9
for i in range(25):
    for j in range(48):
        for di in range(-2, 3):
            for dj in range(-2, 3):
                if di == 0 and dj == 0:
                    continue
                ii = i + di
                jj = (j + dj) % 48
                if 0 <= ii < 25:
                    d = (pts[i][j] - pts[ii][jj]).Length
                    if d < worst:
                        worst = d
print("min non-neighbour distance (mm):", worst)
