# job-dedo

Type a company name → it finds that company's recruiters → sends each one a LinkedIn
connection note (or a DM **with your CV attached** if you're already connected) and an
email with your CV attached. Everything is logged so nobody is contacted twice.

Built entirely on open-source pieces: Playwright (browser automation), ddgs (keyless web
search), dnspython (MX checks), Jinja2 (templates), Typer/Rich (CLI), SQLite + stdlib `smtplib`.
No paid APIs.

```
company ──► LinkedIn people search (your session)  ─┐
        └─► web "X-ray" search of public profiles   ─┴─► dedupe ─► guess email (domain + pattern, MX-checked)
                                                                       │
                          out/<company>.json  ◄── Jinja2 drafts ◄──────┘   (review / edit here)
                                   │
                    send --yes ────┼──► LinkedIn: invite + note (≤300 chars) │ DM + CV (1st-degree)
                                   └──► SMTP email + CV.pdf
                                   └──► data/jobdedo.sqlite (dedupe, daily caps, status)
```

## Setup

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml   # fill in your name, headline, highlights, cv_path
cp .env.example .env                 # li_at cookie + SMTP app password
cp ~/path/to/your-cv.pdf cv.pdf
python -m jobdedo doctor
```

* **LinkedIn cookie** – log in to LinkedIn in your browser → DevTools → Application → Cookies →
  `www.linkedin.com` → copy the `li_at` value into `.env`.
* **Email** – for Gmail turn on 2-step verification and create an App Password
  (https://myaccount.google.com/apppasswords). Any SMTP server works.

## Use

```bash
python -m jobdedo find "Stripe" --role "Backend Engineer"   # discover + draft, sends nothing
#   review/edit out/stripe.json  (set "include": false to skip someone, tweak any message)
python -m jobdedo send "Stripe"                              # dry run – shows what would happen
python -m jobdedo send "Stripe" --yes                        # actually send
python -m jobdedo hunt "Stripe" --role "SRE" --yes           # find + send in one shot
python -m jobdedo status                                     # outreach log
```

Useful flags: `--source web|linkedin|auto`, `--domain stripe.com` (if the domain guess is wrong),
`--channels linkedin` / `--channels email`, `--limit 5`.

### From Claude Code

Open this repo in Claude Code and type:

```
/hunt Stripe "Backend Engineer"
```

Claude runs the search, shows you the recruiters and drafts, removes obvious mismatches, and
**asks before sending**.

Templates live in `templates/*.j2` – edit them to change your voice.

## Limits & caveats (read this)

* LinkedIn's User Agreement prohibits automation. The tool is deliberately slow (40–90 s between
  actions) and capped (`limits.linkedin_per_day: 15`). Raising those is how accounts get restricted.
  Free accounts also get only a few personalised invite notes per month.
* LinkedIn changes its markup; if search/connect breaks, selectors are in `jobdedo/finders/linkedin.py`.
* Emails are *guessed* (`first.last@domain` etc., MX-validated). Expect some bounces; set
  `email.send_to: best` (default) to only use the most likely pattern, and set
  `email.domains` / `--domain` when the company uses a different mail domain.
* Running in a sandbox/cloud container: LinkedIn and search engines must be reachable, and
  LinkedIn may challenge logins from datacenter IPs – running locally on your own machine is most reliable.

## Tests

```bash
python -m pytest -q
```
