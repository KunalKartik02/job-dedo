from pathlib import Path

from jobdedo import config as config_mod
from jobdedo.db import DB
from jobdedo.emails import candidates, slug
from jobdedo.finders import dedupe
from jobdedo.finders.linkedin import _card_to_recruiter
from jobdedo.finders.web_search import parse_result
from jobdedo.mailer import Mailer
from jobdedo.models import Recruiter
from jobdedo.templates import render

PATTERNS = ["{first}.{last}", "{first}", "{f}{last}"]


def test_parse_result_recruiter():
    r = parse_result("Jane Doe - Technical Recruiter - Stripe | LinkedIn",
                     "https://in.linkedin.com/in/janedoe?trk=x", "Hiring engineers", "Stripe")
    assert r.name == "Jane Doe"
    assert "Technical Recruiter" in r.headline
    assert r.profile_url == "https://www.linkedin.com/in/janedoe"


def test_parse_result_filters_noise():
    assert parse_result("John Roe - Software Engineer - Stripe | LinkedIn",
                        "https://www.linkedin.com/in/jr", "Payments backend", "Stripe") is None
    assert parse_result("Jane - Recruiter - Google", "https://www.linkedin.com/in/j", "", "Stripe") is None
    assert parse_result("Stripe jobs", "https://stripe.com/jobs", "recruiter", "Stripe") is None


def test_email_candidates():
    assert candidates("José Álvarez (She/Her)", "acme.com", PATTERNS) == [
        "jose.alvarez@acme.com", "jose@acme.com", "jalvarez@acme.com"]
    assert candidates("Cher", "acme.com", PATTERNS) == ["cher@acme.com"]
    assert candidates("Priya Sharma, SHRM-CP", "x.io", PATTERNS)[0] == "priya.sharma@x.io"
    assert slug("Acme Technologies Pvt Ltd") == "acme"


def test_card_to_recruiter():
    c = {"url": "https://www.linkedin.com/in/a", "name": "Ann Lee", "degree": "2nd",
         "headline": "Senior Talent Acquisition Partner at Stripe", "location": "Dublin"}
    r = _card_to_recruiter(c, "Stripe")
    assert r and r.connection_degree == "2nd" and r.source == "linkedin"
    assert _card_to_recruiter({**c, "name": "LinkedIn Member"}, "Stripe") is None


def test_dedupe_prefers_linkedin():
    a = Recruiter("Ann Lee", "Stripe", profile_url="https://www.linkedin.com/in/a", source="web")
    b = Recruiter("Ann Lee", "Stripe", profile_url="https://www.linkedin.com/in/a/", source="linkedin")
    out = dedupe([a, b])
    assert len(out) == 1 and out[0].source == "linkedin"


def test_render_note_fits():
    cfg = config_mod.load(Path("/nonexistent.yaml"))
    cfg.data["me"]["headline"] = "x" * 400
    m = render(cfg, Recruiter("Ann Lee", "Stripe"), "Backend Engineer")
    assert len(m["linkedin_note"]) <= 300
    assert "Ann" in m["email_body"] and "Stripe" in m["email_subject"]


def test_db_dedup(tmp_path):
    db = DB(tmp_path / "x.sqlite")
    db.log("k", "Ann", "Stripe", "email", "a@s.com", "sent")
    assert db.already("k", "email") and not db.already("k", "linkedin")
    assert db.count_today("email") == 1


def test_mail_build_attaches(tmp_path):
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.4 test")
    msg = Mailer.build("me@x.com", "Me", "r@y.com", "Hi", "Body", cv)
    atts = list(msg.iter_attachments())
    assert atts[0].get_filename() == "cv.pdf"
