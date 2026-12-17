# -*- coding: utf-8 -*-
"""
نمایش خروجی (بلیت و رسید).

>>> این فایل «نقطه‌ی اتصال پترن» است: اگر پترن گروه دیگری برای خروجی/اعلان
>>> انتخاب شد، فقط همین‌جا (یا در سرویس) جایگزین می‌شود.
"""


class TicketPrinter:
    """چاپگر ساده‌ی متنی بلیت."""

    def render(self, ticket, reservation, trip):
        return "\n".join([
            "=" * 30,
            "بلیت شماره‌ی %s" % ticket.code,
            "مسیر: %s ← %s" % (trip.origin, trip.destination),
            "تاریخ حرکت: %s" % trip.departure.strftime("%Y-%m-%d %H:%M"),
            "مسافر: %s (سن %d)" % (reservation.passenger_name, reservation.age),
            "صندلی: %d | نوع: %s" % (reservation.seat_no, reservation.ticket_class.value),
            "مبلغ پرداختی: %s تومان" % format(ticket.price_paid, ","),
            "وضعیت: %s" % ticket.status,
            "=" * 30,
        ])
