"""Пробa операций OCCT в FreeCAD 26.3: смещение оболочки и вращение профиля."""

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


def offset(shape, thickness):
    return shape.makeOffsetShape(thickness, 1e-3, False, False, 0, 0, False)


def report(name, shape):
    bb = shape.BoundBox
    print(f"{name}: valid={shape.isValid()} solids={len(shape.Solids)} "
          f"volume={shape.Volume:.6f} "
          f"bbox=({bb.XMin:.3f}..{bb.XMax:.3f}, {bb.YMin:.3f}..{bb.YMax:.3f}, "
          f"{bb.ZMin:.3f}..{bb.ZMax:.3f})")
    bad = [i for i, f in enumerate(shape.Faces) if f.Area <= 1e-9]
    short = [i for i, e in enumerate(shape.Edges) if e.Length <= 1e-9]
    print(f"  faces={len(shape.Faces)} edges={len(shape.Edges)} "
          f"degenerate_faces={bad} zero_edges={short}")


def bezier(p0, p1, p2):
    curve = Part.BezierCurve()
    curve.setPoles([p0, p1, p2])
    return curve.toShape()


def flat_meniscus(exit_point, e1, d, depth=0.5, k2=0.5):
    """B_m на плоской опоре: вращение профиля вокруг оси вывода."""

    def p(rho, z):
        return exit_point + e1 * rho + d * z

    curve = bezier(p(BIG_R, 0.0), p(R, 0.0), p(R, L))
    top = Part.makeLine(p(R, L), App.Vector(exit_point + d * (L - k2)))
    axis = Part.makeLine(App.Vector(exit_point + d * (L - k2)), App.Vector(exit_point - d * depth))
    base = Part.makeLine(App.Vector(exit_point - d * depth), p(BIG_R, 0.0))
    wire = Part.Wire([curve, top, axis, base])
    rev = wire.revolve(exit_point, d, 360)
    return rev


print("== смещение ==")
for name, shape in (("box", box()), ("capsule", capsule())):
    report(name, shape)
    try:
        off = offset(shape, TH)
        report(name + "+offset", off)
        print("  faces detail:", [(round(f.Area, 4), f.Surface.__class__.__name__) for f in off.Faces])
    except Exception as exc:
        print(name, "offset FAIL", type(exc).__name__, exc)

print("== плоский наплыв ==")
core = box()
lead = Part.makeCylinder(R, 13.0, V(-5, 0, -12), V(0, 0, 1))
exit_point = V(-5, 0, 0)
e1 = V(1, 0, 0)
d = V(0, 0, -1)
try:
    bm = flat_meniscus(exit_point, e1, d)
    report("B_m", bm)
    report("B_m solid", bm.Solids[0])
    fused = core.fuse(bm)
    report("F", fused)
    resin = fused.cut(core).cut(lead)
    report("resin", resin)
    expected = 0.216 * math.pi
    print(f"resin volume={resin.Volume:.9f} expected={expected:.9f} "
          f"rel={abs(resin.Volume - expected) / expected * 100:.6f}%")
    for solid in resin.Solids:
        report("resin solid", solid)
except Exception as exc:
    import traceback
    traceback.print_exc()
