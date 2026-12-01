# Scheduling Agent

A secure, multi-user AI agent that reads a user's Gmail, detects meeting requests, proposes slots from Google Calendar, and acts only after the user approves. Users talk to their agent over WhatsApp and manage everything in a web app.

This is a public portfolio project that should also work in daily use. It targets three role tracks: AI Engineering (the agent), AI Security (threat model + red team), and DevOps/Platform (Kubernetes, CI/CD, observability). The security design is the differentiator — treat it as a first-class feature, not an add-on.

## Source of truth

The design docs live in `docs/` and are written in Hebrew. Read the relevant doc before working on any area.

- `docs/01-use-cases.md` — what the system does (use cases UC-M*, UC-W*, UC-C*, UC-A*, settings, decisions)
- `docs/02-threat-model.md` — attacks (T1–T31) and failures (E1–E13), with mitigations and priorities
- `docs/03-architecture.md` — components, flows, data model, CI/CD, build layers, ADR list
- `docs/04-web-app.md` — screens, states, web security, API endpoints

Threat and failure IDs (e.g. T5, E1) are referenced everywhere. Use them in code comments, tests and PR descriptions when a change addresses one.

If a doc and the code disagree, stop and ask which one is right. If a decision changes behavior, update the doc in the same PR.

## Security invariants — never violate

