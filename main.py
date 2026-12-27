"""FastAPI backend for GORKHE — strictly covering the existing UI/UX features."""

from __future__ import annotations

import asyncio
import json
import math
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    ALLOWED_AVATAR_EXTENSIONS,
    ALLOWED_EVIDENCE_EXTENSIONS,
    AVATARS_DIR,
    CORS_ORIGINS,
    EVIDENCE_DIR,
    FEED_CATEGORIES,
    PLATFORMS,
    PROJECT_ROOT,
    REPORT_CATEGORIES,
    REPORT_CATEGORY_TO_FEED,
    REPORT_CATEGORY_TO_ICON,
    SEVERITIES,
    ensure_directories,
)
from .database import (
    create_report_with_side_effects,
    generate_report_id,
    get_counters,
    get_db,
    init_db,
    serialize_notification,
    serialize_profile,
    serialize_report,
    utc_now_iso,
)
from .scanner import analyze_message, analyze_url
from .schemas import (
    AvatarUploadResponse,
    BlockReportRequest,
    DashboardResponse,
    LinkScanRequest,
    MessageScanRequest,
    NotificationOut,
    PasswordChangeRequest,
    ProfileOut,
    ProfileUpdateRequest,
    ReportCreateResponse,
    ReportOut,
    ReportsListResponse,
    ScanResultOut,
    StatusMessageResponse,
)
from .security import hash_password, resolve_safe_path, save_validated_upload, verify_password


