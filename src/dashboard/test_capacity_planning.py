"""Regression checks for modeled capacity and advisory boundary behavior."""
import unittest

from capacity_planning import BUFFER, build, percentile, risk_level


class CapacityPlanningTests(unittest.TestCase):
    def test_risk_boundaries(self):
        self.assertEqual(risk_level(0.79999), "normal")
        self.assertEqual(risk_level(0.80), "warning")
        self.assertEqual(risk_level(0.84999), "warning")
        self.assertEqual(risk_level(0.85), "critical")
        self.assertEqual(risk_level(1.1), "critical")

    def test_percentile_interpolates(self):
        self.assertEqual(percentile([30, 0, 20, 10], 0.5), 15)

    def test_fixed_ceiling_and_training_calibration(self):
        planning = build()
        self.assertEqual(planning["calibration"]["rows"], 6040)
        self.assertEqual(len(planning["decisions"]), 1295)
        bottleneck = planning["governingResource"]
        self.assertAlmostEqual(
            planning["requestCeiling"] * planning["coefficients"][bottleneck] * (1 + BUFFER),
            planning["capacities"][bottleneck],
        )
        for decision in planning["decisions"].values():
            peak = max(decision["pressure"].values())
            self.assertEqual(decision["level"], risk_level(peak))
            for resource, pressure in decision["pressure"].items():
                self.assertAlmostEqual(
                    pressure, decision["projected"][resource] / planning["capacities"][resource]
                )


if __name__ == "__main__":
    unittest.main()
