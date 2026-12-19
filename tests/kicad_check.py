"""Проверка пункта 13: STEP обливки в тестовом футпринте KiCad с шагом 10.

Сценарий: экспортирует B (FinishedEnvelope) в STEP, создаёт минимальную плату
с футпринтом (отверстия в точках ±5 мм), просит kicad-cli собрать STEP платы с
3D-моделью и в обратном импорте сверяет положение выводов с центрами отверстий.
Запуск: python.exe FreeCAD 26.3\\bin\\python.exe tests\\kicad_check.py
"""

import FreeCAD as App
import Part

import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

KICAD = Path(r"C:\Users\grand\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe")
LEAD_STEP = 10.0
LEAD_RADIUS = 0.30
DRILL = 0.90

BOARD = """(kicad_pcb
\t(version 20241229)
\t(generator "pcbnew")
\t(generator_version "9.0")
\t(general
\t\t(thickness 1.6)
\t)
\t(paper "A4")
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(31 "B.Cu" signal)
\t\t(36 "B.SilkS" user "B.Silkscreen")
\t\t(37 "F.SilkS" user "F.Silkscreen")
\t\t(44 "Edge.Cuts" user)
\t)
\t(setup
\t\t(pad_to_mask_clearance 0)
\t)
\t(net 0 "")
\t(footprint "CoatingTest:CBB22"
\t\t(layer "F.Cu")
\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0001")
\t\t(at 0 0)
\t\t(property "Reference" "U1"
\t\t\t(at 0 -8 0)
\t\t\t(layer "F.SilkS")
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0002")
\t\t\t(effects (font (size 1 1) (thickness 0.15)))
\t\t)
\t\t(property "Value" "CBB22"
\t\t\t(at 0 8 0)
\t\t\t(layer "F.Fab")
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0003")
\t\t\t(effects (font (size 1 1) (thickness 0.15)))
\t\t)
\t\t(property "Footprint" "CoatingTest:CBB22"
\t\t\t(at 0 0 0)
\t\t\t(layer "F.Fab")
\t\t\t(hide yes)
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0004")
\t\t\t(effects (font (size 1.27 1.27) (thickness 0.15)))
\t\t)
\t\t(property "Datasheet" ""
\t\t\t(at 0 0 0)
\t\t\t(layer "F.Fab")
\t\t\t(hide yes)
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0005")
\t\t\t(effects (font (size 1.27 1.27) (thickness 0.15)))
\t\t)
\t\t(attr through_hole)
\t\t(pad "1" thru_hole circle
\t\t\t(at -5 0)
\t\t\t(size 1.8 1.8)
\t\t\t(drill 0.9)
\t\t\t(layers "*.Cu" "*.Mask")
\t\t\t(remove_unused_layers no)
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0006")
\t\t)
\t\t(pad "2" thru_hole circle
\t\t\t(at 5 0)
\t\t\t(size 1.8 1.8)
\t\t\t(drill 0.9)
\t\t\t(layers "*.Cu" "*.Mask")
\t\t\t(remove_unused_layers no)
\t\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0007")
\t\t)
\t\t(model "{model}"
\t\t\t(offset (xyz 0 0 0))
\t\t\t(scale (xyz 1 1 1))
\t\t\t(rotate (xyz 0 0 0))
\t\t)
\t)
\t(gr_rect
\t\t(start -15 -10)
\t\t(end 15 10)
\t\t(stroke (width 0.1) (type default))
\t\t(fill none)
\t\t(layer "Edge.Cuts")
\t\t(uuid "2d3fe1e2-6e5b-4f7e-9c34-6f7e5c1a0008")
\t)
)
"""


def build_step(path: Path):
    from coating import export, feature
    import generators as gen

    doc = App.newDocument("KicadStep")
    try:
        core_shape, leads = gen.sample_b()
        core = doc.addObject("Part::Feature", "Core")
        core.Shape = core_shape
        lead_objs = []
        for index, (_, shape) in enumerate(leads, 1):
            item = doc.addObject("Part::Feature", f"Lead{index}")
            item.Shape = shape
            lead_objs.append(item)
        doc.recompute()
        obj = feature.create(doc, core, lead_objs)
        doc.recompute()
        used = export.export_step(obj, path)
        print(f"STEP модели: {path.name}, экспортёр: {used}")
    finally:
        App.closeDocument(doc.Name)


def main() -> int:
    if not KICAD.exists():
        print(f"kicad-cli не найден: {KICAD}")
        return 2
    work = ROOT / ".check" / "kicad"
    work.mkdir(parents=True, exist_ok=True)
    step = work / "b.step"
    build_step(step)
    board = work / "test.kicad_pcb"
    board.write_text(BOARD.format(model=step.as_posix()), encoding="utf8")
    out = work / "board.step"
    command = [str(KICAD), "pcb", "export", "step", "--force", "--output", str(out), str(board)]
    print("kicad-cli:", " ".join(command[1:]))
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf8", errors="replace")
    if completed.returncode != 0:
        print(completed.stdout)
        print(completed.stderr)
        return 1
    if not out.exists():
        print("KiCad не создал STEP платы.")
        return 1
    doc = App.newDocument("KicadBoard")
    try:
        import Import

        Import.insert(str(out), doc.Name)
        doc.recompute()
        faces = []
        for item in doc.Objects:
            if item.TypeId == "Part::Feature" and not item.Shape.isNull():
                faces.extend(list(item.Shape.Faces))
        leads = []
        holes = []
        for face in faces:
            surface = face.Surface
            if not isinstance(surface, Part.Cylinder):
                continue
            axis = App.Vector(surface.Axis)
            radius = float(surface.Radius)
            center = App.Vector(surface.Center)
            if abs(abs(axis.z) - 1.0) > 1e-4:
                continue
            if abs(radius - LEAD_RADIUS) < 0.02:
                leads.append((center.x, center.y, radius))
            elif abs(radius - DRILL / 2.0) < 0.02:
                holes.append((center.x, center.y, radius))
        def unique(rows):
            return sorted({(round(x, 3), round(y, 3), round(r, 3)) for x, y, r in rows})

        lead_points = unique(leads)
        hole_points = unique(holes)
        print("выводы в STEP платы (x, y, r):", lead_points)
        print("отверстия платы (x, y, r):", hole_points)
        expected = {(-5.0, 0.0), (5.0, 0.0)}
        found = {(x, y) for x, y, _ in lead_points}
        if found != expected:
            print(f"Выводы не совпали с центрами отверстий: {found} != {expected}")
            return 1
        print("OK")
        return 0
    finally:
        App.closeDocument(doc.Name)


if __name__ == "__main__":
    sys.exit(main())
