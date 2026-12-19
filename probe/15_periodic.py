"""Периодическая B-сплайн поверхность перехода через собственные полюса."""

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


def periodic_controls(values):
    """Контрольные точки равномерного периодического кубического B-сплайна."""
    n = len(values)
    mat = [[0.0] * n for _ in range(n)]
    for i in range(n):
        mat[i][i] = 4.0
        mat[i][(i - 1) % n] += 1.0
        mat[i][(i + 1) % n] += 1.0
    rhs = [[6.0 * v.x, 6.0 * v.y, 6.0 * v.z] for v in values]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(mat[r][col]))
        if pivot != col:
            mat[col], mat[pivot] = mat[pivot], mat[col]
            rhs[col], rhs[pivot] = rhs[pivot], rhs[col]
        pv = mat[col][col]
        for r in range(col + 1, n):
            f = mat[r][col] / pv
            if f:
                for c in range(col, n):
                    mat[r][c] -= f * mat[col][c]
                for k in range(3):
                    rhs[r][k] -= f * rhs[col][k]
    sol = [[0.0, 0.0, 0.0] for _ in range(n)]
    for i in range(n - 1, -1, -1):
        acc = rhs[i][:]
        for j in range(i + 1, n):
            for k in range(3):
                acc[k] -= mat[i][j] * sol[j][k]
        pv = mat[i][i]
        for k in range(3):
            sol[i][k] = acc[k] / pv
    return [V(*s) for s in sol]


def periodic_surface(rows):
    n = len(rows[0])
    poles = [[row[j] for j in range(n)] for row in rows]
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots(
        poles=poles, umults=[4, 4], vmults=[1] * (n + 1),
        uknots=[0.0, 1.0], vknots=[float(j) for j in range(n + 1)],
        uperiodic=False, vperiodic=True, udegree=3, vdegree=3)
    return surf


def edge_start(edge, h=1e-5):
    u0, u1 = edge.FirstParameter, edge.LastParameter
    p0 = edge.valueAt(u0)
    p1 = edge.valueAt(u0 + h * (u1 - u0) / (2 * math.pi))
    return p0, p1 - p0


def aligned_circle(loop_edge, radius, center, d):
    p0, t_loop = edge_start(loop_edge)

    def radial(v):
        w = v - d * v.dot(d)
        return w.normalize()

    target = radial(p0 - center)
    e = Part.makeCircle(radius, center, d).Edges[0]
    q0, t_circle = edge_start(e)
    source = radial(q0 - center)
    angle = math.degrees(math.atan2(d.dot(source.cross(target)), source.dot(target)))
    circle = Part.makeCircle(radius, center, d)
    circle.rotate(center, d, angle)
    e = circle.Edges[0]
    q0, t_circle = edge_start(e)
    return e, angle, radial(t_circle).dot(radial(t_loop)) > 0


# Проверка соглашения о периодических узлах на кривой.
sample = [V(2 * math.cos(2 * math.pi * k / 8), 2 * math.sin(2 * math.pi * k / 8), 0) for k in range(8)]
ctrl = periodic_controls(sample)
curve = Part.BSplineCurve()
try:
    curve.buildFromPolesMultsKnots(ctrl, [1] * 9, [float(j) for j in range(9)], True, 3)
    print("curve periodic=%s poles=%d knots=%s" % (curve.isPeriodic(), curve.NbPoles, curve.getKnots()))
    print("curve value at knot 1:", tuple(round(c, 4) for c in tuple(curve.value(1.0))), "expected",
          tuple(round(c, 4) for c in tuple(sample[1])))
except Exception as exc:
    print("curve build FAIL", type(exc).__name__, exc)

core = capsule()
exit_point = V(-5, 0, 0)
d = V(0, 0, -1)
e1 = V(1, 0, 0)
e2 = d.cross(e1)
base_face = min(core.Faces, key=lambda f: Part.Vertex(exit_point).distToShape(f)[0])

rows = [[], [], [], []]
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
    pts = [q, q + t * k0, w - d * k1, w]
    for i in range(4):
        rows[i].append(pts[i])

ctrl_rows = [periodic_controls(row) for row in rows]
surf = periodic_surface(ctrl_rows)
print("surface: Udeg=%d Vdeg=%d Uper=%s Vper=%s Upoles=%d Vpoles=%d" % (
    surf.UDegree, surf.VDegree, surf.isUPeriodic(), surf.isVPeriodic(), surf.NbUPoles, surf.NbVPoles))
