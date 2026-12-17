# روش کار با Git در این پروژه

## روش اصلی: فقط با مرورگر
1. در صفحه‌ی Repository: `Add file` ← `Upload files`.
2. پوشه‌ها و فایل‌های بسته‌ی خودتان را بکشید و رها کنید.
3. پایین صفحه گزینه‌ی **Create a new branch for this commit and start a pull request** را انتخاب کنید و اسم شاخه را بنویسید.
4. `Propose changes` ← `Create pull request`.
5. در صفحه‌ی Pull Request دکمه‌ی **Merge pull request** و بعد **Confirm merge** را بزنید.

## روش با Git نصب‌شده (اختیاری)
آدرس Repository را از دکمه‌ی سبز `Code` کپی کنید:
```
git clone آدرس-کپی‌شده
cd ticket-system
git checkout -b feature/pricing-payment
# ... فایل‌ها را اضافه یا ویرایش کنید ...
python -m unittest discover -s tests -t .
git add .
git commit -m "قیمت‌گذاری: افزودن متد explain"
git push -u origin feature/pricing-payment
```
سپس در GitHub دکمه‌ی **Compare & pull request** را بزنید.

## قالب پیام Commit
`بخش: کار انجام‌شده` ، مثلاً:
- `وب: افزودن مسیر ثبت‌نام کاربر`
- `هسته: آزادسازی صندلی بعد از انقضای رزرو`
- `مستندات: نوشتن راهنمای اجرا`

## اگر فایل CI (`.github/workflows/tests.yml`) آپلود نشد
پوشه‌های نقطه‌دار گاهی در کشیدن و رها کردن دیده نمی‌شوند. در GitHub روی `Add file` ← `Create new file` بزنید، در کادر اسم بنویسید
`.github/workflows/tests.yml` و محتوای زیر را بچسبانید:
```yaml
name: tests
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Run unit tests
        run: python -m unittest discover -s tests -t . -v
```
