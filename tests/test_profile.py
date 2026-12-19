"""Независимые тесты математики профиля. FreeCAD не требуется."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from coating.profile import (  # noqa: E402
    ACCEPT_ANGLE,
    ACCEPT_LENGTH,
    ACCEPT_VOLUME,
    EPS,
    FOOTPRINT,
    OVERLAP,
    RADIUS,
    RESIDUAL_METAL,
    THICKNESS,
    WETTING,
    CoatingError,
    Profile,
    check_footprint,
    check_profile,
    check_residual_metal,
    check_spacing,
    check_thickness,
    line_distance,
    ring_volume,
)

R = 0.30
BIG_R = 1.20
L = 1.50


def bezier(poles, u):
    (x0, y0), (x1, y1), (x2, y2) = poles
    a, b, c = (1 - u) ** 2, 2 * u * (1 - u), u * u
    return a * x0 + b * x1 + c * x2, a * y0 + b * y1 + c * y2


class ProfileTests(unittest.TestCase):
    def test_named_tolerances(self):
        self.assertAlmostEqual(ACCEPT_LENGTH, 1e-3)
        self.assertAlmostEqual(ACCEPT_VOLUME, 1e-3)
        self.assertAlmostEqual(ACCEPT_ANGLE, 1.0)
        self.assertLess(EPS, ACCEPT_LENGTH)

    def test_profile_is_quadratic_bezier(self):
        p = Profile(R, BIG_R, L)
        for i in range(21):
            u = i / 20.0
            rho, z = p.point(u)
            bx, by = bezier(p.poles, u)
            self.assertAlmostEqual(rho, bx, delta=1e-12)
            self.assertAlmostEqual(z, by, delta=1e-12)

    def test_reference_point_at_half(self):
        p = Profile(R, BIG_R, L)
        self.assertAlmostEqual(p.height(0.5), 0.375, delta=1e-12)
        self.assertAlmostEqual(p.radius(0.5), 0.525, delta=1e-12)
        self.assertAlmostEqual(p.diameter_at_height(0.375), 1.05, delta=1e-12)

    def test_endpoints(self):
        p = Profile(R, BIG_R, L)
        self.assertAlmostEqual(p.radius(0.0), BIG_R, delta=1e-12)
        self.assertAlmostEqual(p.height(0.0), 0.0, delta=1e-12)
        self.assertAlmostEqual(p.radius(1.0), R, delta=1e-12)
        self.assertAlmostEqual(p.height(1.0), L, delta=1e-12)

    def test_tangents(self):
        p = Profile(R, BIG_R, L)
        drho, dz = p.tangent(0.0)
        self.assertAlmostEqual(drho, -1.0, delta=1e-12)
        self.assertAlmostEqual(dz, 0.0, delta=1e-12)
        drho, dz = p.tangent(1.0)
        self.assertAlmostEqual(drho, 0.0, delta=1e-12)
        self.assertAlmostEqual(dz, 1.0, delta=1e-12)
        self.assertAlmostEqual(p.inclination(0.0), 0.0, delta=1e-9)
        self.assertAlmostEqual(p.inclination(1.0), 90.0, delta=1e-9)

    def test_inclination_is_monotonic(self):
        p = Profile(R, BIG_R, L)
        values = [p.inclination(i / 100.0) for i in range(101)]
        for a, b in zip(values, values[1:]):
            self.assertLess(a, b)

    def test_radius_decreases_and_height_increases(self):
        p = Profile(R, BIG_R, L)
        prev_rho, prev_z = p.point(0.0)
        for i in range(1, 101):
            rho, z = p.point(i / 100.0)
            self.assertLess(rho, prev_rho)
            self.assertGreater(z, prev_z)
            prev_rho, prev_z = rho, z

    def test_ring_volume_closed_form(self):
        volume = ring_volume(R, BIG_R, L)
        self.assertAlmostEqual(volume, 0.216 * math.pi, delta=1e-12)
        self.assertAlmostEqual(Profile(R, BIG_R, L).volume, 0.216 * math.pi, delta=1e-12)

    def test_ring_volume_numeric_integral(self):
        p = Profile(R, BIG_R, L)
        steps = 200000
        total = 0.0
        for i in range(steps):
            u = (i + 0.5) / steps
            rho = p.radius(u)
            dz_du = 2.0 * p.L * u
            total += math.pi * (rho * rho - R * R) * dz_du / steps
        self.assertAlmostEqual(total, p.volume, delta=p.volume * ACCEPT_VOLUME * 0.1)

    def test_u_at_height_inverts_height(self):
        p = Profile(R, BIG_R, L)
        for z in (0.0, 0.1, 0.375, 1.0, 1.5):
            self.assertAlmostEqual(p.height(p.u_at_height(z)), z, delta=1e-12)
        with self.assertRaises(CoatingError):
            p.u_at_height(-0.01)
        with self.assertRaises(CoatingError):
            p.u_at_height(1.51)

    def test_parameter_errors(self):
        cases = [
            ((R, R, L), RADIUS),
            ((R, 0.29, L), RADIUS),
            ((0.0, BIG_R, L), RADIUS),
            ((R, BIG_R, 0.0), WETTING),
            ((R, BIG_R, -1.0), WETTING),
            ((R, float("nan"), L), "geometry"),
        ]
        for (r, big_r, length), code in cases:
            with self.subTest(r=r, R=big_r, L=length):
                with self.assertRaises(CoatingError) as ctx:
                    check_profile(r, big_r, length, "Lead")
                self.assertEqual(ctx.exception.code, code)
                self.assertEqual(ctx.exception.lead, "Lead")
                self.assertTrue(str(ctx.exception).startswith("Lead: "))

    def test_thickness_errors(self):
        check_thickness(0.3)
        for value in (0.0, -0.1, float("inf")):
            with self.assertRaises(CoatingError) as ctx:
                check_thickness(value)
            self.assertEqual(ctx.exception.code, THICKNESS)

    def test_residual_metal(self):
        check_residual_metal(1.5, 12.0)
        for free in (1.5, 1.4, 0.0):
            with self.assertRaises(CoatingError) as ctx:
                check_residual_metal(1.5, free, "Lead")
            self.assertEqual(ctx.exception.code, RESIDUAL_METAL)
            self.assertEqual(ctx.exception.lead, "Lead")

    def test_spacing(self):
        check_spacing(2.4 + 1e-6, BIG_R)
        with self.assertRaises(CoatingError) as ctx:
            check_spacing(2.0, BIG_R, "Lead2")
        self.assertEqual(ctx.exception.code, OVERLAP)
        self.assertEqual(ctx.exception.lead, "Lead2")
        self.assertIn("1", str(ctx.exception))
        self.assertAlmostEqual(ctx.exception.details["limit"], 1.0)

    def test_footprint(self):
        check_footprint(0.5, BIG_R)
        with self.assertRaises(CoatingError) as ctx:
            check_footprint(-0.4, BIG_R, "Lead")
        self.assertEqual(ctx.exception.code, FOOTPRINT)
        self.assertIn("0.4", str(ctx.exception))
        with self.assertRaises(CoatingError):
            check_footprint(0.0, BIG_R)

    def test_line_distance_parallel_and_skew(self):
        self.assertAlmostEqual(line_distance((0, 0, 0), (0, 0, 1), (10, 0, 0), (0, 0, 1)), 10.0)
        self.assertAlmostEqual(line_distance((0, 0, 0), (0, 0, 1), (0, 6, 0), (0, 0, 1)), 6.0)
        diagonal = line_distance((0, 0, 0), (1, 1, 0), (0, 0, 3), (1, -1, 0))
        self.assertAlmostEqual(diagonal, 3.0)
        with self.assertRaises(CoatingError):
            line_distance((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
