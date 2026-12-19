"""Булевы операции с криволинейным семенем: проверка допуска и ориентации."""

import FreeCAD as App
import Part

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from coating import geometry  # noqa: E402
from coating.profile import Profile  # noqa: E402
import generators as gen  # noqa: E402

V = App.Vector


def show(label, shape):
    if shape is None or shape.isNull():
        print("%-30s NULL" % label)
        return
    print("%-30s valid=%s solids=%d vol=%.5f faces=%d" % (
        label, shape.isValid(), len(shape.Solids), shape.Volume, len(shape.Faces)))


core, leads = gen.sample_b((-5.0,))
lead = geometry.analyze_lead("B-5", leads[0][1], core)
profile = Profile(lead.radius, 1.2, 1.5)
seed = geometry._seed_curved(lead, profile, core)
metal = leads[0][1]
print("seed vol", seed.Volume, "metal vol", metal.Volume)
print("core.common(metal):", core.common(metal).Volume)
print("seed.common(core):", seed.common(core).Volume)
show("seed.cut(core)", seed.cut(core))
show("seed.cut(metal)", seed.cut(metal))

for tol in (0.0, 1e-5, 1e-4, 1e-3):
    try:
        welded = seed.copy()
        if tol:
            welded.fix(tol, tol, tol)
        fused = core.fuse([welded], tol)
        label = "fuse tol=%g" % tol
        show(label, fused)
        if not fused.isNull() and fused.Volume > core.Volume + 0.01:
            resin = fused.cut(core)
            show("  -core", resin)
            resin = resin.cut(metal)
            show("  -metal", resin)
    except Exception as exc:
        print("fuse tol=%g FAIL %s: %s" % (tol, type(exc).__name__, exc))

# Проверка: пересекается ли вообще геометрия семени с корпусом
box_seed = seed.optimalBoundingBox()
print("seed bbox", box_seed)
print("core bbox", core.optimalBoundingBox())
probe_point = lead.exit + lead.direction * 0.5
print("point inside seed:", seed.isInside(probe_point, 0.0, False),
      "inside core:", core.isInside(probe_point, 0.0, False))
probe_point2 = lead.exit + lead.direction * 0.1 + V(0.6, 0, 0)
print("point2 seed:", seed.isInside(probe_point2, 0.0, False),
      "core:", core.isInside(probe_point2, 0.0, False))
