# -*- coding: utf-8 -*-
import unittest
from datetime import datetime, timedelta

from ticket_system.cli import run, seed_demo
from ticket_system.errors import (CannotCancel, HoldExpired, InvalidInput, NotFound,
                                  PaymentFailed, SeatUnavailable)
from ticket_system.models import Status, TicketClass
from ticket_system.pricing import PriceCalculator
from ticket_system.services import BookingService

NOW = datetime(2026, 11, 11, 10, 0)


class FakeClock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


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


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.s = BookingService(clock=self.clock)
        self.trip = self.s.add_trip("تهران", "اراک", NOW + timedelta(days=10), 500_000, 3)

    def test_reserve_pay_issue_tickets(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        self.assertEqual((b.total, b.status), (545_000, Status.HELD))
        tickets = self.s.pay(b.id, "OK")
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0].price_paid, 545_000)
        self.assertIn("علی", self.s.print_ticket(tickets[0].id))

    def test_same_seat_cannot_be_double_booked(self):
        self.s.reserve(self.trip.id, [("الف", 30)], seats=[1])
        with self.assertRaises(SeatUnavailable):
            self.s.reserve(self.trip.id, [("ب", 30)], seats=[1])

    def test_capacity(self):
        with self.assertRaises(SeatUnavailable):
            self.s.reserve(self.trip.id, [("a", 20)] * 4)

    def test_hold_expires_and_frees_seat(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)], seats=[2])
        self.clock.advance(minutes=10)
        self.assertIn(2, self.s.free_seats(self.trip.id))
        with self.assertRaises(HoldExpired):
            self.s.pay(b.id, "OK")

    def test_not_expired_just_before_deadline(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        self.clock.advance(minutes=9, seconds=59)
        self.assertEqual(len(self.s.pay(b.id, "OK")), 1)

    def test_failed_payment_releases_seats(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)], seats=[1])
        with self.assertRaises(PaymentFailed):
            self.s.pay(b.id, "BAD")
        self.assertIn(1, self.s.free_seats(self.trip.id))
        with self.assertRaises(InvalidInput):
            self.s.pay(b.id, "OK")        # رزرو لغوشده قابل پرداخت نیست

    def test_cannot_pay_twice(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        self.s.pay(b.id, "OK")
        with self.assertRaises(InvalidInput):
            self.s.pay(b.id, "OK")

    def test_cancel_refund_and_gateway(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        (t,) = self.s.pay(b.id, "OK")
        r = self.s.cancel([t.id])
        self.assertEqual((r.paid, r.penalty, r.refund), (545_000, 54_500, 490_500))
        self.assertEqual(self.s.gateway.refunds, [("PAY-0001", 490_500)])
        self.assertEqual(len(self.s.free_seats(self.trip.id)), 3)
        with self.assertRaises(CannotCancel):
            self.s.cancel([t.id])         # لغو مجدد

    def test_cancel_near_departure_rate(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        (t,) = self.s.pay(b.id, "OK")
        self.clock.advance(days=8)        # ۲ روز مانده
        r = self.s.cancel([t.id])
        self.assertEqual((r.penalty, r.refund), (327_000, 218_000))

    def test_cancel_after_departure_rejected(self):
        b = self.s.reserve(self.trip.id, [("علی", 30)])
        (t,) = self.s.pay(b.id, "OK")
        self.clock.advance(days=11)
        with self.assertRaises(CannotCancel):
            self.s.cancel([t.id])

    def test_partial_cancel_split_adds_up(self):
        b = self.s.reserve(self.trip.id, [("الف", 30), ("ب", 30)])
        t1, t2 = self.s.pay(b.id, "OK")
        r = self.s.cancel([t1.id])
        self.assertEqual(r.paid, 545_000)
        self.assertEqual(r.penalty + r.refund, 545_000)
        self.assertEqual(self.s.store.bookings[b.id].status, Status.PAID)
        self.s.cancel([t2.id])
        self.assertEqual(self.s.store.bookings[b.id].status, Status.CANCELLED)

    def test_infant_is_free(self):
        b = self.s.reserve(self.trip.id, [("نوزاد", 1)])
        self.assertEqual(b.total, 0)
        (t,) = self.s.pay(b.id, "ANY")
        self.assertEqual(t.price_paid, 0)
        r = self.s.cancel([t.id])
        self.assertEqual((r.penalty, r.refund), (0, 0))
        self.assertEqual(self.s.gateway.refunds, [])

    def test_cancel_several_free_tickets_regression(self):
        """اشکالی که آزمون آماری پیدا کرد: لغو چند بلیت رایگان خطای تقسیم بر صفر می‌داد."""
        b = self.s.reserve(self.trip.id, [("نوزاد الف", 0), ("نوزاد ب", 1)])
        tickets = self.s.pay(b.id, "ANY")
        r = self.s.cancel([t.id for t in tickets])
        self.assertEqual((r.paid, r.penalty, r.refund), (0, 0, 0))
        self.assertEqual(self.s.gateway.refunds, [])
        self.assertEqual(len(self.s.free_seats(self.trip.id)), 3)

    def test_split_is_consistent_per_ticket(self):
        """اشکالی که آزمون آماری پیدا کرد: جریمه + استرداد هر بلیت با قیمت همان بلیت نمی‌خواند."""
        from types import SimpleNamespace as NS
        tickets = [NS(price_paid=p, penalty=0, refund=0) for p in (100, 200, 300)]
        BookingService._split(tickets, 600, 50, 550)
        for t in tickets:
            self.assertEqual(t.penalty + t.refund, t.price_paid)
            self.assertTrue(0 <= t.penalty <= t.price_paid)
        self.assertEqual(sum(t.penalty for t in tickets), 50)
        self.assertEqual(sum(t.refund for t in tickets), 550)

    def test_cancel_mixed_free_and_paid_tickets(self):
        b = self.s.reserve(self.trip.id, [("بزرگسال", 30), ("نوزاد", 1)])
        t_adult, t_baby = self.s.pay(b.id, "OK")
        r = self.s.cancel([t_adult.id, t_baby.id])
        self.assertEqual((r.paid, r.penalty, r.refund), (545_000, 54_500, 490_500))
        self.assertEqual(t_adult.penalty + t_adult.refund, 545_000)
        self.assertEqual((t_baby.penalty, t_baby.refund), (0, 0))

    def test_group_discount_applies_to_each_passenger(self):
        s = BookingService(clock=self.clock)
        trip = s.add_trip("الف", "ب", NOW + timedelta(days=10), 500_000, 10)
        b = s.reserve(trip.id, [("p%d" % i, 30) for i in range(5)])
        self.assertEqual(b.total, 5 * 517_800)

    def test_invalid_requests(self):
        with self.assertRaises(InvalidInput):
            self.s.reserve(self.trip.id, [])
        with self.assertRaises(InvalidInput):
            self.s.reserve(self.trip.id, [("  ", 30)])
        with self.assertRaises(InvalidInput):
            self.s.reserve(self.trip.id, [("a", 30)], seats=[1, 1])
        with self.assertRaises(NotFound):
            self.s.reserve(999, [("a", 30)])
        with self.assertRaises(NotFound):
            self.s.cancel([42])
        with self.assertRaises(InvalidInput):
            self.s.cancel([])

    def test_search_hides_past_and_filters(self):
        self.s.add_trip("تهران", "قم", NOW - timedelta(days=1), 100_000, 5)
        self.s.add_trip("تهران", "شیراز", NOW + timedelta(days=3), 900_000, 5)
        names = [t.destination for t in self.s.search_trips(origin="تهران")]
        self.assertEqual(names, ["شیراز", "اراک"])
        self.assertEqual([t.destination for t in self.s.search_trips(destination="اراک")], ["اراک"])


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
