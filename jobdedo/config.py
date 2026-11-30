"""Load config.yaml + .env into one object."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = yaml.safe_load((ROOT / "config.example.yaml").read_text())


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


@dataclass
class Config:
    data: dict
    root: Path = ROOT
    env: dict = field(default_factory=dict)

    def __getitem__(self, key):
        return self.data[key]

    @property
    def cv_path(self) -> Path | None:
        p = self.data["me"].get("cv_path")
        if not p:
            return None
        path = Path(p) if Path(p).is_absolute() else self.root / p
        return path if path.exists() else None

    @property
    def db_path(self) -> Path:
        return self.root / "data" / "jobdedo.sqlite"

    @property
    def out_dir(self) -> Path:
        d = self.root / "out"
        d.mkdir(exist_ok=True)
        return d


def load(path: str | Path | None = None) -> Config:
    load_dotenv(ROOT / ".env")
    path = Path(path) if path else ROOT / "config.yaml"
    user = yaml.safe_load(path.read_text()) if path.exists() else {}
    env = {k: os.getenv(k, "") for k in
           ("LINKEDIN_LI_AT", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD")}
    return Config(data=_merge(DEFAULTS, user), env=env)
