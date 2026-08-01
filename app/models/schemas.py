"""Pydantic response models for the API."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ExtractResponse(BaseModel):
    """پاسخ تمیز اندپوینت /extract."""

    report_type: str = Field(
        ..., description="نوع گزارش: inventory_review یا recipe_bom"
    )
    meta: Dict[str, Any] = Field(
        default_factory=dict,
        description="متادیتای گزارش (تاریخ، بازه، صفحه و ...). فیلدهای debug در اینجا نیستند.",
    )
    count: int = Field(..., description="تعداد رکوردهای استخراج‌شده")
    records: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="رکوردهای تمیز: فیلدهای null/خالی حذف شده و کلیدها مرتب شده‌اند.",
    )
    markdown: str = Field(..., description="جدول/بلوک Markdown آماده برای پرامپت LLM")
    warnings: List[str] = Field(
        default_factory=list,
        description="هشدارها (مثلاً عدم پیدا شدن هدر). فقط در صورت وجود.",
    )
    debug: Optional[Dict[str, Any]] = Field(
        default=None,
        description="فقط با debug=true: سطر هدر تشخیص‌داده‌شده و نگاشت ستون‌ها.",
    )


class LLMFormatResponse(BaseModel):
    """payload فشرده‌ی آماده برای ورودی مدل زبانی (اندپوینت /extract/llm)."""

    report_type: str = Field(..., description="نوع گزارش")
    summary: str = Field(
        ..., description="توضیح کوتاه فارسی شامل نوع گزارش، تعداد رکوردها و متادیتا"
    )
    count: int = Field(..., description="تعداد رکوردها")
    markdown: str = Field(..., description="جدول Markdown تمیز")
    records: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="رکوردهای تمیز ساخت‌یافته (فیلدهای null/خالی حذف شده).",
    )
