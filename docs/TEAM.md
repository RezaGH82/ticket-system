# تیم پروژه

**موضوع پروژه:** سیستم رزرو، خرید و لغو بلیت



| عضو | نام و نام خانوادگی | نقش | فایل‌های مسئول | شاخه (Branch) |
|---|---|---|---|---|
| ۱ | حسین حاجی‌اسحاق | مدل‌ها، قیمت‌گذاری و پرداخت | `ticket_system/__init__.py` ، `models.py` ، `errors.py` ، `pricing.py` ، `payment.py` ، `tests/test_pricing.py` | `feature/pricing-payment` |
| ۲ | محمد زبانگیر | هسته‌ی رزرو و لغو و رابط متنی | `ticket_system/storage.py` ، `services.py` ، `output.py` ، `cli.py` ، `__main__.py` ، `tests/test_service.py` ، `tests/test_cli.py` | `feature/core-service` |
| ۳ | امین قربانی | رابط وب و ورود | `ticket_system/web/` (api، server، static) ، `tests/test_api.py` | `feature/web-ui` |
| ۴ | رضا قاسمی (سرپرست تیم) | مستندات، آزمون آماری و کیفیت | `README.md` ، `CLEANROOM.md` ، `docs/` ، `tests/test_usage_statistical.py` ، `.github/workflows/tests.yml` | `feature/docs-quality` |

## قاعده‌های کار تیمی
- هر عضو فقط روی فایل‌های خودش کار می‌کند؛ تغییر فایل دیگران با Issue یا Pull Request هماهنگ می‌شود.
- هیچ‌کس مستقیم روی شاخه‌ی `main` کار نمی‌کند؛ همه‌چیز با Pull Request وارد می‌شود.
- ترتیب ادغام: عضو ۱، بعد ۲، بعد ۳، در آخر ۴ (چون هر بخش به بخش قبلی وابسته است).
