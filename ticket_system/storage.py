# -*- coding: utf-8 -*-
"""ذخیره‌سازی در حافظه (جایگزین پایگاه داده). همه‌ی داده‌ها اینجا نگه‌داری می‌شود."""
import itertools


class Store:
    def __init__(self):
        self.trips, self.reservations, self.bookings, self.tickets = {}, {}, {}, {}
        self._ids = {k: itertools.count(1) for k in ("trip", "res", "booking", "ticket")}

    def next_id(self, kind):
        return next(self._ids[kind])
