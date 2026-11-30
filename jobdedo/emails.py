"""Guess recruiter work emails from name + company domain (pattern-based, MX-validated)."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

COMMON_TLDS = ("com", "io", "co", "ai", "in", "tech", "org")


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def candidates(name: str, domain: str, patterns: list[str]) -> list[str]:
    parts = [p for p in re.sub(r"\(.*?\)|,.*$", "", name).split() if _clean(p)]
    # drop honorifics / credentials
    parts = [p for p in parts if _clean(p) not in {"mr", "ms", "mrs", "dr", "phr", "shrm", "cp", "mba"}]
    if not parts or not domain:
        return []
    first, last = _clean(parts[0]), _clean(parts[-1]) if len(parts) > 1 else ""
    out = []
    for pat in patterns:
        if not last and ("{last}" in pat or "{l}" in pat):
            continue
        local = pat.format(first=first, last=last, f=first[:1], l=last[:1])
        addr = f"{local}@{domain}"
        if addr not in out:
            out.append(addr)
    return out


@lru_cache(maxsize=256)
def has_mx(domain: str) -> bool:
    try:
        import dns.resolver

        return bool(dns.resolver.resolve(domain, "MX", lifetime=5))
    except Exception:
        return False


def slug(company: str) -> str:
    c = re.sub(r"\b(inc|llc|ltd|limited|corp|corporation|pvt|private|technologies|labs|group)\b\.?",
               "", company, flags=re.I)
    return _clean(c)


def guess_domain(company: str, overrides: dict | None = None, use_web: bool = True) -> str | None:
    for k, v in (overrides or {}).items():
        if k.lower() == company.lower():
            return v
    if use_web:
        from .finders.web_search import find_domain

        d = find_domain(company)
        if d and has_mx(d):
            return d
    s = slug(company)
    for tld in COMMON_TLDS:
        d = f"{s}.{tld}"
        if has_mx(d):
            return d
    return None
