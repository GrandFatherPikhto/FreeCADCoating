"""Проверка устойчивости смещения и вращения профиля в OCCT 8.0.2."""

import math

import FreeCAD as App
import Part

V = App.Vector

R = 0.30
BIG_R = 1.20
L = 1.50
TH = 0.30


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


def bbox(shape):
    bb = shape.BoundBox
    return (round(bb.XMin, 4), round(bb.XMax, 4), round(bb.YMin, 4), round(bb.YMax, 4),
            round(bb.ZMin, 4), round(bb.ZMax, 4))


def distance_report(shape, core, samples=10):
    worst = 0.0
    at = None
    for face in shape.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(samples):
            for j in range(samples):
                u = u0 + (u1 - u0) * (i + 0.5) / samples
                v = v0 + (v1 - v0) * (j + 0.5) / samples
                try:
                    p = face.valueAt(u, v)
                except Exception:
                    continue
                d, _, _ = Part.Vertex(p).distToShape(core)
                if abs(d - TH) > abs(worst):
                    worst = d - TH
                    at = p
    return worst, at


core_box = box()
core_capsule = capsule()

print("== варианты смещения капсулы ==")
variants = [
    ("skin-arc", dict(join=0)),
    ("skin-tan", dict(join=1)),
    ("skin-int", dict(join=2)),
    ("pipe-arc", dict(offsetMode=1, join=0)),
    ("skin-arc-fill", dict(join=0, fill=True)),
]
for name, kw in variants:
    shape = core_capsule.makeOffsetShape(TH, 1e-3, **kw)
    line = f"{name}: valid={shape.isValid()} solids={len(shape.Solids)} volume={shape.Volume:.4f} bbox={bbox(shape)}"
    if shape.Solids and name == "skin-arc":
        worst, at = distance_report(shape.Solids[0], core_capsule)
        line += f" max_dev={worst:.5f} at={tuple(round(c, 4) for c in tuple(at)) if at else None}"
    print(line)

print("== варианты смещения бруска ==")
for name, kw in variants[:3]:
    shape = core_box.makeOffsetShape(TH, 1e-3, **kw)
    print(f"{name}: valid={shape.isValid()} solids={len(shape.Solids)} volume={shape.Volume:.4f} "
          f"bbox={bbox(shape)}")


def bezier(p0, p1, p2):
    curve = Part.BezierCurve()
    curve.setPoles([p0, p1, p2])
    return curve.toShape()


def flat_meniscus(exit_point, e1, d, depth=0.5, k2=0.5):
    def p(rho, z):
        return exit_point + e1 * rho + d * z

    curve = bezier(p(BIG_R, 0.0), p(R, 0.0), p(R, L))
    top = Part.makeLine(p(R, L), App.Vector(exit_point + d * (L - k2)))
    axis = Part.makeLine(App.Vector(exit_point + d * (L - k2)), App.Vector(exit_point - d * depth))
    base = Part.makeLine(App.Vector(exit_point - d * depth), p(BIG_R, 0.0))
    wire = Part.Wire([curve, top, axis, base])
    rev = wire.revolve(exit_point, d, 360)
    return rev


def report_shape(name, shape):
    bad = [i for i, f in enumerate(shape.Faces) if f.Area <= 1e-9]
    short = [i for i, e in enumerate(shape.Edges) if e.Length <= 1e-9]
    print(f"{name}: type={shape.ShapeType} valid={shape.isValid()} solids={len(shape.Solids)} "
          f"volume={shape.Volume:.9f} faces={len(shape.Faces)} edges={len(shape.Edges)} "
          f"bad_faces={bad} zero_edges={short}")


print("== плоский наплыв ==")
core = box()
lead = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
exit_point = V(-5, 0, 0)
e1 = V(1, 0, 0)
d = V(0, 0, -1)
rev = flat_meniscus(exit_point, e1, d)
solid = Part.Solid(rev.Shells[0])
fused = core.fuse(solid)
resin = fused.cut(core).cut(lead)
report_shape("resin", resin)
expected = 0.216 * math.pi
print("volume=%.9f expected=%.9f rel=%.6f%%" % (
    resin.Volume, expected, abs(resin.Volume - expected) / expected * 100.0))
for i, s in enumerate(resin.Solids):
    report_shape("  resin solid %d" % i, s)
