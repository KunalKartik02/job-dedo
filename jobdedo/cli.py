"""jobdedo – type a company, reach its recruiters.

  jobdedo find  "Stripe" --role "Backend Engineer"   # discover + draft (nothing is sent)
  jobdedo send  "Stripe" --yes                        # send the reviewed drafts
  jobdedo hunt  "Stripe" --role "Backend Engineer" --yes   # both in one go
  jobdedo status
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import config as config_mod
from . import emails as email_mod
from .db import DB
from .finders import dedupe, web_search
from .models import Recruiter
from .templates import render

app = typer.Typer(add_completion=False, help=__doc__, no_args_is_help=True)
con = Console()


def _drafts_path(cfg, company: str) -> Path:
    return cfg.out_dir / f"{email_mod.slug(company) or 'company'}.json"


# ---------------------------------------------------------------- find
@app.command()
def find(company: str,
         role: str = typer.Option(None, help="Role you're targeting (default from config)"),
         limit: int = typer.Option(None, help="Max recruiters"),
         source: str = typer.Option("auto", help="auto | linkedin | web"),
         domain: str = typer.Option(None, help="Company email domain, e.g. stripe.com"),
         config: Path = typer.Option(None, help="Path to config.yaml")):
    """Find recruiters at COMPANY, guess their emails and write editable drafts to out/<company>.json."""
    cfg = config_mod.load(config)
    role = role or cfg["search"]["default_role"]
    limit = limit or cfg["search"]["max_recruiters"]
    kws, loc = cfg["search"]["keywords"], cfg["search"].get("location", "")

    people: list[Recruiter] = []
    use_li = source == "linkedin" or (source == "auto" and cfg.env["LINKEDIN_LI_AT"])
    if use_li:
        from .finders.linkedin import LinkedIn, LinkedInError
        try:
            with con.status("Searching LinkedIn…"), LinkedIn(cfg.env["LINKEDIN_LI_AT"],
                                                             cfg["linkedin"]["headless"]) as li:
                people += li.search_recruiters(company, kws, loc, limit)
        except Exception as e:
            con.print(f"[yellow]LinkedIn search failed: {e}[/]")
            if source == "linkedin":
                raise typer.Exit(1)
    if source == "web" or (source == "auto" and len(people) < limit):
        with con.status("Searching the web (public LinkedIn profiles)…"):
            people += web_search.search(company, kws, loc, limit)
    people = dedupe(people)[:limit]

    with con.status("Working out email domain…"):
        dom = domain or email_mod.guess_domain(company, cfg["email"].get("domains"))
    if not dom:
        con.print("[yellow]Couldn't determine the email domain – pass --domain to enable emails.[/]")
    for p in people:
        p.emails = email_mod.candidates(p.name, dom, cfg["email"]["patterns"]) if dom else []

    drafts = []
    for p in people:
        drafts.append({"recruiter": p.to_dict(), "include": True, "messages": render(cfg, p, role)})
    path = _drafts_path(cfg, company)
    path.write_text(json.dumps({"company": company, "role": role, "domain": dom, "drafts": drafts},
                               indent=2, ensure_ascii=False))

    _print_people(people, dom)
    if drafts:
        con.print(f"\n[bold]Sample LinkedIn note[/] ({len(drafts[0]['messages']['linkedin_note'])}/300):\n"
                  f"{drafts[0]['messages']['linkedin_note']}\n")
        con.print(f"[bold]Sample email[/]: {drafts[0]['messages']['email_subject']}\n"
                  f"{drafts[0]['messages']['email_body']}\n")
    con.print(f"[green]Drafts saved to {path}[/] – edit/untick (\"include\": false) then run "
              f"[bold]jobdedo send \"{company}\" --yes[/]")
    if not cfg.cv_path:
        con.print("[red]Warning: CV not found – set me.cv_path in config.yaml[/]")


def _print_people(people: list[Recruiter], dom: str | None):
    t = Table(title=f"{len(people)} recruiter(s)  ·  email domain: {dom or '?'}")
    for col in ("#", "Name", "Headline", "Deg", "Src", "Email (best guess)", "Profile"):
        t.add_column(col, overflow="fold")
    for i, p in enumerate(people, 1):
        t.add_row(str(i), p.name, p.headline[:60], p.connection_degree, p.source,
                  p.emails[0] if p.emails else "", p.profile_url)
    con.print(t)


# ---------------------------------------------------------------- send
@app.command()
def send(company: str,
         channels: str = typer.Option("linkedin,email", help="Comma list: linkedin,email"),
         yes: bool = typer.Option(False, "--yes", "-y", help="Actually send (otherwise dry run)"),
         config: Path = typer.Option(None)):
    """Send the drafts in out/<company>.json over LinkedIn and/or email."""
    cfg = config_mod.load(config)
    path = _drafts_path(cfg, company)
    if not path.exists():
        con.print(f"[red]No drafts at {path}. Run `jobdedo find \"{company}\"` first.[/]")
        raise typer.Exit(1)
    data = json.loads(path.read_text())
    items = [d for d in data["drafts"] if d.get("include", True)]
    chans = {c.strip() for c in channels.split(",") if c.strip()}
    db = DB(cfg.db_path)
    lim = cfg["limits"]
    cv = cfg.cv_path
    if not cv:
        con.print("[yellow]CV file not found – messages will go out without an attachment.[/]")

    if not yes:
        con.print("[bold yellow]DRY RUN[/] – nothing will be sent. Re-run with --yes.\n")
        for d in items:
            r = d["recruiter"]
            plan = []
            if "linkedin" in chans and r["profile_url"]:
                plan.append("LinkedIn " + ("DM+CV" if r.get("connection_degree") == "1st" else "invite+note"))
            if "email" in chans and r["emails"]:
                plan.append(f"email → {r['emails'][0] if cfg['email']['send_to'] == 'best' else ', '.join(r['emails'])}")
            con.print(f"• {r['name']}: {' | '.join(plan) or 'nothing to do'}")
        return

    lo, hi = lim["delay_seconds"]

    def nap():
        s = random.uniform(lo, hi)
        con.print(f"  [dim]waiting {s:.0f}s…[/]")
        time.sleep(s)

    # ---- LinkedIn
    if "linkedin" in chans:
        todo = [d for d in items if d["recruiter"]["profile_url"]]
        if todo and not cfg.env["LINKEDIN_LI_AT"]:
            con.print("[yellow]Skipping LinkedIn: LINKEDIN_LI_AT not set.[/]")
        elif todo:
            from .finders.linkedin import LinkedIn, LinkedInError
            with LinkedIn(cfg.env["LINKEDIN_LI_AT"], cfg["linkedin"]["headless"]) as li:
                for n, d in enumerate(todo):
                    r = Recruiter(**d["recruiter"])
                    if db.already(r.key, "linkedin"):
                        con.print(f"↷ {r.name}: already contacted on LinkedIn")
                        continue
                    if db.count_today("linkedin") >= lim["linkedin_per_day"]:
                        con.print("[yellow]LinkedIn daily cap reached.[/]")
                        break
                    m = d["messages"]
                    try:
                        if r.connection_degree == "1st":
                            ch = "linkedin_message"
                            li.message_with_cv(r.profile_url, m["linkedin_message"], cv)
                        else:
                            ch = "linkedin_invite"
                            try:
                                li.connect_with_note(r.profile_url, m["linkedin_note"])
                            except LinkedInError as e:
                                if "no Connect button" not in str(e):
                                    raise
                                ch = "linkedin_message"
                                li.message_with_cv(r.profile_url, m["linkedin_message"], cv)
                        db.log(r.key, r.name, r.company, ch, r.profile_url, "sent")
                        con.print(f"[green]✓[/] {r.name}: {ch}")
                    except Exception as e:
                        db.log(r.key, r.name, r.company, "linkedin", r.profile_url, "failed", str(e))
                        con.print(f"[red]✗[/] {r.name}: {e}")
                    if n < len(todo) - 1:
                        nap()

    # ---- Email
    if "email" in chans:
        todo = [d for d in items if d["recruiter"]["emails"]]
        if todo:
            from .mailer import Mailer
            e = cfg.env
            with Mailer(e["SMTP_HOST"], int(e["SMTP_PORT"] or 587), e["SMTP_USER"], e["SMTP_PASSWORD"],
                        cfg["me"]["name"]) as mailer:
                for n, d in enumerate(todo):
                    r = Recruiter(**d["recruiter"])
                    if db.already(r.key, "email"):
                        con.print(f"↷ {r.name}: already emailed")
                        continue
                    addrs = r.emails[:1] if cfg["email"]["send_to"] == "best" else r.emails
                    for addr in addrs:
                        if db.count_today("email") >= lim["emails_per_day"]:
                            con.print("[yellow]Email daily cap reached.[/]")
                            return
                        try:
                            mailer.send(addr, d["messages"]["email_subject"], d["messages"]["email_body"], cv)
                            db.log(r.key, r.name, r.company, "email", addr, "sent")
                            con.print(f"[green]✓[/] {r.name}: emailed {addr}")
                        except Exception as ex:
                            db.log(r.key, r.name, r.company, "email", addr, "failed", str(ex))
                            con.print(f"[red]✗[/] {r.name} <{addr}>: {ex}")
                    if n < len(todo) - 1:
                        time.sleep(random.uniform(5, 15))


# ---------------------------------------------------------------- hunt
@app.command()
def hunt(company: str,
         role: str = typer.Option(None),
         limit: int = typer.Option(None),
         source: str = typer.Option("auto"),
         domain: str = typer.Option(None),
         channels: str = typer.Option("linkedin,email"),
         yes: bool = typer.Option(False, "--yes", "-y", help="Actually send (otherwise dry run)"),
         config: Path = typer.Option(None)):
    """find + send in one step."""
    find(company, role, limit, source, domain, config)
    send(company, channels, yes, config)


# ---------------------------------------------------------------- status / doctor
@app.command()
def status(company: str = typer.Argument(None), config: Path = typer.Option(None)):
    """Show the outreach log."""
    cfg = config_mod.load(config)
    t = Table(title="Outreach log")
    for col in ("When", "Company", "Name", "Channel", "Target", "Status", "Detail"):
        t.add_column(col, overflow="fold")
    for row in DB(cfg.db_path).rows(company):
        t.add_row(*[str(x or "") for x in row])
    con.print(t)


@app.command()
def doctor(config: Path = typer.Option(None)):
    """Check config, CV, LinkedIn cookie and SMTP login."""
    cfg = config_mod.load(config)
    ok = lambda b: "[green]OK[/]" if b else "[red]MISSING[/]"  # noqa: E731
    con.print(f"config.yaml        {ok((cfg.root / 'config.yaml').exists())}")
    con.print(f"CV file            {ok(cfg.cv_path)}  {cfg.cv_path or cfg['me'].get('cv_path')}")
    con.print(f"LINKEDIN_LI_AT     {ok(cfg.env['LINKEDIN_LI_AT'])}")
    con.print(f"SMTP creds         {ok(cfg.env['SMTP_USER'] and cfg.env['SMTP_PASSWORD'])}")
    if cfg.env["LINKEDIN_LI_AT"]:
        from .finders.linkedin import LinkedIn
        try:
            with LinkedIn(cfg.env["LINKEDIN_LI_AT"]):
                con.print("LinkedIn login     [green]OK[/]")
        except Exception as e:
            con.print(f"LinkedIn login     [red]FAIL[/] {e}")
    if cfg.env["SMTP_USER"]:
        from .mailer import Mailer
        e = cfg.env
        try:
            with Mailer(e["SMTP_HOST"], int(e["SMTP_PORT"] or 587), e["SMTP_USER"], e["SMTP_PASSWORD"]):
                con.print("SMTP login         [green]OK[/]")
        except Exception as ex:
            con.print(f"SMTP login         [red]FAIL[/] {ex}")


if __name__ == "__main__":
    app()
