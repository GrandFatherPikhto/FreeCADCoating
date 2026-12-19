"""Математика профиля наплыва смолы.

Модуль не зависит от FreeCAD и Qt: его можно запускать в обычном Python.
Меридиональное сечение задаётся координатами (rho, z): rho — расстояние до оси
вывода, z — расстояние от внешней поверхности корпуса вдоль вывода к его
свободному концу. Все длины — в миллиметрах (единицы длины FreeCAD), углы — в
градусах, объём — в мм³.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Именованные допуски. Длины — мм, углы — градусы, объём — относительная доля.
ACCEPT_LENGTH = 1e-3   # линейные измерения при приёмке BRep
ACCEPT_VOLUME = 1e-3   # относительная погрешность объёма (0,1 %)
ACCEPT_ANGLE = 1.0     # расхождение касательных на гладком шве
EPS = 1e-9             # порог сравнения в математике профиля

# Коды диагностики. По коду интерфейс выбирает проблемную область и подсказку.
RADIUS = "radius"
WETTING = "wetting"
THICKNESS = "thickness"
RESIDUAL_METAL = "residual_metal"
OVERLAP = "overlap"
FOOTPRINT = "footprint"
GEOMETRY = "geometry"


class CoatingError(ValueError):
    """Ошибка параметров или геометрии с кодом, объектом и причиной."""

    def __init__(self, code: str, message: str, lead: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.lead = lead
        self.details = dict(details or {})

    def __str__(self) -> str:
        if self.lead:
            return f"{self.lead}: {self.message}"
        return self.message


def _unit(value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or value < -EPS or value > 1.0 + EPS:
        raise CoatingError(GEOMETRY, f"Параметр профиля u={value:.6g} должен лежать в пределах 0…1.")
    return min(1.0, max(0.0, value))


def ring_volume(r: float, R: float, L: float) -> float:
    """Объём кольцевой добавки над плоской опорой, мм³.

    V = pi * L * [r (R - r) / 3 + (R - r)^2 / 15].
    """
    check_profile(r, R, L)
    delta = R - r
    return math.pi * L * (r * delta / 3.0 + delta * delta / 15.0)


def line_distance(p1, d1, p2, d2) -> float:
    """Наименьшее расстояние между двумя прямыми в 3D.

    p1, p2 — точки, d1, d2 — направления в виде кортежей (x, y, z).
    """
    ux, uy, uz = d1
    vx, vy, vz = d2
    un = math.sqrt(ux * ux + uy * uy + uz * uz)
    vn = math.sqrt(vx * vx + vy * vy + vz * vz)
    if un <= EPS or vn <= EPS:
        raise CoatingError(GEOMETRY, "Нулевое направление оси вывода.")
    ux, uy, uz = ux / un, uy / un, uz / un
    vx, vy, vz = vx / vn, vy / vn, vz / vn
    wx, wy, wz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    cn = math.sqrt(cx * cx + cy * cy + cz * cz)
    if cn <= EPS:
        # Прямые параллельны: расстояние от точки до направления.
        dx = wy * uz - wz * uy
        dy = wz * ux - wx * uz
        dz = wx * uy - wy * ux
        return math.sqrt(dx * dx + dy * dy + dz * dz)
    return abs(wx * cx + wy * cy + wz * cz) / cn


def check_profile(r: float, R: float, L: float, lead: str | None = None) -> None:
    """Проверяет параметры профиля: r > 0, R > r, L > 0."""
    for name, value in (("r", r), ("R", R), ("L", L)):
        if not math.isfinite(value):
            raise CoatingError(GEOMETRY, f"Параметр {name} должен быть конечным числом.", lead)
    if r <= EPS:
        raise CoatingError(RADIUS, f"Радиус металла вывода r={r:.3g} мм должен быть больше нуля.", lead)
    if R <= r + EPS:
        raise CoatingError(
            RADIUS,
            f"Наружный радиус R={R:.3g} мм должен превышать радиус проволоки r={r:.3g} мм. "
            f"Увеличьте MeniscusRadius или проверьте диаметр вывода.",
            lead,
            {"r": r, "R": R},
        )
    if L <= EPS:
        raise CoatingError(
            WETTING,
            f"Длина смачивания L={L:.3g} мм должна быть больше нуля.",
            lead,
            {"L": L},
        )


def check_thickness(thickness: float, lead: str | None = None) -> None:
    """Проверяет положительную толщину наружного слоя в режиме BareCore."""
    if not math.isfinite(thickness) or thickness <= EPS:
        raise CoatingError(
            THICKNESS,
            f"Толщина наружного слоя {thickness:.3g} мм должна быть больше нуля.",
            lead,
            {"Thickness": thickness},
        )


def check_residual_metal(L: float, free_length: float, lead: str | None = None) -> None:
    """Требует, чтобы после наплыва остался открытый металл вывода."""
    if L >= free_length - EPS:
        raise CoatingError(
            RESIDUAL_METAL,
            f"Наплыв длиной {L:.3g} мм перекрывает весь открытый вывод ({free_length:.3g} мм). "
            f"Уменьшите WettingLength ниже {free_length:.3g} мм.",
            lead,
            {"L": L, "free": free_length},
        )


def check_spacing(distance: float, R: float, lead: str | None = None, other: str | None = None) -> None:
    """Запрещает пересечение пятен наплывов двух выводов."""
    if distance <= 2.0 * R + EPS:
        limit = distance / 2.0
        both = f"{lead} и {other}" if lead and other else (lead or "")
        prefix = f"{both}: " if both else ""
        raise CoatingError(
            OVERLAP,
            f"{prefix}пятна наплывов пересекаются: расстояние между осями {distance:.3g} мм "
            f"не больше 2R={2.0 * R:.3g} мм. Уменьшите MeniscusRadius ниже {limit:.3g} мм.",
            lead,
            {"distance": distance, "R": R, "limit": limit, "other": other},
        )


def check_footprint(clearance: float, R: float, lead: str | None = None) -> None:
    """Требует, чтобы пятно радиуса R не выходило за торец и острую кромку.

    clearance — запас от границы пятна до края опоры вдоль поверхности, мм.
    """
    if clearance <= EPS:
        raise CoatingError(
            FOOTPRINT,
            f"Пятно радиуса R={R:.3g} мм выходит за край опоры или пересекает острую кромку "
            f"(запас {clearance:.3g} мм). Уменьшите MeniscusRadius хотя бы на {max(0.0, -clearance):.3g} мм.",
            lead,
            {"R": R, "clearance": clearance},
        )


@dataclass(frozen=True)
class Profile:
    """Профиль наплыва на плоской опоре.

    Квадратичная кривая Безье с опорными точками (R, 0), (r, 0), (r, L):
    rho(u) = r + (R - r) (1 - u)^2, z(u) = L u^2.
    """

    r: float
    R: float
    L: float

    def __post_init__(self) -> None:
        check_profile(self.r, self.R, self.L)

    @property
    def width(self) -> float:
        return self.R - self.r

    @property
    def poles(self):
        """Опорные точки кривой Безье в координатах (rho, z)."""
        return ((self.R, 0.0), (self.r, 0.0), (self.r, self.L))

    def radius(self, u: float) -> float:
        u = _unit(u)
        return self.r + self.width * (1.0 - u) ** 2

    def height(self, u: float) -> float:
        u = _unit(u)
        return self.L * u * u

    def point(self, u: float) -> tuple[float, float]:
        return self.radius(u), self.height(u)

    def derivative(self, u: float) -> tuple[float, float]:
        u = _unit(u)
        return -2.0 * self.width * (1.0 - u), 2.0 * self.L * u

    def tangent(self, u: float) -> tuple[float, float]:
        """Единичный вектор касательной в плоскости (rho, z)."""
        drho, dz = self.derivative(u)
        length = math.hypot(drho, dz)
        if length <= EPS:
            raise CoatingError(GEOMETRY, f"Вырожденная касательная профиля при u={u:.6g}.")
        return drho / length, dz / length

    def inclination(self, u: float) -> float:
        """Угол касательной к опоре в градусах: 0 — вдоль опоры, 90 — вдоль оси."""
        drho, dz = self.derivative(u)
        return math.degrees(math.atan2(dz, -drho))

    def u_at_height(self, z: float) -> float:
        """Параметр u для заданной высоты z над опорой."""
        if z < -EPS or z > self.L + EPS:
            raise CoatingError(
                GEOMETRY,
                f"Высота z={z:.6g} мм вне наплыва 0…{self.L:.6g} мм.",
                details={"z": z, "L": self.L},
            )
        return math.sqrt(min(1.0, max(0.0, z / self.L)))

    def radius_at_height(self, z: float) -> float:
        return self.radius(self.u_at_height(z))

    def diameter_at_height(self, z: float) -> float:
        return 2.0 * self.radius_at_height(z)

    @property
    def volume(self) -> float:
        """Объём кольцевой добавки над опорой, мм³."""
        return ring_volume(self.r, self.R, self.L)
