# -*- coding: utf-8 -*-
import unittest
from datetime import datetime, timedelta

from ticket_system.cli import run, seed_demo
from ticket_system.services import BookingService

NOW = datetime(2026, 11, 11, 10, 0)


class FakeClock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


class CliTests(unittest.TestCase):
    def test_full_flow(self):
        s = BookingService(clock=FakeClock())
        seed_demo(s)
        inputs = iter(["1", "", "", "2", "2", "1", "علی", "30", "e", "0", "3", "1", "OK",
                       "5", "1", "4", "1", "9", "0"])
        out = []
        run(s, input_fn=lambda _p="": next(inputs), print_fn=out.append)
        text = "\n".join(out)
        for needle in ("سفر 1:", "رزرو 1 ثبت شد", "پرداخت موفق", "بلیت شماره‌ی TK1-1", "لغو شد", "گزینه‌ی نامعتبر", "خداحافظ"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
