# -*- coding: utf-8 -*-
"""
سرویس اصلی: رزرو موقت، پرداخت، صدور بلیت و لغو.

جریان کار:
  reserve  ->  (رزرو موقت صندلی تا ۱۰ دقیقه)
  pay      ->  موفق: صدور بلیت | ناموفق: آزادسازی صندلی | مهلت تمام: خطا
  cancel   ->  محاسبه‌ی جریمه، بازگشت وجه، آزادسازی صندلی
"""
from datetime import datetime, timedelta

from .errors import (CannotCancel, HoldExpired, InvalidInput, NotFound,
                     PaymentFailed, SeatUnavailable)
from .models import (Booking, CancellationResult, Reservation, Status, Ticket,
                     TicketClass, Trip)
from .output import TicketPrinter
from .payment import FakeBankGateway
from .pricing import PriceCalculator
from .storage import Store


class BookingService:
    def __init__(self, store=None, gateway=None, calculator=None, printer=None,
                 clock=datetime.now, hold_minutes=10):
        # همه‌ی وابستگی‌ها از بیرون تزریق می‌شوند تا تست و جایگزینی آسان باشد
        self.store = store or Store()
        self.gateway = gateway or FakeBankGateway()
        self.calculator = calculator or PriceCalculator()
        self.printer = printer or TicketPrinter()
        self.clock = clock
        self.hold = timedelta(minutes=hold_minutes)

    # ---------- سفرها ----------
    def add_trip(self, origin, destination, departure, base_price, capacity):
        if base_price < 10_000 or base_price > 100_000_000:
            raise InvalidInput("قیمت پایه باید بین 10,000 و 100,000,000 باشد.")
        if capacity < 1:
            raise InvalidInput("ظرفیت باید حداقل ۱ باشد.")
        trip = Trip(self.store.next_id("trip"), origin, destination, departure, base_price, capacity)
        self.store.trips[trip.id] = trip
        return trip

    def search_trips(self, origin=None, destination=None, on_date=None):
        now = self.clock()
        out = []
        for t in self.store.trips.values():
            if t.departure <= now:
                continue
            if origin and t.origin != origin:
                continue
            if destination and t.destination != destination:
                continue
            if on_date and t.departure.date() != on_date:
                continue
            out.append(t)
        return sorted(out, key=lambda t: t.departure)

    def free_seats(self, trip_id):
        trip = self._trip(trip_id)
        self._expire_holds()
        taken = {r.seat_no for r in self.store.reservations.values()
                 if r.trip_id == trip_id and r.status in (Status.HELD, Status.PAID)}
        return [s for s in range(1, trip.capacity + 1) if s not in taken]

    # ---------- رزرو ----------
    def reserve(self, trip_id, passengers, ticket_class=TicketClass.ECONOMY, promo=0, seats=None):
        """passengers: لیست (نام، سن). خروجی: Booking با وضعیت HELD."""
        trip = self._trip(trip_id)
        if not passengers or len(passengers) > 10:
            raise InvalidInput("تعداد مسافران باید بین 1 و 10 باشد.")
        if trip.departure <= self.clock():
            raise InvalidInput("زمان حرکت این سفر گذشته است.")
        free = self.free_seats(trip_id)
        if seats is None:
            if len(free) < len(passengers):
                raise SeatUnavailable("ظرفیت کافی نیست.")
            seats = free[:len(passengers)]
        else:
            if len(seats) != len(passengers) or len(set(seats)) != len(seats):
                raise InvalidInput("تعداد صندلی‌ها باید با تعداد مسافران برابر و بدون تکرار باشد.")
            for s in seats:
                if s not in free:
                    raise SeatUnavailable("صندلی %s آزاد نیست." % s)
        days_left = self._days_left(trip)
        ticket_class = TicketClass(ticket_class)
        booking_id = self.store.next_id("booking")
        res_list, total = [], 0
        for (name, age), seat in zip(passengers, seats):
            if not str(name).strip():
                raise InvalidInput("نام مسافر نباید خالی باشد.")
            price = self.calculator.ticket_price(trip.base_price, age, ticket_class,
                                                 days_left, len(passengers), promo)
            res_list.append(Reservation(self.store.next_id("res"), booking_id, trip_id, seat,
                                        str(name).strip(), age, ticket_class, price))
            total += price
        for r in res_list:
            self.store.reservations[r.id] = r
        booking = Booking(booking_id, trip_id, [r.id for r in res_list], total, self.clock() + self.hold)
        self.store.bookings[booking_id] = booking
        return booking

    # ---------- پرداخت ----------
    def pay(self, booking_id, card_token):
        self._expire_holds()
        booking = self._booking(booking_id)
        if booking.status is Status.EXPIRED:
            raise HoldExpired("مهلت رزرو موقت تمام شده است.")
        if booking.status is not Status.HELD:
            raise InvalidInput("این رزرو قابل پرداخت نیست (وضعیت: %s)." % booking.status.value)
        if booking.total > 0:
            ref = self.gateway.charge(booking.total, card_token)
            if ref is None:
                self._release(booking, Status.CANCELLED)     # پرداخت ناموفق: صندلی آزاد می‌شود
                raise PaymentFailed("پرداخت ناموفق بود؛ صندلی‌ها آزاد شدند.")
        else:
            ref = "FREE"
        booking.payment_ref, booking.status = ref, Status.PAID
        tickets = []
        for rid in booking.reservation_ids:
            r = self.store.reservations[rid]
            r.status = Status.PAID
            t = Ticket(self.store.next_id("ticket"), "TK%d-%d" % (booking.id, r.seat_no),
                       r.id, booking.id, r.price)
            self.store.tickets[t.id] = t
            tickets.append(t)
        return tickets

    # ---------- لغو ----------
    def cancel(self, ticket_ids):
        if not ticket_ids or len(set(ticket_ids)) != len(ticket_ids):
            raise InvalidInput("لیست بلیت‌ها خالی یا دارای تکرار است.")
        tickets = [self._ticket(i) for i in ticket_ids]
        if any(t.status != "ACTIVE" for t in tickets):
            raise CannotCancel("یکی از بلیت‌ها قبلاً لغو شده است.")
        if len({t.booking_id for t in tickets}) != 1:
            raise CannotCancel("بلیت‌های یک لغو باید از یک خرید باشند.")
        booking = self.store.bookings[tickets[0].booking_id]
        trip = self._trip(booking.trip_id)
        if trip.departure <= self.clock():
            raise CannotCancel("زمان حرکت گذشته و لغو ممکن نیست.")
        paid = sum(t.price_paid for t in tickets)
        penalty, refund = self.calculator.cancellation(paid, self._days_left(trip))
        self._split(tickets, paid, penalty, refund)
        if refund > 0 and booking.payment_ref != "FREE":
            self.gateway.refund(booking.payment_ref, refund)
        for t in tickets:
            t.status = "CANCELLED"
            self.store.reservations[t.reservation_id].status = Status.CANCELLED   # صندلی آزاد
        if all(t.status == "CANCELLED" for t in self.store.tickets.values() if t.booking_id == booking.id):
            booking.status = Status.CANCELLED
        return CancellationResult(list(ticket_ids), paid, penalty, refund)

    # ---------- نمایش ----------
    def tickets_of(self, booking_id):
        return [t for t in self.store.tickets.values() if t.booking_id == booking_id]

    def expire_holds(self):
        """رزروهای موقتِ منقضی‌شده را آزاد می‌کند (برای نمایش وضعیت به‌روز)."""
        self._expire_holds()

    def print_ticket(self, ticket_id):
        t = self._ticket(ticket_id)
        r = self.store.reservations[t.reservation_id]
        return self.printer.render(t, r, self._trip(r.trip_id))

    # ---------- کمکی‌های داخلی ----------
    def _days_left(self, trip):
        return (trip.departure.date() - self.clock().date()).days

    def _trip(self, trip_id):
        if trip_id not in self.store.trips:
            raise NotFound("سفر %s پیدا نشد." % trip_id)
        return self.store.trips[trip_id]

    def _booking(self, booking_id):
        if booking_id not in self.store.bookings:
            raise NotFound("رزرو %s پیدا نشد." % booking_id)
        return self.store.bookings[booking_id]

    def _ticket(self, ticket_id):
        if ticket_id not in self.store.tickets:
            raise NotFound("بلیت %s پیدا نشد." % ticket_id)
        return self.store.tickets[ticket_id]

    def _release(self, booking, status):
        booking.status = status
        for rid in booking.reservation_ids:
            self.store.reservations[rid].status = status

    def _expire_holds(self):
        now = self.clock()
        for b in self.store.bookings.values():
            if b.status is Status.HELD and b.expires_at <= now:
                self._release(b, Status.EXPIRED)

    @staticmethod
    def _split(tickets, paid, penalty, refund):
        """
        جریمه را بین بلیت‌ها متناسب با قیمت تقسیم می‌کند و استرداد هر بلیت = قیمت آن - جریمه‌ی آن.
        قاعده‌ها: برای هر بلیت جریمه + استرداد = قیمت بلیت، و مجموع جریمه‌ها = جریمه‌ی کل.
        """
        if paid == 0:                      # همه‌ی بلیت‌ها رایگان بوده‌اند؛ جریمه و استرداد صفر است
            for t in tickets:
                t.penalty = t.refund = 0
            return
        left = penalty
        for t in tickets:                  # سهم متناسب (گرد‌شده به پایین) و حداکثر برابر قیمت بلیت
            t.penalty = min(t.price_paid, left, penalty * t.price_paid // paid)
            left -= t.penalty
        for t in tickets:                  # باقیمانده‌ی ناشی از گرد کردن را به بلیت‌های دارای ظرفیت می‌دهیم
            take = min(left, t.price_paid - t.penalty)
            t.penalty += take
            left -= take
        for t in tickets:
            t.refund = t.price_paid - t.penalty