# проверка прохождения через меридиан θ=0
p_mid = V(0.525, 0, 0.375) + exit_point
print("value(0.5, 0) diff:", (surf.value(0.5, 0.0) - p_mid).Length)
shape = surf.toShape()
print("toShape:", shape.ShapeType, "valid", shape.isValid(), "faces", len(shape.Faces))
sm_face = shape.Faces[0]
print("sm edges:", [(e.isClosed(), round(e.Length, 4)) for e in sm_face.Edges])
try:
    sm_face.check(True)
    print("sm check ok")
except Exception as exc:
    print("sm check:", type(exc).__name__, " | ".join(str(exc).splitlines()[:3]))

# касательность у шва
worst = 0.0
for k in range(N):
    theta = 2.0 * math.pi * k / N
    er = e1 * math.cos(theta) + e2 * math.sin(theta)
    q = section_points(core, exit_point + er * BIG_R, -d)[0]
    uu, vv = base_face.Surface.parameter(q)
    ne = base_face.normalAt(uu, vv)
    if ne.dot(d) < 0:
        ne = -ne
    u, v = sm_face.Surface.parameter(q)
    ns = sm_face.normalAt(u, v)
    if ns.dot(d) < 0:
        ns = -ns
    ang = math.degrees(math.acos(max(-1.0, min(1.0, ns.dot(ne)))))
    worst = max(worst, ang)
print("max normal angle at seam: %.4f deg" % worst)

loops = [e for e in sm_face.Edges if e.isClosed()]
if len(loops) >= 2:
    base_edge = max(loops, key=lambda e: e.Length)
    top_edge = min(loops, key=lambda e: e.Length)
    h_max = max(-(q - exit_point).dot(d) for q in q_list)
    deep_center = exit_point - d * (h_max + 0.2)
    tiny_center = exit_point + d * (L - 0.2)
    base_circle, a1, same1 = aligned_circle(base_edge, BIG_R, deep_center, d)
    top_circle, a2, same2 = aligned_circle(top_edge, 0.05, tiny_center, d)
    print("aligned base(%0.2f,%s) top(%0.2f,%s)" % (a1, same1, a2, same2))
    top_strip = Part.makeRuledSurface(top_edge, top_circle).Faces[0]
    base_strip = Part.makeRuledSurface(base_edge, base_circle).Faces[0]
    tiny_disk = Part.Face(Part.Wire([top_circle]))
    deep_disk = Part.Face(Part.Wire([base_circle]))
    shell = Part.Shell([sm_face, top_strip, base_strip, tiny_disk, deep_disk])
    print("shell closed=%s valid=%s" % (shell.isClosed(), shell.isValid()))
    solid = Part.Solid(shell)
    print("solid valid=%s vol=%.6f faces=%d edges=%d" % (
        solid.isValid(), solid.Volume, len(solid.Faces), len(solid.Edges)))
    try:
        solid.check(True)
        print("solid check ok")
    except Exception as exc:
        print("solid check:", type(exc).__name__, " | ".join(str(exc).splitlines()[:3]))
    metal = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
    probe_points = [
        ("axis inside wire", V(-5, 0, -1.0), True),
        ("ring mid", V(-4.475, 0, -0.375), True),
        ("outside", V(-4.0, 0, -0.2), False),
        ("deep inside core", V(-5, 0, 1.0), False),
    ]
    for label, point, expected in probe_points:
        print("  before fix %-18s inside=%s expected=%s" % (
            label, solid.isInside(point, 0.0, True), expected))
    for name, candidate in (("solid", solid), ("complement", solid.complement()),
                            ("reversed", solid.reversed())):
        try:
            ok = all(candidate.isInside(p, 0.0, True) == e for _, p, e in probe_points)
            print(" candidate %-10s valid=%s orient=%s volume=%.4f inside_ok=%s" % (
                name, candidate.isValid(), candidate.Orientation, candidate.Volume, ok))
            if ok:
                fused = core.fuse(candidate)
                print("  fuse valid=%s solids=%d vol=%.4f" % (
                    fused.isValid(), len(fused.Solids), fused.Volume))
                resin = fused.cut(core).cut(metal)
                print("  resin valid=%s solids=%d vol=%.6f faces=%d edges=%d" % (
                    resin.isValid(), len(resin.Solids), resin.Volume,
                    len(resin.Faces), len(resin.Edges)))
                try:
                    resin.check(True)
                    print("  resin check ok")
                except Exception as exc2:
                    print("  resin check:", type(exc2).__name__, " | ".join(str(exc2).splitlines()[:3]))
                break
        except Exception as exc:
            print(" candidate", name, "FAIL", type(exc).__name__, exc)
