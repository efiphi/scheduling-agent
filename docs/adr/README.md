# Architecture Decision Records

Each significant decision is recorded as a short ADR: what was decided, why, what else was considered, and what it costs. New ADRs start from [000-template.md](000-template.md). An accepted ADR is not edited to change its decision; a new ADR supersedes it.

| ADR | Decision | Status |
|---|---|---|
| [001](001-python.md) | Python 3.12+ for all backend services | Accepted |
| [002](002-langgraph.md) | LangGraph for the agent | Accepted |
| [003](003-gmail-polling.md) | Poll Gmail every minute in the MVP | Accepted |
| [004](004-redis-streams.md) | Redis Streams for queues, locks and rate limits | Accepted |
| [005](005-tenant-isolation-rls.md) | Tenant isolation with PostgreSQL RLS and a DB role per service | Accepted |
| [006](006-four-services-by-key-ownership.md) | Four services, split by key ownership | Accepted |
| [007](007-react-frontend.md) | React, TypeScript and Vite for the web app | Accepted |
| [008](008-sealed-secrets.md) | Sealed Secrets for Kubernetes secrets | Accepted |
| [009](009-temporary-cloud-k3s-aws.md) | Temporary cloud: k3s on one AWS server via Terraform | Superseded by 023 |
| [010](010-split-oauth-flows.md) | Two OAuth flows; Google tokens land only in `google-gateway` | Accepted |
| [011](011-agent-has-no-db-access.md) | The agent has no database access | Accepted |
| [012](012-outbound-email-from-template.md) | Outbound email is built from a template in `google-gateway` | Accepted |
| [013](013-stop-code-hmac.md) | Emergency stop code stored as an HMAC with a pepper | Superseded by 014 |
| [014](014-stop-code-from-backup-numbers.md) | Emergency stop only from registered backup numbers, plus a web pause | Accepted |
| [015](015-llm-provider-and-model.md) | Claude Haiku 5.5 for the agent, verified on synthetic emails first | Accepted |
| [016](016-token-encryption.md) | Google refresh tokens encrypted with AES-256-GCM, bound to their user | Accepted |
| [017](017-whatsapp-channel.md) | The WhatsApp channel: signed webhook, inbound verification, one template | Accepted |
| [018](018-observability.md) | Observability with OpenTelemetry and the Grafana stack, inside the cluster | Accepted |
| [019](019-email-context-on-approvals.md) | Show the incoming email's context next to an approval | Accepted |
| [020](020-evals-and-red-team-in-ci.md) | Evals and the red team in CI, with verdicts from code | Accepted |
| [021](021-environment-branch.md) | Image digests on their own branch, so main can be protected | Accepted |
| [022](022-detections-and-alerts.md) | Detection rules as code, alerts to WhatsApp | Accepted |
| [023](023-always-on-cloud-server.md) | An always-on cloud server: one spot instance that heals itself | Superseded by 025 |
| [024](024-invites-and-self-serve-onboarding.md) | Joining by invite link, and connecting Google from the web app | Accepted |
| [025](025-oracle-always-free.md) | The cloud moves to Oracle Cloud's Always Free tier | Accepted |
