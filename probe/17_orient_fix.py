"""Ориентация и булевы операции с твёрдым телом воротника."""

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
    q0, _ = edge_start(e)
    source = radial(q0 - center)
    angle = math.degrees(math.atan2(d.dot(source.cross(target)), source.dot(target)))
    circle = Part.makeCircle(radius, center, d)
    circle.rotate(center, d, angle)
    return circle.Edges[0]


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
    q = section_points(core, exit_point + er * BIG_R, -d)[0]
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

surf = periodic_surface([periodic_controls(row) for row in rows])
sm_face = surf.toShape().Faces[0]
loops = [e for e in sm_face.Edges if e.isClosed()]
base_edge = max(loops, key=lambda e: e.Length)
top_edge = min(loops, key=lambda e: e.Length)
h_max = max(-(q - exit_point).dot(d) for q in q_list)
deep_center = exit_point - d * (h_max + 0.2)
tiny_center = exit_point + d * (L - 0.2)
base_circle = aligned_circle(base_edge, BIG_R, deep_center, d)
top_circle = aligned_circle(top_edge, 0.05, tiny_center, d)
faces = [
    sm_face,
    Part.makeRuledSurface(top_edge, top_circle).Faces[0],
    Part.makeRuledSurface(base_edge, base_circle).Faces[0],
    Part.Face(Part.Wire([top_circle])),
    Part.Face(Part.Wire([base_circle])),
]
for i, f in enumerate(faces):
    print("face %d %-14s area=%8.4f normal_test=%s" % (
        i, f.Surface.__class__.__name__, f.Area, f.Orientation))
shell = Part.Shell(faces)
print("shell valid=%s closed=%s orient=%s" % (shell.isValid(), shell.isClosed(), shell.Orientation))


def describe(label, shape):
    print("%-22s type=%s valid=%s orient=%s vol=%+.5f shells=%d" % (
        label, shape.ShapeType, shape.isValid(), shape.Orientation,
        shape.Volume, len(shape.Shells)))


metal = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
cases = {}
s1 = Part.Solid(shell)
cases["Solid(shell)"] = s1
s2 = Part.Solid(shell)
s2.fix(1e-7, 1e-7, 1e-7)
cases["Solid+fix"] = s2
cases["makeSolid"] = Part.makeSolid(shell)
cases["Shell.toSolid?"] = Part.Solid(Part.Shell(faces))
for name, s in cases.items():
    describe(name, s)
    try:
        inter = core.common(s)
        print("   core.common: valid=%s vol=%.5f" % (inter.isValid(), inter.Volume))
    except Exception as exc:
        print("   core.common FAIL", type(exc).__name__, exc)
    try:
        rev = s.reversed()
        describe("   reversed", rev)
        inter = core.common(rev)
        print("   core.common(rev): valid=%s vol=%.5f" % (inter.isValid(), inter.Volume))
        fused = core.fuse(rev)
        describe("   fused", fused)
        if len(fused.Solids) == 1 and fused.Volume > 837:
            resin = fused.cut(core).cut(metal)
            describe("   resin", resin)
    except Exception as exc:
        print("   bool FAIL", type(exc).__name__, exc)
