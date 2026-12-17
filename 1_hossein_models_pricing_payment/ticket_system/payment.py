# -*- coding: utf-8 -*-
"""
درگاه پرداخت. سرویس رزرو فقط با رابط PaymentGateway کار دارد،
پس می‌شود درگاه واقعی را بدون تغییر بقیه‌ی کد جایگزین کرد.
"""
from abc import ABC, abstractmethod


class PaymentGateway(ABC):
    @abstractmethod
    def charge(self, amount, card_token):
        """برداشت مبلغ؛ اگر موفق بود شماره‌ی پیگیری (str) و در غیر این‌صورت None برمی‌گرداند."""

    @abstractmethod
    def refund(self, payment_ref, amount):
        """بازگرداندن مبلغ؛ True اگر موفق بود."""


class FakeBankGateway(PaymentGateway):
    """بانک آزمایشی: کارت 'BAD' رد می‌شود، بقیه‌ی کارت‌ها موفق‌اند."""

    def __init__(self):
        self._n = 0
        self.refunds = []     # لیست (payment_ref, amount) برای بررسی در تست

    def charge(self, amount, card_token):
        if card_token == "BAD" or amount <= 0:
            return None
        self._n += 1
        return "PAY-%04d" % self._n

    def refund(self, payment_ref, amount):
        self.refunds.append((payment_ref, amount))
        return True
