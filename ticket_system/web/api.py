# -*- coding: utf-8 -*-
"""
لایه‌ی API (بدون وابستگی به HTTP؛ ورودی و خروجی همه JSON است).

  احراز هویت: ورود با ایمیل و رمز، توکن نشست، محدودیت ۵ تلاش ناموفق (۳۰ ثانیه توقف)
  هر کاربر فقط رزروها و بلیت‌های خودش را می‌بیند و می‌تواند پرداخت یا لغو کند.
"""
import hashlib
import hmac
import secrets
import time

from ..errors import InvalidInput, NotFound, TicketSystemError
from ..models import TicketClass


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class AuthService:
    MAX_FAILS, BLOCK_SECONDS = 5, 30

    def __init__(self, clock=time.time):
        self.clock = clock
        self._users, self._sessions, self._fails, self._blocked = {}, {}, {}, {}

    @staticmethod
    def _hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)

    def add_user(self, email, password):
        salt = secrets.token_bytes(16)
        self._users[email.strip().lower()] = (salt, self._hash(password, salt))

    def login(self, email, password):
        email = str(email).strip().lower()
        now = self.clock()
        if self._blocked.get(email, 0) > now:
            wait = int(self._blocked[email] - now) + 1
            raise ApiError(429, "تلاش زیاد؛ %d ثانیه صبر کن." % wait)
        rec = self._users.get(email)
        ok = rec is not None and hmac.compare_digest(rec[1], self._hash(str(password), rec[0]))
        if not ok:
            self._fails[email] = self._fails.get(email, 0) + 1
            if self._fails[email] >= self.MAX_FAILS:
                self._fails[email] = 0
                self._blocked[email] = now + self.BLOCK_SECONDS
                raise ApiError(429, "۵ تلاش ناموفق؛ ورود برای ۳۰ ثانیه متوقف شد.")
            raise ApiError(401, "ایمیل یا رمز عبور اشتباه است.")
        self._fails[email] = 0
        token = secrets.token_urlsafe(24)
        self._sessions[token] = email
        return token

    def user_for(self, token):
        return self._sessions.get(token)

    def logout(self, token):
        self._sessions.pop(token, None)


