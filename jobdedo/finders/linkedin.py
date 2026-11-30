"""LinkedIn automation with Playwright, authenticated by your own `li_at` session cookie.

LinkedIn's DOM changes often; selectors below use roles / aria-labels / visible text where possible
so they are reasonably durable. Everything is slow and capped on purpose (see config.limits).
Note: automating LinkedIn is against its User Agreement – use low volumes, at your own risk.
"""
from __future__ import annotations

import os
import random
import re
import time
from pathlib import Path
from urllib.parse import quote

from ..models import Recruiter

FALLBACK_CHROMIUM = "/opt/pw-browsers/chromium"


class LinkedInError(RuntimeError):
    pass


class LinkedIn:
    def __init__(self, li_at: str, headless: bool = True):
        if not li_at:
            raise LinkedInError("LINKEDIN_LI_AT is not set in .env")
        self.li_at = li_at
        self.headless = headless
        self._pw = self._browser = self.page = None

    # ---------- lifecycle ----------
    def __enter__(self):
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        args = {"headless": self.headless}
        exe = os.getenv("JOBDEDO_CHROMIUM")
        try:
            self._browser = self._pw.chromium.launch(**args, **({"executable_path": exe} if exe else {}))
        except Exception:
            if not Path(FALLBACK_CHROMIUM).exists():
                raise
            self._browser = self._pw.chromium.launch(**args, executable_path=FALLBACK_CHROMIUM)
        ctx = self._browser.new_context(
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
            viewport={"width": 1366, "height": 900}, locale="en-US")
        ctx.add_cookies([{"name": "li_at", "value": self.li_at, "domain": ".linkedin.com",
                          "path": "/", "httpOnly": True, "secure": True}])
        self.page = ctx.new_page()
        self.page.set_default_timeout(20_000)
        self._check_login()
        return self

    def __exit__(self, *exc):
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def _check_login(self):
        self.page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
        if any(s in self.page.url for s in ("/login", "/authwall", "/checkpoint", "/uas/")):
            raise LinkedInError(f"li_at cookie rejected (landed on {self.page.url}). Grab a fresh one.")

    @staticmethod
    def pause(lo: float = 2, hi: float = 5):
        time.sleep(random.uniform(lo, hi))

    # ---------- search ----------
    def search_recruiters(self, company: str, keywords: list[str], location: str = "",
                          limit: int = 10) -> list[Recruiter]:
        q = f'{company} ({" OR ".join(keywords)}) {location}'.strip()
        out: dict[str, Recruiter] = {}
        for page_no in range(1, 4):
            url = (f"https://www.linkedin.com/search/results/people/?keywords={quote(q)}"
                   f"&origin=GLOBAL_SEARCH_HEADER&page={page_no}")
            self.page.goto(url, wait_until="domcontentloaded")
            self.pause(3, 5)
            self.page.mouse.wheel(0, 3000)
            self.pause(1, 2)
            cards = self.page.evaluate(_EXTRACT_CARDS_JS)
            if not cards:
                break
            for c in cards:
                rec = _card_to_recruiter(c, company)
                if rec and rec.profile_url not in out:
                    out[rec.profile_url] = rec
            if len(out) >= limit:
                break
        return list(out.values())[:limit]

    # ---------- outreach ----------
    def connect_with_note(self, profile_url: str, note: str) -> str:
        """Send an invite with a note (<=300 chars). Returns 'sent' or raises."""
        p = self.page
        p.goto(profile_url, wait_until="domcontentloaded")
        self.pause(3, 5)
        main = p.locator("main")
        btn = main.get_by_role("button", name=re.compile(r"^Invite .* to connect", re.I)).first
        if not btn.count():
            more = main.get_by_role("button", name=re.compile(r"^More actions", re.I)).first
            if more.count():
                more.click()
                self.pause(1, 2)
                btn = p.get_by_role("button", name=re.compile(r"Invite .* to connect", re.I)).first
                if not btn.count():
                    btn = p.locator("[aria-label*='to connect']").first
        if not btn.count():
            raise LinkedInError("no Connect button (already connected/pending, or follow-only profile)")
        btn.click()
        self.pause(1, 2)
        add_note = p.get_by_role("button", name=re.compile(r"Add a note", re.I))
        if add_note.count():
            add_note.first.click()
            self.pause(1, 2)
            box = p.locator("textarea[name='message'], textarea#custom-message").first
            box.fill(note[:300])
            self.pause(1, 2)
        else:
            raise LinkedInError("'Add a note' unavailable (monthly personalised-invite limit reached?)")
        send = p.get_by_role("button", name=re.compile(r"^Send( invitation| now)?$", re.I)).first
        send.click()
        self.pause(2, 3)
        return "sent"

    def message_with_cv(self, profile_url: str, text: str, cv: Path | None) -> str:
        """DM a 1st-degree connection and attach the CV."""
        p = self.page
        p.goto(profile_url, wait_until="domcontentloaded")
        self.pause(3, 5)
        btn = p.locator("main").get_by_role("button", name=re.compile(r"^Message", re.I)).first
        if not btn.count():
            raise LinkedInError("no Message button")
        btn.click()
        self.pause(2, 3)
        box = p.locator("div.msg-form__contenteditable[contenteditable='true']").last
        box.click()
        box.fill(text)
        if cv:
            p.locator("div.msg-form input[type='file']").last.set_input_files(str(cv))
            self.pause(4, 6)  # upload
        p.locator("button.msg-form__send-button, button.msg-form__send-btn").last.click()
        self.pause(2, 3)
        return "sent"


def _card_to_recruiter(c: dict, company: str) -> Recruiter | None:
    from .web_search import RECRUITING

    name = (c.get("name") or "").strip()
    if not name or name.lower().startswith("linkedin member"):
        return None
    text = f"{c.get('headline', '')} {c.get('summary', '')}"
    if not RECRUITING.search(text):
        return None
    if company.lower() not in text.lower():
        return None
    return Recruiter(name=name, company=company, headline=c.get("headline", ""),
                     profile_url=c["url"], location=c.get("location", ""), source="linkedin",
                     connection_degree=c.get("degree", ""))


# Generic extractor: walk every result <li> that contains a /in/ link and read its visible lines.
_EXTRACT_CARDS_JS = r"""
() => {
  const items = [...document.querySelectorAll('main li, main div[data-chameleon-result-urn], main [data-view-name="search-entity-result-universal-template"]')];
  const out = [], seen = new Set();
  for (const li of items) {
    const a = li.querySelector('a[href*="/in/"]');
    if (!a) continue;
    const url = a.href.split('?')[0].replace(/\/$/, '');
    if (seen.has(url)) continue;
    const lines = li.innerText.split('\n').map(s => s.trim()).filter(Boolean)
      .filter(s => !/^(Connect|Message|Follow|Pending|View .* profile|•)$/i.test(s));
    if (!lines.length) continue;
    seen.add(url);
    const degMatch = li.innerText.match(/\b(1st|2nd|3rd\+?)\b/);
    // first line is usually the name, sometimes followed by "• 2nd"
    const name = lines[0].replace(/\s*•.*$/, '').replace(/View .*$/, '').trim();
    const rest = lines.slice(1).filter(s => !/^(•\s*)?(1st|2nd|3rd\+?)( degree connection)?$/i.test(s));
    out.push({url, name, degree: degMatch ? degMatch[1] : '',
              headline: rest[0] || '', location: rest[1] || '', summary: rest.slice(2).join(' ')});
  }
  return out;
}
"""
