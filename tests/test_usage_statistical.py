# -*- coding: utf-8 -*-
"""
آزمون آماری بر اساس الگوی استفاده (Statistical Usage Testing) - روش اتاق تمیز

ایده‌ی روش:
  1) «الگوی استفاده» تعریف می‌شود: کاربر واقعی بیشتر جست‌وجو و رزرو می‌کند و کمتر لغو می‌کند.
  2) هزاران عملیات تصادفی (با همان وزن‌ها) روی سرویس اجرا می‌شود.
  3) بعد از هر عملیات، چند «قاعده‌ی همیشه‌درست» (Invariant) بررسی می‌شود.
  4) از شمار شکست‌ها، «نرخ شکست» و «قابلیت اطمینان» برآورد و گواهی می‌شود.

قیمت و جریمه با یک «پیاده‌سازی مستقل» (فقط با اعداد صحیح) دوباره حساب و با خروجی سرویس مقایسه می‌شود.
اجرای نمونه با نمایش گزارش:   python -m unittest tests.test_usage_statistical -v
"""
import random
import unittest
from datetime import datetime, timedelta

from ticket_system.errors import TicketSystemError
from ticket_system.models import Status
from ticket_system.services import BookingService

START = datetime(2026, 11, 11, 10, 0)

# --- الگوی استفاده (احتمال هر عملیات، درصد) ---
USAGE_PROFILE = {"search": 35, "reserve": 25, "pay": 20, "cancel": 8, "wait": 12}
# --- هدف کیفیت: کمتر از ۱ شکست در هر ۱۰۰۰ عملیات (با اطمینان ۹۵٪) ---
TARGET_FAILURE_RATE = 1 / 1000
SEEDS = [1, 2, 3, 4, 5]
OPS_PER_SEED = 2000


