"""Генераторы эталонных моделей A и B из SPEC.md (FreeCAD)."""

# Импорт FreeCAD очищает ранее импортированные глобальные имена модуля.
import FreeCAD as App  # noqa: F401
import Part

V = App.Vector

LEAD_RADIUS = 0.30
LEAD_DIAMETER = 0.60
LEAD_TOP = 1.0
LEAD_BOTTOM = -12.0


def make_box(a=16.0, b=6.0, c=10.0):
    """A: брусок a×b×c, центр нижней грани в начале координат."""
    return Part.makeBox(a, b, c, V(-a / 2.0, -b / 2.0, 0.0))


def make_capsule(length=16.0):
    """B: капсульное сечение в YZ, вытянутое вдоль X от -length/2 до +length/2.

    Нижняя полуокружность радиуса 3 с центром (0, 3), верхняя радиуса 3 с
    центром (0, 7), вертикальные касательные при Y = ±3.
    """
    lower = Part.Arc(V(0, -3, 3), V(0, 0, 0), V(0, 3, 3))
    right = Part.makeLine(V(0, 3, 3), V(0, 3, 7))
    upper = Part.Arc(V(0, 3, 7), V(0, 0, 10), V(0, -3, 7))
    left = Part.makeLine(V(0, -3, 7), V(0, -3, 3))
    face = Part.Face(Part.Wire([lower.toShape(), right, upper.toShape(), left]))
    solid = face.extrude(V(length, 0, 0))
    solid.translate(V(-length / 2.0, 0, 0))
    return solid


def make_lead(x=0.0, y=0.0, radius=LEAD_RADIUS, top=LEAD_TOP, bottom=LEAD_BOTTOM):
    """Прямой цилиндрический вывод вдоль −Z от Z=bottom до Z=top."""
    return Part.makeCylinder(radius, top - bottom, V(x, y, bottom), V(0, 0, 1))


def sample_a(lead_x=(-5.0,)):
    """A: плоский образец с выводами в заданных центрах по X."""
    core = make_box()
    leads = [(f"A{x:+.1f}".replace(".", "_"), make_lead(x)) for x in lead_x]
    return core, leads


def sample_b(lead_x=(-5.0, 5.0)):
    """B: условный CBB22 с выводами в заданных центрах по X."""
    core = make_capsule()
    leads = [(f"B{x:+.1f}".replace(".", "_"), make_lead(x)) for x in lead_x]
    return core, leads


def transform(core, leads, placement):
    """Поворачивает и переносит сборку целиком, не меняя исходных форм."""
    new_core = core.copy()
    new_core.Placement = placement.multiply(new_core.Placement)
    new_leads = []
    for name, shape in leads:
        moved = shape.copy()
        moved.Placement = placement.multiply(moved.Placement)
        new_leads.append((name, moved))
    return new_core, new_leads


def rotated_b(angle=90.0, vector=(0, 1, 0), offset=(25.0, -10.0, 7.0)):
    """B, повёрнутый на angle вокруг vector и перенесённый на offset."""
    core, leads = sample_b()
    placement = App.Placement(V(*offset), App.Rotation(V(*vector), angle))
    return transform(core, leads, placement)
