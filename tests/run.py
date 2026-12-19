"""Тесты ядра FreeCAD для FreeCADCoating.

Запуск в окружении FreeCAD:
    & "$env:LOCALAPPDATA\\Programs\\FreeCAD 26.3\\bin\\python.exe" .\\tests\\run.py
Ноль выполненных тестов или ошибка приводят к ненулевому коду возврата.
"""

# Импорт FreeCAD очищает ранее импортированные глобальные имена модуля.
import FreeCAD as App
import Part

import math
import shutil
import sys
import unittest
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from coating import geometry  # noqa: E402
from coating.profile import (  # noqa: E402
    ACCEPT_ANGLE,
    ACCEPT_LENGTH,
    ACCEPT_VOLUME,
    FOOTPRINT,
    OVERLAP,
    RADIUS,
    RESIDUAL_METAL,
    WETTING,
    CoatingError,
)
import generators as gen  # noqa: E402

V = App.Vector
THICKNESS = 0.30
WETTING_LENGTH = 1.50
SPOT_RADIUS = 1.20
EXPECTED_VOLUME = 0.216 * math.pi


def build(core, leads, mode=geometry.MODE_FINISHED, thickness=THICKNESS,
          wetting=WETTING_LENGTH, radius=SPOT_RADIUS):
    return geometry.build(core, leads, mode, thickness, wetting, radius)


def horizontal_section(shape, z: float):
    plane = Part.makePlane(60, 60, V(-30, -30, z), V(0, 0, 1))
    return shape.section(plane)


