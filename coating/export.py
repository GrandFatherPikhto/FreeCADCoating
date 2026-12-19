"""Экспортная копия обливки: корпус без металла, смола и полные выводы.

Проверено в FreeCAD 26.3: цвета в STEP пишет только ImportGui.export
(в составе интерфейса), а Import.export в консольном режиме сохраняет
геометрию без цветов. Оба экспортёра используют одну и ту же экспортную копию.
"""

from __future__ import annotations

from pathlib import Path

import FreeCAD as App

from . import geometry
from .feature import object_shape
from .profile import GEOMETRY, CoatingError

EXPORTER = "ImportGui.export (FreeCAD STEP, GUI) / Import.export (без цветов)"
METAL_COLOR = (0.72, 0.73, 0.75)
CORE_COLOR = (0.55, 0.57, 0.60)


def _resin_color(obj):
    value = obj.ResinColor
    if isinstance(value, tuple):
        return tuple(float(component) for component in value[:3])
    return (float(value[0]), float(value[1]), float(value[2]))


def export_parts(obj):
    """Части экспортной копии: список (метка, форма, цвет, роль)."""
    if obj.Core is None or not obj.Leads:
        raise CoatingError(GEOMETRY, "Для экспорта назначьте корпус и выводы.")
    resin = obj.Shape.copy()
    if resin.isNull() or not resin.isValid():
        raise CoatingError(GEOMETRY, "Результат пересчёта недействителен; экспорт невозможен.")
    core = object_shape(obj.Core)
    leads = [object_shape(lead) for lead in obj.Leads]
    metal = leads[0]
    for shape in leads[1:]:
        metal = metal.fuse([shape], geometry.BOOLEAN_TOL)
    core_bare = core.cut([metal], geometry.BOOLEAN_TOL) if not metal.isNull() else core
    if core_bare.isNull() or not core_bare.isValid() or core_bare.Volume <= 0:
        raise CoatingError(GEOMETRY, "Не удалось вычесть металл из корпуса для экспорта.")
    color = _resin_color(obj)
    parts = []
    if str(obj.BodyMode) == geometry.MODE_FINISHED:
        merged = core_bare.fuse([resin], geometry.BOOLEAN_TOL)
        if not merged.isNull() and merged.isValid() and len(merged.Solids) == 1:
            parts.append(("CoatingBody", merged, color, "resin"))
        else:
            parts.append(("CoatingBody", core_bare, color, "resin"))
            parts.append(("CoatingResin", resin, color, "resin"))
    else:
        parts.append(("CoatingCore", core_bare, CORE_COLOR, "core"))
        parts.append(("CoatingResin", resin, color, "resin"))
    for index, shape in enumerate(leads, 1):
        parts.append((f"Lead{index}", shape, METAL_COLOR, "metal"))
    return parts


def exporter_name() -> str:
    if App.GuiUp:
        try:
            import ImportGui  # noqa: F401

            return "ImportGui.export (FreeCAD STEP)"
        except Exception:  # noqa: BLE001
            pass
    return "Import.export (FreeCAD STEP, без цветов)"


def export_step(obj, path):
    """Пишет STEP экспортной копии во временном документе; возвращает имя экспортёра."""
    path = Path(path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    doc = App.newDocument("CoatingExport")
    try:
        objects = []
        for label, shape, color, _ in export_parts(obj):
            feature = doc.addObject("Part::Feature", label)
            feature.Label = label
            feature.Shape = shape
            view = getattr(feature, "ViewObject", None)
            if view is not None:
                view.ShapeColor = color
            objects.append(feature)
        doc.recompute()
        name = exporter_name()
        if name.startswith("ImportGui"):
            import ImportGui

            ImportGui.export(objects, str(path))
        else:
            import Import

            Import.export(objects, str(path))
    finally:
        App.closeDocument(doc.Name)
    if not path.exists() or path.stat().st_size == 0:
        raise CoatingError(GEOMETRY, "Файл STEP не создан.")
    return name
