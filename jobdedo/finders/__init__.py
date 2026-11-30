from __future__ import annotations

from ..models import Recruiter


def dedupe(people: list[Recruiter]) -> list[Recruiter]:
    """Merge by profile URL / name, preferring LinkedIn-sourced records (they have connection degree)."""
    seen: dict[str, Recruiter] = {}
    for p in people:
        k = p.key.replace("https://", "").replace("http://", "").replace("www.", "")
        k = k.split("linkedin.com")[-1] if "linkedin.com" in k else p.name.lower()
        if k not in seen or (p.source == "linkedin" and seen[k].source != "linkedin"):
            seen[k] = p
    return list(seen.values())
