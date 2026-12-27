"""SQLite database layer with idempotent seeding matching GORKHE UI/UX data."""

from __future__ import annotations

import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Iterator

from .config import DB_PATH, DEFAULT_USER_PASSWORD, ensure_directories
from .security import hash_password

INITIAL_REPORTS = [
    {
        "id": "rpt-1",
        "iconType": "sms",
        "category": "SMS Scams",
        "typeLabel": "SMS Smishing:",
        "headline": '"Bank account suspended, verify link"',
        "meta": ["Target: Nepal Telecom / NTC users", "Reported 2 mins ago", "Status: Verified Phishing"],
        "source": "+977-9801442910",
        "severity": "High Risk",
        "details": "Urgent SMS claiming bank account suspension asking victims to click an unverified short URL.",
        "blocked": False,
        "minutesAgo": 2,
    },
    {
        "id": "rpt-2",
        "iconType": "link",
        "category": "Phishing Links",
        "typeLabel": "Phishing Link:",
        "headline": '"http://free-gift-festival.net/claim"',
        "meta": ["Fake lottery giveaway", "Reported 11 mins ago", "Severity: High Risk"],
        "source": "http://free-gift-festival.net/claim",
        "severity": "High Risk",
        "details": "Spoofed festival giveaway site requesting mobile wallet PIN and OTP verification.",
        "blocked": False,
        "minutesAgo": 11,
    },
    {
        "id": "rpt-3",
        "iconType": "whatsapp",
        "category": "Social Media",
        "typeLabel": "WhatsApp Scam:",
        "headline": '"Part-time job offer Rs. 5000/day"',
        "meta": ["Fake task-based investment", "Reported 24 mins ago", "Severity: Critical", "Reported by 48 users"],
        "source": "WhatsApp Business +977-9812334109",
        "severity": "Critical",
        "details": "Task-based prepaid scam enticing users to deposit money on Telegram after small initial payouts.",
        "blocked": False,
        "minutesAgo": 24,
    },
    {
        "id": "rpt-4",
        "iconType": "email",
        "category": "Financial Fraud",
        "typeLabel": "Fake Email:",
        "headline": '"Inland Revenue Dept - Tax Refund Notice"',
        "meta": ["Malicious attachment", "Reported 41 mins ago", "Status: Under Review"],
        "source": "refund@ird-nepal-notice.org",
        "severity": "High Risk",
        "details": "Phishing email posing as Inland Revenue Department with an executable invoice attachment.",
        "blocked": False,
        "minutesAgo": 41,
    },
    {
        "id": "rpt-5",
        "iconType": "phone",
        "category": "Financial Fraud",
        "typeLabel": "Voice Phishing:",
        "headline": "Impersonating bank customer care asking for OTP",
        "meta": ["Reported 1 hr ago", "Status: Alert Issued"],
        "source": "+977-9841008213",
        "severity": "Critical",
        "details": "Caller impersonates bank fraud team claiming card compromise and asks victim to read SMS OTP.",
        "blocked": False,
        "minutesAgo": 60,
    },
    {
        "id": "rpt-6",
        "iconType": "facebook",
        "category": "Social Media",
        "typeLabel": "Facebook Scam:",
        "headline": '"Verify your meta business page or be deleted"',
        "meta": ["Phishing credential theft", "Reported 1.5 hrs ago", "Severity: Medium"],
        "source": "facebook.com/meta-support-alert",
        "severity": "Medium",
        "details": "Automated comment/DM warning page owners of suspension and linking to fake login form.",
        "blocked": False,
        "minutesAgo": 90,
    },
    {
        "id": "rpt-7",
        "iconType": "crypto",
        "category": "Financial Fraud",
        "typeLabel": "Crypto Scam:",
        "headline": '"Earn 10x guaranteed returns on Telegram"',
        "meta": ["Fake investment bot", "Reported 2.5 hrs ago", "Status: Verified Fraud"],
        "source": "t.me/nepal_crypto_x10_bot",
        "severity": "Critical",
        "details": "Telegram investment group promising unrealistic daily crypto profits with locked withdrawals.",
        "blocked": False,
        "minutesAgo": 150,
    },
    {
        "id": "rpt-8",
        "iconType": "link",
        "category": "Phishing Links",
        "typeLabel": "Phishing Link:",
        "headline": '"http://esewa-bonus-reward.com"',
        "meta": ["Credential harvesting eSewa spoof", "Reported 3 hrs ago", "Severity: Critical"],
        "source": "http://esewa-bonus-reward.com",
        "severity": "Critical",
        "details": "Clone login page mimicking eSewa wallet to steal phone number, MPIN, and one-time passcodes.",
        "blocked": False,
        "minutesAgo": 180,
    },
    {
        "id": "rpt-9",
        "iconType": "sms",
        "category": "SMS Scams",
        "typeLabel": "SMS Fraud:",
        "headline": '"Package delivery failed, update address"',
        "meta": ["Delivery courier scam", "Reported 4 hrs ago", "Status: Active Campaign"],
        "source": "+977-9808991234",
        "severity": "Medium",
        "details": "Smishing campaign redirecting users to enter card details for a small redelivery fee.",
        "blocked": False,
        "minutesAgo": 240,
    },
    {
        "id": "rpt-10",
        "iconType": "messenger",
        "category": "Social Media",
        "typeLabel": "Social Media Scam:",
        "headline": '"URGENT: Family emergency, lend Rs 15,000"',
        "meta": ["Compromised friend account", "Reported 5 hrs ago", "Severity: Medium"],
        "source": "Messenger / Compromised Profile",
        "severity": "Medium",
        "details": "Hijacked social account messaging friends asking for instant QR transfer due to emergency.",
        "blocked": False,
        "minutesAgo": 300,
    },
    {
        "id": "rpt-11",
        "iconType": "link",
        "category": "Phishing Links",
        "typeLabel": "Phishing Link:",
        "headline": '"http://ncell-data-claim.xyz/promo"',
        "meta": ["Free 10GB data lure", "Reported 6 hrs ago", "Severity: High Risk"],
        "source": "http://ncell-data-claim.xyz/promo",
        "severity": "High Risk",
        "details": "Fake telecom bonus portal harvesting phone numbers and forwarding spam links.",
        "blocked": False,
        "minutesAgo": 360,
    },
    {
        "id": "rpt-12",
        "iconType": "sms",
        "category": "SMS Scams",
        "typeLabel": "SMS Smishing:",
        "headline": '"Your eSewa wallet KYC expired today"',
        "meta": ["Fake KYC warning", "Reported 7 hrs ago", "Status: Verified Phishing"],
        "source": "+977-9811220099",
        "severity": "High Risk",
        "details": "Fraudulent SMS urging users to submit citizenship and wallet credentials immediately.",
        "blocked": False,
        "minutesAgo": 420,
    },
    {
        "id": "rpt-13",
        "iconType": "email",
        "category": "Financial Fraud",
        "typeLabel": "Fake Email:",
        "headline": '"International Lottery Winner — Claim Prize"',
        "meta": ["Advance fee scam", "Reported 8 hrs ago", "Status: Under Review"],
        "source": "winner-desk@global-prize-claim.net",
        "severity": "Low Risk",
        "details": "Classic advance-fee lottery scam requesting processing fee via bank transfer.",
        "blocked": False,
        "minutesAgo": 480,
    },
    {
        "id": "rpt-14",
        "iconType": "whatsapp",
        "category": "Social Media",
        "typeLabel": "WhatsApp Scam:",
        "headline": '"Video call KYC verification required"',
        "meta": ["Impersonation scam", "Reported 9 hrs ago", "Severity: Medium"],
        "source": "+977-9860112233",
        "severity": "Medium",
        "details": "Unknown WhatsApp sender attempting to capture identity documents on video call.",
        "blocked": False,
        "minutesAgo": 540,
    },
    {
        "id": "rpt-15",
        "iconType": "link",
        "category": "Phishing Links",
        "typeLabel": "Phishing Link:",
        "headline": '"http://khalti-cashback-offer.info"',
        "meta": ["Wallet phishing clone", "Reported 10 hrs ago", "Severity: Critical"],
        "source": "http://khalti-cashback-offer.info",
        "severity": "Critical",
        "details": "Deceptive cashback landing page capturing user credentials and verification codes.",
        "blocked": False,
        "minutesAgo": 600,
    },
]