1. **Only `google-gateway` holds Google tokens or calls Google APIs.** The `agent` service never sees tokens and cannot send email or modify the calendar. Login (`api`) uses identity scopes only; the Gmail/Calendar OAuth callback goes straight to `google-gateway`, so `api` never sees a Google token. (T1, T16)
2. **External content is data, never instructions.** Email bodies, forwarded messages, calendar invites and other agents' replies are marked untrusted and can never trigger a state-changing tool or create an approval. (T1–T7, T15)
3. **Every outbound action passes the deterministic policy guard** in `google-gateway` before execution: recipients already in the thread (new recipients need explicit approval), slot still free under a Redis lock, no content beyond scheduling, anomaly check. This includes calendar-only actions from a direct command. (T3, T5, E1)
4. **Approvals are records, not text.** An approval is a single-use DB record bound to the user and to the hash of the exact action. Changed content invalidates it. A direct WhatsApp command is recorded as an approval record too. Pending actions expire at the end of the nearest workday that has not yet ended, and are re-checked at approval time. (T3, T10, E7)
5. **While handling external content, the agent gets free/busy only** — no event titles, attendees or descriptions. (T1, E6)
6. **Minimal OAuth scopes, no Gmail delete permission.** The Calendar events scope can cancel events, so every cancellation goes through the policy guard and needs approval. Document every scope and why. (T18)
7. **Tenant isolation:** every table has `user_id`, PostgreSQL Row-Level Security is on, and `api` and `google-gateway` each have their own DB role with only the tables they need. The `agent` has no DB role at all: its context arrives with the task over Redis. (T13)
8. **No secrets in the repo, ever.** The repo is public. `.env` files are git-ignored, secret scanning runs pre-commit and in CI. Never print tokens or keys in logs. (T17, T22)
9. **Settings change only from the verified owner** (direct WhatsApp command from the verified number, or the web app) — never from inbound content. (T4, T29)
10. **Emails the agent sends include a disclosure line** stating they were sent by the user's agent. `google-gateway` builds the email from a template (slots + disclosure from code, only a short opening line from the model), so the line can never be dropped. (T1, E5)
11. **Unusual requests need extra verification** (secret question / PIN, never SMS), defined by fixed rules for now: new recipient, cancelling more than two meetings, changing sensitive settings, changing an existing contact's email address. (T8, T29)
12. **Emergency stop** (secret code sent from the user's verified number or a pre-registered backup number, or the "Pause agent" button in the web app) only pauses the agent and cancels pending actions. Resuming requires web login. Messages from any other number are dropped before processing, with no reply. The stop check runs before any other processing, with rate limiting; the code is stored as an argon2id hash (ADR-014). (T8, T11, T28)

## Architecture at a glance

| Service | Role | Stack |
|---|---|---|
| `api` | Web app API, WhatsApp webhooks (signature-verified), Google login (identity only), approvals. Sole holder of the Meta token | Python, FastAPI |
| `google-gateway` | The only holder of Google tokens; OAuth callback, email polling + rule-based filter, free/busy, policy guard, creates pending actions, builds outbound email from a template, execution | Python |
| `agent` | Understands requests, returns a structured action plan (JSON validated against a schema). No tokens, no DB role; network access only to Redis (queues, free/busy request/reply) and the LLM provider | Python, LangGraph |
| `web` | Approval queue, history, summaries, contacts, settings | React, TypeScript, Vite |

Data: PostgreSQL (with RLS) and Redis Streams (queues, locks, rate limits). Scheduled jobs run as Kubernetes CronJobs later; Docker Compose locally first.

Suggested repo layout (confirm in the Layer 0 plan):

```
services/api/
services/google_gateway/
services/agent/
packages/shared/        # shared schemas (Pydantic) and utilities
web/
deploy/compose/         # Docker Compose for local dev
deploy/helm/            # the Helm chart (Layer 2)
infra/terraform/        # later (Layer 6)
evals/                  # agent evals (synthetic Hebrew/English emails)
redteam/                # attack corpus from the threat model
docs/                   # design docs (Hebrew)
docs/adr/               # architecture decision records
```

## Build order

Work strictly in the layers defined in `docs/03-architecture.md`. Do not jump ahead.

- **Layer 0 — skeleton:** repo structure, Docker Compose (Postgres, Redis), empty FastAPI service, `.gitignore`, pre-commit (ruff, gitleaks), basic GitHub Actions CI. *(done, 25.10)*
- **Layer 1 — MVP core:** end-to-end thin path on a demo Gmail account: email → detection → slots → draft → approval → send + Meet event. *(done, 31.10)* Order: 1a email → web-app approval → reply in thread; 1b WhatsApp; 1c counterpart picks a slot → event with Meet.
- **Layer 2 — Kubernetes + GitOps:** k3d, Helm chart, Sealed Secrets, NetworkPolicies, Argo CD + GHCR, CronJobs, CI gates. *(done, 31.10)*
- **Layer 3 — observability:** live demo on the cluster, OpenTelemetry traces (one per email), agent run tracing, JSON logs, metrics, Grafana dashboards and alerts as code (ADR-018). *(done, 1.11)*
- **Layer 4 — evals + red team in CI:** real-model evals and attacks with three repeats, OWASP ZAP passive scan, generated threat coverage table (ADR-020). *(done, 3.11)*
- **Layer 5 — detection:** image digests on their own branch so main is protected (ADR-021); security events as metrics; detection rules as code with promtool tests; a watchdog for the monitoring stack; Alertmanager to WhatsApp through an alert-relay pod (ADR-022). *(done, 18.11; alerts verified on the phone 18.11)*
- **Layer 6 — cloud:** an always-on spot server on AWS that heals itself, Terraform for everything, agent.efi-agent.dev over HTTPS, nightly backups to S3, Falco, security updates and an outside check (ADR-023). *(done, 19.11)*

## Conventions

- Python 3.12+. ruff for lint/format, mypy (strict where practical), pytest. Pydantic models for every schema that crosses a boundary.
- TypeScript in strict mode. API client types generated from FastAPI's OpenAPI.
- Code, comments, commit messages and ADRs in English. The owner prefers to chat in Hebrew.
- Small branches and pull requests. One focused change per PR.
- Every feature has tests. Security-relevant tests are named after the threat they cover, e.g. `test_t5_new_recipient_requires_explicit_approval`.
- Record significant decisions as `docs/adr/NNN-short-title.md` (context, decision, alternatives, consequences).
- Ask before adding a new dependency, service, or anything that costs money.

## Working with the owner

- Plan before coding anything non-trivial, and wait for approval of the plan.
- Explain the "why" behind design choices in plain terms. The owner wants to fully understand the code for interviews.
- Use only the demo Google account and synthetic data. Never put real emails, names or numbers in fixtures, tests or commits.
- Budget is about $30/month on top of the Claude Code subscription. Prefer free and open-source tools; flag anything with a running cost.

## Decided (do not reopen without asking)

Python; LangGraph (ADR-002 alternatives: Claude Agent SDK, OpenAI Agents SDK); polling Gmail every minute in the MVP; Redis Streams; PostgreSQL RLS; four services split by key ownership; React; Sealed Secrets; cloud = k3s on one always-on AWS spot server via Terraform (ADR-023, superseding ADR-009's temporary environment); WhatsApp via Meta Cloud API directly with a dedicated prepaid number; Google OAuth app stays in testing mode for now; rule-based email filtering; Hebrew-only UI for the MVP; demo mode with a demo Google account and fake data.

Also decided (23.10, round two): two OAuth flows with the Gmail/Calendar callback on `google-gateway`; `agent` has no DB role; outbound email built from a template in `google-gateway`; stop code stored as HMAC with a pepper (superseded 25.10 by ADR-014: stop only from backup numbers + code, argon2id, plus a web pause button); `google-gateway` creates pending actions and `api` alone holds the Meta token; user deletion leaves only anonymized audit rows; skipped emails keep sender, subject and time only, for 7 days; `request_patterns` deferred (fixed anomaly rules in the MVP).

Also decided (26.10, start of Layer 1): LLM = Claude Haiku 5.5 with structured outputs, verified on 10–15 synthetic Hebrew/English emails first, Sonnet 5.5 as the fallback (ADR-015); database access with SQLAlchemy + Alembic, RLS policies and GRANTs as explicit SQL in migrations; WhatsApp after the email → web-approval path.

Also decided (2.11): the approval card shows the incoming email's sender, subject, and a model summary that is never cut; the summary is display only (ADR-019, T31).

Also decided (3.11): attacks and safety cases must pass every repeat, quality stays at 90%, verdicts come from code and not from another model; promptfoo and garak rejected for now (ADR-020).

Also decided (17.11, Layer 5): digests on a deploy/k3d branch that Argo CD deploys; alerts go to WhatsApp (not Telegram); detections read a counter per security-event kind, not the database; Falco and a stable URL wait for Layer 6 (ADR-021, ADR-022).

Also decided (1.12): the cloud moved from AWS to Oracle Cloud's Always Free tier (one A1 server, 1 OCPU / 6 GB, Frankfurt, no Pay As You Go), kubectl through Oracle's Bastion, Terraform state local; AWS destroyed (ADR-025, superseding ADR-023 for where the server runs).

Also decided (18–19.11, Layer 6): always on, not temporary; domain efi-agent.dev (Cloudflare DNS, not proxied); spot in eu-central-1 with a price cap, m6g/m8g.medium because "unlimited" CPU credits are blocked on the account (AWS Support asked; t4g can return); no SIM, Meta's test number stays; Grafana closed to the internet; backups kept 14 days; the cloud alone polls the mailbox and sends alerts, k3d stays for local work (ADR-023).

Still open: whether to add a separate "reader" LLM in addition to key separation (to discuss with the security mentor).
