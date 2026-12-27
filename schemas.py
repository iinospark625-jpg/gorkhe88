"""Pydantic request and response schemas aligned with GORKHE UI/UX fields."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .config import ANONYMITY_DEFAULTS, LANGUAGES, MESSAGE_SOURCES


class ReportOut(BaseModel):
    id: str
    iconType: str
    category: str
    typeLabel: str
    headline: str
    meta: list[str]
    source: str
    severity: str
    details: str
    blocked: bool
    anonymous: bool = True
    platforms: list[str] = Field(default_factory=list)
    evidenceFile: str | None = None
    evidenceName: str | None = None
    evidenceUrl: str | None = None
    createdAt: str


class ReportsListResponse(BaseModel):
    items: list[ReportOut]
    total: int
    page: int
    limit: int
    totalPages: int
    totalScamsReported: int
    totalReportedToday: int


class DashboardResponse(BaseModel):
    totalScamsReported: int
    totalReportedToday: int
    unreadNotificationsCount: int


class BlockReportRequest(BaseModel):
    blocked: bool | None = None


class NotificationOut(BaseModel):
    id: int
    title: str
    text: str
    createdAt: str


class ReportCreateResponse(BaseModel):
    report: ReportOut
    totalScamsReported: int
    totalReportedToday: int
    notification: NotificationOut


class MessageScanRequest(BaseModel):
    source: Literal["SMS", "WhatsApp", "Email", "Facebook", "Telegram", "Viber"] = "SMS"
    content: str = Field(..., min_length=1, max_length=20000)
    autoReport: bool = True

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Paste a message to scan first.")
        return cleaned

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        if value not in MESSAGE_SOURCES:
            raise ValueError(f"Unsupported message source '{value}'.")
        return value


class LinkScanRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    autoReport: bool = True

    @field_validator("url")
    @classmethod
    def strip_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter a URL or website link to scan.")
        return cleaned


class ScanResultOut(BaseModel):
    verdict: Literal["safe", "suspicious", "malicious"]
    label: str
    score: int = Field(..., ge=0, le=100)
    indicators: list[str]
    source: str | None = None
    snippet: str | None = None
    url: str | None = None
    autoReported: bool = False
    report: ReportOut | None = None
    totalScamsReported: int | None = None
    totalReportedToday: int | None = None


class ProfileOut(BaseModel):
    fullName: str
    role: str
    location: str
    email: str
    emailVerified: bool = True
    phone: str
    phoneVerified: bool = True
    organization: str
    language: str
    anonymity: str
    accountType: str
    twoFactor: bool
    avatar: str


class ProfileUpdateRequest(BaseModel):
    fullName: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    phone: str = Field(..., min_length=3, max_length=40)
    organization: str = Field(default="", max_length=160)
    language: str
    anonymity: str

    @field_validator("fullName", "email", "phone", "organization")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str) -> str:
        if value not in LANGUAGES:
            raise ValueError(f"Unsupported language option '{value}'.")
        return value

    @field_validator("anonymity")
    @classmethod
    def check_anonymity(cls, value: str) -> str:
        if value not in ANONYMITY_DEFAULTS:
            raise ValueError(f"Unsupported anonymity option '{value}'.")
        return value


class PasswordChangeRequest(BaseModel):
    currentPassword: str = Field(..., min_length=1, max_length=256)
    newPassword: str = Field(..., min_length=8, max_length=256)


class AvatarUploadResponse(BaseModel):
    avatar: str
    profile: ProfileOut


class StatusMessageResponse(BaseModel):
    message: str