class LiveEventBroker:
    """Lightweight in-process SSE broker powering the UI's LIVE feed badge."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event_type: str, payload: dict) -> None:
        message = f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"
        stale: list[asyncio.Queue[str]] = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                stale.append(queue)
        for queue in stale:
            self._subscribers.discard(queue)


broker = LiveEventBroker()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    ensure_directories()
    init_db()
    yield


app = FastAPI(
    title="GORKHE API",
    description="Python backend for GORKHE Scam Detection & Community Threat Intelligence.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
from .chatbot import router as chat_router
app.include_router(chat_router)


def _parse_platforms(raw_platforms: list[str]) -> list[str]:
    """Support repeated form fields, comma-separated strings, or JSON arrays."""
    parsed: list[str] = []
    for entry in raw_platforms:
        text = entry.strip()
        if not text:
            continue
        if text.startswith("["):
            try:
                items = json.loads(text)
                if isinstance(items, list):
                    parsed.extend(str(item).strip() for item in items if str(item).strip())
                    continue
            except json.JSONDecodeError:
                pass
        parsed.extend(part.strip() for part in text.split(",") if part.strip())

    invalid = [item for item in parsed if item not in PLATFORMS]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported platform(s): {', '.join(invalid)}",
        )
    # Preserve order without duplicates
    return list(dict.fromkeys(parsed))


def _resolve_icon_type(category: str, platforms: list[str]) -> str:
    if category in REPORT_CATEGORY_TO_ICON:
        return REPORT_CATEGORY_TO_ICON[category]
    if "WhatsApp" in platforms:
        return "whatsapp"
    if "Facebook" in platforms:
        return "facebook"
    if "Email" in platforms:
        return "email"
    return "sms"


# ---------------------------------------------------------------------------
# Health & Dashboard
# ---------------------------------------------------------------------------


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/dashboard", response_model=DashboardResponse, tags=["Dashboard"])
def get_dashboard() -> DashboardResponse:
    with get_db() as conn:
        total_all, total_today = get_counters(conn)
        notif_count = conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
    return DashboardResponse(
        totalScamsReported=total_all,
        totalReportedToday=total_today,
        unreadNotificationsCount=int(notif_count),
    )


# ---------------------------------------------------------------------------
# Live Scam Reports Feed & Report a Scam
# ---------------------------------------------------------------------------


@app.get("/api/reports", response_model=ReportsListResponse, tags=["Reports"])
def list_reports(
    category: str = Query(default="All"),
    q: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
) -> ReportsListResponse:
    if category not in FEED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported filter category '{category}'.",
        )

    where_clauses: list[str] = []
    params: list[object] = []

    if category != "All":
        where_clauses.append("category = ?")
        params.append(category)

    search = q.strip().lower()
    if search:
        like_term = f"%{search}%"
        where_clauses.append(
            "(LOWER(type_label) LIKE ? OR LOWER(headline) LIKE ? OR LOWER(category) LIKE ? OR LOWER(meta_json) LIKE ?)"
        )
        params.extend([like_term, like_term, like_term, like_term])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    offset = (page - 1) * limit

    with get_db() as conn:
        total_matching = int(
            conn.execute(f"SELECT COUNT(*) FROM reports {where_sql}", params).fetchone()[0]
        )
        rows = conn.execute(
            f"SELECT * FROM reports {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        total_all, total_today = get_counters(conn)

    total_pages = max(1, math.ceil(total_matching / limit))
    return ReportsListResponse(
        items=[serialize_report(row) for row in rows],
        total=total_matching,
        page=page,
        limit=limit,
        totalPages=total_pages,
        totalScamsReported=total_all,
        totalReportedToday=total_today,
    )


@app.get("/api/reports/stream", tags=["Reports"])
async def stream_reports(request: Request) -> StreamingResponse:
    """Server-Sent Events stream for real-time feed updates (LIVE badge)."""
    queue = broker.subscribe()

    async def event_generator() -> AsyncIterator[str]:
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield message
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            broker.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/reports/{report_id}", response_model=ReportOut, tags=["Reports"])
def get_report(report_id: str) -> ReportOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    return ReportOut(**serialize_report(row))


@app.post(
    "/api/reports",
    response_model=ReportCreateResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Reports"],
)
async def create_report(
    category: str = Form(...),
    title: str = Form(default=""),
    source: str = Form(default=""),
    content: str = Form(default=""),
    platforms: list[str] = Form(default=[]),
    severity: str = Form(default="Low Risk"),
    anonymous: bool = Form(default=True),
    evidence: UploadFile | None = File(default=None),
) -> ReportCreateResponse:
    if category not in REPORT_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported scam category '{category}'.",
        )
    if severity not in SEVERITIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported severity '{severity}'.",
        )

    clean_title = title.strip()
    clean_source = source.strip()
    clean_content = content.strip()

    if not clean_title and not clean_source and not clean_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter scam title, source, or message content.",
        )

    selected_platforms = _parse_platforms(platforms)

    stored_filename: str | None = None
    original_filename: str | None = None
    if evidence is not None and evidence.filename:
        stored_filename, original_filename, _ = await save_validated_upload(
            evidence,
            EVIDENCE_DIR,
            ALLOWED_EVIDENCE_EXTENSIONS,
        )

    feed_category = REPORT_CATEGORY_TO_FEED[category]
    icon_type = _resolve_icon_type(category, selected_platforms)
    summary = clean_title or clean_source or clean_content[:60]
    meta = [
        f"Target: {', '.join(selected_platforms)}" if selected_platforms else "Community submission",
        "Reported just now",
        f"Severity: {severity}",
    ]

    with get_db() as conn:
        report_data, total_all, total_today, notif_data = create_report_with_side_effects(
            conn,
            report_id=generate_report_id(),
            icon_type=icon_type,
            category=feed_category,
            type_label=f"{category}:",
            headline=f'"{summary}"',
            meta=meta,
            source=clean_source or "Not specified",
            severity=severity,
            details=clean_content or clean_title or "Submitted via Report a Scam form.",
            anonymous=anonymous,
            platforms=selected_platforms,
            evidence_file=stored_filename,
            evidence_name=original_filename,
            notif_title="New Report Submitted",
            notif_text=f"{category} added to Live Scam Feed · just now",
        )

    broker.publish(
        "report_created",
        {
            "report": report_data,
            "totalScamsReported": total_all,
            "totalReportedToday": total_today,
            "notification": notif_data,
        },
    )

    return ReportCreateResponse(
        report=ReportOut(**report_data),
        totalScamsReported=total_all,
        totalReportedToday=total_today,
        notification=NotificationOut(**notif_data),
    )


@app.patch("/api/reports/{report_id}/block", response_model=ReportOut, tags=["Reports"])
def toggle_block_report(
    report_id: str,
    payload: BlockReportRequest | None = None,
) -> ReportOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

        new_blocked = int(payload.blocked) if payload and payload.blocked is not None else int(not row["blocked"])
        conn.execute("UPDATE reports SET blocked = ? WHERE id = ?", (new_blocked, report_id))
        updated = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()

    report_data = serialize_report(updated)
    broker.publish("report_updated", {"report": report_data})
    return ReportOut(**report_data)


@app.get("/api/reports/{report_id}/evidence", tags=["Reports"])
def get_report_evidence(report_id: str) -> FileResponse:
    with get_db() as conn:
        row = conn.execute(
            "SELECT evidence_file, evidence_name FROM reports WHERE id = ?",
            (report_id,),
        ).fetchone()
    if not row or not row["evidence_file"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file not found.")

    file_path = resolve_safe_path(EVIDENCE_DIR, row["evidence_file"])
    return FileResponse(path=file_path, filename=row["evidence_name"] or file_path.name)


# ---------------------------------------------------------------------------
# Message Scanner & Link Scanner
# ---------------------------------------------------------------------------


@app.post("/api/scan/message", response_model=ScanResultOut, tags=["Scanners"])
def scan_message(payload: MessageScanRequest) -> ScanResultOut:
    result = analyze_message(payload.content, payload.source)

    if result["verdict"] == "malicious" and payload.autoReport:
        snippet = payload.content[:56] + ("..." if len(payload.content) > 56 else "")
        icon_type = (
            "whatsapp"
            if payload.source == "WhatsApp"
            else "email"
            if payload.source == "Email"
            else "facebook"
            if payload.source == "Facebook"
            else "sms"
        )
        feed_category = (
            "SMS Scams"
            if payload.source == "SMS"
            else "Financial Fraud"
            if payload.source == "Email"
            else "Social Media"
        )

        with get_db() as conn:
            report_data, total_all, total_today, notif_data = create_report_with_side_effects(
                conn,
                report_id=generate_report_id(),
                icon_type=icon_type,
                category=feed_category,
                type_label=f"{payload.source} Scam:",
                headline=f'"{snippet}"',
                meta=["Auto-reported by Message Scanner", "Reported just now", "Severity: High Risk"],
                source=payload.source,
                severity="High Risk",
                details=payload.content,
                platforms=[payload.source],
                notif_title="Threat Verified",
                notif_text=f"{payload.source} Scam added to Live Scam Feed · just now",
            )

        broker.publish(
            "report_created",
            {
                "report": report_data,
                "totalScamsReported": total_all,
                "totalReportedToday": total_today,
                "notification": notif_data,
            },
        )
        return ScanResultOut(
            **result,
            autoReported=True,
            report=ReportOut(**report_data),
            totalScamsReported=total_all,
            totalReportedToday=total_today,
        )

    return ScanResultOut(**result, autoReported=False)


@app.post("/api/scan/link", response_model=ScanResultOut, tags=["Scanners"])
def scan_link(payload: LinkScanRequest) -> ScanResultOut:
    result = analyze_url(payload.url)

    if result["verdict"] == "malicious" and payload.autoReport:
        with get_db() as conn:
            report_data, total_all, total_today, notif_data = create_report_with_side_effects(
                conn,
                report_id=generate_report_id(),
                icon_type="link",
                category="Phishing Links",
                type_label="Phishing Link:",
                headline=f'"{result["url"]}"',
                meta=["Auto-reported by Link Scanner", "Reported just now", "Severity: High Risk"],
                source=result["url"],
                severity="High Risk",
                details=" ".join(result["indicators"]),
                platforms=["Website"],
                notif_title="Critical URL Detected",
                notif_text=f"{result['url']} added to Live Scam Feed",
            )

        broker.publish(
            "report_created",
            {
                "report": report_data,
                "totalScamsReported": total_all,
                "totalReportedToday": total_today,
                "notification": notif_data,
            },
        )
        return ScanResultOut(
            **result,
            autoReported=True,
            report=ReportOut(**report_data),
            totalScamsReported=total_all,
            totalReportedToday=total_today,
        )

    return ScanResultOut(**result, autoReported=False)


# ---------------------------------------------------------------------------
# Notifications (Top Header Bell Popover)
# ---------------------------------------------------------------------------


@app.get("/api/notifications", response_model=list[NotificationOut], tags=["Notifications"])
def list_notifications() -> list[NotificationOut]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, text, created_at FROM notifications ORDER BY id DESC"
        ).fetchall()
    return [NotificationOut(**serialize_notification(row)) for row in rows]


@app.delete("/api/notifications", response_model=StatusMessageResponse, tags=["Notifications"])
def clear_notifications() -> StatusMessageResponse:
    with get_db() as conn:
        conn.execute("DELETE FROM notifications")
    return StatusMessageResponse(message="Notifications cleared.")


# ---------------------------------------------------------------------------
# Settings / User Profile
# ---------------------------------------------------------------------------


@app.get("/api/settings", response_model=ProfileOut, tags=["Settings"])
def get_settings() -> ProfileOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return ProfileOut(**serialize_profile(row))


@app.put("/api/settings", response_model=ProfileOut, tags=["Settings"])
def update_settings(payload: ProfileUpdateRequest) -> ProfileOut:
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE user_profile
            SET full_name = ?,
                email = ?,
                phone = ?,
                organization = ?,
                language = ?,
                anonymity = ?,
                updated_at = ?
            WHERE id = 1
            """,
            (
                payload.fullName,
                payload.email,
                payload.phone,
                payload.organization,
                payload.language,
                payload.anonymity,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone()
    return ProfileOut(**serialize_profile(row))


@app.post("/api/settings/avatar", response_model=AvatarUploadResponse, tags=["Settings"])
async def upload_avatar(avatar: UploadFile = File(...)) -> AvatarUploadResponse:
    stored_filename, _, _ = await save_validated_upload(
        avatar,
        AVATARS_DIR,
        ALLOWED_AVATAR_EXTENSIONS,
    )
    avatar_url = f"/api/uploads/avatars/{stored_filename}"

    with get_db() as conn:
        previous = conn.execute("SELECT avatar FROM user_profile WHERE id = 1").fetchone()
        conn.execute(
            "UPDATE user_profile SET avatar = ?, updated_at = ? WHERE id = 1",
            (avatar_url, utc_now_iso()),
        )
        row = conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone()

    # Clean up previous custom uploaded avatar if it existed
    if previous and previous["avatar"].startswith("/api/uploads/avatars/"):
        old_name = previous["avatar"].rsplit("/", 1)[-1]
        old_path = (AVATARS_DIR / old_name).resolve()
        if old_path.is_relative_to(AVATARS_DIR.resolve()) and old_path.is_file():
            old_path.unlink(missing_ok=True)

    return AvatarUploadResponse(avatar=avatar_url, profile=ProfileOut(**serialize_profile(row)))


@app.get("/api/uploads/avatars/{filename}", tags=["Settings"])
def serve_avatar(filename: str) -> FileResponse:
    file_path = resolve_safe_path(AVATARS_DIR, filename)
    return FileResponse(path=file_path)


@app.post("/api/settings/password", response_model=StatusMessageResponse, tags=["Settings"])
def change_password(payload: PasswordChangeRequest) -> StatusMessageResponse:
    with get_db() as conn:
        row = conn.execute("SELECT password_hash FROM user_profile WHERE id = 1").fetchone()
        if not row or not verify_password(payload.currentPassword, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )
        conn.execute(
            "UPDATE user_profile SET password_hash = ?, updated_at = ? WHERE id = 1",
            (hash_password(payload.newPassword), utc_now_iso()),
        )
    return StatusMessageResponse(message="Password updated successfully.")


# ---------------------------------------------------------------------------
# Serve existing frontend files (registered after /api/* routes)
# ---------------------------------------------------------------------------

if (PROJECT_ROOT / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(PROJECT_ROOT / "assets")), name="assets")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(str(PROJECT_ROOT / "index.html"))


@app.get("/styles.css", include_in_schema=False)
def serve_css() -> FileResponse:
    return FileResponse(str(PROJECT_ROOT / "styles.css"))


@app.get("/app.js", include_in_schema=False)
def serve_js() -> FileResponse:
    return FileResponse(str(PROJECT_ROOT / "app.js"))

@app.get("/chat.js", include_in_schema=False)
def serve_chat_js() -> FileResponse:
    return FileResponse(str(PROJECT_ROOT / "chat.js"))