INITIAL_PROFILE = {
    "fullName": "Pratik Shrestha",
    "role": "Community Member / Verified Reporter",
    "location": "Kathmandu, Nepal",
    "email": "pratik.shrestha@gorkhe.com",
    "emailVerified": True,
    "phone": "+977 984-1234567",
    "phoneVerified": True,
    "organization": "Nepal Tech Community",
    "language": "English (Nepal)",
    "anonymity": "Always prompt before public feed",
    "accountType": "Free Community Account (Verified Reporter)",
    "twoFactor": True,
    "avatar": "assets/avatar-profile.png",
}

INITIAL_NOTIFICATIONS = [
    {
        "title": "Verified Phishing Alert",
        "text": "SMS Smishing targeting Nepal Telecom / NTC users · 2 mins ago",
    },
    {
        "title": "Critical URL Detected",
        "text": "http://esewa-bonus-reward.com added to Live Scam Feed",
    },
    {
        "title": "Security Status",
        "text": "Two-Factor Authentication (2FA) is enabled on your account.",
    },
]

INITIAL_TOTAL_SCAMS_REPORTED = 12490
INITIAL_TOTAL_REPORTED_TODAY = 1428


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Yield a transactional SQLite connection."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create schema and seed initial UI data once if empty."""
    ensure_directories()
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS counters (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                total_scams_reported INTEGER NOT NULL,
                total_reported_today INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                icon_type TEXT NOT NULL,
                category TEXT NOT NULL,
                type_label TEXT NOT NULL,
                headline TEXT NOT NULL,
                meta_json TEXT NOT NULL,
                source TEXT NOT NULL,
                severity TEXT NOT NULL,
                details TEXT NOT NULL,
                blocked INTEGER NOT NULL DEFAULT 0,
                anonymous INTEGER NOT NULL DEFAULT 1,
                platforms_json TEXT NOT NULL DEFAULT '[]',
                evidence_file TEXT,
                evidence_name TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_reports_created_at ON reports (created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_reports_category ON reports (category);
            CREATE INDEX IF NOT EXISTS idx_reports_blocked ON reports (blocked);

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                full_name TEXT NOT NULL,
                role TEXT NOT NULL,
                location TEXT NOT NULL,
                email TEXT NOT NULL,
                email_verified INTEGER NOT NULL DEFAULT 1,
                phone TEXT NOT NULL,
                phone_verified INTEGER NOT NULL DEFAULT 1,
                organization TEXT NOT NULL DEFAULT '',
                language TEXT NOT NULL,
                anonymity TEXT NOT NULL,
                account_type TEXT NOT NULL,
                two_factor INTEGER NOT NULL DEFAULT 1,
                avatar TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # Seed counters
        has_counters = conn.execute("SELECT 1 FROM counters WHERE id = 1").fetchone()
        if not has_counters:
            conn.execute(
                "INSERT INTO counters (id, total_scams_reported, total_reported_today) VALUES (1, ?, ?)",
                (INITIAL_TOTAL_SCAMS_REPORTED, INITIAL_TOTAL_REPORTED_TODAY),
            )

        # Seed reports only if table is completely empty
        has_reports = conn.execute("SELECT 1 FROM reports LIMIT 1").fetchone()
        if not has_reports:
            now = datetime.now(timezone.utc)
            for item in INITIAL_REPORTS:
                created_at = (now - timedelta(minutes=item["minutesAgo"])).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                conn.execute(
                    """
                    INSERT INTO reports (
                        id, icon_type, category, type_label, headline, meta_json,
                        source, severity, details, blocked, anonymous, platforms_json,
                        evidence_file, evidence_name, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, '[]', NULL, NULL, ?)
                    """,
                    (
                        item["id"],
                        item["iconType"],
                        item["category"],
                        item["typeLabel"],
                        item["headline"],
                        json.dumps(item["meta"]),
                        item["source"],
                        item["severity"],
                        item["details"],
                        int(item["blocked"]),
                        created_at,
                    ),
                )

        # Seed notifications only if profile was not yet initialized
        has_profile = conn.execute("SELECT 1 FROM user_profile WHERE id = 1").fetchone()
        if not has_profile:
            now = datetime.now(timezone.utc)
            for idx, notif in enumerate(INITIAL_NOTIFICATIONS):
                conn.execute(
                    "INSERT INTO notifications (title, text, created_at) VALUES (?, ?, ?)",
                    (notif["title"], notif["text"], (now - timedelta(minutes=idx * 5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")),
                )

            conn.execute(
                """
                INSERT INTO user_profile (
                    id, full_name, role, location, email, email_verified,
                    phone, phone_verified, organization, language, anonymity,
                    account_type, two_factor, avatar, password_hash, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    INITIAL_PROFILE["fullName"],
                    INITIAL_PROFILE["role"],
                    INITIAL_PROFILE["location"],
                    INITIAL_PROFILE["email"],
                    int(INITIAL_PROFILE["emailVerified"]),
                    INITIAL_PROFILE["phone"],
                    int(INITIAL_PROFILE["phoneVerified"]),
                    INITIAL_PROFILE["organization"],
                    INITIAL_PROFILE["language"],
                    INITIAL_PROFILE["anonymity"],
                    INITIAL_PROFILE["accountType"],
                    int(INITIAL_PROFILE["twoFactor"]),
                    INITIAL_PROFILE["avatar"],
                    hash_password(DEFAULT_USER_PASSWORD),
                    now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                ),
            )


def generate_report_id() -> str:
    return f"rpt-{int(time.time() * 1000)}-{secrets.token_hex(3)}"


def serialize_report(row: sqlite3.Row) -> dict:
    evidence_file = row["evidence_file"]
    return {
        "id": row["id"],
        "iconType": row["icon_type"],
        "category": row["category"],
        "typeLabel": row["type_label"],
        "headline": row["headline"],
        "meta": json.loads(row["meta_json"]),
        "source": row["source"],
        "severity": row["severity"],
        "details": row["details"],
        "blocked": bool(row["blocked"]),
        "anonymous": bool(row["anonymous"]),
        "platforms": json.loads(row["platforms_json"]),
        "evidenceFile": evidence_file,
        "evidenceName": row["evidence_name"],
        "evidenceUrl": f"/api/reports/{row['id']}/evidence" if evidence_file else None,
        "createdAt": row["created_at"],
    }


def serialize_notification(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "text": row["text"],
        "createdAt": row["created_at"],
    }


def serialize_profile(row: sqlite3.Row) -> dict:
    return {
        "fullName": row["full_name"],
        "role": row["role"],
        "location": row["location"],
        "email": row["email"],
        "emailVerified": bool(row["email_verified"]),
        "phone": row["phone"],
        "phoneVerified": bool(row["phone_verified"]),
        "organization": row["organization"],
        "language": row["language"],
        "anonymity": row["anonymity"],
        "accountType": row["account_type"],
        "twoFactor": bool(row["two_factor"]),
        "avatar": row["avatar"],
    }


def get_counters(conn: sqlite3.Connection) -> tuple[int, int]:
    row = conn.execute(
        "SELECT total_scams_reported, total_reported_today FROM counters WHERE id = 1"
    ).fetchone()
    if not row:
        return INITIAL_TOTAL_SCAMS_REPORTED, INITIAL_TOTAL_REPORTED_TODAY
    return int(row["total_scams_reported"]), int(row["total_reported_today"])


def create_report_with_side_effects(
    conn: sqlite3.Connection,
    *,
    report_id: str,
    icon_type: str,
    category: str,
    type_label: str,
    headline: str,
    meta: list[str],
    source: str,
    severity: str,
    details: str,
    anonymous: bool = True,
    platforms: list[str] | None = None,
    evidence_file: str | None = None,
    evidence_name: str | None = None,
    notif_title: str = "New Report Submitted",
    notif_text: str | None = None,
) -> tuple[dict, int, int, dict]:
    """Insert a report, increment counters, and insert a notification atomically."""
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO reports (
            id, icon_type, category, type_label, headline, meta_json,
            source, severity, details, blocked, anonymous, platforms_json,
            evidence_file, evidence_name, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
        """,
        (
            report_id,
            icon_type,
            category,
            type_label,
            headline,
            json.dumps(meta),
            source,
            severity,
            details,
            int(anonymous),
            json.dumps(platforms or []),
            evidence_file,
            evidence_name,
            now,
        ),
    )

    conn.execute(
        """
        UPDATE counters
        SET total_scams_reported = total_scams_reported + 1,
            total_reported_today = total_reported_today + 1
        WHERE id = 1
        """
    )
    total_all, total_today = get_counters(conn)

    alert_text = notif_text or f"{type_label.rstrip(':')} added to Live Scam Feed · just now"
    cursor = conn.execute(
        "INSERT INTO notifications (title, text, created_at) VALUES (?, ?, ?)",
        (notif_title, alert_text, now),
    )
    notif_row = conn.execute(
        "SELECT id, title, text, created_at FROM notifications WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    report_row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()

    return (
        serialize_report(report_row),
        total_all,
        total_today,
        serialize_notification(notif_row),
    )
