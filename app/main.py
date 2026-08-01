"""FastAPI application entry point."""
from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="Cafe Excel Extractor API",
    description=(
        "سرویسی برای تبدیل فایل‌های خروجی اکسل/CSV سیستم مدیریت کافه به فرمت "
        "ساخت‌یافته‌ی JSON و Markdown مناسب برای ورودی مدل زبانی (LLM).\n\n"
        "دو نوع گزارش پشتیبانی می‌شود:\n"
        "- **مرور انبار** (`inventory_review`): جدول مسطح موجودی کالاها.\n"
        "(BOM/Recipe) مواد اولیه هر محصول.\n\n"
        "نوع گزارش به‌صورت خودکار از محتوای فایل تشخیص داده می‌شود ولی "
        "می‌توان آن را با پارامتر `report_type` به‌صورت دستی هم ارسال کرد."
    ),
    version="0.1.0",
    contact={"name": "Cafe Platform"},
)

app.include_router(router, tags=["extraction"])


@app.get(
    "/",
    name="root",
    summary="اطلاعات سرویس",
    description="فهرست اندپوینت‌های موجود را برمی‌گرداند.",
)
async def root():
    return {
        "service": "cafe-excel-extractor",
        "version": "0.1.0",
        "endpoints": [
            "POST /extract",
            "POST /extract/llm",
            "GET /docs",
        ],
    }
