"""Проверка смещения оболочки по вершинам триангуляции обрезанных граней."""

import FreeCAD as App
import Part

V = App.Vector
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


def obox(shape):
    bb = shape.optimalBoundingBox()
    return "(%0.4f..%0.4f, %0.4f..%0.4f, %0.4f..%0.4f)" % (
        bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)


def deviation(shape, core, chord=0.01):
    verts, _ = shape.tessellate(chord)
    worst = 0.0
    where = None
    for p in verts:
        d = Part.Vertex(p).distToShape(core)[0]
        if abs(d - TH) > abs(worst):
            worst = d - TH
            where = p
    if where is not None:
        return worst, "(%0.3f, %0.3f, %0.3f)" % (where.x, where.y, where.z)
    return worst, None


def try_variant(label, core, factory):
    try:
        shape = factory(core)
        solids = shape.Solids
        line = "%-22s valid=%s solids=%d vol=%.3f bbox=%s" % (
            label, shape.isValid(), len(solids), shape.Volume if solids else 0.0, obox(shape))
        if solids:
            dev, where = deviation(solids[0], core)
            line += " dev=%+.5f at %s" % (dev, where)
        print(line)
    except Exception as exc:
        print("%-22s FAIL %s: %s" % (label, type(exc).__name__, exc))


for name, core in (("box", box()), ("capsule", capsule()), ("cylinder", Part.makeCylinder(3, 16, V(0, 0, 0), V(1, 0, 0)))):
    print("==", name, "==")
    try_variant("skin-arc", core, lambda c: c.makeOffsetShape(TH, 1e-3, join=0))
    try_variant("skin-int", core, lambda c: c.makeOffsetShape(TH, 1e-3, join=2))
    try_variant("pipe-arc", core, lambda c: c.makeOffsetShape(TH, 1e-3, offsetMode=1, join=0))
