# Cafe Excel Extractor for LLM

یک سرویس FastAPI که فایل‌های خروجی اکسل/CSV سیستم مدیریت کافه را می‌گیرد و
آن‌ها را به فرمت ساخت‌یافته‌ی JSON و Markdown تمیز تبدیل می‌کند تا به‌عنوان
ورودی مدل زبانی (LLM) استفاده شوند.

دو نوع گزارش پشتیبانی می‌شود:

1. **مرور انبار** (`inventory_review`) — جدول مسطح از موجودی کالاها
   (مانده ابتدا، وارده، صادره، مانده، و مقادیر ریالی).
2. **اجزاء تشکیل‌دهنده کالا** (`recipe_bom`) — گزارش سلسله‌مراتبی
   (BOM/Recipe) که برای هر محصول، مواد اولیه/اجزای تشکیل‌دهنده را فهرست
   می‌کند.

## فرمت‌های فایل پشتیبانی‌شده

- `.xlsx` / `.xlsm` (openpyxl)
- `.xls` باینری واقعی (OLE2، با xlrd)
- `.xls`هایی که در واقع جدول HTML هستند (خروجی رایج نرم‌افزارهای حسابداری
  ایرانی — با pandas.read_html)
- `.csv` / `.txt` (با تشخیص encoding فارسی: utf-8-sig، utf-8، cp1256، utf-16)

نوع فایل بر اساس magic bytes تشخیص داده می‌شود، نه فقط پسوند.

## ویژگی‌های کلیدی

- **تشخیص خودکار نوع گزارش** از روی محتوای فایل (یا ارسال دستی `report_type`).
- **نگاشت ستون‌ها بر اساس متن هدر فارسی**، نه موقعیت ستون — بنابراین چیدمان
  RTL و ستون‌های خالی تزئینی اهمیتی ندارند.
- **نرمال‌سازی فارسی**: تبدیل ارقام فارسی/عربی به لاتین، حروف ی/ک، حذف ZWNJ،
  و فشرده‌سازی فضاهای خالی.
- **پارس اعداد مقاوم**: جداکننده‌های هزارگان (کاما) و علامت منفی انتهایی
  (سبک رایج در نرم‌افزارهای حسابداری ایرانی مثل `536,251-`).
- **حفظ کدهای با صفر ابتدایی** (مثل `0101` یا `0618`) به‌صورت رشته.
- خروجی هم به‌صورت **JSON ساخت‌یافته** و هم **Markdown** آماده برای پرامپت LLM.

## نصب

```bash
pip install -r requirements.txt
```

## اجرا

```bash
uvicorn app.main:app --reload
```

سپس به آدرس `http://localhost:8000/docs` بروید تا سوگر API (Swagger) را
ببینید.

## استفاده از CLI (بدون سرور)

برای امتحان سریع روی یک فایل، می‌توانید از CLI استفاده کنید:

```bash
python -m app.cli "C:\Users\me\Downloads\گزارش انبار 1405 اردیبهشت.xls"
python -m app.cli "file.xls" --report-type inventory_review --format json
python -m app.cli "file.xls" --out result.json
```

خروجی شامل JSON کامل (متادیتا، رکوردها، هشدارها) و یک جدول Markdown است.

## API

سرور را اجرا کنید و به `http://localhost:8000/docs` بروید تا سوگر تعاملی
(Swagger UI) با مستندات کامل را ببینید.

### `POST /extract` — `extract_report`

استخراج ساخت‌یافته‌ی کامل گزارش. خروجی JSON تمیز شامل متادیتا، رکوردها و
جدول Markdown.

| پارامتر | نوع | مکان | الزامی | توضیح |
| --- | --- | --- | --- | --- |
| `file` | file | form | بله | فایل `.xlsx` / `.xls` / `.csv` |
| `report_type` | string | form | خیر | `inventory_review` یا `recipe_bom` (در صورت حذف، خودکار تشخیص) |
| `debug` | bool | query | خیر | پیش‌فرض `false`. با `true` شیء `debug` (سطر هدر + نگاشت ستون‌ها) اضافه می‌شود |

پاسخ (`ExtractResponse`):

