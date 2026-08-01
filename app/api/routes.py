"""FastAPI routes for uploading and converting cafe Excel/CSV files."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from app.extractors.dispatcher import detect_report_type, extract
from app.models.schemas import ExtractResponse, LLMFormatResponse
from app.utils.file_utils import read_rows

router = APIRouter()

_TYPE_NAMES = {
    "inventory_review": "گزارش مرور انبار",
    "recipe_bom": "گزارش اجزاء تشکیل‌دهنده کالا",
}


@router.post(
    "/extract",
    response_model=ExtractResponse,
    name="extract_report",
    summary="استخراج ساخت‌یافته‌ی کامل گزارش",
    description=(
        "فایل خروجی کافه را آپلود می‌کند و خروجی JSON ساخت‌یافته‌ی کامل "
        "(متادیتا، رکوردها و جدول Markdown) برمی‌گرداند.\n\n"
        "**پارامترها:**\n"
        "- `file` (الزامی): فایل `.xlsx` / `.xls` / `.csv`.\n"
        "- `report_type` (اختیاری): `inventory_review` یا `recipe_bom`. "
        "اگر ارسال نشود، نوع گزارش از محتوای فایل تشخیص داده می‌شود.\n"
        "- `debug` (اختیاری، پیش‌فرض `false`): اگر `true` باشد، شیء `debug` "
        "شامل سطر هدر تشخیص‌داده‌شده و نگاشت ستون‌ها در پاسخ اضافه می‌شود "
        "(برای تنظیم پارسر).\n\n"
        "**خروجی تمیز:**\n"
        "- رکوردها فقط شامل فیلدهای دارای مقدار هستند (فیلدهای `null`/خالی "
        "حذف می‌شوند).\n"
        "- کلیدها به ترتیب منطقی مرتب شده‌اند.\n"
        "- فیلد `warnings` فقط در صورت وجود هشدار ظاهر می‌شود."
    ),
    responses={
        200: {"description": "استخراج موفق."},
        400: {"description": "فایل خالی است یا قابل خواندن نیست."},
    },
)
async def extract_file(
    file: UploadFile = File(..., description="فایل گزارش کافه (.xlsx/.xls/.csv)"),
    report_type: Optional[str] = Form(
        default=None,
        description="نوع گزارش: inventory_review",
    ),
    debug: bool = Query(
        default=False,
        description="افزودن اطلاعات دیباگ (سطر هدر و نگاشت ستون‌ها)",
    ),
):
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="فایل خالی است.",
        )
    try:
        rows = read_rows(content, file.filename or "")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"خطا در خواندن فایل: {exc}",
        )

    chosen = report_type or detect_report_type(rows)
    result = extract(rows, report_type=chosen)
    return ExtractResponse(**result.to_clean_dict(include_debug=debug))


@router.post(
    "/extract/llm",
    response_model=LLMFormatResponse,
    name="extract_for_llm",
    summary="خروجی فشرده‌ی آماده برای مدل زبانی",
    description=(
        "مثل `/extract` اما یک payload فشرده برمی‌گرداند که مستقیماً در پرامپت "
        "یک مدل زبانی قرار می‌گیرد:\n\n"
        "- `summary`: توضیح کوتاه فارسی شامل نوع گزارش، تعداد رکوردها و "
        "متادیتا.\n"
        "- `markdown`: جدول Markdown تمیز (برای گزارش مرور انبار) یا بلوک‌های "
        "هر محصول (برای گزارش اجزاء تشکیل‌دهنده کالا).\n"
        "- `records`: رکوردهای تمیز ساخت‌یافته.\n"
        "- `count`: تعداد رکوردها.\n\n"
        "**پارامترها:**\n"
        "- `file` (الزامی): فایل گزارش.\n"
        "- `report_type` (اختیاری): نوع گزارش."
    ),
    responses={
        200: {"description": "استخراج موفق."},
        400: {"description": "فایل خالی است یا قابل خواندن نیست."},
    },
)
async def extract_for_llm(
    file: UploadFile = File(..., description="فایل گزارش کافه (.xlsx/.xls/.csv)"),
    # report_type: Optional[str] = Form(
    #     default=None,
    #     description="نوع گزارش: inventory_review",
    # ),
):
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="فایل خالی است.",
        )
    try:
        rows = read_rows(content, file.filename or "")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"خطا در خواندن فایل: {exc}",
        )

    chosen = detect_report_type(rows)
    result = extract(rows, report_type=chosen)
    clean = result.to_clean_dict()

    return LLMFormatResponse(
        report_type=clean["report_type"],
        summary=_build_summary(result),
        count=clean["count"],
        markdown=clean["markdown"],
        records=clean["records"],
    )


def _build_summary(result) -> str:
    title = _TYPE_NAMES.get(result.report_type, "گزارش نامشخص")
    parts = [f"نوع گزارش: {title}", f"تعداد رکوردها: {len(result.records)}"]
    meta = {k: v for k, v in (result.meta or {}).items() if not k.startswith("debug_")}
    if meta:
        parts.append("متادیتا: " + "، ".join(f"{k}: {v}" for k, v in meta.items()))
    if result.warnings:
        parts.append("هشدارها: " + " | ".join(result.warnings))
    return "\n".join(parts)
