# ADR-025: The cloud moves to Oracle Cloud's Always Free tier

## Status

Accepted (1 December 2026). Supersedes [ADR-023](023-always-on-cloud-server.md) for where the server runs; ADR-023's goals (always on, a stable public address, Falco, an outside check) stay.

## Context

ADR-023 ran the cluster on one AWS spot instance. It worked, but its real cost was about $30 a month with VAT, which is the project's whole monthly budget, and the owner set a hard rule: no spending beyond the budget, not even cents. Spot replacements also restarted the server a few times a day.

Oracle Cloud's Always Free tier includes Ampere A1 (ARM) compute, block storage and a Bastion service at no cost, with no time limit. The images are already multi-arch (the AWS server was ARM too).

## Decision

- One Always Free A1 server in Frankfurt (`infra/terraform/oracle`): 1 OCPU and 6 GB, which is more than the AWS server (1 vCPU, 4 GB). Oracle Linux 9, k3s pinned and checksummed, secrets encryption on.
- Nightly `pg_dump` (`infra/terraform/oracle/backup.tf`): kept on the server for 7 days and copied to a private Object Storage bucket kept 14 days (free up to 20 GB). The server uploads with its own identity (an instance principal, like the instance role on AWS), so no key lives on the server, and its policy allows `OBJECT_CREATE` only: it cannot read, overwrite or delete a backup. Only the owner's API key can read them. Checked on 1.12: from the server, list, read, overwrite and delete were all refused; a copy downloaded with the owner's key matched the server's file, and restored into a separate database it gave the same row counts in all 13 tables, with Row-Level Security intact. To get one: `oci os object list --bucket-name scheduling-agent-backups`, then `oci os object get`.
- The account stays on the free tier, without Pay As You Go, so nothing beyond the free limits can be created or billed at all. The cost of that choice: free A1 capacity in Frankfurt was "out of host capacity" for about ten hours, and the server was created by a retry loop across the three availability domains and two sizes.
- No SSH or Kubernetes port is open to the internet. `kubectl` goes through Oracle's Bastion service with a short session made from the owner's own API key (`deploy/oracle/kube.sh`). Only 80 and 443 are open, for Traefik and Let's Encrypt.
- Terraform state for the Oracle and DNS stacks is local and git-ignored on the owner's machine (no AWS bucket any more), with a dated backup copy in `~/.oci`. CI checks the stacks (fmt, Trivy, validate) but holds no cloud credentials, so it cannot plan or apply.
- The move: a new cluster from the same Argo CD apps (`root-oracle`), secrets sealed with its own key, AWS frozen (poller suspended), the database copied with `pg_dump`/`pg_restore`, DNS switched, everything checked from outside, then AWS destroyed. The final AWS dump is kept on the owner's Mac. An AWS budget alert stays as a free safety net until the account is closed.

## Alternatives

- **Stay on AWS:** reliable, but over the budget.
- **Oracle with Pay As You Go:** gets A1 capacity at once, and free resources stay free, but it opens the door to charges; Oracle has no hard spending cap, only quotas and alerts. Kept as the fallback if the free server is ever lost.
- **Hetzner (about €4.5 a month):** simple and immediate, but not free.

## Consequences

- The cloud costs $0. The budget now covers only the language model and WhatsApp.
- Never stop or recreate the server: a new free A1 server may again wait for capacity. Oracle reclaims idle Always Free servers only when CPU, network and memory all stay very low for a week; the cluster with its monitoring keeps memory well above that.
- The image digests, the Argo CD apps and the detections are unchanged; `environments/aws/values.yaml` stays as the shared cloud layer under `environments/oracle/values.yaml`.
