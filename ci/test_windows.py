"""Synthetic timing oracle only. No device driver, private trace or performance claim."""
import unittest

RAW = 38_400_000
MACH = 24_000_000
PLAN = (4, 2, 2, 4)


def assess(raw, first, windows):
    # first is the first completed frame in raw ticks since service start.
    if raw != RAW or first < 0 or len(windows) != 4:
        return False
    if first + 85 * raw > 135 * raw:
        return False
    for expected, (workers, hz, jobs, ok, failed) in zip(PLAN, windows):
        if workers != expected or hz != raw or ok < 3 or failed or jobs != ok:
            return False
    return True


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.rows = [(n, RAW, 5, 5, 0) for n in PLAN]

    def test_complete(self):
        self.assertTrue(assess(RAW, 49 * RAW, self.rows))

    def test_late(self):
        self.assertFalse(assess(RAW, 51 * RAW, self.rows))

    def test_wrong_counter(self):
        self.assertFalse(assess(MACH, 0, [(n, MACH, 5, 5, 0) for n in PLAN]))

    def test_bad_window(self):
        for i, n in enumerate(PLAN):
            for bad in [(n, RAW, 0, 0, 0), (n, RAW, 2, 2, 0), (n, RAW, 5, 4, 1),
                        (n, MACH, 5, 5, 0), (6-n, RAW, 5, 5, 0), (n, RAW, 6, 5, 0)]:
                with self.subTest(slot=i, bad=bad):
                    items = self.rows.copy()
                    items[i] = bad
                    self.assertFalse(assess(RAW, 0, items))

    def test_truncated(self):
        self.assertFalse(assess(RAW, 0, self.rows[:2]))

    def test_budget(self):
        for fps, ticks in [(60, 640000), (30, 1280000)]:
            self.assertEqual(ticks * fps, RAW)
            self.assertGreater((ticks + 1) * fps, RAW)


if __name__ == "__main__":
    unittest.main()
