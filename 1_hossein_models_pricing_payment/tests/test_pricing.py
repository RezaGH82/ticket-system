# -*- coding: utf-8 -*-
import unittest

from ticket_system.errors import InvalidInput
from ticket_system.pricing import PriceCalculator


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.c = PriceCalculator()

    def price(self, age=30, cls="eco", days=10, group=1, promo=0, base=500_000):
        return self.c.ticket_price(base, age, cls, days, group, promo)

    def test_basic(self):
        self.assertEqual(self.price(), 545_000)

    def test_vip_with_early_and_promo(self):
        self.assertEqual(self.price(cls="vip", days=40, promo=10), 654_000)

    def test_age_boundaries(self):
        self.assertEqual(self.price(age=1), 0)
        self.assertEqual(self.price(age=0), 0)
        self.assertEqual(self.price(age=2), 272_500)
        self.assertEqual(self.price(age=11), 272_500)
        self.assertEqual(self.price(age=12), 545_000)
        self.assertEqual(self.price(age=64), 545_000)
        self.assertEqual(self.price(age=65), 381_500)

    def test_early_boundary(self):
        self.assertEqual(self.price(days=29), 545_000)
        self.assertEqual(self.price(days=30), 490_500)

    def test_group_boundary_and_rounding(self):
        self.assertEqual(self.price(group=4), 545_000)
        self.assertEqual(self.price(group=5), 517_800)   # 517750 به بالا گرد می‌شود

    def test_discount_cap_60(self):
        self.assertEqual(self.price(age=70, group=5, days=35, promo=50), 218_000)

    def test_validation(self):
        for kw in ({"age": -1}, {"age": 121}, {"promo": 51}, {"promo": -1},
                   {"group": 0}, {"group": 11}, {"days": -1}):
            with self.assertRaises(InvalidInput, msg=str(kw)):
                self.price(**kw)

    def test_cancellation_rates(self):
        c = self.c
        self.assertEqual(c.cancellation(545_000, 10), (54_500, 490_500))
        self.assertEqual(c.cancellation(545_000, 7), (54_500, 490_500))
        self.assertEqual(c.cancellation(545_000, 6), (163_500, 381_500))
        self.assertEqual(c.cancellation(545_000, 3), (163_500, 381_500))
        self.assertEqual(c.cancellation(545_000, 2), (327_000, 218_000))
        self.assertEqual(c.cancellation(545_000, 1), (327_000, 218_000))
        self.assertEqual(c.cancellation(545_000, 0), (545_000, 0))

    def test_cancellation_min_and_cap(self):
        self.assertEqual(self.c.cancellation(100_000, 10), (50_000, 50_000))
        self.assertEqual(self.c.cancellation(30_000, 10), (30_000, 0))
        self.assertEqual(self.c.cancellation(0, 10), (0, 0))


if __name__ == "__main__":
    unittest.main()
