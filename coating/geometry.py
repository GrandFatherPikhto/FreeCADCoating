"""Построение обливки: оболочка, наплывы, булевы операции и контроль результата.

Модуль не импортирует FreeCADGui и Qt. Входные формы передаются явно и должны
быть уже приведены к мировым координатам.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import FreeCAD as App
import Part

from .profile import (
    EPS,
    GEOMETRY,
    CoatingError,
    Profile,
    check_footprint,
    check_profile,
    check_residual_metal,
    check_spacing,
    check_thickness,
    line_distance,
)

V = App.Vector

# Именованные допуски геометрии. Длины — мм, углы — градусы.
JOIN_TOL = 1e-3        # мм: стыковка точки выхода, границы пятна и вершин оболочки
OFFSET_TOL = 1e-3      # мм: точность аппроксимации смещения оболочки
BOOLEAN_TOL = 1e-5     # мм: мягкий допуск булевых операций на касательном шве
SEGMENT_COUNT = 32     # число меридиональных сечений перехода на кривом основании
FOOTPRINT_SAMPLES = 64  # число направлений проверки границы пятна
AXIS_ANGLE_DEG = 1.0   # градусы: отклонение оси вывода от нормали к основанию

MODE_FINISHED = "FinishedEnvelope"
MODE_BARE = "BareCore"
MODES = (MODE_FINISHED, MODE_BARE)


@dataclass
class LeadGeometry:
    """Разобранная геометрия одного вывода в мировых координатах."""

    name: str
    shape: Part.Shape
    axis_point: App.Vector
    direction: App.Vector      # единичный вектор от корпуса к свободному концу
    radius: float
    exit: App.Vector           # точка выхода оси из оболочки
    free_end: App.Vector
    base_face: Part.Face
    base_normal: App.Vector    # наружная нормаль основания в точке выхода
    embedded_length: float     # длина заглублённой части от выхода до конца проволоки
    free_length: float         # длина открытой части от выхода до свободного конца


@dataclass
class BuildResult:
    """Результат построения: геометрия и измеренные габариты."""

    resin: Part.Shape
    envelope: Part.Shape
    core: Part.Shape
    leads: list[LeadGeometry]
    mode: str
    thickness: float
    wetting: float
    radius: float
    body_size: tuple[float, float, float]
    full_size: tuple[float, float, float]
    profile: Profile
    envelope_volume: float
    resin_volume: float


def _fail(code: str, message: str, lead: str | None = None):
    raise CoatingError(code, message, lead)


def _solid(shape, what: str) -> None:
    if shape is None or shape.isNull():
        _fail(GEOMETRY, f"{what} пуст.")
    if not shape.isValid():
        _fail(GEOMETRY, f"{what} недействителен.")
    if not shape.Solids:
        _fail(GEOMETRY, f"{what} не содержит тел.")
    if shape.Volume <= EPS:
        _fail(GEOMETRY, f"{what} имеет нулевой объём.")


def _size(shape) -> tuple[float, float, float]:
    box = shape.optimalBoundingBox(False)
    return (box.XLength, box.YLength, box.ZLength)


def _closest_face(shape, point):
    best = None
    best_dist = None
    for face in shape.Faces:
        dist = Part.Vertex(point).distToShape(face)[0]
        if best_dist is None or dist < best_dist:
            best, best_dist = face, dist
    return best, best_dist


def _line_hits(shape, start, direction, limit: float):
    """Точки пересечения луча с оболочкой, отсортированные от начала."""
    line = Part.makeLine(start, start + direction * limit)
    try:
        cut = shape.section(line)
    except Exception as exc:  # noqa: BLE001
        _fail(GEOMETRY, f"Не удалось пересечь линию с оболочкой: {exc}")
    points = []
    for vertex in cut.Vertexes:
        q = V(vertex.Point.x, vertex.Point.y, vertex.Point.z)
        if all((q - other).Length > 1e-7 for other in points):
            points.append(q)
    points.sort(key=lambda q: (q - start).Length)
    return points


def _basis(direction):
    ref = V(1, 0, 0) if abs(direction.dot(V(1, 0, 0))) < 0.9 else V(0, 1, 0)
    e1 = (ref - direction * ref.dot(direction)).normalize()
    return e1, direction.cross(e1)


def _surface_normal(face, point):
    try:
        u, v = face.Surface.parameter(point)
        normal = V(face.normalAt(u, v))
    except Exception:  # noqa: BLE001
        return None
    if normal.Length <= EPS:
        return None
    return normal.normalize()


def _cylinder_info(shape, name: str):
    cylinders = [f for f in shape.Faces if isinstance(f.Surface, Part.Cylinder)]
    if not cylinders:
        _fail(GEOMETRY, "Вывод не является прямым круглым цилиндром: нет цилиндрической поверхности.", name)
    main = max(cylinders, key=lambda f: f.Area)
    surf = main.Surface
    axis = V(surf.Axis)
    axis.normalize()
    center = V(surf.Center)
    radius = float(surf.Radius)
    if radius <= EPS:
        _fail(GEOMETRY, "Радиус вывода нулевой.", name)
    for face in cylinders:
        other = face.Surface
        if abs(float(other.Radius) - radius) > JOIN_TOL:
            _fail(GEOMETRY, "Цилиндрические поверхности вывода имеют разный радиус.", name)
        other_axis = V(other.Axis)
        other_axis.normalize()
        if abs(abs(other_axis.dot(axis)) - 1.0) > math.sin(math.radians(AXIS_ANGLE_DEG)):
            _fail(GEOMETRY, "Вывод погнутый: оси цилиндрических поверхностей не совпадают.", name)
        delta = V(other.Center) - center
        if (delta - axis * delta.dot(axis)).Length > JOIN_TOL:
            _fail(GEOMETRY, "Цилиндрические поверхности вывода не соосны.", name)
    limit = math.cos(math.radians(AXIS_ANGLE_DEG))
    for face in shape.Faces:
        if isinstance(face.Surface, Part.Cylinder):
            continue
        if not isinstance(face.Surface, Part.Plane):
            _fail(GEOMETRY, "Допустим только прямой цилиндрический вывод с плоскими торцами.", name)
        normal = V(face.normalAt(0, 0))
        if normal.Length <= EPS:
            _fail(GEOMETRY, "Не удалось определить нормаль торца вывода.", name)
        normal.normalize()
        if abs(normal.dot(axis)) < limit:
            _fail(GEOMETRY, "Торец вывода не перпендикулярен его оси.", name)
    return center, axis, radius


def analyze_lead(name: str, shape, envelope) -> LeadGeometry:
    """Разбирает вывод: ось, радиус, концы, точку выхода и основание."""
    _solid(shape, f"Вывод {name}")
    if len(shape.Solids) != 1:
        _fail(GEOMETRY, "Вывод должен состоять из одного тела.", name)
    center, axis, radius = _cylinder_info(shape, name)
    projections = [(V(vertex.Point) - center).dot(axis) for vertex in shape.Vertexes]
    if not projections:
        _fail(GEOMETRY, "Не удалось определить концы вывода.", name)
    t0, t1 = min(projections), max(projections)
    if t1 - t0 <= JOIN_TOL:
        _fail(GEOMETRY, "Вывод имеет нулевую длину.", name)
    end0 = center + axis * t0
    end1 = center + axis * t1
    inside0 = envelope.isInside(end0, 0.0, False)
    inside1 = envelope.isInside(end1, 0.0, False)
    if inside0 == inside1:
        _fail(
            GEOMETRY,
            "Не удалось однозначно определить свободный конец вывода: оба конца внутри или оба снаружи корпуса.",
            name,
        )
    if inside0:
        embedded, free = end0, end1
        direction = (end1 - end0).normalize()
    else:
        embedded, free = end1, end0
        direction = (end0 - end1).normalize()
    total = (free - embedded).Length
    hits = _line_hits(envelope, embedded, direction, total)
    if len(hits) != 1:
        _fail(GEOMETRY, f"Ось вывода пересекает оболочку {len(hits)} раз; ожидается один выход.", name)
    exit_point = hits[0]
    base_face, distance = _closest_face(envelope, exit_point)
    if base_face is None or distance > JOIN_TOL:
        _fail(GEOMETRY, f"Не найдено основание у точки выхода (отклонение {distance:.4g} мм).", name)
    normal = _surface_normal(base_face, exit_point)
    if normal is None:
        _fail(GEOMETRY, "Не удалось определить нормаль основания в точке выхода.", name)
    if normal.dot(direction) < 0:
        normal = normal * -1.0
    angle = math.degrees(math.acos(max(-1.0, min(1.0, normal.dot(direction)))))
    if angle > AXIS_ANGLE_DEG:
        _fail(
            GEOMETRY,
            f"Ось вывода отклоняется от нормали к основанию на {angle:.2f}°; "
            f"допустимо не более {AXIS_ANGLE_DEG:g}°.",
            name,
        )
    embedded_length = (exit_point - embedded).dot(direction)
    free_length = (free - exit_point).dot(direction)
    if free_length <= JOIN_TOL:
        _fail(GEOMETRY, "Свободный конец вывода оказался у основания.", name)
    return LeadGeometry(
        name=name,
        shape=shape,
        axis_point=center,
        direction=direction,
        radius=radius,
        exit=exit_point,
        free_end=free,
        base_face=base_face,
        base_normal=normal,
        embedded_length=embedded_length,
        free_length=free_length,
    )


def envelope(core, mode: str, thickness: float):
    """Внешний объём корпуса E до добавления наплывов."""
    if mode not in MODES:
        _fail(GEOMETRY, f"Неизвестный режим корпуса: {mode}.")
    _solid(core, "Корпус")
    if mode == MODE_FINISHED:
        return core
    check_thickness(thickness)
    try:
        shape = core.makeOffsetShape(thickness, OFFSET_TOL, join=0)
    except Exception as exc:  # noqa: BLE001
        _fail(GEOMETRY, f"Смещение оболочки корпуса не удалось: {exc}")
    _solid(shape, "Оболочка корпуса")
    if len(shape.Solids) != 1:
        _fail(GEOMETRY, "Смещение оболочки корпуса дало несколько тел.")
    return shape.Solids[0]


def _boundary_point(envelope_shape, lead: LeadGeometry, er, spot_radius: float, limit: float):
    """Проекция точки пятна вдоль оси на оболочку; проверка границы пятна."""
    p = lead.exit + er * spot_radius
    if envelope_shape.isInside(p, 0.0, False):
        _fail(GEOMETRY, "Основание вогнутое: точка пятна оказалась внутри корпуса.", lead.name)
    hits = _line_hits(envelope_shape, p, lead.direction * -1.0, limit)
    if not hits:
        distance = Part.Vertex(p).distToShape(envelope_shape)[0]
        check_footprint(-distance, spot_radius, lead.name)
    q = hits[0]
    on_base = Part.Vertex(q).distToShape(lead.base_face)[0]
    if on_base > JOIN_TOL:
        check_footprint(-on_base, spot_radius, lead.name)
    normal = _surface_normal(lead.base_face, q)
    if normal is None:
        _fail(GEOMETRY, "Не удалось определить нормаль основания на границе пятна.", lead.name)
    if normal.dot(lead.direction) < 0:
        normal = normal * -1.0
    meridian = lead.direction.cross(er)
    tangent = normal.cross(meridian)
    if tangent.Length <= EPS:
        _fail(GEOMETRY, "Касательная перехода вырождена.", lead.name)
    tangent.normalize()
    if tangent.dot(er) > 0:
        tangent = tangent * -1.0
    return q, normal, tangent


def _bezier_point(points, u: float):
    (p0, p1, p2, p3) = points
    a = (1.0 - u) ** 3
    b = 3.0 * u * (1.0 - u) ** 2
    c = 3.0 * u * u * (1.0 - u)
    d = u ** 3
    return p0 * a + p1 * b + p2 * c + p3 * d


def _bezier_curve(points):
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots(list(points), [4, 4], [0.0, 1.0], False, 3)
    return curve


def _overlaps(lead: LeadGeometry):
    """Размеры перекрытия внутрь металла и корпуса для устойчивых булевых операций."""
    delta = 0.2 * lead.radius
    depth = 0.5 * lead.embedded_length
    if lead.embedded_length <= JOIN_TOL:
        _fail(GEOMETRY, "Вывод не заглублён в корпус: некуда завести основание наплыва.", lead.name)
    if delta <= EPS or depth <= EPS:
        _fail(GEOMETRY, "Не удалось выбрать перекрытие наплыва с металлом и корпусом.", lead.name)
    return delta, depth


def _seed_flat(lead: LeadGeometry, profile: Profile, envelope_shape, er):
    """Точное тело вращения замкнутого меридионального контура на плоской опоре."""
    delta, depth = _overlaps(lead)
    q, normal, tangent = _boundary_point(envelope_shape, lead, er, profile.R, 2.0 * profile.R + lead.embedded_length)
    w = lead.exit + lead.direction * profile.L + er * profile.r
    k0 = 2.0 / 3.0 * (profile.R - profile.r)
    k1 = 2.0 / 3.0 * profile.L
    control = (q, q + tangent * k0, w - lead.direction * k1, w)
    zq = (q - lead.exit).dot(lead.direction)
    wi = lead.exit + lead.direction * (profile.L - delta) + er * (profile.r - delta)
    b1 = lead.exit + er * (profile.r - delta) + lead.direction * (zq - depth)
    b2 = lead.exit + er * profile.R + lead.direction * (zq - depth)
    wire = Part.Wire(
        [
            _bezier_curve(control).toShape(),
            Part.makeLine(w, wi),
            Part.makeLine(wi, b1),
            Part.makeLine(b1, b2),
            Part.makeLine(b2, q),
        ]
    )
    revolved = wire.revolve(lead.exit, lead.direction, 360)
    if not revolved.Shells:
        _fail(GEOMETRY, "Вращение профиля наплыва не дало оболочки.", lead.name)
    solid = Part.Solid(revolved.Shells[0])
    if not solid.isValid() or solid.Volume <= EPS:
        _fail(GEOMETRY, "Тело наплыва на плоской опоре недействительно.", lead.name)
    u_mid = 0.5
    inner = profile.r - delta
    outer = profile.radius(u_mid)
    rho = 0.5 * (inner + outer)
    point = lead.exit + er * rho + lead.direction * profile.height(u_mid)
    return _ensure_inside(solid, point, lead.name)


def _periodic_controls(values):
    """Контрольные точки равномерного периодического кубического B-сплайна."""
    n = len(values)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        matrix[i][i] = 4.0
        matrix[i][(i - 1) % n] += 1.0
        matrix[i][(i + 1) % n] += 1.0
    rhs = [[6.0 * v.x, 6.0 * v.y, 6.0 * v.z] for v in values]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(matrix[r][col]))
        if pivot != col:
            matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
            rhs[col], rhs[pivot] = rhs[pivot], rhs[col]
        pv = matrix[col][col]
        for row in range(col + 1, n):
            factor = matrix[row][col] / pv
            if factor:
                for c in range(col, n):
                    matrix[row][c] -= factor * matrix[col][c]
                for k in range(3):
                    rhs[row][k] -= factor * rhs[col][k]
    solution = [[0.0, 0.0, 0.0] for _ in range(n)]
    for i in range(n - 1, -1, -1):
        acc = rhs[i][:]
        for j in range(i + 1, n):
            for k in range(3):
                acc[k] -= matrix[i][j] * solution[j][k]
        pv = matrix[i][i]
        for k in range(3):
            solution[i][k] = acc[k] / pv
    return solution


def _periodic_surface(rows):
    n = len(rows[0])
    poles = [[values[j] for j in range(n)] for values in rows]
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        poles=poles,
        umults=[4, 4],
        vmults=[1] * (n + 1),
        uknots=[0.0, 1.0],
        vknots=[float(j) for j in range(n + 1)],
        uperiodic=False,
        vperiodic=True,
        udegree=3,
        vdegree=3,
    )
    return surface


def _edge_start(edge, h=1e-5):
    u0, u1 = edge.FirstParameter, edge.LastParameter
    p0 = edge.valueAt(u0)
    p1 = edge.valueAt(u0 + h * (u1 - u0) / (2.0 * math.pi))
    return p0, p1 - p0


def _aligned_circle(loop_edge, radius: float, center, direction):
    p0, t_loop = _edge_start(loop_edge)

    def radial(vector):
        value = vector - direction * vector.dot(direction)
        return value.normalize()

    target = radial(p0 - center)
    edge = Part.makeCircle(radius, center, direction).Edges[0]
    q0, _ = _edge_start(edge)
    source = radial(q0 - center)
    angle = math.degrees(math.atan2(direction.dot(source.cross(target)), source.dot(target)))
    circle = Part.makeCircle(radius, center, direction)
    circle.rotate(center, direction, angle)
    edge = circle.Edges[0]
    q0, t_circle = _edge_start(edge)
    if radial(t_circle).dot(radial(t_loop)) < 0:
        _fail(GEOMETRY, "Не удалось согласовать направление обхода окружности с границей перехода.")
    return edge


def _face_normal(face, point):
    normal = _surface_normal(face, point)
    if normal is None:
        _fail(GEOMETRY, "Не удалось определить нормаль вспомогательной поверхности.")
    return normal


def _orient(face, reference, point):
    normal = _face_normal(face, point)
    if normal.dot(reference) < 0:
        return face.reversed()
    return face


def _ensure_inside(solid, point, name: str):
    if not solid.isInside(point, 0.0, False):
        copy = solid.copy()
        copy.reverse()
        if copy.isInside(point, 0.0, False):
            return copy
        _fail(GEOMETRY, "Не удалось согласовать ориентацию тела наплыва.", name)
    return solid


def _seed_curved(lead: LeadGeometry, profile: Profile, envelope_shape):
    """Переход на криволинейном основании: периодическая поверхность и замыкания."""
    e1, e2 = _basis(lead.direction)
    limit = 2.0 * profile.R + lead.embedded_length
    samples = []
    rows = [[], [], [], []]
    for k in range(SEGMENT_COUNT):
        theta = 2.0 * math.pi * k / SEGMENT_COUNT
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        q, normal, tangent = _boundary_point(envelope_shape, lead, er, profile.R, limit)
        w = lead.exit + lead.direction * profile.L + er * profile.r
        k0 = 2.0 / 3.0 * (profile.R - profile.r)
        k1 = 2.0 / 3.0 * profile.L
        control = (q, q + tangent * k0, w - lead.direction * k1, w)
        for i in range(4):
            rows[i].append(control[i])
        samples.append((er, q, normal, tangent, control))
    for er, q, normal, tangent, control in samples:
        for u in (0.25, 0.5, 0.75):
            point = _bezier_point(control, u)
            if envelope_shape.isInside(point, 0.0, False):
                _fail(GEOMETRY, "Переход пересекает корпус: пятно заходит на крутую кромку.", lead.name)
    surface = _periodic_surface([_periodic_controls(row) for row in rows])
    shape = surface.toShape()
    if not shape.Faces or len(shape.Faces) != 1 or not shape.isValid():
        _fail(GEOMETRY, "Поверхность перехода не построена.", lead.name)
    face = shape.Faces[0]
    face = _orient(face, samples[0][2], samples[0][1])
    loops = [edge for edge in face.Edges if edge.isClosed()]
    if len(loops) < 2:
        _fail(GEOMETRY, "У поверхности перехода не найдены замкнутые границы.", lead.name)
    base_edge = max(loops, key=lambda edge: edge.Length)
    top_edge = min(loops, key=lambda edge: edge.Length)
    delta, depth = _overlaps(lead)
    z_min = min((q - lead.exit).dot(lead.direction) for _, q, _, _, _ in samples)
    deep_center = lead.exit + lead.direction * (z_min - depth)
    tiny_radius = min(0.25 * lead.radius, 0.05)
    k2 = min(0.2, 0.5 * profile.L)
    tiny_center = lead.exit + lead.direction * (profile.L - k2)
    base_circle = _aligned_circle(base_edge, profile.R, deep_center, lead.direction)
    top_circle = _aligned_circle(top_edge, tiny_radius, tiny_center, lead.direction)
    top_strip = Part.makeRuledSurface(top_edge, top_circle).Faces[0]
    base_strip = Part.makeRuledSurface(base_edge, base_circle).Faces[0]
    tiny_disk = Part.Face(Part.Wire([top_circle]))
    deep_disk = Part.Face(Part.Wire([base_circle]))
    axis = lead.direction

    def radial_of(point):
        return point - lead.exit - axis * (point - lead.exit).dot(axis)

    top_point = top_strip.CenterOfMass
    top_strip = _orient(top_strip, radial_of(top_point), top_point)
    base_point = base_strip.CenterOfMass
    base_strip = _orient(base_strip, radial_of(base_point), base_point)
    tiny_point = tiny_disk.CenterOfMass
    tiny_disk = _orient(tiny_disk, axis, tiny_point)
    deep_point = deep_disk.CenterOfMass
    deep_disk = _orient(deep_disk, axis * -1.0, deep_point)
    shell = Part.Shell([face, top_strip, base_strip, tiny_disk, deep_disk])
    if not shell.isClosed():
        shell.sewShape(JOIN_TOL)
    if not shell.isClosed():
        _fail(GEOMETRY, "Оболочка наплыва не замкнута.", lead.name)
    solid = Part.Solid(shell)
    if not solid.isValid() or solid.Volume <= EPS:
        _fail(GEOMETRY, "Тело наплыва на кривом основании недействительно.", lead.name)
    return _ensure_inside(solid, lead.exit + lead.direction * (profile.L * 0.5), lead.name)


def build(core, leads, mode: str, thickness: float, wetting: float, spot_radius: float) -> BuildResult:
    """Строит смолу: F минус корпус и металл.

    core — исходный корпус; leads — список пар (имя, форма) или объектов с
    атрибутом Shape. Все формы в мировых координатах.
    """
    if core is None:
        _fail(GEOMETRY, "Корпус не задан.")
    core_shape = core if isinstance(core, Part.Shape) else core.Shape
    _solid(core_shape, "Корпус")
    if not leads:
        _fail(GEOMETRY, "Назначьте хотя бы один вывод.")
    shapes = []
    seen = set()
    for item in leads:
        if isinstance(item, tuple):
            name, shape = item
        else:
            name, shape = item.Name, item.Shape
        if id(shape) in seen:
            _fail(GEOMETRY, "Один вывод назначен дважды.", name)
        seen.add(id(shape))
        shapes.append((name, shape))
    envelope_shape = envelope(core_shape, mode, thickness)
    lead_data = [analyze_lead(name, shape, envelope_shape) for name, shape in shapes]
    profiles = []
    for lead in lead_data:
        check_profile(lead.radius, spot_radius, wetting, lead.name)
        check_residual_metal(wetting, lead.free_length, lead.name)
        profiles.append(Profile(lead.radius, spot_radius, wetting))
    for i, first in enumerate(lead_data):
        for second in lead_data[:i]:
            distance = line_distance(
                (first.axis_point.x, first.axis_point.y, first.axis_point.z),
                (first.direction.x, first.direction.y, first.direction.z),
                (second.axis_point.x, second.axis_point.y, second.axis_point.z),
                (second.direction.x, second.direction.y, second.direction.z),
            )
            check_spacing(distance, spot_radius, first.name, second.name)
    seeds = []
    for lead, profile in zip(lead_data, profiles):
        planar = isinstance(lead.base_face.Surface, Part.Plane)
        if planar:
            e1, _ = _basis(lead.direction)
            seed = _seed_flat(lead, profile, envelope_shape, e1)
        else:
            seed = _seed_curved(lead, profile, envelope_shape)
        if not seed.isValid() or len(seed.Solids) != 1:
            _fail(GEOMETRY, "Тело наплыва недействительно.", lead.name)
        seeds.append(seed)
    fused = envelope_shape
    for seed in seeds:
        fused = fused.fuse([seed], BOOLEAN_TOL)
    if fused.isNull() or not fused.isValid():
        _fail(GEOMETRY, "Объединение оболочки и наплывов недействительно.")
    if fused.Volume <= envelope_shape.Volume + EPS:
        _fail(GEOMETRY, "Наплывы не соединились с оболочкой при объединении.")
    resin = fused.cut([core_shape], BOOLEAN_TOL)
    for _, shape in shapes:
        resin = resin.cut([shape], BOOLEAN_TOL)
    if resin.isNull() or not resin.isValid():
        _fail(GEOMETRY, "Результат вычитания корпуса и металла недействителен.")
    if len(resin.Solids) == 0 or resin.Volume <= EPS:
        _fail(GEOMETRY, "Смола не добавлена: результат пуст.")
    if mode == MODE_BARE and len(resin.Solids) != 1:
        _fail(GEOMETRY, "В режиме сердцевины оболочка и наплывы должны образовать один solid.")
    return BuildResult(
        resin=resin,
        envelope=envelope_shape,
        core=core_shape,
        leads=lead_data,
        mode=mode,
        thickness=thickness,
        wetting=wetting,
        radius=spot_radius,
        body_size=_size(envelope_shape),
        full_size=_size(fused),
        profile=profiles[0],
        envelope_volume=envelope_shape.Volume,
        resin_volume=resin.Volume,
    )


def _meridian_plane(lead: LeadGeometry, er, size: float = 40.0):
    p = lead.exit
    d = lead.direction
    corners = [
        p - er * size - d * size,
        p + er * size - d * size,
        p + er * size + d * size,
        p - er * size + d * size,
    ]
    corners.append(corners[0])
    return Part.Face(Part.makePolygon(corners))


def _closest_on_edge(edge, point):
    u0, u1 = edge.FirstParameter, edge.LastParameter

    def distance(t):
        return (edge.valueAt(t) - point).Length

    best_t, best_d = None, None
    for i in range(49):
        t = u0 + (u1 - u0) * i / 48.0
        d = distance(t)
        if best_d is None or d < best_d:
            best_t, best_d = t, d
    step = (u1 - u0) / 48.0
    left, right = max(u0, best_t - step), min(u1, best_t + step)
    for _ in range(48):
        third = (right - left) / 3.0
        a, b = left + third, right - third
        if distance(a) <= distance(b):
            right = b
        else:
            left = a
    t = 0.5 * (left + right)
    return t, distance(t)


def _section_tangent(shape, plane, point, tol: float = 0.05):
    section = shape.section(plane)
    best = None
    best_dist = None
    for edge in section.Edges:
        t, d = _closest_on_edge(edge, point)
        if best_dist is None or d < best_dist:
            best_dist = d
            best = (edge, t)
    if best is None or best_dist is None or best_dist > tol:
        return None, best_dist
    edge, t = best
    u0, u1 = edge.FirstParameter, edge.LastParameter
    span = u1 - u0
    h = span * 1e-4
    a, b = max(u0, t - h), min(u1, t + h)
    if b - a <= EPS * span:
        return None, best_dist
    tangent = edge.valueAt(b) - edge.valueAt(a)
    if tangent.Length <= EPS:
        return None, best_dist
    return tangent.normalize(), best_dist


def seam_tangent_angles(resin, envelope_shape, lead: LeadGeometry, spot_radius: float, count: int = 16):
    """Измеряет касательные по обе стороны шва в count направлениях.

    Возвращает список словарей: угол между касательными в градусах, зазор до
    оболочки и признак успеха.
    """
    e1, e2 = _basis(lead.direction)
    limit = 2.0 * spot_radius + lead.embedded_length + 1.0
    rows = []
    for k in range(count):
        theta = 2.0 * math.pi * k / count
        er = e1 * math.cos(theta) + e2 * math.sin(theta)
        q, _, _ = _boundary_point(envelope_shape, lead, er, spot_radius, limit)
        plane = _meridian_plane(lead, er)
        tan_resin, dist_resin = _section_tangent(resin, plane, q)
        tan_env, dist_env = _section_tangent(envelope_shape, plane, q)
        if tan_resin is None or tan_env is None:
            rows.append(
                {
                    "theta": math.degrees(theta),
                    "angle": None,
                    "gap": dist_resin,
                    "envelope_gap": dist_env,
                    "ok": False,
                }
            )
            continue
        dot = abs(tan_resin.dot(tan_env))
        rows.append(
            {
                "theta": math.degrees(theta),
                "angle": math.degrees(math.acos(max(-1.0, min(1.0, dot)))),
                "gap": dist_resin,
                "envelope_gap": dist_env,
                "ok": True,
            }
        )
    return rows
