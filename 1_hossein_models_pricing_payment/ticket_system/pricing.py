# -*- coding: utf-8 -*-
"""
محاسبه‌ی قیمت و جریمه‌ی لغو (همان قانون‌های ماشین‌حساب بلیت).

قیمت هر بلیت:
  1) نوع «ویژه» = ۱٫۵ برابر قیمت پایه
  2) سن زیر ۲ سال: رایگان
  3) تخفیف‌ها جمع می‌شوند: سن ۲ تا ۱۱ = ۵۰٪ ، سن ۶۵+ = ۳۰٪ ،
     خرید زودهنگام (۳۰ روز یا بیشتر) = ۱۰٪ ، گروهی (۵ بلیت یا بیشتر) = ۵٪ ، کد تخفیف
  4) سقف مجموع تخفیف = ۶۰٪
  5) ۹٪ عوارض روی مبلغ بعد از تخفیف
  6) گرد کردن به نزدیک‌ترین ۱۰۰ تومان
جریمه‌ی لغو: ۷+ روز ۱۰٪ ، ۳–۶ روز ۳۰٪ ، ۱–۲ روز ۶۰٪ ، همان روز ۱۰۰٪
  حداقل جریمه ۵۰٬۰۰۰ و حداکثر برابر مبلغ پرداختی.
"""
from fractions import Fraction
from math import floor

from .errors import InvalidInput
from .models import TicketClass


def _round_half_up(x, step=1):
    """گرد کردن دقیق (نیم به بالا) با Fraction؛ بدون خطای اعشاری."""
    return int(floor(Fraction(x) / step + Fraction(1, 2))) * step


class PriceCalculator:
    VAT_PERCENT = 9
    MAX_DISCOUNT = 60
    MIN_PENALTY = 50_000

    def ticket_price(self, base_price, age, ticket_class, days_left, group_size=1, promo=0):
        if not isinstance(age, int) or not 0 <= age <= 120:
            raise InvalidInput("سن باید عدد صحیح بین 0 و 120 باشد.")
        if not isinstance(promo, int) or not 0 <= promo <= 50:
            raise InvalidInput("درصد کد تخفیف باید عدد صحیح بین 0 و 50 باشد.")
        if not isinstance(group_size, int) or not 1 <= group_size <= 10:
            raise InvalidInput("تعداد بلیت باید بین 1 و 10 باشد.")
        if days_left < 0:
            raise InvalidInput("زمان سفر گذشته است.")
        if age < 2:
            return 0
        base = Fraction(base_price)
        if TicketClass(ticket_class) is TicketClass.VIP:
            base *= Fraction(3, 2)
        d = 0
        if age <= 11:
            d += 50
        elif age >= 65:
            d += 30
        if days_left >= 30:
            d += 10
        if group_size >= 5:
            d += 5
        d = min(d + promo, self.MAX_DISCOUNT)
        price = base * (100 - d) / 100 * (100 + self.VAT_PERCENT) / 100
        return _round_half_up(price, 100)

    @staticmethod
    def penalty_rate(days_left):
        if days_left >= 7:
            return 10
        if days_left >= 3:
            return 30
        if days_left >= 1:
            return 60
        return 100

    def cancellation(self, paid, days_left):
        """(جریمه، مبلغ استرداد) را برای مبلغ پرداخت‌شده برمی‌گرداند."""
        if days_left < 0:
            raise InvalidInput("زمان سفر گذشته است.")
        if paid <= 0:
            return 0, 0
        penalty = _round_half_up(Fraction(paid) * self.penalty_rate(days_left) / 100)
        penalty = min(max(penalty, self.MIN_PENALTY), paid)
        return penalty, paid - penalty