# ---------------------------------------------------------------------------
# پیاده‌سازی مستقل (اوراکل): فقط عدد صحیح، بدون استفاده از کد سرویس
# ---------------------------------------------------------------------------
def oracle_price(base, age, vip, days_left, group, promo):
    if age < 2:
        return 0
    d = 0
    if age <= 11:
        d += 50
    elif age >= 65:
        d += 30
    if days_left >= 30:
        d += 10
    if group >= 5:
        d += 5
    d = min(d + promo, 60)
    n = base * (3 if vip else 2) * (100 - d) * 109      # مقدار دقیق = n / 20000
    return ((n + 50 * 20000) // (100 * 20000)) * 100     # گرد کردن نیم‌به‌بالا به ۱۰۰ تومان


def oracle_cancel(paid, days_left):
    if paid <= 0:
        return 0, 0
    rate = 10 if days_left >= 7 else 30 if days_left >= 3 else 60 if days_left >= 1 else 100
    penalty = (2 * paid * rate + 100) // 200
    penalty = min(max(penalty, 50_000), paid)
    return penalty, paid - penalty


class Clock:
    def __init__(self):
        self.t = START

    def __call__(self):
        return self.t


# ---------------------------------------------------------------------------
# قاعده‌های همیشه‌درست
# ---------------------------------------------------------------------------
def check_invariants(service):
    """فهرست قاعده‌های نقض‌شده را برمی‌گرداند (خالی = همه چیز درست)."""
    problems = []
    st = service.store
    service.expire_holds()
    for trip in st.trips.values():
        active = [r for r in st.reservations.values()
                  if r.trip_id == trip.id and r.status in (Status.HELD, Status.PAID)]
        seats = [r.seat_no for r in active]
        if len(seats) != len(set(seats)):
            problems.append("صندلی تکراری در سفر %d" % trip.id)
        if any(not 1 <= s <= trip.capacity for s in seats):
            problems.append("شماره‌ی صندلی خارج از ظرفیت در سفر %d" % trip.id)
        if len(service.free_seats(trip.id)) + len(set(seats)) != trip.capacity:
            problems.append("جمع صندلی آزاد و اشغال با ظرفیت نمی‌خواند (سفر %d)" % trip.id)
    for b in st.bookings.values():
        if b.status is Status.HELD and b.expires_at <= service.clock():
            problems.append("رزرو موقت منقضی هنوز فعال است (رزرو %d)" % b.id)
        if sum(st.reservations[i].price for i in b.reservation_ids) != b.total:
            problems.append("جمع قیمت رزروها با مبلغ کل رزرو %d نمی‌خواند" % b.id)
    refunded = 0
    for t in st.tickets.values():
        if t.status == "CANCELLED":
            if t.penalty + t.refund != t.price_paid or t.penalty < 0 or t.refund < 0:
                problems.append("جریمه و استرداد بلیت %d با مبلغ پرداختی نمی‌خواند" % t.id)
            if st.bookings[t.booking_id].payment_ref != "FREE":
                refunded += t.refund
        elif st.reservations[t.reservation_id].status is not Status.PAID:
            problems.append("بلیت فعال %d بدون رزرو پرداخت‌شده" % t.id)
    if refunded != sum(a for _, a in service.gateway.refunds):
        problems.append("جمع استردادها با درخواست‌های ارسال‌شده به بانک نمی‌خواند")
    return problems


# ---------------------------------------------------------------------------
# شبیه‌ساز کاربر
# ---------------------------------------------------------------------------
class UsageSimulator:
    def __init__(self, seed, ops):
        self.rnd = random.Random(seed)
        self.ops = ops
        self.clock = Clock()
        self.service = BookingService(clock=self.clock)
        s = self.service
        s.add_trip("تهران", "اراک", START + timedelta(days=40), 500_000, 6)
        s.add_trip("تهران", "اصفهان", START + timedelta(days=10), 800_000, 10)
        s.add_trip("اراک", "تهران", START + timedelta(days=2), 450_000, 4)
        self.failures = []
        self.counts = {k: 0 for k in ("search", "reserve", "reserve_ok", "pay", "pay_ok", "pay_bad",
                                      "cancel", "cancel_ok", "wait")}

    def fail(self, op, msg):
        self.failures.append("%s: %s" % (op, msg))

    def run(self):
        names, weights = zip(*USAGE_PROFILE.items())
        for _ in range(self.ops):
            op = self.rnd.choices(names, weights)[0]
            try:
                getattr(self, "op_" + op)()
            except TicketSystemError:
                pass                                   # خطای تجاری مورد انتظار
            except Exception as e:                     # هر خطای دیگر = شکست
                self.fail(op, "خطای پیش‌بینی‌نشده %s: %s" % (type(e).__name__, e))
            for p in check_invariants(self.service):
                self.fail(op, p)
        return self

    # --- عملیات ---
    def op_search(self):
        self.counts["search"] += 1
        o = self.rnd.choice([None, "تهران", "اراک"])
        for t in self.service.search_trips(origin=o):
            if t.departure <= self.clock():
                self.fail("search", "سفر گذشته در نتیجه‌ی جست‌وجو")

    def op_reserve(self):
        self.counts["reserve"] += 1
        trip = self.rnd.choice(list(self.service.store.trips.values()))
        n = self.rnd.choice([1, 1, 1, 2, 2, 3, 5, 6, 11])
        ages = [0, 1, 2, 11, 12, 30, 64, 65, 90, self.rnd.randint(0, 100)]
        people = [("م%d" % i, self.rnd.choice(ages)) for i in range(n)]
        vip = self.rnd.random() < 0.3
        promo = self.rnd.choice([0, 0, 10, 50, 60])
        days = (trip.departure.date() - self.clock().date()).days
        booking = self.service.reserve(trip.id, people, "vip" if vip else "eco", promo)
        self.counts["reserve_ok"] += 1
        for rid, (_, age) in zip(booking.reservation_ids, people):
            got = self.service.store.reservations[rid].price
            want = oracle_price(trip.base_price, age, vip, days, n, promo)
            if got != want:
                self.fail("reserve", "قیمت %d با اوراکل %d نمی‌خواند (سن %d، %d روز)" % (got, want, age, days))

    def op_pay(self):
        self.counts["pay"] += 1
        held = [b for b in self.service.store.bookings.values() if b.status is Status.HELD]
        pool = held if held and self.rnd.random() < 0.9 else list(self.service.store.bookings.values())
        if not pool:
            return
        b = self.rnd.choice(pool)
        token = "BAD" if self.rnd.random() < 0.15 else "OK"
        self.service.pay(b.id, token)
        self.counts["pay_ok"] += 1

    def op_cancel(self):
        self.counts["cancel"] += 1
        active = [t for t in self.service.store.tickets.values() if t.status == "ACTIVE"]
        if not active:
            return
        first = self.rnd.choice(active)
        same = [t for t in active if t.booking_id == first.booking_id]
        chosen = self.rnd.sample(same, self.rnd.randint(1, len(same)))
        paid = sum(t.price_paid for t in chosen)
        trip = self.service.store.trips[self.service.store.bookings[first.booking_id].trip_id]
        days = (trip.departure.date() - self.clock().date()).days
        r = self.service.cancel([t.id for t in chosen])
        self.counts["cancel_ok"] += 1
        want = oracle_cancel(paid, days)
        if (r.penalty, r.refund) != want:
            self.fail("cancel", "جریمه و استرداد %s با اوراکل %s نمی‌خواند" % ((r.penalty, r.refund), want))

    def op_wait(self):
        self.counts["wait"] += 1
        if self.rnd.random() < 0.05:
            self.clock.t += timedelta(days=self.rnd.randint(1, 3))
        else:
            self.clock.t += timedelta(minutes=self.rnd.randint(1, 15))


def reliability_report(results):
    total = sum(r.ops for r in results)
    failures = sum(len(r.failures) for r in results)
    rate = failures / total
    upper = 3 / total if failures == 0 else rate + 1.96 * (rate * (1 - rate) / total) ** 0.5
    lines = ["", "=== گواهی قابلیت اطمینان (آزمون آماری) ===",
             "تعداد اجراها: %d | کل عملیات: %d" % (len(results), total),
             "عملیات موفق/آزموده‌شده: رزرو %d، پرداخت %d، لغو %d" % (
                 sum(r.counts["reserve_ok"] for r in results),
                 sum(r.counts["pay_ok"] for r in results),
                 sum(r.counts["cancel_ok"] for r in results)),
             "تعداد شکست: %d" % failures,
             "نرخ شکست مشاهده‌شده: %.5f" % rate,
             "کران بالای نرخ شکست (اطمینان ۹۵٪): %.5f" % upper,
             "قابلیت اطمینان هر عملیات (حداقل): %.4f" % (1 - upper),
             "هدف کیفیت (نرخ شکست کمتر از %.3f): %s" % (TARGET_FAILURE_RATE, "برآورده شد" if upper < TARGET_FAILURE_RATE else "برآورده نشد")]
    return "\n".join(lines), failures, upper


class UsageStatisticalTests(unittest.TestCase):
    def test_reliability_under_operational_profile(self):
        results = [UsageSimulator(seed, OPS_PER_SEED).run() for seed in SEEDS]
        text, failures, upper = reliability_report(results)
        print(text)
        for r in results:
            self.assertEqual(r.failures[:3], [], "نمونه‌ی شکست‌ها")
        # شبیه‌سازی باید واقعاً همه‌ی عملیات مهم را اجرا کرده باشد (نه آزمون پوچ)
        for key, minimum in (("reserve_ok", 100), ("pay_ok", 100), ("cancel_ok", 30)):
            self.assertGreater(sum(r.counts[key] for r in results), minimum, key)
        self.assertLess(upper, TARGET_FAILURE_RATE)

    def test_same_seed_is_reproducible(self):
        a = UsageSimulator(7, 300).run()
        b = UsageSimulator(7, 300).run()
        self.assertEqual(a.counts, b.counts)

    def test_checker_detects_double_booking(self):
        """بازرس باید خطای واقعی را بگیرد (آزمونِ خودِ آزمون)."""
        sim = UsageSimulator(1, 0)
        s = sim.service
        b1 = s.reserve(1, [("الف", 30)], seats=[1])
        r1 = s.store.reservations[b1.reservation_ids[0]]
        r1.seat_no = 2
        b2 = s.reserve(1, [("ب", 30)], seats=[1])
        s.store.reservations[b2.reservation_ids[0]].seat_no = 2   # ایجاد عمدی فروش دوباره
        self.assertTrue(any("صندلی تکراری" in p for p in check_invariants(s)))

    def test_checker_detects_wrong_refund_total(self):
        sim = UsageSimulator(1, 0)
        s = sim.service
        b = s.reserve(1, [("الف", 30)])
        (t,) = s.pay(b.id, "OK")
        s.cancel([t.id])
        t.refund += 1000                                           # خراب کردن عمدی استرداد
        self.assertTrue(check_invariants(s))

    def test_oracle_matches_known_values(self):
        self.assertEqual(oracle_price(500_000, 30, False, 10, 1, 0), 545_000)
        self.assertEqual(oracle_price(500_000, 30, False, 10, 5, 0), 517_800)
        self.assertEqual(oracle_price(500_000, 70, False, 35, 5, 50), 218_000)
        self.assertEqual(oracle_cancel(545_000, 2), (327_000, 218_000))
        self.assertEqual(oracle_cancel(30_000, 10), (30_000, 0))


if __name__ == "__main__":
    unittest.main()
