"""Пошаговая диагностика криволинейного наплыва в coating.geometry."""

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
import generators as gen  # noqa: E402  # тесты в path

V = App.Vector


def show(label, shape):
    if shape is None or shape.isNull():
        print("%-24s NULL" % label)
        return
    print("%-24s type=%s valid=%s orient=%s solids=%d vol=%.5f faces=%d edges=%d" % (
        label, shape.ShapeType, shape.isValid(), shape.Orientation,
        len(shape.Solids), shape.Volume, len(shape.Faces), len(shape.Edges)))


core, leads = gen.sample_b((-5.0,))
lead = geometry.analyze_lead("B-5", leads[0][1], core)
print("exit", tuple(round(c, 4) for c in tuple(lead.exit)),
      "dir", tuple(round(c, 3) for c in tuple(lead.direction)),
      "r", lead.radius, "embedded", round(lead.embedded_length, 4),
      "free", round(lead.free_length, 4))
print("base normal", tuple(round(c, 3) for c in tuple(lead.base_normal)))
profile = Profile(lead.radius, 1.2, 1.5)
seed = geometry._seed_curved(lead, profile, core)
show("seed", seed)
print("seed point inside axis z=L/2:", seed.isInside(
    lead.exit + lead.direction * 0.75, 0.0, False))
for i, f in enumerate(seed.Faces):
    print("  face %d %-14s area=%8.4f orient=%s" % (
        i, f.Surface.__class__.__name__, f.Area, f.Orientation))
common = core.common(seed)
show("core.common(seed)", common)
print("core volume", core.Volume)

for label, candidate in (("seed", seed), ("seed.copy", seed.copy())):
    fused = core.fuse(candidate)
    show("core.fuse " + label, fused)
    if fused.isNull():
        continue
    resin = fused.cut(core)
    show("  F-cut(core)", resin)
    if resin.isNull():
        continue
    final = resin.cut(leads[0][1])
    show("  cut(lead)", final)
