"""Find recruiters without logging in: search-engine "X-ray" of public LinkedIn profiles via ddgs."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..models import Recruiter

RECRUITING = re.compile(
    r"recruit|talent|sourc|hiring|people partner|staffing|\bTA\b|\bHR\b|human resources", re.I)
TITLE_SPLIT = re.compile(r"\s+[-–—|]\s+")


def parse_result(title: str, href: str, body: str, company: str) -> Recruiter | None:
    """Turn 'Jane Doe - Technical Recruiter - Stripe | LinkedIn' into a Recruiter, or None if irrelevant."""
    host = urlparse(href).netloc
    if "linkedin.com" not in host or "/in/" not in href:
        return None
    title = re.sub(r"\s*\|\s*LinkedIn.*$", "", title).strip()
    parts = [p.strip() for p in TITLE_SPLIT.split(title) if p.strip()]
    if not parts:
        return None
    name = re.sub(r"\(.*?\)|,.*$", "", parts[0]).strip()
    if not name or len(name.split()) > 5 or any(c.isdigit() for c in name):
        return None
    headline = " - ".join(parts[1:])
    text = f"{headline} {body}"
    if company.lower() not in text.lower() or not RECRUITING.search(text):
        return None
    url = href.split("?")[0]
    # normalise country subdomains (in.linkedin.com -> www.linkedin.com)
    url = re.sub(r"https?://[a-z]{2,3}\.linkedin\.com", "https://www.linkedin.com", url)
    return Recruiter(name=name, company=company, headline=headline or body[:120],
                     profile_url=url, source="web")


def search(company: str, keywords: list[str], location: str = "", limit: int = 10) -> list[Recruiter]:
    from ddgs import DDGS

    kw = " OR ".join(f'"{k}"' for k in keywords)
    queries = [f'site:linkedin.com/in "{company}" ({kw}) {location}'.strip(),
               f'linkedin "{company}" recruiter {location}'.strip()]
    found: dict[str, Recruiter] = {}
    with DDGS() as ddgs:
        for q in queries:
            try:
                results = ddgs.text(q, max_results=limit * 3)
            except Exception as e:  # network / rate-limit: just move on
                print(f"[web] search failed for {q!r}: {e}")
                continue
            for r in results or []:
                rec = parse_result(r.get("title", ""), r.get("href", ""), r.get("body", ""), company)
                if rec and rec.profile_url not in found:
                    found[rec.profile_url] = rec
            if len(found) >= limit:
                break
    return list(found.values())[:limit]


def find_domain(company: str) -> str | None:
    """Best-effort company website lookup."""
    from ddgs import DDGS

    skip = ("linkedin.", "wikipedia.", "facebook.", "twitter.", "x.com", "glassdoor.",
            "crunchbase.", "instagram.", "youtube.", "indeed.", "bloomberg.", "naukri.")
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(f"{company} official website", max_results=8) or []:
                host = urlparse(r.get("href", "")).netloc.lower().removeprefix("www.")
                if host and not any(s in host for s in skip):
                    return host
    except Exception as e:
        print(f"[web] domain lookup failed: {e}")
    return None
