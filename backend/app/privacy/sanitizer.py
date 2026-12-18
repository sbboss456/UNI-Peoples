"""Privacy-by-design text sanitizer and identifier normalization.

Enforces GDPR data minimization and mandatory prohibitions:
- Never retain private email addresses
- Never retain private phone numbers
- Never retain home / street addresses
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)

# International & German phone patterns (e.g., +49 176 12345678, (089) 1234-567, +1-555-234-5678)
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,6}(?!\w)"
)

# Common street/home address patterns (German Strasse/Straße/Weg/Platz/Allee + house number, or English Street/Ave/Rd + postal)
STREET_ADDRESS_RE = re.compile(
    r"\b(?:[A-ZÄÖÜ][a-zäöüß-]+(?:straße|strasse|weg|platz|allee|gasse|ring)\s+\d+[a-zA-Z]?(?:\s*,?\s*\d{5}\s+[A-ZÄÖÜ][a-zäöüß-]+)?|\d{1,5}\s+[A-Z][a-zA-Z]+\s+(?:Street|St\.|Avenue|Ave\.|Road|Rd\.|Boulevard|Blvd\.|Lane|Ln\.))\b",
    re.IGNORECASE,
)

TRACKING_QUERY_PARAMS = {
    "trk",
    "trkinfo",
    "originalSubdomain",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "igshid",
    "ref",
    "ref_src",
    "share_id",
}


def _looks_like_year_or_score_range(match_str: str) -> bool:
    """Avoid stripping benign academic ranges like '2023-2025' or '1234-5678' short IDs unless phone-formatted."""
    digits = re.sub(r"\D", "", match_str)
    if len(digits) < 8:
        return True
    if re.fullmatch(r"20\d{2}[\s.-]20\d{2}", match_str.strip()):
        return True
    return False


def sanitize_text(text: str | None) -> str:
    """Scrub private emails, phone numbers, and street addresses from public snippets."""
    if not text:
        return ""
    cleaned = EMAIL_RE.sub("[redacted-email]", text)

    def _phone_sub(m: re.Match[str]) -> str:
        val = m.group(0)
        if _looks_like_year_or_score_range(val):
            return val
        return "[redacted-phone]"

    cleaned = PHONE_RE.sub(_phone_sub, cleaned)
    cleaned = STREET_ADDRESS_RE.sub("[redacted-address]", cleaned)
    # Normalize whitespace without altering line meaning
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
    return cleaned


def contains_private_pii(text: str | None) -> bool:
    """Check if unredacted private email, phone, or street address appears in text."""
    if not text:
        return False
    if EMAIL_RE.search(text):
        return True
    for m in PHONE_RE.finditer(text):
        if not _looks_like_year_or_score_range(m.group(0)):
            return True
    if STREET_ADDRESS_RE.search(text):
        return True
    return False


def canonicalize_url(url: str) -> str:
    """Normalize profile/post URLs for reliable deduplication while preserving identity."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = "https"
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    # Collapse country subdomains of LinkedIn (e.g. de.linkedin.com -> linkedin.com)
    if netloc.endswith(".linkedin.com"):
        netloc = "linkedin.com"
    if netloc in {"old.reddit.com", "np.reddit.com", "new.reddit.com"}:
        netloc = "reddit.com"
    path = re.sub(r"/+", "/", parsed.path).rstrip("/")
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k not in TRACKING_QUERY_PARAMS and not k.startswith("utm_")
    ]
    query = urlencode(sorted(kept_params))
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_person_name(name: str | None) -> str:
    """Normalize person names / handles for candidate duplicate checks (without merging on name alone)."""
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    # Strip common academic prefixes/suffixes or platform prefixes
    text = re.sub(r"^(?:u/|r/|@)", "", text)
    text = re.sub(r"\b(?:m\.?sc\.?|b\.?sc\.?|dr\.?|prof\.?|phd|dipl\.?-ing\.?)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def redact_secrets_for_log(text: str) -> str:
    """Ensure API keys/tokens or emails never leak into logs."""
    out = sanitize_text(text)
    out = re.sub(
        r"(AIza[0-9A-Za-z\-_]{20,}|sk-[A-Za-z0-9\-_]{16,}|BSA[A-Za-z0-9\-_]{16,}|ghp_[A-Za-z0-9]{20,})",
        "[REDACTED_KEY]",
        out,
    )
    return out
