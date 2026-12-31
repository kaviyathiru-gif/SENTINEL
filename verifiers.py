from __future__ import annotations

import math
import re
from typing import Dict, List
from urllib.parse import urlparse

DISPOSABLE_DOMAINS = {
    "mailinator.com",
    "tempmail.com",
    "10minutemail.com",
    "guerrillamail.com",
    "throwaway.email",
    "yopmail.com",
}

SUSPICIOUS_TLDS = {".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".zip"}

SQLI_PATTERNS = [
    r"(?i)(union\s+select|select\s+.*\s+from|drop\s+table|insert\s+into)",
    r"(?i)('|")\s*(or|and)\s+1\s*=\s*1",
]
XSS_PATTERNS = [
    r"(?i)(<script|javascript:|onerror=|onload=|document\.cookie)",
]
TRAVERSAL_PATTERNS = [
    r"(?i)(\.\./|\.\.\\|%2e%2e|/etc/passwd|cmd=|exec=)",
]
PHISHING_KEYWORDS = [
    "login-verify",
    "account-update",
    "wallet-connect",
    "free-crypto",
    "password-reset-urgent",
]


def shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    freq: Dict[str, int] = {}
    for ch in text:
        freq[ch] = freq.get(ch, 0) + 1
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in freq.values())


def verify_email(email: str) -> Dict[str, object]:
    addr = email.strip().lower()
    pattern = r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$"
    syntax_valid = bool(re.match(pattern, addr))

    local, domain = ("", "")
    if "@" in addr:
        local, domain = addr.split("@", 1)

    is_disposable = domain in DISPOSABLE_DOMAINS
    has_plus_tag = "+" in local
    entropy = shannon_entropy(local)

    score = 100
    reasons: List[str] = []
    if not syntax_valid:
        score -= 60
        reasons.append("Invalid email syntax")
    if is_disposable:
        score -= 45
        reasons.append("Disposable/temporary email domain")
    if entropy > 3.8 and len(local) > 10:
        score -= 15
        reasons.append("High local-part entropy (possible bot/enumeration)")
    if has_plus_tag:
        score -= 5
        reasons.append("Sub-addressing (+) detected")

    score = max(0, min(100, score))
    if not syntax_valid or is_disposable:
        status = "INVALID_OR_HIGH_RISK"
    elif score < 75:
        status = "SUSPICIOUS"
    else:
        status = "VERIFIED"

    return {
        "email": addr,
        "syntax_valid": syntax_valid,
        "domain": domain,
        "is_disposable": is_disposable,
        "deliverability_score": score,
        "status": status,
        "reasons": reasons or ["Passed format and reputation heuristics"],
    }


def scan_url(url: str, owned_domains: List[str] | None = None) -> Dict[str, object]:
    raw = url.strip()
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.hostname or "").lower()
    path_query = f"{parsed.path}?{parsed.query}".lower()

    owned_set = {d.strip().lower().lstrip(".") for d in (owned_domains or []) if d.strip()}
    is_owned = any(host == d or host.endswith(f".{d}") for d in owned_set)

    findings: List[Dict[str, str]] = []
    risk_score = 0

    if not host:
        risk_score += 50
        findings.append({"category": "Malformed URL", "detail": "Missing valid hostname"})

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        risk_score += 25
        findings.append({"category": "IP Hostname", "detail": "Direct IP address used instead of domain"})

    for tld in SUSPICIOUS_TLDS:
        if host.endswith(tld):
            risk_score += 20
            findings.append({"category": "Suspicious TLD", "detail": f"Domain uses high-risk TLD {tld}"})
            break

    for pat in SQLI_PATTERNS:
        if re.search(pat, raw):
            risk_score += 45
            findings.append({"category": "SQL Injection", "detail": "SQLi signature matched in URL/query"})
            break

    for pat in XSS_PATTERNS:
        if re.search(pat, raw):
            risk_score += 40
            findings.append({"category": "XSS Payload", "detail": "Script/event-handler pattern detected"})
            break

    for pat in TRAVERSAL_PATTERNS:
        if re.search(pat, raw):
            risk_score += 35
            findings.append({"category": "Path Traversal", "detail": "Directory traversal or command param"})
            break

    for kw in PHISHING_KEYWORDS:
        if kw in raw.lower():
            risk_score += 25
            findings.append({"category": "Phishing Heuristic", "detail": f"Keyword '{kw}' detected"})
            break

    entropy = shannon_entropy(path_query)
    if entropy > 4.6 and len(path_query) > 25:
        risk_score += 15
        findings.append({"category": "High Entropy", "detail": f"Obfuscated query entropy ({entropy:.2f})"})

    risk_score = max(0, min(100, risk_score))
    if risk_score >= 60:
        verdict = "MALICIOUS"
    elif risk_score >= 25:
        verdict = "SUSPICIOUS"
    else:
        verdict = "SAFE"

    return {
        "url": raw,
        "hostname": host,
        "is_owned_website": is_owned,
        "risk_score": risk_score,
        "verdict": verdict,
        "entropy": round(entropy, 3),
        "findings": findings,
    }
