# -*- coding: utf-8 -*-
"""رابط خط فرمان (منوی متنی). ورودی/خروجی تزریق می‌شود تا تست شود."""
from datetime import datetime, timedelta

from .errors import TicketSystemError
from .models import TicketClass


def seed_demo(service):
    now = service.clock()
    service.add_trip("تهران", "اراک", now + timedelta(days=40), 500_000, 20)
    service.add_trip("تهران", "اصفهان", now + timedelta(days=10), 800_000, 30)
    service.add_trip("اراک", "تهران", now + timedelta(days=2), 450_000, 10)


def run(service, input_fn=input, print_fn=print):
    menu = ("\n1) جستجوی سفر  2) رزرو  3) پرداخت  4) لغو بلیت  5) نمایش بلیت  0) خروج")
    while True:
        print_fn(menu)
        choice = input_fn("گزینه: ").strip()
        try:
            if choice == "0":
                print_fn("خداحافظ!")
                return
            elif choice == "1":
                o = input_fn("مبدأ (خالی=همه): ").strip() or None
                d = input_fn("مقصد (خالی=همه): ").strip() or None
                for t in service.search_trips(o, d):
                    print_fn("سفر %d: %s ← %s | %s | قیمت پایه %s | صندلی آزاد: %d" % (
                        t.id, t.origin, t.destination, t.departure.strftime("%Y-%m-%d"),
                        format(t.base_price, ","), len(service.free_seats(t.id))))
            elif choice == "2":
                trip_id = int(input_fn("شماره‌ی سفر: "))
                n = int(input_fn("تعداد مسافر: "))
                people = []
                for i in range(n):
                    name = input_fn("نام مسافر %d: " % (i + 1))
                    age = int(input_fn("سن مسافر %d: " % (i + 1)))
                    people.append((name, age))
                cls = TicketClass.VIP if input_fn("نوع (e=اقتصادی, v=ویژه): ").strip() == "v" else TicketClass.ECONOMY
                promo = int(input_fn("درصد کد تخفیف (0 تا 50): ") or 0)
                b = service.reserve(trip_id, people, cls, promo)
                print_fn("رزرو %d ثبت شد. مبلغ کل: %s تومان (۱۰ دقیقه مهلت پرداخت)" % (b.id, format(b.total, ",")))
            elif choice == "3":
                bid = int(input_fn("شماره‌ی رزرو: "))
                tickets = service.pay(bid, input_fn("توکن کارت (BAD = ردشدن): ").strip())
                print_fn("پرداخت موفق. شماره‌ی بلیت‌ها: " + ", ".join(str(t.id) for t in tickets))
            elif choice == "4":
                ids = [int(x) for x in input_fn("شماره‌ی بلیت‌ها (با ویرگول): ").split(",")]
                r = service.cancel(ids)
                print_fn("لغو شد. جریمه: %s | استرداد: %s تومان" % (format(r.penalty, ","), format(r.refund, ",")))
            elif choice == "5":
                print_fn(service.print_ticket(int(input_fn("شماره‌ی بلیت: "))))
            else:
                print_fn("گزینه‌ی نامعتبر.")
        except TicketSystemError as e:
            print_fn("خطا: %s" % e)
        except ValueError:
            print_fn("خطا: ورودی عددی نامعتبر است.")
