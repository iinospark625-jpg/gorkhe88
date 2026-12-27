"""Message Scanner and Link Scanner engines matching GORKHE UI/UX rules."""

from __future__ import annotations

import re
from urllib.parse import urlparse

_MESSAGE_RULES = (
    (
        re.compile(r"(otp|pin|mpin|password|cvv|verify account|verify your)", re.IGNORECASE),
        30,
        "Requests sensitive credentials or one-time passcode (OTP).",
    ),
    (
        re.compile(r"(urgent|immediately|suspended|blocked|expire|within 24|last warning)", re.IGNORECASE),
        22,
        "Uses high-pressure urgency language common in phishing.",
    ),
    (
        re.compile(r"(http://|https://|bit\.ly|tinyurl|\.xyz|\.net/claim|\.info)", re.IGNORECASE),
        24,
        "Contains an embedded or shortened external URL.",
    ),
    (
        re.compile(r"(lottery|winner|free gift|cashback|rs\.\s?\d{3,}|guaranteed return|10x)", re.IGNORECASE),
        26,
        "Unrealistic monetary prize, job, or investment lure detected.",
    ),
    (
        re.compile(r"(esewa|khalti|bank|inland revenue|meta business|ntc|ncell|telegram)", re.IGNORECASE),
        15,
        "References a frequently impersonated financial or telecom entity.",
    ),
)

_IP_PATTERN = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
_RISKY_TLD_PATTERN = re.compile(r"\.(xyz|top|click|info|tk|ml|ga|cf)$", re.IGNORECASE)
_SHORTENER_PATTERN = re.compile(r"(bit\.ly|tinyurl\.com|t\.co|cutt\.ly|rb\.gy)", re.IGNORECASE)
_LURE_KEYWORD_PATTERN = re.compile(
    r"(free-gift|claim|bonus|reward|esewa|khalti|lottery|verify|login|refund)",
    re.IGNORECASE,
)


def analyze_message(text: str, source: str) -> dict:
    """Analyze suspicious SMS, email, WhatsApp, or chat content."""
    lower = text.lower()
    indicators: list[str] = []
    score = 8

    for pattern, points, message in _MESSAGE_RULES:
        if pattern.search(lower):
            score += points
            indicators.append(message)

    score = min(99, score)
    if score >= 60:
        verdict = "malicious"
        label = "High-Risk Threat Detected"
    elif score >= 30:
        verdict = "suspicious"
        label = "Suspicious Message"
    else:
        verdict = "safe"
        label = "No Immediate Threat Found"

    if not indicators:
        indicators.append(
            f"Analyzed as {source} text with no known phishing keywords or malicious link patterns."
        )

    return {
        "verdict": verdict,
        "label": label,
        "score": score,
        "indicators": indicators,
        "source": source,
        "snippet": text[:72],
    }


def analyze_url(raw_url: str) -> dict:
    """Analyze a URL or domain name for phishing and malicious markers."""
    normalized = raw_url.strip()
    if not re.match(r"^https?://", normalized, re.IGNORECASE):
        normalized = f"http://{normalized}"

    lower = normalized.lower()
    indicators: list[str] = []
    score = 6

    try:
        parsed = urlparse(normalized)
        hostname = parsed.hostname or ""
        if not hostname:
            raise ValueError("Missing hostname")

        if parsed.scheme.lower() == "http":
            score += 18
            indicators.append("Uses insecure HTTP protocol instead of HTTPS.")
        if _IP_PATTERN.search(hostname):
            score += 34
            indicators.append("Uses a raw IP address instead of a verified domain name.")
        if _RISKY_TLD_PATTERN.search(hostname):
            score += 22
            indicators.append("Domain uses a high-risk TLD frequently associated with phishing.")
        if _SHORTENER_PATTERN.search(hostname):
            score += 20
            indicators.append("Shortened link detected — destination is obscured.")
        if _LURE_KEYWORD_PATTERN.search(lower):
            score += 34
            indicators.append("Contains deceptive lure or brand-impersonation keywords in the URL.")
    except ValueError:
        score += 25
        indicators.append("Malformed URL syntax detected.")

    score = min(99, score)
    if score >= 55:
        verdict = "malicious"
        label = "Malicious / Phishing Link"
    elif score >= 25:
        verdict = "suspicious"
        label = "Suspicious URL"
    else:
        verdict = "safe"
        label = "Link Appears Safe"

    if not indicators:
        indicators.append("HTTPS verified with no suspicious domain keywords or known phishing markers.")

    return {
        "verdict": verdict,
        "label": label,
        "score": score,
        "indicators": indicators,
        "url": normalized,
    }
