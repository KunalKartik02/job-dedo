from __future__ import annotations

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .config import Config
from .models import Recruiter

LINKEDIN_NOTE_LIMIT = 300


def _env(cfg: Config) -> Environment:
    return Environment(loader=FileSystemLoader(cfg.root / "templates"), undefined=StrictUndefined,
                       trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=False)


def render(cfg: Config, r: Recruiter, role: str) -> dict[str, str]:
    env = _env(cfg)
    ctx = {"r": r, "first_name": r.first_name, "company": r.company, "role": role, "me": cfg["me"]}
    out = {name: env.get_template(f"{name}.j2").render(**ctx).strip()
           for name in ("linkedin_note", "linkedin_message", "email_subject", "email_body")}
    if len(out["linkedin_note"]) > LINKEDIN_NOTE_LIMIT:
        out["linkedin_note"] = out["linkedin_note"][: LINKEDIN_NOTE_LIMIT - 1].rsplit(" ", 1)[0] + "…"
    return out
