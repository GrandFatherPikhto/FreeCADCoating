"""Параметрический объект «Оливка» (Part::FeaturePython) вне Body.

Модуль сохраняет стабильный путь coating.feature: по нему FreeCAD восстанавливает
Python-объект при открытии FCStd. Импорты FreeCADGui и Qt недопустимы.
"""

from __future__ import annotations

import FreeCAD as App
import Part

from . import geometry
from .profile import CoatingError

FEATURE_NAME = "Coating"
FEATURE_LABEL = "Оливка"
PROPERTY_GROUP = "Оливка"

DEFAULT_THICKNESS = 0.30
DEFAULT_WETTING = 1.50
DEFAULT_RADIUS = 1.20
DEFAULT_COLOR = (0.45, 0.08, 0.06)


def global_placement(obj) -> App.Placement:
    """Глобальное размещение объекта с учётом вложенных контейнеров."""
    getter = getattr(obj, "getGlobalPlacement", None)
    if getter is not None:
        try:
            return getter()
        except Exception:  # noqa: BLE001
            pass
    placement = obj.Placement
    parent = getattr(obj, "getParentGeoFeatureGroup", lambda: None)()
    while parent is not None:
        placement = parent.Placement.multiply(placement)
        parent = getattr(parent, "getParentGeoFeatureGroup", lambda: None)()
    return placement


def world_shape(obj) -> Part.Shape:
    """Копия формы объекта в мировых координатах (исходный объект не меняется)."""
    shape = obj.Shape.copy()
    local = obj.Placement
    placement = global_placement(obj)
    if shape.Placement.isSame(local):
        shape.Placement = placement
    else:
        shape.Placement = placement.multiply(local.inverse()).multiply(shape.Placement)
    return shape


def object_shape(obj) -> Part.Shape:
    if obj is None:
        raise CoatingError(geometry.GEOMETRY, "Не назначен исходный объект.")
    shape = getattr(obj, "Shape", None)
    if shape is None:
        raise CoatingError(geometry.GEOMETRY, f"Объект «{obj.Label}» не содержит формы.")
    return world_shape(obj)


def read(obj):
    """Извлекает параметры и формы для построения; ссылки не подменяются."""
    if obj.Core is None:
        raise CoatingError(geometry.GEOMETRY, "Укажите корпус.")
    if not obj.Leads:
        raise CoatingError(geometry.GEOMETRY, "Укажите хотя бы один вывод.")
    core = object_shape(obj.Core)
    leads = [(lead.Label or lead.Name, object_shape(lead)) for lead in obj.Leads]
    return {
        "core": core,
        "leads": leads,
        "mode": str(obj.BodyMode),
        "thickness": obj.Thickness.Value,
        "wetting": obj.WettingLength.Value,
        "radius": obj.MeniscusRadius.Value,
    }


class CoatingFeature:
    """Прокси объекта: пересчёт выполняется только в execute."""

    def execute(self, obj):
        try:
            data = read(obj)
            result = geometry.build(
                data["core"],
                data["leads"],
                data["mode"],
                data["thickness"],
                data["wetting"],
                data["radius"],
            )
        except CoatingError as exc:
            obj.Shape = Part.Shape()
            obj.Diagnostic = str(exc)
            raise
        except Exception as exc:  # noqa: BLE001
            obj.Shape = Part.Shape()
            obj.Diagnostic = f"Ошибка ядра: {exc}"
            raise
        obj.Shape = result.resin
        obj.Diagnostic = (
            f"Готово: смола {result.resin_volume:.4f} мм³, "
            f"корпус {result.body_size[0]:.2f}×{result.body_size[1]:.2f}×{result.body_size[2]:.2f} мм"
        )

    def dumps(self):
        return None

    def loads(self, state):
        return None


def create(doc, core=None, leads=None, mode=geometry.MODE_FINISHED,
           thickness=DEFAULT_THICKNESS, wetting=DEFAULT_WETTING,
           radius=DEFAULT_RADIUS, color=DEFAULT_COLOR):
    """Создаёт объект «Оливка» в документе (вне Body) и назначает свойства."""
    obj = doc.addObject("Part::FeaturePython", FEATURE_NAME)
    obj.Label = FEATURE_LABEL
    obj.addProperty("App::PropertyLink", "Core", PROPERTY_GROUP, "Исходный корпус: один solid")
    obj.addProperty("App::PropertyLinkList", "Leads", PROPERTY_GROUP,
                    "Металлические выводы: прямые цилиндрические тела")
    obj.addProperty("App::PropertyEnumeration", "BodyMode", PROPERTY_GROUP,
                    "Что означает исходный корпус")
    obj.addProperty("App::PropertyLength", "Thickness", PROPERTY_GROUP,
                    "Толщина наружного слоя в режиме сердцевины")
    obj.addProperty("App::PropertyLength", "WettingLength", PROPERTY_GROUP,
                    "Длина смачивания L от выхода оси из оболочки")
    obj.addProperty("App::PropertyLength", "MeniscusRadius", PROPERTY_GROUP,
                    "Наружный радиус R пятна у основания на плоской опоре")
    obj.addProperty("App::PropertyColor", "ResinColor", PROPERTY_GROUP,
                    "Цвет смолы для просмотра и экспорта")
    obj.addProperty("App::PropertyString", "Diagnostic", PROPERTY_GROUP,
                    "Состояние последнего пересчёта")
    obj.setEditorMode("Diagnostic", 2)
    obj.BodyMode = list(geometry.MODES)
    obj.BodyMode = mode if mode in geometry.MODES else geometry.MODE_FINISHED
    obj.Thickness = thickness
    obj.WettingLength = wetting
    obj.MeniscusRadius = radius
    obj.ResinColor = color
    if core is not None:
        obj.Core = core
    if leads:
        obj.Leads = list(leads)
    obj.Proxy = CoatingFeature()
    if App.GuiUp:
        from .gui.command import ViewProvider

        obj.ViewObject.Proxy = ViewProvider()
    return obj


def assign(obj, core=None, leads=None, mode=None, thickness=None,
           wetting=None, radius=None, color=None) -> None:
    """Записывает свойства без пересчёта (для панели и тестов)."""
    if core is not None:
        obj.Core = core
    if leads is not None:
        obj.Leads = list(leads)
    if mode is not None:
        obj.BodyMode = mode
    if thickness is not None:
        obj.Thickness = thickness
    if wetting is not None:
        obj.WettingLength = wetting
    if radius is not None:
        obj.MeniscusRadius = radius
    if color is not None:
        obj.ResinColor = color
