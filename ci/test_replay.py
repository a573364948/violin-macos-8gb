"""Portable synthetic observations. Never signal a fence or alter a driver result."""
import itertools
import unittest
from test_windows import RAW, PLAN, assess


def budget(samples):
    # None means a failed task. Empty windows have no measured rate.
    good = [t for t in samples if t is not None]
    if any(type(t) is not int or not 0 <= t <= 5 * RAW for t in good):
        raise ValueError("invalid duration")
    misses = tuple(sum(t * fps > RAW for t in good) for fps in (60, 30))
    return len(good), len(samples) - len(good), misses if good else None


def observe(same_id, reason, fatal, readable, poll_us, reply_us, poll, reply):
    # Synthetic target 9, start 100 us, budget 2000 us.
    if not same_id or reason == 0:
        return "unknown"
    if fatal:
        return "fatal"
    if reason == 2:
        return "stopping"
    if reason != 1 or not readable or not 2100 <= poll_us <= reply_us:
        return "unknown"
    if poll >= 9 or reply < poll:
        return "unknown"
    return "reached_at_reply" if reply >= 9 else "below_at_reply"


def cases():
    return itertools.product(range(2), range(3), range(2), range(2),
                             (2099, 2100, 2101), (2099, 2100, 2102),
                             (7, 8, 9), (7, 8, 9, 10))


class Replay(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(budget([640000, 640001, 1280000, 1280001, None]),
                         (4, 1, (3, 1)))
        for invalid in (-1, RAW * 5 + 1, True):
            with self.assertRaises(ValueError):
                budget([invalid])

    def test_idle(self):
        self.assertEqual(budget([]), (0, 0, None))
        self.assertEqual(budget([None]), (0, 1, None))

    def test_coverage(self):
        # All 16 active/idle masks, including startup-only activity.
        for mask in range(16):
            rows = []
            for i, workers in enumerate(PLAN):
                n = 4 if mask & (1 << i) else 0
                rows.append((workers, RAW, n, n, 0))
            self.assertEqual(assess(RAW, 50 * RAW, rows), mask == 15)

    def test_fence(self):
        self.assertEqual(observe(1, 1, 0, 1, 2100, 2100, 8, 9), "reached_at_reply")
        self.assertEqual(observe(1, 1, 0, 1, 2100, 2100, 8, 8), "below_at_reply")
        self.assertEqual(observe(1, 1, 1, 1, 2100, 2100, 8, 9), "fatal")
        self.assertEqual(observe(1, 2, 0, 0, 0, 2100, 8, 9), "stopping")

    def test_matrix(self):
        for row in cases():
            same, reason, fatal, valid, a, b, x, y = row
            expected = "unknown"
            if same and reason:
                if fatal:
                    expected = "fatal"
                elif reason == 2:
                    expected = "stopping"
                elif valid and a >= 2100 and b >= a and x < 9 and y >= x:
                    expected = "below_at_reply" if y < 9 else "reached_at_reply"
            self.assertEqual(observe(*row), expected, row)


if __name__ == "__main__":
    unittest.main()
