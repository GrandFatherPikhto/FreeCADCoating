"""Проверка глобальных размещений, вложенных контейнеров и FeaturePython."""

import FreeCAD as App
import Part

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

V = App.Vector

doc = App.newDocument("probe")
try:
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 2, 3, 4
    box.Placement = App.Placement(V(1, 2, 3), App.Rotation(V(0, 1, 0), 90))
    doc.recompute()
    print("shape placement:", box.Shape.Placement)
    print("obj placement:", box.Placement)
    print("global:", box.getGlobalPlacement())
    print("bbox:", box.Shape.optimalBoundingBox(False))
    part = doc.addObject("App::Part", "Part")
    part.Placement = App.Placement(V(10, 0, 0), App.Rotation())
    part.addObject(box)
    doc.recompute()
    print("in container global:", box.getGlobalPlacement())
    print("shape still:", box.Shape.optimalBoundingBox(False))
    probe = doc.addObject("Part::FeaturePython", "Probe")
    print("has getGlobalPlacement:", hasattr(probe, "getGlobalPlacement"))
finally:
    App.closeDocument(doc.Name)