def thickness_deviation(envelope, core, thickness, limit=150):
    vertices, _ = envelope.tessellate(0.05)
    step = max(1, len(vertices) // limit)
    worst = 0.0
    for point in vertices[::step]:
        worst = max(worst, abs(Part.Vertex(point).distToShape(core)[0] - thickness))
    return worst


def max_diameter(section, axis_x: float, axis_y: float = 0.0) -> float:
    radius = 0.0
    for edge in section.Edges:
        u0, u1 = edge.FirstParameter, edge.LastParameter
        for i in range(65):
            point = edge.valueAt(u0 + (u1 - u0) * i / 64.0)
            radius = max(radius, math.hypot(point.x - axis_x, point.y - axis_y))
    return 2.0 * radius


class GeometryCase(unittest.TestCase):
    def assertValidResin(self, result, solids=None):
        resin = result.resin
        self.assertTrue(resin.isValid(), "Смола недействительна.")
        self.assertGreater(resin.Volume, 1e-6)
        self.assertFalse([f for f in resin.Faces if f.Area <= 1e-9], "Вырожденные грани.")
        self.assertFalse([e for e in resin.Edges if e.Length <= 1e-9], "Нулевые рёбра.")
        if solids is not None:
            self.assertEqual(len(resin.Solids), solids)

    def assertNoIntersection(self, result):
        shapes = [("корпус", result.core)] + [(lead.name, lead.shape) for lead in result.leads]
        for name, shape in shapes:
            common = result.resin.common(shape)
            volume = 0.0 if common.isNull() else common.Volume
            self.assertLessEqual(volume, 1e-5, f"Смола пересекается с {name}: {volume:.6f} мм³")

    def seam_report(self, result, lead, spot_radius, count=16):
        rows = geometry.seam_tangent_angles(result.resin, result.envelope, lead, spot_radius, count)
        self.assertTrue(all(row["ok"] for row in rows), f"Шов не найден: {rows}")
        angles = [row["angle"] for row in rows]
        e1, e2 = geometry._basis(lead.direction)
        gaps = []
        for k in range(count):
            theta = 2.0 * math.pi * k / count
            er = e1 * math.cos(theta) + e2 * math.sin(theta)
            q, _, _ = geometry._boundary_point(
                result.envelope, lead, er, spot_radius,
                2.0 * spot_radius + lead.embedded_length + 1.0)
            gaps.append(Part.Vertex(q).distToShape(result.resin)[0])
        return max(angles), max(gaps)


class Test01FlatSingle(GeometryCase):
    def test_01_flat_single_finished(self):
        core, leads = gen.sample_a((-5.0,))
        result = build(core, leads)
        self.assertValidResin(result, solids=1)
        self.assertNoIntersection(result)
        expected = EXPECTED_VOLUME
        relative = abs(result.resin.Volume - expected) / expected
        print(f"[01] объём={result.resin.Volume:.9f} ожидание={expected:.9f} "
              f"отклонение={relative * 100:.6f}%")
        self.assertLessEqual(relative, ACCEPT_VOLUME)
        section = horizontal_section(result.resin, -0.375)
        diameter = max_diameter(section, -5.0)
        print(f"[01] диаметр при Z=-0.375: {diameter:.5f} мм")
        self.assertAlmostEqual(diameter, 1.05, delta=ACCEPT_LENGTH)
        box = result.resin.optimalBoundingBox(False)
        print(f"[01] Z наплыва: {box.ZMin:.5f}..{box.ZMax:.5f}")
        self.assertAlmostEqual(box.ZMin, -WETTING_LENGTH, delta=ACCEPT_LENGTH)
        self.assertAlmostEqual(box.ZMax, 0.0, delta=ACCEPT_LENGTH)
        lead = result.leads[0]
        e1 = V(1, 0, 0)
        plane = geometry._meridian_plane(lead, e1)
        section = result.resin.section(plane)
        profile = result.profile
        worst = 0.0
        for i in range(41):
            rho, z = profile.point(i / 40.0)
            point = lead.exit + e1 * rho + lead.direction * z
            worst = max(worst, Part.Vertex(point).distToShape(section)[0])
        print(f"[01] отклонение профиля: {worst:.6f} мм")
        self.assertLessEqual(worst, ACCEPT_LENGTH)


class Test02FlatTwo(GeometryCase):
    def test_02_flat_two_finished(self):
        core, leads = gen.sample_a((-5.0, 5.0))
        result = build(core, leads)
        self.assertValidResin(result, solids=2)
        self.assertNoIntersection(result)
        expected = 2.0 * EXPECTED_VOLUME
        relative = abs(result.resin.Volume - expected) / expected
        print(f"[02] объём={result.resin.Volume:.9f} ожидание={expected:.9f} "
              f"отклонение={relative * 100:.6f}%")
        self.assertLessEqual(relative, ACCEPT_VOLUME)
        box = result.envelope.optimalBoundingBox(False)
        print(f"[02] габариты бруска: {box.XLength:.4f}×{box.YLength:.4f}×{box.ZLength:.4f}")
        self.assertAlmostEqual(box.XLength, 16.0, delta=ACCEPT_LENGTH)
        self.assertAlmostEqual(box.YLength, 6.0, delta=ACCEPT_LENGTH)
        self.assertAlmostEqual(box.ZLength, 10.0, delta=ACCEPT_LENGTH)


class Test03FlatBareCore(GeometryCase):
    def test_03_flat_bare_core(self):
        core, leads = gen.sample_a((-5.0,))
        result = build(core, leads, mode=geometry.MODE_BARE)
        self.assertValidResin(result, solids=1)
        self.assertNoIntersection(result)
        box = result.envelope.optimalBoundingBox(False)
        sizes = (box.XLength, box.YLength, box.ZLength)
        print(f"[03] габариты E: {sizes[0]:.4f}×{sizes[1]:.4f}×{sizes[2]:.4f}")
        for value, expected in zip(sizes, (16.6, 6.6, 10.6)):
            self.assertAlmostEqual(value, expected, delta=ACCEPT_LENGTH)
        resin_box = result.resin.optimalBoundingBox(False)
        print(f"[03] Z наплыва: {resin_box.ZMin:.5f}")
        self.assertAlmostEqual(resin_box.ZMin, -(THICKNESS + WETTING_LENGTH), delta=ACCEPT_LENGTH)
        worst = thickness_deviation(result.envelope, result.core, THICKNESS)
        print(f"[03] максимальное отклонение толщины оболочки: {worst:.6f} мм")
        self.assertLessEqual(worst, ACCEPT_LENGTH)
        self.assertGreater(result.envelope_volume, core.Volume)


class Test04CapsuleFinished(GeometryCase):
    def test_04_capsule_finished(self):
        core, leads = gen.sample_b()
        result = build(core, leads)
        self.assertValidResin(result, solids=2)
        self.assertNoIntersection(result)
        for lead in result.leads:
            angle, gap = self.seam_report(result, lead, SPOT_RADIUS, 16)
            print(f"[04] {lead.name}: угол={angle:.4f}°, зазор={gap:.6f} мм")
            self.assertLessEqual(angle, ACCEPT_ANGLE)
            self.assertLessEqual(gap, ACCEPT_LENGTH)


class Test05CapsuleBareCore(GeometryCase):
    def test_05_capsule_bare_core(self):
        core, leads = gen.sample_b()
        result = build(core, leads, mode=geometry.MODE_BARE)
        self.assertValidResin(result, solids=1)
        self.assertNoIntersection(result)
        kinds = {f.Surface.__class__.__name__ for f in result.envelope.Faces}
        print(f"[05] поверхности оболочки: {sorted(kinds)}")
        self.assertTrue("Toroid" in kinds or "Cylinder" in kinds)
        worst = thickness_deviation(result.envelope, result.core, THICKNESS)
        print(f"[05] отклонение толщины оболочки: {worst:.6f} мм")
        self.assertLessEqual(worst, ACCEPT_LENGTH)
        box = result.envelope.optimalBoundingBox(False)
        print(f"[05] габариты E: {box.XLength:.4f}×{box.YLength:.4f}×{box.ZLength:.4f}")
        self.assertAlmostEqual(box.XLength, 16.6, delta=ACCEPT_LENGTH)
        self.assertAlmostEqual(box.YLength, 6.6, delta=ACCEPT_LENGTH)
        self.assertAlmostEqual(box.ZLength, 10.6, delta=ACCEPT_LENGTH)
        for lead in result.leads:
            angle, gap = self.seam_report(result, lead, SPOT_RADIUS, 16)
            print(f"[05] {lead.name}: угол={angle:.4f}°, зазор={gap:.6f} мм")
            self.assertLessEqual(angle, ACCEPT_ANGLE)
            self.assertLessEqual(gap, ACCEPT_LENGTH)
        resin_box = result.resin.optimalBoundingBox(False)
        self.assertAlmostEqual(resin_box.ZMin, -(THICKNESS + WETTING_LENGTH), delta=ACCEPT_LENGTH)


class Test06Spacing(GeometryCase):
    def test_06_moved_axes(self):
        core, leads = gen.sample_b((-6.0, 6.0))
        result = build(core, leads)
        self.assertValidResin(result, solids=2)
        self.assertNoIntersection(result)
        core0, leads0 = gen.sample_b((-5.0, 5.0))
        base = build(core0, leads0)
        relative = abs(result.resin.Volume - base.resin.Volume) / base.resin.Volume
        print(f"[06] объём шаг 12: {result.resin.Volume:.6f}, шаг 10: {base.resin.Volume:.6f}, "
              f"отклонение={relative * 100:.6f}%")
        self.assertLessEqual(relative, ACCEPT_VOLUME)
        centers = []
        for solid in result.resin.Solids:
            com = solid.CenterOfMass
            centers.append(com.x)
        centers.sort()
        print(f"[06] центры воротников по X: {centers[0]:+.4f}, {centers[1]:+.4f}")
        self.assertAlmostEqual(centers[0], -6.0, delta=1e-2)
        self.assertAlmostEqual(centers[1], 6.0, delta=1e-2)
        for lead in result.leads:
            angle, gap = self.seam_report(result, lead, SPOT_RADIUS, 8)
            self.assertLessEqual(angle, ACCEPT_ANGLE)
            self.assertLessEqual(gap, ACCEPT_LENGTH)


class Test07Rotation(GeometryCase):
    def test_07_rotated_and_translated(self):
        core0, leads0 = gen.sample_b()
        base = build(core0, leads0)
        core, leads = gen.rotated_b()
        result = build(core, leads)
        self.assertValidResin(result, solids=2)
        self.assertNoIntersection(result)
        relative = abs(result.resin.Volume - base.resin.Volume) / base.resin.Volume
        print(f"[07] объём повёрнутой сборки: {result.resin.Volume:.6f}, "
              f"исходной: {base.resin.Volume:.6f}, отклонение={relative * 100:.6f}%")
        self.assertLessEqual(relative, ACCEPT_VOLUME)
        placement = App.Placement(V(25.0, -10.0, 7.0), App.Rotation(V(0, 1, 0), 90.0))
        moved = base.resin.copy()
        moved.Placement = placement.multiply(moved.Placement)
        expected_box = moved.optimalBoundingBox(False)
        actual_box = result.resin.optimalBoundingBox(False)
        for attr in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax"):
            self.assertAlmostEqual(getattr(actual_box, attr), getattr(expected_box, attr),
                                   delta=ACCEPT_LENGTH)
        for lead in result.leads:
            angle, gap = self.seam_report(result, lead, SPOT_RADIUS, 16)
            print(f"[07] {lead.name}: угол={angle:.4f}°, зазор={gap:.6f} мм")
            self.assertLessEqual(angle, ACCEPT_ANGLE)
            self.assertLessEqual(gap, ACCEPT_LENGTH)


class Test08Diagnostics(GeometryCase):
    def error(self, core, leads, mode=geometry.MODE_FINISHED, thickness=THICKNESS,
              wetting=WETTING_LENGTH, radius=SPOT_RADIUS):
        with self.assertRaises(CoatingError) as ctx:
            build(core, leads, mode=mode, thickness=thickness, wetting=wetting, radius=radius)
        return ctx.exception

    def test_08_parameters(self):
        core, leads = gen.sample_a((-5.0,))
        error = self.error(core, leads, radius=0.30)
        print(f"[08] R=0.30: {error.code}: {error}")
        self.assertEqual(error.code, RADIUS)
        self.assertEqual(error.lead, leads[0][0])
        error = self.error(core, leads, wetting=0.0)
        print(f"[08] L=0: {error.code}: {error}")
        self.assertEqual(error.code, WETTING)
        error = self.error(core, leads, wetting=13.0)
        print(f"[08] L=13: {error.code}: {error}")
        self.assertEqual(error.code, RESIDUAL_METAL)
        core2, leads2 = gen.sample_a((-1.0, 1.0))
        error = self.error(core2, leads2)
        print(f"[08] шаг 2: {error.code}: {error}")
        self.assertEqual(error.code, OVERLAP)
        self.assertIn("MeniscusRadius", str(error))
        good = build(core, leads)
        print(f"[08] после исправления: объём={good.resin.Volume:.6f}")
        self.assertValidResin(good, solids=1)


class Test09Footprint(GeometryCase):
    def test_09_spot_beyond_end(self):
        core, leads = gen.sample_b((-5.0, 7.50))
        with self.assertRaises(CoatingError) as ctx:
            build(core, leads)
        error = ctx.exception
        print(f"[09] {error.code}: {error}")
        self.assertEqual(error.code, FOOTPRINT)
        self.assertEqual(error.lead, leads[1][0])
        self.assertIn("MeniscusRadius", str(error))
        self.assertAlmostEqual(error.details.get("R", 0.0), SPOT_RADIUS, delta=1e-9)
        self.assertLess(error.details.get("clearance", 0.0), 0.0)
        fixed = build(core, leads, radius=0.45)
        print(f"[09] после уменьшения R: объём={fixed.resin.Volume:.6f}")
        self.assertValidResin(fixed, solids=2)
        self.assertNoIntersection(fixed)


def _make_document(name, lead_x=(-5.0, 5.0)):
    """Документ с корпусом и выводами как обычными Part::Feature."""
    doc = App.newDocument(name)
    core_shape, leads = gen.sample_b(lead_x)
    core_obj = doc.addObject("Part::Feature", "Core")
    core_obj.Shape = core_shape
    lead_objs = []
    for index, (_, shape) in enumerate(leads, 1):
        obj = doc.addObject("Part::Feature", f"Lead{index}")
        obj.Label = f"Вывод {index}"
        obj.Shape = shape
        lead_objs.append(obj)
    doc.recompute()
    return doc, core_obj, lead_objs


class Test10DocumentFeature(GeometryCase):
    def test_10_feature_undo_redo_and_error_state(self):
        from coating import feature

        doc, core_obj, lead_objs = _make_document("CoatingTest10")
        try:
            doc.openTransaction("Создать обливку")
            obj = feature.create(doc, core_obj, lead_objs)
            doc.commitTransaction()
            doc.recompute()
            self.assertTrue(obj.Shape.isValid())
            self.assertEqual(type(obj.Proxy).__module__, "coating.feature")
            volume = obj.Shape.Volume
            box = obj.Shape.optimalBoundingBox(False)
            print(f"[10] создано: объём={volume:.6f}, ZMin={box.ZMin:.5f}, {obj.Diagnostic}")
            self.assertAlmostEqual(box.ZMin, -WETTING_LENGTH, delta=ACCEPT_LENGTH)
            self.assertTrue(obj.Diagnostic.startswith("Готово"))
            doc.openTransaction("Изменить L")
            obj.WettingLength = 2.0
            doc.commitTransaction()
            doc.recompute()
            box = obj.Shape.optimalBoundingBox(False)
            print(f"[10] L=2: объём={obj.Shape.Volume:.6f}, ZMin={box.ZMin:.5f}")
            self.assertAlmostEqual(box.ZMin, -2.0, delta=ACCEPT_LENGTH)
            self.assertGreater(obj.Shape.Volume, volume)
            undo_count = doc.UndoCount
            self.assertGreaterEqual(undo_count, 2)
            doc.undo()
            doc.recompute()
            box = obj.Shape.optimalBoundingBox(False)
            self.assertAlmostEqual(obj.WettingLength.Value, WETTING_LENGTH, delta=1e-9)
            self.assertAlmostEqual(box.ZMin, -WETTING_LENGTH, delta=ACCEPT_LENGTH)
            doc.redo()
            doc.recompute()
            self.assertAlmostEqual(obj.WettingLength.Value, 2.0, delta=1e-9)
            print("[10] undo/redo: параметры восстановлены")
            obj.MeniscusRadius = 0.30
            doc.recompute()
            self.assertTrue(obj.Shape.isNull())
            self.assertIn("MeniscusRadius", obj.Diagnostic)
            self.assertAlmostEqual(obj.MeniscusRadius.Value, 0.30, delta=1e-9)
            print(f"[10] ошибка пересчёта: {obj.Diagnostic}")
            obj.MeniscusRadius = SPOT_RADIUS
            doc.recompute()
            self.assertTrue(obj.Shape.isValid())
            self.assertGreater(obj.Shape.Volume, 0.0)
            print(f"[10] после исправления: объём={obj.Shape.Volume:.6f}")
        finally:
            App.closeDocument(doc.Name)


class Test11Restart(GeometryCase):
    def test_11_save_and_reopen(self):
        import subprocess
        from coating import feature

        doc, core_obj, lead_objs = _make_document("CoatingTest11")
        path = ROOT / ".check" / "b.FCStd"
        try:
            obj = feature.create(doc, core_obj, lead_objs)
            doc.recompute()
            before_volume = obj.Shape.Volume
            before_box = obj.Shape.optimalBoundingBox(False)
            doc.saveAs(str(path))
            print(f"[11] сохранено: объём={before_volume:.6f}, ZMin={before_box.ZMin:.5f}")
        finally:
            App.closeDocument(doc.Name)
        self.assertTrue(path.exists())
        stage = subprocess.run(
            [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--restore", str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
        )
        print(stage.stdout.strip())
        if stage.returncode != 0:
            print(stage.stderr)
        self.assertEqual(stage.returncode, 0, "Сценарий повторного открытия завершился ошибкой.")
        self.assertIn("OK", stage.stdout)


def restore_stage(path: str) -> int:
    """Отдельный процесс: открывает FCStd и меняет L без повторного выбора тел."""
    doc = App.openDocument(path)
    try:
        obj = doc.getObject("Coating")
        if obj is None:
            print("Объект «Coating» не найден после открытия.")
            return 1
        proxy = type(obj.Proxy)
        print(f"Восстановлен прокси {proxy.__module__}.{proxy.__name__}")
        if proxy.__module__ != "coating.feature":
            print("Неожиданный модуль прокси.")
            return 1
        core_obj = obj.Core
        leads = list(obj.Leads)
        if core_obj is None or len(leads) != 2:
            print("Ссылки на корпус и выводы не восстановлены.")
            return 1
        volumes = [lead.Shape.Volume for lead in leads]
        before = obj.Shape.Volume
        box_before = obj.Shape.optimalBoundingBox(False)
        obj.WettingLength = 2.0
        doc.recompute()
        box_after = obj.Shape.optimalBoundingBox(False)
        after = obj.Shape.Volume
        print(
            f"L=1.5 -> 2: ZMin {box_before.ZMin:.5f} -> {box_after.ZMin:.5f}, "
            f"объём {before:.6f} -> {after:.6f}"
        )
        ok = (
            obj.Shape.isValid()
            and abs(box_before.ZMin + WETTING_LENGTH) <= ACCEPT_LENGTH
            and abs(box_after.ZMin + 2.0) <= ACCEPT_LENGTH
            and after > before
            and [lead.Shape.Volume for lead in leads] == volumes
        )
        print("OK" if ok else "Проверка не пройдена.")
        return 0 if ok else 1
    finally:
        App.closeDocument(doc.Name)


class Test12Step(GeometryCase):
    def test_12_export_and_import(self):
        from coating import export, feature
        import Import

        doc, core_obj, lead_objs = _make_document("CoatingTest12")
        path = ROOT / ".check" / "b.step"
        try:
            obj = feature.create(doc, core_obj, lead_objs)
            doc.recompute()
            feature_volume = obj.Shape.Volume
            core_volume = core_obj.Shape.Volume
            lead_volume = lead_objs[0].Shape.Volume
            overlap = sum(lead_obj.Shape.common(core_obj.Shape).Volume for lead_obj in lead_objs)
            used = export.export_step(obj, path)
            parts = export.export_parts(obj)
            print(f"[12] экспортёр {used}: частей {len(parts)}: "
                  + ", ".join(f"{label}({role})" for label, _, _, role in parts))
        finally:
            App.closeDocument(doc.Name)
        self.assertTrue(path.exists())
        clean = App.newDocument("CoatingStepImport")
        try:
            Import.insert(str(path), clean.Name)
            clean.recompute()
            leaves = [
                item for item in clean.Objects
                if item.TypeId == "Part::Feature" and not item.Shape.isNull()
            ]
            solids = []
            for item in leaves:
                solids.extend(list(item.Shape.Solids))
            volumes = sorted(round(solid.Volume, 4) for solid in solids)
            print(f"[12] типы объектов: {sorted({item.TypeId for item in clean.Objects})}")
            print(f"[12] импортировано частей: {len(leaves)}, тел: {len(solids)}, объёмы: {volumes}")
            self.assertEqual(len(solids), 3, "Ожидались корпус со смолой и два вывода без дублей.")
            total = sum(volumes)
            expected = core_volume + feature_volume + 2.0 * lead_volume - overlap
            relative = abs(total - expected) / expected
            print(f"[12] суммарный объём {total:.4f}, ожидание {expected:.4f}, "
                  f"отклонение {relative * 100:.6f}%")
            self.assertLessEqual(relative, ACCEPT_VOLUME)
            leads = [solid for solid in solids if abs(solid.Volume - lead_volume) < 1e-3]
            self.assertEqual(len(leads), 2)
            centers = []
            for solid in sorted(leads, key=lambda item: item.CenterOfMass.x):
                box = solid.optimalBoundingBox(False)
                centers.append(solid.CenterOfMass.x)
                self.assertAlmostEqual(box.ZMin, -12.0, delta=ACCEPT_LENGTH)
                self.assertAlmostEqual(box.ZMax, 1.0, delta=ACCEPT_LENGTH)
                self.assertAlmostEqual(box.XLength, 0.60, delta=ACCEPT_LENGTH)
                self.assertAlmostEqual(box.YLength, 0.60, delta=ACCEPT_LENGTH)
            print(f"[12] центры выводов по X: {centers[0]:+.4f}, {centers[1]:+.4f}")
            self.assertAlmostEqual(centers[0], -5.0, delta=ACCEPT_LENGTH)
            self.assertAlmostEqual(centers[1], 5.0, delta=ACCEPT_LENGTH)
            section = horizontal_section(leads[0], -5.0)
            print(f"[12] диаметр вывода при Z=-5: {max_diameter(section, centers[0]):.5f} мм")
            self.assertAlmostEqual(max_diameter(section, centers[0]), 0.60, delta=ACCEPT_LENGTH)
            body = max(solids, key=lambda solid: solid.Volume)
            body_box = body.optimalBoundingBox(False)
            print(f"[12] корпус со смолой: объём={body.Volume:.4f}, ZMin={body_box.ZMin:.5f}")
            self.assertAlmostEqual(body_box.ZMin, -WETTING_LENGTH, delta=ACCEPT_LENGTH)
            self.assertAlmostEqual(body_box.ZLength, 11.5, delta=ACCEPT_LENGTH)
        finally:
            App.closeDocument(clean.Name)


def load_tests(loader, tests, pattern):  # noqa: ARG001
    suite = unittest.TestSuite()
    for case in sorted(globals().values(), key=lambda item: getattr(item, "__name__", "")):
        if isinstance(case, type) and issubclass(case, unittest.TestCase) and case is not GeometryCase:
            suite.addTests(loader.loadTestsFromTestCase(case))
    return suite


def main() -> int:
    if "--restore" in sys.argv:
        index = sys.argv.index("--restore")
        return restore_stage(sys.argv[index + 1])
    work = ROOT / ".check"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    suite = load_tests(unittest.defaultTestLoader, None, None)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    executed = result.testsRun
    print(f"Выполнено тестов: {executed}")
    if executed == 0:
        print("Ноль выполненных тестов — провал.")
        return 1
    if not result.wasSuccessful():
        print("Есть ошибки — проблемный пример сохранён в .check")
        return 1
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