```json
{
  "report_type": "inventory_review",
  "meta": { "report_date": "1405/03/17", "from_date": "1405/02/01", "to_date": "1405/02/31", "page": "1" },
  "count": 100,
  "records": [
    { "code": "0101", "title": "پیاز قرمز", "unit": "گرم",
      "inward_qty": 8300, "outward_qty": 5381, "final_balance_qty": 2919,
      "inward_rial": 2490000, "outward_rial": 2322399, "final_balance_rial": 167601 }
  ],
  "markdown": "| کد | عنوان | ... |",
  "warnings": [],
  "debug": null
}
```

### `POST /extract/llm` — `extract_for_llm`

payload فشرده‌ی آماده برای قرار دادن مستقیم در پرامپت مدل زبانی.

| پارامتر | نوع | مکان | الزامی | توضیح |
| --- | --- | --- | --- | --- |
| `file` | file | form | بله | فایل گزارش |
| `report_type` | string | form | خیر | نوع گزارش (در صورت حذف، خودکار) |

پاسخ (`LLMFormatResponse`):

```json
{
  "report_type": "inventory_review",
  "summary": "نوع گزارش: گزارش مرور انبار\nتعداد رکوردها: 100\nمتادیتا: ...",
  "count": 100,
  "markdown": "| کد | عنوان | ... |",
  "records": [ { "code": "0101", "title": "پیاز قرمز", ... } ]
}
```

### `GET /` — `root`

اطلاعات سرویس و فهرست اندپوینت‌ها.

### مثال curl

```bash
# استخراج کامل
curl -X POST "http://localhost:8000/extract" \
  -F "file=@inventory.xls"

# استخراج کامل با دیباگ
curl -X POST "http://localhost:8000/extract?debug=true" \
  -F "file=@inventory.xls"

# خروجی آماده LLM با تعیین دستی نوع
curl -X POST "http://localhost:8000/extract/llm" \
  -F "file=@recipe.xls" \
  -F "report_type=recipe_bom"
```

### مدل‌های داده

**مرور انبار** — هر رکورد (فقط فیلدهای دارای مقدار):
`code`, `title`, `unit`, `initial_balance`, `inward_qty`, `outward_qty`,
`final_balance_qty`, `inward_rial`, `outward_rial`, `final_balance_rial`.

**اجزاء تشکیل‌دهنده کالا** — هر محصول:
`code`, `name`, `total_cost`, `components[]`. هر جزء:
`code`, `name`, `unit`, `standard_qty`, `product_coefficient`,
`waste_percent`, `waste_qty`, `net_qty`.

## ساختار پروژه

```
app/
  main.py              # ورودی FastAPI
  api/routes.py        # اندپوینت‌های /extract و /extract/llm
  extractors/
    base.py            # کلاس پایه و ExtractionResult
    inventory.py       # پارسر مرور انبار
    recipe.py          # پارسر اجزاء تشکیل‌دهنده کالا (BOM)
    dispatcher.py      # تشخیص نوع گزارش و انتخاب پارسر
  models/schemas.py    # مدل‌های Pydantic
  utils/
    persian.py         # نرمال‌سازی متن و پارس اعداد فارسی
    file_utils.py      # خواندن xlsx/csv به لیست سطر
tests/
  test_extractors.py   # تست نمونه با ساخت فایل‌های اکسل در حافظه
requirements.txt
```

## تست

```bash
python -m tests.test_extractors
```

این تست دو فایل اکسل نمونه (یکی مرور انبار، یکی اجزاء تشکیل‌دهنده کالا) را
درون حافظه می‌سازد و صحت استخراج — از جمله پارس عدد منفی با علامت انتهایی
و حفظ کدهای با صفر ابتدایی — را بررسی می‌کند.

## نکات پیاده‌سازی

- **RTL**: چیدمان راست‌به‌چپ فقط روی نمایش اکسل اثر دارد، نه روی ترتیب
  فیزیکی سلول‌ها. به همین دلیل نگاشت ستون‌ها بر اساس متن هدر انجام
  می‌شود تا مستقل از جهت برگه باشد.
- **سلول‌های ادغام‌شده (Merged)**: در حالت `read_only` مقدار فقط در
  سلول بالا-چپ ادغام برمی‌گردد؛ پارسر با این موضوع سازگار است.
- **ارقام فارسی**: ارقام `۰۱۲۳۴۵۶۷۸۹` و عربی `٠١٢٣٤٥٦٧٨٩` هر دو به لاتین
  تبدیل می‌شوند.
- **علامت منفی**: هم حالت استاندارد `-۵۳۶۲۵۱` و هم حالت انتهایی
  `۵۳۶،۲۵۱-` پارس می‌شود.
