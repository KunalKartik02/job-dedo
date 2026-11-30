from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Recruiter:
    name: str
    company: str
    headline: str = ""
    profile_url: str = ""
    location: str = ""
    source: str = ""                       # "linkedin" | "web"
    connection_degree: str = ""            # "1st" | "2nd" | "3rd" | ""
    emails: list[str] = field(default_factory=list)

    @property
    def first_name(self) -> str:
        return self.name.split()[0].title() if self.name else "there"

    @property
    def last_name(self) -> str:
        parts = self.name.split()
        return parts[-1].title() if len(parts) > 1 else ""

    @property
    def key(self) -> str:
        return (self.profile_url.rstrip("/").lower().split("?")[0]
                or f"{self.name.lower()}@{self.company.lower()}")

    def to_dict(self) -> dict:
        return asdict(self)
