# -*- coding: utf-8 -*-
"""مدل‌های داده: سفر، رزرو، بلیت و ... (فقط داده؛ بدون منطق کسب‌وکار)."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class TicketClass(str, Enum):
    ECONOMY = "eco"   # اقتصادی
    VIP = "vip"       # ویژه


class Status(str, Enum):
    HELD = "HELD"             # رزرو موقت
    PAID = "PAID"             # پرداخت‌شده
    EXPIRED = "EXPIRED"       # مهلت تمام شد
    CANCELLED = "CANCELLED"   # لغو شد


@dataclass
class Trip:
    id: int
    origin: str
    destination: str
    departure: datetime
    base_price: int
    capacity: int


@dataclass
class Reservation:
    id: int
    booking_id: int
    trip_id: int
    seat_no: int
    passenger_name: str
    age: int
    ticket_class: TicketClass
    price: int
    status: Status = Status.HELD


@dataclass
class Booking:
    id: int
    trip_id: int
    reservation_ids: List[int]
    total: int
    expires_at: datetime
    status: Status = Status.HELD
    payment_ref: Optional[str] = None


@dataclass
class Ticket:
    id: int
    code: str
    reservation_id: int
    booking_id: int
    price_paid: int
    status: str = "ACTIVE"     # ACTIVE | CANCELLED
    penalty: int = 0
    refund: int = 0


@dataclass
class CancellationResult:
    ticket_ids: List[int]
    paid: int
    penalty: int
    refund: int
