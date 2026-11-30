---
description: Find recruiters at a company and reach out on LinkedIn + email with my CV
argument-hint: <company> [role]
---
Run a recruiter outreach for: $ARGUMENTS

The first word(s) are the company; if a role is given after it (e.g. `Stripe "Backend Engineer"`), pass it as `--role`.

1. Make sure deps are installed: `pip install -q -r requirements.txt` (only if `python -m jobdedo --help` fails).
2. Run `python -m jobdedo doctor` and tell me briefly if anything required is missing (config.yaml, cv.pdf, LINKEDIN_LI_AT, SMTP creds). LinkedIn-only or email-only is fine if the other is missing — use `--channels`.
3. Run `python -m jobdedo find "<company>" [--role "<role>"]`.
4. Show me the recruiter table and the sample LinkedIn note + email. Point out anyone who looks like a wrong match (not a recruiter, wrong company) and set `"include": false` for them in `out/<company>.json`.
5. **Ask me to confirm before sending.** Only after I say yes, run `python -m jobdedo send "<company>" --yes` (add `--channels linkedin` or `--channels email` if one side isn't configured).
   - If SMTP isn't configured but the Gmail connector is available, offer to create Gmail *drafts* for each recruiter instead (using the email_subject/email_body from the drafts file) and remind me to attach my CV.
6. Finish with `python -m jobdedo status "<company>"` and a one-paragraph summary.

Never send without my explicit confirmation in this conversation. Never raise the daily limits in config.yaml on your own.
