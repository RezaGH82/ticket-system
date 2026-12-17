# -*- coding: utf-8 -*-
"""خطاهای اختصاصی سیستم؛ هر خطا یک پیام فارسی روشن دارد."""


class TicketSystemError(Exception):
    """پایه‌ی همه‌ی خطاهای سیستم."""


class InvalidInput(TicketSystemError):
    """ورودی نامعتبر (سن، تعداد، درصد تخفیف و ...)."""


class NotFound(TicketSystemError):
    """سفر، رزرو یا بلیت پیدا نشد."""


class SeatUnavailable(TicketSystemError):
    """صندلی انتخاب‌شده آزاد نیست یا ظرفیت کافی نیست."""


class HoldExpired(TicketSystemError):
    """مهلت رزرو موقت تمام شده است."""


class PaymentFailed(TicketSystemError):
    """پرداخت ناموفق بود."""


class CannotCancel(TicketSystemError):
    """امکان لغو وجود ندارد."""