def _int(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInput("%s باید عدد صحیح باشد." % name)
    return value


class TicketApi:
    def __init__(self, service, auth):
        self.service, self.auth = service, auth
        self._owned = {}          # ایمیل کاربر -> لیست شماره‌ی رزروهایش

    # ---------- ورودی اصلی ----------
    def handle(self, method, path, query=None, body=None, token=None):
        """خروجی: (کد وضعیت، دیکشنری JSON)"""
        query, body = query or {}, body or {}
        try:
            if (method, path) == ("POST", "/api/login"):
                tok = self.auth.login(body.get("email", ""), body.get("password", ""))
                return 200, {"token": tok}
            user = self.auth.user_for(token)
            if user is None:
                raise ApiError(401, "ابتدا وارد شو.")
            routes = {
                ("POST", "/api/logout"): lambda: self._logout(token),
                ("GET", "/api/trips"): lambda: self._trips(query),
                ("POST", "/api/reserve"): lambda: self._reserve(user, body),
                ("POST", "/api/pay"): lambda: self._pay(user, body),
                ("GET", "/api/bookings"): lambda: self._bookings(user),
                ("POST", "/api/cancel"): lambda: self._cancel(user, body),
                ("GET", "/api/ticket"): lambda: self._ticket(user, query),
            }
            if (method, path) not in routes:
                raise ApiError(404, "آدرس پیدا نشد.")
            return 200, routes[(method, path)]()
        except ApiError as e:
            return e.status, {"error": e.message}
        except NotFound as e:
            return 404, {"error": str(e)}
        except TicketSystemError as e:
            return 400, {"error": str(e)}

    # ---------- عملیات ----------
    def _logout(self, token):
        self.auth.logout(token)
        return {"ok": True}

    def _trips(self, q):
        trips = self.service.search_trips(q.get("origin") or None, q.get("destination") or None)
        return {"trips": [{"id": t.id, "origin": t.origin, "destination": t.destination,
                           "date": t.departure.strftime("%Y-%m-%d"), "base_price": t.base_price,
                           "free_seats": len(self.service.free_seats(t.id))} for t in trips]}

    def _reserve(self, user, b):
        trip_id = _int(b.get("trip_id"), "شماره‌ی سفر")
        raw = b.get("passengers")
        if not isinstance(raw, list) or not raw:
            raise InvalidInput("حداقل یک مسافر لازم است.")
        people = []
        for p in raw:
            if not isinstance(p, dict):
                raise InvalidInput("اطلاعات مسافر نامعتبر است.")
            people.append((str(p.get("name", "")), _int(p.get("age"), "سن")))
        try:
            cls = TicketClass(b.get("ticket_class", "eco"))
        except ValueError:
            raise InvalidInput("نوع بلیت نامعتبر است.")
        booking = self.service.reserve(trip_id, people, cls, _int(b.get("promo", 0), "کد تخفیف"))
        self._owned.setdefault(user, []).append(booking.id)
        return {"booking": self._booking_dict(booking)}

    def _own(self, user, booking_id):
        if booking_id not in self._owned.get(user, []):
            raise NotFound("رزرو %s پیدا نشد." % booking_id)
        return self.service.store.bookings[booking_id]

    def _pay(self, user, b):
        booking = self._own(user, _int(b.get("booking_id"), "شماره‌ی رزرو"))
        tickets = self.service.pay(booking.id, str(b.get("card_token", "")))
        return {"tickets": [{"id": t.id, "code": t.code, "price": t.price_paid} for t in tickets]}

    def _bookings(self, user):
        self.service.expire_holds()
        return {"bookings": [self._booking_dict(self.service.store.bookings[i])
                             for i in reversed(self._owned.get(user, []))]}

    def _cancel(self, user, b):
        ids = b.get("ticket_ids")
        if not isinstance(ids, list):
            raise InvalidInput("فهرست بلیت‌ها نامعتبر است.")
        ids = [_int(i, "شماره‌ی بلیت") for i in ids]
        for i in ids:
            t = self.service.store.tickets.get(i)
            if t is None or t.booking_id not in self._owned.get(user, []):
                raise NotFound("بلیت %s پیدا نشد." % i)
        r = self.service.cancel(ids)
        return {"paid": r.paid, "penalty": r.penalty, "refund": r.refund}

    def _ticket(self, user, q):
        try:
            tid = int(q.get("id", ""))
        except ValueError:
            raise InvalidInput("شماره‌ی بلیت نامعتبر است.")
        t = self.service.store.tickets.get(tid)
        if t is None or t.booking_id not in self._owned.get(user, []):
            raise NotFound("بلیت %s پیدا نشد." % tid)
        return {"text": self.service.print_ticket(tid)}

    def _booking_dict(self, booking):
        s = self.service.store
        trip = s.trips[booking.trip_id]
        return {
            "id": booking.id, "status": booking.status.value, "total": booking.total,
            "expires_at": booking.expires_at.strftime("%H:%M:%S"),
            "trip": "%s ← %s (%s)" % (trip.origin, trip.destination, trip.departure.strftime("%Y-%m-%d")),
            "reservations": [{"seat": s.reservations[i].seat_no, "name": s.reservations[i].passenger_name,
                              "age": s.reservations[i].age, "price": s.reservations[i].price,
                              "status": s.reservations[i].status.value} for i in booking.reservation_ids],
            "tickets": [{"id": t.id, "code": t.code, "status": t.status, "price_paid": t.price_paid,
                         "penalty": t.penalty, "refund": t.refund}
                        for t in s.tickets.values() if t.booking_id == booking.id],
        }
