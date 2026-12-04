import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metric_semantics import counter_bytes_per_second


class CounterRateTests(unittest.TestCase):
    def test_rate_is_bytes_per_second(self):
        self.assertEqual(counter_bytes_per_second(1000, 10, 1800, 12), 400)

    def test_start_reset_and_invalid_elapsed_are_unavailable(self):
        self.assertTrue(math.isnan(counter_bytes_per_second(None, None, 500, 10)))
        self.assertTrue(math.isnan(counter_bytes_per_second(1000, 10, 100, 12)))
        self.assertTrue(math.isnan(counter_bytes_per_second(1000, 10, 1200, 10)))


if __name__ == "__main__":
    unittest.main()
